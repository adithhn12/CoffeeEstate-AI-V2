import React, { useState, useEffect } from 'react';
import {
  Users,
  Plus,
  Trash2,
  UserCheck,
  UserX,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { WorkerInfo, WorkerSummary, SectionInfo } from '../types';

export const WorkerManagement: React.FC = () => {
  const { user } = useAuth();
  const [workers, setWorkers] = useState<WorkerInfo[]>([]);
  const [summary, setSummary] = useState<WorkerSummary | null>(null);
  const [sections, setSections] = useState<SectionInfo[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [selectedDate, setSelectedDate] = useState(() => new Date().toISOString().slice(0, 10));

  const [newName, setNewName] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newSecId, setNewSecId] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (user) loadAll();
  }, [user, selectedDate]);

  const loadAll = async () => {
    try {
      setError(null);
      const [wRes, eRes, hRes] = await Promise.all([
        api.getWorkers(selectedDate),
        api.getCurrentEstate(),
        api.getWorkerHistory().catch(() => ({ assignment_history: [], attendance_records: [] })),
      ]);
      setWorkers(wRes.workers);
      setSummary(wRes.summary);
      setSections(eRes.sections);
      setHistory(hRes.assignment_history || []);
    } catch (err: any) {
      setError(err.message || 'Failed to load workers');
    }
  };

  const handleAddWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setError(null);
      await api.createWorker({
        name: newName,
        phone: newPhone,
        current_section_id: newSecId ? parseInt(newSecId, 10) : null,
      });
      setNewName('');
      setNewPhone('');
      setNewSecId('');
      setSuccess('Worker added.');
      loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAttendance = async (workerId: number, status: 'present' | 'absent' | 'half_day' | 'leave') => {
    try {
      setError(null);
      await api.recordAttendance({ worker_id: workerId, status, attendance_date: selectedDate });
      loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAssignSection = async (workerId: number, secVal: string) => {
    try {
      setError(null);
      await api.assignWorker(workerId, secVal ? parseInt(secVal, 10) : null);
      setSuccess('Worker assignment updated.');
      loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleToggleStatus = async (w: WorkerInfo) => {
    try {
      await api.updateWorker(w.id, {
        employment_status: w.employment_status === 'active' ? 'inactive' : 'active',
      });
      loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteWorker = async (w: WorkerInfo) => {
    if (!window.confirm(`Remove worker "${w.name}"?`)) return;
    try {
      await api.deleteWorker(w.id);
      loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!user) {
    return (
      <div className="max-w-3xl mx-auto card-mobile p-8 text-center text-sm text-stone-600">
        Please sign in to manage estate workers and attendance.
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-stone-900 flex items-center gap-2">
            <Users className="text-emerald-700" size={24} /> Worker Management & Attendance
          </h1>
          <p className="text-xs text-stone-600 mt-1">
            Manage individual estate workers, daily attendance, and exclusive section assignments.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <label className="font-semibold text-stone-700">Attendance Date:</label>
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="px-3 py-1.5 border border-stone-300 rounded-xl bg-white"
          />
        </div>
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

      {/* Summary Cards */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div className="card-mobile">
            <span className="text-stone-500 block">Total Active</span>
            <span className="text-xl font-bold text-stone-900">{summary.total_workers}</span>
          </div>
          <div className="card-mobile">
            <span className="text-emerald-700 block">Present Today</span>
            <span className="text-xl font-bold text-emerald-700">{summary.present_workers}</span>
          </div>
          <div className="card-mobile">
            <span className="text-rose-700 block">Absent / Leave</span>
            <span className="text-xl font-bold text-rose-700">{summary.absent_workers}</span>
          </div>
          <div className="card-mobile">
            <span className="text-sky-700 block">Assigned</span>
            <span className="text-xl font-bold text-sky-700">{summary.assigned_workers}</span>
          </div>
          <div className="card-mobile">
            <span className="text-stone-500 block">Unassigned (Free)</span>
            <span className="text-xl font-bold text-stone-900">
              {summary.unassigned_workers ?? Math.max(0, summary.present_workers - summary.assigned_workers)}
            </span>
          </div>
        </div>
      )}

      {/* Add Worker Form */}
      <form onSubmit={handleAddWorker} className="card-mobile grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
        <div>
          <label className="block font-semibold text-stone-700 mb-1">Worker Name *</label>
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g. Ramesh Gowda"
            required
            className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
          />
        </div>
        <div>
          <label className="block font-semibold text-stone-700 mb-1">Contact Number</label>
          <input
            value={newPhone}
            onChange={(e) => setNewPhone(e.target.value)}
            placeholder="+91 98..."
            className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
          />
        </div>
        <div>
          <label className="block font-semibold text-stone-700 mb-1">Initial Section (optional)</label>
          <select
            value={newSecId}
            onChange={(e) => setNewSecId(e.target.value)}
            className="w-full px-3 py-2 border border-stone-300 rounded-xl bg-stone-50"
          >
            <option value="">Unassigned</option>
            {sections.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </div>
        <div className="flex items-end">
          <button type="submit" className="btn-touch-primary py-2 px-4 text-xs flex items-center gap-1.5">
            <Plus size={15} /> Add Worker
          </button>
        </div>
      </form>

      {/* Workers Table */}
      <div className="card-mobile overflow-x-auto">
        {workers.length === 0 ? (
          <div className="py-8 text-center text-xs text-stone-500">
            No individual workers added yet. Add workers above to track attendance and section assignments.
          </div>
        ) : (
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-stone-200 text-stone-500 uppercase text-[11px]">
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Phone</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Attendance ({selectedDate})</th>
                <th className="py-2 pr-3">Assigned Section</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {workers.map((w) => (
                <tr key={w.id}>
                  <td className="py-2.5 pr-3 font-mono text-stone-600">{w.worker_code}</td>
                  <td className="py-2.5 pr-3 font-semibold text-stone-900">{w.name}</td>
                  <td className="py-2.5 pr-3 text-stone-600">{w.phone || '—'}</td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        w.employment_status === 'active'
                          ? 'bg-emerald-50 text-emerald-800'
                          : 'bg-stone-200 text-stone-600'
                      }`}
                    >
                      {w.employment_status}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3">
                    <select
                      value={w.attendance_status}
                      onChange={(e) => handleAttendance(w.id, e.target.value as any)}
                      className="px-2 py-1 border border-stone-300 rounded-lg bg-white text-xs"
                    >
                      <option value="present">Present</option>
                      <option value="half_day">Half Day</option>
                      <option value="absent">Absent</option>
                      <option value="leave">Leave</option>
                    </select>
                  </td>
                  <td className="py-2.5 pr-3">
                    <select
                      value={w.current_section_id ?? ''}
                      disabled={w.employment_status !== 'active'}
                      onChange={(e) => handleAssignSection(w.id, e.target.value)}
                      className="px-2 py-1 border border-stone-300 rounded-lg bg-white text-xs disabled:opacity-50"
                    >
                      <option value="">Unassigned</option>
                      {sections.map((s) => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>
                  </td>
                  <td className="py-2.5 text-right space-x-1">
                    <button
                      onClick={() => handleToggleStatus(w)}
                      className="p-1.5 text-stone-500 hover:text-stone-900 hover:bg-stone-100 rounded-lg cursor-pointer"
                      title={w.employment_status === 'active' ? 'Deactivate' : 'Activate'}
                    >
                      {w.employment_status === 'active' ? <UserX size={14} /> : <UserCheck size={14} />}
                    </button>
                    <button
                      onClick={() => handleDeleteWorker(w)}
                      className="p-1.5 text-stone-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg cursor-pointer"
                      title="Remove worker"
                    >
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Assignment History */}
      {history.length > 0 && (
        <div className="card-mobile space-y-3">
          <h2 className="font-bold text-stone-900 text-sm">Recent Assignment History</h2>
          <div className="space-y-1.5 max-h-60 overflow-y-auto text-xs">
            {history.slice(0, 15).map((h) => (
              <div key={h.id} className="flex items-center justify-between p-2 rounded-lg bg-stone-50 border border-stone-200">
                <span>
                  <strong>{h.worker_name}</strong> ({h.worker_code}) → <strong>{h.section_name}</strong>
                  {h.notes && <span className="text-stone-500"> · {h.notes}</span>}
                </span>
                <span className="text-[11px] text-stone-500">{new Date(h.assigned_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
