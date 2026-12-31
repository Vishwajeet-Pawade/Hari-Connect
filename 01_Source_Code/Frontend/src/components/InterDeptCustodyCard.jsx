import React, { useCallback, useEffect, useState } from 'react';
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  Layers,
  Loader2,
  Lock,
  Send,
  UserCheck,
} from 'lucide-react';
import { completeStageAndHandoff, fetchChainOfCustody } from '../api';

export default function InterDeptCustodyCard({
  grievanceId,
  currentUser = null,
  mode = 'officer', // 'officer' | 'citizen'
  refreshKey = '',
  onUpdated = null,
}) {
  const [chain, setChain] = useState(null);
  const [loading, setLoading] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    if (!grievanceId) return;
    setLoading(true);
    setErr('');
    try {
      const res = await fetchChainOfCustody(grievanceId);
      setChain(res || null);
    } catch {
      setChain(null);
    } finally {
      setLoading(false);
    }
  }, [grievanceId]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  if (loading && !chain) return null;
  if (!chain || !chain.is_inter_dept || !Array.isArray(chain.stages) || chain.stages.length < 2) {
    return null;
  }

  const userRole = String(currentUser?.role || '').toLowerCase();
  const userDept = currentUser?.department_id || '';
  const isAllDeptPower =
    userRole === 'admin' || (userRole === 'supervisor' && (!userDept || userDept === 'ALL'));

  const handleCompleteStage = async (stage, isFinalStage) => {
    setBusy(true);
    setErr('');
    setMsg('');
    try {
      const res = await completeStageAndHandoff(stage.id, {
        note: note.trim() || `Stage ${stage.stage_order} completed.`,
      });
      setNote('');
      if (res?.chain) setChain(res.chain);
      setMsg(
        res?.completed_all
          ? 'All departments completed! Ticket sent for citizen confirmation & all involved departments notified.'
          : `Stage ${stage.stage_order} completed and forwarded to ${res?.handoff_to_dept_name || res?.handoff_to_dept}!`
      );
      if (onUpdated) onUpdated(res);
    } catch (e) {
      setErr(e?.message || 'Unable to complete stage.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bg-white border border-[#073B3E]/25 rounded-md overflow-hidden shadow-xs">
      <div className="px-4 py-3 bg-[#073B3E] text-white flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-[#E8C15A]" />
          <div>
            <h3 className="text-xs sm:text-sm font-bold leading-tight">
              {mode === 'citizen'
                ? 'Inter-Department Progress'
                : 'Inter-Department Chain of Custody'}
            </h3>
            <p className="text-[11px] text-slate-300">
              Same Case ID <span className="font-mono text-[#E8C15A]">{grievanceId}</span> ·{' '}
              {chain.completed_stages}/{chain.total_stages} departments completed
            </p>
          </div>
        </div>
        <span
          className={`px-2.5 py-0.5 rounded text-[11px] font-bold uppercase ${
            chain.all_completed
              ? 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/40'
              : 'bg-amber-400/20 text-amber-200 border border-amber-300/40'
          }`}
        >
          {chain.all_completed
            ? 'All Depts Done'
            : `With ${chain.current_active_dept_name || chain.current_active_dept}`}
        </span>
      </div>

      <div className="p-4 space-y-3">
        {msg && (
          <div className="p-2.5 rounded border border-emerald-300 bg-emerald-50 text-emerald-900 text-xs font-semibold">
            {msg}
          </div>
        )}
        {err && (
          <div className="p-2.5 rounded border border-red-300 bg-red-50 text-red-900 text-xs font-semibold">
            {err}
          </div>
        )}

        <div className="space-y-2.5">
          {chain.stages.map((st, idx) => {
            const isDone = st.status === 'DONE';
            const isActive = !isDone && st.readiness === 'READY';
            const isFinalStage = idx === chain.stages.length - 1;
            const canComplete =
              mode === 'officer' &&
              isActive &&
              (isAllDeptPower || (userDept && userDept === st.owner_dept)) &&
              userRole !== 'developer' &&
              userRole !== 'citizen';

            return (
              <div
                key={st.id}
                className={`p-3 rounded-md border text-xs space-y-2 ${
                  isDone
                    ? 'bg-emerald-50/70 border-emerald-200'
                    : isActive
                      ? 'bg-amber-50/70 border-amber-300 ring-1 ring-amber-200'
                      : 'bg-slate-50 border-slate-200'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {isDone ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    ) : isActive ? (
                      <Clock className="w-4 h-4 text-amber-600 shrink-0" />
                    ) : (
                      <Lock className="w-4 h-4 text-slate-400 shrink-0" />
                    )}
                    <span className="font-bold text-[#073B3E] inline-flex items-center gap-1.5">
                      <Building2 className="w-3.5 h-3.5" />
                      Stage {st.stage_order}: {st.department_name || st.owner_dept}
                    </span>
                  </div>

                  <span
                    className={`px-2 py-0.5 rounded font-bold text-[10px] uppercase ${
                      isDone
                        ? 'bg-emerald-100 text-emerald-800 border border-emerald-300'
                        : isActive
                          ? 'bg-amber-200 text-amber-950 border border-amber-400'
                          : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {isDone ? 'Completed' : isActive ? 'Active Custody' : 'Upcoming'}
                  </span>
                </div>

                <div className="text-slate-700 pl-6 space-y-1">
                  <div className="font-medium">{st.title}</div>

                  {st.deadline && !isDone && (
                    <div className="text-[11px] text-slate-600">
                      Stage SLA Deadline: <span className="font-mono font-semibold">{st.deadline}</span>
                    </div>
                  )}

                  {mode === 'officer' && (st.completed_by_name || st.assigned_officer_name) && (
                    <div className="text-[11px] text-slate-600 flex items-center gap-1">
                      <UserCheck className="w-3 h-3" />
                      {isDone
                        ? `Completed by ${st.completed_by_name}${st.completed_at ? ` on ${st.completed_at}` : ''}`
                        : `Working officer: ${st.assigned_officer_name}`}
                    </div>
                  )}

                  {isDone && st.completion_note && (
                    <div className="text-[11px] bg-white/80 border border-emerald-200 rounded p-2 text-slate-800">
                      <strong>Action Note:</strong> {st.completion_note}
                    </div>
                  )}

                  {!isDone && !isActive && (
                    <div className="text-[11px] text-slate-500 italic">
                      {mode === 'citizen'
                        ? 'Starts automatically once the previous department completes.'
                        : `Read-only preview — will activate automatically after Stage ${st.stage_order - 1} completes.`}
                    </div>
                  )}

                  {canComplete && (
                    <div className="pt-2 mt-2 border-t border-amber-200 space-y-2">
                      <textarea
                        rows={2}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder={
                          isFinalStage
                            ? 'Enter final completion details before notifying citizen & all departments...'
                            : 'Enter work completed note before handing over to the next department...'
                        }
                        className="w-full p-2 border border-amber-300 rounded bg-white text-xs text-slate-900"
                      />
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleCompleteStage(st, isFinalStage)}
                        className="min-h-[38px] px-3.5 py-1.5 rounded bg-[#073B3E] hover:bg-[#0A4D51] disabled:opacity-60 text-[#E8C15A] text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        {busy ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : isFinalStage ? (
                          <Send className="w-3.5 h-3.5" />
                        ) : (
                          <ArrowRight className="w-3.5 h-3.5" />
                        )}
                        {isFinalStage
                          ? 'Complete Final Stage & Notify All'
                          : `Complete Stage & Forward to Next Dept`}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
