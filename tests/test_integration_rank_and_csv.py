import csv, os, tempfile
from scoring import Listing
from mtg_lot_finder import rank_listings, export_csv

def test_rank_and_csv_writes_columns(tmp_path):
    listings = [
        Listing(
            id="t1", fuente="wallapop",
            titulo="Lote 1500 cartas Magic + carpeta",
            descripcion="Incluye Sol Ring",
            precio=50.0, fotos=5, url="u1",
        ),
        Listing(
            id="t2", fuente="ebay",
            titulo="EDH staples lot - Rhystic Study",
            descripcion="solo 1 carta",
            precio=30.0, fotos=8, url="u2",
        ),
    ]
    ranked = rank_listings(listings)
    out = tmp_path / "report.csv"
    export_csv(ranked, str(out))

    with open(out, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    # required columns exist
    for col in [
        "valor_v0","valor_v1","valor_total_estimado","valor_realizable",
        "title_cards_est","staples_detectados","total_cartas_est"
    ]:
        assert col in rows[0]
