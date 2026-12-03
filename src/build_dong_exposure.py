"""행정동(2026 경계 427개)별 사람·경제 노출 피처 (폭염·침수 취약) 수집·가공 스크립트.

수집일: 2026-11-29
출처:
  (1) 서울시 행정동별 10개 관심집단 수 (OA-22266, 2025.12월 xlsx, 키 불필요)
      https://data.seoul.go.kr/dataList/OA-22266/F/1/datasetView.do
      다운로드: POST https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do (infId=OA-22266, seq=30, infSeq=1)
  (2) 행정동 단위 서울 생활인구(내국인) 2025년 8월 (OA-14991, LOCAL_PEOPLE_DONG_202508.zip, 58.6MB)
      https://data.seoul.go.kr/dataList/OA-14991/S/1/datasetView.do (infId=OA-14991, seq=2508, infSeq=3)
  (3) 서울시 상권분석서비스 행정동 추정매출(VwsmAdstrdSelngW)·점포(VwsmAdstrdStorW), 2026년 2분기(20262, 최신)
      http://openapi.seoul.go.kr:8088/{KEY}/json/{SERVICE}/{start}/{end}/{STDR_YYQU_CD}
  (4) 서울통계(stat.eseoul.go.kr, KOSIS 엔진) 2025년
      - 독거노인 현황(성별/동별) DT_201004_F030011
      - 국민기초생활보장 수급자(2020 이후) DT_201004_O110034_2020 (기본 선택이 구 단위라 classDivSelect로 동 항목을 펼침)
      https://stat.eseoul.go.kr/statHtml/statHtml.do?orgId=201&tblId={TBL}&conn_path=I2
원본 저장: data/raw/seoul_dong_exposure/ (있으면 다시 받지 않음, 덮어쓰기 안 함)
산출물:   data/processed/dong_exposure_features.csv (427행, code=8자리 행정동코드)
          data/processed/dong_exposure_mapping_log.csv (원천별 이름·코드 → 2026 code 매핑 내역)

경계 차이 처리: 원천 자료는 2025년 경계라 2026 경계와 다른 동이 있다.
  - 일원2동 → 개포3동 (명칭 변경, 1:1)
  - 상일동 → 상일제1동·상일제2동, 용신동 → 신설동·용두동, 오류2동 → 오류2동·항동 (분동)
    분동은 원천 값을 2026 Q2 상주인구 비율(없으면 면적 비율)로 나눈다.
  - 강북구 번1~3동·수유1~3동은 코드만 바뀜 → 이름으로 매칭.
"""
import io
import json
import re
import html
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/seoul_dong_exposure"
OUT = ROOT / "data/processed/dong_exposure_features.csv"
LOG = ROOT / "data/processed/dong_exposure_mapping_log.csv"
GEO = ROOT / "data/processed/seoul_dong_geo_2026.json"
REPOP = ROOT / "data/raw/seoul_dong/seoul_dong_resident_pop.csv"
NIO = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"
STAT = "https://stat.eseoul.go.kr"
QUARTER = "20262"
# 2025년 생활인구에만 있는 옛 행정동코드 → 동명 (2026 경계에서 코드 변경·분동·명칭변경된 동).
# 강북구 6개 동은 2026년 코드만 재부여(옛 코드 순서 그대로 대응), 나머지는 RENAME/SPLIT 대상.
OLD_CODES = {"11305590": "번1동", "11305600": "번2동", "11305606": "번3동", "11305610": "수유1동",
             "11305620": "수유2동", "11305630": "수유3동", "11230536": "용신동", "11680740": "일원2동",
             "11740520": "상일동"}

RENAME = {("강남구", "일원2동"): "개포3동"}
SPLIT = {("강동구", "상일동"): ["상일제1동", "상일제2동"],
         ("동대문구", "용신동"): ["신설동", "용두동"],
         ("구로구", "오류2동"): ["오류2동", "항동"]}


# ---------------------------------------------------------------- 다운로드
def fetch_nio(inf_id, seq, inf_seq, path):
    if path.exists():
        return
    r = requests.post(NIO, data={"infId": inf_id, "seq": seq, "infSeq": inf_seq}, timeout=900)
    r.raise_for_status()
    assert len(r.content) > 10000, f"{inf_id} 다운로드 실패"
    path.write_bytes(r.content)


def fetch_seoul_api(service, path):
    if path.exists():
        return
    key = dotenv_values(ROOT / ".env")["SEOUL_OPENDATA_API_KEY"].strip()
    rows, start = [], 1
    while True:
        url = f"http://openapi.seoul.go.kr:8088/{key}/json/{service}/{start}/{start + 999}/{QUARTER}"
        body = requests.get(url, timeout=60).json()[service]
        rows += body["row"]
        total = body["list_total_count"]
        start += 1000
        if start > total:
            break
    assert len(rows) == total, (service, len(rows), total)
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")


