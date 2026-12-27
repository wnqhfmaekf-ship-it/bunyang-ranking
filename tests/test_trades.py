from collector.trades import TradeSource, parse_trades, recent_months

OK = """<?xml version="1.0"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>
<body><items>
<item><aptNm>힐스테이트수원파크포레</aptNm><buildYear>2024</buildYear><cdealType> </cdealType>
<dealAmount>85,500</dealAmount><dealDay>7</dealDay><dealMonth>10</dealMonth><dealYear>2026</dealYear>
<excluUseAr>84.9541</excluUseAr><jibun>465</jibun><umdNm>서둔동</umdNm></item>
<item><aptNm>취소된거래</aptNm><buildYear>2020</buildYear><cdealType>O</cdealType>
<dealAmount>10,000</dealAmount><dealDay>1</dealDay><dealMonth>10</dealMonth><dealYear>2026</dealYear>
<excluUseAr>84</excluUseAr><jibun>1</jibun><umdNm>서둔동</umdNm></item>
</items><totalCount>2</totalCount></body></response>"""

NOT_REGISTERED = """<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</errMsg>
<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"""


def test_parse_trades_strips_comma_and_drops_cancelled():
    rows, total = parse_trades(OK, "apt", "41113")
    assert total == 2
    assert len(rows) == 1
    r = rows[0]
    assert (r["price"], r["area"], r["build_year"], r["date"], r["name"]) == \
        (85500, 84.9541, 2024, "2026-10-07", "힐스테이트수원파크포레")


def test_recent_months_crosses_year():
    assert recent_months("2026-02-10", 3) == ["202602", "202601", "202512"]


def test_unregistered_key_marks_kind_broken_once():
    calls = []

    def f(url, params=None, headers=None):
        calls.append(url)
        return NOT_REGISTERED

    s = TradeSource(fetch=f)
    assert s.recent("officetel", "11200", "2026-12-20") == []
    assert len(calls) == 1
    assert "officetel" in s.broken and len(s.warnings) == 1


def test_deadline_stops_new_requests():
    calls = []
    s = TradeSource(fetch=lambda *a, **k: calls.append(1) or OK)
    s.deadline = 0
    assert s.recent("apt", "41113", "2026-12-20") == []
    assert calls == [] and s.skipped == 6


def test_failed_month_not_retried_in_same_run():
    calls = []

    def f(*a, **k):
        calls.append(1)
        raise OSError("timeout")

    s = TradeSource(fetch=f)
    s.prefetch("apt", ["41113"], "2026-12-20")
    s.recent("apt", "41113", "2026-12-20")
    assert len(calls) == 6


def test_server_down_stops_after_consecutive_failures():
    calls = []

    def f(*a, **k):
        calls.append(1)
        raise OSError("timed out")

    s = TradeSource(fetch=f)
    s.prefetch("apt", ["41113", "41115"], "2026-12-20", workers=1)
    assert s.down
    assert len(calls) == 9 and s.skipped == 3


def test_success_resets_failure_count():
    n = {"i": 0}

    def f(*a, **k):
        n["i"] += 1
        if n["i"] % 5 == 0:
            return OK
        raise OSError("timed out")

    s = TradeSource(fetch=f)
    s.prefetch("apt", ["41113", "41115"], "2026-12-20", workers=1)
    assert not s.down
