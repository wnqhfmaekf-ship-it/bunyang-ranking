# 분양 차익 순위 사이트 구현 계획

**Goal:** 분양 중·예정인 아파트·오피스텔을 평형별로 보여 주는 정적 사이트를 만든다. 각 평형의 분양가를 반경 3km 안의 같은 유형·같은 평형 실거래 평균과 비교하고, 전매제한 기간도 함께 보여 준다. 데이터는 매일 갱신한다.
**Architecture:** Python 표준 라이브러리만 쓰는 수집기가 `site/data/ranking.json`을 만든다. `site/index.html` 한 장이 이 파일을 읽어 표·필터·정렬을 처리한다. GitHub Actions가 매일 수집기를 실행하고 GitHub Pages로 배포한다.
**Tech Stack:** Python 3.11+ (stdlib), pytest, 바닐라 HTML/JS.
**Spec:** `docs/design.md`

## Global Constraints
- 반경 3km, 전용면적 ±5㎡, 최근 6개월, 준공 15년 이내(비교 대상이 없으면 연식 제한 해제 + `old_included`), 표본 3건 미만이면 `low_sample`.
- 분양가는 같은 평형 안의 최고가. 금액 단위는 만원.
- 아파트는 아파트끼리, 오피스텔은 오피스텔끼리 비교한다.
- 전매제한은 `config/resale_rules.json`으로 계산하고 항상 `estimated: true`와 공고 URL을 함께 둔다.
- 인증키는 환경변수로만 받는다: `DATA_GO_KR_SERVICE_KEY`, `NAVER_MAP_CLIENT_ID`, `NAVER_MAP_CLIENT_SECRET`.

## Review Focus
1. 해제(취소)된 거래(`cdealType`='O')는 평균에서 뺀다.
2. 어느 API 하나가 실패하면(오피스텔 키 미등록 등) 그 유형만 "자료 없음"으로 두고 나머지는 계속 만든다.
3. 좌표 변환에 실패한 단지는 비교에서 빠지고, 전체 실행은 멈추지 않는다.
4. 같은 전용면적의 A/B 타입은 한 행으로 합치고, 가격은 최고가를 쓴다.
5. 인근 거래가 0건이면 차익을 비우고 맨 아래로 정렬한다.

## Tasks
1. `collector/config.py`, `collector/geo.py`: 거리 계산(haversine), 반경 둘레 점 만들기, 네이버 Geocoding/Reverse 클라이언트, 좌표 캐시(`data/geocache.json`). 테스트: 서울시청↔광화문 거리, 둘레 점 8개가 모두 약 3km.
2. `collector/applyhome.py`: 청약홈 APT·오피스텔 목록과 평형 수집, 접수 마감일이 오늘 이후인 공고만 남긴다. `HOUSE_TY` "084.9800A"는 84.98로 변환한다. 테스트는 실제 응답 형태의 고정 데이터로 한다.
3. `collector/trades.py`: 아파트·오피스텔 실거래 XML 파싱(금액의 쉼표 제거, 해제 거래 제외). API 오류는 예외로 올리지 않고 `[]`와 경고를 돌려준다.
4. `collector/resale.py` + `config/resale_rules.json`: 수도권/비수도권 × 공공택지·규제지역 / 과밀억제권역 / 광역시 / 그 외, 오피스텔은 규제지역 여부로 판단. 테스트는 각 분기 1개씩.
5. `collector/rank.py`: 비교·집계 → 행 목록. 테스트는 Review Focus 1, 4, 5와 연식 fallback, 표본 부족 표시.
6. `collector/main.py`: 전체 흐름 조립 + `ranking.json` 저장. 테스트는 HTTP를 가짜로 바꾼 통합 테스트 1개.
7. `site/index.html`: 표, 필터(유형/시·도/시·군·구/전용/전매제한), 정렬, 행 펼침 상세, 하단 안내 문구.
8. `.github/workflows/daily.yml`, `README.md`: 매일 06:17 KST 실행, Pages 배포, Secrets 설정 방법.
