export interface DistrictRecord {
  gu_name: string;
  heat33_days: number;
  heat35_days: number;
  heat35_consec2_days: number;
  heat35_missed: number;
  heat35_basis_risk_pct: number;
  max_temp_10yr: number;
  rain80_days: number;
  rain100_days: number;
  rain80_missed: number;
  rain80_basis_risk_pct: number;
  max_rain_day_10yr: number;
  summer_rn1hr_max_10yr: number;
  total_pop: number;
  senior_60_pop: number;
  senior_ratio_pct: number;
  non_apt_households: number;
  vuln_cooling_households: number;
  total_stores: number;
  cooling_shelters: number;
  senior_facilities: number;
  flood_polygons_2010_2025: number;
  flood_polygons_2016_2025: number;
  heat_limit_eok: number;
  rain_tier1_limit_eok: number;
  rain_tier2_limit_eok: number;
  eal_heat_eok: number;
  eal_rain_eok: number;
  eal_total_eok: number;
  tvar99_standalone_eok: number;
  tech_prem_standalone_eok: number;
  tech_prem_pooled_eok: number;
  heat_risk_score: number;
  flood_risk_score: number;
  composite_risk_score: number;
  risk_cluster: string;
}

export interface ScenarioRecord {
  id: string;
  name: string;
  target_gu_count: number;
  annual_premium_eok: number;
  expected_payout_eok: number;
  tvar99_eok: number;
  basis_risk_resolved_pct: number;
}

export interface SeoulInsuranceData {
  meta: {
    generated_at: string;
    period: string;
    gu_count: number;
    total_pop: number;
    total_senior_60: number;
    total_vuln_households: number;
    total_non_apt_households: number;
    total_stores: number;
    total_cooling_shelters: number;
    total_senior_facilities: number;
  };
  headline_kpis: {
    heat35_total_gu_days: number;
    heat35_missed_gu_days: number;
    heat35_basis_risk_pct: number;
    rain80_total_gu_days: number;
    rain80_missed_gu_days: number;
    rain80_basis_risk_pct: number;
    heat_median_score: number;
    flood_median_score: number;
  };
  flood_validation: {
    total_polygons_2010_2025: number;
    polygons_2022: number;
    polygons_2025: number;
    xval_saved_by_aws_polygons: number;
    xval_saved_by_aws_gu_days: number;
  };
  sdot_validation: {
    unique_sensors: number;
    seoul_mean_temp_spread_c: number;
    intra_gu_mean_spread_c: number;
    intra_gu_max_spread_c: number;
  };
  actuarial: {
    finance_params: {
      kofr_latest_pct: number;
      kofr_5yr_mean_pct: number;
      ktb_10y_latest_pct: number;
      cost_of_capital_pct: number;
      expense_load_pct: number;
    };
    calibration_basis: {
      heat_trigger: string;
      heat_unit_cost: string;
      rain_trigger: string;
      rain_unit_cost: string;
      avg_heat_limit_eok: number;
      avg_rain_tier1_eok: number;
      avg_rain_tier2_eok: number;
    };
    heat_vs_rain_annual_corr: number;
    heat_vs_rain_annual_corr_pvalue: number;
    standalone_25gu_sum: { eal_eok: number; tvar99_eok: number; tech_prem_eok: number };
    seoul_risk_pool_heat_only: { eal: number; tvar99: number; tech_prem: number };
    seoul_risk_pool_rain_only: { eal: number; tvar99: number; tech_prem: number };
    seoul_risk_pool_combined: { eal: number; tvar99: number; tech_prem: number; risk_load: number };
    diversification_benefits: {
      multi_peril_tvar_reduction_pct: number;
      multi_peril_prem_saving_eok: number;
      spatial_pool_tvar_reduction_pct: number;
      spatial_pool_prem_saving_eok: number;
    };
    stress_test_climate_plus1c_rain15pct: {
      eal_eok: number;
      tvar99_eok: number;
      tech_prem_eok: number;
      prem_increase_pct: number;
    };
    annual_payout_history_eok: Array<{ year: number; heat_eok: number; rain_eok: number; total_eok: number }>;
  };
  scenarios: ScenarioRecord[];
  districts: DistrictRecord[];
}

export interface DongRecord {
  code: string;
  name: string;
  gu_name: string;
  area_km2: number;
  TOT_REPOP_CO: number;
  AGRDE_60_ABOVE_REPOP_CO: number;
  senior_ratio_pct: number;
  NON_APT_HSHLD_CO: number;
  cooling_shelters: number;
  flood_count_all: number;
  flood_count_recent: number;
  ai_flood_risk_prob_pct: number;
  is_latent_flood_blindspot: boolean;
  dong_vuln_score: number;
  heat_vuln_score: number;
  flood_vuln_score: number;
  heat_alloc_eok: number;
  rain_t2_alloc_eok: number;
  lst_anomaly_c: number;
  elderly65_single: number;
  solitary_elderly: number;
  livpop65_wkday_1417: number;
  stores_total: number;
  lowland_lt20m_ratio: number;
  flood_any_ratio: number;
}

export interface DongAIData {
  model_metrics: {
    n_dongs: number;
    positive_high_flood_dongs: number;
    cv_roc_auc_rf: number;
    cv_roc_auc_gb: number;
    cv_roc_auc_ensemble: number;
    cv_roc_auc_ensemble_group_by_gu: number;
    latent_blindspot_count: number;
  };
  feature_importance: Array<{ feature: string; importance_pct: number }>;
  top20_priority_dongs: DongRecord[];
  latent_flood_blindspots: DongRecord[];
  dongs: DongRecord[];
}
