import json
from types import SimpleNamespace
import wallapop_cli as wc

class _Resp:
    def __init__(self, payload): self._p = payload
    def raise_for_status(self): return
    def json(self): return self._p

def test_aggregate_items_pagination_and_dedup(monkeypatch):
    # two pages, second repeats one id
    page1 = {
        "data": {"section": {"payload": {"items": [
            {"id": 1, "title": "A", "price": {"amount": 10, "currency": "EUR"}, "location": {"country_code": "ES"}},
            {"id": 2, "title": "B", "price": {"amount": 20, "currency": "EUR"}, "location": {"country_code": "ES"}},
        ]}}},
        "meta": {"next_page": "np"},
    }
    page2 = {
        "data": {"section": {"payload": {"items": [
            {"id": 2, "title": "B", "price": {"amount": 20, "currency": "EUR"}, "location": {"country_code": "ES"}},
            {"id": 3, "title": "C", "price": {"amount": 30, "currency": "EUR"}, "location": {"country_code": "ES"}},
        ]}}},
        "meta": {"next_page": None},
    }

    calls = {"n": 0}
    def fake_get(url, headers=None, params=None, timeout=None):
        calls["n"] += 1
        if params and params.get("next_page"):
            return _Resp(page2)
        return _Resp(page1)

    monkeypatch.setattr(wc.requests, "get", fake_get)

    items = wc.aggregate_items(
        keywords="test", latitude=None, longitude=None,
        pages=2, time_filter=None, limit=None, country_code="ES"
    )
    ids = [i["id"] for i in items]
    assert ids == [1, 2, 3]
    assert calls["n"] == 2

def test_safe_get():
    d = {"a": {"b": {"c": 1}}}
    assert wc.safe_get(d, "a", "b", "c") == 1
    assert wc.safe_get(d, "x", "y", default=42) == 42
