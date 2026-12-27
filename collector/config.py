"""비교 기준값. 바꾸고 싶으면 여기만 고친다."""

RADIUS_KM = 3.0          # 인근 범위
AREA_TOLERANCE = 5.0     # 같은 평형: 전용면적 ±5㎡
MONTHS = 6               # 최근 6개월 실거래
MAX_AGE_YEARS = 15       # 준공 15년 이내 단지만 비교 (없으면 해제)
MIN_SAMPLES = 3          # 이보다 적으면 "표본 적음"

OFFICETEL_GRACE_DAYS = 30  # 오피스텔은 접수 마감 후 이 기간까지 표시 (선착순 분양이 이어지는 경우가 많음)

WORKERS = 8              # 동시에 보내는 요청 수 (좌표 변환)
TRADE_WORKERS = 3        # 실거래 조회 동시 요청 수 (공공데이터포털은 많이 보내면 연결을 끊는다)
TRADES_BUDGET_MINUTES = 50  # 실거래 조회 전체 시간 제한
TRADES_DOWN_AFTER = 9    # 실거래 조회가 연달아 이만큼 네트워크 오류면 서버 장애로 보고 이번 실행에서 멈춤
FRESH_HOURS = 30         # 이전 결과가 이 시간 안에 만들어졌으면, 이번 실행이 장애로 멈춰도 실패로 표시하지 않음
MIN_KEEP_RATIO = 0.5     # 차익 계산된 평형이 이전의 절반 미만이면 저장하지 않고 이전 결과 유지
BUDGET_MINUTES = 40      # 이 시간이 지나면 새 좌표 변환을 멈춘다 (다음 실행에서 이어감)

APPLYHOME_BASE = "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1"
RTMS_BASE = "https://apis.data.go.kr/1613000"
RTMS_ENDPOINTS = {
    "apt": "RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
    "officetel": "RTMSDataSvcOffiTrade/getRTMSDataSvcOffiTrade",
}
NAVER_GEOCODE = "https://maps.apigw.ntruss.com/map-geocode/v2/geocode"
NAVER_REVERSE = "https://maps.apigw.ntruss.com/map-reversegeocode/v2/gc"
