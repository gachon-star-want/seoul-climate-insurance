"""
동별 여름 지표면온도(LST) 열섬 피처 생성.

출처
- Microsoft Planetary Computer STAC (키 불필요, 익명 SAS 토큰)
  https://planetarycomputer.microsoft.com/api/stac/v1  컬렉션 landsat-c2-l2
  (USGS Landsat 8/9 Collection 2 Level-2, ST_B10 / SR_B4 / SR_B5 / QA_PIXEL)
- SAS 토큰: https://planetarycomputer.microsoft.com/api/sas/v1/token/landsateuwest/landsat-c2
- 수집일: 2026-11-29

방법
- 서울 bbox, 2023~2025년 7~8월, 장면 운량 < SCENE_CC_MAX 인 L8/L9 후보 전부를 받아 서울만 crop.
  장면 운량은 185km 전체 기준이라, 실제 사용 여부는 서울 안 화소로 판정한다:
  · coverage = 서울 육지 중 장면이 덮는 비율 (path 115 는 서울 서쪽 끝만 걸쳐 대부분 탈락)
  · clear    = 덮인 육지 중 QA_PIXEL 맑은 화소 비율
  coverage >= MIN_COVER 이고 clear >= MIN_CLEAR 인 장면만 사용.
- LST(℃) = DN*0.00341802+149.0-273.15 (DN 0=fill 제외), SR = DN*0.0000275-0.2, NDVI=(nir-red)/(nir+red).
- QA_PIXEL 비트 0(fill)·1(dilated cloud)·2(cirrus)·3(cloud)·4(shadow)·5(snow)·7(water) 제외.
  물(한강) 제외는 열섬을 '육지 표면' 기준으로 보기 위함.
- 장면마다 구름에 가려진 동이 다르므로, 단순 '장면 평균 빼기'는 어떤 동이 맑았는지에 따라 편향된다.
  그래서 lst[s,d] = a[s] + h[d] 2원 고정효과를 교대평균으로 풀어 h[d](동 고유 열섬)를 구하고,
  h 를 427개 동 평균 0으로 중심화한 값이 lst_anomaly_c. 잔차 |r|>4℃ 관측(구름 가장자리 등)은 빼고 1회 재추정.
  완전 맑은 장면만 있으면 '장면 평균 빼기'와 동일하다.

산출물
- data/raw/landsat/<scene_id>_seoul.tif  (서울 crop, 밴드 lwir11, red, nir08, qa_pixel, uint16, 장면당 약 4MB)
- data/processed/dong_lst_features.csv  (427행, code 기준)
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.features import rasterize
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data/processed/seoul_dong_geo_2026.json"
RAW = ROOT / "data/raw/landsat"
OUT = ROOT / "data/processed/dong_lst_features.csv"

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token/landsateuwest/landsat-c2"  # 스토리지계정/컨테이너
BBOX = [126.76, 37.42, 127.19, 37.71]
SCENE_CC_MAX = 60
MIN_COVER = 0.9
MIN_CLEAR = 0.3
RESID_CUT = 4.0
MIN_PIX = 20  # 동별 맑은 화소(30m) 최소 개수 ≈ 1.8ha
BANDS = ["lwir11", "red", "nir08", "qa_pixel"]
QA_BAD = 1 | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5) | (1 << 7)
QA_WATER = 1 << 7


def search_scenes():
    body = {"collections": ["landsat-c2-l2"], "bbox": BBOX, "limit": 500,
            "datetime": "2023-07-01/2025-08-31",
            "query": {"eo:cloud_cover": {"lt": SCENE_CC_MAX},
                      "platform": {"in": ["landsat-8", "landsat-9"]}}}
    feats = requests.post(STAC, json=body, timeout=60).json()["features"]
    return sorted([f for f in feats if f["properties"]["datetime"][5:7] in ("07", "08")],
                  key=lambda f: f["id"])


def fetch_crop(feat, token):
    """서울 bbox만 window read 후 로컬 GeoTIFF로 저장(이미 있으면 재사용, 덮어쓰지 않음)."""
    path = RAW / f"{feat['id']}_seoul.tif"
    if path.exists():
        return path
    arrs = []
    for b in BANDS:
        with rasterio.open(f"{feat['assets'][b]['href']}?{token}") as src:
            win = from_bounds(*transform_bounds("EPSG:4326", src.crs, *BBOX), src.transform).round_offsets().round_lengths()
            arrs.append(src.read(1, window=win, boundless=True, fill_value=0))
            prof = dict(driver="GTiff", dtype="uint16", count=len(BANDS), crs=src.crs,
                        transform=src.window_transform(win), height=arrs[0].shape[0],
                        width=arrs[0].shape[1], compress="deflate")
    with rasterio.open(path, "w", **prof) as dst:
        for i, (a, b) in enumerate(zip(arrs, BANDS), 1):
            dst.write(a, i)
            dst.set_band_description(i, b)
    return path


def scene_stats(path, dong):
    """장면 하나의 (coverage, clear, 동별 LST 평균, 동별 NDVI 평균)."""
    n = len(dong)
    with rasterio.open(path) as src:
        st, red, nir = (src.read(i).astype("float64") for i in (1, 2, 3))
        qa = src.read(4)
        zone = rasterize(((geom, i + 1) for i, geom in enumerate(dong.to_crs(src.crs).geometry)),
                         out_shape=st.shape, transform=src.transform, fill=0, dtype="int32")
    land = (zone > 0) & ((qa & QA_WATER) == 0)
    covered = land & (st > 0) & (qa > 1)
    r, nr = red * 0.0000275 - 0.2, nir * 0.0000275 - 0.2
    # 반사율이 0 이하인 화소(구름 가장자리·대기보정 실패)는 NDVI가 [-1,1]을 벗어나고 LST도 오염되므로 제외
    valid = covered & ((qa & QA_BAD) == 0) & (r > 0) & (nr > 0)
    cover = covered.sum() / max(land.sum(), 1)
    clear = valid.sum() / max(covered.sum(), 1)

    lst = st * 0.00341802 + 149.0 - 273.15
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = (nr - r) / (nr + r)
    z = zone[valid]
    ok = np.isfinite(ndvi[valid])
    cnt = np.bincount(z, minlength=n + 1)[1:]
    lsum = np.bincount(z, weights=lst[valid], minlength=n + 1)[1:]
    ncnt = np.bincount(z[ok], minlength=n + 1)[1:]
    nsum = np.bincount(z[ok], weights=ndvi[valid][ok], minlength=n + 1)[1:]
    with np.errstate(invalid="ignore", divide="ignore"):
        return (cover, clear,
                np.where(cnt >= MIN_PIX, lsum / cnt, np.nan),
                np.where(ncnt >= MIN_PIX, nsum / ncnt, np.nan))


def two_way_fe(L, iters=200):
    """L[s,d] = a[s] + h[d] (결측 허용) 교대평균 해. h 는 동 평균 0."""
    h = np.zeros(L.shape[1])
    for _ in range(iters):
        a = np.nanmean(L - h, axis=1)
        h = np.nanmean(L - a[:, None], axis=0)
        h -= np.nanmean(h)
    a = np.nanmean(L - h, axis=1)
    return a, h


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    dong = gpd.read_file(GEO)
    dong["code"] = dong["code"].astype(str)
    token = requests.get(SAS, timeout=30).json()["token"]
    L, N, used = [], [], []
    for f in search_scenes():
        cover, clear, dl, dn = scene_stats(fetch_crop(f, token), dong)
        keep = cover >= MIN_COVER and clear >= MIN_CLEAR
        print(f"{f['id']} cc={f['properties']['eo:cloud_cover']:.1f} cover={cover:.2f} clear={clear:.2f} {'USE' if keep else '-'}")
        if keep:
            used.append(f["id"]); L.append(dl); N.append(dn)
    assert used, "사용 가능한 장면 없음"
    L, N = np.vstack(L), np.vstack(N)
    a, h = two_way_fe(L)
    # 구름 가장자리 미탐지(차가운 이상치) 제거: 잔차 |r|>RESID_CUT ℃ 관측을 빼고 1회 재추정
    out_mask = np.abs(L - a[:, None] - h) > RESID_CUT
    print(f"잔차 이상치 제거: {out_mask.sum()}/{np.isfinite(L).sum()} 관측")
    L = np.where(out_mask, np.nan, L)
    a, h = two_way_fe(L)
    resid = L - a[:, None] - h
    nsc = np.isfinite(L).sum(axis=0)

    out = pd.DataFrame({
        "code": dong["code"], "name": dong["name"], "gu_name": dong["gu_name"],
        "lst_anomaly_c": h.round(3),
        "lst_mean_c": (a.mean() + h).round(3),
        "lst_resid_sd_c": np.sqrt(np.nanmean(resid ** 2, axis=0)).round(3),
        "ndvi_mean": np.nanmean(N, axis=0).round(4),
        "n_scenes": nsc,
    })
    out["lst_anomaly_rank"] = out["lst_anomaly_c"].rank(ascending=False, method="min").astype("Int64")

    # 자체 점검: 427행·코드 유일·전 동 최소 1장면·완전맑은 장면과의 일관성
    assert len(out) == 427 and out["code"].is_unique and (nsc >= 1).all(), "동 커버 누락"
    best = np.argmax(np.isfinite(L).sum(axis=1))
    rho = pd.Series(L[best] - np.nanmean(L[best])).corr(pd.Series(h), method="spearman")
    print(f"사용 장면 {len(used)}개: {used}")
    print(f"가장 맑은 장면 {used[best]} 단독 이상값 vs 고정효과 h Spearman={rho:.3f}")
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"→ {OUT} ({len(out)}행)")


if __name__ == "__main__":
    main()
