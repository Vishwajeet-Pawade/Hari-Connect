import React, { useState, useEffect } from 'react';
import {
  ArrowLeft, ShieldAlert, AlertTriangle, Lock, Calendar, FileText, User,
  MapPin, ExternalLink, Building2, Layers, ChevronDown, MessageSquare,
  Camera, Bell, Clock, CheckCircle, UserCheck, Eye, RotateCcw, RefreshCw
} from 'lucide-react';
import {
  fetchInfoRequests, createInfoRequest, addTimelineMilestone, updateGrievanceStatus
} from '../../api';
import { resolveLocationName } from '../../utils/locationResolver';
import { useUi } from '../../context/UiContext';
import ComplaintTimeline from '../ComplaintTimeline';
import ComplaintReceiptModal from '../ComplaintReceiptModal';
import EvidenceCard from '../EvidenceCard';
import EscalationTimelineCard from '../EscalationTimelineCard';
import InterDeptCustodyCard from '../InterDeptCustodyCard';
import UnmaskQuorumCard from '../UnmaskQuorumCard';
import StatusBadge from '../StatusBadge';
import ProgressStepper from '../ProgressStepper';
import {
  LANG_CONFIG, detectLang, isTicketResolved,
  LangTag, PriorityTag, StatusTag, SlaTag,
  SectionPanel, MetaField, ErrorState, LoadingState
} from './OfficerUi';
import { getDepartmentName, getDeadlinePhrase, getFormattedDueDate } from '../../ui2/ui2Helpers';

