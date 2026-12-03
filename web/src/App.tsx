import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, CloudRain, Cpu, Flame, Layers, ShieldCheck, Sliders } from "lucide-react";
import SeoulMap, { type DongLayerKey, type GuLayerKey, type MapMode } from "./components/SeoulMap";
import SimulatorPanel from "./components/SimulatorPanel";
import type { DongAIData, DongRecord, SeoulInsuranceData } from "./types";

export default function App() {
  const [data, setData] = useState<SeoulInsuranceData | null>(null);
  const [dongAI, setDongAI] = useState<DongAIData | null>(null);
  const [guGeo, setGuGeo] = useState<GeoJSON.FeatureCollection | null>(null);
  const [dongGeo, setDongGeo] = useState<GeoJSON.FeatureCollection | null>(null);

  const [activeTab, setActiveTab] = useState<"map" | "simulator" | "ai">("map");
  const [mapMode, setMapMode] = useState<MapMode>("gu");
  const [guLayer, setGuLayer] = useState<GuLayerKey>("composite_risk_score");
  const [dongLayer, setDongLayer] = useState<DongLayerKey>("ai_flood_risk_prob_pct");
  const [selectedGu, setSelectedGu] = useState<string>("서초구");
  const [selectedDong, setSelectedDong] = useState<DongRecord | null>(null);

  useEffect(() => {
    Promise.all([
      fetch("/data/seoul_climate_insurance.json").then((r) => r.json()),
      fetch("/data/seoul_dong_ai.json").then((r) => r.json()),
      fetch("/data/seoul_gu_geo.json").then((r) => r.json()),
      fetch("/data/seoul_dong_geo.json").then((r) => r.json()),
    ]).then(([ins, ai, gGeo, dGeo]) => {
      setData(ins);
      setDongAI(ai);
      setGuGeo(gGeo);
      setDongGeo(dGeo);
      if (ai?.top20_priority_dongs?.length) {
        setSelectedDong(ai.top20_priority_dongs[0]);
      }
    });
  }, []);

  const selectedGuRec = useMemo(
    () => data?.districts.find((d) => d.gu_name === selectedGu) ?? data?.districts[0] ?? null,
    [data, selectedGu]
  );

  if (!data || !dongAI) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        <div className="text-center space-y-2">
          <div className="text-lg font-bold">서울시 기후보험 시뮬레이터 로딩 중...</div>
          <div className="text-xs text-slate-500">기상청 10년 AWS · 침수흔적 43,112건 · 427개 행정동 AI 데이터 적재</div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-sky-400">
              <span className="px-2 py-0.5 rounded-full bg-sky-500/15 border border-sky-500/30">
                2026 가천대 스마트시티 데이터분석 경진대회
              </span>
              <span className="text-slate-500">From Smart City to AI City</span>
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-white mt-1">
              서울시 하이퍼로컬 복합 지수형 기후보험 시뮬레이터
            </h1>
          </div>
          <div className="flex items-center gap-2">
            {[
              { id: "map", label: "초국지 리스크 지도", icon: Layers },
              { id: "simulator", label: "B2G 보험료·예산 시뮬레이터", icon: Sliders },
              { id: "ai", label: "AI 잠재사각지대 & 25구 표", icon: Cpu },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as "map" | "simulator" | "ai")}
                  className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition ${
                    activeTab === t.id
                      ? "bg-sky-500 text-slate-950 shadow-lg shadow-sky-500/20"
                      : "bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-700"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* Headline KPI Strip */}
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>폭염(≥35℃) 종로 기준 사각지대</span>
              <Flame className="w-4 h-4 text-amber-400" />
            </div>
            <div className="text-2xl sm:text-3xl font-extrabold text-amber-400 mt-1">
              {data.headline_kpis.heat35_basis_risk_pct}%
            </div>
            <div className="text-xs text-slate-400 mt-1">
              {data.headline_kpis.heat35_missed_gu_days} / {data.headline_kpis.heat35_total_gu_days.toLocaleString()} 구-일 미지급 (서초 47%)
            </div>
          </div>

          <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>극한호우(≥80mm) 사각지대</span>
              <CloudRain className="w-4 h-4 text-sky-400" />
            </div>
            <div className="text-2xl sm:text-3xl font-extrabold text-sky-400 mt-1">
              {data.headline_kpis.rain80_basis_risk_pct}%
            </div>
            <div className="text-xs text-slate-400 mt-1">
              실제 침수 {data.flood_validation.total_polygons_2010_2025.toLocaleString()}폴리곤 분석 · {(() => { const t = [...data.districts].sort((x, y) => y.rain80_basis_risk_pct - x.rain80_basis_risk_pct)[0]; return `${t.gu_name.replace(/구$/, "")} ${t.rain80_basis_risk_pct}% 누락 최고`; })()}
            </div>
          </div>

          <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>복합 번들 위험자본(TVaR99) 절감</span>
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="text-2xl sm:text-3xl font-extrabold text-emerald-400 mt-1">
              -{data.actuarial.diversification_benefits.multi_peril_tvar_reduction_pct}%
            </div>
            <div className="text-xs text-slate-400 mt-1">
              폭염-침수 자연 헤지(r={data.actuarial.heat_vs_rain_annual_corr}) · 연 {data.actuarial.diversification_benefits.multi_peril_prem_saving_eok}억 절감
            </div>
          </div>

          <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>{dongAI.model_metrics.n_dongs}개 행정동 AI 침수예측</span>
              <Activity className="w-4 h-4 text-purple-400" />
            </div>
            <div className="text-2xl sm:text-3xl font-extrabold text-purple-400 mt-1">
              AUC {dongAI.model_metrics.cv_roc_auc_ensemble_group_by_gu}
            </div>
            <div className="text-xs text-slate-400 mt-1">
              잠재 침수 사각지대 {dongAI.model_metrics.latent_blindspot_count}개 동 사전 탐지
            </div>
          </div>
        </section>

        {/* TAB 1: Interactive Map */}
        {activeTab === "map" && (
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-8 space-y-3">
              {/* Map toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900/90 border border-slate-800 rounded-2xl p-3">
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setMapMode("gu")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold ${
                      mapMode === "gu" ? "bg-amber-400 text-slate-950" : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    25개 자치구 (AWS·보험료)
                  </button>
                  <button
                    onClick={() => setMapMode("dong")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold ${
                      mapMode === "dong" ? "bg-purple-400 text-slate-950" : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {dongAI.model_metrics.n_dongs}개 행정동 (AI)
                  </button>
                </div>

                {mapMode === "gu" ? (
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { id: "composite_risk_score", label: "복합 리스크" },
                      { id: "heat35_basis_risk_pct", label: "폭염 사각지대%" },
                      { id: "rain80_basis_risk_pct", label: "호우 사각지대%" },
                      { id: "tech_prem_pooled_eok", label: "적정 보험료(억)" },
                    ].map((l) => (
                      <button
                        key={l.id}
                        onClick={() => setGuLayer(l.id as GuLayerKey)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-semibold ${
                          guLayer === l.id ? "bg-slate-100 text-slate-950" : "bg-slate-950 text-slate-400 border border-slate-800"
                        }`}
                      >
                        {l.label}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex gap-1.5">
                    {[
                      { id: "ai_flood_risk_prob_pct", label: "AI 침수예측 확률(%)" },
                      { id: "heat_vuln_score", label: "폭염 취약(위성 열섬·독거노인)" },
                      { id: "dong_vuln_score", label: "행정동 종합 취약성" },
                    ].map((l) => (
                      <button
                        key={l.id}
                        onClick={() => setDongLayer(l.id as DongLayerKey)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-semibold ${
                          dongLayer === l.id ? "bg-slate-100 text-slate-950" : "bg-slate-950 text-slate-400 border border-slate-800"
                        }`}
                      >
                        {l.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <SeoulMap
                mode={mapMode}
                guLayer={guLayer}
                dongLayer={dongLayer}
                guGeo={guGeo}
                dongGeo={dongGeo}
                districts={data.districts}
                dongs={dongAI.dongs}
                selectedGu={selectedGu}
                selectedDongCode={selectedDong?.code ?? null}
                onSelectGu={setSelectedGu}
                onSelectDong={setSelectedDong}
              />
            </div>

            {/* Right Detail Card */}
            <div className="lg:col-span-4 rounded-2xl bg-slate-900/90 border border-slate-800 p-5 space-y-4">
              {mapMode === "gu" && selectedGuRec ? (
                <>
                  <div className="flex items-start justify-between">
                    <div>
                      <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/30">
                        {selectedGuRec.risk_cluster}
                      </span>
                      <h2 className="text-2xl font-extrabold text-white mt-1.5">{selectedGuRec.gu_name}</h2>
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-slate-400">복합 리스크</div>
                      <div className="text-2xl font-extrabold text-amber-300">{selectedGuRec.composite_risk_score}점</div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">폭염(≥35℃) 사각지대</div>
                      <div className="text-lg font-bold text-amber-400 mt-0.5">{selectedGuRec.heat35_basis_risk_pct}%</div>
                      <div className="text-[11px] text-slate-500">{selectedGuRec.heat35_missed} / {selectedGuRec.heat35_days}일 누락</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">호우(≥80mm) 사각지대</div>
                      <div className="text-lg font-bold text-sky-400 mt-0.5">{selectedGuRec.rain80_basis_risk_pct}%</div>
                      <div className="text-[11px] text-slate-500">{selectedGuRec.rain80_missed} / {selectedGuRec.rain80_days}일 누락</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">실제 침수흔적(2010~25)</div>
                      <div className="text-lg font-bold text-teal-400 mt-0.5">{selectedGuRec.flood_polygons_2010_2025.toLocaleString()}건</div>
                      <div className="text-[11px] text-slate-500">1시간 최다 {selectedGuRec.summer_rn1hr_max_10yr}mm</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">60세+ 고령 / 취약가구</div>
                      <div className="text-lg font-bold text-white mt-0.5">{(selectedGuRec.senior_60_pop / 10000).toFixed(1)}만명</div>
                      <div className="text-[11px] text-slate-500">냉방지원 {selectedGuRec.vuln_cooling_households.toLocaleString()}가구</div>
                    </div>
                  </div>

                  <div className="rounded-xl bg-gradient-to-br from-slate-950 to-slate-900 border border-sky-500/30 p-4 space-y-2">
                    <div className="text-xs font-bold text-sky-300">B2G 상향식 맞춤형 보험 설계 (KOFR 3.111%)</div>
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-400">폭염 발동 한도 (연속2일 ≥35℃)</span>
                      <span className="font-bold text-white">{selectedGuRec.heat_limit_eok.toFixed(2)}억 원 / 회</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-400">호우 발동 한도 (80mm / 100mm↑)</span>
                      <span className="font-bold text-white">
                        {selectedGuRec.rain_tier1_limit_eok.toFixed(2)}억 / {selectedGuRec.rain_tier2_limit_eok.toFixed(2)}억
                      </span>
                    </div>
                    <div className="pt-2 border-t border-slate-800 flex justify-between items-baseline">
                      <span className="text-xs text-slate-300 font-semibold">서울 통합 Pool 배분 연 보험료</span>
                      <span className="text-xl font-extrabold text-emerald-400">{selectedGuRec.tech_prem_pooled_eok.toFixed(2)}억 원</span>
                    </div>
                  </div>
                </>
              ) : selectedDong ? (
                <>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-purple-300">{selectedDong.gu_name}</span>
                      {selectedDong.is_latent_flood_blindspot && (
                        <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                          AI 탐지 잠재 사각지대
                        </span>
                      )}
                    </div>
                    <h2 className="text-2xl font-extrabold text-white mt-1">{selectedDong.name}</h2>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">AI 침수위험 확률</div>
                      <div className="text-xl font-extrabold text-purple-400 mt-0.5">{selectedDong.ai_flood_risk_prob_pct}%</div>
                      <div className="text-[11px] text-slate-500">구 단위 CV AUC {dongAI.model_metrics.cv_roc_auc_ensemble_group_by_gu}</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">행정동 취약 점수</div>
                      <div className="text-xl font-extrabold text-amber-400 mt-0.5">{selectedDong.dong_vuln_score}점</div>
                      <div className="text-[11px] text-slate-500">{dongAI.model_metrics.n_dongs}개 동 기준</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">60세+ 고령인구</div>
                      <div className="text-lg font-bold text-white mt-0.5">{selectedDong.AGRDE_60_ABOVE_REPOP_CO.toLocaleString()}명</div>
                      <div className="text-[11px] text-slate-500">비율 {selectedDong.senior_ratio_pct}%</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">비아파트 가구</div>
                      <div className="text-lg font-bold text-white mt-0.5">{selectedDong.NON_APT_HSHLD_CO.toLocaleString()}가구</div>
                      <div className="text-[11px] text-slate-500">과거 침수 {selectedDong.flood_count_all}건</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">위성 여름 열섬</div>
                      <div className="text-lg font-bold text-orange-400 mt-0.5">{selectedDong.lst_anomaly_c > 0 ? "+" : ""}{selectedDong.lst_anomaly_c}℃</div>
                      <div className="text-[11px] text-slate-500">독거노인 {selectedDong.solitary_elderly.toLocaleString()}명</div>
                    </div>
                    <div className="rounded-xl bg-slate-950/70 p-3 border border-slate-800">
                      <div className="text-slate-400">동 배분 한도(1회)</div>
                      <div className="text-lg font-bold text-white mt-0.5">폭염 {(selectedDong.heat_alloc_eok * 10000).toFixed(0)}만</div>
                      <div className="text-[11px] text-slate-500">호우 Tier2 {(selectedDong.rain_t2_alloc_eok * 10000).toFixed(0)}만 원</div>
                    </div>
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    하늘색 테두리로 표시된 행정동은 과거 침수흔적은 10건 미만이지만, 비아파트·지형·침수예상도 조건상 자기 구를 보지 않은
                    AI 모델이 다음 극한호우 시 침수 위험이 높다고 경고한 <b>잠재 사각지대({dongAI.model_metrics.latent_blindspot_count}개 동)</b>입니다.
                  </p>
                </>
              ) : null}
            </div>
          </section>
        )}

        {/* TAB 2: B2G Simulator */}
        {activeTab === "simulator" && <SimulatorPanel data={data} />}

        {/* TAB 3: AI Blindspots + 25 Gu Master Table */}
        {activeTab === "ai" && (
          <section className="space-y-6">
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-5">
              <div className="flex items-center gap-2 mb-3">
                <AlertTriangle className="w-4 h-4 text-cyan-400" />
                <h3 className="text-base font-bold text-white">
                  AI 모델(ROC-AUC {dongAI.model_metrics.cv_roc_auc_ensemble_group_by_gu}) 탐지 '잠재 침수 사각지대' {dongAI.model_metrics.latent_blindspot_count}개 행정동
                </h3>
              </div>
              <p className="text-xs text-slate-400 mb-4">
                과거 침수흔적은 10건 미만이지만 비아파트·지형·침수예상도 조건이 침수다발동과 일치하는 행정동(AI 확률 상위 25%). 중랑구 쏠림은 침수흔적도 기록 공백(공식 주택침수 338세대 vs 흔적 36건) 때문으로 보이며, 현장 확인 대상입니다.
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-4">자치구</th>
                      <th className="py-2 pr-4">행정동</th>
                      <th className="py-2 pr-4">과거 침수(건)</th>
                      <th className="py-2 pr-4">AI 침수확률</th>
                      <th className="py-2 pr-4">비아파트 가구</th>
                      <th className="py-2 pr-4">60세+ 고령인구</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {dongAI.latent_flood_blindspots.slice(0, 10).map((d) => (
                      <tr key={d.code} className="hover:bg-slate-800/40">
                        <td className="py-2 pr-4 font-semibold text-slate-200">{d.gu_name}</td>
                        <td className="py-2 pr-4 font-bold text-cyan-300">{d.name}</td>
                        <td className="py-2 pr-4">{d.flood_count_all}건</td>
                        <td className="py-2 pr-4 font-bold text-purple-300">{d.ai_flood_risk_prob_pct}%</td>
                        <td className="py-2 pr-4">{d.NON_APT_HSHLD_CO.toLocaleString()}</td>
                        <td className="py-2 pr-4">{d.AGRDE_60_ABOVE_REPOP_CO.toLocaleString()}명</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-5">
              <h3 className="text-base font-bold text-white mb-3">서울시 25개 자치구 통합 마스터 테이블 (복합 리스크 순)</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">자치구</th>
                      <th className="py-2 pr-3">군집</th>
                      <th className="py-2 pr-3">복합점수</th>
                      <th className="py-2 pr-3">폭염 사각지대</th>
                      <th className="py-2 pr-3">호우 사각지대</th>
                      <th className="py-2 pr-3">침수흔적</th>
                      <th className="py-2 pr-3">폭염한도(억)</th>
                      <th className="py-2 pr-3">호우100한도(억)</th>
                      <th className="py-2 pr-3">적정 연 보험료</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {data.districts.map((g) => (
                      <tr key={g.gu_name} className="hover:bg-slate-800/40">
                        <td className="py-2 pr-3 font-bold text-white">{g.gu_name}</td>
                        <td className="py-2 pr-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                              g.risk_cluster === "복합 고위험"
                                ? "bg-rose-500/20 text-rose-300"
                                : g.risk_cluster === "폭염 집중"
                                  ? "bg-amber-500/20 text-amber-300"
                                  : g.risk_cluster === "침수 집중"
                                    ? "bg-sky-500/20 text-sky-300"
                                    : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            {g.risk_cluster}
                          </span>
                        </td>
                        <td className="py-2 pr-3 font-bold text-amber-300">{g.composite_risk_score}</td>
                        <td className="py-2 pr-3">{g.heat35_basis_risk_pct}%</td>
                        <td className="py-2 pr-3">{g.rain80_basis_risk_pct}%</td>
                        <td className="py-2 pr-3">{g.flood_polygons_2010_2025.toLocaleString()}건</td>
                        <td className="py-2 pr-3">{g.heat_limit_eok.toFixed(2)}억</td>
                        <td className="py-2 pr-3">{g.rain_tier2_limit_eok.toFixed(2)}억</td>
                        <td className="py-2 pr-3 font-bold text-emerald-400">{g.tech_prem_pooled_eok.toFixed(2)}억</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        )}

        <footer className="pt-4 border-t border-slate-800/80 text-[11px] text-slate-500 flex flex-wrap justify-between gap-2">
          <span>
            데이터 출처: 기상청 ASOS(108)·AWS 27개(2016~2025) · 공공데이터포털 서울시 침수흔적도(2010~2025, 43,112건) · 서울 열린데이터광장(S-DoT·2026 Q2 전수) · 한국예탁결제원 KOFR(3.111%)
          </span>
          <span>2026 가천대 스마트시티 데이터분석 경진대회</span>
        </footer>
      </main>
    </div>
  );
}
