import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SeoulInsuranceData } from "../types";

interface SimulatorPanelProps {
  data: SeoulInsuranceData;
}

export default function SimulatorPanel({ data }: SimulatorPanelProps) {
  const [scope, setScope] = useState<"full25" | "top10" | "compound8">("full25");
  const [payoutScale, setPayoutScale] = useState<number>(1.0);
  const [climateStress, setClimateStress] = useState<number>(0); // 0=기준, 0.5=중간, 1=악화(+1℃/+15%)
  const [kofrRate, setKofrRate] = useState<number>(data.actuarial.finance_params.kofr_latest_pct);
  const [multiPerilBundle, setMultiPerilBundle] = useState<boolean>(true);

  const sim = useMemo(() => {
    const scIdx = scope === "full25" ? 0 : scope === "top10" ? 1 : 2;
    const baseSc = data.scenarios[scIdx];

    // 기후 악화 스케일 (+1℃ / +15% 시 +61.7% 상승)
    const climateMult = 1 + (data.actuarial.stress_test_climate_plus1c_rain15pct.prem_increase_pct / 100) * climateStress;

    // KOFR 할인율 반영 (0.5년 기준 현가 할인)
    const baseKofr = data.actuarial.finance_params.kofr_latest_pct / 100;
    const curKofr = kofrRate / 100;
    const dfRatio = Math.pow(1 + baseKofr, 0.5) / Math.pow(1 + curKofr, 0.5);

    // Multi-peril 번들링 OFF 시 개별 가입 추가 비용 (+7.4% 수준, 연 42.98억 / 577.96억)
    const bundlePenalty = multiPerilBundle
      ? 1.0
      : 1.0 + data.actuarial.diversification_benefits.multi_peril_prem_saving_eok / data.actuarial.seoul_risk_pool_combined.tech_prem;
    const tvarBundleMult = multiPerilBundle
      ? 1.0
      : 1.0 / (1.0 - data.actuarial.diversification_benefits.multi_peril_tvar_reduction_pct / 100);

    const annualPrem = baseSc.annual_premium_eok * payoutScale * climateMult * dfRatio * bundlePenalty;
    const expectedPayout = baseSc.expected_payout_eok * payoutScale * climateMult;
    const tvar99 = baseSc.tvar99_eok * payoutScale * climateMult * tvarBundleMult;
    const seoulBudgetRatio = (annualPrem / 450000) * 100; // 서울시 연 예산 약 45조 원 대비 %
    const savingVsUnbundled = multiPerilBundle
      ? annualPrem * (data.actuarial.diversification_benefits.multi_peril_prem_saving_eok / data.actuarial.seoul_risk_pool_combined.tech_prem)
      : 0;

    return {
      name: baseSc.name,
      targetGu: baseSc.target_gu_count,
      annualPrem,
      expectedPayout,
      tvar99,
      seoulBudgetRatio,
      basisResolved: baseSc.basis_risk_resolved_pct,
      savingVsUnbundled,
    };
  }, [data, scope, payoutScale, climateStress, kofrRate, multiPerilBundle]);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* 좌측 컨트롤 패널 */}
        <div className="lg:col-span-5 rounded-2xl bg-white border border-slate-200 p-6 space-y-5">
          <div>
            <h3 className="text-lg font-bold text-slate-900">B2G 서울시 기후보험 파라미터 설정</h3>
            <p className="text-xs text-slate-600 mt-1">
              공식 단가(냉방비 41만 가구·법정 침수지원금 350/300만 원) & KOFR 기반 실시간 재계산
            </p>
          </div>

          {/* 도입 범위 */}
          <div>
            <label className="text-xs font-semibold text-slate-700 uppercase tracking-wide">1. 도입 범위 (자치구 풀)</label>
            <div className="grid grid-cols-3 gap-2 mt-2">
              {[
                { id: "full25", label: "25개 구 전면", sub: "Risk Pool" },
                { id: "top10", label: "상위 10개 구", sub: "우선 도입" },
                { id: "compound8", label: "복합고위험 8구", sub: "시범 도입" },
              ].map((opt) => (
                <button
                  key={opt.id}
                  onClick={() => setScope(opt.id as "full25" | "top10" | "compound8")}
                  className={`rounded-xl p-2.5 text-left border transition ${
                    scope === opt.id
                      ? "bg-sky-50 border-sky-400 text-slate-900"
                      : "bg-slate-50 border-slate-200 text-slate-600 hover:border-slate-300"
                  }`}
                >
                  <div className="text-xs font-bold">{opt.label}</div>
                  <div className="text-xs opacity-75">{opt.sub}</div>
                </button>
              ))}
            </div>
          </div>

          {/* 지급 한도 배수 */}
          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="font-semibold text-slate-700">2. 지급 한도 배수 (공식 단가 기준 = 1.0x)</span>
              <span className="font-mono font-bold text-amber-700">{payoutScale.toFixed(2)}x</span>
            </div>
            <input
              type="range"
              min={0.5}
              max={2.0}
              step={0.1}
              value={payoutScale}
              onChange={(e) => setPayoutScale(parseFloat(e.target.value))}
              className="w-full accent-amber-400"
            />
            <div className="flex justify-between text-xs text-slate-500 mt-0.5">
              <span>0.5x (최소 유동성)</span>
              <span>1.0x (공식 단가)</span>
              <span>2.0x (확대 보장)</span>
            </div>
          </div>

          {/* 기후변화 스트레스 */}
          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="font-semibold text-slate-700">3. 기후악화 가정 스트레스</span>
              <span className="font-mono font-bold text-rose-700">
                {climateStress === 0 ? "현재 기준(2016~25)" : climateStress === 0.5 ? "+0.5℃ / 강수 +7.5%" : "+1.0℃ / 강수 +15%"}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.5}
              value={climateStress}
              onChange={(e) => setClimateStress(parseFloat(e.target.value))}
              className="w-full accent-rose-500"
            />
          </div>

          {/* KOFR 할인율 */}
          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="font-semibold text-slate-700">4. 무위험할인율 (KOFR, 최신 3.111%)</span>
              <span className="font-mono font-bold text-emerald-700">{kofrRate.toFixed(3)}%</span>
            </div>
            <input
              type="range"
              min={1.5}
              max={5.5}
              step={0.05}
              value={kofrRate}
              onChange={(e) => setKofrRate(parseFloat(e.target.value))}
              className="w-full accent-emerald-400"
            />
          </div>

          {/* Multi-peril 번들링 토글 */}
          <div className="flex items-center justify-between rounded-xl bg-slate-50 border border-slate-200 p-3.5">
            <div>
              <div className="text-xs font-bold text-slate-900">폭염+침수 복합(Multi-Peril) 번들링</div>
              <div className="text-xs text-slate-600">음(-)의 상관(r = {data.actuarial.heat_vs_rain_annual_corr}) 경향 활용 TVaR 99% 34.8% 감소(10년 실측)</div>
            </div>
            <button
              onClick={() => setMultiPerilBundle(!multiPerilBundle)}
              className={`shrink-0 whitespace-nowrap px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                multiPerilBundle ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              {multiPerilBundle ? "ON (번들 적용)" : "OFF (개별 가입)"}
            </button>
          </div>
        </div>

        {/* 우측 실시간 산출 결과 + 자연 헤지 차트 */}
        <div className="lg:col-span-7 space-y-5">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-2xl bg-white border border-slate-200 p-4">
              <div className="text-xs text-slate-600">서울시 연간 영업보험료</div>
              <div className="text-2xl font-extrabold text-amber-700 mt-1">{sim.annualPrem.toFixed(1)}억</div>
              <div className="text-xs text-slate-500 mt-0.5">시 예산(45조)의 {sim.seoulBudgetRatio.toFixed(3)}%</div>
            </div>
            <div className="rounded-2xl bg-white border border-slate-200 p-4">
              <div className="text-xs text-slate-600">연간 기대지급액 (EAL)</div>
              <div className="text-2xl font-extrabold text-sky-700 mt-1">{sim.expectedPayout.toFixed(1)}억</div>
              <div className="text-xs text-slate-500 mt-0.5">대상 {sim.targetGu}개 자치구</div>
            </div>
            <div className="rounded-2xl bg-white border border-slate-200 p-4">
              <div className="text-xs text-slate-600">최악 1% 해 평균 지급 (TVaR 99%)</div>
              <div className="text-2xl font-extrabold text-emerald-700 mt-1">{sim.tvar99.toFixed(0)}억</div>
              <div className="text-xs text-slate-500 mt-0.5">
                {multiPerilBundle ? `번들로 보험료 연 ${sim.savingVsUnbundled.toFixed(1)}억 감소` : "번들 미적용"}
              </div>
            </div>
            <div className="rounded-2xl bg-white border border-slate-200 p-4">
              <div className="text-xs text-slate-600">단일관측소 미지급 커버율</div>
              <div className="text-2xl font-extrabold text-rose-700 mt-1">{sim.basisResolved.toFixed(1)}%</div>
              <div className="text-xs text-slate-500 mt-0.5">종로 단일 기준 대비</div>
            </div>
          </div>

          {/* 자연 헤지 10년 시계열 차트 */}
          <div className="rounded-2xl bg-white border border-slate-200 p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900">
                  10년(2016~2025) 연도별 폭염 vs 침수 지급액 — 음의 상관 경향 (r = {data.actuarial.heat_vs_rain_annual_corr}, p = {data.actuarial.heat_vs_rain_annual_corr_pvalue})
                </h4>
                <p className="text-xs text-slate-600">
                  폭염 지급이 컸던 해(2018·2025)와 침수 지급이 컸던 해(2022)가 엇갈려 위험자본 TVaR 99%가 34.8% 감소(10년 실측, p=0.157로 유의성 제한)
                </p>
              </div>
            </div>
            <div className="h-[265px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.actuarial.annual_payout_history_eok}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="year" stroke="#64748b" fontSize={12} />
                  <YAxis stroke="#64748b" fontSize={12} unit="억" />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 10, fontSize: 12 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="heat_eok" name="폭염 특약 지급액(억)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="rain_eok" name="호우·침수 특약 지급액(억)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
