"""공공데이터포털(data.go.kr) 기상청 ASOS/AWS API 연동 테스트 및 수집 스크립트."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "kma"
RAW_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
# 공공데이터포털 키는 인코딩/디코딩 형태가 섞일 수 있어 unquote 후 requests가 단일 인코딩하도록 처리
API_KEY = unquote(os.getenv("KOREA_OPENDATA_API_KEY", "").strip())


def fetch_asos_daily_seoul(start_year: int = 2016, end_year: int = 2025) -> pd.DataFrame:
    """기상청 종관기상관측(ASOS) 서울(108) 일자료를 연도별로 수집한다."""
    if not API_KEY:
        raise ValueError("KOREA_OPENDATA_API_KEY가 .env에 없습니다.")

    url = "http://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList"
    all_rows: list[dict] = []

    for year in range(start_year, end_year + 1):
        params = {
            "serviceKey": API_KEY,
            "pageNo": 1,
            "numOfRows": 400,
            "dataType": "JSON",
            "dataCd": "ASOS",
            "dateCd": "DAY",
            "startDt": f"{year}0101",
            "endDt": f"{year}1231",
            "stnIds": "108",
        }
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code != 200:
            print(f"  [!] ASOS {year}년 HTTP {resp.status_code}: {resp.text[:200]}")
            return pd.DataFrame()

        try:
            data = resp.json()
        except Exception:
            print(f"  [!] ASOS {year}년 비-JSON 응답(활용신청 미승인 가능성): {resp.text[:250]}")
            return pd.DataFrame()

        header = data.get("response", {}).get("header", {})
        if header.get("resultCode") != "00":
            print(f"  [!] ASOS {year}년 오류: {header}")
            return pd.DataFrame()

        items = (
            data.get("response", {})
            .get("body", {})
            .get("items", {})
            .get("item", [])
        )
        print(f"  -> ASOS 서울(108) {year}년: {len(items)}일 수집")
        all_rows.extend(items)
        time.sleep(0.2)

    return pd.DataFrame(all_rows)


def main() -> None:
    print("[기상청 ASOS 서울(108) 일자료 수집 시도: 2016~2025]")
    df = fetch_asos_daily_seoul(2016, 2025)
    if not df.empty:
        out_path = RAW_DIR / "kma_asos_108_daily_2016_2025.csv"
        df.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"[완료] {len(df):,}행 저장 -> {out_path.relative_to(ROOT)}")
    else:
        print("[안내] 공공데이터포털에서 '기상청_지상(종관, ASOS) 일자료 조회서비스' 활용신청 후 다시 실행하세요.")


if __name__ == "__main__":
    main()
