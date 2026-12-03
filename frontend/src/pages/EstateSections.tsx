import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  Trees,
  Plus,
  Edit3,
  Trash2,
  Eye,
  AlertCircle,
  CheckCircle2,
  Save,
  X,
  Users,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { EstateOverviewResponse, SectionInfo } from '../types';

export const EstateSections: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<EstateOverviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Estate edit form
  const [editingEstate, setEditingEstate] = useState(false);
  const [estName, setEstName] = useState('');
  const [estLoc, setEstLoc] = useState('');
  const [estAcres, setEstAcres] = useState('');
  const [estWorkers, setEstWorkers] = useState('');
  const [estVariety, setEstVariety] = useState('');

  // New section form
  const [showNewSec, setShowNewSec] = useState(false);
  const [newSecName, setNewSecName] = useState('');
  const [newSecAcres, setNewSecAcres] = useState('');
  const [newSecVariety, setNewSecVariety] = useState('');

  // Inline section edit
  const [editSecId, setEditSecId] = useState<number | null>(null);
  const [editSecName, setEditSecName] = useState('');
  const [editSecAcres, setEditSecAcres] = useState('');

  useEffect(() => {
    if (user) loadEstate();
  }, [user]);

  const loadEstate = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.getCurrentEstate();
      setData(res);
      setEstName(res.estate.name);
      setEstLoc(res.estate.location);
      setEstAcres(String(res.estate.total_acres));
      setEstWorkers(String(res.estate.capacity_workers ?? res.estate.total_workers));
      setEstVariety(res.estate.coffee_variety);
    } catch (err: any) {
      setError(err.message || 'Failed to load estate.');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveEstate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setError(null);
      await api.updateCurrentEstate({
        name: estName,
        location: estLoc,
        total_acres: parseFloat(estAcres),
        total_workers: parseInt(estWorkers, 10) || 0,
        coffee_variety: estVariety,
      });
      setEditingEstate(false);
      setSuccess('Estate details updated.');
      loadEstate();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleCreateSection = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setError(null);
      await api.createSection({
        name: newSecName,
        area_acres: newSecAcres.trim() ? parseFloat(newSecAcres) : null,
        coffee_variety: newSecVariety.trim() || undefined,
      });
      setNewSecName('');
      setNewSecAcres('');
      setNewSecVariety('');
      setShowNewSec(false);
      setSuccess('Section added.');
      loadEstate();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const startEditSection = (sec: SectionInfo) => {
    setEditSecId(sec.id);
    setEditSecName(sec.name);
    setEditSecAcres(sec.area_acres !== null ? String(sec.area_acres) : '');
  };

  const handleSaveSection = async (secId: number) => {
    try {
      setError(null);
      await api.updateSection(secId, {
        name: editSecName,
        area_acres: editSecAcres.trim() ? parseFloat(editSecAcres) : undefined,
        clear_acreage: !editSecAcres.trim(),
      });
      setEditSecId(null);
      setSuccess('Section updated.');
      loadEstate();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteSection = async (secId: number, name: string) => {
    if (!window.confirm(`Delete section "${name}" and its analyses?`)) return;
    try {
      setError(null);
      await api.deleteSection(secId);
      setSuccess(`Deleted ${name}.`);
      loadEstate();
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in or register your estate to manage estate details and sections.
      </div>
    );
  }

  if (loading && !data) {
    return <div className="p-8 text-center text-sm text-stone-500">Loading estate & sections…</div>;
  }

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-stone-900">Estate & Sections</h1>
          <p className="text-xs text-stone-600 mt-1">
            Manage estate metadata, section acreages, ripeness freshness, and harvest readiness.
          </p>
        </div>
        <button
          onClick={() => setShowNewSec(!showNewSec)}
          className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5 self-start"
        >
          <Plus size={15} /> Add Section
        </button>
      </div>

      {error && (
        <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs flex items-center gap-2">
          <AlertCircle size={16} /> {error}
        </div>
      )}
      {success && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-xs flex items-center gap-2">
          <CheckCircle2 size={16} /> {success}
        </div>
      )}

      {/* Estate Summary / Edit Card */}
      {data && (
        <div className="card-mobile space-y-4">
          <div className="flex items-center justify-between border-b border-stone-100 pb-3">
            <div className="flex items-center gap-2 font-bold text-stone-900">
              <Trees size={18} className="text-emerald-700" />
              <span>{data.estate.name}</span>
            </div>
            <button
              onClick={() => setEditingEstate(!editingEstate)}
              className="btn-touch-secondary py-1.5 px-3 text-xs flex items-center gap-1"
            >
              {editingEstate ? <X size={14} /> : <Edit3 size={14} />}
              {editingEstate ? 'Cancel' : 'Edit Estate'}
            </button>
          </div>

          {!editingEstate ? (
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-xs">
              <div>
                <span className="text-stone-500 block">Location</span>
                <span className="font-semibold text-stone-900">{data.estate.location}</span>
              </div>
              <div>
                <span className="text-stone-500 block">Total Area</span>
                <span className="font-semibold text-stone-900">{data.estate.total_acres} acres</span>
                <span className="text-[11px] text-stone-500 block">
                  ({data.estate.allocated_acres ?? 0} ac specified across sections)
                </span>
              </div>
              <div>
                <span className="text-stone-500 block">Sections</span>
                <span className="font-semibold text-stone-900">{data.estate.num_sections}</span>
              </div>
              <div>
                <span className="text-stone-500 block">Available Workers</span>
                <span className="font-semibold text-stone-900">{data.estate.available_workers}</span>
              </div>
              <div>
                <span className="text-stone-500 block">Coffee Variety</span>
                <span className="font-semibold text-stone-900">{data.estate.coffee_variety}</span>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSaveEstate} className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-semibold text-stone-700 mb-1">Estate Name</label>
                <input
                  value={estName}
                  onChange={(e) => setEstName(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
                />
              </div>
              <div>
                <label className="block font-semibold text-stone-700 mb-1">Location</label>
                <input
                  value={estLoc}
                  onChange={(e) => setEstLoc(e.target.value)}
                  className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
                />
              </div>
              <div>
                <label className="block font-semibold text-stone-700 mb-1">Total Area (acres)</label>
                <input
                  type="number"
                  step="0.5"
                  min="0.5"
                  value={estAcres}
                  onChange={(e) => setEstAcres(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
                />
              </div>
              <div>
                <label className="block font-semibold text-stone-700 mb-1">Baseline Workers Capacity</label>
                <input
                  type="number"
                  min="0"
                  value={estWorkers}
                  onChange={(e) => setEstWorkers(e.target.value)}
                  className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
                />
              </div>
              <div>
                <label className="block font-semibold text-stone-700 mb-1">Coffee Variety</label>
                <input
                  value={estVariety}
                  onChange={(e) => setEstVariety(e.target.value)}
                  className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
                />
              </div>
              <div className="flex items-end">
                <button type="submit" className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5">
                  <Save size={14} /> Save Changes
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      {/* New Section Form */}
      {showNewSec && (
        <form onSubmit={handleCreateSection} className="card-mobile grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block font-semibold text-stone-700 mb-1">Section Name *</label>
            <input
              value={newSecName}
              onChange={(e) => setNewSecName(e.target.value)}
              placeholder="e.g. Section E"
              required
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
          </div>
          <div>
            <label className="block font-semibold text-stone-700 mb-1">Acreage (optional)</label>
            <input
              type="number"
              step="0.1"
              min="0.1"
              value={newSecAcres}
              onChange={(e) => setNewSecAcres(e.target.value)}
              placeholder="Leave blank if unknown"
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
          </div>
          <div>
            <label className="block font-semibold text-stone-700 mb-1">Variety (optional)</label>
            <input
              value={newSecVariety}
              onChange={(e) => setNewSecVariety(e.target.value)}
              placeholder="Default estate variety"
              className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
            />
          </div>
          <div className="flex items-end gap-2">
            <button type="submit" className="btn-touch-primary py-2 px-4 text-xs">
              Create Section
            </button>
            <button
              type="button"
              onClick={() => setShowNewSec(false)}
              className="btn-touch-secondary py-2 px-3 text-xs"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Sections Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {data?.sections.map((sec) => (
          <div key={sec.id} className="card-mobile space-y-3">
            <div className="flex items-start justify-between gap-2">
              {editSecId === sec.id ? (
                <div className="flex flex-wrap items-center gap-2 flex-1">
                  <input
                    value={editSecName}
                    onChange={(e) => setEditSecName(e.target.value)}
                    className="px-2.5 py-1.5 border border-stone-300 rounded-lg text-xs font-semibold"
                  />
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    placeholder="Acres (optional)"
                    value={editSecAcres}
                    onChange={(e) => setEditSecAcres(e.target.value)}
                    className="w-28 px-2.5 py-1.5 border border-stone-300 rounded-lg text-xs"
                  />
                  <button
                    onClick={() => handleSaveSection(sec.id)}
                    className="px-2.5 py-1.5 bg-emerald-700 text-white rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Save
                  </button>
                  <button
                    onClick={() => setEditSecId(null)}
                    className="px-2 py-1.5 text-stone-500 text-xs cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <div>
                  <div className="flex items-center gap-2">
                    <span className="w-3 h-3 rounded-full" style={{ backgroundColor: sec.color }} />
                    <h3 className="font-bold text-stone-900">{sec.name}</h3>
                    <span className="text-[11px] px-2 py-0.5 rounded bg-stone-100 text-stone-600 font-mono">
                      {sec.section_code}
                    </span>
                  </div>
                  <p className="text-xs text-stone-500 mt-0.5">
                    {sec.area_acres ? `${sec.area_acres} acres` : 'Acreage unspecified'} · {sec.coffee_variety}
                  </p>
                </div>
              )}

              <span
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold shrink-0 ${
                  sec.freshness_status === 'Updated'
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                    : sec.freshness_status === 'Due Soon'
                    ? 'bg-amber-50 text-amber-800 border border-amber-200'
                    : sec.freshness_status === 'Outdated'
                    ? 'bg-rose-50 text-rose-800 border border-rose-200'
                    : 'bg-stone-100 text-stone-600 border border-stone-200'
                }`}
              >
                {sec.freshness_status}
              </span>
            </div>

            {sec.latest_analysis ? (
              <div className="grid grid-cols-4 gap-2 p-2.5 rounded-xl bg-stone-50 border border-stone-200 text-center text-xs">
                <div>
                  <span className="text-[10px] text-stone-500 block">Ripe</span>
                  <span className="font-bold text-rose-700">{sec.latest_analysis.red_pct}%</span>
                </div>
                <div>
                  <span className="text-[10px] text-stone-500 block">Semi-Ripe</span>
                  <span className="font-bold text-amber-600">{sec.latest_analysis.yellow_pct}%</span>
                </div>
                <div>
                  <span className="text-[10px] text-stone-500 block">Unripe</span>
                  <span className="font-bold text-emerald-700">{sec.latest_analysis.green_pct}%</span>
                </div>
                <div>
                  <span className="text-[10px] text-stone-500 block">Overripe</span>
                  <span className="font-bold text-stone-800">{sec.latest_analysis.dark_brown_pct}%</span>
                </div>
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-stone-50 border border-dashed border-stone-300 text-xs text-stone-500 text-center">
                No analysis recorded yet. Upload photos for {sec.name}.
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-stone-100 text-xs">
              <div className="flex items-center gap-3 text-stone-600">
                <span className="flex items-center gap-1">
                  <Users size={13} /> {sec.assigned_workers} assigned
                </span>
                <span>
                  {sec.latest_analysis_at
                    ? `${sec.analysis_count} img${sec.analysis_count === 1 ? '' : 's'} · Last: ${sec.last_analysis_date || new Date(sec.latest_analysis_at).toLocaleDateString()}`
                    : 'Never analysed'}
                </span>
                {sec.daily_monitoring_due && (
                  <Link
                    to={`/analysis?sectionId=${sec.id}`}
                    className="px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-semibold text-[10px] hover:bg-sky-100"
                  >
                    Daily Check Due
                  </Link>
                )}
              </div>
              <div className="flex items-center gap-1.5">
                <Link
                  to={`/estate/sections/${sec.id}`}
                  className="px-2.5 py-1.5 bg-estate-800 hover:bg-estate-900 text-white rounded-lg text-xs font-semibold flex items-center gap-1"
                >
                  <Eye size={13} /> Details
                </Link>
                <button
                  onClick={() => startEditSection(sec)}
                  className="p-1.5 text-stone-500 hover:text-stone-900 hover:bg-stone-100 rounded-lg cursor-pointer"
                  title="Edit section"
                >
                  <Edit3 size={14} />
                </button>
                <button
                  onClick={() => handleDeleteSection(sec.id, sec.name)}
                  className="p-1.5 text-stone-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg cursor-pointer"
                  title="Delete section"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
