import os
import json
from dotenv import load_dotenv

load_dotenv()

# Each wallet has its own seed phrase
WALLET_1_SEED = os.getenv("WALLET_1_SEED", "")
WALLET_2_SEED = os.getenv("WALLET_2_SEED", "")
MAIN_WALLET_SEED = os.getenv("MAIN_WALLET_SEED", "")

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "15"))
MIN_NATIVE_KEEP_BNB = float(os.getenv("MIN_NATIVE_KEEP_BNB", "0.0005"))
MIN_NATIVE_KEEP_SOL = float(os.getenv("MIN_NATIVE_KEEP_SOL", "0.005"))
GAS_PRICE_MULTIPLIER = float(os.getenv("GAS_PRICE_MULTIPLIER", "1.2"))

BSC_CONFIG = {
    "name": "BNB Smart Chain",
    "rpc": os.getenv("BSC_RPC", "https://bsc-dataseed1.binance.org"),
    "chain_id": 56,
    "symbol": "BNB",
    "explorer": "https://bscscan.com",
    "decimals": 18,
}

SOLANA_CONFIG = {
    "name": "Solana",
    "rpc": os.getenv("SOLANA_RPC", "https://api.mainnet-beta.solana.com"),
    "symbol": "SOL",
    "explorer": "https://solscan.io",
    "decimals": 9,
}

ENABLE_BSC = os.getenv("ENABLE_BSC", "true").lower() == "true"
ENABLE_SOLANA = os.getenv("ENABLE_SOLANA", "true").lower() == "true"


def load_token_list():
    token_file = os.path.join(os.path.dirname(__file__), "tokens.json")
    if os.path.exists(token_file):
        with open(token_file, "r") as f:
            return json.load(f)
    return {}


TOKENS = load_token_list()

ERC20_ABI = [
    {
        "constant": True,
        "inputs": [{"name": "_owner", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"name": "balance", "type": "uint256"}],
        "type": "function",
    },
    {
        "constant": False,
        "inputs": [
            {"name": "_to", "type": "address"},
            {"name": "_value", "type": "uint256"},
        ],
        "name": "transfer",
        "outputs": [{"name": "", "type": "bool"}],
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [],
        "name": "decimals",
        "outputs": [{"name": "", "type": "uint8"}],
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [],
        "name": "symbol",
        "outputs": [{"name": "", "type": "string"}],
        "type": "function",
    },
]
