import React, { useState, useEffect, useMemo, useRef } from 'react';
import GovShell from './GovShell';
import PerformanceTracker from '../components/PerformanceTracker';
import ActionCenter from '../components/ActionCenter';
import SLABacktestProof from '../components/SLABacktestProof';
import LocationDetailsModal from '../components/LocationDetailsModal';
import OfficerAccountModal from '../components/OfficerAccountModal';
import ComplaintDetailsView from '../components/officer/ComplaintDetailsView';
import PolicyManagerPanel from '../components/PolicyManagerPanel';
import { useUi } from '../context/UiContext';
import {
  fetchLiveGrievances, fetchGrievanceById, fetchAdminOfficers, fetchAuditLogs,
  fetchPerformanceLeaderboard, fetchDepartments, createOfficerAccount, updateOfficerAccount,
  toggleOfficerStatus, downloadAllDepartmentsWeeklyReport,
  downloadAuditLogExport, assignGrievance, updateGrievanceStatus, confirmIncidentGroup,
  releaseFlaggedGrievance, addTimelineMilestone, runSlaScheduler,
  fetchSlaExtensions, decideSlaExtension
} from '../api';
import { readAfterFixPhoto } from '../utils/afterFixPhoto';
import {
  getDeadlineMetrics, getDeadlinePhrase, getDeadlineColorClass,
  getPlainStatusLabel, getAgeBucket, isTicketResolved, isAwaitingConfirmation,
  getDepartmentName, getFormattedDueDate
} from './ui2Helpers';

const ADMIN_NAV = [
  { id: 'home', label: 'Home' },
  { id: 'complaints', label: 'Complaints' },
  { id: 'officers', label: 'Officers' },
  { id: 'departments', label: 'Departments and Performance' },
  { id: 'policy', label: 'Policy Versions' },
  {
    id: 'reports-menu',
    label: 'Reports',
    children: [
      { id: 'reports', label: 'Weekly report' },
      { id: 'actions', label: 'Action Center' },
      { id: 'backtest', label: 'Prediction Accuracy Report' },
    ],
  },
  { id: 'audit', label: 'Audit Log' },
];

