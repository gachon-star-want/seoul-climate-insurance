"""실제 피해 원장(자연재해 피해·풍수해보험·온열질환) 수집 스크립트.

출처 (수집일 2026-11-29):
  a) 서울통계 '자연재해 발생 및 피해 현황' (orgId=201, tblId=DT_201004_O160036, NDMS 피해상황 총괄표 기준)
     https://stat.eseoul.go.kr/statHtml/statHtml.do?orgId=201&tblId=DT_201004_O160036&conn_path=I2
     Open API가 없어 statHtml 내부 호출(/statHtml/html.do POST)을 재현해 2010~2024 × 25개 구 전체 표를 받는다.
  b) 행정안전부_풍수해지진재해보험 가입 현황 (data.go.kr 15052708), 보험금 지급 현황 (data.go.kr 15052707)
     https://www.data.go.kr/data/15052708/fileData.do , https://www.data.go.kr/data/15052707/fileData.do
  c) 질병관리청_온열질환 감시 데이터 (data.go.kr 15149889, 개별 신고 단위)
     https://www.data.go.kr/data/15149889/fileData.do

산출물 (data/raw/disaster/):
  seoul_natural_disaster_DT_201004_O160036_html.json   statHtml 원본 응답
  seoul_natural_disaster_damage_gu_year.csv            tidy: gu_name, year, flooded_households, displaced, damage_krw_thousand, dead_missing, injured
  mois_flood_insurance_join.<ext> / mois_flood_insurance_claim.<ext>   원본 파일(ZIP/CSV)
  mois_flood_insurance_seoul_sido.csv                  서울 행만: kind(join/claim), year, 원본 컬럼
  kdca_heat_illness_surveillance.csv                   원본
  kdca_heat_illness_seoul.csv                          서울만(발생시도=서울특별시)

사용: .venv/bin/python src/fetch_disaster_damage.py   (기존 원본 파일이 있으면 다시 받지 않는다)
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "disaster"
OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
MAX_BYTES = 1_000_000_000  # 1GB 넘는 파일은 받지 않는다

# ---------------------------------------------------------------- a) 서울통계 statHtml
STAT_BASE = "https://stat.eseoul.go.kr/statHtml/"
TBL = "DT_201004_O160036"
B_CODES = ["001", "006", "002", "003", "004", "005", "001001", "001002",
           "004001", "004005", "004004", "004002", "004006", "004003"]  # 사망실종·부상·이재민·주택침수·피해액(세부)·침수면적
METRIC_MAP = {"사망및실종 (명)": "dead_missing", "부상 (명)": "injured", "이재민 (명)": "displaced",
              "주택침수세대 (세대)": "flooded_households", "피해액 (천원)": "damage_krw_thousand"}


def fetch_stat_html(years: range) -> dict:
    s = requests.Session()
    s.headers.update(UA)
    s.get(STAT_BASE + f"statHtml.do?orgId=201&tblId={TBL}&conn_path=I2", timeout=30)  # 세션 쿠키
    gus = ["001"] + [f"001{i:03d}" for i in range(1, 26)]  # 서울시 + 25개 구
    fl = [{"targetId": "PRD", "targetValue": "", "prdValue": "Y," + ",".join(map(str, years)) + ",@"},
          {"targetId": "ITM_ID", "targetValue": "T001", "prdValue": ""}]
    fl += [{"targetId": "OV_L1_ID", "targetValue": g, "prdValue": ""} for g in gus]
    fl += [{"targetId": "OV_L2_ID", "targetValue": b, "prdValue": ""} for b in B_CODES]
    n = str(len(gus) * len(B_CODES) * len(years))
    # 페이지 폼(#ParamInfo) 직렬화 결과 중 서버가 요구하는 필드만 재현
    form = dict(orgId="201", tblId=TBL, language="ko", fieldList=json.dumps(fl, separators=(",", ":")),
                colAxis="TIME,B", rowAxis="A", isFirst="N", contextPath="/statHtml", connPath="I2",
                statId="1993015", pubLog="0", viewKind="1", doAnal="N", dataOpt="ko", view="table",
                existStblCmmtKor="Y", existStblCmmtEng="N",
                classAllArr='[{"objVarId":"A","ovlSn":"1"},{"objVarId":"B","ovlSn":"2"}]',
                classSet='[{"objVarId":"A","ovlSn":"1","visible":"true"},{"objVarId":"B","ovlSn":"2","visible":"true"}]',
                selectAllFlag="N", periodStr="Y", itemMultiply=n, reqCellCnt=n, dbUser="NSI_IN_201.",
                usePivot="N", first_open="Y", tableType="default", dataOpt2="ko", enableLevelExpr="Y", prdSort="asc")
    r = s.post(STAT_BASE + "html.do", data=form, timeout=120)
    r.raise_for_status()
    j = r.json()
    if not j.get("result"):
        raise RuntimeError(f"statHtml 응답 오류: {j.get('errMsg')}")
    return j


def parse_stat_table(html: str) -> pd.DataFrame:
    df = pd.read_html(io.StringIO(html), thousands=",")[0]
    df = df[df.iloc[:, 1].notna()].copy()
    gu = df.iloc[:, 1].replace({"소계": "서울시 합계"})
    rows = []
    for col in df.columns[2:]:
        year, metric, sub = col
        if metric not in METRIC_MAP or sub != "소계":
            continue
        # '-' 는 피해 없음(0)으로 표기된 값
        vals = pd.to_numeric(df[col].replace("-", 0), errors="coerce")
        for g, v in zip(gu, vals):
            rows.append((g, int(year), METRIC_MAP[metric], v))
    tidy = pd.DataFrame(rows, columns=["gu_name", "year", "metric", "value"])
    tidy = tidy.pivot_table(index=["gu_name", "year"], columns="metric", values="value", aggfunc="first").reset_index()
    for c in METRIC_MAP.values():  # 해당 연도에 항목 자체가 없으면 0 (표에서 열이 생략됨 = 전 구 0)
        tidy[c] = tidy[c].fillna(0).astype("int64") if c in tidy else 0
    cols = ["gu_name", "year", "flooded_households", "displaced", "damage_krw_thousand", "dead_missing", "injured"]
    return tidy[cols].sort_values(["year", "gu_name"]).reset_index(drop=True)


# ---------------------------------------------------------------- b,c) data.go.kr 파일데이터
def download_datagokr(pk: str, detail_pk: str, stem: str) -> Path:
    existing = sorted(OUT.glob(stem + ".*"))
    if existing:
        return existing[0]
    s = requests.Session()
    s.headers.update(UA)
    meta = json.loads(s.get("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",
                            params=dict(publicDataPk=pk, publicDataDetailPk=detail_pk, atchFileId="",
                                        fileDetailSn="1", publicDataTyCode="PR0051"), timeout=30).text)
    if not meta.get("status"):
        raise RuntimeError(f"{pk} 다운로드 정보 조회 실패")
    r = s.get("https://www.data.go.kr/cmm/cmm/fileDownload.do",
              params=dict(atchFileId=meta["atchFileId"], fileDetailSn=meta["fileDetailSn"]), timeout=120, stream=True)
    r.raise_for_status()
    size = int(r.headers.get("Content-Length") or 0)
    if size > MAX_BYTES:
        raise RuntimeError(f"{pk} 파일이 1GB 초과({size}B) — 받지 않음")
    body = r.content
    ext = "zip" if body[:2] == b"PK" else "csv"
    path = OUT / f"{stem}.{ext}"
    path.write_bytes(body)
    return path


def read_csv_bytes(b: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(io.BytesIO(b), encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 인코딩 판별 실패")


def read_any(path: Path) -> list[tuple[str, pd.DataFrame]]:
    if path.suffix == ".csv":
        return [(path.name, read_csv_bytes(path.read_bytes()))]
    out = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            name = info.filename
            if not (info.flag_bits & 0x800):  # 비UTF8 파일명은 cp949로 복원 (유니코드 확장필드로 이미 복원된 경우는 그대로)
                try:
                    name = name.encode("cp437").decode("cp949", errors="replace")
                except UnicodeEncodeError:
                    pass
            if name.lower().endswith(".csv"):
                out.append((name, read_csv_bytes(z.read(info))))
    return out


def seoul_insurance(join_path: Path, claim_path: Path) -> pd.DataFrame:
    frames = []
    for kind, path in (("join", join_path), ("claim", claim_path)):
        for name, df in read_any(path):
            df.columns = [str(c).strip() for c in df.columns]
            sido_col = next(c for c in df.columns if "시도" in c)
            df = df[df[sido_col].astype(str).str.replace(" ", "").str.contains("서울")].copy()
            if "년도" not in df.columns:
                year = next((int(t) for t in __import__("re").findall(r"(20\d\d)", name)), None)
                df.insert(0, "년도", year)
            df.insert(0, "kind", kind)
            df.insert(1, "file", name)
            frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["년도"] = pd.to_numeric(out["년도"], errors="coerce").astype("Int64")
    return out.sort_values(["kind", "년도"]).reset_index(drop=True)


def main() -> None:
    # a) 자연재해 피해
    j = fetch_stat_html(range(2010, 2025))
    (OUT / "seoul_natural_disaster_DT_201004_O160036_html.json").write_text(json.dumps(j, ensure_ascii=False))
    dmg = parse_stat_table(j["result"][0])
    assert dmg["gu_name"].nunique() == 26 and dmg["year"].between(2010, 2024).all()
    tot = dmg[dmg.gu_name == "서울시 합계"].set_index("year")
    gu_sum = dmg[dmg.gu_name != "서울시 합계"].groupby("year")["flooded_households"].sum()
    assert (tot["flooded_households"] - gu_sum).abs().max() == 0, "구 합계와 서울시 합계 불일치"
    dmg.to_csv(OUT / "seoul_natural_disaster_damage_gu_year.csv", index=False, encoding="utf-8-sig")
    print("자연재해 피해", dmg.shape, "2022 주택침수", int(tot.loc[2022, "flooded_households"]))

    # b) 풍수해보험 (서울 시도 단위)
    jp = download_datagokr("15052708", "uddi:116cec1d-81d5-4057-bc1f-d2090d4cc137", "mois_flood_insurance_join")
    cp = download_datagokr("15052707", "uddi:ff5c8851-9829-4a2f-9a29-e32ce3400954", "mois_flood_insurance_claim")
    ins = seoul_insurance(jp, cp)
    ins.to_csv(OUT / "mois_flood_insurance_seoul_sido.csv", index=False, encoding="utf-8-sig")
    print("풍수해보험 서울", ins.shape, sorted(ins["년도"].dropna().unique().tolist()))

    # c) 온열질환 감시 개별 신고
    hp = download_datagokr("15149889", "uddi:e07385ab-590c-42bb-972d-cf2c9d24bc2e", "kdca_heat_illness_surveillance")
    heat = read_any(hp)[0][1]
    seoul = heat[heat["발생시도"].astype(str).str.contains("서울")].copy()
    seoul.to_csv(OUT / "kdca_heat_illness_seoul.csv", index=False, encoding="utf-8-sig")
    print("온열질환 전국", len(heat), "서울", len(seoul), "구 기재", int(seoul["발생시군구"].notna().sum()))


if __name__ == "__main__":
    main()
