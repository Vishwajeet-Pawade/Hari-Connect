import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Terminal, Activity, RefreshCw, Clock, Trash2,
  Shield, Database, FileText, Lock
} from 'lucide-react';
import {
  fetchDevSystemHealth, fetchAuditLogs, fetchLiveGrievances,
  expireTicketSla, resetDevDatabase
} from '../api';
import { useUi } from '../context/UiContext';
import StatusBadge from './StatusBadge';
import SLABacktestProof from './SLABacktestProof';
import {
  isTicketResolved,
  isAwaitingConfirmation,
  getDeadlineMetrics,
} from '../ui2/ui2Helpers';

const SUMMARY_COPY = {
  en: {
    atAGlance: 'Tickets at a glance',
    categoryCol: 'Category',
    countCol: 'Count',
    all: 'Total complaints',
    open: 'Open',
    due_soon: 'Due soon',
    overdue: 'Overdue',
    review: 'Needs review',
    resolved: 'Resolved',
    showing: 'Filter:',
    showAll: 'Show all',
    noMatch: 'No masked tickets match this filter.',
    ticketCount: (n) => `${n} ticket(s)`,
    diagBadge: 'Developer · System Diagnostics',
    diagHeading: 'System Diagnostics (Live Backend Telemetry)',
    diagSub: 'Real-time runtime flags, database counts, and vector index stats from /api/dev/system. No citizen PII is exposed here.',
    lastChecked: 'Last checked',
    apiStatus: 'API status',
    geminiFlag: 'Gemini API key configured',
    pastSlaFlag: 'DEMO_ALLOW_PAST_SLA',
    embedderMode: 'Embedder mode',
    embedderFlag: 'INCIDENT_EMBEDDER',
    ragCollection: 'Vector collection',
    ragVectors: 'Indexed Chroma vectors',
    auditLogsCount: 'Audit log rows',
    enabled: 'Enabled',
    disabled: 'Disabled',
    yes: 'Yes',
    no: 'No',
    unavailable: '—',
    maskedNote: 'Protected citizen grievances remain strictly masked in developer views.',
    retryTelemetry: 'Retry Telemetry',
    loadingTelemetry: 'Loading telemetry...',
    catDepts: 'Categories / Depts',
    historyRows: 'History Rows',
    liveReminders: 'Live Tickets / Reminders',
    usersSessions: 'Users / Active Sessions',
    noLiveTickets: 'No live tickets in database.',
    colId: 'ID',
    colCitizen: 'Citizen (Masked if Sensitive)',
    colStatus: 'Status',
    colStars: 'Stars',
    colSlaDue: 'SLA Due',
    protectedTag: 'PROTECTED',
    auditLogsTitle: 'System & Agent Audit Logs',
    entriesUnit: (n) => `${n} entries`,
  },
  mr: {
    atAGlance: 'तक्रारींचा गोषवारा',
    categoryCol: 'प्रवर्ग',
    countCol: 'संख्या',
    all: 'एकूण तक्रारी',
    open: 'प्रलंबित / सुरू',
    due_soon: 'लवकरच मुदत संपणाऱ्या',
    overdue: 'मुदतबाह्य',
    review: 'मानवी तपासणी आवश्यक',
    resolved: 'निराकरण पूर्ण',
    showing: 'फिल्टर:',
    showAll: 'सर्व दाखवा',
    noMatch: 'या फिल्टरनुसार कोणतीही गोपनीय तक्रार नाही.',
    ticketCount: (n) => `${n} तक्रार(री)`,
    diagBadge: 'डेव्हलपर · सिस्टम निदान',
    diagHeading: 'सिस्टम निदान (थेट बॅकएंड माहिती)',
    diagSub: '/api/dev/system वरून मिळणारी प्रत्यक्ष स्थिती, डेटाबेस संख्या आणि वेक्टर इंडेक्स तपशील. येथे नागरिकांची वैयक्तिक माहिती उघड केली जात नाही.',
    lastChecked: 'शेवटची तपासणी',
    apiStatus: 'API स्थिती',
    geminiFlag: 'Gemini API की सेट आहे का',
    pastSlaFlag: 'DEMO_ALLOW_PAST_SLA',
    embedderMode: 'एम्बेडेर मोड',
    embedderFlag: 'INCIDENT_EMBEDDER',
    ragCollection: 'वेक्टर कलेक्शन',
    ragVectors: 'इंडेक्स केलेले Chroma वेक्टर',
    auditLogsCount: 'ऑडिट लॉग नोंदी',
    enabled: 'सुरू',
    disabled: 'बंद',
    yes: 'होय',
    no: 'नाही',
    unavailable: '—',
    maskedNote: 'संवेदनशील नागरिक तक्रारी डेव्हलपर दृश्यात पूर्णपणे गोपनीय ठेवल्या जातात.',
    retryTelemetry: 'पुन्हा प्रयत्न करा',
    loadingTelemetry: 'सिस्टम माहिती लोड होत आहे...',
    catDepts: 'प्रवर्ग / विभाग',
    historyRows: 'ऐतिहासिक नोंदी',
    liveReminders: 'थेट तक्रारी / स्मरणपत्रे',
    usersSessions: 'वापरकर्ते / सक्रिय सत्रे',
    noLiveTickets: 'डेटाबेसमध्ये थेट तक्रारी नाहीत.',
    colId: 'क्रमांक',
    colCitizen: 'नागरिक (संवेदनशील असल्यास गोपनीय)',
    colStatus: 'स्थिती',
    colStars: 'तारे',
    colSlaDue: 'SLA मुदत',
    protectedTag: 'गोपनीय',
    auditLogsTitle: 'सिस्टम आणि एजंट ऑडिट नोंदवही',
    entriesUnit: (n) => `${n} नोंदी`,
  },
  hi: {
    atAGlance: 'शिकायतों का संक्षिप्त विवरण',
    categoryCol: 'श्रेणी',
    countCol: 'संख्या',
    all: 'कुल शिकायतें',
    open: 'सक्रिय / खुली',
    due_soon: 'जल्द समय-सीमा समाप्त',
    overdue: 'अतिदेय (विलंबित)',
    review: 'समीक्षा आवश्यक',
    resolved: 'निस्तारित',
    showing: 'फ़िल्टर:',
    showAll: 'सभी दिखाएँ',
    noMatch: 'इस फ़िल्टर से कोई गोपनीय शिकायत नहीं मिली।',
    ticketCount: (n) => `${n} शिकायत(तें)`,
    diagBadge: 'डेवलपर · सिस्टम निदान',
    diagHeading: 'सिस्टम निदान (लाइव बैकएंड टेलीमेट्री)',
    diagSub: '/api/dev/system से प्राप्त वास्तविक रनटाइम फ़्लैग, डेटाबेस गणना और वेक्टर इंडेक्स आँकड़े। यहाँ नागरिक की व्यक्तिगत जानकारी नहीं दिखती।',
    lastChecked: 'अंतिम जाँच',
    apiStatus: 'API स्थिति',
    geminiFlag: 'Gemini API कुंजी सेट है',
    pastSlaFlag: 'DEMO_ALLOW_PAST_SLA',
    embedderMode: 'एम्बेडेर मोड',
    embedderFlag: 'INCIDENT_EMBEDDER',
    ragCollection: 'वेक्टर कलेक्शन',
    ragVectors: 'इंडेक्स किए गए Chroma वेक्टर',
    auditLogsCount: 'ऑडिट लॉग प्रविष्टियाँ',
    enabled: 'सक्षम',
    disabled: 'अक्षम',
    yes: 'हाँ',
    no: 'नहीं',
    unavailable: '—',
    maskedNote: 'संवेदनशील नागरिक शिकायतें डेवलपर दृश्य में पूरी तरह गोपनीय रखी जाती हैं।',
    retryTelemetry: 'पुनः प्रयास करें',
    loadingTelemetry: 'टेलीमेट्री लोड हो रही है...',
    catDepts: 'श्रेणियां / विभाग',
    historyRows: 'ऐतिहासिक पंक्तियां',
    liveReminders: 'लाइव शिकायतें / रिमाइंडर',
    usersSessions: 'उपयोगकर्ता / सक्रिय सत्र',
    noLiveTickets: 'डेटाबेस में कोई लाइव शिकायत नहीं है।',
    colId: 'ID',
    colCitizen: 'नागरिक (संवेदनशील होने पर गोपनीय)',
    colStatus: 'स्थिति',
    colStars: 'स्टार',
    colSlaDue: 'SLA अंतिम तिथि',
    protectedTag: 'गोपनीय',
    auditLogsTitle: 'सिस्टम व एजेंट ऑडिट लॉग',
    entriesUnit: (n) => `${n} प्रविष्टियाँ`,
  },
};

