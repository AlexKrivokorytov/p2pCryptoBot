"""End-to-end checks of the Mini App payment flow with real auth and a real database."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlencode

import httpx
import pytest
from aiogram.types import Message, PreCheckoutQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from api.main import app
from bot.config import settings
from bot.handlers import stars_payment
from db.engine import get_session
from db.models.product import CurrencyType, DealStatus, MarketplaceDeal, Product
from db.models.user import User

SELLER, BUYER = 7001, 7002


def _auth(user_id: int) -> dict[str, str]:
    """Build a correctly signed Telegram initData header."""
    data = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user_id})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return {"Authorization": f"tma {urlencode(data)}"}


@pytest.fixture
async def client(engine, session):
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_session] = override
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.pop(get_session, None)


async def _product(session, currency: CurrencyType) -> Product:
    async with session.begin():
        session.add_all([User(telegram_id=SELLER), User(telegram_id=BUYER)])
    async with session.begin():
        product = Product(
            seller_id=SELLER, title="Item", price=Decimal("10"), currency_type=currency
        )
        session.add(product)
    return product


@pytest.mark.integration
async def test_stars_deal_is_paid_only_by_telegram(client, session) -> None:
    product = await _product(session, CurrencyType.XTR)

    with patch("api.main._create_stars_invoice_link", new_callable=AsyncMock) as link:
        link.return_value = "https://t.me/$invoice"
        res = await client.post(f"/api/products/{product.id}/invoice", headers=_auth(BUYER))
    assert res.status_code == 200, res.text
    payload = link.await_args.args[1]

    deal = (await session.execute(select(MarketplaceDeal))).scalar_one()
    assert payload == f"deal:{deal.id}"
    assert deal.status == DealStatus.created

    # The buyer cannot mark a Stars deal as paid, and there is no confirm shortcut
    res = await client.post(f"/api/deals/{deal.id}/pay", headers=_auth(BUYER))
    assert res.status_code == 409
    res = await client.post(
        "/api/deals/stars-confirm", json={"product_id": str(product.id)}, headers=_auth(BUYER)
    )
    assert res.status_code in (404, 405)

    query = AsyncMock(spec=PreCheckoutQuery)
    query.invoice_payload = payload
    query.from_user = MagicMock(id=BUYER)
    query.answer = AsyncMock()
    await stars_payment.process_pre_checkout_query(query, session)
    query.answer.assert_awaited_once_with(ok=True)


@pytest.mark.integration
async def test_boost_requires_real_payment(client, session) -> None:
    product = await _product(session, CurrencyType.XTR)

    res = await client.post(f"/api/products/{product.id}/boost/confirm", headers=_auth(SELLER))
    assert res.status_code in (404, 405)

    message = AsyncMock(spec=Message)
    message.successful_payment = MagicMock(invoice_payload=f"boost:{product.id}")
    message.answer = AsyncMock()
    await stars_payment.process_successful_payment(message, session, AsyncMock())

    await session.refresh(product)
    assert product.is_promoted


@pytest.mark.integration
async def test_fiat_deal_shows_no_hardcoded_requisites(client, session) -> None:
    product = await _product(session, CurrencyType.FIAT)

    with patch("api.main.notify_deal_created", new_callable=AsyncMock), patch("api.main.get_bot"):
        res = await client.post(
            "/api/deals", json={"product_id": str(product.id)}, headers=_auth(BUYER)
        )
    assert res.status_code == 200, res.text

    deal_url = f"/api/deals/{res.json()['id']}"
    res = await client.get(deal_url, headers=_auth(BUYER))
    assert res.status_code == 200
    assert "payment_account" not in res.json()

    # The whole fiat lifecycle: paid by buyer, delivered by seller, completed by buyer
    with (
        patch("api.main.notify_deal_paid", new_callable=AsyncMock),
        patch("api.main.notify_deal_delivered", new_callable=AsyncMock),
        patch("api.main.notify_deal_completed", new_callable=AsyncMock),
        patch("api.main.get_bot"),
    ):
        for action, actor in (("pay", BUYER), ("deliver", SELLER), ("complete", BUYER)):
            res = await client.post(f"{deal_url}/{action}", headers=_auth(actor))
            assert res.status_code == 200, f"{action}: {res.text}"


@pytest.mark.integration
async def test_payout_of_stars_deal_commits_manual_status(session, engine) -> None:
    from tasks import payout_worker

    product = await _product(session, CurrencyType.XTR)
    async with session.begin():
        deal = MarketplaceDeal(
            product_id=product.id,
            buyer_id=BUYER,
            seller_id=SELLER,
            amount=Decimal("10"),
            currency_type=CurrencyType.XTR,
            status=DealStatus.completed,
        )
        session.add(deal)

    factory = async_sessionmaker(engine, expire_on_commit=False)
    with patch.object(payout_worker, "async_session_factory", factory):
        await payout_worker.process_payout_to_seller(deal.id)

    await session.refresh(deal)
    assert deal.payout_status == "manual"
