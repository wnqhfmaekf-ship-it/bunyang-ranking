"""네이버 지도 API 응답 상태 진단 (키 값은 출력하지 않는다)."""
import os
import urllib.error
import urllib.parse
import urllib.request

H = {"x-ncp-apigw-api-key-id": os.environ.get("NAVER_MAP_CLIENT_ID", ""),
     "x-ncp-apigw-api-key": os.environ.get("NAVER_MAP_CLIENT_SECRET", ""), "Accept": "application/json"}
URLS = {
    "geocode": "https://maps.apigw.ntruss.com/map-geocode/v2/geocode?" + urllib.parse.urlencode({"query": "경기도 수원시 권선구 금곡동"}),
    "reverse": "https://maps.apigw.ntruss.com/map-reversegeocode/v2/gc?coords=126.95,37.27&orders=legalcode&output=json",
}
for name, url in URLS.items():
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
            print(name, r.status, r.read().decode()[:1500])
    except urllib.error.HTTPError as e:
        print(name, "HTTP", e.code, e.read().decode()[:500])
    except Exception as e:
        print(name, "ERR", type(e).__name__, e)
