#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import csv, argparse
from typing import Any, Dict, List, Optional

from config import MIN_ABS_MARGIN_EUR, MIN_REL_MARGIN
from scoring import (
    Listing, extract_features, compute_scores, normalize_text,  # re-used helpers
)
from wallapop_cli import aggregate_items, safe_get as _safe_get, nationwide_centers

# ----- Wallapop raw -> Listing -----
def _parse_wallapop_item(it: Dict[str, Any]) -> Optional[Listing]:
    item_id = str(_safe_get(it, "id", default=None))
    if not item_id:
        return None
    title = _safe_get(it, "title", default="(sin título)")
    desc = _safe_get(it, "description", default="")
    price_amount = _safe_get(it, "price", "amount", default=None)
    currency = _safe_get(it, "price", "currency", default="EUR")
    if price_amount is None:
        return None
    images = _safe_get(it, "images", default=[])
    n_photos = len(images) if isinstance(images, list) else 1
    city = _safe_get(it, "location", "city", default=None)
    slug = _safe_get(it, "web_slug", default=None)
    url = f"https://es.wallapop.com/item/{slug or item_id}"
    return Listing(
        id=f"walla-{item_id}",
        fuente="wallapop",
        titulo=title,
        descripcion=desc,
        precio=float(price_amount),
        moneda=currency,
        envio=0.0,
        ubicacion=city,
        reputacion_vendedor=None,
        fotos=n_photos,
        url=url,
        raw=it,
    )

# ----- Ranking & CSV -----
def rank_listings(listings: List[Listing]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for lst in listings:
        feats = extract_features(lst)
        val = compute_scores(lst, feats)
        qualifies = (val.margen_estimado_abs >= MIN_ABS_MARGIN_EUR or val.margen_estimado_rel >= MIN_REL_MARGIN)
        rows.append({
            "id": lst.id, "fuente": lst.fuente, "titulo": lst.titulo,
            "precio_total_eur": round(lst.precio_total_eur, 2),
            "valor_v0": val.valor_v0,
            "valor_v1": val.valor_v1,
            "valor_total_estimado": val.valor_total_estimado,
            "valor_realizable": val.valor_realizable,
            "margen_abs": val.margen_estimado_abs, "margen_rel": val.margen_estimado_rel,
            "knowledge_score": val.knowledge_score, "score_final": val.score_final,
            "qualifies": qualifies, "url": lst.url,
            "title_cards_est": extract_features(lst).title_cards_est,  # write to CSV
            "detalle": val.detalle,
        })
    rows.sort(key=lambda x: x["score_final"], reverse=True)
    return rows

def export_csv(rows: List[Dict[str, Any]], path: str = "score_report.csv") -> None:
    if not rows: return
    fieldnames = [
        "id","fuente","titulo","precio_total_eur",
        "valor_v0","valor_v1","valor_total_estimado","valor_realizable",
        "margen_abs","margen_rel","knowledge_score","score_final","qualifies","url",
        "title_cards_est",
        "ignorance","reputacion","cercania","staples_detectados","total_cartas_est",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames); w.writeheader()
        for r in rows:
            detalle = r.get("detalle", {}) or {}
            w.writerow({
                **{k: r.get(k) for k in fieldnames if k in r},
                "ignorance": detalle.get("ignorance"),
                "reputacion": detalle.get("reputacion"),
                "cercania": detalle.get("cercania"),
                "staples_detectados": ",".join(
                    f"{k}x{v}" for k, v in (detalle.get("staple_hits", {}) or {}).items()
                ) or None,
                "total_cartas_est": (detalle.get("detalle_v0", {}) or {}).get("total_cards_est"),
            })

def main() -> None:
    parser = argparse.ArgumentParser(description="MTG Lot Finder (Wallapop via reusable client)")
    parser.add_argument("--keywords", default="lote cartas magic")
    parser.add_argument("--use-wallapop", action="store_true")
    parser.add_argument("--lat", type=float, default=None)
    parser.add_argument("--lon", type=float, default=None)
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--nationwide", action="store_true")
    parser.add_argument("--time-filter", choices=["lastWeek","lastMonth"], default=None)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--any-country", action="store_true")
    args = parser.parse_args()

    listings: List[Listing] = []

    # small eBay fixtures to keep output comparable
    listings.extend([
        Listing(
            id="ebay-001", fuente="ebay",
            titulo="Huge MTG lot - binder + 5000 cartas, muchas antiguas",
            descripcion="Lote grande, varias cajas y una carpeta. No se lo que es.",
            precio=250.0, moneda="EUR", envio=20.0, reputacion_vendedor=0.95, fotos=4,
            url="https://example.com/ebay-001",
        ),
        Listing(
            id="ebay-002", fuente="ebay",
            titulo="EDH staples lot - 2x shockland, 1x Rhystic Study, Sol Ring",
            descripcion="Cartas NM/LP, perfect para Commander. Incluye triome y fetchland.",
            precio=180.0, moneda="EUR", envio=10.0, reputacion_vendedor=0.9, fotos=8,
            url="https://example.com/ebay-002",
        ),
    ])

    if args.use_wallapop:
        raw_items: List[Dict[str, Any]] = []
        if args.nationwide:
            for lat, lon in nationwide_centers():
                part = aggregate_items(
                    args.keywords, lat, lon, args.pages, args.time_filter, args.limit,
                    country_code=None if args.any_country else "ES",
                )
                raw_items.extend(part)
                if args.limit and len(raw_items) >= args.limit:
                    raw_items = raw_items[:args.limit]
                    break
            # dedup by id
            seen, uniq = set(), []
            for it in raw_items:
                _id = str(it.get("id"))
                if _id not in seen:
                    seen.add(_id); uniq.append(it)
            raw_items = uniq
        else:
            raw_items = aggregate_items(
                args.keywords, args.lat, args.lon, args.pages, args.time_filter, args.limit,
                country_code=None if args.any_country else "ES",
            )

        for it in raw_items:
            lst = _parse_wallapop_item(it)
            if lst:
                listings.append(lst)
    else:
        listings.append(Listing(
            id="walla-EX-001", fuente="wallapop",
            titulo="Lote 4000 cartas Magic + carpeta",
            descripcion="No tengo idea, varias cajas.",
            precio=120.0, fotos=3, url="https://example.com/walla-001",
        ))

    ranked = rank_listings(listings)

    print("=== Ranking de oportunidades ===")
    for i, r in enumerate(ranked, start=1):
        print(
            f"{i:2d}. [{r['fuente']}] {r['titulo']}  "
            f"Precio(EUR): {r['precio_total_eur']:.2f} | "
            f"V0:{r['valor_v0']:.2f} V1:{r['valor_v1']:.2f} Total:{r['valor_total_estimado']:.2f} Realizable:{r['valor_realizable']:.2f} | "
            f"Margen: {r['margen_abs']:.2f} EUR ({r['margen_rel']*100:.1f}%) | "
            f"TitleCardsEst: {r.get('title_cards_est', 0)} | "
            f"Knowledge: {r['knowledge_score']:.2f} | Score: {r['score_final']:.3f} | "
            f"Pasa filtro: {r['qualifies']} | URL: {r['url']}"
        )

    export_csv(ranked)
    print("CSV generado: score_report.csv")

if __name__ == "__main__":
    main()
