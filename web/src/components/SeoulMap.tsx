import { useEffect, useRef } from "react";
import L from "leaflet";
import type { DistrictRecord, DongRecord } from "../types";

export type MapMode = "gu" | "dong";
export type GuLayerKey = "composite_risk_score" | "heat35_basis_risk_pct" | "rain80_basis_risk_pct" | "tech_prem_pooled_eok";
export type DongLayerKey = "dong_vuln_score" | "ai_flood_risk_prob_pct" | "heat_vuln_score";

interface SeoulMapProps {
  mode: MapMode;
  guLayer: GuLayerKey;
  dongLayer: DongLayerKey;
  guGeo: GeoJSON.FeatureCollection | null;
  dongGeo: GeoJSON.FeatureCollection | null;
  districts: DistrictRecord[];
  dongs: DongRecord[];
  selectedGu: string;
  selectedDongCode: string | null;
  onSelectGu: (guName: string) => void;
  onSelectDong: (dong: DongRecord) => void;
}

function getColor(val: number, maxVal: number, palette: "heat" | "rain" | "purple" | "teal"): string {
  const ratio = Math.max(0, Math.min(1, maxVal > 0 ? val / maxVal : 0));
  const ramps = {
    heat: ["#1e293b", "#7c2d12", "#c2410c", "#ea580c", "#ef4444", "#dc2626"],
    rain: ["#1e293b", "#1e3a8a", "#1d4ed8", "#2563eb", "#0284c7", "#38bdf8"],
    purple: ["#1e293b", "#312e81", "#4338ca", "#6366f1", "#8b5cf6", "#c084fc"],
    teal: ["#1e293b", "#115e59", "#0f766e", "#0d9488", "#14b8a6", "#2dd4bf"],
  };
  const ramp = ramps[palette];
  const idx = Math.min(ramp.length - 1, Math.floor(ratio * ramp.length));
  return ramp[idx];
}

