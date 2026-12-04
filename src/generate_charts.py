"""발표용(PPT 20장) 300 DPI 고해상도 차트·서울 지도 일괄 생성 스크립트.

모든 그래프에 제목, 축 이름, 단위, 출처를 포함한다 (AGENTS.md 6절 준수).
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
RAW_GEO = ROOT / "data" / "raw" / "geo"
WEB_DATA = ROOT / "outputs" / "web_data"
FIG_DIR = ROOT / "outputs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# 발표용 통일 스타일 (깔끔한 화이트 배경 + 딥네이비/앰버/코랄 팔레트)
plt.rcParams["font.family"] = "Apple SD Gothic Neo"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8

NAVY = "#0F172A"
SLATE = "#475569"
BLUE = "#2563EB"
TEAL = "#0D9488"
AMBER = "#D97706"
CORAL = "#DC2626"
LIGHT_BG = "#F8FAFC"


def add_source(fig: plt.Figure, text: str) -> None:
    fig.text(0.015, 0.01, f"출처: {text}", fontsize=8.5, color="#64748B", ha="left")


def short_gu(name: str) -> str:
    return name if name == "중구" else name.removesuffix("구")


def main() -> None:
    gu_master = pd.read_csv(PROC_DIR / "seoul_25gu_master.csv")
    dong_master = pd.read_csv(PROC_DIR / "seoul_dong_ai_master.csv")
    data_gu = json.loads((WEB_DATA / "seoul_climate_insurance.json").read_text(encoding="utf-8"))
    data_dong = json.loads((WEB_DATA / "seoul_dong_ai.json").read_text(encoding="utf-8"))

    gu_geo = gpd.read_file(RAW_GEO / "seoul_gu_geo.json").set_crs("EPSG:4326", allow_override=True)
    gu_geo = gu_geo.merge(gu_master, left_on="name", right_on="gu_name", how="left")
    gu_geo["centroid"] = gu_geo.to_crs("EPSG:5179").geometry.centroid.to_crs("EPSG:4326")

    dong_geo = gpd.read_file(ROOT / "data" / "processed" / "seoul_dong_geo_2026.json").set_crs("EPSG:4326", allow_override=True)
    dong_geo["code"] = dong_geo["code"].astype(str)
    dong_master["code"] = dong_master["code"].astype(str)
    dong_geo = dong_geo.merge(dong_master, on="code", how="left", suffixes=("", "_m"))

    # ------------------------------------------------------------------
    # FIG 01: 폭염 & 호우 베이시스 리스크(사각지대율) 서울 25개 구 Choropleth 지도
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.2), dpi=300)
    hk = data_gu["headline_kpis"]
    th = gu_master.loc[gu_master["heat35_basis_risk_pct"].idxmax()]
    tr = gu_master.loc[gu_master["rain80_basis_risk_pct"].idxmax()]
    specs = [
        ("heat35_basis_risk_pct", "폭염(≥35℃) 종로 기준 미지급 사각지대율 (%)", "YlOrRd", f"전체 {hk['heat35_basis_risk_pct']}% ({short_gu(th['gu_name'])} {th['heat35_basis_risk_pct']:.1f}% 최고)"),
        ("rain80_basis_risk_pct", "극한호우(≥80mm) 종로 기준 미지급 사각지대율 (%)", "PuBu", f"전체 {hk['rain80_basis_risk_pct']}% ({short_gu(tr['gu_name'])} {tr['rain80_basis_risk_pct']:.1f}% 최고)"),
    ]
    for ax, (col, title, cmap, sub) in zip(axes, specs):
        gu_geo.plot(
            column=col,
            cmap=cmap,
            linewidth=0.9,
            edgecolor="white",
            legend=True,
            legend_kwds={"shrink": 0.72, "label": "미지급 사각지대율 (%)"},
            ax=ax,
        )
        for _, row in gu_geo.iterrows():
            x, y = row["centroid"].x, row["centroid"].y
            val = row[col]
            txt_color = "white" if val >= gu_geo[col].quantile(0.72) else NAVY
            ax.text(x, y, f"{short_gu(row['name'])}\n{val:.0f}%", fontsize=7.2, ha="center", va="center", color=txt_color, fontweight="bold")
        ax.set_title(f"{title}\n({sub})", fontsize=12, fontweight="bold", color=NAVY, pad=10)
        ax.axis("off")

    fig.suptitle("서울시 25개 자치구 단일 관측소(종로 ASOS 108) 기준 지수형 보험 베이시스 리스크 (2016~2025)", fontsize=14, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "기상청 ASOS 서울(108) 및 서울 AWS 27개 지점 일자료(2016~2025) 자체 분석")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig01_basis_risk_maps.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 02: 폭염 & 호우 사각지대 TOP 10 자치구 수평 막대 비교
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.6), dpi=300)
    top_heat = gu_master.sort_values("heat35_missed", ascending=False).head(10).iloc[::-1]
    axes[0].barh(top_heat["gu_name"], top_heat["heat35_days"], color="#FED7AA", label="전체 35℃ 이상 일수")
    axes[0].barh(top_heat["gu_name"], top_heat["heat35_missed"], color=CORAL, label="종로 기준 미지급(사각지대)")
    for i, (_, r) in enumerate(top_heat.iterrows()):
        axes[0].text(r["heat35_days"] + 1.5, i, f"{int(r['heat35_missed'])}일 ({r['heat35_basis_risk_pct']:.1f}%)", va="center", fontsize=8.8, fontweight="bold", color=CORAL)
    axes[0].set_title("폭염(≥35℃) 미지급 사각지대 TOP 10 자치구", fontsize=12, fontweight="bold", color=NAVY)
    axes[0].set_xlabel("10년 누적 발동일수 (일)", fontsize=10)
    axes[0].set_xlim(0, top_heat["heat35_days"].max() * 1.32)
    axes[0].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=8.5)
    axes[0].spines[["top", "right"]].set_visible(False)

    top_rain = gu_master.sort_values("rain80_missed", ascending=False).head(10).iloc[::-1]
    axes[1].barh(top_rain["gu_name"], top_rain["rain80_days"], color="#BFDBFE", label="전체 80mm 이상 일수")
    axes[1].barh(top_rain["gu_name"], top_rain["rain80_missed"], color=BLUE, label="종로 기준 미지급(사각지대)")
    for i, (_, r) in enumerate(top_rain.iterrows()):
        axes[1].text(r["rain80_days"] + 0.5, i, f"{int(r['rain80_missed'])}일 ({r['rain80_basis_risk_pct']:.1f}%)", va="center", fontsize=8.8, fontweight="bold", color=BLUE)
    axes[1].set_title("극한호우(≥80mm) 미지급 사각지대 TOP 10 자치구", fontsize=12, fontweight="bold", color=NAVY)
    axes[1].set_xlabel("10년 누적 발동일수 (일)", fontsize=10)
    axes[1].set_xlim(0, top_rain["rain80_days"].max() * 1.32)
    axes[1].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=8.5)
    axes[1].spines[["top", "right"]].set_visible(False)

    fig.suptitle("종로 대표 관측소(ASOS 108)만 믿으면 놓치는 자치구별 폭염·호우 피해일 (2016~2025)", fontsize=13.5, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "기상청 ASOS(108)·AWS 27개 지점 일자료(2016~2025) 자체 분석")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig02_basis_risk_top10.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 03: 실제 피해로 검증한 트리거 백테스트 (침수흔적 연도 추이 · 피해 커버율 · 보호격차)
    # ------------------------------------------------------------------
    lb = json.loads((WEB_DATA / "loss_backtest.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.25, 0.9]})
    by_yr = data_gu["flood_validation"]["by_year"]
    yrs = sorted(by_yr.keys())
    vals = [by_yr[y] for y in yrs]
    colors_yr = [CORAL if y in ("2022", "2025") else ("#94A3B8" if int(y) < 2016 else BLUE) for y in yrs]
    axes[0].bar(yrs, vals, color=colors_yr, width=0.68)
    for i, (y, v) in enumerate(zip(yrs, vals)):
        if v >= 800:
            axes[0].text(i, v + 300, f"{v:,}", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=NAVY)
    axes[0].set_title(f"(a) 침수흔적 폴리곤 연도별 추이 (총 {sum(vals):,}개)", fontsize=11, fontweight="bold", color=NAVY)
    axes[0].set_ylabel("침수흔적 폴리곤 수 (개)", fontsize=9.5)
    axes[0].tick_params(axis="x", rotation=60, labelsize=8)
    axes[0].yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    axes[0].spines[["top", "right"]].set_visible(False)

    fc = lb["flood_confusion"]
    hc = lb["heat_consec2"]
    groups = ["침수 피해 구-연\n포착률 (≥100mm)", "트리거 발동 시\n실제 피해 비율", "온열질환자\n포착률 (연속2일≥35℃)"]
    asos_v = [fc["asos100"]["loss_coverage"] * 100, fc["asos100"]["precision"] * 100, hc["asos"]["patients_captured_share"] * 100]
    aws_v = [fc["aws100"]["loss_coverage"] * 100, fc["aws100"]["precision"] * 100, hc["aws"]["patients_captured_share"] * 100]
    xg = np.arange(len(groups))
    b1 = axes[1].bar(xg - 0.19, asos_v, width=0.36, color="#94A3B8", label="종로 ASOS 단일 관측소")
    b2 = axes[1].bar(xg + 0.19, aws_v, width=0.36, color=BLUE, label="구별 AWS (제안)")
    for bars in (b1, b2):
        for b in bars:
            axes[1].text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, f"{b.get_height():.1f}%", ha="center", fontsize=8.6, fontweight="bold", color=NAVY)
    axes[1].set_xticks(xg)
    axes[1].set_xticklabels(groups, fontsize=8.8)
    axes[1].set_ylim(0, 105)
    axes[1].set_ylabel("비율 (%)", fontsize=9.5)
    axes[1].set_title(f"(b) 실제 피해 기준 백테스트 (침수 {lb['meta']['flood_years']}, 온열 {lb['meta']['heat_years'][:9]})", fontsize=11, fontweight="bold", color=NAVY)
    axes[1].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[1].spines[["top", "right"]].set_visible(False)

    dmg = lb["gap_2022_damage_krw_thousand"] / 1e5  # 천원 -> 억원
    clm = lb["gap_2022_claim_krw_thousand"] / 1e5
    bg = axes[2].bar(["자연재해 피해액", "풍수해보험 지급액"], [dmg, clm], color=[CORAL, "#64748B"], width=0.55)
    for b, v in zip(bg, [dmg, clm]):
        axes[2].text(b.get_x() + b.get_width() / 2, v + dmg * 0.02, f"{v:,.1f}억", ha="center", fontsize=10, fontweight="bold", color=NAVY)
    axes[2].set_ylim(0, dmg * 1.18)
    axes[2].set_ylabel("2022년 서울 (억 원)", fontsize=9.5)
    axes[2].set_title(f"(c) 보호격차: 피해의 {lb['gap_2022_claim_to_damage_ratio'] * 100:.1f}%만 보험 지급", fontsize=11, fontweight="bold", color=NAVY)
    axes[2].spines[["top", "right"]].set_visible(False)

    fig.suptitle("실제 피해로 검증한 초국지 트리거 — 구별 AWS가 침수 피해 구-연을 더 많이 포착하면서 정밀도는 유지", fontsize=13.2, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "서울시 침수흔적도(2010~2025) · 서울통계 자연재해 피해현황(구×연) · 질병관리청 온열질환 감시 · 행안부 풍수해보험 지급 현황 · 기상청 ASOS/AWS")
    plt.tight_layout(rect=[0, 0.03, 1, 0.92])
    fig.savefig(FIG_DIR / "fig03_flood_validation_history.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 09 (Appendix): 동 단위 실측 레이어 — 위성 여름 열섬 & 침수흔적 기록 공백
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.8), dpi=300, gridspec_kw={"width_ratios": [1.2, 1.0]})
    dong_geo.plot(column="lst_anomaly_c", cmap="RdYlBu_r", linewidth=0.2, edgecolor="#E2E8F0", legend=True,
                  legend_kwds={"shrink": 0.72, "label": "서울 평균 대비 지표면온도 차이 (℃)"}, ax=axes[0])
    gu_geo.boundary.plot(ax=axes[0], color=NAVY, linewidth=0.8, alpha=0.7)
    hot = dong_master.sort_values("lst_anomaly_c", ascending=False).head(3)
    cold = dong_master.sort_values("lst_anomaly_c").head(1)
    axes[0].set_title("Landsat 8/9 여름 지표면온도 동별 열섬 강도 (2023~2025년 7~8월 맑은 장면 6개)\n"
                      + "고온: " + " · ".join(f"{short_gu(r.gu_name)} {r.name} +{r.lst_anomaly_c:.1f}℃" for r in hot.itertuples())
                      + f" | 저온: {cold.iloc[0]['name']} {cold.iloc[0]['lst_anomaly_c']:.1f}℃", fontsize=9.6, fontweight="bold", color=NAVY)
    axes[0].axis("off")

    dm = pd.read_csv(ROOT / "data" / "raw" / "disaster" / "seoul_natural_disaster_damage_gu_year.csv")
    hh = dm[dm["year"].between(2010, 2024) & (dm["gu_name"] != "서울시 합계")].groupby("gu_name")["flooded_households"].sum()
    gm = gu_master.set_index("gu_name")
    xs, ys = hh.reindex(gm.index), gm["flood_polygons_2010_2025"]
    axes[1].scatter(xs, ys, s=40, color=BLUE, alpha=0.8, zorder=3)
    lim = [10, max(xs.max(), ys.max()) * 1.5]
    axes[1].plot(lim, lim, color="#94A3B8", linestyle="--", linewidth=1, label="참고선: 흔적 수 = 세대 수")
    for g in gm.index:
        if g in ("중랑구", "금천구", "관악구", "영등포구", "중구"):
            axes[1].annotate(short_gu(g), (xs[g], ys[g]), textcoords="offset points", xytext=(6, -10 if g == "중랑구" else 4),
                             fontsize=9, fontweight="bold", color=CORAL if g == "중랑구" else NAVY)
    axes[1].set_xscale("log")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("공식 주택침수 세대 합계 (서울통계, 2010~2024)", fontsize=9.5)
    axes[1].set_ylabel("침수흔적도 폴리곤 수 (2010~2025)", fontsize=9.5)
    jr = gm.loc["중랑구", "flood_polygons_2010_2025"] / hh["중랑구"]
    axes[1].set_title(f"침수흔적도 기록 점검: 중랑구는 피해 1세대당 흔적 {jr:.2f}개로 다른 구보다 적음\n(세대·흔적은 단위가 달라 누락률이 아닌 현장 확인 우선순위로 해석)", fontsize=10, fontweight="bold", color=NAVY)
    axes[1].legend(frameon=False, fontsize=8.5, loc="upper left")
    axes[1].spines[["top", "right"]].set_visible(False)

    fig.suptitle("동 단위 실측 레이어: 위성 열섬(폭염)과 침수 기록 점검(침수)", fontsize=13.2, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "USGS Landsat Collection 2 L2(Microsoft Planetary Computer) · 행정동 경계 vuski/admdongkor(2026.10) · 서울통계 자연재해 피해현황 · 서울시 침수흔적도")
    plt.tight_layout(rect=[0, 0.03, 1, 0.92])
    fig.savefig(FIG_DIR / "fig09_dong_heat_island_and_record_gap.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 04: 서울 25개 자치구 복합 리스크 4분면 매트릭스
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10.5, 6.8), dpi=300)
    cluster_colors = {
        "복합 고위험": CORAL,
        "폭염 집중": AMBER,
        "침수 집중": BLUE,
        "상대적 저위험": "#94A3B8",
    }
    h_med = data_gu["headline_kpis"]["heat_median_score"]
    f_med = data_gu["headline_kpis"]["flood_median_score"]

    ax.axvline(h_med, color="#94A3B8", linestyle="--", linewidth=1.1)
    ax.axhline(f_med, color="#94A3B8", linestyle="--", linewidth=1.1)
    ax.axvspan(h_med, 102, ymin=(f_med / 100.0), ymax=1.0, color="#FEE2E2", alpha=0.35, zorder=0)

    for cl, col in cluster_colors.items():
        sub = gu_master[gu_master["risk_cluster"] == cl]
        ax.scatter(
            sub["heat_risk_score"],
            sub["flood_risk_score"],
            s=sub["tech_prem_pooled_eok"] * 12,
            color=col,
            alpha=0.85,
            edgecolors="white",
            linewidth=1.2,
            label=f"{cl} ({len(sub)}개 구)",
            zorder=3,
        )

    # 라벨 겹침 방지: 위→아래→오른쪽→왼쪽 순으로 이미 놓인 라벨과 안 겹치는 자리를 고른다
    ax.set_xlim(0, 102)
    ax.set_ylim(0, 100)
    pt = fig.dpi / 72.0
    placed: list[np.ndarray] = []
    for _, r in gu_master.sort_values("composite_risk_score", ascending=False).iterrows():
        base = ax.transData.transform((r["heat_risk_score"], r["flood_risk_score"]))
        off = (0, 8)
        for cand in [(0, 8), (0, -17), (24, -4), (-24, -4), (0, 20), (0, -29)]:
            pos = base + np.array(cand) * pt
            if all(abs(pos[0] - q[0]) > 30 * pt or abs(pos[1] - q[1]) > 11 * pt for q in placed):
                off = cand
                break
        placed.append(base + np.array(off) * pt)
        ax.annotate(
            short_gu(r["gu_name"]),
            (r["heat_risk_score"], r["flood_risk_score"]),
            textcoords="offset points",
            xytext=off,
            ha="center",
            fontsize=8.5,
            fontweight="bold" if r["risk_cluster"] == "복합 고위험" else "normal",
            color=NAVY,
        )

    ax.text(97, 94, f"복합 고위험군 ({int((gu_master['risk_cluster'] == '복합 고위험').sum())}개 구)\n최우선 도입 타겟", fontsize=10, fontweight="bold", color=CORAL, ha="right", va="top")
    ax.text(4, 94, "침수 집중군", fontsize=9.5, fontweight="bold", color=BLUE, ha="left", va="top")
    ax.text(97, 5, "폭염 집중군", fontsize=9.5, fontweight="bold", color=AMBER, ha="right", va="bottom")
    ax.text(4, 5, "상대적 저위험군", fontsize=9.5, fontweight="bold", color=SLATE, ha="left", va="bottom")

    ax.set_xlim(0, 102)
    ax.set_ylim(0, 100)
    ax.set_xlabel("폭염 복합 리스크 지수 (35℃ 일수 + 사각지대율 + 60세+ 고령인구, 0~100)", fontsize=10.5, fontweight="bold")
    ax.set_ylabel("침수 복합 리스크 지수 (80mm 일수 + 침수흔적 + 비아파트 + 1시간 강수, 0~100)", fontsize=10.5, fontweight="bold")
    ax.set_title("서울시 25개 자치구 폭염 × 침수 복합 기후리스크 4분면 매트릭스 (버블 크기 = 적정 연 보험료)", fontsize=13, fontweight="bold", color=NAVY, pad=12)
    ax.legend(frameon=True, facecolor="white", edgecolor="#E2E8F0", loc="lower center", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    add_source(fig, "기상청 AWS/ASOS(2016~2025) · 서울시 침수흔적도(2010~2025) · 서울시 상주인구(2026 Q2) 자체 분석")
    plt.tight_layout(rect=[0, 0.03, 1, 0.98])
    fig.savefig(FIG_DIR / "fig04_quadrant_matrix.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 05: 폭염 vs 침수 자연 헤지 (r = -0.488) & Multi-peril TVaR99 -34.77% 절감
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.6), dpi=300)
    hist = pd.DataFrame(data_gu["actuarial"]["annual_payout_history_eok"])
    x = np.arange(len(hist))
    w = 0.38
    axes[0].bar(x - w / 2, hist["heat_eok"], width=w, color=AMBER, label="폭염 특약 지급액 (억 원)")
    axes[0].bar(x + w / 2, hist["rain_eok"], width=w, color=BLUE, label="호우·침수 특약 지급액 (억 원)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(hist["year"].astype(str), fontsize=9)
    axes[0].set_ylabel("연간 시뮬레이션 지급액 (억 원)", fontsize=10)
    axes[0].set_xlabel("연도 (2016~2025)", fontsize=10)
    axes[0].set_title(f"연도별 폭염 vs 침수 손실: 음의 상관 경향 (r = {data_gu['actuarial']['heat_vs_rain_annual_corr']}, p = {data_gu['actuarial']['heat_vs_rain_annual_corr_pvalue']})", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[0].legend(frameon=False, fontsize=9)
    axes[0].spines[["top", "right"]].set_visible(False)

    act = data_gu["actuarial"]
    unbundled_tvar = act["seoul_risk_pool_heat_only"]["tvar99"] + act["seoul_risk_pool_rain_only"]["tvar99"]
    pooled_tvar = act["seoul_risk_pool_combined"]["tvar99"]
    labels = ["폭염·침수\n개별 가입 합산\n(Unbundled)", "25개 구 개별\n복합 가입 합산\n(Standalone)", "서울시 통합\nMulti-Peril Pool\n(제안 모델)"]
    tvar_vals = [unbundled_tvar, act["standalone_25gu_sum"]["tvar99_eok"], pooled_tvar]
    bars = axes[1].bar(labels, tvar_vals, color=["#94A3B8", "#64748B", TEAL], width=0.52)
    for b, v in zip(bars, tvar_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 35, f"{v:,.1f}억", ha="center", va="bottom", fontsize=10, fontweight="bold", color=NAVY)
    axes[1].annotate(
        f"Multi-peril 분산효과\nTVaR 99% -{act['diversification_benefits']['multi_peril_tvar_reduction_pct']}%\n보험료는 연 {act['diversification_benefits']['multi_peril_prem_saving_eok']}억 감소",
        xy=(2, pooled_tvar + 130),
        xytext=(1.15, unbundled_tvar * 0.94),
        arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.8),
        fontsize=9.5,
        fontweight="bold",
        color=CORAL,
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#FEF2F2", edgecolor=CORAL),
    )
    axes[1].set_ylabel("극단위험자본 TVaR 99% (억 원)", fontsize=10)
    axes[1].set_title("복합(Multi-peril) + 통합 Risk Pool 위험자본 감소 효과", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[1].set_ylim(0, unbundled_tvar * 1.18)
    axes[1].spines[["top", "right"]].set_visible(False)

    fig.suptitle(f"금융공학 핵심 성과: 폭염·침수 번들로 위험자본 {act['diversification_benefits']['multi_peril_tvar_reduction_pct']:.1f}% 감소 (연간 지급 상관 r={act['heat_vs_rain_annual_corr']}, {act['heat_vs_rain_annual_corr_n_years']}년)", fontsize=13.5, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "기상청 AWS 27개(2016~2025) · KOFR(3.111%) · 10,000회 몬테카를로 시뮬레이션 자체 산출")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig05_natural_hedge_diversification.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 06: 25개 구 적정 보험료 지도 & 서울시 도입 시나리오 3종 비교
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.8), dpi=300)
    gu_geo.plot(
        column="tech_prem_pooled_eok",
        cmap="Blues",
        linewidth=0.9,
        edgecolor="white",
        legend=True,
        legend_kwds={"shrink": 0.72, "label": "자치구별 연간 적정 보험료 (억 원)"},
        ax=axes[0],
    )
    for _, row in gu_geo.iterrows():
        x, y = row["centroid"].x, row["centroid"].y
        val = row["tech_prem_pooled_eok"]
        txt_color = "white" if val >= gu_geo["tech_prem_pooled_eok"].quantile(0.70) else NAVY
        axes[0].text(x, y, f"{short_gu(row['name'])}\n{val:.1f}억", fontsize=7.0, ha="center", va="center", color=txt_color, fontweight="bold")
    axes[0].set_title("자치구별 위험 차등 연 보험료 (서울 통합 Pool 기준)", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[0].axis("off")

    scs = pd.DataFrame(data_gu["scenarios"])
    sc_names = ["시나리오 1\n25개 구 전면\n(Risk Pool)", f"시나리오 2\n상위 {scs.loc[1, 'target_gu_count']}개 구\n우선 도입", f"시나리오 3\n복합고위험 {scs.loc[2, 'target_gu_count']}개 구\n시범 도입"]
    x_sc = np.arange(len(scs))
    b1 = axes[1].bar(x_sc - 0.18, scs["annual_premium_eok"], width=0.35, color=NAVY, label="연간 영업보험료 (억 원)")
    b2 = axes[1].bar(x_sc + 0.18, scs["expected_payout_eok"], width=0.35, color=TEAL, label="연간 기대지급액 EAL (억 원)")
    for b in b1:
        axes[1].text(b.get_x() + b.get_width() / 2, b.get_height() + 10, f"{b.get_height():.1f}억", ha="center", va="bottom", fontsize=9, fontweight="bold", color=NAVY)
    for b in b2:
        axes[1].text(b.get_x() + b.get_width() / 2, b.get_height() + 10, f"{b.get_height():.1f}억", ha="center", va="bottom", fontsize=9, fontweight="bold", color=TEAL)

    ax2 = axes[1].twinx()
    ax2.plot(x_sc, scs["basis_risk_resolved_pct"], color=CORAL, marker="o", linewidth=2.2, markersize=8, label="단일관측소 미지급 커버율 (%)")
    for xi, yi in zip(x_sc, scs["basis_risk_resolved_pct"]):
        ax2.text(xi, yi + 4, f"{yi:.1f}%", ha="center", fontsize=9, fontweight="bold", color=CORAL)
    ax2.set_ylim(0, 120)
    ax2.set_ylabel("종로 기준 미지급 구-일 중 커버 비율 (%)", fontsize=10, color=CORAL)
    ax2.spines["top"].set_visible(False)

    axes[1].set_xticks(x_sc)
    axes[1].set_xticklabels(sc_names, fontsize=9.5)
    axes[1].set_ylabel("연간 금액 (억 원)", fontsize=10)
    axes[1].set_ylim(0, scs["annual_premium_eok"].max() * 1.25)
    axes[1].set_title("서울시 B2G 단계별 도입 시나리오 예산·효율 비교", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[1].legend(frameon=False, loc="upper right", fontsize=8.5)
    axes[1].spines["top"].set_visible(False)

    fig.suptitle("서울시 B2G 지수형 기후보험 적정 보험료 지도 및 재정 도입 시나리오 (KOFR 3.111% 적용)", fontsize=13.5, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "기상청 AWS · 서울시 2026 Q2 인구/점포/시설 전수 · KOFR(한국예탁결제원) 자체 산출")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig06_premium_map_and_scenarios.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 07: 행정동 취약성 지도 & AI 침수예측 변수 중요도
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.8), dpi=300, gridspec_kw={"width_ratios": [1.25, 1.0]})
    dong_geo.plot(
        column="dong_vuln_score",
        cmap="YlOrRd",
        linewidth=0.25,
        edgecolor="#E2E8F0",
        legend=True,
        legend_kwds={"shrink": 0.72, "label": "행정동 종합 기후취약성 점수 (0~100)"},
        ax=axes[0],
    )
    gu_geo.boundary.plot(ax=axes[0], color=NAVY, linewidth=0.9, alpha=0.75)
    top3 = dong_master.sort_values("dong_vuln_score", ascending=False).head(3)
    t3 = " · ".join(f"{i + 1}위 {short_gu(r.gu_name)} {r.name}" + (f" {r.dong_vuln_score:.1f}점" if i == 0 else "") for i, r in enumerate(top3.itertuples()))
    axes[0].set_title(f"서울 {len(dong_master)}개 행정동(2026 경계) 기후취약성 지도\n({t3})", fontsize=11, fontweight="bold", color=NAVY)
    axes[0].axis("off")

    fi = pd.DataFrame(data_dong["feature_importance"]).head(8).iloc[::-1]
    axes[1].barh(fi["feature"], fi["importance_pct"], color=[BLUE if i >= 6 else "#64748B" for i in range(len(fi))])
    for i, (_, r) in enumerate(fi.iterrows()):
        axes[1].text(r["importance_pct"] + 0.4, i, f"{r['importance_pct']:.1f}%", va="center", fontsize=9, fontweight="bold", color=NAVY)
    axes[1].set_xlabel("변수 중요도 (%)", fontsize=10)
    axes[1].set_xlim(0, fi["importance_pct"].max() * 1.25)
    axes[1].set_title(f"AI 침수고위험동 예측 모델 변수 중요도\n(ROC-AUC: 구 단위 GroupKFold {data_dong['model_metrics']['cv_roc_auc_ensemble_group_by_gu']} / 무작위 5-Fold {data_dong['model_metrics']['cv_roc_auc_ensemble']})", fontsize=11, fontweight="bold", color=NAVY)
    axes[1].spines[["top", "right"]].set_visible(False)

    fig.suptitle(f"From Smart City to AI City: {len(dong_master)}개 행정동 AI 침수예측 & 현장 확인 후보 {data_dong['model_metrics']['latent_blindspot_count']}개 동", fontsize=13.2, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "서울시 행정동 상주인구(2026 Q2) · 아파트 단지정보 · 침수흔적도(43,112폴리곤) · 기상청 AWS · RF+GB 앙상블")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig07_dong_ai_map_and_importance.png", dpi=300)
    plt.close(fig)

    # ------------------------------------------------------------------
    # FIG 08 (Appendix): 기후악화 스트레스 테스트 & KOFR 금리 민감도
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=300)
    st_labels = ["현재 기준\n(2016~2025)", "기후악화 시나리오\n(기온 +1.0℃ · 강수 +15%)"]
    eal_v = [act["seoul_risk_pool_combined"]["eal"], act["stress_test_climate_plus1c_rain15pct"]["eal_eok"]]
    prem_v = [act["seoul_risk_pool_combined"]["tech_prem"], act["stress_test_climate_plus1c_rain15pct"]["tech_prem_eok"]]
    x_st = np.arange(2)
    axes[0].bar(x_st - 0.17, eal_v, width=0.32, color=TEAL, label="기대지급액 EAL (억 원)")
    axes[0].bar(x_st + 0.17, prem_v, width=0.32, color=CORAL, label="영업보험료 (억 원)")
    for xi, (e, p) in enumerate(zip(eal_v, prem_v)):
        axes[0].text(xi - 0.17, e + 18, f"{e:.1f}억", ha="center", fontsize=9.5, fontweight="bold", color=TEAL)
        axes[0].text(xi + 0.17, p + 18, f"{p:.1f}억", ha="center", fontsize=9.5, fontweight="bold", color=CORAL)
    axes[0].set_xticks(x_st)
    axes[0].set_xticklabels(st_labels, fontsize=9.5)
    axes[0].set_ylabel("연간 금액 (억 원)", fontsize=10)
    axes[0].set_ylim(0, max(prem_v) * 1.2)
    axes[0].set_title(f"기후악화 스트레스 테스트 (보험료 +{act['stress_test_climate_plus1c_rain15pct']['prem_increase_pct']}% 상승)", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[0].legend(frameon=False, fontsize=9)
    axes[0].spines[["top", "right"]].set_visible(False)

    ks = act["kofr_sensitivity_tech_prem_eok"]
    k_labels = [f"KOFR -100bp\n({act['finance_params']['kofr_latest_pct']-1:.2f}%)", f"현재 KOFR\n({act['finance_params']['kofr_latest_pct']:.3f}%)", f"KOFR +100bp\n({act['finance_params']['kofr_latest_pct']+1:.2f}%)"]
    k_vals = [ks["kofr_minus_100bp"], ks["kofr_base"], ks["kofr_plus_100bp"]]
    bars_k = axes[1].bar(k_labels, k_vals, color=["#64748B", BLUE, "#1E40AF"], width=0.48)
    for b, v in zip(bars_k, k_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.2f}억", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=NAVY)
    axes[1].set_ylim(0, max(k_vals) * 1.15)  # 0부터: ±100bp 차이(약 0.4%)를 과장하지 않음
    axes[1].set_ylabel("서울시 통합 Pool 연 영업보험료 (억 원)", fontsize=10)
    axes[1].set_title("무위험할인율(KOFR) ±100bp 변동 민감도 분석", fontsize=11.5, fontweight="bold", color=NAVY)
    axes[1].spines[["top", "right"]].set_visible(False)

    fig.suptitle("Appendix A3: 기후변화 악화 및 한국무위험지표금리(KOFR) 변동 스트레스 테스트", fontsize=13.2, fontweight="bold", color=NAVY, y=0.98)
    add_source(fig, "한국예탁결제원 KOFR(2021~2026) · 기상청 AWS 10년치 · 10,000회 몬테카를로 시뮬레이션")
    plt.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "fig08_stress_test_and_sdot.png", dpi=300)
    plt.close(fig)

    print("[완료] 발표용 300 DPI 차트·지도 8종 생성 완료 -> outputs/figures/")
    for p in sorted(FIG_DIR.glob("*.png")):
        print(f"  - {p.name} ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
