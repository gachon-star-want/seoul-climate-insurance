"""서울시 폭염·침수 복합 리스크 실증 분석 및 B2G 지자체형 지수형 기후보험 보험수리(Actuarial Pricing) 엔진.

100% 공식 단가 및 25개 자치구 전수(인구·고령인구·비아파트·점포·무더위쉼터·노인복지시설·침수흔적도) 기반 상향식(Bottom-up) 설계.

출력물:
1. data/processed/seoul_25gu_master.csv           : 25개 자치구 통합 리스크·노출도·보험료 마스터 테이블
2. data/processed/flood_basis_risk_validation.csv : 실제 침수일(2016~2025) x 기상 교차검증 결과
3. outputs/web_data/seoul_climate_insurance.json  : 인터랙티브 웹 시뮬레이터용 전체 정적 JSON
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW_KMA = ROOT / "data" / "raw" / "kma"
RAW_SEOUL = ROOT / "data" / "raw" / "seoul_opendata"
RAW_DEMO = ROOT / "data" / "raw" / "seoul_demographics"
RAW_FIN = ROOT / "data" / "raw" / "finance"
PROC_DIR = ROOT / "data" / "processed"
WEB_DATA_DIR = ROOT / "outputs" / "web_data"
PROC_DIR.mkdir(parents=True, exist_ok=True)
WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)

SGG_CODE_TO_GU: dict[str, str] = {
    "11110": "종로구",
    "11140": "중구",
    "11170": "용산구",
    "11200": "성동구",
    "11215": "광진구",
    "11230": "동대문구",
    "11260": "중랑구",
    "11290": "성북구",
    "11305": "강북구",
    "11320": "도봉구",
    "11350": "노원구",
    "11380": "은평구",
    "11410": "서대문구",
    "11440": "마포구",
    "11470": "양천구",
    "11500": "강서구",
    "11530": "구로구",
    "11545": "금천구",
    "11560": "영등포구",
    "11590": "동작구",
    "11620": "관악구",
    "11650": "서초구",
    "11680": "강남구",
    "11710": "송파구",
    "11740": "강동구",
}

ALL_25_GU = sorted(SGG_CODE_TO_GU.values())


def extract_gu_from_text(text: object) -> str | None:
    if not isinstance(text, str):
        return None
    for gu in ALL_25_GU:
        if gu in text:
            return gu
    return None


def build_weather_panel() -> tuple[pd.DataFrame, pd.DataFrame]:
    """ASOS 108(종로구) + AWS 27개 지점을 25개 자치구 일별 패널(2016~2025)로 통합한다."""
    asos = pd.read_csv(RAW_KMA / "kma_asos_108_daily_2016_2025.csv")
    asos["date"] = pd.to_datetime(asos["tm"]).dt.strftime("%Y%m%d")
    asos["ta_max"] = pd.to_numeric(asos["maxTa"], errors="coerce")
    asos["ta_min"] = pd.to_numeric(asos["minTa"], errors="coerce")
    asos["rn_day"] = pd.to_numeric(asos["sumRn"], errors="coerce").fillna(0.0)
    asos["hr1_max_rn"] = pd.to_numeric(asos["hr1MaxRn"], errors="coerce").fillna(0.0)

    asos_ref = asos[["date", "ta_max", "ta_min", "rn_day", "hr1_max_rn"]].rename(
        columns={
            "ta_max": "asos_ta_max",
            "ta_min": "asos_ta_min",
            "rn_day": "asos_rn_day",
            "hr1_max_rn": "asos_hr1_max_rn",
        }
    )

    stn = pd.read_csv(RAW_KMA / "kma_aws_seoul_stations.csv")
    stn["gu_name"] = stn["addr"].apply(extract_gu_from_text)

    aws = pd.read_csv(RAW_KMA / "kma_aws_seoul_daily_2016_2025.csv")
    aws["date"] = aws["date"].astype(str)
    aws = aws.merge(stn[["stn_id", "gu_name"]], on="stn_id", how="left")
    aws["rn_day"] = aws["rn_day"].fillna(0.0)

    gu_aws = (
        aws.groupby(["date", "gu_name"], as_index=False)
        .agg(ta_max=("ta_max", "mean"), ta_min=("ta_min", "mean"), rn_day=("rn_day", "mean"))
    )

    jongno = asos[["date", "ta_max", "ta_min", "rn_day"]].copy()
    jongno["gu_name"] = "종로구"

    panel = pd.concat([gu_aws, jongno], ignore_index=True)
    panel = panel.merge(asos_ref, on="date", how="inner")
    panel = panel.sort_values(["gu_name", "date"]).reset_index(drop=True)
    panel["year"] = panel["date"].str[:4].astype(int)
    panel["month"] = panel["date"].str[4:6].astype(int)

    # 연속 2일 이상 폭염(>=35℃) 플래그 (Tail Risk 폭염 트리거용)
    is_35 = panel["ta_max"] >= 35.0
    prev_35 = panel.groupby("gu_name")["ta_max"].shift(1).fillna(0.0) >= 35.0
    panel["heat35_consec2"] = is_35 & prev_35

    is_asos_35 = panel["asos_ta_max"] >= 35.0
    prev_asos_35 = panel.groupby("gu_name")["asos_ta_max"].shift(1).fillna(0.0) >= 35.0
    panel["asos_heat35_consec2"] = is_asos_35 & prev_asos_35

    # 여름철 1시간 최다강수량 월요약
    aws_mm = pd.read_csv(RAW_KMA / "kma_aws_seoul_monthly_summer_2016_2025.csv")
    aws_mm = aws_mm.merge(stn[["stn_id", "gu_name"]], on="stn_id", how="left")
    aws_mm["rn_1hr_max"] = pd.to_numeric(aws_mm["rn_1hr_max"], errors="coerce")
    gu_hr1 = aws_mm.groupby("gu_name", as_index=False).agg(
        summer_rn1hr_max_10yr=("rn_1hr_max", "max"),
        summer_rn1hr_ge30_months=("rn_1hr_max", lambda s: int((s >= 30.0).sum())),
        summer_rn1hr_ge50_months=("rn_1hr_max", lambda s: int((s >= 50.0).sum())),
    )
    asos_summer = asos[asos["date"].str[4:6].isin(["06", "07", "08", "09"])].copy()
    asos_summer["ym"] = asos_summer["date"].str[:6]
    asos_ym_max = asos_summer.groupby("ym")["hr1_max_rn"].max()
    jongno_hr1 = pd.DataFrame(
        [
            {
                "gu_name": "종로구",
                "summer_rn1hr_max_10yr": float(asos_ym_max.max()),
                "summer_rn1hr_ge30_months": int((asos_ym_max >= 30.0).sum()),
                "summer_rn1hr_ge50_months": int((asos_ym_max >= 50.0).sum()),
            }
        ]
    )
    gu_hr1 = pd.concat([gu_hr1, jongno_hr1], ignore_index=True)
    return panel, gu_hr1


def load_demographics_and_facilities() -> tuple[pd.DataFrame, dict]:
    """2026 Q2 25개 자치구 상주인구·고령인구·비아파트·점포·무더위쉼터·노인복지시설 전수를 통합한다."""
    pop = pd.read_csv(RAW_DEMO / "seoul_gu_resident_pop.csv")
    latest_q = pop["STDR_YYQU_CD"].max()
    pop = pop[pop["STDR_YYQU_CD"] == latest_q].copy()
    pop_gu = pop.rename(
        columns={
            "SIGNGU_CD_NM": "gu_name",
            "TOT_REPOP_CO": "total_pop",
            "AGRDE_60_ABOVE_REPOP_CO": "senior_60_pop",
            "TOT_HSHLD_CO": "total_households",
        }
    )[["gu_name", "total_pop", "senior_60_pop", "total_households"]]
    # 원본 APT_HSHLD_CO가 전 기간 0(NON_APT=총가구)이라 쓰지 않는다.
    # 대신 공동주택 단지정보(OpenAptInfo) 세대수로 아파트 세대를 만들고 비아파트 = 총가구 - 아파트.
    # shortcut: 의무관리 단지 위주라 소규모 아파트가 빠져 비아파트는 상한 추정치, KOSIS 2020 읍면동 주택종류로 검증 가능
    apt = pd.read_csv(RAW_SEOUL / "seoul_apt_complex_info.csv")
    apt_gu = pd.to_numeric(apt["TNOHSH"], errors="coerce").groupby(apt["SGG_ADDR"]).sum()
    pop_gu["apt_households"] = pop_gu["gu_name"].map(apt_gu).fillna(0).astype(int)
    pop_gu["non_apt_households"] = (pop_gu["total_households"] - pop_gu["apt_households"]).clip(lower=0)
    pop_gu["senior_ratio_pct"] = (pop_gu["senior_60_pop"] / pop_gu["total_pop"] * 100).round(1)
    pop_gu["non_apt_ratio_pct"] = (pop_gu["non_apt_households"] / pop_gu["total_households"] * 100).round(1)

    # 2026년 서울시 공식 폭염 냉방비 지원 대상(410,000가구)을 구별 60세 이상 고령인구 비중으로 정밀 배분
    pop_gu["vuln_cooling_households"] = (
        410000.0 * pop_gu["senior_60_pop"] / pop_gu["senior_60_pop"].sum()
    ).round(0).astype(int)

    # 소상공인 점포수 (2026 Q2 전수)
    stores = pd.read_csv(RAW_DEMO / "seoul_gu_stores.csv")
    stores = stores[stores["STDR_YYQU_CD"] == stores["STDR_YYQU_CD"].max()].copy()
    store_gu = stores.groupby("SIGNGU_CD_NM", as_index=False).agg(
        total_stores=("STOR_CO", "sum"),
        avg_closure_rate_pct=("CLSBIZ_RT", "mean"),
    ).rename(columns={"SIGNGU_CD_NM": "gu_name"})
    store_gu["avg_closure_rate_pct"] = store_gu["avg_closure_rate_pct"].round(2)

    # 무더위쉼터 (3,938개소 전수)
    shelters = pd.read_csv(RAW_SEOUL / "seoul_cooling_shelters.csv", low_memory=False)
    shelters["gu_name"] = shelters["R_DETL_ADD"].apply(extract_gu_from_text)
    mask_na = shelters["gu_name"].isna()
    shelters.loc[mask_na, "gu_name"] = shelters.loc[mask_na, "LOTNO_ADDR"].apply(extract_gu_from_text)
    shelter_gu = shelters.groupby("gu_name", as_index=False).agg(
        cooling_shelters=("gu_name", "size"),
        ext_shelters=("EXT_OPR_YN", lambda s: int((s.astype(str).str.upper() == "Y").sum())),
    )

    # 노인복지시설 (여가 266 + 주거 34 = 300개소 전수)
    sr1 = pd.read_csv(RAW_DEMO / "seoul_senior_leisure_facilities.csv")
    sr2 = pd.read_csv(RAW_DEMO / "seoul_senior_housing_facilities.csv")
    sr = pd.concat([sr1, sr2], ignore_index=True)
    sr["gu_name"] = sr["JRSD_SGG_NM"].apply(extract_gu_from_text)
    sr_gu = sr.groupby("gu_name", as_index=False).agg(senior_facilities=("gu_name", "size"))

    # S-DoT 초국지 센서 미시기후 편차
    sdot = pd.read_csv(RAW_SEOUL / "seoul_sdot_env_sample.csv", low_memory=False)
    sdot["AVG_TP"] = pd.to_numeric(sdot["AVG_TP"], errors="coerce")
    sdot_valid = sdot[sdot["AVG_TP"].between(-30, 50)].copy()
    by_hr = sdot_valid.groupby("MSRMT_HR")["AVG_TP"].agg(["count", "min", "max"])
    by_hr = by_hr[by_hr["count"] >= 20]
    by_hr["spread"] = by_hr["max"] - by_hr["min"]
    by_hr_gu = sdot_valid.groupby(["MSRMT_HR", "CGG"])["AVG_TP"].agg(["count", "min", "max"])
    by_hr_gu = by_hr_gu[by_hr_gu["count"] >= 3]
    by_hr_gu["intra_gu_spread"] = by_hr_gu["max"] - by_hr_gu["min"]

    sdot_summary = {
        "sample_rows": int(len(sdot_valid)),
        "unique_sensors": int(sdot_valid["SN"].nunique()),
        "seoul_mean_temp_spread_c": round(float(by_hr["spread"].mean()), 2) if not by_hr.empty else 0.0,
        "seoul_max_temp_spread_c": round(float(by_hr["spread"].max()), 2) if not by_hr.empty else 0.0,
        "intra_gu_mean_spread_c": round(float(by_hr_gu["intra_gu_spread"].mean()), 2) if not by_hr_gu.empty else 0.0,
        "intra_gu_max_spread_c": round(float(by_hr_gu["intra_gu_spread"].max()), 2) if not by_hr_gu.empty else 0.0,
    }

    demo = (
        pop_gu.merge(store_gu, on="gu_name", how="left")
        .merge(shelter_gu, on="gu_name", how="left")
        .merge(sr_gu, on="gu_name", how="left")
    )
    demo["senior_facilities"] = demo["senior_facilities"].fillna(0).astype(int)
    demo["cooling_shelters"] = demo["cooling_shelters"].fillna(0).astype(int)
    demo["shelters_per_10k_seniors"] = (demo["cooling_shelters"] / (demo["senior_60_pop"] / 10000.0)).round(2)
    return demo, sdot_summary


def analyze_flood_traces(panel: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """2010~2025년 침수흔적도(43,112건) 집계 및 2016~2025 실제 침수일 베이시스 리스크 교차검증."""
    flood = pd.read_csv(PROC_DIR / "seoul_flood_traces_raw_2010_2025.csv", low_memory=False)
    adm_prefix = flood["ADM_CD"].astype(str).str.replace(r"\.0$", "", regex=True).str[:5]
    flood["gu_name"] = adm_prefix.map(SGG_CODE_TO_GU)
    for col in ("GU_NAM", "F_ZONE_NM", "피해위치("):
        if col in flood.columns:
            mask_na = flood["gu_name"].isna()
            flood.loc[mask_na, "gu_name"] = flood.loc[mask_na, col].apply(extract_gu_from_text)

    flood["area_m2"] = pd.to_numeric(flood["F_AREA"], errors="coerce").fillna(
        pd.to_numeric(flood["geom_area_m2"], errors="coerce")
    )
    flood["depth_m"] = pd.to_numeric(flood["F_SHIM"], errors="coerce")

    sat = flood["F_SAT_YMD"].astype(str).str.replace(r"[^0-9]", "", regex=True).str[:8]
    if "피해일시" in flood.columns:
        alt = flood["피해일시"].astype(str).str.replace(r"[^0-9]", "", regex=True).str[:8]
        sat = sat.where(sat.str.len() == 8, alt)
    flood["flood_date"] = sat.where(sat.str.len() == 8, None)

    valid_flood = flood[flood["gu_name"].isin(ALL_25_GU)].copy()

    f_all = valid_flood.groupby("gu_name", as_index=False).agg(
        flood_polygons_2010_2025=("gu_name", "size"),
        flood_area_m2_2010_2025=("area_m2", "sum"),
        flood_mean_depth_m=("depth_m", "mean"),
    )
    f_recent = valid_flood[valid_flood["file_year"] >= 2016].groupby("gu_name", as_index=False).agg(
        flood_polygons_2016_2025=("gu_name", "size"),
        flood_area_m2_2016_2025=("area_m2", "sum"),
    )
    flood_gu = pd.DataFrame({"gu_name": ALL_25_GU}).merge(f_all, on="gu_name", how="left").merge(f_recent, on="gu_name", how="left")
    for c in ["flood_polygons_2010_2025", "flood_area_m2_2010_2025", "flood_polygons_2016_2025", "flood_area_m2_2016_2025"]:
        flood_gu[c] = flood_gu[c].fillna(0)

    # 2016~2025 실제 침수일 x 기상 교차검증 (Gu-Day 기준)
    recent_dated = valid_flood[(valid_flood["file_year"] >= 2016) & (valid_flood["flood_date"].notna())].copy()
    gu_day_flood = recent_dated.groupby(["flood_date", "gu_name"], as_index=False).agg(
        flood_count=("gu_name", "size"),
        flood_area_m2=("area_m2", "sum"),
    )
    panel_sorted = panel.sort_values(["gu_name", "date"]).copy()
    panel_sorted["rn_2day_max"] = panel_sorted.groupby("gu_name")["rn_day"].rolling(2, min_periods=1).max().reset_index(level=0, drop=True)
    panel_sorted["asos_rn_2day_max"] = panel_sorted.groupby("gu_name")["asos_rn_day"].rolling(2, min_periods=1).max().reset_index(level=0, drop=True)

    xval = gu_day_flood.merge(
        panel_sorted[["date", "gu_name", "rn_day", "asos_rn_day", "rn_2day_max", "asos_rn_2day_max"]],
        left_on=["flood_date", "gu_name"],
        right_on=["date", "gu_name"],
        how="inner",
    )
    xval["aws_hit_80"] = xval["rn_2day_max"] >= 80.0
    xval["asos_hit_80"] = xval["asos_rn_2day_max"] >= 80.0
    xval["saved_by_aws"] = xval["aws_hit_80"] & (~xval["asos_hit_80"])
    xval.to_csv(PROC_DIR / "flood_basis_risk_validation.csv", index=False, encoding="utf-8-sig")

    by_year = valid_flood.groupby("file_year").size().to_dict()
    flood_summary = {
        "total_polygons_2010_2025": int(len(flood)),
        "mapped_polygons_2010_2025": int(len(valid_flood)),
        "polygons_2016_2025": int((valid_flood["file_year"] >= 2016).sum()),
        "polygons_2022": int((valid_flood["file_year"] == 2022).sum()),
        "polygons_2025": int((valid_flood["file_year"] == 2025).sum()),
        "by_year": {str(int(k)): int(v) for k, v in by_year.items()},
        "xval_gu_days": int(len(xval)),
        "xval_total_polygons": int(xval["flood_count"].sum()),
        "xval_asos_hit_gu_days": int(xval["asos_hit_80"].sum()),
        "xval_aws_hit_gu_days": int(xval["aws_hit_80"].sum()),
        "xval_saved_by_aws_gu_days": int(xval["saved_by_aws"].sum()),
        "xval_saved_by_aws_polygons": int(xval.loc[xval["saved_by_aws"], "flood_count"].sum()),
        "xval_asos_hit_rate_gu_day_pct": round(float(xval["asos_hit_80"].mean() * 100), 1),
        "xval_aws_hit_rate_gu_day_pct": round(float(xval["aws_hit_80"].mean() * 100), 1),
    }
    return flood_gu, flood_summary


def run_actuarial_b2g_pricing(panel: pd.DataFrame, demo: pd.DataFrame, flood_gu: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """25개 자치구 전수(취약가구·시설·비아파트·점포·침수이력) + 공식 단가 기반 상향식 B2G 보험수리 모델.

    공식 단가 근거:
    1) 폭염 특약 (Tail Event: 구별 AWS 연속 2일 이상 >= 35℃ 발동 시):
       - 서울시 2026년 취약계층 냉방비 지원 기준(41만 가구, 가구당 5만 원) 기반
       - 발동 시 구별 취약가구 x 1만 원(긴급 추가바우처) + (무더위쉼터 + 노인복지시설) x 20만 원(야간연장비)
    2) 호우·침수 특약 (Tail Event: 구별 AWS 일강수량 >= 80mm Tier 1 / >= 100mm Tier 2):
       - 정부·서울시 법정 침수 재난지원금 단가(주택 350만 원 / 소상공인 상가 300만 원, 평균 325만 원) 기반
       - 구별 침수노출지수(비아파트 비중 50% + 점포 비중 30% + 실제 침수흔적 비중 20%) 비례 긴급 선지급 한도
         * Tier 1 (80~100mm): 서울시 기준 1,250건(구 평균 50건) x 325만 원 x 구별 노출비중 (평균 ~1.6억 원)
         * Tier 2 (>=100mm): Tier 1의 3.0배 (평균 ~4.9억 원, 침수다발구 7~10억 원대)
    """
    kofr = pd.read_csv(PROC_DIR / "kofr_daily_merged.csv")
    kofr_latest = float(kofr["KOFR"].dropna().iloc[-1]) / 100.0
    kofr_mean = float(kofr["KOFR"].dropna().mean()) / 100.0

    macro = pd.read_csv(RAW_FIN / "kr_macro_rates_monthly_2015_present.csv")
    ktb10_latest = float(macro["IRLTLT01KRM156N"].dropna().iloc[-1]) / 100.0

    r_rf = kofr_latest  # 3.111%
    coc_rate = 0.06
    expense_load = 0.10
    discount_factor = 1.0 / ((1.0 + r_rf) ** 0.5)

    # 구별 상향식(Bottom-up) 지급 한도 테이블 산출 (단위: 억 원)
    exp = demo.merge(flood_gu[["gu_name", "flood_polygons_2010_2025"]], on="gu_name", how="left")

    # 폭염 1회(연속 2일 >=35℃) 발동 시 구별 지급액 (억 원)
    # = (취약가구 x 10,000원 + (무더위쉼터 + 노인복지시설) x 200,000원) / 1e8
    exp["heat_limit_eok"] = (
        (exp["vuln_cooling_households"] * 10000.0 + (exp["cooling_shelters"] + exp["senior_facilities"]) * 200000.0)
        / 1e8
    ).round(3)

    # 호우·침수 구별 노출 비중 (비아파트 50% + 소상공인 점포 30% + 실제 침수흔적 20%)
    non_apt_share = exp["non_apt_households"] / exp["non_apt_households"].sum()
    store_share = exp["total_stores"] / exp["total_stores"].sum()
    flood_share = exp["flood_polygons_2010_2025"] / max(exp["flood_polygons_2010_2025"].sum(), 1.0)
    exp["flood_exposure_share"] = 0.50 * non_apt_share + 0.30 * store_share + 0.20 * flood_share

    # 법정 재난지원금 평균 단가 325만 원(주택 350만·상가 300만) x 서울시 기준 1,250가구(구 평균 50가구) x 구별 노출비중
    SEOUL_BASE_TIER1_CASES = 1250.0
    UNIT_DISASTER_GRANT_EOK = 0.0325  # 325만 원 = 0.0325억 원
    exp["rain_tier1_limit_eok"] = (SEOUL_BASE_TIER1_CASES * UNIT_DISASTER_GRANT_EOK * exp["flood_exposure_share"]).round(3)
    exp["rain_tier2_limit_eok"] = (exp["rain_tier1_limit_eok"] * 3.0).round(3)

    limit_map = exp.set_index("gu_name")[["heat_limit_eok", "rain_tier1_limit_eok", "rain_tier2_limit_eok"]]

    df = panel.merge(limit_map, left_on="gu_name", right_index=True, how="left")
    # 폭염: 연속 2일 >=35℃ Tail Event 발동 시 구별 맞춤형 지급액
    df["heat_payout"] = np.where(df["heat35_consec2"], df["heat_limit_eok"], 0.0)
    # 호우: 일 >=80mm (Tier 1) / 일 >=100mm (Tier 2) 발동 시 구별 맞춤형 지급액
    df["rain_payout"] = np.where(
        df["rn_day"] >= 100.0,
        df["rain_tier2_limit_eok"],
        np.where(df["rn_day"] >= 80.0, df["rain_tier1_limit_eok"], 0.0),
    )

    yr_gu_heat = df.pivot_table(index="year", columns="gu_name", values="heat_payout", aggfunc="sum", fill_value=0.0)
    yr_gu_rain = df.pivot_table(index="year", columns="gu_name", values="rain_payout", aggfunc="sum", fill_value=0.0)
    yr_gu_tot = yr_gu_heat + yr_gu_rain

    seoul_yr_heat = yr_gu_heat.sum(axis=1)
    seoul_yr_rain = yr_gu_rain.sum(axis=1)
    heat_rain_corr = float(seoul_yr_heat.corr(seoul_yr_rain))

    rng = np.random.default_rng(2026)
    n_sim = 10000
    years = yr_gu_tot.index.to_numpy()
    sampled_idx = rng.integers(0, len(years), size=n_sim)
    severity_noise = rng.lognormal(mean=-0.01125, sigma=0.15, size=(n_sim, 1))

    sim_heat = yr_gu_heat.to_numpy()[sampled_idx] * severity_noise
    sim_rain = yr_gu_rain.to_numpy()[sampled_idx] * severity_noise
    sim_tot = sim_heat + sim_rain
    gu_cols = list(yr_gu_tot.columns)

    def calc_metrics(arr: np.ndarray) -> dict[str, float]:
        eal = float(np.mean(arr))
        std = float(np.std(arr))
        var99 = float(np.percentile(arr, 99))
        tail = arr[arr >= var99]
        tvar99 = float(np.mean(tail)) if len(tail) > 0 else var99
        pure_pv = eal * discount_factor
        risk_load = coc_rate * max(tvar99 - eal, 0.0)
        tech_prem = (pure_pv + risk_load) / (1.0 - expense_load)
        return {
            "eal": eal,
            "std": std,
            "var99": var99,
            "tvar99": tvar99,
            "pure_pv": pure_pv,
            "risk_load": risk_load,
            "tech_prem": tech_prem,
        }

    gu_rows: list[dict] = []
    for i, gu in enumerate(gu_cols):
        m_heat = calc_metrics(sim_heat[:, i])
        m_rain = calc_metrics(sim_rain[:, i])
        m_tot = calc_metrics(sim_tot[:, i])
        gu_rows.append(
            {
                "gu_name": gu,
                "heat_limit_eok": float(limit_map.loc[gu, "heat_limit_eok"]),
                "rain_tier1_limit_eok": float(limit_map.loc[gu, "rain_tier1_limit_eok"]),
                "rain_tier2_limit_eok": float(limit_map.loc[gu, "rain_tier2_limit_eok"]),
                "eal_heat_eok": round(m_heat["eal"], 3),
                "eal_rain_eok": round(m_rain["eal"], 3),
                "eal_total_eok": round(m_tot["eal"], 3),
                "tvar99_standalone_eok": round(m_tot["tvar99"], 3),
                "pure_prem_pv_eok": round(m_tot["pure_pv"], 3),
                "tech_prem_standalone_eok": round(m_tot["tech_prem"], 3),
            }
        )
    pricing_df = pd.DataFrame(gu_rows)

    pool_heat = calc_metrics(sim_heat.sum(axis=1))
    pool_rain = calc_metrics(sim_rain.sum(axis=1))
    pool_tot = calc_metrics(sim_tot.sum(axis=1))

    standalone_tvar_sum = float(pricing_df["tvar99_standalone_eok"].sum())
    standalone_prem_sum = float(pricing_df["tech_prem_standalone_eok"].sum())
    unbundled_peril_tvar = pool_heat["tvar99"] + pool_rain["tvar99"]
    unbundled_peril_prem = pool_heat["tech_prem"] + pool_rain["tech_prem"]

    # 스트레스 테스트: 기후악화 (+1.0℃ & 강수 +15%)
    df_s = df.copy()
    is_35_s = (df_s["ta_max"] + 1.0) >= 35.0
    prev_35_s = (df_s.groupby("gu_name")["ta_max"].shift(1).fillna(0.0) + 1.0) >= 35.0
    df_s["heat_payout_s"] = np.where(is_35_s & prev_35_s, df_s["heat_limit_eok"], 0.0)
    df_s["rain_payout_s"] = np.where(
        (df_s["rn_day"] * 1.15) >= 100.0,
        df_s["rain_tier2_limit_eok"],
        np.where((df_s["rn_day"] * 1.15) >= 80.0, df_s["rain_tier1_limit_eok"], 0.0),
    )
    yr_stress = (df_s.groupby("year")["heat_payout_s"].sum() + df_s.groupby("year")["rain_payout_s"].sum()).to_numpy()
    m_stress = calc_metrics(yr_stress[sampled_idx] * severity_noise[:, 0])

    def prem_at_rate(rate: float) -> float:
        df_r = 1.0 / ((1.0 + rate) ** 0.5)
        return round((pool_tot["eal"] * df_r + pool_tot["risk_load"]) / (1.0 - expense_load), 2)

    pool_ratio = pool_tot["tech_prem"] / max(standalone_prem_sum, 1e-9)
    pricing_df["tech_prem_pooled_eok"] = (pricing_df["tech_prem_standalone_eok"] * pool_ratio).round(3)

    actuarial_summary = {
        "finance_params": {
            "kofr_latest_pct": round(kofr_latest * 100, 3),
            "kofr_5yr_mean_pct": round(kofr_mean * 100, 3),
            "ktb_10y_latest_pct": round(ktb10_latest * 100, 3),
            "cost_of_capital_pct": coc_rate * 100,
            "expense_load_pct": expense_load * 100,
        },
        "calibration_basis": {
            "heat_trigger": "구별 AWS 연속 2일 이상 일최고기온 >= 35.0℃",
            "heat_unit_cost": "취약가구(서울 41만 가구 구별 고령인구 배분) x 1만 원 + (무더위쉼터+노인시설) x 20만 원",
            "rain_trigger": "구별 AWS 일강수량 >= 80mm (Tier 1) / >= 100mm (Tier 2)",
            "rain_unit_cost": "법정 재난지원금(주택 350만·상가 300만, 평균 325만 원) x 구별 비아파트·상가·침수노출 비례 한도",
            "avg_heat_limit_eok": round(float(exp["heat_limit_eok"].mean()), 2),
            "avg_rain_tier1_eok": round(float(exp["rain_tier1_limit_eok"].mean()), 2),
            "avg_rain_tier2_eok": round(float(exp["rain_tier2_limit_eok"].mean()), 2),
        },
        "heat_vs_rain_annual_corr": round(heat_rain_corr, 3),
        # n=10년이라 유의성을 함께 보고한다 (발표에서 '강한 상관'으로 과장하지 않기 위함)
        "heat_vs_rain_annual_corr_pvalue": round(float(stats.pearsonr(seoul_yr_heat, seoul_yr_rain)[1]), 3),
        "heat_vs_rain_annual_corr_n_years": int(len(seoul_yr_heat)),
        "standalone_25gu_sum": {
            "eal_eok": round(float(pricing_df["eal_total_eok"].sum()), 2),
            "tvar99_eok": round(standalone_tvar_sum, 2),
            "tech_prem_eok": round(standalone_prem_sum, 2),
        },
        "seoul_risk_pool_heat_only": {k: round(v, 2) for k, v in pool_heat.items()},
        "seoul_risk_pool_rain_only": {k: round(v, 2) for k, v in pool_rain.items()},
        "seoul_risk_pool_combined": {k: round(v, 2) for k, v in pool_tot.items()},
        "diversification_benefits": {
            "multi_peril_tvar_reduction_pct": round((1.0 - pool_tot["tvar99"] / unbundled_peril_tvar) * 100, 2),
            "multi_peril_prem_saving_eok": round(unbundled_peril_prem - pool_tot["tech_prem"], 2),
            "spatial_pool_tvar_reduction_pct": round((1.0 - pool_tot["tvar99"] / standalone_tvar_sum) * 100, 2),
            "spatial_pool_prem_saving_eok": round(standalone_prem_sum - pool_tot["tech_prem"], 2),
            "spatial_pool_prem_saving_pct": round((1.0 - pool_tot["tech_prem"] / standalone_prem_sum) * 100, 2),
        },
        "stress_test_climate_plus1c_rain15pct": {
            "eal_eok": round(m_stress["eal"], 2),
            "tvar99_eok": round(m_stress["tvar99"], 2),
            "tech_prem_eok": round(m_stress["tech_prem"], 2),
            "prem_increase_pct": round((m_stress["tech_prem"] / pool_tot["tech_prem"] - 1.0) * 100, 1),
        },
        "kofr_sensitivity_tech_prem_eok": {
            "kofr_minus_100bp": prem_at_rate(max(r_rf - 0.01, 0.001)),
            "kofr_base": prem_at_rate(r_rf),
            "kofr_plus_100bp": prem_at_rate(r_rf + 0.01),
        },
        "annual_payout_history_eok": [
            {
                "year": int(yr),
                "heat_eok": round(float(seoul_yr_heat.loc[yr]), 1),
                "rain_eok": round(float(seoul_yr_rain.loc[yr]), 1),
                "total_eok": round(float(seoul_yr_heat.loc[yr] + seoul_yr_rain.loc[yr]), 1),
            }
            for yr in years
        ],
    }
    # 시나리오별 TVaR를 같은 몬테카를로 표본에서 직접 계산하기 위해 넘긴다 (JSON 저장 전 main에서 pop)
    actuarial_summary["_sim_tot"] = pd.DataFrame(sim_tot, columns=gu_cols)
    return pricing_df, actuarial_summary


def main() -> None:
    panel, gu_hr1 = build_weather_panel()
    demo, sdot_summary = load_demographics_and_facilities()
    flood_gu, flood_summary = analyze_flood_traces(panel)
    pricing_df, actuarial_summary = run_actuarial_b2g_pricing(panel, demo, flood_gu)
    sim_tot = actuarial_summary.pop("_sim_tot")

    def pool_tvar99(gus: pd.Series) -> float:
        arr = sim_tot[list(gus)].sum(axis=1).to_numpy()
        return float(arr[arr >= np.percentile(arr, 99)].mean())

    gu_weather = panel.groupby("gu_name", as_index=False).agg(
        heat33_days=("ta_max", lambda s: int((s >= 33.0).sum())),
        heat35_days=("ta_max", lambda s: int((s >= 35.0).sum())),
        heat35_consec2_days=("heat35_consec2", "sum"),
        heat35_missed=("ta_max", lambda s: int(((s >= 35.0) & (panel.loc[s.index, "asos_ta_max"] < 35.0)).sum())),
        heat35_consec2_missed=("heat35_consec2", lambda s: int((s & (~panel.loc[s.index, "asos_heat35_consec2"])).sum())),
        max_temp_10yr=("ta_max", "max"),
        rain80_days=("rn_day", lambda s: int((s >= 80.0).sum())),
        rain100_days=("rn_day", lambda s: int((s >= 100.0).sum())),
        rain80_missed=("rn_day", lambda s: int(((s >= 80.0) & (panel.loc[s.index, "asos_rn_day"] < 80.0)).sum())),
        max_rain_day_10yr=("rn_day", "max"),
    )
    gu_weather["heat35_basis_risk_pct"] = (
        gu_weather["heat35_missed"] / gu_weather["heat35_days"].replace(0, np.nan) * 100
    ).fillna(0.0).round(1)
    gu_weather["rain80_basis_risk_pct"] = (
        gu_weather["rain80_missed"] / gu_weather["rain80_days"].replace(0, np.nan) * 100
    ).fillna(0.0).round(1)

    master = (
        gu_weather.merge(gu_hr1, on="gu_name", how="left")
        .merge(demo, on="gu_name", how="left")
        .merge(flood_gu, on="gu_name", how="left")
        .merge(pricing_df, on="gu_name", how="left")
    )

    def minmax(s: pd.Series) -> pd.Series:
        lo, hi = s.min(), s.max()
        return (s - lo) / (hi - lo) * 100 if hi > lo else pd.Series(50.0, index=s.index)

    # 위험(Hazard) + 노출/취약성(Exposure & Vulnerability) 통합 리스크 스코어
    master["heat_risk_score"] = (
        0.45 * minmax(master["heat35_days"])
        + 0.25 * minmax(master["heat35_basis_risk_pct"])
        + 0.30 * minmax(master["senior_60_pop"])
    ).round(1)
    master["flood_risk_score"] = (
        0.35 * minmax(master["rain80_days"])
        + 0.30 * minmax(np.log1p(master["flood_polygons_2010_2025"]))
        + 0.20 * minmax(master["non_apt_households"])
        + 0.15 * minmax(master["summer_rn1hr_max_10yr"].fillna(0))
    ).round(1)
    master["composite_risk_score"] = (0.5 * master["heat_risk_score"] + 0.5 * master["flood_risk_score"]).round(1)

    heat_med = master["heat_risk_score"].median()
    flood_med = master["flood_risk_score"].median()

    def classify_quadrant(row: pd.Series) -> str:
        if row["heat_risk_score"] >= heat_med and row["flood_risk_score"] >= flood_med:
            return "복합 고위험"
        if row["heat_risk_score"] >= heat_med:
            return "폭염 집중"
        if row["flood_risk_score"] >= flood_med:
            return "침수 집중"
        return "상대적 저위험"

    master["risk_cluster"] = master.apply(classify_quadrant, axis=1)
    master = master.sort_values("composite_risk_score", ascending=False).reset_index(drop=True)
    master.to_csv(PROC_DIR / "seoul_25gu_master.csv", index=False, encoding="utf-8-sig")

    total_heat35 = int(master["heat35_days"].sum())
    total_heat35_missed = int(master["heat35_missed"].sum())
    total_rain80 = int(master["rain80_days"].sum())
    total_rain80_missed = int(master["rain80_missed"].sum())

    high_risk_gus = master[master["risk_cluster"] == "복합 고위험"]
    top10_gus = master.head(10)
    scenarios = [
        {
            "id": "scenario_1_full_seoul_pool",
            "name": "시나리오 1: 서울시 25개 구 통합 Risk Pool (전면 도입)",
            "target_gu_count": 25,
            "annual_premium_eok": actuarial_summary["seoul_risk_pool_combined"]["tech_prem"],
            "expected_payout_eok": actuarial_summary["seoul_risk_pool_combined"]["eal"],
            "tvar99_eok": actuarial_summary["seoul_risk_pool_combined"]["tvar99"],
            "basis_risk_resolved_pct": 100.0,
        },
        {
            "id": "scenario_2_top10_priority",
            "name": "시나리오 2: 복합·고위험 상위 10개 구 우선 도입",
            "target_gu_count": 10,
            "annual_premium_eok": round(float(top10_gus["tech_prem_pooled_eok"].sum()), 2),
            "expected_payout_eok": round(float(top10_gus["eal_total_eok"].sum()), 2),
            "tvar99_eok": round(pool_tvar99(top10_gus["gu_name"]), 2),
            "basis_risk_resolved_pct": round(
                float((top10_gus["heat35_missed"].sum() + top10_gus["rain80_missed"].sum()) / max(total_heat35_missed + total_rain80_missed, 1) * 100),
                1,
            ),
        },
        {
            "id": "scenario_3_compound_cluster",
            "name": f"시나리오 3: '복합 고위험' {len(high_risk_gus)}개 구 시범 도입",
            "target_gu_count": int(len(high_risk_gus)),
            "annual_premium_eok": round(float(high_risk_gus["tech_prem_pooled_eok"].sum()), 2),
            "expected_payout_eok": round(float(high_risk_gus["eal_total_eok"].sum()), 2),
            "tvar99_eok": round(pool_tvar99(high_risk_gus["gu_name"]), 2),
            "basis_risk_resolved_pct": round(
                float((high_risk_gus["heat35_missed"].sum() + high_risk_gus["rain80_missed"].sum()) / max(total_heat35_missed + total_rain80_missed, 1) * 100),
                1,
            ),
        },
    ]

    web_payload = {
        "meta": {
            "generated_at": "2026-11-26",
            "period": "2016-2025 (10년 기상) / 2010-2025 (14년 침수) / 2026 Q2 (인구·시설·점포 전수)",
            "gu_count": 25,
            "total_pop": int(master["total_pop"].sum()),
            "total_senior_60": int(master["senior_60_pop"].sum()),
            "total_vuln_households": int(master["vuln_cooling_households"].sum()),
            "total_non_apt_households": int(master["non_apt_households"].sum()),
            "total_stores": int(master["total_stores"].sum()),
            "total_cooling_shelters": int(master["cooling_shelters"].sum()),
            "total_senior_facilities": int(master["senior_facilities"].sum()),
        },
        "headline_kpis": {
            "heat35_total_gu_days": total_heat35,
            "heat35_missed_gu_days": total_heat35_missed,
            "heat35_basis_risk_pct": round(total_heat35_missed / max(total_heat35, 1) * 100, 1),
            "rain80_total_gu_days": total_rain80,
            "rain80_missed_gu_days": total_rain80_missed,
            "rain80_basis_risk_pct": round(total_rain80_missed / max(total_rain80, 1) * 100, 1),
            "heat_median_score": round(float(heat_med), 1),
            "flood_median_score": round(float(flood_med), 1),
        },
        "flood_validation": flood_summary,
        "sdot_validation": sdot_summary,
        "actuarial": actuarial_summary,
        "scenarios": scenarios,
        "districts": master.to_dict(orient="records"),
    }

    web_json_path = WEB_DATA_DIR / "seoul_climate_insurance.json"
    web_json_path.write_text(json.dumps(web_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== [상향식 전수 기반 B2G 서울시 지수형 기후보험 최종 산출] ===")
    print(f"  전수 반영: 총인구 {web_payload['meta']['total_pop']:,}명 | 60+고령 {web_payload['meta']['total_senior_60']:,}명 | 비아파트 {web_payload['meta']['total_non_apt_households']:,}가구 | 점포 {web_payload['meta']['total_stores']:,}개 | 쉼터 {web_payload['meta']['total_cooling_shelters']:,}개 | 노인시설 {web_payload['meta']['total_senior_facilities']:,}개")
    print(f"  구별 평균 지급한도: 폭염(연속2일>=35℃) {actuarial_summary['calibration_basis']['avg_heat_limit_eok']}억 | 호우80mm {actuarial_summary['calibration_basis']['avg_rain_tier1_eok']}억 | 호우100mm {actuarial_summary['calibration_basis']['avg_rain_tier2_eok']}억")
    print(f"  폭염 vs 침수 연간 상관계수: {actuarial_summary['heat_vs_rain_annual_corr']}")
    print(f"  서울시 25개 구 통합 Risk Pool 연 보험료: {actuarial_summary['seoul_risk_pool_combined']['tech_prem']}억 원 (기대지급액 EAL {actuarial_summary['seoul_risk_pool_combined']['eal']}억, TVaR99 {actuarial_summary['seoul_risk_pool_combined']['tvar99']}억)")
    print(f"  -> 폭염+침수 Multi-peril TVaR99 절감률: -{actuarial_summary['diversification_benefits']['multi_peril_tvar_reduction_pct']}% (연 {actuarial_summary['diversification_benefits']['multi_peril_prem_saving_eok']}억 절감)")
    print(f"  -> 공간 Risk Pooling TVaR99 절감률: -{actuarial_summary['diversification_benefits']['spatial_pool_tvar_reduction_pct']}% (연 {actuarial_summary['diversification_benefits']['spatial_pool_prem_saving_eok']}억 절감)")
    print(f"  -> 기후악화(+1℃/강수+15%) 시 연 보험료: {actuarial_summary['stress_test_climate_plus1c_rain15pct']['tech_prem_eok']}억 (+{actuarial_summary['stress_test_climate_plus1c_rain15pct']['prem_increase_pct']}%)")
    print("\n=== [도입 시나리오 3종] ===")
    for sc in scenarios:
        print(f"  - {sc['name']}: 연 보험료 {sc['annual_premium_eok']}억 / 기대지급 {sc['expected_payout_eok']}억 / 사각지대 해소 {sc['basis_risk_resolved_pct']}%")
    print("\n=== [복합 리스크 TOP 10 자치구 (구별 맞춤형 지급한도 & 보험료)] ===")
    cols = ["gu_name", "risk_cluster", "composite_risk_score", "vuln_cooling_households", "non_apt_households", "heat_limit_eok", "rain_tier2_limit_eok", "tech_prem_pooled_eok"]
    print(master[cols].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
