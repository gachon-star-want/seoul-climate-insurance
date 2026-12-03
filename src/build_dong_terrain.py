"""서울 427개 행정동(2026 경계)별 지형·침수 노출 피처를 만든다.

출처 (수집일 2026-11-29, 모두 키 불필요):
  1) Copernicus GLO-30 DEM (AWS S3 COG, 서울 bbox만 잘라 저장)
     https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N37_00_E12{6,7}_00_DEM/...
  2) 서울시 풍수해 침수예상도 OA-21172 (침수예상도.zip, SHP 6개 침수심 구간, EPSG:5186)
     https://data.seoul.go.kr/dataList/OA-21172/S/1/datasetView.do
  3) ESA WorldCover 2021 v200 10m (AWS S3 COG, 서울 bbox만 잘라 저장)
     https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36E126_Map.tif
  4) 서울시 빗물펌프장 OA-21179 (RAINPUMP.zip, 점 SHP, EPSG:5186)
     https://data.seoul.go.kr/dataList/OA-21179/S/1/datasetView.do
  5) OpenStreetMap Overpass API, waterway=river|stream (서울 bbox)
     https://overpass-api.de/api/interpreter
     (2026-11-29 Overpass 서버 502로 같은 날 07:42Z 스냅샷(더 넓은 bbox, 같은 쿼리)을 raw에 넣어 사용.
      파일이 있으면 재다운로드하지 않으므로 갱신하려면 osm_waterways_seoul.json을 지우고 실행)

원본 저장: data/raw/terrain/ (이미 있으면 다시 받지 않음)
산출물:   data/processed/dong_terrain_features.csv (427행, code=8자리 행정동코드)
실행:     .venv/bin/python src/build_dong_terrain.py
"""
import io
import json
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.features import rasterize
from rasterio.merge import merge
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rasterio.windows import from_bounds
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "terrain"
DONG = ROOT / "data" / "processed" / "seoul_dong_geo_2026.json"
OUT = ROOT / "data" / "processed" / "dong_terrain_features.csv"
BBOX = (126.75, 37.40, 127.20, 37.72)  # 서울 경계 + 여유 (lon_min, lat_min, lon_max, lat_max)
CRS_M = "EPSG:5186"  # 침수예상도·펌프장 좌표계, 면적·거리 계산도 여기서
DEM_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{t}/{t}.tif"
WC_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36E126_Map.tif"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]
SEOUL_FILE = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"


def crop_cog(urls, path):
    """COG에서 서울 bbox 창만 읽어 GeoTIFF로 저장 (전체 타일은 받지 않음)."""
    if path.exists():
        return
    srcs = [rasterio.open(u) for u in urls]
    arr, tr = merge(srcs, bounds=BBOX)
    prof = srcs[0].profile | dict(driver="GTiff", height=arr.shape[1], width=arr.shape[2], transform=tr, compress="deflate")
    prof.pop("blockxsize", None), prof.pop("blockysize", None), prof.pop("tiled", None)
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(arr)


def seoul_zip(inf_id, seq, inf_seq, path):
    """서울 열린데이터광장 파일 다운로드(페이지의 downloadFile 폼과 같은 POST)."""
    if path.exists():
        return
    r = requests.post(SEOUL_FILE, data={"infId": inf_id, "seq": seq, "infSeq": inf_seq}, timeout=120)
    r.raise_for_status()
    zipfile.ZipFile(io.BytesIO(r.content))  # zip이 아니면 여기서 실패 → 오류페이지 저장 방지
    path.write_bytes(r.content)


def fetch_osm(path):
    if path.exists():
        return
    s, w, n, e = BBOX[1], BBOX[0], BBOX[3], BBOX[2]
    q = f'[out:json][timeout:120];way["waterway"~"^(river|stream)$"]({s},{w},{n},{e});out geom;'
    for url in OVERPASS:  # 공용 서버가 자주 502라 미러 순차 시도
        try:
            r = requests.post(url, data={"data": q}, timeout=180, headers={"User-Agent": "smartcity-research-script"})
            r.raise_for_status()
            json.loads(r.text)
            path.write_text(r.text, encoding="utf-8")
            return
        except (requests.RequestException, ValueError) as e:
            print("overpass 실패", url, e)
    raise RuntimeError("Overpass 전 미러 실패")


