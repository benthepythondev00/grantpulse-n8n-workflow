#!/usr/bin/env python3
"""Query the GrantPulse US federal grant API and save rows plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://grants.listingrail.com"
DEFAULT_ENDPOINT = f"{BASE_URL}/api/grants"
SORT_VALUES = ("close_date", "ceiling_desc", "newest")
ELIGIBILITY_VALUES = (
    "nonprofit-501c3",
    "small-business-sbir",
    "state-local-gov",
    "higher-ed",
    "healthcare",
    "tribal",
)
MAX_PAGE_SIZE = 200
MAX_LIMIT = 5000
CSV_FIELDS = (
    "grant_id",
    "opp_number",
    "title",
    "agency_name",
    "agency_slug",
    "category_name",
    "eligibility_tags",
    "eligibility_text",
    "award_ceiling",
    "award_floor",
    "estimated_funding",
    "agency_historical_median",
    "close_date",
    "days_until_close",
    "closing_soon",
    "cost_sharing",
    "cfda_list",
    "cfda_text",
    "official_url",
    "synopsis",
    "updated_at",
)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def to_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None or clean(value) == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_query(
    *,
    q: str = "",
    eligibility: str = "",
    category: str = "",
    agency: str = "",
    closing_within_days: object = None,
    min_ceiling: object = None,
    sort: str = "close_date",
    limit: object = 25,
) -> dict:
    q_clean = clean(q)
    if len(q_clean) > 160:
        raise ValueError("q must be 160 characters or fewer")
    eligibility_clean = clean(eligibility).lower()
    if eligibility_clean and eligibility_clean not in ELIGIBILITY_VALUES:
        raise ValueError(
            "eligibility must be one of: " + ", ".join(ELIGIBILITY_VALUES)
        )
    category_clean = clean(category)
    if len(category_clean) > 80:
        raise ValueError("category must be 80 characters or fewer")
    agency_clean = clean(agency)
    if len(agency_clean) > 120:
        raise ValueError("agency must be 120 characters or fewer")
    sort_clean = clean(sort).lower() or "close_date"
    if sort_clean not in SORT_VALUES:
        raise ValueError("sort must be one of: " + ", ".join(SORT_VALUES))
    if isinstance(limit, bool):
        raise ValueError("limit must be an integer between 1 and 5000")
    try:
        limit_int = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer between 1 and 5000") from exc
    if not 1 <= limit_int <= MAX_LIMIT:
        raise ValueError("limit must be between 1 and 5000")
    query: dict = {"sort": sort_clean, "limit": limit_int}
    if q_clean:
        query["q"] = q_clean
    if eligibility_clean:
        query["eligibility"] = eligibility_clean
    if category_clean:
        query["category"] = category_clean
    if agency_clean:
        query["agency"] = agency_clean
    if closing_within_days is not None and clean(closing_within_days) != "":
        if isinstance(closing_within_days, bool):
            raise ValueError("closing_within_days must be an integer between 1 and 365")
        try:
            closing_int = int(closing_within_days)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "closing_within_days must be an integer between 1 and 365"
            ) from exc
        if not 1 <= closing_int <= 365:
            raise ValueError("closing_within_days must be between 1 and 365")
        query["closing_within_days"] = closing_int
    if min_ceiling is not None and clean(min_ceiling) != "":
        if isinstance(min_ceiling, bool):
            raise ValueError("min_ceiling must be a number of 0 or more")
        try:
            ceiling_float = float(min_ceiling)
        except (TypeError, ValueError) as exc:
            raise ValueError("min_ceiling must be a number of 0 or more") from exc
        if ceiling_float < 0:
            raise ValueError("min_ceiling must be 0 or more")
        query["min_ceiling"] = ceiling_float
    return query


def normalize_grant(row: dict) -> dict:
    tags = [clean(tag) for tag in (row.get("eligibility_tags") or []) if clean(tag)]
    cfda = [clean(code) for code in (row.get("cfda_list") or []) if clean(code)]
    return {
        "grant_id": clean(row.get("id")),
        "opp_number": clean(row.get("opp_number")),
        "title": clean(row.get("title")) or "Untitled grant",
        "agency_name": clean(row.get("agency_name")),
        "agency_slug": clean(row.get("agency_slug")),
        "category_name": clean(row.get("category_name")),
        "eligibility_tags": tags,
        "eligibility_text": ", ".join(tags),
        "award_ceiling": to_float(row.get("award_ceiling")),
        "award_floor": to_float(row.get("award_floor")),
        "estimated_funding": to_float(row.get("estimated_funding")),
        "agency_historical_median": to_float(row.get("agency_historical_median")),
        "close_date": clean(row.get("close_date")),
        "days_until_close": to_int(row.get("days_until_close")),
        "closing_soon": row.get("closing_soon") is True,
        "cost_sharing": row.get("cost_sharing") is True,
        "cfda_list": cfda,
        "cfda_text": "; ".join(cfda),
        "official_url": clean(row.get("official_url")),
        "synopsis": clean(row.get("synopsis")),
        "updated_at": clean(row.get("updated_at")),
    }


def parse_grants(
    response: object,
    *,
    exclude_cost_sharing: bool = False,
    min_agency_median: float | None = None,
) -> list[dict]:
    """Accept the API wrapper {"items": [...]}, a JSON array, or a single row."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    elif isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    grants = []
    for row in rows:
        if not isinstance(row, dict) or not clean(row.get("id")):
            continue
        grant = normalize_grant(row)
        if exclude_cost_sharing and grant["cost_sharing"]:
            continue
        if min_agency_median is not None and min_agency_median > 0:
            median = grant["agency_historical_median"]
            if median is None or median < min_agency_median:
                continue
        grants.append(grant)
    return grants


