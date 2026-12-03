import React, { useState, useEffect } from 'react';
import {
  Briefcase,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  ShieldAlert,
  History,
  Check,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { LabourRecommendationResponse, LabourHistoryItem } from '../types';

export const LabourOptimisation: React.FC = () => {
  const { user } = useAuth();
  const [rec, setRec] = useState<LabourRecommendationResponse | null>(null);
  const [manualCounts, setManualCounts] = useState<Record<number, number>>({});
  const [allowOverride, setAllowOverride] = useState(false);
  const [overrideReason, setOverrideReason] = useState('');
  const [history, setHistory] = useState<LabourHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      fetchRecommendation(false);
      loadHistory();
    }
  }, [user]);

  const fetchRecommendation = async (overrideFlag: boolean) => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.recommendLabour(overrideFlag, overrideReason || undefined);
      setRec(res);
      const initCounts: Record<number, number> = {};
      res.sections.forEach((s) => {
        initCounts[s.section_id] = s.recommended_workers;
      });
      setManualCounts(initCounts);
    } catch (err: any) {
      setError(err.message || 'Failed to generate recommendation.');
    } finally {
      setLoading(false);
    }
  };

  const loadHistory = async () => {
    try {
      const h = await api.getLabourHistory();
      setHistory(h);
    } catch {
      // ignore
    }
  };

  const totalAssignedInDraft = Object.values(manualCounts).reduce((a, b) => a + (b || 0), 0);
  const availableWorkers = rec?.available_workers ?? 0;
  const remainingWorkers = availableWorkers - totalAssignedInDraft;

  const handleConfirm = async () => {
    if (!rec) return;
    if (totalAssignedInDraft > availableWorkers) {
      setError(`Total assigned (${totalAssignedInDraft}) exceeds available workforce (${availableWorkers}).`);
      return;
    }
    try {
      setConfirming(true);
      setError(null);
      setSuccess(null);
      const payload = {
        allocations: rec.sections.map((s) => ({
          section_id: s.section_id,
          assigned_workers: manualCounts[s.section_id] ?? 0,
        })),
        allow_outdated_override: allowOverride,
        override_reason: allowOverride ? (overrideReason || 'Admin override confirmed') : undefined,
        apply_to_workers: true,
      };
      const res = await api.confirmLabour(payload);
      setSuccess(`${res.message} (${res.total_allocated_workers} workers allocated).`);
      await Promise.all([fetchRecommendation(allowOverride), loadHistory()]);
    } catch (err: any) {
      setError(err.message || 'Confirmation failed.');
    } finally {
      setConfirming(false);
    }
  };

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in to access Labour Optimisation.
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-stone-900 flex items-center gap-2">
            <Briefcase className="text-emerald-700" size={24} /> Intelligent Labour Optimisation
          </h1>
          <p className="text-xs text-stone-600 mt-1">
            Deterministic, explainable workforce distribution based on section acreage, ripeness urgency, and analysis freshness.
          </p>
        </div>

        <button
          onClick={() => fetchRecommendation(allowOverride)}
          disabled={loading}
          className="btn-touch-secondary py-2 px-4 text-xs flex items-center gap-1.5 self-start"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Recalculate Plan
        </button>
      </div>

      {error && (
        <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs">
          {error}
        </div>
      )}
      {success && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-xs flex items-center gap-2">
          <CheckCircle2 size={16} /> {success}
        </div>
      )}

      {/* Warnings & Freshness Override Controls */}
      {rec && rec.warnings.length > 0 && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-2xl space-y-3 text-xs text-amber-950">
          <div className="flex items-start gap-2.5">
            <AlertTriangle size={18} className="text-amber-600 shrink-0 mt-0.5" />
            <div className="space-y-1">
              {rec.warnings.map((w, i) => (
                <p key={i}>{w}</p>
              ))}
            </div>
          </div>

          <div className="pt-2 border-t border-amber-200/80 flex flex-col sm:flex-row sm:items-center gap-3">
            <label className="inline-flex items-center gap-2 font-semibold cursor-pointer">
              <input
                type="checkbox"
                checked={allowOverride}
                onChange={(e) => {
                  const next = e.target.checked;
                  setAllowOverride(next);
                  fetchRecommendation(next);
                }}
                className="rounded border-amber-400 text-amber-700"
              />
              <ShieldAlert size={14} className="text-amber-700" />
              Explicit Admin Override: Include Outdated Sections
            </label>
            {allowOverride && (
              <input
                type="text"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="Reason for override (optional)"
                className="px-3 py-1.5 bg-white border border-amber-300 rounded-lg text-xs flex-1"
              />
            )}
          </div>
        </div>
      )}

      {/* Summary Bar */}
      {rec && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
          <div className="card-mobile">
            <span className="text-stone-500 block">Available Workforce</span>
            <span className="text-2xl font-bold text-stone-900">{rec.available_workers}</span>
          </div>
          <div className="card-mobile">
            <span className="text-stone-500 block">Draft Allocated</span>
            <span className={`text-2xl font-bold ${totalAssignedInDraft > availableWorkers ? 'text-rose-700' : 'text-emerald-700'}`}>
              {totalAssignedInDraft}
            </span>
          </div>
          <div className="card-mobile">
            <span className="text-stone-500 block">Remaining Unassigned</span>
            <span className={`text-2xl font-bold ${remainingWorkers < 0 ? 'text-rose-700' : 'text-stone-900'}`}>
              {remainingWorkers}
            </span>
          </div>
          <div className="card-mobile">
            <span className="text-stone-500 block">Eligible Sections</span>
            <span className="text-2xl font-bold text-stone-900">
              {rec.eligible_sections_count} / {rec.total_sections_count}
            </span>
          </div>
        </div>
      )}

      {/* Allocation Table */}
      {rec && (
        <div className="card-mobile space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="font-bold text-stone-900 text-sm">Section-Wise Allocation Plan</h2>
              <p className="text-[11px] text-stone-500 mt-0.5">{rec.algorithm_note}</p>
            </div>
            <button
              onClick={handleConfirm}
              disabled={confirming || totalAssignedInDraft > availableWorkers || rec.available_workers === 0}
              className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5 self-start disabled:opacity-50"
            >
              <Check size={15} /> {confirming ? 'Confirming…' : 'Confirm & Apply Assignments'}
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                  <th className="py-2 pr-3">Section</th>
                  <th className="py-2 pr-3">Ripe %</th>
                  <th className="py-2 pr-3">Priority / Harvest</th>
                  <th className="py-2 pr-3">Freshness</th>
                  <th className="py-2 pr-3">Recommended</th>
                  <th className="py-2 pr-3">Current</th>
                  <th className="py-2 pr-3">Move</th>
                  <th className="py-2 pr-3">Adjust Allocation</th>
                  <th className="py-2">Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {rec.sections.map((s) => (
                  <tr key={s.section_id} className={!s.eligible ? 'bg-stone-50/70 text-stone-500' : ''}>
                    <td className="py-3 pr-3 font-semibold text-stone-900">
                      {s.section_name}
                      <span className="block text-[10px] text-stone-500 font-normal">
                        {s.area_acres ? `${s.area_acres} ac` : `~${s.effective_acres} ac (est.)`}
                      </span>
                    </td>
                    <td className="py-3 pr-3 font-semibold text-rose-700">{s.ripe_pct}%</td>
                    <td className="py-3 pr-3">
                      {s.harvest_priority}
                      {s.harvest_status && s.harvest_status !== 'none' && (
                        <span className="block text-[10px] text-stone-500 capitalize">
                          Harvest: {s.harvest_status.replace('_', ' ')}
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          s.freshness_status === 'Updated'
                            ? 'bg-emerald-50 text-emerald-800'
                            : s.freshness_status === 'Due Soon'
                            ? 'bg-amber-50 text-amber-800'
                            : s.freshness_status === 'Outdated'
                            ? 'bg-rose-50 text-rose-800'
                            : 'bg-stone-100 text-stone-600'
                        }`}
                      >
                        {s.freshness_status}
                      </span>
                    </td>
                    <td className="py-3 pr-3 font-bold text-emerald-800">{s.recommended_workers}</td>
                    <td className="py-3 pr-3 text-stone-600">{s.current_assigned_workers}</td>
                    <td className="py-3 pr-3 font-semibold">
                      {(s.move_delta ?? 0) > 0 ? (
                        <span className="text-emerald-700">+{s.move_delta}</span>
                      ) : (s.move_delta ?? 0) < 0 ? (
                        <span className="text-amber-700">{s.move_delta}</span>
                      ) : (
                        <span className="text-stone-400">0</span>
                      )}
                    </td>
                    <td className="py-3 pr-3">
                      <input
                        type="number"
                        min={0}
                        max={availableWorkers}
                        value={manualCounts[s.section_id] ?? 0}
                        onChange={(e) =>
                          setManualCounts({
                            ...manualCounts,
                            [s.section_id]: Math.max(0, parseInt(e.target.value, 10) || 0),
                          })
                        }
                        className="w-20 px-2.5 py-1 border border-stone-300 rounded-lg text-xs font-semibold bg-white text-stone-900"
                      />
                    </td>
                    <td className="py-3 text-[11px] text-stone-600 max-w-xs">{s.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Allocation History */}
      <div className="card-mobile space-y-3">
        <div className="flex items-center gap-2 font-bold text-stone-900 text-sm">
          <History size={16} className="text-emerald-700" />
          <span>Confirmed Allocation History</span>
        </div>
        {history.length === 0 ? (
          <p className="text-xs text-stone-500">No confirmed allocations yet.</p>
        ) : (
          <div className="space-y-2.5">
            {history.map((item) => (
              <div key={item.id} className="p-3 rounded-xl bg-stone-50 border border-stone-200 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-stone-900">
                  <span>
                    Plan #{item.id} · {item.total_allocated_workers}/{item.total_available_workers} workers assigned
                    {item.override_used && (
                      <span className="ml-2 px-2 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px]">
                        Outdated Override
                      </span>
                    )}
                  </span>
                  <span className="text-stone-500 font-normal">{new Date(item.created_at).toLocaleString()}</span>
                </div>
                <div className="flex flex-wrap gap-2 mt-2">
                  {item.allocations.map((a) => (
                    <span key={a.section_id} className="px-2 py-1 rounded bg-white border border-stone-200 text-[11px]">
                      {a.section_name}: <strong>{a.assigned_workers}</strong> workers
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