def fetch_stat(tbl, path, expand_gu=False):
    """서울통계 통계표를 기본 조회조건(최신 연도, 전체 항목)으로 CSV 저장. 브라우저의 fn_searchCond()를 재현."""
    if path.exists():
        return
    s = requests.Session()
    ref = f"{STAT}/statHtml/statHtml.do?orgId=201&tblId={tbl}&conn_path=I2"
    t = s.get(ref, timeout=60).text
    s.headers.update({"Referer": ref, "X-Requested-With": "XMLHttpRequest", "User-Agent": "Mozilla/5.0"})
    a = t.rfind("<form", 0, t.find('id="ParamInfo"'))
    form = t[a:t.find("</form>", a)]
    d = {}
    for m in re.finditer(r"<input[^>]*>", form):
        at = dict(re.findall(r'(\w+)="([^"]*)"', m.group(0)))
        if at.get("name") and at.get("type", "text") == "hidden":
            d.setdefault(at["name"], html.unescape(at.get("value", "")))
    prd = "".join(f"{p},{v},@" for p, v in re.findall(r'name="timeChk(\w+)"[^>]*value="(\w+)"[^>]*checked', t))
    cls = re.findall(r'defaultTempClass\.push\("(\w+)\^\d+#(\w+)"\)', t)
    objs = list(dict.fromkeys(o for o, _ in cls))
    sn = {o: i + 1 for i, o in enumerate(objs)}
    if expand_gu:  # 기본 선택이 구 단위뿐인 표: 첫 분류(지역)의 구 항목 아래 동 항목을 펼친다
        o = objs[0]
        for gid in [c for oo, c in cls if oo == o and len(c) == 6]:
            r = s.post(f"{STAT}/statHtml/classDivSelect.do", timeout=60, data=dict(
                itmId=gid, lvl=2, objVarId=o, searchCondition="J", orgId="201", tblId=tbl,
                dataOpt="ko", language="ko", dbUser=d["dbUser"])).json()
            cls += [(o, x["itmId"]) for x in r["result"]]
    cls = list(dict.fromkeys(cls))
    fl = [{"targetId": "PRD", "targetValue": "", "prdValue": prd}]
    fl += [{"targetId": "ITM_ID", "targetValue": v, "prdValue": ""}
           for v in dict.fromkeys(re.findall(r'name="itemChkLi" type="checkbox" value="(\w+)"', t))]
    fl += [{"targetId": f"OV_L{sn[o]}_ID", "targetValue": c, "prdValue": ""} for o, c in cls]
    n = int(np.prod([sum(1 for oo, _ in cls if oo == o) for o in objs]))
    ca = [{"objVarId": o, "ovlSn": str(sn[o])} for o in objs]
    d.update(rowAxis=",".join(re.findall(r'defaultRowList\.push\("(\w+)"\)', t)),
             colAxis=",".join(re.findall(r'defaultColList\.push\("(\w+)"\)', t)),
             isFirst="N", classAllArr=json.dumps(ca), classSet=json.dumps([{**c, "visible": "true"} for c in ca]),
             itemMultiply=str(n), reqCellCnt=str(n), selectAllFlag="N", tableType="default",
             enableLevelExpr="Y", prdSort="desc", fieldList=json.dumps(fl, ensure_ascii=False),
             view="csv", viewSubKind="2_3", viewKind="2", smblYn="N")
    d["file"] = s.post(f"{STAT}/statHtml/downGrid.do", data=d, timeout=180).json()["file"]
    c = s.post(f"{STAT}/statHtml/downNormal.do", data=d, timeout=180).content
    assert c.decode("utf-8-sig").count("\n") > 300, f"{tbl} 동 단위 행이 부족"
    path.write_bytes(c)


# ---------------------------------------------------------------- 2026 code 매핑
# 원천 표기 차이(오타·'제' 생략) 보정
ALIAS = {"정능1동": "정릉1동", "정능2동": "정릉2동", "정능3동": "정릉3동", "정능4동": "정릉4동",
         "상일1동": "상일제1동", "상일2동": "상일제2동"}


def norm(s):
    s = re.sub(r"\s+", "", str(s)).replace("·", ".").replace("ㆍ", ".")
    return ALIAS.get(s, s)


