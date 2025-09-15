#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Reusable Wallapop client + simple CLI to dump items as JSON.

Examples:
  python wallapop_cli.py --keywords "lote cartas magic" --lat 40.41 --lon -3.69 --pages 2 --time-filter lastWeek --out items.json
  python wallapop_cli.py --nationwide --pages 1 --limit 300 --out items.json
"""
from __future__ import annotations
import argparse, json, sys, time
from typing import Any, Dict, List, Optional
import requests

BASE = "https://api.wallapop.com/api/v3/search"
HEADERS = {
    "Host": "api.wallapop.com",
    "X-DeviceOS": "0",
    "User-Agent": "mtg-lot-finder/0.1",
    "Accept": "application/json",
}

def _safe_get(d: Dict[str, Any], *path: str, default: Any = None) -> Any:
    cur: Any = d
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur

def wallapop_search(
    keywords: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    next_page: Optional[str] = None,
    time_filter: Optional[str] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    if next_page:
        params["next_page"] = next_page
    else:
        params["source"] = "suggester"
        if keywords:
            params["keywords"] = keywords
        if latitude is not None and longitude is not None:
            params["latitude"] = latitude
            params["longitude"] = longitude
        if time_filter in {"lastMonth", "lastWeek"}:
            params["time_filter"] = time_filter
    resp = requests.get(BASE, headers=HEADERS, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.json()

def aggregate_items(
    keywords: str,
    latitude: Optional[float],
    longitude: Optional[float],
    pages: int,
    time_filter: Optional[str],
    limit: Optional[int],
    country_code: Optional[str] = None,  # None = no filter
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()

    j = wallapop_search(keywords, latitude, longitude, time_filter=time_filter)
    items = _safe_get(j, "data", "section", "payload", "items", default=[]) or []
    for it in items:
        if country_code and _safe_get(it, "location", "country_code") != country_code:
            continue
        _id = str(_safe_get(it, "id"))
        if _id and _id not in seen:
            seen.add(_id)
            out.append(it)
            if limit and len(out) >= limit:
                return out

    next_page = _safe_get(j, "meta", "next_page")

    for _ in range(max(0, pages - 1)):
        if not next_page:
            break
        j = wallapop_search(next_page=next_page, time_filter=time_filter)
        items = _safe_get(j, "data", "section", "payload", "items", default=[]) or []
        for it in items:
            if country_code and _safe_get(it, "location", "country_code") != country_code:
                continue
            _id = str(_safe_get(it, "id"))
            if _id and _id not in seen:
                seen.add(_id)
                out.append(it)
                if limit and len(out) >= limit:
                    return out
        next_page = _safe_get(j, "meta", "next_page")

    return out

def nationwide_centers() -> List[tuple[float, float]]:
    return [
        (40.4168, -3.7038), (41.3874, 2.1686), (39.4699, -0.3763),
        (37.3891, -5.9845), (43.2630, -2.9350), (41.6488, -0.8891),
        (36.7213, -4.4214), (43.3623, -8.4115), (38.3452, -0.4815),
        (37.9922, -1.1307), (41.6523, -4.7245),
    ]

# ---- expose helpers for importers (mtg_lot_finder) ----
safe_get = _safe_get  # re-export for convenience

def main():
    ap = argparse.ArgumentParser(description="Wallapop CLI (dump de items JSON)")
    ap.add_argument("--keywords", default="lote cartas magic")
    ap.add_argument("--lat", type=float, default=None)
    ap.add_argument("--lon", type=float, default=None)
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--time-filter", choices=["lastWeek", "lastMonth"], default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--nationwide", action="store_true")
    ap.add_argument("--any-country", action="store_true")
    ap.add_argument("--out", default="-", help="Ruta del JSON de salida o '-' para stdout")
    args = ap.parse_args()

    results: List[Dict[str, Any]] = []
    if args.nationwide:
        for lat, lon in nationwide_centers():
            part = aggregate_items(
                args.keywords, lat, lon, args.pages, args.time_filter, args.limit,
                country_code=None if args.any_country else "ES",
            )
            results.extend(part)
            if args.limit and len(results) >= args.limit:
                results = results[:args.limit]
                break
            time.sleep(0.2)
        # dedup
        seen, unique = set(), []
        for it in results:
            _id = str(it.get("id"))
            if _id not in seen:
                seen.add(_id); unique.append(it)
        results = unique
    else:
        results = aggregate_items(
            args.keywords, args.lat, args.lon, args.pages, args.time_filter, args.limit,
            country_code=None if args.any_country else "ES",
        )

    payload = {"count": len(results), "items": results}
    if args.out == "-" or args.out == "/dev/stdout":
        json.dump(payload, sys.stdout, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        print(f"Saved {len(results)} items to {args.out}")

if __name__ == "__main__":
    main()
