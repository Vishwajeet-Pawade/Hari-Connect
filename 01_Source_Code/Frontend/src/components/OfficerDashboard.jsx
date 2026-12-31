import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  ShieldAlert, AlertTriangle, Users, User, RefreshCw, CheckCircle2, Eye,
  X, ChevronRight, ChevronDown, Layers, Lock, Sparkles,
  MessageSquare, MapPin, Calendar, ArrowLeft, Filter,
  Camera, Clock, Building2, Search, ShieldCheck, Zap, Trophy,
  Download, Landmark, LayoutDashboard, LogOut, FileBarChart2, Menu, ArrowUpRight, Bell, FileText, Sun, Moon
} from 'lucide-react';
import ActionCenter from './ActionCenter';
import HotspotMap from './HotspotMap';
import PerformanceTracker from './PerformanceTracker';
import LocationDetailsModal from './LocationDetailsModal';
import OfficerAccountModal from './OfficerAccountModal';
import SLABacktestProof from './SLABacktestProof';
import ComplaintDetailsView from './officer/ComplaintDetailsView';
import {
  detectLang, isTicketResolved, getSlaDaysLeftInfo, getUrgencyBorderClass,
  LangTag, PriorityTag, StatusTag, SlaTag,
  SectionPanel, LoadingState, EmptyState, ErrorState, EnterpriseModal
} from './officer/OfficerUi';
import {
  fetchLiveGrievances, fetchGrievanceById, confirmIncidentGroup,
  assignGrievance, updateGrievanceStatus, fetchAuditLogs,
  fetchClusterReport, fetchClusterMembers, downloadWeeklyReport,
  downloadAllDepartmentsWeeklyReport, downloadAuditLogExport, addTimelineMilestone,
  releaseFlaggedGrievance, fetchNotifications
} from '../api';
import { readAfterFixPhoto } from '../utils/afterFixPhoto';
import { useUi } from '../context/UiContext';
import TrustBanner from './TrustBanner';
import StatusBadge from './StatusBadge';

// Re-export ComplaintDetailsView as TicketReportCard so AdminDashboard stays compatible.
export const TicketReportCard = ComplaintDetailsView;

function isAtRiskTicket(ticket) {
  return Boolean(
    ticket?.sla_breach_risk ||
    ticket?.is_overdue ||
    ticket?.sla_alert_tier === 'RED' ||
    ticket?.sla_alert_tier === 'ORANGE'
  );
}

