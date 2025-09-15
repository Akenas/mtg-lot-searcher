#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# All knobs live in config.py
from config import (
    TECH_TERMS, NOVICE_PHRASES, GENERIC_TERMS,
    BULK_COMMONS_INFREQUENTS_PER_1000_EUR, BULK_RARE_EUR, GENERIC_RARE_EUR,
    STAPLE_VALUES, WEIGHTS,
    STATE_UNCERTAINTY_DISCOUNT, REALIZABLE_DISCOUNT,
    DEFAULT_RESALE_FEE, CURRENCY_TO_EUR,
    MIN_ABS_MARGIN_EUR, MIN_REL_MARGIN,
)

# ========= Data models shared by the app =========
@dataclass
class Listing:
    id: str
    fuente: str
    titulo: str
    descripcion: str
    precio: float
    moneda: str = "EUR"
    envio: float = 0.0
    ubicacion: Optional[str] = None
    reputacion_vendedor: Optional[float] = None
    fotos: int = 1
    url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def precio_total_eur(self) -> float:
        rate = CURRENCY_TO_EUR.get(self.moneda.upper(), 1.0)
        return (self.precio + (self.envio or 0.0)) * rate

@dataclass
class Features:
    num_tech_terms: int
    num_novice_phrases: int
    num_generic_terms: int
    photos_score: float
    source_casualness: float
    title_cards_est: int  # estimated #cards from TITLE only

@dataclass
class Valuation:
    valor_v0: float
    valor_v1: float
    valor_total_estimado: float
    valor_realizable: float
    knowledge_score: float
    margen_estimado_abs: float
    margen_estimado_rel: float
    score_final: float
    detalle: Dict[str, Any] = field(default_factory=dict)

# ========= Text + parsing helpers =========
def normalize_text(s: str) -> str:
    s = (s or "").lower()
    return (s.replace("á", "a").replace("é", "e").replace("í", "i")
             .replace("ó", "o").replace("ú", "u").replace("ü", "u").replace("ñ", "n"))

def _word_pattern(term: str, allow_plurals: bool = True) -> re.Pattern:
    """
    Build a regex that matches the term as a whole 'word' (using \b)
    and, optionally, a very simple plural suffix: 's' or 'es'.
    This avoids counting substrings like 'fetch' inside 'fetchland'.
    """
    term_escaped = re.escape(term)
    plural = r'(?:s|es)?' if allow_plurals else ''
    # \b works fine for multi-word terms like "sol ring" too.
    return re.compile(rf"\b{term_escaped}{plural}\b", flags=re.IGNORECASE)

def count_occurrences(text: str, dictionary: Dict[str, float], allow_plurals: bool = True) -> Dict[str, int]:
    """
    Count whole-word occurrences for each key in `dictionary` inside `text`.
    - Case-insensitive.
    - Avoids substring hits ('fetch' won't match 'fetchland').
    - Allows simple plural forms if `allow_plurals` is True.
    """
    # normalize similarly to other text paths so accents/case don't trip matches
    normalized = normalize_text(text)
    counts: Dict[str, int] = {}
    for term in dictionary.keys():
        pat = _word_pattern(normalize_text(term), allow_plurals=allow_plurals)
        n = len(pat.findall(normalized))
        if n:
            counts[term] = n
    return counts

def infer_source_casualness(source: str) -> float:
    s = source.lower()
    if any(k in s for k in ["wallapop", "facebook", "marketplace", "milanuncios", "vinted"]):
        return 1.0
    if "ebay" in s: return 0.5
    if "mkm" in s or "cardmarket" in s: return 0.2
    return 0.6

def photos_quality_score(n_photos: int) -> float:
    if n_photos <= 0: return 0.2
    return min(1.0, 0.2 + (n_photos / 8.0) * 0.8)

def parse_title_card_count(title: str) -> int:
    """
    Robust heuristics for quantities in the TITLE.
    Accepts: '5000 cards', '5k cards', '5k', '5 thousand', '1,500 cards', '1500', etc.
    """
    t = normalize_text(title)

    total = 0
    # 1) numbers next to 'cards'
    m = re.findall(r"(\d[\d\.\s,]*\d|\d+)\s*(?:k|mil)?\s*(?:cartas?|cards?)", t)
    for raw in m:
        raw_clean = raw.replace(" ", "").replace(".", "").replace(",", "")
        try:
            total += int(raw_clean)
        except ValueError:
            pass
    # 1b) suffixes 'k' / 'mil'
    k_pairs = re.findall(r"(\d+(?:[\.,]\d+)?)\s*(k|mil)\b", t)
    for num, _ in k_pairs:
        try:
            val = float(num.replace(",", "."))
            total += int(val * 1000)
        except ValueError:
            pass

    # 2) single numbers + batch clue if there are no 'cards'
    if total == 0 and any(k in t for k in ["lote", "coleccion", "carpeta", "caja"]):
        m2 = re.findall(r"\b(\d[\d\.\s,]*\d|\d+)\b", t)
        for raw in m2:
            raw_clean = raw.replace(" ", "").replace(".", "").replace(",", "")
            # avoid years like 1995 and very small values
            if len(raw_clean) == 4 and raw_clean.startswith(("19", "20")):
                continue
            try:
                val = int(raw_clean)
                if val >= 50:
                    total += val
            except ValueError:
                pass
        k2 = re.findall(r"(\d+(?:[\.,]\d+)?)\s*(k|mil)\b", t)
        for num, _ in k2:
            try:
                v = float(num.replace(",", "."))
                total += int(v * 1000)
            except ValueError:
                pass

    return total

