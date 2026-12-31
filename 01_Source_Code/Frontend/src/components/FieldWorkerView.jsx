import React, { useState, useEffect, useMemo } from 'react';
import {
  ArrowLeft, Camera, CheckCircle2, ClipboardList, MapPin, MessageSquarePlus,
  RefreshCw, Search, ShieldAlert, Wrench, Clock, X, User
} from 'lucide-react';
import CitizenAccountModal from './CitizenAccountModal';
import {
  fetchLiveGrievances,
  updateGrievanceStatus,
  addTimelineMilestone,
} from '../api';
import { readAfterFixPhoto } from '../utils/afterFixPhoto';
import { useUi } from '../context/UiContext';
import { getPlainStatusLabel } from '../ui2/ui2Helpers';

const COPY = {
  en: {
    consoleTitle: 'Field Worker Console',
    queueDefault: 'Assigned Department Queue',
    deptSub: (id) => `Department ${id} · Tap a ticket to update status or log a field note`,
    noDeptSub: 'No department assigned to this account',
    refresh: 'Refresh',
    noDeptWarn: 'This account has no assigned department. For security, the backend returns zero tickets until a department is assigned.',
    searchPh: 'Search ID, category, or taluka...',
    all: 'All',
    open: 'Open',
    proposed: 'Proposed',
    loadingTickets: 'Loading assigned tickets...',
    noMatch: 'No department tickets match the current view.',
    duePrefix: 'Due:',
    standard: 'Standard',
    backBtn: 'Back to Assigned Tickets',
    protectedTag: 'PROTECTED',
    slaDueLbl: 'SLA Due:',
    issueSummaryLbl: 'Issue Summary',
    noDesc: 'No description provided.',
    origTextLbl: 'Original Complaint Text',
    updateStatusHeading: 'Update On-Site Status',
    statusOptions: [
      { value: 'In Progress', label: 'In Progress', hint: 'On-site work underway' },
      { value: 'Proposed Resolved', label: 'Proposed Resolved', hint: 'Awaits citizen confirmation (never final-closed directly)' },
    ],
    workCompletedLbl: 'Work Completed Note (required)',
    statusNoteLbl: 'Status Note (optional)',
    workPh: 'Describe the repair or action completed on site...',
    progressPh: 'Optional note about current field progress...',
    afterFixLbl: 'After-Fix Photo (optional · image only, max 6 MB)',
    removePhoto: 'Remove',
    selectedFile: 'Selected:',
    photoTimelineNote: "Stored separately on the complaint timeline; never overwrites the citizen's original photo.",
    saving: 'Saving...',
    saveStatusPrefix: 'Save Status:',
    addNoteHeading: 'Add Field Timeline Note',
    addNoteHint: 'Existing timeline history is restricted for field workers; notes you post here are saved to the ticket record.',
    stageLbl: 'Stage',
    stages: ['Site Inspection', 'Work In Progress', 'Material Requested', 'Work Completed'],
    stagePh: 'e.g. Site Inspection',
    noteDescLbl: 'Note Description (required)',
    noteDescPh: 'What did you inspect, repair, or verify on site?',
    remarksLbl: 'Remarks (optional)',
    remarksPh: 'Additional remark or follow-up needed',
    savingNote: 'Saving Note...',
    postNoteBtn: 'Post Timeline Note',
    postedSession: 'Posted This Session',
    remarksPrefix: 'Remarks:',
    errLoad: 'Failed to load assigned department tickets.',
    errNeedWorkNote: 'Please add a brief note describing the on-site work completed.',
    errNeedStageNote: 'Stage name and note description are required.',
    errUpdate: 'Could not update status.',
    errNote: 'Could not add timeline note.',
    statusSavedPhoto: (s) => `Status updated to "${s}" and after-fix photo saved.`,
    statusSaved: (s) => `Status updated to "${s}".`,
    noteLogged: (ts) => `Note logged at ${ts || 'just now'}.`,
  },
  mr: {
    consoleTitle: 'फिल्ड वर्कर कक्ष',
    queueDefault: 'नेमलेल्या विभागाच्या तक्रारी',
    deptSub: (id) => `विभाग ${id} · स्थिती बदलण्यासाठी किंवा फिल्ड टीप जोडण्यासाठी तक्रारीवर टॅप करा`,
    noDeptSub: 'या खात्यासाठी कोणताही विभाग नेमलेला नाही',
    refresh: 'ताजे करा',
    noDeptWarn: 'या खात्याला विभाग नेमलेला नाही. सुरक्षेसाठी विभाग नेमल्याशिवाय तक्रारी दिसणार नाहीत.',
    searchPh: 'क्रमांक, प्रवर्ग किंवा तालुका शोधा...',
    all: 'सर्व',
    open: 'सक्रिय',
    proposed: 'प्रस्तावित पूर्ण',
    loadingTickets: 'नेमलेल्या तक्रारी लोड होत आहेत...',
    noMatch: 'सध्याच्या फिल्टरनुसार तक्रारी नाहीत.',
    duePrefix: 'मुदत:',
    standard: 'मानक',
    backBtn: 'नेमलेल्या तक्रारींकडे परत जा',
    protectedTag: 'संरक्षित',
    slaDueLbl: 'SLA मुदत:',
    issueSummaryLbl: 'समस्येचा सारांश',
    noDesc: 'तपशील उपलब्ध नाही.',
    origTextLbl: 'मूळ तक्रार मजकूर',
    updateStatusHeading: 'प्रत्यक्ष कामाची स्थिती अद्ययावत करा',
    statusOptions: [
      { value: 'In Progress', label: 'काम सुरू (In Progress)', hint: 'जागेवर दुरुस्ती काम चालू आहे' },
      { value: 'Proposed Resolved', label: 'काम पूर्ण प्रस्तावित (Proposed Resolved)', hint: 'नागरिक पुष्टी प्रतीक्षेत (थेट बंद होत नाही)' },
    ],
    workCompletedLbl: 'पूर्ण केलेल्या कामाची नोंद (आवश्यक)',
    statusNoteLbl: 'स्थिती टीप (ऐच्छिक)',
    workPh: 'जागेवर पूर्ण केलेल्या दुरुस्तीचे वर्णन लिहा...',
    progressPh: 'सध्याच्या कामाबाबत ऐच्छिक टीप...',
    afterFixLbl: 'दुरुस्तीनंतरचा फोटो (ऐच्छिक · कमाल 6 MB)',
    removePhoto: 'काढा',
    selectedFile: 'निवडलेली फाईल:',
    photoTimelineNote: 'तक्रार कालक्रमावर स्वतंत्रपणे जतन केला जातो; नागरिकाचा मूळ फोटो बदलला जात नाही.',
    saving: 'जतन करत आहे...',
    saveStatusPrefix: 'स्थिती जतन करा:',
    addNoteHeading: 'फिल्ड प्रगती टीप जोडा',
    addNoteHint: 'पूर्वीचा इतिहास मर्यादित आहे; येथे नोंदवलेल्या टीपा तक्रारीवर जतन केल्या जातात.',
    stageLbl: 'टप्पा',
    stages: ['जागा तपासणी', 'काम सुरू आहे', 'साहित्य मागणी', 'काम पूर्ण झाले'],
    stagePh: 'उदा. जागा तपासणी',
    noteDescLbl: 'टीप तपशील (आवश्यक)',
    noteDescPh: 'तुम्ही जागेवर काय तपासले किंवा दुरुस्त केले?',
    remarksLbl: 'शेरा (ऐच्छिक)',
    remarksPh: 'अतिरिक्त शेरा किंवा पुढील कार्यवाही',
    savingNote: 'टीप जतन होत आहे...',
    postNoteBtn: 'प्रगती टीप नोंदवा',
    postedSession: 'या सत्रात नोंदवलेल्या टीपा',
    remarksPrefix: 'शेरा:',
    errLoad: 'नेमलेल्या तक्रारी लोड करता आल्या नाहीत.',
    errNeedWorkNote: 'कृपया पूर्ण झालेल्या कामाची थोडक्यात नोंद लिहा.',
    errNeedStageNote: 'टप्प्याचे नाव आणि टीप तपशील आवश्यक आहेत.',
    errUpdate: 'स्थिती अद्ययावत करता आली नाही.',
    errNote: 'प्रगती टीप नोंदवता आली नाही.',
    statusSavedPhoto: (s) => `स्थिती "${s}" अद्ययावत केली आणि फोटो जतन केला.`,
    statusSaved: (s) => `स्थिती "${s}" अद्ययावत केली.`,
    noteLogged: (ts) => `टीप नोंदवली (${ts || 'आत्ता'}).`,
  },
  hi: {
    consoleTitle: 'फ़ील्ड वर्कर कंसोल',
    queueDefault: 'आवंटित विभाग कतार',
    deptSub: (id) => `विभाग ${id} · स्थिति अपडेट करने या फ़ील्ड नोट लिखने के लिए शिकायत चुनें`,
    noDeptSub: 'इस खाते को कोई विभाग आवंटित नहीं है',
    refresh: 'रीफ़्रेश करें',
    noDeptWarn: 'इस खाते में कोई विभाग नहीं है। सुरक्षा कारणों से विभाग आवंटित होने तक शिकायतें नहीं दिखेंगी।',
    searchPh: 'ID, श्रेणी या तालुका खोजें...',
    all: 'सभी',
    open: 'सक्रिय',
    proposed: 'प्रस्तावित पूर्ण',
    loadingTickets: 'आवंटित शिकायतें लोड हो रही हैं...',
    noMatch: 'इस फ़िल्टर से कोई शिकायत नहीं मिली।',
    duePrefix: 'अंतिम तिथि:',
    standard: 'मानक',
    backBtn: 'आवंटित शिकायतों पर वापस जाएँ',
    protectedTag: 'गोपनीय',
    slaDueLbl: 'SLA अंतिम तिथि:',
    issueSummaryLbl: 'समस्या का सारांश',
    noDesc: 'विवरण उपलब्ध नहीं है।',
    origTextLbl: 'मूल शिकायत पाठ',
    updateStatusHeading: 'मौके की स्थिति अपडेट करें',
    statusOptions: [
      { value: 'In Progress', label: 'कार्य प्रगति पर (In Progress)', hint: 'मौके पर सुधार कार्य चल रहा है' },
      { value: 'Proposed Resolved', label: 'कार्य पूर्ण प्रस्तावित (Proposed Resolved)', hint: 'नागरिक पुष्टि लंबित (सीधे बंद नहीं होती)' },
    ],
    workCompletedLbl: 'पूर्ण किए गए कार्य का विवरण (आवश्यक)',
    statusNoteLbl: 'स्थिति नोट (वैकल्पिक)',
    workPh: 'मौके पर किए गए सुधार या कार्य का विवरण लिखें...',
    progressPh: 'वर्तमान प्रगति के बारे में वैकल्पिक नोट...',
    afterFixLbl: 'सुधार के बाद की फ़ोटो (वैकल्पिक · अधिकतम 6 MB)',
    removePhoto: 'हटाएँ',
    selectedFile: 'चयनित फ़ाइल:',
    photoTimelineNote: 'शिकायत टाइमलाइन में अलग से सहेजी जाती है; नागरिक की मूल फ़ोटो नहीं बदलती।',
    saving: 'सहेजा जा रहा है...',
    saveStatusPrefix: 'स्थिति सहेजें:',
    addNoteHeading: 'फ़ील्ड टाइमलाइन नोट जोड़ें',
    addNoteHint: 'पुराना इतिहास फ़ील्ड वर्कर के लिए सीमित है; आपके नोट शिकायत पर सहेजे जाते हैं।',
    stageLbl: 'चरण',
    stages: ['स्थल निरीक्षण', 'कार्य प्रगति पर', 'सामग्री अनुरोध', 'कार्य पूर्ण'],
    stagePh: 'जैसे: स्थल निरीक्षण',
    noteDescLbl: 'नोट विवरण (आवश्यक)',
    noteDescPh: 'आपने मौके पर क्या निरीक्षण या सुधार किया?',
    remarksLbl: 'टिप्पणी (वैकल्पिक)',
    remarksPh: 'अतिरिक्त टिप्पणी या आगामी कार्रवाई',
    savingNote: 'नोट सहेजा जा रहा है...',
    postNoteBtn: 'टाइमलाइन नोट दर्ज करें',
    postedSession: 'इस सत्र में दर्ज नोट',
    remarksPrefix: 'टिप्पणी:',
    errLoad: 'आवंटित विभाग शिकायतें लोड नहीं हो सकीं।',
    errNeedWorkNote: 'कृपया मौके पर पूर्ण किए गए कार्य का संक्षिप्त विवरण लिखें।',
    errNeedStageNote: 'चरण का नाम और नोट विवरण आवश्यक हैं।',
    errUpdate: 'स्थिति अपडेट नहीं हो सकी।',
    errNote: 'टाइमलाइन नोट नहीं जोड़ा जा सका।',
    statusSavedPhoto: (s) => `स्थिति "${s}" अपडेट हुई और फ़ोटो सहेजी गई।`,
    statusSaved: (s) => `स्थिति "${s}" अपडेट हो गई।`,
    noteLogged: (ts) => `नोट दर्ज किया गया (${ts || 'अभी'})।`,
  },
};

