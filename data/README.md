# 데이터 목록 및 출처

원본 데이터는 `data/raw/`에 두고 수정하지 않는다. 파일 추가 시 출처 URL과 수집일을 기록한다.

## 1. 수집 완료 (`2026-11-25`)

| 구분 | 파일 경로 | 출처 | 행 수 / 크기 | 비고 |
|---|---|---|---|---|
| 폭염 인프라 | `data/raw/seoul_opendata/seoul_cooling_shelters.csv` | 서울 열린데이터광장 (`TbGtnHwcwP`) | 3,938행 | 서울시 무더위쉼터 전체 |
| 강우 관측 | `data/raw/seoul_opendata/seoul_rainfall_stations.csv` | 서울 열린데이터광장 (`ListRainfallService`) | 5,000행 | 서울시 강우량 관측소 최신 샘플 |
| 하천 수위 | `data/raw/seoul_opendata/seoul_river_stage.csv` | 서울 열린데이터광장 (`ListRiverStageService`) | 22행 | 서울시 하천 수위 관측소 전체 |
| 스마트시티 센서 | `data/raw/seoul_opendata/seoul_sdot_env_sample.csv` | 서울 열린데이터광장 (`IotVdata017`) | 5,000행 | S-DoT 환경정보(온도·습도 등) 최신 샘플 |
| 상권(행정동) | `data/raw/seoul_opendata/seoul_commercial_sales_dong_sample.csv` | 서울 열린데이터광장 (`VwsmAdstrdSelngW`) | 5,000행 | 서울시 상권 추정매출(행정동) 샘플 |
| 상권(상권별) | `data/raw/seoul_opendata/seoul_commercial_sales_trdar_sample.csv` | 서울 열린데이터광장 (`VwsmTrdarSelngQq`) | 5,000행 | 서울시 상권 추정매출(상권) 샘플 |
| 금융(콜금리) | `data/raw/finance/kr_call_rate_monthly.csv` | FRED (`IRSTCI01KRM156N`) | 430행 | 한국 익일물 콜금리(기준금리 대용, 월별) |
| 금융(국고채 10Y) | `data/raw/finance/kr_ktb_10y_monthly.csv` | FRED (`IRLTLT01KRM156N`) | 313행 | 한국 국고채 10년물 수익률(월별) |
| 금융(단기 3M) | `data/raw/finance/kr_3m_interbank_monthly.csv` | FRED (`IR3TIB01KRM156N`) | 430행 | 한국 3개월 단기금리/CD(월별) |
| 거시(물가) | `data/raw/finance/kr_cpi_monthly.csv` | FRED (`KORCPIALLMINMEI`) | 767행 | 한국 소비자물가지수 CPI(월별) |
| 금융(환율) | `data/raw/finance/usdkrw_daily.csv` | FRED (`DEXKOUS`) | 11,900행 | 원/달러 환율(일별) |
| 금융(병합) | `data/raw/finance/kr_macro_rates_monthly_2015_present.csv` | FRED 병합 | 142행 | 2015~현재 월별 금리·CPI 통합본 |
| 행정경계(구) | `data/raw/geo/seoul_gu_geo.json` | GitHub `southkorea/seoul-maps` | 57KB | 서울시 25개 자치구 경계 GeoJSON |
| 행정경계(동, 구판) | `data/raw/geo/seoul_dong_geo.json` | GitHub `southkorea/seoul-maps` | 214KB | 2013년 423개 동, 동당 꼭짓점 평균 8개로 과도 단순화 → 2026-11-29부터 분석에 미사용 |
| 기상(기준 ASOS) | `data/raw/kma/kma_asos_108_daily_2016_2025.csv` | 기상청 `data.go.kr` (`AsosDalyInfoService`) | 3,653행 | 서울 종로(108) 2016~2025 10년 일자료 |
| 기상(초국지 AWS) | `data/raw/kma/kma_aws_seoul_daily_2016_2025.csv` | 기상청 API허브 (`sfc_aws_day.php`) | 98,451행 | 서울 27개 AWS 지점 2016~2025 10년 일최고/최저기온·일강수량 |
| 기상(여름 1시간강수) | `data/raw/kma/kma_aws_seoul_monthly_summer_2016_2025.csv` | 기상청 API허브 (`getMmSumry`) | 1,079행 | 서울 27개 AWS 지점 2016~2025 여름(6~9월) 1시간 최다강수량(`rn_1hr_max`) 포함 |
| 기상(지점 메타) | `data/raw/kma/kma_aws_seoul_stations.csv` | 기상청 API허브 (`getAwsStnLstTbl`) | 27개 지점 | 서울 AWS 지점번호·지점명·주소·위경도 |
| 인구·주거(전수) | `data/raw/seoul_demographics/seoul_gu_resident_pop.csv` | 서울 열린데이터광장 (`VwsmSignguRepopW`) | 550행 (2026 Q2 25개 구) | 총인구 936만·60세+ 고령 244만·총가구 445만. **주의: 원본 `APT_HSHLD_CO`가 전 기간 0이라 `NON_APT_HSHLD_CO`=총가구. 비아파트로 쓰지 말 것** |
| 상가점포(전수) | `data/raw/seoul_demographics/seoul_gu_stores.csv` | 서울 열린데이터광장 (`VwsmSignguStorW`) | 10,000행 (2026 Q2 25개 구) | 소상공인 점포 57.3만 개·폐업률 전수 |
| 노인복지시설 | `data/raw/seoul_demographics/seoul_senior_*_facilities.csv` | 서울 열린데이터광장 (`fcltOpenInfo_OWI/OLWI`) | 300개소 | 노인여가(266)·주거(34) 복지시설 전수 |
| 침수 흔적(GIS) | `data/raw/flood/*침수흔적도*.zip` (14개 연도) | 공공데이터포털 (`서울특별시 침수흔적도`) | 2010~2025 (43,112폴리곤) | 침수심(`F_SHIM`), 침수면적, 법정동(`ADM_CD`), 침수일자(`FSAT_YMD`), 피해종류(주택/상가) 포함 |
| 금융(KOFR) | `data/raw/finance/kofr/*.xls` → `data/processed/kofr_daily_merged.csv` | 한국예탁결제원 (`kofr.kr`) | 1,225영업일 | 2021-11-26 ~ 2026-11-23 일별 KOFR(최신 3.111%) 및 분위수·거래금액 |

