export interface DetectionBox {
  class_id: number;
  class_name: string;
  confidence: number;
  bbox: [number, number, number, number];
  pixel_coords?: [number, number, number, number];
}

export interface User {
  id: number;
  username: string;
  email: string;
  created_at: string;
}

export interface RegisterPayload {
  username: string;
  email: string;
  password: string;
  estate_name?: string;
  estate_location?: string;
  total_acres?: number;
  num_sections?: number;
  total_workers?: number;
  coffee_variety?: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface ImageAnalysis {
  id: number;
  user_id?: number | null;
  section_id?: number | null;
  section_name?: string;
  section_code?: string;
  original_filename: string;
  storage_path: string;
  annotated_storage_path?: string;
  uploaded_at: string;
  analyzed_at: string;
  analysis_mode?: 'branch' | 'whole_plant';
  model_version: string;
  model_status_at_inference: string;
  inference_time_ms: number;
  confidence_threshold: number;
  total_cherries: number;
  dark_brown_count: number;
  green_count: number;
  low_visibility_count: number;
  red_count: number;
  yellow_count: number;
  dark_brown_pct: number;
  green_pct: number;
  low_visibility_pct: number;
  red_pct: number;
  yellow_pct: number;
  maturity_stage: string;
  maturity_notes?: string;
  detections?: DetectionBox[];
  is_sample_data: boolean;
  evaluable_cherries?: number;
  evaluable_red_pct?: number;
  evaluable_yellow_pct?: number;
  evaluable_green_pct?: number;
  evaluable_dark_brown_pct?: number;
  uncertain_cherries?: number;
  uncertain_pct?: number;
  mean_confidence?: number;
  denominator_note?: string;
  yield_disclaimer?: string;
  plant_ripeness_score?: number;
  tiles_processed?: number;
  quality_assessment?: string;
}

export interface BatchAnalysisResponse {
  section_id?: number | null;
  section_name?: string;
  total_images_analyzed: number;
  aggregated_total_cherries: number;
  avg_red_pct: number;
  avg_yellow_pct: number;
  avg_green_pct: number;
  avg_dark_brown_pct: number;
  avg_low_visibility_pct: number;
  overall_maturity_stage: string;
  maturity_recommendation: string;
  individual_results: ImageAnalysis[];
  aggregated_evaluable_cherries?: number;
  avg_evaluable_red_pct?: number;
  avg_evaluable_yellow_pct?: number;
  avg_evaluable_green_pct?: number;
  avg_evaluable_dark_brown_pct?: number;
  avg_uncertain_pct?: number;
  photographic_yield_disclaimer?: string;
  plant_ripeness_score?: number;
}

export interface ModelStatusInfo {
  model_name: string;
  model_version: string;
  active_architecture?: string;
  frcnn_active?: boolean;
  weights_path: string;
  weights_exist: boolean;
  device: string;
  cuda_available: boolean;
  status_label: string;
  status_badge_color: string;
  class_mappings: Record<number, string>;
  dataset_info: {
    source: string;
    train_images: number;
    val_images: number;
    classes: number;
    split_ratio?: string;
  };
  scientific_disclaimer: string;
  detection_parameters?: {
    confidence_threshold: number;
    nms_iou_threshold: number;
    max_detections: number;
    input_resolution: number;
  };
}

export interface HealthStatus {
  status: string;
  database_connected: boolean;
  model_status: string;
  device: string;
  cuda_available: boolean;
  app_name: string;
  version: string;
}

export interface SectionLatestAnalysis {
  id: number;
  image_count?: number;
  analyzed_at: string;
  analysis_mode: string;
  total_cherries: number;
  evaluable_cherries: number;
  red_count: number;
  yellow_count: number;
  green_count: number;
  dark_brown_count: number;
  low_visibility_count: number;
  red_pct: number;
  yellow_pct: number;
  green_pct: number;
  dark_brown_pct: number;
  low_visibility_pct: number;
  plant_ripeness_score: number;
  maturity_stage: string;
  maturity_notes?: string;
  annotated_storage_path?: string;
  storage_path: string;
}

export interface SectionInfo {
  id: number;
  estate_id: number;
  name: string;
  section_code: string;
  area_acres: number | null;
  coffee_variety: string;
  color: string;
  status: string;
  notes?: string;
  assigned_workers: number;
  analysis_count: number;
  latest_analysis_at: string | null;
  freshness_status: 'Updated' | 'Due Soon' | 'Outdated' | 'Not Analysed';
  days_since_analysis: number | null;
  is_fresh_for_labour: boolean;
  harvest_priority: string;
  workflow_stage?: string;
  is_monitoring?: boolean;
  daily_monitoring_due?: boolean;
  pending_reanalysis?: boolean;
  last_analysis_date?: string | null;
  current_cycle_harvested_kg?: number;
  cumulative_harvested_kg?: number;
  completed_cycles_count?: number;
  active_operation?: HarvestOperationInfo | null;
  latest_analysis: SectionLatestAnalysis | null;
}

export interface HarvestDailyLogInfo {
  id: number;
  operation_id: number;
  section_id: number;
  section_name?: string;
  log_date: string;
  workers_present: number;
  workers_absent: number;
  quantity_kg: number;
  working_hours: number;
  notes?: string | null;
  created_at?: string;
}

export interface HarvestOperationInfo {
  id: number;
  estate_id: number;
  section_id: number;
  section_name: string;
  section_code: string;
  cycle_number?: number;
  status: 'not_started' | 'ready_to_start' | 'in_progress' | 'paused' | 'completed';
  expected_target_kg: number | null;
  actual_harvested_kg: number;
  remaining_kg: number | null;
  progress_pct: number | null;
  assigned_workers_live: number;
  assigned_workers_snapshot: number;
  manual_override_used: boolean;
  needs_reanalysis: boolean;
  total_working_days: number;
  total_worker_days: number;
  avg_kg_per_worker_day: number;
  start_date: string | null;
  completed_at: string | null;
  created_at: string;
  notes?: string | null;
  daily_logs: HarvestDailyLogInfo[];
}

export interface EstateInfo {
  id: number;
  name: string;
  location: string;
  total_acres: number;
  allocated_acres?: number;
  coffee_variety: string;
  total_workers: number;
  available_workers: number;
  assigned_workers: number;
  capacity_workers?: number;
  num_sections: number;
  description?: string;
}

export interface EstateOverviewResponse {
  estate: EstateInfo;
  sections: SectionInfo[];
  freshness_config: {
    freshness_days_limit: number;
    due_soon_days: number;
  };
}

export interface SectionDetailResponse {
  section: SectionInfo;
  history: Array<{
    id: number;
    original_filename: string;
    storage_path: string;
    annotated_storage_path?: string;
    analyzed_at: string;
    analysis_mode: string;
    total_cherries: number;
    evaluable_cherries: number;
    red_pct: number;
    yellow_pct: number;
    green_pct: number;
    dark_brown_pct: number;
    low_visibility_pct: number;
    plant_ripeness_score: number;
    maturity_stage: string;
    inference_time_ms: number;
  }>;
  assigned_worker_list: Array<{
    id: number;
    worker_code: string;
    name: string;
    phone: string;
    employment_status: string;
  }>;
  harvest_operations?: HarvestOperationInfo[];
  ripeness_comparison?: {
    current_date: string;
    previous_date: string;
    delta_ripe_pct: number;
    delta_semi_ripe_pct: number;
    delta_unripe_pct: number;
    delta_overripe_pct: number;
    delta_score: number;
  } | null;
  daily_trend?: Array<{
    date: string;
    image_count: number;
    total_cherries: number;
    ripe_pct: number;
    semi_ripe_pct: number;
    unripe_pct: number;
    overripe_pct: number;
    ripeness_score: number;
    delta_ripe_from_prev_day: number | null;
  }>;
}

export interface WorkerInfo {
  id: number;
  worker_code: string;
  name: string;
  phone: string;
  employment_status: 'active' | 'inactive';
  current_section_id: number | null;
  current_section_name: string | null;
  attendance_status: 'present' | 'absent' | 'half_day' | 'leave';
  attendance_recorded: boolean;
  created_at: string;
}

export interface WorkerSummary {
  roster_count: number;
  total_workers: number;
  present_workers: number;
  absent_workers: number;
  assigned_workers: number;
  unassigned_workers?: number;
  available_workers: number;
  using_capacity_fallback: boolean;
}

export interface LabourSectionRecommendation {
  section_id: number;
  section_name: string;
  section_code: string;
  area_acres: number | null;
  effective_acres: number;
  ripe_pct: number;
  semi_ripe_pct: number;
  unripe_pct: number;
  overripe_pct: number;
  freshness_status: string;
  harvest_priority: string;
  harvest_status?: string;
  workflow_stage?: string;
  actual_harvested_kg?: number;
  remaining_kg?: number | null;
  eligible: boolean;
  workload_score: number;
  recommended_workers: number;
  current_assigned_workers: number;
  move_delta?: number;
  explanation: string;
}

export interface LabourRecommendationResponse {
  estate_id: number;
  estate_name: string;
  available_workers: number;
  total_recommended_workers: number;
  unallocated_workers: number;
  eligible_sections_count: number;
  total_sections_count: number;
  insufficient_data: boolean;
  allow_outdated_override: boolean;
  override_reason?: string | null;
  freshness_days_limit: number;
  algorithm_note: string;
  warnings: string[];
  sections: LabourSectionRecommendation[];
}

export interface LabourHistoryItem {
  id: number;
  created_at: string;
  confirmed_at: string | null;
  status: string;
  total_available_workers: number;
  total_allocated_workers: number;
  freshness_days_limit: number;
  override_used: boolean;
  override_reason?: string | null;
  allocations: Array<{
    section_id: number;
    section_name: string;
    ripe_pct: number;
    overripe_pct: number;
    freshness_status: string;
    recommended_workers: number;
    assigned_workers: number;
    explanation: string;
  }>;
}

export interface AnalyticsOverview {
  estate: EstateInfo;
  freshness_config: {
    freshness_days_limit: number;
    due_soon_days: number;
  };
  summary: {
    total_sections: number;
    analysed_sections: number;
    fresh_sections: number;
    outdated_sections: number;
    unanalyzed_sections: number;
    section_coverage_pct: number;
    analysed_acres: number;
    total_detected_cherries: number;
    weighted_ripe_pct: number;
    weighted_semi_ripe_pct: number;
    weighted_unripe_pct: number;
    weighted_overripe_pct: number;
    weighted_ripeness_score: number;
    harvest_ready_sections: number;
    approaching_sections: number;
    monitoring_sections: number;
    weighting_note: string;
  };
  sections: SectionInfo[];
  trend_history: Array<{
    id: number;
    date: string;
    section_id: number;
    section_name: string;
    ripe_pct: number;
    semi_ripe_pct: number;
    unripe_pct: number;
    overripe_pct: number;
    ripeness_score: number;
    total_cherries: number;
  }>;
  harvest_summary?: {
    active_operations_count: number;
    completed_operations_count: number;
    awaiting_harvest_count: number;
    reanalysis_required_count: number;
    current_cycle_harvested_kg?: number;
    total_harvested_kg: number;
    recent_harvest_logs: Array<{
      id: number;
      operation_id: number;
      section_name: string;
      log_date: string;
      quantity_kg: number;
      workers_present: number;
    }>;
    latest_labour_allocation: {
      id: number;
      created_at: string;
      total_allocated_workers: number;
      total_available_workers: number;
      status: string;
    } | null;
  };
}

export interface AppSettingsInfo {
  freshness_days_limit: number;
  due_soon_days: number;
  default_confidence_threshold: number;
  harvest_ready_threshold_pct?: number;
  updated_at?: string | null;
}
