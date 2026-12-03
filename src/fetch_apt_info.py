"""서울시 공동주택 아파트 정보(OpenAptInfo, K-apt 의무관리 단지 + 좌표) 전수 수집.

비아파트 가구 결함(원본 APT_HSHLD_CO가 전부 0) 보정용: 단지 세대수를 행정동 폴리곤에 매핑해 동별 아파트 세대를 만든다.
"""
from fetch_seoul_opendata import RAW_DIR, fetch_seoul_service

if __name__ == "__main__":
    df = fetch_seoul_service("OpenAptInfo", max_rows=10000)
    out = RAW_DIR / "seoul_apt_complex_info.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"{len(df):,}단지 / 세대 합 {df['TNOHSH'].astype(float).sum():,.0f} -> {out}")
