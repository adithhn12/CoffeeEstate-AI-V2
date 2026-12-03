import {
  ImageAnalysis,
  BatchAnalysisResponse,
  ModelStatusInfo,
  HealthStatus,
  AuthResponse,
  User,
  RegisterPayload,
  EstateOverviewResponse,
  SectionDetailResponse,
  SectionInfo,
  WorkerInfo,
  WorkerSummary,
  LabourRecommendationResponse,
  LabourHistoryItem,
  AnalyticsOverview,
  AppSettingsInfo,
  HarvestOperationInfo,
  HarvestDailyLogInfo,
} from '../types';

const API_BASE = '/api';

function getAuthHeaders(): HeadersInit {
  const token = localStorage.getItem('token');
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const mergedHeaders: HeadersInit = {
    ...getAuthHeaders(),
    ...(options?.headers || {}),
  };

  const res = await fetch(url, {
    ...options,
    headers: mergedHeaders,
  });

  if (!res.ok) {
    let errorDetail = 'API request failed';
    try {
      const errorJson = await res.json();
      errorDetail = errorJson.detail || errorJson.message || res.statusText;
    } catch {
      errorDetail = res.statusText;
    }
    throw new Error(errorDetail);
  }
  return res.json();
}

export const api = {
  // Auth
  register: (payload: RegisterPayload) =>
    fetchJson<AuthResponse>(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  login: (username_or_email: string, password: string) =>
    fetchJson<AuthResponse>(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username_or_email, password }),
    }),

  getMe: () => fetchJson<User>(`${API_BASE}/auth/me`),

  // Health & Model
  getHealth: () => fetchJson<HealthStatus>(`${API_BASE}/health`),
  getModelStatus: () => fetchJson<ModelStatusInfo>(`${API_BASE}/analysis/model-status`),

  // Ripeness Analysis & CV
  uploadAndAnalyze: (
    sectionId: number | null,
    files: File[],
    confidence = 0.25,
    mode: 'branch' | 'whole_plant' = 'branch',
    saveToSection = true
  ) => {
    const formData = new FormData();
    if (sectionId !== null && sectionId !== undefined) {
      formData.append('section_id', sectionId.toString());
    }
    formData.append('confidence_threshold', confidence.toString());
    formData.append('analysis_mode', mode);
    formData.append('save_to_section', saveToSection ? 'true' : 'false');
    files.forEach((f) => formData.append('files', f));

    return fetchJson<BatchAnalysisResponse>(`${API_BASE}/analysis/upload`, {
      method: 'POST',
      body: formData,
    });
  },

  getAnalysisHistory: (sectionId?: number) =>
    fetchJson<ImageAnalysis[]>(
      sectionId
        ? `${API_BASE}/analysis/history?section_id=${sectionId}`
        : `${API_BASE}/analysis/history`
    ),

  deleteAnalysis: (id: number) =>
    fetchJson<{ message: string }>(`${API_BASE}/analysis/history/${id}`, {
      method: 'DELETE',
    }),

  // Estate & Sections
  getCurrentEstate: () => fetchJson<EstateOverviewResponse>(`${API_BASE}/estates/current`),
  updateCurrentEstate: (payload: {
    name?: string;
    location?: string;
    total_acres?: number;
    total_workers?: number;
    coffee_variety?: string;
    description?: string;
  }) =>
    fetchJson<{ message: string; estate_id: number }>(`${API_BASE}/estates/current`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  createSection: (payload: {
    name: string;
    section_code?: string;
    area_acres?: number | null;
    coffee_variety?: string;
    notes?: string;
  }) =>
    fetchJson<SectionInfo>(`${API_BASE}/estates/sections`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  getSectionDetails: (sectionId: number) =>
    fetchJson<SectionDetailResponse>(`${API_BASE}/estates/sections/${sectionId}`),

  updateSection: (
    sectionId: number,
    payload: {
      name?: string;
      section_code?: string;
      area_acres?: number | null;
      clear_acreage?: boolean;
      coffee_variety?: string;
      notes?: string;
    }
  ) =>
    fetchJson<SectionInfo>(`${API_BASE}/estates/sections/${sectionId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteSection: (sectionId: number) =>
    fetchJson<{ message: string }>(`${API_BASE}/estates/sections/${sectionId}`, {
      method: 'DELETE',
    }),

  // Workers & Attendance
  getWorkers: (attendanceDate?: string) =>
    fetchJson<{ date: string; summary: WorkerSummary; workers: WorkerInfo[] }>(
      attendanceDate ? `${API_BASE}/workers?attendance_date=${attendanceDate}` : `${API_BASE}/workers`
    ),

  createWorker: (payload: {
    name: string;
    phone?: string;
    worker_code?: string;
    current_section_id?: number | null;
  }) =>
    fetchJson<{ id: number; worker_code: string; name: string }>(`${API_BASE}/workers`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateWorker: (
    workerId: number,
    payload: { name?: string; phone?: string; employment_status?: 'active' | 'inactive' }
  ) =>
    fetchJson<{ message: string }>(`${API_BASE}/workers/${workerId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteWorker: (workerId: number) =>
    fetchJson<{ message: string }>(`${API_BASE}/workers/${workerId}`, {
      method: 'DELETE',
    }),

  recordAttendance: (payload: {
    worker_id: number;
    status: 'present' | 'absent' | 'half_day' | 'leave';
    attendance_date?: string;
  }) =>
    fetchJson<{ message: string }>(`${API_BASE}/workers/attendance`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  assignWorker: (workerId: number, sectionId: number | null, notes?: string) =>
    fetchJson<{ message: string }>(`${API_BASE}/workers/${workerId}/assign`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ section_id: sectionId, notes }),
    }),

  getWorkerHistory: () =>
    fetchJson<{ assignment_history: any[]; attendance_records: any[] }>(`${API_BASE}/workers/history`),

  // Labour Optimisation
  recommendLabour: (allowOutdatedOverride = false, overrideReason?: string) =>
    fetchJson<LabourRecommendationResponse>(`${API_BASE}/labour/recommend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        allow_outdated_override: allowOutdatedOverride,
        override_reason: overrideReason,
      }),
    }),

  confirmLabour: (payload: {
    allocations: Array<{ section_id: number; assigned_workers: number }>;
    allow_outdated_override: boolean;
    override_reason?: string;
    apply_to_workers?: boolean;
  }) =>
    fetchJson<{ message: string; allocation_id: number; total_allocated_workers: number }>(
      `${API_BASE}/labour/confirm`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),

  getLabourHistory: () => fetchJson<LabourHistoryItem[]>(`${API_BASE}/labour/history`),

  // Analytics & Reports
  getAnalyticsOverview: () => fetchJson<AnalyticsOverview>(`${API_BASE}/analytics/overview`),

  getReports: (params?: { section_id?: number; start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.section_id) qs.append('section_id', params.section_id.toString());
    if (params?.start_date) qs.append('start_date', params.start_date);
    if (params?.end_date) qs.append('end_date', params.end_date);
    const query = qs.toString();
    return fetchJson<{ count: number; analyses: any[] }>(
      query ? `${API_BASE}/analytics/reports?${query}` : `${API_BASE}/analytics/reports`
    );
  },

  exportReportsCsv: async (params?: { section_id?: number; start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.section_id) qs.append('section_id', params.section_id.toString());
    if (params?.start_date) qs.append('start_date', params.start_date);
    if (params?.end_date) qs.append('end_date', params.end_date);
    const query = qs.toString();
    const url = query ? `${API_BASE}/analytics/reports/export?${query}` : `${API_BASE}/analytics/reports/export`;
    const res = await fetch(url, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('CSV export failed');
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objUrl;
    a.download = 'coffee_estate_ripeness_report.csv';
    a.click();
    URL.revokeObjectURL(objUrl);
  },

  // Settings
  getSettings: () => fetchJson<AppSettingsInfo>(`${API_BASE}/settings`),
  updateSettings: (payload: AppSettingsInfo) =>
    fetchJson<AppSettingsInfo>(`${API_BASE}/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Harvest Operations & Daily Logs
  getHarvestOperations: (sectionId?: number) =>
    fetchJson<{
      summary: {
        total_operations: number;
        in_progress: number;
        paused: number;
        completed: number;
        awaiting_start: number;
        total_harvested_kg: number;
      };
      operations: HarvestOperationInfo[];
    }>(sectionId ? `${API_BASE}/harvest/operations?section_id=${sectionId}` : `${API_BASE}/harvest/operations`),

  createHarvestOperation: (payload: {
    section_id: number;
    expected_target_kg?: number | null;
    start_immediately?: boolean;
    manual_override?: boolean;
    notes?: string;
  }) =>
    fetchJson<HarvestOperationInfo>(`${API_BASE}/harvest/operations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateHarvestOperationStatus: (
    operationId: number,
    payload: { status: string; manual_override?: boolean; release_workers?: boolean; notes?: string }
  ) =>
    fetchJson<HarvestOperationInfo>(`${API_BASE}/harvest/operations/${operationId}/status`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  addHarvestDailyLog: (
    operationId: number,
    payload: {
      log_date?: string;
      workers_present: number;
      workers_absent: number;
      quantity_kg: number;
      working_hours: number;
      notes?: string;
    }
  ) =>
    fetchJson<HarvestOperationInfo>(`${API_BASE}/harvest/operations/${operationId}/logs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteHarvestDailyLog: (logId: number) =>
    fetchJson<{ message: string }>(`${API_BASE}/harvest/logs/${logId}`, {
      method: 'DELETE',
    }),

  getHarvestLogs: (params?: { section_id?: number; start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.section_id) qs.append('section_id', params.section_id.toString());
    if (params?.start_date) qs.append('start_date', params.start_date);
    if (params?.end_date) qs.append('end_date', params.end_date);
    const q = qs.toString();
    return fetchJson<{ count: number; total_kg: number; logs: HarvestDailyLogInfo[] }>(
      q ? `${API_BASE}/harvest/logs?${q}` : `${API_BASE}/harvest/logs`
    );
  },

  exportHarvestLogsCsv: async (params?: { section_id?: number; start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.section_id) qs.append('section_id', params.section_id.toString());
    if (params?.start_date) qs.append('start_date', params.start_date);
    if (params?.end_date) qs.append('end_date', params.end_date);
    const q = qs.toString();
    const url = q ? `${API_BASE}/harvest/logs/export?${q}` : `${API_BASE}/harvest/logs/export`;
    const res = await fetch(url, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('CSV export failed');
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objUrl;
    a.download = 'coffee_estate_harvest_logs.csv';
    a.click();
    URL.revokeObjectURL(objUrl);
  },

  // Sample data management
  seedSampleData: () =>
    fetchJson<{ message: string }>(`${API_BASE}/sample-data/seed`, { method: 'POST' }),

  clearSampleData: () =>
    fetchJson<{ message: string }>(`${API_BASE}/sample-data/clear`, { method: 'POST' }),
};
