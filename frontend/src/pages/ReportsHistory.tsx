import React, { useState, useEffect } from 'react';
import { FileSpreadsheet, Download, Filter } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { SectionInfo, LabourHistoryItem, HarvestDailyLogInfo, HarvestOperationInfo } from '../types';

export const ReportsHistory: React.FC = () => {
  const { user } = useAuth();
  const [sections, setSections] = useState<SectionInfo[]>([]);
  const [analyses, setAnalyses] = useState<any[]>([]);
  const [harvestLogs, setHarvestLogs] = useState<HarvestDailyLogInfo[]>([]);
  const [harvestOps, setHarvestOps] = useState<HarvestOperationInfo[]>([]);
  const [labourHistory, setLabourHistory] = useState<LabourHistoryItem[]>([]);
  const [attendance, setAttendance] = useState<any[]>([]);

  const [sectionId, setSectionId] = useState<string>('');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'analyses' | 'cycles' | 'harvest' | 'labour' | 'attendance'>('analyses');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (user) {
      api.getCurrentEstate().then((res) => setSections(res.sections)).catch(() => {});
      api.getLabourHistory().then(setLabourHistory).catch(() => {});
      api.getWorkerHistory().then((h) => setAttendance(h.attendance_records || [])).catch(() => {});
      loadReports();
    }
  }, [user]);

  const loadReports = async () => {
    try {
      setLoading(true);
      const [repRes, harvRes, opsRes] = await Promise.all([
        api.getReports({
          section_id: sectionId ? parseInt(sectionId, 10) : undefined,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        }),
        api.getHarvestLogs({
          section_id: sectionId ? parseInt(sectionId, 10) : undefined,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        }),
        api.getHarvestOperations(sectionId ? parseInt(sectionId, 10) : undefined),
      ]);
      setAnalyses(repRes.analyses);
      setHarvestLogs(harvRes.logs);
      setHarvestOps(opsRes.operations);
    } finally {
      setLoading(false);
    }
  };

  const handleExport = () => {
    const params = {
      section_id: sectionId ? parseInt(sectionId, 10) : undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    };
    if (activeTab === 'harvest') {
      api.exportHarvestLogsCsv(params);
    } else {
      api.exportReportsCsv(params);
    }
  };

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in to view historical reports and exports.
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-stone-900 flex items-center gap-2">
            <FileSpreadsheet className="text-emerald-700" size={24} /> Reports & History
          </h1>
          <p className="text-xs text-stone-600 mt-1">
            Audit ripeness analyses, labour allocation plans, and attendance logs.
          </p>
        </div>

        <button
          onClick={handleExport}
          className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5 self-start"
        >
          <Download size={14} /> Export CSV Report
        </button>
      </div>

      {/* Filters */}
      <div className="card-mobile flex flex-wrap items-end gap-3 text-xs">
        <div>
          <label className="block font-semibold text-stone-700 mb-1">Section</label>
          <select
            value={sectionId}
            onChange={(e) => setSectionId(e.target.value)}
            className="px-3 py-1.5 border border-stone-300 rounded-xl bg-stone-50"
          >
            <option value="">All Sections</option>
            {sections.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block font-semibold text-stone-700 mb-1">From Date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="px-3 py-1.5 border border-stone-300 rounded-xl bg-stone-50"
          />
        </div>
        <div>
          <label className="block font-semibold text-stone-700 mb-1">To Date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="px-3 py-1.5 border border-stone-300 rounded-xl bg-stone-50"
          />
        </div>
        <button
          onClick={loadReports}
          className="btn-touch-secondary py-1.5 px-4 text-xs flex items-center gap-1.5"
        >
          <Filter size={14} /> Apply Filters
        </button>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-stone-200 text-xs font-semibold">
        {(['analyses', 'cycles', 'harvest', 'labour', 'attendance'] as const).map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 border-b-2 transition cursor-pointer ${
              activeTab === tab
                ? 'border-emerald-700 text-emerald-800'
                : 'border-transparent text-stone-500 hover:text-stone-800'
            }`}
          >
            {tab === 'analyses'
              ? `Ripeness Analyses (${analyses.length})`
              : tab === 'cycles'
              ? `Harvest Cycles (${harvestOps.length})`
              : tab === 'harvest'
              ? `Daily Harvest Logs (${harvestLogs.length})`
              : tab === 'labour'
              ? `Labour Allocations (${labourHistory.length})`
              : `Attendance Records (${attendance.length})`}
          </button>
        ))}
      </div>

      {activeTab === 'analyses' && (
        <div className="card-mobile overflow-x-auto">
          {loading ? (
            <p className="text-xs text-stone-500 py-6 text-center">Loading analyses…</p>
          ) : analyses.length === 0 ? (
            <p className="text-xs text-stone-500 py-6 text-center">No matching analysis records found.</p>
          ) : (
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Section</th>
                  <th className="py-2 pr-3">File</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Cherries</th>
                  <th className="py-2 pr-3">Ripe</th>
                  <th className="py-2 pr-3">Semi</th>
                  <th className="py-2 pr-3">Unripe</th>
                  <th className="py-2 pr-3">Overripe</th>
                  <th className="py-2">Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {analyses.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-3 text-stone-600">{new Date(a.analyzed_at).toLocaleString()}</td>
                    <td className="py-2 pr-3 font-semibold text-stone-900">{a.section_name}</td>
                    <td className="py-2 pr-3 truncate max-w-[140px]">{a.original_filename}</td>
                    <td className="py-2 pr-3">{a.analysis_mode}</td>
                    <td className="py-2 pr-3">{a.total_cherries}</td>
                    <td className="py-2 pr-3 font-semibold text-rose-700">{a.red_pct}%</td>
                    <td className="py-2 pr-3 text-amber-700">{a.yellow_pct}%</td>
                    <td className="py-2 pr-3 text-emerald-700">{a.green_pct}%</td>
                    <td className="py-2 pr-3 text-stone-800">{a.dark_brown_pct}%</td>
                    <td className="py-2 font-bold">{a.plant_ripeness_score}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === 'cycles' && (
        <div className="card-mobile overflow-x-auto">
          {harvestOps.length === 0 ? (
            <p className="text-xs text-stone-500 py-6 text-center">No harvest cycles recorded yet.</p>
          ) : (
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3">Cycle</th>
                  <th className="py-2 pr-3">Section</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Started</th>
                  <th className="py-2 pr-3">Completed</th>
                  <th className="py-2 pr-3">Harvested</th>
                  <th className="py-2 pr-3">Days</th>
                  <th className="py-2">Worker-Days</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {harvestOps.map((op) => (
                  <tr key={op.id}>
                    <td className="py-2 pr-3 font-semibold">Cycle #{op.cycle_number ?? 1}</td>
                    <td className="py-2 pr-3 font-semibold text-stone-900">{op.section_name}</td>
                    <td className="py-2 pr-3 capitalize">{op.status.replace('_', ' ')}</td>
                    <td className="py-2 pr-3 text-stone-600">{op.start_date ? new Date(op.start_date).toLocaleDateString() : '—'}</td>
                    <td className="py-2 pr-3 text-stone-600">{op.completed_at ? new Date(op.completed_at).toLocaleDateString() : '—'}</td>
                    <td className="py-2 pr-3 font-bold text-emerald-800">{op.actual_harvested_kg} kg</td>
                    <td className="py-2 pr-3">{op.total_working_days}</td>
                    <td className="py-2">{op.total_worker_days}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === 'harvest' && (
        <div className="card-mobile overflow-x-auto">
          {harvestLogs.length === 0 ? (
            <p className="text-xs text-stone-500 py-6 text-center">No daily harvest logs recorded yet.</p>
          ) : (
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Section</th>
                  <th className="py-2 pr-3">Present / Absent</th>
                  <th className="py-2 pr-3">Harvested (kg)</th>
                  <th className="py-2 pr-3">Hours</th>
                  <th className="py-2">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {harvestLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 pr-3 text-stone-600">{l.log_date}</td>
                    <td className="py-2 pr-3 font-semibold text-stone-900">{l.section_name}</td>
                    <td className="py-2 pr-3">{l.workers_present} / {l.workers_absent}</td>
                    <td className="py-2 pr-3 font-bold text-emerald-800">{l.quantity_kg} kg</td>
                    <td className="py-2 pr-3">{l.working_hours}h</td>
                    <td className="py-2 text-stone-600">{l.notes || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === 'labour' && (
        <div className="card-mobile space-y-3">
          {labourHistory.length === 0 ? (
            <p className="text-xs text-stone-500 py-6 text-center">No confirmed labour allocations yet.</p>
          ) : (
            labourHistory.map((item) => (
              <div key={item.id} className="p-3 rounded-xl bg-stone-50 border border-stone-200 text-xs">
                <div className="flex justify-between font-semibold text-stone-900">
                  <span>Plan #{item.id} ({item.status}) — {item.total_allocated_workers}/{item.total_available_workers} workers</span>
                  <span className="text-stone-500 font-normal">{new Date(item.created_at).toLocaleString()}</span>
                </div>
                <div className="flex flex-wrap gap-2 mt-2">
                  {item.allocations.map((a) => (
                    <span key={a.section_id} className="px-2 py-0.5 rounded bg-white border border-stone-200">
                      {a.section_name}: <strong>{a.assigned_workers}</strong>
                    </span>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === 'attendance' && (
        <div className="card-mobile overflow-x-auto">
          {attendance.length === 0 ? (
            <p className="text-xs text-stone-500 py-6 text-center">No attendance records recorded yet.</p>
          ) : (
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Worker</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {attendance.map((att) => (
                  <tr key={att.id}>
                    <td className="py-2 pr-3 text-stone-600">{att.attendance_date}</td>
                    <td className="py-2 pr-3 font-semibold text-stone-900">{att.worker_name}</td>
                    <td className="py-2 capitalize">{att.status.replace('_', ' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
};
