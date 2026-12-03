# 서울시 폭염·침수 복합 기후리스크 기반 하이퍼로컬 지수형 기후보험

2026 가천대학교 스마트시티 데이터분석 경진대회 출품작.

- 웹 시뮬레이터: https://seoul-climate-insurance.wylee0806-repo.workers.dev
- 발표 자료: [`slides/seoul_climate_insurance_2026.pdf`](slides/seoul_climate_insurance_2026.pdf)

## 구성

| 폴더 | 내용 |
|---|---|
| `src/` | 수집·분석·차트·PPT 생성 코드 |
| `data/processed/` | 가공 데이터 (원본 `data/raw/`는 용량 때문에 제외, 출처는 `data/README.md`) |
| `outputs/` | 발표용 그림, 웹용 JSON |
| `web/` | Vite + React 시뮬레이터 (`main` push 시 Cloudflare Workers Builds로 자동 배포) |
| `slides/` | PPT·PDF·발표 대본 |

## 재현 순서

```bash
python src/analyze_climate_insurance.py
python src/analyze_dong_ai.py
python src/generate_charts.py
python src/build_ppt.py
```

API 키는 `.env`(커밋 안 됨)에 둔다.
