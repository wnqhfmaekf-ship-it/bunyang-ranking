import json

from collector.geo import Geocoder, haversine_km, ring_points


def test_haversine_city_hall_to_gwanghwamun():
    # 서울시청(37.5663,126.9779) ↔ 광화문(37.5759,126.9769) 약 1.07km
    assert abs(haversine_km(37.5663, 126.9779, 37.5759, 126.9769) - 1.07) < 0.05


def test_ring_points_are_on_radius():
    pts = ring_points(37.5, 127.0, 3.0)
    assert len(pts) == 8
    for lat, lng in pts:
        assert abs(haversine_km(37.5, 127.0, lat, lng) - 3.0) < 0.01


def test_geocode_caches_and_skips_failures(tmp_path):
    calls = []

    def fake(url, params=None, headers=None):
        calls.append(params["query"])
        if params["query"] == "boom":
            raise OSError("down")
        return json.dumps({"addresses": [{"x": "127.1", "y": "37.2"}]})

    g = Geocoder(tmp_path / "c.json", fetch=fake)
    assert g.geocode("a") == (37.2, 127.1)
    assert g.geocode("a") == (37.2, 127.1)
    assert g.geocode("boom") is None
    assert calls == ["a", "boom"]
    g.save()
    assert Geocoder(tmp_path / "c.json", fetch=fake).geocode("a") == (37.2, 127.1)


def test_region_parses_legalcode(tmp_path):
    def fake(url, params=None, headers=None):
        return json.dumps({"results": [{"name": "legalcode",
            "code": {"id": "4111312345"},
            "region": {"area1": {"name": "경기도"}, "area2": {"name": "수원시 권선구"}}}]})

    g = Geocoder(tmp_path / "c.json", fetch=fake)
    assert g.region(37.2, 127.0) == ("41113", "경기도 수원시 권선구")


def test_deadline_skips_uncached_lookups(tmp_path):
    def fake(url, params=None, headers=None):
        return json.dumps({"addresses": [{"x": "127.1", "y": "37.2"}]})

    g = Geocoder(tmp_path / "c.json", fetch=fake)
    assert g.geocode("cached") == (37.2, 127.1)
    g.deadline = 0  # 이미 지남
    assert g.geocode("cached") == (37.2, 127.1)
    assert g.geocode("new") is None and g.skipped == 1


def test_geocode_many_dedupes(tmp_path):
    calls = []

    def fake(url, params=None, headers=None):
        calls.append(params["query"])
        return json.dumps({"addresses": [{"x": "1", "y": "2"}]})

    g = Geocoder(tmp_path / "c.json", fetch=fake)
    assert g.geocode_many(["a", "b", "a"]) == {"a": (2.0, 1.0), "b": (2.0, 1.0)}
    assert sorted(calls) == ["a", "b"]


def test_reverse_403_stops_further_calls(tmp_path):
    import urllib.error
    calls = []

    def fake(url, params=None, headers=None):
        calls.append(url)
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)

    g = Geocoder(tmp_path / "c.json", fetch=fake)
    assert g.regions_within(37.5, 127.0, 3.0) == {}
    assert len(calls) == 1 and g.denied == {"reverse"}
