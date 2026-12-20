import json

from collector.main import address_candidates, run
from tests.test_applyhome import APT_DETAIL, APT_MODELS, page
from tests.test_trades import NOT_REGISTERED

TRADES = """<?xml version="1.0"?><response><header><resultCode>000</resultCode></header><body><items>
<item><aptNm>근처신축</aptNm><buildYear>2022</buildYear><dealAmount>95,000</dealAmount><dealDay>1</dealDay>
<dealMonth>11</dealMonth><dealYear>2026</dealYear><excluUseAr>84.9</excluUseAr><jibun>10</jibun><umdNm>금곡동</umdNm></item>
<item><aptNm>먼단지</aptNm><buildYear>2022</buildYear><dealAmount>300,000</dealAmount><dealDay>1</dealDay>
<dealMonth>11</dealMonth><dealYear>2026</dealYear><excluUseAr>84.9</excluUseAr><jibun>99</jibun><umdNm>먼동</umdNm></item>
</items><totalCount>2</totalCount></body></response>"""


def fake(url, params=None, headers=None):
    if url.endswith("getAPTLttotPblancDetail"):
        return page([APT_DETAIL])
    if url.endswith("getAPTLttotPblancMdl"):
        return page(APT_MODELS)
    if "Urbty" in url:
        return page([])
    if "RTMSDataSvcAptTrade" in url:
        return TRADES if params["DEAL_YMD"] == "202611" else page_empty()
    if "map-geocode" in url:
        q = params["query"]
        if q.endswith("먼동 99"):
            return json.dumps({"addresses": [{"y": "37.40", "x": "127.0"}]})   # 약 11km
        if "실패" in q:
            return json.dumps({"addresses": []})
        return json.dumps({"addresses": [{"y": "37.2700", "x": "126.9500"}]})
    if "reversegeocode" in url:
        return json.dumps({"results": [{"code": {"id": "4111312345"},
                                        "region": {"area1": {"name": "경기도"}, "area2": {"name": "수원시 권선구"}}}]})
    raise AssertionError(url)


def page_empty():
    return '<response><header><resultCode>000</resultCode></header><body><items/><totalCount>0</totalCount></body></response>'


def test_address_candidates_trims_long_notice_address():
    c = address_candidates("경기도 수원시 권선구 금곡동, 당수동 일원 수원당수 공공주택지구 내 B-3블록")
    assert c == ["경기도 수원시 권선구 금곡동", "경기도 수원시 권선구"]


def test_run_end_to_end(tmp_path):
    out = tmp_path / "ranking.json"
    r = run("2026-12-20", out, tmp_path / "geo.json", fetch=fake, log=lambda *_: None)
    saved = json.loads(out.read_text())
    assert saved["rows"] == r["rows"]
    top = r["rows"][0]
    assert (top["area"], top["price"], top["market"], top["gap"]) == (84.98, 73000, 95000, 22000)
    assert top["rank"] == 1 and top["status"] == "ok" and top["sgg"] == "경기도 수원시 권선구"
    assert top["resale"]["label"] == "3년"
    assert [c["name"] for c in top["complexes"]] == ["근처신축"]
    small = [x for x in r["rows"] if x["area"] == 59.0][0]
    assert small["status"] == "no_trades" and small["rank"] is None


def test_old_buildings_geocoded_only_when_no_new(tmp_path):
    queries = []

    def f(url, params=None, headers=None):
        if "map-geocode" in url:
            queries.append(params["query"])
        if "RTMSDataSvcAptTrade" in url and params["DEAL_YMD"] == "202611":
            return TRADES.replace("<buildYear>2022</buildYear><dealAmount>300,000",
                                  "<buildYear>1990</buildYear><dealAmount>300,000")
        return fake(url, params, headers)

    run("2026-12-20", tmp_path / "o.json", tmp_path / "g.json", fetch=f, log=lambda *_: None)
    # 84㎡는 신축 비교 대상이 있지만 59㎡는 없으므로 구축(먼동 99)도 찾는다
    assert any(q.endswith("먼동 99") for q in queries)


def test_budget_zero_logs_skip_and_keeps_previous(tmp_path):
    import pytest
    from collector.main import DegradedRun
    logs = []
    with pytest.raises(DegradedRun):
        run("2026-12-20", tmp_path / "o.json", tmp_path / "g.json", fetch=fake,
            log=logs.append, budget_minutes=0)
    assert any("시간 제한" in l for l in logs)


def test_reverse_denied_is_reported(tmp_path):
    import urllib.error

    def f(url, params=None, headers=None):
        if "reversegeocode" in url:
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        return fake(url, params, headers)

    import pytest
    from collector.main import DegradedRun
    logs = []
    with pytest.raises(DegradedRun):
        run("2026-12-20", tmp_path / "o.json", tmp_path / "g.json", fetch=f, log=logs.append)
    assert any("Reverse Geocoding" in l for l in logs)


def test_degraded_run_keeps_previous_result(tmp_path):
    import pytest
    from collector.main import DegradedRun
    out = tmp_path / "o.json"
    run("2026-12-20", out, tmp_path / "g.json", fetch=fake, log=lambda *_: None)
    before = out.read_text()

    def broken(url, params=None, headers=None):
        if "RTMSDataSvcAptTrade" in url:
            raise OSError("server down")
        return fake(url, params, headers)

    with pytest.raises(DegradedRun):
        run("2026-12-20", out, tmp_path / "g.json", fetch=broken, log=lambda *_: None)
    assert out.read_text() == before


def test_all_empty_result_is_not_saved_even_without_previous(tmp_path):
    import pytest
    from collector.main import DegradedRun

    def broken(url, params=None, headers=None):
        if "RTMSDataSvcAptTrade" in url:
            raise OSError("server down")
        return fake(url, params, headers)

    with pytest.raises(DegradedRun):
        run("2026-12-20", tmp_path / "o.json", tmp_path / "g.json", fetch=broken, log=lambda *_: None)
    assert not (tmp_path / "o.json").exists()