## 1-2. 추가 수집 (`2026-11-29`)

| 구분 | 파일 경로 | 출처 | 행 수 / 크기 | 비고 |
|---|---|---|---|---|
| 아파트 단지 | `data/raw/seoul_opendata/seoul_apt_complex_info.csv` | 서울 열린데이터광장 (`OpenAptInfo`, OA-15818), `src/fetch_apt_info.py` | 2,900단지 / 168.7만 세대 | 단지별 세대수(`TNOHSH`)·위경도. 비아파트 = 총가구 − 아파트 세대 (의무관리 단지 위주라 상한 추정) |
| 행정경계(동, 2026) | `data/raw/geo/admdongkor/HangJeongDong_ver20261001.geojson` → `data/processed/seoul_dong_geo_2026.json` | GitHub `vuski/admdongkor` (ver20261001) | 34.7MB → 서울 427개 동 0.35MB | `src/build_dong_geo.py`. `code`=8자리 행정동코드(상주인구 `ADSTRD_CD`와 동일) |

## 1-3. 동 단위 실측·피해 데이터 (`2026-11-29`)

| 구분 | 파일 경로 | 출처 | 행 수 / 크기 | 비고 |
|---|---|---|---|---|
| 지형(DEM) | `data/raw/terrain/glo30_dem_seoul.tif` | Copernicus GLO-30 DEM (AWS S3 COG `copernicus-dem-30m`, N37 E126·E127 타일), `src/build_dong_terrain.py` | 서울 bbox(126.75~127.20E, 37.40~37.72N) 잘라냄 / 6.5MB | 1초각(~30m) DSM. 건물·수목 높이 포함 |
| 토지피복 | `data/raw/terrain/worldcover2021_seoul.tif` | ESA WorldCover 2021 v200 10m (AWS S3 COG, N36E126 타일) | 서울 bbox 잘라냄 / 1.6MB | 50=시가화, 10=수목, 30=초지, 80=수면 |
| 침수예상도 | `data/raw/terrain/seoul_flood_forecast_OA-21172.zip` | 서울 열린데이터광장 OA-21172 풍수해 침수예상도 (`nio_download.do` POST infId=OA-21172, seq=2, infSeq=3) | SHP 6개 구간 / 1.8MB | 구간: 1=0.5m 미만, 2=0.5~1.0, 3=1.0~1.5, 4=1.5~2.0, 5=2.0~3.0, 6=3.0m 이상. .prj 없음, EPSG:5186. dbf는 cp949, 일부 폴리곤 invalid라 make_valid 처리 |
| 빗물펌프장 | `data/raw/terrain/seoul_rainpump_OA-21179.zip` | 서울 열린데이터광장 OA-21179 (`nio_download.do` POST infId=OA-21179, seq=1, infSeq=2) | 118개소 / 6KB | 점 SHP, EPSG:5186. .cpg는 UTF-8이라고 적혀 있지만 실제 인코딩은 cp949 |
| 하천(OSM) | `data/raw/terrain/osm_waterways_seoul.json` | OpenStreetMap Overpass API `waterway~river|stream` (ODbL) | way 1,051개(river 66, stream 985) / 1.5MB | 2026-11-29 07:42Z 스냅샷. 수집 당시 Overpass가 502를 반환해 같은 날 받은 사본을 사용 |
| 동 지형·침수노출 피처 | `data/processed/dong_terrain_features.csv` | 위 5개 원천 → `src/build_dong_terrain.py` | 427행 × 17열 | 동별 평균·p10 고도, 20m 미만 비율, 경사, 시가화·녹지·수면 비율, 침수예상 면적비율(전체/0.5m+/1m+), 펌프장·하천 거리 |
| 자연재해 피해(구×연) | `data/raw/disaster/seoul_natural_disaster_damage_gu_year.csv` (원본 응답 `..._DT_201004_O160036_html.json`) | 서울통계 statHtml (`orgId=201, tblId=DT_201004_O160036`, `/statHtml/html.do` POST 재현), `src/fetch_disaster_damage.py`, 2026-11-29 | 390행 (25구+서울시 합계 × 2010~2024) | NDMS 피해상황 총괄표. 주택침수세대·이재민·피해액(천원)·사망실종·부상. '-'는 0. 2022 서울 19,705세대·696.3억 |
| 풍수해보험 가입·지급 | `data/raw/disaster/mois_flood_insurance_{join,claim}.zip` → `mois_flood_insurance_seoul_sido.csv` | 공공데이터포털 행안부 15052708(가입)·15052707(지급), 2026-11-29 | 서울 10행 (2021~2025 × 가입/지급) | 시도 단위만 있음. 2022 서울 지급 164건·10.6억 원, 가입 66,289건 |
| 온열질환 감시(개별 신고) | `data/raw/disaster/kdca_heat_illness_surveillance.csv` → `kdca_heat_illness_seoul.csv` | 공공데이터포털 질병관리청 15149889 (20250925판), 2026-11-29 | 전국 33,360행 / 서울 2,370행 | 발생시군구는 2019~2025만 기재(서울 1,190건). 2011~2018은 시도만 있음 |
| 트리거 백테스트(가공) | `data/processed/loss_backtest_gu_year.csv`, `outputs/web_data/loss_backtest.json` | `src/analyze_loss_backtest.py` (build_weather_panel import) | 250행 (25구 × 2016~2025) | 침수: 구-연 혼동행렬(ASOS vs AWS, 80/100mm). 폭염: 구-일 AUC(33/34/35℃, 연속2일 35℃). 2022 보호격차 |
| 동 관심집단 | `data/raw/seoul_dong_exposure/groups_202512.xlsx` | 서울 열린데이터광장 행정동별 10개 관심집단 수 (OA-22266, 2025.12, `nio_download.do` seq=30) | 10,176행 / 1.1MB (424개 동×성×연령) | 65세 이상 1인가구·외출·커뮤니케이션 모두 적은 집단 추정치. 7자리 통계청 코드라 구+동명으로 매핑 |
| 동 생활인구 | `data/raw/seoul_dong_exposure/LOCAL_PEOPLE_DONG_202508.zip` | 서울 열린데이터광장 행정동 단위 생활인구(내국인) (OA-14991, 2025.08, seq=2508) | 315,456행 / 58.6MB (압축 해제 180MB) | 폭염월 평일 14~17시 평균 총·65세 이상 생활인구 산출용 |
| 동 상권 점포 | `data/raw/seoul_dong_exposure/vwsm_adstrd_stor_20262.csv` | 서울 열린데이터광장 상권분석 행정동 점포 (`VwsmAdstrdStorW`, 분기=20262) | 35,301행 | 2026 Q2 전수, 동×100개 업종 점포 수 |
| 동 상권 매출 | `data/raw/seoul_dong_exposure/vwsm_adstrd_selng_20262.csv` | 서울 열린데이터광장 상권분석 행정동 추정매출 (`VwsmAdstrdSelngW`, 분기=20262) | 16,659행 | 2026 Q2 전수, 동×업종 추정 분기매출 |
| 동 독거노인 | `data/raw/seoul_dong_exposure/stat_DT_201004_F030011_2025.csv` | 서울통계 독거노인 현황(성별/동별) (stat.eseoul.go.kr `DT_201004_F030011`, 2025) | 동 427개 + 소계 | 수급권자·저소득·일반 구분. 원본 '정능' 오타는 '정릉'으로 보정 |
| 동 기초수급 | `data/raw/seoul_dong_exposure/stat_DT_201004_O110034_2020_2025.csv` | 서울통계 국민기초생활보장 수급자(2020 이후) (`DT_201004_O110034_2020`, 2025) | 452행 | 기본 조회가 구 단위라 classDivSelect로 동 항목을 펼쳐 받음. 구별 '기타' 행 제외 |
| 동 노출 피처(가공) | `data/processed/dong_exposure_features.csv` | 위 6개 원천, `src/build_dong_exposure.py` | 427행 × 19열 | 2026 경계 code 기준 사람·경제 노출 피처. 매핑 내역은 `dong_exposure_mapping_log.csv` |
| `data/raw/landsat/<scene_id>_seoul.tif` | USGS Landsat 8/9 Collection 2 Level-2 (Microsoft Planetary Computer STAC `landsat-c2-l2`, 익명 SAS) | https://planetarycomputer.microsoft.com/api/stac/v1 | 2026-11-29 | 2023~2025년 7~8월, 장면 운량 60% 미만 19개 장면을 서울 bbox로 crop (밴드 lwir11, red, nir08, qa_pixel, 총 82MB). 분석에는 path 116 장면 6개 사용 |
| `data/processed/dong_lst_features.csv` | 위 Landsat crop + `seoul_dong_geo_2026.json` (`src/build_dong_lst.py`) | - | 2026-11-29 | 427개 동별 여름 LST 열섬 강도(lst_anomaly_c, 2원 고정효과), 보정 평균 LST, NDVI, 사용 장면 수 |

## 2. 추가 수집 예정 (활용신청 / 포털 CSV 필요)

| 구분 | 데이터셋 | 출처 | 비고 |
|---|---|---|---|
| 침수 위험 | 서울특별시 침수흔적도 / 자연재해 피해 현황 / 반지하 주택 | `data.go.kr` / `data.seoul.go.kr` | 침수흔적도 SHP/ZIP + 자치구별 통계 |
