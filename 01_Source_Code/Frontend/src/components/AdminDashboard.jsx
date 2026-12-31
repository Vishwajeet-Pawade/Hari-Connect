import React, { useState, useEffect, useMemo } from 'react';
import {
  ShieldCheck, Users, FileText, Eye, RefreshCw, UserPlus,
  CheckCircle2, Ban, AlertTriangle, Building2, Edit3, KeyRound, X,
  ArrowLeft, Download, BarChart2, Trophy, Clock, Search
} from 'lucide-react';
import {
  fetchLiveGrievances, fetchGrievanceById, fetchAuditLogs, fetchAdminOfficers,
  createOfficerAccount, toggleOfficerStatus, updateOfficerAccount, resetOfficerPassword,
  assignGrievance, updateGrievanceStatus, confirmIncidentGroup, releaseFlaggedGrievance,
  downloadAllDepartmentsWeeklyReport, downloadAuditLogExport, fetchPerformanceLeaderboard, fetchSupervisorBottlenecks
} from '../api';
import { useUi } from '../context/UiContext';
import { TicketReportCard } from './OfficerDashboard';
import LocationDetailsModal from './LocationDetailsModal';
import StatusBadge from './StatusBadge';
import { getDepartmentName } from '../ui2/ui2Helpers';

export default function AdminDashboard({ departments = [] }) {
  const { notify, confirmAction, t } = useUi();
  const [tab, setTab] = useState('overview'); // 'overview' | 'tickets' | 'officers' | 'audit'
  const [tickets, setTickets] = useState([]);
  const [officers, setOfficers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [leaderboard, setLeaderboard] = useState([]);
  const [bottlenecks, setBottlenecks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [msg, setMsg] = useState('');
  const [downloadingReport, setDownloadingReport] = useState(false);

  // Create officer form
  const [offName, setOffName] = useState('');
  const [offDept, setOffDept] = useState('');
  const [offUsername, setOffUsername] = useState('');
  const [offPhone, setOffPhone] = useState('');
  const [offTempPw, setOffTempPw] = useState('');
  const [creatingOfficer, setCreatingOfficer] = useState(false);

  // Audit Log filters
  const [auditActorFilter, setAuditActorFilter] = useState('ALL');
  const [auditTicketFilter, setAuditTicketFilter] = useState('');
  const [auditDateFilter, setAuditDateFilter] = useState('');

  // Edit officer & Reset password modals
  const [editingOfficer, setEditingOfficer] = useState(null);
  const [editForm, setEditForm] = useState({ name: '', department_id: '', phone: '', username: '' });
  const [resetPwOfficer, setResetPwOfficer] = useState(null);
  const [newPasswordInput, setNewPasswordInput] = useState('');

  // Admin ticket detail & actions
  const [selectedTicketDetail, setSelectedTicketDetail] = useState(null);
  const [detailTargetId, setDetailTargetId] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState(null);
  const [selectedLocationTicket, setSelectedLocationTicket] = useState(null);
  const [reassignModal, setReassignModal] = useState(null);
  const [targetDept, setTargetDept] = useState('');
  const [officerNotes, setOfficerNotes] = useState('');
  const [resolveModal, setResolveModal] = useState(null);
  const [resolutionText, setResolutionText] = useState('');

  const openTicketDetail = async (ticketOrId) => {
    const gid = typeof ticketOrId === 'string' ? ticketOrId : ticketOrId?.grievance_id;
    if (!gid) {
      setDetailError('Missing grievance ID for detail view.');
      setSelectedTicketDetail(null);
      setDetailTargetId('__error__');
      return;
    }
    setDetailTargetId(gid);
    setDetailError(null);
    setDetailLoading(true);
    setSelectedTicketDetail(typeof ticketOrId === 'object' ? ticketOrId : null);
    try {
      const fresh = await fetchGrievanceById(gid);
      setSelectedTicketDetail(fresh);
    } catch (err) {
      setDetailError(err?.message || `Failed to load details for ${gid}.`);
    } finally {
      setDetailLoading(false);
    }
  };

  const closeTicketDetail = () => {
    setSelectedTicketDetail(null);
    setDetailTargetId(null);
    setDetailError(null);
    setDetailLoading(false);
  };

  const handleAdminAssignSubmit = async () => {
    if (!reassignModal || !targetDept) return;
    try {
      const updated = await assignGrievance(reassignModal.grievance_id, {
        department_id: targetDept,
        officer_notes: officerNotes,
      });
      if (selectedTicketDetail?.grievance_id === reassignModal.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `Ticket ${reassignModal.grievance_id} reassigned.` });
      setReassignModal(null);
      setTargetDept('');
      setOfficerNotes('');
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to reassign ticket.' });
    }
  };

  const handleAdminResolveSubmit = async () => {
    if (!resolveModal || !resolutionText.trim()) return;
    try {
      const updated = await updateGrievanceStatus(resolveModal.grievance_id, {
        status: 'Resolved',
        actor: 'HUMAN_OFFICER',
        resolution_text: resolutionText,
      });
      if (selectedTicketDetail?.grievance_id === resolveModal.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `Resolution proposed for ${resolveModal.grievance_id}.` });
      setResolveModal(null);
      setResolutionText('');
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to update status.' });
    }
  };

  const handleAdminStatusChange = async (ticket, newStatus) => {
    const res = await confirmAction({
      title: `Update Status · ${ticket.grievance_id}`,
      message: `Change status to "${newStatus}"?`,
      confirmLabel: `Mark ${newStatus}`,
    });
    if (!res?.confirmed) return;
    try {
      const updated = await updateGrievanceStatus(ticket.grievance_id, {
        status: newStatus,
        actor: 'HUMAN_OFFICER',
      });
      if (selectedTicketDetail?.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `${ticket.grievance_id} updated to ${newStatus}.` });
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to update status.' });
    }
  };

  const handleAdminConfirmGroup = async (ticket) => {
    const target = ticket.suggested_incident_id || `INC-${ticket.grievance_id}`;
    const res = await confirmAction({
      title: `Confirm Incident Group · ${target}`,
      message: `Link ${ticket.grievance_id} into incident cluster ${target}?`,
      confirmLabel: 'Confirm Group',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await confirmIncidentGroup(ticket.grievance_id, { incident_group_id: target });
      if (selectedTicketDetail?.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `Incident group ${target} confirmed.` });
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to confirm incident group.' });
    }
  };

  const handleAdminReleaseSpam = async (ticket) => {
    const res = await confirmAction({
      title: `Release Spam Flag · ${ticket.grievance_id}`,
      message: 'Approve this ticket and move it into active departmental handling?',
      confirmLabel: 'Release Spam Flag',
      tone: 'success',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await releaseFlaggedGrievance(ticket.grievance_id);
      if (selectedTicketDetail?.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `Released ${ticket.grievance_id} from spam review.` });
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to release spam ticket.' });
    }
  };

  const handleAdminRejectSpam = async (ticket) => {
    const res = await confirmAction({
      title: `Reject as Spam · ${ticket.grievance_id}`,
      message: 'Reject this spam-flagged ticket after human review?',
      confirmLabel: 'Reject Spam',
      tone: 'danger',
      requireReason: true,
      reasonLabel: 'Rejection reason',
      reasonPlaceholder: 'Explain why this submission is invalid/spam...',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await updateGrievanceStatus(ticket.grievance_id, {
        status: 'Rejected - Spam',
        actor: 'HUMAN_OFFICER',
        resolution_text: res.reason,
      });
      if (selectedTicketDetail?.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `${ticket.grievance_id} rejected after spam review.` });
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to reject spam ticket.' });
    }
  };

  useEffect(() => {
    if (!offDept && departments.length > 0) {
      setOffDept(departments[0].department_id);
    }
  }, [departments, offDept]);

  const handleDownloadAllWeeklyReport = async () => {
    setDownloadingReport(true);
    setMsg('');
    try {
      await downloadAllDepartmentsWeeklyReport('Nanded District');
    } catch (err) {
      setMsg(err?.message || 'Failed to generate all-department weekly report.');
    } finally {
      setDownloadingReport(false);
    }
  };

  const loadAll = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [tRes, oRes, aRes, lbRes, bnRes] = await Promise.all([
        fetchLiveGrievances(),
        fetchAdminOfficers(),
        fetchAuditLogs({ limit: 150 }),
        fetchPerformanceLeaderboard().catch(() => []),
        fetchSupervisorBottlenecks(24).catch(() => []),
      ]);
      setTickets(tRes || []);
      setOfficers(oRes || []);
      setAuditLogs(aRes || []);
      setLeaderboard(Array.isArray(lbRes) ? lbRes : (lbRes?.departments || lbRes?.leaderboard || []));
      setBottlenecks(Array.isArray(bnRes) ? bnRes : (bnRes?.bottlenecks || []));
      if (!offDept && departments.length > 0) {
        setOffDept(departments[0].department_id);
      }
    } catch (err) {
      const m = err.message || 'Failed to load admin data';
      setLoadError(m);
      setMsg(m);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleCreateOfficer = async (e) => {
    e.preventDefault();
    setMsg('');
    if (!offName.trim() || !offDept || !offTempPw) {
      notify({ type: 'warning', message: 'Officer name, department, and temporary password are required.' });
      return;
    }
    if (offTempPw.length < 6) {
      notify({ type: 'warning', message: 'Temporary password must be at least 6 characters.' });
      return;
    }
    const res = await confirmAction({
      title: 'Confirm New Officer Account',
      message: `Create officer account for "${offName.trim()}" assigned to department ${offDept}?`,
      confirmLabel: 'Create Officer',
      tone: 'success',
    });
    if (!res?.confirmed) return;
    setCreatingOfficer(true);
    try {
      const created = await createOfficerAccount({
        name: offName.trim(),
        department_id: offDept,
        temporary_password: offTempPw,
        username: offUsername.trim() || undefined,
        phone: offPhone.trim() || undefined,
        force_password_change: true,
      });
      const text = `Created officer ${created.name} (username: ${created.username}, dept: ${created.department_id})`;
      setMsg(text);
      notify({ type: 'success', message: text });
      setOffName('');
      setOffUsername('');
      setOffPhone('');
      setOffTempPw('');
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to create officer' });
    } finally {
      setCreatingOfficer(false);
    }
  };

  const openEditModal = (officer) => {
    setEditingOfficer(officer);
    setEditForm({
      name: officer.name || '',
      department_id: officer.department_id || (departments[0]?.department_id || ''),
      phone: officer.phone || '',
      username: officer.username || '',
    });
  };

  const handleSaveOfficerEdit = async (e) => {
    e.preventDefault();
    if (!editingOfficer) return;
    setMsg('');
    try {
      const updated = await updateOfficerAccount(editingOfficer.user_id, {
        name: editForm.name.trim(),
        department_id: editForm.department_id,
        phone: editForm.phone.trim(),
        username: editForm.username.trim(),
      });
      const text = `Updated officer ${updated.name} (@${updated.username}, Dept: ${updated.department_id}).`;
      setMsg(text);
      notify({ type: 'success', message: text });
      setEditingOfficer(null);
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to update officer' });
    }
  };

  const handleResetPasswordSubmit = async (e) => {
    e.preventDefault();
    if (!resetPwOfficer) return;
    setMsg('');
    if (newPasswordInput.length < 6) {
      notify({ type: 'warning', message: 'New password must be at least 6 characters.' });
      return;
    }
    try {
      await resetOfficerPassword(resetPwOfficer.user_id, newPasswordInput);
      const text = `Temporary password set for officer ${resetPwOfficer.username}. Officer must change password on next login.`;
      setMsg(text);
      notify({ type: 'success', message: text });
      setResetPwOfficer(null);
      setNewPasswordInput('');
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to reset officer password' });
    }
  };

  const handleToggleOfficer = async (officer) => {
    const nextActive = !officer.is_active;
    const res = await confirmAction({
      title: `${nextActive ? 'Enable' : 'Disable'} Officer · @${officer.username}`,
      message: nextActive
        ? `Re-enable login access for ${officer.name}?`
        : `Disable login access for ${officer.name}? They will immediately lose active access.`,
      confirmLabel: nextActive ? 'Enable Officer' : 'Disable Officer',
      tone: nextActive ? 'success' : 'danger',
    });
    if (!res?.confirmed) return;
    setMsg('');
    try {
      await toggleOfficerStatus(officer.user_id, nextActive);
      const text = `Officer ${officer.username} is now ${nextActive ? 'ENABLED' : 'DISABLED'}.`;
      setMsg(text);
      notify({ type: 'success', message: text });
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to update officer status' });
    }
  };

  const [ticketFocusFilter, setTicketFocusFilter] = useState('ALL'); // 'ALL' | 'SLA_BREACH' | 'SPAM_BACKLOG'

  const actionBacklog = useMemo(() => {
    const activeDeptIds = new Set(
      officers
        .filter((o) => o && o.is_active !== false && o.department_id)
        .map((o) => o.department_id)
    );
    const unassignedDepartments = departments.filter(
      (d) => d && d.department_id && !activeDeptIds.has(d.department_id)
    );
    const slaBreaches = [];
    const spamBacklog = [];
    for (const t of tickets) {
      if (!t) continue;
      const st = String(t.status || '').toLowerCase();
      const isClosed = st === 'resolved' || st === 'closed' || st.includes('awaiting') || st === 'proposed resolved' || st === 'auto_resolved' || st.startsWith('rejected');
      if (t.status === 'Flagged - Spam Review' || (t.spam_flagged && !isClosed)) {
        spamBacklog.push(t);
      }
      if (!isClosed && (t.is_overdue || t.sla_alert_tier === 'RED' || t.sla_breach_risk)) {
        slaBreaches.push(t);
      }
    }
    return { unassignedDepartments, slaBreaches, spamBacklog };
  }, [departments, officers, tickets]);

  const visibleAdminTickets = useMemo(() => {
    if (ticketFocusFilter === 'SLA_BREACH') return actionBacklog.slaBreaches;
    if (ticketFocusFilter === 'SPAM_BACKLOG') return actionBacklog.spamBacklog;
    return tickets;
  }, [tickets, ticketFocusFilter, actionBacklog]);

  const adminStats = useMemo(() => {
    const now = Date.now();
    const weekAgo = now - 7 * 24 * 60 * 60 * 1000;
    let open = 0;
    let overdue = 0;
    let resolvedWeek = 0;
    let slaRisk = 0;
    for (const t of tickets) {
      if (!t) continue;
      const st = String(t.status || '').toLowerCase();
      const isClosed = st === 'resolved' || st === 'closed' || st.includes('awaiting') || st === 'proposed resolved' || st === 'auto_resolved' || st.startsWith('rejected');
      if (!isClosed) open += 1;
      if (t.is_overdue && !isClosed) overdue += 1;
      if (!isClosed && (t.sla_breach_risk || t.is_overdue || t.sla_alert_tier === 'RED' || t.sla_alert_tier === 'ORANGE')) {
        slaRisk += 1;
      }
      if (isClosed) {
        const dtStr = t.resolution_date || t.awaiting_confirmation_since || t.submission_date;
        const ts = dtStr ? new Date(String(dtStr).replace(' ', 'T')).getTime() : NaN;
        if (!Number.isNaN(ts) && ts >= weekAgo) resolvedWeek += 1;
      }
    }
    return { open, overdue, resolvedWeek, slaRisk };
  }, [tickets]);

  const filteredAuditLogs = useMemo(() => {
    const tq = auditTicketFilter.trim().toLowerCase();
    return auditLogs.filter(l => {
      if (!l) return false;
      if (auditActorFilter !== 'ALL') {
        const actor = String(l.actor || '').toUpperCase();
        if (actor !== auditActorFilter) return false;
      }
      if (auditDateFilter) {
        if (!String(l.timestamp || '').startsWith(auditDateFilter)) return false;
      }
      if (tq) {
        const hay = [l.grievance_id, l.tool_action, l.reasoning, l.actor].filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(tq)) return false;
      }
      return true;
    });
  }, [auditLogs, auditActorFilter, auditTicketFilter, auditDateFilter]);

  return (
    <div className="space-y-6">
      {/* Banner */}
      <div className="bg-slate-900 rounded-2xl p-5 sm:p-6 text-white shadow-md border border-slate-800 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300 mb-1">
            <ShieldCheck size={16} />
            <span>District System Administration</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight">{t('adminConsoleTitle')}</h1>
          <p className="text-xs text-slate-300 mt-1">
            SLA oversight, department bottlenecks, officer account provisioning, and full governance audit trail.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadAllWeeklyReport}
            disabled={downloadingReport}
            className="min-h-[44px] flex items-center gap-2 px-4 py-2 bg-blue-700 hover:bg-blue-800 disabled:bg-slate-600 rounded-xl text-xs font-bold cursor-pointer"
            title="Download All-Departments Weekly PDF Report"
          >
            {downloadingReport ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}
            <span>{downloadingReport ? 'Generating...' : 'Weekly PDF (All Depts)'}</span>
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="min-h-[44px] flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-xs font-bold cursor-pointer"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> {t('refresh')}
          </button>
        </div>
      </div>

      {msg && (
        <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-blue-950 text-xs font-semibold">
          {msg}
        </div>
      )}

      {/* Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-300 bg-white px-3 py-1.5 rounded-t-xl">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Admin sections">
          {[
            ['overview', t('adminHome'), BarChart2],
            ['tickets', `${t('allTicketsTab')} (${tickets.length})`, FileText],
            ['performance', t('performanceTab'), Trophy],
            ['officers', `${t('officerAccountsTab')} (${officers.length})`, Users],
            ['audit', `${t('auditLog')} (${auditLogs.length})`, Eye],
          ].map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              onClick={() => {
                closeTicketDetail();
                if (id === 'tickets') setTicketFocusFilter('ALL');
                setTab(id);
              }}
              className={`min-h-[44px] flex items-center gap-2 px-4 py-2.5 text-xs font-bold rounded-lg border-b-2 transition cursor-pointer ${
                tab === id
                  ? 'border-blue-700 text-blue-900 bg-blue-50'
                  : 'border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <Icon size={15} />
              <span>{label}</span>
            </button>
          ))}
        </div>
        {tab !== 'tickets' && !(selectedTicketDetail || detailTargetId || detailError || detailLoading) && (
          <button
            type="button"
            onClick={() => setTab('tickets')}
            className="min-h-[44px] my-1 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-slate-700 text-xs font-bold cursor-pointer"
          >
            <ArrowLeft size={13} /> Back to All Tickets
          </button>
        )}
      </div>

      {loadError ? (
        <div className="bg-rose-50 rounded-xl border border-rose-200 p-8 text-center space-y-3 text-xs text-rose-900">
          <p className="font-bold text-sm">{loadError}</p>
          <button
            type="button"
            onClick={loadAll}
            className="min-h-[44px] px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-lg font-bold cursor-pointer"
          >
            Retry Loading Console
          </button>
        </div>
      ) : loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-xs text-slate-500">
          <RefreshCw size={16} className="animate-spin inline mr-2 text-blue-700" /> Loading admin console...
        </div>
      ) : (selectedTicketDetail || detailTargetId || detailError || detailLoading) ? (
        <TicketReportCard
          ticket={selectedTicketDetail}
          departments={departments}
          detailLoading={detailLoading}
          detailError={detailError}
          onRetry={() => detailTargetId && detailTargetId !== '__error__' && openTicketDetail(selectedTicketDetail || detailTargetId)}
          onBack={() => { closeTicketDetail(); loadAll(); }}
          onViewLocation={setSelectedLocationTicket}
          onResolve={setResolveModal}
          onReassign={setReassignModal}
          onAudit={async (gid) => {
            closeTicketDetail();
            setTab('audit');
            setAuditTicketFilter(gid);
            try {
              const logs = await fetchAuditLogs({ grievance_id: gid, limit: 150 });
              setAuditLogs(logs || []);
            } catch {
              // ignore
            }
          }}
          onConfirmGroup={handleAdminConfirmGroup}
          onStatusChange={handleAdminStatusChange}
          onReleaseSpam={handleAdminReleaseSpam}
          onRejectSpam={handleAdminRejectSpam}
        />
      ) : tab === 'overview' ? (
        <div className="space-y-6">
          {/* Top Primary Focus: Only the 3 Things Needing Action Right Now */}
          <div className="bg-white rounded-xl border border-slate-300 p-5 shadow-2xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-base sm:text-lg font-bold text-slate-950">Actions Needing Attention Right Now</h2>
                <p className="text-xs sm:text-sm text-slate-600">
                  Unassigned departments, deadline breaches, and flagged spam backlog. Detailed performance and full queues live under tabs.
                </p>
              </div>
              <button
                type="button"
                onClick={() => { setTicketFocusFilter('SLA_BREACH'); setTab('tickets'); }}
                className="min-h-[44px] px-5 py-2.5 bg-accent-700 hover:bg-accent-800 text-white rounded-lg text-sm font-bold cursor-pointer whitespace-nowrap"
              >
                Open Action Queue
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <button
                type="button"
                onClick={() => setTab('officers')}
                className="min-h-[44px] bg-slate-50 rounded-xl border-2 border-amber-300 hover:border-amber-500 p-5 text-left transition cursor-pointer"
              >
                <div className="text-xs font-bold uppercase tracking-wider text-amber-900">1. Unassigned Departments</div>
                <div className="text-3xl font-extrabold text-slate-950 mt-2 officer-tabular">
                  {actionBacklog.unassignedDepartments.length}
                </div>
                <p className="text-xs text-slate-700 mt-1.5">
                  {actionBacklog.unassignedDepartments.length === 0
                    ? 'Every department has at least one active officer.'
                    : `No active officer: ${actionBacklog.unassignedDepartments.slice(0, 3).map((d) => d.department_id).join(', ')}${actionBacklog.unassignedDepartments.length > 3 ? '…' : ''}`}
                </p>
              </button>

              <button
                type="button"
                onClick={() => { setTicketFocusFilter('SLA_BREACH'); setTab('tickets'); }}
                className="min-h-[44px] bg-slate-50 rounded-xl border-2 border-rose-300 hover:border-rose-500 p-5 text-left transition cursor-pointer"
              >
                <div className="text-xs font-bold uppercase tracking-wider text-rose-900">2. SLA Breaches</div>
                <div className="text-3xl font-extrabold text-rose-800 mt-2 officer-tabular">
                  {actionBacklog.slaBreaches.length}
                </div>
                <p className="text-xs text-slate-700 mt-1.5">
                  Overdue or high deadline-risk complaints requiring immediate review.
                </p>
              </button>

              <button
                type="button"
                onClick={() => { setTicketFocusFilter('SPAM_BACKLOG'); setTab('tickets'); }}
                className="min-h-[44px] bg-slate-50 rounded-xl border-2 border-civic-300 hover:border-civic-700 p-5 text-left transition cursor-pointer"
              >
                <div className="text-xs font-bold uppercase tracking-wider text-civic-800">3. Spam-Review Backlog</div>
                <div className="text-3xl font-extrabold text-slate-950 mt-2 officer-tabular">
                  {actionBacklog.spamBacklog.length}
                </div>
                <p className="text-xs text-slate-700 mt-1.5">
                  Held submissions awaiting human confirmation or rejection.
                </p>
              </button>
            </div>
          </div>
        </div>
      ) : tab === 'performance' ? (
        <div className="space-y-6">
          {/* 4 Summary KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs">
              <div className="text-xs font-semibold text-slate-700">{t('openTicketsKpi')}</div>
              <div className="text-2xl font-extrabold text-slate-950 mt-1.5 officer-tabular">{adminStats.open}</div>
              <div className="text-xs text-slate-600 mt-1">Across all district departments</div>
            </div>
            <div className="bg-white rounded-xl border border-rose-200 p-4 shadow-2xs">
              <div className="text-xs font-semibold text-rose-800">{t('overdueKpi')}</div>
              <div className="text-2xl font-extrabold text-rose-700 mt-1.5 officer-tabular">{adminStats.overdue}</div>
              <div className="text-xs text-slate-600 mt-1">Past target SLA deadline</div>
            </div>
            <div className="bg-white rounded-xl border border-emerald-200 p-4 shadow-2xs">
              <div className="text-xs font-semibold text-emerald-800">{t('resolvedWeekKpi')}</div>
              <div className="text-2xl font-extrabold text-emerald-800 mt-1.5 officer-tabular">{adminStats.resolvedWeek}</div>
              <div className="text-xs text-slate-600 mt-1">Closed or proposed in last 7 days</div>
            </div>
            <div className="bg-white rounded-xl border border-amber-200 p-4 shadow-2xs">
              <div className="text-xs font-semibold text-amber-900">{t('highSlaRiskKpi')}</div>
              <div className="text-2xl font-extrabold text-amber-800 mt-1.5 officer-tabular">{adminStats.slaRisk}</div>
              <div className="text-xs text-slate-600 mt-1">Overdue, RED, or ORANGE risk</div>
            </div>
          </div>

          {/* Department Performance */}
          <div className="bg-white rounded-xl border border-slate-300 shadow-xs overflow-hidden">
            <div className="px-4 sm:px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Trophy size={15} className="text-amber-600" />
                <span>{t('deptPerformanceTitle')}</span>
              </h2>
              <span className="text-xs text-slate-500">{leaderboard.length} departments</span>
            </div>

            {leaderboard.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">No department performance metrics available yet.</div>
            ) : (
              <>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-600 uppercase text-[11px] border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3">Rank</th>
                        <th className="px-4 py-3">Department</th>
                        <th className="px-4 py-3 text-center">Assigned</th>
                        <th className="px-4 py-3 text-center">Resolved</th>
                        <th className="px-4 py-3 text-center">Avg Days</th>
                        <th className="px-4 py-3 text-center">SLA Breached</th>
                        <th className="px-4 py-3 text-center">Rate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 officer-tabular">
                      {leaderboard.slice(0, 12).map((d, idx) => (
                        <tr key={d.department_id || idx} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-bold text-slate-700">#{d.rank || idx + 1}</td>
                          <td className="px-4 py-2.5 font-semibold text-slate-900">
                            {d.department_name || d.department_id}
                            <span className="ml-1.5 text-[11px] font-mono text-slate-400">{d.department_id}</span>
                          </td>
                          <td className="px-4 py-2.5 text-center font-semibold">{d.total_assigned ?? 0}</td>
                          <td className="px-4 py-2.5 text-center font-semibold text-emerald-700">{d.resolved ?? 0}</td>
                          <td className="px-4 py-2.5 text-center text-slate-600">{d.avg_days ?? '—'}d</td>
                          <td className="px-4 py-2.5 text-center text-rose-700 font-semibold">{d.sla_breached ?? 0}</td>
                          <td className="px-4 py-2.5 text-center font-bold text-blue-800">{d.resolution_rate ?? 0}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="md:hidden divide-y divide-slate-200">
                  {leaderboard.slice(0, 12).map((d, idx) => (
                    <div key={d.department_id || idx} className="p-4 space-y-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">#{d.rank || idx + 1} {d.department_name || d.department_id}</span>
                        <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-800 font-bold officer-tabular">{d.resolution_rate ?? 0}%</span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-600 officer-tabular">
                        <div>Assigned: <strong>{d.total_assigned ?? 0}</strong></div>
                        <div>Resolved: <strong className="text-emerald-700">{d.resolved ?? 0}</strong></div>
                        <div>Breached: <strong className="text-rose-700">{d.sla_breached ?? 0}</strong></div>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          {/* Taluka x Category Bottleneck Matrix */}
          <div className="bg-white rounded-xl border border-slate-300 shadow-xs overflow-hidden">
            <div className="px-4 sm:px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <AlertTriangle size={15} className="text-rose-600" />
                <span>{t('bottlenecksTitle')}</span>
              </h2>
              <span className="text-xs text-slate-500">{bottlenecks.length} hotspots</span>
            </div>

            {bottlenecks.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">No taluka-category bottlenecks reported.</div>
            ) : (
              <>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-600 uppercase text-[11px] border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3">Taluka</th>
                        <th className="px-4 py-3">Category</th>
                        <th className="px-4 py-3 text-center">Volume</th>
                        <th className="px-4 py-3 text-center">Breaches</th>
                        <th className="px-4 py-3 text-center">Avg Days</th>
                        <th className="px-4 py-3 text-center">Breach Rate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 officer-tabular">
                      {bottlenecks.slice(0, 15).map((b, idx) => (
                        <tr key={`${b.taluka}-${b.category}-${idx}`} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-semibold text-slate-900">{b.taluka || 'Nanded'}</td>
                          <td className="px-4 py-2.5 text-slate-700">{b.category || 'Civic Issue'}</td>
                          <td className="px-4 py-2.5 text-center font-semibold">{b.total_cases ?? b.count ?? 0}</td>
                          <td className="px-4 py-2.5 text-center text-rose-700 font-semibold">{b.sla_breaches ?? b.breaches ?? 0}</td>
                          <td className="px-4 py-2.5 text-center text-slate-600">{b.avg_resolution_days ?? b.avg_days ?? '—'}d</td>
                          <td className="px-4 py-2.5 text-center">
                            <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                              Number(b.breach_rate || 0) >= 40 ? 'bg-rose-50 text-rose-800 border border-rose-200' : 'bg-amber-50 text-amber-800 border border-amber-200'
                            }`}>
                              {b.breach_rate ?? 0}%
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="md:hidden divide-y divide-slate-200">
                  {bottlenecks.slice(0, 15).map((b, idx) => (
                    <div key={`${b.taluka}-${b.category}-${idx}`} className="p-4 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">{b.taluka || 'Nanded'} · {b.category || 'Civic Issue'}</span>
                        <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-800 border border-rose-200 font-bold officer-tabular">
                          {b.breach_rate ?? 0}%
                        </span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-600 officer-tabular">
                        <div>Cases: <strong>{b.total_cases ?? b.count ?? 0}</strong></div>
                        <div>Breaches: <strong className="text-rose-700">{b.sla_breaches ?? b.breaches ?? 0}</strong></div>
                        <div>Avg: <strong>{b.avg_resolution_days ?? b.avg_days ?? '—'}d</strong></div>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      ) : tab === 'tickets' ? (
        <div className="bg-white rounded-xl border border-slate-300 shadow-xs overflow-hidden">
          {ticketFocusFilter !== 'ALL' && (
            <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2 text-xs">
              <span className="font-bold text-slate-900">
                Filtered Queue: {ticketFocusFilter === 'SLA_BREACH' ? 'SLA Breaches' : 'Spam-Review Backlog'} ({visibleAdminTickets.length})
              </span>
              <button
                type="button"
                onClick={() => setTicketFocusFilter('ALL')}
                className="min-h-[36px] px-3 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100 text-slate-900 font-semibold cursor-pointer"
              >
                Show All Tickets
              </button>
            </div>
          )}
          {visibleAdminTickets.length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-slate-500">No matching tickets in this view.</div>
          ) : (
            <>
              {/* Desktop Table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-100 text-slate-700 uppercase text-[11px]">
                    <tr>
                      <th className="px-4 py-3">Ticket ID</th>
                      <th className="px-4 py-3">Citizen / Lang</th>
                      <th className="px-4 py-3">Category</th>
                      <th className="px-4 py-3">Priority</th>
                      <th className="px-4 py-3">Stars</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">SLA Due / Risk</th>
                      <th className="px-4 py-3 text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {visibleAdminTickets.map((t) => (
                      <tr key={t.grievance_id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-mono font-bold text-blue-900">{t.grievance_id}</td>
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{t.citizen_name || 'Citizen'}</div>
                          <div className="text-[11px] text-slate-500">Lang: {(t.original_language || 'en').toUpperCase()}</div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-800">{t.category}</div>
                          <div className="text-[11px] text-slate-500">{getDepartmentName(t, departments, 'Unassigned')}</div>
                        </td>
                        <td className="px-4 py-3 font-bold">{t.priority}</td>
                        <td className="px-4 py-3">
                          <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-900 font-bold">
                            {'★'.repeat(t.stars || 1)}{'☆'.repeat(Math.max(0, 5 - (t.stars || 1)))} ({t.stars || 1}/5)
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge ticket={t} />
                          {t.spam_flagged && t.spam_reason && (
                            <div className="text-xs text-amber-900 font-medium max-w-[200px] truncate mt-1" title={t.spam_reason}>
                              {t.spam_reason}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div>{t.sla_due_date}</div>
                          {t.sla_breach_risk && <StatusBadge variant="sla_breach_risk" className="mt-1" />}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => openTicketDetail(t)}
                            className="min-h-[44px] px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                          >
                            <FileText size={12} /> View in detail
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile Stacked Cards (<768px) */}
              <div className="md:hidden divide-y divide-slate-200">
                {visibleAdminTickets.map((t) => (
                  <div key={t.grievance_id} className="p-4 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="font-mono font-bold text-blue-900">{t.grievance_id}</span>
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-semibold">{t.priority}</span>
                    </div>
                    <div className="font-bold text-slate-900">{t.citizen_name || 'Citizen'} · {t.category}</div>
                    <div className="text-slate-600 flex flex-wrap items-center gap-2">
                      <StatusBadge ticket={t} />
                      {t.sla_breach_risk && <StatusBadge variant="sla_breach_risk" />}
                      <span>Due: <strong>{t.sla_due_date || 'Standard SLA'}</strong></span>
                    </div>
                    <button
                      type="button"
                      onClick={() => openTicketDetail(t)}
                      className="w-full min-h-[44px] px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <FileText size={13} /> View in detail
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      ) : tab === 'officers' ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Create Officer Form */}
          <form onSubmit={handleCreateOfficer} className="bg-white rounded-xl border border-slate-300 p-5 space-y-4 shadow-xs">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 border-b border-slate-200 pb-2">
              <UserPlus size={16} className="text-emerald-700" />
              <span>{t('createOfficerTitle')}</span>
            </h3>
            <div>
              <label htmlFor="admin-off-name" className="block text-xs font-bold text-slate-700 mb-1">Officer Full Name</label>
              <input
                id="admin-off-name"
                type="text"
                value={offName}
                onChange={(e) => setOffName(e.target.value)}
                placeholder="Inspector Kulkarni"
                className="w-full min-h-[44px] px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label htmlFor="admin-off-dept" className="block text-xs font-bold text-slate-700 mb-1">Department</label>
              <div className="relative flex items-center">
                <Building2 size={14} className="text-slate-600 absolute left-2.5 pointer-events-none" aria-hidden="true" />
                <select
                  id="admin-off-dept"
                  value={offDept}
                  onChange={(e) => setOffDept(e.target.value)}
                  required
                  className="w-full min-h-[44px] pl-8 pr-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm outline-none bg-white"
                >
                  {departments.length === 0 && <option value="">Loading departments...</option>}
                  {departments.map((d) => (
                    <option key={d.department_id} value={d.department_id}>
                      {d.department_id} — {d.department_name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="admin-off-phone" className="block text-xs font-bold text-slate-700 mb-1">Phone (optional)</label>
              <input
                id="admin-off-phone"
                type="text"
                value={offPhone}
                onChange={(e) => setOffPhone(e.target.value)}
                placeholder="e.g. 9823012345"
                className="w-full min-h-[44px] px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label htmlFor="admin-off-username" className="block text-xs font-bold text-slate-700 mb-1">Username (optional)</label>
              <input
                id="admin-off-username"
                type="text"
                value={offUsername}
                onChange={(e) => setOffUsername(e.target.value)}
                placeholder="auto-generated if blank"
                className="w-full min-h-[44px] px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label htmlFor="admin-off-pw" className="block text-xs font-bold text-slate-700 mb-1">Temporary Password</label>
              <input
                id="admin-off-pw"
                type="password"
                value={offTempPw}
                onChange={(e) => setOffTempPw(e.target.value)}
                placeholder="min 6 characters"
                className="w-full min-h-[44px] px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <button
              type="submit"
              disabled={creatingOfficer}
              className="w-full min-h-[44px] py-2.5 bg-emerald-700 hover:bg-emerald-800 disabled:bg-slate-300 text-white rounded-lg text-xs font-bold cursor-pointer"
            >
              {creatingOfficer ? 'Provisioning...' : t('provisionOfficerBtn')}
            </button>
          </form>

          {/* Officer Table (Desktop) + Stacked Cards (Mobile <768px) */}
          <div className="lg:col-span-2 bg-white rounded-xl border border-slate-300 shadow-xs overflow-hidden">
            {officers.length === 0 ? (
              <div className="px-4 py-10 text-center text-xs text-slate-500">
                No officer accounts provisioned yet. Create one using the form.
              </div>
            ) : (
              <>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-100 text-slate-700 uppercase text-[11px]">
                      <tr>
                        <th className="px-4 py-3">Officer</th>
                        <th className="px-4 py-3">Username / Phone</th>
                        <th className="px-4 py-3">Department</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {officers.map((o) => {
                        const deptObj = departments.find((d) => d.department_id === o.department_id);
                        return (
                          <tr key={o.user_id} className="hover:bg-slate-50">
                            <td className="px-4 py-3 font-bold text-slate-900">{o.name}</td>
                            <td className="px-4 py-3">
                              <div className="font-mono text-slate-800">{o.username}</div>
                              <div className="text-[11px] text-slate-500">{o.phone || 'No phone'}</div>
                            </td>
                            <td className="px-4 py-3">
                              <div className="font-semibold text-slate-800">{getDepartmentName(o, departments, 'Unassigned')}</div>
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex flex-wrap items-center gap-1">
                                {o.is_active ? (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold text-xs">
                                    <CheckCircle2 size={11} /> Active
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-50 text-rose-800 border border-rose-200 font-bold text-xs">
                                    <Ban size={11} /> Disabled
                                  </span>
                                )}
                                {o.must_change_password && (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-300 font-bold text-xs">
                                    PW Change Pending
                                  </span>
                                )}
                              </div>
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex flex-wrap gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => openEditModal(o)}
                                  className="min-h-[44px] inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-bold border bg-blue-50 text-blue-800 border-blue-300 hover:bg-blue-100 cursor-pointer"
                                >
                                  <Edit3 size={12} /> Edit
                                </button>
                                <button
                                  type="button"
                                  onClick={() => { setResetPwOfficer(o); setNewPasswordInput(''); }}
                                  className="min-h-[44px] inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-bold border bg-amber-50 text-amber-900 border-amber-300 hover:bg-amber-100 cursor-pointer"
                                >
                                  <KeyRound size={12} /> Reset Password
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleToggleOfficer(o)}
                                  className={`min-h-[44px] px-2.5 py-1.5 rounded-lg text-xs font-bold border cursor-pointer ${
                                    o.is_active
                                      ? 'bg-rose-50 text-rose-800 border-rose-300 hover:bg-rose-100'
                                      : 'bg-emerald-50 text-emerald-800 border-emerald-300 hover:bg-emerald-100'
                                  }`}
                                >
                                  {o.is_active ? 'Disable' : 'Enable'}
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {/* Mobile Stacked Cards */}
                <div className="md:hidden divide-y divide-slate-200">
                  {officers.map((o) => {
                    const deptObj = departments.find((d) => d.department_id === o.department_id);
                    return (
                      <div key={o.user_id} className="p-4 space-y-2.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            <div className="font-bold text-sm text-slate-900">{o.name}</div>
                            <div className="font-mono text-slate-600">@{o.username} {o.phone ? `· ${o.phone}` : ''}</div>
                          </div>
                          {o.is_active ? (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold text-[11px]">
                              <CheckCircle2 size={11} /> Active
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-50 text-rose-800 border border-rose-200 font-bold text-[11px]">
                              <Ban size={11} /> Disabled
                            </span>
                          )}
                        </div>
                        <div className="text-slate-700 font-medium">
                          Department: {o.department_id || 'Unassigned'} {deptObj ? `— ${deptObj.department_name}` : ''}
                        </div>
                        <div className="grid grid-cols-3 gap-2 pt-1">
                          <button
                            type="button"
                            onClick={() => openEditModal(o)}
                            className="min-h-[44px] inline-flex items-center justify-center gap-1 px-2 py-2 rounded-lg text-xs font-bold border bg-blue-50 text-blue-800 border-blue-300 cursor-pointer"
                          >
                            <Edit3 size={12} /> Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => { setResetPwOfficer(o); setNewPasswordInput(''); }}
                            className="min-h-[44px] inline-flex items-center justify-center gap-1 px-2 py-2 rounded-lg text-xs font-bold border bg-amber-50 text-amber-900 border-amber-300 cursor-pointer"
                          >
                            <KeyRound size={12} /> Reset PW
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggleOfficer(o)}
                            className={`min-h-[44px] px-2 py-2 rounded-lg text-xs font-bold border cursor-pointer ${
                              o.is_active
                                ? 'bg-rose-50 text-rose-800 border-rose-300'
                                : 'bg-emerald-50 text-emerald-800 border-emerald-300'
                            }`}
                          >
                            {o.is_active ? 'Disable' : 'Enable'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Audit Log Filters */}
          <div className="bg-white rounded-xl border border-slate-300 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label htmlFor="audit-actor-filter" className="block font-bold text-slate-700 mb-1">Actor</label>
              <select
                id="audit-actor-filter"
                value={auditActorFilter}
                onChange={(e) => setAuditActorFilter(e.target.value)}
                className="w-full min-h-[44px] px-3 py-2 border border-slate-300 rounded-lg bg-slate-50 font-semibold outline-none"
              >
                <option value="ALL">All Actors</option>
                <option value="HUMAN_OFFICER">HUMAN_OFFICER</option>
                <option value="CITIZEN">CITIZEN</option>
                <option value="AI_SYSTEM">AI_SYSTEM</option>
                <option value="SYSTEM">SYSTEM</option>
              </select>
            </div>
            <div>
              <label htmlFor="audit-ticket-filter" className="block font-bold text-slate-700 mb-1">Ticket ID / Action</label>
              <div className="relative">
                <Search size={13} className="absolute left-3 top-3.5 text-slate-600" aria-hidden="true" />
                <input
                  id="audit-ticket-filter"
                  type="text"
                  value={auditTicketFilter}
                  onChange={(e) => setAuditTicketFilter(e.target.value)}
                  placeholder="e.g. GRV-LIVE-0001"
                  className="w-full min-h-[44px] pl-8 pr-3 py-2 border border-slate-300 rounded-lg bg-slate-50 outline-none"
                />
              </div>
            </div>
            <div>
              <label htmlFor="audit-date-filter" className="block font-bold text-slate-700 mb-1">Date</label>
              <input
                id="audit-date-filter"
                type="date"
                value={auditDateFilter}
                onChange={(e) => setAuditDateFilter(e.target.value)}
                className="w-full min-h-[44px] px-3 py-2 border border-slate-300 rounded-lg bg-slate-50 outline-none"
              />
            </div>
            <div className="flex items-end gap-2">
              <button
                type="button"
                onClick={() => { setAuditActorFilter('ALL'); setAuditTicketFilter(''); setAuditDateFilter(''); }}
                className="min-h-[44px] px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold rounded-lg border border-slate-300 cursor-pointer"
              >
                Reset ({filteredAuditLogs.length})
              </button>
              <button
                type="button"
                onClick={() => downloadAuditLogExport('csv', { actor: auditActorFilter }).catch((e) => notify({ type: 'error', message: e.message }))}
                className="min-h-[44px] px-3 py-2 bg-white hover:bg-slate-50 text-slate-900 font-bold rounded-lg border border-slate-300 inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download size={13} /> CSV
              </button>
              <button
                type="button"
                onClick={() => downloadAuditLogExport('pdf', { actor: auditActorFilter }).catch((e) => notify({ type: 'error', message: e.message }))}
                className="min-h-[44px] px-3 py-2 bg-white hover:bg-slate-50 text-slate-900 font-bold rounded-lg border border-slate-300 inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download size={13} /> PDF
              </button>
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-300 p-4 space-y-2.5 max-h-[540px] overflow-y-auto shadow-xs">
            {filteredAuditLogs.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">No audit entries match your filters.</div>
            ) : filteredAuditLogs.map((l) => (
              <div key={l.log_id} className="p-3.5 rounded-lg border border-slate-200 bg-slate-50 text-xs space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-slate-900">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-slate-900 text-white text-xs">{l.actor}</span>
                    <span>{l.tool_action}</span>
                    {l.grievance_id && (
                      <button
                        type="button"
                        onClick={() => openTicketDetail(l.grievance_id)}
                        className="font-mono text-blue-800 hover:underline cursor-pointer"
                      >
                        {l.grievance_id}
                      </button>
                    )}
                  </div>
                  <span className="text-[11px] font-mono font-normal text-slate-500 officer-tabular">{l.timestamp}</span>
                </div>
                <p className="text-slate-700 leading-relaxed">{l.reasoning}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Edit Officer Modal */}
      {editingOfficer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleSaveOfficerEdit} className="bg-white rounded-2xl max-w-md w-full p-5 border border-slate-300 shadow-2xl space-y-3.5 text-xs">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2">
              <h3 className="font-bold text-sm text-slate-900 flex items-center gap-1.5">
                <Edit3 size={15} className="text-blue-700" /> Edit Officer ({editingOfficer.username})
              </h3>
              <button type="button" onClick={() => setEditingOfficer(null)} className="p-1 rounded hover:bg-slate-100 cursor-pointer">
                <X size={16} />
              </button>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={editForm.name}
                onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Department</label>
              <select
                required
                value={editForm.department_id}
                onChange={(e) => setEditForm({ ...editForm, department_id: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 outline-none bg-white"
              >
                {departments.map((d) => (
                  <option key={d.department_id} value={d.department_id}>
                    {d.department_id} — {d.department_name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Username</label>
              <input
                type="text"
                required
                value={editForm.username}
                onChange={(e) => setEditForm({ ...editForm, username: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Phone</label>
              <input
                type="text"
                value={editForm.phone}
                onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                placeholder="Optional phone number"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditingOfficer(null)} className="min-h-[44px] px-4 py-2 border border-slate-300 rounded-lg font-bold text-slate-700 cursor-pointer">
                Cancel
              </button>
              <button type="submit" className="min-h-[44px] px-4 py-2 bg-blue-800 hover:bg-blue-900 text-white rounded-lg font-bold cursor-pointer">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Reset Officer Password Modal */}
      {resetPwOfficer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleResetPasswordSubmit} className="bg-white rounded-2xl max-w-sm w-full p-5 border border-slate-300 shadow-2xl space-y-3.5 text-xs">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2">
              <h3 className="font-bold text-sm text-slate-900 flex items-center gap-1.5">
                <KeyRound size={15} className="text-amber-700" /> Reset Officer Password
              </h3>
              <button type="button" onClick={() => setResetPwOfficer(null)} className="p-1 rounded hover:bg-slate-100 cursor-pointer">
                <X size={16} />
              </button>
            </div>
            <p className="text-slate-700 leading-relaxed">
              Set a temporary password for <strong>{resetPwOfficer.name}</strong> (<code>@{resetPwOfficer.username}</code>). Active sessions will be revoked and the officer will be required to change this password on their next login.
            </p>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Temporary Password (min 6 characters)</label>
              <input
                type="password"
                required
                minLength={6}
                autoComplete="new-password"
                value={newPasswordInput}
                onChange={(e) => setNewPasswordInput(e.target.value)}
                placeholder="Enter new password"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 outline-none focus:ring-2 focus:ring-amber-600"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setResetPwOfficer(null)} className="min-h-[44px] px-4 py-2 border border-slate-300 rounded-lg font-bold text-slate-700 cursor-pointer">
                Cancel
              </button>
              <button type="submit" className="min-h-[44px] px-4 py-2 bg-amber-700 hover:bg-amber-800 text-white rounded-lg font-bold cursor-pointer">
                Reset Password
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Reassign Modal */}
      {reassignModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-black/40" onClick={() => setReassignModal(null)} />
          <div className="relative bg-white rounded-xl shadow-2xl w-full max-w-sm p-6 border border-slate-300">
            <h2 className="font-bold text-slate-900 text-base mb-1">Assign / Reassign Department</h2>
            <p className="text-xs text-slate-500 mb-4">Case ID: <strong>{reassignModal.grievance_id}</strong></p>
            <select value={targetDept} onChange={e => setTargetDept(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-semibold text-slate-800 mb-3 outline-none focus:ring-2 focus:ring-blue-600">
              <option value="">Select Target Department</option>
              {departments.map(d => (
                <option key={d.department_id} value={d.department_id}>{d.department_name}</option>
              ))}
            </select>
            <textarea value={officerNotes} onChange={e => setOfficerNotes(e.target.value)}
              placeholder="Officer instruction / transfer notes..." rows={3}
              className="w-full border border-slate-300 rounded-lg p-2.5 text-xs text-slate-800 mb-4 outline-none focus:ring-2 focus:ring-blue-600 resize-none" />
            <div className="flex gap-2 justify-end">
              <button type="button" onClick={() => setReassignModal(null)}
                className="min-h-[44px] px-4 py-2 text-xs font-bold border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 cursor-pointer">Cancel</button>
              <button type="button" onClick={handleAdminAssignSubmit}
                className="min-h-[44px] px-4 py-2 text-xs bg-blue-800 hover:bg-blue-900 text-white rounded-lg font-bold cursor-pointer shadow-xs">Confirm Transfer</button>
            </div>
          </div>
        </div>
      )}

      {/* Resolve Modal */}
      {resolveModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-black/40" onClick={() => setResolveModal(null)} />
          <div className="relative bg-white rounded-xl shadow-2xl w-full max-w-sm p-6 border border-slate-300">
            <h2 className="font-bold text-slate-900 text-base mb-1">Complete Grievance Resolution</h2>
            <p className="text-xs text-slate-500 mb-4">Case ID: <strong>{resolveModal.grievance_id}</strong></p>
            <textarea value={resolutionText} onChange={e => setResolutionText(e.target.value)}
              placeholder="Record official department action taken for redressal..." rows={4}
              className="w-full border border-slate-300 rounded-lg p-2.5 text-xs text-slate-800 mb-4 outline-none focus:ring-2 focus:ring-emerald-600 resize-none font-medium" />
            <div className="flex gap-2 justify-end">
              <button type="button" onClick={() => setResolveModal(null)}
                className="min-h-[44px] px-4 py-2 text-xs font-bold border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 cursor-pointer">Cancel</button>
              <button type="button" onClick={handleAdminResolveSubmit}
                className="min-h-[44px] px-4 py-2 text-xs bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg font-bold cursor-pointer shadow-xs">Confirm Resolution</button>
            </div>
          </div>
        </div>
      )}

      {selectedLocationTicket && (
        <LocationDetailsModal
          ticket={selectedLocationTicket}
          onClose={() => setSelectedLocationTicket(null)}
        />
      )}
    </div>
  );
}
