# Wallet Monitor & Sweeper Bot

Multi-chain wallet monitoring bot for **BNB Smart Chain** and **Solana**. Derives wallets from a BIP39 seed phrase, watches them for incoming tokens, and automatically sweeps funds to your main wallet.

## Supported Chains

| Chain | Native Token | Token Standard | Derivation Path |
|-------|-------------|----------------|-----------------|
| BNB Smart Chain | BNB | BEP20 (ERC20) | m/44'/60'/0'/0/N |
| Solana | SOL | SPL Token | m/44'/501'/N'/0' |

## Features

- **Dual-chain**: Monitors both BNB Smart Chain and Solana from one seed phrase
- **Native tokens**: Auto-sweeps BNB and SOL
- **BEP20 tokens**: Sweeps USDT, USDC, BUSD, BTCB, and more on BSC
- **SPL tokens**: Sweeps USDT, USDC, BONK, JUP, and more on Solana
- **Auto-creates ATAs**: Automatically creates Associated Token Accounts on Solana when needed
- **Gas funding**: Optionally funds gas from main wallet for BEP20 transfers
- **Configurable**: Choose which chains, tokens, polling intervals, and accounts to monitor
- **Logging**: All activity logged to console and `monitor_bot.log`

## Setup

### 1. Install dependencies

```bash
cd Monitor_bot
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set:

| Variable | Required | Description |
|----------|----------|-------------|
| `SEED_PHRASE` | Yes | Your 12/24 word BIP39 mnemonic |
| `MAIN_WALLET_BSC` | If BSC enabled | BSC destination address (0x...) |
| `MAIN_WALLET_SOL` | If Solana enabled | Solana destination address (base58) |
| `MAIN_WALLET_KEY` | Optional | BSC main wallet private key for gas funding |
| `NUM_ACCOUNTS` | Optional | Number of derived wallets to monitor (default: 5) |
| `POLL_INTERVAL` | Optional | Seconds between scans (default: 15) |

### 3. Customize tokens (optional)

Edit `tokens.json` to add/remove tokens to monitor on each chain.

### 4. Run the bot

```bash
python main.py
```

### 5. Test wallet derivation

```bash
python wallet.py
```

## How It Works

### BNB Smart Chain
1. Derives EVM addresses from seed (BIP44 m/44'/60'/0'/0/N) - same addresses as MetaMask/Trust Wallet
2. Polls BNB balance + configured BEP20 token balances
3. Sweeps: sends (balance - gas - reserve) of BNB, and full balance of BEP20 tokens

### Solana
1. Derives Solana addresses from seed (BIP44 m/44'/501'/N'/0') - same addresses as Phantom wallet
2. Polls SOL balance + checks SPL token accounts
3. Sweeps: sends (balance - fee - reserve) of SOL, and full balance of SPL tokens
4. Automatically creates Associated Token Accounts on the main wallet if they don't exist

## Architecture

```
main.py              Entry point, async monitoring loop
config.py            Configuration and environment loading
wallet.py            Seed phrase -> wallet derivation (BSC + Solana)
monitor.py           BSC balance monitoring (BNB + BEP20)
transfer.py          BSC token sweeping
solana_monitor.py    Solana balance monitoring (SOL + SPL)
solana_transfer.py   Solana token sweeping
tokens.json          Token addresses to monitor per chain
```

## Security Notes

- **Never share your seed phrase or private keys**
- The `.env` file contains sensitive data - keep it secure
- Use private/paid RPC endpoints for production (public RPCs have rate limits)
- Solana public RPC has strict rate limits - consider using a paid provider (Helius, QuickNode, etc.)
- Test with small amounts first

## Stopping the Bot

Press `Ctrl+C` to gracefully shut down.
