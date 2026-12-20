"""분양가와 인근 실거래를 비교해 순위 행을 만든다."""
from collections import defaultdict

from . import config
from .geo import haversine_km


def compare(area: float, price: int, kind: str, center: tuple[float, float],
            trades: list[dict], this_year: int) -> dict:
    """trades: lat/lng가 붙은 거래들. 같은 유형·반경·평형만 골라 평균을 낸다."""
    lat, lng = center
    nearby = []
    for t in trades:
        if t["kind"] != kind or abs(t["area"] - area) > config.AREA_TOLERANCE:
            continue
        d = haversine_km(lat, lng, t["lat"], t["lng"])
        if d <= config.RADIUS_KM:
            nearby.append({**t, "dist": d})
    newer = [t for t in nearby if t["build_year"] and t["build_year"] >= this_year - config.MAX_AGE_YEARS]
    use = newer or nearby
    out = {"market": None, "gap": None, "rate": None, "samples": len(use),
           "old_included": bool(nearby) and not newer,
           "low_sample": 0 < len(use) < config.MIN_SAMPLES, "complexes": []}
    if not use:
        return out
    market = round(sum(t["price"] for t in use) / len(use))
    out.update(market=market, gap=market - price, rate=round((market - price) / price, 4))
    groups = defaultdict(list)
    for t in use:
        groups[(t["name"], t["umd"], t["jibun"])].append(t)
    out["complexes"] = sorted(({
        "name": name, "umd": umd, "dist_km": round(ts[0]["dist"], 2), "count": len(ts),
        "avg": round(sum(t["price"] for t in ts) / len(ts)), "build_year": ts[0]["build_year"],
        "last_date": max(t["date"] for t in ts),
    } for (name, umd, _), ts in groups.items()), key=lambda c: c["dist_km"])[:15]
    return out


def sort_rows(rows: list[dict]) -> list[dict]:
    """차익 큰 순. 차익을 모르는 행은 맨 아래."""
    rows = sorted(rows, key=lambda r: (r["gap"] is None, -(r["gap"] or 0)))
    rank = 0
    for r in rows:
        if r["gap"] is not None:
            rank += 1
            r["rank"] = rank
        else:
            r["rank"] = None
    return rows