def load_seen(path: str | pathlib.Path) -> dict:
    file_path = pathlib.Path(path)
    if not file_path.exists():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"state file is not valid JSON: {file_path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("seen"), dict):
        raise ValueError(f"state file must hold a seen object: {file_path}")
    return data["seen"]


def save_seen(path: str | pathlib.Path, seen: dict) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps({"seen": seen}, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def filter_new_grants(
    grants: list[dict],
    seen: dict,
    *,
    now: float | None = None,
    dedupe_days: int = 30,
) -> tuple[list[dict], dict]:
    """Drop grants seen within dedupe_days and record the fresh ones."""
    current = time.time() if now is None else float(now)
    cutoff = current - max(0, int(dedupe_days)) * 86400
    pruned: dict = {}
    for key, ts in (seen or {}).items():
        try:
            ts_value = float(ts)
        except (TypeError, ValueError):
            continue
        if ts_value >= cutoff:
            pruned[str(key)] = ts_value
    fresh = []
    for grant in grants:
        grant_id = clean(grant.get("grant_id"))
        if not grant_id or grant_id in pruned:
            continue
        pruned[grant_id] = current
        fresh.append(grant)
    return fresh, pruned


def build_scope(query: dict) -> str:
    parts = []
    if query.get("q"):
        parts.append(f"q {query['q']}")
    if query.get("eligibility"):
        parts.append(f"eligibility {query['eligibility']}")
    if query.get("category"):
        parts.append(f"category {query['category']}")
    if query.get("agency"):
        parts.append(f"agency {query['agency']}")
    if query.get("closing_within_days") is not None:
        parts.append(f"closing within {query['closing_within_days']} days")
    if query.get("min_ceiling") is not None:
        parts.append(f"min ceiling ${query['min_ceiling']:,.0f}")
    parts.append(f"sort {query.get('sort', 'close_date')}")
    return " | ".join(parts)


def format_digest(grants: list[dict], scope: str = "") -> str:
    plural = "grant" if len(grants) == 1 else "grants"
    header = f"GrantPulse grants: {len(grants)} new {plural}"
    if scope:
        header += f" ({scope})"
    footer = f"Powered by GrantPulse: {BASE_URL}"
    if not grants:
        return f"{header}\n\n{footer}"
    lines = []
    for index, grant in enumerate(grants, start=1):
        details = [grant.get("agency_name") or "Unknown agency"]
        if grant.get("close_date"):
            days = grant.get("days_until_close", 0)
            unit = "day" if abs(days) == 1 else "days"
            details.append(f"closes {grant['close_date']} ({days} {unit} left)")
        median = grant.get("agency_historical_median")
        if median is not None:
            details.append(f"agency median ${median:,.0f}")
        ceiling = grant.get("award_ceiling")
        if ceiling is not None:
            details.append(f"ceiling ${ceiling:,.0f}")
        if grant.get("eligibility_text"):
            details.append(f"eligible: {grant['eligibility_text']}")
        lines.append(
            f"{index}. {grant.get('title') or 'Untitled grant'}\n"
            f"{' | '.join(details)}\n{grant.get('official_url') or ''}"
        )
    return f"{header}\n\n" + "\n\n".join(lines) + f"\n\n{footer}"


def fetch_grants(
    endpoint: str,
    query: dict,
    api_key: str = "",
    *,
    probe: bool = False,
    timeout: int = 30,
) -> list[dict]:
    wanted = int(query["limit"])
    base_params = {
        key: value
        for key, value in query.items()
        if key not in ("limit", "offset") and value not in (None, "")
    }
    headers = {
        "Accept": "application/json",
        "User-Agent": "grantpulse-n8n-workflow/1.0",
    }
    if api_key:
        headers["X-API-Key"] = api_key
    if probe:
        headers["X-IE-Probe"] = "1"
    items: list[dict] = []
    total: int | None = None
    offset = 0
    while len(items) < wanted:
        page_size = min(MAX_PAGE_SIZE, wanted - len(items))
        params = dict(base_params)
        params["limit"] = page_size
        if offset:
            params["offset"] = offset
        joiner = "&" if "?" in endpoint else "?"
        url = f"{endpoint}{joiner}{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            hint = " (check the API key)" if exc.code in (401, 403) else ""
            raise RuntimeError(
                f"GrantPulse API request failed with HTTP {exc.code}{hint}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"GrantPulse API request failed: {exc.reason}") from exc
        try:
            data = json.loads(body) if body.strip() else {}
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"GrantPulse API returned non-JSON output: {body[:200]}"
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise RuntimeError("GrantPulse API returned an unexpected payload")
        page = [row for row in data["items"] if isinstance(row, dict)]
        items.extend(page)
        if total is None and data.get("total") is not None:
            total = to_int(data.get("total"))
        offset += len(page)
        if not page or (total is not None and offset >= total) or len(page) < page_size:
            break
    return items[:wanted]


def write_csv(grants: list[dict], path: str | pathlib.Path) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for grant in grants:
            row = {}
            for field in CSV_FIELDS:
                value = grant.get(field, "")
                if isinstance(value, list):
                    value = ";".join(str(item) for item in value)
                row[field] = "" if value is None else value
            writer.writerow(row)


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<GP_EOF\n{value}\nGP_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Query the GrantPulse US federal grant API and save rows."
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("GRANTPULSE_API_KEY", ""),
        help="Optional GrantPulse subscriber API key sent as X-API-Key",
    )
    parser.add_argument("--q", default=os.environ.get("GRANTPULSE_Q", ""))
    parser.add_argument("--eligibility", default=os.environ.get("GRANTPULSE_ELIGIBILITY", "nonprofit-501c3"))
    parser.add_argument("--category", default=os.environ.get("GRANTPULSE_CATEGORY", ""))
    parser.add_argument("--agency", default=os.environ.get("GRANTPULSE_AGENCY", ""))
    parser.add_argument(
        "--closing-within-days",
        default=os.environ.get("GRANTPULSE_CLOSING_WITHIN_DAYS", "60"),
    )
    parser.add_argument("--min-ceiling", default=os.environ.get("GRANTPULSE_MIN_CEILING", ""))
    parser.add_argument("--sort", default=os.environ.get("GRANTPULSE_SORT", "close_date"))
    parser.add_argument("--limit", type=int, default=env_int("GRANTPULSE_LIMIT", 25))
    parser.add_argument(
        "--only-new",
        action="store_true",
        default=env_bool("GRANTPULSE_ONLY_NEW", False),
        help="Drop grant IDs already recorded in the state file",
    )
    parser.add_argument(
        "--state-path",
        default=os.environ.get("GRANTPULSE_STATE_PATH", "grantpulse-seen.json"),
    )
    parser.add_argument(
        "--dedupe-days",
        type=int,
        default=env_int("GRANTPULSE_DEDUPE_DAYS", 30),
    )
    parser.add_argument(
        "--exclude-cost-sharing",
        action="store_true",
        default=env_bool("GRANTPULSE_EXCLUDE_COST_SHARING", False),
    )
    parser.add_argument(
        "--min-agency-median",
        type=float,
        default=env_float("GRANTPULSE_MIN_AGENCY_MEDIAN", 0.0),
    )
    parser.add_argument(
        "--output",
        default=os.environ.get("GRANTPULSE_OUTPUT_PATH", "grantpulse-grants.json"),
    )
    parser.add_argument(
        "--csv-output",
        default=os.environ.get("GRANTPULSE_CSV_PATH", "grantpulse-grants.csv"),
    )
    parser.add_argument("--github-output", default="")
    parser.add_argument(
        "--endpoint",
        default=os.environ.get("GRANTPULSE_ENDPOINT", DEFAULT_ENDPOINT),
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="Add the X-IE-Probe header for live QA checks",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the API query and filters and exit without a request",
    )
    args = parser.parse_args(argv)

    try:
        query = build_query(
            q=args.q,
            eligibility=args.eligibility,
            category=args.category,
            agency=args.agency,
            closing_within_days=args.closing_within_days,
            min_ceiling=args.min_ceiling,
            sort=args.sort,
            limit=args.limit,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    filters = {
        "onlyNew": bool(args.only_new),
        "dedupeDays": args.dedupe_days,
        "excludeCostSharing": bool(args.exclude_cost_sharing),
        "minAgencyMedian": args.min_agency_median,
    }
    if args.dry_run:
        print(
            json.dumps(
                {"endpoint": args.endpoint, "query": query, "filters": filters},
                indent=2,
            )
        )
        return 0

    try:
        rows = fetch_grants(
            args.endpoint,
            query,
            args.api_key,
            probe=args.probe,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    grants = parse_grants(
        rows,
        exclude_cost_sharing=args.exclude_cost_sharing,
        min_agency_median=args.min_agency_median,
    )
    seen: dict = {}
    if args.only_new:
        try:
            seen = load_seen(args.state_path)
        except ValueError as exc:
            print(f"Invalid state file: {exc}", file=sys.stderr)
            return 2
        grants, seen = filter_new_grants(
            grants, seen, dedupe_days=args.dedupe_days
        )
        save_seen(args.state_path, seen)

    digest = format_digest(grants, build_scope(query))
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(grants, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    csv_path = pathlib.Path(args.csv_output)
    write_csv(grants, csv_path)

    print(digest)
    print(f"\nSaved {len(grants)} grant rows to {output_path} and {csv_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(grants)),
                "digest": digest,
                "output_path": str(output_path),
                "csv_path": str(csv_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