export default function SeoulMap({
  mode,
  guLayer,
  dongLayer,
  guGeo,
  dongGeo,
  districts,
  dongs,
  selectedGu,
  selectedDongCode,
  onSelectGu,
  onSelectDong,
}: SeoulMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);
  const fittedRef = useRef<boolean>(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    // 외부 타일(워터마크) 없이 순수 서울시 벡터 누끼 지도 구성
    const map = L.map(containerRef.current, {
      center: [37.565, 126.985],
      zoom: 11,
      minZoom: 10,
      maxZoom: 15,
      zoomSnap: 0.25,
      zoomControl: true,
      attributionControl: false,
      preferCanvas: false,
    });
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      fittedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const bindHoverZoom = (layer: L.Layer, isSelected: boolean, defaultStyle: L.PathOptions) => {
      const pathLayer = layer as L.Path;
      pathLayer.on("add", () => {
        const el = pathLayer.getElement();
        if (el) {
          el.classList.add("seoul-poly");
          if (isSelected) el.classList.add("seoul-poly-selected");
        }
      });
      pathLayer.on("mouseover", () => {
        pathLayer.bringToFront();
        pathLayer.setStyle({
          fillOpacity: 0.96,
          color: "#fbbf24",
          weight: mode === "gu" ? 2.6 : 2.0,
        });
        const el = pathLayer.getElement();
        if (el) el.classList.add("seoul-poly-hover");
      });
      pathLayer.on("mouseout", () => {
        pathLayer.setStyle(defaultStyle);
        const el = pathLayer.getElement();
        if (el) el.classList.remove("seoul-poly-hover");
      });
    };

    if (mode === "gu" && guGeo) {
      const guMap = new Map(districts.map((d) => [d.gu_name, d]));
      const vals = districts.map((d) => d[guLayer]);
      const maxVal = Math.max(...vals, 1);
      const palette =
        guLayer === "rain80_basis_risk_pct"
          ? "rain"
          : guLayer === "tech_prem_pooled_eok"
            ? "teal"
            : "heat";

      const geoLayer = L.geoJSON(guGeo, {
        style: (feature) => {
          const name = String(feature?.properties?.name ?? "");
          const rec = guMap.get(name);
          const v = rec ? rec[guLayer] : 0;
          const isSelected = name === selectedGu;
          return {
            fillColor: getColor(v, maxVal, palette),
            fillOpacity: isSelected ? 0.94 : 0.82,
            color: isSelected ? "#fbbf24" : "#0f172a",
            weight: isSelected ? 2.6 : 1.4,
            className: isSelected ? "seoul-poly seoul-poly-selected" : "seoul-poly",
          };
        },
        onEachFeature: (feature, layer) => {
          const name = String(feature?.properties?.name ?? "");
          const rec = guMap.get(name);
          const isSelected = name === selectedGu;
          const v = rec ? rec[guLayer] : 0;
          const defaultStyle: L.PathOptions = {
            fillColor: getColor(v, maxVal, palette),
            fillOpacity: isSelected ? 0.94 : 0.82,
            color: isSelected ? "#fbbf24" : "#0f172a",
            weight: isSelected ? 2.6 : 1.4,
          };

          if (rec) {
            const labelMap: Record<GuLayerKey, string> = {
              composite_risk_score: `복합 리스크: <b>${rec.composite_risk_score}점</b> (${rec.risk_cluster})`,
              heat35_basis_risk_pct: `폭염 사각지대율: <b>${rec.heat35_basis_risk_pct}%</b> (${rec.heat35_missed}/${rec.heat35_days}일)`,
              rain80_basis_risk_pct: `호우 사각지대율: <b>${rec.rain80_basis_risk_pct}%</b> (${rec.rain80_missed}/${rec.rain80_days}일)`,
              tech_prem_pooled_eok: `적정 연 보험료: <b>${rec.tech_prem_pooled_eok.toFixed(1)}억 원</b>`,
            };
            layer.bindTooltip(
              `<div class="text-xs"><div class="font-bold text-amber-300 text-sm mb-0.5">${name}</div><div>${labelMap[guLayer]}</div></div>`,
              { sticky: true, offset: [12, 0] }
            );
          }

          bindHoverZoom(layer, isSelected, defaultStyle);
          layer.on("click", () => onSelectGu(name));
        },
      }).addTo(map);

      // 선택된 폴리곤을 최상단으로
      geoLayer.eachLayer((l) => {
        const f = (l as L.GeoJSON & { feature?: GeoJSON.Feature }).feature;
        if (String(f?.properties?.name ?? "") === selectedGu) {
          (l as L.Path).bringToFront();
        }
      });

      if (!fittedRef.current) {
        map.fitBounds(geoLayer.getBounds(), { padding: [18, 18] });
        fittedRef.current = true;
      }
      layerRef.current = geoLayer;
    } else if (mode === "dong" && dongGeo) {
      const dongMap = new Map(dongs.map((d) => [String(d.code), d]));
      const palette = dongLayer === "ai_flood_risk_prob_pct" ? "purple" : dongLayer === "heat_vuln_score" ? "heat" : "teal";
      // 색 범위를 실제 최댓값에 맞춰 점수 분포가 좁은 레이어도 구분되게 한다
      const layerMax = Math.max(1, ...dongs.map((d) => d[dongLayer]));

      const geoLayer = L.geoJSON(dongGeo, {
        style: (feature) => {
          const code = String(feature?.properties?.code ?? "");
          const rec = dongMap.get(code);
          const v = rec ? rec[dongLayer] : 0;
          const isSelected = code === selectedDongCode;
          const isLatent = rec?.is_latent_flood_blindspot ?? false;
          return {
            fillColor: getColor(v, layerMax, palette),
            fillOpacity: isSelected ? 0.96 : 0.84,
            color: isSelected ? "#fbbf24" : isLatent ? "#38bdf8" : "#0b1120",
            weight: isSelected ? 2.4 : isLatent ? 1.6 : 0.7,
            className: isSelected ? "seoul-poly seoul-poly-selected" : "seoul-poly",
          };
        },
        onEachFeature: (feature, layer) => {
          const code = String(feature?.properties?.code ?? "");
          const rec = dongMap.get(code);
          const isSelected = code === selectedDongCode;
          const isLatent = rec?.is_latent_flood_blindspot ?? false;
          const v = rec ? rec[dongLayer] : 0;
          const defaultStyle: L.PathOptions = {
            fillColor: getColor(v, layerMax, palette),
            fillOpacity: isSelected ? 0.96 : 0.84,
            color: isSelected ? "#fbbf24" : isLatent ? "#38bdf8" : "#0b1120",
            weight: isSelected ? 2.4 : isLatent ? 1.6 : 0.7,
          };

          if (rec) {
            layer.bindTooltip(
              `<div class="text-xs">
                <div class="font-bold text-sky-300 text-sm">${rec.gu_name} ${rec.name}</div>
                <div>취약점수: <b>${rec.dong_vuln_score}점</b> | AI 침수확률: <b>${rec.ai_flood_risk_prob_pct}%</b></div>
                <div>위성 열섬: <b>${rec.lst_anomaly_c > 0 ? "+" : ""}${rec.lst_anomaly_c}℃</b> | 폭염 취약: <b>${rec.heat_vuln_score}점</b></div>
                <div>과거 침수: ${rec.flood_count_all}건${rec.is_latent_flood_blindspot ? ' <span class="text-cyan-300 font-bold">(AI 잠재사각지대!)</span>' : ""}</div>
              </div>`,
              { sticky: true, offset: [12, 0] }
            );
          }

          bindHoverZoom(layer, isSelected, defaultStyle);
          layer.on("click", () => {
            if (rec) onSelectDong(rec);
          });
        },
      }).addTo(map);

      geoLayer.eachLayer((l) => {
        const f = (l as L.GeoJSON & { feature?: GeoJSON.Feature }).feature;
        if (String(f?.properties?.code ?? "") === selectedDongCode) {
          (l as L.Path).bringToFront();
        }
      });

      if (!fittedRef.current) {
        map.fitBounds(geoLayer.getBounds(), { padding: [18, 18] });
        fittedRef.current = true;
      }
      layerRef.current = geoLayer;
    }
  }, [mode, guLayer, dongLayer, guGeo, dongGeo, districts, dongs, selectedGu, selectedDongCode, onSelectGu, onSelectDong]);

  return (
    <div className="relative">
      <div ref={containerRef} className="h-[520px] w-full rounded-2xl border border-slate-800 overflow-hidden" />
      <div className="pointer-events-none absolute bottom-3 left-3 z-[400] rounded-lg bg-slate-950/80 border border-slate-800 px-2.5 py-1 text-[11px] text-slate-400">
        마우스 호버: 확대 미리보기 · 클릭: 상세 진단 · 스크롤: 줌
      </div>
    </div>
  );
}