# ========= Feature extraction =========
def extract_features(listing: Listing) -> Features:
    text = normalize_text(f"{listing.titulo} \n {listing.descripcion}")
    tech_counts = count_occurrences(text, TECH_TERMS)
    novice_counts = count_occurrences(text, NOVICE_PHRASES)
    generic_counts = count_occurrences(text, GENERIC_TERMS)
    return Features(
        num_tech_terms=sum(tech_counts.values()),
        num_novice_phrases=sum(novice_counts.values()),
        num_generic_terms=sum(generic_counts.values()),
        photos_score=photos_quality_score(listing.fotos),
        source_casualness=infer_source_casualness(listing.fuente),
        title_cards_est=parse_title_card_count(listing.titulo),
    )

# ========= Knowledge score =========
def compute_knowledge_score(features: Features) -> float:
    tech = min(1.0, features.num_tech_terms / 4.0)
    novice = min(1.0, features.num_novice_phrases / 3.0)
    generic = min(1.0, features.num_generic_terms / 5.0)
    score = 0.0
    score += 0.55 * tech
    score -= 0.25 * novice
    score -= 0.10 * generic
    score += 0.10 * features.photos_score
    score -= 0.20 * features.source_casualness
    return max(0.0, min(1.0, score))

# ========= V0 / V1 =========
def estimate_v0_v1(listing: Listing, features: Features) -> Dict[str, Any]:
    text = normalize_text(f"{listing.titulo} \n {listing.descripcion}")

    # V0 volumetry from full text
    v0, detalle_v0 = 0.0, {}
    m = re.findall(r"(\d+[\d\.,\s]*|\d+k)\s*cartas?", text)
    total_cards_est = 0
    for raw in m:
        raw = raw.replace(" ", "").replace(".", "").replace(",", "")
        if raw.endswith("k"):
            try:
                total_cards_est += int(float(raw[:-1]) * 1000)
            except ValueError:
                continue
        else:
            try:
                total_cards_est += int(raw)
            except ValueError:
                continue

    # Prefer title-derived count if larger
    total_cards_est = max(total_cards_est, features.title_cards_est or 0)

    if total_cards_est > 0:
        v0_bulk_value = (total_cards_est / 1000.0) * BULK_COMMONS_INFREQUENTS_PER_1000_EUR
        v0 = v0_bulk_value
        detalle_v0["total_cards_est"] = total_cards_est
        detalle_v0["v0_bulk_value"] = v0_bulk_value

    if any(word in text for word in ["rare", "rares", "miticas", "mythic"]):
        est_rares = max(0, int(total_cards_est * 0.02)) if total_cards_est else 50
        v0 += est_rares * BULK_RARE_EUR
        detalle_v0["est_rares"] = est_rares

    # V1: Single mentions of Staples (with word match)
    v1 = 0.0
    staple_hits: Dict[str, int] = {}
    for key, val in STAPLE_VALUES.items():
        pat = _word_pattern(normalize_text(key), allow_plurals=True)
        n = len(pat.findall(text))
        if n:
            v1 += n * val
            staple_hits[key] = n

    v1 *= (0.9 + 0.3 * features.photos_score)
    valor_total = (v0 + v1) * STATE_UNCERTAINTY_DISCOUNT
    valor_realizable = valor_total * REALIZABLE_DISCOUNT

    return {
        "v0": round(v0, 2),
        "v1": round(v1, 2),
        "valor_total": round(valor_total, 2),
        "valor_realizable": round(valor_realizable, 2),
        "detalle_v0": detalle_v0,
        "staple_hits": staple_hits,
    }

# ========= Final scoring =========
def compute_scores(listing: Listing, features: Features) -> Valuation:
    know = compute_knowledge_score(features)
    valuation = estimate_v0_v1(listing, features)
    costo_compra = listing.precio_total_eur
    resale_fee = DEFAULT_RESALE_FEE

    margen_abs = valuation["valor_realizable"] * (1 - resale_fee) - costo_compra
    margen_rel = 0.0 if costo_compra <= 0 else max(-1.0, margen_abs / costo_compra)

    reputacion = listing.reputacion_vendedor or 0.5
    cercania = 0.5
    ignorance = 1.0 - know

    score_final = (
        WEIGHTS["alpha_margen"] * margen_rel
        + WEIGHTS["beta_ignorance"] * ignorance
        + WEIGHTS["gamma_reputacion"] * reputacion
        + WEIGHTS["delta_cercania"] * cercania
    )

    return Valuation(
        valor_v0=valuation["v0"],
        valor_v1=valuation["v1"],
        valor_total_estimado=valuation["valor_total"],
        valor_realizable=valuation["valor_realizable"],
        knowledge_score=round(know, 3),
        margen_estimado_abs=round(margen_abs, 2),
        margen_estimado_rel=round(margen_rel, 3),
        score_final=round(score_final, 3),
        detalle={
            "detalle_v0": valuation["detalle_v0"],
            "staple_hits": valuation["staple_hits"],
            "ignorance": round(ignorance, 3),
            "reputacion": reputacion,
            "cercania": cercania,
        },
    )