// ── Ticket Card (Clean Administrative Record Card for Mobile & Card Mode) ─────
function TicketCard({
  ticket,
  departments = [],
  onConfirmGroup,
  onAudit,
  onReassign,
  onResolve,
  onViewPhoto,
  onSelectTicket,
  onViewLocation,
}) {
  const [showAdditional, setShowAdditional] = useState(false);

  const isSensitive = ticket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED';
  const isProtected = Boolean(ticket.sensitive || ticket.identity_hiding);
  const isDuplicate = Boolean(ticket.suggested_incident_id);
  const isInGroup = Boolean(ticket.incident_group_id);

  const origText = (ticket.original_text || ticket.original_complaint_text || '').trim();
  const engText = (ticket.complaint_text || '').trim();
  const rawLang = (ticket.language || ticket.detected_language || ticket.original_language || '').toLowerCase();
  const lang = ['mr', 'hi', 'en'].includes(rawLang) ? rawLang : detectLang(origText || engText);

  const LANG_FULL = { mr: 'Marathi', hi: 'Hindi', en: 'English' };
  const langLabel = LANG_FULL[lang] || 'English';

  const hasDevanagariOrig = /[\u0900-\u097F]/.test(origText);
  const hasDevanagariEng = /[\u0900-\u097F]/.test(engText);
  const isEnglishOriginal = lang === 'en' && !hasDevanagariOrig;

  const originalSubmission = origText || engText || 'Complaint text unavailable.';
  const hasValidTranslation = Boolean(engText && !hasDevanagariEng && engText !== origText);

  const deptName = departments.find((d) => d.department_id === ticket.department_id)?.department_name
    || ticket.department_id
    || 'Unassigned';

  const citizenDisplayName = isProtected
    ? '[ANONYMOUS_CITIZEN]'
    : (ticket.citizen_name || `Citizen (${ticket.grievance_id?.slice(-4) || 'DEMO'})`);

  const locationDisplay = isProtected
    ? [ticket.district, ticket.broad_location_taluka, '[REDACTED_LOCALITY]'].filter(Boolean).join(', ')
    : ([ticket.broad_location_locality, ticket.broad_location_taluka, ticket.district].filter(Boolean).join(', ') || 'District Area');

  const slaDeadlineText = ticket.sla_due_date || (ticket.sla_days ? `${ticket.sla_days} days from submission` : 'Standard SLA');
  const slaRiskText = ticket.is_overdue
    ? `Overdue${ticket.sla_risk_score !== null && ticket.sla_risk_score !== undefined ? ` · ${Math.round(ticket.sla_risk_score * 100)}%` : ''}`
    : ticket.sla_alert_tier
      ? `${ticket.sla_alert_tier}${ticket.sla_risk_score !== null && ticket.sla_risk_score !== undefined ? ` · ${Math.round(ticket.sla_risk_score * 100)}%` : ''}`
      : 'Normal';

  const slaRiskTone = (ticket.is_overdue || ticket.sla_alert_tier === 'RED')
    ? 'text-rose-800'
    : (ticket.sla_alert_tier === 'ORANGE' ? 'text-amber-900' : 'text-slate-900');

  const retrievedCases = useMemo(() => {
    if (!ticket.retrieved_case_ids) return [];
    if (Array.isArray(ticket.retrieved_case_ids)) return ticket.retrieved_case_ids;
    try {
      const parsed = JSON.parse(ticket.retrieved_case_ids);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }, [ticket.retrieved_case_ids]);

  const repeatStars = Math.max(1, Math.min(5, Number(ticket.stars) || 1));

  const metaParts = [
    !isProtected && ticket.citizen_contact ? ticket.citizen_contact : null,
    ticket.submission_date || null,
    locationDisplay || null,
    deptName || null,
  ].filter(Boolean);

  const handleCardClick = () => {
    if (typeof window !== 'undefined' && window.getSelection && window.getSelection().toString()) {
      return;
    }
    if (onSelectTicket) onSelectTicket(ticket);
  };

  return (
    <article
      onClick={handleCardClick}
      className={`bg-white border border-slate-200 border-l-[3px] ${getUrgencyBorderClass(ticket)} rounded-lg overflow-hidden transition-colors ${onSelectTicket ? 'cursor-pointer hover:border-slate-300' : ''}`}
    >
      {/* Citizen & Case Header */}
      <header className="px-5 pt-4 pb-3 flex flex-col sm:flex-row sm:items-start justify-between gap-2.5 border-b border-slate-100">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-slate-950 leading-tight">
              {citizenDisplayName}
            </h3>
            <span className="font-mono text-xs font-bold text-slate-900 bg-slate-100 border border-slate-300 px-2 py-0.5 rounded">
              {ticket.grievance_id}
            </span>
          </div>
          {metaParts.length > 0 && (
            <p className="mt-1 text-xs sm:text-sm text-slate-700 leading-snug officer-tabular">
              {metaParts.map((part, idx) => (
                <React.Fragment key={`${part}-${idx}`}>
                  {idx > 0 && <span className="text-slate-400 mx-1.5">·</span>}
                  <span>{part}</span>
                </React.Fragment>
              ))}
            </p>
          )}
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <StatusTag status={ticket.status} />
          <PriorityTag priority={ticket.priority} />
        </div>
      </header>

      {/* Verbatim Complaint + English Translation */}
      <div className="px-5 pt-3.5 space-y-2.5">
        <section className="bg-slate-50 border border-slate-200 border-l-[3px] border-l-blue-700 rounded-md px-4 py-3">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
            <span>ORIGINAL COMPLAINT</span>
            <span className="text-slate-400">|</span>
            <span className="text-blue-800">{langLabel.toUpperCase()}</span>
          </div>
          <p
            className="mt-1.5 text-base leading-[1.6] text-slate-950 font-medium whitespace-pre-wrap"
            style={{ fontFamily: "'Noto Sans Devanagari', 'Nirmala UI', 'Mangal', system-ui, sans-serif" }}
          >
            {originalSubmission}
          </p>
        </section>

        {isEnglishOriginal ? (
          <section className="px-1 py-0.5 text-xs text-slate-700 flex items-center gap-1.5">
            <span className="font-bold uppercase tracking-wider text-slate-700">ENGLISH TRANSLATION</span>
            <span className="text-slate-400">|</span>
            <span>Submitted directly in English</span>
          </section>
        ) : (
          <section className="bg-white border border-slate-200 rounded-md px-4 py-2.5">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              <span>ENGLISH TRANSLATION</span>
              {hasValidTranslation && (
                <>
                  <span className="text-slate-400">|</span>
                  <span className="text-slate-600">AI-GENERATED</span>
                </>
              )}
            </div>
            {hasValidTranslation ? (
              <p className="mt-1 text-sm leading-[1.55] text-slate-900 whitespace-pre-wrap">
                {engText}
              </p>
            ) : (
              <p className="mt-1 text-sm italic text-slate-600">
                English translation unavailable.
              </p>
            )}
          </section>
        )}
      </div>

      {/* Administrative Two-Column Grid */}
      <section className="px-5 pt-3.5 pb-3">
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-2.5 text-sm">
          <div>
            <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Complaint Category</dt>
            <dd className="mt-0.5 font-semibold text-slate-950">
              {ticket.category || 'General'}{ticket.subcategory ? ` (${ticket.subcategory})` : ''}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Responsible Department</dt>
            <dd className="mt-0.5 font-semibold text-slate-950">{deptName}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Incident Location</dt>
            <dd className="mt-0.5 font-semibold text-slate-950">{locationDisplay}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">SLA Deadline</dt>
            <dd className="mt-0.5 font-semibold text-slate-950 officer-tabular">{slaDeadlineText}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">SLA Risk</dt>
            <dd className={`mt-0.5 font-bold officer-tabular ${slaRiskTone}`}>{slaRiskText}</dd>
          </div>
        </dl>
      </section>

      {/* Collapsible Additional Information */}
      <section className="px-5 py-1.5 border-t border-slate-200" onClick={(e) => e.stopPropagation()}>
        <button
          type="button"
          onClick={() => setShowAdditional((prev) => !prev)}
          aria-expanded={showAdditional}
          className="w-full min-h-[44px] flex items-center justify-between py-1 text-left text-xs font-bold uppercase tracking-wider text-slate-800 hover:text-slate-950 transition-colors cursor-pointer"
        >
          <span>Additional Information (AI &amp; Cluster Metadata)</span>
          <ChevronDown size={15} className={`text-slate-700 transition-transform duration-150 ${showAdditional ? 'rotate-180' : ''}`} />
        </button>

        {showAdditional && (
          <div className="mt-2 pt-2.5 pb-2 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-2.5 text-xs">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">AI Classification</div>
              <div className="mt-0.5 text-slate-900">
                {ticket.category || 'Unclassified'}
                {ticket.subcategory ? ` / ${ticket.subcategory}` : ''}
                {ticket.policy_gate_status ? ` · ${ticket.policy_gate_status}` : ''}
                {isSensitive ? ' (Human Review Required)' : ''}
              </div>
            </div>
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">AI Confidence (Advisory)</div>
              <div className="mt-0.5 text-slate-900 officer-tabular">
                {ticket.ai_confidence !== null && ticket.ai_confidence !== undefined
                  ? `${Math.round(Number(ticket.ai_confidence) * 100)}%`
                  : 'Not recorded'}
                {` · Repeat Urgency ${repeatStars}/5`}
              </div>
            </div>
            <div className="sm:col-span-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Early Deadline Risk Advisory</div>
              <div className="mt-0.5 text-slate-800 leading-relaxed">
                {ticket.sla_premortem_explanation
                  || (ticket.sla_alert_tier
                    ? `[ESTIMATE] Risk level ${ticket.sla_alert_tier}. Review with ${deptName}.`
                    : 'No elevated deadline risk advisory.')}
              </div>
            </div>
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Incident Group ID</div>
              <div className="mt-0.5 font-mono text-slate-900">
                {ticket.incident_group_id || 'Not assigned'}
              </div>
            </div>
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Similar Complaint Link</div>
              <div className="mt-0.5 text-slate-800">
                {isDuplicate && !isInGroup ? (
                  <span className="inline-flex flex-wrap items-center gap-2">
                    <span>Suggested: <span className="font-mono font-semibold">{ticket.suggested_incident_id}</span></span>
                    {onConfirmGroup && (
                      <button type="button" onClick={() => onConfirmGroup(ticket)} className="text-blue-700 hover:underline font-bold cursor-pointer">
                        Confirm
                      </button>
                    )}
                  </span>
                ) : isInGroup ? (
                  <span>Cluster <span className="font-mono font-semibold">{ticket.incident_group_id}</span></span>
                ) : retrievedCases.length > 0 ? (
                  <span className="font-mono">{retrievedCases.join(', ')}</span>
                ) : (
                  <span className="text-slate-600">No similar complaint link</span>
                )}
              </div>
            </div>
            {!isProtected && (ticket.photo_url || (ticket.gps_latitude && ticket.gps_longitude)) && (
              <div className="sm:col-span-2 flex flex-wrap items-center gap-4 pt-1">
                {ticket.photo_url && onViewPhoto && (
                  <button type="button" onClick={() => onViewPhoto(ticket.photo_url)} className="text-blue-800 hover:underline font-semibold cursor-pointer">
                    Inspect Evidence Photo
                  </button>
                )}
                {ticket.gps_latitude && ticket.gps_longitude && onViewLocation && (
                  <button type="button" onClick={() => onViewLocation(ticket)} className="text-blue-800 hover:underline font-semibold cursor-pointer">
                    Map Coordinates ({Number(ticket.gps_latitude).toFixed(4)}, {Number(ticket.gps_longitude).toFixed(4)})
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Actions Footer */}
      <footer
        className="px-5 py-2.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center gap-2"
        onClick={(e) => e.stopPropagation()}
      >
        <SlaTag ticket={ticket} />
        <div className="flex flex-wrap items-center gap-2 ml-auto">
          {onSelectTicket && (
            <button
              type="button"
              onClick={() => onSelectTicket(ticket)}
              className="min-h-[44px] px-3.5 py-2 text-xs font-semibold bg-blue-700 hover:bg-blue-800 text-white rounded-md transition-colors cursor-pointer"
            >
              View Details
            </button>
          )}
          {onResolve && !isTicketResolved(ticket) && (
            <button
              type="button"
              onClick={() => onResolve(ticket)}
              className="min-h-[44px] px-3.5 py-2 text-xs font-semibold bg-white hover:bg-slate-100 text-slate-900 border border-slate-300 rounded-md transition-colors cursor-pointer"
            >
              Resolve
            </button>
          )}
          {onReassign && (
            <button
              type="button"
              onClick={() => onReassign(ticket)}
              className="min-h-[44px] px-3.5 py-2 text-xs font-semibold bg-white hover:bg-slate-100 text-slate-900 border border-slate-300 rounded-md transition-colors cursor-pointer"
            >
              Reassign
            </button>
          )}
          {onAudit && (
            <button
              type="button"
              onClick={() => onAudit(ticket.grievance_id)}
              className="min-h-[44px] px-3.5 py-2 text-xs font-semibold bg-white hover:bg-slate-100 text-slate-800 border border-slate-300 rounded-md transition-colors cursor-pointer"
            >
              Audit Trail
            </button>
          )}
        </div>
      </footer>
    </article>
  );
}

// ── Cluster Members Panel ────────────────────────────────────────────────────
function ClusterMembersPanel({
  cluster,
  departments = [],
  onBack,
  onConfirmGroup,
  onAudit,
  onReassign,
  onResolve,
  onViewPhoto,
  onViewLocation,
  onSelectTicket,
}) {
  const [members, setMembers] = useState([]);
  const [clusterInfo, setClusterInfo] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchClusterMembers(cluster.incident_group_id)
      .then((data) => {
        setMembers(data.members || []);
        setClusterInfo(data);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [cluster.incident_group_id]);

  const memberCount = members.length || cluster.complaint_count || cluster.count || cluster.member_count || 0;
  const sharedCategory = clusterInfo?.category || cluster.category;
  const sharedTaluka = clusterInfo?.taluka || cluster.taluka;
  const sharedLocality = cluster.locality || 'District Area';
  const sharedSummary = clusterInfo?.summary || cluster.issue_summary || cluster.summary || 'Multiple citizens reported this shared civic incident.';

  return (
    <SectionPanel
      title={cluster.incident_group_id}
      subtitle={`${sharedCategory} · ${sharedLocality}, ${sharedTaluka}${cluster.latest_submission_date ? ` · Latest: ${cluster.latest_submission_date}` : ''}`}
      icon={Layers}
      headerRight={
        <div className="flex items-center gap-2">
          <span className="text-xs bg-blue-50 text-blue-900 border border-blue-200 px-2.5 py-1 rounded font-bold officer-tabular">
            {memberCount} Citizen Reports
          </span>
          <button
            type="button"
            onClick={onBack}
            className="min-h-[44px] px-3.5 py-2 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-slate-900 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <ArrowLeft size={14} /> All Incident Groups
          </button>
        </div>
      }
      bodyClassName="p-0"
    >
      <div className="px-5 py-4 bg-slate-50 border-b border-slate-200">
        <div className="text-[11px] font-bold text-slate-600 uppercase tracking-wider">Consolidated Incident Summary</div>
        <p className="text-sm text-slate-900 font-medium mt-1.5 bg-white p-3.5 rounded-md border border-slate-200">
          "{sharedSummary}"
        </p>
      </div>

      <div className="p-5">
        <div className="flex items-center justify-between mb-4">
          <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-2">
            <Users size={15} className="text-blue-700" />
            <span>Individual Citizen Submissions ({memberCount})</span>
          </h4>
          <span className="text-xs text-slate-600">Select View Details on any submission to open its case dossier</span>
        </div>

        {loading ? (
          <LoadingState message="Loading grouped citizen submissions..." />
        ) : members.length === 0 ? (
          <EmptyState title="No submissions found in this incident group" />
        ) : (
          <div className="space-y-4">
            {members.map((m) => (
              <TicketCard
                key={m.grievance_id}
                ticket={m}
                departments={departments}
                onConfirmGroup={onConfirmGroup}
                onAudit={onAudit}
                onReassign={onReassign}
                onResolve={onResolve}
                onViewPhoto={onViewPhoto}
                onSelectTicket={onSelectTicket}
                onViewLocation={onViewLocation}
              />
            ))}
          </div>
        )}
      </div>
    </SectionPanel>
  );
}

// ── Cluster Panel ────────────────────────────────────────────────────────────
function ClusterPanel({
  departments = [],
  onConfirmGroup,
  onAudit,
  onReassign,
  onResolve,
  onViewPhoto,
  onViewLocation,
  onSelectTicket,
  initialCluster = null,
}) {
  const [clusters, setClusters] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [selectedCluster, setSelectedCluster] = useState(initialCluster);
  const [areaFilter, setAreaFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');

  const load = () => {
    setLoading(true);
    setLoadError('');
    fetchClusterReport(2)
      .then((data) => {
        const list = Array.isArray(data?.clusters) ? data.clusters : (Array.isArray(data) ? data : []);
        setClusters(list);
      })
      .catch((err) => {
        console.warn('Cluster fetch error:', err);
        setLoadError(err?.message || 'Unable to load incident clusters.');
        setClusters([]);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (initialCluster) setSelectedCluster(initialCluster);
  }, [initialCluster]);

  const safeClusters = Array.isArray(clusters) ? clusters : [];

  const uniqueAreas = useMemo(() => {
    const list = Array.from(new Set(safeClusters.map((c) => c.locality || c.taluka).filter(Boolean)));
    return ['ALL', ...list];
  }, [safeClusters]);

  const uniqueCategories = useMemo(() => {
    const list = Array.from(new Set(safeClusters.map((c) => c.category).filter(Boolean)));
    return ['ALL', ...list];
  }, [safeClusters]);

  const filteredClusters = useMemo(() => {
    return safeClusters.filter((c) => {
      const area = (c.locality || c.taluka || '').toLowerCase();
      const matchArea = areaFilter === 'ALL' || area.includes(areaFilter.toLowerCase());
      const matchCat = categoryFilter === 'ALL' || c.category === categoryFilter;
      return matchArea && matchCat;
    });
  }, [safeClusters, areaFilter, categoryFilter]);

  if (selectedCluster) {
    return (
      <div id="duplicate-clusters-section">
        <ClusterMembersPanel
          cluster={selectedCluster}
          departments={departments}
          onBack={() => { setSelectedCluster(null); load(); }}
          onConfirmGroup={onConfirmGroup}
          onAudit={onAudit}
          onReassign={onReassign}
          onResolve={onResolve}
          onViewPhoto={onViewPhoto}
          onViewLocation={onViewLocation}
          onSelectTicket={onSelectTicket}
        />
      </div>
    );
  }

  return (
    <div id="duplicate-clusters-section">
      <SectionPanel
        title="Consolidated Incident Groups"
        subtitle="Related complaints across Marathi, Hindi, and English grouped without erasing individual citizen records"
        icon={Layers}
        headerRight={
          <div className="flex items-center gap-2">
            {clusters.length > 0 && (
              <span className="bg-blue-50 text-blue-900 border border-blue-200 text-xs px-2.5 py-1 rounded font-bold officer-tabular">
                {clusters.length} {clusters.length === 1 ? 'Group' : 'Groups'}
              </span>
            )}
            <button
              type="button"
              onClick={load}
              className="min-h-[44px] px-3.5 py-2 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-slate-900 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
            </button>
          </div>
        }
      >
        <div className="space-y-4">
          {/* Filters */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 bg-slate-50 p-3.5 rounded-md border border-slate-200">
            <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5 flex-shrink-0">
              <Filter size={13} className="text-blue-700" /> Filter:
            </span>

            <div className="flex-1 min-w-[190px] relative flex items-center">
              <MapPin size={14} className="absolute left-3 text-rose-600 pointer-events-none" />
              <select
                aria-label="Filter clusters by area"
                value={areaFilter}
                onChange={(e) => setAreaFilter(e.target.value)}
                className="w-full min-h-[44px] pl-8 pr-3 py-2 bg-white border border-slate-300 rounded-md text-xs font-semibold text-slate-900 outline-none focus:ring-2 focus:ring-blue-700 cursor-pointer"
              >
                <option value="ALL">All Locations ({clusters.length} Groups)</option>
                {uniqueAreas.filter((a) => a !== 'ALL').map((area) => {
                  const count = clusters.filter((c) => (c.locality || c.taluka || '').toLowerCase().includes(area.toLowerCase())).length;
                  return <option key={area} value={area}>{area} ({count})</option>;
                })}
              </select>
            </div>

            <div className="flex-1 min-w-[190px] relative flex items-center">
              <Building2 size={14} className="absolute left-3 text-blue-700 pointer-events-none" />
              <select
                aria-label="Filter clusters by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="w-full min-h-[44px] pl-8 pr-3 py-2 bg-white border border-slate-300 rounded-md text-xs font-semibold text-slate-900 outline-none focus:ring-2 focus:ring-blue-700 cursor-pointer"
              >
                <option value="ALL">All Categories ({clusters.length} Groups)</option>
                {uniqueCategories.filter((c) => c !== 'ALL').map((cat) => {
                  const count = clusters.filter((c) => c.category === cat).length;
                  return <option key={cat} value={cat}>{cat} ({count})</option>;
                })}
              </select>
            </div>

            {(areaFilter !== 'ALL' || categoryFilter !== 'ALL') && (
              <button
                type="button"
                onClick={() => { setAreaFilter('ALL'); setCategoryFilter('ALL'); }}
                className="min-h-[44px] px-3.5 py-2 bg-white border border-slate-300 hover:bg-slate-100 text-slate-900 rounded-md text-xs font-semibold cursor-pointer flex-shrink-0"
              >
                Reset
              </button>
            )}
          </div>

          {loadError ? (
            <ErrorState title="Unable to Load Incident Groups" message={loadError} onRetry={load} />
          ) : loading ? (
            <LoadingState message="Loading consolidated incident groups..." />
          ) : filteredClusters.length === 0 ? (
            <EmptyState
              title="No incident groups match the selected criteria"
              description={clusters.length === 0
                ? 'Incident groups form automatically when multiple citizens report the same civic issue at the same locality within 72 hours.'
                : 'Try clearing the location or category filters above.'}
              actionLabel={clusters.length > 0 ? `Show all ${clusters.length} groups` : undefined}
              onAction={clusters.length > 0 ? () => { setAreaFilter('ALL'); setCategoryFilter('ALL'); } : undefined}
            />
          ) : (
            <div className="space-y-3">
              {filteredClusters.map((cluster) => {
                const count = cluster.complaint_count || cluster.count || cluster.member_count || 0;
                const langs = cluster.languages_detected || cluster.languages || [];
                const hasBreach = cluster.has_breach_risk || cluster.any_breach_risk;

                return (
                  <button
                    key={cluster.incident_group_id}
                    type="button"
                    onClick={() => setSelectedCluster(cluster)}
                    className="w-full text-left p-4 bg-white hover:bg-slate-50 border border-slate-200 hover:border-blue-400 rounded-lg transition-colors group cursor-pointer block"
                  >
                    <div className="flex items-start sm:items-center gap-4">
                      <div className="w-14 h-14 rounded-md bg-slate-900 text-white flex flex-col items-center justify-center flex-shrink-0 officer-tabular">
                        <span className="text-lg font-extrabold leading-none">{count}</span>
                        <span className="text-[10px] uppercase font-bold text-slate-300 tracking-wider mt-1">Reports</span>
                      </div>

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-slate-950 text-sm">{cluster.category}</span>
                          <span className="text-slate-300">·</span>
                          <span className="text-xs font-semibold text-slate-800 inline-flex items-center gap-1">
                            <MapPin size={12} className="text-rose-600" />
                            {cluster.locality || cluster.taluka}
                          </span>
                          {hasBreach && <StatusBadge variant="sla_breach_risk" />}
                        </div>

                        <div className="flex items-center gap-2.5 text-xs text-slate-700 mt-1 flex-wrap officer-tabular">
                          <span className="font-mono font-bold text-blue-900 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                            {cluster.incident_group_id}
                          </span>
                          {cluster.latest_submission_date && (
                            <span className="flex items-center gap-1">
                              <Calendar size={12} /> Latest: {cluster.latest_submission_date}
                            </span>
                          )}
                          <span>· {count} citizen{count === 1 ? '' : 's'}</span>
                        </div>

                        {cluster.issue_summary && (
                          <p className="text-xs text-slate-800 mt-2 bg-slate-50 px-3 py-2 rounded border border-slate-200 line-clamp-2">
                            "{cluster.issue_summary}"
                          </p>
                        )}

                        <div className="flex gap-1.5 mt-2 flex-wrap items-center">
                          <span className="text-xs text-slate-600 font-semibold mr-1">Languages:</span>
                          {langs.map((l) => <LangTag key={l} lang={l} />)}
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 flex-shrink-0 self-center">
                        <span className="text-xs text-blue-900 font-bold bg-blue-50 group-hover:bg-blue-100 px-3 py-2 rounded-md border border-blue-200 transition-colors hidden sm:inline-flex items-center gap-1">
                          Inspect {count} Reports <ChevronRight size={14} />
                        </span>
                        <ChevronRight size={18} className="text-slate-600 group-hover:text-blue-800 sm:hidden" />
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </SectionPanel>
    </div>
  );
}

// ── Main Officer Portal Workbench ────────────────────────────────────────────
export default function OfficerDashboard({ departments = [], currentUser, liveCount = 0, onLogout }) {
  const { lang, setLang, theme, toggleTheme, t, notify, confirmAction } = useUi();
  const [tickets, setTickets] = useState([]);
  const [clustersPreview, setClustersPreview] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [queueTab, setQueueTab] = useState('all'); // all | needs_action | due_soon | in_progress | resolved
  const [statusFilter, setStatusFilter] = useState('');
  const [policyFilter, setPolicyFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [timeFilter, setTimeFilter] = useState('ALL');
  const [atRiskOnly, setAtRiskOnly] = useState(false);
  const [sortBy, setSortBy] = useState('sla_first');
  const [desktopViewMode, setDesktopViewMode] = useState('table'); // table | cards
  const [viewTab, setViewTab] = useState('overview'); // overview | all | similar | map | actions | performance | backtest | reports
  const [selectedClusterInit, setSelectedClusterInit] = useState(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [photoModalUrl, setPhotoModalUrl] = useState(null);
  const [selectedTicketDetail, setSelectedTicketDetail] = useState(null);
  const [detailTargetId, setDetailTargetId] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState(null);
  const activeDetailIdRef = useRef(null);

  // Audit Drawer & Reports filter
  const [showAuditDrawer, setShowAuditDrawer] = useState(false);
  const [auditLogs, setAuditLogs] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditGrievanceId, setAuditGrievanceId] = useState('');
  const [auditActorFilter, setAuditActorFilter] = useState('ALL');
  const [auditSearchFilter, setAuditSearchFilter] = useState('');

  // Modals
  const [reassignModal, setReassignModal] = useState(null);
  const [targetDept, setTargetDept] = useState('');
  const [officerNotes, setOfficerNotes] = useState('');
  const [reassignSubmitting, setReassignSubmitting] = useState(false);
  const [resolveModal, setResolveModal] = useState(null);
  const [resolutionText, setResolutionText] = useState('');
  const [resolveSaving, setResolveSaving] = useState(false);
  const [resolveError, setResolveError] = useState('');
  const [resolveFeedback, setResolveFeedback] = useState('');
  const [afterFixPhoto, setAfterFixPhoto] = useState('');
  const [afterFixPhotoName, setAfterFixPhotoName] = useState('');
  const [afterFixPhotoError, setAfterFixPhotoError] = useState('');
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [selectedLocationTicket, setSelectedLocationTicket] = useState(null);
  const [showOfficerDossier, setShowOfficerDossier] = useState(false);
  const [officerNotifs, setOfficerNotifs] = useState([]);
  const [showNotifPopover, setShowNotifPopover] = useState(false);
  const [showSummaryStats, setShowSummaryStats] = useState(false);
  const isSupervisor = currentUser?.role === 'supervisor';

  const loadOfficerNotifications = async () => {
    try {
      const res = await fetchNotifications();
      setOfficerNotifs(Array.isArray(res?.notifications) ? res.notifications : []);
    } catch {
      // Non-fatal notification poll failure
    }
  };

  useEffect(() => {
    loadOfficerNotifications();
    const timer = setInterval(loadOfficerNotifications, 15000);
    return () => clearInterval(timer);
  }, [currentUser?.user_id, currentUser?.department_id]);

  const openTicketDetail = async (ticketOrId) => {
    const gid = typeof ticketOrId === 'string' ? ticketOrId : ticketOrId?.grievance_id;
    if (!gid) {
      activeDetailIdRef.current = null;
      setDetailError('Missing grievance ID for detail view.');
      setSelectedTicketDetail(null);
      setDetailTargetId('__error__');
      return;
    }
    activeDetailIdRef.current = gid;
    setDetailTargetId(gid);
    setDetailError(null);
    const localTicket = (typeof ticketOrId === 'object' && ticketOrId !== null)
      ? ticketOrId
      : (Array.isArray(tickets) ? tickets.find(t => t?.grievance_id === gid) || null : null);
    setSelectedTicketDetail(localTicket);

    // Backend GET /api/grievances/{id} excludes role 'supervisor' (returns 403);
    // use the ticket loaded from GET /api/grievances instead.
    if (isSupervisor) {
      setDetailLoading(false);
      if (!localTicket) {
        setDetailError(`Ticket ${gid} is not loaded in the current queue.`);
      }
      return;
    }

    setDetailLoading(true);
    try {
      const fresh = await fetchGrievanceById(gid);
      if (activeDetailIdRef.current === gid) {
        setSelectedTicketDetail(fresh);
      }
    } catch (err) {
      if (activeDetailIdRef.current === gid) {
        setDetailError(err?.message || `Failed to load details for ${gid}.`);
      }
    } finally {
      if (activeDetailIdRef.current === gid) {
        setDetailLoading(false);
      }
    }
  };

  const closeTicketDetail = () => {
    activeDetailIdRef.current = null;
    setSelectedTicketDetail(null);
    setDetailTargetId(null);
    setDetailError(null);
    setDetailLoading(false);
  };

  const handleDownloadReport = async () => {
    setDownloadingReport(true);
    try {
      if (isSupervisor) {
        await downloadAllDepartmentsWeeklyReport('Nanded District');
      } else {
        await downloadWeeklyReport('Nanded District');
      }
      notify({ type: 'success', message: 'Weekly PDF report generated and downloaded.' });
    } catch (err) {
      notify({ type: 'error', message: 'Failed to generate PDF report: ' + (err.message || 'Please check backend is running.') });
    } finally {
      setDownloadingReport(false);
    }
  };

  const loadTickets = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      if (policyFilter) params.policy_status = policyFilter;
      if (locationFilter) params.location = locationFilter;
      const [data, clusterRes] = await Promise.all([
        fetchLiveGrievances(params),
        isSupervisor
          ? Promise.resolve({ clusters: [] })
          : fetchClusterReport(2).catch(() => ({ clusters: [] })),
      ]);
      loadOfficerNotifications();
      const list = Array.isArray(data) ? data : [];
      setTickets(list);
      setClustersPreview(Array.isArray(clusterRes?.clusters) ? clusterRes.clusters : []);
      const activeGid = activeDetailIdRef.current;
      if (activeGid) {
        const refreshed = list.find((item) => item.grievance_id === activeGid);
        if (refreshed) setSelectedTicketDetail(refreshed);
      }
    } catch (err) {
      console.warn('loadTickets error:', err);
      setLoadError(err?.message || 'Unable to load complaints queue.');
      setTickets([]);
    } finally {
      setLoading(false);
    }
  };

  const loadAuditLogs = async (gid = '') => {
    setAuditLoading(true);
    try {
      const logs = await fetchAuditLogs(gid ? { grievance_id: gid } : {});
      setAuditLogs(Array.isArray(logs) ? logs : []);
    } catch (err) {
      console.warn('loadAuditLogs error:', err);
      setAuditLogs([]);
    } finally {
      setAuditLoading(false);
    }
  };

  useEffect(() => {
    loadTickets();
  }, [statusFilter, policyFilter, locationFilter]);

  useEffect(() => {
    if (viewTab === 'reports' && auditLogs.length === 0) {
      loadAuditLogs('');
    }
  }, [viewTab]);

  const handleConfirmGroup = async (ticket) => {
    const target = ticket.suggested_incident_id || `INC-${ticket.grievance_id}`;
    const res = await confirmAction({
      title: `Confirm Duplicate Group · ${target}`,
      message: `Link complaint ${ticket.grievance_id} into incident cluster ${target} without merging citizen ownership?`,
      confirmLabel: 'Confirm Group',
      tone: 'primary',
    });
    if (!res?.confirmed) return;
    try {
      await confirmIncidentGroup(ticket.grievance_id, { incident_group_id: target });
      notify({ type: 'success', message: `Incident group ${target} confirmed.` });
      if (selectedTicketDetail?.grievance_id === ticket.grievance_id) {
        openTicketDetail(ticket.grievance_id);
      }
      loadTickets();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to confirm group.' });
    }
  };

  const handleAssignSubmit = async () => {
    if (!reassignModal || !targetDept || reassignSubmitting) return;
    if (!officerNotes.trim()) {
      notify({ type: 'warning', message: 'Please enter a reassignment reason / transfer note.' });
      return;
    }
    setReassignSubmitting(true);
    try {
      await assignGrievance(reassignModal.grievance_id, { department_id: targetDept, officer_notes: officerNotes.trim() });
      const gid = reassignModal.grievance_id;
      if (selectedTicketDetail && selectedTicketDetail.grievance_id === gid) {
        if (currentUser?.role === 'officer' && currentUser?.department_id && targetDept !== currentUser.department_id) {
          closeTicketDetail();
        } else {
          openTicketDetail(gid);
        }
      }
      notify({ type: 'success', message: `Ticket ${gid} reassigned successfully.` });
      setReassignModal(null);
      setTargetDept('');
      setOfficerNotes('');
      loadTickets();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to reassign.' });
    } finally {
      setReassignSubmitting(false);
    }
  };

  const clearAfterFixPhoto = () => {
    setAfterFixPhoto('');
    setAfterFixPhotoName('');
    setAfterFixPhotoError('');
  };

  const handleAfterFixPhotoChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setAfterFixPhotoError('');
    try {
      const dataUrl = await readAfterFixPhoto(file);
      setAfterFixPhoto(dataUrl);
      setAfterFixPhotoName(file.name);
    } catch (err) {
      setAfterFixPhoto('');
      setAfterFixPhotoName('');
      setAfterFixPhotoError(err?.message || 'Invalid image file.');
    }
  };

  const handleResolveSubmit = async () => {
    if (!resolveModal || resolveSaving) return;
    if (!resolutionText.trim()) {
      setResolveError('Please enter a resolution note before confirming.');
      return;
    }
    setResolveSaving(true);
    setResolveError('');
    setResolveFeedback('');
    try {
      const noteText = resolutionText.trim();
      const targetId = resolveModal.grievance_id;
      const finalResolutionText = afterFixPhotoName
        ? `${noteText} [Verification photo attached: ${afterFixPhotoName}]`
        : noteText;
      const updated = await updateGrievanceStatus(targetId, {
        status: 'Resolved',
        actor: 'HUMAN_OFFICER',
        resolution_text: finalResolutionText,
      });
      let photoLogged = false;
      let photoErrMsg = '';
      if (afterFixPhoto) {
        try {
          await addTimelineMilestone(targetId, {
            new_status: 'Proposed Resolved',
            stage_name: 'After-Fix Photo (Proposed Resolved)',
            description: noteText || 'After-fix photo attached for proposed resolution.',
            supporting_photo_url: afterFixPhoto,
            updated_by: currentUser?.name || 'Duty Officer',
            updated_by_role: (currentUser?.role || 'officer').toUpperCase(),
            is_public: true,
          });
          photoLogged = true;
        } catch (photoErr) {
          photoErrMsg = photoErr?.message || 'Unknown error';
        }
      }
      if (selectedTicketDetail && selectedTicketDetail.grievance_id === targetId) {
        setSelectedTicketDetail(updated);
      }
      setResolveModal(null);
      setResolutionText('');
      clearAfterFixPhoto();
      if (photoErrMsg) {
        setResolveFeedback(`Status updated for ${targetId} (${updated.status}), but after-fix photo failed: ${photoErrMsg}`);
        notify({ type: 'warning', message: `Status updated for ${targetId}, but after-fix photo upload failed.` });
      } else {
        setResolveFeedback(
          photoLogged
            ? `Status updated for ${targetId} (${updated.status}) and after-fix photo saved.`
            : `Resolution proposed for ${targetId} (${updated.status}). Citizen notified to confirm.`
        );
        notify({
          type: 'success',
          message: photoLogged
            ? `Resolution proposed for ${targetId} with after-fix photo.`
            : `Resolution proposed for ${targetId}. Citizen notified to confirm.`,
        });
      }
      loadTickets();
    } catch (err) {
      const msg = err?.message || 'Failed to update status.';
      setResolveError(msg);
      notify({ type: 'error', message: msg });
    } finally {
      setResolveSaving(false);
    }
  };

  const handleQuickStatusChange = async (ticket, newStatus) => {
    const res = await confirmAction({
      title: `Update Status · ${ticket.grievance_id}`,
      message: `Change ticket status to "${newStatus}" and notify the citizen?`,
      confirmLabel: `Mark ${newStatus}`,
      tone: 'primary',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await updateGrievanceStatus(ticket.grievance_id, {
        status: newStatus,
        actor: 'HUMAN_OFFICER',
      });
      if (selectedTicketDetail && selectedTicketDetail.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `${ticket.grievance_id} marked ${newStatus}.` });
      loadTickets();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to update status.' });
    }
  };

  const handleReleaseSpam = async (ticket) => {
    const res = await confirmAction({
      title: `Release Spam Flag · ${ticket.grievance_id}`,
      message: 'Approve this ticket as a valid civic grievance and move it into the active department queue?',
      confirmLabel: 'Release Spam Flag',
      tone: 'success',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await releaseFlaggedGrievance(ticket.grievance_id);
      if (selectedTicketDetail && selectedTicketDetail.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `${ticket.grievance_id} released from spam hold.` });
      loadTickets();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to release ticket from spam review.' });
    }
  };

  const handleRejectSpam = async (ticket) => {
    const res = await confirmAction({
      title: `Reject as Spam · ${ticket.grievance_id}`,
      message: 'Confirm human review rejection for this flagged submission. The rejection reason will be recorded in the audit log.',
      confirmLabel: 'Reject Spam',
      tone: 'danger',
      requireReason: true,
      reasonLabel: 'Reason for spam rejection',
      reasonPlaceholder: 'e.g., Repeated gibberish/test entry with no civic issue...',
    });
    if (!res?.confirmed) return;
    try {
      const updated = await updateGrievanceStatus(ticket.grievance_id, {
        status: 'Rejected - Spam',
        actor: 'HUMAN_OFFICER',
        resolution_text: res.reason,
      });
      if (selectedTicketDetail && selectedTicketDetail.grievance_id === ticket.grievance_id) {
        setSelectedTicketDetail(updated);
      }
      notify({ type: 'success', message: `${ticket.grievance_id} rejected after human spam review.` });
      loadTickets();
    } catch (err) {
      notify({ type: 'error', message: err.message || 'Failed to reject spam ticket.' });
    }
  };

  const rawTickets = Array.isArray(tickets) ? tickets : [];
  const safeTickets = useMemo(() => {
    if (currentUser?.role === 'officer' && currentUser?.department_id) {
      return rawTickets.filter((item) => item?.department_id === currentUser.department_id);
    }
    return rawTickets;
  }, [rawTickets, currentUser]);

  const queueCounts = useMemo(() => {
    let needs_action = 0;
    let due_soon = 0;
    let in_progress = 0;
    let resolved = 0;
    for (const item of safeTickets) {
      if (!item) continue;
      if (isTicketResolved(item)) {
        resolved += 1;
        continue;
      }
      if (
        item.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' ||
        item.status === 'Flagged - Spam Review' ||
        item.spam_flagged ||
        item.status === 'Reopened - Dispute Under Review' ||
        (item.dispute_count || 0) > 0 ||
        item.sensitive ||
        item.identity_hiding
      ) {
        needs_action += 1;
      }
      const sla = getSlaDaysLeftInfo(item);
      if (item.is_overdue || item.sla_alert_tier === 'RED' || item.sla_alert_tier === 'ORANGE' || item.sla_breach_risk || sla.daysLeft <= 3) {
        due_soon += 1;
      }
      if (item.status !== 'Flagged - Spam Review') {
        in_progress += 1;
      }
    }
    return {
      all: safeTickets.length,
      needs_action,
      due_soon,
      in_progress,
      resolved,
    };
  }, [safeTickets]);

  const filteredTickets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const now = new Date().getTime();
    const PRIORITY_RANK = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

    const matches = safeTickets.filter((item) => {
      if (!item) return false;
      if (atRiskOnly && !isAtRiskTicket(item)) return false;
      if (priorityFilter && (item.priority || '').toUpperCase() !== priorityFilter) return false;
      if (categoryFilter && item.category !== categoryFilter) return false;

      if (queueTab === 'needs_action') {
        const isActionNeeded = !isTicketResolved(item) && (
          item.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' ||
          item.status === 'Flagged - Spam Review' ||
          item.spam_flagged ||
          item.status === 'Reopened - Dispute Under Review' ||
          (item.dispute_count || 0) > 0 ||
          item.sensitive ||
          item.identity_hiding
        );
        if (!isActionNeeded) return false;
      } else if (queueTab === 'due_soon') {
        const sla = getSlaDaysLeftInfo(item);
        const isDueSoon = !isTicketResolved(item) && (
          item.is_overdue || item.sla_alert_tier === 'RED' || item.sla_alert_tier === 'ORANGE' || item.sla_breach_risk || sla.daysLeft <= 3
        );
        if (!isDueSoon) return false;
      } else if (queueTab === 'in_progress') {
        if (isTicketResolved(item) || item.status === 'Flagged - Spam Review') return false;
      } else if (queueTab === 'resolved') {
        if (!isTicketResolved(item)) return false;
      }

      if (timeFilter !== 'ALL' && item.submission_date) {
        const parsed = new Date(String(item.submission_date).replace(' ', 'T')).getTime();
        if (!isNaN(parsed)) {
          const diffHours = (now - parsed) / (1000 * 60 * 60);
          if (timeFilter === 'TODAY' && diffHours > 24) return false;
          if (timeFilter === 'WEEK' && diffHours > 24 * 7) return false;
          if (timeFilter === 'MONTH' && diffHours > 24 * 30) return false;
        }
      }

      if (q) {
        const hay = [
          item.grievance_id,
          item.citizen_name,
          item.complaint_text,
          item.original_text,
          item.category,
          item.broad_location_taluka,
          item.broad_location_locality,
          item.incident_group_id,
        ].filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }

      return true;
    });

    return [...matches].sort((a, b) => {
      if (sortBy === 'priority_desc') {
        const pa = PRIORITY_RANK[(a.priority || 'MEDIUM').toUpperCase()] ?? 2;
        const pb = PRIORITY_RANK[(b.priority || 'MEDIUM').toUpperCase()] ?? 2;
        if (pa !== pb) return pa - pb;
      } else if (sortBy === 'newest') {
        return String(b.submission_date || '').localeCompare(String(a.submission_date || ''));
      } else if (sortBy === 'oldest') {
        return String(a.submission_date || '').localeCompare(String(b.submission_date || ''));
      }
      const sa = getSlaDaysLeftInfo(a);
      const sb = getSlaDaysLeftInfo(b);
      if (sa.severityRank !== sb.severityRank) return sa.severityRank - sb.severityRank;
      if (sa.daysLeft !== sb.daysLeft) return sa.daysLeft - sb.daysLeft;
      const pa = PRIORITY_RANK[(a.priority || 'MEDIUM').toUpperCase()] ?? 2;
      const pb = PRIORITY_RANK[(b.priority || 'MEDIUM').toUpperCase()] ?? 2;
      if (pa !== pb) return pa - pb;
      return String(b.submission_date || '').localeCompare(String(a.submission_date || ''));
    });
  }, [safeTickets, searchQuery, priorityFilter, categoryFilter, queueTab, timeFilter, sortBy, atRiskOnly]);

  const availableLocations = useMemo(() => {
    const fromTickets = safeTickets.flatMap((item) => [item?.district, item?.broad_location_taluka]).filter(Boolean);
    const defaults = ['Nanded', 'Mukhed', 'Degloor', 'Kandhar', 'Biloli', 'Bhokar', 'Loha', 'Kinwat', 'Mudkhed', 'Hadgaon', 'Ardhapur'];
    return Array.from(new Set([...defaults, ...fromTickets]));
  }, [safeTickets]);

  const availableCategories = useMemo(() => {
    return Array.from(new Set(safeTickets.map((item) => item?.category).filter(Boolean))).sort();
  }, [safeTickets]);

  const slaAlertNotifs = useMemo(() => {
    return safeTickets
      .filter((item) => item && !isTicketResolved(item) && (item.is_overdue || item.sla_alert_tier === 'RED' || item.sla_alert_tier === 'ORANGE'))
      .slice(0, 8)
      .map((item) => {
        const sla = getSlaDaysLeftInfo(item);
        return {
          id: `sla-${item.grievance_id}`,
          grievance_id: item.grievance_id,
          title: `SLA Warning (${sla.label}) · ${item.category || 'Grievance'}`,
          message: item.ai_summary || item.complaint_text || 'Approaching deadline — immediate officer attention needed.',
          timestamp: item.sla_due_date || item.submission_date,
          kind: 'sla',
        };
      });
  }, [safeTickets]);

  const combinedAlerts = useMemo(() => {
    return [
      ...officerNotifs.map((n) => ({ ...n, kind: 'update' })),
      ...slaAlertNotifs,
    ];
  }, [officerNotifs, slaAlertNotifs]);

  const filteredAuditLogs = useMemo(() => {
    const q = auditSearchFilter.trim().toLowerCase();
    return auditLogs.filter((log) => {
      if (auditActorFilter !== 'ALL') {
        const actor = String(log.actor || '').toUpperCase();
        if (auditActorFilter === 'SYSTEM' && actor !== 'AI_SYSTEM' && actor !== 'SYSTEM') return false;
        if (auditActorFilter === 'OFFICER' && actor !== 'HUMAN_OFFICER' && actor !== 'OFFICER' && actor !== 'ADMIN') return false;
        if (auditActorFilter === 'CITIZEN' && actor !== 'CITIZEN') return false;
      }
      if (q) {
        const hay = [log.grievance_id, log.tool_action, log.reasoning, log.actor].filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [auditLogs, auditActorFilter, auditSearchFilter]);

  const total = safeTickets.length;
  const humanReview = safeTickets.filter((item) => item?.policy_gate_status === 'HUMAN_REVIEW_REQUIRED').length;
  const breachRisk = safeTickets.filter(isAtRiskTicket).length;
  const resolvedCount = safeTickets.filter((item) => String(item?.status || '').toLowerCase().includes('resolved')).length;
  const pendingGroupsCount = new Set(safeTickets.map((item) => item?.incident_group_id).filter(Boolean)).size;

  const urgentTickets = useMemo(() => {
    const PRIORITY_RANK = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
    return safeTickets
      .filter((item) => item && !isTicketResolved(item))
      .sort((a, b) => {
        const sa = getSlaDaysLeftInfo(a);
        const sb = getSlaDaysLeftInfo(b);
        if (sa.severityRank !== sb.severityRank) return sa.severityRank - sb.severityRank;
        if (sa.daysLeft !== sb.daysLeft) return sa.daysLeft - sb.daysLeft;
        const pa = PRIORITY_RANK[(a.priority || 'MEDIUM').toUpperCase()] ?? 2;
        const pb = PRIORITY_RANK[(b.priority || 'MEDIUM').toUpperCase()] ?? 2;
        if (pa !== pb) return pa - pb;
        return String(b.submission_date || '').localeCompare(String(a.submission_date || ''));
      })
      .slice(0, 10);
  }, [safeTickets]);

  const supervisorAlerts = useMemo(() => {
    const unassignedTickets = safeTickets.filter(
      (item) =>
        item &&
        !isTicketResolved(item) &&
        (!item.department_id || String(item.status_note || '').toLowerCase().includes('no officer'))
    );
    const slaBreaches = safeTickets.filter(
      (item) => item && !isTicketResolved(item) && (item.is_overdue || item.sla_alert_tier === 'RED' || item.sla_breach_risk)
    );
    const spamBacklog = safeTickets.filter(
      (item) => item && (item.status === 'Flagged - Spam Review' || (item.spam_flagged && !isTicketResolved(item)))
    );
    return { unassignedTickets, slaBreaches, spamBacklog };
  }, [safeTickets]);

  const officerDeptName = useMemo(() => {
    if (!currentUser?.department_id) return null;
    return departments.find((d) => d.department_id === currentUser.department_id)?.department_name || currentUser.department_id;
  }, [departments, currentUser]);

  const navItems = [
    { id: 'overview',    label: t('dashboardTab'),         icon: LayoutDashboard },
    { id: 'all',         label: t('allComplaintsTab'),     icon: FileText,        badge: total },
    { id: 'similar',     label: t('incidentClustersTab'),  icon: Layers,          badge: pendingGroupsCount },
    { id: 'map',         label: t('hotspotMapTab'),        icon: MapPin },
    { id: 'actions',     label: t('actionCenterTab'),      icon: Zap },
    { id: 'performance', label: t('performanceTab'),       icon: Trophy },
    { id: 'backtest',    label: t('backtestTab'),          icon: Sparkles },
    { id: 'reports',     label: t('reportsAuditTab'),      icon: FileBarChart2 },
  ].filter(item => !isSupervisor || (item.id !== 'similar' && item.id !== 'backtest'));

  const pageMeta = {
    overview:    { title: isSupervisor ? t('supervisorDashboardTitle') : t('dashboardTab'), sub: 'Situational awareness, urgent triage, and active incident monitoring' },
    all:         { title: t('allComplaintsTab'), sub: isSupervisor ? 'Filter, inspect, and resolve grievances across all departments' : 'Filter, inspect, assign, and resolve department grievances' },
    similar:     { title: t('incidentClustersTab'), sub: 'Multilingual duplicate clusters linked without erasing citizen records' },
    map:         { title: t('hotspotMapTab'), sub: 'Geospatial distribution and high-density complaint zones across Nanded District' },
    actions:     { title: t('actionCenterTab'), sub: 'Departmental webhook dispatches, notifications, and SLA escalation' },
    performance: { title: t('performanceTab'), sub: isSupervisor ? 'Departmental SLA rankings across Nanded District' : 'Departmental SLA rankings and Taluka × Category bottleneck matrix' },
    backtest:    { title: t('backtestTab'), sub: 'Historical verification of early deadline warnings on past complaints' },
    reports:     { title: t('reportsAuditTab'), sub: 'Weekly AI PDF reports and verifiable governance audit trail' },
  };

  const activeMeta = (selectedTicketDetail || detailTargetId || detailError || detailLoading)
    ? {
        title: `Case Dossier · ${selectedTicketDetail?.grievance_id || detailTargetId || ''}`,
        sub: isSupervisor
          ? 'Complaint record, SLA assessment & citizen information request status'
          : 'Complaint record, citizen privacy protections, AI evidence & lifecycle history',
      }
    : (pageMeta[viewTab] || pageMeta.overview);

  const switchTab = (tabId) => {
    closeTicketDetail();
    if (tabId !== 'similar') setSelectedClusterInit(null);
    setViewTab(tabId);
    setMobileNavOpen(false);
  };

  return (
    <div className="officer-workbench min-h-screen bg-[#F1F5F9] text-slate-900 flex flex-col lg:flex-row">
      {/* ── Left Navigation Sidebar (Desktop) ── */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-white border-r border-slate-200 z-30">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center gap-3 bg-slate-900 text-white">
          <div className="w-9 h-9 rounded-md bg-blue-700 text-white flex items-center justify-center flex-shrink-0">
            <Landmark size={18} />
          </div>
          <div className="min-w-0">
            <div className="font-bold text-sm text-white truncate">{t('civicOperations')}</div>
            <div className="text-xs text-slate-300 truncate">{isSupervisor ? 'Nanded Supervisor Console' : t('officerConsoleSub')}</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1" aria-label="Officer portal navigation">
          <div className="px-2.5 pb-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-600">
            {t('operationsWorkspace')}
          </div>
          {navItems.map((item) => {
            const active = viewTab === item.id && !(selectedTicketDetail || detailTargetId);
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => switchTab(item.id)}
                className={`w-full min-h-[44px] flex items-center justify-between px-3 py-2 rounded-md text-sm transition cursor-pointer ${
                  active
                    ? 'bg-blue-50 text-slate-950 font-bold border-l-[3px] border-l-blue-700 border-y border-r border-y-blue-200/70 border-r-blue-200/70'
                    : 'text-slate-800 font-medium hover:bg-slate-50 hover:text-slate-950 border border-transparent'
                }`}
              >
                <span className="flex items-center gap-2.5 truncate">
                  <item.icon size={16} className={active ? 'text-blue-700' : 'text-slate-600'} />
                  <span className="truncate">{item.label}</span>
                </span>
                {typeof item.badge === 'number' && (
                  <span className={`px-2 py-0.5 rounded text-[11px] font-bold officer-tabular ${
                    active ? 'bg-blue-700 text-white' : 'bg-slate-100 text-slate-800 border border-slate-200'
                  }`}>
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Session Footer */}
        <div className="p-3 border-t border-slate-200 space-y-2 bg-slate-50">
          {isSupervisor ? (
            <div className="w-full text-left p-3 rounded-md bg-white border border-slate-200">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-950 truncate">{currentUser?.name || 'Supervisor'}</span>
                <span className="px-1.5 py-0.5 text-[11px] font-mono font-bold bg-indigo-700 text-white rounded">
                  ALL
                </span>
              </div>
              <div className="text-xs text-slate-700 truncate mt-0.5">
                All Departments · Supervisor
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setShowOfficerDossier(true)}
              className="w-full text-left p-3 rounded-md bg-white border border-slate-200 hover:border-blue-400 transition cursor-pointer"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-950 truncate">{currentUser?.name || 'Duty Officer'}</span>
                <span className="px-1.5 py-0.5 text-[11px] font-mono font-bold bg-slate-900 text-white rounded">
                  {currentUser?.department_id || 'ALL'}
                </span>
              </div>
              <div className="text-xs text-slate-700 truncate mt-0.5">
                {officerDeptName || 'All Departments'}
              </div>
              <div className="text-xs font-semibold text-blue-800 mt-1.5 flex items-center gap-1">
                <ShieldCheck size={13} /> {t('viewAccountDossier')}
              </div>
            </button>
          )}

          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              className="w-full min-h-[44px] flex items-center justify-center gap-1.5 px-3 py-2 rounded-md text-xs font-semibold text-slate-900 bg-white border border-slate-300 hover:bg-slate-100 transition cursor-pointer"
            >
              <LogOut size={14} /> {t('signOut')}
            </button>
          )}
        </div>
      </aside>

      {/* ── Mobile Sidebar Drawer ── */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex" role="dialog" aria-modal="true" aria-label="Officer mobile menu">
          <div className="fixed inset-0 bg-slate-900/55" onClick={() => setMobileNavOpen(false)} />
          <div className="relative w-72 max-w-[85vw] bg-white h-full shadow-xl flex flex-col z-10">
            <div className="px-4 py-4 border-b border-slate-200 bg-slate-900 text-white flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Landmark size={18} />
                <span className="font-bold text-sm">{t('officerConsoleSub')}</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileNavOpen(false)}
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-md text-slate-200 hover:bg-slate-800 cursor-pointer"
              >
                <X size={18} />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto p-3 space-y-1">
              {navItems.map((item) => {
                const active = viewTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => switchTab(item.id)}
                    className={`w-full min-h-[44px] flex items-center justify-between px-3 py-2 rounded-md text-sm font-semibold cursor-pointer ${
                      active ? 'bg-blue-50 text-slate-950 border-l-[3px] border-l-blue-700' : 'text-slate-800 hover:bg-slate-50'
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <item.icon size={16} />
                      <span>{item.label}</span>
                    </span>
                    {typeof item.badge === 'number' && (
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 border border-slate-200 text-xs font-bold officer-tabular">
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>
            <div className="p-3 border-t border-slate-200 space-y-2">
              <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-md">
                {[
                  { id: 'mr', label: 'मराठी' },
                  { id: 'hi', label: 'हिंदी' },
                  { id: 'en', label: 'EN' },
                ].map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setLang(item.id)}
                    className={`flex-1 min-h-[44px] rounded text-xs font-bold transition cursor-pointer ${
                      lang === item.id ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-white'
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                className="w-full min-h-[44px] flex items-center justify-center gap-2 px-3 py-2 text-xs font-semibold bg-slate-100 border border-slate-200 rounded-md text-slate-900 cursor-pointer"
              >
                {theme === 'dark' ? <Sun size={14} className="text-amber-400" /> : <Moon size={14} className="text-slate-700" />}
                <span>{theme === 'dark' ? t('lightMode') : t('darkMode')}</span>
              </button>
              {!isSupervisor && (
                <button
                  type="button"
                  onClick={() => { setMobileNavOpen(false); setShowOfficerDossier(true); }}
                  className="w-full min-h-[44px] px-3 py-2 text-xs font-semibold bg-slate-100 border border-slate-200 rounded-md text-slate-900 text-left cursor-pointer"
                >
                  {t('viewAccountDossier')}
                </button>
              )}
              {onLogout && (
                <button
                  type="button"
                  onClick={onLogout}
                  className="w-full min-h-[44px] px-3 py-2 text-xs font-semibold bg-slate-900 text-white rounded-md cursor-pointer"
                >
                  {t('signOut')}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── Main Content Area ── */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        {/* Top Command Bar */}
        <header className="sticky top-0 z-20 bg-white border-b border-slate-200">
          <TrustBanner departmentLabel={isSupervisor ? 'Supervisor Oversight' : (officerDeptName || currentUser?.department_id || '')} />
          <div className="px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileNavOpen(true)}
                className="lg:hidden min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-md border border-slate-300 text-slate-900 hover:bg-slate-50 cursor-pointer"
                aria-label="Open navigation"
              >
                <Menu size={18} />
              </button>
              {viewTab !== 'overview' && !(selectedTicketDetail || detailTargetId || detailError || detailLoading) && (
                <button
                  type="button"
                  onClick={() => switchTab('overview')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 text-xs font-semibold transition cursor-pointer flex-shrink-0"
                  title="Back to Dashboard"
                >
                  <ArrowLeft size={14} />
                  <span className="hidden sm:inline">Back</span>
                </button>
              )}
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h1 className="text-base sm:text-lg font-bold text-slate-950 truncate">{activeMeta.title}</h1>
                  <span className="hidden md:inline-flex px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-300 text-[11px] font-semibold">
                    Nanded District
                  </span>
                </div>
                <p className="text-xs text-slate-600 truncate hidden sm:block">{activeMeta.sub}</p>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-shrink-0">
              <div className="hidden sm:inline-flex items-center rounded-md border border-slate-300 bg-slate-50 p-0.5" role="group" aria-label="Language switcher">
                {[
                  { id: 'mr', label: 'MR' },
                  { id: 'hi', label: 'HI' },
                  { id: 'en', label: 'EN' },
                ].map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setLang(item.id)}
                    aria-pressed={lang === item.id}
                    className={`min-h-[40px] min-w-[40px] px-2.5 rounded text-xs font-bold transition cursor-pointer ${
                      lang === item.id ? 'bg-slate-900 text-white' : 'text-slate-700 hover:text-slate-950'
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                aria-pressed={theme === 'dark'}
                title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md text-xs font-semibold transition cursor-pointer"
              >
                {theme === 'dark' ? <Sun size={14} className="text-amber-400" /> : <Moon size={14} className="text-slate-700" />}
                <span className="hidden md:inline">{theme === 'dark' ? t('lightMode') : t('darkMode')}</span>
              </button>

              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setShowNotifPopover((v) => !v);
                    loadOfficerNotifications();
                  }}
                  className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md text-xs font-semibold transition cursor-pointer"
                  aria-label="Open alerts and notifications"
                >
                  <Bell size={14} className={combinedAlerts.length > 0 ? 'text-blue-700' : 'text-slate-700'} />
                  <span className="hidden md:inline">{t('alerts')}</span>
                  {combinedAlerts.length > 0 && (
                    <span className="px-1.5 py-0.5 rounded bg-blue-700 text-white text-[11px] font-bold leading-none officer-tabular">
                      {combinedAlerts.length}
                    </span>
                  )}
                </button>

                {showNotifPopover && (
                  <div className="absolute right-0 mt-2 w-80 max-w-[92vw] sm:w-96 bg-white border border-slate-300 rounded-lg shadow-xl z-40 overflow-hidden">
                    <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-900 uppercase tracking-wider">SLA Warnings &amp; Citizen Updates</span>
                      <button
                        type="button"
                        onClick={() => setShowNotifPopover(false)}
                        aria-label="Close notifications"
                        className="min-h-[36px] min-w-[36px] inline-flex items-center justify-center text-slate-600 hover:text-slate-900 cursor-pointer"
                      >
                        <X size={15} />
                      </button>
                    </div>
                    <div className="max-h-80 overflow-y-auto divide-y divide-slate-200">
                      {combinedAlerts.length === 0 ? (
                        <div className="p-5 text-center text-xs text-slate-600">
                          No urgent SLA warnings or citizen updates right now.
                        </div>
                      ) : (
                        combinedAlerts.slice(0, 14).map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={() => {
                              setShowNotifPopover(false);
                              openTicketDetail(n.grievance_id);
                            }}
                            className={`w-full text-left px-4 py-3 hover:bg-blue-50/50 transition cursor-pointer block ${
                              n.kind === 'sla' ? 'bg-rose-50/40' : ''
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-xs font-bold text-blue-800">{n.grievance_id}</span>
                              <span className="text-[11px] text-slate-600 officer-tabular">{n.timestamp}</span>
                            </div>
                            <p className="text-xs font-bold text-slate-900 mt-0.5">{n.title}</p>
                            <p className="text-xs text-slate-700 mt-0.5 line-clamp-2">{n.message}</p>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={handleDownloadReport}
                disabled={downloadingReport}
                aria-label="Download Weekly PDF Report"
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center gap-1.5 px-3 py-2 bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white rounded-md text-xs font-semibold transition cursor-pointer"
              >
                {downloadingReport ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}
                <span className="hidden sm:inline">{downloadingReport ? 'Generating...' : t('weeklyPdf')}</span>
              </button>

              <button
                type="button"
                onClick={loadTickets}
                aria-label="Refresh tickets"
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md text-xs font-semibold transition cursor-pointer"
              >
                <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
                <span className="hidden md:inline">{t('refresh')}</span>
              </button>

              {!isSupervisor && (
                <button
                  type="button"
                  onClick={() => setShowOfficerDossier(true)}
                  aria-label="Account dossier"
                  className="lg:hidden min-h-[44px] min-w-[44px] inline-flex items-center justify-center px-2.5 py-2 bg-slate-100 text-slate-800 border border-slate-300 rounded-md text-xs font-semibold cursor-pointer"
                >
                  <User size={14} />
                </button>
              )}

              {onLogout && (
                <button
                  type="button"
                  aria-label="Sign out"
                  onClick={onLogout}
                  className="hidden sm:inline-flex lg:hidden min-h-[44px] min-w-[44px] items-center justify-center px-3 py-2 bg-slate-900 text-white rounded-md text-xs font-semibold cursor-pointer"
                >
                  <LogOut size={14} />
                </button>
              )}
            </div>
          </div>
        </header>

        {/* Main Workspace Body */}
        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-[1400px] w-full mx-auto">
          {resolveFeedback && (
            <div className="mb-4 px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold flex items-center justify-between gap-3">
              <span className="flex items-center gap-2">
                <CheckCircle2 size={15} className="text-emerald-700 flex-shrink-0" />
                <span>{resolveFeedback}</span>
              </span>
              <button
                type="button"
                onClick={() => setResolveFeedback('')}
                className="p-1 rounded hover:bg-emerald-100 text-emerald-800 cursor-pointer"
                aria-label="Dismiss message"
              >
                <X size={14} />
              </button>
            </div>
          )}
          {(selectedTicketDetail || detailTargetId || detailError || detailLoading) ? (
            <ComplaintDetailsView
              ticket={selectedTicketDetail}
              departments={departments}
              currentUser={currentUser}
              detailLoading={detailLoading}
              detailError={detailError}
              onRetry={() => detailTargetId && detailTargetId !== '__error__' && openTicketDetail(selectedTicketDetail || detailTargetId)}
              onBack={() => { closeTicketDetail(); loadTickets(); }}
              onViewLocation={setSelectedLocationTicket}
              onResolve={setResolveModal}
              onReassign={isSupervisor ? undefined : setReassignModal}
              onAudit={(gid) => { setAuditGrievanceId(gid); loadAuditLogs(gid); setShowAuditDrawer(true); }}
              onConfirmGroup={isSupervisor ? undefined : handleConfirmGroup}
              onStatusChange={handleQuickStatusChange}
              onReleaseSpam={isSupervisor ? undefined : handleReleaseSpam}
              onRejectSpam={isSupervisor ? undefined : handleRejectSpam}
              onAddNote={() => loadTickets()}
              onInspectCluster={(gid) => {
                if (isSupervisor) return;
                const found = clustersPreview.find((c) => c.incident_group_id === gid);
                closeTicketDetail();
                setSelectedClusterInit(found || { incident_group_id: gid });
                setViewTab('similar');
              }}
              isSupervisor={isSupervisor}
            />
          ) : viewTab === 'overview' ? (
            <div className="space-y-6">
              {/* Officer / Supervisor Jurisdiction Bar */}
              <div className="bg-white rounded-lg border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-2xs">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-md bg-slate-900 text-white flex items-center justify-center flex-shrink-0">
                    <ShieldCheck size={19} />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-slate-600">
                      {isSupervisor ? 'Active Supervisor' : 'Duty Officer'} · <span className="font-mono text-slate-900">@{currentUser?.username || (isSupervisor ? 'supervisor' : 'officer')}</span>
                    </div>
                    <div className="text-sm font-bold text-slate-950">
                      {currentUser?.name || (isSupervisor ? 'Supervisor' : 'Duty Officer')} — {isSupervisor ? 'All Departments' : (officerDeptName || 'All Departments')}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  {!isSupervisor && (
                    <button
                      type="button"
                      onClick={() => setShowOfficerDossier(true)}
                      className="min-h-[44px] px-3.5 py-2 text-xs font-semibold bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md cursor-pointer"
                    >
                      Account Dossier
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => switchTab('all')}
                    className="min-h-[44px] px-5 py-2.5 text-sm font-bold bg-accent-700 hover:bg-accent-800 text-white rounded-md cursor-pointer inline-flex items-center gap-1.5"
                  >
                    {t('openFullQueue')} <ArrowUpRight size={15} />
                  </button>
                </div>
              </div>

              {/* Supervisor Home: 3 Things Needing Action Right Now */}
              {isSupervisor && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4" aria-label="Supervisor urgent actions">
                  <button
                    type="button"
                    onClick={() => { setQueueTab('needs_action'); setAtRiskOnly(false); switchTab('all'); }}
                    className="min-h-[44px] bg-white rounded-lg border-2 border-amber-300 hover:border-amber-500 p-4 text-left transition cursor-pointer shadow-2xs"
                  >
                    <div className="text-xs font-bold uppercase tracking-wider text-amber-900">Unassigned Departments</div>
                    <div className="text-2xl font-extrabold text-slate-950 mt-1.5 officer-tabular">
                      {supervisorAlerts.unassignedTickets.length}
                    </div>
                    <div className="text-xs text-slate-700 mt-1">Open tickets with no active officer</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => { setQueueTab('due_soon'); setAtRiskOnly(true); switchTab('all'); }}
                    className="min-h-[44px] bg-white rounded-lg border-2 border-rose-300 hover:border-rose-500 p-4 text-left transition cursor-pointer shadow-2xs"
                  >
                    <div className="text-xs font-bold uppercase tracking-wider text-rose-900">SLA Breaches</div>
                    <div className="text-2xl font-extrabold text-rose-800 mt-1.5 officer-tabular">
                      {supervisorAlerts.slaBreaches.length}
                    </div>
                    <div className="text-xs text-slate-700 mt-1">Overdue or high breach-risk cases</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => { setQueueTab('needs_action'); setAtRiskOnly(false); switchTab('all'); }}
                    className="min-h-[44px] bg-white rounded-lg border-2 border-civic-300 hover:border-civic-700 p-4 text-left transition cursor-pointer shadow-2xs"
                  >
                    <div className="text-xs font-bold uppercase tracking-wider text-civic-800">Spam-Review Backlog</div>
                    <div className="text-2xl font-extrabold text-slate-950 mt-1.5 officer-tabular">
                      {supervisorAlerts.spamBacklog.length}
                    </div>
                    <div className="text-xs text-slate-700 mt-1">Flagged complaints awaiting review</div>
                  </button>
                </div>
              )}

              {/* Primary Focus: Urgency-Sorted Ticket Queue First & Biggest */}
              <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
                <SectionPanel
                  className="xl:col-span-2"
                  title="Active Ticket Queue (Sorted by Urgency)"
                  subtitle="Overdue, urgent deadline, human-review, and disputed cases shown first"
                  icon={AlertTriangle}
                  bodyClassName="p-0"
                  headerRight={
                    <button
                      type="button"
                      onClick={() => switchTab('all')}
                      className="min-h-[44px] px-3 text-xs font-bold text-accent-700 hover:text-accent-900 cursor-pointer"
                    >
                      View all ({total}) →
                    </button>
                  }
                >
                  {loading ? (
                    <div className="p-5"><LoadingState message="Loading priority queue..." /></div>
                  ) : urgentTickets.length === 0 ? (
                    <div className="p-10 text-center text-xs text-slate-700">
                      <CheckCircle2 size={24} className="text-emerald-700 mx-auto mb-2" />
                      <p className="font-bold text-sm text-slate-900">No active tickets pending right now.</p>
                      <p className="mt-1">All department complaints have been processed.</p>
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-200">
                      {urgentTickets.map((item) => {
                        const isProt = Boolean(item.sensitive || item.identity_hiding);
                        return (
                          <div
                            key={item.grievance_id}
                            onClick={() => openTicketDetail(item)}
                            className={`px-5 py-3.5 hover:bg-slate-50 transition cursor-pointer flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-l-[3px] ${getUrgencyBorderClass(item)}`}
                          >
                            <div className="min-w-0 space-y-1">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="font-mono text-xs font-bold text-blue-900">{item.grievance_id}</span>
                                <span className="text-xs font-bold text-slate-950">
                                  {isProt ? '[ANONYMOUS_CITIZEN]' : (item.citizen_name || 'Citizen')}
                                </span>
                                <PriorityTag priority={item.priority} />
                                <StatusTag status={item.status} />
                              </div>
                              <p className="text-xs sm:text-sm text-slate-800 truncate max-w-2xl">
                                {item.ai_summary || item.complaint_text}
                              </p>
                              <div className="text-xs text-slate-600 flex items-center gap-2 officer-tabular">
                                <span>{item.broad_location_taluka || 'Nanded'}</span>
                                <span>·</span>
                                <span>SLA Due: {item.sla_due_date || 'Standard SLA'}</span>
                              </div>
                            </div>
                            <div className="flex items-center gap-2 flex-shrink-0" onClick={(e) => e.stopPropagation()}>
                              <button
                                type="button"
                                onClick={() => openTicketDetail(item)}
                                className="min-h-[44px] px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-semibold cursor-pointer"
                              >
                                Inspect
                              </button>
                              <button
                                type="button"
                                onClick={() => setResolveModal(item)}
                                className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-emerald-50 text-emerald-900 border border-emerald-300 rounded-md text-xs font-semibold cursor-pointer"
                              >
                                Resolve
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </SectionPanel>

                {/* Right Col */}
                <div className="space-y-5">
                  {!isSupervisor && (
                    <SectionPanel
                      title="Active Incident Clusters"
                      icon={Layers}
                      headerRight={
                        <button
                          type="button"
                          onClick={() => switchTab('similar')}
                          className="text-xs font-bold text-blue-800 hover:text-blue-950 cursor-pointer"
                        >
                          See all →
                        </button>
                      }
                    >
                      {clustersPreview.length === 0 ? (
                        <p className="text-xs text-slate-600 py-4 text-center">No multi-report clusters active right now.</p>
                      ) : (
                        <div className="space-y-2.5">
                          {clustersPreview.slice(0, 4).map((c) => (
                            <button
                              key={c.incident_group_id}
                              type="button"
                              onClick={() => {
                                setSelectedClusterInit(c);
                                setViewTab('similar');
                              }}
                              className="w-full text-left p-3 rounded-md border border-slate-200 hover:border-blue-400 hover:bg-slate-50 transition cursor-pointer"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono text-xs font-bold text-blue-900">{c.incident_group_id}</span>
                                <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-900 border border-blue-200 text-[11px] font-bold officer-tabular">
                                  {c.complaint_count || c.count} reports
                                </span>
                              </div>
                              <div className="text-xs font-bold text-slate-900 mt-1 truncate">{c.category}</div>
                              <div className="text-xs text-slate-600 truncate">{c.locality || c.taluka}</div>
                            </button>
                          ))}
                        </div>
                      )}
                    </SectionPanel>
                  )}

                  <SectionPanel title="Quick Operations Modules">
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => switchTab('map')}
                        className="min-h-[44px] p-3 rounded-md border border-slate-200 hover:bg-slate-50 text-left text-xs font-bold text-slate-900 cursor-pointer flex items-center gap-2"
                      >
                        <MapPin size={15} className="text-rose-600" /> Hotspot Map
                      </button>
                      <button
                        type="button"
                        onClick={() => switchTab('actions')}
                        className="min-h-[44px] p-3 rounded-md border border-slate-200 hover:bg-slate-50 text-left text-xs font-bold text-slate-900 cursor-pointer flex items-center gap-2"
                      >
                        <Zap size={15} className="text-emerald-700" /> Action Center
                      </button>
                      <button
                        type="button"
                        onClick={() => switchTab('performance')}
                        className="min-h-[44px] p-3 rounded-md border border-slate-200 hover:bg-slate-50 text-left text-xs font-bold text-slate-900 cursor-pointer flex items-center gap-2"
                      >
                        <Trophy size={15} className="text-amber-600" /> Performance
                      </button>
                      <button
                        type="button"
                        onClick={() => switchTab('reports')}
                        className="min-h-[44px] p-3 rounded-md border border-slate-200 hover:bg-slate-50 text-left text-xs font-bold text-slate-900 cursor-pointer flex items-center gap-2"
                      >
                        <FileBarChart2 size={15} className="text-blue-700" /> Reports &amp; Audit
                      </button>
                    </div>
                  </SectionPanel>
                </div>
              </div>

              {/* Collapsible Summary Metrics Panel (below primary queue) */}
              <div className="bg-white rounded-lg border border-slate-200 shadow-2xs overflow-hidden">
                <button
                  type="button"
                  aria-expanded={showSummaryStats}
                  onClick={() => setShowSummaryStats((v) => !v)}
                  className="w-full min-h-[44px] px-4 py-3 flex items-center justify-between text-left text-xs font-bold uppercase tracking-wider text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  <span>Summary Counts ({total} Total · {queueCounts.needs_action} Needs Action · {queueCounts.due_soon} Due Soon)</span>
                  <ChevronDown size={16} className={`transition-transform ${showSummaryStats ? 'rotate-180' : ''}`} />
                </button>
                {showSummaryStats && (
                  <div className="p-4 pt-1 grid grid-cols-2 lg:grid-cols-4 gap-4 border-t border-slate-200">
                    <button
                      type="button"
                      onClick={() => { setQueueTab('all'); setPolicyFilter(''); setStatusFilter(''); setPriorityFilter(''); setAtRiskOnly(false); switchTab('all'); }}
                      className="min-h-[44px] bg-slate-50 rounded-lg border border-slate-200 hover:border-blue-400 p-4 text-left transition cursor-pointer"
                    >
                      <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-600">
                        <span>{t('totalComplaints')}</span>
                        <FileText size={15} className="text-blue-700" />
                      </div>
                      <div className="text-2xl font-extrabold text-slate-950 mt-2 officer-tabular">{total}</div>
                      <div className="text-xs text-slate-700 mt-1">{resolvedCount} {t('resolved').toLowerCase()}</div>
                    </button>

                    <button
                      type="button"
                      onClick={() => { setQueueTab('needs_action'); setPolicyFilter(''); setAtRiskOnly(false); switchTab('all'); }}
                      className="min-h-[44px] bg-slate-50 rounded-lg border border-slate-200 hover:border-amber-400 p-4 text-left transition cursor-pointer"
                    >
                      <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-600">
                        <span>{t('needsActionQueue')}</span>
                        <ShieldAlert size={15} className="text-amber-700" />
                      </div>
                      <div className="text-2xl font-extrabold text-amber-900 mt-2 officer-tabular">{queueCounts.needs_action}</div>
                      <div className="text-xs text-slate-700 mt-1">{humanReview} manual review / reopened</div>
                    </button>

                    <button
                      type="button"
                      onClick={() => { setQueueTab('due_soon'); setSearchQuery(''); setLocationFilter(''); setStatusFilter(''); setPolicyFilter(''); setPriorityFilter(''); setTimeFilter('ALL'); setAtRiskOnly(true); switchTab('all'); }}
                      className="min-h-[44px] bg-slate-50 rounded-lg border border-slate-200 hover:border-rose-400 p-4 text-left transition cursor-pointer"
                    >
                      <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-600">
                        <span>{t('dueSoonOverdue')}</span>
                        <AlertTriangle size={15} className="text-rose-700" />
                      </div>
                      <div className="text-2xl font-extrabold text-rose-800 mt-2 officer-tabular">{queueCounts.due_soon}</div>
                      <div className="text-xs text-slate-700 mt-1">{breachRisk} SLA risk alerts</div>
                    </button>

                    <button
                      type="button"
                      onClick={() => !isSupervisor && switchTab('similar')}
                      disabled={isSupervisor}
                      className={`min-h-[44px] bg-slate-50 rounded-lg border border-slate-200 p-4 text-left transition ${
                        isSupervisor ? 'opacity-70 cursor-default' : 'hover:border-blue-400 cursor-pointer'
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-600">
                        <span>{t('incidentClustersTab')}</span>
                        <Layers size={15} className="text-blue-700" />
                      </div>
                      <div className="text-2xl font-extrabold text-slate-950 mt-2 officer-tabular">{pendingGroupsCount}</div>
                      <div className="text-xs text-slate-700 mt-1">
                        {isSupervisor ? 'Cluster drill-down is officer/admin only' : 'Grouped civic reports'}
                      </div>
                    </button>
                  </div>
                )}
              </div>
            </div>
          ) : viewTab === 'backtest' && !isSupervisor ? (
            <SLABacktestProof />
          ) : viewTab === 'performance' ? (
            <PerformanceTracker showBottlenecks={!isSupervisor} />
          ) : viewTab === 'map' ? (
            <HotspotMap onViewDetails={openTicketDetail} />
          ) : viewTab === 'actions' ? (
            <ActionCenter />
          ) : viewTab === 'similar' && !isSupervisor ? (
            <ClusterPanel
              departments={departments}
              initialCluster={selectedClusterInit}
              onConfirmGroup={handleConfirmGroup}
              onAudit={(gid) => { setAuditGrievanceId(gid); loadAuditLogs(gid); setShowAuditDrawer(true); }}
              onReassign={setReassignModal}
              onResolve={setResolveModal}
              onViewPhoto={setPhotoModalUrl}
              onViewLocation={setSelectedLocationTicket}
              onSelectTicket={openTicketDetail}
            />
          ) : viewTab === 'reports' ? (
            <div className="space-y-5">
              {/* Weekly AI PDF Report */}
              <SectionPanel
                title="Weekly Administrative PDF Report"
                subtitle="Generates a consolidated district brief summarizing grievance inflow, SLA compliance, departmental resolution rates, and flagged cases."
                icon={FileBarChart2}
                headerRight={
                  <button
                    type="button"
                    onClick={handleDownloadReport}
                    disabled={downloadingReport}
                    className="min-h-[44px] px-4 py-2 bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white rounded-md text-xs font-semibold inline-flex items-center gap-2 cursor-pointer"
                  >
                    {downloadingReport ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}
                    <span>{downloadingReport ? 'Generating PDF...' : 'Download Weekly PDF Report'}</span>
                  </button>
                }
              >
                <p className="text-xs text-slate-700">
                  Jurisdiction: <strong className="text-slate-900">Nanded District</strong> · Scope: Live grievance metrics, departmental bottleneck summary, and overdue SLA disclosures.
                </p>
              </SectionPanel>

              {/* System & Officer Audit Log */}
              <SectionPanel
                title="System & Officer Audit Log"
                subtitle="Complete record of automated routing checks and human officer actions"
                icon={ShieldCheck}
                bodyClassName="p-0"
                headerRight={
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      aria-label="Search audit log"
                      value={auditSearchFilter}
                      onChange={(e) => setAuditSearchFilter(e.target.value)}
                      placeholder="Filter by ticket ID or action..."
                      className="min-h-[44px] px-3 py-2 text-xs border border-slate-300 rounded-md bg-slate-50 focus:bg-white outline-none focus:ring-2 focus:ring-blue-700"
                    />
                    <select
                      aria-label="Filter audit actor"
                      value={auditActorFilter}
                      onChange={(e) => setAuditActorFilter(e.target.value)}
                      className="min-h-[44px] px-3 py-2 text-xs font-semibold border border-slate-300 rounded-md bg-white outline-none focus:ring-2 focus:ring-blue-700 cursor-pointer"
                    >
                      <option value="ALL">All Actors</option>
                      <option value="OFFICER">Human Officers</option>
                      <option value="SYSTEM">Automated / AI</option>
                      <option value="CITIZEN">Citizens</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => downloadAuditLogExport('csv', { grievance_id: auditSearchFilter.trim() }).catch((e) => notify({ type: 'error', message: e.message }))}
                      className="min-h-[44px] px-3 py-2 bg-white hover:bg-slate-50 border border-slate-300 rounded-md text-xs font-semibold text-slate-900 inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download size={13} /> Export CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadAuditLogExport('pdf', { grievance_id: auditSearchFilter.trim() }).catch((e) => notify({ type: 'error', message: e.message }))}
                      className="min-h-[44px] px-3 py-2 bg-white hover:bg-slate-50 border border-slate-300 rounded-md text-xs font-semibold text-slate-900 inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download size={13} /> Export PDF
                    </button>
                    <button
                      type="button"
                      onClick={() => loadAuditLogs('')}
                      className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-50 border border-slate-300 rounded-md text-xs font-semibold text-slate-900 inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <RefreshCw size={13} className={auditLoading ? 'animate-spin' : ''} /> Refresh Logs
                    </button>
                  </div>
                }
              >
                <div className="divide-y divide-slate-200 max-h-[560px] overflow-y-auto">
                  {auditLoading ? (
                    <div className="p-6"><LoadingState message="Loading governance audit records..." /></div>
                  ) : filteredAuditLogs.length === 0 ? (
                    <div className="p-6"><EmptyState title="No matching audit events recorded" /></div>
                  ) : (
                    filteredAuditLogs.slice(0, 80).map((log) => (
                      <div key={log.log_id} className="px-5 py-3.5 hover:bg-slate-50 text-xs flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                        <div className="space-y-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                              log.actor === 'AI_SYSTEM' || log.actor === 'SYSTEM'
                                ? 'bg-blue-50 text-blue-900 border border-blue-200'
                                : log.actor === 'HUMAN_OFFICER'
                                  ? 'bg-slate-900 text-white'
                                  : 'bg-emerald-50 text-emerald-900 border border-emerald-200'
                            }`}>
                              {log.actor === 'AI_SYSTEM' ? 'AUTOMATED_SYSTEM' : log.actor}
                            </span>
                            {log.grievance_id && (
                              <button
                                type="button"
                                onClick={() => openTicketDetail(log.grievance_id)}
                                className="font-mono font-bold text-blue-800 hover:underline cursor-pointer"
                              >
                                {log.grievance_id}
                              </button>
                            )}
                            <span className="font-bold text-slate-950">{log.tool_action}</span>
                          </div>
                          {log.reasoning && <p className="text-slate-700 leading-relaxed">{log.reasoning}</p>}
                        </div>
                        <span className="text-xs text-slate-600 font-mono flex-shrink-0 officer-tabular">{log.timestamp}</span>
                      </div>
                    ))
                  )}
                </div>
              </SectionPanel>
            </div>
          ) : (
            /* ── All Complaints Queue ── */
            <div className="space-y-4">
              {/* Workflow Queue Tabs */}
              <div className="bg-white p-2 rounded-lg border border-slate-200 shadow-2xs flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Queue categories">
                {[
                  { id: 'all',          label: t('allTab'),       count: queueCounts.all,          tone: 'slate' },
                  { id: 'needs_action', label: t('needsAction'),  count: queueCounts.needs_action, tone: 'amber' },
                  { id: 'due_soon',     label: t('dueSoon'),      count: queueCounts.due_soon,     tone: 'rose' },
                  { id: 'in_progress',  label: t('inProgress'),   count: queueCounts.in_progress,  tone: 'blue' },
                  { id: 'resolved',     label: t('resolved'),     count: queueCounts.resolved,     tone: 'emerald' },
                ].map((tab) => {
                  const active = queueTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setQueueTab(tab.id)}
                      className={`min-h-[44px] px-3.5 py-2 rounded-md text-xs font-semibold inline-flex items-center gap-2 transition cursor-pointer ${
                        active
                          ? 'bg-slate-900 text-white'
                          : 'bg-slate-50 text-slate-800 hover:bg-slate-100 border border-slate-200'
                      }`}
                    >
                      <span>{tab.label}</span>
                      <span className={`px-1.5 py-0.5 rounded text-[11px] font-bold officer-tabular ${
                        active
                          ? 'bg-white/20 text-white'
                          : tab.tone === 'rose' && tab.count > 0
                            ? 'bg-rose-100 text-rose-900'
                            : tab.tone === 'amber' && tab.count > 0
                              ? 'bg-amber-100 text-amber-900'
                              : 'bg-white text-slate-800 border border-slate-200'
                      }`}>
                        {tab.count}
                      </span>
                    </button>
                  );
                })}

                <div className="hidden lg:flex items-center gap-1 ml-auto bg-slate-100 p-1 rounded-md border border-slate-200">
                  <button
                    type="button"
                    onClick={() => setDesktopViewMode('table')}
                    className={`min-h-[36px] px-3 rounded text-xs font-semibold cursor-pointer transition ${
                      desktopViewMode === 'table' ? 'bg-white text-slate-950 shadow-2xs' : 'text-slate-700 hover:text-slate-950'
                    }`}
                  >
                    {t('tableView')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setDesktopViewMode('cards')}
                    className={`min-h-[36px] px-3 rounded text-xs font-semibold cursor-pointer transition ${
                      desktopViewMode === 'cards' ? 'bg-white text-slate-950 shadow-2xs' : 'text-slate-700 hover:text-slate-950'
                    }`}
                  >
                    {t('detailedCards')}
                  </button>
                </div>
              </div>

              {/* Search & Filter Toolbar */}
              <div className="bg-white p-4 rounded-lg border border-slate-200 shadow-2xs space-y-3">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div className="relative flex-1 max-w-md">
                    <Search size={15} className="absolute left-3 top-3.5 text-slate-600" />
                    <input
                      type="text"
                      aria-label="Search complaints"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search by Case ID, citizen name, complaint, taluka..."
                      className="w-full min-h-[44px] pl-9 pr-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-300 rounded-md outline-none focus:bg-white focus:ring-2 focus:ring-blue-700"
                    />
                  </div>
                  <span className="text-xs text-slate-700 font-medium officer-tabular">
                    Showing <strong className="text-slate-950">{filteredTickets.length}</strong> of <strong className="text-slate-950">{total}</strong> complaints
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="min-h-[44px] flex items-center gap-1.5 bg-blue-50 border border-blue-200 rounded-md px-2.5 py-1.5">
                    <span className="text-xs font-bold text-blue-900">Sort:</span>
                    <select
                      aria-label="Sort complaints"
                      value={sortBy}
                      onChange={(e) => setSortBy(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-blue-950 cursor-pointer"
                    >
                      <option value="sla_first">SLA Urgency First (Default)</option>
                      <option value="priority_desc">Priority (High to Low)</option>
                      <option value="newest">Newest First</option>
                      <option value="oldest">Oldest First</option>
                    </select>
                  </div>

                  <div className="min-h-[44px] flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5">
                    <Clock size={13} className="text-blue-700 flex-shrink-0" />
                    <select
                      aria-label="Filter by timeframe"
                      value={timeFilter}
                      onChange={(e) => setTimeFilter(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-slate-900 cursor-pointer"
                    >
                      <option value="ALL">All Time</option>
                      <option value="TODAY">Last 24 Hours</option>
                      <option value="WEEK">Past 7 Days</option>
                      <option value="MONTH">Past 30 Days</option>
                    </select>
                  </div>

                  <div className="min-h-[44px] flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5">
                    <MapPin size={13} className="text-rose-600 flex-shrink-0" />
                    <select
                      aria-label="Filter by taluka or location"
                      value={locationFilter}
                      onChange={(e) => setLocationFilter(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-slate-900 cursor-pointer"
                    >
                      <option value="">All Talukas / Locations</option>
                      {availableLocations.map((loc) => (
                        <option key={loc} value={loc}>{loc}</option>
                      ))}
                    </select>
                  </div>

                  <div className="min-h-[44px] flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5">
                    <Filter size={13} className="text-slate-700 flex-shrink-0" />
                    <select
                      aria-label="Filter by category"
                      value={categoryFilter}
                      onChange={(e) => setCategoryFilter(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-slate-900 cursor-pointer max-w-[160px]"
                    >
                      <option value="">All Categories</option>
                      {availableCategories.map((cat) => (
                        <option key={cat} value={cat}>{cat}</option>
                      ))}
                    </select>
                  </div>

                  <div className="min-h-[44px] flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5">
                    <AlertTriangle size={13} className="text-rose-600 flex-shrink-0" />
                    <select
                      aria-label="Filter by priority"
                      value={priorityFilter}
                      onChange={(e) => setPriorityFilter(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-slate-900 cursor-pointer"
                    >
                      <option value="">All Priorities</option>
                      <option value="CRITICAL">CRITICAL</option>
                      <option value="HIGH">HIGH</option>
                      <option value="MEDIUM">MEDIUM</option>
                      <option value="LOW">LOW</option>
                    </select>
                  </div>

                  {/* Routing Filter */}
                  <div className="min-h-[44px] flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-md px-2.5 py-1.5">
                    <ShieldAlert size={13} className="text-amber-600 flex-shrink-0" />
                    <select
                      aria-label="Filter by routing decision"
                      value={policyFilter}
                      onChange={(e) => setPolicyFilter(e.target.value)}
                      className="text-xs font-semibold bg-transparent outline-none pr-1 text-slate-900 cursor-pointer"
                    >
                      <option value="">All Routing Decisions</option>
                      <option value="HUMAN_REVIEW_REQUIRED">Officer Review Required</option>
                      <option value="AUTO_ROUTED">Auto Routed</option>
                      <option value="AUTO_RESOLVED">Automatically Resolved</option>
                    </select>
                  </div>

                  {/* At-Risk Only Toggle */}
                  <button
                    type="button"
                    aria-pressed={atRiskOnly}
                    onClick={() => setAtRiskOnly((prev) => !prev)}
                    className={`min-h-[44px] inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border text-xs font-semibold transition cursor-pointer ${
                      atRiskOnly
                        ? 'bg-rose-700 text-white border-rose-700 hover:bg-rose-800'
                        : 'bg-rose-50/70 text-rose-900 border-rose-200 hover:bg-rose-100'
                    }`}
                    title="Show only tickets that are overdue, SLA breach risk, RED, or ORANGE"
                  >
                    <AlertTriangle size={13} className={atRiskOnly ? 'text-white' : 'text-rose-700'} />
                    <span>At-risk only</span>
                    <span className={`px-1.5 py-0.5 rounded text-[11px] font-bold officer-tabular ${
                      atRiskOnly ? 'bg-rose-800 text-white' : 'bg-white text-rose-800 border border-rose-200'
                    }`}>
                      {breachRisk}
                    </span>
                  </button>

                  {(searchQuery || locationFilter || statusFilter || policyFilter || priorityFilter || categoryFilter || timeFilter !== 'ALL' || queueTab !== 'all' || atRiskOnly) && (
                    <button
                      type="button"
                      onClick={() => {
                        setQueueTab('all');
                        setSearchQuery('');
                        setLocationFilter('');
                        setStatusFilter('');
                        setPolicyFilter('');
                        setPriorityFilter('');
                        setCategoryFilter('');
                        setTimeFilter('ALL');
                        setAtRiskOnly(false);
                      }}
                      className="min-h-[44px] px-3.5 py-2 bg-white border border-slate-300 hover:bg-slate-100 text-slate-900 rounded-md text-xs font-semibold cursor-pointer"
                    >
                      {t('reset')}
                    </button>
                  )}
                </div>
              </div>

              {/* Ticket Queue */}
              {loadError ? (
                <ErrorState title="Unable to Load Complaints Queue" message={loadError} onRetry={loadTickets} />
              ) : loading ? (
                <LoadingState message="Loading complaints queue..." />
              ) : filteredTickets.length === 0 ? (
                <EmptyState
                  title="No complaints match your current filters"
                  description="Clear search filters or switch queue tabs to view assigned records."
                  actionLabel="Reset All Filters"
                  onAction={() => {
                    setQueueTab('all');
                    setSearchQuery('');
                    setLocationFilter('');
                    setStatusFilter('');
                    setPolicyFilter('');
                    setPriorityFilter('');
                    setCategoryFilter('');
                    setTimeFilter('ALL');
                    setAtRiskOnly(false);
                  }}
                />
              ) : (
                <>
                  {/* Desktop Enterprise Data Table */}
                  {desktopViewMode === 'table' && (
                    <div className="hidden lg:block bg-white rounded-lg border border-slate-200 shadow-2xs overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead>
                          <tr className="bg-slate-50 border-b border-slate-200 text-xs font-bold uppercase tracking-wider text-slate-700">
                            <th className="py-3 px-4">Case ID</th>
                            <th className="py-3 px-4">Complaint Summary &amp; Citizen</th>
                            <th className="py-3 px-4">Category</th>
                            <th className="py-3 px-4">Location</th>
                            <th className="py-3 px-4">Priority &amp; Status</th>
                            <th className="py-3 px-4">SLA</th>
                            <th className="py-3 px-4 text-right">Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200 text-sm">
                          {filteredTickets.map((row) => {
                            const isProt = Boolean(row.sensitive || row.identity_hiding);
                            const locLabel = isProt
                              ? [row.broad_location_taluka, '[REDACTED]'].filter(Boolean).join(', ')
                              : ([row.broad_location_locality, row.broad_location_taluka].filter(Boolean).join(', ') || row.district || 'Nanded');
                            const summaryLine = row.ai_summary || row.complaint_text || row.original_text || 'Complaint recorded';
                            return (
                              <tr
                                key={row.grievance_id}
                                onClick={() => openTicketDetail(row)}
                                className={`hover:bg-slate-50 transition-colors cursor-pointer border-l-[3px] ${getUrgencyBorderClass(row)}`}
                              >
                                <td className="py-3.5 px-4 align-top whitespace-nowrap">
                                  <div className="font-mono font-bold text-slate-950">{row.grievance_id}</div>
                                  <div className="flex items-center gap-1.5 mt-1">
                                    <LangTag lang={row.detected_language || row.original_language || row.language || 'en'} />
                                    {isProt && <Lock size={12} className="text-amber-700" title="Sensitive / Masked" />}
                                  </div>
                                </td>
                                <td className="py-3.5 px-4 align-top max-w-md">
                                  <p className="font-semibold text-slate-950 line-clamp-2">{summaryLine}</p>
                                  <p className="text-xs font-medium text-slate-700 mt-1">
                                    {isProt ? '[ANONYMOUS_CITIZEN]' : (row.citizen_name || `Citizen (${row.grievance_id?.slice(-4)})`)}
                                  </p>
                                </td>
                                <td className="py-3.5 px-4 align-top text-slate-900 font-semibold">
                                  {row.category || 'Civic Issue'}
                                </td>
                                <td className="py-3.5 px-4 align-top text-slate-800">
                                  {locLabel}
                                </td>
                                <td className="py-3.5 px-4 align-top">
                                  <div className="flex flex-col items-start gap-1.5">
                                    <PriorityTag priority={row.priority} />
                                    <StatusTag status={row.status} />
                                  </div>
                                </td>
                                <td className="py-3.5 px-4 align-top whitespace-nowrap">
                                  <SlaTag ticket={row} />
                                </td>
                                <td className="py-3.5 px-4 align-top text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                                  <div className="inline-flex items-center gap-1.5">
                                    <button
                                      type="button"
                                      onClick={() => openTicketDetail(row)}
                                      className="min-h-[44px] px-3.5 py-2 bg-blue-700 hover:bg-blue-800 text-white rounded-md text-xs font-semibold cursor-pointer"
                                    >
                                      {t('viewBtn')}
                                    </button>
                                    {!isTicketResolved(row) && (
                                      <button
                                        type="button"
                                        onClick={() => setResolveModal(row)}
                                        className="min-h-[44px] px-3 py-2 bg-white hover:bg-emerald-50 text-emerald-900 border border-emerald-300 rounded-md text-xs font-semibold cursor-pointer"
                                      >
                                        {t('fixBtn')}
                                      </button>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {/* Mobile / Tablet Stacked Cards & Optional Desktop Cards */}
                  <div className={`grid gap-3 ${desktopViewMode === 'table' ? 'lg:hidden' : ''}`}>
                    {filteredTickets.map((item) => (
                      <TicketCard
                        key={item.grievance_id}
                        ticket={item}
                        departments={departments}
                        onConfirmGroup={isSupervisor ? undefined : handleConfirmGroup}
                        onAudit={(gid) => { setAuditGrievanceId(gid); loadAuditLogs(gid); setShowAuditDrawer(true); }}
                        onReassign={isSupervisor ? undefined : setReassignModal}
                        onResolve={setResolveModal}
                        onViewPhoto={setPhotoModalUrl}
                        onSelectTicket={openTicketDetail}
                        onViewLocation={setSelectedLocationTicket}
                      />
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
        </main>
      </div>

      {/* ── Audit Drawer ── */}
      {showAuditDrawer && (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Official Audit Log">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setShowAuditDrawer(false)} />
          <div className="relative w-full max-w-md bg-white h-full shadow-2xl flex flex-col border-l border-slate-300">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 bg-white">
              <div>
                <h2 className="font-bold text-sm text-slate-950">Official Audit Log</h2>
                {auditGrievanceId && <p className="text-xs font-mono text-slate-700 mt-0.5">{auditGrievanceId}</p>}
              </div>
              <button
                type="button"
                aria-label="Close audit log"
                onClick={() => setShowAuditDrawer(false)}
                className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center hover:bg-slate-100 rounded-md text-slate-700 hover:text-slate-950 cursor-pointer"
              >
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-slate-50">
              {auditLoading ? (
                <LoadingState message="Loading audit trail..." />
              ) : auditLogs.length === 0 ? (
                <EmptyState title="No audit events recorded for this case" />
              ) : auditLogs.map((log) => (
                <div key={log.log_id} className="bg-white rounded-md p-3.5 text-xs border border-slate-200 shadow-2xs">
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                      log.actor === 'AI_SYSTEM' || log.actor === 'SYSTEM' ? 'bg-blue-50 text-blue-900 border border-blue-200' :
                      log.actor === 'HUMAN_OFFICER' ? 'bg-slate-900 text-white' :
                      'bg-emerald-50 text-emerald-900 border border-emerald-200'
                    }`}>{log.actor === 'AI_SYSTEM' ? 'AUTOMATED_SYSTEM' : log.actor}</span>
                    <span className="text-slate-600 text-[11px] font-mono officer-tabular">{log.timestamp}</span>
                  </div>
                  <div className="font-bold text-slate-950">{log.tool_action}</div>
                  {log.reasoning && <p className="text-slate-700 mt-1 leading-relaxed">{log.reasoning}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ── Reassign Modal ── */}
      <EnterpriseModal
        isOpen={Boolean(reassignModal)}
        onClose={() => setReassignModal(null)}
        title="Reassign Department"
        subtitle={reassignModal ? `Case ID: ${reassignModal.grievance_id}` : ''}
        maxWidth="max-w-md"
        footer={
          <>
            <button
              type="button"
              onClick={() => setReassignModal(null)}
              className="min-h-[44px] px-4 py-2 text-xs font-semibold border border-slate-300 bg-white text-slate-900 rounded-md hover:bg-slate-100 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={reassignSubmitting || !targetDept || !officerNotes.trim()}
              onClick={handleAssignSubmit}
              className="min-h-[44px] px-4 py-2 text-xs bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white rounded-md font-semibold cursor-pointer"
            >
              {reassignSubmitting ? 'Transferring...' : 'Confirm Transfer'}
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <label htmlFor="reassign-dept" className="block text-xs font-bold text-slate-800 mb-1">Target Department *</label>
            <select
              id="reassign-dept"
              value={targetDept}
              onChange={(e) => setTargetDept(e.target.value)}
              className="w-full min-h-[44px] border border-slate-300 rounded-md px-3 py-2 text-xs sm:text-sm font-semibold text-slate-900 outline-none focus:ring-2 focus:ring-blue-700"
            >
              <option value="">Select Target Department</option>
              {departments.map((d) => (
                <option key={d.department_id} value={d.department_id}>{d.department_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="reassign-notes" className="block text-xs font-bold text-slate-800 mb-1">Reassignment Reason / Instructions *</label>
            <textarea
              id="reassign-notes"
              value={officerNotes}
              onChange={(e) => setOfficerNotes(e.target.value)}
              placeholder="Explain why this complaint is being transferred..."
              rows={3}
              className="w-full border border-slate-300 rounded-md p-2.5 text-xs sm:text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-700 resize-none"
            />
          </div>
        </div>
      </EnterpriseModal>

      {/* ── Resolve Modal ── */}
      <EnterpriseModal
        isOpen={Boolean(resolveModal)}
        onClose={() => { if (!resolveSaving) { setResolveModal(null); setResolveError(''); clearAfterFixPhoto(); } }}
        title="Mark as Resolved / Propose Redressal"
        subtitle={resolveModal ? `Case ID: ${resolveModal.grievance_id}` : ''}
        maxWidth="max-w-md"
        footer={
          <>
            <button
              type="button"
              disabled={resolveSaving}
              onClick={() => { setResolveModal(null); setResolveError(''); clearAfterFixPhoto(); }}
              className="min-h-[44px] px-4 py-2 text-xs font-semibold border border-slate-300 bg-white text-slate-900 rounded-md hover:bg-slate-100 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={resolveSaving}
              onClick={handleResolveSubmit}
              className="min-h-[44px] px-4 py-2 text-xs bg-emerald-700 hover:bg-emerald-800 disabled:bg-slate-400 disabled:cursor-not-allowed text-white rounded-md font-semibold cursor-pointer"
            >
              {resolveSaving ? 'Saving...' : 'Confirm Resolution'}
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <label htmlFor="resolve-note" className="block text-xs font-bold text-slate-800 mb-1">Official Resolution Note *</label>
            <textarea
              id="resolve-note"
              value={resolutionText}
              onChange={(e) => setResolutionText(e.target.value)}
              disabled={resolveSaving}
              placeholder="Record official department action taken for redressal..."
              rows={4}
              className="w-full border border-slate-300 rounded-md p-2.5 text-xs sm:text-sm text-slate-900 outline-none focus:ring-2 focus:ring-emerald-700 resize-none disabled:bg-slate-50"
            />
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="resolve-photo" className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <Camera size={14} className="text-emerald-700" />
                <span>After-Fix Photo Proof (optional · max 6 MB)</span>
              </label>
              {afterFixPhoto && (
                <button
                  type="button"
                  disabled={resolveSaving}
                  onClick={clearAfterFixPhoto}
                  className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700 hover:text-rose-900 disabled:opacity-50 cursor-pointer"
                >
                  <X size={12} /> Remove
                </button>
              )}
            </div>
            <input
              id="resolve-photo"
              type="file"
              accept="image/*"
              disabled={resolveSaving}
              onChange={handleAfterFixPhotoChange}
              className="block w-full text-xs text-slate-700 file:mr-3 file:py-2 file:px-3 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-semibold file:bg-white file:text-slate-900 hover:file:bg-slate-100 disabled:opacity-50 cursor-pointer"
            />
            {afterFixPhotoError && (
              <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] font-semibold">
                {afterFixPhotoError}
              </div>
            )}
            {afterFixPhoto && (
              <div className="space-y-1">
                <img
                  src={afterFixPhoto}
                  alt="After-fix preview"
                  className="w-full max-h-48 object-contain rounded-lg border border-slate-200 bg-white"
                />
                {afterFixPhotoName && (
                  <p className="text-[11px] text-emerald-800 font-semibold truncate">Attached: {afterFixPhotoName}</p>
                )}
              </div>
            )}
            <p className="text-[11px] text-slate-600">
              Stored on the timeline only; never overwrites the citizen&apos;s original photo.
            </p>
          </div>
          {resolveError && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">
              {resolveError}
            </div>
          )}
        </div>
      </EnterpriseModal>

      {/* ── Photo Zoom Modal ── */}
      <EnterpriseModal
        isOpen={Boolean(photoModalUrl)}
        onClose={() => setPhotoModalUrl(null)}
        title="Citizen Attached Evidence Inspection"
        icon={Camera}
        maxWidth="max-w-2xl"
        footer={
          <button
            type="button"
            onClick={() => setPhotoModalUrl(null)}
            className="min-h-[44px] px-4 py-2 bg-slate-900 text-white rounded-md text-xs font-semibold hover:bg-slate-800 cursor-pointer"
          >
            Close Inspection
          </button>
        }
      >
        <div className="flex justify-center bg-slate-950 rounded-md overflow-hidden p-2">
          {photoModalUrl && (
            <img
              src={photoModalUrl}
              alt="Citizen Evidence Inspection"
              className="max-h-[70vh] object-contain rounded"
            />
          )}
        </div>
      </EnterpriseModal>

      {/* ── Location Details & Geotag Modal ── */}
      {selectedLocationTicket && (
        <LocationDetailsModal
          ticket={selectedLocationTicket}
          onClose={() => setSelectedLocationTicket(null)}
          onNavigateToHotspot={() => {
            setSelectedLocationTicket(null);
            setViewTab('map');
          }}
        />
      )}

      {/* ── Officer Administrative Account Dossier Modal ── */}
      <OfficerAccountModal
        isOpen={showOfficerDossier}
        onClose={() => setShowOfficerDossier(false)}
        currentUser={currentUser}
      />
    </div>
  );
}
