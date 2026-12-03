"""Open-Meteo Historical Weather API를 이용한 서울시 25개 자치구 10년(2016~2025) 일별 기온·강수량 수집.

단일 배치 요청(comma-separated lat/lon)으로 429 레이트 리밋을 회피한다.
기상청 공식 ASOS/AWS 데이터의 보조·검증 및 즉시 시뮬레이션용 베이스라인 데이터셋.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "weather_openmeteo"
RAW_DIR.mkdir(parents=True, exist_ok=True)

SEOUL_GU_COORDS: list[tuple[str, float, float]] = [
    ("종로구(ASOS108)", 37.5714, 126.9658),
    ("강남구", 37.5172, 127.0473),
    ("강동구", 37.5301, 127.1238),
    ("강북구", 37.6396, 127.0257),
    ("강서구", 37.5509, 126.8495),
    ("관악구", 37.4784, 126.9516),
    ("광진구", 37.5385, 127.0823),
    ("구로구", 37.4954, 126.8874),
    ("금천구", 37.4569, 126.8955),
    ("노원구", 37.6542, 127.0568),
    ("도봉구", 37.6688, 127.0471),
    ("동대문구", 37.5744, 127.0396),
    ("동작구", 37.5124, 126.9393),
    ("마포구", 37.5663, 126.9019),
    ("서대문구", 37.5791, 126.9368),
    ("서초구", 37.4837, 127.0324),
    ("성동구", 37.5634, 127.0369),
    ("성북구", 37.5894, 127.0167),
    ("송파구", 37.5145, 127.1059),
    ("양천구", 37.5169, 126.8664),
    ("영등포구", 37.5264, 126.8962),
    ("용산구", 37.5326, 126.9905),
    ("은평구", 37.6027, 126.9291),
    ("종로구", 37.5730, 126.9794),
    ("중구", 37.5641, 126.9979),
    ("중랑구", 37.6066, 127.0927),
]


def main() -> None:
    url = "https://archive-api.open-meteo.com/v1/archive"
    lats = ",".join(str(x[1]) for x in SEOUL_GU_COORDS)
    lons = ",".join(str(x[2]) for x in SEOUL_GU_COORDS)

    params = {
        "latitude": lats,
        "longitude": lons,
        "start_date": "2016-01-01",
        "end_date": "2025-12-31",
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,apparent_temperature_max,precipitation_sum,rain_sum",
        "timezone": "Asia/Seoul",
    }

    resp = requests.get(url, params=params, timeout=60)
    resp.raise_for_status()
    payload = resp.json()

    frames: list[pd.DataFrame] = []
    for (gu, lat, lon), item in zip(SEOUL_GU_COORDS, payload):
        df = pd.DataFrame(item["daily"])
        df.insert(0, "gu_name", gu)
        df.insert(1, "lat", lat)
        df.insert(2, "lon", lon)
        frames.append(df)

    full = pd.concat(frames, ignore_index=True)
    out_path = RAW_DIR / "seoul_25gu_daily_weather_2016_2025.csv"
    full.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[완료] 26개 지점 x 10년 = 총 {len(full):,}행 저장 -> {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
