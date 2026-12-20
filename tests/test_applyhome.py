import json

from collector.applyhome import fetch_listings, group_models, parse_area

APT_DETAIL = {"HOUSE_MANAGE_NO": "2026000648", "PBLANC_NO": "2026000648", "HOUSE_NM": "수원당수 B-3",
              "HSSPLY_ADRES": "경기도 수원시 권선구 금곡동", "SUBSCRPT_AREA_CODE_NM": "경기",
              "RCEPT_BGNDE": "2026-12-28", "RCEPT_ENDDE": "2026-12-30", "RENT_SECD": "0",
              "SPECLT_RDN_EARTH_AT": "N", "MDAT_TRGET_AREA_SECD": "N", "PARCPRC_ULS_AT": "Y",
              "PUBLIC_HOUSE_EARTH_AT": "Y", "LRSCL_BLDLND_AT": "Y", "PBLANC_URL": "u"}
APT_MODELS = [{"HOUSE_TY": "084.9800A", "LTTOT_TOP_AMOUNT": "72515"},
              {"HOUSE_TY": "084.9700B", "LTTOT_TOP_AMOUNT": "73000"},
              {"HOUSE_TY": "059.0000A", "LTTOT_TOP_AMOUNT": "50801"}]
OFFI_DETAILS = [{"HOUSE_MANAGE_NO": "2026950102", "PBLANC_NO": "2026950102", "HOUSE_NM": "어반홈스",
                 "HOUSE_DTL_SECD": "02", "SUBSCRPT_RCEPT_ENDDE": "2026-12-25", "HSSPLY_ADRES": "서울 성동구"},
                {"HOUSE_MANAGE_NO": "1", "PBLANC_NO": "1", "HOUSE_NM": "도시형", "HOUSE_DTL_SECD": "01"}]
OFFI_MODELS = [{"EXCLUSE_AR": "35.8300", "SUPLY_AMOUNT": "59520", "TP": "35A"}]


def page(data):
    return json.dumps({"data": data, "matchCount": len(data)})


def fake_fetch(url, params=None, headers=None):
    if url.endswith("getAPTLttotPblancDetail"):
        assert params["cond[RCEPT_ENDDE::GTE]"] == "2026-12-20"
        return page([APT_DETAIL])
    if url.endswith("getAPTLttotPblancMdl"):
        return page(APT_MODELS)
    if url.endswith("getUrbtyOfctlLttotPblancDetail"):
        assert params["cond[SUBSCRPT_RCEPT_ENDDE::GTE]"] == "2026-11-20"  # 30일 전까지
        return page(OFFI_DETAILS)
    if url.endswith("getUrbtyOfctlLttotPblancMdl"):
        assert params["cond[HOUSE_MANAGE_NO::EQ]"] == "2026950102"
        return page(OFFI_MODELS)
    raise AssertionError(url)


def test_parse_area():
    assert parse_area("084.9800A") == 84.98
    assert parse_area("35.8300") == 35.83
    assert parse_area(None) is None


def test_group_models_merges_types_and_takes_max_price():
    g = group_models([(84.98, 72515, "84A"), (84.97, 73000, "84B"), (59.0, 50801, "59A"), (60.0, None, "x")])
    assert [(x["area"], x["price"]) for x in g] == [(59.0, 50801), (84.98, 73000)]
    assert g[1]["types"] == ["84A", "84B"]


def test_fetch_listings_apt_and_officetel_only():
    listings, warnings = fetch_listings("2026-12-20", fetch=fake_fetch)
    assert warnings == []
    assert [l["kind"] for l in listings] == ["apt", "officetel"]
    apt, offi = listings
    assert apt["flags"] == {"speculative": False, "adjusted": False, "price_cap": True, "public_land": True}
    assert [m["price"] for m in apt["models"]] == [50801, 73000]
    assert offi["models"][0]["area"] == 35.83 and offi["flags"] is None
    assert apt["closed"] is False and offi["closed"] is False


def test_officetel_closed_flag():
    def f(url, params=None, headers=None):
        if url.endswith("getUrbtyOfctlLttotPblancDetail"):
            return page([{**OFFI_DETAILS[0], "SUBSCRPT_RCEPT_ENDDE": "2026-12-15"}])
        return fake_fetch(url, params, headers)
    listings, _ = fetch_listings("2026-12-20", fetch=f)
    assert [l["closed"] for l in listings if l["kind"] == "officetel"] == [True]


def test_officetel_failure_keeps_apt():
    def f(url, params=None, headers=None):
        if "Urbty" in url:
            raise OSError("401")
        return fake_fetch(url, params, headers)
    listings, warnings = fetch_listings("2026-12-20", fetch=f)
    assert [l["kind"] for l in listings] == ["apt"]
    assert len(warnings) == 1
