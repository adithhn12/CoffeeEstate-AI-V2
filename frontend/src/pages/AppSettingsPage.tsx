import React, { useState, useEffect } from 'react';
import { Settings as SettingsIcon, Save, CheckCircle2, AlertCircle } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';

export const AppSettingsPage: React.FC = () => {
  const { user } = useAuth();
  const [freshnessDays, setFreshnessDays] = useState('3');
  const [dueSoonDays, setDueSoonDays] = useState('2');
  const [defaultConf, setDefaultConf] = useState('0.25');
  const [readyThresh, setReadyThresh] = useState('65');
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      api.getSettings().then((s) => {
        setFreshnessDays(String(s.freshness_days_limit));
        setDueSoonDays(String(s.due_soon_days));
        setDefaultConf(String(s.default_confidence_threshold));
        setReadyThresh(String(s.harvest_ready_threshold_pct ?? 65));
      }).catch(() => {});
    }
  }, [user]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      setMsg(null);
      setErr(null);
      await api.updateSettings({
        freshness_days_limit: parseInt(freshnessDays, 10),
        due_soon_days: parseInt(dueSoonDays, 10),
        default_confidence_threshold: parseFloat(defaultConf),
        harvest_ready_threshold_pct: parseFloat(readyThresh),
      });
      setMsg('Application settings saved.');
    } catch (e: any) {
      setErr(e.message || 'Failed to update settings');
    } finally {
      setSaving(false);
    }
  };

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in to configure estate freshness and analysis settings.
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6 pb-12">
      <div>
        <h1 className="text-2xl font-bold text-stone-900 flex items-center gap-2">
          <SettingsIcon className="text-emerald-700" size={24} /> Estate & Analysis Settings
        </h1>
        <p className="text-xs text-stone-600 mt-1">
          Configure dynamic section freshness thresholds and default Faster R-CNN inference parameters.
        </p>
      </div>

      {err && (
        <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs flex items-center gap-2">
          <AlertCircle size={16} /> {err}
        </div>
      )}
      {msg && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-xs flex items-center gap-2">
          <CheckCircle2 size={16} /> {msg}
        </div>
      )}

      <form onSubmit={handleSave} className="card-mobile space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block font-semibold text-stone-700 mb-1">
              Freshness Limit (Days)
            </label>
            <input
              type="number"
              min="1"
              max="30"
              value={freshnessDays}
              onChange={(e) => setFreshnessDays(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
            <p className="text-[11px] text-stone-500 mt-1">
              Sections older than this are marked Outdated (default: 3 days).
            </p>
          </div>
          <div>
            <label className="block font-semibold text-stone-700 mb-1">
              Due Soon Threshold (Days)
            </label>
            <input
              type="number"
              min="0"
              max="29"
              value={dueSoonDays}
              onChange={(e) => setDueSoonDays(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
            <p className="text-[11px] text-stone-500 mt-1">
              Must be less than Freshness Limit (default: 2 days).
            </p>
          </div>
          <div>
            <label className="block font-semibold text-stone-700 mb-1">
              Default Confidence
            </label>
            <input
              type="number"
              step="0.05"
              min="0.10"
              max="0.90"
              value={defaultConf}
              onChange={(e) => setDefaultConf(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
            <p className="text-[11px] text-stone-500 mt-1">
              Default Faster R-CNN score threshold (0.25).
            </p>
          </div>
          <div>
            <label className="block font-semibold text-stone-700 mb-1">
              Harvest-Ready Threshold (%)
            </label>
            <input
              type="number"
              step="1"
              min="20"
              max="95"
              value={readyThresh}
              onChange={(e) => setReadyThresh(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
            <p className="text-[11px] text-stone-500 mt-1">
              Sections reaching this ripe % become Ready for Harvest (default: 65%).
            </p>
          </div>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5"
        >
          <Save size={14} /> {saving ? 'Saving…' : 'Save Settings'}
        </button>
      </form>
    </div>
  );
};
