import logging
import json
from solana.rpc.api import Client
from solders.pubkey import Pubkey

from config import SOLANA_CONFIG, TOKENS, MIN_NATIVE_KEEP_SOL

logger = logging.getLogger("solana_monitor")

TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ASSOCIATED_TOKEN_PROGRAM_ID = Pubkey.from_string(
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
)

MIN_SOL_TO_SWEEP = int(MIN_NATIVE_KEEP_SOL * 2 * 10**9)


def get_associated_token_address(owner: Pubkey, mint: Pubkey) -> Pubkey:
    """Derive the associated token account address for an owner+mint pair."""
    seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
    ata, _bump = Pubkey.find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM_ID)
    return ata


class SolanaMonitor:
    """Monitors wallet balances on Solana."""

    def __init__(self):
        self.rpc_url = SOLANA_CONFIG["rpc"]
        self.client = Client(self.rpc_url)
        self.chain_name = SOLANA_CONFIG["name"]
        self.symbol = SOLANA_CONFIG["symbol"]
        self.decimals = SOLANA_CONFIG["decimals"]
        self._logged_balances: dict[str, int] = {}

    def is_connected(self) -> bool:
        try:
            return self.client.is_connected()
        except Exception:
            return False

    def get_sol_balance(self, address: str) -> int:
        """Get SOL balance in lamports."""
        try:
            pubkey = Pubkey.from_string(address)
            resp = self.client.get_balance(pubkey)
            return resp.value
        except Exception as e:
            logger.error(f"[Solana] Error getting SOL balance for {address[:10]}...: {e}")
            return 0

    def get_spl_token_accounts(self, address: str) -> list[dict]:
        """Get all SPL token accounts owned by this address."""
        try:
            pubkey = Pubkey.from_string(address)
            resp = self.client.get_token_accounts_by_owner_json_parsed(
                pubkey,
                opts={"programId": TOKEN_PROGRAM_ID},
            )

            tokens = []
            if resp.value:
                for account_info in resp.value:
                    data = account_info.account.data
                    parsed = json.loads(data.to_json())

                    if "parsed" in parsed and "info" in parsed["parsed"]:
                        info = parsed["parsed"]["info"]
                        token_amount = info.get("tokenAmount", {})
                        amount = int(token_amount.get("amount", "0"))
                        decimals = token_amount.get("decimals", 0)
                        mint = info.get("mint", "")

                        if amount > 0:
                            tokens.append({
                                "mint": mint,
                                "amount": amount,
                                "decimals": decimals,
                                "token_account": str(account_info.pubkey),
                            })

            return tokens
        except Exception as e:
            logger.error(f"[Solana] Error getting SPL tokens for {address[:10]}...: {e}")
            return []

    def get_spl_balance(self, address: str, mint: str) -> dict | None:
        """Get balance of a specific SPL token for an address."""
        try:
            owner = Pubkey.from_string(address)
            mint_pubkey = Pubkey.from_string(mint)
            ata = get_associated_token_address(owner, mint_pubkey)

            resp = self.client.get_token_account_balance(ata)
            if resp.value:
                amount = int(resp.value.amount)
                decimals = resp.value.decimals
                if amount > 0:
                    return {
                        "mint": mint,
                        "amount": amount,
                        "decimals": decimals,
                        "token_account": str(ata),
                    }
        except Exception:
            pass
        return None

    def check_balances(self, addresses: list[str]) -> list[dict]:
        """Check SOL and SPL token balances, return ALL sweepable items.

        - Always returns balances above threshold (retries on every cycle)
        - SPL tokens listed BEFORE native SOL (tokens need SOL gas first)
        - Only logs when a balance changes
        """
        native_items = []
        token_items = []
        sol_tokens = TOKENS.get("solana", [])

        for addr in addresses:
            sol_key = f"{addr}_sol"
            sol_bal = self.get_sol_balance(addr)

            if sol_bal != self._logged_balances.get(sol_key, -1):
                human_bal = sol_bal / (10 ** self.decimals)
                logger.info(f"[Solana] {addr[:10]}... has {human_bal:.6f} SOL")
                self._logged_balances[sol_key] = sol_bal

            if sol_bal > MIN_SOL_TO_SWEEP:
                native_items.append({
                    "chain": "solana",
                    "chain_name": "Solana",
                    "address": addr,
                    "type": "native",
                    "mint": None,
                    "token_account": None,
                    "symbol": "SOL",
                    "balance": sol_bal,
                    "decimals": self.decimals,
                })

            if sol_tokens:
                for token in sol_tokens:
                    mint = token["address"]
                    tk_key = f"{addr}_{mint}"
                    result = self.get_spl_balance(addr, mint)
                    current_amount = result["amount"] if result else 0

                    if current_amount != self._logged_balances.get(tk_key, -1):
                        if current_amount > 0:
                            human_bal = current_amount / (10 ** result["decimals"])
                            logger.info(
                                f"[Solana] {addr[:10]}... has {human_bal:.6f} "
                                f"{token.get('symbol', mint[:8])} (SPL)"
                            )
                        self._logged_balances[tk_key] = current_amount

                    if current_amount > 0:
                        token_items.append({
                            "chain": "solana",
                            "chain_name": "Solana",
                            "address": addr,
                            "type": "spl",
                            "mint": mint,
                            "token_account": result["token_account"],
                            "symbol": token.get("symbol", mint[:8]),
                            "balance": current_amount,
                            "decimals": result["decimals"],
                        })
            else:
                all_tokens = self.get_spl_token_accounts(addr)
                for tk in all_tokens:
                    tk_key = f"{addr}_{tk['mint']}"
                    if tk["amount"] != self._logged_balances.get(tk_key, -1):
                        human_bal = tk["amount"] / (10 ** tk["decimals"])
                        logger.info(
                            f"[Solana] {addr[:10]}... has {human_bal:.6f} "
                            f"{tk['mint'][:8]}... (SPL)"
                        )
                        self._logged_balances[tk_key] = tk["amount"]

                    token_items.append({
                        "chain": "solana",
                        "chain_name": "Solana",
                        "address": addr,
                        "type": "spl",
                        "mint": tk["mint"],
                        "token_account": tk["token_account"],
                        "symbol": tk["mint"][:8],
                        "balance": tk["amount"],
                        "decimals": tk["decimals"],
                    })

        return token_items + native_items
