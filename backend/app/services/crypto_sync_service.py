import asyncio
import base64
import math
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.crypto_address import CryptoAddress, SUPPORTED_CRYPTO_CHAINS
from app.models.investment import InvestmentHolding


# Address validation regexes
BTC_ADDRESS_RE = re.compile(r"^(bc1[a-z0-9]{6,87}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$")
EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
SOL_ADDRESS_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
XRPL_ADDRESS_RE = re.compile(r"^r[1-9A-HJ-NP-Za-km-z]{24,34}$")

EVM_CHAINS = ("ethereum", "polygon", "arbitrum", "optimism", "base", "hyperevm")
MULTICALL3_ADDRESS = "0xca11bde05977b3631167028862be2a173976ca11"
BALANCE_OF_SELECTOR = "70a08231"
AGGREGATE3_SELECTOR = "82ad56cb"

SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
SOLANA_STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"
SOLANA_STAKE_WITHDRAWER_OFFSET = 44

XRPL_RPC_URL = "https://xrplcluster.com/"
HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"

EVM_RPC_URLS: Dict[str, List[str]] = {
    "ethereum": [
        "https://ethereum-rpc.publicnode.com",
        "https://eth.drpc.org",
        "https://1rpc.io/eth",
        "https://eth.llamarpc.com",
    ],
    "polygon": [
        "https://polygon-bor-rpc.publicnode.com",
        "https://polygon.drpc.org",
        "https://1rpc.io/matic",
        "https://polygon-rpc.com",
        "https://polygon.llamarpc.com",
    ],
    "arbitrum": [
        "https://arbitrum-one-rpc.publicnode.com",
        "https://arbitrum.drpc.org",
        "https://1rpc.io/arb",
        "https://arb1.arbitrum.io/rpc",
        "https://arbitrum.llamarpc.com",
    ],
    "optimism": [
        "https://optimism-rpc.publicnode.com",
        "https://optimism.drpc.org",
        "https://1rpc.io/op",
        "https://mainnet.optimism.io",
        "https://optimism.llamarpc.com",
    ],
    "base": [
        "https://base-rpc.publicnode.com",
        "https://base.drpc.org",
        "https://1rpc.io/base",
        "https://mainnet.base.org",
        "https://base.llamarpc.com",
    ],
    "hyperevm": [
        "https://rpc.hyperliquid.xyz/evm",
        "https://hyperliquid.drpc.org",
    ],
}

EVM_NATIVE: Dict[str, Dict[str, str]] = {
    "ethereum": {"symbol": "ETH", "name": "Ether", "coin_id": "ethereum"},
    "polygon": {"symbol": "MATIC", "name": "Polygon", "coin_id": "matic-network"},
    "arbitrum": {"symbol": "ETH", "name": "Ether", "coin_id": "ethereum"},
    "optimism": {"symbol": "ETH", "name": "Ether", "coin_id": "ethereum"},
    "base": {"symbol": "ETH", "name": "Ether", "coin_id": "ethereum"},
    "hyperevm": {"symbol": "HYPE", "name": "Hyperliquid", "coin_id": "hyperliquid"},
}

