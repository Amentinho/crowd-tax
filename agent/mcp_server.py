#!/usr/bin/env python3
"""MCP server (stdio, no dependencies) that gives an AI agent grounded
crowd-tax evidence.

Tools:
  check_before_chase  Crowd Tax + Déjà Vu in one answer (start here)
  check_wallet      what a wallet holds and what could stop it getting out
  assess_token      live check of a Solana token/pool address against the
                    trending list and the crowd-tax dataset
  crowd_tax_evidence  the measured effect, per horizon, with sample sizes
  sentinel_log      recent decisions of the autonomous sentinel and its scorecard

Add to Claude Code:
  claude mcp add crowd-tax -e COINGECKO_API_KEY=... -e COINGECKO_PLAN=pro -- python agent/mcp_server.py
"""

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
import evidence  # noqa: E402
import sentinel  # noqa: E402

TOOLS = [
    {"name": "assess_token",
     "description": "Check a Solana token or pool address. Reads live CoinGecko data, finds "
                    "whether it is on the Solana trending list, and compares it with what "
                    "happened to earlier trending pools versus matched control pools. Every "
                    "figure is tagged with its source; with too little data it abstains.",
     "inputSchema": {"type": "object", "required": ["address"],
                     "properties": {"address": {"type": "string",
                                                "description": "Solana token mint or pool address"}}}},
    {"name": "check_before_chase",
     "description": "One answer before buying a Solana token: combines the live Crowd Tax check "
                    "(is it trending, and what happened to earlier trending pools) with Déjà Vu "
                    "(what happened to past pools whose first days looked most similar). Returns "
                    "CAUTION, NO_RED_FLAGS or NO_EVIDENCE with the reasons and every source. "
                    "Says 'not enough evidence' instead of guessing; never gives buy advice.",
     "inputSchema": {"type": "object", "required": ["address"],
                     "properties": {"address": {"type": "string",
                                                "description": "Solana token mint or pool address"}}}},
    {"name": "check_wallet",
     "description": "Read-only check of what a Solana mainnet wallet holds and what could stop "
                    "it getting out: freeze and mint powers, holder concentration, whether it "
                    "still trades, and what a Jupiter quote would pay for it. Every token, 10 per call. Facts, never advice.",
     "inputSchema": {"type": "object", "required": ["address"],
                     "properties": {"address": {"type": "string",
                                                "description": "Solana wallet address"},
                                    "offset": {"type": "integer", "description":
                                               "next_offset of the previous answer, to see the rest"}}}},
    {"name": "crowd_tax_evidence",
     "description": "Measured difference between newly trending Solana pools and matched "
                    "control pools after 1h, 6h and 24h, with sample sizes and 95% intervals.",
     "inputSchema": {"type": "object", "properties": {
         "rank_bucket": {"type": "string", "enum": ["1-20", "21-60"]},
         "first_appearances_only": {"type": "boolean", "default": True}}}},
    {"name": "sentinel_log",
     "description": "Recent decisions of the autonomous sentinel (AVOID, MOMENTUM_OK, NEUTRAL, "
                    "ABSTAIN) with the evidence behind each, and its accuracy so far.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}},
]


def call_tool(name, args):
    if name == "assess_token":
        import assess
        return assess.assess(args["address"])
    if name == "check_before_chase":
        import check
        return check.check_before_chase(args["address"])
    if name == "check_wallet":
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from webapp import core, wallet
        return wallet.assess(core.valid_address(args["address"]), int(args.get("offset", 0)))
    if name == "crowd_tax_evidence":
        grades = evidence.load_grades()
        return {h: evidence.base_rate(grades, h, args.get("rank_bucket"),
                                      args.get("first_appearances_only", True))
                for h in evidence.HORIZON_SECONDS}
    if name == "sentinel_log":
        decisions = [d for d in sentinel.load_decisions() if not d.get("none")]
        decisions.sort(key=lambda d: d["decided_for"], reverse=True)
        return {"scorecard": sentinel.score(sentinel.load_decisions(), evidence.load_grades()),
                "recent": decisions[: int(args.get("limit", 10))]}
    raise ValueError("unknown tool %s" % name)


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"protocolVersion": msg["params"].get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "crowd-tax", "version": "1.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        p = msg["params"]
        try:
            out = call_tool(p["name"], p.get("arguments") or {})
            if isinstance(out, dict):
                out.setdefault("attribution", "Data provided by CoinGecko (https://www.coingecko.com) "
                                              "and GeckoTerminal (https://www.geckoterminal.com)")
            return {"content": [{"type": "text", "text": json.dumps(out, indent=1, default=str)}]}
        except Exception as e:  # reported to the agent, never swallowed silently
            return {"isError": True, "content": [{"type": "text", "text": "error: %s" % e}]}
    if method == "ping":
        return {}
    if mid is None:
        return None  # notification
    raise KeyError(method)


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        try:
            result = handle(msg)
            if result is not None and msg.get("id") is not None:
                print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            if msg.get("id") is not None:
                print(json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                                  "error": {"code": -32601, "message": "unsupported"}}), flush=True)


if __name__ == "__main__":
    main()
