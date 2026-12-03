"""서울 열린데이터광장(data.seoul.go.kr) 25개 자치구 인구·고령인구·소득·상가점포·노인복지시설 전수 수집 스크립트."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "raw" / "seoul_demographics"
OUT_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
API_KEY = os.getenv("SEOUL_OPENDATA_API_KEY", "").strip()
BASE_URL = "http://openapi.seoul.go.kr:8088"


def fetch_service(service_name: str, max_rows: int = 10000, chunk_size: int = 1000) -> pd.DataFrame:
    rows: list[dict] = []
    start = 1
    total_count: int | None = None

    while start <= max_rows:
        end = min(start + chunk_size - 1, max_rows)
        url = f"{BASE_URL}/{API_KEY}/json/{service_name}/{start}/{end}"
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        payload = resp.json()

        if "RESULT" in payload and service_name not in payload:
            print(f"  [!] {service_name}: {payload['RESULT']}")
            break

        body = payload.get(service_name)
        if not body:
            print(f"  [!] {service_name} 키 없음: {list(payload.keys())}")
            break

        if total_count is None:
            total_count = int(body.get("list_total_count", 0))
            print(f"  -> {service_name}: 전체 {total_count:,}건 (최대 {max_rows:,}건)")

        batch = body.get("row", [])
        if not batch:
            break
        rows.extend(batch)
        if len(rows) >= total_count or len(batch) < chunk_size:
            break
        start += chunk_size
        time.sleep(0.15)

    return pd.DataFrame(rows)


def main() -> None:
    targets = [
        ("VwsmSignguRepopW", "seoul_gu_resident_pop.csv", 5000),
        ("VwsmSignguNcmCnsmpW", "seoul_gu_income_consumption.csv", 5000),
        ("VwsmSignguStorW", "seoul_gu_stores.csv", 10000),
        ("fcltOpenInfo_OWI", "seoul_senior_leisure_facilities.csv", 10000),
        ("fcltOpenInfo_OLWI", "seoul_senior_housing_facilities.csv", 5000),
        ("fcltOpenInfo_OMWI", "seoul_senior_medical_facilities.csv", 5000),
        ("SPOP_LOCAL_RESD_JACHI", "seoul_gu_living_pop_sample.csv", 2000),
    ]

    for svc, fname, max_rows in targets:
        print(f"\n[수집] {svc} -> {fname}")
        try:
            df = fetch_service(svc, max_rows=max_rows)
            if not df.empty:
                out = OUT_DIR / fname
                df.to_csv(out, index=False, encoding="utf-8-sig")
                print(f"  [완료] {len(df):,}행, 컬럼={list(df.columns[:8])}")
        except Exception as exc:
            print(f"  [오류] {svc}: {exc}")


if __name__ == "__main__":
    main()