EVM_TOKENS: Dict[str, List[Dict[str, Any]]] = {
    "ethereum": [
        {"symbol": "USDC", "name": "USD Coin", "contract": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "decimals": 6, "coin_id": "usd-coin"},
        {"symbol": "USDT", "name": "Tether", "contract": "0xdAC17F958D2ee523a2206206994597C13D831ec7", "decimals": 6, "coin_id": "tether"},
        {"symbol": "DAI", "name": "Dai", "contract": "0x6B175474E89094C44Da98b954EedeAC495271d0F", "decimals": 18, "coin_id": "dai"},
        {"symbol": "WBTC", "name": "Wrapped Bitcoin", "contract": "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599", "decimals": 8, "coin_id": "wrapped-bitcoin"},
        {"symbol": "WETH", "name": "Wrapped Ether", "contract": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "decimals": 18, "coin_id": "weth"},
        {"symbol": "stETH", "name": "Lido Staked Ether", "contract": "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84", "decimals": 18, "coin_id": "staked-ether"},
        {"symbol": "wstETH", "name": "Wrapped stETH", "contract": "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0", "decimals": 18, "coin_id": "wrapped-steth"},
        {"symbol": "LINK", "name": "Chainlink", "contract": "0x514910771AF9Ca656af840dff83E8264EcF986CA", "decimals": 18, "coin_id": "chainlink"},
        {"symbol": "UNI", "name": "Uniswap", "contract": "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984", "decimals": 18, "coin_id": "uniswap"},
        {"symbol": "AAVE", "name": "Aave", "contract": "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9", "decimals": 18, "coin_id": "aave"},
    ],
    "polygon": [
        {"symbol": "USDC", "name": "USD Coin", "contract": "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", "decimals": 6, "coin_id": "usd-coin"},
        {"symbol": "USDT", "name": "Tether", "contract": "0xc2132D05D31c914a87C6611C10748AEb04B58e8F", "decimals": 6, "coin_id": "tether"},
        {"symbol": "WETH", "name": "Wrapped Ether", "contract": "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", "decimals": 18, "coin_id": "weth"},
        {"symbol": "WBTC", "name": "Wrapped Bitcoin", "contract": "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6", "decimals": 8, "coin_id": "wrapped-bitcoin"},
    ],
    "arbitrum": [
        {"symbol": "USDC", "name": "USD Coin", "contract": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", "decimals": 6, "coin_id": "usd-coin"},
        {"symbol": "USDT", "name": "Tether", "contract": "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9", "decimals": 6, "coin_id": "tether"},
        {"symbol": "WBTC", "name": "Wrapped Bitcoin", "contract": "0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f", "decimals": 8, "coin_id": "wrapped-bitcoin"},
        {"symbol": "ARB", "name": "Arbitrum", "contract": "0x912CE59144191C1204E64559FE8253a0e49E6548", "decimals": 18, "coin_id": "arbitrum"},
    ],
    "optimism": [
        {"symbol": "USDC", "name": "USD Coin", "contract": "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", "decimals": 6, "coin_id": "usd-coin"},
        {"symbol": "USDT", "name": "Tether", "contract": "0x94b008aA00579c1307B0EF2c499aD98a8ce58e58", "decimals": 6, "coin_id": "tether"},
        {"symbol": "OP", "name": "Optimism", "contract": "0x4200000000000000000000000000000000000042", "decimals": 18, "coin_id": "optimism"},
    ],
    "base": [
        {"symbol": "USDC", "name": "USD Coin", "contract": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "decimals": 6, "coin_id": "usd-coin"},
        {"symbol": "WETH", "name": "Wrapped Ether", "contract": "0x4200000000000000000000000000000000000006", "decimals": 18, "coin_id": "weth"},
        {"symbol": "cbBTC", "name": "Coinbase Wrapped BTC", "contract": "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "decimals": 8, "coin_id": "coinbase-wrapped-btc"},
    ],
    "hyperevm": [
        {"symbol": "WHYPE", "name": "Wrapped HYPE", "contract": "0x5555555555555555555555555555555555555555", "decimals": 18, "coin_id": "hyperliquid"},
    ],
}

HYPERLIQUID_COIN_HINTS: Dict[str, str] = {
    "HYPE": "hyperliquid",
    "USDC": "usd-coin",
    "USDT": "tether",
    "USDT0": "tether",
    "USDE": "ethena-usde",
    "ETH": "ethereum",
    "UETH": "ethereum",
    "BTC": "bitcoin",
    "UBTC": "bitcoin",
    "SOL": "solana",
    "USOL": "solana",
}

NATIVE_RENDER_SYMBOLS = {"ETH", "BTC", "XRP", "SOL", "MATIC", "HYPE"}

_last_good_rpc_idx: Dict[str, int] = {}
_price_cache: Dict[str, Tuple[float, float]] = {}  # coin_id -> (eur_price, fetched_at_ts)
PRICE_CACHE_TTL_SECONDS = 120.0


@dataclass
class ChainAssetBalance:
    symbol: str
    name: str
    amount: float
    coin_id: Optional[str] = None
    contract_address: Optional[str] = None
    value_eur: Optional[float] = None


@dataclass
class ChainSyncResult:
    native: ChainAssetBalance
    tokens: List[ChainAssetBalance] = field(default_factory=list)


def validate_crypto_address(chain: str, address: str) -> None:
    """Validate address syntax for the specified blockchain."""
    c = (chain or "").lower().strip()
    addr = (address or "").strip()
    if c not in SUPPORTED_CRYPTO_CHAINS:
        raise ValueError(f"Unsupported chain: {chain}")
    if c == "bitcoin" and not BTC_ADDRESS_RE.match(addr):
        raise ValueError(f"Invalid Bitcoin address: {addr}")
    elif c in EVM_CHAINS and not EVM_ADDRESS_RE.match(addr):
        raise ValueError(f"Invalid EVM address: {addr}")
    elif c == "solana" and not SOL_ADDRESS_RE.match(addr):
        raise ValueError(f"Invalid Solana address: {addr}")
    elif c == "xrpl" and not XRPL_ADDRESS_RE.match(addr):
        raise ValueError(f"Invalid XRPL address: {addr}")


# ----- ABI helpers for Multicall3.aggregate3 -----

def _strip_hex(hex_str: str) -> str:
    return hex_str[2:] if hex_str.startswith("0x") or hex_str.startswith("0X") else hex_str


def _pad_left(hex_str: str, byte_len: int = 32) -> str:
    return _strip_hex(hex_str).rjust(byte_len * 2, "0")


def _pad_right(hex_str: str, byte_len: int) -> str:
    return _strip_hex(hex_str).ljust(byte_len * 2, "0")


def encode_balance_of_calldata(holder: str) -> str:
    return BALANCE_OF_SELECTOR + _pad_left(holder.lower())


def encode_aggregate3_calls(calls: List[Tuple[str, bool, str]]) -> str:
    """Encode Multicall3.aggregate3((address,bool,bytes)[]) calldata."""
    tuples: List[str] = []
    for target, allow_failure, call_data in calls:
        call_bytes = _strip_hex(call_data)
        byte_len = len(call_bytes) // 2
        padded_len = max(32, math.ceil(byte_len / 32) * 32) if byte_len > 0 else 0
        padded_bytes = _pad_right(call_bytes, padded_len) if padded_len > 0 else ""
        encoded_tuple = (
            _pad_left(target.lower())
            + _pad_left("1" if allow_failure else "0")
            + _pad_left("60")
            + _pad_left(format(byte_len, "x"))
            + padded_bytes
        )
        tuples.append(encoded_tuple)

    header_len = len(calls) * 32
    offsets: List[str] = []
    cursor = header_len
    for t in tuples:
        offsets.append(_pad_left(format(cursor, "x")))
        cursor += len(t) // 2

    array_body = "".join(offsets) + "".join(tuples)
    array_with_len = _pad_left(format(len(calls), "x")) + array_body
    outer_offset = _pad_left("20")
    return "0x" + AGGREGATE3_SELECTOR + outer_offset + array_with_len


def decode_aggregate3_results(hex_input: str) -> List[Tuple[bool, str]]:
    """Decode Multicall3.aggregate3 (bool,bytes)[] return data."""
    hex_str = _strip_hex(hex_input)
    if len(hex_str) < 128:
        return []

    def word(i: int) -> str:
        return hex_str[i * 64 : (i + 1) * 64]

    def word_int(w: str) -> int:
        return int(w, 16) if w else 0

    array_len = word_int(word(1))
    offsets = [word_int(word(2 + i)) for i in range(array_len)]

    results: List[Tuple[bool, str]] = []
    for offset in offsets:
        tuple_start_byte = 64 + offset
        tuple_start_word = tuple_start_byte // 32
        success = word_int(word(tuple_start_word)) == 1
        bytes_offset = word_int(word(tuple_start_word + 1))
        bytes_abs_byte = tuple_start_byte + bytes_offset
        bytes_len_word = bytes_abs_byte // 32
        byte_len = word_int(word(bytes_len_word))
        data_start_char = (bytes_len_word + 1) * 64
        return_data = hex_str[data_start_char : data_start_char + byte_len * 2]
        results.append((success, return_data))
    return results


# ----- Chain Fetchers -----

async def fetch_btc_balances(address: str, client: httpx.AsyncClient) -> ChainSyncResult:
    validate_crypto_address("bitcoin", address)
    url = f"https://mempool.space/api/address/{address}"
    resp = await client.get(url, timeout=25.0)
    resp.raise_for_status()
    data = resp.json()
    stats = data.get("chain_stats", {})
    sats = int(stats.get("funded_txo_sum", 0)) - int(stats.get("spent_txo_sum", 0))
    return ChainSyncResult(
        native=ChainAssetBalance(symbol="BTC", name="Bitcoin", amount=sats / 1e8, coin_id="bitcoin"),
        tokens=[],
    )


async def _evm_rpc_call(
    chain: str,
    method: str,
    params: List[Any],
    client: httpx.AsyncClient,
) -> Any:
    urls = EVM_RPC_URLS[chain]
    start = _last_good_rpc_idx.get(chain, 0)
    ordered = urls[start:] + urls[:start]
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}

    last_err = "no provider"
    for url in ordered:
        try:
            resp = await client.post(url, json=payload, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            if "error" in data and data["error"]:
                last_err = f"{url} -> {data['error'].get('message', data['error'])}"
                continue
            if "result" not in data:
                last_err = f"{url} -> missing result"
                continue
            _last_good_rpc_idx[chain] = urls.index(url)
            return data["result"]
        except Exception as exc:
            last_err = f"{url} -> {exc}"
    raise RuntimeError(f"[{chain}] RPC {method} failed on all providers: {last_err}")


async def fetch_evm_chain_balances(
    chain: str,
    address: str,
    client: httpx.AsyncClient,
) -> ChainSyncResult:
    validate_crypto_address(chain, address)
    native_meta = EVM_NATIVE[chain]

    hex_bal = await _evm_rpc_call(chain, "eth_getBalance", [address.lower(), "latest"], client)
    wei = int(_strip_hex(hex_bal) or "0", 16)
    native = ChainAssetBalance(
        symbol=native_meta["symbol"],
        name=native_meta["name"],
        amount=wei / 1e18,
        coin_id=native_meta["coin_id"],
    )

    tokens_cfg = EVM_TOKENS.get(chain, [])
    tokens: List[ChainAssetBalance] = []
    if tokens_cfg:
        calls = [
            (t["contract"], True, encode_balance_of_calldata(address))
            for t in tokens_cfg
        ]
        calldata = encode_aggregate3_calls(calls)
        raw_res = await _evm_rpc_call(
            chain,
            "eth_call",
            [{"to": MULTICALL3_ADDRESS, "data": calldata}, "latest"],
            client,
        )
        decoded = decode_aggregate3_results(raw_res)
        for idx, (ok, ret_hex) in enumerate(decoded):
            if not ok or not ret_hex or idx >= len(tokens_cfg):
                continue
            raw_amount = int(ret_hex, 16)
            if raw_amount == 0:
                continue
            tok = tokens_cfg[idx]
            tokens.append(
                ChainAssetBalance(
                    symbol=tok["symbol"],
                    name=tok["name"],
                    amount=raw_amount / (10 ** tok["decimals"]),
                    coin_id=tok["coin_id"],
                    contract_address=tok["contract"],
                )
            )

    return ChainSyncResult(native=native, tokens=tokens)


async def fetch_hyperliquid_balances(
    address: str,
    client: httpx.AsyncClient,
) -> List[ChainAssetBalance]:
    user = address.lower()
    spot_task = client.post(
        HYPERLIQUID_INFO_URL,
        json={"type": "spotClearinghouseState", "user": user},
        timeout=15.0,
    )
    perps_task = client.post(
        HYPERLIQUID_INFO_URL,
        json={"type": "clearinghouseState", "user": user},
        timeout=15.0,
    )
    spot_res, perps_res = await asyncio.gather(spot_task, perps_task, return_exceptions=True)

    out: List[ChainAssetBalance] = []
    if isinstance(spot_res, httpx.Response) and spot_res.status_code == 200:
        data = spot_res.json()
        for b in data.get("balances", []) or []:
            try:
                total = float(b.get("total", 0))
            except (TypeError, ValueError):
                continue
            if total <= 0:
                continue
            coin = str(b.get("coin", "")).strip()
            if not coin:
                continue
            out.append(
                ChainAssetBalance(
                    symbol=coin,
                    name=f"{coin} (Hyperliquid Spot)",
                    amount=total,
                    coin_id=HYPERLIQUID_COIN_HINTS.get(coin.upper()),
                )
            )

    if isinstance(perps_res, httpx.Response) and perps_res.status_code == 200:
        data = perps_res.json()
        try:
            eq = float((data.get("marginSummary") or {}).get("accountValue", 0) or 0)
        except (TypeError, ValueError):
            eq = 0.0
        if eq > 0:
            out.append(
                ChainAssetBalance(
                    symbol="USDC",
                    name="Hyperliquid Perps Equity",
                    amount=eq,
                    coin_id="usd-coin",
                )
            )

    return out


async def fetch_zerion_balances(
    address: str,
    client: httpx.AsyncClient,
) -> ChainSyncResult:
    validate_crypto_address("ethereum", address)
    api_key = settings.ZERION_API_KEY
    if not api_key:
        raise RuntimeError("ZERION_API_KEY is not configured")

    encoded = base64.b64encode(f"{api_key}:".encode("utf-8")).decode("ascii")
    url = f"https://api.zerion.io/v1/wallets/{address.lower()}/positions/"
    params = {
        "filter[positions]": "no_filter",
        "currency": "eur",
        "page[size]": "100",
    }

    zerion_task = client.get(
        url,
        params=params,
        headers={"Authorization": f"Basic {encoded}", "Accept": "application/json"},
        timeout=30.0,
    )
    hl_task = fetch_hyperliquid_balances(address, client)
    z_resp, hl_balances = await asyncio.gather(zerion_task, hl_task, return_exceptions=True)

    if isinstance(z_resp, Exception):
        raise RuntimeError(f"[zerion] {z_resp}")
    z_resp.raise_for_status()
    positions = z_resp.json().get("data", []) or []

    aggregated: Dict[str, ChainAssetBalance] = {}
    for pos in positions:
        attrs = pos.get("attributes") or {}
        has_protocol = bool(attrs.get("protocol") or (attrs.get("application_metadata") or {}).get("name"))
        # Prevent double-counting Aave/Compound deposits vs wallet aTokens/cTokens
        if attrs.get("position_type") == "deposit" and has_protocol:
            continue

        fungible = attrs.get("fungible_info") or {}
        sym_raw = str(fungible.get("symbol") or "").strip()
        if not sym_raw:
            continue
        sym_key = sym_raw.upper()

        try:
            qty = float((attrs.get("quantity") or {}).get("numeric", 0) or 0)
        except (TypeError, ValueError):
            qty = 0.0
        val_raw = attrs.get("value")
        val_eur = float(val_raw) if isinstance(val_raw, (int, float)) else None

        if qty == 0 and (val_eur is None or val_eur == 0):
            continue

        existing = aggregated.get(sym_key)
        if existing:
            existing.amount += qty
            if val_eur is not None:
                existing.value_eur = (existing.value_eur or 0.0) + val_eur
        else:
            aggregated[sym_key] = ChainAssetBalance(
                symbol=sym_raw,
                name=str(fungible.get("name") or sym_raw),
                amount=qty,
                value_eur=val_eur,
            )

    if isinstance(hl_balances, list):
        for hl in hl_balances:
            sym_key = hl.symbol.upper()
            if sym_key in aggregated:
                aggregated[sym_key].amount += hl.amount
            else:
                aggregated[sym_key] = hl

    coingecko_hints = {
        "ETH": "ethereum",
        "MATIC": "matic-network",
        "POL": "polygon-ecosystem-token",
        "HYPE": "hyperliquid",
        "BNB": "binancecoin",
        "AVAX": "avalanche-2",
    }
    for key, item in aggregated.items():
        if not item.coin_id and key in coingecko_hints:
            item.coin_id = coingecko_hints[key]

    eth = aggregated.pop(
        "ETH",
        ChainAssetBalance(symbol="ETH", name="Ether", amount=0.0, coin_id="ethereum"),
    )
    return ChainSyncResult(native=eth, tokens=list(aggregated.values()))


async def fetch_evm_multi_balances(
    address: str,
    client: httpx.AsyncClient,
) -> ChainSyncResult:
    """Fan out a 0x address across all 6 EVM chains plus Hyperliquid L1."""
    validate_crypto_address("ethereum", address)
    chain_tasks = [fetch_evm_chain_balances(c, address, client) for c in EVM_CHAINS]
    results = await asyncio.gather(*chain_tasks, fetch_hyperliquid_balances(address, client), return_exceptions=True)

    all_assets: List[ChainAssetBalance] = []
    failures: List[str] = []
    for idx, res in enumerate(results[:-1]):
        if isinstance(res, ChainSyncResult):
            all_assets.append(res.native)
            all_assets.extend(res.tokens)
        else:
            failures.append(f"{EVM_CHAINS[idx]}: {res}")

    hl_res = results[-1]
    if isinstance(hl_res, list):
        all_assets.extend(hl_res)

    if not all_assets:
        raise RuntimeError(f"[evm] all chains failed: {' | '.join(failures)}")

    agg: Dict[str, ChainAssetBalance] = {}
    for item in all_assets:
        if item.amount == 0:
            continue
        key = item.symbol.upper()
        if key in agg:
            agg[key].amount += item.amount
        else:
            agg[key] = ChainAssetBalance(
                symbol=item.symbol,
                name=item.name,
                amount=item.amount,
                coin_id=item.coin_id,
                contract_address=None,
                value_eur=item.value_eur,
            )

    eth = agg.pop(
        "ETH",
        ChainAssetBalance(symbol="ETH", name="Ether", amount=0.0, coin_id="ethereum"),
    )
    return ChainSyncResult(native=eth, tokens=list(agg.values()))


async def fetch_solana_balances(address: str, client: httpx.AsyncClient) -> ChainSyncResult:
    validate_crypto_address("solana", address)
    bal_task = client.post(
        SOLANA_RPC_URL,
        json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [address]},
        timeout=25.0,
    )
    stake_task = client.post(
        SOLANA_RPC_URL,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "getProgramAccounts",
            "params": [
                SOLANA_STAKE_PROGRAM,
                {
                    "encoding": "jsonParsed",
                    "filters": [
                        {"dataSize": 200},
                        {"memcmp": {"offset": SOLANA_STAKE_WITHDRAWER_OFFSET, "bytes": address}},
                    ],
                },
            ],
        },
        timeout=25.0,
    )
    bal_resp, stake_resp = await asyncio.gather(bal_task, stake_task, return_exceptions=True)

    if isinstance(bal_resp, Exception):
        raise RuntimeError(f"[solana] getBalance failed: {bal_resp}")
    bal_resp.raise_for_status()
    bal_json = bal_resp.json()
    if bal_json.get("error"):
        raise RuntimeError(f"[solana] RPC error: {bal_json['error']}")
    liquid_sol = float((bal_json.get("result") or {}).get("value", 0)) / 1e9

    staked_sol = 0.0
    if isinstance(stake_resp, httpx.Response) and stake_resp.status_code == 200:
        stake_json = stake_resp.json()
        accounts = stake_json.get("result") or []
        lamports = 0
        for acc in accounts:
            account_obj = acc.get("account") or {}
            parsed_info = ((account_obj.get("data") or {}).get("parsed") or {}).get("info") or {}
            reserve = int((parsed_info.get("meta") or {}).get("rentExemptReserve", 0) or 0)
            lamports += max(0, int(account_obj.get("lamports", 0)) - reserve)
        staked_sol = lamports / 1e9

    tokens: List[ChainAssetBalance] = []
    if staked_sol > 0:
        tokens.append(
            ChainAssetBalance(
                symbol="SOL.STK",
                name="Solana (Staked)",
                amount=staked_sol,
                coin_id="solana",
            )
        )

    return ChainSyncResult(
        native=ChainAssetBalance(symbol="SOL", name="Solana", amount=liquid_sol, coin_id="solana"),
        tokens=tokens,
    )


