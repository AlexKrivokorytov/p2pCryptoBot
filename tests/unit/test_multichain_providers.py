from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from solders.hash import Hash

from providers.wallet_provider import SolanaWalletProvider, TronWalletProvider


@pytest.mark.unit
async def test_solana_provider_keygen():
    provider = SolanaWalletProvider()
    try:
        wallet = await provider.generate_wallet(123)
        assert "address" in wallet
        assert "private_key" in wallet
        assert len(wallet["address"]) > 30
    except ImportError:
        pytest.skip("solana-py not installed")


@pytest.mark.unit
async def test_tron_provider_keygen():
    # Since we installed tronpy --no-deps, we should check if it works
    provider = TronWalletProvider()
    try:
        wallet = await provider.generate_wallet(123)
        assert "address" in wallet
        assert "private_key" in wallet
        assert wallet["address"].startswith("T")
    except ImportError:
        pytest.skip("tronpy not working without deps")


@pytest.mark.unit
async def test_solana_get_balance_sol():
    provider = SolanaWalletProvider()
    try:
        with patch(
            "solana.rpc.async_api.AsyncClient.get_balance", new_callable=AsyncMock
        ) as mock_get:
            mock_get.return_value.value = 10**9  # 1 SOL
            balance = await provider.get_balance(
                "BPaVATaMSkRYrAnaEp4ExBYHkyEGbjoa2Y9LjJzY8dfE", "SOL"
            )
            assert balance == Decimal("1")
    except ImportError:
        pytest.skip("solana-py not installed")


@pytest.mark.unit
async def test_solana_transfer_signs_with_stored_64_byte_key():
    """Keys are stored as 64-byte hex; signing with them must keep working."""
    provider = SolanaWalletProvider()
    sender = await provider.generate_wallet(1)
    recipient = await provider.generate_wallet(2)
    assert len(bytes.fromhex(sender["private_key"])) == 64

    with (
        patch(
            "solana.rpc.async_api.AsyncClient.get_latest_blockhash", new_callable=AsyncMock
        ) as mock_blockhash,
        patch(
            "solana.rpc.async_api.AsyncClient.send_transaction", new_callable=AsyncMock
        ) as mock_send,
    ):
        mock_blockhash.return_value.value.blockhash = Hash.default()
        mock_send.return_value.value = "signature"
        tx_hash = await provider.transfer(
            sender["private_key"], recipient["address"], "SOL", Decimal("0.5")
        )

    assert tx_hash == "signature"
    signed = mock_send.await_args.args[0]
    signed.verify_and_hash_message()  # raises if the signature is invalid
    assert str(signed.message.account_keys[0]) == sender["address"]
