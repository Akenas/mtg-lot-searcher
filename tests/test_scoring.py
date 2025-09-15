import math
from scoring import (
    Listing, Features,
    normalize_text, count_occurrences, photos_quality_score, infer_source_casualness,
    parse_title_card_count, extract_features, compute_knowledge_score,
    estimate_v0_v1, compute_scores
)

def test_normalize_text_accents_and_case():
    s = "Árbol Ñandú MÁGIC"
    assert normalize_text(s) == "arbol nandu magic"

def test_count_occurrences_simple():
    text = "fetchland shockland fetch"
    d = {"fetch": 1.0, "shockland": 1.0, "triome": 1.0}
    out = count_occurrences(text, d)
    assert out == {"fetch": 1, "shockland": 1}

def test_photos_quality_score_bounds():
    assert photos_quality_score(0) == 0.2
    assert 0.2 < photos_quality_score(4) < 1.0
    assert photos_quality_score(100) == 1.0

def test_infer_source_casualness_ordering():
    assert infer_source_casualness("wallapop") > infer_source_casualness("ebay")
    assert infer_source_casualness("ebay") > infer_source_casualness("mkm")

def test_parse_title_card_count_various_formats():
    assert parse_title_card_count("Lote 5000 cartas Magic") >= 5000
    assert parse_title_card_count("Lote 5k cartas Magic") >= 5000
    assert parse_title_card_count("Lote 5 mil cartas Magic") >= 5000
    assert parse_title_card_count("Lote 1.500 cartas + carpeta") >= 1500
    # number without 'cartas', but with lote hint
    assert parse_title_card_count("Lote Magic 850 + caja") >= 850
    # years ignored
    assert parse_title_card_count("Lote Magic 1995 revistas") == 0

def _dummy_listing(title: str, desc: str = "", price=100.0, fotos=4, fuente="wallapop"):
    return Listing(
        id="x", fuente=fuente, titulo=title, descripcion=desc,
        precio=price, fotos=fotos
    )

def test_extract_features_title_cards_est():
    lst = _dummy_listing("Lote 3k cartas Magic", "Nada especial")
    feats = extract_features(lst)
    assert feats.title_cards_est >= 3000
    assert 0.0 <= feats.photos_score <= 1.0

def test_compute_knowledge_score_sanity():
    lst = _dummy_listing("EDH staples fetchland shockland", "", fotos=8, fuente="mkm")
    feats = extract_features(lst)
    ks = compute_knowledge_score(feats)
    assert 0.0 <= ks <= 1.0
    # more tech terms -> higher knowledge (roughly)
    lst2 = _dummy_listing("Lote cartas", "", fotos=1, fuente="wallapop")
    ks2 = compute_knowledge_score(extract_features(lst2))
    assert ks > ks2

def test_estimate_v0_v1_uses_title_cards():
    lst = _dummy_listing("Lote 4000 cartas", "texto sin numeros", price=50)
    feats = extract_features(lst)
    out = estimate_v0_v1(lst, feats)
    assert out["v0"] > 0
    assert out["detalle_v0"]["total_cards_est"] >= 4000

def test_compute_scores_pipeline():
    lst = _dummy_listing("Lote 2000 cartas", "Incluye sol ring y rhystic study", price=100)
    feats = extract_features(lst)
    val = compute_scores(lst, feats)
    assert "detalle" in val.__dict__
    # has v1 because staples in desc
    assert val.valor_v1 > 0
    # margins can be negative or positive, but defined
    assert isinstance(val.margen_estimado_abs, float)
