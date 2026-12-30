"""Handlers for Telegram Stars payment events (TMA Marketplace)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import structlog
from aiogram import Bot, F, Router
from aiogram.enums import ContentType
from aiogram.types import Message, PreCheckoutQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from db.models.product import DealStatus, MarketplaceDeal, Product
from utils.encryption import decrypt

log = structlog.get_logger(__name__)
router = Router(name="stars_payment")


async def _get_product(session: AsyncSession, raw_id: str) -> Product | None:
    try:
        product_id = uuid.UUID(raw_id)
    except ValueError:
        return None
    return await session.get(Product, product_id, with_for_update=True)


@router.pre_checkout_query(F.invoice_payload.regexp(r"^(deal|boost):"))
async def process_pre_checkout_query(
    pre_checkout_query: PreCheckoutQuery, session: AsyncSession
) -> None:
    """Validate payment before Telegram charges the user's Stars."""
    payload = pre_checkout_query.invoice_payload

    if payload.startswith("boost:"):
        product = await _get_product(session, payload.removeprefix("boost:"))
        if product is None or product.seller_id != pre_checkout_query.from_user.id:
            await pre_checkout_query.answer(ok=False, error_message="Product not found")
            return
        await pre_checkout_query.answer(ok=True)
        return

    if not payload.startswith("deal:"):
        await pre_checkout_query.answer(ok=False, error_message="Invalid payload format")
        return

    deal_id = payload.split(":")[1]

    result = await session.execute(select(MarketplaceDeal).where(MarketplaceDeal.id == deal_id))
    deal = result.scalar_one_or_none()

    if not deal:
        await pre_checkout_query.answer(ok=False, error_message="Deal not found")
        return

    if deal.status != DealStatus.created:
        await pre_checkout_query.answer(ok=False, error_message="Deal is no longer active")
        return

    if deal.buyer_id != pre_checkout_query.from_user.id:
        await pre_checkout_query.answer(ok=False, error_message="This invoice is not yours")
        return

    await pre_checkout_query.answer(ok=True)
    log.info(
        "stars_pre_checkout_approved", deal_id=deal_id, user_id=pre_checkout_query.from_user.id
    )


@router.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def process_successful_payment(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Handle successful Stars payment and deliver the product."""
    payment = message.successful_payment
    if payment is None:
        log.error("successful_payment_event_missing_payment_data")
        return

    payload = payment.invoice_payload
    if payload.startswith("boost:"):
        product = await _get_product(session, payload.removeprefix("boost:"))
        if product is None:
            log.error("invalid_product_on_boost_payment", payload=payload)
            return
        product.is_promoted = True
        product.promoted_until = datetime.now(UTC) + timedelta(hours=24)
        await session.flush()
        await message.answer("🚀 Your product is boosted for 24 hours!")
        return
    if not payload.startswith("deal:"):
        return

    deal_id = payload.split(":")[1]

    # Load deal with product eagerly to avoid awaitable_attrs
    # (MarketplaceDeal does not inherit AsyncAttrs mixin)
    result = await session.execute(
        select(MarketplaceDeal)
        .where(MarketplaceDeal.id == deal_id)
        .with_for_update()
        .options(selectinload(MarketplaceDeal.product))
    )
    deal = result.scalar_one_or_none()

    if not deal or deal.status != DealStatus.created:
        log.error("invalid_deal_on_successful_payment", deal_id=deal_id)
        return

    deal.status = DealStatus.paid
    deal.telegram_payment_charge_id = payment.telegram_payment_charge_id
    deal.provider_payment_charge_id = payment.provider_payment_charge_id

    # Auto-delivery for digital goods
    if deal.product.is_digital and deal.product.digital_content:
        deal.status = DealStatus.delivered
        await message.answer(
            f"🎉 Payment successful! Here is your product:\n\n{decrypt(deal.product.digital_content)}"
        )
    else:
        await message.answer(
            "🎉 Payment successful! The seller has been notified to deliver your product."
        )
        await bot.send_message(
            deal.product.seller_id,
            f"💰 New sale! A buyer purchased '{deal.product.title}'. Please deliver the product.",
        )

    session.add(deal)
    await session.flush()

    from_user = message.from_user
    user_id = from_user.id if from_user is not None else 0
    log.info("stars_payment_successful", deal_id=deal_id, user_id=user_id)
