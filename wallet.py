from bip_utils import (
    Bip39SeedGenerator,
    Bip44,
    Bip44Coins,
    Bip44Changes,
)
from eth_account import Account
from web3 import Web3
from solders.keypair import Keypair

from config import WALLET_1_SEED, WALLET_2_SEED, MAIN_WALLET_SEED


def _derive_bsc(seed_phrase: str) -> dict:
    """Derive BSC wallet (account 0) from a seed phrase."""
    seed = Bip39SeedGenerator(seed_phrase).Generate()
    account = (
        Bip44.FromSeed(seed, Bip44Coins.ETHEREUM)
        .Purpose()
        .Coin()
        .Account(0)
        .Change(Bip44Changes.CHAIN_EXT)
        .AddressIndex(0)
    )
    private_key_hex = "0x" + account.PrivateKey().Raw().ToBytes().hex()
    acct = Account.from_key(private_key_hex)
    return {"address": acct.address, "private_key": private_key_hex}


def _derive_solana(seed_phrase: str) -> dict:
    """Derive Solana wallet (account 0) from a seed phrase."""
    seed = Bip39SeedGenerator(seed_phrase).Generate()
    account = (
        Bip44.FromSeed(seed, Bip44Coins.SOLANA)
        .Purpose()
        .Coin()
        .Account(0)
        .Change(Bip44Changes.CHAIN_EXT)
    )
    pk_bytes = account.PrivateKey().Raw().ToBytes()
    keypair = Keypair.from_seed(pk_bytes)
    return {"address": str(keypair.pubkey()), "keypair": keypair}


# ── Monitored wallets ──

def derive_monitored_bsc_wallets() -> list[dict]:
    """Derive BSC wallets for both monitored wallets (each from its own seed)."""
    wallets = []
    for i, seed in enumerate([WALLET_1_SEED, WALLET_2_SEED]):
        if not seed:
            raise ValueError(f"WALLET_{i+1}_SEED is not set in .env")
        w = _derive_bsc(seed)
        w["index"] = i
        w["chain"] = "bsc"
        wallets.append(w)
    return wallets


def derive_monitored_solana_wallets() -> list[dict]:
    """Derive Solana wallets for both monitored wallets (each from its own seed)."""
    wallets = []
    for i, seed in enumerate([WALLET_1_SEED, WALLET_2_SEED]):
        if not seed:
            raise ValueError(f"WALLET_{i+1}_SEED is not set in .env")
        w = _derive_solana(seed)
        w["index"] = i
        w["chain"] = "solana"
        wallets.append(w)
    return wallets


# ── Main wallet (destination) ──

def derive_main_bsc_wallet() -> dict:
    """Derive the main BSC wallet from MAIN_WALLET_SEED."""
    if not MAIN_WALLET_SEED:
        raise ValueError("MAIN_WALLET_SEED is not set in .env")
    w = _derive_bsc(MAIN_WALLET_SEED)
    w["chain"] = "bsc"
    return w


def derive_main_solana_wallet() -> dict:
    """Derive the main Solana wallet from MAIN_WALLET_SEED."""
    if not MAIN_WALLET_SEED:
        raise ValueError("MAIN_WALLET_SEED is not set in .env")
    w = _derive_solana(MAIN_WALLET_SEED)
    w["chain"] = "solana"
    return w


if __name__ == "__main__":
    print("=== MONITORED WALLETS ===\n")

    print("BSC:")
    for w in derive_monitored_bsc_wallets():
        print(f"  Wallet {w['index'] + 1}: {w['address']}")

    print("\nSolana:")
    for w in derive_monitored_solana_wallets():
        print(f"  Wallet {w['index'] + 1}: {w['address']}")

    print("\n=== MAIN WALLET (destination) ===\n")
    print(f"BSC:    {derive_main_bsc_wallet()['address']}")
    print(f"Solana: {derive_main_solana_wallet()['address']}")