def to_2026(src, geo, weights, source):
    """src: columns gu, name + 값 컬럼. 이름(구+동)으로 2026 code에 매핑, 분동은 가중 분배. (df, log) 반환."""
    key = {(g, norm(n)): c for g, n, c in zip(geo.gu_name, geo.name, geo.code)}
    vals = [c for c in src.columns if c not in ("gu", "name")]
    have = {(g, norm(n)) for g, n in zip(src.gu, src.name)}
    out, log = [], []
    for row in src.itertuples(index=False):
        g, n = row.gu, row.name
        targets, method = None, "name"
        if (g, n) in RENAME:
            targets, method = [RENAME[(g, n)]], "rename"
        elif (g, n) in SPLIT and not any((g, norm(t)) in have for t in SPLIT[(g, n)] if t != n):
            targets, method = SPLIT[(g, n)], "split"
        else:
            targets = [n]
        codes = [key.get((g, norm(t))) for t in targets]
        if None in codes:
            log.append((source, g, n, None, "unmatched"))
            continue
        w = np.array([weights[c] for c in codes], float)
        w = w / w.sum()
        for c, wi in zip(codes, w):
            out.append({"code": c, **{v: getattr(row, v) * wi for v in vals}})
            log.append((source, g, n, c, method if method != "split" else f"split({wi:.3f})"))
    df = pd.DataFrame(out).groupby("code", as_index=False).sum()
    return df, log


def split_weights(geo):
    """분동 분배 가중치: 2026 Q2 상주인구, 없으면 면적(㎢)."""
    rp = pd.read_csv(REPOP, encoding="utf-8-sig", dtype={"ADSTRD_CD": str, "STDR_YYQU_CD": str})
    rp = rp[rp.STDR_YYQU_CD == rp.STDR_YYQU_CD.max()].set_index("ADSTRD_CD").TOT_REPOP_CO
    area = geo.to_crs(5179).set_index("code").area / 1e6
    w = {}
    for (g, parent), kids in SPLIT.items():
        cs = geo[(geo.gu_name == g) & geo.name.isin(kids)].code.tolist()
        use_pop = all(c in rp.index and rp[c] > 0 for c in cs)
        for c in cs:
            w[c] = rp[c] if use_pop else area[c]
    return {c: w.get(c, 1.0) for c in geo.code}


# ---------------------------------------------------------------- 원천별 가공
def load_groups():
    d = pd.read_excel(RAW / "groups_202512.xlsx")
    old = d[d["연령대"] >= 65]
    agg = old.groupby(["자치구", "행정동명"]).agg(
        pop65_groups=("총인구", "sum"),
        elderly65_single=("1인가구수", "sum"),
        elderly65_isolated=("외출-커뮤니케이션이 모두 적은 집단(전체)", "sum")).reset_index()
    return agg.rename(columns={"자치구": "gu", "행정동명": "name"})


def code_names(geo):
    """옛 코드 → (구, 동명): 상주인구·점포 원본의 ADSTRD_CD_NM으로 만든다."""
    m = {}
    for p in [REPOP, RAW / f"vwsm_adstrd_stor_{QUARTER}.csv"]:
        x = pd.read_csv(p, encoding="utf-8-sig", dtype={"ADSTRD_CD": str})
        m.update(dict(zip(x.ADSTRD_CD, x.ADSTRD_CD_NM)))
    m.update(OLD_CODES)
    gu = dict(zip(geo.code.str[:5], geo.gu_name))
    return lambda c: (gu[c[:5]], m[c])


def load_livpop(cn):
    z = zipfile.ZipFile(RAW / "LOCAL_PEOPLE_DONG_202508.zip")
    d = pd.read_csv(z.open(z.namelist()[0]), encoding="utf-8-sig", index_col=False,
                    dtype={"기준일ID": str, "시간대구분": str, "행정동코드": str})
    day = pd.to_datetime(d["기준일ID"])
    # 평일(월~금) 중 광복절(8/15, 금) 제외, 14·15·16시 = 14~17시
    sel = (day.dt.day_of_week < 5) & (d["기준일ID"] != "20250815") & d["시간대구분"].isin(["14", "15", "16"])
    d = d[sel]
    old_cols = [c for c in d.columns if re.search(r"(65세부터69세|70세이상)", c)]
    d = d.assign(livpop65=d[old_cols].sum(axis=1))
    agg = d.groupby("행정동코드").agg(livpop_wkday_1417=("총생활인구수", "mean"),
                                    livpop65_wkday_1417=("livpop65", "mean")).reset_index()
    print(f"생활인구: 평일 {day[sel].dt.date.nunique()}일 × 3시간, 동 {len(agg)}개")
    names = agg["행정동코드"].map(cn)
    return agg.assign(gu=names.str[0], name=names.str[1]).drop(columns="행정동코드")


