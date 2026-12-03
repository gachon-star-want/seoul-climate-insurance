"""서울시 침수흔적도(2010~2025년 ZIP 내 Shapefile) 통합 파싱 스크립트."""

from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FLOOD_DIR = ROOT / "data" / "raw" / "flood"
PROC_DIR = ROOT / "data" / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)


def extract_zip_cp949(zip_path: Path, dest_dir: Path) -> list[Path]:
    """한글 파일명 인코딩(CP949/UTF-8) 깨짐을 방지하며 ZIP을 해제하고 .shp 목록을 반환한다."""
    shps: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename
            try:
                decoded = raw_name.encode("cp437").decode("cp949")
            except Exception:
                decoded = raw_name
            out_path = dest_dir / Path(decoded).name
            out_path.write_bytes(zf.read(info))
            if out_path.suffix.lower() == ".shp":
                shps.append(out_path)
    return shps


def read_shp_safe(shp_path: Path) -> gpd.GeoDataFrame:
    """CP949/UTF-8 인코딩을 자동 감지해 Shapefile을 읽는다."""
    for enc in ("cp949", "utf-8", "euc-kr"):
        try:
            return gpd.read_file(shp_path, encoding=enc)
        except Exception:
            continue
    return gpd.read_file(shp_path)


def main() -> None:
    zip_files = sorted(FLOOD_DIR.glob("*.zip"))
    records: list[pd.DataFrame] = []

    for zp in zip_files:
        m = re.search(r"(20\d{2})", zp.name)
        file_year = int(m.group(1)) if m else None
        with tempfile.TemporaryDirectory() as tmp:
            shps = extract_zip_cp949(zp, Path(tmp))
            for shp in shps:
                gdf = read_shp_safe(shp)
                if gdf.empty:
                    continue
                # 좌표계 통일 (면적 계산용 EPSG:5179 -> 위경도 중심점 EPSG:4326)
                if gdf.crs is None:
                    gdf = gdf.set_crs("EPSG:5186", allow_override=True)
                try:
                    gdf_5179 = gdf.to_crs("EPSG:5179")
                    calc_area = gdf_5179.geometry.area
                    cent_4326 = gdf_5179.geometry.centroid.to_crs("EPSG:4326")
                    lon = cent_4326.x
                    lat = cent_4326.y
                except Exception:
                    calc_area = pd.Series([None] * len(gdf))
                    lon = pd.Series([None] * len(gdf))
                    lat = pd.Series([None] * len(gdf))

                df = pd.DataFrame(gdf.drop(columns="geometry"))
                df.columns = [str(c).strip() for c in df.columns]
                df["source_zip"] = zp.name
                df["source_shp"] = shp.name
                df["file_year"] = file_year
                df["geom_area_m2"] = calc_area.values
                df["centroid_lon"] = lon.values
                df["centroid_lat"] = lat.values
                records.append(df)
                print(f"  -> {file_year}년 ({shp.name}): {len(df):,}개 폴리곤, 컬럼={list(df.columns[:8])}")

    if not records:
        print("[!] 파싱된 침수흔적도 폴리곤이 없습니다.")
        return

    merged = pd.concat(records, ignore_index=True)
    out_path = PROC_DIR / "seoul_flood_traces_raw_2010_2025.csv"
    merged.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n[완료] 2010~2025년 침수흔적도 총 {len(merged):,}개 폴리곤 저장 -> {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