def zone_stats(dong, src_arr, transform, shape, nodata=None):
    """동 id 래스터를 만들어 픽셀 → 동 매핑. (zone 배열, 유효마스크) 반환."""
    zones = rasterize(((g, i + 1) for i, g in enumerate(dong.geometry)), out_shape=shape,
                      transform=transform, fill=0, dtype="int32")
    valid = zones > 0
    if nodata is not None:
        valid &= src_arr != nodata
    return zones, valid


def dem_features(dong_m):
    """DEM을 EPSG:5186 30m 격자로 재투영 → 동별 평균·p10 고도, 20m 미만 비율, 평균경사."""
    with rasterio.open(RAW / "glo30_dem_seoul.tif") as src:
        tr, w, h = calculate_default_transform(src.crs, CRS_M, src.width, src.height, *src.bounds, resolution=30)
        dem = np.full((h, w), np.nan, dtype="float32")
        reproject(rasterio.band(src, 1), dem, dst_transform=tr, dst_crs=CRS_M, dst_nodata=np.nan,
                  resampling=Resampling.bilinear)
    gy, gx = np.gradient(dem, 30.0)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    zones, valid = zone_stats(dong_m, dem, tr, dem.shape)
    valid &= ~np.isnan(dem)
    df = pd.DataFrame({"z": zones[valid], "e": dem[valid], "s": slope[valid]})
    g = df.groupby("z")
    res = pd.DataFrame({
        "elev_mean_m": g.e.mean(), "elev_p10_m": g.e.quantile(0.10),
        "lowland_lt20m_ratio": g.e.apply(lambda x: (x < 20).mean()), "slope_mean_deg": g.s.mean(),
        "dem_n_pix": g.size(),
    })
    return res.reindex(range(1, len(dong_m) + 1))


def landcover_features(dong_ll):
    """WorldCover(EPSG:4326 10m)에서 동별 시가화(50)·녹지(10 tree+30 grass) 비율. 수면(80) 포함 전체 픽셀 대비."""
    with rasterio.open(RAW / "worldcover2021_seoul.tif") as src:
        lc = src.read(1)
        zones, valid = zone_stats(dong_ll, lc, src.transform, lc.shape, nodata=0)
    df = pd.DataFrame({"z": zones[valid], "c": lc[valid]})
    g = df.groupby("z").c
    res = pd.DataFrame({
        "builtup_ratio": g.apply(lambda c: (c == 50).mean()),
        "green_ratio": g.apply(lambda c: c.isin([10, 30]).mean()),
        "water_ratio": g.apply(lambda c: (c == 80).mean()),
    })
    return res.reindex(range(1, len(dong_ll) + 1))


def flood_features():
    """침수예상도 zip 안의 6개 구간 SHP를 그대로 읽는다(.prj 없음 → EPSG:5186 지정)."""
    zp = RAW / "seoul_flood_forecast_OA-21172.zip"
    layers = {}
    for n in sorted(zipfile.ZipFile(zp).namelist()):
        if n.endswith(".shp"):
            g = gpd.read_file(f"zip://{zp}!{n}", encoding="cp949").set_crs(CRS_M, allow_override=True)
            g["geometry"] = g.geometry.make_valid()  # 원본 1·2구간 폴리곤이 자기교차(invalid)
            layers[Path(n).stem] = g
    return layers


def area_ratio(dong_m, geom):
    inter = dong_m.geometry.intersection(geom).area
    return (inter / dong_m.geometry.area).to_numpy()


