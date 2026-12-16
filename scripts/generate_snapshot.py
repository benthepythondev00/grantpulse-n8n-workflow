#!/usr/bin/env python3
"""Write or check the GrantPulse API contract snapshot in data/service.json.

The snapshot records stable contract facts (plans, eligibility values, endpoints)
plus the measured catalogue state on the day it was written. --check fails when
the live contract drifts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.error
import urllib.request

BASE_URL = "https://grants.listingrail.com"
SNAPSHOT_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "service.json"
ENDPOINTS = {
    "search": "/api/grants",
    "export_json": "/api/grants/export.json",
    "export_csv": "/api/grants/export.csv",
    "stats": "/api/stats",
    "health": "/health",
    "llms_txt": "/llms.txt",
    "mcp_server_card": "/.well-known/mcp/server-card.json",
}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "grantpulse-n8n-workflow/1.0",
            "X-IE-Probe": "1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{url} answered HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"{url} failed: {exc.reason}") from exc


def live_contract() -> dict:
    stats = fetch_json(f"{BASE_URL}/api/stats")
    health = fetch_json(f"{BASE_URL}/health")
    openapi = fetch_json(f"{BASE_URL}/openapi.json")
    paths = openapi.get("paths") or {}
    missing = [path for path in ENDPOINTS.values() if path not in paths]
    if missing:
        raise RuntimeError("OpenAPI is missing expected paths: " + ", ".join(missing))
    plans = {}
    for key, plan in (stats.get("plans") or {}).items():
        plans[key] = {
            "price_usd": float(plan.get("price_usd")),
            "interval": plan.get("interval"),
            "seats": int(plan.get("seats", 1)),
            "monthly_equivalent_usd": float(
                plan.get("monthly_equivalent_usd", plan.get("price_usd"))
            ),
            "annual_savings_usd": float(plan.get("annual_savings_usd", 0.0)),
        }
    eligibility = [
        {"value": item.get("value"), "label": item.get("label")}
        for item in (stats.get("eligibility_options") or [])
    ]
    return {
        "service": "grantpulse",
        "base_url": BASE_URL,
        "measured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "measured": {
            "open_grants": stats.get("open_grants"),
            "closing_soon_30d": stats.get("closing_soon_30d"),
            "active_agencies": stats.get("active_agencies_count"),
            "last_ingest_at": health.get("last_ingest_at") or stats.get("last_ingest_at"),
        },
        "endpoints": ENDPOINTS,
        "openapi_spec": "/openapi.json",
        "pricing_plans": plans,
        "eligibility_options": eligibility,
        "free_tier": {
            "api_key_required": False,
            "export_rows_without_key": 25,
            "search_page_max": 200,
        },
    }


def check() -> None:
    if not SNAPSHOT_PATH.exists():
        raise RuntimeError(f"snapshot is missing: {SNAPSHOT_PATH}")
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    live = live_contract()
    if snapshot.get("pricing_plans") != live["pricing_plans"]:
        raise RuntimeError(
            "pricing drift: snapshot "
            f"{snapshot.get('pricing_plans')} != live {live['pricing_plans']}"
        )
    if snapshot.get("eligibility_options") != live["eligibility_options"]:
        raise RuntimeError("eligibility options drift between snapshot and live API")
    if snapshot.get("endpoints") != live["endpoints"]:
        raise RuntimeError("endpoint map drift between snapshot and live API")
    plans = snapshot["pricing_plans"]
    plan_text = ", ".join(
        f"{key}=${value['price_usd']:.0f}/{value['interval']}"
        for key, value in plans.items()
    )
    print(
        "snapshot check ok: "
        f"{snapshot['measured'].get('open_grants')} grants measured on {snapshot['measured_at']}, "
        f"plans {plan_text}"
    )


def update() -> None:
    snapshot = live_contract()
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote {SNAPSHOT_PATH} ({snapshot['measured']})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check the GrantPulse snapshot")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Compare live contract with snapshot")
    mode.add_argument("--update", action="store_true", help="Rewrite snapshot from live API")
    args = parser.parse_args(argv)
    try:
        if args.update:
            update()
        else:
            check()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
