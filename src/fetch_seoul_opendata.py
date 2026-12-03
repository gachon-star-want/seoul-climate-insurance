"""서울 열린데이터광장(data.seoul.go.kr) Open API 데이터 수집 스크립트."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "seoul_opendata"
RAW_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
API_KEY = os.getenv("SEOUL_OPENDATA_API_KEY", "").strip()
BASE_URL = "http://openapi.seoul.go.kr:8088"


def fetch_seoul_service(
    service_name: str,
    max_rows: int = 5000,
    chunk_size: int = 1000,
    extra_path: str = "",
) -> pd.DataFrame:
    """서울 열린데이터광장 JSON API를 페이지네이션으로 수집한다."""
    if not API_KEY:
        raise ValueError("SEOUL_OPENDATA_API_KEY가 .env에 없습니다.")

    rows: list[dict] = []
    start = 1
    total_count: int | None = None

    while start <= max_rows:
        end = min(start + chunk_size - 1, max_rows)
        suffix = f"/{extra_path.strip('/')}" if extra_path else ""
        url = f"{BASE_URL}/{API_KEY}/json/{service_name}/{start}/{end}{suffix}"

        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        payload = resp.json()

        # 오류 응답 처리
        if "RESULT" in payload and service_name not in payload:
            code = payload["RESULT"].get("CODE")
            msg = payload["RESULT"].get("MESSAGE")
            print(f"  [!] {service_name} 응답 메시지: {code} - {msg}")
            break

        body = payload.get(service_name)
        if not body:
            print(f"  [!] {service_name} 키 없음: {list(payload.keys())}")
            break

        if total_count is None:
            total_count = int(body.get("list_total_count", 0))
            print(f"  -> {service_name}: 전체 {total_count:,}건 (최대 {max_rows:,}건 수집)")

        batch = body.get("row", [])
        if not batch:
            break

        rows.extend(batch)
        if len(rows) >= total_count or len(batch) < chunk_size:
            break

        start += chunk_size
        time.sleep(0.2)

    return pd.DataFrame(rows)


def main() -> None:
    targets = [
        # (서비스명, 저장파일명, 최대수집건수, 추가경로)
        ("TbGtnHwcwP", "seoul_cooling_shelters.csv", 10000, ""),
        ("ListRainfallService", "seoul_rainfall_stations.csv", 5000, ""),
        ("ListRiverStageService", "seoul_river_stage.csv", 5000, ""),
        ("IotVdata017", "seoul_sdot_env_sample.csv", 5000, ""),
        ("VwsmAdstrdSelngW", "seoul_commercial_sales_dong_sample.csv", 5000, ""),
        ("VwsmTrdarSelngQq", "seoul_commercial_sales_trdar_sample.csv", 5000, ""),
    ]

    summary: list[tuple[str, int, str]] = []
    for service, filename, max_rows, extra in targets:
        print(f"\n[수집 시작] {service} -> {filename}")
        try:
            df = fetch_seoul_service(service, max_rows=max_rows, extra_path=extra)
            if not df.empty:
                out_path = RAW_DIR / filename
                df.to_csv(out_path, index=False, encoding="utf-8-sig")
                print(f"  [완료] {len(df):,}행 저장 -> {out_path.relative_to(ROOT)}")
                summary.append((service, len(df), "OK"))
            else:
                summary.append((service, 0, "EMPTY"))
        except Exception as exc:
            print(f"  [오류] {service}: {exc}")
            summary.append((service, 0, f"ERR: {exc}"))

    print("\n=== 서울 열린데이터광장 수집 요약 ===")
    for svc, cnt, status in summary:
        print(f"  - {svc:25s}: {cnt:6,d}행 ({status})")


if __name__ == "__main__":
    main()
