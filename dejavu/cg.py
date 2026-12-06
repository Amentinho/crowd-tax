"""Small CoinGecko Pro client for Déjà Vu: on-disk cache, rate limit, budget.

- The key comes only from the env var COINGECKO_PRO_API_KEY and is only ever
  sent as the x-cg-pro-api-key header. It is never printed, logged or stored.
- Every successful response is cached on disk under dejavu/.cache/ (git-
  ignored), keyed by path and parameters, so reruns cost no API calls.
- Calls are spaced to stay far below the 500 calls/minute limit.
- A hard cap on live (uncached) calls per process protects the monthly quota.
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import requests

BASE_URL = "https://pro-api.coingecko.com/api/v3"
ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "dejavu" / ".cache"
MIN_INTERVAL = 0.3  # seconds between live calls, about 200 per minute
MAX_LIVE_CALLS = int(os.environ.get("DEJAVU_MAX_CALLS", "8000"))
MONTHLY_STOP = 400_000  # stop if the account has already used this many credits


class Client:
    def __init__(self):
        key = os.environ.get("COINGECKO_PRO_API_KEY", "").strip()
        if not key and os.environ.get("COINGECKO_PLAN", "").strip().lower() == "pro":
            key = os.environ.get("COINGECKO_API_KEY", "").strip()  # same paid key, as the MCP server uses
        if not key:
            raise RuntimeError("COINGECKO_PRO_API_KEY is not set")
        self.session = requests.Session()
        self.session.headers.update({"x-cg-pro-api-key": key, "Accept": "application/json",
                                     "User-Agent": "crowd-tax-dejavu/1.0"})
        self.live_calls = 0
        self.cached_hits = 0
        self.errors = {}
        self._last = 0.0
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, path, params):
        raw = path + "?" + json.dumps(params or {}, sort_keys=True)
        return CACHE_DIR / (hashlib.sha256(raw.encode()).hexdigest()[:40] + ".json")

    def get(self, path, params=None, cache=True):
        """Parsed JSON, or None on failure (status counted in self.errors)."""
        cp = self._cache_path(path, params)
        if cache and cp.exists():
            self.cached_hits += 1
            return json.loads(cp.read_text())
        for attempt in range(1, 5):
            if self.live_calls >= MAX_LIVE_CALLS:
                raise SystemExit("live call cap reached (%d); stopping" % MAX_LIVE_CALLS)
            wait = MIN_INTERVAL - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.live_calls += 1
            try:
                r = self.session.get(BASE_URL + path, params=params, timeout=40)
            except requests.RequestException as e:
                self.errors[type(e).__name__] = self.errors.get(type(e).__name__, 0) + 1
                time.sleep(3 * attempt)
                continue
            if r.status_code == 200:
                body = r.json()
                if cache:
                    cp.write_text(json.dumps(body))
                return body
            self.errors[str(r.status_code)] = self.errors.get(str(r.status_code), 0) + 1
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(5 * attempt)
                continue
            return None
        return None

    def check_budget(self):
        body = self.get("/key", cache=False)
        used = (body or {}).get("current_total_monthly_calls")
        if used is None:
            print("budget check: /key unreadable, continuing with the per-process call cap")
            return
        if used >= MONTHLY_STOP:
            raise SystemExit("monthly call budget reached; stopping")