function matchesFilterKind(ticket, kind) {
  if (kind === 'open') return !isTicketResolved(ticket) && !isAwaitingConfirmation(ticket);
  if (kind === 'due_soon') {
    if (isTicketResolved(ticket)) return false;
    const m = getDeadlineMetrics(ticket);
    return ticket.sla_alert_tier === 'ORANGE' || m.kind === 'due_today';
  }
  if (kind === 'overdue') return !isTicketResolved(ticket) && getDeadlineMetrics(ticket).kind === 'overdue';
  if (kind === 'review') {
    return ticket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' || ticket.status === 'Flagged - Spam Review';
  }
  if (kind === 'resolved') return isTicketResolved(ticket);
  return true;
}

export default function DeveloperConsole() {
  const { notify, confirmAction, t, lang } = useUi();
  const c = SUMMARY_COPY[lang] || SUMMARY_COPY.en;
  const ticketsSectionRef = useRef(null);
  const [health, setHealth] = useState(null);
  const [logs, setLogs] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [filterKind, setFilterKind] = useState('all');
  const [expireId, setExpireId] = useState('');
  const [msg, setMsg] = useState('');
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);

  const counts = useMemo(() => ({
    all: tickets.length,
    open: tickets.filter((tk) => matchesFilterKind(tk, 'open')).length,
    due_soon: tickets.filter((tk) => matchesFilterKind(tk, 'due_soon')).length,
    overdue: tickets.filter((tk) => matchesFilterKind(tk, 'overdue')).length,
    review: tickets.filter((tk) => matchesFilterKind(tk, 'review')).length,
    resolved: tickets.filter((tk) => matchesFilterKind(tk, 'resolved')).length,
  }), [tickets]);

  const filteredTickets = useMemo(
    () => tickets.filter((tk) => matchesFilterKind(tk, filterKind)),
    [tickets, filterKind]
  );

  const openFilteredTickets = (kind) => {
    setFilterKind(kind);
    if (ticketsSectionRef.current) {
      ticketsSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const loadData = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [h, l, t] = await Promise.all([
        fetchDevSystemHealth(),
        fetchAuditLogs({ limit: 100 }),
        fetchLiveGrievances(),
      ]);
      setHealth(h);
      setLogs(l || []);
      setTickets(t || []);
    } catch (err) {
      const m = err.message || 'Failed to load developer telemetry.';
      setLoadError(m);
      setMsg(m);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleExpireSla = async () => {
    if (!expireId.trim()) return;
    setMsg('');
    try {
      const updated = await expireTicketSla(expireId.trim());
      const m = `SLA moved into the past for ${updated.grievance_id} (due: ${updated.sla_due_date}).`;
      setMsg(m);
      notify({ type: 'success', message: m });
      await loadData();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to expire SLA.' });
    }
  };

  const handleResetDb = async () => {
    const res = await confirmAction({
      title: 'Reset Live Database',
      message: 'Reset live grievances, reminders, notifications, webhooks, and audit logs? User accounts stay intact.',
      confirmLabel: 'Reset Live Database',
      tone: 'danger',
    });
    if (!res?.confirmed) return;
    setMsg('');
    try {
      const resData = await resetDevDatabase();
      const m = `Database reset complete: cleared ${resData.deleted?.live_grievances || 0} live ticket(s).`;
      setMsg(m);
      notify({ type: 'success', message: m });
      await loadData();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to reset database.' });
    }
  };

  return (
    <div className="space-y-6">
      {/* Banner */}
      <div className="bg-[#073B3E] rounded-sm p-5 sm:p-6 text-white border border-[#05333A] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#E8C15A] mb-1">
            <Terminal size={16} />
            <span>{c.diagBadge}</span>
          </div>
          <h1
            className="text-xl sm:text-2xl font-bold tracking-tight"
            style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
          >
            {t('devConsoleTitle')}
          </h1>
          <p className="text-xs text-white/80 mt-1">
            {c.maskedNote}
          </p>
        </div>
        <button
          type="button"
          onClick={loadData}
          className="min-h-[40px] flex items-center gap-2 px-4 py-2 bg-[#E8C15A] hover:bg-[#DCB246] text-[#073B3E] rounded-sm text-xs font-bold cursor-pointer transition-colors"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> {t('refresh')}
        </button>
      </div>

      {msg && (
        <div className="p-3 rounded-sm bg-[#F0F7F4] border border-[#B7D7C8] text-[#14533D] text-xs font-semibold">
          {msg}
        </div>
      )}

      {loadError ? (
        <div className="bg-rose-50 border border-rose-200 rounded-sm p-6 text-center space-y-3 text-xs text-rose-900">
          <p className="font-bold text-sm">{loadError}</p>
          <button
            type="button"
            onClick={loadData}
            className="min-h-[44px] px-4 py-2 bg-[#073B3E] hover:bg-[#052a2c] text-white font-bold rounded-sm cursor-pointer"
          >
            {c.retryTelemetry}
          </button>
        </div>
      ) : loading ? (
        <div className="bg-white rounded-sm border border-[#DCE3E3] p-10 text-center text-xs text-[#556466]">
          <RefreshCw size={16} className="animate-spin inline mr-2 text-[#073B3E]" /> {c.loadingTelemetry}
        </div>
      ) : health && (
        <section className="space-y-4">
          <div className="bg-white border border-[#DCE3E3] border-l-4 border-l-[#F4C542] rounded-sm p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-[#073B3E] flex items-center gap-2">
                <Activity size={16} className="text-[#073B3E] shrink-0" />
                <span>{c.diagHeading}</span>
              </h2>
              <p className="text-xs text-[#4A5B5E] mt-0.5">{c.diagSub}</p>
            </div>
            <div className="text-xs text-[#4A5B5E] font-mono shrink-0">
              {c.lastChecked}: <strong>{health.timestamp ? String(health.timestamp).replace('T', ' ').slice(0, 19) : c.unavailable}</strong>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="bg-white rounded-sm border border-[#DCE3E3] p-4 space-y-2 text-xs min-w-0">
              <div className="font-bold text-[#073B3E] flex items-center gap-2 border-b border-[#DCE3E3] pb-2">
                <Activity size={15} className="text-[#073B3E]" /> {t('runtimeStatus')}
              </div>
              <div className="flex justify-between gap-2"><span>{c.apiStatus}:</span><strong className="text-emerald-800 uppercase">{health.status || c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.geminiFlag}:</span><strong>{health.flags?.gemini_api_configured ? c.yes : c.no}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.pastSlaFlag}:</span><strong>{health.flags?.demo_allow_past_sla ? c.enabled : c.disabled}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.embedderMode}:</span><strong className="font-mono text-right break-all">{health.rag?.embedder_mode || c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.embedderFlag}:</span><strong className="font-mono text-right break-all">{health.flags?.incident_embedder || c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.ragCollection}:</span><strong className="font-mono text-right break-all">{health.rag?.collection_name || c.unavailable}</strong></div>
            </div>

            <div className="bg-white rounded-sm border border-[#DCE3E3] p-4 space-y-2 text-xs min-w-0">
              <div className="font-bold text-[#073B3E] flex items-center gap-2 border-b border-[#DCE3E3] pb-2">
                <Database size={15} className="text-[#073B3E]" /> {t('sqliteVectorCounts')}
              </div>
              <div className="flex justify-between gap-2"><span>{c.catDepts}:</span><strong className="tabular-nums">{health.counts?.categories ?? c.unavailable} / {health.counts?.departments ?? c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.historyRows}:</span><strong className="tabular-nums">{health.counts?.grievance_history ?? c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.ragVectors}:</span><strong className="tabular-nums">{health.rag?.indexed_vectors ?? c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.liveReminders}:</span><strong className="tabular-nums">{health.counts?.live_grievances ?? c.unavailable} / {health.counts?.reminders ?? c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.auditLogsCount}:</span><strong className="tabular-nums">{health.counts?.audit_logs ?? c.unavailable}</strong></div>
              <div className="flex justify-between gap-2"><span>{c.usersSessions}:</span><strong className="tabular-nums">{health.counts?.users ?? c.unavailable} / {health.counts?.active_sessions ?? c.unavailable}</strong></div>
            </div>

            <div className="bg-white rounded-sm border border-[#DCE3E3] p-4 space-y-3 text-xs min-w-0">
              <div className="font-bold text-[#073B3E] flex items-center gap-2 border-b border-[#DCE3E3] pb-2">
                <Shield size={15} className="text-[#8A5A00]" /> {t('demoTools')}
              </div>
              <div className="flex flex-col sm:flex-row gap-2 min-w-0">
                <input
                  type="text"
                  aria-label="Ticket ID for SLA expiration"
                  value={expireId}
                  onChange={(e) => setExpireId(e.target.value)}
                  placeholder="GRV-LIVE-0001"
                  className="min-w-0 flex-1 min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm text-xs uppercase"
                />
                <button
                  type="button"
                  onClick={handleExpireSla}
                  className="min-h-[44px] px-3.5 py-2 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold rounded-sm flex items-center justify-center gap-1 cursor-pointer flex-shrink-0"
                >
                  <Clock size={12} /> {t('expireSla')}
                </button>
              </div>
              <button
                type="button"
                onClick={handleResetDb}
                className="w-full min-h-[44px] py-2 bg-rose-700 hover:bg-rose-800 text-white font-bold rounded-sm flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Trash2 size={13} /> {t('resetLiveDb')}
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Clickable Summary Counts (uses already-masked developer ticket list) */}
      {!loading && !loadError && (
      <section className="space-y-2.5">
        <h2 className="text-xs font-bold uppercase tracking-wider text-[#4A5B5E]">{c.atAGlance}</h2>
        <div className="flex flex-wrap items-center gap-2">
          {[
            ['all', c.all, counts.all],
            ['open', c.open, counts.open],
            ['due_soon', c.due_soon, counts.due_soon],
            ['overdue', c.overdue, counts.overdue],
            ['review', c.review, counts.review],
            ['resolved', c.resolved, counts.resolved],
          ].map(([kind, label, val]) => {
            const isActive = filterKind === kind;
            return (
              <button
                key={kind}
                type="button"
                aria-pressed={isActive}
                aria-label={`${label}: ${val}`}
                onClick={() => openFilteredTickets(kind)}
                className={`h-9 px-3.5 rounded-full border text-xs font-semibold inline-flex items-center gap-2 cursor-pointer transition-colors whitespace-nowrap ${
                  isActive
                    ? 'bg-[#073B3E] border-[#073B3E] text-white'
                    : 'bg-white border-[#DCE3E3] text-[#202B2C] hover:bg-[#F4F7F7]'
                }`}
              >
                <span>{label}</span>
                <span className={`min-w-[1.25rem] text-center px-1.5 py-0.5 rounded font-mono text-[11px] font-bold leading-none tabular-nums ${
                  isActive ? 'bg-[#E8C15A] text-[#073B3E]' : 'bg-[#EEF2F2] text-[#073B3E]'
                }`}>
                  {val}
                </span>
              </button>
            );
          })}
        </div>
      </section>
      )}

      {/* Protected-Masked Live Tickets View */}
      <div ref={ticketsSectionRef} className="bg-white rounded-sm border border-[#DCE3E3] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DCE3E3] pb-2">
          <h3 className="text-xs font-bold text-[#073B3E] uppercase tracking-wider flex items-center gap-1.5">
            <Lock size={14} className="text-[#8A5A00]" /> {t('liveTicketsMasked')}
          </h3>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {filterKind !== 'all' && (
              <>
                <span className="px-2 py-0.5 rounded-sm bg-[#F2F6F6] text-[#073B3E] font-semibold border border-[#DCE3E3]">
                  {c.showing} {c[filterKind]}
                </span>
                <button
                  type="button"
                  onClick={() => setFilterKind('all')}
                  className="min-h-[32px] px-2.5 py-1 rounded-sm border border-[#DCE3E3] bg-white text-[#073B3E] font-semibold hover:bg-[#F4F7F7] cursor-pointer"
                >
                  {c.showAll}
                </button>
              </>
            )}
            <span className="text-[#556466] tabular-nums">{c.ticketCount(filteredTickets.length)}</span>
          </div>
        </div>

        {tickets.length === 0 ? (
          <div className="py-8 text-center text-xs text-[#556466]">{c.noLiveTickets}</div>
        ) : filteredTickets.length === 0 ? (
          <div className="py-8 text-center text-xs text-[#556466]">{c.noMatch}</div>
        ) : (
          <>
            <div className="hidden md:block overflow-x-auto max-h-64 overflow-y-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3] uppercase text-[11px] font-bold">
                  <tr>
                    <th className="px-3 py-2">{c.colId}</th>
                    <th className="px-3 py-2">{c.colCitizen}</th>
                    <th className="px-3 py-2">{c.colStatus}</th>
                    <th className="px-3 py-2">{c.colStars}</th>
                    <th className="px-3 py-2">{c.colSlaDue}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6ECEC]">
                  {filteredTickets.map((t) => (
                    <tr key={t.grievance_id}>
                      <td className="px-3 py-2 font-mono font-bold text-[#073B3E]">{t.grievance_id}</td>
                      <td className="px-3 py-2">
                        <span className="font-semibold">{t.citizen_name}</span>
                        {t.sensitive && <span className="ml-2 px-1.5 py-0.5 rounded-sm bg-amber-100 text-amber-900 text-[10px] font-bold">{c.protectedTag}</span>}
                      </td>
                      <td className="px-3 py-2">
                        <StatusBadge ticket={t} />
                        {t.sla_breach_risk && <StatusBadge variant="sla_breach_risk" className="ml-1" />}
                      </td>
                      <td className="px-3 py-2">{t.stars || 1}/5</td>
                      <td className="px-3 py-2">{t.sla_due_date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="md:hidden divide-y divide-[#E6ECEC] max-h-72 overflow-y-auto">
              {filteredTickets.map((t) => (
                <div key={t.grievance_id} className="py-3 space-y-1 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-[#073B3E]">{t.grievance_id}</span>
                    {t.sensitive && <span className="px-1.5 py-0.5 rounded-sm bg-amber-100 text-amber-900 text-[10px] font-bold">{c.protectedTag}</span>}
                  </div>
                  <div className="font-semibold text-[#1A1A1A]">{t.citizen_name}</div>
                  <div className="text-[#556466] flex flex-wrap items-center gap-2 text-[11px]">
                    <StatusBadge ticket={t} />
                    <span>{c.colStars}: {t.stars || 1}/5</span>
                    <span>{c.colSlaDue}: {t.sla_due_date || 'N/A'}</span>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      {/* SLA Precision / Recall Backtest Proof (Developer-Only) */}
      <SLABacktestProof />

      {/* System Audit Logs */}
      <div className="bg-white rounded-sm border border-[#DCE3E3] p-4 space-y-3">
        <div className="flex items-center justify-between border-b border-[#DCE3E3] pb-2">
          <h3 className="text-xs font-bold text-[#073B3E] uppercase tracking-wider flex items-center gap-1.5">
            <FileText size={14} className="text-[#073B3E]" /> {c.auditLogsTitle}
          </h3>
          <span className="text-xs text-[#556466]">{c.entriesUnit(logs.length)}</span>
        </div>
        <div className="space-y-2 max-h-80 overflow-y-auto">
          {logs.map((l) => (
            <div key={l.log_id} className="p-3 rounded-sm border border-[#DCE3E3] bg-[#FAFBFB] text-xs">
              <div className="flex justify-between font-bold text-slate-900">
                <span>[{l.actor}] {l.tool_action} {l.grievance_id ? `· ${l.grievance_id}` : ''}</span>
                <span className="text-[11px] font-normal text-slate-500">{l.timestamp}</span>
              </div>
              <p className="text-slate-700 mt-0.5">{l.reasoning}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
