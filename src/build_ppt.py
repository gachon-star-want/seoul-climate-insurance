"""2026 스마트시티 데이터분석 경진대회 PPT 20장 자동 생성 스크립트.

디자인 스타일: 레퍼런스(POSTECH EffL 학회 발표 자료) 기반 초깔끔 화이트 캔버스,
명확한 타이포 위계, 시맨틱 컬러 강조(Blue=해법/강점, Red=문제/핵심), 300 DPI 고해상도 그래프 + QR코드.

구성: 본문 15장(9분) + Appendix 4장(16~19장, Q&A 방어용) + References(20장) = 총 20장.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import qrcode
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt
from pptx.oxml.ns import qn
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "outputs" / "figures"
WEB_DATA = ROOT / "outputs" / "web_data"
PROC_DIR = ROOT / "data" / "processed"
SLIDES_DIR = ROOT / "slides"
SLIDES_DIR.mkdir(parents=True, exist_ok=True)

LIVE_URL = "https://seoul-climate-insurance.wylee0806-repo.workers.dev"

# 컬러 팔레트 (초깔끔 화이트 연구/컨설팅 스타일)
C_BG = RGBColor(255, 255, 255)
C_INK = RGBColor(15, 23, 42)        # 딥 슬레이트 (본문/제목)
C_SUB = RGBColor(71, 85, 105)       # 보조 텍스트
C_MUTED = RGBColor(148, 163, 184)   # 각주/출처
C_BLUE = RGBColor(37, 99, 235)      # 강점 / 해법
C_RED = RGBColor(220, 38, 38)       # 문제 / 핵심 강조
C_TEAL = RGBColor(13, 148, 136)     # 금융 절감 / 긍정
C_AMBER = RGBColor(217, 119, 6)     # 폭염 / 주의
C_LIGHT = RGBColor(248, 250, 252)   # 연한 카드 배경
C_BORDER = RGBColor(226, 232, 240)  # 연한 테두리
C_RED_BG = RGBColor(254, 242, 242)
C_BLUE_BG = RGBColor(239, 246, 255)
C_TEAL_BG = RGBColor(240, 253, 250)

FONT = "Malgun Gothic"  # Win·Mac Office 공통 탑재 폰트 (심사 PC 폰트 대체 방지)


def make_qr_image(url: str, out_path: Path) -> Path:
    qr = qrcode.QRCode(version=2, box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="white")
    img.save(out_path)
    return out_path


def new_slide(prs: Presentation) -> object:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = C_BG
    return slide


def add_header(slide, title: str, subtitle: str = "", page_num: int | None = None, is_appendix: bool = False) -> None:
    # 상단 제목 (레퍼런스 스타일: 좌측 정렬, 굵은 검정)
    tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.38), Inches(11.3), Inches(0.62))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.name = FONT
    r.font.size = Pt(26)
    r.font.bold = True
    r.font.color.rgb = C_INK

    if subtitle:
        sb = slide.shapes.add_textbox(Inches(0.65), Inches(0.98), Inches(11.8), Inches(0.45))
        stf = sb.text_frame
        stf.word_wrap = True
        stf.margin_left = stf.margin_right = stf.margin_top = stf.margin_bottom = 0
        sp = stf.paragraphs[0]
        sr = sp.add_run()
        sr.text = subtitle
        sr.font.name = FONT
        sr.font.size = Pt(14.5 if len(subtitle) <= 62 else 12.5)  # 긴 부제는 한 줄 유지(맑은 고딕 기준)
        sr.font.color.rgb = C_SUB

    # 얇은 구분선
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.46 if subtitle else 1.06), Inches(12.03), Inches(0.015))
    line.fill.solid()
    line.fill.fore_color.rgb = C_BORDER
    line.line.fill.background()

    # 우상단 페이지 번호 / Appendix 배지
    if page_num is not None:
        pb = slide.shapes.add_textbox(Inches(11.9), Inches(0.42), Inches(0.85), Inches(0.35))
        ptf = pb.text_frame
        pp = ptf.paragraphs[0]
        pp.alignment = PP_ALIGN.RIGHT
        pr = pp.add_run()
        pr.text = f"A{page_num - 15}" if is_appendix else f"{page_num:02d} / 15"
        pr.font.name = FONT
        pr.font.size = Pt(11)
        pr.font.bold = True
        pr.font.color.rgb = C_BLUE if is_appendix else C_MUTED


def add_footer(slide, text: str) -> None:
    fb = slide.shapes.add_textbox(Inches(0.65), Inches(7.12), Inches(12.03), Inches(0.28))
    tf = fb.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    r = p.add_run()
    r.text = text
    r.font.name = FONT
    r.font.size = Pt(8.5)
    r.font.color.rgb = C_MUTED


def add_card(slide, left: float, top: float, width: float, height: float, bg=C_LIGHT, border=C_BORDER):
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    sh.adjustments[0] = 0.06
    sh.fill.solid()
    sh.fill.fore_color.rgb = bg
    sh.line.color.rgb = border
    sh.line.width = Pt(1.0)
    return sh


def add_bullets(slide, left: float, top: float, width: float, height: float, items: list[tuple[str, str, RGBColor | None]], font_size: float = 13.5) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for idx, (lead, body, color) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        r0 = p.add_run()
        r0.text = "•  "
        r0.font.name = FONT
        r0.font.size = Pt(font_size)
        r0.font.bold = True
        r0.font.color.rgb = color or C_INK

        if lead:
            r1 = p.add_run()
            r1.text = lead + " "
            r1.font.name = FONT
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = color or C_INK

        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT
        r2.font.size = Pt(font_size)
        r2.font.color.rgb = C_INK


def add_table(slide, left: float, top: float, width: float, height: float, headers: list[str], rows: list[list[str]], font_size: float = 10.5, highlight_row: int | None = None) -> None:
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table
    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_INK
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h
        r.font.name = FONT
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = C_BG

    for r_idx, row in enumerate(rows):
        is_hl = highlight_row is not None and r_idx == highlight_row
        bg = C_BLUE_BG if is_hl else (C_LIGHT if r_idx % 2 == 1 else C_BG)
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT
            r.font.size = Pt(font_size)
            r.font.bold = is_hl or (c_idx == 0)
            r.font.color.rgb = C_BLUE if is_hl else C_INK


def main() -> None:
    data_gu = json.loads((WEB_DATA / "seoul_climate_insurance.json").read_text(encoding="utf-8"))
    data_dong = json.loads((WEB_DATA / "seoul_dong_ai.json").read_text(encoding="utf-8"))
    gu_master = pd.read_csv(PROC_DIR / "seoul_25gu_master.csv")

    # ---- 슬라이드 수치는 전부 분석 산출물(JSON/CSV)에서 읽는다 (손으로 쓴 숫자 불일치 방지) ----
    K = data_gu["headline_kpis"]
    A = data_gu["actuarial"]
    SC = data_gu["scenarios"]
    FV = data_gu["flood_validation"]
    MM = data_dong["model_metrics"]
    CB = A["calibration_basis"]
    DB = A["diversification_benefits"]
    heat_pct, rain_pct = K["heat35_basis_risk_pct"], K["rain80_basis_risk_pct"]
    top_heat = gu_master.sort_values("heat35_basis_risk_pct", ascending=False).iloc[0]
    top_rain = gu_master.sort_values("rain80_basis_risk_pct", ascending=False).iloc[0]
    top_rain_days = gu_master.sort_values("rain80_missed", ascending=False).iloc[0]
    short = lambda g: g[:-1] if len(g) > 2 else g  # '서초구' -> '서초'
    corr_r, corr_p, corr_n = A["heat_vs_rain_annual_corr"], A["heat_vs_rain_annual_corr_pvalue"], A["heat_vs_rain_annual_corr_n_years"]
    mp_red, mp_save = DB["multi_peril_tvar_reduction_pct"], DB["multi_peril_prem_saving_eok"]
    prem_all, prem_pilot = SC[0]["annual_premium_eok"], SC[2]["annual_premium_eok"]
    tvar_all, pilot_cover, n_pilot = SC[0]["tvar99_eok"], SC[2]["basis_risk_resolved_pct"], SC[2]["target_gu_count"]
    budget_pct = prem_all / 450000 * 100  # 서울시 예산 약 45조 원
    stress_pct = A["stress_test_climate_plus1c_rain15pct"]["prem_increase_pct"]
    auc_rand, auc_grp = MM["cv_roc_auc_ensemble"], MM["cv_roc_auc_ensemble_group_by_gu"]
    n_dong, n_blind = MM["n_dongs"], MM["latent_blindspot_count"]
    blind_names = "·".join(d["name"] for d in data_dong["latent_flood_blindspots"][:4]) + (f" 외 {n_blind - 4}개" if n_blind > 4 else "")
    non_apt_man = data_gu["meta"]["total_non_apt_households"] / 1e4
    clusters = {c: [short(g) for g in grp.sort_values("composite_risk_score", ascending=False)["gu_name"]] for c, grp in gu_master.groupby("risk_cluster")}
    hi = gu_master[gu_master["risk_cluster"] == "복합 고위험"].sort_values("composite_risk_score", ascending=False)
    hi_txt = "·".join(f"{short(r.gu_name)}({r.composite_risk_score:.1f})" for r in hi.itertuples())
    max_heat_gu = gu_master.sort_values("heat_limit_eok", ascending=False).iloc[0]
    max_rain_gu = gu_master.sort_values("rain_tier2_limit_eok", ascending=False).iloc[0]
    dist = pd.DataFrame(data_gu["districts"])
    LB = json.loads((WEB_DATA / "loss_backtest.json").read_text(encoding="utf-8"))
    lfc, lhc = LB["flood_confusion"], LB["heat_consec2"]
    gap_dmg, gap_clm = LB["gap_2022_damage_krw_thousand"] / 1e5, LB["gap_2022_claim_krw_thousand"] / 1e5
    gap_pct = LB["gap_2022_claim_to_damage_ratio"] * 100
    dong_m = pd.DataFrame(data_dong["dongs"])
    blind_gu = pd.Series([d["gu_name"] for d in data_dong["latent_flood_blindspots"]]).value_counts()
    aws_only = FV["xval_saved_by_aws_gu_days"]
    asos_only = FV["xval_asos_hit_gu_days"] - (FV["xval_aws_hit_gu_days"] - aws_only)

    qr_path = make_qr_image(LIVE_URL, SLIDES_DIR / "qr_simulator.png")

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # =========================================================================
    # SLIDE 1: 표지 (레퍼런스 스타일: 초깔끔 화이트 + 중앙 대형 타이틀 + 우상단 대회 배지)
    # =========================================================================
    s1 = new_slide(prs)
    badge = s1.shapes.add_textbox(Inches(8.5), Inches(0.45), Inches(4.2), Inches(0.4))
    bp = badge.text_frame.paragraphs[0]
    bp.alignment = PP_ALIGN.RIGHT
    br = bp.add_run()
    br.text = "2026 스마트시티 데이터분석 경진대회"
    br.font.name = FONT
    br.font.size = Pt(14)
    br.font.bold = True
    br.font.color.rgb = C_INK

    tb = s1.shapes.add_textbox(Inches(0.9), Inches(1.85), Inches(11.5), Inches(1.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p1 = tf.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    r1 = p1.add_run()
    r1.text = "서울시 폭염·침수 복합 기후리스크 기반\n하이퍼로컬 지수형(Parametric) 기후보험 설계"
    r1.font.name = FONT
    r1.font.size = Pt(34)
    r1.font.bold = True
    r1.font.color.rgb = C_INK

    sub = s1.shapes.add_textbox(Inches(1.2), Inches(3.75), Inches(10.9), Inches(0.75))
    sp = sub.text_frame.paragraphs[0]
    sp.alignment = PP_ALIGN.CENTER
    sr = sp.add_run()
    sr.text = "스마트시티 초국지 센서(AWS·S-DoT)와 금융공학(KOFR·Risk Pooling)을 결합한 서울시 B2G 재난금융 제안"
    sr.font.name = FONT
    sr.font.size = Pt(16.5)
    sr.font.color.rgb = C_BLUE

    meta = s1.shapes.add_textbox(Inches(1.5), Inches(5.05), Inches(10.3), Inches(1.4))
    mtf = meta.text_frame
    for idx, (txt, col, sz) in enumerate([
        ("가천대학교 스마트시티학과  |  2026. 12.", C_SUB, 14),
        ("참가자: 이원영 · 이재서 (22학번)", C_INK, 14),
        (f"Interactive Web Simulator: {LIVE_URL}", C_TEAL, 12),
    ]):
        mp = mtf.paragraphs[0] if idx == 0 else mtf.add_paragraph()
        mp.alignment = PP_ALIGN.CENTER
        mp.space_after = Pt(5)
        mr = mp.add_run()
        mr.text = txt
        mr.font.name = FONT
        mr.font.size = Pt(sz)
        mr.font.color.rgb = col

    # =========================================================================
    # SLIDE 2: Executive Summary (전체 결론 1장 압축)
    # =========================================================================
    s2 = new_slide(prs)
    add_header(s2, "Executive Summary", f"종로 단일 관측소는 구별 폭염일(구-일)의 {heat_pct}%를 놓침 → 구별 AWS 트리거로 축소, 폭염·침수 번들로 위험자본 {mp_red:.1f}% 감소(10년 자료)", 2)

    kpis = [
        (f"{heat_pct}% / {rain_pct}%", "단일 관측소 사각지대", f"종로 ASOS(108) 기준 운영 시\n폭염 {heat_pct}%·호우 {rain_pct}% 미지급", C_RED, C_RED_BG),
        (f"-{mp_red}%", "번들 TVaR99 감소", f"음의 상관 경향(r={corr_r}, {corr_n}년)\n번들 시 연 {mp_save:.1f}억 감소", C_TEAL, C_TEAL_BG),
        (f"{prem_all:.0f}억 / {prem_pilot:.0f}억", "서울시 B2G 예산안", f"25개 구 전면 {prem_all:.0f}억(예산 {budget_pct:.2f}%)\n복합고위험 {n_pilot}구 시범 {prem_pilot:.0f}억", C_BLUE, C_BLUE_BG),
        (f"AUC {auc_grp}", f"{n_dong}개 행정동 AI 예측", f"구 단위 공간 교차검증 기준\n현장 확인 후보 {n_blind}개 동 선별", C_AMBER, C_LIGHT),
    ]
    for i, (big, label, desc, col, bg) in enumerate(kpis):
        x = 0.65 + i * 3.06
        add_card(s2, x, 1.75, 2.86, 2.15, bg=bg, border=C_BORDER)
        tb = s2.shapes.add_textbox(Inches(x + 0.18), Inches(1.9), Inches(2.5), Inches(1.85))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = big
        r0.font.name = FONT
        r0.font.size = Pt(24)
        r0.font.bold = True
        r0.font.color.rgb = col

        p1 = tf.add_paragraph()
        p1.space_before = Pt(6)
        r1 = p1.add_run()
        r1.text = label
        r1.font.name = FONT
        r1.font.size = Pt(13)
        r1.font.bold = True
        r1.font.color.rgb = C_INK

        p2 = tf.add_paragraph()
        p2.space_before = Pt(6)
        r2 = p2.add_run()
        r2.text = desc
        r2.font.name = FONT
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = C_SUB

    add_bullets(
        s2, 0.7, 4.25, 11.9, 2.6,
        [
            ("문제.", f"경기·제주는 기후보험을 도입했으나 서울은 사후 보상(시민안전보험) 중심. 기존 단일 관측소(종로) 기준을 그대로 쓰면 {top_heat.gu_name} 폭염일의 {top_heat.heat35_basis_risk_pct:.0f}%, {top_rain.gu_name} 극한호우일의 {top_rain.rain80_basis_risk_pct:.0f}%가 누락됨.", C_RED),
            ("해법.", f"서울 27개 AWS + 2026 Q2 전수(936만 인구·{non_apt_man:.0f}만 비아파트 가구·57.3만 점포) + 아파트 단지 2,900곳 + 침수흔적 43,112폴리곤을 결합한 'B2G 지자체형 초국지 복합 기후보험' 설계.", C_BLUE),
            ("금융 성과.", f"KOFR(3.111%) 할인율과 10,000회 몬테카를로 시뮬레이션으로 구별 맞춤형 지급한도·보험료를 산출하고, {n_dong}개 행정동 AI 모델·라이브 웹 시뮬레이터까지 구현.", C_TEAL),
        ],
        font_size=13.5,
    )
    add_footer(s2, "서울시 하이퍼로컬 복합 지수형 기후보험 설계 | 2026 가천대 스마트시티 데이터분석 경진대회")


    # =========================================================================
    # SLIDE 3: Introduction — 정책 공백: 왜 지금 서울시 기후보험인가
    # =========================================================================
    s3 = new_slide(prs)
    add_header(s3, "Introduction: 왜 지금 '서울시 기후보험'인가?", "타 지자체와 민간은 지수형 기후보험으로 전환 중이나, 국내 최대 도시 서울은 사후 보상 중심의 정책 공백 상태", 3)

    add_table(
        s3, 0.65, 1.75, 12.03, 3.05,
        ["구분", "운영 제도 / 상품", "보장 방식", "핵심 특징 및 한계"],
        [
            ["서울시 (현재)", "시민안전보험 + 풍수해보험", "사후·실손 보상", "사망·후유장해 중심 / 풍수해보험은 현장 손해사정·저가입률로 지연"],
            ["경기도 (2025~)", "경기 기후보험 (전국 최초)", "공공 정액 진단형", "전 도민 온열·한랭질환 진단비·응급실 보장 (기상지수 자동지급 아님)"],
            ["제주도 (2025~)", "건설 일용직 지수형 폭염보험", "지수형 (Parametric)", "폭염경보+작업중지 시 일당 보전 / 엄격한 단일 특보 조건으로 실효성 논란"],
            ["민간 (KB손보)", "전통시장 날씨피해 보상보험", "지수형 (배타적사용권)", "80mm 5만 원 · 33℃ 1.5만 원 자동 지급 / 단일 기상청 수치 의존"],
            ["우리 제안 (서울)", "B2G 초국지 복합 지수형 기후보험", "하이퍼로컬 B2G", "서울 27개 AWS·S-DoT 기반 48시간 내 자치구 긴급유동성 자동 지급"],
        ],
        font_size=11.5,
        highlight_row=4,
    )

    add_bullets(
        s3, 0.7, 5.15, 11.9, 1.8,
        [
            ("서울시 현행 한계.", f"2026년 취약계층 냉방비 205억(41만 가구)은 고정 복지예산이며, 2022년 8월 대침수 때 서울 자연재해 피해 {gap_dmg:,.0f}억 원 중 풍수해보험 지급은 {gap_clm:,.1f}억 원({gap_pct:.1f}%)에 그침 — 극단 재난(Tail Risk)은 추경·손해사정에 수개월 소요.", C_RED),
            ("B2G 지수형 전환 가치.", "평시 일정 보험료로 극단 재난 리스크를 민간·글로벌 재보험 시장에 전가하고, 기상 트리거 발동 48시간 내 자치구 재난계좌로 긴급 유동성 확보.", C_BLUE),
        ],
        font_size=13,
    )
    add_footer(s3, "출처: 서울시 시민안전보험(2026), 경기도·제주도 보도자료(2025~2026), KB손보 배타적사용권 공시, 서울통계 자연재해 피해현황, 행안부 풍수해보험 지급현황 [7][8][12][13]")

    # =========================================================================
    # SLIDE 4: Introduction — 지수형 보험의 함정: 베이시스 리스크
    # =========================================================================
    s4 = new_slide(prs)
    add_header(s4, "Introduction: 지수형 보험의 함정 — 베이시스 리스크", "기존 표준(서울 대표 관측소 종로 1곳)을 그대로 도입하면 도시 열섬·국지성 호우로 인해 미지급 사각지대 발생", 4)

    # 좌측: Before (종로 단일 기준)
    add_card(s4, 0.65, 1.85, 5.65, 4.75, bg=C_RED_BG, border=C_RED)
    tb_l = s4.shapes.add_textbox(Inches(0.95), Inches(2.05), Inches(5.05), Inches(4.3))
    tf_l = tb_l.text_frame
    tf_l.word_wrap = True
    p = tf_l.paragraphs[0]
    r = p.add_run()
    r.text = "Before (Baseline): 단일 관측소 기준"
    r.font.name = FONT
    r.font.size = Pt(18)
    r.font.bold = True
    r.font.color.rgb = C_RED
    for txt in [
        "• 서울 대표 관측소 종로(ASOS 108) 1곳 수치로 전역 판정",
        "• (예시) 열섬권(서초·강남·송파) 36℃, 종로 34℃ → 미지급",
        "• (예시) 국지성 호우(서초·도봉·관악) 90mm, 종로 65mm → 미지급",
        f"• 실측 결과: 구별 폭염일 {heat_pct}%, 극한호우일 {rain_pct}% 미지급(구-일 기준)",
        "• 제주 지수형 폭염보험 초기 실효성 논란과 같은 유형의 위험",
    ]:
        pp = tf_l.add_paragraph()
        pp.space_before = Pt(12)
        rr = pp.add_run()
        rr.text = txt
        rr.font.name = FONT
        rr.font.size = Pt(13)
        rr.font.color.rgb = C_INK

    # 중앙 화살표
    arr = s4.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(6.45), Inches(3.9), Inches(0.45), Inches(0.5))
    arr.fill.solid()
    arr.fill.fore_color.rgb = C_BLUE
    arr.line.fill.background()

    # 우측: After (스마트시티 초국지)
    add_card(s4, 7.05, 1.85, 5.65, 4.75, bg=C_BLUE_BG, border=C_BLUE)
    tb_r = s4.shapes.add_textbox(Inches(7.35), Inches(2.05), Inches(5.05), Inches(4.3))
    tf_r = tb_r.text_frame
    tf_r.word_wrap = True
    p = tf_r.paragraphs[0]
    r = p.add_run()
    r.text = "After (Proposed): 스마트시티 초국지 기준"
    r.font.name = FONT
    r.font.size = Pt(18)
    r.font.bold = True
    r.font.color.rgb = C_BLUE
    for txt in [
        "• 서울 25개 자치구별 AWS(27개 지점) 트리거, S-DoT로 동 단위 확장",
        "• 서초·강남·도봉 등 각 구의 관측값으로 독립적으로 트리거 발동",
        "• 25개 구 인구·고령자·비아파트·점포 전수 기반 맞춤형 한도",
        "• 폭염+침수 복합(Multi-Peril) + 서울시 통합 Risk Pool 구성",
        f"• 결과: 단일 관측소 미지급 축소 + 위험자본(TVaR 99%) {mp_red:.1f}% 감소",
    ]:
        pp = tf_r.add_paragraph()
        pp.space_before = Pt(12)
        rr = pp.add_run()
        rr.text = txt
        rr.font.name = FONT
        rr.font.size = Pt(13)
        rr.font.color.rgb = C_INK

    add_footer(s4, "Baseline(종로 ASOS 108 단일 트리거) vs Proposed(서울 27개 AWS + S-DoT 초국지 트리거) 대조 설계 [1][2][5]")

    # =========================================================================
    # SLIDE 5: Data & Methods — 100% 공공·금융 전수 데이터 파이프라인
    # =========================================================================
    s5 = new_slide(prs)
    add_header(s5, "Data & Methods: 공공·금융 데이터 통합 파이프라인", f"원천은 공개 공공·금융 데이터(일부 단가·가중치는 정책 가정) — 기상·공간·인구전수·금융지표 6대 원천 데이터를 25개 구 및 {n_dong}개 행정동으로 결합", 5)

    add_table(
        s5, 0.65, 1.72, 12.03, 3.25,
        ["영역", "원천 데이터셋", "출처", "규모 / 기간", "모델 활용 목적"],
        [
            ["기준 기상", "종관기상관측(ASOS) 서울 108", "기상청 data.go.kr", "3,653일 (2016~2025)", "종로 단일 기준(Baseline) 발동 산출"],
            ["초국지 기상", "방재기상관측(AWS) 서울 27개 지점", "기상청 API 허브", "98,451행 + 1시간 강수", "25개 구 베이시스 리스크·보험료 산출"],
            ["동 실측 레이어", "Landsat 지표면온도·DEM·침수예상도·토지피복", "USGS·Copernicus·ESA·서울시", f"{n_dong}개 동 × 위성 6장면", "동별 열섬·저지대·침수예상 피처"],
            ["실제 피해", "침수흔적도 · 자연재해 피해 · 온열질환 · 풍수해보험", "공공데이터포털 · 서울통계 · 질병청 · 행안부", f"43,112폴리곤 · 구×연 · {LB['heat_total_patients']:,}명", "트리거 백테스트 · AI 침수모델 타겟"],
            ["도시 전수", "인구·점포·쉼터·아파트 단지·생활인구·독거노인", "서울 열린데이터광장·서울통계", f"936만명·{non_apt_man:.0f}만 비아파트·57만점포", f"구별 지급한도·{n_dong}개 동 AI 피처"],
            ["금융 벤치마크", "KOFR(무위험지표금리) · 국고채10Y · CPI", "한국예탁결제원 · FRED", "1,225영업일 (최신 3.111%)", "순보험료 현가할인·금리 민감도 분석"],
        ],
        font_size=10.2,
    )

    # 3단계 파이프라인 박스
    steps = [
        ("Step 1. 베이시스 리스크 실증", "종로 ASOS vs 25개 구 AWS 10년 대조\n침수흔적 43,112폴리곤 교차검증"),
        (f"Step 2. 25구·{n_dong}동 AI 리스크 매핑", f"복합 리스크 4분면 클러스터링\nRF+GB 침수예측 (구 단위 CV AUC {auc_grp})"),
        ("Step 3. B2G 보험수리 & 예산 시뮬레이션", "공식 단가 상향식 지급한도 산정\nKOFR 할인 + 10,000회 연도 리샘플링"),
    ]
    for i, (st_t, st_b) in enumerate(steps):
        x = 0.65 + i * 4.1
        add_card(s5, x, 5.25, 3.82, 1.65, bg=C_LIGHT, border=C_BLUE)
        tb = s5.shapes.add_textbox(Inches(x + 0.16), Inches(5.38), Inches(3.5), Inches(1.4))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = st_t
        r0.font.name = FONT
        r0.font.size = Pt(12.5)
        r0.font.bold = True
        r0.font.color.rgb = C_BLUE
        p1 = tf.add_paragraph()
        p1.space_before = Pt(6)
        r1 = p1.add_run()
        r1.text = st_b
        r1.font.name = FONT
        r1.font.size = Pt(11)
        r1.font.color.rgb = C_INK

    add_footer(s5, "데이터 출처 [1]–[11] | 수집·전처리·모델링 코드 공개(원본 데이터는 출처에서 재수집, GitHub data/README.md)")


    # =========================================================================
    # SLIDE 6: Results — 폭염 & 호우 베이시스 리스크 지도 (fig01)
    # =========================================================================
    s6 = new_slide(prs)
    add_header(s6, f"Results: 단일 관측소 기준 폭염 {heat_pct}% · 호우 {rain_pct}% 누락", "종로(ASOS 108) 기준만 쓰면 한강 이남 열섬권(폭염)과 외곽 산지·저지대(호우)에 보험 사각지대 발생", 6)
    s6.shapes.add_picture(str(FIG_DIR / "fig01_basis_risk_maps.png"), Inches(0.55), Inches(1.58), width=Inches(12.2))
    add_footer(s6, "2016~2025년 25개 자치구 일별 기상 패널(91,325 구-일) 기준 | 폭염 ≥35℃ · 호우 ≥80mm [1][2]")

    # =========================================================================
    # SLIDE 7: Results — 사각지대 TOP 10 자치구 (fig02)
    # =========================================================================
    s7 = new_slide(prs)
    add_header(
        s7,
        (f"Results: {short(top_heat.gu_name)}, 폭염 {top_heat.heat35_basis_risk_pct:.0f}% · 호우 {top_rain.rain80_basis_risk_pct:.0f}% 미지급 동시 1위"
         if top_heat.gu_name == top_rain.gu_name else
         f"Results: {short(top_heat.gu_name)} 폭염 {top_heat.heat35_basis_risk_pct:.0f}% · {short(top_rain.gu_name)} 호우 {top_rain.rain80_basis_risk_pct:.0f}% 미지급"),
        f"사각지대율 1위: 폭염 {top_heat.gu_name}({int(top_heat.heat35_missed)}일 누락) · 호우 {top_rain.gu_name}({int(top_rain.rain80_missed)}일 누락) | 호우 누락 일수 최다는 {top_rain_days.gu_name}({int(top_rain_days.rain80_missed)}일)",
        7,
    )
    s7.shapes.add_picture(str(FIG_DIR / "fig02_basis_risk_top10.png"), Inches(0.65), Inches(1.62), width=Inches(12.0))
    add_footer(s7, "기상청 ASOS 서울(108) vs 서울 27개 AWS 지점 일자료(2016~2025) 1:1 매칭 결과 [1][2]")

    # =========================================================================
    # SLIDE 8: Results — 실제 침수흔적 43,112건 교차 검증 (fig03)
    # =========================================================================
    s8 = new_slide(prs)
    add_header(
        s8,
        "Validation: 실제 피해로 백테스트한 초국지 트리거",
        f"구×연 실제 주택침수·피해액({LB['meta']['flood_years']})과 온열질환 신고({LB['meta']['heat_years'][:9]})로 종로 단일 vs 구별 AWS 트리거를 검증",
        8,
    )
    s8.shapes.add_picture(str(FIG_DIR / "fig03_flood_validation_history.png"), Inches(0.55), Inches(1.58), width=Inches(12.2))

    # 하단 핵심 실증 콜아웃 박스
    add_card(s8, 0.65, 6.28, 12.03, 0.72, bg=C_BLUE_BG, border=C_BLUE)
    tb = s8.shapes.add_textbox(Inches(0.85), Inches(6.33), Inches(11.6), Inches(0.62))
    tb.text_frame.word_wrap = True
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = (
        f"침수(≥100mm): 피해 구-연 {lfc['aws100']['tp'] + lfc['aws100']['fn']}건 중 포착 {lfc['asos100']['tp']}→{lfc['aws100']['tp']}건({lfc['asos100']['loss_coverage']*100:.1f}% → {lfc['aws100']['loss_coverage']*100:.1f}%) · 피해 없는 발동 {lfc['asos100']['fp']}→{lfc['aws100']['fp']}건 · 정밀도 {lfc['asos100']['precision']*100:.0f}% → {lfc['aws100']['precision']*100:.0f}%\n"
        f"폭염: 트리거 발동일 온열질환 약 {lhc['aws']['rate_ratio']:.0f}배(종로 {lhc['asos']['rate_ratio']:.1f}·구별 {lhc['aws']['rate_ratio']:.1f}배) · 환자 포착 {lhc['asos']['patients_captured_share']*100:.1f}% → {lhc['aws']['patients_captured_share']*100:.1f}% · "
        f"일자 교차검증 침수일 적중 {FV['xval_asos_hit_rate_gu_day_pct']}% → {FV['xval_aws_hit_rate_gu_day_pct']}%"
    )
    r.font.name = FONT
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = C_BLUE
    add_footer(s8, "한계: 피해통계는 구×연 단위라 사건 단위 대조가 아님 · 온열질환은 2019년 이후만 구 정보 존재(2018 대폭염 제외) · 피해액은 복구비 지원 기준 [3][7][8]")

    # =========================================================================
    # SLIDE 9: Results — 25개 자치구 복합 리스크 4분면 (fig04)
    # =========================================================================
    s9 = new_slide(prs)
    add_header(s9, "Results: 서울 25개 자치구 복합 리스크 4분면 매트릭스", f"기후위험(Hazard)과 도시취약성(고령인구·비아파트·침수이력)을 결합해 최우선 도입 대상 '복합 고위험 {len(hi)}개 구' 도출", 9)
    s9.shapes.add_picture(str(FIG_DIR / "fig04_quadrant_matrix.png"), Inches(0.55), Inches(1.56), width=Inches(8.35))

    # 우측 요약 패널
    add_card(s9, 9.05, 1.68, 3.65, 5.2, bg=C_LIGHT, border=C_BORDER)
    add_bullets(
        s9, 9.22, 1.88, 3.3, 4.85,
        [
            (f"복합 고위험 ({len(hi)}개 구).", hi_txt + ".", C_RED),
            (f"폭염 집중 ({len(clusters.get('폭염 집중', []))}개 구).", "·".join(clusters.get("폭염 집중", [])) + " → 폭염 특약·냉방바우처 우선.", C_AMBER),
            (f"침수 집중 ({len(clusters.get('침수 집중', []))}개 구).", "·".join(clusters.get("침수 집중", [])) + " → 호우 Tier2·배수복구 우선.", C_BLUE),
            ("정책 시사점.", f"단일 관측소 미지급 구-일의 {pilot_cover}%가 복합 고위험 {len(hi)}개 구에 집중 → 1단계 시범 도입 대상.", C_TEAL),
        ],
        font_size=11.5,
    )
    add_footer(s9, "위험도(AWS 10년) x 노출·취약성(2026 Q2 60세+ 고령인구·비아파트·침수흔적 43,112건) 정규화 스코어 [2][3][6]")

    # =========================================================================
    # SLIDE 10: Product Design — B2G 서울시 초국지 복합 기후보험 상품 설계
    # =========================================================================
    s10 = new_slide(prs)
    add_header(s10, "Product Design: B2G 서울시 초국지 복합 기후보험 설계", "서울시 공식 냉방비(41만 가구)와 법정 침수 재난지원금(350/300만 원) 기반 상향식 설계 (Tier2 배수·노출 가중치는 가정)", 10)

    add_table(
        s10, 0.65, 1.72, 12.03, 2.55,
        ["특약 구분", "초국지 트리거 (Tail Risk)", "상향식(Bottom-up) 지급 한도 공식", "구별 평균 한도", "집행 용도 (48시간 내)"],
        [
            ["폭염 특약", "구별 AWS 연속 2일 ≥ 35.0℃", "구 취약가구(41만 배분)×1만원 + (쉼터+노인시설)×20만원", f"{CB['avg_heat_limit_eok']}억 / 발동일\n({short(max_heat_gu.gu_name)} {max_heat_gu.heat_limit_eok:.2f}억)", "긴급 추가 냉방바우처·무더위쉼터 야간 연장"],
            ["호우 Tier 1", "구별 AWS 일강수량 ≥ 80mm", "법정 단가(325만) × 비아파트·상가·침수노출 비례", f"{CB['avg_rain_tier1_eok']}억 / 회", "배수 응급복구·반지하/상가 긴급 선지급"],
            ["호우 Tier 2", "구별 AWS 일강수량 ≥ 100mm", "Tier 1 × 3.0배 (가정: 극한 침수 긴급 유동성)", f"{CB['avg_rain_tier2_eok']}억 / 회\n({short(max_rain_gu.gu_name)} {max_rain_gu.rain_tier2_limit_eok:.2f}억)", "침수 주택(350만)·소상공인 상가(300만) 신속 지원"],
        ],
        font_size=11.0,
    )

    add_bullets(
        s10, 0.7, 4.55, 11.9, 2.35,
        [
            ("왜 B2G 지자체형인가?", "단순 현금복지 살포가 아니라, 서울시가 민간·재보험사에 초대형 재난(Tail Risk)을 전가하여 시 재정 변동성을 평탄화하고 48시간 내 긴급 유동성을 확보하는 구조.", C_BLUE),
            ("왜 '연속 2일 ≥35℃'·'≥80mm'인가?", f"빈발하는 일상 기상(33℃ 등)은 보험료 폭등으로 사업성 불가. 10년 실측 기준 구당 연평균 폭염 발동 약 {dist['heat35_consec2_days'].mean()/10:.1f}일, 80mm 호우 {dist['rain80_days'].min()/10:.1f}~{dist['rain80_days'].max()/10:.1f}회 수준의 극단 이벤트만 트리거로 분리해 보험료를 억제.", C_RED),
            ("25개 구 차등 노출 반영.", f"{max_heat_gu.gu_name}는 폭염 한도, {max_rain_gu.gu_name}는 호우 Tier2 한도 최고. 구 한도는 같은 산식으로 {n_dong}개 동에 다시 배분(폭염=독거노인·쉼터 비중, 호우=비아파트·점포·침수흔적 비중)해 48시간 집행 우선순위로 사용.", C_TEAL),
        ],
        font_size=12.8,
    )
    add_footer(s10, "근거: 서울시 2026 취약계층 냉방비(205억/41만 가구), 행안부 법정 자연재난지원금(주택 350만·소상공인 300만 원) [12][13]")

    # =========================================================================
    # SLIDE 11: Financial Engineering — 자연 헤지 & 위험자본 34.8% 절감 (fig05)
    # =========================================================================
    s11 = new_slide(prs)
    add_header(
        s11,
        f"Financial Engineering: 폭염·침수 번들로 위험자본 {mp_red:.1f}% 감소",
        f"폭염(마른장마)과 침수(물폭탄)의 최악 연도가 엇갈림(2018 폭염·2022 침수) — 음의 상관 경향 r={corr_r} ({corr_n}년, p={corr_p}, 유의성 제한)",
        11,
    )
    s11.shapes.add_picture(str(FIG_DIR / "fig05_natural_hedge_diversification.png"), Inches(0.55), Inches(1.58), width=Inches(12.2))
    add_footer(s11, "한국예탁결제원 KOFR(3.111%) 무위험할인율 · 자본비용(CoC) 6% · 지수형 운영비율 10% · 10,000회 연도 리샘플링 몬테카를로 [11][15][16][19]")

    # =========================================================================
    # SLIDE 12: Budget Simulation — 서울시 B2G 도입 시나리오 3종 (fig06)
    # =========================================================================
    s12 = new_slide(prs)
    add_header(s12, "Budget Simulation: 서울시 B2G 단계별 예산 시나리오", f"전면 도입 시 연 {prem_all:.0f}억(서울시 예산 45조의 {budget_pct:.2f}%), {n_pilot}개 복합고위험구 시범 시 연 {prem_pilot:.0f}억으로 단일관측소 미지급의 {pilot_cover:.0f}% 커버", 12)
    s12.shapes.add_picture(str(FIG_DIR / "fig06_premium_map_and_scenarios.png"), Inches(0.55), Inches(1.58), width=Inches(12.2))
    add_footer(s12, f"서울시 통합 Risk Pool 배분 기준 | TVaR 99% {tvar_all:,.0f}억 원 = 모의실험 최악 1% 해의 평균 지급액(재보험 전가 대상 규모) [15][19]")

    # =========================================================================
    # SLIDE 13: AI City — 423개 행정동 AI 침수예측 & 라이브 웹 시뮬레이터 (fig07 + QR)
    # =========================================================================
    s13 = new_slide(prs)
    add_header(
        s13,
        f"From Smart City to AI City: {n_dong}개 행정동 AI 예측 & 웹 시뮬레이터",
        f"동별 지형·침수예상도·주거 피처로 침수 예측(구 단위 CV AUC {auc_grp}) · 현장 확인 후보 {n_blind}개 동 {'전부' if blind_gu.iloc[0] == n_blind else '대부분'} {blind_gu.index[0]}",
        13,
    )
    s13.shapes.add_picture(str(FIG_DIR / "fig07_dong_ai_map_and_importance.png"), Inches(0.45), Inches(1.58), width=Inches(9.55))

    # 우측 라이브 시뮬레이터 QR 카드
    add_card(s13, 10.15, 1.68, 2.55, 5.15, bg=C_BLUE_BG, border=C_BLUE)
    s13.shapes.add_picture(str(qr_path), Inches(10.52), Inches(1.92), width=Inches(1.8))
    qtb = s13.shapes.add_textbox(Inches(10.28), Inches(3.85), Inches(2.3), Inches(2.85))
    qtf = qtb.text_frame
    qtf.word_wrap = True
    qp0 = qtf.paragraphs[0]
    qp0.alignment = PP_ALIGN.CENTER
    qr0 = qp0.add_run()
    qr0.text = "Live Web Simulator"
    qr0.font.name = FONT
    qr0.font.size = Pt(13)
    qr0.font.bold = True
    qr0.font.color.rgb = C_BLUE

    for txt in [
        f"• 25개 구 / {n_dong}개 동\n  인터랙티브 벡터 지도",
        "• KOFR·기후악화·번들링\n  실시간 예산 시뮬레이션",
        f"• 현장 확인 후보 {n_blind}개 동\n  ({blind_names})",
        "• 동별 폭염·호우 한도 배분\n  · 위성 열섬 지도",
    ]:
        qp = qtf.add_paragraph()
        qp.space_before = Pt(8)
        qrr = qp.add_run()
        qrr.text = txt
        qrr.font.name = FONT
        qrr.font.size = Pt(10)
        qrr.font.color.rgb = C_INK

    add_footer(s13, f"Live URL: {LIVE_URL} | AI: RF+GB, 자치구 단위 GroupKFold 검증(각 동 확률은 자기 구를 학습에 쓰지 않은 모델 예측) [4][9][10][17][18]")

    # =========================================================================
    # SLIDE 14: Roadmap — 단계별 서울시 도입 로드맵 & 자동 지급 아키텍처
    # =========================================================================
    s14 = new_slide(prs)
    add_header(s14, "Implementation Roadmap: 단계별 도입 및 AI 자동지급 아키텍처", "파일럿(8개 구)에서 서울시 전역 S-DoT 연계 및 글로벌 Cat Bond(대재해채권) 발행까지 3단계 확장", 14)

    # 상단 자동 지급 아키텍처 (4박스)
    arch = [
        ("1. 실시간 센서 수집", "기상청 AWS 27개 +\n서울시 S-DoT 센서\nOpen API 실시간 수신"),
        ("2. AI·지수 자동 판정", "자치구별 연속 35℃ /\n일 80·100mm 초과 시\n지수 자동 확정"),
        ("3. 48시간 자동 송금", "현장 손해사정 없이\n보험사 → 해당 자치구\n재난기금 계좌 입금"),
        ("4. 핀셋 긴급 집행", "AI 취약동 TOP 20 우선\n냉방바우처·반지하/상가\n긴급 복구비 신속 집행"),
    ]
    for i, (at, ab) in enumerate(arch):
        x = 0.65 + i * 3.08
        add_card(s14, x, 1.75, 2.82, 1.8, bg=C_LIGHT, border=C_BLUE if i in (1, 2) else C_BORDER)
        tb = s14.shapes.add_textbox(Inches(x + 0.15), Inches(1.88), Inches(2.52), Inches(1.55))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = at
        r0.font.name = FONT
        r0.font.size = Pt(12.5)
        r0.font.bold = True
        r0.font.color.rgb = C_BLUE if i in (1, 2) else C_INK
        p1 = tf.add_paragraph()
        p1.space_before = Pt(6)
        r1 = p1.add_run()
        r1.text = ab
        r1.font.name = FONT
        r1.font.size = Pt(10.5)
        r1.font.color.rgb = C_SUB

    # 하단 3단계 로드맵 표
    add_table(
        s14, 0.65, 3.92, 12.03, 2.85,
        ["단계", "기간", "도입 범위", "연간 예산(추정)", "핵심 목표"],
        [
            ["Phase 1 (시범)", "2027년", f"복합 고위험 {len(hi)}개 구\n(" + "·".join(short(g) for g in hi["gu_name"]) + ")", f"연 {prem_pilot:.1f}억 원", f"단일관측소 미지급의 {pilot_cover}% 커버 · 자동지급 검증"],
            ["Phase 2 (확산)", "2028년", "서울시 25개 구 전면 통합 Risk Pool\n+ S-DoT 행정동 트리거 고도화", f"연 {prem_all:.1f}억 원\n(시 예산 {budget_pct:.2f}%)", f"25개 구 전역 초국지 트리거 · 폭염·침수 번들 연 {mp_save:.0f}억 감소"],
            ["Phase 3 (고도화)", "2029년~", "글로벌 재보험 · 서울형 Cat Bond 발행\n+ 소상공인 자부담 매칭 특약 연동", "민간·글로벌 자본\n리스크 분산", f"기후악화(+{stress_pct}% 상승) 대응 재정 지속가능성 확보"],
        ],
        font_size=11.0,
    )
    add_footer(s14, "해외 벤치마크: 멕시코 FONDEN Cat Bond · 카리브해 CCRIF · 뉴욕시 지자체 지수형 홍수보험 [14]")

    # =========================================================================
    # SLIDE 15: Summary & Conclusion (본문 마지막 장)
    # =========================================================================
    s15 = new_slide(prs)
    add_header(s15, "Summary & Conclusion", "데이터로 사각지대를 확인하고, 금융공학으로 비용을 줄이며, AI로 현장 확인이 먼저 필요한 동을 골라내는 서울형 기후안전망", 15)

    add_bullets(
        s15, 0.7, 1.85, 8.6, 4.6,
        [
            (f"1. 종로 단일 기준의 사각지대를 구별 관측으로 축소.", f"종로 단일 기준은 폭염 {heat_pct}%·호우 {rain_pct}% 누락. 실제 피해 백테스트(100mm)에서 구별 AWS가 침수 피해 구-연 포착을 {lfc['asos100']['loss_coverage']*100:.0f}%→{lfc['aws100']['loss_coverage']*100:.0f}%로 높였고, 피해 없는 발동도 함께 늘었지만 정밀도는 {lfc['asos100']['precision']*100:.0f}→{lfc['aws100']['precision']*100:.0f}%로 유지.", C_RED),
            (f"2. 폭염·침수 번들로 위험자본 {mp_red:.1f}% 감소.", f"최악 연도가 엇갈리는 폭염·침수(r={corr_r}, {corr_n}년)를 Multi-Peril로 묶고 KOFR(3.111%) 기반 상향식 설계로 연 {mp_save:.1f}억 원 감소 및 예산안({prem_pilot:.0f}~{prem_all:.0f}억) 도출.", C_TEAL),
            ("3. AI City 선제 방재 + 라이브 시뮬레이터 구현.", f"{n_dong}개 행정동 AI 침수예측(구 단위 공간 CV AUC {auc_grp})으로 현장 확인이 먼저 필요한 후보 {n_blind}개 동(위험 높고 기록 적음)을 골라내고, 정책결정자가 직접 파라미터를 조정하는 웹 시뮬레이터까지 완성.", C_BLUE),
        ],
        font_size=14,
    )

    # 우측 감사합니다 + QR
    add_card(s15, 9.55, 1.9, 3.15, 4.55, bg=C_LIGHT, border=C_BORDER)
    s15.shapes.add_picture(str(qr_path), Inches(10.12), Inches(2.2), width=Inches(2.0))
    ttb = s15.shapes.add_textbox(Inches(9.7), Inches(4.35), Inches(2.85), Inches(1.9))
    ttf = ttb.text_frame
    ttf.word_wrap = True
    tp0 = ttf.paragraphs[0]
    tp0.alignment = PP_ALIGN.CENTER
    tr0 = tp0.add_run()
    tr0.text = "감사합니다 (Q&A)"
    tr0.font.name = FONT
    tr0.font.size = Pt(18)
    tr0.font.bold = True
    tr0.font.color.rgb = C_INK

    tp1 = ttf.add_paragraph()
    tp1.alignment = PP_ALIGN.CENTER
    tp1.space_before = Pt(8)
    tr1 = tp1.add_run()
    tr1.text = "QR 스캔으로 시뮬레이터 체험\n(Appendix A1~A4 · References)"
    tr1.font.name = FONT
    tr1.font.size = Pt(10.5)
    tr1.font.color.rgb = C_SUB

    add_footer(s15, "2026 가천대학교 스마트시티학과 데이터분석 경진대회 | 이원영 · 이재서")


    # =========================================================================
    # APPENDIX A1 (Slide 16): S-DoT 1,009개 초국지 센서 미시기후 편차 검증
    # =========================================================================
    s16 = new_slide(prs)
    sd = data_gu["sdot_validation"]
    add_header(
        s16,
        "Appendix A1: 동 단위 실측 레이어 — 위성 열섬 & 침수기록 점검",
        f"여름 지표면온도는 동끼리 최대 {dong_m['lst_anomaly_c'].max() - dong_m['lst_anomaly_c'].min():.1f}℃ 차이 · 중랑구는 피해 대비 침수흔적이 적어 현장 확인 필요",
        16,
        is_appendix=True,
    )
    s16.shapes.add_picture(str(FIG_DIR / "fig09_dong_heat_island_and_record_gap.png"), Inches(0.95), Inches(1.52), height=Inches(4.72))  # 하단 설명줄(6.38in)과 겹치지 않게
    add_bullets(
        s16, 0.7, 6.38, 11.9, 0.7,
        [
            ("S-DoT 센서는?", f"실시간 API는 최근 1개월만 제공(검토 시점 11월 야간 스냅샷, 같은 구 센서 간 평균 {sd['intra_gu_mean_spread_c']}℃ 차이). 여름 이력 파일(2020~)로 Phase 2 동 트리거 보정 예정. 위성 LST는 기온이 아닌 오전 10:30 지표면온도.", C_BLUE),
        ],
        font_size=10.5,
    )
    add_footer(s16, "출처: USGS Landsat C2 L2(Planetary Computer) · vuski/admdongkor 2026.10 · 서울통계 자연재해 피해현황 · 서울시 침수흔적도 · S-DoT(IotVdata017) [3][5][7][9][10]")

    # =========================================================================
    # APPENDIX A2 (Slide 17): 보험수리 수식 & 몬테카를로 방법론
    # =========================================================================
    s17 = new_slide(prs)
    add_header(s17, "Appendix A2: 보험수리(Actuarial Pricing) 수식 및 몬테카를로 설계", "자본비용(Cost-of-Capital) 방식 단순 적용 + 한국무위험지표금리(KOFR 3.111%) 적용", 17, is_appendix=True)

    add_card(s17, 0.65, 1.75, 12.03, 1.35, bg=C_BLUE_BG, border=C_BLUE)
    ftb = s17.shapes.add_textbox(Inches(0.9), Inches(1.92), Inches(11.5), Inches(1.05))
    ftf = ftb.text_frame
    fp0 = ftf.paragraphs[0]
    fp0.alignment = PP_ALIGN.CENTER
    fr0 = fp0.add_run()
    fr0.text = "Technical Premium  =  [ EAL × (1 + r_KOFR)^(-0.5)  +  CoC × (TVaR_99% - EAL) ]  /  (1 - Expense Load)"
    fr0.font.name = FONT
    fr0.font.size = Pt(16.5)
    fr0.font.bold = True
    fr0.font.color.rgb = C_BLUE
    fp1 = ftf.add_paragraph()
    fp1.alignment = PP_ALIGN.CENTER
    fp1.space_before = Pt(8)
    fr1 = fp1.add_run()
    fr1.text = "EAL: 기대연간지급액 | r_KOFR = 3.111% (한국예탁결제원 최신) | CoC(요구자본비용) = 6.0% | Expense Load(지수형 운영비) = 10.0%"
    fr1.font.name = FONT
    fr1.font.size = Pt(11.5)
    fr1.font.color.rgb = C_INK

    add_table(
        s17, 0.65, 3.4, 12.03, 3.3,
        ["항목", "적용 값 / 방법론", "선정 근거 및 금융공학적 의미"],
        [
            ["시뮬레이션 기법", "10,000회 연도 단위 Bootstrap 리샘플링 + 로그정규 섭동(σ=0.15)", f"같은 연도의 25개 구 값을 함께 뽑아 공간 상관과 폭염-침수 동시성(r={corr_r})을 보존 (단, 10개 연도 표본 한계)"],
            ["무위험할인율 (r_rf)", "KOFR 3.111% (2021~2026 1,225영업일 정제)", "한국 금융시장 공식 무위험지표금리. 연초 수납·연중(0.5년) 평균 지급 가정 현가할인 적용"],
            ["극단위험자본 (TVaR 99%)", f"상위 1% 꼬리 손실 평균 (서울 통합 {tvar_all:,.1f}억)", "VaR보다 꼬리위험(2018년급 최악 연도)을 보수적으로 반영 (스위스 SST 방식; Solvency II·K-ICS는 VaR 99.5%)"],
            ["운영비율 (Expense Load)", "10.0% (가정치)", "지수형 보험은 현장 손해사정·서류 심사 비용이 작아 사업비를 낮출 수 있음"],
        ],
        font_size=11.0,
    )
    add_footer(s17, "출처: 한국예탁결제원 KOFR(2021.11~2026.11) · Solvency II 자본비용(CoC) 방식 참고 [11][19]")

    # =========================================================================
    # APPENDIX A3 (Slide 18): 기후악화 & KOFR 금리 스트레스 테스트 (fig08)
    # =========================================================================
    s18 = new_slide(prs)
    add_header(s18, "Appendix A3: 기후악화(+1℃/+15%) & KOFR 금리 스트레스 테스트", f"기후악화 가정 시 보험료 +{stress_pct}% 상승 — 선제적 Multi-peril Pool 및 방재 투자 필요", 18, is_appendix=True)
    s18.shapes.add_picture(str(FIG_DIR / "fig08_stress_test_and_sdot.png"), Inches(0.65), Inches(1.65), width=Inches(12.0))
    add_footer(s18, "기후 스트레스: 2016~2025 기온 +1.0℃ · 강수 +15% 시프트 후 10,000회 재시뮬레이션 | KOFR ±100bp 민감도 [1][2][11]")

    # =========================================================================
    # APPENDIX A4 (Slide 19): 연구 한계 및 향후 과제
    # =========================================================================
    s19 = new_slide(prs)
    add_header(s19, "Appendix A4: 연구 한계 및 향후 과제", "결과 해석 시 유의할 점과 현업 적용 전 보완할 과제 (25개 구 전체 수치는 웹 시뮬레이터·GitHub CSV 공개)", 19, is_appendix=True)

    add_bullets(
        s19, 0.7, 1.75, 11.9, 3.9,
        [
            ("한계 1. 짧은 표본 기간.", f"10개 연도(2016~2025)라 폭염·침수 상관(r={corr_r}, p={corr_p})은 통계적으로 유의하지 않고, 번들 TVaR 감소({mp_red:.1f}%)도 2018 폭염·2022 침수 두 해의 영향이 크다.", C_RED),
            ("한계 2. 베이시스 리스크 정의.", "'종로는 미발동, 구 AWS는 발동'인 미지급 방향만 집계했다. 과지급 방향은 별도 검토가 필요하고, 폭염은 발동일마다 반복 지급을 가정했다. 실제 피해 백테스트로 AWS 우위가 확인된 것은 100mm 트리거다.", C_RED),
            ("한계 3. 추정·가정 값.", "비아파트 가구는 총가구 − 의무관리 아파트 세대라 상한 추정치다. 호우 Tier 2 배수(3배)·노출 가중치는 정책 가정이며, 보험료는 재보험사 이윤을 넣지 않은 기술적 보험료다.", C_BLUE),
            ("한계 4. 동 단위 해상도.", f"S-DoT는 2020년 이후 보급이라 10년 요율 산정에 못 썼고(검토 자료는 11월 야간 스냅샷), 위성 LST는 기온이 아닌 지표면온도다. 반지하 층수·하수관 용량은 미반영이고, AI 라벨은 침수흔적 건수 기반이라 기록 공백의 영향을 받는다(침수일 적중률 {FV['xval_aws_hit_rate_gu_day_pct']}%).", C_BLUE),
        ],
        font_size=14,
    )

    add_card(s19, 0.65, 5.75, 12.03, 1.2, bg=C_TEAL_BG, border=C_TEAL)
    add_bullets(
        s19, 0.85, 5.9, 11.65, 1.0,
        [
            ("향후 과제.", "① 30년 이상 관측·재분석 자료로 표본 확장 ② S-DoT 여름 이력(2020~)으로 동 단위 트리거 보정 ③ 건축물대장 지하층 주거·하수관 용량 결합 ④ 재보험사 견적으로 위험 로딩 검증.", C_TEAL),
        ],
        font_size=13,
    )
    add_footer(s19, "기술적 보험료 = 순보험료 현가 + 자본비용(CoC 6%) + 운영비(10%) — 상세 수식은 A2")


    # =========================================================================
    # Slide 20: References (논문식 번호 참고문헌)
    # =========================================================================
    s20 = new_slide(prs)
    add_header(s20, "References", "")
    refs_left = [
        ("데이터", None),
        ("[1]", "기상청, 종관기상관측(ASOS) 일자료 — 서울(108), 2016~2025. 공공데이터포털."),
        ("[2]", "기상청 API허브, 방재기상관측(AWS) 서울 27개 지점 일자료·여름 1시간 최다강수량, 2016~2025."),
        ("[3]", "서울특별시, 침수흔적도 2010~2025 (14개 연도, 43,112폴리곤). 공공데이터포털."),
        ("[4]", "서울 열린데이터광장, 풍수해 침수예상도(OA-21172)·빗물펌프장(OA-21179)."),
        ("[5]", "서울 열린데이터광장, S-DoT 환경정보(IotVdata017)·무더위쉼터·노인복지시설·공동주택 단지정보(OA-15818)."),
        ("[6]", "서울 열린데이터광장, 상권분석 상주인구·점포·추정매출(2026 Q2)·행정동 생활인구(OA-14991)·관심집단(OA-22266)."),
        ("[7]", "서울통계, 자연재해 피해현황(DT_201004_O160036)·독거노인·기초생활수급자 현황."),
        ("[8]", "질병관리청, 온열질환 감시 신고자료 / 행정안전부, 풍수해보험 가입·지급 현황. 공공데이터포털."),
        ("[9]", "USGS Landsat 8/9 Collection 2 Level-2 (Microsoft Planetary Computer); Copernicus GLO-30 DEM; ESA WorldCover 2021."),
        ("[10]", "vuski/admdongkor 행정동 경계 ver20261001 (GitHub); OpenStreetMap contributors (ODbL)."),
        ("[11]", "한국예탁결제원, KOFR 일별 통계 2021.11~2026.11; Federal Reserve Bank of St. Louis, FRED 한국 금리·CPI."),
    ]
    refs_right = [
        ("정책·제도", None),
        ("[12]", "서울특별시, 시민안전보험·2026 취약계층 냉방비 지원; 경기도 기후보험·제주도 지수형 폭염보험 보도자료(2025~2026)."),
        ("[13]", "행정안전부, 자연재난 재난지원금 기준(주택 침수 350만 원·소상공인 300만 원); KB손해보험 날씨보험 배타적사용권 공시."),
        ("[14]", "멕시코 FONDEN Cat Bond, 카리브해 CCRIF, 뉴욕시 지수형 홍수보험 — 해외 지수형 재해보험 사례."),
        ("방법론", None),
        ("[15]", "Artzner, P., Delbaen, F., Eber, J.-M., & Heath, D. (1999). Coherent measures of risk. Mathematical Finance, 9(3), 203–228."),
        ("[16]", "Efron, B. (1979). Bootstrap methods: Another look at the jackknife. The Annals of Statistics, 7(1), 1–26."),
        ("[17]", "Breiman, L. (2001). Random forests. Machine Learning, 45(1), 5–32."),
        ("[18]", "Friedman, J. H. (2001). Greedy function approximation: A gradient boosting machine. The Annals of Statistics, 29(5), 1189–1232."),
        ("[19]", "Directive 2009/138/EC (Solvency II) 위험마진 자본비용 방식; FINMA, Swiss Solvency Test (Expected Shortfall)."),
        ("코드·재현", None),
        ("[20]", f"github.com/gachon-star-want/seoul-climate-insurance · 웹 시뮬레이터 {LIVE_URL.replace('https://', '')}"),
    ]
    for col_x, refs in ((0.65, refs_left), (6.85, refs_right)):
        tb = s20.shapes.add_textbox(Inches(col_x), Inches(1.3), Inches(5.85), Inches(5.7))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, (tag, body) in enumerate(refs):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if body is None:  # 소제목
                p.space_before = Pt(0 if i == 0 else 12)
                r = p.add_run()
                r.text = tag
                r.font.name = FONT
                r.font.size = Pt(12.5)
                r.font.bold = True
                r.font.color.rgb = C_BLUE
                continue
            p.space_before = Pt(5)
            r1 = p.add_run()
            r1.text = f"{tag} "
            r1.font.name = FONT
            r1.font.size = Pt(10.5)
            r1.font.bold = True
            r1.font.color.rgb = C_INK
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT
            r2.font.size = Pt(10.5)
            r2.font.color.rgb = C_SUB
    add_footer(s20, "모든 데이터는 공개 출처에서 수집했으며, 수집일·파일 경로는 GitHub data/README.md에 기록")


    out_pptx = SLIDES_DIR / "seoul_climate_insurance_2026.pptx"
    # 한글(동아시아) 글꼴 지정: a:latin만 있으면 PowerPoint가 한글을 다른 글꼴로 대체한다
    for slide in prs.slides:
        for lat in list(slide._element.iter(qn("a:latin"))):
            nxt = lat.getnext()
            if nxt is None or nxt.tag != qn("a:ea"):
                ea = etree.Element(qn("a:ea"))
                lat.addnext(ea)
                nxt = ea
            nxt.set("typeface", FONT)
    prs.save(out_pptx)
    print(f"[완료] 20장 PPTX 생성 완료 ({len(prs.slides)}장) -> {out_pptx.relative_to(ROOT)} ({out_pptx.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
