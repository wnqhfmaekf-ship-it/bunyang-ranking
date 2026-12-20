"""전매제한 기간 추정."""
import json
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "resale_rules.json"

# 정렬용 값: 개월 수. '소유권이전등기까지'는 사실상 입주 때까지라 가장 길게 둔다.
UNTIL_REGISTRATION = 99


def load_rules(path: Path = RULES_PATH) -> dict:
    return json.loads(Path(path).read_text())


def in_region(sido: str, address: str, pattern: str) -> bool:
    """pattern '경기 성남시 분당구': 첫 단어는 시·도 약칭, 나머지는 주소에 모두 있어야 한다."""
    head, *rest = pattern.split()
    return sido == head and all(tok in address for tok in rest)


def _any(sido, address, patterns):
    return any(in_region(sido, address, p) for p in patterns)


def _label(months: int) -> str:
    if months == 0:
        return "없음"
    if months % 12 == 0:
        return f"{months // 12}년"
    return f"{months}개월"


def estimate(listing: dict, rules: dict, total_units: int | None = None) -> dict:
    sido, addr = listing.get("sido", ""), listing.get("address", "")
    base = {"estimated": True, "url": listing.get("url")}
    if listing["kind"] == "officetel":
        regulated = _any(sido, addr, rules["regulated_regions"])
        if regulated and (total_units or 0) >= rules["officetel"]["regulated_min_units"]:
            return {**base, "months": UNTIL_REGISTRATION, "label": "등기 시까지",
                    "basis": "규제지역 100실 이상 오피스텔"}
        return {**base, "months": 0, "label": "1회 전매 가능",
                "basis": "규제지역 100실 미만 또는 비규제지역 (사용승인 전 2인 이상 전매 금지)"}

    f = listing.get("flags") or {}
    regulated_or_public = f.get("speculative") or f.get("adjusted") or f.get("public_land")
    if sido in rules["capital_sido"]:
        r = rules["apt"]["capital"]
        if regulated_or_public:
            m, basis = r["regulated_or_public"], "수도권 공공택지·규제지역"
        elif _any(sido, addr, rules["overcrowded_regions"]) and not _any(sido, addr, rules["overcrowded_exclude"]):
            m, basis = r["overcrowded"], "수도권 과밀억제권역"
        else:
            m, basis = r["other"], "수도권 그 외 지역"
    else:
        r = rules["apt"]["noncapital"]
        if regulated_or_public:
            m, basis = r["regulated_or_public"], "비수도권 공공택지·규제지역"
        elif sido in rules["metro_sido"]:
            m, basis = r["metro_city"], "광역시"
        else:
            m, basis = r["other"], "비수도권 그 외 지역"
    return {**base, "months": m, "label": _label(m), "basis": basis}
