import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  MapPin,
  Trees,
  Users,
  ScanEye,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ArrowRight,
  BarChart3,
  Briefcase,
  Sparkles,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { AnalyticsOverview, ImageAnalysis } from '../types';
import { AuthModal } from '../components/AuthModal';

export const Dashboard: React.FC = () => {
  const { user } = useAuth();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [recentAnalyses, setRecentAnalyses] = useState<ImageAnalysis[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [authModal, setAuthModal] = useState<{ open: boolean; mode: 'login' | 'register' }>({
    open: false,
    mode: 'register',
  });

  useEffect(() => {
    if (user) {
      loadDashboard();
    } else {
      setOverview(null);
      setRecentAnalyses([]);
    }
  }, [user]);

  const loadDashboard = async () => {
    try {
      setLoading(true);
      setError(null);
      const [ov, hist] = await Promise.all([
        api.getAnalyticsOverview(),
        api.getAnalysisHistory().catch(() => []),
      ]);
      setOverview(ov);
      setRecentAnalyses(hist.slice(0, 5));
    } catch (err: any) {
      setError(err.message || 'Failed to load dashboard data.');
    } finally {
      setLoading(false);
    }
  };

  if (!user) {
    return (
      <div className="max-w-5xl mx-auto space-y-6 pb-12">
        <div className="card-mobile p-8 bg-gradient-to-br from-estate-900 to-estate-950 text-white border-estate-800">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="space-y-3 max-w-2xl">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/20 text-emerald-300 text-xs font-semibold border border-emerald-500/30">
                <Sparkles size={14} /> Faster R-CNN ResNet50-FPN Powered
              </span>
              <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
                Coffee Estate AI — Harvest & Ripeness Management
              </h1>
              <p className="text-sm text-estate-200 leading-relaxed">
                Register your coffee estate to manage sections, track cherry ripeness progression over time,
                monitor analysis freshness, and generate explainable workforce allocation recommendations.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-3 shrink-0">
              <button
                onClick={() => setAuthModal({ open: true, mode: 'register' })}
                className="px-5 py-3 bg-emerald-500 hover:bg-emerald-400 text-estate-950 font-bold rounded-xl text-sm transition cursor-pointer"
              >
                Register Your Estate
              </button>
              <Link
                to="/analysis"
                className="px-5 py-3 bg-white/10 hover:bg-white/20 text-white font-semibold rounded-xl text-sm text-center transition"
              >
                Try Quick Analysis
              </Link>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="card-mobile space-y-2">
            <Trees className="text-emerald-700" size={22} />
            <h3 className="font-bold text-stone-900">Estate & Section Tracking</h3>
            <p className="text-xs text-stone-600">
              Auto-generate estate sections on signup, track acreage, and monitor dynamic analysis freshness.
            </p>
          </div>
          <div className="card-mobile space-y-2">
            <ScanEye className="text-emerald-700" size={22} />
            <h3 className="font-bold text-stone-900">Cherry Ripeness Detection</h3>
            <p className="text-xs text-stone-600">
              Analyze branch close-ups or tiled whole-plant canopies into ripe, semi-ripe, unripe, and overripe shares.
            </p>
          </div>
          <div className="card-mobile space-y-2">
            <Briefcase className="text-emerald-700" size={22} />
            <h3 className="font-bold text-stone-900">Intelligent Labour Allocation</h3>
            <p className="text-xs text-stone-600">
              Distribute available workers across sections using acreage, ripeness urgency, and freshness rules.
            </p>
          </div>
        </div>

        <AuthModal
          isOpen={authModal.open}
          onClose={() => setAuthModal({ ...authModal, open: false })}
          defaultMode={authModal.mode}
        />
      </div>
    );
  }

  if (loading && !overview) {
    return <div className="p-8 text-center text-stone-500 text-sm">Loading estate dashboard…</div>;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-2xl text-rose-800 text-sm">
        {error}
      </div>
    );
  }

  if (!overview) return null;

  const { estate, summary, sections } = overview;
  const pendingSections = sections.filter(
    (s) => s.freshness_status === 'Outdated' || s.freshness_status === 'Not Analysed'
  );
  const monitoringDueSections = sections.filter((s) => s.daily_monitoring_due);

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-emerald-800 uppercase tracking-wider">
            <MapPin size={14} /> {estate.location}
          </div>
          <h1 className="text-2xl font-bold text-stone-900 tracking-tight mt-0.5">{estate.name}</h1>
          <p className="text-xs text-stone-500 mt-0.5">
            {estate.coffee_variety} · {estate.total_acres} acres · {estate.num_sections} sections
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/analysis" className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5">
            <ScanEye size={15} /> Analyze Section
          </Link>
          <Link to="/labour" className="btn-touch-secondary py-2 px-4 text-xs flex items-center gap-1.5">
            <Briefcase size={15} /> Labour Plan
          </Link>
        </div>
      </div>

      {/* Daily Ripeness Monitoring Reminders (only non-harvesting Monitoring sections) */}
      {monitoringDueSections.length > 0 && (
        <div className="p-4 bg-sky-50 border border-sky-200 rounded-2xl space-y-2.5 text-xs text-sky-950">
          <div className="flex items-center gap-2 font-bold">
            <Clock size={16} className="text-sky-700" />
            <span>Daily Ripeness Monitoring Due ({monitoringDueSections.length} section{monitoringDueSections.length > 1 ? 's' : ''})</span>
          </div>
          <p className="text-sky-900">
            End-of-day check: upload fresh images for non-harvesting sections in Monitoring status to track day-to-day ripeness without estimating by time.
          </p>
          <div className="flex flex-wrap gap-2">
            {monitoringDueSections.map((sec) => (
              <Link
                key={sec.id}
                to={`/analysis?sectionId=${sec.id}`}
                className="px-3 py-1.5 bg-white hover:bg-sky-100 border border-sky-300 rounded-lg font-semibold text-sky-900 flex items-center gap-1.5"
              >
                <ScanEye size={13} />
                {sec.name} ({sec.latest_analysis ? `${sec.latest_analysis.red_pct}% ripe · Last ${sec.last_analysis_date}` : 'Not analysed'})
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Outdated / Unanalyzed Warnings */}
      {pendingSections.length > 0 && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <AlertTriangle className="text-amber-600 shrink-0 mt-0.5" size={18} />
            <div className="text-xs text-amber-900">
              <p className="font-bold">
                {pendingSections.length} section{pendingSections.length > 1 ? 's require' : ' requires'} fresh ripeness analysis
              </p>
              <p className="mt-0.5 text-amber-800">
                {pendingSections.map((s) => `${s.name} (${s.freshness_status})`).join(', ')}. Outdated or unanalyzed sections are excluded from labour recommendations until updated.
              </p>
            </div>
          </div>
          <Link
            to="/analysis"
            className="px-3 py-1.5 bg-amber-700 hover:bg-amber-800 text-white rounded-lg text-xs font-semibold shrink-0 self-start sm:self-center"
          >
            Upload Fresh Photos
          </Link>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card-mobile">
          <div className="flex items-center justify-between text-xs text-stone-500">
            <span>Estate Area & Sections</span>
            <Trees size={16} className="text-emerald-700" />
          </div>
          <div className="text-2xl font-bold text-stone-900 mt-1">{estate.total_acres} ac</div>
          <div className="text-xs text-stone-500 mt-1">
            {summary.total_sections} sections ({summary.analysed_sections} analysed)
          </div>
        </div>

        <div className="card-mobile">
          <div className="flex items-center justify-between text-xs text-stone-500">
            <span>Weighted Ripe Share</span>
            <BarChart3 size={16} className="text-rose-600" />
          </div>
          <div className="text-2xl font-bold text-rose-700 mt-1">{summary.weighted_ripe_pct}%</div>
          <div className="text-xs text-stone-500 mt-1">
            Score: {summary.weighted_ripeness_score}/100 · {summary.harvest_ready_sections} harvest-ready
          </div>
        </div>

        <div className="card-mobile">
          <div className="flex items-center justify-between text-xs text-stone-500">
            <span>Workforce Summary</span>
            <Users size={16} className="text-sky-700" />
          </div>
          <div className="text-2xl font-bold text-stone-900 mt-1">
            {estate.assigned_workers} / {estate.available_workers}
          </div>
          <div className="text-xs text-stone-500 mt-1">
            Assigned / Available ({estate.total_workers} total)
          </div>
        </div>

        <div className="card-mobile">
          <div className="flex items-center justify-between text-xs text-stone-500">
            <span>Current Cycle Harvest</span>
            <Clock size={16} className="text-amber-600" />
          </div>
          <div className="text-2xl font-bold text-emerald-700 mt-1">
            {overview.harvest_summary?.current_cycle_harvested_kg ?? 0} kg
          </div>
          <div className="text-xs text-stone-500 mt-1">
            Cumulative: {overview.harvest_summary?.total_harvested_kg ?? 0} kg · {overview.harvest_summary?.active_operations_count ?? 0} active · {overview.harvest_summary?.completed_operations_count ?? 0} completed
          </div>
        </div>
      </div>

      {/* Sections Readiness Grid + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <div className="lg:col-span-2 card-mobile space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-stone-900">Section Status & Harvest Readiness</h2>
            <Link to="/estate" className="text-xs font-semibold text-emerald-800 hover:underline flex items-center gap-1">
              Manage Sections <ArrowRight size={13} />
            </Link>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3 whitespace-nowrap">Section</th>
                  <th className="py-2 pr-3 whitespace-nowrap">Area</th>
                  <th className="py-2 pr-3 whitespace-nowrap">Ripe %</th>
                  <th className="py-2 pr-3 whitespace-nowrap">Priority / Stage</th>
                  <th className="py-2 pr-3 whitespace-nowrap">Freshness</th>
                  <th className="py-2 pr-3 whitespace-nowrap">Harvested</th>
                  <th className="py-2 text-right whitespace-nowrap">Workers</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {sections.map((sec) => (
                  <tr key={sec.id} className="hover:bg-stone-50">
                    <td className="py-2.5 pr-3 font-semibold text-stone-900 whitespace-nowrap">
                      <Link to={`/estate/sections/${sec.id}`} className="hover:text-emerald-800 hover:underline">
                        {sec.name}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-3 text-stone-600 whitespace-nowrap">
                      {sec.area_acres ? `${sec.area_acres} ac` : 'Unspecified'}
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-rose-700 whitespace-nowrap">
                      {sec.latest_analysis ? `${sec.latest_analysis.red_pct}%` : '—'}
                    </td>
                    <td className="py-2.5 pr-3 text-stone-700">
                      {sec.workflow_stage || sec.harvest_priority}
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                          sec.freshness_status === 'Updated'
                            ? 'bg-emerald-50 text-emerald-800'
                            : sec.freshness_status === 'Due Soon'
                            ? 'bg-amber-50 text-amber-800'
                            : sec.freshness_status === 'Outdated'
                            ? 'bg-rose-50 text-rose-800'
                            : 'bg-stone-100 text-stone-600'
                        }`}
                      >
                        {sec.freshness_status === 'Updated' && <CheckCircle2 size={11} />}
                        {sec.freshness_status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 font-medium text-stone-700 whitespace-nowrap">
                      <span className="block">{sec.current_cycle_harvested_kg ?? 0} kg</span>
                      {(sec.cumulative_harvested_kg ?? 0) > 0 && (
                        <span className="text-[10px] text-stone-500 block">
                          Total: {sec.cumulative_harvested_kg} kg
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 text-right font-semibold text-stone-900 whitespace-nowrap">{sec.assigned_workers}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card-mobile space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-stone-900">Recent Analyses</h2>
            <Link to="/reports" className="text-xs font-semibold text-emerald-800 hover:underline">
              View All
            </Link>
          </div>
          {recentAnalyses.length === 0 ? (
            <div className="text-xs text-stone-500 py-6 text-center">
              No analyses recorded yet. Upload images in Ripeness Analysis to get started.
            </div>
          ) : (
            <div className="space-y-3">
              {recentAnalyses.map((item) => (
                <div key={item.id} className="p-3 rounded-xl bg-stone-50 border border-stone-200 text-xs">
                  <div className="flex items-center justify-between font-semibold text-stone-900">
                    <span className="truncate max-w-[160px]">{item.original_filename}</span>
                    <span className="text-rose-700">{item.evaluable_red_pct ?? item.red_pct}% ripe</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-stone-500 mt-1">
                    <span>{item.total_cherries} cherries · {item.analysis_mode}</span>
                    <span>{new Date(item.analyzed_at).toLocaleDateString()}</span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {overview.harvest_summary?.recent_harvest_logs && overview.harvest_summary.recent_harvest_logs.length > 0 && (
            <div className="pt-3 border-t border-stone-200 space-y-2">
              <div className="flex items-center justify-between text-xs font-bold text-stone-900">
                <span>Recent Harvest Logs</span>
                <Link to="/harvest" className="text-emerald-800 hover:underline font-semibold">Open Harvest</Link>
              </div>
              {overview.harvest_summary.recent_harvest_logs.slice(0, 3).map((hl) => (
                <div key={hl.id} className="flex items-center justify-between text-xs p-2 rounded-lg bg-emerald-50/70 border border-emerald-200">
                  <span className="font-semibold text-stone-900">{hl.section_name}</span>
                  <span className="text-emerald-800 font-bold">{hl.quantity_kg} kg ({hl.log_date})</span>
                </div>
              ))}
            </div>
          )}

          {overview.harvest_summary?.latest_labour_allocation && (
            <div className="pt-3 border-t border-stone-200 text-xs flex items-center justify-between">
              <span className="text-stone-600">Latest Labour Plan</span>
              <span className="font-semibold text-stone-900">
                {overview.harvest_summary.latest_labour_allocation.total_allocated_workers}/
                {overview.harvest_summary.latest_labour_allocation.total_available_workers} assigned
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