async def fetch_xrpl_balances(address: str, client: httpx.AsyncClient) -> ChainSyncResult:
    validate_crypto_address("xrpl", address)
    resp = await client.post(
        XRPL_RPC_URL,
        json={"method": "account_info", "params": [{"account": address, "ledger_index": "current"}]},
        timeout=25.0,
    )
    resp.raise_for_status()
    result = resp.json().get("result") or {}
    if result.get("error") == "actNotFound":
        return ChainSyncResult(
            native=ChainAssetBalance(symbol="XRP", name="XRP", amount=0.0, coin_id="ripple"),
            tokens=[],
        )
    if result.get("error"):
        raise RuntimeError(f"[xrpl] {result.get('error_message') or result.get('error')}")

    drops = (result.get("account_data") or {}).get("Balance")
    if drops is None:
        raise RuntimeError(f"[xrpl] missing Balance for {address}")

    return ChainSyncResult(
        native=ChainAssetBalance(symbol="XRP", name="XRP", amount=int(drops) / 1_000_000, coin_id="ripple"),
        tokens=[],
    )


async def fetch_coingecko_eur_prices(
    coin_ids: List[str],
    client: httpx.AsyncClient,
) -> Dict[str, float]:
    """Fetch EUR prices from CoinGecko with a short in-memory cache."""
    now = time.time()
    out: Dict[str, float] = {}
    missing: List[str] = []

    for cid in sorted(set(c for c in coin_ids if c)):
        cached = _price_cache.get(cid)
        if cached and (now - cached[1]) < PRICE_CACHE_TTL_SECONDS:
            out[cid] = cached[0]
        else:
            missing.append(cid)

    if not missing:
        return out

    try:
        resp = await client.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": ",".join(missing), "vs_currencies": "eur"},
            timeout=15.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            for cid in missing:
                price = (data.get(cid) or {}).get("eur")
                if isinstance(price, (int, float)):
                    out[cid] = float(price)
                    _price_cache[cid] = (float(price), now)
    except Exception as exc:
        print(f"[CryptoSync] CoinGecko price warning: {exc}")

    return out


