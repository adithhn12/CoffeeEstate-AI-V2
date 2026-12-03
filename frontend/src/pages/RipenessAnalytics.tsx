import React, { useState, useEffect } from 'react';
import { BarChart3, Info, Trees, CheckCircle2, AlertTriangle } from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  LineChart,
  Line,
} from 'recharts';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { AnalyticsOverview } from '../types';

export const RipenessAnalytics: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (user) {
      setLoading(true);
      api.getAnalyticsOverview()
        .then(setData)
        .finally(() => setLoading(false));
    }
  }, [user]);

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in to view estate-wide ripeness analytics.
      </div>
    );
  }

  if (loading && !data) {
    return <div className="p-8 text-center text-sm text-stone-500">Computing estate analytics…</div>;
  }

  if (!data) return null;

  const { estate, summary, sections, trend_history } = data;

  const sectionChartData = sections.map((s) => ({
    name: s.name,
    Ripe: s.latest_analysis ? s.latest_analysis.red_pct : 0,
    'Semi-Ripe': s.latest_analysis ? s.latest_analysis.yellow_pct : 0,
    Unripe: s.latest_analysis ? s.latest_analysis.green_pct : 0,
    Overripe: s.latest_analysis ? s.latest_analysis.dark_brown_pct : 0,
  }));

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      <div>
        <h1 className="text-2xl font-bold text-stone-900 flex items-center gap-2">
          <BarChart3 className="text-emerald-700" size={24} /> Estate-Wide Ripeness Analytics
        </h1>
        <p className="text-xs text-stone-600 mt-1">
          Acreage-weighted ripeness aggregation across {estate.name} ({estate.total_acres} acres, {summary.total_sections} sections).
        </p>
      </div>

      {/* Coverage & Weighting Notice */}
      <div className="p-4 bg-sky-50 border border-sky-200 rounded-2xl flex items-start gap-3 text-xs text-sky-950">
        <Info size={18} className="text-sky-700 shrink-0 mt-0.5" />
        <div>
          <p className="font-bold">Weighted Sampling & Coverage Notice</p>
          <p className="mt-0.5">{summary.weighting_note}</p>
        </div>
      </div>

      {/* Estate KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="card-mobile">
          <span className="text-[11px] text-stone-500 block">Total Cherries</span>
          <span className="text-xl font-bold text-stone-900">{summary.total_detected_cherries}</span>
        </div>
        <div className="card-mobile">
          <span className="text-[11px] text-rose-700 block">Estate Ripe</span>
          <span className="text-xl font-bold text-rose-700">{summary.weighted_ripe_pct}%</span>
        </div>
        <div className="card-mobile">
          <span className="text-[11px] text-amber-700 block">Semi-Ripe</span>
          <span className="text-xl font-bold text-amber-600">{summary.weighted_semi_ripe_pct}%</span>
        </div>
        <div className="card-mobile">
          <span className="text-[11px] text-emerald-700 block">Unripe</span>
          <span className="text-xl font-bold text-emerald-700">{summary.weighted_unripe_pct}%</span>
        </div>
        <div className="card-mobile">
          <span className="text-[11px] text-stone-700 block">Overripe</span>
          <span className="text-xl font-bold text-stone-900">{summary.weighted_overripe_pct}%</span>
        </div>
        <div className="card-mobile">
          <span className="text-[11px] text-stone-500 block">Section Coverage</span>
          <span className="text-xl font-bold text-stone-900">{summary.section_coverage_pct}%</span>
        </div>
      </div>

      {/* Readiness Buckets */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
        <div className="card-mobile flex items-center gap-3">
          <CheckCircle2 className="text-emerald-600" size={20} />
          <div>
            <span className="text-stone-500 block">Harvest Ready</span>
            <span className="text-lg font-bold text-stone-900">{summary.harvest_ready_sections} sections</span>
          </div>
        </div>
        <div className="card-mobile flex items-center gap-3">
          <Trees className="text-amber-600" size={20} />
          <div>
            <span className="text-stone-500 block">Approaching</span>
            <span className="text-lg font-bold text-stone-900">{summary.approaching_sections} sections</span>
          </div>
        </div>
        <div className="card-mobile flex items-center gap-3">
          <Trees className="text-sky-600" size={20} />
          <div>
            <span className="text-stone-500 block">Monitoring</span>
            <span className="text-lg font-bold text-stone-900">{summary.monitoring_sections} sections</span>
          </div>
        </div>
        <div className="card-mobile flex items-center gap-3">
          <AlertTriangle className="text-rose-600" size={20} />
          <div>
            <span className="text-stone-500 block">Outdated / Unanalyzed</span>
            <span className="text-lg font-bold text-stone-900">
              {summary.outdated_sections + summary.unanalyzed_sections} sections
            </span>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">Section-Wise Ripeness Comparison</h2>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sectionChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="Ripe" stackId="a" fill="#ef4444" />
                <Bar dataKey="Semi-Ripe" stackId="a" fill="#f59e0b" />
                <Bar dataKey="Unripe" stackId="a" fill="#10b981" />
                <Bar dataKey="Overripe" stackId="a" fill="#78350f" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">Ripeness Trends Over Time</h2>
          {trend_history.length === 0 ? (
            <div className="h-72 flex items-center justify-center text-xs text-stone-500">
              Upload section analyses to visualize estate ripeness trends over time.
            </div>
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend_history}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="ripe_pct" name="Ripe %" stroke="#ef4444" strokeWidth={2.5} />
                  <Line type="monotone" dataKey="ripeness_score" name="Ripeness Score" stroke="#2563eb" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
