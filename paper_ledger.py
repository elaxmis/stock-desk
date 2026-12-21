"""Persistent paper-trade ledger storage and date/accounting helpers (display only).

Shared by US Paper Trade (paper_trade.py) and India Paper Trade (india_paper_trade.py)
so open positions retain their locked entry date, entry price, entry FX, share count,
cost basis, stop, and target across runs, while mark-to-market P&L, realized P&L,
cash balance, and closed trade history persist cleanly between Stock Desk runs.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import tempfile
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
HEL = ZoneInfo("Europe/Helsinki")

US_LEDGER_REL = os.path.join("data", "paper_trade_us.json")
IN_LEDGER_REL = os.path.join("data", "paper_trade_in.json")


def today_hel() -> str:
    return dt.datetime.now(HEL).strftime("%Y-%m-%d")


def normalize_date(raw: Any, fallback: str | None = None) -> str:
    """Return a valid YYYY-MM-DD date string."""
    if isinstance(raw, str):
        s = raw.strip()[:10]
        try:
            dt.date.fromisoformat(s)
            return s
        except ValueError:
            pass
    if fallback:
        try:
            dt.date.fromisoformat(fallback[:10])
            return fallback[:10]
        except ValueError:
            pass
    return today_hel()


def days_held(entry_date: str | None, as_of_date: str | None) -> int:
    """Calendar days between entry_date and as_of_date (clamped >= 0)."""
    try:
        d0 = dt.date.fromisoformat(str(entry_date or "")[:10])
        d1 = dt.date.fromisoformat(str(as_of_date or "")[:10])
        return max(0, (d1 - d0).days)
    except Exception:
        return 0


def new_ledger(
    market: str,
    currency: str,
    starting_budget_eur: float,
    inception_date: str,
    inception_fx: float,
) -> dict[str, Any]:
    """Create a fresh empty paper-trade ledger."""
    return {
        "schema_version": SCHEMA_VERSION,
        "market": market,
        "currency": currency,
        "starting_budget_eur": round(float(starting_budget_eur), 2),
        "inception_date": normalize_date(inception_date),
        "inception_fx": round(float(inception_fx), 4),
        "cash_eur": round(float(starting_budget_eur), 2),
        "realized_pnl_eur": 0.0,
        "realized_pnl_native": 0.0,
        "last_updated": dt.datetime.now(HEL).strftime("%Y-%m-%d %H:%M %Z"),
        "last_data_date": normalize_date(inception_date),
        "run_count": 0,
        "open_positions": [],
        "closed_trades": [],
    }


def _is_valid_ledger(obj: Any, expected_market: str | None = None) -> bool:
    if not isinstance(obj, dict):
        return False
    if not isinstance(obj.get("open_positions"), list):
        return False
    if not isinstance(obj.get("closed_trades"), list):
        return False
    if expected_market and obj.get("market") and obj.get("market") != expected_market:
        return False
    try:
        float(obj.get("starting_budget_eur", 0))
        float(obj.get("cash_eur", 0))
    except (TypeError, ValueError):
        return False
    return True


def load_ledger(path: str, expected_market: str | None = None) -> dict[str, Any] | None:
    """Load a persisted ledger JSON file. Returns None if missing or corrupt."""
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except Exception:
        return None
    if not _is_valid_ledger(obj, expected_market=expected_market):
        return None
    return copy.deepcopy(obj)


def save_ledger(ledger: dict[str, Any], path: str) -> None:
    """Atomically write ledger JSON to disk."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".paper_ledger_", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ledger, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
