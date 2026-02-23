import logging
from web3 import Web3

from config import BSC_CONFIG, TOKENS, ERC20_ABI, MIN_NATIVE_KEEP_BNB, GAS_PRICE_MULTIPLIER

logger = logging.getLogger("bsc_monitor")

MIN_BNB_TO_SWEEP = Web3.to_wei(MIN_NATIVE_KEEP_BNB * 2, "ether")


class BSCMonitor:
    """Monitors wallet balances on BNB Smart Chain."""

    def __init__(self):
        self.chain_name = BSC_CONFIG["name"]
        self.symbol = BSC_CONFIG["symbol"]
        self.rpc = BSC_CONFIG["rpc"]
        self.chain_id = BSC_CONFIG["chain_id"]
        self.decimals = BSC_CONFIG["decimals"]
        self.w3 = Web3(Web3.HTTPProvider(self.rpc))
        self._logged_balances: dict[str, int] = {}
        self._token_info_cache: dict[str, dict] = {}

    def is_connected(self) -> bool:
        try:
            return self.w3.is_connected()
        except Exception:
            return False

    def get_native_balance(self, address: str) -> int:
        try:
            return self.w3.eth.get_balance(Web3.to_checksum_address(address))
        except Exception as e:
            logger.error(f"[BSC] Error getting BNB balance for {address[:10]}...: {e}")
            return 0

    def get_token_balance(self, address: str, token_address: str) -> int:
        try:
            contract = self.w3.eth.contract(
                address=Web3.to_checksum_address(token_address),
                abi=ERC20_ABI,
            )
            return contract.functions.balanceOf(
                Web3.to_checksum_address(address)
            ).call()
        except Exception as e:
            logger.debug(f"[BSC] Error getting token balance: {e}")
            return 0

    def get_token_info(self, token_address: str) -> dict:
        if token_address in self._token_info_cache:
            return self._token_info_cache[token_address]
        try:
            contract = self.w3.eth.contract(
                address=Web3.to_checksum_address(token_address),
                abi=ERC20_ABI,
            )
            symbol = contract.functions.symbol().call()
            decimals = contract.functions.decimals().call()
            result = {"symbol": symbol, "decimals": decimals}
        except Exception:
            result = {"symbol": "UNKNOWN", "decimals": 18}
        self._token_info_cache[token_address] = result
        return result

    def get_gas_price(self) -> int:
        try:
            return self.w3.eth.gas_price
        except Exception:
            return 0

    def check_balances(self, addresses: list[str]) -> list[dict]:
        """Check BNB and BEP20 balances, return ALL sweepable items.

        - Always returns balances above threshold (retries on every cycle)
        - BEP20 tokens listed BEFORE native BNB (tokens need BNB gas first)
        - Only logs when a balance changes (avoids log spam)
        """
        native_items = []
        token_items = []
        chain_tokens = TOKENS.get("bsc", [])

        for addr in addresses:
            addr_cs = Web3.to_checksum_address(addr)
            bnb_key = f"{addr_cs}_bnb"

            native_bal = self.get_native_balance(addr_cs)
            if native_bal != self._logged_balances.get(bnb_key, -1):
                human_bal = native_bal / (10 ** self.decimals)
                logger.info(f"[BSC] {addr_cs[:10]}... has {human_bal:.6f} BNB")
                self._logged_balances[bnb_key] = native_bal

            if native_bal > MIN_BNB_TO_SWEEP:
                native_items.append({
                    "chain": "bsc",
                    "chain_name": self.chain_name,
                    "address": addr_cs,
                    "type": "native",
                    "token_address": None,
                    "symbol": self.symbol,
                    "balance": native_bal,
                    "decimals": self.decimals,
                })

            for token in chain_tokens:
                token_addr = token["address"]
                tk_key = f"{addr_cs}_{token_addr}"

                token_bal = self.get_token_balance(addr_cs, token_addr)
                if token_bal != self._logged_balances.get(tk_key, -1):
                    if token_bal > 0:
                        info = self.get_token_info(token_addr)
                        human_bal = token_bal / (10 ** info["decimals"])
                        logger.info(
                            f"[BSC] {addr_cs[:10]}... has {human_bal:.6f} "
                            f"{info['symbol']} (BEP20)"
                        )
                    self._logged_balances[tk_key] = token_bal

                if token_bal > 0:
                    info = self.get_token_info(token_addr)
                    token_items.append({
                        "chain": "bsc",
                        "chain_name": self.chain_name,
                        "address": addr_cs,
                        "type": "erc20",
                        "token_address": token_addr,
                        "symbol": info["symbol"],
                        "balance": token_bal,
                        "decimals": info["decimals"],
                    })

        return token_items + native_items