const COPY = {
  en: {
    adminHome: 'Admin Home',
    adminSubtitle: 'Nanded District Administration',
    backBtn: '← Back',
    viewBtn: 'View',
    atAGlance: 'Complaints at a glance',
    categoryCol: 'Category',
    totalComplaints: 'Total complaints',
    dueSoon: 'Due soon',
    unassigned: 'Unassigned',
    urgentTitle: 'Action needed right now',
    unassignedDepts: 'Unassigned / Pending Routing',
    slaBreaches: 'SLA Overdue Cases',
    spamBacklog: 'Needs Human Review',
    deptWiseTitle: 'Department-wise complaints',
    deptCol: 'Department',
    totalCol: 'Total',
    overdueCol: 'Overdue',
    ageWiseTitle: 'Time Since Filing (Ticket Duration)',
    ageCol: 'Days Since Submitted',
    countCol: 'Count',
    allComplaintsTitle: 'All Complaints',
    searchPh: 'Search ID, summary, taluka, department...',
    all: 'All',
    open: 'Open',
    overdue: 'Overdue',
    review: 'Needs review',
    resolved: 'Resolved',
    numberCol: 'Number',
    summaryCol: 'Summary',
    deadlineCol: 'Deadline',
    statusCol: 'Status',
    actionCol: 'Action',
    viewDetail: 'View in detail',
    noMatch: 'No complaints match this filter.',
    officersTitle: 'Officers',
    fullNameReq: 'Full name *',
    deptReq: 'Department *',
    usernameLbl: 'Username',
    phoneLbl: 'Phone',
    phonePh: '10-digit mobile (optional)',
    tempPwReq: 'Temporary password *',
    addOfficerBtn: 'Add officer',
    officerCreated: 'Officer account created. Temporary password must be changed on next login.',
    officerUpdated: 'Officer account updated.',
    pwResetDone: 'Temporary password set. Officer must change password on next login.',
    nameCol: 'Name',
    active: 'Active',
    disabled: 'Disabled',
    editBtn: 'Edit',
    resetPwBtn: 'Reset Password',
    disableBtn: 'Disable',
    enableBtn: 'Enable',
    editOfficerTitle: 'Edit Officer',
    cancel: 'Cancel',
    saveChanges: 'Save Changes',
    resetPwTitle: 'Reset Officer Password',
    newPwLabel: 'New Password (min 6 characters)',
    newPwMinErr: 'New password must be at least 6 characters.',
    deptsPerfTitle: 'Departments and Performance',
    actionCenterTitle: 'Action Center',
    backtestTitle: 'Prediction Accuracy Report',
    reportsTitle: 'Reports',
    reportsDesc: 'Download the consolidated district weekly PDF report covering all departments.',
    downloadWeeklyPdf: 'Download all-departments weekly PDF report',
    downloadingPdf: 'Generating PDF...',
    auditTitle: 'Audit Log',
    auditSearchPh: 'Filter by ticket ID, actor, or action...',
    allActors: 'All Actors',
    officersActor: 'Human Officers',
    systemActor: 'Automated / AI',
    citizenActor: 'Citizens',
    refresh: 'Refresh',
    exportCsv: 'Export CSV',
    exportPdf: 'Export PDF',
    dateCol: 'Date',
    actorCol: 'Actor',
    detailsCol: 'Details',
    resolveModalTitle: 'Propose Grievance Resolution',
    resolutionNotesLbl: 'Official Resolution Note *',
    afterFixLbl: 'After-Fix Photo (optional, <= 6 MB)',
    confirmResolveBtn: 'Submit Proposed Resolution',
    reassignModalTitle: 'Assign / Reassign Department',
    selectDept: 'Select Target Department',
    reassignReasonLbl: 'Reassignment Reason / Note *',
    confirmReassignBtn: 'Confirm Assignment',
    errLoad: 'Unable to load admin data.',
    errCreateOfficer: 'Unable to create officer.',
    errGeneric: 'Operation failed.',
    simClockTitle: 'SLA & Escalation Simulated Clock (Admin Only)',
    simClockSub: 'Run escalation checks against a simulated date/time without modifying server time.',
    simClockLbl: 'Simulated Date/Time (as_of)',
    simRunBtn: 'Run Scheduler Sweep',
    simRunning: 'Running sweep...',
    simDone: (n, t) => `Sweep completed (${t}): ${n} escalation ladder transition(s).`,
  },
  mr: {
    adminHome: 'प्रशासक मुख्यपृष्ठ',
    adminSubtitle: 'नांदेड जिल्हा प्रशासन',
    backBtn: '← मागे',
    viewBtn: 'पहा',
    atAGlance: 'तक्रारींचा गोषवारा',
    categoryCol: 'प्रवर्ग',
    totalComplaints: 'एकूण तक्रारी',
    dueSoon: 'लवकरच मुदत संपणाऱ्या',
    unassigned: 'विभाग न नेमलेल्या',
    urgentTitle: 'तात्काळ कारवाई आवश्यक',
    unassignedDepts: 'विभाग नेमणूक प्रलंबित',
    slaBreaches: 'मुदत उलटलेल्या तक्रारी',
    spamBacklog: 'मानवी तपासणी बाकी',
    deptWiseTitle: 'विभागनिहाय तक्रारी',
    deptCol: 'विभाग',
    totalCol: 'एकूण',
    overdueCol: 'मुदतबाह्य',
    ageWiseTitle: 'तक्रार दाखल झाल्यापासूनचा कालावधी',
    ageCol: 'दाखल दिवसांचा कालावधी',
    countCol: 'संख्या',
    allComplaintsTitle: 'सर्व तक्रारी',
    searchPh: 'क्रमांक, सारांश, तालुका किंवा विभाग शोधा...',
    all: 'सर्व',
    open: 'प्रलंबित / सुरू',
    overdue: 'मुदतबाह्य',
    review: 'तपासणी आवश्यक',
    resolved: 'निराकरण पूर्ण',
    numberCol: 'क्रमांक',
    summaryCol: 'सारांश',
    deadlineCol: 'मुदत',
    statusCol: 'स्थिती',
    actionCol: 'कृती',
    viewDetail: 'सविस्तर पहा',
    noMatch: 'या फिल्टरनुसार तक्रार आढळली नाही.',
    officersTitle: 'अधिकारी व्यवस्थापन',
    fullNameReq: 'पूर्ण नाव *',
    deptReq: 'विभाग *',
    usernameLbl: 'युझरनेम',
    phoneLbl: 'फोन क्रमांक',
    phonePh: '१० अंकी मोबाईल (ऐच्छिक)',
    tempPwReq: 'तात्पुरता पासवर्ड *',
    addOfficerBtn: 'अधिकारी जोडा',
    officerCreated: 'अधिकारी खाते तयार झाले. पुढील लॉगिनला पासवर्ड बदलणे आवश्यक राहील.',
    officerUpdated: 'अधिकाऱ्याची माहिती अद्ययावत झाली.',
    pwResetDone: 'तात्पुरता पासवर्ड सेट केला. पुढील लॉगिनला अधिकाऱ्याने पासवर्ड बदलणे आवश्यक राहील.',
    nameCol: 'नाव',
    active: 'सक्रिय',
    disabled: 'निष्क्रिय',
    editBtn: 'संपादन',
    resetPwBtn: 'पासवर्ड बदला',
    disableBtn: 'निष्क्रिय करा',
    enableBtn: 'सक्रिय करा',
    editOfficerTitle: 'अधिकारी माहिती संपादन',
    cancel: 'रद्द करा',
    saveChanges: 'बदल जतन करा',
    resetPwTitle: 'अधिकारी पासवर्ड रीसेट',
    newPwLabel: 'नवीन पासवर्ड (किमान ६ अक्षरे)',
    newPwMinErr: 'नवीन पासवर्ड किमान ६ अक्षरांचा असावा.',
    deptsPerfTitle: 'विभाग व कामगिरी',
    actionCenterTitle: 'कृती केंद्र',
    backtestTitle: 'अंदाज अचूकता अहवाल',
    reportsTitle: 'अहवाल',
    reportsDesc: 'सर्व विभागांचा एकत्रित साप्ताहिक जिल्हा PDF अहवाल डाउनलोड करा.',
    downloadWeeklyPdf: 'सर्व विभागांचा साप्ताहिक PDF अहवाल डाउनलोड करा',
    downloadingPdf: 'PDF तयार होत आहे...',
    auditTitle: 'ऑडिट नोंदवही',
    auditSearchPh: 'तक्रार ID, घटक किंवा कृती शोधा...',
    allActors: 'सर्व घटक',
    officersActor: 'अधिकारी',
    systemActor: 'स्वयंचलित / AI',
    citizenActor: 'नागरिक',
    refresh: 'ताजे करा',
    exportCsv: 'CSV डाउनलोड',
    exportPdf: 'PDF डाउनलोड',
    dateCol: 'दिनांक',
    actorCol: 'घटक',
    detailsCol: 'तपशील',
    resolveModalTitle: 'तक्रार निराकरण प्रस्तावित करा',
    resolutionNotesLbl: 'अधिकृत निराकरण टीप *',
    afterFixLbl: 'दुरुस्तीनंतरचा फोटो (ऐच्छिक, <= 6 MB)',
    confirmResolveBtn: 'प्रस्तावित निराकरण सबमिट करा',
    reassignModalTitle: 'विभाग नेमा / बदला',
    selectDept: 'विभाग निवडा',
    reassignReasonLbl: 'विभाग बदलाचे कारण *',
    confirmReassignBtn: 'नेमणूक निश्चित करा',
    errLoad: 'प्रशासन माहिती लोड करता आली नाही.',
    errCreateOfficer: 'अधिकारी खाते तयार करता आले नाही.',
    errGeneric: 'कार्य पूर्ण होऊ शकले नाही.',
    simClockTitle: 'SLA आणि एस्केलेशन सिम्युलेटेड घड्याळ (फक्त प्रशासक)',
    simClockSub: 'सिस्टमची वेळ न बदलता दिलेल्या तारीख/वेळेनुसार एस्केलेशन तपासा.',
    simClockLbl: 'सिम्युलेटेड तारीख/वेळ (as_of)',
    simRunBtn: 'शेड्यूलर चालवा',
    simRunning: 'तपासणी सुरू आहे...',
    simDone: (n, t) => `तपासणी पूर्ण (${t}): ${n} एस्केलेशन टप्पे पुढे गेले.`,
  },
  hi: {
    adminHome: 'प्रशासक होम',
    adminSubtitle: 'नांदेड़ जिला प्रशासन',
    backBtn: '← पीछे',
    viewBtn: 'देखें',
    atAGlance: 'शिकायतों का संक्षिप्त विवरण',
    categoryCol: 'श्रेणी',
    totalComplaints: 'कुल शिकायतें',
    dueSoon: 'जल्द समय-सीमा समाप्त',
    unassigned: 'बिना विभाग आवंटित',
    urgentTitle: 'तत्काल कार्रवाई आवश्यक',
    unassignedDepts: 'विभाग आवंटन लंबित',
    slaBreaches: 'अतिदेय शिकायतें',
    spamBacklog: 'समीक्षा बाकी',
    deptWiseTitle: 'विभाग-वार शिकायतें',
    deptCol: 'विभाग',
    totalCol: 'कुल',
    overdueCol: 'अतिदेय',
    ageWiseTitle: 'शिकायत दर्ज होने से अवधि',
    ageCol: 'दर्ज होने के दिन',
    countCol: 'संख्या',
    allComplaintsTitle: 'सभी शिकायतें',
    searchPh: 'ID, सारांश, तालुका या विभाग खोजें...',
    all: 'सभी',
    open: 'सक्रिय',
    overdue: 'अतिदेय',
    review: 'समीक्षा आवश्यक',
    resolved: 'निस्तारित',
    numberCol: 'संख्या',
    summaryCol: 'सारांश',
    deadlineCol: 'समय-सीमा',
    statusCol: 'स्थिति',
    actionCol: 'कार्रवाई',
    viewDetail: 'विस्तार से देखें',
    noMatch: 'इस फ़िल्टर से कोई शिकायत नहीं मिली।',
    officersTitle: 'अधिकारी प्रबंधन',
    fullNameReq: 'पूरा नाम *',
    deptReq: 'विभाग *',
    usernameLbl: 'यूज़रनेम',
    phoneLbl: 'फ़ोन नंबर',
    phonePh: '10 अंकों का मोबाइल (वैकल्पिक)',
    tempPwReq: 'अस्थायी पासवर्ड *',
    addOfficerBtn: 'अधिकारी जोड़ें',
    officerCreated: 'अधिकारी खाता बनाया गया। अगले लॉगिन पर अस्थायी पासवर्ड बदलना होगा।',
    officerUpdated: 'अधिकारी विवरण अपडेट हो गया।',
    pwResetDone: 'अस्थायी पासवर्ड सेट किया गया। अगले लॉगिन पर अधिकारी को पासवर्ड बदलना होगा।',
    nameCol: 'नाम',
    active: 'सक्रिय',
    disabled: 'निष्क्रिय',
    editBtn: 'संपादित करें',
    resetPwBtn: 'पासवर्ड रीसेट',
    disableBtn: 'निष्क्रिय करें',
    enableBtn: 'सक्रिय करें',
    editOfficerTitle: 'अधिकारी विवरण संपादित करें',
    cancel: 'रद्द करें',
    saveChanges: 'बदलाव सहेजें',
    resetPwTitle: 'अधिकारी पासवर्ड रीसेट करें',
    newPwLabel: 'नया पासवर्ड (न्यूनतम 6 अक्षर)',
    newPwMinErr: 'नया पासवर्ड कम से कम 6 अक्षरों का होना चाहिए।',
    deptsPerfTitle: 'विभाग व प्रदर्शन',
    actionCenterTitle: 'कार्रवाई केंद्र',
    backtestTitle: 'पूर्वानुमान सटीकता रिपोर्ट',
    reportsTitle: 'रिपोर्ट',
    reportsDesc: 'सभी विभागों की समेकित साप्ताहिक जिला PDF रिपोर्ट डाउनलोड करें।',
    downloadWeeklyPdf: 'सभी विभागों की साप्ताहिक PDF रिपोर्ट डाउनलोड करें',
    downloadingPdf: 'PDF बन रही है...',
    auditTitle: 'ऑडिट लॉग',
    auditSearchPh: 'शिकायत ID, कर्ता या कार्रवाई से खोजें...',
    allActors: 'सभी',
    officersActor: 'अधिकारी',
    systemActor: 'स्वचालित / AI',
    citizenActor: 'नागरिक',
    refresh: 'रीफ़्रेश करें',
    exportCsv: 'CSV डाउनलोड',
    exportPdf: 'PDF डाउनलोड',
    dateCol: 'दिनांक',
    actorCol: 'कर्ता',
    detailsCol: 'विवरण',
    resolveModalTitle: 'शिकायत समाधान प्रस्तावित करें',
    resolutionNotesLbl: 'आधिकारिक समाधान नोट *',
    afterFixLbl: 'सुधार के बाद फ़ोटो (वैकल्पिक, <= 6 MB)',
    confirmResolveBtn: 'प्रस्तावित समाधान भेजें',
    reassignModalTitle: 'विभाग आवंटित / बदलें',
    selectDept: 'लक्ष्य विभाग चुनें',
    reassignReasonLbl: 'स्थानांतरण कारण *',
    confirmReassignBtn: 'आवंटन पुष्टि करें',
    errLoad: 'प्रशासन डेटा लोड नहीं हो सका।',
    errCreateOfficer: 'अधिकारी खाता नहीं बनाया जा सका।',
    errGeneric: 'कार्य पूरा नहीं हो सका।',
    simClockTitle: 'SLA और एस्केलेशन सिम्युलेटेड घड़ी (केवल प्रशासक)',
    simClockSub: 'सिस्टम समय बदले बिना किसी भी दिनांक/समय पर एस्केलेशन जांच चलाएं।',
    simClockLbl: 'सिम्युलेटेड दिनांक/समय (as_of)',
    simRunBtn: 'शेड्यूलर चलाएं',
    simRunning: 'जांच चल रही है...',
    simDone: (n, t) => `जांच पूर्ण (${t}): ${n} एस्केलेशन स्तर आगे बढ़े।`,
  },
};

