import asyncio
import logging
import sys
import signal
from datetime import datetime

from colorama import Fore, Style, init as colorama_init

from config import (
    WALLET_1_SEED, WALLET_2_SEED, MAIN_WALLET_SEED,
    POLL_INTERVAL, ENABLE_BSC, ENABLE_SOLANA,
)
from wallet import (
    derive_monitored_bsc_wallets, derive_monitored_solana_wallets,
    derive_main_bsc_wallet, derive_main_solana_wallet,
)

colorama_init()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("monitor_bot.log"),
    ],
)
logger = logging.getLogger("main")

BANNER = f"""
{Fore.CYAN}╔══════════════════════════════════════════════════════════╗
║           WALLET MONITOR & SWEEPER BOT                   ║
║              BNB Smart Chain  +  Solana                   ║
╚══════════════════════════════════════════════════════════╝{Style.RESET_ALL}
"""

shutdown_event = asyncio.Event()


def handle_shutdown(sig, frame):
    logger.info("Shutdown signal received, stopping...")
    shutdown_event.set()


async def monitor_loop(
    bsc_wallets, sol_wallets,
    bsc_monitor, sol_monitor,
    bsc_sweeper, sol_sweeper,
):
    """Main monitoring loop - polls BNB and Solana, sweeps tokens."""
    bsc_addresses = [w["address"] for w in bsc_wallets] if bsc_wallets else []
    sol_addresses = [w["address"] for w in sol_wallets] if sol_wallets else []
    cycle = 0

    while not shutdown_event.is_set():
        cycle += 1
        timestamp = datetime.now().strftime("%H:%M:%S")
        logger.info(
            f"{Fore.YELLOW}--- Scan cycle #{cycle} at {timestamp} ---{Style.RESET_ALL}"
        )

        if bsc_monitor and bsc_sweeper:
            try:
                if bsc_monitor.is_connected():
                    sweepable = bsc_monitor.check_balances(bsc_addresses)
                    if sweepable:
                        logger.info(
                            f"{Fore.GREEN}[BSC] Found {len(sweepable)} "
                            f"sweepable balance(s){Style.RESET_ALL}"
                        )
                        results = bsc_sweeper.process_sweepable(
                            bsc_monitor, sweepable, bsc_wallets
                        )
                        for r in results:
                            logger.info(
                                f"{Fore.GREEN}  -> Swept {r['amount']:.6f} "
                                f"{r['symbol']} on {r['chain']} | "
                                f"TX: {r['tx_hash']}{Style.RESET_ALL}"
                            )
                else:
                    logger.warning("[BSC] Connection lost, skipping...")
            except Exception as e:
                logger.error(f"[BSC] Scan error: {e}")

        if sol_monitor and sol_sweeper:
            try:
                if sol_monitor.is_connected():
                    sweepable = sol_monitor.check_balances(sol_addresses)
                    if sweepable:
                        logger.info(
                            f"{Fore.MAGENTA}[Solana] Found {len(sweepable)} "
                            f"sweepable balance(s){Style.RESET_ALL}"
                        )
                        results = sol_sweeper.process_sweepable(
                            sweepable, sol_wallets
                        )
                        for r in results:
                            logger.info(
                                f"{Fore.MAGENTA}  -> Swept {r['amount']:.6f} "
                                f"{r['symbol']} on {r['chain']} | "
                                f"TX: {r['tx_hash']}{Style.RESET_ALL}"
                            )
                else:
                    logger.warning("[Solana] Connection lost, skipping...")
            except Exception as e:
                logger.error(f"[Solana] Scan error: {e}")

        try:
            await asyncio.wait_for(shutdown_event.wait(), timeout=POLL_INTERVAL)
            break
        except asyncio.TimeoutError:
            pass


def validate_config():
    errors = []
    if not WALLET_1_SEED:
        errors.append("WALLET_1_SEED is not set in .env")
    if not WALLET_2_SEED:
        errors.append("WALLET_2_SEED is not set in .env")
    if not MAIN_WALLET_SEED:
        errors.append("MAIN_WALLET_SEED is not set in .env")
    if not ENABLE_BSC and not ENABLE_SOLANA:
        errors.append("Both chains are disabled. Enable at least one (ENABLE_BSC / ENABLE_SOLANA)")
    return errors


def main():
    print(BANNER)

    errors = validate_config()
    if errors:
        for e in errors:
            logger.error(f"Config error: {e}")
        logger.error("Please configure .env file. See .env.example")
        sys.exit(1)

    enabled_chains = []
    bsc_wallets = None
    sol_wallets = None
    bsc_monitor = None
    sol_monitor = None
    bsc_sweeper = None
    sol_sweeper = None

    if ENABLE_BSC:
        from monitor import BSCMonitor
        from transfer import BSCSweeper

        main_bsc = derive_main_bsc_wallet()
        logger.info(f"[BSC] Main wallet (destination): {main_bsc['address']}")

        bsc_wallets = derive_monitored_bsc_wallets()
        logger.info(f"[BSC] Monitoring {len(bsc_wallets)} wallet(s):")
        for w in bsc_wallets:
            logger.info(f"  Wallet {w['index'] + 1}: {w['address']}")

        bsc_monitor = BSCMonitor()
        if bsc_monitor.is_connected():
            logger.info(f"{Fore.GREEN}[BSC] Connected to BNB Smart Chain{Style.RESET_ALL}")
            bsc_sweeper = BSCSweeper(
                main_wallet_address=main_bsc["address"],
                main_wallet_private_key=main_bsc["private_key"],
            )
            enabled_chains.append("BNB Smart Chain")
        else:
            logger.error("[BSC] Cannot connect to BNB Smart Chain RPC")
            bsc_monitor = None

    if ENABLE_SOLANA:
        from solana_monitor import SolanaMonitor
        from solana_transfer import SolanaSweeper

        main_sol = derive_main_solana_wallet()
        logger.info(f"[Solana] Main wallet (destination): {main_sol['address']}")

        sol_wallets = derive_monitored_solana_wallets()
        logger.info(f"[Solana] Monitoring {len(sol_wallets)} wallet(s):")
        for w in sol_wallets:
            logger.info(f"  Wallet {w['index'] + 1}: {w['address']}")

        sol_monitor = SolanaMonitor()
        if sol_monitor.is_connected():
            logger.info(f"{Fore.MAGENTA}[Solana] Connected to Solana{Style.RESET_ALL}")
            sol_sweeper = SolanaSweeper(
                main_wallet_address=main_sol["address"],
                main_wallet_keypair=main_sol["keypair"],
            )
            enabled_chains.append("Solana")
        else:
            logger.error("[Solana] Cannot connect to Solana RPC")
            sol_monitor = None

    if not enabled_chains:
        logger.error("No chains connected. Check RPC endpoints in .env")
        sys.exit(1)

    logger.info(f"Poll interval: {POLL_INTERVAL}s")

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info(
        f"{Fore.GREEN}Bot started! Monitoring wallets on: "
        f"{', '.join(enabled_chains)}{Style.RESET_ALL}"
    )

    asyncio.run(monitor_loop(
        bsc_wallets, sol_wallets,
        bsc_monitor, sol_monitor,
        bsc_sweeper, sol_sweeper,
    ))

    logger.info("Bot stopped.")
    total_txs = 0
    if bsc_sweeper:
        total_txs += len(bsc_sweeper.tx_history)
    if sol_sweeper:
        total_txs += len(sol_sweeper.tx_history)
    if total_txs:
        logger.info(f"Total transactions made: {total_txs}")


if __name__ == "__main__":
    main()
