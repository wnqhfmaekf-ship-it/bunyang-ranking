import pytest

from collector.resale import estimate, in_region, load_rules


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def apt(sido, address, **flags):
    f = {"speculative": False, "adjusted": False, "price_cap": False, "public_land": False}
    f.update(flags)
    return {"kind": "apt", "sido": sido, "address": address, "flags": f, "url": "u"}


def test_in_region():
    assert in_region("경기", "경기도 성남시 분당구 정자동", "경기 성남시 분당구")
    assert not in_region("경기", "경기도 성남시 수정구", "경기 성남시 분당구")
    assert in_region("서울", "서울특별시 성동구", "서울")


@pytest.mark.parametrize("listing,months,basis", [
    (apt("경기", "경기도 수원시 권선구", public_land=True), 36, "수도권 공공택지·규제지역"),
    (apt("서울", "서울특별시 강남구", speculative=True), 36, "수도권 공공택지·규제지역"),
    (apt("경기", "경기도 부천시 원미구"), 12, "수도권 과밀억제권역"),
    (apt("인천", "인천광역시 강화군 강화읍"), 6, "수도권 그 외 지역"),
    (apt("경기", "경기도 평택시 고덕동"), 6, "수도권 그 외 지역"),
    (apt("부산", "부산광역시 해운대구", public_land=True), 12, "비수도권 공공택지·규제지역"),
    (apt("대전", "대전광역시 유성구"), 6, "광역시"),
    (apt("충남", "충청남도 천안시"), 0, "비수도권 그 외 지역"),
])
def test_apt_rules(rules, listing, months, basis):
    r = estimate(listing, rules)
    assert (r["months"], r["basis"], r["estimated"]) == (months, basis, True)


def test_apt_labels(rules):
    assert estimate(apt("경기", "경기도 수원시", public_land=True), rules)["label"] == "3년"
    assert estimate(apt("경기", "경기도 평택시"), rules)["label"] == "6개월"
    assert estimate(apt("충남", "충청남도 천안시"), rules)["label"] == "없음"


def test_officetel_rules(rules):
    o = {"kind": "officetel", "sido": "서울", "address": "서울특별시 성동구", "url": "u"}
    assert estimate(o, rules, total_units=142)["label"] == "등기 시까지"
    assert estimate(o, rules, total_units=17)["months"] == 0
    o2 = {"kind": "officetel", "sido": "경기", "address": "경기도 평택시", "url": "u"}
    assert estimate(o2, rules, total_units=500)["months"] == 0