export default function AdminApp2({ currentUser, departments = [], onRefreshMasterData, onLogout }) {
  const { lang, notify, confirmAction } = useUi();
  const c = COPY[lang] || COPY.en;

  const [nav, setNav] = useState('home');
  const [tickets, setTickets] = useState([]);
  const [deptList, setDeptList] = useState(Array.isArray(departments) ? departments : []);
  const [officers, setOfficers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [showProfile, setShowProfile] = useState(false);

  // Complaint filters & detail
  const [search, setSearch] = useState('');
  const [filterKind, setFilterKind] = useState('all');
  const activeDetailRef = useRef(null);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [locationTicket, setLocationTicket] = useState(null);
  const [resolveModal, setResolveModal] = useState(null);
  const [resolutionText, setResolutionText] = useState('');
  const [afterFixPhoto, setAfterFixPhoto] = useState('');
  const [reassignModal, setReassignModal] = useState(null);
  const [targetDept, setTargetDept] = useState('');
  const [reassignNotes, setReassignNotes] = useState('');

  // Create officer / field worker form
  const [offName, setOffName] = useState('');
  const [offRole, setOffRole] = useState('officer');
  const [offDept, setOffDept] = useState(departments[0]?.department_id || 'D001');
  const [customDeptName, setCustomDeptName] = useState('');
  const [offUser, setOffUser] = useState('');
  const [offPhone, setOffPhone] = useState('');
  const [offPw, setOffPw] = useState('');

  // Edit officer modal
  const [editingOfficer, setEditingOfficer] = useState(null);
  const [editForm, setEditForm] = useState({ name: '', department_id: '', phone: '', username: '' });

  // Audit & reports
  const [auditSearch, setAuditSearch] = useState('');
  const [auditActor, setAuditActor] = useState('ALL');
  const [downloadingPdf, setDownloadingPdf] = useState(false);

  // E7 Admin Simulated Clock
  const [simAsOf, setSimAsOf] = useState('');
  const [simBusy, setSimBusy] = useState(false);
  const [slaExtRequests, setSlaExtRequests] = useState([]);
  const [extBusyId, setExtBusyId] = useState(null);
  const [reportPeriod, setReportPeriod] = useState('weekly');
  const [reportDept, setReportDept] = useState('');

  useEffect(() => {
    if (Array.isArray(departments) && departments.length > 0) {
      setDeptList(departments);
    }
  }, [departments]);

  const loadAll = async () => {
    setError('');
    try {
      const [tRes, oRes, aRes, deptsRes, extRes] = await Promise.all([
        fetchLiveGrievances(),
        fetchAdminOfficers(),
        fetchAuditLogs({ limit: 120 }),
        fetchDepartments().catch(() => null),
        fetchSlaExtensions({ status: 'PENDING' }).catch(() => []),
      ]);
      if (Array.isArray(deptsRes)) setDeptList(deptsRes);
      setTickets(Array.isArray(tRes) ? tRes : []);
      setOfficers(Array.isArray(oRes) ? oRes : []);
      setAuditLogs(Array.isArray(aRes) ? aRes : []);
      setSlaExtRequests(Array.isArray(extRes) ? extRes : []);
      fetchPerformanceLeaderboard().catch(() => []);
    } catch (err) {
      setError(err?.message || c.errLoad);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (nav === 'home' || nav === 'complaints' || nav === 'officers') {
      loadAll();
    }
  }, [nav]);

  useEffect(() => {
    const onFocusOrVisible = () => {
      if (document.visibilityState === 'visible') loadAll();
    };
    window.addEventListener('focus', onFocusOrVisible);
    document.addEventListener('visibilitychange', onFocusOrVisible);
    return () => {
      window.removeEventListener('focus', onFocusOrVisible);
      document.removeEventListener('visibilitychange', onFocusOrVisible);
    };
  }, []);

  useEffect(() => {
    const onAndroidBack = (e) => {
      if (resolveModal) {
        setResolveModal(null);
        e.preventDefault();
      } else if (reassignModal) {
        setReassignModal(null);
        e.preventDefault();
      } else if (editingOfficer) {
        setEditingOfficer(null);
        e.preventDefault();
      } else if (locationTicket) {
        setLocationTicket(null);
        e.preventDefault();
      } else if (showProfile) {
        setShowProfile(false);
        e.preventDefault();
      } else if (nav === 'detail') {
        setSelectedTicket(null);
        setNav('complaints');
        e.preventDefault();
      } else if (nav !== 'home') {
        setNav('home');
        e.preventDefault();
      }
    };
    window.addEventListener('samadhan:android-back', onAndroidBack);
    return () => window.removeEventListener('samadhan:android-back', onAndroidBack);
  }, [resolveModal, reassignModal, editingOfficer, locationTicket, showProfile, nav]);

  const matchesFilterKind = (t, kind) => {
    if (kind === 'unassigned') return !t.department_id || t.status === 'Pending Assignment';
    if (kind === 'open') return !isTicketResolved(t) && !isAwaitingConfirmation(t);
    if (kind === 'due_soon') {
      if (isTicketResolved(t)) return false;
      const m = getDeadlineMetrics(t);
      return t.sla_alert_tier === 'ORANGE' || m.kind === 'due_today';
    }
    if (kind === 'overdue') return !isTicketResolved(t) && getDeadlineMetrics(t).kind === 'overdue';
    if (kind === 'review') return t.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' || t.status === 'Flagged - Spam Review';
    if (kind === 'resolved') return isTicketResolved(t);
    return true;
  };

  const openFilteredComplaints = (kind) => {
    setSearch('');
    setFilterKind(kind);
    setNav('complaints');
  };

  const counts = useMemo(() => ({
    all: tickets.length,
    open: tickets.filter((t) => matchesFilterKind(t, 'open')).length,
    due_soon: tickets.filter((t) => matchesFilterKind(t, 'due_soon')).length,
    overdue: tickets.filter((t) => matchesFilterKind(t, 'overdue')).length,
    review: tickets.filter((t) => matchesFilterKind(t, 'review')).length,
    resolved: tickets.filter((t) => matchesFilterKind(t, 'resolved')).length,
    unassigned: tickets.filter((t) => matchesFilterKind(t, 'unassigned')).length,
  }), [tickets]);

  const urgentCounts = {
    unassigned: counts.unassigned,
    overdue: counts.overdue,
    review: counts.review,
  };

  const deptRows = useMemo(() => {
    const map = {};
    for (const t of tickets) {
      const id = t.department_id || 'Unassigned';
      const name = getDepartmentName(t, deptList, c.unassigned);
      if (!map[id]) map[id] = { id, name, total: 0, overdue: 0 };
      map[id].total += 1;
      if (getDeadlineMetrics(t).kind === 'overdue') map[id].overdue += 1;
    }
    return Object.values(map);
  }, [tickets, deptList, c.unassigned]);

  const ageRows = useMemo(() => {
    const suffix = lang === 'mr' ? 'दिवस' : lang === 'hi' ? 'दिन' : 'days';
    const buckets = {
      [`0-2 ${suffix}`]: 0,
      [`3-7 ${suffix}`]: 0,
      [`8-14 ${suffix}`]: 0,
      [`15+ ${suffix}`]: 0,
    };
    for (const t of tickets) {
      const b = getAgeBucket(t, lang);
      buckets[b] = (buckets[b] || 0) + 1;
    }
    return Object.entries(buckets);
  }, [tickets, lang]);

  const filteredTickets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return tickets.filter((t) => {
      if (!matchesFilterKind(t, filterKind)) return false;
      if (q) {
        const hay = [t.grievance_id, t.ai_summary, t.complaint_text, t.department_name, getDepartmentName(t, deptList, ''), t.department_id, t.broad_location_taluka]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [tickets, search, filterKind, deptList]);

  const filteredAuditLogs = useMemo(() => {
    const q = auditSearch.trim().toLowerCase();
    return auditLogs.filter((l) => {
      const actorStr = String(l.actor || '').toUpperCase();
      if (auditActor === 'OFFICER' && !actorStr.includes('OFFICER') && !actorStr.includes('ADMIN')) return false;
      if (auditActor === 'SYSTEM' && !actorStr.includes('AI') && !actorStr.includes('SYSTEM')) return false;
      if (auditActor === 'CITIZEN' && !actorStr.includes('CITIZEN')) return false;
      if (q) {
        const hay = [l.grievance_id, l.actor, l.tool_action, l.reasoning].filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [auditLogs, auditSearch, auditActor]);

  const openDetail = async (ticketOrId) => {
    const gid = typeof ticketOrId === 'string' ? ticketOrId : ticketOrId?.grievance_id;
    if (!gid) return;
    const localTicket = typeof ticketOrId === 'object' && ticketOrId !== null
      ? ticketOrId
      : tickets.find((t) => t.grievance_id === gid) || null;
    activeDetailRef.current = gid;
    setSelectedTicket(localTicket);
    setDetailError('');
    setDetailLoading(true);
    setNav('detail');
    try {
      const fresh = await fetchGrievanceById(gid);
      if (activeDetailRef.current === gid) setSelectedTicket(fresh);
      if (fresh && fresh.grievance_id) {
        setTickets((prev) => {
          const idx = prev.findIndex((t) => t.grievance_id === fresh.grievance_id);
          if (idx === -1) return prev;
          const next = [...prev];
          next[idx] = { ...next[idx], ...fresh };
          return next;
        });
      }
    } catch (err) {
      if (activeDetailRef.current === gid) setDetailError(err?.message || c.errLoad);
    } finally {
      if (activeDetailRef.current === gid) setDetailLoading(false);
    }
  };

  const handleCreateOfficer = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    const mappedRole = offRole.startsWith('supervisor') ? 'supervisor' : offRole;
    const mappedDept = offRole === 'supervisor_all' ? '__ALL__' : offDept;
    try {
      await createOfficerAccount({
        name: offName.trim(),
        role: mappedRole,
        department_id: mappedDept,
        department_name: mappedDept === '__CUSTOM__' ? customDeptName.trim() : undefined,
        username: offUser.trim() || undefined,
        phone: offPhone.trim() || undefined,
        temporary_password: offPw,
        force_password_change: true,
      });
      setOffName(''); setOffRole('officer'); setOffUser(''); setOffPhone(''); setOffPw(''); setCustomDeptName('');
      if (offDept === '__CUSTOM__') setOffDept(departments[0]?.department_id || 'D001');
      setNotice(c.officerCreated);
      await loadAll();
    } catch (err) {
      setError(err?.message || c.errCreateOfficer);
    }
  };

  const handleSaveOfficerEdit = async (e) => {
    e.preventDefault();
    if (!editingOfficer) return;
    setError('');
    try {
      await updateOfficerAccount(editingOfficer.user_id, {
        name: editForm.name.trim(),
        department_id: editForm.department_id,
        phone: editForm.phone.trim(),
        username: editForm.username.trim(),
      });
      setNotice(c.officerUpdated);
      setEditingOfficer(null);
      await loadAll();
    } catch (err) {
      setError(err?.message || c.errGeneric);
    }
  };

  const handleResolveSubmit = async (e) => {
    e.preventDefault();
    if (!resolveModal || !resolutionText.trim()) return;
    try {
      const updated = await updateGrievanceStatus(resolveModal.grievance_id, {
        status: 'Resolved',
        actor: 'HUMAN_OFFICER',
        resolution_text: resolutionText.trim(),
        supporting_photo_url: afterFixPhoto || undefined,
      });
      if (afterFixPhoto && !(resolveModal.sensitive || resolveModal.identity_hiding)) {
        await addTimelineMilestone(resolveModal.grievance_id, {
          new_status: 'Proposed Resolved',
          stage_name: 'After-Fix Photo (Proposed Resolved)',
          description: resolutionText.trim(),
          supporting_photo_url: afterFixPhoto,
          updated_by: currentUser?.name || 'Admin',
          updated_by_role: 'ADMIN',
          is_public: true,
        }).catch(() => {});
      }
      setSelectedTicket(updated);
      setResolveModal(null);
      setResolutionText('');
      setAfterFixPhoto('');
      await loadAll();
    } catch (err) {
      notify({ type: 'error', message: err?.message || c.errGeneric });
    }
  };

  const handleReassignSubmit = async (e) => {
    e.preventDefault();
    if (!reassignModal || !targetDept || !reassignNotes.trim()) return;
    try {
      await assignGrievance(reassignModal.grievance_id, { department_id: targetDept, officer_notes: reassignNotes.trim() });
      const gid = reassignModal.grievance_id;
      setReassignModal(null);
      setTargetDept('');
      setReassignNotes('');
      await loadAll();
      await openDetail(gid);
    } catch (err) {
      notify({ type: 'error', message: err?.message || c.errGeneric });
    }
  };

  const renderContent = () => {
    if (nav === 'home') {
      const summaryRows = [
        [c.totalComplaints, counts.all, 'all'],
        [c.open, counts.open, 'open'],
        [c.dueSoon, counts.due_soon, 'due_soon'],
        [c.overdue, counts.overdue, 'overdue'],
        [c.review, counts.review, 'review'],
        [c.resolved, counts.resolved, 'resolved'],
      ];
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-6">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-9 rounded-sm bg-[#E8C15A] flex-shrink-0" aria-hidden="true" />
            <div>
              <div className="text-xs font-medium text-[#556466]">{c.adminSubtitle}</div>
              <h1
                className="text-2xl font-bold text-[#073B3E] leading-tight"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                {c.adminHome}
              </h1>
            </div>
          </div>
          {error && <p role="alert" className="p-3 bg-[#FEF2F2] border border-[#E8B4B4] rounded-sm text-sm text-[#991B1B] font-semibold">{error}</p>}

          {slaExtRequests.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xs font-bold uppercase tracking-wider text-[#556466]">
                Pending SLA Deadline Extension Requests ({slaExtRequests.length})
              </h2>
              <div className="bg-white border border-[#DCE3E3] rounded-sm divide-y divide-[#E6ECEC]">
                {slaExtRequests.map((req) => {
                  const curStr = req.current_due_date ? String(req.current_due_date).slice(0, 10) : '—';
                  const propStr = req.proposed_due_date ? String(req.proposed_due_date).slice(0, 10) : '—';
                  const curMs = req.current_due_date ? Date.parse(String(req.current_due_date).replace(' ', 'T')) : NaN;
                  const propMs = req.proposed_due_date ? Date.parse(String(req.proposed_due_date).replace(' ', 'T')) : NaN;
                  const extDays = Number.isFinite(curMs) && Number.isFinite(propMs) ? Math.max(1, Math.round((propMs - curMs) / 86400000)) : null;
                  return (
                  <div key={req.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-1 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-bold text-[#073B3E]">{req.grievance_id}</span>
                        <span className="px-2 py-0.5 rounded bg-[#FEF3C7] text-[#92400E] font-bold">
                          {req.department_name || req.department_id || 'Department'}
                        </span>
                        <span className="text-[#556466]">
                          Requested by <strong>{req.requested_by_name || req.requested_by_id}</strong>
                        </span>
                      </div>
                      <p className="text-[#202B2C] font-medium">{req.reason}</p>
                      <div className="text-[#556466] font-mono flex flex-wrap items-center gap-1.5">
                        <span>Current: <strong>{curStr}</strong></span>
                        <span>→</span>
                        <span>Proposed: <strong className="text-[#073B3E]">{propStr}</strong></span>
                        {extDays !== null && (
                          <span className="px-1.5 py-0.5 rounded bg-[#E0F2FE] text-[#0369A1] font-sans font-bold text-[11px]">
                            +{extDays} {extDays === 1 ? 'day' : 'days'} extension
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => openDetail(req.grievance_id)}
                        className="h-9 px-3 border border-[#073B3E] text-[#073B3E] hover:bg-[#F4F7F7] rounded-sm text-xs font-bold cursor-pointer"
                      >
                        View Case
                      </button>
                      <button
                        type="button"
                        disabled={extBusyId === req.id}
                        onClick={async () => {
                          setExtBusyId(req.id);
                          setError('');
                          setNotice('');
                          try {
                            await decideSlaExtension(req.id, {
                              decision: 'APPROVED',
                              note: 'Approved by Admin due to valid operational/material constraint.',
                            });
                            setNotice(`Approved SLA extension for ${req.grievance_id}. Concerned citizen notified.`);
                            await loadAll();
                          } catch (err) {
                            setError(err?.message || c.errGeneric);
                          } finally {
                            setExtBusyId(null);
                          }
                        }}
                        className="h-9 px-3 bg-[#073B3E] text-white hover:bg-[#0B5357] rounded-sm text-xs font-bold cursor-pointer disabled:opacity-50"
                      >
                        Approve & Notify Citizen
                      </button>
                      <button
                        type="button"
                        disabled={extBusyId === req.id}
                        onClick={async () => {
                          setExtBusyId(req.id);
                          setError('');
                          setNotice('');
                          try {
                            await decideSlaExtension(req.id, {
                              decision: 'REJECTED',
                              note: 'Rejected by Admin — continue within existing SLA.',
                            });
                            setNotice(`Rejected SLA extension for ${req.grievance_id}.`);
                            await loadAll();
                          } catch (err) {
                            setError(err?.message || c.errGeneric);
                          } finally {
                            setExtBusyId(null);
                          }
                        }}
                        className="h-9 px-3 border border-[#CBD5D7] text-[#991B1B] hover:bg-[#FEF2F2] rounded-sm text-xs font-bold cursor-pointer disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                  );
                })}
              </div>
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-xs font-bold uppercase tracking-wider text-[#556466]">{c.urgentTitle}</h2>
            <div className="bg-white border border-[#DCE3E3] rounded-sm p-4 flex flex-wrap items-end justify-between gap-3">
              <div className="space-y-1">
                <div className="text-sm font-bold text-[#073B3E]">{c.simClockTitle}</div>
                <p className="text-xs text-[#556466]">{c.simClockSub}</p>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <div>
                  <label className="block text-xs font-bold text-[#073B3E] mb-1">{c.simClockLbl}</label>
                  <input
                    type="text"
                    placeholder="2026-12-30T18:00:00"
                    value={simAsOf}
                    onChange={(e) => setSimAsOf(e.target.value)}
                    className="min-h-[40px] px-3 py-1.5 border border-[#CBD5D7] rounded-sm text-xs font-mono bg-white"
                  />
                </div>
                <button
                  type="button"
                  disabled={simBusy}
                  onClick={async () => {
                    setSimBusy(true);
                    setError('');
                    setNotice('');
                    try {
                      const res = await runSlaScheduler(simAsOf.trim() || null);
                      setNotice(c.simDone(res?.ladder_escalations_count ?? 0, res?.as_of || res?.timestamp || 'now'));
                      await loadAll();
                    } catch (err) {
                      setError(err?.message || c.errGeneric);
                    } finally {
                      setSimBusy(false);
                    }
                  }}
                  className="min-h-[40px] px-4 py-2 bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-bold rounded-sm cursor-pointer disabled:opacity-60"
                >
                  {simBusy ? c.simRunning : c.simRunBtn}
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <button
                type="button"
                onClick={() => openFilteredComplaints('unassigned')}
                aria-label={`${c.unassignedDepts}: ${urgentCounts.unassigned}`}
                className="p-4 rounded-sm bg-white border-l-4 border-l-[#073B3E] hover:bg-[#F8FAFA] transition-colors text-left cursor-pointer"
              >
                <div className="text-xs font-medium text-[#556466]">{c.unassignedDepts}</div>
                <div className="text-3xl font-bold text-[#073B3E] mt-1 font-mono tabular-nums">{urgentCounts.unassigned}</div>
              </button>
              <button
                type="button"
                onClick={() => openFilteredComplaints('overdue')}
                aria-label={`${c.slaBreaches}: ${urgentCounts.overdue}`}
                className="p-4 rounded-sm bg-white border-l-4 border-l-[#D32F2F] hover:bg-[#FEF2F2] transition-colors text-left cursor-pointer"
              >
                <div className="text-xs font-medium text-[#556466]">{c.slaBreaches}</div>
                <div className="text-3xl font-bold text-[#D32F2F] mt-1 font-mono tabular-nums">{urgentCounts.overdue}</div>
              </button>
              <button
                type="button"
                onClick={() => openFilteredComplaints('review')}
                aria-label={`${c.spamBacklog}: ${urgentCounts.review}`}
                className="p-4 rounded-sm bg-white border-l-4 border-l-[#E8C15A] hover:bg-[#FFFBEB] transition-colors text-left cursor-pointer"
              >
                <div className="text-xs font-medium text-[#556466]">{c.spamBacklog}</div>
                <div className="text-3xl font-bold text-[#8A5A00] mt-1 font-mono tabular-nums">{urgentCounts.review}</div>
              </button>
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="text-xs font-bold uppercase tracking-wider text-[#556466]">{c.atAGlance}</h2>
            <div className="flex flex-wrap items-center gap-2">
              {summaryRows.map(([label, val, kind]) => (
                <button
                  key={kind}
                  type="button"
                  onClick={() => openFilteredComplaints(kind)}
                  aria-label={`${label}: ${val}`}
                  className="h-9 px-3.5 rounded-full bg-white hover:bg-[#073B3E] hover:text-white text-[#202B2C] text-xs font-semibold inline-flex items-center gap-2 cursor-pointer transition-colors"
                >
                  <span>{label}</span>
                  <span className="font-mono font-bold tabular-nums opacity-80">{val}</span>
                </button>
              ))}
            </div>
          </section>

          <section className="bg-white rounded-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E6ECEC]">
              <h2 className="text-sm font-bold text-[#073B3E]">{c.deptWiseTitle}</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-[#F8FAFA] text-[#556466] text-xs uppercase tracking-wider border-b border-[#E6ECEC]">
                  <tr>
                    <th className="py-2.5 px-4 font-semibold">{c.deptCol}</th>
                    <th className="py-2.5 px-4 font-semibold text-right">{c.totalCol}</th>
                    <th className="py-2.5 px-4 font-semibold text-right">{c.overdueCol}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F1]">
                  {deptRows.map((r) => (
                    <tr key={r.id} className="hover:bg-[#F8FAFA] transition-colors">
                      <td className="py-3 px-4 font-semibold text-[#073B3E]">{r.name}</td>
                      <td className="py-3 px-4 text-right font-mono tabular-nums">{r.total}</td>
                      <td className="py-3 px-4 text-right font-mono tabular-nums text-[#D32F2F] font-semibold">{r.overdue}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="bg-white rounded-sm border border-[#DCE3E3] overflow-hidden max-w-lg">
            <div className="px-4 py-3 border-b border-[#E6ECEC]">
              <h2 className="text-sm font-bold text-[#073B3E]">{c.ageWiseTitle}</h2>
              <p className="text-xs text-[#556466] mt-0.5">
                {lang === 'mr'
                  ? 'तक्रार दाखल झाल्यापासून किती दिवस झाले आहेत'
                  : lang === 'hi'
                    ? 'शिकायत दर्ज होने के बाद से बीते दिनों का वितरण'
                    : 'How many days have elapsed since each complaint was filed'}
              </p>
            </div>
            <div className="p-4 space-y-3">
              {ageRows.map(([bucket, count], idx) => {
                const totalTickets = tickets.length || 1;
                const pct = Math.round((count / totalTickets) * 100);
                const barColor =
                  idx === 0 ? 'bg-[#0F766E]' :
                  idx === 1 ? 'bg-[#2563EB]' :
                  idx === 2 ? 'bg-[#D97706]' :
                  'bg-[#DC2626]';
                return (
                  <div key={bucket} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-[#073B3E]">{bucket}</span>
                      <span className="font-mono font-bold text-[#202B2C]">
                        {count} <span className="text-[#556466] font-normal">({pct}%)</span>
                      </span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-[#EDF1F1] overflow-hidden">
                      <div className={`h-full rounded-full ${barColor}`} style={{ width: `${Math.max(count > 0 ? 4 : 0, pct)}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      );
    }

    if (nav === 'detail') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6">
          <ComplaintDetailsView
            ticket={selectedTicket}
            departments={deptList}
            currentUser={currentUser}
            detailLoading={detailLoading}
            detailError={detailError}
            onRetry={() => activeDetailRef.current && openDetail(activeDetailRef.current)}
            onBack={() => { setSelectedTicket(null); setNav('complaints'); }}
            onViewLocation={setLocationTicket}
            onResolve={setResolveModal}
            onReassign={setReassignModal}
            onAudit={(gid) => { setAuditSearch(gid || ''); setNav('audit'); }}
            onConfirmGroup={async (tk) => {
              const target = tk.suggested_incident_id || `INC-${tk.grievance_id}`;
              const updated = await confirmIncidentGroup(tk.grievance_id, { incident_group_id: target });
              setSelectedTicket(updated);
              await loadAll();
            }}
            onStatusChange={async (tk, st) => {
              const updated = await updateGrievanceStatus(tk.grievance_id, { status: st, actor: 'HUMAN_OFFICER' });
              setSelectedTicket(updated);
              await loadAll();
            }}
            onReleaseSpam={async (tk) => {
              const updated = await releaseFlaggedGrievance(tk.grievance_id);
              setSelectedTicket(updated);
              await loadAll();
            }}
            onRejectSpam={async (tk) => {
              const updated = await updateGrievanceStatus(tk.grievance_id, {
                status: 'Rejected - Spam',
                actor: 'HUMAN_OFFICER',
                resolution_text: 'Confirmed invalid/spam after human review.',
              });
              setSelectedTicket(updated);
              await loadAll();
            }}
            onAddNote={() => loadAll()}
          />
        </div>
      );
    }

    if (nav === 'complaints') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setNav('home')}
                className="h-9 px-3 rounded-sm border border-[#CBD5D7] bg-white hover:bg-[#F4F7F7] text-[#073B3E] text-xs font-semibold cursor-pointer transition-colors"
              >
                {c.backBtn}
              </button>
              <h1
                className="text-2xl font-bold text-[#073B3E]"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                {c.allComplaintsTitle}
              </h1>
            </div>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={c.searchPh}
              className="flex-1 min-w-[220px] h-10 px-3.5 border border-[#CBD5D7] rounded-sm bg-white text-sm focus:outline-none focus:border-[#073B3E] focus:ring-1 focus:ring-[#073B3E]"
            />
            <select
              value={filterKind}
              onChange={(e) => setFilterKind(e.target.value)}
              className="h-10 px-3 border border-[#CBD5D7] rounded-sm bg-white text-sm focus:outline-none focus:border-[#073B3E]"
            >
              <option value="all">{c.all} ({counts.all})</option>
              <option value="unassigned">{c.unassigned} ({counts.unassigned})</option>
              <option value="open">{c.open} ({counts.open})</option>
              <option value="due_soon">{c.dueSoon} ({counts.due_soon})</option>
              <option value="overdue">{c.overdue} ({counts.overdue})</option>
              <option value="review">{c.review} ({counts.review})</option>
              <option value="resolved">{c.resolved} ({counts.resolved})</option>
            </select>
          </div>
          {filteredTickets.length === 0 ? (
            <p className="p-6 bg-white rounded-sm text-sm text-[#556466]">{c.noMatch}</p>
          ) : (
            <div className="overflow-x-auto bg-white rounded-sm border border-[#DCE3E3]">
              <table className="w-full text-sm text-left border-collapse">
                <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
                  <tr className="text-xs uppercase tracking-wider">
                    <th className="py-2.5 px-3 font-bold whitespace-nowrap">{c.numberCol}</th>
                    <th className="py-2.5 px-3 font-bold">{c.summaryCol}</th>
                    <th className="py-2.5 px-3 font-bold whitespace-nowrap">{c.deptCol}</th>
                    <th className="py-2.5 px-3 font-bold whitespace-nowrap">{c.deadlineCol}</th>
                    <th className="py-2.5 px-3 font-bold whitespace-nowrap">{c.statusCol}</th>
                    <th className="py-2.5 px-3 font-bold text-right whitespace-nowrap">{c.actionCol}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6ECEC]">
                  {filteredTickets.map((t) => {
                    const dueDate = getFormattedDueDate(t);
                    return (
                      <tr key={t.grievance_id} className="hover:bg-[#F8FAFA] transition-colors">
                        <td className="py-3 px-3 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => openDetail(t)}
                            className="px-2 py-0.5 rounded-sm bg-[#F2F6F6] border border-[#CBD7D7] text-[#073B3E] font-mono text-xs font-bold hover:bg-[#E8C15A] cursor-pointer transition-colors"
                          >
                            {t.grievance_id}
                          </button>
                        </td>
                        <td className="py-3 px-3 max-w-[260px] truncate text-[13px] text-[#202B2C]">{t.ai_summary || t.complaint_text}</td>
                        <td className="py-3 px-3 text-xs text-[#334144] whitespace-nowrap">{getDepartmentName(t, deptList, '—')}</td>
                        <td className={`py-3 px-3 text-xs whitespace-nowrap ${getDeadlineColorClass(t)}`}>
                          <div>{getDeadlinePhrase(t, lang)}</div>
                          {dueDate && <div className="text-[11px] font-mono font-normal text-[#556466]">{dueDate}</div>}
                        </td>
                        <td className="py-3 px-3 text-xs whitespace-nowrap">{getPlainStatusLabel(t.status, lang)}</td>
                        <td className="py-3 px-3 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => openDetail(t)}
                            className="h-8 px-3 rounded-sm bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-semibold cursor-pointer transition-colors"
                          >
                            {c.viewBtn}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (nav === 'officers') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-6">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.officersTitle}</h1>
          </div>
          {notice && <p role="status" className="p-3 bg-[#F0F7F4] border border-[#B7D7C8] text-[#14533D] text-sm font-semibold rounded-sm">{notice}</p>}
          {error && <p role="alert" className="p-3 bg-[#FEF2F2] border border-[#E8B4B4] text-sm font-semibold text-[#991B1B] rounded-sm">{error}</p>}

          <form onSubmit={handleCreateOfficer} className="p-4 bg-white border border-[#DCE3E3] rounded-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div>
              <label htmlFor="adm2-role" className="block text-xs font-bold text-[#073B3E] mb-1">
                {lang === 'mr' ? 'भूमिका *' : lang === 'hi' ? 'भूमिका *' : 'Role *'}
              </label>
              <select id="adm2-role" value={offRole} onChange={(e) => setOffRole(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm">
                <option value="officer">{lang === 'mr' ? 'विभाग अधिकारी (Officer)' : lang === 'hi' ? 'विभाग अधिकारी (Officer)' : 'Department Officer'}</option>
                <option value="field_worker">{lang === 'mr' ? 'फील्ड वर्कर (Field Worker)' : lang === 'hi' ? 'फ़ील्ड वर्कर (Field Worker)' : 'Field Worker'}</option>
                <option value="supervisor_dept">Departmental Supervisor (Single Dept)</option>
                <option value="supervisor_all">All-Department Supervisor (District)</option>
              </select>
            </div>
            <div>
              <label htmlFor="adm2-name" className="block text-xs font-bold text-[#073B3E] mb-1">{c.fullNameReq}</label>
              <input id="adm2-name" required value={offName} onChange={(e) => setOffName(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm" />
            </div>
            <div>
              <label htmlFor="adm2-dept" className="block text-xs font-bold text-[#073B3E] mb-1">{c.deptReq}</label>
              {offRole === 'supervisor_all' ? (
                <div className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-[#F4F7F7] text-sm text-[#073B3E] font-semibold flex items-center">
                  All Departments (District-Wide)
                </div>
              ) : (
                <>
                  <select id="adm2-dept" value={offDept} onChange={(e) => setOffDept(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm">
                    {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
                    {offRole !== 'supervisor_dept' && (
                      <option value="__CUSTOM__">
                        {lang === 'mr' ? '+ नवीन विभाग प्रविष्ट करा...' : lang === 'hi' ? '+ नया विभाग दर्ज करें...' : '+ Enter new department...'}
                      </option>
                    )}
                  </select>
                  {offDept === '__CUSTOM__' && offRole !== 'supervisor_dept' && (
                    <input
                      type="text"
                      required
                      value={customDeptName}
                      onChange={(e) => setCustomDeptName(e.target.value)}
                      placeholder={lang === 'mr' ? 'विभागाचे नाव टाका' : lang === 'hi' ? 'विभाग का नाम दर्ज करें' : 'Enter department name'}
                      className="mt-2 w-full min-h-[40px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm"
                    />
                  )}
                </>
              )}
            </div>
            <div>
              <label htmlFor="adm2-user" className="block text-xs font-bold text-[#073B3E] mb-1">{c.usernameLbl}</label>
              <input id="adm2-user" value={offUser} onChange={(e) => setOffUser(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm" />
            </div>
            <div>
              <label htmlFor="adm2-phone" className="block text-xs font-bold text-[#073B3E] mb-1">{c.phoneLbl}</label>
              <input id="adm2-phone" value={offPhone} onChange={(e) => setOffPhone(e.target.value)} placeholder={c.phonePh} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm" />
            </div>
            <div>
              <label htmlFor="adm2-pw" className="block text-xs font-bold text-[#073B3E] mb-1">{c.tempPwReq}</label>
              <input id="adm2-pw" type="password" required minLength={6} value={offPw} onChange={(e) => setOffPw(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm" />
            </div>
            <div className="sm:col-span-2 lg:col-span-5 flex justify-end">
              <button type="submit" className="min-h-[44px] px-5 py-2 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold rounded-sm cursor-pointer">
                {c.addOfficerBtn}
              </button>
            </div>
          </form>

          <div className="overflow-x-auto bg-white border border-[#DCE3E3] rounded-sm">
            <table className="w-full text-sm text-left">
              <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
                <tr>
                  <th className="py-2.5 px-4 font-bold">{c.nameCol}</th>
                  <th className="py-2.5 px-4 font-bold">{c.usernameLbl}</th>
                  <th className="py-2.5 px-4 font-bold">{c.phoneLbl}</th>
                  <th className="py-2.5 px-4 font-bold">{c.deptCol}</th>
                  <th className="py-2.5 px-4 font-bold">{c.statusCol}</th>
                  <th className="py-2.5 px-4 font-bold text-right">{c.actionCol}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6ECEC]">
                {officers.map((o) => (
                  <tr key={o.user_id}>
                    <td className="py-2.5 px-4 font-semibold">
                      {o.name}
                      <span className={`ml-2 px-1.5 py-0.5 text-[10px] font-bold rounded-sm uppercase ${
                        o.role === 'field_worker' ? 'bg-amber-100 text-amber-900' :
                        o.role === 'supervisor' ? 'bg-indigo-100 text-indigo-900' :
                        'bg-slate-100 text-slate-700'
                      }`}>
                        {o.role === 'field_worker'
                          ? 'Field Worker'
                          : o.role === 'supervisor'
                            ? (o.department_id ? 'Dept Supervisor' : 'All-Dept Supervisor')
                            : 'Officer'}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 font-mono">{o.username}</td>
                    <td className="py-2.5 px-4 font-mono">{o.phone || '—'}</td>
                    <td className="py-2.5 px-4">{getDepartmentName(o, deptList, '—')}</td>
                    <td className="py-2.5 px-4">{o.is_active ? c.active : c.disabled}</td>
                    <td className="py-2.5 px-4 text-right space-x-3 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingOfficer(o);
                          setEditForm({
                            name: o.name || '',
                            department_id: o.department_id || (departments[0]?.department_id || 'D001'),
                            phone: o.phone || '',
                            username: o.username || '',
                          });
                        }}
                        className="text-[#073B3E] font-bold underline cursor-pointer"
                      >
                        {c.editBtn}
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          const ok = await confirmAction({
                            title: `${o.is_active ? c.disableBtn : c.enableBtn} · @${o.username}`,
                            message: `${o.name} (@${o.username})`,
                            confirmLabel: o.is_active ? c.disableBtn : c.enableBtn,
                            tone: o.is_active ? 'danger' : 'success',
                          });
                          if (!ok?.confirmed) return;
                          await toggleOfficerStatus(o.user_id, !o.is_active);
                          await loadAll();
                        }}
                        className="text-[#073B3E] font-bold underline cursor-pointer"
                      >
                        {o.is_active ? c.disableBtn : c.enableBtn}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (nav === 'departments') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.deptsPerfTitle}</h1>
          </div>
          <PerformanceTracker currentUser={currentUser} />
        </div>
      );
    }

    if (nav === 'policy') {
      return (
        <PolicyManagerPanel
          onActivated={async () => {
            await loadAll();
            if (onRefreshMasterData) await onRefreshMasterData();
          }}
        />
      );
    }

    if (nav === 'actions') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.actionCenterTitle}</h1>
          </div>
          <ActionCenter />
        </div>
      );
    }

    if (nav === 'backtest') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.backtestTitle}</h1>
          </div>
          <SLABacktestProof />
        </div>
      );
    }

    if (nav === 'reports') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.reportsTitle}</h1>
          </div>
          <p className="text-sm text-[#4A5B5E]">{c.reportsDesc}</p>
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Report department"
              value={reportDept}
              onChange={(e) => setReportDept(e.target.value)}
              className="min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm font-semibold text-[#073B3E]"
            >
              <option value="">All Departments</option>
              {deptList.map((d) => (
                <option key={d.department_id} value={d.department_id}>{d.department_name}</option>
              ))}
            </select>
            <select
              aria-label="Report period"
              value={reportPeriod}
              onChange={(e) => setReportPeriod(e.target.value)}
              className="min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm font-semibold text-[#073B3E]"
            >
              <option value="weekly">Weekly (Last 7 Days)</option>
              <option value="monthly">Monthly (Last 30 Days)</option>
              <option value="yearly">Yearly (Last 365 Days)</option>
            </select>
            <button
              type="button"
              disabled={downloadingPdf}
              onClick={async () => {
                setDownloadingPdf(true);
                try {
                  await downloadAllDepartmentsWeeklyReport('Nanded District', reportPeriod, reportDept);
                } catch (err) {
                  notify({ type: 'error', message: err?.message || c.errLoad });
                } finally {
                  setDownloadingPdf(false);
                }
              }}
              className="min-h-[44px] px-5 py-2.5 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold rounded-sm cursor-pointer disabled:opacity-60"
            >
              {downloadingPdf ? c.downloadingPdf : `Download ${reportPeriod.charAt(0).toUpperCase() + reportPeriod.slice(1)} PDF`}
            </button>
          </div>
        </div>
      );
    }

    return (
      <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-4">
        <div className="flex items-center gap-3">
          <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
          <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>{c.auditTitle}</h1>
        </div>
        {(() => {
          const transferLogs = auditLogs.filter((l) => l.tool_action === 'OFFICER_REASSIGNED_CASE');
          const bouncedTickets = tickets.filter((t) => Number(t.reassignment_count || 0) > 0);
          if (transferLogs.length === 0 && bouncedTickets.length === 0) return null;
          return (
            <div className="p-4 bg-[#FFFBEB] border border-[#DCE3E3] border-l-4 border-l-[#D97706] rounded-sm space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-[#073B3E]">
                  {lang === 'mr' ? 'अधिकारी हस्तांतरण व कामकाज तपासणी' : lang === 'hi' ? 'अधिकारी ट्रांसफर व कार्यभार ऑडिट' : 'Officer Reassignment / Transfer Audit'}
                </h2>
                <span className="text-xs font-bold text-[#92400E]">
                  {transferLogs.length} officer transfers · {bouncedTickets.length} transferred tickets
                </span>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                {bouncedTickets.slice(0, 8).map((tk) => (
                  <span key={tk.grievance_id} className="px-2 py-1 bg-white border border-[#DCE3E3] rounded-sm font-mono">
                    {tk.grievance_id}: <strong>{tk.reassignment_count}x</strong> ({tk.assigned_officer_name || tk.department_id})
                  </span>
                ))}
              </div>
            </div>
          );
        })()}
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={auditSearch}
            onChange={(e) => setAuditSearch(e.target.value)}
            placeholder={c.auditSearchPh}
            className="flex-1 min-w-[220px] min-h-[42px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm"
          />
          <select
            value={auditActor}
            onChange={(e) => setAuditActor(e.target.value)}
            className="min-h-[42px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white text-sm"
          >
            <option value="ALL">{c.allActors}</option>
            <option value="OFFICER">{c.officersActor}</option>
            <option value="SYSTEM">{c.systemActor}</option>
            <option value="CITIZEN">{c.citizenActor}</option>
          </select>
          <button
            type="button"
            onClick={() => downloadAuditLogExport('csv', {
              grievance_id: auditSearch.trim() || undefined,
              actor: auditActor !== 'ALL' ? auditActor : undefined,
            }).catch((e) => notify({ type: 'error', message: e.message }))}
            className="min-h-[42px] px-4 py-2 border border-[#DCE3E3] rounded-sm text-xs font-bold cursor-pointer bg-white hover:bg-[#F4F7F7] text-[#073B3E]"
          >
            {c.exportCsv}
          </button>
          <button
            type="button"
            onClick={() => downloadAuditLogExport('pdf', {
              grievance_id: auditSearch.trim() || undefined,
              actor: auditActor !== 'ALL' ? auditActor : undefined,
            }).catch((e) => notify({ type: 'error', message: e.message }))}
            className="min-h-[42px] px-4 py-2 border border-[#DCE3E3] rounded-sm text-xs font-bold cursor-pointer bg-white hover:bg-[#F4F7F7] text-[#073B3E]"
          >
            {c.exportPdf}
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="min-h-[42px] px-4 py-2 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] rounded-sm text-xs font-bold cursor-pointer"
          >
            {c.refresh}
          </button>
        </div>
        <div className="overflow-x-auto bg-white border border-[#DCE3E3] rounded-sm">
          <table className="w-full text-sm text-left">
            <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
              <tr>
                <th className="py-2.5 px-4 font-bold">{c.dateCol}</th>
                <th className="py-2.5 px-4 font-bold">{c.actorCol}</th>
                <th className="py-2.5 px-4 font-bold">{c.actionCol}</th>
                <th className="py-2.5 px-4 font-bold">{c.detailsCol}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E6ECEC]">
              {filteredAuditLogs.slice(0, 100).map((log) => (
                <tr key={log.log_id}>
                  <td className="py-2.5 px-4 font-mono text-xs whitespace-nowrap">{log.timestamp}</td>
                  <td className="py-2.5 px-4">{log.actor}</td>
                  <td className="py-2.5 px-4 font-semibold">{log.tool_action}</td>
                  <td className="py-2.5 px-4 max-w-md truncate">{log.reasoning}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  };

  return (
    <GovShell
      currentUser={currentUser}
      navItems={ADMIN_NAV}
      activeNav={nav === 'detail' ? 'complaints' : nav}
      onSelectNav={(id) => { setNotice(''); setError(''); setNav(id); }}
      onOpenProfile={() => setShowProfile(true)}
      onLogout={onLogout}
    >
      {renderContent()}
      <OfficerAccountModal isOpen={showProfile} onClose={() => setShowProfile(false)} currentUser={currentUser} />
      {locationTicket && <LocationDetailsModal ticket={locationTicket} onClose={() => setLocationTicket(null)} />}

      {editingOfficer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleSaveOfficerEdit} className="bg-white rounded-[4px] max-w-md w-full p-5 border border-slate-300 shadow-2xl space-y-3 text-sm">
            <h3 className="font-bold text-base text-[#073B3E]">{c.editOfficerTitle} ({editingOfficer.username})</h3>
            <div>
              <label className="block font-bold text-xs mb-1">{c.fullNameReq}</label>
              <input required value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="w-full min-h-[40px] px-3 py-1.5 border border-slate-300 rounded-[4px]" />
            </div>
            <div>
              <label className="block font-bold text-xs mb-1">{c.deptReq}</label>
              <select value={editForm.department_id} onChange={(e) => setEditForm({ ...editForm, department_id: e.target.value })} className="w-full min-h-[40px] px-3 py-1.5 border border-slate-300 rounded-[4px] bg-white">
                {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
              </select>
            </div>
            <div>
              <label className="block font-bold text-xs mb-1">{c.usernameLbl}</label>
              <input required value={editForm.username} onChange={(e) => setEditForm({ ...editForm, username: e.target.value })} className="w-full min-h-[40px] px-3 py-1.5 border border-slate-300 rounded-[4px]" />
            </div>
            <div>
              <label className="block font-bold text-xs mb-1">{c.phoneLbl}</label>
              <input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} placeholder={c.phonePh} className="w-full min-h-[40px] px-3 py-1.5 border border-slate-300 rounded-[4px]" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditingOfficer(null)} className="min-h-[40px] px-4 py-1.5 border border-[#DCE3E3] bg-white text-[#073B3E] rounded-sm font-semibold cursor-pointer">{c.cancel}</button>
              <button type="submit" className="min-h-[40px] px-4 py-1.5 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] rounded-sm font-bold cursor-pointer">{c.saveChanges}</button>
            </div>
          </form>
        </div>
      )}

      {resolveModal && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleResolveSubmit} className="bg-white rounded-[4px] max-w-md w-full p-5 border border-slate-300 shadow-2xl space-y-3 text-sm">
            <h3 className="font-bold text-base text-[#073B3E]">{c.resolveModalTitle} · {resolveModal.grievance_id}</h3>
            <div>
              <label className="block font-bold text-xs mb-1">{c.resolutionNotesLbl}</label>
              <textarea required rows={3} value={resolutionText} onChange={(e) => setResolutionText(e.target.value)} className="w-full p-2.5 border border-slate-300 rounded-[4px]" />
            </div>
            {!(resolveModal.sensitive || resolveModal.identity_hiding) && (
              <div>
                <label className="block font-bold text-xs mb-1">{c.afterFixLbl}</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    e.target.value = '';
                    if (!file) return;
                    try {
                      const dataUrl = await readAfterFixPhoto(file);
                      setAfterFixPhoto(dataUrl);
                    } catch (err) {
                      notify({ type: 'error', message: err?.message || c.errGeneric });
                    }
                  }}
                  className="text-xs"
                />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setResolveModal(null)} className="min-h-[40px] px-4 py-1.5 border border-[#DCE3E3] bg-white text-[#073B3E] rounded-sm font-semibold cursor-pointer">{c.cancel}</button>
              <button type="submit" className="min-h-[40px] px-4 py-1.5 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] rounded-sm font-bold cursor-pointer">{c.confirmResolveBtn}</button>
            </div>
          </form>
        </div>
      )}

      {reassignModal && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleReassignSubmit} className="bg-white rounded-[4px] max-w-sm w-full p-5 border border-slate-300 shadow-2xl space-y-3 text-sm">
            <h3 className="font-bold text-base text-[#073B3E]">{c.reassignModalTitle} · {reassignModal.grievance_id}</h3>
            <select required value={targetDept} onChange={(e) => setTargetDept(e.target.value)} className="w-full min-h-[40px] px-3 py-1.5 border border-slate-300 rounded-[4px] bg-white">
              <option value="">{c.selectDept}</option>
              {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
            </select>
            <div>
              <label className="block font-bold text-xs mb-1">{c.reassignReasonLbl}</label>
              <textarea required rows={2} value={reassignNotes} onChange={(e) => setReassignNotes(e.target.value)} className="w-full p-2 border border-slate-300 rounded-[4px]" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setReassignModal(null)} className="min-h-[40px] px-4 py-1.5 border border-[#DCE3E3] bg-white text-[#073B3E] rounded-sm font-semibold cursor-pointer">{c.cancel}</button>
              <button type="submit" className="min-h-[40px] px-4 py-1.5 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] rounded-sm font-bold cursor-pointer">{c.confirmReassignBtn}</button>
            </div>
          </form>
        </div>
      )}
    </GovShell>
  );
}
