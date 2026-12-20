from collector.rank import compare, sort_rows

C = (37.5, 127.0)


def t(price, area=84.9, build_year=2020, lat=37.51, lng=127.0, kind="apt", name="A", cancelled=False):
    return {"kind": kind, "price": price, "area": area, "build_year": build_year, "lat": lat, "lng": lng,
            "name": name, "umd": "동", "jibun": name, "date": "2026-10-01"}


def test_filters_kind_radius_area_and_averages():
    trades = [t(90000), t(100000, name="B"), t(110000, area=79.0),   # 79.0은 84.98-5 밖
              t(500000, lat=37.6),                                     # 약 11km 밖
              t(1, kind="officetel")]
    r = compare(84.98, 70000, "apt", C, trades, 2026)
    assert (r["market"], r["gap"], r["samples"]) == (95000, 25000, 2)
    assert r["rate"] == round(25000 / 70000, 4)
    assert r["low_sample"] is True and r["old_included"] is False
    assert [c["name"] for c in r["complexes"]] == ["A", "B"]


def test_three_km_boundary():
    # 위도 0.027도 ≈ 3.0km
    assert compare(84, 1, "apt", C, [t(5, area=84, lat=37.5 + 0.0269)], 2026)["samples"] == 1
    assert compare(84, 1, "apt", C, [t(5, area=84, lat=37.5 + 0.0275)], 2026)["samples"] == 0


def test_prefers_newer_buildings_and_falls_back():
    r = compare(84, 50000, "apt", C, [t(90000, area=84, build_year=2015), t(60000, area=84, build_year=1990)], 2026)
    assert r["market"] == 90000 and r["old_included"] is False
    r = compare(84, 50000, "apt", C, [t(60000, area=84, build_year=1990)], 2026)
    assert r["market"] == 60000 and r["old_included"] is True


def test_no_trades_gives_empty_gap():
    r = compare(84, 50000, "apt", C, [], 2026)
    assert r["gap"] is None and r["samples"] == 0 and r["low_sample"] is False


def test_sort_rows_puts_unknown_last():
    rows = sort_rows([{"gap": None}, {"gap": 10}, {"gap": 30}, {"gap": -5}])
    assert [r["gap"] for r in rows] == [30, 10, -5, None]
    assert [r["rank"] for r in rows] == [1, 2, 3, None]
