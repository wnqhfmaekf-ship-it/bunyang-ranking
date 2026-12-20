"""작은 HTTP 도우미. 테스트에서는 `fetch`를 바꿔 끼운다."""
import time
import urllib.error
import urllib.parse
import urllib.request


def fetch(url: str, params: dict | None = None, headers: dict | None = None,
          timeout: float = 30, retries: int = 3) -> str:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers or {})
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:  # 권한·요청 오류는 다시 해도 같다
                raise
            last = e
            time.sleep(2 * (attempt + 1))
        except Exception as e:  # 네트워크 오류는 잠깐 쉬고 다시 시도
            last = e
            time.sleep(2 * (attempt + 1))
    raise last
