"""실제 피해 원장 기반 트리거 백테스트 (ASOS 108 단일 관측소 vs 구별 AWS).

입력 (src/fetch_disaster_damage.py 산출, 수집일 2026-11-29):
  data/raw/disaster/seoul_natural_disaster_damage_gu_year.csv  서울통계 DT_201004_O160036 (NDMS 피해상황 총괄표)
      https://stat.eseoul.go.kr/statHtml/statHtml.do?orgId=201&tblId=DT_201004_O160036
  data/raw/disaster/kdca_heat_illness_seoul.csv                질병관리청 온열질환 감시 (data.go.kr 15149889)
  data/raw/disaster/mois_flood_insurance_seoul_sido.csv        행안부 풍수해보험 가입·지급 (data.go.kr 15052708/15052707)
  기상 패널: src/analyze_climate_insurance.build_weather_panel() (구×일, 2016~2025, 수정 없이 import)

산출물:
  data/processed/loss_backtest_gu_year.csv   구×연도(2016~2025) 트리거 발동일수·실제 피해·온열질환자
  outputs/web_data/loss_backtest.json         발표용 핵심 수치(평탄 키) + 혼동행렬·임계값별 AUC 표

방법:
  침수 — 구×연도(2016~2024)에서 '해당 연도 트리거 발동 여부' vs '주택침수 세대>0'. ASOS 기준은 종로 1개 지점이
         발동하면 25개 구 모두 같은 값(업계 표준 단일 관측소 방식). 피해 커버율 = 피해 있던 구-연 중 트리거 발동 비율.
  폭염 — 구×일(2019~2025, 5~9월)에서 온열질환자≥1 을 이벤트로, 일최고기온 임계(33/34/35℃) 및 연속2일 35℃ 트리거의
         민감도·특이도·이진 AUC((TPR+TNR)/2)와 연속값 AUC를 ASOS vs 구별 AWS로 비교.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyze_climate_insurance import ALL_25_GU, build_weather_panel  # noqa: E402

RAW = ROOT / "data" / "raw" / "disaster"
OUT_CSV = ROOT / "data" / "processed" / "loss_backtest_gu_year.csv"
OUT_JSON = ROOT / "outputs" / "web_data" / "loss_backtest.json"
FLOOD_YEARS = range(2016, 2025)
HEAT_YEARS = range(2019, 2026)  # 온열질환 신고에 발생시군구가 기재된 기간
HEAT_MONTHS = [5, 6, 7, 8, 9]


def confusion(trig: pd.Series, loss: pd.Series, weight: pd.Series) -> dict:
    tp = int((trig & loss).sum()); fn = int((~trig & loss).sum())
    fp = int((trig & ~loss).sum()); tn = int((~trig & ~loss).sum())
    return {
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "loss_coverage": round(tp / (tp + fn), 4) if tp + fn else None,       # 피해 커버율(민감도)
        "damage_weighted_coverage": round(float(weight[trig & loss].sum() / weight[loss].sum()), 4),
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "false_alarm_rate": round(fp / (fp + tn), 4) if fp + tn else None,
    }


def main() -> None:
    panel, _ = build_weather_panel()
    panel = panel[panel["gu_name"].isin(ALL_25_GU)].copy()
    panel["aws_trig80"] = panel["rn_day"] >= 80.0
    panel["aws_trig100"] = panel["rn_day"] >= 100.0
    panel["asos_trig80"] = panel["asos_rn_day"] >= 80.0
    panel["asos_trig100"] = panel["asos_rn_day"] >= 100.0

    # ------------------------------------------------------------ 구×연도 패널
    gy = panel.groupby(["gu_name", "year"]).agg(
        aws_rn_day_max=("rn_day", "max"), asos_rn_day_max=("asos_rn_day", "max"),
        aws_trig80_days=("aws_trig80", "sum"), aws_trig100_days=("aws_trig100", "sum"),
        asos_trig80_days=("asos_trig80", "sum"), asos_trig100_days=("asos_trig100", "sum"),
        aws_heat35c2_days=("heat35_consec2", "sum"), asos_heat35c2_days=("asos_heat35_consec2", "sum"),
    ).reset_index()

    dmg = pd.read_csv(RAW / "seoul_natural_disaster_damage_gu_year.csv")
    dmg = dmg[dmg["gu_name"].isin(ALL_25_GU)]
    gy = gy.merge(dmg[["gu_name", "year", "flooded_households", "displaced", "damage_krw_thousand"]],
                  on=["gu_name", "year"], how="left")  # 2025는 통계 미공표 → 명시적 결측(NaN)

    heat = pd.read_csv(RAW / "kdca_heat_illness_seoul.csv")
    heat = heat[heat["발생시군구"].isin(ALL_25_GU)].copy()
    heat["date"] = pd.to_datetime(heat["발생일자"]).dt.strftime("%Y%m%d")
    heat_gd = heat.groupby(["발생시군구", "date"]).size().rename("patients").reset_index().rename(columns={"발생시군구": "gu_name"})
    heat_gd["year"] = heat_gd["date"].str[:4].astype(int)
    gy = gy.merge(heat_gd.groupby(["gu_name", "year"])["patients"].sum().rename("heat_patients").reset_index(),
                  on=["gu_name", "year"], how="left")
    gy.loc[gy["year"].isin(HEAT_YEARS), "heat_patients"] = gy.loc[gy["year"].isin(HEAT_YEARS), "heat_patients"].fillna(0)
    gy["loss_event"] = (gy["flooded_households"] > 0).where(gy["flooded_households"].notna())
    assert gy.groupby("year").size().eq(25).all()
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    gy.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    # ------------------------------------------------------------ 침수 백테스트
    f = gy[gy["year"].isin(FLOOD_YEARS)].copy()
    loss = f["flooded_households"] > 0
    w = f["damage_krw_thousand"]
    flood_cm = {
        name: confusion(f[col] > 0, loss, w)
        for name, col in [("asos80", "asos_trig80_days"), ("aws80", "aws_trig80_days"),
                          ("asos100", "asos_trig100_days"), ("aws100", "aws_trig100_days")]
    }
    hh_cov = {k: round(float(f.loc[(f[c] > 0) & loss, "flooded_households"].sum() / f.loc[loss, "flooded_households"].sum()), 4)
              for k, c in [("asos80", "asos_trig80_days"), ("aws80", "aws_trig80_days")]}
    rho_aws, p_aws = stats.spearmanr(f["aws_trig80_days"], f["damage_krw_thousand"])
    rho_asos, p_asos = stats.spearmanr(f["asos_trig80_days"], f["damage_krw_thousand"])
    rho_rmax, p_rmax = stats.spearmanr(f["aws_rn_day_max"], f["damage_krw_thousand"])
    rho_rmax_asos, p_rmax_asos = stats.spearmanr(f["asos_rn_day_max"], f["damage_krw_thousand"])
    auc_rain_aws = roc_auc_score(loss, f["aws_rn_day_max"])
    auc_rain_asos = roc_auc_score(loss, f["asos_rn_day_max"])
    # 2022(8·8 강남 폭우) 단년도 구별 비교
    f22 = f[f["year"] == 2022]
    l22 = f22["flooded_households"] > 0

    # ------------------------------------------------------------ 폭염 백테스트 (구×일)
    hp = panel[panel["year"].isin(HEAT_YEARS) & panel["month"].isin(HEAT_MONTHS)].merge(
        heat_gd[["gu_name", "date", "patients"]], on=["gu_name", "date"], how="left")
    hp["patients"] = hp["patients"].fillna(0)
    hp = hp.dropna(subset=["ta_max", "asos_ta_max"])
    ev = hp["patients"] >= 1
    heat_thr = []
    for thr in (33, 34, 35):
        for src, col in (("asos", "asos_ta_max"), ("aws", "ta_max")):
            trig = hp[col] >= thr
            tpr = float((trig & ev).sum() / ev.sum()); tnr = float((~trig & ~ev).sum() / (~ev).sum())
            heat_thr.append({"threshold_c": thr, "source": src, "trigger_days": int(trig.sum()),
                             "sensitivity": round(tpr, 4), "specificity": round(tnr, 4),
                             "binary_auc": round((tpr + tnr) / 2, 4),
                             "patients_captured_share": round(float(hp.loc[trig, "patients"].sum() / hp["patients"].sum()), 4),
                             "patients_per_trigger_day": round(float(hp.loc[trig, "patients"].mean()), 3) if trig.any() else None})
    c2 = {}
    for src, col in (("asos", "asos_heat35_consec2"), ("aws", "heat35_consec2")):
        t = hp[col].astype(bool)
        c2[src] = {"trigger_gu_days": int(t.sum()),
                   "patients_per_gu_day_trigger": round(float(hp.loc[t, "patients"].mean()), 3),
                   "patients_per_gu_day_nontrigger": round(float(hp.loc[~t, "patients"].mean()), 3),
                   "patients_captured_share": round(float(hp.loc[t, "patients"].sum() / hp["patients"].sum()), 4),
                   "sensitivity": round(float((t & ev).sum() / ev.sum()), 4)}
        c2[src]["rate_ratio"] = round(c2[src]["patients_per_gu_day_trigger"] / c2[src]["patients_per_gu_day_nontrigger"], 2)
    auc_cont_aws = roc_auc_score(ev, hp["ta_max"])
    auc_cont_asos = roc_auc_score(ev, hp["asos_ta_max"])

    # ------------------------------------------------------------ 보호격차 (2022)
    ins = pd.read_csv(RAW / "mois_flood_insurance_seoul_sido.csv")
    claim = ins[ins["kind"] == "claim"].set_index("년도")
    join = ins[ins["kind"] == "join"].set_index("년도")
    tot = pd.read_csv(RAW / "seoul_natural_disaster_damage_gu_year.csv").query("gu_name == '서울시 합계'").set_index("year")
    gap = {int(y): {"claim_krw_thousand": float(claim.loc[y, "보험금합계(천원)"]),
                    "damage_krw_thousand": float(tot.loc[y, "damage_krw_thousand"]),
                    "flooded_households": int(tot.loc[y, "flooded_households"]),
                    "claim_count": int(claim.loc[y, "지급건수합계(건)"]),
                    "policies": int(join.loc[y, "총 가입건수"])} for y in claim.index if y in tot.index}
    for v in gap.values():
        v["claim_to_damage_ratio"] = round(v["claim_krw_thousand"] / v["damage_krw_thousand"], 4) if v["damage_krw_thousand"] else None

    a80, s80 = flood_cm["aws80"], flood_cm["asos80"]
    a35 = next(r for r in heat_thr if r["threshold_c"] == 35 and r["source"] == "aws")
    s35 = next(r for r in heat_thr if r["threshold_c"] == 35 and r["source"] == "asos")
    g22 = gap[2022]
    result = {
        "meta": {"generated": "2026-11-29", "flood_years": "2016-2024", "heat_years": "2019-2025 (5~9월)",
                 "flood_unit": "구×연도 n=%d" % len(f), "heat_unit": "구×일 n=%d" % len(hp),
                 "sources": ["서울통계 DT_201004_O160036", "질병관리청 온열질환 감시(15149889)", "행안부 풍수해보험(15052707/15052708)",
                             "기상청 ASOS 108·서울 AWS"]},
        # --- 발표용 평탄 키
        "flood_loss_gu_years": int(loss.sum()),
        "flood_asos80_loss_coverage": s80["loss_coverage"], "flood_aws80_loss_coverage": a80["loss_coverage"],
        "flood_asos80_damage_weighted_coverage": s80["damage_weighted_coverage"],
        "flood_aws80_damage_weighted_coverage": a80["damage_weighted_coverage"],
        "flood_asos80_households_weighted_coverage": hh_cov["asos80"], "flood_aws80_households_weighted_coverage": hh_cov["aws80"],
        "flood_asos80_precision": s80["precision"], "flood_aws80_precision": a80["precision"],
        "flood_asos100_loss_coverage": flood_cm["asos100"]["loss_coverage"], "flood_aws100_loss_coverage": flood_cm["aws100"]["loss_coverage"],
        "flood_asos100_damage_weighted_coverage": flood_cm["asos100"]["damage_weighted_coverage"],
        "flood_aws100_damage_weighted_coverage": flood_cm["aws100"]["damage_weighted_coverage"],
        "flood_spearman_aws80days_vs_damage": round(float(rho_aws), 3), "flood_spearman_aws80days_p": round(float(p_aws), 5),
        "flood_spearman_asos80days_vs_damage": round(float(rho_asos), 3), "flood_spearman_asos80days_p": round(float(p_asos), 5),
        "flood_spearman_aws_rainmax_vs_damage": round(float(rho_rmax), 3), "flood_spearman_aws_rainmax_p": round(float(p_rmax), 5),
        "flood_spearman_asos_rainmax_vs_damage": round(float(rho_rmax_asos), 3), "flood_spearman_asos_rainmax_p": round(float(p_rmax_asos), 5),
        "flood_auc_rainmax_aws": round(float(auc_rain_aws), 3), "flood_auc_rainmax_asos": round(float(auc_rain_asos), 3),
        "flood_2022_loss_gu": int(l22.sum()),
        "flood_2022_aws80_hit_gu": int(((f22["aws_trig80_days"] > 0) & l22).sum()),
        "flood_2022_asos80_hit_gu": int(((f22["asos_trig80_days"] > 0) & l22).sum()),
        "heat_event_gu_days": int(ev.sum()), "heat_total_patients": int(hp["patients"].sum()),
        "heat_aws_consec2_rate_ratio": c2["aws"]["rate_ratio"], "heat_asos_consec2_rate_ratio": c2["asos"]["rate_ratio"],
        "heat_aws_consec2_patients_per_day": c2["aws"]["patients_per_gu_day_trigger"],
        "heat_asos_consec2_patients_per_day": c2["asos"]["patients_per_gu_day_trigger"],
        "heat_nontrigger_patients_per_day_aws": c2["aws"]["patients_per_gu_day_nontrigger"],
        "heat_aws_consec2_patients_captured": c2["aws"]["patients_captured_share"],
        "heat_asos_consec2_patients_captured": c2["asos"]["patients_captured_share"],
        "heat_aws35_binary_auc": a35["binary_auc"], "heat_asos35_binary_auc": s35["binary_auc"],
        "heat_auc_continuous_aws": round(float(auc_cont_aws), 3), "heat_auc_continuous_asos": round(float(auc_cont_asos), 3),
        "gap_2022_claim_krw_thousand": g22["claim_krw_thousand"], "gap_2022_damage_krw_thousand": g22["damage_krw_thousand"],
        "gap_2022_claim_to_damage_ratio": g22["claim_to_damage_ratio"],
        "gap_2022_claim_count": g22["claim_count"], "gap_2022_flooded_households": g22["flooded_households"],
        "gap_2022_policies": g22["policies"],
        # --- 상세 표
        "flood_confusion": flood_cm,
        "heat_thresholds": heat_thr,
        "heat_consec2": c2,
        "protection_gap_by_year": gap,
        "flood_2022_by_gu": f22[["gu_name", "aws_rn_day_max", "asos_rn_day_max", "aws_trig80_days", "asos_trig80_days",
                                 "flooded_households", "damage_krw_thousand"]].sort_values("damage_krw_thousand", ascending=False).to_dict("records"),
    }
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    flat = {k: v for k, v in result.items() if not isinstance(v, (dict, list))}
    print(json.dumps(flat, ensure_ascii=False, indent=1))
    print(pd.DataFrame(heat_thr).to_string())
    print(json.dumps(flood_cm, ensure_ascii=False))


if __name__ == "__main__":
    main()