async def fetch_balances_for_chain(
    chain: str,
    address: str,
    client: httpx.AsyncClient,
) -> ChainSyncResult:
    c = chain.lower().strip()
    if c == "bitcoin":
        return await fetch_btc_balances(address, client)
    if c == "solana":
        return await fetch_solana_balances(address, client)
    if c == "xrpl":
        return await fetch_xrpl_balances(address, client)
    if c == "ethereum":
        if settings.ZERION_API_KEY:
            return await fetch_zerion_balances(address, client)
        return await fetch_evm_multi_balances(address, client)
    if c in EVM_CHAINS:
        return await fetch_evm_chain_balances(c, address, client)
    raise ValueError(f"Unsupported chain: {chain}")


def _upsert_address_holdings(
    db: Session,
    addr: CryptoAddress,
    result: ChainSyncResult,
    eur_prices: Dict[str, float],
) -> int:
    """Upsert synced holdings scoped strictly to crypto_address_id; manual holdings stay untouched."""
    all_assets = [result.native, *result.tokens]
    existing = (
        db.query(InvestmentHolding)
        .filter(
            InvestmentHolding.user_id == addr.user_id,
            InvestmentHolding.crypto_address_id == addr.id,
        )
        .all()
    )
    existing_by_sym = {h.symbol.upper(): h for h in existing}
    seen_symbols = set()
    upserted = 0

    for asset in all_assets:
        sym = asset.symbol.upper()
        has_auth_val = asset.value_eur is not None and asset.value_eur > 0
        if asset.amount == 0 and not has_auth_val and sym not in NATIVE_RENDER_SYMBOLS:
            continue

        seen_symbols.add(sym)
        unit_price = eur_prices.get(asset.coin_id or "", 0.0)
        if unit_price == 0.0 and has_auth_val and asset.amount > 0:
            unit_price = float(asset.value_eur) / asset.amount

        matched = existing_by_sym.get(sym)
        if matched:
            matched.quantity = float(asset.amount)
            matched.name = asset.name
            matched.symbol = asset.symbol
            matched.coin_id = asset.coin_id or matched.coin_id
            matched.contract_address = asset.contract_address
            matched.authoritative_value_eur = asset.value_eur
            if unit_price > 0:
                matched.current_price = round(unit_price, 6)
            matched.updated_at = datetime.utcnow()
        else:
            holding = InvestmentHolding(
                id=f"inv_{uuid.uuid4().hex[:12]}",
                user_id=addr.user_id,
                symbol=asset.symbol,
                name=asset.name,
                asset_type="crypto",
                quantity=float(asset.amount),
                buy_price=round(unit_price, 6) if unit_price > 0 else 0.0,
                current_price=round(unit_price, 6) if unit_price > 0 else 0.0,
                currency="EUR",
                sector=addr.chain,
                crypto_address_id=addr.id,
                contract_address=asset.contract_address,
                coin_id=asset.coin_id or sym.lower(),
                authoritative_value_eur=asset.value_eur,
            )
            db.add(holding)
        upserted += 1

    # Remove stale synced symbols no longer present on-chain
    for h in existing:
        if h.symbol.upper() not in seen_symbols:
            db.delete(h)

    addr.last_synced_at = datetime.utcnow()
    addr.updated_at = datetime.utcnow()
    db.commit()
    return upserted


