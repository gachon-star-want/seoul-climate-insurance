"""최신 행정동 경계(vuski/admdongkor ver20261001)에서 서울 427개 동만 추려 분석·웹용 GeoJSON을 만든다.

기존 seoul_dong_geo.json(2013년, 동당 평균 8개 꼭짓점)은 너무 단순화돼 점·폴리곤 공간결합이 틀어져서 교체한다.
code = adm_cd2 앞 8자리 = 서울 열린데이터 상주인구 ADSTRD_CD와 같은 체계라 이름 대신 코드로 조인할 수 있다.
"""
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "geo" / "admdongkor" / "HangJeongDong_ver20261001.geojson"
OUT = ROOT / "data" / "processed" / "seoul_dong_geo_2026.json"

if __name__ == "__main__":
    g = gpd.read_file(SRC)
    g = g[g["sidonm"] == "서울특별시"].copy()
    g["code"] = g["adm_cd2"].astype(str).str[:8]
    g["name"] = g["adm_nm"].str.split().str[-1]
    g["gu_name"] = g["sggnm"]
    g["base_year"] = "2026"
    # 약 5m 허용오차 단순화: 웹 용량 축소용, 공간결합 정밀도에는 영향 미미
    g["geometry"] = g.geometry.simplify(0.00005, preserve_topology=True)
    g = g[["code", "name", "gu_name", "base_year", "geometry"]]
    g.to_file(OUT, driver="GeoJSON", COORDINATE_PRECISION=6)
    print(f"{len(g)}개 동 -> {OUT} ({OUT.stat().st_size/1e6:.2f}MB)")
