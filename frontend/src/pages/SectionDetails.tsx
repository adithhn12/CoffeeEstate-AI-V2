import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowLeft,
  ScanEye,
  Users,
  Clock,
  AlertTriangle,
  TrendingUp,
  Trash2,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { api } from '../api/client';
import { SectionDetailResponse } from '../types';

export const SectionDetails: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [detail, setDetail] = useState<SectionDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (id) loadDetail(parseInt(id, 10));
  }, [id]);

  const loadDetail = async (secId: number) => {
    try {
      setLoading(true);
      const res = await api.getSectionDetails(secId);
      setDetail(res);
    } catch (err: any) {
      setError(err.message || 'Failed to load section details');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteAnalysis = async (analysisId: number) => {
    if (!window.confirm('Delete this image analysis and recalculate section ripeness average?')) return;
    try {
      await api.deleteAnalysis(analysisId);
      if (id) await loadDetail(parseInt(id, 10));
    } catch (err: any) {
      setError(err.message || 'Failed to delete analysis');
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-sm text-stone-500">Loading section details…</div>;
  }

  if (error || !detail) {
    return (
      <div className="max-w-4xl mx-auto p-6 bg-rose-50 border border-rose-200 rounded-2xl text-rose-800 text-sm">
        {error || 'Section not found'}
      </div>
    );
  }

  const { section, history, assigned_worker_list } = detail;
  const la = section.latest_analysis;

  const chartData = [...history]
    .reverse()
    .map((h) => ({
      date: new Date(h.analyzed_at).toLocaleDateString(),
      Ripe: h.red_pct,
      'Semi-Ripe': h.yellow_pct,
      Unripe: h.green_pct,
      Overripe: h.dark_brown_pct,
    }));

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <Link to="/estate" className="text-xs font-semibold text-emerald-800 hover:underline inline-flex items-center gap-1 mb-1">
            <ArrowLeft size={13} /> Back to Estate & Sections
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-stone-900">{section.name}</h1>
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                section.freshness_status === 'Updated'
                  ? 'bg-emerald-50 text-emerald-800'
                  : section.freshness_status === 'Due Soon'
                  ? 'bg-amber-50 text-amber-800'
                  : section.freshness_status === 'Outdated'
                  ? 'bg-rose-50 text-rose-800'
                  : 'bg-stone-100 text-stone-600'
              }`}
            >
              {section.freshness_status}
            </span>
          </div>
          <p className="text-xs text-stone-500 mt-1">
            {section.area_acres ? `${section.area_acres} acres` : 'Acreage unspecified'} · {section.coffee_variety} · Stage: <strong>{section.workflow_stage || section.harvest_priority}</strong>
          </p>
        </div>

        <Link to={`/analysis?sectionId=${section.id}`} className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5 self-start">
          <ScanEye size={15} /> Run New Analysis
        </Link>
      </div>

      {(section.freshness_status === 'Outdated' || section.freshness_status === 'Not Analysed') && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-2xl flex items-center gap-3 text-xs text-amber-900">
          <AlertTriangle size={18} className="text-amber-600 shrink-0" />
          <span>
            This section is <strong>{section.freshness_status}</strong>. Upload fresh coffee cherry images to ensure accurate harvest priority and labour recommendations.
          </span>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="card-mobile">
          <span className="text-xs text-stone-500">Latest Cherries Detected</span>
          <div className="text-2xl font-bold text-stone-900 mt-1">{la ? la.total_cherries : 0}</div>
        </div>
        <div className="card-mobile">
          <span className="text-xs text-stone-500">Ripeness Score</span>
          <div className="text-2xl font-bold text-rose-700 mt-1">{la ? `${la.plant_ripeness_score}/100` : '—'}</div>
        </div>
        <div className="card-mobile">
          <span className="text-xs text-stone-500 flex items-center gap-1"><Users size={12} /> Assigned Workers</span>
          <div className="text-2xl font-bold text-stone-900 mt-1">{section.assigned_workers}</div>
        </div>
        <div className="card-mobile">
          <span className="text-xs text-stone-500 flex items-center gap-1"><Clock size={12} /> Total Analyses</span>
          <div className="text-2xl font-bold text-stone-900 mt-1">{section.analysis_count}</div>
        </div>
      </div>

      {/* Aggregated Section Ripeness */}
      {la && (
        <div className="card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">
            Aggregated Section Ripeness ({la.image_count || section.analysis_count} valid image{(la.image_count || section.analysis_count) === 1 ? '' : 's'} · Updated {new Date(la.analyzed_at).toLocaleString()})
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200">
              <span className="text-rose-800 font-semibold block">Ripe (Red)</span>
              <span className="text-xl font-bold text-rose-900">{la.red_pct}%</span>
              <span className="text-[11px] text-rose-700 block">{la.red_count} cherries</span>
            </div>
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200">
              <span className="text-amber-800 font-semibold block">Semi-Ripe (Yellow)</span>
              <span className="text-xl font-bold text-amber-900">{la.yellow_pct}%</span>
              <span className="text-[11px] text-amber-700 block">{la.yellow_count} cherries</span>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <span className="text-emerald-800 font-semibold block">Unripe (Green)</span>
              <span className="text-xl font-bold text-emerald-900">{la.green_pct}%</span>
              <span className="text-[11px] text-emerald-700 block">{la.green_count} cherries</span>
            </div>
            <div className="p-3 rounded-xl bg-stone-100 border border-stone-300">
              <span className="text-stone-800 font-semibold block">Overripe (Brown)</span>
              <span className="text-xl font-bold text-stone-900">{la.dark_brown_pct}%</span>
              <span className="text-[11px] text-stone-600 block">{la.dark_brown_count} cherries</span>
            </div>
          </div>
          {la.maturity_notes && <p className="text-xs text-stone-600 whitespace-pre-line">{la.maturity_notes}</p>}
        </div>
      )}

      {/* Post-Harvest Ripeness Comparison */}
      {detail.ripeness_comparison && (
        <div className="card-mobile space-y-2">
          <h2 className="font-bold text-stone-900 text-sm">Ripeness Change Since Previous Analysis</h2>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="p-2.5 rounded-xl bg-stone-50 border border-stone-200">
              <span className="text-stone-500 block text-[11px]">Ripe Delta</span>
              <span className="font-bold text-rose-700">
                {detail.ripeness_comparison.delta_ripe_pct >= 0 ? '+' : ''}{detail.ripeness_comparison.delta_ripe_pct}%
              </span>
            </div>
            <div className="p-2.5 rounded-xl bg-stone-50 border border-stone-200">
              <span className="text-stone-500 block text-[11px]">Semi-Ripe Delta</span>
              <span className="font-bold text-amber-700">
                {detail.ripeness_comparison.delta_semi_ripe_pct >= 0 ? '+' : ''}{detail.ripeness_comparison.delta_semi_ripe_pct}%
              </span>
            </div>
            <div className="p-2.5 rounded-xl bg-stone-50 border border-stone-200">
              <span className="text-stone-500 block text-[11px]">Unripe Delta</span>
              <span className="font-bold text-emerald-700">
                {detail.ripeness_comparison.delta_unripe_pct >= 0 ? '+' : ''}{detail.ripeness_comparison.delta_unripe_pct}%
              </span>
            </div>
            <div className="p-2.5 rounded-xl bg-stone-50 border border-stone-200">
              <span className="text-stone-500 block text-[11px]">Overripe Delta</span>
              <span className="font-bold text-stone-800">
                {detail.ripeness_comparison.delta_overripe_pct >= 0 ? '+' : ''}{detail.ripeness_comparison.delta_overripe_pct}%
              </span>
            </div>
            <div className="p-2.5 rounded-xl bg-stone-50 border border-stone-200">
              <span className="text-stone-500 block text-[11px]">Score Change</span>
              <span className="font-bold text-stone-900">
                {detail.ripeness_comparison.delta_score >= 0 ? '+' : ''}{detail.ripeness_comparison.delta_score} pts
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Section Harvest Operations */}
      {detail.harvest_operations && detail.harvest_operations.length > 0 && (
        <div className="card-mobile space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-stone-900 text-sm">
              Harvest Cycles ({detail.harvest_operations.length}) · Current: {section.current_cycle_harvested_kg ?? 0} kg · Cumulative: {section.cumulative_harvested_kg ?? 0} kg
            </h2>
            <Link to="/harvest" className="text-xs font-semibold text-emerald-800 hover:underline">Manage Harvest →</Link>
          </div>
          {detail.harvest_operations.map((op) => (
            <div key={op.id} className="p-3 rounded-xl bg-stone-50 border border-stone-200 text-xs space-y-2">
              <div className="flex flex-wrap justify-between gap-2 font-semibold">
                <span>Cycle #{op.cycle_number ?? 1} — <span className="capitalize">{op.status.replace('_', ' ')}</span></span>
                <span className="text-emerald-800">
                  {op.actual_harvested_kg} kg harvested
                  {op.expected_target_kg ? ` / ${op.expected_target_kg} kg target (${op.progress_pct}%, ${op.remaining_kg} kg remaining)` : ''}
                </span>
              </div>
              {op.daily_logs.length > 0 && (
                <div className="text-[11px] text-stone-600">
                  {op.total_working_days} working day(s) · {op.total_worker_days} worker-days · Avg {op.avg_kg_per_worker_day} kg/worker-day
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Day-by-Day Ripeness Progression */}
      {detail.daily_trend && detail.daily_trend.length > 0 && (
        <div className="card-mobile space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-stone-900 text-sm">Day-by-Day Measured Ripeness</h2>
            <span className="text-[11px] text-stone-500">
              {section.daily_monitoring_due ? 'Daily monitoring check due today' : section.is_monitoring ? 'Monitoring up to date' : section.workflow_stage}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 text-[11px] uppercase">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Images</th>
                  <th className="py-2 pr-3">Cherries</th>
                  <th className="py-2 pr-3">Ripe %</th>
                  <th className="py-2 pr-3">Day Change</th>
                  <th className="py-2 pr-3">Semi-Ripe %</th>
                  <th className="py-2">Unripe %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {detail.daily_trend.map((d) => (
                  <tr key={d.date}>
                    <td className="py-2 pr-3 font-medium text-stone-900">{d.date}</td>
                    <td className="py-2 pr-3">{d.image_count}</td>
                    <td className="py-2 pr-3">{d.total_cherries}</td>
                    <td className="py-2 pr-3 font-semibold text-rose-700">{d.ripe_pct}%</td>
                    <td className="py-2 pr-3 font-semibold">
                      {d.delta_ripe_from_prev_day === null ? (
                        <span className="text-stone-400">—</span>
                      ) : (
                        <span className={d.delta_ripe_from_prev_day >= 0 ? 'text-rose-700' : 'text-emerald-700'}>
                          {d.delta_ripe_from_prev_day >= 0 ? '+' : ''}{d.delta_ripe_from_prev_day}%
                        </span>
                      )}
                    </td>
                    <td className="py-2 pr-3 text-amber-700">{d.semi_ripe_pct}%</td>
                    <td className="py-2 text-emerald-700">{d.unripe_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Progression Chart */}
      {chartData.length > 0 && (
        <div className="card-mobile space-y-3">
          <div className="flex items-center gap-2 font-bold text-stone-900 text-sm">
            <TrendingUp size={16} className="text-emerald-700" />
            <span>Ripeness Progression Over Time</span>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="Ripe" stroke="#ef4444" strokeWidth={2.5} />
                <Line type="monotone" dataKey="Semi-Ripe" stroke="#f59e0b" strokeWidth={2} />
                <Line type="monotone" dataKey="Unripe" stroke="#10b981" strokeWidth={2} />
                <Line type="monotone" dataKey="Overripe" stroke="#78350f" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Assigned Workers & Analysis History */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">Assigned Workers ({assigned_worker_list.length})</h2>
          {assigned_worker_list.length === 0 ? (
            <p className="text-xs text-stone-500">No individual workers currently assigned to this section.</p>
          ) : (
            <div className="space-y-2">
              {assigned_worker_list.map((w) => (
                <div key={w.id} className="p-2.5 rounded-xl bg-stone-50 border border-stone-200 text-xs flex justify-between">
                  <span className="font-semibold text-stone-900">{w.name}</span>
                  <span className="text-stone-500 font-mono">{w.worker_code}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-2 card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">Complete Analysis History</h2>
          {history.length === 0 ? (
            <p className="text-xs text-stone-500">No analyses yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500 text-[11px] uppercase">
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Image</th>
                    <th className="py-2 pr-3">Cherries</th>
                    <th className="py-2 pr-3">Ripe</th>
                    <th className="py-2 pr-3">Semi</th>
                    <th className="py-2 pr-3">Unripe</th>
                    <th className="py-2 pr-3">Overripe</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {history.map((h) => (
                    <tr key={h.id}>
                      <td className="py-2 pr-3 text-stone-600">{new Date(h.analyzed_at).toLocaleString()}</td>
                      <td className="py-2 pr-3 font-medium text-stone-900 truncate max-w-[140px]">{h.original_filename}</td>
                      <td className="py-2 pr-3">{h.total_cherries}</td>
                      <td className="py-2 pr-3 font-semibold text-rose-700">{h.red_pct}%</td>
                      <td className="py-2 pr-3 text-amber-700">{h.yellow_pct}%</td>
                      <td className="py-2 pr-3 text-emerald-700">{h.green_pct}%</td>
                      <td className="py-2 pr-3 text-stone-800">{h.dark_brown_pct}%</td>
                      <td className="py-2 text-right">
                        <button
                          onClick={() => handleDeleteAnalysis(h.id)}
                          className="p-1 text-stone-400 hover:text-rose-600 cursor-pointer"
                          title="Delete analysis and recalculate section average"
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