function isProtectedTicket(t) {
  return Boolean(t?.sensitive || t?.identity_hiding);
}

function getStatusPillClass(status = '') {
  if (status === 'Resolved') return 'bg-emerald-50 text-emerald-800 border-emerald-200';
  if (status === 'Proposed Resolved' || status.includes('awaiting') || status === 'AUTO_RESOLVED') {
    return 'bg-teal-50 text-teal-800 border-teal-200';
  }
  if (status === 'Reopened - Dispute Under Review') return 'bg-rose-50 text-rose-800 border-rose-200';
  if (status === 'Flagged - Spam Review') return 'bg-amber-50 text-amber-800 border-amber-200';
  return 'bg-blue-50 text-blue-800 border-blue-200';
}

function getPriorityPillClass(priority = '') {
  const p = String(priority || '').toUpperCase();
  if (p === 'CRITICAL') return 'bg-rose-50 text-rose-700 border-rose-200';
  if (p === 'HIGH') return 'bg-orange-50 text-orange-700 border-orange-200';
  if (p === 'MEDIUM') return 'bg-amber-50 text-amber-800 border-amber-200';
  return 'bg-slate-100 text-slate-600 border-slate-200';
}

export default function FieldWorkerView({ currentUser, departments = [], onUserUpdated }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const [showProfile, setShowProfile] = useState(false);
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState('ALL');
  const [selectedId, setSelectedId] = useState(null);

  const [nextStatus, setNextStatus] = useState('In Progress');
  const [resolutionText, setResolutionText] = useState('');
  const [afterFixPhoto, setAfterFixPhoto] = useState('');
  const [afterFixPhotoName, setAfterFixPhotoName] = useState('');
  const [statusSaving, setStatusSaving] = useState(false);
  const [statusFeedback, setStatusFeedback] = useState('');
  const [statusError, setStatusError] = useState('');

  const [stageName, setStageName] = useState(c.stages[0]);
  const [noteDescription, setNoteDescription] = useState('');
  const [noteRemarks, setNoteRemarks] = useState('');
  const [noteSaving, setNoteSaving] = useState(false);
  const [noteFeedback, setNoteFeedback] = useState('');
  const [noteError, setNoteError] = useState('');
  const [submittedNotesById, setSubmittedNotesById] = useState({});

  const deptName = useMemo(() => {
    if (!currentUser?.department_id) return null;
    return departments.find((d) => d.department_id === currentUser.department_id)?.department_name || currentUser.department_id;
  }, [departments, currentUser]);

  const loadTickets = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchLiveGrievances();
      setTickets(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err?.message || c.errLoad);
      setTickets([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadTickets(); }, []);

  const selectedTicket = useMemo(
    () => tickets.find((t) => t?.grievance_id === selectedId) || null,
    [tickets, selectedId]
  );

  const clearAfterFixPhoto = () => { setAfterFixPhoto(''); setAfterFixPhotoName(''); };

  const handleAfterFixPhotoChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setStatusError('');
    try {
      const dataUrl = await readAfterFixPhoto(file);
      setAfterFixPhoto(dataUrl);
      setAfterFixPhotoName(file.name);
    } catch (err) {
      clearAfterFixPhoto();
      setStatusError(err?.message || c.errUpdate);
    }
  };

  const openTicket = (ticket) => {
    setSelectedId(ticket.grievance_id);
    setNextStatus(ticket.status === 'Proposed Resolved' ? 'Proposed Resolved' : 'In Progress');
    setResolutionText('');
    clearAfterFixPhoto();
    setStatusFeedback('');
    setStatusError('');
    setStageName(c.stages[0]);
    setNoteDescription('');
    setNoteRemarks('');
    setNoteFeedback('');
    setNoteError('');
  };

  const closeTicket = () => {
    setSelectedId(null);
    clearAfterFixPhoto();
    setStatusFeedback('');
    setStatusError('');
    setNoteFeedback('');
    setNoteError('');
  };

  const filteredTickets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return tickets.filter((t) => {
      if (!t) return false;
      if (filterMode === 'OPEN' && (t.status === 'Resolved' || t.status === 'Proposed Resolved')) return false;
      if (filterMode === 'PROPOSED' && t.status !== 'Proposed Resolved') return false;
      if (!q) return true;
      const hay = [
        t.grievance_id, t.category, t.subcategory,
        t.broad_location_taluka, t.broad_location_locality,
        t.ai_summary, t.complaint_text,
      ].filter(Boolean).join(' ').toLowerCase();
      return hay.includes(q);
    });
  }, [tickets, searchQuery, filterMode]);

  const handleStatusSubmit = async (e) => {
    e.preventDefault();
    if (!selectedTicket || statusSaving) return;
    if (nextStatus === 'Proposed Resolved' && !resolutionText.trim()) {
      setStatusError(c.errNeedWorkNote);
      return;
    }
    setStatusSaving(true);
    setStatusError('');
    setStatusFeedback('');
    try {
      const noteText = resolutionText.trim();
      const updated = await updateGrievanceStatus(selectedTicket.grievance_id, {
        status: nextStatus,
        actor: 'HUMAN_OFFICER',
        resolution_text: noteText || undefined,
      });
      let photoLogged = false;
      let photoError = '';
      if (nextStatus === 'Proposed Resolved' && afterFixPhoto) {
        try {
          const ev = await addTimelineMilestone(selectedTicket.grievance_id, {
            new_status: 'Proposed Resolved',
            stage_name: 'After-Fix Photo (Proposed Resolved)',
            description: noteText || 'After-fix photo attached for proposed resolution.',
            supporting_photo_url: afterFixPhoto,
            updated_by: currentUser?.name || 'Field Worker',
            updated_by_role: 'FIELD_WORKER',
            is_public: true,
          });
          const gid = selectedTicket.grievance_id;
          setSubmittedNotesById((prev) => ({ ...prev, [gid]: [ev, ...(prev[gid] || [])] }));
          photoLogged = true;
        } catch (err) {
          photoError = err?.message || c.errUpdate;
        }
      }
      setTickets((prev) => prev.map((t) => (t.grievance_id === updated.grievance_id ? updated : t)));
      setResolutionText('');
      clearAfterFixPhoto();
      if (photoError) {
        setStatusError(photoError);
      } else {
        setStatusFeedback(photoLogged ? c.statusSavedPhoto(updated.status) : c.statusSaved(updated.status));
      }
    } catch (err) {
      setStatusError(err?.message || c.errUpdate);
    } finally {
      setStatusSaving(false);
    }
  };

  const handleNoteSubmit = async (e) => {
    e.preventDefault();
    if (!selectedTicket) return;
    if (!stageName.trim() || !noteDescription.trim()) {
      setNoteError(c.errNeedStageNote);
      return;
    }
    setNoteSaving(true);
    setNoteError('');
    setNoteFeedback('');
    try {
      const created = await addTimelineMilestone(selectedTicket.grievance_id, {
        stage_name: stageName.trim(),
        description: noteDescription.trim(),
        remarks: noteRemarks.trim() || undefined,
        updated_by: currentUser?.name || 'Field Worker',
        updated_by_role: 'FIELD_WORKER',
        is_public: true,
      });
      const gid = selectedTicket.grievance_id;
      setSubmittedNotesById((prev) => ({ ...prev, [gid]: [created, ...(prev[gid] || [])] }));
      setNoteDescription('');
      setNoteRemarks('');
      setNoteFeedback(c.noteLogged(created.timestamp));
    } catch (err) {
      setNoteError(err?.message || c.errNote);
    } finally {
      setNoteSaving(false);
    }
  };

  const openCount = tickets.filter((t) => t?.status !== 'Resolved' && t?.status !== 'Proposed Resolved').length;
  const proposedCount = tickets.filter((t) => t?.status === 'Proposed Resolved').length;

  if (selectedTicket) {
    const isProtected = isProtectedTicket(selectedTicket);
    const locationText = isProtected
      ? [selectedTicket.district, selectedTicket.broad_location_taluka, '[REDACTED_LOCALITY]'].filter(Boolean).join(' · ')
      : [selectedTicket.district, selectedTicket.broad_location_taluka, selectedTicket.broad_location_locality].filter(Boolean).join(' · ') || 'District Area';
    const sessionNotes = submittedNotesById[selectedTicket.grievance_id] || [];

    return (
      <div className="max-w-2xl mx-auto space-y-4">
        <button
          type="button"
          onClick={closeTicket}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-slate-300 text-slate-800 text-xs font-bold hover:bg-slate-50 active:bg-slate-100 cursor-pointer"
        >
          <ArrowLeft size={15} />
          <span>{c.backBtn}</span>
        </button>

        <section className="bg-white rounded-2xl border border-slate-200 shadow-xs p-4 space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-extrabold text-blue-900">{selectedTicket.grievance_id}</span>
                {selectedTicket.assigned_field_worker_id === currentUser?.user_id && (
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-teal-50 text-teal-900 border border-teal-200">
                    Dispatched to You
                  </span>
                )}
                {isProtected && (
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-amber-50 text-amber-900 border border-amber-200">
                    {c.protectedTag}
                  </span>
                )}
              </div>
              <p className="text-xs font-semibold text-slate-700 mt-1">
                {selectedTicket.category || 'General'}{selectedTicket.subcategory ? ` → ${selectedTicket.subcategory}` : ''}
              </p>
              {selectedTicket.assigned_officer_name && (
                <p className="text-[11px] font-semibold text-teal-800 mt-0.5">
                  Connected Officer: {selectedTicket.assigned_officer_name}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className={`px-2 py-0.5 rounded-md border text-[11px] font-semibold ${getStatusPillClass(selectedTicket.status)}`}>
                {getPlainStatusLabel(selectedTicket.status, lang)}
              </span>
              <span className={`px-2 py-0.5 rounded-md border text-[11px] font-bold uppercase ${getPriorityPillClass(selectedTicket.priority)}`}>
                {selectedTicket.priority || 'MEDIUM'}
              </span>
            </div>
          </div>

          <div className="flex items-start gap-2 text-xs text-slate-700 bg-slate-50 rounded-xl p-3 border border-slate-200">
            <MapPin size={15} className="text-rose-600 flex-shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <div className="font-semibold text-slate-900">{locationText}</div>
              <div className="text-[11px] text-slate-500 flex items-center gap-1.5">
                <Clock size={12} />
                <span>{c.slaDueLbl} {selectedTicket.sla_due_date || c.standard}</span>
              </div>
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{c.issueSummaryLbl}</div>
            <p className="text-sm text-slate-900 leading-relaxed whitespace-pre-wrap">
              {selectedTicket.ai_summary || selectedTicket.complaint_text || c.noDesc}
            </p>
          </div>

          {selectedTicket.original_text && selectedTicket.original_text !== selectedTicket.complaint_text && (
            <div className="space-y-1 pt-2 border-t border-slate-100">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{c.origTextLbl}</div>
              <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">{selectedTicket.original_text}</p>
            </div>
          )}

          {!isProtected && selectedTicket.photo_url && (
            <div className="pt-2 border-t border-slate-100">
              <img src={selectedTicket.photo_url} alt={c.issueSummaryLbl} className="w-full max-h-64 object-cover rounded-xl border border-slate-200" />
            </div>
          )}
        </section>

        <form onSubmit={handleStatusSubmit} className="bg-white rounded-2xl border border-slate-200 shadow-xs p-4 space-y-3">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Wrench size={16} className="text-teal-700" />
            <span>{c.updateStatusHeading}</span>
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {c.statusOptions.map((opt) => {
              const active = nextStatus === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setNextStatus(opt.value)}
                  className={`p-3 rounded-xl border text-left transition cursor-pointer ${
                    active ? 'bg-teal-50 border-teal-600 text-teal-950' : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <div className="text-xs font-bold">{opt.label}</div>
                  <div className="text-[11px] opacity-80 mt-0.5">{opt.hint}</div>
                </button>
              );
            })}
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">
              {nextStatus === 'Proposed Resolved' ? c.workCompletedLbl : c.statusNoteLbl}
            </label>
            <textarea
              value={resolutionText}
              onChange={(e) => setResolutionText(e.target.value)}
              rows={2}
              placeholder={nextStatus === 'Proposed Resolved' ? c.workPh : c.progressPh}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-teal-600 resize-none"
            />
          </div>

          {nextStatus === 'Proposed Resolved' && (
            <div className="space-y-2 p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="flex items-center justify-between gap-2">
                <label className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                  <Camera size={14} className="text-teal-700" />
                  <span>{c.afterFixLbl}</span>
                </label>
                {afterFixPhoto && (
                  <button type="button" onClick={clearAfterFixPhoto} className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700 hover:text-rose-900 cursor-pointer">
                    <X size={12} /> {c.removePhoto}
                  </button>
                )}
              </div>
              <input
                type="file"
                accept="image/*"
                onChange={handleAfterFixPhotoChange}
                className="block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-slate-300 file:text-xs file:font-semibold file:bg-white file:text-slate-800 hover:file:bg-slate-100 cursor-pointer"
              />
              {afterFixPhoto && (
                <div className="space-y-1">
                  <img src={afterFixPhoto} alt={c.afterFixLbl} className="w-full max-h-56 object-contain rounded-lg border border-slate-200 bg-white" />
                  {afterFixPhotoName && <div className="text-[11px] text-slate-500 truncate">{c.selectedFile} {afterFixPhotoName}</div>}
                </div>
              )}
              <p className="text-[11px] text-slate-500">{c.photoTimelineNote}</p>
            </div>
          )}

          {statusError && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">{statusError}</div>
          )}
          {statusFeedback && (
            <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold flex items-center gap-1.5">
              <CheckCircle2 size={14} /> {statusFeedback}
            </div>
          )}

          <button type="submit" disabled={statusSaving} className="w-full py-2.5 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:bg-slate-300 text-white text-sm font-bold cursor-pointer">
            {statusSaving ? c.saving : `${c.saveStatusPrefix} ${getPlainStatusLabel(nextStatus, lang)}`}
          </button>
        </form>

        <form onSubmit={handleNoteSubmit} className="bg-white rounded-2xl border border-slate-200 shadow-xs p-4 space-y-3">
          <div>
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <MessageSquarePlus size={16} className="text-blue-700" />
              <span>{c.addNoteHeading}</span>
            </h2>
            <p className="text-[11px] text-slate-500 mt-0.5">{c.addNoteHint}</p>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">{c.stageLbl}</label>
            <div className="flex flex-wrap gap-1.5 mb-2">
              {c.stages.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setStageName(s)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border cursor-pointer ${
                    stageName === s ? 'bg-blue-700 text-white border-blue-700' : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
            <input
              type="text"
              value={stageName}
              onChange={(e) => setStageName(e.target.value)}
              placeholder={c.stagePh}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">{c.noteDescLbl}</label>
            <textarea
              value={noteDescription}
              onChange={(e) => setNoteDescription(e.target.value)}
              rows={3}
              placeholder={c.noteDescPh}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-blue-600 resize-none"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">{c.remarksLbl}</label>
            <input
              type="text"
              value={noteRemarks}
              onChange={(e) => setNoteRemarks(e.target.value)}
              placeholder={c.remarksPh}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          {noteError && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">{noteError}</div>
          )}
          {noteFeedback && (
            <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold flex items-center gap-1.5">
              <CheckCircle2 size={14} /> {noteFeedback}
            </div>
          )}

          <button type="submit" disabled={noteSaving} className="w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:bg-slate-300 text-white text-sm font-bold cursor-pointer">
            {noteSaving ? c.savingNote : c.postNoteBtn}
          </button>

          {sessionNotes.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{c.postedSession}</div>
              {sessionNotes.map((ev, idx) => (
                <div key={ev.event_id || idx} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-0.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{ev.stage_name}</span>
                    <span className="text-[10px] font-mono text-slate-500">{ev.timestamp}</span>
                  </div>
                  <p className="text-slate-700">{ev.description}</p>
                  {ev.remarks && <p className="text-[11px] text-slate-500">{c.remarksPrefix} {ev.remarks}</p>}
                  {ev.supporting_photo_url && (
                    <img src={ev.supporting_photo_url} alt={c.afterFixLbl} className="mt-1.5 max-h-48 rounded-lg border border-slate-200 object-contain bg-white" />
                  )}
                </div>
              ))}
            </div>
          )}
        </form>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto space-y-4">
      <div className="bg-slate-900 rounded-2xl p-4 sm:p-5 text-white shadow-xs flex items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-teal-300">
            <ClipboardList size={14} />
            <span>{c.consoleTitle}</span>
          </div>
          <h1 className="text-lg sm:text-xl font-extrabold tracking-tight truncate">
            {deptName ? deptName : c.queueDefault}
          </h1>
          <p className="text-xs text-slate-300">
            {currentUser?.department_id ? c.deptSub(currentUser.department_id) : c.noDeptSub}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            type="button"
            onClick={() => setShowProfile(true)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold cursor-pointer"
          >
            <User size={14} />
            <span>{lang === 'mr' ? 'प्रोफाइल' : lang === 'hi' ? 'प्रोफाइल' : 'My Profile'}</span>
          </button>
          <button
            type="button"
            onClick={loadTickets}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold cursor-pointer"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>{c.refresh}</span>
          </button>
        </div>
      </div>

      <CitizenAccountModal
        isOpen={showProfile}
        onClose={() => setShowProfile(false)}
        currentUser={currentUser}
        onUserUpdated={onUserUpdated}
        customTitle={lang === 'mr' ? 'फिल्ड वर्कर प्रोफाइल व खाते' : lang === 'hi' ? 'फील्ड वर्कर प्रोफाइल व खाता' : 'Field Worker Profile & Account'}
        customScope={`${deptName || currentUser?.department_id || 'District'} · On-Site Field Verification`}
      />

      {!currentUser?.department_id && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs font-semibold flex items-start gap-2">
          <ShieldAlert size={16} className="text-amber-700 flex-shrink-0 mt-0.5" />
          <span>{c.noDeptWarn}</span>
        </div>
      )}

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 text-xs font-semibold">{error}</div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 p-3 space-y-2.5 shadow-xs">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-2.5 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={c.searchPh}
            className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-sm outline-none focus:bg-white focus:ring-2 focus:ring-teal-600"
          />
        </div>
        <div className="grid grid-cols-3 gap-1.5">
          {[
            ['ALL', `${c.all} (${tickets.length})`],
            ['OPEN', `${c.open} (${openCount})`],
            ['PROPOSED', `${c.proposed} (${proposedCount})`],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilterMode(id)}
              className={`py-2 px-2 rounded-xl text-xs font-bold border transition cursor-pointer ${
                filterMode === id ? 'bg-teal-700 text-white border-teal-700' : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-500">
          <RefreshCw size={18} className="animate-spin mx-auto mb-2 text-teal-700" />
          {c.loadingTickets}
        </div>
      ) : filteredTickets.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-500">
          {c.noMatch}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredTickets.map((t) => {
            const isProtected = isProtectedTicket(t);
            const loc = isProtected
              ? [t.broad_location_taluka, '[REDACTED_LOCALITY]'].filter(Boolean).join(' · ')
              : [t.broad_location_taluka, t.broad_location_locality].filter(Boolean).join(' · ') || 'District Area';
            return (
              <button
                key={t.grievance_id}
                type="button"
                onClick={() => openTicket(t)}
                className="w-full text-left bg-white rounded-2xl border border-slate-200 hover:border-teal-500 active:bg-slate-50 p-4 shadow-xs transition cursor-pointer space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-extrabold text-blue-900">{t.grievance_id}</span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`px-2 py-0.5 rounded-md border text-[10px] font-semibold ${getStatusPillClass(t.status)}`}>
                      {getPlainStatusLabel(t.status, lang)}
                    </span>
                    <span className={`px-2 py-0.5 rounded-md border text-[10px] font-bold uppercase ${getPriorityPillClass(t.priority)}`}>
                      {t.priority || 'MEDIUM'}
                    </span>
                  </div>
                </div>

                <div className="text-sm font-bold text-slate-900">
                  {t.category || 'General'}{t.subcategory ? ` · ${t.subcategory}` : ''}
                </div>

                <p className="text-xs text-slate-600 line-clamp-2">{t.ai_summary || t.complaint_text}</p>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-500">
                  <span className="inline-flex items-center gap-1">
                    <MapPin size={12} className="text-rose-500" /> {loc}
                  </span>
                  <span className="font-mono">{c.duePrefix} {t.sla_due_date || c.standard}</span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