def load_commerce(cn):
    st = pd.read_csv(RAW / f"vwsm_adstrd_stor_{QUARTER}.csv", encoding="utf-8-sig", dtype={"ADSTRD_CD": str})
    se = pd.read_csv(RAW / f"vwsm_adstrd_selng_{QUARTER}.csv", encoding="utf-8-sig", dtype={"ADSTRD_CD": str})
    cat = st.SVC_INDUTY_CD.str[:3]  # CS1 외식, CS2 서비스, CS3 소매
    st = st.assign(food=np.where(cat == "CS1", st.SIMILR_INDUTY_STOR_CO, 0),
                   retail=np.where(cat == "CS3", st.SIMILR_INDUTY_STOR_CO, 0))
    a = st.groupby("ADSTRD_CD").agg(stores_total=("SIMILR_INDUTY_STOR_CO", "sum"),
                                    stores_food=("food", "sum"), stores_retail=("retail", "sum"))
    b = se.groupby("ADSTRD_CD").agg(sales_quarter_krw=("THSMON_SELNG_AMT", "sum"))
    agg = a.join(b, how="outer").fillna(0).reset_index()
    names = agg.ADSTRD_CD.map(cn)
    return agg.assign(gu=names.str[0], name=names.str[1]).drop(columns="ADSTRD_CD")


def read_stat_csv(path, n_head):
    t = path.read_bytes().decode("utf-8-sig")
    d = pd.read_csv(io.StringIO(t), header=None, skiprows=n_head, dtype=str)
    return d


def load_solitary():
    d = read_stat_csv(RAW / "stat_DT_201004_F030011_2025.csv", 5)  # 시도, 구, 동, 계/남/여 × (소계, 수급권자, 저소득, 일반)
    d = d[(d[1] != "소계") & (d[2] != "소계")]
    num = lambda s: pd.to_numeric(s.replace("-", "0"), errors="coerce")
    return pd.DataFrame({"gu": d[1], "name": d[2], "solitary_elderly": num(d[3]),
                         "solitary_elderly_recipient": num(d[6])})


def load_basic():
    d = read_stat_csv(RAW / "stat_DT_201004_O110034_2020_2025.csv", 4)  # 구, 동, 총수급 가구/시설/인원...
    # '기타'(동 미배정) 행은 동에 귀속할 수 없어 제외
    d = d[(d[1] != "소계") & (d[1] != "기타") & ~d[0].isin(["합계", "본청"])]
    num = lambda s: pd.to_numeric(s.replace("-", "0"), errors="coerce")
    return pd.DataFrame({"gu": d[0], "name": d[1], "basic_recipient_hh": num(d[2]),
                         "basic_recipient_persons": num(d[4])})


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    fetch_nio("OA-22266", 30, 1, RAW / "groups_202512.xlsx")
    fetch_nio("OA-14991", 2508, 3, RAW / "LOCAL_PEOPLE_DONG_202508.zip")
    fetch_seoul_api("VwsmAdstrdStorW", RAW / f"vwsm_adstrd_stor_{QUARTER}.csv")
    fetch_seoul_api("VwsmAdstrdSelngW", RAW / f"vwsm_adstrd_selng_{QUARTER}.csv")
    fetch_stat("DT_201004_F030011", RAW / "stat_DT_201004_F030011_2025.csv")
    fetch_stat("DT_201004_O110034_2020", RAW / "stat_DT_201004_O110034_2020_2025.csv", expand_gu=True)

    geo = gpd.read_file(GEO)
    geo["code"] = geo.code.astype(str)
    w = split_weights(geo)
    cn = code_names(geo)
    res = geo[["code", "gu_name", "name"]].copy()
    logs = []
    for source, src in [("groups_202512", load_groups()), ("livpop_202508", load_livpop(cn)),
                        ("commerce_" + QUARTER, load_commerce(cn)), ("solitary_2025", load_solitary()),
                        ("basic_2025", load_basic())]:
        df, log = to_2026(src, geo, w, source)
        logs += log
        res = res.merge(df, on="code", how="left")
        miss = len(geo) - df.code.nunique()
        bad = [f"{g} {n}" for s, g, n, c, m in log if m == "unmatched"]
        print(f"[{source}] 원천 {len(src)}행 → 2026 동 {df.code.nunique()}/427 (비어 있는 동 {miss}), 매핑 실패 {len(bad)}: {bad}")

    # 파생 비율
    res["elderly65_isolated_rate"] = res.elderly65_isolated / res.pop65_groups
    res["livpop65_share"] = res.livpop65_wkday_1417 / res.livpop_wkday_1417
    res["sales_per_store_krw"] = res.sales_quarter_krw / res.stores_total.replace(0, np.nan)
    # 상권 자료에 아예 없는 동은 점포·매출 0이 의미 있는 값(상권 미집계 = 점포 없음으로 간주)
    for c in ["stores_total", "stores_food", "stores_retail", "sales_quarter_krw"]:
        res[c] = res[c].fillna(0)
    assert len(res) == 427 and res.code.is_unique
    res.round(3).to_csv(OUT, index=False, encoding="utf-8-sig")
    pd.DataFrame(logs, columns=["source", "src_gu", "src_name", "code", "method"]).to_csv(
        LOG, index=False, encoding="utf-8-sig")
    print(f"saved {OUT} {res.shape}")


if __name__ == "__main__":
    main()
