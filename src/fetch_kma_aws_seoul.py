"""기상청 API 허브(apihub.kma.go.kr) 서울시 AWS 28개 지점 10년(2016~2025) 일자료·월요약 수집 스크립트."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "kma"
RAW_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
API_KEY = os.getenv("KMA_OPENDATA_API_KEY", "").strip()


def fetch_seoul_aws_stations() -> pd.DataFrame:
    """방재기상관측 지점일람표에서 서울특별시 소속 AWS 지점 목록을 추출한다."""
    out_path = RAW_DIR / "kma_aws_seoul_stations.csv"
    if out_path.exists():
        seoul = pd.read_csv(out_path)
        print(f"[1/3] 기존 서울 AWS 지점 {len(seoul)}개 로드 -> {out_path.relative_to(ROOT)}", flush=True)
        return seoul
    url = "https://apihub.kma.go.kr/api/typ02/openApi/AwsMtlyInfoService/getAwsStnLstTbl"
    params = {
        "pageNo": 1,
        "numOfRows": 1000,
        "dataType": "JSON",
        "year": "2024",
        "month": "08",
        "authKey": API_KEY,
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    items = resp.json()["response"]["body"]["items"]["item"]
    infos = items[0]["stn_aws"]["info"]
    df = pd.DataFrame(infos)
    seoul = df[df["addr"].astype(str).str.contains("서울", na=False)].copy()
    seoul["stn_id"] = seoul["stn_id"].astype(int)
    seoul = seoul.sort_values("stn_id").reset_index(drop=True)
    seoul.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[1/3] 서울 AWS 지점 {len(seoul)}개 저장 -> {out_path.relative_to(ROOT)}", flush=True)
    return seoul


def _fetch_batch_aws_daily(stn_param: str, tm1: str, tm2: str, obs: str) -> list[dict]:
    """27개 서울 AWS 지점을 콜론(:)으로 묶어 일통계 데이터를 일괄 조회한다."""
    url = "https://apihub.kma.go.kr/api/typ01/url/sfc_aws_day.php"
    params = {
        "tm1": tm1,
        "tm2": tm2,
        "obs": obs,
        "stn": stn_param,
        "disp": "1",
        "help": "0",
        "authKey": API_KEY,
    }
    for attempt in range(3):
        try:
            resp = requests.get(url, params=params, timeout=60)
            resp.raise_for_status()
            rows: list[dict] = []
            for line in resp.text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = [p.strip().rstrip("=") for p in line.split(",")]
                if len(parts) < 6:
                    continue
                val_str = parts[5]
                try:
                    val = float(val_str)
                    if val <= -90.0:
                        val = None
                except ValueError:
                    val = None
                rows.append(
                    {
                        "date": parts[0],
                        "stn_id": int(parts[1]),
                        "lon": float(parts[2]),
                        "lat": float(parts[3]),
                        "ht": float(parts[4]),
                        "obs": obs,
                        "val": val,
                        "stn_ko": parts[6] if len(parts) > 6 else "",
                    }
                )
            return rows
        except Exception:
            time.sleep(1.0 * (attempt + 1))
    return []


def fetch_seoul_aws_daily(stn_ids: list[int], start_year: int = 2016, end_year: int = 2025) -> pd.DataFrame:
    """서울 AWS 전체 지점의 10년치 일최고기온·일최저기온·일강수량을 분기 배치로 병렬 수집한다."""
    obs_list = ["ta_max", "ta_min", "rn_day"]
    stn_param = ":".join(str(s) for s in stn_ids)
    # 1년 단위를 상/하반기(6개월)로 나눠 타임아웃 방지 (총 10년 x 2반기 x 3요소 = 60건 요청)
    halves = [("0101", "0630"), ("0701", "1231")]
    jobs = [
        (f"{yr}{s}", f"{yr}{e}", obs)
        for yr in range(start_year, end_year + 1)
        for s, e in halves
        for obs in obs_list
    ]
    print(f"[2/3] 서울 AWS 일자료 수집 시작: {len(stn_ids)}개 지점 일괄 x {len(jobs)}건 요청", flush=True)

    all_rows: list[dict] = []
    done = 0
    with ThreadPoolExecutor(max_workers=2) as ex:
        futures = {ex.submit(_fetch_batch_aws_daily, stn_param, tm1, tm2, obs): (tm1, tm2, obs) for tm1, tm2, obs in jobs}
        for fut in as_completed(futures):
            all_rows.extend(fut.result())
            done += 1
            if done % 6 == 0 or done == len(jobs):
                print(f"  -> 진행률: {done}/{len(jobs)} ({len(all_rows):,}행 누적)", flush=True)

    long_df = pd.DataFrame(all_rows)
    if long_df.empty:
        return long_df

    # Wide 형태로 피벗 (date, stn_id, stn_ko, lat, lon, ht -> ta_max, ta_min, rn_day)
    meta = long_df.groupby("stn_id")[["stn_ko", "lat", "lon", "ht"]].first().reset_index()
    wide = (
        long_df.pivot_table(index=["date", "stn_id"], columns="obs", values="val", aggfunc="first")
        .reset_index()
        .merge(meta, on="stn_id", how="left")
        .sort_values(["stn_id", "date"])
        .reset_index(drop=True)
    )
    out_path = RAW_DIR / f"kma_aws_seoul_daily_{start_year}_{end_year}.csv"
    wide.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[2/3 완료] {len(wide):,}행 저장 -> {out_path.relative_to(ROOT)}")
    return wide


def fetch_seoul_aws_monthly_summer(stn_ids: set[int], start_year: int = 2016, end_year: int = 2025) -> pd.DataFrame:
    """여름철(6~9월) 방재기상월보 요약(1시간 최다강수량 rn_1hr_max 포함)을 수집한다."""
    url = "https://apihub.kma.go.kr/api/typ02/openApi/AwsMtlyInfoService/getMmSumry"
    rows: list[dict] = []
    print(f"[3/3] 서울 AWS 여름철(6~9월) 월요약(1시간 최다강수량 포함) 수집 시작")

    for yr in range(start_year, end_year + 1):
        for mm in (6, 7, 8, 9):
            params = {
                "pageNo": 1,
                "numOfRows": 1000,
                "dataType": "JSON",
                "year": str(yr),
                "month": f"{mm:02d}",
                "authKey": API_KEY,
            }
            try:
                resp = requests.get(url, params=params, timeout=30)
                resp.raise_for_status()
                items = resp.json().get("response", {}).get("body", {}).get("items", {}).get("item", [])
                if not items:
                    continue
                infos = items[0].get("month", {}).get("info", [])
                for info in infos:
                    if int(info.get("stn_id", -1)) in stn_ids:
                        rec = {k: (v.strip() if isinstance(v, str) else v) for k, v in info.items()}
                        rec["year"] = yr
                        rec["month"] = mm
                        rows.append(rec)
            except Exception as exc:
                print(f"  [참고] {yr}-{mm:02d}: {exc}")
            time.sleep(0.1)

    df = pd.DataFrame(rows)
    if not df.empty:
        out_path = RAW_DIR / f"kma_aws_seoul_monthly_summer_{start_year}_{end_year}.csv"
        df.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"[3/3 완료] {len(df):,}행 저장 -> {out_path.relative_to(ROOT)}")
    return df


def main() -> None:
    if not API_KEY:
        raise ValueError("KMA_OPENDATA_API_KEY가 .env에 없습니다.")
    stations = fetch_seoul_aws_stations()
    stn_ids = stations["stn_id"].tolist()
    fetch_seoul_aws_daily(stn_ids, 2016, 2025)
    fetch_seoul_aws_monthly_summer(set(stn_ids), 2016, 2025)


if __name__ == "__main__":
    main()