export default function ComplaintDetailsView({
  ticket,
  departments = [],
  currentUser = null,
  detailLoading = false,
  detailError = null,
  onRetry,
  onBack,
  onViewLocation,
  onResolve,
  onReassign,
  onAudit,
  onConfirmGroup,
  onStatusChange,
  onReleaseSpam,
  onRejectSpam,
  onAddNote,
  onInspectCluster,
  isSupervisor = false,
}) {
  const { lang: uiLang, t, notify, confirmAction } = useUi();
  const cd = ({
    mr: {
      unableOpen: 'तक्रारीचा तपशील उघडता आला नाही',
      loadingDossier: 'तक्रारीचा संपूर्ण तपशील लोड होत आहे...',
      sensitiveTitle: 'संवेदनशील प्रकरण — मानवी निर्णय आवश्यक.',
      sensitiveDesc: 'गोपनीयता सुरक्षा लागू आहे. नागरिकाची ओळख, संपर्क, नेमके ठिकाण, GPS आणि फोटो लपवलेले आहेत.',
      syncing: 'ताजी माहिती लोड होत आहे...',
      protectedBadge: 'संरक्षित',
      submittedOn: 'नोंदणी:',
      acceptInProgress: 'स्वीकारा व काम सुरू करा',
      confirmDupGroup: 'दुबार गट निश्चित करा',
      releaseSpam: 'स्पॅममधून मुक्त करा',
      rejectSpam: 'स्पॅम म्हणून नाकारा',
      askCitizenTitle: 'नागरिकांकडे अधिक माहिती मागा',
      close: 'बंद करा',
      reqTypeLbl: 'विनंती प्रकार',
      msgCitizenLbl: 'नागरिकांना संदेश',
      sendReqBtn: 'माहिती विनंती पाठवा',
      sending: 'पाठवत आहे...',
      citizenInfoTitle: 'नागरिकाची माहिती',
      citizenNameLbl: 'नागरिकाचे नाव',
      contactLbl: 'संपर्क क्रमांक',
      jurisdictionLbl: 'कार्यक्षेत्र',
      repeatStarsLbl: 'पुनरावृत्ती प्राधान्य तारे',
      assignedDeptLbl: 'नेमलेला विभाग',
      assignedOfficerLbl: 'नेमलेला अधिकारी',
      catSubLbl: 'प्रवर्ग व उपप्रवर्ग',
      clusterLbl: 'घटना गट',
      standalone: 'स्वतंत्र तक्रार',
      addrLbl: 'पत्ता / परिसर',
      resolvedLocLbl: 'ओळखलेले ठिकाण',
      gpsLbl: 'GPS निर्देशांक (WGS84)',
      openMapBtn: 'नकाशा पहा',
      slaTargetLbl: 'SLA अंतिम मुदत',
      slaTierLbl: 'स्थिती / धोका स्तर',
      infoReqTitle: 'नागरिक माहिती विनंत्या',
      awaitingCitizen: 'नागरिक उत्तराची प्रतीक्षा',
      engDirect: 'मूळ तक्रार थेट इंग्रजीमध्ये नोंदवली आहे (भाषांतर केलेले नाही).',
      aiGenBadge: 'AI-अनुवादित',
      engTransUnavail: 'इंग्रजी भाषांतर उपलब्ध नाही.',
      citizenReasonLbl: 'नागरिकाचे कारण:',
      attachedPhotoLbl: 'नागरिकाने जोडलेला पुरावा फोटो',
      loadingInfoReq: 'माहिती विनंत्या लोड होत आहेत...',
      broadTalukaOpt: 'तालुका / परिसर मजकूर',
      landmarkOpt: 'रस्ता / खूण मजकूर',
      moreDetailsOpt: 'अधिक सविस्तर माहिती',
      gpsOpt: 'GPS स्थान निर्देशांक',
      photoOpt: 'जागेचा फोटो (कमाल 6 MB)',
    },
    hi: {
      unableOpen: 'शिकायत का विवरण नहीं खुल सका',
      loadingDossier: 'शिकायत का पूरा विवरण लोड हो रहा है...',
      sensitiveTitle: 'संवेदनशील मामला — मानवीय निर्णय आवश्यक।',
      sensitiveDesc: 'गोपनीयता सुरक्षा सक्रिय है। नागरिक की पहचान, संपर्क, सटीक स्थान, GPS और फ़ोटो सुरक्षित हैं।',
      syncing: 'नवीनतम विवरण सिंक हो रहा है...',
      protectedBadge: 'गोपनीय',
      submittedOn: 'दर्ज:',
      acceptInProgress: 'स्वीकारें और प्रगति पर चिह्नित करें',
      confirmDupGroup: 'डुप्लिकेट समूह पक्का करें',
      releaseSpam: 'स्पैम रोक हटाएँ',
      rejectSpam: 'स्पैम के रूप में अस्वीकार करें',
      askCitizenTitle: 'नागरिक से अधिक जानकारी माँगें',
      close: 'बंद करें',
      reqTypeLbl: 'अनुरोध प्रकार',
      msgCitizenLbl: 'नागरिक को संदेश',
      sendReqBtn: 'जानकारी अनुरोध भेजें',
      sending: 'भेजा जा रहा है...',
      citizenInfoTitle: 'नागरिक जानकारी',
      citizenNameLbl: 'नागरिक का नाम',
      contactLbl: 'संपर्क',
      jurisdictionLbl: 'कार्यक्षेत्र',
      repeatStarsLbl: 'पुनरावृत्ति प्राथमिकता सितारे',
      assignedDeptLbl: 'आवंटित विभाग',
      assignedOfficerLbl: 'आवंटित अधिकारी',
      catSubLbl: 'श्रेणी व उप-श्रेणी',
      clusterLbl: 'घटना समूह',
      standalone: 'एकल शिकायत',
      addrLbl: 'पता / इलाका',
      resolvedLocLbl: 'पहचाना गया स्थान',
      gpsLbl: 'GPS निर्देशांक (WGS84)',
      openMapBtn: 'मानचित्र देखें',
      slaTargetLbl: 'SLA लक्ष्य तिथि',
      slaTierLbl: 'अतिदेय / जोखिम स्तर',
      infoReqTitle: 'नागरिक जानकारी अनुरोध',
      awaitingCitizen: 'नागरिक उत्तर प्रतीक्षारत',
      engDirect: 'सीधे अंग्रेज़ी में दर्ज की गई (कोई मशीनी अनुवाद नहीं)।',
      aiGenBadge: 'AI-अनुवादित',
      engTransUnavail: 'अंग्रेज़ी अनुवाद उपलब्ध नहीं है।',
      citizenReasonLbl: 'नागरिक कारण:',
      attachedPhotoLbl: 'नागरिक द्वारा संलग्न प्रमाण फ़ोटो',
      loadingInfoReq: 'जानकारी अनुरोध लोड हो रहे हैं...',
      broadTalukaOpt: 'तालुका / क्षेत्र पाठ',
      landmarkOpt: 'सड़क / पहचान चिह्न पाठ',
      moreDetailsOpt: 'अधिक विवरण',
      gpsOpt: 'GPS निर्देशांक',
      photoOpt: 'स्थल फ़ोटो (अधिकतम 6 MB)',
    },
    en: {
      unableOpen: 'Unable to Open Grievance Details',
      loadingDossier: 'Loading complete case dossier...',
      sensitiveTitle: 'Sensitive Case — Human Decision Required.',
      sensitiveDesc: 'Privacy safeguards are active. Citizen identity, contact details, exact locality, GPS, and evidence photos remain masked.',
      syncing: 'Syncing latest case record...',
      protectedBadge: 'Protected',
      submittedOn: 'Submitted',
      acceptInProgress: 'Accept & Mark In Progress',
      confirmDupGroup: 'Confirm Duplicate Group',
      releaseSpam: 'Release Spam',
      rejectSpam: 'Reject Spam',
      askCitizenTitle: 'Ask Citizen for More Information',
      close: 'Close',
      reqTypeLbl: 'Request Type',
      msgCitizenLbl: 'Message to Citizen',
      sendReqBtn: 'Send Information Request',
      sending: 'Sending...',
      citizenInfoTitle: 'Citizen Information',
      citizenNameLbl: 'Citizen Name',
      contactLbl: 'Authorized Contact',
      jurisdictionLbl: 'Jurisdiction',
      repeatStarsLbl: 'Repeat Urgency Indicator',
      assignedDeptLbl: 'Assigned Department',
      assignedOfficerLbl: 'Assigned Officer',
      catSubLbl: 'Category & Subcategory',
      clusterLbl: 'Incident Cluster',
      standalone: 'Standalone incident',
      addrLbl: 'Address / Locality',
      resolvedLocLbl: 'Resolved Site Reference',
      gpsLbl: 'GPS Coordinates (WGS84)',
      openMapBtn: 'Open Map Preview',
      slaTargetLbl: 'SLA Target Deadline',
      slaTierLbl: 'Overdue / Risk Tier',
      infoReqTitle: 'Citizen Information Requests',
      awaitingCitizen: 'Awaiting citizen response',
      engDirect: 'Submitted directly in English (no machine translation applied).',
      aiGenBadge: 'AI-GENERATED',
      engTransUnavail: 'English translation unavailable.',
      citizenReasonLbl: 'Citizen Reason:',
      attachedPhotoLbl: 'Attached Citizen Photo Evidence',
      loadingInfoReq: 'Loading information requests...',
      broadTalukaOpt: 'Broad Taluka / Area Text',
      landmarkOpt: 'Street / Landmark Text',
      moreDetailsOpt: 'More Incident Details',
      gpsOpt: 'GPS Coordinates',
      photoOpt: 'Site Photo (max 6 MB)',
    },
  })[uiLang] || {};

  const [showReceiptModal, setShowReceiptModal] = useState(false);
  const [showAiEvidence, setShowAiEvidence] = useState(false);
  const [addingNote, setAddingNote] = useState(false);
  const [reopening, setReopening] = useState(false);
  const [photoPreviewOpen, setPhotoPreviewOpen] = useState(false);

  const [infoRequests, setInfoRequests] = useState([]);
  const [infoLoading, setInfoLoading] = useState(false);
  const [showInfoReqForm, setShowInfoReqForm] = useState(false);
  const [infoReqType, setInfoReqType] = useState('LOCATION_TEXT');
  const [infoReqNote, setInfoReqNote] = useState('');
  const [infoReqError, setInfoReqError] = useState('');
  const [infoReqSubmitting, setInfoReqSubmitting] = useState(false);

  const loadInfoRequests = async (gid) => {
    if (!gid) return;
    setInfoLoading(true);
    try {
      const list = await fetchInfoRequests(gid);
      setInfoRequests(Array.isArray(list) ? list : []);
    } catch {
      setInfoRequests([]);
    } finally {
      setInfoLoading(false);
    }
  };

  useEffect(() => {
    if (ticket?.grievance_id) {
      loadInfoRequests(ticket.grievance_id);
    } else {
      setInfoRequests([]);
    }
  }, [ticket?.grievance_id]);

  if (detailError && !ticket) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="min-h-[44px] px-4 py-2 text-sm font-semibold bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md inline-flex items-center gap-2 cursor-pointer"
        >
          <ArrowLeft size={16} /> {t('backToQueue')}
        </button>
        <ErrorState
          title={cd.unableOpen}
          message={detailError}
          onRetry={onRetry}
        />
      </div>
    );
  }

  if (!ticket) {
    return <LoadingState message={cd.loadingDossier} />;
  }

  const isSensitive = Boolean(
    ticket.sensitive || ticket.identity_hiding || ticket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED'
  );
  const isProtected = Boolean(ticket.sensitive || ticket.identity_hiding);
  const resolved = isTicketResolved(ticket);
  const isRejectedSpam = String(ticket.status || '').toLowerCase().startsWith('rejected');
  const isSpamHold = ticket.status === 'Flagged - Spam Review' || Boolean(ticket.spam_flagged);
  const openInfoCount = infoRequests.filter((r) => r.status === 'OPEN').length || (ticket.open_info_requests_count || 0);

  const origText = (ticket.original_text || ticket.original_complaint_text || '').trim();
  const engText = (ticket.complaint_text || '').trim();
  const rawLang = (ticket.detected_language || ticket.original_language || ticket.language || '').toLowerCase();
  const lang = ['mr', 'hi', 'en'].includes(rawLang) ? rawLang : detectLang(origText || engText);
  const cfg = LANG_CONFIG[lang] || LANG_CONFIG.en;

  const hasDevanagariOrig = /[\u0900-\u097F]/.test(origText);
  const hasDevanagariEng = /[\u0900-\u097F]/.test(engText);
  const isEnglishOriginal = lang === 'en' && !hasDevanagariOrig;
  const originalSubmission = origText || engText || 'No complaint text recorded.';
  const hasValidTranslation = Boolean(engText && !hasDevanagariEng && engText !== origText);

  const deptDisplay = getDepartmentName(ticket, departments, 'Unassigned Department');

  const assignedOfficerDisplay = (() => {
    if (currentUser?.role === 'officer' && currentUser?.department_id === ticket.department_id && currentUser?.name) {
      return `${currentUser.name} (@${currentUser.username})`;
    }
    if (ticket.resolution_actor && ticket.resolution_actor !== 'SYSTEM') {
      return ticket.resolution_actor;
    }
    return `Department Desk (${deptDisplay})`;
  })();

  const citizenDisplayName = isProtected
    ? '[ANONYMOUS_CITIZEN]'
    : (ticket.citizen_name || `Citizen (${ticket.grievance_id?.slice(-4) || 'DEMO'})`);
  const citizenContactDisplay = isProtected
    ? '[CONFIDENTIAL_PROTECTED]'
    : (ticket.citizen_contact || 'Not provided');

  const hasCoords = !isProtected && Boolean(
    ticket.gps_latitude && ticket.gps_longitude &&
    !Number.isNaN(Number(ticket.gps_latitude)) && !Number.isNaN(Number(ticket.gps_longitude)) &&
    Number(ticket.gps_latitude) !== 0 && Number(ticket.gps_longitude) !== 0
  );
  const lat = hasCoords ? Number(ticket.gps_latitude) : null;
  const lng = hasCoords ? Number(ticket.gps_longitude) : null;

  const addressDisplay = isProtected
    ? '[REDACTED_LOCALITY]'
    : (ticket.broad_location_locality || 'Not specified');
  const jurisdictionDisplay = [
    ticket.district ? `${ticket.district} District` : null,
    ticket.broad_location_taluka ? `${ticket.broad_location_taluka} Taluka` : null,
  ].filter(Boolean).join(' · ') || 'Nanded District';

  const resolvedLocationLabel = isProtected ? 'Protected Jurisdiction' : resolveLocationName(ticket);
  const googleMapsUrl = hasCoords
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${lat},${lng}`)}`
    : null;

  const confidenceNum = ticket.ai_confidence !== null && ticket.ai_confidence !== undefined
    ? Math.round(Number(ticket.ai_confidence) * 100)
    : null;
  const confidencePct = confidenceNum !== null ? `${confidenceNum}%` : 'Not scored';
  const repeatStars = Math.max(1, Math.min(5, Number(ticket.stars) || 1));

  const handleSubmitInfoRequest = async (e) => {
    e.preventDefault();
    setInfoReqError('');
    setInfoReqSubmitting(true);
    try {
      await createInfoRequest(ticket.grievance_id, {
        type: infoReqType,
        note: infoReqNote.trim() || undefined,
      });
      setInfoReqNote('');
      setShowInfoReqForm(false);
      await loadInfoRequests(ticket.grievance_id);
      notify({ type: 'success', message: `Information request sent to citizen for ${ticket.grievance_id}.` });
      if (onRetry) onRetry();
    } catch (err) {
      setInfoReqError(err?.message || 'Failed to send information request.');
    } finally {
      setInfoReqSubmitting(false);
    }
  };

  const handleInternalAddNote = async () => {
    const res = await confirmAction({
      title: `Add Progress Note · ${ticket.grievance_id}`,
      message: 'This update note will be appended to the official timeline and shared with the citizen.',
      confirmLabel: 'Save Update Note',
      tone: 'primary',
      requireReason: true,
      reasonLabel: 'Officer Field / Inspection Note',
      reasonPlaceholder: 'Record inspection observation, crew dispatch, or next milestone...',
    });
    if (!res?.confirmed) return;
    setAddingNote(true);
    try {
      await addTimelineMilestone(ticket.grievance_id, {
        stage_name: 'Officer Progress Update',
        new_status: ticket.status || 'In Progress',
        description: res.reason,
        remarks: res.reason,
        is_public: true,
      });
      notify({ type: 'success', message: `Update note saved to ${ticket.grievance_id}.` });
      if (onAddNote) onAddNote(ticket);
      if (onRetry) onRetry();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to add update note.' });
    } finally {
      setAddingNote(false);
    }
  };

  const handleInternalReopen = async () => {
    const res = await confirmAction({
      title: `Reopen Complaint · ${ticket.grievance_id}`,
      message: 'Reopening returns this case to active officer review and assigns a fresh SLA deadline.',
      confirmLabel: 'Reopen Case',
      tone: 'danger',
      requireReason: true,
      reasonLabel: 'Reason for reopening',
      reasonPlaceholder: 'e.g., Issue recurred on site inspection or incomplete repair verification...',
    });
    if (!res?.confirmed) return;
    setReopening(true);
    try {
      await updateGrievanceStatus(ticket.grievance_id, {
        status: 'Reopened',
        actor: 'HUMAN_OFFICER',
        dispute_reason: res.reason,
      });
      notify({ type: 'success', message: `${ticket.grievance_id} reopened for review.` });
      if (onRetry) onRetry();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to reopen complaint.' });
    } finally {
      setReopening(false);
    }
  };

  return (
    <div className="space-y-5 pb-24 lg:pb-8">
      {/* ── A. COMPACT PAGE HEADER ─────────────────────────────────────────── */}
      <div className="bg-white border border-slate-200 rounded-lg shadow-2xs overflow-hidden">
        {isSensitive && (
          <div className="px-5 py-3 bg-amber-50 border-b border-amber-200 text-amber-950 text-xs sm:text-sm flex items-start gap-2.5">
            <ShieldAlert size={18} className="text-amber-700 flex-shrink-0 mt-0.5" />
            <div>
              <span className="font-bold">{cd.sensitiveTitle}</span>{' '}
              <span className="text-amber-900">
                {cd.sensitiveDesc}
              </span>
            </div>
          </div>
        )}

        {detailError && (
          <div className="px-5 py-2.5 bg-rose-50 border-b border-rose-200 text-rose-900 text-xs flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-semibold">
              <AlertTriangle size={14} className="text-rose-700 flex-shrink-0" />
              Live refresh notice: {detailError}
            </span>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="min-h-[44px] px-3 py-2 bg-white border border-rose-300 rounded font-semibold hover:bg-rose-100 cursor-pointer"
              >
                Retry
              </button>
            )}
          </div>
        )}

        {detailLoading && (
          <div className="px-5 py-1.5 bg-blue-50 border-b border-blue-200 text-blue-900 text-xs flex items-center gap-2 font-medium">
            <RefreshCw size={13} className="animate-spin" />
            <span>{cd.syncing}</span>
          </div>
        )}

        <div className="px-5 py-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start sm:items-center gap-3.5 min-w-0">
            <button
              type="button"
              onClick={onBack}
              className="min-h-[44px] min-w-[44px] px-3 inline-flex items-center justify-center gap-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 text-slate-900 text-xs font-semibold transition cursor-pointer flex-shrink-0"
              aria-label="Back to complaints queue"
            >
              <ArrowLeft size={16} />
              <span className="hidden sm:inline">{t('back')}</span>
            </button>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-lg sm:text-xl font-bold text-slate-950 tracking-tight">
                  {ticket.grievance_id}
                </h1>
                <LangTag lang={lang} />
                {isProtected && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-300 text-xs font-bold">
                    <Lock size={12} /> {cd.protectedBadge}
                  </span>
                )}
              </div>
              <div className="mt-1 text-xs sm:text-sm text-slate-700 flex flex-wrap items-center gap-x-3 gap-y-1 officer-tabular">
                <span className="inline-flex items-center gap-1.5">
                  <Calendar size={14} className="text-slate-600" />
                  {cd.submittedOn} {ticket.submission_date || 'N/A'}
                </span>
                <span className="text-slate-300 hidden sm:inline">|</span>
                <span className="font-semibold text-slate-800">{deptDisplay}</span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
            <StatusTag status={ticket.status} />
            <PriorityTag priority={ticket.priority} />
            {onResolve && !resolved && (
              <button
                type="button"
                onClick={() => onResolve(ticket)}
                className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-md text-xs sm:text-sm font-semibold transition cursor-pointer"
              >
                <CheckCircle size={15} />
                <span>{t('markAsFixed')}</span>
              </button>
            )}
            {!isSupervisor && (
              <button
                type="button"
                onClick={() => setShowReceiptModal(true)}
                className="min-h-[44px] inline-flex items-center gap-1.5 px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs sm:text-sm font-semibold transition cursor-pointer"
              >
                <FileText size={15} />
                <span>{t('receiptQr')}</span>
              </button>
            )}
          </div>
        </div>
      </div>

      <ProgressStepper ticket={ticket} />

      {/* ── MAIN TWO-COLUMN ENTERPRISE CASE LAYOUT ─────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* ── LEFT COLUMN (8 COLS): COMPLAINT, LOCATION, AI EVIDENCE, TIMELINE ─ */}
        <div className="lg:col-span-8 space-y-5 min-w-0">
          {/* C. COMPLAINT INFORMATION */}
          <SectionPanel
            title={t('complaintInfoHeading')}
            subtitle={`${ticket.category || 'Civic Grievance'}${ticket.subcategory ? ` → ${ticket.subcategory}` : ''} · Submitted ${ticket.submission_date || ''}`}
            icon={MessageSquare}
            headerRight={<LangTag lang={lang} />}
          >
            <div className="space-y-4">
              {/* Verbatim Original Complaint */}
              <div className="bg-slate-50 border border-slate-200 border-l-[3px] border-l-blue-700 rounded-md p-4">
                <div className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-2">
                  <span>{t('originalTextLabel')}</span>
                  <span className="text-slate-400">|</span>
                  <span className="text-blue-800">{cfg.full.toUpperCase()} ({cfg.label})</span>
                </div>
                <p
                  className="mt-2 text-base leading-[1.65] text-slate-950 font-medium whitespace-pre-wrap"
                  style={{ fontFamily: "'Noto Sans Devanagari', 'Nirmala UI', 'Mangal', system-ui, sans-serif" }}
                >
                  {originalSubmission}
                </p>
              </div>

              {/* Distinct English Translation */}
              {isEnglishOriginal ? (
                <div className="px-3.5 py-2.5 bg-white border border-slate-200 rounded-md text-xs text-slate-700 flex items-center gap-2">
                  <span className="font-bold uppercase tracking-wider text-slate-700">{t('englishTranslationLabel')}</span>
                  <span className="text-slate-400">|</span>
                  <span>{cd.engDirect}</span>
                </div>
              ) : (
                <div className="bg-white border border-slate-200 rounded-md p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      {t('englishTranslationLabel')}
                    </span>
                    {hasValidTranslation && (
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-300 text-[11px] font-bold">
                        {cd.aiGenBadge}
                      </span>
                    )}
                  </div>
                  {hasValidTranslation ? (
                    <p className="mt-2 text-[15px] leading-[1.6] text-slate-900 whitespace-pre-wrap">
                      {engText}
                    </p>
                  ) : (
                    <p className="mt-2 text-sm italic text-slate-600">
                      {cd.engTransUnavail}
                    </p>
                  )}
                </div>
              )}

              {/* Metadata strip inside Complaint Record */}
              <dl className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-3 border-t border-slate-200">
                <MetaField label="Category" value={ticket.category || 'General'} />
                <MetaField label="Subcategory" value={ticket.subcategory || 'Standard'} />
                <MetaField label="Submission Timestamp" value={ticket.submission_date || 'N/A'} mono />
              </dl>

              {/* Citizen Dispute Notice */}
              {ticket.dispute_count > 0 && (
                <div className="bg-rose-50 border border-rose-200 rounded-md p-4 text-sm text-rose-950">
                  <div className="font-bold text-rose-900 text-xs uppercase tracking-wider flex items-center gap-1.5">
                    <AlertTriangle size={14} /> Reopened Under Citizen Dispute ({ticket.dispute_count} time(s))
                  </div>
                  {ticket.dispute_reason && (
                    <p className="mt-1.5 text-sm text-rose-900 leading-relaxed">
                      <strong>{cd.citizenReasonLbl}</strong> "{ticket.dispute_reason}"
                    </p>
                  )}
                </div>
              )}

              {/* Latest Citizen Update Activity */}
              {ticket.latest_citizen_update_summary && (
                <div className="bg-blue-50/70 border border-blue-200 rounded-md p-3.5 text-sm text-slate-950 flex items-start gap-2.5">
                  <Bell size={16} className="text-blue-700 flex-shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-bold text-blue-950">
                      Latest Citizen Update {ticket.latest_citizen_update_at ? `· ${ticket.latest_citizen_update_at}` : ''}
                    </div>
                    <p className="text-sm text-slate-900 mt-0.5">{ticket.latest_citizen_update_summary}</p>
                  </div>
                </div>
              )}

              {/* Resolution Note */}
              {ticket.resolution_text && (
                <div className="bg-emerald-50/70 border border-emerald-200 rounded-md p-3.5 text-sm text-slate-950">
                  <div className="text-xs font-bold uppercase tracking-wider text-emerald-900">
                    Recorded Resolution Note ({ticket.resolution_actor || 'OFFICER'})
                  </div>
                  <p className="mt-1 text-sm text-slate-900 leading-relaxed">{ticket.resolution_text}</p>
                </div>
              )}

              {/* Attached Evidence Photo */}
              {!isProtected && ticket.photo_url && (
                <div className="pt-2 border-t border-slate-200">
                  <div className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5 mb-2">
                    <Camera size={14} className="text-slate-700" />
                    <span>{cd.attachedPhotoLbl}</span>
                  </div>
                  <div className="inline-block border border-slate-200 rounded-md p-2 bg-slate-50">
                    <img
                      src={ticket.photo_url}
                      alt="Citizen uploaded evidence"
                      onClick={() => setPhotoPreviewOpen(true)}
                      className="max-h-64 rounded object-contain cursor-zoom-in"
                    />
                  </div>
                </div>
              )}
            </div>
          </SectionPanel>

          {/* D. LOCATION INFORMATION */}
          <SectionPanel
            title={t('locationInfoHeading')}
            subtitle={isProtected ? 'Exact locality and GPS masked for citizen safety' : 'Reported administrative unit & spatial verification'}
            icon={MapPin}
            headerRight={
              !isProtected && (
                <div className="flex flex-wrap items-center gap-2">
                  {hasCoords && onViewLocation && (
                    <button
                      type="button"
                      onClick={() => onViewLocation(ticket)}
                      className="min-h-[44px] px-3 py-1.5 bg-white hover:bg-slate-50 text-blue-800 border border-slate-300 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <MapPin size={14} className="text-rose-600" />
                      <span>{cd.openMapBtn}</span>
                    </button>
                  )}
                  {googleMapsUrl && (
                    <a
                      href={googleMapsUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="min-h-[44px] px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-semibold inline-flex items-center gap-1.5"
                    >
                      <ExternalLink size={13} />
                      <span>Google Maps</span>
                    </a>
                  )}
                </div>
              )
            }
          >
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <MetaField label={cd.addrLbl} value={addressDisplay} />
              <MetaField label={cd.jurisdictionLbl} value={jurisdictionDisplay} />
              <MetaField
                label={cd.resolvedLocLbl}
                value={resolvedLocationLabel}
              />
              <MetaField
                label={cd.gpsLbl}
                mono
                value={
                  isProtected
                    ? '[REDACTED_FOR_PRIVACY]'
                    : hasCoords
                      ? `${lat.toFixed(5)}° N, ${lng.toFixed(5)}° E`
                      : 'Not captured on submission'
                }
              />
            </dl>
          </SectionPanel>

          {/* F. AI ASSESSMENT & EVIDENCE (Distinct from verified facts, collapsed by default) */}
          <div className="bg-white border border-slate-200 rounded-lg shadow-2xs overflow-hidden">
            <button
              type="button"
              aria-expanded={showAiEvidence}
              onClick={() => setShowAiEvidence((v) => !v)}
              className="w-full min-h-[56px] px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-left hover:bg-slate-50 transition cursor-pointer"
            >
              <div className="flex items-start sm:items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-md bg-blue-50 border border-blue-200 text-blue-700 flex items-center justify-center flex-shrink-0">
                  <Building2 size={16} />
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-slate-900">{t('aiEvidenceHeading')}</span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-300 text-[11px] font-bold">
                      AI ADVISORY
                    </span>
                  </div>
                  <div className="text-xs text-slate-600 mt-0.5 flex flex-wrap items-center gap-2 officer-tabular">
                    <span>{uiLang === 'mr' ? 'वर्गीकरण:' : uiLang === 'hi' ? 'श्रेणी:' : 'Classification:'} {ticket.category || (uiLang === 'mr' ? 'अवर्गीकृत' : uiLang === 'hi' ? 'अवर्गीकृत' : 'Unclassified')}</span>
                    <span>·</span>
                    <span>{uiLang === 'mr' ? 'मॉडेल विश्वास:' : uiLang === 'hi' ? 'मॉडल विश्वास:' : 'Model Confidence:'} {confidencePct}</span>
                    <span>·</span>
                    <span>{uiLang === 'mr' ? 'रूटिंग:' : uiLang === 'hi' ? 'रूटिंग:' : 'Routing:'}</span>
                    <StatusBadge variant={ticket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' ? 'human_review' : 'auto_routed'} />
                  </div>
                </div>
              </div>

              <span className="inline-flex items-center gap-1 text-xs font-bold text-blue-800 flex-shrink-0">
                <span>{showAiEvidence ? t('hideAiEvidence') : t('inspectAiEvidence')}</span>
                <ChevronDown size={15} className={`transition-transform ${showAiEvidence ? 'rotate-180' : ''}`} />
              </span>
            </button>

            {showAiEvidence && (
              <div className="p-5 border-t border-slate-200 bg-slate-50/60 space-y-4">
                <div className="px-3.5 py-2.5 bg-amber-50 border border-amber-200 rounded-md text-xs text-amber-950 font-medium flex items-center gap-2">
                  <AlertTriangle size={14} className="text-amber-700 flex-shrink-0" />
                  <span>{t('aiAdvisoryNotice')}</span>
                </div>

                <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-white border border-slate-200 rounded-md p-4">
                  <MetaField label="AI Classification" value={`${ticket.category || 'Unknown'}${ticket.subcategory ? ` → ${ticket.subcategory}` : ''}`} />
                  <MetaField label="Routing Recommendation" value={deptDisplay} />
                  <MetaField label="Suggestion Confidence (Advisory)" value={confidencePct} mono />
                  <MetaField label="Review Decision" value={ticket.policy_gate_status || 'AUTO_ROUTED'} mono />
                  <MetaField
                    label={uiLang === 'mr' ? 'धोरण आवृत्ती / पुरावा' : uiLang === 'hi' ? 'नीति संस्करण / साक्ष्य' : 'Policy Version / Evidence'}
                    value={`${ticket.policy_version || 'V1'} · ${ticket.evidence_mode || 'standard'} · ${ticket.escalation_hours || '24|12'}h`}
                    mono
                  />
                  {ticket.answers_json && (
                    <MetaField
                      span2
                      label={uiLang === 'mr' ? 'नागरिकांची अतिरिक्त उत्तरे' : uiLang === 'hi' ? 'नागरिक फ़ील्ड उत्तर' : 'Policy Field Answers'}
                      value={ticket.answers_json}
                      mono
                    />
                  )}
                  {ticket.policy_gate_reason && (
                    <MetaField
                      span2
                      label="Routing & Review Reason"
                      value={ticket.policy_gate_reason}
                      valueClassName="font-normal leading-relaxed"
                    />
                  )}
                  {ticket.sla_premortem_explanation && (
                    <MetaField
                      span2
                      label="Early Deadline Risk Estimate"
                      value={ticket.sla_premortem_explanation}
                      valueClassName="font-normal leading-relaxed"
                    />
                  )}
                </dl>

                {!isSupervisor && <EvidenceCard grievanceId={ticket.grievance_id} />}
              </div>
            )}
          </div>

          {/* G. SLA & COMPLAINT TIMELINE */}
          <SectionPanel
            title={t('slaTimelineHeading')}
            subtitle="Target completion schedule, citizen information requests, and audit-grade lifecycle history"
            icon={Clock}
            headerRight={<SlaTag ticket={ticket} />}
          >
            <div className="space-y-5">
              {/* SLA Summary Grid */}
              <div className="bg-slate-50 border border-slate-200 rounded-md p-4">
                <dl className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <MetaField
                    label={cd.slaTargetLbl}
                    value={
                      ticket.original_sla_due_date && ticket.sla_due_date && ticket.original_sla_due_date !== ticket.sla_due_date
                        ? `${getDeadlinePhrase(ticket, uiLang)} (${getFormattedDueDate(ticket)}) · Original: ${String(ticket.original_sla_due_date).slice(0, 10)}`
                        : (getFormattedDueDate(ticket)
                            ? `${getDeadlinePhrase(ticket, uiLang)} (${getFormattedDueDate(ticket)})`
                            : getDeadlinePhrase(ticket, uiLang))
                    }
                  />
                  <MetaField
                    label={cd.slaTierLbl}
                    value={
                      ticket.is_overdue
                        ? 'OVERDUE'
                        : `${ticket.sla_alert_tier || 'NORMAL'}${ticket.sla_risk_score !== null && ticket.sla_risk_score !== undefined ? ` (${Math.round(Number(ticket.sla_risk_score) * 100)}%)` : ''}`
                    }
                    valueClassName={
                      ticket.is_overdue || ticket.sla_alert_tier === 'RED'
                        ? 'text-rose-800'
                        : ticket.sla_alert_tier === 'ORANGE'
                          ? 'text-amber-800'
                          : 'text-slate-900'
                    }
                  />
                  <MetaField
                    label="SLA Historical Benchmark"
                    value={
                      ticket.sla_sample_size
                        ? `${ticket.sla_breach_count ?? 0}/${ticket.sla_sample_size} breached (${ticket.sla_fallback_level || 'model'})`
                        : `${ticket.sla_days || 7}-day baseline window`
                    }
                  />
                </dl>
              </div>

              <InterDeptCustodyCard
                grievanceId={ticket.grievance_id}
                currentUser={currentUser}
                mode="officer"
                refreshKey={`${ticket.status || ''}|${ticket.department_id || ''}|${ticket.sla_due_date || ''}`}
                onUpdated={() => {
                  if (onRetry) onRetry();
                }}
              />

              <EscalationTimelineCard
                grievanceId={ticket.grievance_id}
                refreshKey={`${ticket.dispute_count || 0}|${ticket.escalation_level || ''}|${ticket.level_due_at || ''}|${ticket.sla_due_date || ''}|${ticket.policy_version || ''}`}
              />

              <UnmaskQuorumCard
                grievanceId={ticket.grievance_id}
                isProtected={Boolean(ticket.sensitive || ticket.identity_hiding)}
              />

              {/* Open / Historical Information Requests */}
              {(infoLoading || infoRequests.length > 0 || openInfoCount > 0) && (
                <div className="bg-amber-50/60 border border-amber-200 rounded-md p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-amber-950 flex items-center gap-1.5">
                      <MessageSquare size={14} className="text-amber-700" />
                      <span>{cd.infoReqTitle} ({infoRequests.filter((r) => r.status === 'OPEN').length})</span>
                    </h3>
                    {openInfoCount > 0 && (
                      <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-950 border border-amber-300 text-xs font-semibold">
                        {cd.awaitingCitizen}
                      </span>
                    )}
                  </div>
                  {infoLoading ? (
                    <p className="text-xs text-slate-600">{cd.loadingInfoReq}</p>
                  ) : (
                    <div className="space-y-2">
                      {infoRequests.map((req) => (
                        <div key={req.id} className="bg-white border border-slate-200 rounded-md p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                          <div>
                            <span className="font-mono font-bold text-slate-900 mr-2">{req.type}</span>
                            <span className="text-slate-800">{req.note}</span>
                            <div className="text-[11px] text-slate-600 mt-1 officer-tabular">
                              Requested by {req.requested_by} · {req.created_at}
                              {req.answered_at ? ` · Updated: ${req.answered_at}` : ''}
                            </div>
                          </div>
                          <span className={`px-2 py-0.5 rounded font-bold text-[11px] border ${
                            req.status === 'OPEN'
                              ? 'bg-amber-50 text-amber-900 border-amber-300'
                              : req.status === 'ANSWERED'
                                ? 'bg-emerald-50 text-emerald-900 border-emerald-300'
                                : 'bg-slate-100 text-slate-800 border-slate-300'
                          }`}>
                            {req.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Chronological Lifecycle Timeline */}
              {!isSupervisor && (
                <ComplaintTimeline
                  grievanceId={ticket.grievance_id}
                  role="officer"
                  variant="officer"
                  currentStatus={ticket.status || ''}
                  onMilestoneAdded={onRetry}
                />
              )}
            </div>
          </SectionPanel>
        </div>

        {/* ── RIGHT RAIL (4 COLS): ACTIONS, CITIZEN INFO, ASSIGNMENT ────────── */}
        <aside className="lg:col-span-4 space-y-5 lg:sticky lg:top-20">
          {/* H. OFFICER ACTIONS */}
          <SectionPanel
            title={t('officerActionsHeading')}
            subtitle={isSensitive ? 'Mandatory human verification active' : 'Case workflow & citizen outreach'}
            icon={CheckCircle}
          >
            <div className="space-y-2.5">
              {/* Primary Resolution / Progress / Reopen Actions */}
              {onResolve && !resolved && (
                <button
                  type="button"
                  onClick={() => onResolve(ticket)}
                  className="w-full min-h-[44px] px-4 py-2.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-md text-sm font-semibold flex items-center justify-center gap-2 transition cursor-pointer"
                >
                  <CheckCircle size={16} />
                  <span>{t('markAsFixed')}</span>
                </button>
              )}

              {onStatusChange && ticket.status !== 'In Progress' && !resolved && (
                <button
                  type="button"
                  onClick={() => onStatusChange(ticket, 'In Progress')}
                  className="w-full min-h-[44px] px-4 py-2.5 bg-blue-700 hover:bg-blue-800 text-white rounded-md text-sm font-semibold flex items-center justify-center gap-2 transition cursor-pointer"
                >
                  <Clock size={16} />
                  <span>{cd.acceptInProgress}</span>
                </button>
              )}

              {resolved && !isRejectedSpam && (
                <button
                  type="button"
                  disabled={reopening}
                  onClick={handleInternalReopen}
                  className="w-full min-h-[44px] px-4 py-2.5 bg-white hover:bg-rose-50 disabled:opacity-60 text-rose-800 border border-rose-300 rounded-md text-sm font-semibold flex items-center justify-center gap-2 transition cursor-pointer"
                >
                  <RotateCcw size={15} />
                  <span>{reopening ? 'Reopening...' : t('reopenCase')}</span>
                </button>
              )}

              {/* Standard Case Management Actions */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-2 pt-1">
                {onReassign && (
                  <button
                    type="button"
                    onClick={() => onReassign(ticket)}
                    className="w-full min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md text-sm font-semibold flex items-center justify-start gap-2.5 transition cursor-pointer"
                  >
                    <UserCheck size={15} className="text-slate-700" />
                    <span>{t('reassign')}</span>
                  </button>
                )}

                <button
                  type="button"
                  disabled={addingNote}
                  onClick={handleInternalAddNote}
                  className="w-full min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-50 disabled:opacity-60 text-slate-900 border border-slate-300 rounded-md text-sm font-semibold flex items-center justify-start gap-2.5 transition cursor-pointer"
                >
                  <MessageSquare size={15} className="text-slate-700" />
                  <span>{addingNote ? 'Saving Note...' : t('addUpdateNote')}</span>
                </button>

                {!isSupervisor && (
                  <button
                    type="button"
                    onClick={() => {
                      setInfoReqError('');
                      if (isProtected && (infoReqType === 'GPS' || infoReqType === 'PHOTO')) {
                        setInfoReqType('DETAILS');
                      }
                      setShowInfoReqForm((v) => !v);
                    }}
                    className="w-full min-h-[44px] px-3.5 py-2 bg-amber-50 hover:bg-amber-100 text-amber-950 border border-amber-300 rounded-md text-sm font-semibold flex items-center justify-start gap-2.5 transition cursor-pointer"
                  >
                    <Bell size={15} className="text-amber-800" />
                    <span>{t('requestInfo')}</span>
                  </button>
                )}

                {onAudit && (
                  <button
                    type="button"
                    onClick={() => onAudit(ticket.grievance_id)}
                    className="w-full min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 rounded-md text-sm font-semibold flex items-center justify-start gap-2.5 transition cursor-pointer"
                  >
                    <Eye size={15} className="text-slate-700" />
                    <span>{t('auditTrail')}</span>
                  </button>
                )}
              </div>

              {/* Conditional Cluster / Spam Review Actions */}
              {(onConfirmGroup && ticket.suggested_incident_id && !ticket.incident_group_id) && (
                <button
                  type="button"
                  onClick={() => onConfirmGroup(ticket)}
                  className="w-full min-h-[44px] px-3.5 py-2 bg-blue-50 hover:bg-blue-100 text-blue-900 border border-blue-300 rounded-md text-xs font-bold flex items-center justify-center gap-2 transition cursor-pointer"
                >
                  <Layers size={14} />
                  <span>{cd.confirmDupGroup} ({ticket.suggested_incident_id})</span>
                </button>
              )}

              {isSpamHold && (onReleaseSpam || onRejectSpam) && (
                <div className="pt-2 border-t border-slate-200 grid grid-cols-2 gap-2">
                  {onReleaseSpam && (
                    <button
                      type="button"
                      onClick={() => onReleaseSpam(ticket)}
                      className="min-h-[44px] px-3 py-2 bg-amber-700 hover:bg-amber-800 text-white rounded-md text-xs font-semibold cursor-pointer"
                    >
                      {cd.releaseSpam}
                    </button>
                  )}
                  {onRejectSpam && (
                    <button
                      type="button"
                      onClick={() => onRejectSpam(ticket)}
                      className="min-h-[44px] px-3 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-md text-xs font-semibold cursor-pointer"
                    >
                      {cd.rejectSpam}
                    </button>
                  )}
                </div>
              )}

              {/* Inline Request Additional Info Drawer */}
              {!isSupervisor && showInfoReqForm && (
                <form onSubmit={handleSubmitInfoRequest} className="mt-3 p-3.5 bg-amber-50/70 border border-amber-200 rounded-md space-y-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-amber-950">{cd.askCitizenTitle}</span>
                    <button type="button" onClick={() => setShowInfoReqForm(false)} className="text-slate-700 hover:text-slate-950 font-semibold cursor-pointer">
                      {cd.close}
                    </button>
                  </div>
                  {infoReqError && (
                    <div className="p-2 bg-rose-50 border border-rose-300 rounded text-rose-900 font-semibold">{infoReqError}</div>
                  )}
                  <label className="block font-semibold text-slate-800">
                    {cd.reqTypeLbl}
                    <select
                      value={infoReqType}
                      onChange={(e) => setInfoReqType(e.target.value)}
                      className="mt-1 w-full min-h-[40px] px-2.5 py-1.5 bg-white border border-slate-300 rounded-md font-semibold text-slate-900 outline-none focus:ring-2 focus:ring-blue-700"
                    >
                      <option value="LOCATION_TEXT">{isProtected ? cd.broadTalukaOpt : cd.landmarkOpt}</option>
                      <option value="DETAILS">{cd.moreDetailsOpt}</option>
                      {!isProtected && <option value="GPS">{cd.gpsOpt}</option>}
                      {!isProtected && <option value="PHOTO">{cd.photoOpt}</option>}
                    </select>
                  </label>
                  <label className="block font-semibold text-slate-800">
                    {cd.msgCitizenLbl}
                    <input
                      type="text"
                      value={infoReqNote}
                      onChange={(e) => setInfoReqNote(e.target.value)}
                      placeholder="..."
                      className="mt-1 w-full min-h-[40px] px-2.5 py-1.5 bg-white border border-slate-300 rounded-md font-normal text-slate-900 outline-none focus:ring-2 focus:ring-blue-700"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={infoReqSubmitting}
                    className="w-full min-h-[44px] px-3 py-2 bg-slate-900 hover:bg-slate-800 disabled:bg-slate-400 text-white rounded-md font-semibold cursor-pointer"
                  >
                    {infoReqSubmitting ? cd.sending : cd.sendReqBtn}
                  </button>
                </form>
              )}
            </div>
          </SectionPanel>

          {/* B. CITIZEN INFORMATION */}
          <SectionPanel
            title={cd.citizenInfoTitle}
            subtitle={isProtected ? cd.sensitiveDesc : ''}
            icon={User}
          >
            <dl className="grid grid-cols-1 gap-3.5">
              <MetaField label={cd.citizenNameLbl} value={citizenDisplayName} />
              <MetaField label={cd.contactLbl} value={citizenContactDisplay} mono={!isProtected && Boolean(ticket.citizen_contact)} />
              <MetaField label={cd.jurisdictionLbl} value={jurisdictionDisplay} />
              <MetaField label={cd.repeatStarsLbl} value={`★ ${repeatStars} / 5`} mono />
            </dl>
          </SectionPanel>

          {/* E. CLASSIFICATION & ASSIGNMENT */}
          <SectionPanel
            title={t('classificationAssignmentHeading')}
            subtitle={cd.catSubLbl}
            icon={Layers}
          >
            <dl className="grid grid-cols-1 gap-3.5">
              <MetaField label={cd.assignedDeptLbl} value={deptDisplay} />
              <MetaField label={cd.assignedOfficerLbl} value={assignedOfficerDisplay} />
              <MetaField
                label={cd.catSubLbl}
                value={`${ticket.category || 'General'}${ticket.subcategory ? ` → ${ticket.subcategory}` : ''}`}
              />
              <div>
                <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">{cd.clusterLbl}</dt>
                <dd className="mt-1">
                  {ticket.incident_group_id ? (
                    onInspectCluster ? (
                      <button
                        type="button"
                        onClick={() => onInspectCluster(ticket.incident_group_id)}
                        className="inline-flex items-center gap-1.5 font-mono font-bold text-blue-800 hover:text-blue-950 text-xs bg-blue-50 px-2.5 py-1 rounded border border-blue-200 cursor-pointer"
                      >
                        <Layers size={13} />
                        <span>{ticket.incident_group_id}</span>
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 font-mono font-bold text-blue-800 text-xs bg-blue-50 px-2.5 py-1 rounded border border-blue-200">
                        <Layers size={13} />
                        <span>{ticket.incident_group_id}</span>
                      </span>
                    )
                  ) : ticket.suggested_incident_id ? (
                    <span className="text-xs font-semibold text-amber-900 bg-amber-50 px-2.5 py-1 rounded border border-amber-200 inline-block">
                      Suggested: <span className="font-mono">{ticket.suggested_incident_id}</span>
                    </span>
                  ) : (
                    <span className="text-sm font-medium text-slate-700">
                      {uiLang === 'mr' ? 'स्वतंत्र तक्रार' : uiLang === 'hi' ? 'स्वतंत्र शिकायत' : 'Standalone incident'}
                    </span>
                  )}
                </dd>
              </div>
            </dl>
          </SectionPanel>
        </aside>
      </div>

      {/* Mobile Sticky Bottom Action Bar */}
      {(onResolve || onReassign || onAddNote) && (
        <div className="lg:hidden fixed bottom-0 left-0 right-0 z-30 bg-white border-t border-slate-300 px-3 py-2 flex items-center gap-2 shadow-lg">
          {onResolve && !resolved && (
            <button
              type="button"
              onClick={() => onResolve(ticket)}
              className="flex-1 min-h-[44px] px-3 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <CheckCircle size={14} /> {t('markFixedShort')}
            </button>
          )}
          {onReassign && (
            <button
              type="button"
              onClick={() => onReassign(ticket)}
              className="flex-1 min-h-[44px] px-3 py-2 bg-white border border-slate-300 text-slate-900 rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <UserCheck size={14} /> {t('reassign')}
            </button>
          )}
          <button
            type="button"
            disabled={addingNote}
            onClick={handleInternalAddNote}
            className="min-h-[44px] px-3 py-2 bg-slate-900 text-white rounded-md text-xs font-semibold flex items-center justify-center gap-1 cursor-pointer"
          >
            <MessageSquare size={14} /> {t('noteShort')}
          </button>
        </div>
      )}

      {/* Zoomed Photo Lightbox */}
      {photoPreviewOpen && !isProtected && ticket.photo_url && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-lg max-w-2xl w-full p-4 border border-slate-300 shadow-2xl space-y-3">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <span className="text-sm font-bold text-slate-900">Citizen Evidence Photo · {ticket.grievance_id}</span>
              <button
                type="button"
                onClick={() => setPhotoPreviewOpen(false)}
                className="min-h-[40px] px-3 py-1 bg-slate-900 text-white rounded-md text-xs font-semibold cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="bg-slate-950 rounded p-2 flex justify-center">
              <img src={ticket.photo_url} alt="Citizen evidence full view" className="max-h-[70vh] object-contain" />
            </div>
          </div>
        </div>
      )}

      {/* Official Receipt Modal */}
      <ComplaintReceiptModal
        grievanceId={ticket.grievance_id}
        isOpen={showReceiptModal}
        onClose={() => setShowReceiptModal(false)}
      />
    </div>
  );
}
