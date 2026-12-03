"""서울시 427개 행정동(2026) 초정밀(Hyper-local) 기후취약성 분석 및 잠재 침수 위험 예측 AI 모델.

출력물:
1. data/processed/seoul_dong_ai_master.csv  : 행정동별 인구·비아파트·쉼터·침수·AI 예측확률 마스터
2. outputs/web_data/seoul_dong_ai.json      : 웹 시뮬레이터용 행정동 정적 JSON
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
RAW_GEO = ROOT / "data" / "raw" / "geo"
RAW_DONG = ROOT / "data" / "raw" / "seoul_dong"
RAW_SEOUL = ROOT / "data" / "raw" / "seoul_opendata"
PROC_DIR = ROOT / "data" / "processed"
WEB_DATA_DIR = ROOT / "outputs" / "web_data"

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


def norm_dong(name: object) -> str:
    if not isinstance(name, str):
        return ""
    return name.strip().replace("?", "·").replace(".", "·").replace("제", "")


def main() -> None:
    # 1. 행정동 GeoJSON & 자치구 GeoJSON 공간 결합 -> 각 행정동에 정확한 자치구·면적(km2) 부여
    # 2026 최신 행정동 경계(src/build_dong_geo.py 산출). gu_name·code(8자리 ADSTRD_CD)를 파일에서 바로 쓴다.
    dong_geo = gpd.read_file(PROC_DIR / "seoul_dong_geo_2026.json").set_crs("EPSG:4326", allow_override=True)

    dong_5179 = dong_geo.to_crs("EPSG:5179")
    dong_geo["area_km2"] = (dong_5179.geometry.area / 1e6).round(3)
    dong_cent = dong_geo.copy()
    dong_cent["geometry"] = dong_5179.geometry.centroid.to_crs("EPSG:4326")
    dong_geo["dong_norm"] = dong_geo["name"].apply(norm_dong)
    dong_geo["centroid_lon"] = dong_cent.geometry.x.round(5)
    dong_geo["centroid_lat"] = dong_cent.geometry.y.round(5)

    # 2. 침수흔적도 43,112건 -> 행정동 공간 결합 (centroid 기준)
    flood = pd.read_csv(PROC_DIR / "seoul_flood_traces_raw_2010_2025.csv", low_memory=False)
    flood_valid = flood[flood["centroid_lon"].notna() & flood["centroid_lat"].notna()].copy()
    flood_pts = gpd.GeoDataFrame(
        flood_valid[["file_year", "F_AREA", "geom_area_m2", "F_SHIM"]],
        geometry=gpd.points_from_xy(flood_valid["centroid_lon"], flood_valid["centroid_lat"]),
        crs="EPSG:4326",
    )
    flood_joined = gpd.sjoin(flood_pts, dong_geo[["code", "geometry"]], how="inner", predicate="within")
    flood_joined["area_m2"] = pd.to_numeric(flood_joined["F_AREA"], errors="coerce").fillna(
        pd.to_numeric(flood_joined["geom_area_m2"], errors="coerce")
    )
    flood_joined["depth_m"] = pd.to_numeric(flood_joined["F_SHIM"], errors="coerce")

    flood_by_dong = flood_joined.groupby("code", as_index=False).agg(
        flood_count_all=("code", "size"),
        flood_count_recent=("file_year", lambda s: int((s >= 2016).sum())),
        flood_area_m2=("area_m2", "sum"),
        flood_mean_depth_m=("depth_m", "mean"),
    )

    # 3. 무더위쉼터 3,938개소 -> 행정동 공간 결합
    shelters = pd.read_csv(RAW_SEOUL / "seoul_cooling_shelters.csv", low_memory=False)
    shelters["LON"] = pd.to_numeric(shelters["LON"], errors="coerce")
    shelters["LAT"] = pd.to_numeric(shelters["LAT"], errors="coerce")
    sh_valid = shelters[shelters["LON"].between(126.7, 127.3) & shelters["LAT"].between(37.4, 37.75)].copy()
    sh_pts = gpd.GeoDataFrame(sh_valid[["EXT_OPR_YN"]], geometry=gpd.points_from_xy(sh_valid["LON"], sh_valid["LAT"]), crs="EPSG:4326")
    sh_joined = gpd.sjoin(sh_pts, dong_geo[["code", "geometry"]], how="inner", predicate="within")
    sh_by_dong = sh_joined.groupby("code", as_index=False).agg(
        cooling_shelters=("code", "size"),
    )

    # 4. 2026 Q2 425개 행정동 상주인구·고령인구·비아파트·소비지출 결합
    pop = pd.read_csv(RAW_DONG / "seoul_dong_resident_pop.csv")
    pop26 = pop[pop["STDR_YYQU_CD"] == pop["STDR_YYQU_CD"].max()].copy()
    pop26["gu_name"] = pop26["ADSTRD_CD"].astype(str).str[:5].map(SGG_CODE_TO_GU)
    pop26["dong_norm"] = pop26["ADSTRD_CD_NM"].apply(norm_dong)

    inc = pd.read_csv(RAW_DONG / "seoul_dong_income_consumption.csv")
    inc26 = inc[inc["STDR_YYQU_CD"] == inc["STDR_YYQU_CD"].max()].copy()
    pop26 = pop26.merge(
        inc26[["ADSTRD_CD", "EXPNDTR_TOTAMT", "MCP_EXPNDTR_TOTAMT"]],
        on="ADSTRD_CD",
        how="left",
    )

    # 행정동 코드(8자리 ADSTRD_CD) 기준 병합
    dong_df = pd.DataFrame(dong_geo.drop(columns="geometry"))
    dong_df = dong_df.merge(
        pop26[
            [
                "gu_name",
                "dong_norm",
                "TOT_REPOP_CO",
                "AGRDE_60_ABOVE_REPOP_CO",
                "TOT_HSHLD_CO",
                "APT_HSHLD_CO",
                "NON_APT_HSHLD_CO",
                "EXPNDTR_TOTAMT",
                "MCP_EXPNDTR_TOTAMT",
            ]
        ].assign(code=pop26["ADSTRD_CD"].astype(str)).drop(columns=["gu_name", "dong_norm"]).drop_duplicates(subset=["code"]),
        on="code",
        how="left",
    )
    dong_df = dong_df.merge(flood_by_dong, on="code", how="left").merge(sh_by_dong, on="code", how="left")

    # 결측치 구 평균 보정 (2013 GeoJSON vs 2026 행정동 통폐합 일부 차이 보정)
    for col in ["TOT_REPOP_CO", "AGRDE_60_ABOVE_REPOP_CO", "TOT_HSHLD_CO", "EXPNDTR_TOTAMT", "MCP_EXPNDTR_TOTAMT"]:
        dong_df[col] = dong_df.groupby("gu_name")[col].transform(lambda s: s.fillna(s.median()))

    # 원본 APT_HSHLD_CO가 전부 0이라, 아파트 단지(OpenAptInfo) 좌표를 동 폴리곤에 넣어 동별 아파트 세대를 만든다.
    # shortcut: 의무관리 단지 위주 + 좌표 없는 40단지 제외 → 비아파트는 상한 추정치
    apt = pd.read_csv(RAW_SEOUL / "seoul_apt_complex_info.csv")
    apt["TNOHSH"] = pd.to_numeric(apt["TNOHSH"], errors="coerce").fillna(0)
    apt = apt.dropna(subset=["XCRD", "YCRD"])
    apt_pts = gpd.GeoDataFrame(apt[["TNOHSH"]], geometry=gpd.points_from_xy(apt["XCRD"], apt["YCRD"]), crs="EPSG:4326")
    apt_by_dong = gpd.sjoin(apt_pts, dong_geo[["code", "geometry"]], how="inner", predicate="within").groupby("code")["TNOHSH"].sum()
    dong_df = dong_df.drop(columns=["APT_HSHLD_CO", "NON_APT_HSHLD_CO"])
    dong_df["APT_HSHLD_CO"] = dong_df["code"].map(apt_by_dong).fillna(0)
    dong_df["NON_APT_HSHLD_CO"] = (dong_df["TOT_HSHLD_CO"] - dong_df["APT_HSHLD_CO"]).clip(lower=0)
    print(f"  아파트 단지 동 매핑: {int(apt_by_dong.sum()):,}세대 / 아파트>총가구로 비아파트 0 처리된 동 {int((dong_df['APT_HSHLD_CO'] > dong_df['TOT_HSHLD_CO']).sum())}개")
    for col in ["flood_count_all", "flood_count_recent", "flood_area_m2", "cooling_shelters"]:
        dong_df[col] = dong_df[col].fillna(0)

    # 4-2. 동 단위 실측 피처 3종 결합 (각 src/build_dong_*.py 산출, code=8자리 행정동코드)
    #   지형·침수노출(DEM·침수예상도·토지피복·하천), 사람·경제 노출(고령1인가구·생활인구·점포·독거노인·수급), 위성 여름 지표면온도
    for fname in ["dong_terrain_features.csv", "dong_exposure_features.csv", "dong_lst_features.csv"]:
        feat = pd.read_csv(PROC_DIR / fname, dtype={"code": str}).drop(columns=["name", "gu_name"], errors="ignore")
        dong_df = dong_df.merge(feat, on="code", how="left")
        assert dong_df[feat.columns.drop("code")].notna().all().all(), fname

    # 5. 구별 10년 기상 마스터 결합
    gu_master = pd.read_csv(PROC_DIR / "seoul_25gu_master.csv")
    dong_df = dong_df.merge(
        gu_master[
            [
                "gu_name",
                "heat35_days",
                "heat35_basis_risk_pct",
                "rain80_days",
                "rain80_basis_risk_pct",
                "summer_rn1hr_max_10yr",
                "risk_cluster",
                "heat_limit_eok",
                "rain_tier2_limit_eok",
                "vuln_cooling_households",
            ]
        ],
        on="gu_name",
        how="left",
    )

    # 파생 피처 생성
    dong_df["pop_density"] = (dong_df["TOT_REPOP_CO"] / dong_df["area_km2"].clip(lower=0.1)).round(1)
    dong_df["senior_ratio_pct"] = (dong_df["AGRDE_60_ABOVE_REPOP_CO"] / dong_df["TOT_REPOP_CO"].clip(lower=1) * 100).round(1)
    dong_df["non_apt_ratio_pct"] = (dong_df["NON_APT_HSHLD_CO"] / dong_df["TOT_HSHLD_CO"].clip(lower=1) * 100).round(1)
    dong_df["non_apt_density"] = (dong_df["NON_APT_HSHLD_CO"] / dong_df["area_km2"].clip(lower=0.1)).round(1)
    dong_df["exp_per_capita_man"] = (dong_df["EXPNDTR_TOTAMT"] / dong_df["TOT_REPOP_CO"].clip(lower=1) / 10000.0).round(1)
    dong_df["shelters_per_1k_senior"] = (dong_df["cooling_shelters"] / (dong_df["AGRDE_60_ABOVE_REPOP_CO"].clip(lower=1) / 1000.0)).round(2)

    # 6. AI City 머신러닝 모델: 행정동 침수 고위험(실제 침수 20건 이상 다발동) 예측
    # 타겟 누수 없이 물리·인구·주거·기상·지리 변수만 사용!
    # 위경도·구 기상 복사값(80mm 일수·35℃ 일수)은 '어느 구인가'를 외우는 통로라 뺐다.
    # 빗물펌프장 거리는 과거 침수지에 펌프를 지은 역인과 우려로 제외. 강우는 구 단위 1시간 최다강수량 1개만 남긴다.
    feature_cols = [
        "non_apt_households_f",
        "non_apt_ratio_pct",
        "non_apt_density",
        "pop_density",
        "senior_ratio_pct",
        "area_km2",
        "elev_mean_m",
        "lowland_lt20m_ratio",
        "slope_mean_deg",
        "builtup_ratio",
        "flood_any_ratio",
        "flood_ge05m_ratio",
        "dist_waterway_km",
        "summer_rn1hr_max_10yr",
    ]
    dong_df["non_apt_households_f"] = dong_df["NON_APT_HSHLD_CO"]
    X = dong_df[feature_cols].fillna(dong_df[feature_cols].median())
    y = (dong_df["flood_count_all"] >= 20).astype(int)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=2026)
    rf = RandomForestClassifier(n_estimators=400, max_depth=6, min_samples_leaf=5, random_state=2026, class_weight="balanced")
    gb = GradientBoostingClassifier(n_estimators=180, max_depth=3, learning_rate=0.05, random_state=2026)

    prob_rf = cross_val_predict(rf, X, y, cv=cv, method="predict_proba")[:, 1]
    prob_gb = cross_val_predict(gb, X, y, cv=cv, method="predict_proba")[:, 1]
    prob_ens = 0.5 * prob_rf + 0.5 * prob_gb

    auc_rf = roc_auc_score(y, prob_rf)
    auc_gb = roc_auc_score(y, prob_gb)
    auc_ens = roc_auc_score(y, prob_ens)

    # 공간 누수 점검: 같은 구의 동이 학습·검증에 섞이지 않도록 구 단위로 나눈 CV (새 지역 일반화 성능)
    gcv = list(GroupKFold(n_splits=5).split(X, y, groups=dong_df["gu_name"]))
    prob_ens_grp = 0.5 * cross_val_predict(rf, X, y, cv=gcv, method="predict_proba")[:, 1] + 0.5 * cross_val_predict(gb, X, y, cv=gcv, method="predict_proba")[:, 1]
    auc_ens_grp = roc_auc_score(y, prob_ens_grp)

    rf.fit(X, y)
    feat_names_kr = {
        "non_apt_households_f": "비아파트 가구수",
        "non_apt_ratio_pct": "비아파트 비율(%)",
        "non_apt_density": "비아파트 밀도",
        "pop_density": "인구 밀도",
        "senior_ratio_pct": "고령인구 비율(%)",
        "area_km2": "행정동 면적",
        "elev_mean_m": "평균 고도(DEM)",
        "lowland_lt20m_ratio": "저지대(<20m) 비율",
        "slope_mean_deg": "평균 경사",
        "builtup_ratio": "시가화(불투수) 비율",
        "flood_any_ratio": "침수예상 면적비율",
        "flood_ge05m_ratio": "침수심≥0.5m 예상비율",
        "dist_waterway_km": "하천까지 거리",
        "summer_rn1hr_max_10yr": "1시간 최다강수량(구)",
    }
    feat_imp = sorted(
        [{"feature": feat_names_kr[c], "importance_pct": round(float(imp * 100), 1)} for c, imp in zip(feature_cols, rf.feature_importances_)],
        key=lambda x: x["importance_pct"],
        reverse=True,
    )

    # 동별 확률은 '자기 구를 학습에 쓰지 않은' 구 단위 GroupKFold 예측을 쓴다 (새 지역 일반화 관점에서 정직한 값)
    dong_df["ai_flood_risk_prob_pct"] = (prob_ens_grp * 100).round(1)
    blind_cut = float(np.percentile(dong_df["ai_flood_risk_prob_pct"], 75))
    # 잠재 침수 사각지대: 과거 침수 10건 미만인데 AI 예측 확률이 서울 상위 25%
    dong_df["is_latent_flood_blindspot"] = (dong_df["flood_count_all"] < 10) & (dong_df["ai_flood_risk_prob_pct"] >= blind_cut)

    # 행정동 종합 취약성 스코어 (0~100)
    def mm(s: pd.Series) -> pd.Series:
        lo, hi = s.min(), s.max()
        return (s - lo) / (hi - lo) * 100 if hi > lo else pd.Series(50.0, index=s.index)

    # 폭염 취약 점수 (0~100, 가중치는 가정): 위성 열섬 + 고령 1인가구 + 수급 독거노인 + 낮 고령 생활인구 + 고립 고령자
    dong_df["heat_vuln_score"] = (
        0.35 * mm(dong_df["lst_anomaly_c"])
        + 0.25 * mm(dong_df["elderly65_single"])
        + 0.15 * mm(dong_df["solitary_elderly_recipient"])
        + 0.15 * mm(dong_df["livpop65_wkday_1417"])
        + 0.10 * mm(dong_df["elderly65_isolated"])
    ).round(1)
    dong_df["flood_vuln_score"] = (
        0.50 * mm(dong_df["ai_flood_risk_prob_pct"])
        + 0.30 * mm(dong_df["NON_APT_HSHLD_CO"])
        + 0.20 * mm(np.log1p(dong_df["flood_count_all"]))
    ).round(1)
    dong_df["dong_vuln_score"] = (0.5 * dong_df["heat_vuln_score"] + 0.5 * dong_df["flood_vuln_score"]).round(1)

    # 구 지급한도의 동 단위 배분 (구 한도 산식과 같은 구성요소를 동 실측값으로 나눈다 → 새 가중치 없음)
    #   폭염: 가구 몫(취약가구×1만원)은 구 안 독거노인 비중, 시설 몫은 구 안 무더위쉼터 비중
    #   호우 Tier2: 구 노출 산식(비아파트 50%·점포 30%·침수흔적 20%)을 구 안 동 비중으로 적용
    def gu_share(col: str) -> pd.Series:
        tot = dong_df.groupby("gu_name")[col].transform("sum")
        return (dong_df[col] / tot.where(tot > 0)).fillna(0)

    hh_part = dong_df["vuln_cooling_households"] * 10000.0 / 1e8
    fac_part = (dong_df["heat_limit_eok"] - hh_part).clip(lower=0)
    dong_df["heat_alloc_eok"] = (hh_part * gu_share("solitary_elderly") + fac_part * gu_share("cooling_shelters")).round(4)
    dong_df["rain_t2_alloc_eok"] = (
        dong_df["rain_tier2_limit_eok"]
        * (0.5 * gu_share("NON_APT_HSHLD_CO") + 0.3 * gu_share("stores_total") + 0.2 * gu_share("flood_count_all"))
    ).round(4)
    # 배분 합 = 구 한도인지 확인 (구 안 쉼터가 0인 경우 등 누락 방지)
    chk = dong_df.groupby("gu_name")[["heat_alloc_eok", "rain_t2_alloc_eok", "heat_limit_eok", "rain_tier2_limit_eok"]].agg(
        {"heat_alloc_eok": "sum", "rain_t2_alloc_eok": "sum", "heat_limit_eok": "first", "rain_tier2_limit_eok": "first"})
    assert np.allclose(chk["heat_alloc_eok"], chk["heat_limit_eok"], atol=0.01), chk
    assert np.allclose(chk["rain_t2_alloc_eok"], chk["rain_tier2_limit_eok"], atol=0.01), chk

    out_cols = [
        "code",
        "name",
        "gu_name",
        "area_km2",
        "centroid_lon",
        "centroid_lat",
        "TOT_REPOP_CO",
        "AGRDE_60_ABOVE_REPOP_CO",
        "senior_ratio_pct",
        "NON_APT_HSHLD_CO",
        "non_apt_ratio_pct",
        "cooling_shelters",
        "shelters_per_1k_senior",
        "flood_count_all",
        "flood_count_recent",
        "flood_area_m2",
        "ai_flood_risk_prob_pct",
        "is_latent_flood_blindspot",
        "dong_vuln_score",
        "heat_vuln_score",
        "flood_vuln_score",
        "heat_alloc_eok",
        "rain_t2_alloc_eok",
        "lst_anomaly_c",
        "ndvi_mean",
        "elderly65_single",
        "solitary_elderly",
        "solitary_elderly_recipient",
        "livpop65_wkday_1417",
        "stores_total",
        "elev_mean_m",
        "lowland_lt20m_ratio",
        "builtup_ratio",
        "flood_any_ratio",
    ]
    final_df = dong_df[out_cols].sort_values("dong_vuln_score", ascending=False).reset_index(drop=True)
    final_df.to_csv(PROC_DIR / "seoul_dong_ai_master.csv", index=False, encoding="utf-8-sig")

    latent_top = final_df[final_df["is_latent_flood_blindspot"]].sort_values("ai_flood_risk_prob_pct", ascending=False).head(15)
    top20 = final_df.head(20)

    ai_payload = {
        "model_metrics": {
            "n_dongs": int(len(final_df)),
            "positive_high_flood_dongs": int(y.sum()),
            "cv_roc_auc_rf": round(float(auc_rf), 3),
            "cv_roc_auc_gb": round(float(auc_gb), 3),
            "cv_roc_auc_ensemble": round(float(auc_ens), 3),
            "cv_roc_auc_ensemble_group_by_gu": round(float(auc_ens_grp), 3),
            "latent_blindspot_count": int(final_df["is_latent_flood_blindspot"].sum()),
            "latent_blindspot_prob_cut_pct": round(blind_cut, 1),
            "features_used": [feat_names_kr[c] for c in feature_cols],
        },
        "feature_importance": feat_imp,
        "top20_priority_dongs": top20.to_dict(orient="records"),
        "latent_flood_blindspots": latent_top.to_dict(orient="records"),
        "dongs": final_df.to_dict(orient="records"),
    }
    (WEB_DATA_DIR / "seoul_dong_ai.json").write_text(json.dumps(ai_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== [427개 행정동 초정밀 분석 & AI 침수위험 예측 모델 결과] ===")
    print(f"  행정동 수: {len(final_df)}개 | 실제 침수다발동(≥20건): {int(y.sum())}개")
    print(f"  5-Fold CV ROC-AUC: RF={auc_rf:.3f} | GB={auc_gb:.3f} | Ensemble={auc_ens:.3f} | 구 단위 GroupKFold={auc_ens_grp:.3f}")
    print(f"  AI 탐지 '잠재 침수 사각지대(과거 <10건 & AI확률 상위 25%)': {int(final_df['is_latent_flood_blindspot'].sum())}개 행정동")
    print("\n[AI 변수 중요도 TOP 6]")
    for fi in feat_imp[:6]:
        print(f"  - {fi['feature']:18s}: {fi['importance_pct']}%")
    print("\n[우선 도입 최상위 행정동 TOP 10]")
    print(top20[["gu_name", "name", "dong_vuln_score", "AGRDE_60_ABOVE_REPOP_CO", "NON_APT_HSHLD_CO", "flood_count_all", "ai_flood_risk_prob_pct"]].head(10).to_string(index=False))
    print("\n[AI 탐지 '잠재 침수 사각지대' TOP 8 (아직 피해 적지만 위험조건 충족!)]")
    print(latent_top[["gu_name", "name", "flood_count_all", "ai_flood_risk_prob_pct", "NON_APT_HSHLD_CO", "non_apt_ratio_pct"]].head(8).to_string(index=False))


if __name__ == "__main__":
    main()
