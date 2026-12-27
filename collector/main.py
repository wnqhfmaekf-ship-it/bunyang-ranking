"""전체 흐름: 분양 공고 → 좌표 → 인근 실거래 → 비교 → ranking.json

실행: python -m collector.main
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

from . import config, http
from .applyhome import fetch_listings
from .geo import Geocoder
from .rank import compare, sort_rows
from .resale import estimate, load_rules
from .trades import TradeSource

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))


def address_candidates(address: str) -> list[str]:
    """공고 주소는 '…동 일원 …지구 내 B-3블록'처럼 길다. 뒤를 잘라 가며 시도한다."""
    a = re.split(r"[,(（]| 일원| 일대| 외 ", address)[0].strip()
    toks = a.split()
    return [" ".join(toks[:n]) for n in range(len(toks), 2, -1)] or [a]


def locate(geo: Geocoder, address: str):
    for q in address_candidates(address):
        c = geo.geocode(q)
        if c:
            return c
    return None


class DegradedRun(RuntimeError):
    """새 결과가 이전보다 크게 나빠서 저장하지 않음."""


def _ok_count(path: Path) -> int:
    try:
        return sum(r.get("gap") is not None for r in json.loads(path.read_text())["rows"])
    except Exception:
        return 0


def _age_hours(path: Path) -> float | None:
    """이전 결과가 만들어진 지 몇 시간 됐는지. 읽을 수 없으면 None."""
    try:
        made = dt.datetime.fromisoformat(json.loads(path.read_text())["generated_at"])
        return (dt.datetime.now(KST) - made).total_seconds() / 3600
    except Exception:
        return None


def run(today: str, out_path: Path, cache_path: Path, fetch=http.fetch, log=print,
        budget_minutes: float = config.BUDGET_MINUTES) -> dict:
    rules = load_rules()
    listings, warnings = fetch_listings(today, fetch=fetch)
    log(f"분양 공고 {len(listings)}건")
    geo = Geocoder(cache_path, fetch=fetch)
    geo.deadline = time.monotonic() + budget_minutes * 60
    trades_src = TradeSource(fetch=fetch, log=log)
    trades_src.deadline = time.monotonic() + config.TRADES_BUDGET_MINUTES * 60
    this_year = int(today[:4])
    rows = []

    for i, l in enumerate(listings, 1):
        log(f"[{i}/{len(listings)}] {l['name']}")
        center = locate(geo, l["address"])
        region = geo.region(*center) if center else None
        resale = estimate(l, rules, total_units=l.get("units"))
        trades = []
        if center:
            regions = geo.regions_within(*center, config.RADIUS_KM)
            trades_src.prefetch(l["kind"], regions, today)
            # 좌표 변환은 비교에 쓸 수 있는 평형만 (호출 수 절약)
            cands = [(t, f"{regions[sgg]} {t['umd']} {t['jibun']}")
                     for sgg in regions for t in trades_src.recent(l["kind"], sgg, today)
                     if any(abs(t["area"] - m["area"]) <= config.AREA_TOLERANCE for m in l["models"])]
            is_new = lambda t: t["build_year"] and t["build_year"] >= this_year - config.MAX_AGE_YEARS

            def attach(group):
                coords = geo.geocode_many(addr for _, addr in group)
                return [{**t, "lat": coords[a][0], "lng": coords[a][1]} for t, a in group if coords.get(a)]

            # 신축부터 위치를 찾고, 신축 비교 대상이 없는 평형이 있을 때만 구축까지 찾는다
            trades = attach([c for c in cands if is_new(c[0])])
            if any(compare(m["area"], m["price"], l["kind"], center, trades, this_year)["samples"] == 0
                   for m in l["models"]):
                trades += attach([c for c in cands if not is_new(c[0])])
            log(f"    시군구 {len(regions)}곳, 후보 거래 {len(cands)}건, 위치 확인 {len(trades)}건")
        for m in l["models"]:
            stats = compare(m["area"], m["price"], l["kind"], center, trades, this_year) if center else \
                {"market": None, "gap": None, "rate": None, "samples": 0, "old_included": False,
                 "low_sample": False, "complexes": []}
            if not center:
                status = "no_coords"
            elif l["kind"] in trades_src.broken:
                status = "trades_unavailable"
            elif stats["gap"] is None:
                status = "no_trades"
            else:
                status = "ok"
            rows.append({
                "id": f"{l['id']}-{int(m['area'])}", "kind": l["kind"], "name": l["name"],
                "sido": l["sido"], "sgg": region[1] if region else "", "address": l["address"],
                "area": round(m["area"], 2), "types": m["types"], "price": m["price"],
                **stats, "status": status, "resale": resale,
                "notice_date": l["notice_date"], "receipt_start": l["receipt_start"],
                "receipt_end": l["receipt_end"], "closed": l.get("closed", False), "move_in": l["move_in"], "url": l["url"],
                "flags": l["flags"],
            })
        geo.save()

    warnings += trades_src.warnings
    names = {"geocode": "Geocoding", "reverse": "Reverse Geocoding"}
    for api in sorted(geo.denied):
        warnings.append(f"네이버 지도 {names[api]} 사용 권한이 없어요(401/403). 네이버 클라우드 콘솔 → Maps → Application에서 "
                        f"{names[api]}를 켜 주세요.")
    if trades_src.skipped:
        warnings.append(f"시간 제한으로 실거래 {trades_src.skipped}개월치를 받지 못했어요. 다음 갱신 때 다시 받습니다.")
    if geo.skipped:
        warnings.append(f"시간 제한으로 위치 확인을 {geo.skipped}건 건너뛰었어요. 다음 갱신 때 이어서 채워집니다.")
    if geo.failures:
        warnings.append(f"좌표 변환 실패 {geo.failures}건")
    result = {
        "generated_at": dt.datetime.now(KST).isoformat(timespec="minutes"),
        "criteria": {"radius_km": config.RADIUS_KM, "area_tolerance": config.AREA_TOLERANCE,
                     "months": config.MONTHS, "max_age_years": config.MAX_AGE_YEARS,
                     "min_samples": config.MIN_SAMPLES},
        "warnings": sorted(set(warnings)),
        "rows": sort_rows(rows),
    }
    ok_new = sum(r["gap"] is not None for r in rows)
    ok_old = _ok_count(out_path)
    if ok_new == 0 or (ok_old and ok_new < ok_old * config.MIN_KEEP_RATIO):
        log(f"차익이 계산된 평형이 {ok_old}개 → {ok_new}개로 크게 줄었어요. 자료 서버 장애로 보고 이전 결과를 유지합니다.")
        for w in result["warnings"]:
            log("경고: " + w)
        raise DegradedRun(ok_old, ok_new)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    log(f"저장: {out_path} ({len(rows)}행, 경고 {len(result['warnings'])}건)")
    return result


def main(argv=None):
    sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser()
    p.add_argument("--today", default=dt.datetime.now(KST).strftime("%Y-%m-%d"))
    p.add_argument("--out", type=Path, default=ROOT / "site" / "data" / "ranking.json")
    p.add_argument("--cache", type=Path, default=ROOT / "data" / "geocache.json")
    a = p.parse_args(argv)
    try:
        r = run(a.today, a.out, a.cache)
    except DegradedRun:
        age = _age_hours(a.out)
        if age is not None and age < config.FRESH_HOURS:
            # 사이트에는 아직 새 결과가 있으니 실패로 표시하지 않는다 (다음 실행에서 다시 시도)
            print(f"::warning::자료 서버 장애로 이번 갱신은 건너뛰었어요. 사이트는 {age:.0f}시간 전 결과를 그대로 보여 줍니다.")
            return
        sys.exit(1)
    for w in r["warnings"]:
        print("경고:", w, file=sys.stderr)


if __name__ == "__main__":
    main()
