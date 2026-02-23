import logging
from solana.rpc.api import Client
from solana.rpc.types import TxOpts
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.system_program import TransferParams, transfer
from solders.transaction import Transaction
from solders.message import Message
from solders.instruction import Instruction, AccountMeta

from config import SOLANA_CONFIG, MIN_NATIVE_KEEP_SOL
from solana_monitor import (
    TOKEN_PROGRAM_ID,
    ASSOCIATED_TOKEN_PROGRAM_ID,
    get_associated_token_address,
)

logger = logging.getLogger("solana_transfer")

SOL_TRANSFER_FEE = 5000
SPL_TRANSFER_FEE = 10000
ATA_CREATION_COST = 2_039_280 + 5000


def _build_create_ata_instruction(
    payer: Pubkey, owner: Pubkey, mint: Pubkey
) -> Instruction:
    """Build instruction to create an associated token account if it doesn't exist."""
    ata = get_associated_token_address(owner, mint)
    return Instruction(
        program_id=ASSOCIATED_TOKEN_PROGRAM_ID,
        accounts=[
            AccountMeta(pubkey=payer, is_signer=True, is_writable=True),
            AccountMeta(pubkey=ata, is_signer=False, is_writable=True),
            AccountMeta(pubkey=owner, is_signer=False, is_writable=False),
            AccountMeta(pubkey=mint, is_signer=False, is_writable=False),
            AccountMeta(
                pubkey=Pubkey.from_string("11111111111111111111111111111111"),
                is_signer=False,
                is_writable=False,
            ),
            AccountMeta(pubkey=TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        ],
        data=b"",
    )


def _build_spl_transfer_instruction(
    source_token_account: Pubkey,
    dest_token_account: Pubkey,
    owner: Pubkey,
    amount: int,
) -> Instruction:
    """Build an SPL token transfer instruction."""
    data = b"\x03" + amount.to_bytes(8, "little")
    return Instruction(
        program_id=TOKEN_PROGRAM_ID,
        accounts=[
            AccountMeta(pubkey=source_token_account, is_signer=False, is_writable=True),
            AccountMeta(pubkey=dest_token_account, is_signer=False, is_writable=True),
            AccountMeta(pubkey=owner, is_signer=True, is_writable=False),
        ],
        data=data,
    )


class SolanaSweeper:
    """Handles transferring SOL and SPL tokens to the main wallet."""

    def __init__(self, main_wallet_address: str, main_wallet_keypair: Keypair):
        self.main_wallet = Pubkey.from_string(main_wallet_address)
        self.main_keypair = main_wallet_keypair
        self.client = Client(SOLANA_CONFIG["rpc"])
        self.tx_history: list[dict] = []

    def _get_recent_blockhash(self):
        resp = self.client.get_latest_blockhash()
        return resp.value.blockhash

    def _get_balance(self, pubkey: Pubkey) -> int:
        try:
            resp = self.client.get_balance(pubkey)
            return resp.value
        except Exception:
            return 0

    def _ata_exists(self, ata: Pubkey) -> bool:
        try:
            resp = self.client.get_account_info(ata)
            return resp.value is not None
        except Exception:
            return False

    def _fund_sol_for_gas(self, target_address: str, amount_needed: int) -> bool:
        """Send SOL from main wallet to target address so it can pay SPL transfer fees."""
        try:
            main_balance = self._get_balance(self.main_wallet)
            total_needed = amount_needed + SOL_TRANSFER_FEE
            if main_balance < total_needed:
                logger.error(
                    f"[Solana] Main wallet has insufficient SOL to fund gas "
                    f"(needs {total_needed / 1e9:.6f}, has {main_balance / 1e9:.6f})"
                )
                return False

            target = Pubkey.from_string(target_address)
            ix = transfer(TransferParams(
                from_pubkey=self.main_wallet,
                to_pubkey=target,
                lamports=amount_needed,
            ))

            blockhash = self._get_recent_blockhash()
            msg = Message.new_with_blockhash([ix], self.main_wallet, blockhash)
            tx = Transaction.new_unsigned(msg)
            tx.sign([self.main_keypair], blockhash)

            resp = self.client.send_transaction(tx, opts=TxOpts(skip_preflight=False))
            tx_sig = str(resp.value)

            logger.info(
                f"[Solana] Funded {amount_needed / 1e9:.6f} SOL to {target_address[:10]}... "
                f"for gas. TX: {tx_sig}"
            )
            return True

        except Exception as e:
            logger.error(f"[Solana] Gas funding failed: {e}")
            return False

    def sweep_sol(
        self,
        address: str,
        keypair: Keypair,
        balance: int,
    ) -> dict | None:
        """Transfer SOL to main wallet, keeping a small reserve."""
        try:
            keep_lamports = int(MIN_NATIVE_KEEP_SOL * 10**9)
            send_amount = balance - SOL_TRANSFER_FEE - keep_lamports

            if send_amount <= 0:
                logger.debug(
                    f"[Solana] {address[:10]}... SOL balance too low to sweep "
                    f"({balance} lamports)"
                )
                return None

            sender = Pubkey.from_string(address)
            ix = transfer(TransferParams(
                from_pubkey=sender,
                to_pubkey=self.main_wallet,
                lamports=send_amount,
            ))

            blockhash = self._get_recent_blockhash()
            msg = Message.new_with_blockhash([ix], sender, blockhash)
            tx = Transaction.new_unsigned(msg)
            tx.sign([keypair], blockhash)

            resp = self.client.send_transaction(
                tx, opts=TxOpts(skip_preflight=False)
            )
            tx_sig = str(resp.value)

            human_amount = send_amount / 10**9
            logger.info(
                f"[Solana] Swept {human_amount:.6f} SOL from {address[:10]}... "
                f"-> {str(self.main_wallet)[:10]}... TX: {tx_sig}"
            )

            result = {
                "chain": "Solana",
                "from": address,
                "to": str(self.main_wallet),
                "amount": human_amount,
                "symbol": "SOL",
                "type": "native",
                "tx_hash": tx_sig,
                "status": "sent",
            }
            self.tx_history.append(result)
            return result

        except Exception as e:
            logger.error(f"[Solana] Failed to sweep SOL from {address[:10]}...: {e}")
            return None

    def sweep_spl_token(
        self,
        address: str,
        keypair: Keypair,
        mint: str,
        token_account: str,
        amount: int,
        decimals: int,
        symbol: str,
    ) -> dict | None:
        """Transfer SPL tokens to main wallet's associated token account."""
        try:
            sender = Pubkey.from_string(address)
            mint_pubkey = Pubkey.from_string(mint)
            source_ata = Pubkey.from_string(token_account)
            dest_ata = get_associated_token_address(self.main_wallet, mint_pubkey)

            need_create_ata = not self._ata_exists(dest_ata)
            gas_needed = SPL_TRANSFER_FEE + (ATA_CREATION_COST if need_create_ata else 0)

            sender_sol = self._get_balance(sender)
            if sender_sol < gas_needed:
                logger.warning(
                    f"[Solana] {address[:10]}... needs {gas_needed / 1e9:.6f} SOL for "
                    f"SPL transfer but only has {sender_sol / 1e9:.6f}. Funding from main wallet..."
                )
                funded = self._fund_sol_for_gas(address, gas_needed)
                if not funded:
                    logger.error(
                        f"[Solana] Cannot fund gas for {address[:10]}... - "
                        f"{symbol} sweep skipped"
                    )
                    return None

            instructions = []

            if need_create_ata:
                logger.info(f"[Solana] Creating ATA for {symbol} on main wallet...")
                create_ix = _build_create_ata_instruction(
                    payer=sender, owner=self.main_wallet, mint=mint_pubkey
                )
                instructions.append(create_ix)

            transfer_ix = _build_spl_transfer_instruction(
                source_token_account=source_ata,
                dest_token_account=dest_ata,
                owner=sender,
                amount=amount,
            )
            instructions.append(transfer_ix)

            blockhash = self._get_recent_blockhash()
            msg = Message.new_with_blockhash(instructions, sender, blockhash)
            tx = Transaction.new_unsigned(msg)
            tx.sign([keypair], blockhash)

            resp = self.client.send_transaction(
                tx, opts=TxOpts(skip_preflight=False)
            )
            tx_sig = str(resp.value)

            human_amount = amount / (10 ** decimals)
            logger.info(
                f"[Solana] Swept {human_amount:.6f} {symbol} from {address[:10]}... "
                f"-> {str(self.main_wallet)[:10]}... TX: {tx_sig}"
            )

            result = {
                "chain": "Solana",
                "from": address,
                "to": str(self.main_wallet),
                "amount": human_amount,
                "symbol": symbol,
                "type": "spl",
                "mint": mint,
                "tx_hash": tx_sig,
                "status": "sent",
            }
            self.tx_history.append(result)
            return result

        except Exception as e:
            logger.error(
                f"[Solana] Failed to sweep {symbol} from {address[:10]}...: {e}"
            )
            return None

    def process_sweepable(
        self,
        sweepable_items: list[dict],
        wallets: list[dict],
    ) -> list[dict]:
        """Process all sweepable Solana balances.

        Items arrive pre-sorted: SPL tokens first, native SOL last.
        This ensures tokens are swept while SOL is still available for gas.
        """
        wallet_map = {w["address"]: w for w in wallets}
        results = []

        for item in sweepable_items:
            if item["address"] == str(self.main_wallet):
                continue

            wallet = wallet_map.get(item["address"])
            if not wallet:
                continue

            if item["type"] == "native":
                result = self.sweep_sol(
                    item["address"],
                    wallet["keypair"],
                    item["balance"],
                )
            elif item["type"] == "spl":
                result = self.sweep_spl_token(
                    item["address"],
                    wallet["keypair"],
                    item["mint"],
                    item["token_account"],
                    item["balance"],
                    item["decimals"],
                    item["symbol"],
                )
            else:
                continue

            if result:
                results.append(result)

        return results