async def sync_crypto_address(db: Session, addr: CryptoAddress) -> Dict[str, Any]:
    """Synchronize a single on-chain wallet address."""
    async with httpx.AsyncClient() as client:
        try:
            result = await fetch_balances_for_chain(addr.chain, addr.address, client)
            coin_ids = [
                a.coin_id for a in [result.native, *result.tokens] if a.coin_id
            ]
            eur_prices = await fetch_coingecko_eur_prices(coin_ids, client)
            upserted = _upsert_address_holdings(db, addr, result, eur_prices)
            return {
                "address_id": addr.id,
                "chain": addr.chain,
                "address": addr.address,
                "holdings_upserted": upserted,
                "error": None,
            }
        except Exception as exc:
            return {
                "address_id": addr.id,
                "chain": addr.chain,
                "address": addr.address,
                "holdings_upserted": 0,
                "error": str(exc),
            }


async def sync_all_user_crypto_addresses(db: Session, user_id: str) -> Dict[str, Any]:
    """Sequentially synchronize all crypto addresses for a user (gentle on public RPCs)."""
    addresses = db.query(CryptoAddress).filter(CryptoAddress.user_id == user_id).all()
    synced = 0
    total_holdings = 0
    errors: List[Dict[str, Any]] = []

    for idx, addr in enumerate(addresses):
        res = await sync_crypto_address(db, addr)
        if res["error"]:
            errors.append(res)
        else:
            synced += 1
            total_holdings += res["holdings_upserted"]
        if idx < len(addresses) - 1:
            await asyncio.sleep(0.4)

    return {
        "addresses_synced": synced,
        "total_addresses": len(addresses),
        "holdings_upserted": total_holdings,
        "errors": errors,
    }
