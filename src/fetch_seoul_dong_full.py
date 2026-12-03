"""서울 열린데이터광장 426개 행정동 전수(상주인구·고령인구·비아파트·소득소비·점포) 자동 수집 스크립트."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "raw" / "seoul_dong"
OUT_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
API_KEY = os.getenv("SEOUL_OPENDATA_API_KEY", "").strip()
BASE_URL = "http://openapi.seoul.go.kr:8088"


def fetch_latest_quarter_dong(service_name: str, out_file: str, max_rows: int = 10000) -> pd.DataFrame:
    """행정동 단위 Open API에서 최신 분기(앞쪽 1~max_rows)를 빠르게 수집한다."""
    rows: list[dict] = []
    start = 1
    chunk = 1000
    total = None

    while start <= max_rows:
        end = min(start + chunk - 1, max_rows)
        url = f"{BASE_URL}/{API_KEY}/json/{service_name}/{start}/{end}"
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        if "RESULT" in payload and service_name not in payload:
            print(f"  [!] {service_name}: {payload['RESULT']}", flush=True)
            break
        body = payload.get(service_name)
        if not body:
            break
        if total is None:
            total = int(body.get("list_total_count", 0))
            print(f"  -> {service_name}: 전체 {total:,}건 중 최대 {max_rows:,}건 수집", flush=True)
        batch = body.get("row", [])
        if not batch:
            break
        rows.extend(batch)
        if len(rows) >= total or len(batch) < chunk:
            break
        start += chunk
        time.sleep(0.1)

    df = pd.DataFrame(rows)
    if not df.empty:
        out_path = OUT_DIR / out_file
        df.to_csv(out_path, index=False, encoding="utf-8-sig")
        latest_q = df["STDR_YYQU_CD"].max() if "STDR_YYQU_CD" in df.columns else "N/A"
        n_dong = df[df["STDR_YYQU_CD"] == latest_q]["ADSTRD_CD"].nunique() if "ADSTRD_CD" in df.columns and latest_q != "N/A" else len(df)
        print(f"  [완료] {len(df):,}행 저장 (최신분기={latest_q}, 행정동={n_dong}개) -> {out_path.relative_to(ROOT)}", flush=True)
    return df


def main() -> None:
    targets = [
        ("VwsmAdstrdRepopW", "seoul_dong_resident_pop.csv", 10000),
        ("VwsmAdstrdNcmCnsmpW", "seoul_dong_income_consumption.csv", 10000),
        ("VwsmAdstrdStorW", "seoul_dong_stores_latest.csv", 20000),
    ]
    for svc, fname, mx in targets:
        print(f"\n[수집] {svc}", flush=True)
        try:
            fetch_latest_quarter_dong(svc, fname, max_rows=mx)
        except Exception as exc:
            print(f"  [오류] {svc}: {exc}", flush=True)


if __name__ == "__main__":
    main()
