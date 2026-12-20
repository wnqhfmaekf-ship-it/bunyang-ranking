"""청약홈 분양정보 (아파트, 오피스텔)."""
import datetime as dt
import json
import math
import os

from . import config, http

KIND_KO = {"apt": "아파트", "officetel": "오피스텔"}

# (목록 API, 평형 API, 접수마감 필드)
SOURCES = {
    "apt": ("getAPTLttotPblancDetail", "getAPTLttotPblancMdl", "RCEPT_ENDDE", "RCEPT_BGNDE"),
    "officetel": ("getUrbtyOfctlLttotPblancDetail", "getUrbtyOfctlLttotPblancMdl",
                  "SUBSCRPT_RCEPT_ENDDE", "SUBSCRPT_RCEPT_BGNDE"),
}


def _get_all(fetch, endpoint: str, cond: dict) -> list[dict]:
    rows, page = [], 1
    while True:
        params = {"serviceKey": os.environ.get("DATA_GO_KR_SERVICE_KEY", ""),
                  "page": page, "perPage": 100, "returnType": "JSON"}
        params.update({f"cond[{k}]": v for k, v in cond.items()})
        d = json.loads(fetch(f"{config.APPLYHOME_BASE}/{endpoint}", params))
        data = d.get("data") or []
        rows += data
        if not data or len(rows) >= d.get("matchCount", 0):
            return rows
        page += 1


def parse_area(house_ty: str) -> float | None:
    """'084.9800A' → 84.98"""
    digits = "".join(c for c in (house_ty or "") if c.isdigit() or c == ".")
    try:
        return float(digits)
    except ValueError:
        return None


def _to_int(v) -> int | None:
    try:
        return int(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def group_models(models: list[tuple[float | None, int | None, str]]) -> list[dict]:
    """같은 전용면적(정수 ㎡)의 A/B 타입은 합치고 최고가를 쓴다."""
    groups: dict[int, dict] = {}
    for area, price, label in models:
        if area is None or not price:
            continue
        k = math.floor(area)
        g = groups.setdefault(k, {"area": area, "price": price, "types": []})
        g["area"] = max(g["area"], area)
        g["price"] = max(g["price"], price)
        g["types"].append(label)
    return [groups[k] for k in sorted(groups)]


def _flags(r: dict) -> dict:
    return {
        "speculative": r.get("SPECLT_RDN_EARTH_AT") == "Y",          # 투기과열지구
        "adjusted": r.get("MDAT_TRGET_AREA_SECD") not in (None, "", "N"),  # 조정대상지역
        "price_cap": r.get("PARCPRC_ULS_AT") == "Y",                 # 분양가상한제
        "public_land": r.get("PUBLIC_HOUSE_EARTH_AT") == "Y" or r.get("LRSCL_BLDLND_AT") == "Y",
    }


def fetch_listings(today: str, fetch=http.fetch) -> tuple[list[dict], list[str]]:
    """접수 마감일이 today(YYYY-MM-DD) 이후인 공고. 오피스텔은 마감 후 OFFICETEL_GRACE_DAYS까지. (목록, 경고)"""
    listings, warnings = [], []
    for kind, (list_ep, model_ep, end_field, start_field) in SOURCES.items():
        since = today
        if kind == "officetel":
            since = (dt.date.fromisoformat(today) - dt.timedelta(days=config.OFFICETEL_GRACE_DAYS)).isoformat()
        try:
            details = _get_all(fetch, list_ep, {f"{end_field}::GTE": since})
        except Exception as e:
            warnings.append(f"{KIND_KO[kind]} 분양 목록을 받지 못했습니다: {e}")
            continue
        for r in details:
            if kind == "apt" and r.get("RENT_SECD") not in (None, "0"):
                continue  # 임대 제외
            if kind == "officetel" and r.get("HOUSE_DTL_SECD") != "02":
                continue  # 도시형·생활숙박·민간임대 제외
            try:
                raw = _get_all(fetch, model_ep, {"HOUSE_MANAGE_NO::EQ": r["HOUSE_MANAGE_NO"]})
            except Exception as e:
                warnings.append(f"{r.get('HOUSE_NM')} 평형 정보를 받지 못했습니다: {e}")
                continue
            if kind == "apt":
                models = [(parse_area(m.get("HOUSE_TY")), _to_int(m.get("LTTOT_TOP_AMOUNT")),
                           (m.get("HOUSE_TY") or "").lstrip("0")) for m in raw]
            else:
                models = [(parse_area(m.get("EXCLUSE_AR")), _to_int(m.get("SUPLY_AMOUNT")),
                           m.get("TP") or "") for m in raw]
            listings.append({
                "id": f"{kind}-{r['HOUSE_MANAGE_NO']}-{r.get('PBLANC_NO')}",
                "kind": kind,
                "name": r.get("HOUSE_NM"),
                "address": r.get("HSSPLY_ADRES") or "",
                "sido": r.get("SUBSCRPT_AREA_CODE_NM") or "",
                "url": r.get("PBLANC_URL"),
                "notice_date": r.get("RCRIT_PBLANC_DE"),
                "receipt_start": r.get(start_field),
                "receipt_end": r.get(end_field),
                "closed": bool(r.get(end_field)) and r.get(end_field) < today,
                "move_in": r.get("MVN_PREARNGE_YM"),
                "units": r.get("TOT_SUPLY_HSHLDCO"),
                "flags": _flags(r) if kind == "apt" else None,
                "models": group_models(models),
            })
    return listings, warnings