def nearest_km(points, geoms):
    tree_g = gpd.GeoSeries(geoms, crs=CRS_M)
    idx = tree_g.sindex.nearest(points, return_all=False)
    return points.iloc[idx[0]].distance(tree_g.iloc[idx[1]], align=False).to_numpy() / 1000


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    tiles = [f"Copernicus_DSM_COG_10_N37_00_E{e}_00_DEM" for e in (126, 127)]
    crop_cog([DEM_URL.format(t=t) for t in tiles], RAW / "glo30_dem_seoul.tif")
    crop_cog([WC_URL], RAW / "worldcover2021_seoul.tif")
    seoul_zip("OA-21172", "2", "3", RAW / "seoul_flood_forecast_OA-21172.zip")
    seoul_zip("OA-21179", "1", "2", RAW / "seoul_rainpump_OA-21179.zip")
    fetch_osm(RAW / "osm_waterways_seoul.json")

    dong_ll = gpd.read_file(DONG)
    dong_ll["code"] = dong_ll["code"].astype(str)
    assert len(dong_ll) == 427 and dong_ll.code.str.len().eq(8).all()
    dong_m = dong_ll.to_crs(CRS_M)
    cent = dong_m.geometry.centroid  # 동 중심 (거리 피처 기준)

    out = dong_ll[["code", "name", "gu_name"]].copy()
    dem = dem_features(dong_m)
    lc = landcover_features(dong_ll)
    for c in ["elev_mean_m", "elev_p10_m", "lowland_lt20m_ratio", "slope_mean_deg"]:
        out[c] = dem[c].to_numpy()
    for c in ["builtup_ratio", "green_ratio", "water_ratio"]:
        out[c] = lc[c].to_numpy()

    layers = flood_features()
    for name, g in layers.items():
        print(name, len(g), list(g.columns)[:6], f"{g.area.sum()/1e6:.2f}km2")
    # 구간 번호 → 침수심 하한(m). dbf LAYER(cp949) "침수심1_0", "침수심2_0_5M_1_0M미" … "침수심6_3_0M이상"
    lower = {1: 0.0, 2: 0.5, 3: 1.0, 4: 1.5, 5: 2.0, 6: 3.0}
    by_k = {int(n.rsplit("_", 1)[1]): g for n, g in layers.items()}
    u05 = pd.concat([by_k[k] for k in by_k if lower[k] >= 0.5]).union_all()
    u10 = pd.concat([by_k[k] for k in by_k if lower[k] >= 1.0]).union_all()
    uall = pd.concat(by_k.values()).union_all()
    out["flood_any_ratio"] = area_ratio(dong_m, uall)
    out["flood_ge05m_ratio"] = area_ratio(dong_m, u05)
    out["flood_ge1m_ratio"] = area_ratio(dong_m, u10)

    pz = zipfile.ZipFile(RAW / "seoul_rainpump_OA-21179.zip")
    shp = next(n for n in pz.namelist() if n.lower().endswith(".shp"))
    pumps = gpd.read_file(f"zip://{RAW / 'seoul_rainpump_OA-21179.zip'}!{shp}", encoding="cp949")
    pumps = pumps.set_crs(CRS_M, allow_override=True) if pumps.crs is None else pumps.to_crs(CRS_M)
    print("pumps", len(pumps), pumps.total_bounds.round(0))
    out["dist_rainpump_km"] = nearest_km(cent, pumps.geometry.to_list())
    out["n_rainpump_in_dong"] = gpd.sjoin(dong_m, pumps, predicate="contains").groupby(level=0).size() \
        .reindex(range(len(dong_m)), fill_value=0).to_numpy()

    osm = json.loads((RAW / "osm_waterways_seoul.json").read_text(encoding="utf-8"))
    ways = [(e["tags"].get("waterway"), LineString([(p["lon"], p["lat"]) for p in e["geometry"]]))
            for e in osm["elements"] if e["type"] == "way" and len(e.get("geometry", [])) >= 2]
    wg = gpd.GeoDataFrame({"kind": [k for k, _ in ways]}, geometry=[l for _, l in ways], crs="EPSG:4326").to_crs(CRS_M)
    print("osm ways", wg.kind.value_counts().to_dict())
    out["dist_river_km"] = nearest_km(cent, wg[wg.kind == "river"].geometry.to_list())
    out["dist_waterway_km"] = nearest_km(cent, wg.geometry.to_list())

    # 셀프체크: 427행·결측 없음·비율 0~1
    assert len(out) == 427 and out.code.is_unique
    num = out.columns[3:]
    assert out[num].notna().all().all(), out[num].isna().sum()
    ratio = [c for c in num if c.endswith("_ratio")]
    assert ((out[ratio] >= 0) & (out[ratio] <= 1.0001)).all().all()
    assert (out.flood_ge1m_ratio <= out.flood_ge05m_ratio + 1e-9).all()
    out.round(5).to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"{len(out)}행 -> {OUT}")


if __name__ == "__main__":
    main()
