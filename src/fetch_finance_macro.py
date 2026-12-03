"""금융·거시경제 데이터(기준금리, 국고채, 단기금리, CPI, KOFR) 및 서울시 행정경계 GeoJSON 수집 스크립트."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
FIN_DIR = ROOT / "data" / "raw" / "finance"
GEO_DIR = ROOT / "data" / "raw" / "geo"
FIN_DIR.mkdir(parents=True, exist_ok=True)
GEO_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def fetch_fred_series() -> None:
    """FRED 공개 CSV 엔드포인트에서 한국 금리·물가 시계열을 수집한다."""
    series_map = {
        "IRSTCI01KRM156N": ("kr_call_rate_monthly.csv", "한국 익일물 콜금리/정책금리 대용 (월별, %)"),
        "IRLTLT01KRM156N": ("kr_ktb_10y_monthly.csv", "한국 국고채 10년물 금리 (월별, %)"),
        "IR3TIB01KRM156N": ("kr_3m_interbank_monthly.csv", "한국 3개월 단기금리/CD (월별, %)"),
        "KORCPIALLMINMEI": ("kr_cpi_monthly.csv", "한국 소비자물가지수 CPI (월별)"),
        "DEXKOUS": ("usdkrw_daily.csv", "원/달러 환율 (일별)"),
    }

    frames: list[pd.DataFrame] = []
    for series_id, (filename, desc) in series_map.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
        print(f"[FRED] {series_id} ({desc})")
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            df = pd.read_csv(io.StringIO(resp.text))
            out_path = FIN_DIR / filename
            df.to_csv(out_path, index=False, encoding="utf-8-sig")
            print(f"  [완료] {len(df):,}행 -> {out_path.relative_to(ROOT)}")

            if series_id != "DEXKOUS":
                date_col = df.columns[0]
                val_col = df.columns[1]
                sub = df.rename(columns={date_col: "date", val_col: series_id})
                sub[series_id] = pd.to_numeric(sub[series_id], errors="coerce")
                frames.append(sub.set_index("date"))
        except Exception as exc:
            print(f"  [오류] {series_id}: {exc}")

    if frames:
        merged = pd.concat(frames, axis=1).sort_index()
        merged = merged.loc[merged.index >= "2015-01-01"]
        merged_path = FIN_DIR / "kr_macro_rates_monthly_2015_present.csv"
        merged.to_csv(merged_path, encoding="utf-8-sig")
        print(f"  [병합 완료] {len(merged):,}행 -> {merged_path.relative_to(ROOT)}")


def fetch_kofr_official() -> None:
    """한국예탁결제원 KOFR 공식 사이트에서 최근 KOFR 금리 데이터를 수집 시도한다."""
    print("\n[KOFR] 공식 API/페이지 조회 시도")
    # KOFR 홈페이지 공개 AJAX 엔드포인트 시도
    endpoints = [
        "https://www.kofr.kr/kofr/selectKofrStatList.do",
        "https://www.kofr.kr/main.do",
    ]
    for url in endpoints:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            print(f"  -> {url}: HTTP {resp.status_code} ({len(resp.text):,} bytes)")
            if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("application/json"):
                out_path = FIN_DIR / "kofr_raw.json"
                out_path.write_text(resp.text, encoding="utf-8")
                print(f"  [완료] 저장 -> {out_path.relative_to(ROOT)}")
                return
        except Exception as exc:
            print(f"  [참고] {url}: {exc}")


def fetch_seoul_geojson() -> None:
    """서울시 자치구·행정동 경계 GeoJSON을 공개 저장소에서 다운로드한다."""
    print("\n[GeoJSON] 서울시 자치구/행정동 경계 다운로드")
    urls = {
        "seoul_gu_geo.json": "https://raw.githubusercontent.com/southkorea/seoul-maps/master/kostat/2013/json/seoul_municipalities_geo_simple.json",
        "seoul_dong_geo.json": "https://raw.githubusercontent.com/southkorea/seoul-maps/master/kostat/2013/json/seoul_submunicipalities_geo_simple.json",
    }
    for filename, url in urls.items():
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            out_path = GEO_DIR / filename
            out_path.write_bytes(resp.content)
            print(f"  [완료] {len(resp.content):,} bytes -> {out_path.relative_to(ROOT)}")
        except Exception as exc:
            print(f"  [오류] {filename}: {exc}")


def main() -> None:
    fetch_fred_series()
    fetch_kofr_official()
    fetch_seoul_geojson()


if __name__ == "__main__":
    main()
