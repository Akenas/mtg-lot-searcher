# -*- coding: utf-8 -*-
"""
Centralizes the default configuration.
Optionally, apply overrides from a JSON file pointed to by MTG_CONFIG_FILE.
The JSON file can contain top-level keys with the same names as the variables in this module (e.g., "WEIGHTS", "TECH_TERMS", etc.).
"""
from __future__ import annotations
import os, json, copy

# ---------- Defaults ----------
TECH_TERMS = {
    "fetch": 1.0, "fetchland": 1.2, "shockland": 1.1, "dual land": 1.2,
    "triome": 1.2, "wasteland": 1.1, "ragavan": 1.1, "sol ring": 0.8,
    "rhystic study": 1.2, "cyclonic rift": 1.2, "dockside": 1.2,
    "edh": 0.8, "commander": 0.8, "modern": 0.8, "pioneer": 0.6, "legacy": 0.8,
    "nm": 0.8, "near mint": 0.8, "mint": 0.8, "lp": 0.6, "sp": 0.6,
}

NOVICE_PHRASES = {
    "no se": 1.0, "no entiendo": 1.0, "no conozco": 1.0, "no tengo idea": 1.0,
    "de mi hijo": 0.6, "heredadas": 0.8, "antiguas": 0.4, "trastero": 0.6,
    "coleccion de cromos": 0.8, "juego de cartas": 0.8,
    "muchas cartas": 0.4, "varias cajas": 0.4,
}

GENERIC_TERMS = {
    "lote": 0.3, "coleccion": 0.3, "carpeta": 0.3, "binder": 0.3,
    "caja": 0.2, "bulk": 0.4, "baraja": 0.2,
}

BULK_COMMONS_INFREQUENTS_PER_1000_EUR = 3.0
BULK_RARE_EUR = 0.08
GENERIC_RARE_EUR = 0.30

STAPLE_VALUES = {
    "fetch": 25.0, "fetchland": 25.0, "shockland": 10.0, "triome": 15.0,
    "sol ring": 3.0, "rhystic study": 25.0, "cyclonic rift": 30.0, "dockside": 40.0,
}

WEIGHTS = {
    "alpha_margen": 0.65,
    "beta_ignorance": 0.25,
    "gamma_reputacion": 0.05,
    "delta_cercania": 0.05,
}

PHOTO_QUALITY_PENALTY = 0.15
STATE_UNCERTAINTY_DISCOUNT = 0.85
REALIZABLE_DISCOUNT = 0.90

MKM_FEE = 0.06
EBAY_FEE = 0.13
DEFAULT_RESALE_FEE = 0.10

CURRENCY_TO_EUR = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17}

MIN_ABS_MARGIN_EUR = 100.0
MIN_REL_MARGIN = 0.40

# ---------- Helpers ----------
def _deep_update(base: dict, upd: dict) -> dict:
    for k, v in upd.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
    return base

# ---------- Apply JSON overrides if provided ----------
_cfg_path = os.getenv("MTG_CONFIG_FILE")
if _cfg_path and os.path.exists(_cfg_path):
    with open(_cfg_path, "r", encoding="utf-8") as fh:
        overrides = json.load(fh)

    # Only apply keys that exist (or create new ones if you want that behavior)
    g = globals()
    for k, v in overrides.items():
        if k in g and isinstance(g[k], dict) and isinstance(v, dict):
            _deep_update(g[k], v)
        else:
            g[k] = v