import logging
from web3 import Web3

from config import ERC20_ABI, MIN_NATIVE_KEEP_BNB, GAS_PRICE_MULTIPLIER, BSC_CONFIG
from monitor import BSCMonitor

logger = logging.getLogger("bsc_transfer")


class BSCSweeper:
    """Handles transferring BNB and BEP20 tokens to the main wallet."""

    def __init__(self, main_wallet_address: str, main_wallet_private_key: str):
        self.main_wallet = Web3.to_checksum_address(main_wallet_address)
        self.main_wallet_key = main_wallet_private_key
        self.chain_id = BSC_CONFIG["chain_id"]
        self.tx_history: list[dict] = []

    def sweep_native(
        self,
        monitor: BSCMonitor,
        address: str,
        private_key: str,
        balance: int,
    ) -> dict | None:
        """Transfer BNB to main wallet, keeping a small reserve for gas."""
        try:
            w3 = monitor.w3
            gas_price = int(w3.eth.gas_price * GAS_PRICE_MULTIPLIER)
            gas_limit = 21000
            gas_cost = gas_price * gas_limit

            keep_wei = Web3.to_wei(MIN_NATIVE_KEEP_BNB, "ether")
            send_amount = balance - gas_cost - keep_wei

            if send_amount <= 0:
                logger.debug(
                    f"[BSC] {address[:10]}... BNB balance too low to sweep "
                    f"(balance={balance}, gas_cost={gas_cost})"
                )
                return None

            nonce = w3.eth.get_transaction_count(Web3.to_checksum_address(address))
            tx = {
                "nonce": nonce,
                "to": self.main_wallet,
                "value": send_amount,
                "gas": gas_limit,
                "gasPrice": gas_price,
                "chainId": self.chain_id,
            }

            signed = w3.eth.account.sign_transaction(tx, private_key)
            tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
            tx_hex = tx_hash.hex()

            human_amount = send_amount / 1e18
            logger.info(
                f"[BSC] Swept {human_amount:.6f} BNB from {address[:10]}... "
                f"-> {self.main_wallet[:10]}... TX: {tx_hex}"
            )

            result = {
                "chain": "BNB Smart Chain",
                "from": address,
                "to": self.main_wallet,
                "amount": human_amount,
                "symbol": "BNB",
                "type": "native",
                "tx_hash": tx_hex,
                "status": "sent",
            }
            self.tx_history.append(result)
            return result

        except Exception as e:
            logger.error(f"[BSC] Failed to sweep BNB from {address[:10]}...: {e}")
            return None

    def sweep_bep20(
        self,
        monitor: BSCMonitor,
        address: str,
        private_key: str,
        token_address: str,
        token_balance: int,
        token_decimals: int,
        token_symbol: str,
    ) -> dict | None:
        """Transfer BEP20 tokens to main wallet."""
        try:
            w3 = monitor.w3
            addr_cs = Web3.to_checksum_address(address)

            native_balance = monitor.get_native_balance(addr_cs)
            gas_price = int(w3.eth.gas_price * GAS_PRICE_MULTIPLIER)
            gas_cost = gas_price * 65000

            if native_balance < gas_cost:
                logger.warning(
                    f"[BSC] {address[:10]}... needs {gas_cost / 1e18:.6f} BNB for gas "
                    f"but only has {native_balance / 1e18:.6f}. Funding from main wallet..."
                )
                funded = self._fund_gas(monitor, address, gas_cost)
                if not funded:
                    logger.error(f"[BSC] Cannot fund gas for {address[:10]}... - BEP20 sweep skipped")
                    return None

            nonce = w3.eth.get_transaction_count(addr_cs)
            contract = w3.eth.contract(
                address=Web3.to_checksum_address(token_address),
                abi=ERC20_ABI,
            )

            tx = contract.functions.transfer(
                self.main_wallet, token_balance
            ).build_transaction({
                "from": addr_cs,
                "nonce": nonce,
                "gasPrice": gas_price,
                "gas": 65000,
                "chainId": self.chain_id,
            })

            signed = w3.eth.account.sign_transaction(tx, private_key)
            tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
            tx_hex = tx_hash.hex()

            human_amount = token_balance / (10 ** token_decimals)
            logger.info(
                f"[BSC] Swept {human_amount:.6f} {token_symbol} from {address[:10]}... "
                f"-> {self.main_wallet[:10]}... TX: {tx_hex}"
            )

            result = {
                "chain": "BNB Smart Chain",
                "from": address,
                "to": self.main_wallet,
                "amount": human_amount,
                "symbol": token_symbol,
                "type": "bep20",
                "token_address": token_address,
                "tx_hash": tx_hex,
                "status": "sent",
            }
            self.tx_history.append(result)
            return result

        except Exception as e:
            logger.error(f"[BSC] Failed to sweep {token_symbol} from {address[:10]}...: {e}")
            return None

    def _fund_gas(self, monitor: BSCMonitor, target_address: str, gas_needed: int) -> bool:
        """Send BNB from main wallet to target address for gas fees."""
        try:
            w3 = monitor.w3
            gas_price = int(w3.eth.gas_price * GAS_PRICE_MULTIPLIER)
            fund_amount = int(gas_needed * 1.5)

            main_balance = w3.eth.get_balance(self.main_wallet)
            funding_tx_cost = gas_price * 21000
            if main_balance < fund_amount + funding_tx_cost:
                logger.error(
                    f"[BSC] Main wallet has insufficient BNB to fund gas "
                    f"(needs {(fund_amount + funding_tx_cost) / 1e18:.6f}, "
                    f"has {main_balance / 1e18:.6f})"
                )
                return False

            nonce = w3.eth.get_transaction_count(self.main_wallet)
            tx = {
                "nonce": nonce,
                "to": Web3.to_checksum_address(target_address),
                "value": fund_amount,
                "gas": 21000,
                "gasPrice": gas_price,
                "chainId": self.chain_id,
            }

            signed = w3.eth.account.sign_transaction(tx, self.main_wallet_key)
            tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)

            logger.info(
                f"[BSC] Funded {fund_amount / 1e18:.6f} BNB to {target_address[:10]}... "
                f"for gas. TX: {tx_hash.hex()}"
            )
            w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            return True

        except Exception as e:
            logger.error(f"[BSC] Gas funding failed: {e}")
            return False

    def process_sweepable(
        self,
        monitor: BSCMonitor,
        sweepable_items: list[dict],
        wallets: list[dict],
    ) -> list[dict]:
        """Process all sweepable BSC balances.

        Items arrive pre-sorted: BEP20 tokens first, native BNB last.
        This ensures tokens are swept while gas is still available.
        """
        wallet_map = {w["address"].lower(): w for w in wallets}
        results = []

        for item in sweepable_items:
            addr_lower = item["address"].lower()
            if addr_lower == self.main_wallet.lower():
                continue

            wallet = wallet_map.get(addr_lower)
            if not wallet:
                continue

            if item["type"] == "native":
                result = self.sweep_native(
                    monitor, item["address"], wallet["private_key"], item["balance"]
                )
            elif item["type"] == "erc20":
                result = self.sweep_bep20(
                    monitor, item["address"], wallet["private_key"],
                    item["token_address"], item["balance"],
                    item["decimals"], item["symbol"],
                )
            else:
                continue

            if result:
                results.append(result)

        return results
