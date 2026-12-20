# 분양 차익 순위

분양 중이거나 곧 분양하는 아파트·오피스텔(오피스텔은 최근 30일 내 접수 마감분 포함)을 평형별로 비교하는 사이트입니다. 각 평형의 분양가를 **반경 3km 안 같은 유형·같은 평형의 최근 6개월 실거래 평균**과 비교해 차익이 큰 순으로 보여 줍니다. 전매제한 기간(추정)도 함께 보여 줍니다.

- 사이트: Render 정적 사이트 (게시 폴더 `site`). 매일 GitHub Actions가 `site/data/ranking.json`을 갱신해 올리면 Render가 자동으로 다시 배포합니다.
- 설계: `docs/design.md`
- 비교 기준값: `collector/config.py`
- 전매제한 규칙·규제지역 목록: `config/resale_rules.json` (제도가 바뀌면 이 파일만 수정)

## 처음 설정 (한 번만)

1. 이 저장소를 GitHub에 올립니다.
2. **Settings → Secrets and variables → Actions**에 다음 세 개를 넣습니다.
   - `DATA_GO_KR_SERVICE_KEY`: 공공데이터포털 인증키(일반 인증키). 다음 세 서비스를 활용 신청해야 합니다.
     - 한국부동산원 청약홈 분양정보 조회 서비스
     - 국토교통부 아파트 매매 실거래가 자료
     - 국토교통부 오피스텔 매매 실거래가 자료
   - `NAVER_MAP_CLIENT_ID`, `NAVER_MAP_CLIENT_SECRET`: 네이버 클라우드 플랫폼 → Maps Application의 Client ID / Client Secret (Geocoding, Reverse Geocoding 사용 설정)
3. Render에서 **New → Static Site**로 이 저장소를 연결합니다. Build Command는 비우고, Publish Directory는 `site`로 둡니다.
4. **Actions → daily-ranking → Run workflow**로 첫 실행을 합니다. 이후에는 매일 06:17(한국시간)에 자동으로 돌아갑니다.

첫 실행은 인근 단지 좌표를 모두 변환하느라 10~30분 걸립니다. 변환한 좌표는 `data/geocache.json`에 저장돼 다음 실행부터는 빨라집니다.

## 직접 실행

```bash
export DATA_GO_KR_SERVICE_KEY=... NAVER_MAP_CLIENT_ID=... NAVER_MAP_CLIENT_SECRET=...
python -m collector.main          # site/data/ranking.json 생성
python -m http.server -d site     # http://localhost:8000
python -m pytest -q tests
```

> 투자 권유가 아닙니다. 계약 전에 청약홈 입주자모집공고와 분양사무소에서 꼭 확인하세요.
