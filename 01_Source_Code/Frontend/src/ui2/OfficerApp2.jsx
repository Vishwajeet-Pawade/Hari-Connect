import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import {
  Inbox, Copy, MapPin, FileBarChart2, Bell, Download, RefreshCw,
  ArrowLeft, Search, CheckCircle2, Clock, ShieldAlert, Users,
  Menu, X, ChevronLeft, ChevronRight, Star, Calendar, Eye, Filter,
  LayoutGrid, Table2, User, LogOut, Sun, Moon, Trophy, ChevronDown, MoreVertical, AlertCircle
} from 'lucide-react';
import { useUi } from '../context/UiContext';
import ProgressSteps from './ProgressSteps';
import HotspotMap from '../components/HotspotMap';
import PerformanceTracker from '../components/PerformanceTracker';
import ActionCenter from '../components/ActionCenter';
import EvidenceCard from '../components/EvidenceCard';
import EscalationTimelineCard from '../components/EscalationTimelineCard';
import UnmaskQuorumCard from '../components/UnmaskQuorumCard';
import ComplaintReceiptModal from '../components/ComplaintReceiptModal';
import OfficerAccountModal from '../components/OfficerAccountModal';
import LocationDetailsModal from '../components/LocationDetailsModal';
import {
  fetchLiveGrievances, fetchGrievanceById, fetchComplaintTimeline, updateGrievanceStatus,
  assignGrievance, addTimelineMilestone, createInfoRequest, fetchInfoRequests,
  fetchClusterReport, fetchClusterMembers, bulkUpdateCluster, downloadWeeklyReport, downloadAllDepartmentsWeeklyReport,
  downloadAuditLogExport, confirmIncidentGroup, releaseFlaggedGrievance, executeActions, fetchAuditLogs,
  fetchNotifications, fetchSLARisk, fetchSLAPreMortem, fetchDepartments,
  fetchAdminOfficers, createOfficerAccount, updateOfficerAccount, resetOfficerPassword, toggleOfficerStatus,
  fetchDepartmentFieldWorkers, createDepartmentFieldWorker, dispatchToFieldWorker,
  fetchDepartmentTasks, updateLinkedTaskStatus,
  requestSlaExtension, fetchSlaExtensions,
  fetchGrievanceFieldWorkerPhotoRequests, verifyFieldWorkerPhoto, decideSlaExtension
} from '../api';
import { readAfterFixPhoto } from '../utils/afterFixPhoto';
import {
  getDeadlinePhrase, getPlainStatusLabel, getTicketState,
  compareTickets, canOfficerAct, getProgressStepIndex,
  getDepartmentName, getFormattedDueDate
} from './ui2Helpers';

const SIDEBAR_KEY = 'samadhan_officer_sidebar_collapsed';
const PAGE_SIZE = 10;

function parseComplaintHash() {
  const h = window.location.hash || '';
  const m = h.match(/^#\/(?:officer|admin)\/complaints\/([^/?]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

function formatHeaderDate(lang = 'en') {
  const locale = lang === 'mr' ? 'mr-IN' : lang === 'hi' ? 'hi-IN' : 'en-IN';
  try {
    return new Date().toLocaleDateString(locale, {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return new Date().toDateString();
  }
}

const COPY = {
  en: {
    portalTitle: 'Nanded District Grievance Portal',
    officerPortal: 'Officer Portal',
    supervisorPortal: 'District Supervisor Portal',
    seniorPortal: 'Senior Officer Portal',
    lightMode: 'Light',
    darkMode: 'Dark',
    myProfile: 'My Profile',
    accountSettings: 'Account Settings',
    signOut: 'Sign out',
    welcome: 'Welcome,',
    gmsSub: 'Grievance Management System',
    allDepts: 'All Departments',
    nandedDistrict: 'Nanded District',
    navQueue: 'Queue',
    navGroups: 'Duplicate Groups',
    navOfficers: 'Officers',
    navMap: 'Map',
    navPerformance: 'Performance',
    navReports: 'Reports',
    navAlerts: 'Alerts',
    secQueue: 'Complaints Management',
    secQueueSup: 'District Supervisor Overview',
    secQueueSen: 'Senior Officer Escalation Queue',
    secGroups: 'Duplicate Groups',
    secOfficers: 'Department Officers',
    secMap: 'District Map',
    secPerformance: 'Department Performance',
    secAlerts: 'Alerts & Notifications',
    secReports: 'Reports',
    all: 'All',
    needsAction: 'Needs Action',
    reopened: 'Reopened',
    dueSoon: 'Due Soon',
    inProgress: 'In Progress',
    resolved: 'Resolved',
    awaitingCitizen: 'Awaiting citizen',
    searchPh: 'Search ID, complaint, taluka, category...',
    sortPrio: 'Sort: Priority',
    sortNew: 'Sort: Newest',
    allTime: 'All Time',
    today: 'Today',
    last7: 'Last 7 days',
    allTalukas: 'All Talukas',
    allCats: 'All Categories',
    allPrios: 'All Priorities',
    critical: 'Critical',
    high: 'High',
    medium: 'Medium',
    low: 'Low',
    allRouting: 'All Routing',
    autoRouted: 'Auto Routed',
    needsReview: 'Needs Review',
    atRisk: 'At-risk',
    clearFilters: 'Clear Filters',
    viewTable: 'Table',
    viewCards: 'Cards',
    weeklyPdf: 'Weekly PDF',
    refresh: 'Refresh',
    colCaseId: 'Case ID',
    colSummary: 'Summary',
    colDept: 'Department',
    colLoc: 'Location',
    colPrio: 'Priority',
    colDeadline: 'Deadline',
    colStatus: 'Status',
    colAction: 'Action',
    hidden: '[Hidden]',
    view: 'View',
    noMatch: 'No complaints match your filters',
    noTickets: 'No complaints assigned yet.',
    showing: 'Showing',
    of: 'of',
    complaintsWord: 'complaints',
    notifications: 'Notifications',
    viewAll: 'View all',
    noNotifs: 'No new notifications.',
    backToQueue: 'Back to queue',
    notFoundTitle: 'Complaint not found or inaccessible',
    notFoundBody: 'does not exist in your scope or failed to load.',
    retry: 'Retry',
    loadingDetail: 'Loading complete complaint details...',
    protectedBanner: 'Identity hidden — human decision required. Citizen identity, exact locality, GPS, and photos remain masked.',
    reviewBanner: 'Human review required — check policy gate reason below before closing or escalating.',
    reopenedBanner: (n) => `Reopened by citizen — reopen number ${n}.`,
    reopenedSub: 'Please enter a new resolution note before marking this complaint resolved again.',
    locationDetails: 'Location details',
    reassignBtn: 'Reassign',
    prev: 'Previous',
    next: 'Next',
    tabOverview: 'Overview',
    tabEvidence: 'Similar cases and routing decision',
    tabTimeline: 'Timeline and audit',
    citizenLbl: 'Citizen',
    contactLbl: 'Contact',
    priorityLbl: 'Priority & Repeat Stars',
    aiConfLbl: 'Category Match',
    evidenceCompLbl: 'Evidence Completeness',
    policyReasonLbl: 'Policy Gate Reason',
    groupLbl: 'Incident Group',
    englishLbl: 'Complaint Text (English)',
    aiTranslatedBadge: 'AI-translated',
    originalLbl: 'Original Text',
    photoLbl: 'Attached evidence',
    openPdf: 'Open attached PDF',
    slaRiskLbl: 'SLA Risk & Pre-Mortem',
    checkPreMortem: 'Run SLA Pre-Mortem Check',
    checkingPreMortem: 'Analyzing risk...',
    infoReqTitle: 'Citizen Information Requests',
    noInfoReq: 'No information requests sent for this ticket.',
    takeAction: 'Take Action',
    actionLbl: 'Action',
    actResolve: 'Mark as fixed',
    actProgress: 'Mark In progress',
    actNote: 'Add update note',
    actInfo: 'Request more information from citizen',
    actReassign: 'Reassign department',
    actConfirmGroup: 'Confirm duplicate group',
    actReleaseSpam: 'Release flagged complaint',
    actRejectSpam: 'Reject as spam / invalid',
    actExecute: 'Execute autonomous actions',
    actReopen: 'Reopen complaint',
    infoTypeLbl: 'Information type needed',
    infoTypes: {
      LOCATION_TEXT: 'Exact landmark / address text',
      DETAILS: 'Additional written details',
      GPS: 'Live GPS coordinates',
      PHOTO: 'Site photo / document',
    },
    infoProtectedHint: 'GPS and photo requests are disabled on identity-protected complaints.',
    newDeptLbl: 'New department',
    selectDept: 'Select department',
    noteLbl: 'Note / Reason',
    notePh: 'Enter note, resolution details, or reason...',
    afterFixLbl: 'Optional after-fix verification photo (<= 6 MB)',
    afterFixAttached: 'Photo attached:',
    remove: 'Remove',
    saving: 'Saving...',
    submitAction: 'Submit Action',
    receiptQr: 'Receipt & QR',
    waitingCitizen: 'Waiting for the citizen to confirm the fix.',
    resolvedNote: (d) => `This complaint was resolved${d ? ` on ${d}` : ''}. It can only be changed if the citizen reopens it.`,
    feedbackTitle: 'Citizen feedback and disputes',
    disputesCnt: 'Disputes / reopens:',
    repeatsCnt: 'Repeat reminders:',
    ratingLbl: 'Priority stars:',
    resolvedOnLbl: 'Resolved on:',
    noTimeline: 'No timeline entries recorded yet.',
    noDups: 'No duplicate groups detected right now.',
    complaintsCountWord: (n) => (n === 1 ? 'complaint' : 'complaints'),
    confirmGroupBtn: 'Confirm Group',
    openComplaint: 'Open complaint →',
    tabWeekly: 'Weekly report',
    tabActions: 'Action Center',
    tabPerformance: 'Performance',
    tabBacktest: 'Prediction Accuracy Report',
    tabAudit: 'Audit entries',
    weeklyReportTitle: 'Weekly Report',
    weeklySubOfficer: 'Live analytics for your department.',
    weeklySubSup: 'All-departments live district analytics.',
    dlWeeklyPdf: 'Download Weekly PDF',
    dlAllWeeklyPdf: 'Download All-Depts Weekly PDF',
    totalAssigned: 'Total Assigned',
    openActive: 'Open / Active',
    overdueReopened: 'Overdue / Reopened',
    resRate: 'Resolution Rate',
    byPriority: 'By Priority',
    byTaluka: 'By Taluka',
    noLiveYet: 'No live complaints recorded yet.',
    livePerfTitle: 'Live Department Performance',
    livePerfSub: 'Calculated strictly from live grievances.',
    emptyPerfMsg: 'No live complaints assigned yet. Performance metrics will appear here once complaints are received.',
    auditTitle: 'Audit Log',
    auditSub: 'System routing, policy gate, and officer action history.',
    auditSearchPh: 'Search Case ID, rule...',
    allActors: 'All Actors',
    exportCsv: 'Export CSV',
    exportPdf: 'Export PDF',
    noAudit: 'No matching audit entries found.',
    colActor: 'Actor',
    colPolicyRule: 'Policy Rule',
    colReasoning: 'Reasoning',
    noAlerts: 'No unseen alerts or notifications.',
    markSeen: 'Mark as seen',
    openBtn: 'Open complaint',
    fullNameReq: 'Full name *',
    deptReq: 'Department *',
    usernameLbl: 'Username',
    phoneLbl: 'Phone',
    tempPwReq: 'Temporary password *',
    addOfficerBtn: 'Add officer',
    editBtn: 'Edit',
    resetPwBtn: 'Reset Password',
    disableBtn: 'Disable',
    enableBtn: 'Enable',
    activeWord: 'Active',
    disabledWord: 'Disabled',
    editOfficerTitle: 'Edit Officer',
    resetPwTitle: 'Reset Officer Password',
    newPwLbl: 'New Temporary Password (min 6 chars)',
    cancel: 'Cancel',
    saveChanges: 'Save Changes',
    confirmBtn: 'Confirm',
    errNoteReq: 'Please enter a note or reason before submitting.',
    errDeptReq: 'Please choose a department.',
    errLoad: 'Unable to load complaints.',
    errSave: 'Unable to save action.',
    savedResolve: (gid) => `Resolution proposed for ${gid} (awaiting citizen confirmation).`,
    savedProgress: (gid) => `${gid} marked In Progress.`,
    savedReassign: (gid, d) => `${gid} reassigned to ${d}.`,
    savedNote: (gid) => `Update note added to ${gid}.`,
    savedInfo: (gid) => `Information request sent to citizen on ${gid}.`,
    savedReopen: (gid) => `${gid} reopened.`,
    savedGroup: (target, gid) => `Duplicate group ${target} confirmed for ${gid}.`,
    savedRelease: (gid) => `${gid} released from review hold.`,
    savedReject: (gid) => `${gid} marked Rejected - Spam.`,
    savedExecute: (gid) => `Autonomous actions executed for ${gid}.`,
    officerCreated: 'Officer account created. Temporary password must be changed on next login.',
    officerUpdated: 'Officer account updated.',
    pwResetDone: 'Temporary password set. Officer must change password on next login.',
  },
  mr: {
    portalTitle: 'नांदेड जिल्हा तक्रार निवारण पोर्टल',
    officerPortal: 'अधिकारी पोर्टल',
    supervisorPortal: 'जिल्हा पर्यवेक्षक पोर्टल',
    seniorPortal: 'वरिष्ठ अधिकारी पोर्टल',
    lightMode: 'प्रकाश',
    darkMode: 'गडद',
    myProfile: 'माझी प्रोफाइल',
    accountSettings: 'खाते सेटिंग्ज',
    signOut: 'लॉग आउट',
    welcome: 'स्वागत आहे,',
    gmsSub: 'तक्रार निवारण व्यवस्थापन प्रणाली',
    allDepts: 'सर्व विभाग',
    nandedDistrict: 'नांदेड जिल्हा',
    navQueue: 'तक्रार रांग',
    navGroups: 'दुबार गट',
    navOfficers: 'अधिकारी',
    navMap: 'नकाशा',
    navPerformance: 'कामगिरी',
    navReports: 'अहवाल',
    navAlerts: 'सूचना',
    secQueue: 'तक्रारींचे व्यवस्थापन',
    secQueueSup: 'जिल्हा पर्यवेक्षक आढावा',
    secQueueSen: 'वरिष्ठ अधिकारी तक्रार रांग',
    secGroups: 'दुबार तक्रारींचे गट',
    secOfficers: 'विभाग अधिकारी व्यवस्थापन',
    secMap: 'जिल्हा नकाशा',
    secPerformance: 'विभागवार कामगिरी',
    secAlerts: 'सूचना व अलर्ट',
    secReports: 'अहवाल',
    all: 'सर्व',
    needsAction: 'कारवाई आवश्यक',
    reopened: 'पुन्हा उघडलेल्या',
    dueSoon: 'लवकरच मुदत संपणाऱ्या',
    inProgress: 'प्रगतीपथावर',
    resolved: 'निराकरण पूर्ण',
    awaitingCitizen: 'नागरिक प्रतीक्षेत',
    searchPh: 'क्रमांक, तक्रार, तालुका किंवा प्रवर्ग शोधा...',
    sortPrio: 'क्रम: प्राधान्य',
    sortNew: 'क्रम: नवीनतम',
    allTime: 'सर्व काळ',
    today: 'आज',
    last7: 'मागील ७ दिवस',
    allTalukas: 'सर्व तालुके',
    allCats: 'सर्व प्रवर्ग',
    allPrios: 'सर्व प्राधान्य',
    critical: 'अत्यंत तातडीचे',
    high: 'उच्च',
    medium: 'मध्यम',
    low: 'कमी',
    allRouting: 'सर्व मार्ग',
    autoRouted: 'स्वयंचलित वर्ग',
    needsReview: 'तपासणी आवश्यक',
    atRisk: 'जोखमीखालील',
    clearFilters: 'फिल्टर काढा',
    viewTable: 'तक्ता',
    viewCards: 'कार्ड्स',
    weeklyPdf: 'साप्ताहिक PDF',
    refresh: 'ताजे करा',
    colCaseId: 'तक्रार क्र.',
    colSummary: 'सारांश',
    colDept: 'विभाग',
    colLoc: 'ठिकाण',
    colPrio: 'प्राधान्य',
    colDeadline: 'मुदत',
    colStatus: 'स्थिती',
    colAction: 'कृती',
    hidden: '[गोपनीय]',
    view: 'पहा',
    noMatch: 'फिल्टरनुसार कोणतीही तक्रार नाही',
    noTickets: 'अद्याप कोणतीही तक्रार नाही.',
    showing: 'दाखवत आहे',
    of: 'पैकी',
    complaintsWord: 'तक्रारी',
    notifications: 'सूचना',
    viewAll: 'सर्व पहा',
    noNotifs: 'कोणत्याही नवीन सूचना नाहीत.',
    backToQueue: 'तक्रार रांगेकडे परत',
    notFoundTitle: 'तक्रार आढळली नाही किंवा प्रवेश नाकारला',
    notFoundBody: 'तुमच्या अधिकार क्षेत्रात आढळली नाही किंवा लोड होऊ शकली नाही.',
    retry: 'पुन्हा प्रयत्न करा',
    loadingDetail: 'संपूर्ण माहिती लोड होत आहे...',
    protectedBanner: 'ओळख लपवलेली — मानवी निर्णय आवश्यक. नागरिकाचे नाव, संपर्क, नेमके ठिकाण, GPS आणि फोटो गोपनीय आहेत.',
    reviewBanner: 'मानवी पडताळणी आवश्यक — बंद करण्यापूर्वी खालील धोरण तपासणी कारण पहा.',
    reopenedBanner: (n) => `नागरिकाने तक्रार पुन्हा उघडली — पुनरावृत्ती क्र. ${n}.`,
    reopenedSub: 'कृपया पुन्हा निराकरण नोंदवण्यापूर्वी नवीन टीप लिहा.',
    locationDetails: 'ठिकाणाचा तपशील',
    reassignBtn: 'विभाग बदला',
    prev: 'मागील',
    next: 'पुढील',
    tabOverview: 'सविस्तर माहिती',
    tabEvidence: 'समान प्रकरणे व निर्णय',
    tabTimeline: 'कालक्रम व ऑडिट',
    citizenLbl: 'नागरिक',
    contactLbl: 'संपर्क',
    priorityLbl: 'प्राधान्य व तारे',
    aiConfLbl: 'प्रवर्ग जुळणी',
    evidenceCompLbl: 'पुरावा पूर्णता',
    policyReasonLbl: 'धोरण तपासणी कारण',
    groupLbl: 'घटना गट',
    englishLbl: 'तक्रार मजकूर (इंग्रजी)',
    aiTranslatedBadge: 'AI-अनुवादित',
    originalLbl: 'मूळ तक्रार',
    photoLbl: 'जोडलेला पुरावा',
    openPdf: 'जोडलेली PDF उघडा',
    slaRiskLbl: 'SLA धोका आणि पूर्व-विश्लेषण',
    checkPreMortem: 'SLA पूर्व-धोका तपासा',
    checkingPreMortem: 'तपासणी सुरू...',
    infoReqTitle: 'नागरिकाकडे मागितलेली माहिती',
    noInfoReq: 'या तक्रारीवर अद्याप माहिती मागितलेली नाही.',
    takeAction: 'कारवाई करा',
    actionLbl: 'कृती निवडा',
    actResolve: 'दुरुस्त झाले म्हणून नोंदवा (पुष्टी प्रतीक्षेत)',
    actProgress: 'काम सुरू म्हणून नोंदवा',
    actNote: 'प्रगती टीप जोडा',
    actInfo: 'नागरिकाकडे अधिक माहिती मागा',
    actReassign: 'विभाग बदला',
    actConfirmGroup: 'दुबार गट निश्चित करा',
    actReleaseSpam: 'तपासणीतून तक्रार मुक्त करा',
    actRejectSpam: 'स्पॅम / अवैध म्हणून नाकारा',
    actExecute: 'स्वयंचलित कार्यवाही चालवा',
    actReopen: 'तक्रार पुन्हा उघडा',
    infoTypeLbl: 'हवी असलेली माहिती',
    infoTypes: {
      LOCATION_TEXT: 'नेमका परिसर / खूण मजकूर',
      DETAILS: 'अतिरिक्त लेखी तपशील',
      GPS: 'थेट GPS स्थान',
      PHOTO: 'जागेचा फोटो / दस्तऐवज',
    },
    infoProtectedHint: 'ओळख-संरक्षित तक्रारींवर GPS आणि फोटो मागवता येत नाहीत.',
    newDeptLbl: 'नवीन विभाग',
    selectDept: 'विभाग निवडा',
    noteLbl: 'टीप / कारण',
    notePh: 'निवारण तपशील किंवा कारण लिहा...',
    afterFixLbl: 'दुरुस्तीनंतरचा पडताळणी फोटो (ऐच्छिक, <= 6 MB)',
    afterFixAttached: 'फोटो जोडला:',
    remove: 'काढा',
    saving: 'जतन करत आहे...',
    submitAction: 'कृती सबमिट करा',
    receiptQr: 'पावती व QR',
    waitingCitizen: 'नागरिक पुष्टीची प्रतीक्षा आहे.',
    resolvedNote: (d) => `ही तक्रार${d ? ` ${d} रोजी` : ''} सोडवली गेली. नागरिकाने पुन्हा उघडल्यास बदलता येईल.`,
    feedbackTitle: 'नागरिक अभिप्राय व वाद',
    disputesCnt: 'वाद / पुन्हा उघडलेले:',
    repeatsCnt: 'पुनरावृत्ती स्मरणपत्रे:',
    ratingLbl: 'प्राधान्य तारे:',
    resolvedOnLbl: 'सोडवलेली दिनांक:',
    noTimeline: 'अद्याप कालक्रम नोंदी नाहीत.',
    noDups: 'सध्या कोणतेही दुबार गट नाहीत.',
    complaintsCountWord: () => 'तक्रारी',
    confirmGroupBtn: 'गट निश्चित करा',
    openComplaint: 'तक्रार उघडा →',
    tabWeekly: 'साप्ताहिक अहवाल',
    tabActions: 'कृती केंद्र',
    tabPerformance: 'कामगिरी',
    tabBacktest: 'अंदाज अचूकता अहवाल',
    tabAudit: 'ऑडिट नोंदी',
    weeklyReportTitle: 'साप्ताहिक अहवाल',
    weeklySubOfficer: 'तुमच्या विभागाची थेट आकडेवारी.',
    weeklySubSup: 'सर्व विभागांची थेट जिल्हा आकडेवारी.',
    dlWeeklyPdf: 'साप्ताहिक PDF डाउनलोड करा',
    dlAllWeeklyPdf: 'सर्व विभागांचा साप्ताहिक PDF डाउनलोड',
    totalAssigned: 'एकूण नेमलेल्या',
    openActive: 'सक्रिय / प्रलंबित',
    overdueReopened: 'मुदतबाह्य / पुन्हा उघडलेल्या',
    resRate: 'निराकरण दर',
    byPriority: 'प्राधान्यानुसार',
    byTaluka: 'तालुक्यानुसार',
    noLiveYet: 'अद्याप थेट तक्रारी नाहीत.',
    livePerfTitle: 'थेट विभाग कामगिरी',
    livePerfSub: 'केवळ थेट तक्रारींवर आधारित मोजणी.',
    emptyPerfMsg: 'अद्याप थेट तक्रारी नेमलेल्या नाहीत. तक्रारी आल्यावर कामगिरी येथे दिसेल.',
    auditTitle: 'ऑडिट नोंदवही',
    auditSub: 'प्रणाली वर्गीकरण, धोरण तपासणी आणि अधिकारी कृती इतिहास.',
    auditSearchPh: 'तक्रार क्र., नियम शोधा...',
    allActors: 'सर्व घटक',
    exportCsv: 'CSV डाउनलोड',
    exportPdf: 'PDF डाउनलोड',
    noAudit: 'जुळणाऱ्या ऑडिट नोंदी आढळल्या नाहीत.',
    colActor: 'घटक',
    colPolicyRule: 'धोरण नियम',
    colReasoning: 'तपशील / कारण',
    noAlerts: 'कोणत्याही नवीन सूचना नाहीत.',
    markSeen: 'पाहिले म्हणून नोंदवा',
    openBtn: 'तक्रार उघडा',
    fullNameReq: 'पूर्ण नाव *',
    deptReq: 'विभाग *',
    usernameLbl: 'युझरनेम',
    phoneLbl: 'फोन क्रमांक',
    tempPwReq: 'तात्पुरता पासवर्ड *',
    addOfficerBtn: 'अधिकारी जोडा',
    editBtn: 'संपादन',
    resetPwBtn: 'पासवर्ड बदला',
    disableBtn: 'निष्क्रिय करा',
    enableBtn: 'सक्रिय करा',
    activeWord: 'सक्रिय',
    disabledWord: 'निष्क्रिय',
    editOfficerTitle: 'अधिकारी माहिती संपादन',
    resetPwTitle: 'अधिकारी पासवर्ड रीसेट',
    newPwLbl: 'नवीन तात्पुरता पासवर्ड (किमान ६ अक्षरे)',
    cancel: 'रद्द करा',
    saveChanges: 'बदल जतन करा',
    confirmBtn: 'निश्चित करा',
    errNoteReq: 'सबमिट करण्यापूर्वी टीप किंवा कारण लिहा.',
    errDeptReq: 'कृपया विभाग निवडा.',
    errLoad: 'तक्रारी लोड करता आल्या नाहीत.',
    errSave: 'कृती जतन करता आली नाही.',
    savedResolve: (gid) => `${gid} दुरुस्त म्हणून नोंदवले (नागरिक पुष्टी प्रतीक्षेत).`,
    savedProgress: (gid) => `${gid} प्रगतीपथावर नोंदवले.`,
    savedReassign: (gid, d) => `${gid} विभाग ${d} कडे वर्ग केले.`,
    savedNote: (gid) => `${gid} वर प्रगती टीप जोडली.`,
    savedInfo: (gid) => `${gid} वर नागरिकाला माहिती विनंती पाठवली.`,
    savedReopen: (gid) => `${gid} पुन्हा उघडली.`,
    savedGroup: (target, gid) => `${gid} साठी गट ${target} निश्चित केला.`,
    savedRelease: (gid) => `${gid} तपासणी रोखण्यातून मुक्त केले.`,
    savedReject: (gid) => `${gid} स्पॅम म्हणून नाकारले.`,
    savedExecute: (gid) => `${gid} साठी स्वयंचलित कार्यवाही पूर्ण झाली.`,
    officerCreated: 'अधिकारी खाते तयार झाले. पुढील लॉगिनला पासवर्ड बदलावा लागेल.',
    officerUpdated: 'अधिकाऱ्याची माहिती अद्ययावत झाली.',
    pwResetDone: 'तात्पुरता पासवर्ड सेट केला. पुढील लॉगिनला पासवर्ड बदलावा लागेल.',
  },
  hi: {
    portalTitle: 'नांदेड़ जिला शिकायत निवारण पोर्टल',
    officerPortal: 'अधिकारी पोर्टल',
    supervisorPortal: 'जिला पर्यवेक्षक पोर्टल',
    seniorPortal: 'वरिष्ठ अधिकारी पोर्टल',
    lightMode: 'लाइट',
    darkMode: 'डार्क',
    myProfile: 'मेरी प्रोफाइल',
    accountSettings: 'खाता सेटिंग्स',
    signOut: 'साइन आउट',
    welcome: 'स्वागत है,',
    gmsSub: 'शिकायत प्रबंधन प्रणाली',
    allDepts: 'सभी विभाग',
    nandedDistrict: 'नांदेड़ जिला',
    navQueue: 'कतार',
    navGroups: 'डुप्लिकेट समूह',
    navOfficers: 'अधिकारी',
    navMap: 'मानचित्र',
    navPerformance: 'प्रदर्शन',
    navReports: 'रिपोर्ट',
    navAlerts: 'अलर्ट',
    secQueue: 'शिकायत प्रबंधन',
    secQueueSup: 'जिला पर्यवेक्षक समीक्षा',
    secQueueSen: 'वरिष्ठ अधिकारी एस्केलेशन कतार',
    secGroups: 'डुप्लिकेट समूह',
    secOfficers: 'विभाग अधिकारी प्रबंधन',
    secMap: 'जिला मानचित्र',
    secPerformance: 'विभाग प्रदर्शन',
    secAlerts: 'अलर्ट और सूचनाएं',
    secReports: 'रिपोर्ट',
    all: 'सभी',
    needsAction: 'कार्रवाई आवश्यक',
    reopened: 'पुनः खोली गई',
    dueSoon: 'जल्द समय-सीमा समाप्त',
    inProgress: 'प्रगति पर',
    resolved: 'निस्तारित',
    awaitingCitizen: 'नागरिक प्रतीक्षारत',
    searchPh: 'ID, शिकायत, तालुका या श्रेणी खोजें...',
    sortPrio: 'क्रम: प्राथमिकता',
    sortNew: 'क्रम: नवीनतम',
    allTime: 'सभी समय',
    today: 'आज',
    last7: 'पिछले 7 दिन',
    allTalukas: 'सभी तालुका',
    allCats: 'सभी श्रेणियां',
    allPrios: 'सभी प्राथमिकताएं',
    critical: 'अत्यंत गंभीर',
    high: 'उच्च',
    medium: 'मध्यम',
    low: 'कम',
    allRouting: 'सभी रूटिंग',
    autoRouted: 'स्वचालित रूट',
    needsReview: 'समीक्षा आवश्यक',
    atRisk: 'जोखिम वाले',
    clearFilters: 'फ़िल्टर हटाएँ',
    viewTable: 'तालिका',
    viewCards: 'कार्ड्स',
    weeklyPdf: 'साप्ताहिक PDF',
    refresh: 'रीफ़्रेश करें',
    colCaseId: 'केस ID',
    colSummary: 'सारांश',
    colDept: 'विभाग',
    colLoc: 'स्थान',
    colPrio: 'प्राथमिकता',
    colDeadline: 'समय-सीमा',
    colStatus: 'स्थिति',
    colAction: 'कार्रवाई',
    hidden: '[गोपनीय]',
    view: 'देखें',
    noMatch: 'फ़िल्टर से कोई शिकायत नहीं मिली',
    noTickets: 'अभी कोई शिकायत आवंटित नहीं है।',
    showing: 'दिखा रहा है',
    of: 'में से',
    complaintsWord: 'शिकायतें',
    notifications: 'सूचनाएं',
    viewAll: 'सभी देखें',
    noNotifs: 'कोई नई सूचना नहीं है।',
    backToQueue: 'कतार पर वापस जाएँ',
    notFoundTitle: 'शिकायत नहीं मिली या पहुंच प्रतिबंधित',
    notFoundBody: 'आपके कार्यक्षेत्र में मौजूद नहीं है या लोड नहीं हो सकी।',
    retry: 'पुनः प्रयास करें',
    loadingDetail: 'शिकायत का पूरा विवरण लोड हो रहा है...',
    protectedBanner: 'पहचान गोपनीय — मानवीय निर्णय आवश्यक। नागरिक का नाम, संपर्क, सटीक स्थान, GPS और फ़ोटो सुरक्षित हैं।',
    reviewBanner: 'मानवीय समीक्षा आवश्यक — बंद करने से पहले नीचे दिया नीति कारण देखें।',
    reopenedBanner: (n) => `नागरिक द्वारा पुनः खोली गई — पुनरावृत्ति संख्या ${n}।`,
    reopenedSub: 'कृपया दोबारा निस्तारित करने से पहले नया नोट दर्ज करें।',
    locationDetails: 'स्थान विवरण',
    reassignBtn: 'विभाग बदलें',
    prev: 'पिछला',
    next: 'अगला',
    tabOverview: 'विवरण',
    tabEvidence: 'समान मामले और निर्णय',
    tabTimeline: 'समयरेखा और ऑडिट',
    citizenLbl: 'नागरिक',
    contactLbl: 'संपर्क',
    priorityLbl: 'प्राथमिकता और तारे',
    aiConfLbl: 'श्रेणी मिलान',
    evidenceCompLbl: 'साक्ष्य पूर्णता',
    policyReasonLbl: 'नीति कारण',
    groupLbl: 'समान घटना समूह',
    englishLbl: 'शिकायत पाठ (अंग्रेज़ी)',
    aiTranslatedBadge: 'AI-अनुवादित',
    originalLbl: 'मूल शिकायत',
    photoLbl: 'संलग्न प्रमाण',
    openPdf: 'संलग्न PDF खोलें',
    slaRiskLbl: 'SLA जोखिम व पूर्व-विश्लेषण',
    checkPreMortem: 'SLA पूर्व-जोखिम जांचें',
    checkingPreMortem: 'जोखिम जांचा जा रहा है...',
    infoReqTitle: 'नागरिक से माँगी गई जानकारी',
    noInfoReq: 'इस शिकायत पर अभी कोई जानकारी नहीं माँगी गई है।',
    takeAction: 'कार्रवाई करें',
    actionLbl: 'कार्रवाई चुनें',
    actResolve: 'ठीक घोषित करें (नागरिक पुष्टि लंबित)',
    actProgress: 'प्रगति पर चिह्नित करें',
    actNote: 'अपडेट नोट जोड़ें',
    actInfo: 'नागरिक से अधिक जानकारी माँगें',
    actReassign: 'विभाग बदलें',
    actConfirmGroup: 'डुप्लिकेट समूह पुष्टि करें',
    actReleaseSpam: 'समीक्षा रोक से मुक्त करें',
    actRejectSpam: 'स्पैम / अमान्य घोषित करें',
    actExecute: 'स्वचालित कार्रवाई चलाएँ',
    actReopen: 'शिकायत पुनः खोलें',
    infoTypeLbl: 'आवश्यक जानकारी का प्रकार',
    infoTypes: {
      LOCATION_TEXT: 'सटीक स्थान / पहचान विवरण',
      DETAILS: 'अतिरिक्त लिखित विवरण',
      GPS: 'लाइव GPS निर्देशांक',
      PHOTO: 'स्थल की फ़ोटो / दस्तावेज़',
    },
    infoProtectedHint: 'गोपनीय शिकायतों पर GPS और फ़ोटो नहीं माँगे जा सकते।',
    newDeptLbl: 'नया विभाग',
    selectDept: 'विभाग चुनें',
    noteLbl: 'नोट / कारण',
    notePh: 'समाधान विवरण या कारण लिखें...',
    afterFixLbl: 'सुधार के बाद की पुष्टि फ़ोटो (वैकल्पिक, <= 6 MB)',
    afterFixAttached: 'फ़ोटो संलग्न:',
    remove: 'हटाएँ',
    saving: 'सहेजा जा रहा है...',
    submitAction: 'कार्रवाई सबमिट करें',
    receiptQr: 'रसीद और QR',
    waitingCitizen: 'नागरिक द्वारा पुष्टि की प्रतीक्षा है।',
    resolvedNote: (d) => `यह शिकायत${d ? ` ${d} को` : ''} निस्तारित हो चुकी है। नागरिक द्वारा पुनः खोलने पर ही बदला जा सकता है।`,
    feedbackTitle: 'नागरिक प्रतिक्रिया और विवाद',
    disputesCnt: 'विवाद / पुनः खोली गई:',
    repeatsCnt: 'पुनरावृत्ति अनुस्मारक:',
    ratingLbl: 'प्राथमिकता तारे:',
    resolvedOnLbl: 'निस्तारण तिथि:',
    noTimeline: 'अभी तक कोई समयरेखा प्रविष्टि नहीं है।',
    noDups: 'अभी कोई डुप्लिकेट समूह नहीं मिला।',
    complaintsCountWord: () => 'शिकायतें',
    confirmGroupBtn: 'समूह पुष्टि करें',
    openComplaint: 'शिकायत खोलें →',
    tabWeekly: 'साप्ताहिक रिपोर्ट',
    tabActions: 'कार्रवाई केंद्र',
    tabPerformance: 'प्रदर्शन',
    tabBacktest: 'पूर्वानुमान सटीकता रिपोर्ट',
    tabAudit: 'ऑडिट प्रविष्टियां',
    weeklyReportTitle: 'साप्ताहिक रिपोर्ट',
    weeklySubOfficer: 'आपके विभाग का लाइव विश्लेषण।',
    weeklySubSup: 'सभी विभागों का लाइव जिला विश्लेषण।',
    dlWeeklyPdf: 'साप्ताहिक PDF डाउनलोड',
    dlAllWeeklyPdf: 'सभी विभाग साप्ताहिक PDF डाउनलोड',
    totalAssigned: 'कुल आवंटित',
    openActive: 'सक्रिय / लंबित',
    overdueReopened: 'अतिदेय / पुनः खोली गई',
    resRate: 'निस्तारण दर',
    byPriority: 'प्राथमिकता के अनुसार',
    byTaluka: 'तालुका के अनुसार',
    noLiveYet: 'अभी तक कोई लाइव शिकायत नहीं है।',
    livePerfTitle: 'लाइव विभाग प्रदर्शन',
    livePerfSub: 'केवल लाइव शिकायतों के आधार पर गणना।',
    emptyPerfMsg: 'अभी तक कोई लाइव शिकायत आवंटित नहीं है। शिकायतें आने पर आंकड़े यहाँ दिखेंगे।',
    auditTitle: 'ऑडिट लॉग',
    auditSub: 'सिस्टम रूटिंग, नीति जांच और अधिकारी कार्रवाई इतिहास।',
    auditSearchPh: 'केस ID, नियम खोजें...',
    allActors: 'सभी',
    exportCsv: 'CSV डाउनलोड',
    exportPdf: 'PDF डाउनलोड',
    noAudit: 'कोई मेल खाती ऑडिट प्रविष्टि नहीं मिली।',
    colActor: 'कर्ता',
    colPolicyRule: 'नीति नियम',
    colReasoning: 'विवरण / कारण',
    noAlerts: 'कोई नई सूचना या अलर्ट नहीं है।',
    markSeen: 'देखा गया चिह्नित करें',
    openBtn: 'शिकायत खोलें',
    fullNameReq: 'पूरा नाम *',
    deptReq: 'विभाग *',
    usernameLbl: 'यूज़रनेम',
    phoneLbl: 'फ़ोन नंबर',
    tempPwReq: 'अस्थायी पासवर्ड *',
    addOfficerBtn: 'अधिकारी जोड़ें',
    editBtn: 'संपादित करें',
    resetPwBtn: 'पासवर्ड रीसेट',
    disableBtn: 'निष्क्रिय करें',
    enableBtn: 'सक्रिय करें',
    activeWord: 'सक्रिय',
    disabledWord: 'निष्क्रिय',
    editOfficerTitle: 'अधिकारी विवरण संपादित करें',
    resetPwTitle: 'अधिकारी पासवर्ड रीसेट करें',
    newPwLbl: 'नया अस्थायी पासवर्ड (न्यूनतम 6 अक्षर)',
    cancel: 'रद्द करें',
    saveChanges: 'बदलाव सहेजें',
    confirmBtn: 'पुष्टि करें',
    errNoteReq: 'सबमिट करने से पहले कृपया नोट या कारण दर्ज करें।',
    errDeptReq: 'कृपया विभाग चुनें।',
    errLoad: 'शिकायतें लोड नहीं हो सकीं।',
    errSave: 'कार्रवाई सहेजी नहीं जा सकी।',
    savedResolve: (gid) => `${gid} को ठीक घोषित किया गया (नागरिक पुष्टि लंबित)।`,
    savedProgress: (gid) => `${gid} प्रगति पर चिह्नित किया गया।`,
    savedReassign: (gid, d) => `${gid} को ${d} में स्थानांतरित किया गया।`,
    savedNote: (gid) => `${gid} में अपडेट नोट जोड़ा गया।`,
    savedInfo: (gid) => `${gid} पर नागरिक को जानकारी अनुरोध भेजा गया।`,
    savedReopen: (gid) => `${gid} पुनः खोली गई।`,
    savedGroup: (target, gid) => `${gid} के लिए समूह ${target} की पुष्टि हुई।`,
    savedRelease: (gid) => `${gid} को समीक्षा रोक से मुक्त किया गया।`,
    savedReject: (gid) => `${gid} को स्पैम के रूप में अस्वीकार किया गया।`,
    savedExecute: (gid) => `${gid} के लिए स्वचालित कार्रवाइयाँ पूरी हुईं।`,
    officerCreated: 'अधिकारी खाता बनाया गया। अगले लॉगिन पर पासवर्ड बदलना होगा।',
    officerUpdated: 'अधिकारी विवरण अपडेट हो गया।',
    pwResetDone: 'अस्थायी पासवर्ड सेट किया गया। अगले लॉगिन पर पासवर्ड बदलना होगा।',
  },
};

export default function OfficerApp2({ currentUser, departments = [], onLogout }) {
  const { lang, setLang, fontScale, setFontScale, theme, toggleTheme, notify, confirmAction, t } = useUi();
  const c = COPY[lang] || COPY.en;
  const isAdmin = currentUser?.role === 'admin';
  const isSupervisor = currentUser?.role === 'supervisor';
  const isDeptSupervisor = isSupervisor && Boolean(currentUser?.department_id);
  const isAllDeptSupervisor = isSupervisor && !currentUser?.department_id;
  const isSenior = currentUser?.role === 'senior';
  const isEscalationReviewer = isSupervisor || isSenior;
  const rolePrefix = isAdmin ? 'admin' : 'officer';
  const seenKey = `samadhan_seen_reopens_${currentUser?.user_id || 'anon'}`;
  const seenAlertsKey = `samadhan_seen_alerts_${currentUser?.user_id || 'anon'}`;

  // Navigation: queue | groups | officers | map | reports | alerts
  const [section, setSection] = useState('queue');
  const [reportTab, setReportTab] = useState('weekly');
  const [reportPeriod, setReportPeriod] = useState('weekly');
  const [viewMode, setViewMode] = useState('table'); // table | cards
  const [detailTab, setDetailTab] = useState('overview'); // overview | evidence | timeline
  const [routeTicketId, setRouteTicketId] = useState(() => parseComplaintHash());

  // Collapsible sidebar state
  const [collapsed, setCollapsed] = useState(() => {
    try { return window.localStorage.getItem(SIDEBAR_KEY) === '1'; } catch { return false; }
  });
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawerBtnRef = useRef(null);

  // Dropdowns & UI state
  const [showFilters, setShowFilters] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [page, setPage] = useState(1);
  const notifRef = useRef(null);
  const profileRef = useRef(null);

  // Data state
  const [tickets, setTickets] = useState([]);
  const [deptList, setDeptList] = useState(Array.isArray(departments) ? departments : []);
  const [deptTasks, setDeptTasks] = useState([]);
  const [fieldWorkers, setFieldWorkers] = useState([]);
  const [selectedFw, setSelectedFw] = useState('');
  const [fwInstruction, setFwInstruction] = useState('');

  useEffect(() => {
    const deptId = currentUser?.department_id;
    if (!deptId || deptId === 'ALL') return;
    fetch(`/api/departments/${encodeURIComponent(deptId)}/field-workers`, {
      headers: { Authorization: `Bearer ${localStorage.getItem('grievance_auth_token') || ''}` },
    })
      .then((r) => r.json())
      .then((d) => {
        const list = Array.isArray(d?.field_workers) ? d.field_workers : [];
        setFieldWorkers(list);
        if (list.length > 0 && !selectedFw) setSelectedFw(list[0].user_id);
      })
      .catch(() => {});
  }, [currentUser?.department_id]);

  const handleAssignFieldWorker = async () => {
    if (!selectedFw || !activeTicket?.grievance_id) return;
    try {
      const res = await fetch(`/api/grievances/${encodeURIComponent(activeTicket.grievance_id)}/field-worker-photo-request`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${localStorage.getItem('grievance_auth_token') || ''}`,
        },
        body: JSON.stringify({
          field_worker_id: selectedFw,
          dept_id: currentUser?.department_id || activeTicket.department_id,
          requested_by_officer_id: currentUser?.user_id || '',
          instruction: fwInstruction.trim() || 'Please visit the site and upload a live after-fix photo.',
        }),
      });
      if (!res.ok) throw new Error('Failed to send photo request.');
      setFwInstruction('');
      setNotice('Photo request sent to Field Worker.');
    } catch (err) {
      setNotice(err?.message || 'Unable to assign Field Worker.');
    }
  };

  useEffect(() => {
    const deptId = currentUser?.department_id;
    if (!deptId || deptId === 'ALL') return;
    fetchDepartmentTasks(deptId)
      .then((res) => setDeptTasks(Array.isArray(res?.tasks) ? res.tasks : []))
      .catch(() => {});
  }, [currentUser?.department_id, tickets.length]);

  const handleMarkTaskDone = async (taskId) => {
    try {
      await updateLinkedTaskStatus(taskId, 'DONE');
      const deptId = currentUser?.department_id;
      if (deptId && deptId !== 'ALL') {
        const res = await fetchDepartmentTasks(deptId);
        setDeptTasks(Array.isArray(res?.tasks) ? res.tasks : []);
      }
      setNotice('Task marked DONE.');
    } catch (err) {
      setNotice(err?.message || 'Unable to update task.');
    }
  };
  const [clusters, setClusters] = useState([]);
  const [expandedGroupId, setExpandedGroupId] = useState(null);
  const [groupMembersMap, setGroupMembersMap] = useState({});
  const [groupMembersLoading, setGroupMembersLoading] = useState(false);
  const [clusterBulkStatus, setClusterBulkStatus] = useState('In Progress');
  const [clusterBulkNote, setClusterBulkNote] = useState('');
  const [clusterBulkBusy, setClusterBulkBusy] = useState(false);
  const [auditSearch, setAuditSearch] = useState('');
  const [auditActorFilter, setAuditActorFilter] = useState('ALL');
  const [auditLogs, setAuditLogs] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [officersList, setOfficersList] = useState([]);
  const [dispatchWorkerId, setDispatchWorkerId] = useState('');
  const [showAddWorker, setShowAddWorker] = useState(false);
  const [fwForm, setFwForm] = useState({ name: '', username: '', phone: '', temporary_password: '' });
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');
  const [resolvedPopup, setResolvedPopup] = useState(null);
  const [interDeptOpen, setInterDeptOpen] = useState(false);
  const [liveAlertMsg, setLiveAlertMsg] = useState('');
  const [error, setError] = useState('');

  // Supervisor Officer Management State
  const [offRole, setOffRole] = useState('officer');
  const [offName, setOffName] = useState('');
  const [offDept, setOffDept] = useState(currentUser?.department_id || departments[0]?.department_id || 'D001');
  const [offUser, setOffUser] = useState('');
  const [offPhone, setOffPhone] = useState('');
  const [offPw, setOffPw] = useState('');
  const [editingOfficer, setEditingOfficer] = useState(null);
  const [editForm, setEditForm] = useState({ name: '', department_id: '', phone: '', username: '' });
  const [resetPwOfficer, setResetPwOfficer] = useState(null);
  const [newPasswordInput, setNewPasswordInput] = useState('');

  // Seen reopen tracker (per officer user_id)
  const [seenMap, setSeenMap] = useState(() => {
    try { return JSON.parse(window.localStorage.getItem(seenKey) || '{}') || {}; } catch { return {}; }
  });
  // Seen general alerts tracker (per officer user_id)
  const [seenAlertsMap, setSeenAlertsMap] = useState(() => {
    try { return JSON.parse(window.localStorage.getItem(seenAlertsKey) || '{}') || {}; } catch { return {}; }
  });

  // Modals & Detail Deep State
  const [showProfile, setShowProfile] = useState(false);
  const [showReceiptFor, setShowReceiptFor] = useState(null);
  const [showLocationFor, setShowLocationFor] = useState(null);
  const [showReassign, setShowReassign] = useState(false);
  const [reassignDept, setReassignDept] = useState('');
  const [fetchedDetail, setFetchedDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [timeline, setTimeline] = useState([]);
  const [infoRequests, setInfoRequests] = useState([]);
  const [preMortem, setPreMortem] = useState(null);
  const [preMortemLoading, setPreMortemLoading] = useState(false);
  const [slaExtensions, setSlaExtensions] = useState([]);
  const [extProposedDate, setExtProposedDate] = useState('');
  const [extReason, setExtReason] = useState('');
  const [extBusy, setExtBusy] = useState(false);
  const [extNotice, setExtNotice] = useState('');
  const [fwPhotoRequests, setFwPhotoRequests] = useState([]);
  const [verifyingPhotoId, setVerifyingPhotoId] = useState(null);

  // Full Officer Action Form
  const [actionType, setActionType] = useState('resolve');
  const [infoReqType, setInfoReqType] = useState('LOCATION_TEXT');
  const [actionNote, setActionNote] = useState('');
  const [afterFixPhoto, setAfterFixPhoto] = useState('');
  const [afterFixPhotoName, setAfterFixPhotoName] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Filters
  const [statusTab, setStatusTab] = useState('all'); // all | needs_action | reopened | due_soon | in_progress | resolved
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('priority');
  const [timeFilter, setTimeFilter] = useState('all');
  const [talukaFilter, setTalukaFilter] = useState('ALL');
  const [catFilter, setCatFilter] = useState('ALL');
  const [prioFilter, setPrioFilter] = useState('ALL');
  const [gateFilter, setGateFilter] = useState('ALL');
  const [atRiskOnly, setAtRiskOnly] = useState(false);

  useEffect(() => {
    const onDocClick = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) setNotifOpen(false);
      if (profileRef.current && !profileRef.current.contains(e.target)) setProfileMenuOpen(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileMenuOpen(false);
        if (drawerOpen) {
          setDrawerOpen(false);
          drawerBtnRef.current?.focus();
        }
      }
      if (e.key === '[' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
        toggleSidebar();
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [drawerOpen]);

  useEffect(() => {
    setPage(1);
  }, [statusTab, search, sortBy, timeFilter, talukaFilter, catFilter, prioFilter, gateFilter, atRiskOnly]);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(''), 4000);
    return () => window.clearTimeout(t);
  }, [notice]);

  const saveSeen = (next) => {
    setSeenMap(next);
    try { window.localStorage.setItem(seenKey, JSON.stringify(next)); } catch {}
  };

  const getAlertKey = (n) => `${n?.grievance_id || ''}|${n?.action || n?.kind || ''}|${n?.status || ''}`;

  const saveSeenAlerts = (next) => {
    setSeenAlertsMap(next);
    try { window.localStorage.setItem(seenAlertsKey, JSON.stringify(next)); } catch {}
  };

  const markAlertSeen = (n) => {
    const key = getAlertKey(n);
    if (!key) return;
    saveSeenAlerts({ ...seenAlertsMap, [key]: true });
  };

  const markAllAlertsSeen = () => {
    const nextReopens = { ...seenMap };
    reopenAlerts.forEach((t) => { nextReopens[t.grievance_id] = t.dispute_count || 1; });
    saveSeen(nextReopens);
    const nextAlerts = { ...seenAlertsMap };
    filteredAlerts.forEach((n) => { nextAlerts[getAlertKey(n)] = true; });
    saveSeenAlerts(nextAlerts);
  };

  const openComplaint = (id) => {
    if (!id) return;
    const t = tickets.find((x) => x.grievance_id === id);
    if (t && getTicketState(t) === 'reopened') {
      saveSeen({ ...seenMap, [id]: t.dispute_count || 1 });
    }
    const matchingAlerts = alerts.filter((n) => n.grievance_id === id);
    if (matchingAlerts.length > 0) {
      const nextAlerts = { ...seenAlertsMap };
      matchingAlerts.forEach((n) => { nextAlerts[getAlertKey(n)] = true; });
      saveSeenAlerts(nextAlerts);
    }
    setDetailTab('overview');
    setActionType('resolve');
    setActionNote('');
    setAfterFixPhoto('');
    setAfterFixPhotoName('');
    setDetailError('');
    setPreMortem(null);
    window.location.hash = `#/${rolePrefix}/complaints/${encodeURIComponent(id)}`;
    setRouteTicketId(id);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const backToQueue = () => {
    window.location.hash = `#/${rolePrefix}/queue`;
    setRouteTicketId(null);
    setFetchedDetail(null);
    setDetailError('');
    setSection('queue');
  };

  useEffect(() => {
    const onHash = () => setRouteTicketId(parseComplaintHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    const onAndroidBack = (e) => {
      if (showLocationFor) {
        setShowLocationFor(null);
        e.preventDefault();
      } else if (showReceiptFor) {
        setShowReceiptFor(null);
        e.preventDefault();
      } else if (showProfile) {
        setShowProfile(false);
        e.preventDefault();
      } else if (drawerOpen) {
        setDrawerOpen(false);
        e.preventDefault();
      } else if (routeTicketId) {
        backToQueue();
        e.preventDefault();
      } else if (section !== 'queue') {
        setSection('queue');
        e.preventDefault();
      }
    };
    window.addEventListener('samadhan:android-back', onAndroidBack);
    return () => window.removeEventListener('samadhan:android-back', onAndroidBack);
  }, [showLocationFor, showReceiptFor, showProfile, drawerOpen, routeTicketId, section]);

  const toggleSidebar = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try { window.localStorage.setItem(SIDEBAR_KEY, next ? '1' : '0'); } catch {}
      return next;
    });
  };

  useEffect(() => {
    if (Array.isArray(departments) && departments.length > 0) {
      setDeptList(departments);
    }
  }, [departments]);

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError('');
    try {
      const [list, cl, al, notif, offs, fws, deptsRes] = await Promise.all([
        fetchLiveGrievances(),
        isEscalationReviewer ? Promise.resolve({ clusters: [] }) : fetchClusterReport(2).catch(() => ({ clusters: [] })),
        fetchAuditLogs({ limit: 120 }).catch(() => []),
        fetchNotifications().catch(() => ({ notifications: [] })),
        isSupervisor ? fetchAdminOfficers().catch(() => []) : Promise.resolve([]),
        !isEscalationReviewer ? fetchDepartmentFieldWorkers().catch(() => []) : Promise.resolve([]),
        fetchDepartments().catch(() => null),
      ]);
      if (Array.isArray(deptsRes)) setDeptList(deptsRes);
      const safe = Array.isArray(list) ? list : [];
      const deptFiltered = safe;
      setTickets(deptFiltered);
      setClusters(Array.isArray(cl?.clusters) ? cl.clusters : []);
      setAuditLogs(Array.isArray(al) ? al : []);
      setAlerts(Array.isArray(notif?.notifications) ? notif.notifications : []);
      setOfficersList(Array.isArray(offs) ? offs : []);
      setFieldWorkers(Array.isArray(fws) ? fws : []);
    } catch (err) {
      if (!silent) setError(err?.message || c.errLoad);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [isAdmin, isSupervisor, isEscalationReviewer, currentUser?.department_id, c.errLoad]);

  useEffect(() => { loadData(); }, [loadData]);

  useEffect(() => {
    const onFocus = () => loadData(true);
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible') loadData(true);
    }, 30000);
    window.addEventListener('focus', onFocus);
    return () => {
      window.clearInterval(id);
      window.removeEventListener('focus', onFocus);
    };
  }, [loadData]);

  const localTicketMatch = useMemo(() => {
    if (!routeTicketId) return null;
    return tickets.find((t) => t.grievance_id === routeTicketId) || null;
  }, [routeTicketId, tickets]);

  const activeTicket = useMemo(() => {
    if (!routeTicketId) return null;
    if (fetchedDetail && fetchedDetail.grievance_id === routeTicketId) return fetchedDetail;
    return localTicketMatch;
  }, [routeTicketId, fetchedDetail, localTicketMatch]);

  const loadDetailForId = useCallback(async (gid) => {
    if (!gid) {
      setFetchedDetail(null);
      setTimeline([]);
      setInfoRequests([]);
      setPreMortem(null);
      return;
    }
    setDetailLoading(true);
    setDetailError('');
    setExtNotice('');
    try {
      const [fresh, tl, reqs, risk, extRes, fwPhotosRes] = await Promise.all([
        fetchGrievanceById(gid),
        fetchComplaintTimeline(gid, 'officer').catch(() => []),
        fetchInfoRequests(gid).catch(() => []),
        fetchSLARisk(gid).catch(() => null),
        fetchSlaExtensions({ grievanceId: gid }).catch(() => []),
        fetchGrievanceFieldWorkerPhotoRequests(gid).catch(() => ({ requests: [] })),
      ]);
      setFetchedDetail(fresh);
      if (fresh && fresh.grievance_id) {
        setTickets((prev) => {
          const idx = prev.findIndex((t) => t.grievance_id === fresh.grievance_id);
          if (idx === -1) return prev;
          const next = [...prev];
          next[idx] = { ...next[idx], ...fresh };
          return next;
        });
      }
      setTimeline(Array.isArray(tl?.events || tl) ? (tl.events || tl) : []);
      setInfoRequests(Array.isArray(reqs) ? reqs : []);
      setSlaExtensions(Array.isArray(extRes) ? extRes : []);
      setFwPhotoRequests(Array.isArray(fwPhotosRes?.requests) ? fwPhotosRes.requests : []);
      if (risk) setPreMortem((prev) => prev || risk);
      if (fresh && (fresh.sensitive || fresh.identity_hiding)) {
        setInfoReqType('LOCATION_TEXT');
      }
    } catch (err) {
      setDetailError(err?.message || c.notFoundTitle);
      setFetchedDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, [c.notFoundTitle]);

  useEffect(() => {
    if (routeTicketId) {
      loadDetailForId(routeTicketId);
    } else {
      setFetchedDetail(null);
      setTimeline([]);
      setInfoRequests([]);
      setPreMortem(null);
      setDetailError('');
    }
  }, [routeTicketId]);

  const handleCheckPreMortem = async () => {
    if (!activeTicket?.grievance_id) return;
    setPreMortemLoading(true);
    try {
      const res = await fetchSLAPreMortem(activeTicket.grievance_id);
      setPreMortem(res);
    } catch (err) {
      notify({ type: 'error', message: err?.message || c.errSave });
    } finally {
      setPreMortemLoading(false);
    }
  };

  const deptName = isAdmin || (isEscalationReviewer && !currentUser?.department_id)
    ? c.nandedDistrict
    : getDepartmentName(currentUser?.department_id, deptList, c.allDepts);

  const reopenAlerts = useMemo(() => {
    return tickets.filter((t) => {
      if (getTicketState(t) !== 'reopened') return false;
      const last = Number(seenMap[t.grievance_id] || 0);
      const curr = Number(t.dispute_count || 1);
      return curr > last;
    });
  }, [tickets, seenMap]);

  useEffect(() => {
    if (reopenAlerts.length > 0) {
      setLiveAlertMsg(`${reopenAlerts.length} reopened complaint(s).`);
    }
  }, [reopenAlerts.length]);

  const counts = useMemo(() => {
    const reopened = tickets.filter((t) => getTicketState(t) === 'reopened').length;
    const resolved = tickets.filter((t) => getTicketState(t) === 'resolved').length;
    const dueSoon = tickets.filter((t) => {
      const s = getTicketState(t);
      return s === 'due_soon' || s === 'overdue';
    }).length;
    const needsAction = tickets.filter((t) => {
      const s = getTicketState(t);
      return s === 'needs_review' || s === 'reopened' || s === 'overdue';
    }).length;
    const inProgress = tickets.filter((t) => getTicketState(t) === 'in_progress').length;
    return { all: tickets.length, needs_action: needsAction, reopened, due_soon: dueSoon, in_progress: inProgress, resolved };
  }, [tickets]);

  const talukas = useMemo(() => ['ALL', ...Array.from(new Set(tickets.map((t) => t.broad_location_taluka).filter(Boolean))).sort()], [tickets]);
  const categoriesList = useMemo(() => ['ALL', ...Array.from(new Set(tickets.map((t) => t.category).filter(Boolean))).sort()], [tickets]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return tickets.filter((t) => {
      const s = getTicketState(t);
      if (statusTab === 'reopened' && s !== 'reopened') return false;
      if (statusTab === 'resolved' && s !== 'resolved') return false;
      if (statusTab === 'needs_action' && !(s === 'needs_review' || s === 'reopened' || s === 'overdue')) return false;
      if (statusTab === 'due_soon' && !(s === 'due_soon' || s === 'overdue')) return false;
      if (statusTab === 'in_progress' && s !== 'in_progress') return false;
      if (atRiskOnly && !(s === 'overdue' || s === 'reopened' || t.priority === 'HIGH' || t.priority === 'CRITICAL')) return false;
      if (talukaFilter !== 'ALL' && t.broad_location_taluka !== talukaFilter) return false;
      if (catFilter !== 'ALL' && t.category !== catFilter) return false;
      if (prioFilter !== 'ALL' && String(t.priority || '').toUpperCase() !== prioFilter) return false;
      if (gateFilter !== 'ALL' && String(t.policy_gate_status || t.policy_status || '').toUpperCase() !== gateFilter) return false;
      if (q) {
        const hay = [t.grievance_id, t.complaint_text, t.english_translation, t.broad_location_taluka, t.citizen_name, t.category, t.department_name, getDepartmentName(t, deptList, ''), t.department_id]
          .filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    }).sort((a, b) => {
      if (sortBy === 'newest') return (b.id || 0) - (a.id || 0);
      return compareTickets(a, b);
    });
  }, [tickets, statusTab, atRiskOnly, talukaFilter, catFilter, prioFilter, gateFilter, search, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const startIdx = (safePage - 1) * PAGE_SIZE;
  const paginated = filtered.slice(startIdx, startIdx + PAGE_SIZE);
  const activeIdx = activeTicket ? filtered.findIndex((t) => t.grievance_id === activeTicket.grievance_id) : -1;

  const clearAllFilters = () => {
    setStatusTab('all');
    setSearch('');
    setSortBy('priority');
    setTimeFilter('all');
    setTalukaFilter('ALL');
    setCatFilter('ALL');
    setPrioFilter('ALL');
    setGateFilter('ALL');
    setAtRiskOnly(false);
    setPage(1);
  };

  const activeFilterCount = [
    statusTab !== 'all',
    search.trim() !== '',
    timeFilter !== 'all',
    talukaFilter !== 'ALL',
    catFilter !== 'ALL',
    prioFilter !== 'ALL',
    gateFilter !== 'ALL',
    atRiskOnly,
  ].filter(Boolean).length;

  const handleTakeAction = async (e) => {
    e.preventDefault();
    if (!activeTicket || submitting) return;
    const gid = activeTicket.grievance_id;
    const isProtected = Boolean(activeTicket.sensitive || activeTicket.identity_hiding);
    const noteOptional = ['progress', 'confirm_group', 'release_spam', 'reject_spam', 'execute_actions'].includes(actionType);
    if (getTicketState(activeTicket) === 'reopened' && actionType === 'resolve' && !actionNote.trim()) {
      setError(c.reopenedSub);
      return;
    }
    if (!noteOptional && !actionNote.trim()) {
      setError(c.errNoteReq);
      return;
    }
    setSubmitting(true);
    setError('');
    setNotice('');
    try {
      if (actionType === 'resolve') {
        const finalText = afterFixPhotoName
          ? `${actionNote.trim()} [Verification photo attached: ${afterFixPhotoName}]`
          : actionNote.trim();
        await updateGrievanceStatus(gid, {
          status: 'Resolved',
          actor: 'HUMAN_OFFICER',
          resolution_text: finalText,
          supporting_photo_url: afterFixPhoto || undefined,
          after_fix_photo_url: (afterFixPhoto && !isProtected) ? afterFixPhoto : undefined,
        });
        if (afterFixPhoto && !isProtected) {
          try {
            const evRes = await fetch(`/api/grievances/${encodeURIComponent(gid)}/photo-evidence`, {
              headers: { Authorization: `Bearer ${localStorage.getItem('grievance_auth_token') || ''}` },
            });
            const evData = await evRes.json().catch(() => ({}));
            const latest = Array.isArray(evData?.records) ? evData.records[0] : null;
            if (latest && latest.verdict && latest.verdict !== 'MATCHED') {
              setNotice(`Photo check: ${latest.verdict} — flagged for human review.`);
            }
          } catch {}
        }
        if (afterFixPhoto && !isProtected) {
          await addTimelineMilestone(gid, {
            new_status: 'Resolved',
            stage_name: 'After-Fix Photo (Resolved)',
            description: actionNote.trim(),
            supporting_photo_url: afterFixPhoto,
            updated_by: currentUser?.name || 'Duty Officer',
            updated_by_role: (currentUser?.role || 'officer').toUpperCase(),
            is_public: true,
          }).catch(() => {});
        }
        setNotice(c.savedResolve(gid));
        setResolvedPopup({ gid, message: c.savedResolve(gid) });
      } else if (actionType === 'progress') {
        await updateGrievanceStatus(gid, {
          status: 'In Progress',
          actor: 'HUMAN_OFFICER',
          resolution_text: actionNote.trim() || undefined,
        });
        setNotice(c.savedProgress(gid));
      } else if (actionType === 'reassign') {
        if (!reassignDept) {
          setError(c.errDeptReq);
          setSubmitting(false);
          return;
        }
        await assignGrievance(gid, { department_id: reassignDept, officer_notes: actionNote.trim() });
        setNotice(c.savedReassign(gid, reassignDept));
      } else if (actionType === 'note') {
        await addTimelineMilestone(gid, {
          stage_name: 'Officer update',
          new_status: activeTicket.status || 'In Progress',
          description: actionNote.trim(),
          remarks: actionNote.trim(),
          is_public: true,
        });
        setNotice(c.savedNote(gid));
      } else if (actionType === 'info') {
        const reqTypeToSend = isProtected && (infoReqType === 'GPS' || infoReqType === 'PHOTO')
          ? 'LOCATION_TEXT'
          : infoReqType;
        await createInfoRequest(gid, { type: reqTypeToSend, note: actionNote.trim() });
        setNotice(c.savedInfo(gid));
      } else if (actionType === 'reopen') {
        await updateGrievanceStatus(gid, { status: 'Reopened', actor: 'HUMAN_OFFICER', dispute_reason: actionNote.trim() });
        setNotice(c.savedReopen(gid));
      } else if (actionType === 'confirm_group') {
        const target = activeTicket.suggested_incident_id || `INC-${gid}`;
        await confirmIncidentGroup(gid, { incident_group_id: target });
        setNotice(c.savedGroup(target, gid));
      } else if (actionType === 'release_spam') {
        await releaseFlaggedGrievance(gid);
        setNotice(c.savedRelease(gid));
      } else if (actionType === 'reject_spam') {
        await updateGrievanceStatus(gid, {
          status: 'Rejected - Spam',
          actor: 'HUMAN_OFFICER',
          resolution_text: actionNote.trim() || 'Confirmed spam/invalid complaint after human review.',
        });
        setNotice(c.savedReject(gid));
      } else if (actionType === 'execute_actions') {
        await executeActions(gid, { language: activeTicket.detected_language || lang || 'mr', force_webhook: true });
        setNotice(c.savedExecute(gid));
      } else if (actionType === 'dispatch_worker') {
        const res = await dispatchToFieldWorker(gid, {
          field_worker_id: dispatchWorkerId || undefined,
          note: actionNote.trim() || undefined,
        });
        setNotice(`Dispatched ${gid} to ${res.assigned_field_worker_name || 'Field Worker'}.`);
      }
      setActionNote('');
      setAfterFixPhoto('');
      setAfterFixPhotoName('');
      await loadData();
      if (actionType === 'reassign' && currentUser?.role === 'officer' && currentUser?.department_id && reassignDept !== currentUser.department_id) {
        backToQueue();
      } else {
        await loadDetailForId(gid);
      }
    } catch (err) {
      setError(err?.message || c.errSave);
    } finally {
      setSubmitting(false);
    }
  };

  const handleModalReassign = async () => {
    if (!activeTicket || !reassignDept || submitting) return;
    setSubmitting(true);
    try {
      await assignGrievance(activeTicket.grievance_id, { department_id: reassignDept, actor: 'HUMAN_OFFICER' });
      setNotice(c.savedReassign(activeTicket.grievance_id, getDepartmentName(reassignDept, deptList, reassignDept)));
      setShowReassign(false);
      await loadData();
      if (currentUser?.role === 'officer' && currentUser?.department_id && reassignDept !== currentUser.department_id) {
        backToQueue();
      } else {
        await loadDetailForId(activeTicket.grievance_id);
      }
    } catch (err) {
      setError(err?.message || c.errSave);
    } finally {
      setSubmitting(false);
    }
  };

  const renderStatusBadge = (ticket) => {
    const s = getTicketState(ticket);
    const label = getPlainStatusLabel(ticket.status, lang);
    const base = 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold whitespace-nowrap leading-none';
    if (s === 'resolved') return <span className={`${base} bg-[#E6F4EF] text-[#13805C]`}>{label}</span>;
    if (s === 'reopened') return <span className={`${base} bg-[#FDECEC] text-[#D32F2F]`}>{c.reopened}{ticket.dispute_count ? ` (${ticket.dispute_count})` : ''}</span>;
    if (s === 'overdue') return <span className={`${base} bg-[#FDECEC] text-[#D32F2F]`}>{label}</span>;
    if (s === 'needs_review') return <span className={`${base} bg-[#FDECEC] text-[#D32F2F]`}>{c.needsAction}</span>;
    if (s === 'due_soon' || s === 'awaiting_citizen_confirmation') return <span className={`${base} bg-[#FFF5D6] text-[#9A6B00]`}>{label}</span>;
    return <span className={`${base} bg-[#E6F4EF] text-[#13805C]`}>{label}</span>;
  };

  const renderPriorityBadge = (prio) => {
    const p = String(prio || 'MEDIUM').toUpperCase();
    if (p === 'CRITICAL' || p === 'HIGH') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#FDECEC] text-[#D32F2F] whitespace-nowrap leading-none">
          <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />
          <span>{p === 'CRITICAL' ? c.critical : c.high}</span>
        </span>
      );
    }
    if (p === 'MEDIUM') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#FFF5D6] text-[#9A6B00] whitespace-nowrap leading-none">
          <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />
          <span>{c.medium}</span>
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#EEF2F2] text-[#475569] whitespace-nowrap leading-none">
        <span>{c.low}</span>
      </span>
    );
  };

  const getRowAccentClass = (ticket) => {
    const s = getTicketState(ticket);
    const p = String(ticket.priority || '').toUpperCase();
    if (s === 'overdue' || s === 'reopened' || s === 'needs_review' || p === 'CRITICAL' || p === 'HIGH') return 'border-l-4 border-l-[#D32F2F]';
    if (s === 'due_soon' || p === 'MEDIUM') return 'border-l-4 border-l-[#F4C542]';
    return 'border-l-4 border-l-[#13805C]';
  };

  const getCaseIdBadgeClass = (ticket) => {
    const s = getTicketState(ticket);
    const p = String(ticket.priority || '').toUpperCase();
    const risk = Number(ticket.sla_breach_prob ?? ticket.risk_score ?? -1);
    if (s === 'resolved') return 'bg-[#E6F4EF] text-[#13805C] border-[#B7DEC9]';
    if (s === 'overdue' || s === 'reopened' || p === 'CRITICAL' || risk >= 0.7) {
      return 'bg-[#FDECEC] text-[#B71C1C] border-[#F5C2C2]';
    }
    if (s === 'due_soon' || p === 'HIGH' || p === 'MEDIUM' || (risk >= 0.4 && risk < 0.7)) {
      return 'bg-[#FFF5D6] text-[#8A5A00] border-[#F4DC94]';
    }
    return 'bg-[#E6F4EF] text-[#13805C] border-[#B7DEC9]';
  };

  const filteredAlerts = useMemo(() => {
    const reopenGids = new Set(reopenAlerts.map((t) => t.grievance_id));
    const seen = new Set();
    return alerts.filter((n) => {
      if (n.action === 'CITIZEN_DISPUTE_REOPEN' && reopenGids.has(n.grievance_id)) return false;
      const key = getAlertKey(n);
      if (seenAlertsMap[key]) return false;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [alerts, reopenAlerts, seenAlertsMap]);

  const navItems = useMemo(() => {
    const base = [
      { id: 'queue', label: c.navQueue, icon: Inbox, count: tickets.length },
      ...(!isEscalationReviewer ? [{ id: 'groups', label: c.navGroups, icon: Copy, count: clusters.length }] : []),
      ...(isSupervisor ? [{ id: 'officers', label: c.navOfficers, icon: Users, count: officersList.length }] : []),
      { id: 'map', label: c.navMap, icon: MapPin },
      { id: 'performance', label: c.navPerformance, icon: Trophy },
      { id: 'reports', label: c.navReports, icon: FileBarChart2 },
      { id: 'alerts', label: c.navAlerts, icon: Bell, count: reopenAlerts.length + filteredAlerts.length },
    ];
    return base;
  }, [c, tickets.length, clusters.length, officersList.length, isSupervisor, isEscalationReviewer, reopenAlerts.length, filteredAlerts.length]);

  const statCards = [
    { id: 'all', label: c.all, count: counts.all },
    { id: 'needs_action', label: c.needsAction, count: counts.needs_action },
    { id: 'reopened', label: c.reopened, count: counts.reopened },
    { id: 'due_soon', label: c.dueSoon, count: counts.due_soon },
    { id: 'in_progress', label: c.inProgress, count: counts.in_progress },
    { id: 'resolved', label: c.resolved, count: counts.resolved },
  ];

  const totalNotifCount = reopenAlerts.length + filteredAlerts.length;

  const renderSidebarContent = (isMobile = false) => {
    const showLabels = !collapsed || isMobile;
    return (
      <div className="flex flex-col h-full bg-[#073B3E] text-white">
        <div className={`px-4 pt-5 pb-4 border-b border-white/15 flex flex-col ${showLabels ? 'items-center text-center' : 'items-center'}`}>
          {isMobile && (
            <button
              type="button"
              onClick={() => { setDrawerOpen(false); drawerBtnRef.current?.focus(); }}
              aria-label="Close menu"
              className="self-end mb-2 h-8 w-8 flex items-center justify-center rounded text-white/80 hover:text-white hover:bg-white/10 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          )}
          <button type="button" onClick={backToQueue} className="flex flex-col items-center gap-2 cursor-pointer">
            <img src="/brand/nmc-logo.png" alt="Nanded Waghala City Municipal Corporation logo" width={64} height={64} className="w-16 h-16 rounded-sm object-contain bg-white p-1 flex-shrink-0" />
            {showLabels && (
              <div>
                <div className="text-lg font-bold tracking-[0.06em] uppercase text-white leading-tight" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  SamadhanAI
                </div>
                <div className="text-[11px] text-white/75 leading-tight mt-0.5">{c.gmsSub}</div>
              </div>
            )}
          </button>
        </div>

        <nav id="officer-sidebar-nav" aria-label="Officer navigation" className="flex-1 overflow-y-auto px-2.5 py-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = !routeTicketId && section === item.id;
            return (
              <div key={item.id} className="border-b border-white/15 py-1.5">
                <button
                  type="button"
                  aria-current={active ? 'page' : undefined}
                  title={!showLabels ? item.label : undefined}
                  onClick={() => {
                    setRouteTicketId(null);
                    window.location.hash = `#/${rolePrefix}/${item.id}`;
                    setSection(item.id);
                    if (isMobile) setDrawerOpen(false);
                  }}
                  className={`w-full min-h-[2.75rem] flex items-center ${showLabels ? 'justify-between px-3' : 'justify-center px-0'} gap-2.5 py-2 rounded text-sm cursor-pointer transition-colors duration-150 ${
                    active ? 'bg-[#E8C15A] text-[#073B3E] font-bold' : 'text-white/90 font-medium hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <span className={`flex items-center ${showLabels ? 'gap-2.5 min-w-0' : 'justify-center'}`}>
                    <Icon className="w-[18px] h-[18px] flex-shrink-0" strokeWidth={active ? 2.2 : 1.8} aria-hidden="true" />
                    {showLabels && <span className="truncate">{item.label}</span>}
                  </span>
                  {showLabels && typeof item.count === 'number' && (
                    <span className={`min-w-[1.5rem] text-center px-1.5 py-0.5 text-[11px] font-bold font-mono rounded leading-none flex-shrink-0 ${active ? 'bg-[#073B3E] text-[#F4C542]' : 'bg-white/15 text-white'}`}>
                      {item.count}
                    </span>
                  )}
                </button>
              </div>
            );
          })}
        </nav>

        <div className="relative overflow-hidden border-t border-white/15 p-3">
          <img
            src="/brand/nmc-building.jpg"
            alt=""
            aria-hidden="true"
            className="absolute inset-0 w-full h-full object-cover object-center blur-[2px] opacity-35 scale-105 pointer-events-none select-none"
          />
          <div className="relative z-10">
            {showLabels ? (
              <button type="button" onClick={() => setShowProfile(true)} className="w-full flex items-center gap-2.5 p-2 rounded hover:bg-white/10 text-left cursor-pointer transition-colors">
                <div className="w-9 h-9 rounded-full bg-white text-[#073B3E] flex items-center justify-center flex-shrink-0">
                  <User className="w-5 h-5" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-bold text-white truncate flex items-center justify-between gap-1">
                    <span className="truncate">{currentUser?.name || 'Officer'}</span>
                    <ChevronDown className="w-3.5 h-3.5 text-white/70 flex-shrink-0" />
                  </div>
                  <div className="text-[11px] text-[#E8C15A] truncate">{deptName}</div>
                </div>
              </button>
            ) : (
              <div className="flex justify-center">
                <button type="button" onClick={() => setShowProfile(true)} title={`${currentUser?.name || 'Officer'} — ${deptName}`} className="w-9 h-9 rounded-full bg-white text-[#073B3E] flex items-center justify-center cursor-pointer">
                  <User className="w-5 h-5" />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="h-screen overflow-hidden flex bg-[#F4F6F6] text-[#202B2C] font-sans">
      <div className="sr-only" aria-live="polite">{liveAlertMsg}</div>

      <aside
        className="hidden md:block flex-shrink-0 overflow-hidden transition-[width] duration-200 ease-in-out motion-reduce:transition-none sticky top-0 h-screen z-30"
        style={{ width: collapsed ? '3.5rem' : '11.75rem' }}
      >
        {renderSidebarContent(false)}
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-black/50" onClick={() => setDrawerOpen(false)} />
          <aside className="relative z-10 w-[14rem] max-w-[85vw] h-full">{renderSidebarContent(true)}</aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden bg-[#F4F7F7]">
        {/* Utility Bar */}
        <div className="bg-[#05333A] text-white text-xs no-print">
          <div className="px-4 sm:px-8 py-1.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <a href="#officer-main" className="sr-only focus:not-sr-only underline font-semibold text-white">
                {lang === 'mr' ? 'मुख्य मजकुराकडे जा' : lang === 'hi' ? 'मुख्य सामग्री पर जाएं' : 'Skip to main content'}
              </a>
              <button
                ref={drawerBtnRef}
                type="button"
                onClick={() => setDrawerOpen(true)}
                aria-label="Open menu"
                className="md:hidden h-7 w-7 flex items-center justify-center rounded-sm hover:bg-white/10 text-white cursor-pointer"
              >
                <Menu className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}
                aria-expanded={!collapsed}
                aria-controls="officer-sidebar-nav"
                className="hidden md:flex h-7 w-7 items-center justify-center rounded-sm hover:bg-white/10 text-white cursor-pointer transition-colors"
              >
                <Menu className="w-4 h-4" />
              </button>
              <span className="truncate opacity-95 font-medium">{c.portalTitle}</span>
              <span className="text-white/40">|</span>
              <span className="text-[#E8C15A] font-semibold">{t('demoStrip')}</span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex border border-white/25 rounded-sm overflow-hidden" role="group" aria-label="Language">
                {[['mr', 'MR'], ['hi', 'HI'], ['en', 'EN']].map(([code, label]) => (
                  <button
                    key={code}
                    type="button"
                    aria-pressed={lang === code}
                    onClick={() => setLang(code)}
                    className={`min-h-[26px] px-2.5 text-[11px] font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                      lang === code ? 'bg-white text-[#05333A]' : 'text-white hover:bg-white/10'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="hidden sm:inline-flex border border-white/25 rounded-sm overflow-hidden" role="group" aria-label="Text size">
                {[['sm', 'A-'], ['md', 'A'], ['lg', 'A+']].map(([scale, label]) => (
                  <button
                    key={scale}
                    type="button"
                    aria-pressed={fontScale === scale}
                    onClick={() => setFontScale(scale)}
                    className={`min-h-[26px] px-2 text-[11px] font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                      fontScale === scale ? 'bg-white text-[#05333A]' : 'text-white hover:bg-white/10'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                aria-pressed={theme === 'dark'}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                onClick={toggleTheme}
                className={`inline-flex min-h-[26px] px-2.5 items-center gap-1 rounded-sm border text-[11px] font-bold cursor-pointer ${
                  theme === 'dark' ? 'bg-[#E8C15A] text-[#05333A] border-[#E8C15A]' : 'border-white/25 text-white hover:bg-white/10'
                }`}
              >
                {theme === 'dark' ? <Sun className="w-3 h-3" aria-hidden="true" /> : <Moon className="w-3 h-3" aria-hidden="true" />}
                <span>{theme === 'dark' ? c.lightMode : c.darkMode}</span>
              </button>
            </div>
          </div>
        </div>

        {/* Institutional White Header */}
        <header className="sticky top-0 z-30 bg-white border-b border-[#D6DFDF] no-print">
          <div className="px-4 sm:px-6 py-1.5 flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0">
                <span className="text-lg font-bold text-[#05333A] tracking-[0.07em] uppercase leading-tight" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  SamadhanAI
                </span>
                <span className="text-xs font-medium text-[#4A5B5E]">
                  {(isSupervisor ? c.supervisorPortal : isSenior ? c.seniorPortal : c.officerPortal)} — {deptName}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <div className="hidden sm:block text-right pr-1">
                <div className="text-xs font-semibold text-[#1A1A1A] leading-tight">{currentUser?.name || 'Officer'}</div>
                <div className="text-[10px] uppercase tracking-wider text-[#556466] leading-tight">
                  {currentUser?.role || 'officer'}
                </div>
              </div>

              <div className="relative" ref={profileRef}>
                <button
                  type="button"
                  onClick={() => setProfileMenuOpen((v) => !v)}
                  className="h-8 px-2.5 rounded-sm border border-[#CBD5D7] text-[#05333A] hover:bg-[#F4F7F7] text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
                >
                  <User className="w-3.5 h-3.5" />
                  <span>{c.myProfile}</span>
                </button>
                {profileMenuOpen && (
                  <div className="absolute right-0 mt-1.5 w-48 bg-white text-[#202B2C] border border-[#D6DFDF] rounded-sm shadow-sm py-1 z-50">
                    <div className="px-3 py-2 border-b border-[#E6ECEC]">
                      <div className="text-xs font-bold truncate">{currentUser?.name}</div>
                      <div className="text-[11px] text-[#556466] truncate">{deptName}</div>
                    </div>
                    <button type="button" onClick={() => { setProfileMenuOpen(false); setShowProfile(true); }} className="w-full text-left px-3 py-2 text-xs hover:bg-[#F4F7F7] cursor-pointer">
                      {c.accountSettings}
                    </button>
                    <button type="button" onClick={() => { setProfileMenuOpen(false); onLogout?.(); }} className="w-full text-left px-3 py-2 text-xs text-[#B91C1C] hover:bg-[#FEF2F2] cursor-pointer">
                      {c.signOut}
                    </button>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={onLogout}
                className="h-8 px-3 rounded-sm border border-[#05333A] text-[#05333A] hover:bg-[#05333A] hover:text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors duration-150"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>{c.signOut}</span>
              </button>
            </div>
          </div>
        </header>

        <main id="officer-main" className="flex-1 min-w-0 overflow-y-auto px-4 sm:px-6 pt-2.5 pb-6 space-y-3">
          {notice && (
            <div role="status" className="px-4 py-3 bg-[#E6F4EF] border border-[#13805C] text-[#13805C] text-sm font-semibold rounded flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2"><CheckCircle2 className="w-4 h-4" /> {notice}</span>
              <button type="button" onClick={() => setNotice('')} className="cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
          )}
          {error && (
            <div role="alert" className="px-4 py-3 bg-[#FDECEC] border border-[#D32F2F] text-[#D32F2F] text-sm font-semibold rounded flex items-center justify-between gap-2">
              <span>{error}</span>
              <button type="button" onClick={() => loadData()} className="underline text-xs font-bold cursor-pointer">{c.retry}</button>
            </div>
          )}

          {/* INDIVIDUAL COMPLAINT DETAILS PAGE */}
          {routeTicketId ? (
            detailLoading && !activeTicket ? (
              <div className="bg-white border border-[#D6DFDF] rounded p-6 text-sm font-semibold text-[#073B3E]">{c.loadingDetail}</div>
            ) : !activeTicket ? (
              <div className="bg-white border border-[#D6DFDF] rounded p-6 space-y-3">
                <h1 className="text-xl font-bold text-[#073B3E]">{c.notFoundTitle}</h1>
                <p className="text-sm text-[#556466]">
                  <span className="font-mono font-bold">{routeTicketId}</span> — {detailError || c.notFoundBody}
                </p>
                <div className="flex gap-2">
                  <button type="button" onClick={backToQueue} className="h-10 px-4 rounded bg-[#073B3E] text-white text-xs font-semibold cursor-pointer">
                    {c.backToQueue}
                  </button>
                  <button type="button" onClick={() => loadDetailForId(routeTicketId)} className="h-10 px-4 rounded border border-[#D6DFDF] bg-white text-xs font-semibold cursor-pointer">
                    {c.retry}
                  </button>
                </div>
              </div>
            ) : (() => {
              const isProtected = Boolean(activeTicket.sensitive || activeTicket.identity_hiding);
              const needsHumanReview = activeTicket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' || activeTicket.status === 'Flagged - Spam Review';
              const origText = (activeTicket.original_text || activeTicket.original_complaint_text || '').trim();
              const engText = (activeTicket.english_translation || activeTicket.complaint_text || '').trim();
              const showTranslated = Boolean(origText && engText && origText !== engText);
              const activeDeptName = getDepartmentName(activeTicket, deptList, '—');
              const activeDueDate = getFormattedDueDate(activeTicket);

              return (
                <div className="space-y-4 pb-20 md:pb-0">
                  <nav aria-label="Breadcrumb" className="text-xs text-[#556466] flex items-center gap-1.5">
                    <button type="button" onClick={backToQueue} className="underline hover:text-[#073B3E] cursor-pointer">{c.navQueue}</button>
                    <span>&gt;</span>
                    <span className="font-mono font-bold text-[#202B2C]">{activeTicket.grievance_id}</span>
                  </nav>

                  {detailError && (
                    <div role="alert" className="p-3 bg-amber-50 border border-amber-300 text-amber-900 text-xs font-semibold rounded flex items-center justify-between gap-2">
                      <span>{detailError}</span>
                      <button type="button" onClick={() => loadDetailForId(routeTicketId)} className="underline font-bold cursor-pointer">{c.retry}</button>
                    </div>
                  )}

                  {isProtected && (
                    <div className="p-3.5 bg-amber-50 border border-amber-400 text-amber-950 text-xs sm:text-sm font-bold rounded">
                      {c.protectedBanner}
                    </div>
                  )}
                  {needsHumanReview && !isProtected && (
                    <div className="p-3.5 bg-amber-50 border border-amber-400 text-amber-950 text-xs sm:text-sm font-semibold rounded">
                      {c.reviewBanner}
                    </div>
                  )}
                  {getTicketState(activeTicket) === 'reopened' && (
                    <div role="alert" className="p-4 bg-[#FDECEC] border border-[#D32F2F] border-l-4 rounded space-y-1">
                      <div className="text-sm font-bold text-[#D32F2F] flex items-center gap-2">
                        <RefreshCw className="w-4 h-4" aria-hidden="true" />
                        <span>{c.reopenedBanner(activeTicket.dispute_count || 1)}</span>
                      </div>
                      <p className="text-xs text-[#202B2C]">{c.reopenedSub}</p>
                    </div>
                  )}

                  <div className="bg-white border border-[#D6DFDF] rounded p-5 space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <h1 className="text-2xl font-bold font-mono text-[#073B3E]">{activeTicket.grievance_id}</h1>
                          {infoRequests.filter((r) => r.status === 'OPEN').length > 0 && (
                            <span className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-950 text-xs font-bold">{c.awaitingCitizen}</span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          {renderStatusBadge(activeTicket)}
                          {renderPriorityBadge(activeTicket.priority)}
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-[#D6DFDF] text-xs font-medium text-[#202B2C]">
                            <Clock className="w-3.5 h-3.5 text-[#556466]" />
                            {c.colDeadline}: {getDeadlinePhrase(activeTicket, lang)}{activeDueDate ? ` (${activeDueDate})` : ''}
                          </span>
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button type="button" onClick={backToQueue} className="h-9 px-3 border border-[#D6DFDF] rounded text-xs font-semibold bg-white hover:bg-[#F4F6F6] inline-flex items-center gap-1.5 cursor-pointer">
                          <ArrowLeft className="w-4 h-4" /> {c.backToQueue}
                        </button>
                        {!isProtected && (
                          <button type="button" onClick={() => setShowLocationFor(activeTicket)} className="h-9 px-3 border border-[#D6DFDF] rounded text-xs font-semibold bg-white hover:bg-[#F4F6F6] inline-flex items-center gap-1.5 cursor-pointer">
                            <MapPin className="w-4 h-4 text-[#D32F2F]" aria-hidden="true" />
                            <span>{c.locationDetails}</span>
                          </button>
                        )}
                        {!isEscalationReviewer && canOfficerAct(activeTicket).canReassign && (
                          <button type="button" onClick={() => { setReassignDept(activeTicket.department_id || ''); setShowReassign(true); }} className="h-9 px-3 rounded bg-[#F4C542] text-[#073B3E] text-xs font-bold hover:bg-[#e6b735] cursor-pointer">
                            {c.reassignBtn}
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="pt-2">
                      <ProgressSteps activeIndex={getProgressStepIndex(activeTicket)} />
                    </div>
                    <div className="flex items-center justify-between pt-3 border-t border-[#E6ECEC] text-xs">
                      <button type="button" disabled={activeIdx <= 0} onClick={() => openComplaint(filtered[activeIdx - 1]?.grievance_id)} className="inline-flex items-center gap-1 font-semibold text-[#073B3E] underline disabled:opacity-40 cursor-pointer">
                        <ChevronLeft className="w-4 h-4" /> {c.prev}
                      </button>
                      <button type="button" disabled={activeIdx < 0 || activeIdx >= filtered.length - 1} onClick={() => openComplaint(filtered[activeIdx + 1]?.grievance_id)} className="inline-flex items-center gap-1 font-semibold text-[#073B3E] underline disabled:opacity-40 cursor-pointer">
                        {c.next} <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  <div className="bg-white border border-[#D6DFDF] rounded overflow-hidden">
                    <div className="flex flex-wrap border-b border-[#D6DFDF] bg-[#F8FAFA] px-4" role="tablist">
                      {[['overview', c.tabOverview], ['evidence', c.tabEvidence], ['timeline', c.tabTimeline]].map(([id, label]) => (
                        <button
                          key={id}
                          type="button"
                          role="tab"
                          aria-selected={detailTab === id}
                          onClick={() => setDetailTab(id)}
                          className={`h-11 px-4 text-xs font-semibold border-b-2 cursor-pointer transition-colors ${
                            detailTab === id ? 'border-[#073B3E] text-[#073B3E] font-bold bg-white' : 'border-transparent text-[#556466] hover:text-[#073B3E]'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <div className="p-5 grid grid-cols-1 xl:grid-cols-12 gap-5">
                      <div className="xl:col-span-8 space-y-4">
                        {detailTab === 'overview' && (
                          <>
                            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-4 bg-[#F4F6F6] border border-[#D6DFDF] rounded text-xs">
                              <div><dt className="text-[#556466]">{c.citizenLbl}</dt><dd className="font-bold text-[#202B2C] mt-0.5">{isProtected ? c.hidden : (activeTicket.citizen_name || '—')}</dd></div>
                              <div><dt className="text-[#556466]">{c.contactLbl}</dt><dd className="font-bold font-mono text-[#202B2C] mt-0.5">{isProtected ? c.hidden : (activeTicket.citizen_contact || activeTicket.citizen_phone || '—')}</dd></div>
                              <div><dt className="text-[#556466]">{c.colDept}</dt><dd className="font-bold text-[#202B2C] mt-0.5">{activeDeptName}</dd></div>
                              <div>
                                <dt className="text-[#556466]">{c.colDeadline}</dt>
                                <dd className="font-bold text-[#202B2C] mt-0.5">
                                  <span>{getDeadlinePhrase(activeTicket, lang)}{activeDueDate ? ` (${activeDueDate})` : ''}</span>
                                  {activeTicket.original_sla_due_date && activeTicket.sla_due_date && activeTicket.original_sla_due_date !== activeTicket.sla_due_date && (
                                    <div className="text-[11px] font-mono font-normal text-[#556466] mt-0.5">
                                      {lang === 'mr' ? 'मूळ:' : lang === 'hi' ? 'मूल:' : 'Original:'} {String(activeTicket.original_sla_due_date).slice(0, 10)}
                                      {' · '}
                                      {lang === 'mr' ? 'सुधारित:' : lang === 'hi' ? 'संशोधित:' : 'Revised:'} {activeDueDate}
                                    </div>
                                  )}
                                </dd>
                              </div>
                              <div><dt className="text-[#556466]">{lang === 'mr' ? 'प्रवर्ग' : lang === 'hi' ? 'श्रेणी' : 'Category'}</dt><dd className="font-bold text-[#202B2C] mt-0.5">{activeTicket.category || '—'}</dd></div>
                              <div><dt className="text-[#556466]">{c.colLoc}</dt><dd className="font-bold text-[#202B2C] mt-0.5 inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5 text-[#D32F2F]" /> {isProtected ? c.hidden : ([activeTicket.broad_location_locality, activeTicket.broad_location_taluka, activeTicket.district].filter(Boolean).join(', ') || 'Nanded')}</dd></div>
                              <div><dt className="text-[#556466]">{c.aiConfLbl}</dt><dd className="font-bold text-[#202B2C] mt-0.5">{activeTicket.ai_confidence != null ? `${Math.round(Number(activeTicket.ai_confidence) * 100)}%` : '—'}</dd></div>
                              <div>
                                <dt className="text-[#556466]">{c.evidenceCompLbl || 'Evidence Completeness'}</dt>
                                <dd className="font-bold text-[#202B2C] mt-0.5">
                                  {(() => {
                                    const hasText = String(activeTicket.complaint_text || '').trim().length >= 15;
                                    const hasLoc = Boolean(activeTicket.broad_location_taluka);
                                    const hasPhoto = Boolean(activeTicket.photo_url);
                                    const hasGps = activeTicket.gps_latitude != null && activeTicket.gps_longitude != null;
                                    const pts = [hasText, hasLoc, hasPhoto, hasGps].filter(Boolean).length;
                                    return `${Math.round((pts / 4) * 100)}% (${pts}/4) · Text ${hasText ? '✓' : '—'} · Loc ${hasLoc ? '✓' : '—'} · Photo ${hasPhoto ? '✓' : '—'} · GPS ${hasGps ? '✓' : '—'}`;
                                  })()}
                                </dd>
                              </div>
                              {(activeTicket.policy_gate_reason || activeTicket.policy_gate_status) && (
                                <div className="sm:col-span-2"><dt className="text-[#556466]">{c.policyReasonLbl}</dt><dd className="font-bold text-[#202B2C] mt-0.5">{activeTicket.policy_gate_reason || activeTicket.policy_gate_status}</dd></div>
                              )}
                              {(activeTicket.incident_group_id || activeTicket.suggested_incident_id) && (
                                <div><dt className="text-[#556466]">{c.groupLbl}</dt><dd className="font-bold font-mono text-[#073B3E] mt-0.5">{activeTicket.incident_group_id || activeTicket.suggested_incident_id}</dd></div>
                              )}
                            </dl>

                            <div className="space-y-1.5">
                              <div className="text-xs font-bold uppercase tracking-wide text-[#556466]">{c.originalLbl}</div>
                              <p className="p-3.5 border border-[#D6DFDF] rounded text-sm bg-[#F8FAFA] text-[#202B2C] leading-relaxed whitespace-pre-wrap">
                                {origText || engText}
                              </p>
                            </div>
                            {showTranslated && (
                              <div className="space-y-1.5">
                                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-[#556466]">
                                  <span>{c.englishLbl}</span>
                                  <span className="px-2 py-0.5 bg-[#E6F4EF] text-[#13805C] rounded font-semibold normal-case">{c.aiTranslatedBadge}</span>
                                </div>
                                <p className="p-3.5 border border-[#D6DFDF] rounded text-sm text-[#202B2C] leading-relaxed whitespace-pre-wrap">
                                  {engText}
                                </p>
                              </div>
                            )}

                            {!isProtected && activeTicket.photo_url && (
                              <div className="space-y-1.5">
                                <div className="text-xs font-bold uppercase tracking-wide text-[#556466]">{c.photoLbl}</div>
                                {String(activeTicket.photo_url).includes('.pdf') || String(activeTicket.photo_url).startsWith('data:application/pdf') ? (
                                  <a href={activeTicket.photo_url} target="_blank" rel="noreferrer" className="text-xs font-bold text-[#073B3E] underline">{c.openPdf}</a>
                                ) : (
                                  <img src={activeTicket.photo_url} alt={c.photoLbl} className="max-h-56 rounded border border-[#D6DFDF] object-contain" />
                                )}
                              </div>
                            )}

                            {/* Citizen Information Requests History */}
                            <div className="p-4 border border-[#D6DFDF] rounded bg-[#FAFBFB] space-y-2">
                              <h2 className="text-sm font-bold text-[#073B3E]">{c.infoReqTitle}</h2>
                              {infoRequests.length === 0 ? (
                                <p className="text-xs text-[#556466]">{c.noInfoReq}</p>
                              ) : (
                                <div className="space-y-2">
                                  {infoRequests.map((r) => (
                                    <div key={r.id} className="p-2.5 bg-white border border-[#D6DFDF] rounded text-xs space-y-1">
                                      <div className="flex flex-wrap justify-between gap-2">
                                        <span className="font-mono font-bold text-[#073B3E]">{r.type} · {r.status}</span>
                                        <span className="text-[#556466]">{r.created_at}</span>
                                      </div>
                                      <p className="text-[#202B2C]">{r.note}</p>
                                      {r.response_text && <p className="font-semibold text-[#13805C]">↳ {r.response_text}</p>}
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>

                            {/* Full Action Form */}
                            <form onSubmit={handleTakeAction} className="p-4 border border-[#D6DFDF] rounded bg-[#F4F7F7] space-y-3">
                              <h2 className="text-sm font-bold text-[#073B3E]">{c.takeAction}</h2>
                    {/* Field Worker Photo Assignment */}
                    <div className="p-3 rounded border border-[#DCE3E3] bg-[#F8FAFA] space-y-2 text-xs">
                      <div className="font-bold text-[#073B3E]">Assign Field Worker (Photo Proof)</div>
                      {fieldWorkers.length === 0 ? (
                        <div className="text-[#556466]">No field workers found for this department yet.</div>
                      ) : (
                        <>
                          <select value={selectedFw} onChange={(e) => setSelectedFw(e.target.value)} className="w-full h-9 px-2.5 border border-[#CBD5D7] rounded bg-white">
                            {fieldWorkers.map((fw) => (
                              <option key={fw.user_id} value={fw.user_id}>{fw.name} (@{fw.username})</option>
                            ))}
                          </select>
                          <input
                            value={fwInstruction}
                            onChange={(e) => setFwInstruction(e.target.value)}
                            placeholder="Instruction for field worker (e.g. Upload repaired pipe photo)"
                            className="w-full h-9 px-2.5 border border-[#CBD5D7] rounded bg-white"
                          />
                          <button
                            type="button"
                            onClick={handleAssignFieldWorker}
                            className="h-9 px-3 rounded bg-[#073B3E] hover:bg-[#0A4D51] text-white font-semibold cursor-pointer"
                          >
                            Send Photo Request
                          </button>
                        </>
                      )}
                      {fwPhotoRequests.length > 0 && (
                        <div className="pt-2 mt-2 border-t border-[#E6ECEC] space-y-2">
                          <div className="font-bold text-[#073B3E]">Field Worker Photo Submissions ({fwPhotoRequests.length})</div>
                          {fwPhotoRequests.map((req) => (
                            <div key={req.id} className="p-2.5 rounded border border-[#DCE3E3] bg-white space-y-2">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-semibold text-[#073B3E]">{req.field_worker_name || req.field_worker_id}</span>
                                <div className="flex items-center gap-1.5">
                                  {req.verdict && (
                                    <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                      req.verdict === 'MATCHED' ? 'bg-[#DCFCE7] text-[#166534]' :
                                      req.verdict === 'SUSPICIOUS' ? 'bg-[#FEE2E2] text-[#991B1B]' :
                                      'bg-[#FEF3C7] text-[#92400E]'
                                    }`}>
                                      E4: {req.verdict}
                                    </span>
                                  )}
                                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                    req.status === 'VERIFIED' ? 'bg-[#DCFCE7] text-[#166534]' :
                                    req.status === 'REJECTED' ? 'bg-[#FEE2E2] text-[#991B1B]' :
                                    req.status === 'UPLOADED' ? 'bg-sky-100 text-sky-900' :
                                    'bg-slate-100 text-slate-700'
                                  }`}>
                                    {req.status}
                                  </span>
                                </div>
                              </div>
                              <div className="text-[11px] text-[#556466]">{req.instruction}</div>
                              {req.photo_b64 && (
                                <div className="space-y-2">
                                  <img
                                    src={req.photo_b64}
                                    alt={`Field worker after-fix proof for ${activeTicket.grievance_id}`}
                                    className="max-h-48 rounded border border-[#DCE3E3] object-contain bg-[#F8FAFA]"
                                  />
                                  <div className="flex flex-wrap gap-2">
                                    <button
                                      type="button"
                                      disabled={verifyingPhotoId === req.id}
                                      onClick={async () => {
                                        setVerifyingPhotoId(req.id);
                                        try {
                                          await verifyFieldWorkerPhoto(req.id, {
                                            approve: true,
                                            note: 'Verified by officer and shared with citizen.',
                                          });
                                          setAfterFixPhoto(req.photo_b64);
                                          setAfterFixPhotoName('Field Worker Verified Photo');
                                          setNotice('Photo approved, attached as resolution proof, and shared with the citizen.');
                                          const ref = await fetchGrievanceFieldWorkerPhotoRequests(activeTicket.grievance_id).catch(() => ({ requests: [] }));
                                          setFwPhotoRequests(Array.isArray(ref?.requests) ? ref.requests : []);
                                        } catch (err) {
                                          setError(err?.message || 'Unable to verify field worker photo.');
                                        } finally {
                                          setVerifyingPhotoId(null);
                                        }
                                      }}
                                      className="h-8 px-3 rounded bg-[#0F766E] hover:bg-[#115E59] text-white font-semibold cursor-pointer disabled:opacity-50"
                                    >
                                      {req.status === 'VERIFIED' ? 'Shared with Citizen ✓' : 'Approve & Send to Citizen'}
                                    </button>
                                    {req.status !== 'REJECTED' && (
                                      <button
                                        type="button"
                                        disabled={verifyingPhotoId === req.id}
                                        onClick={async () => {
                                          setVerifyingPhotoId(req.id);
                                          try {
                                            await verifyFieldWorkerPhoto(req.id, {
                                              approve: false,
                                              note: 'Rejected by officer — please upload a clearer after-fix photo.',
                                            });
                                            const ref = await fetchGrievanceFieldWorkerPhotoRequests(activeTicket.grievance_id).catch(() => ({ requests: [] }));
                                            setFwPhotoRequests(Array.isArray(ref?.requests) ? ref.requests : []);
                                          } catch (err) {
                                            setError(err?.message || 'Unable to reject photo.');
                                          } finally {
                                            setVerifyingPhotoId(null);
                                          }
                                        }}
                                        className="h-8 px-3 rounded border border-[#CBD5D7] text-[#991B1B] hover:bg-[#FEF2F2] font-semibold cursor-pointer disabled:opacity-50"
                                      >
                                        Reject Photo
                                      </button>
                                    )}
                                  </div>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div>
                                  <label htmlFor="off2-action" className="block text-xs font-bold text-[#202B2C] mb-1">{c.actionLbl}</label>
                                  <select
                                    id="off2-action"
                                    value={actionType}
                                    onChange={(e) => setActionType(e.target.value)}
                                    className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-xs"
                                  >
                                    {canOfficerAct(activeTicket).canResolve && <option value="resolve">{c.actResolve}</option>}
                                    <option value="dispatch_worker">
                                      {lang === 'mr' ? 'फिल्ड वर्करकडे पाठवा' : lang === 'hi' ? 'फील्ड वर्कर को भेजें' : 'Dispatch to Field Worker'}
                                    </option>
                                    <option value="progress">{c.actProgress}</option>
                                    <option value="note">{c.actNote}</option>
                                    <option value="info">{c.actInfo}</option>
                                    {!isEscalationReviewer && canOfficerAct(activeTicket).canReassign && <option value="reassign">{c.actReassign}</option>}
                                    {!isEscalationReviewer && <option value="release_spam">{c.actReleaseSpam}</option>}
                                    {!isEscalationReviewer && <option value="reject_spam">{c.actRejectSpam}</option>}
                                    <option value="execute_actions">{c.actExecute}</option>
                                    <option value="reopen">{c.actReopen}</option>
                                  </select>
                                </div>
                                {actionType === 'dispatch_worker' && (
                                  <div className="space-y-1.5">
                                    <div className="flex items-center justify-between">
                                      <label htmlFor="off2-fw" className="block text-xs font-bold text-[#202B2C]">
                                        {lang === 'mr' ? 'फिल्ड वर्कर निवडा' : lang === 'hi' ? 'फील्ड वर्कर चुनें' : 'Field Worker'}
                                      </label>
                                      {!isEscalationReviewer && (
                                        <button
                                          type="button"
                                          onClick={() => setShowAddWorker((v) => !v)}
                                          className="text-[11px] font-bold text-[#073B3E] underline cursor-pointer"
                                        >
                                          {showAddWorker ? 'Cancel' : '+ Add Field Worker'}
                                        </button>
                                      )}
                                    </div>
                                    <select
                                      id="off2-fw"
                                      value={dispatchWorkerId}
                                      onChange={(e) => setDispatchWorkerId(e.target.value)}
                                      className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-xs"
                                    >
                                      <option value="">
                                        {fieldWorkers.length === 0
                                          ? 'No field workers yet (click + Add Field Worker)'
                                          : 'Auto-assign least-loaded worker'}
                                      </option>
                                      {fieldWorkers.filter((w) => w.is_active).map((w) => (
                                        <option key={w.user_id} value={w.user_id}>{w.name} (@{w.username})</option>
                                      ))}
                                    </select>
                                  </div>
                                )}
                                {actionType === 'reassign' && !isEscalationReviewer && (
                                  <div>
                                    <label htmlFor="off2-dept" className="block text-xs font-bold text-[#202B2C] mb-1">{c.newDeptLbl}</label>
                                    <select
                                      id="off2-dept"
                                      value={reassignDept}
                                      onChange={(e) => setReassignDept(e.target.value)}
                                      className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-xs"
                                    >
                                      <option value="">{c.selectDept}</option>
                                      {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
                                    </select>
                                  </div>
                                )}
                                {actionType === 'info' && (
                                  <div>
                                    <label htmlFor="off2-infotype" className="block text-xs font-bold text-[#202B2C] mb-1">{c.infoTypeLbl}</label>
                                    <select
                                      id="off2-infotype"
                                      value={infoReqType}
                                      onChange={(e) => setInfoReqType(e.target.value)}
                                      className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-xs"
                                    >
                                      <option value="LOCATION_TEXT">{c.infoTypes.LOCATION_TEXT}</option>
                                      <option value="DETAILS">{c.infoTypes.DETAILS}</option>
                                      {!isProtected && <option value="GPS">{c.infoTypes.GPS}</option>}
                                      {!isProtected && <option value="PHOTO">{c.infoTypes.PHOTO}</option>}
                                    </select>
                                    {isProtected && <p className="text-[11px] text-amber-900 mt-1">{c.infoProtectedHint}</p>}
                                  </div>
                                )}
                              </div>

                              <div>
                                <label htmlFor="page-res-note" className="block text-xs font-bold text-[#202B2C] mb-1">{c.noteLbl}</label>
                                <textarea
                                  id="page-res-note"
                                  rows={3}
                                  value={actionNote}
                                  onChange={(e) => setActionNote(e.target.value)}
                                  className="w-full p-3 border border-[#CBD5D7] rounded text-sm bg-white focus:outline-none focus:border-[#073B3E] focus:ring-1 focus:ring-[#073B3E]"
                                  placeholder={c.notePh}
                                />
                              </div>

                              {actionType === 'resolve' && !isProtected && (
                                <div className="space-y-1 text-xs">
                                  <label className="block font-bold text-[#202B2C]">{c.afterFixLbl}</label>
                                  <div className="flex flex-wrap items-center gap-2">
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
                                          setAfterFixPhotoName(file.name);
                                        } catch (err) {
                                          setError(err?.message || c.errSave);
                                        }
                                      }}
                                      className="text-xs"
                                    />
                                    {afterFixPhotoName && (
                                      <span className="font-semibold text-[#13805C]">
                                        {c.afterFixAttached} {afterFixPhotoName}{' '}
                                        <button type="button" onClick={() => { setAfterFixPhoto(''); setAfterFixPhotoName(''); }} className="underline text-[#D32F2F] ml-1 cursor-pointer">
                                          {c.remove}
                                        </button>
                                      </span>
                                    )}
                                  </div>
                                </div>
                              )}

                              <div className="flex flex-wrap gap-2">
                                <button type="submit" disabled={submitting} className="h-10 px-4 rounded bg-[#073B3E] text-white text-xs font-bold hover:bg-[#052a2c] disabled:opacity-50 cursor-pointer">
                                  {submitting ? c.saving : c.submitAction}
                                </button>
                                <button type="button" onClick={() => setShowReceiptFor(activeTicket.grievance_id)} className="h-10 px-4 rounded border border-[#D6DFDF] text-xs font-semibold bg-white hover:bg-[#F4F6F6] cursor-pointer">
                                  {c.receiptQr}
                                </button>
                              </div>

                              {!canOfficerAct(activeTicket).canResolve && (
                                <div className="p-3 rounded border border-[#F4DC94] bg-[#FFF5D6] text-[#8A5A00] text-xs font-bold">
                                  {getTicketState(activeTicket) === 'awaiting_citizen_confirmation'
                                    ? c.waitingCitizen
                                    : c.resolvedNote(activeTicket.resolution_date)}
                                </div>
                              )}
                            </form>

                            {showAddWorker && !isSupervisor && (
                              <form
                                onSubmit={async (e) => {
                                  e.preventDefault();
                                  setError('');
                                  try {
                                    const createdFw = await createDepartmentFieldWorker({
                                      name: fwForm.name.trim(),
                                      department_id: currentUser?.department_id || 'D001',
                                      username: fwForm.username.trim() || undefined,
                                      phone: fwForm.phone.trim() || undefined,
                                      temporary_password: fwForm.temporary_password,
                                      force_password_change: false,
                                    });
                                    setFieldWorkers((prev) => [createdFw, ...prev]);
                                    setDispatchWorkerId(createdFw.user_id);
                                    setFwForm({ name: '', username: '', phone: '', temporary_password: '' });
                                    setShowAddWorker(false);
                                    setNotice(`Field worker ${createdFw.name} (@${createdFw.username}) created.`);
                                  } catch (err) {
                                    setError(err?.message || 'Unable to create field worker.');
                                  }
                                }}
                                className="p-4 border border-[#073B3E] rounded bg-white space-y-3"
                              >
                                <h3 className="text-xs font-bold text-[#073B3E] uppercase tracking-wide">
                                  Add Department Field Worker
                                </h3>
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                                  <input
                                    type="text"
                                    required
                                    placeholder="Full Name *"
                                    value={fwForm.name}
                                    onChange={(e) => setFwForm({ ...fwForm, name: e.target.value })}
                                    className="h-9 px-3 border border-[#CBD5D7] rounded text-xs"
                                  />
                                  <input
                                    type="text"
                                    placeholder="Username (optional)"
                                    value={fwForm.username}
                                    onChange={(e) => setFwForm({ ...fwForm, username: e.target.value })}
                                    className="h-9 px-3 border border-[#CBD5D7] rounded text-xs"
                                  />
                                  <input
                                    type="tel"
                                    placeholder="Mobile (optional)"
                                    value={fwForm.phone}
                                    onChange={(e) => setFwForm({ ...fwForm, phone: e.target.value })}
                                    className="h-9 px-3 border border-[#CBD5D7] rounded text-xs"
                                  />
                                  <input
                                    type="password"
                                    required
                                    minLength={6}
                                    placeholder="Password (min 6 chars) *"
                                    value={fwForm.temporary_password}
                                    onChange={(e) => setFwForm({ ...fwForm, temporary_password: e.target.value })}
                                    className="h-9 px-3 border border-[#CBD5D7] rounded text-xs"
                                  />
                                </div>
                                <div className="flex justify-end gap-2">
                                  <button type="button" onClick={() => setShowAddWorker(false)} className="h-9 px-3 rounded border border-[#D6DFDF] text-xs font-semibold cursor-pointer">
                                    Cancel
                                  </button>
                                  <button type="submit" className="h-9 px-4 rounded bg-[#E8C15A] text-[#073B3E] text-xs font-bold cursor-pointer">
                                    Create Field Worker
                                  </button>
                                </div>
                              </form>
                            )}
                          </>
                        )}
                        {detailTab === 'evidence' && <EvidenceCard grievanceId={activeTicket.grievance_id} />}
                        {detailTab === 'timeline' && (
                          <div className="space-y-2.5">
                            {timeline.length === 0 ? <p className="text-xs text-[#556466]">{c.noTimeline}</p> : timeline.map((ev, i) => (
                              <div key={ev.id || i} className="p-3.5 border border-[#D6DFDF] rounded text-xs space-y-1 bg-[#FAFBFB]">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div className="font-bold text-[#073B3E]">{ev.stage_name || ev.new_status || 'Update'}</div>
                                  {ev.updated_by && <span className="text-[11px] font-semibold text-[#556466]">{ev.updated_by} ({ev.updated_by_role})</span>}
                                </div>
                                <div className="text-[#202B2C]">{ev.description || ev.note}</div>
                                {ev.remarks && <div className="text-[#556466]">{ev.remarks}</div>}
                                {!isProtected && ev.supporting_photo_url && (
                                  <div className="pt-1.5">
                                    <img src={ev.supporting_photo_url} alt="Field verification photo" className="max-h-56 rounded border border-[#D6DFDF] object-contain bg-white" />
                                  </div>
                                )}
                                <div className="text-[#556466] font-mono">{ev.timestamp || ev.created_at}</div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                      <aside className="xl:col-span-4 space-y-3">
                        <div className="p-4 border border-[#D6DFDF] rounded bg-[#F8FAFA] space-y-2.5 text-xs">
                          <h2 className="font-bold text-sm text-[#073B3E]">{c.feedbackTitle}</h2>
                          <div className="flex justify-between"><span>{c.disputesCnt}</span><strong className="font-mono">{activeTicket.dispute_count || 0}</strong></div>
                          <div className="flex justify-between"><span>{c.repeatsCnt}</span><strong className="font-mono">{activeTicket.repeat_count || 0}</strong></div>
                          <div>
                            <div className="mb-1">{c.ratingLbl}</div>
                            <div className="inline-flex items-center gap-1" aria-label={`${activeTicket.stars || 1} / 5`}>
                              {[1, 2, 3, 4, 5].map((n) => (
                                <Star key={n} className={`w-4 h-4 ${n <= (activeTicket.stars || 1) ? 'fill-[#F4C542] text-[#C28A00]' : 'text-slate-300'}`} aria-hidden="true" />
                              ))}
                              <span className="ml-1 font-mono font-bold">{activeTicket.stars || 1}/5</span>
                            </div>
                          </div>
                          {activeTicket.resolution_date && <div className="flex justify-between"><span>{c.resolvedOnLbl}</span><strong className="font-mono">{activeTicket.resolution_date}</strong></div>}
                        </div>

                        {/* E7 Escalation Ladder & Active Owner Timer */}
                        <EscalationTimelineCard
                          grievanceId={activeTicket.grievance_id}
                          lang={lang}
                          refreshKey={`${activeTicket.dispute_count || 0}|${activeTicket.escalation_level || ''}|${activeTicket.level_due_at || ''}|${activeTicket.sla_due_date || ''}|${activeTicket.policy_version || ''}`}
                        />

                        {/* Whistleblower Identity Quorum (All-Dept Supervisor / Senior Only) */}
                        <UnmaskQuorumCard
                          grievanceId={activeTicket.grievance_id}
                          isProtected={Boolean(activeTicket.sensitive || activeTicket.identity_hiding)}
                          currentUser={currentUser}
                          onUnmasked={() => loadDetailForId(activeTicket.grievance_id)}
                        />

                        {/* SLA Risk & Pre-Mortem */}
                        <div className="p-4 border border-[#D6DFDF] rounded bg-white space-y-2.5 text-xs">
                          <h2 className="font-bold text-sm text-[#073B3E]">{c.slaRiskLbl}</h2>
                          <button
                            type="button"
                            disabled={preMortemLoading}
                            onClick={handleCheckPreMortem}
                            className="w-full h-9 px-3 border border-[#073B3E] text-[#073B3E] hover:bg-[#F4F7F7] rounded font-bold cursor-pointer"
                          >
                            {preMortemLoading ? c.checkingPreMortem : c.checkPreMortem}
                          </button>
                          {preMortem && (
                            <div className="space-y-1 pt-1 text-[#202B2C]">
                              <p>
                                <strong>{preMortem.risk_level || preMortem.tier || activeTicket.sla_alert_tier || 'NORMAL'}</strong>
                                {preMortem.risk_score !== undefined ? ` · ${Math.round(Number(preMortem.risk_score) * 100)}%` : ''}
                                {preMortem.summary ? ` — ${preMortem.summary}` : ''}
                              </p>
                              {Array.isArray(preMortem.top_factors) && preMortem.top_factors.length > 0 && (
                                <ul className="list-disc pl-4 space-y-0.5 text-[#4A5B5E]">
                                  {preMortem.top_factors.map((f, idx) => <li key={idx}>{f}</li>)}
                                </ul>
                              )}
                            </div>
                          )}

                          {/* SLA Deadline Extension Request */}
                          <div className="pt-2.5 mt-2.5 border-t border-[#E6ECEC] space-y-2">
                            <div className="font-bold text-[#073B3E]">
                              {lang === 'mr' ? 'SLA मुदतवाढ विनंती' : lang === 'hi' ? 'SLA समय-सीमा विस्तार अनुरोध' : 'Request SLA Deadline Extension'}
                            </div>
                            <div className="text-[11px] text-[#556466]">
                              {isAllDeptSupervisor
                                ? 'Submitted for Admin approval'
                                : isDeptSupervisor
                                  ? 'Submitted for All-Dept Supervisor / Admin approval'
                                  : 'Submitted for Departmental Supervisor / Admin approval'}
                            </div>
                            {activeTicket.sla_due_date && (
                              <div className="text-[11px] text-[#556466]">
                                Current SLA: <span className="font-mono font-semibold text-[#073B3E]">{getFormattedDueDate(activeTicket)}</span>
                              </div>
                            )}
                            {!['Resolved', 'Closed', 'Auto-Closed'].includes(activeTicket.status) && (
                              <div className="space-y-1.5">
                                <input
                                  type="date"
                                  value={extProposedDate}
                                  min={new Date().toISOString().slice(0, 10)}
                                  onChange={(e) => setExtProposedDate(e.target.value)}
                                  className="w-full h-8 px-2 border border-[#CBD5D7] rounded bg-white text-xs text-[#202B2C]"
                                  aria-label="Proposed revised SLA date"
                                />
                                <input
                                  type="text"
                                  value={extReason}
                                  onChange={(e) => setExtReason(e.target.value)}
                                  placeholder={lang === 'mr' ? 'कारण (उदा. स्टील / साहित्य उपलब्ध नाही)' : lang === 'hi' ? 'कारण (जैसे स्टील / सामग्री उपलब्ध नहीं)' : 'Reason (e.g., unavailability of steel / materials)'}
                                  className="w-full h-8 px-2 border border-[#CBD5D7] rounded bg-white text-xs text-[#202B2C]"
                                />
                                <button
                                  type="button"
                                  disabled={extBusy || !extProposedDate || extReason.trim().length < 5}
                                  onClick={async () => {
                                    setExtBusy(true);
                                    setExtNotice('');
                                    try {
                                      await requestSlaExtension(activeTicket.grievance_id, {
                                        proposed_due_date: extProposedDate,
                                        reason: extReason.trim(),
                                      });
                                      setExtNotice('Extension request submitted for Admin approval.');
                                      setExtReason('');
                                      const updated = await fetchSlaExtensions({ grievanceId: activeTicket.grievance_id }).catch(() => []);
                                      setSlaExtensions(Array.isArray(updated) ? updated : []);
                                    } catch (err) {
                                      setExtNotice(err?.message || 'Failed to submit extension request.');
                                    } finally {
                                      setExtBusy(false);
                                    }
                                  }}
                                  className="w-full h-8 px-3 bg-[#073B3E] text-white hover:bg-[#0B5357] disabled:opacity-50 rounded font-bold cursor-pointer"
                                >
                                  {extBusy ? 'Submitting...' : 'Submit Extension Request'}
                                </button>
                              </div>
                            )}
                            {extNotice && (
                              <p className="text-[11px] font-semibold text-[#0F766E]">{extNotice}</p>
                            )}
                            {slaExtensions.length > 0 && (
                              <div className="space-y-1.5 pt-1">
                                {slaExtensions.map((req) => (
                                  <div key={req.id} className="p-2 rounded border border-[#E2E8F0] bg-[#F8FAFC] space-y-0.5">
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="font-mono font-semibold text-[#073B3E]">
                                        {req.current_due_date ? String(req.current_due_date).slice(0, 10) : 'Current'} → {req.proposed_due_date ? String(req.proposed_due_date).slice(0, 10) : '—'}
                                      </span>
                                      <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                        req.status === 'APPROVED' ? 'bg-[#DCFCE7] text-[#166534]' :
                                        req.status === 'REJECTED' ? 'bg-[#FEE2E2] text-[#991B1B]' :
                                        'bg-[#FEF3C7] text-[#92400E]'
                                      }`}>
                                        {req.status}
                                      </span>
                                    </div>
                                    <div className="text-[11px] text-[#4A5B5E]">{req.reason}</div>
                                    {req.review_note && (
                                      <div className="text-[10px] text-[#64748B]">Reviewed: {req.review_note}</div>
                                    )}
                                    {isSupervisor && req.status === 'PENDING' && req.requested_by_id !== currentUser?.user_id && (
                                      <div className="flex flex-wrap gap-1.5 pt-1">
                                        <button
                                          type="button"
                                          disabled={extBusy}
                                          onClick={async () => {
                                            setExtBusy(true);
                                            try {
                                              await decideSlaExtension(req.id, { decision: 'APPROVED', note: `Approved by ${currentUser?.name || 'Supervisor'}` });
                                              setExtNotice('SLA extension approved and concerned citizen notified.');
                                              await loadDetailForId(activeTicket.grievance_id);
                                            } catch (err) {
                                              setExtNotice(err?.message || 'Unable to approve extension.');
                                            } finally {
                                              setExtBusy(false);
                                            }
                                          }}
                                          className="h-7 px-2.5 rounded bg-[#073B3E] text-white text-[11px] font-bold cursor-pointer disabled:opacity-50"
                                        >
                                          Approve & Notify Citizen
                                        </button>
                                        <button
                                          type="button"
                                          disabled={extBusy}
                                          onClick={async () => {
                                            setExtBusy(true);
                                            try {
                                              await decideSlaExtension(req.id, { decision: 'REJECTED', note: `Rejected by ${currentUser?.name || 'Supervisor'}` });
                                              setExtNotice('SLA extension rejected.');
                                              await loadDetailForId(activeTicket.grievance_id);
                                            } catch (err) {
                                              setExtNotice(err?.message || 'Unable to reject extension.');
                                            } finally {
                                              setExtBusy(false);
                                            }
                                          }}
                                          className="h-7 px-2.5 rounded border border-[#CBD5D7] text-[#991B1B] text-[11px] font-bold cursor-pointer disabled:opacity-50"
                                        >
                                          Reject
                                        </button>
                                      </div>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>
                      </aside>
                    </div>
                  </div>
                </div>
              );
            })()
          ) : (
            <>
              {/* Dashboard Header (Option 4) */}
              <div className="relative z-20 flex flex-wrap items-center justify-between gap-3 py-0.5 px-1">
                <div className="hidden sm:block pointer-events-none select-none absolute inset-0 overflow-hidden" aria-hidden="true">
                  <img src="/brand/nmc-building.jpg" alt="" className="absolute right-8 -bottom-2 h-28 w-64 object-cover rounded-sm opacity-[0.09]" />
                </div>
                <div className="relative z-10 flex items-center gap-3 min-w-0">
                  <span className="w-1.5 h-11 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-[#556466]">{c.welcome} {currentUser?.name || 'Officer'}</div>
                    <h1 className="text-2xl font-bold text-[#073B3E] leading-tight tracking-tight" style={{ fontFamily: 'var(--ux4g-font-family-display)' }}>
                      {section === 'queue'
                        ? (isSupervisor ? c.secQueueSup : isSenior ? c.secQueueSen : c.secQueue)
                        : section === 'groups'
                          ? c.secGroups
                          : section === 'officers'
                            ? c.secOfficers
                            : section === 'map'
                              ? c.secMap
                              : section === 'performance'
                                ? c.secPerformance
                                : section === 'alerts'
                                  ? c.secAlerts
                                  : c.secReports}
                    </h1>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  <div className="h-9 px-3 rounded border border-[#D6DFDF] bg-white text-xs font-semibold text-[#202B2C] inline-flex items-center gap-1.5 whitespace-nowrap">
                    <Calendar className="w-3.5 h-3.5 text-[#556466]" />
                    <span>{formatHeaderDate(lang)}</span>
                  </div>

                  {section === 'queue' && (
                    <div className="hidden sm:inline-flex border border-[#D6DFDF] rounded bg-white overflow-hidden" role="group" aria-label="View mode">
                      <button type="button" onClick={() => setViewMode('table')} className={`h-9 px-2.5 text-xs font-semibold inline-flex items-center gap-1 cursor-pointer ${viewMode === 'table' ? 'bg-[#073B3E] text-white' : 'text-[#202B2C]'}`}>
                        <Table2 className="w-3.5 h-3.5" /> {c.viewTable}
                      </button>
                      <button type="button" onClick={() => setViewMode('cards')} className={`h-9 px-2.5 text-xs font-semibold inline-flex items-center gap-1 cursor-pointer border-l border-[#D6DFDF] ${viewMode === 'cards' ? 'bg-[#073B3E] text-white' : 'text-[#202B2C]'}`}>
                        <LayoutGrid className="w-3.5 h-3.5" /> {c.viewCards}
                      </button>
                    </div>
                  )}

                  {/* Notification Bell Dropdown */}
                  <div className="relative" ref={notifRef}>
                    <button
                      type="button"
                      onClick={() => setNotifOpen((v) => !v)}
                      aria-label={`${c.notifications} (${totalNotifCount})`}
                      className="relative h-9 w-9 rounded border border-[#D6DFDF] bg-white flex items-center justify-center text-[#202B2C] hover:bg-[#F4F6F6] cursor-pointer transition-colors"
                    >
                      <Bell className="w-4 h-4" />
                      {totalNotifCount > 0 && (
                        <span className="absolute -top-1.5 -right-1.5 min-w-[1.125rem] h-[1.125rem] px-1 rounded-full bg-[#D32F2F] text-white text-[10px] font-bold flex items-center justify-center leading-none">
                          {totalNotifCount}
                        </span>
                      )}
                    </button>
                    {notifOpen && (
                      <div className="absolute right-0 mt-1.5 w-72 bg-white border border-[#D6DFDF] rounded shadow-md z-50 overflow-hidden">
                        <div className="px-3 py-2 border-b border-[#E6ECEC] flex items-center justify-between bg-[#F8FAFA]">
                          <span className="text-xs font-bold text-[#073B3E]">{c.notifications}</span>
                          <button type="button" onClick={() => { setNotifOpen(false); setSection('alerts'); }} className="text-[11px] font-semibold text-[#073B3E] underline cursor-pointer">
                            {c.viewAll}
                          </button>
                        </div>
                        <div className="max-h-60 overflow-y-auto divide-y divide-[#EDF1F1]">
                          {totalNotifCount === 0 ? (
                            <div className="px-3 py-4 text-xs text-[#556466] text-center">{c.noNotifs}</div>
                          ) : (
                            <>
                              {reopenAlerts.slice(0, 3).map((t) => (
                                <button key={`reopen-${t.grievance_id}`} type="button" onClick={() => { setNotifOpen(false); openComplaint(t.grievance_id); }} className="w-full text-left px-3 py-2.5 hover:bg-[#F4F6F6] cursor-pointer">
                                  <div className="text-xs font-bold text-[#D32F2F] font-mono">{t.grievance_id}</div>
                                  <div className="text-[11px] text-[#556466] truncate">{c.reopenedBanner(t.dispute_count || 1)}</div>
                                </button>
                              ))}
                              {filteredAlerts.slice(0, 4).map((n) => (
                                <button key={`notif-${n.id}`} type="button" onClick={() => { setNotifOpen(false); openComplaint(n.grievance_id); }} className="w-full text-left px-3 py-2.5 hover:bg-[#F4F6F6] cursor-pointer">
                                  <div className="text-xs font-bold text-[#073B3E] font-mono">{n.grievance_id || n.title}</div>
                                  <div className="text-[11px] text-[#556466] truncate">{n.message}</div>
                                </button>
                              ))}
                            </>
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  {section === 'reports' && (
                    <div className="inline-flex items-center gap-2">
                      <select
                        aria-label="Report period"
                        value={reportPeriod}
                        onChange={(e) => setReportPeriod(e.target.value)}
                        className="h-9 px-2.5 rounded border border-[#CBD5D7] bg-white text-[#073B3E] text-xs font-semibold"
                      >
                        <option value="weekly">Weekly (7d)</option>
                        <option value="monthly">Monthly (30d)</option>
                        <option value="yearly">Yearly (365d)</option>
                      </select>
                      <button
                        type="button"
                        onClick={() => (isAllDeptSupervisor ? downloadAllDepartmentsWeeklyReport('Nanded District', reportPeriod) : downloadWeeklyReport('Nanded District', reportPeriod)).catch(() => setError(c.errLoad))}
                        className="h-9 px-3 rounded border border-[#073B3E] bg-white text-[#073B3E] text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#F0F5F5] cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>{`Download ${reportPeriod.charAt(0).toUpperCase() + reportPeriod.slice(1)} PDF`}</span>
                      </button>
                    </div>
                  )}

                  <button type="button" onClick={() => loadData()} className="h-9 px-3.5 rounded bg-[#E8C15A] hover:bg-[#DCB246] text-[#073B3E] text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition-colors">
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>{c.refresh}</span>
                  </button>
                </div>
              </div>

              {section === 'queue' && (
                <div className="space-y-4">
                  {/* E3: Inter-Department Chain-of-Custody & Linked Tasks (Dropdown) */}
                  {deptTasks.length > 0 && (
                    <div className="bg-white border border-[#073B3E]/25 rounded-lg overflow-hidden">
                      <button
                        type="button"
                        aria-expanded={interDeptOpen}
                        onClick={() => setInterDeptOpen((v) => !v)}
                        className="w-full px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 hover:bg-[#F8FAFA] cursor-pointer transition-colors text-left"
                      >
                        <div className="flex items-center gap-2 text-xs font-bold text-[#073B3E] uppercase tracking-wider">
                          <ChevronDown className={`w-4 h-4 transition-transform ${interDeptOpen ? 'rotate-180' : ''}`} />
                          <span>
                            {lang === 'mr'
                              ? 'आंतर-विभागीय प्रकरणे (Chain of Custody)'
                              : lang === 'hi'
                                ? 'अंतर-विभागीय मामले (Chain of Custody)'
                                : 'Inter-Department Cases (Chain of Custody)'}
                          </span>
                        </div>
                        <span className="text-[11px] font-semibold text-slate-600">
                          {deptTasks.filter((t) => t.readiness === 'READY').length} Active ·{' '}
                          {deptTasks.filter((t) => t.readiness === 'BLOCKED').length} Upcoming ·{' '}
                          {deptTasks.filter((t) => t.readiness === 'DONE').length} Done
                        </span>
                      </button>
                      {interDeptOpen && (
                        <div className="px-3.5 pb-3.5 pt-1 border-t border-[#E5ECEC] space-y-2">
                          {deptTasks.map((tk) => (
                          <div key={tk.id} className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded border border-[#E5ECEC] bg-[#F8FAFA] text-xs">
                            <div className="space-y-0.5 min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => openComplaint(tk.grievance_id)}
                                  className="font-mono font-bold text-[#073B3E] underline hover:text-[#0A4D51] cursor-pointer"
                                >
                                  {tk.grievance_id}
                                </button>
                                <span className={`px-2 py-0.5 rounded font-bold text-[10px] uppercase ${
                                  tk.readiness === 'DONE'
                                    ? 'bg-[#E6F4EF] text-[#13805C]'
                                    : tk.readiness === 'BLOCKED'
                                      ? 'bg-slate-200 text-slate-700'
                                      : 'bg-[#FFF3CD] text-[#8A5A00]'
                                }`}>
                                  {tk.readiness === 'DONE'
                                    ? 'COMPLETED'
                                    : tk.readiness === 'BLOCKED'
                                      ? 'UPCOMING'
                                      : 'ACTIVE CUSTODY'}
                                </span>
                                {tk.total_stages >= 2 && (
                                  <span className="text-[10px] font-mono text-slate-600">
                                    Stage {tk.stage_order}/{tk.total_stages} ({tk.completed_stages}/{tk.total_stages} done)
                                  </span>
                                )}
                              </div>
                              <div className="text-[#334144]">{tk.title}</div>
                              {tk.readiness === 'BLOCKED' && tk.current_active_dept_name && (
                                <div className="text-[11px] text-slate-600">
                                  Currently with: <strong>{tk.current_active_dept_name}</strong>
                                  {tk.current_active_officer ? ` (${tk.current_active_officer})` : ''}
                                </div>
                              )}
                            </div>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => openComplaint(tk.grievance_id)}
                                className="h-8 px-3 rounded border border-[#073B3E] bg-white hover:bg-[#F4F7F7] text-[#073B3E] font-semibold inline-flex items-center cursor-pointer"
                              >
                                {tk.readiness === 'READY' ? 'Open & Work →' : 'Track Case →'}
                              </button>
                            </div>
                          </div>
                        ))}
                        </div>
                      )}
                    </div>
                  )}
                  {/* 6 Status Filter Pills */}
                  <div className="flex flex-wrap items-center gap-2">
                    {statCards.map((card) => {
                      const active = statusTab === card.id;
                      const badgeClass = active
                        ? 'bg-[#E8C15A] text-[#073B3E]'
                        : card.id === 'needs_action' || card.id === 'due_soon'
                          ? 'bg-[#FFF3CD] text-[#8A5A00]'
                          : card.id === 'reopened'
                            ? 'bg-[#FDECEC] text-[#B71C1C]'
                            : card.id === 'in_progress'
                              ? 'bg-[#E6F0FA] text-[#1D4ED8]'
                              : card.id === 'resolved'
                                ? 'bg-[#E6F4EF] text-[#13805C]'
                                : 'bg-[#EEF2F2] text-[#334144]';
                      return (
                        <button
                          key={card.id}
                          type="button"
                          aria-pressed={active}
                          onClick={() => setStatusTab(card.id)}
                          className={`h-9 px-3.5 rounded-lg border text-xs font-semibold inline-flex items-center gap-2 cursor-pointer transition-colors whitespace-nowrap ${
                            active ? 'bg-[#073B3E] border-[#073B3E] text-white' : 'bg-white border-[#DCE3E3] text-[#202B2C] hover:bg-[#F4F7F7]'
                          }`}
                        >
                          <span>{card.label}</span>
                          <span className={`min-w-[1.25rem] text-center px-1.5 py-0.5 rounded font-mono text-[11px] font-bold leading-none ${badgeClass}`}>{card.count}</span>
                        </button>
                      );
                    })}
                  </div>

                  {/* Search & Filter Toggle */}
                  <div className="space-y-2">
                    <div className="flex items-center gap-2">
                      <div className="relative flex-1 flex items-center">
                        <Search className="w-4 h-4 absolute left-3.5 text-[#64748B] pointer-events-none" />
                        <input
                          type="search"
                          value={search}
                          onChange={(e) => setSearch(e.target.value)}
                          placeholder={c.searchPh}
                          className="w-full h-10 pl-10 pr-3 border border-[#DCE3E3] rounded-lg text-sm bg-white text-[#202B2C] placeholder:text-[#64748B] focus:outline-none focus:border-[#073B3E] focus:ring-1 focus:ring-[#073B3E]"
                        />
                      </div>
                      <button
                        type="button"
                        aria-expanded={showFilters}
                        aria-label="Toggle filters"
                        onClick={() => setShowFilters((v) => !v)}
                        className={`h-10 w-10 rounded-lg border flex items-center justify-center cursor-pointer transition-colors flex-shrink-0 ${
                          showFilters ? 'bg-[#073B3E] border-[#073B3E] text-white' : 'bg-white border-[#DCE3E3] text-[#202B2C] hover:bg-[#F4F7F7]'
                        }`}
                      >
                        <Filter className="w-4 h-4" />
                      </button>
                    </div>

                    {showFilters && (
                      <div className="bg-white border border-[#DCE3E3] rounded-lg px-3 py-2 flex flex-wrap items-center gap-1.5">
                        <select aria-label="Sort" value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          <option value="priority">{c.sortPrio}</option>
                          <option value="newest">{c.sortNew}</option>
                        </select>
                        <select aria-label="Time" value={timeFilter} onChange={(e) => setTimeFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          <option value="all">{c.allTime}</option>
                          <option value="today">{c.today}</option>
                          <option value="week">{c.last7}</option>
                        </select>
                        <select aria-label="Taluka" value={talukaFilter} onChange={(e) => setTalukaFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          {talukas.map((tk) => <option key={tk} value={tk}>{tk === 'ALL' ? c.allTalukas : tk}</option>)}
                        </select>
                        <select aria-label="Category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          {categoriesList.map((cat) => <option key={cat} value={cat}>{cat === 'ALL' ? c.allCats : cat}</option>)}
                        </select>
                        <select aria-label="Priority" value={prioFilter} onChange={(e) => setPrioFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          <option value="ALL">{c.allPrios}</option>
                          <option value="CRITICAL">{c.critical}</option>
                          <option value="HIGH">{c.high}</option>
                          <option value="MEDIUM">{c.medium}</option>
                          <option value="LOW">{c.low}</option>
                        </select>
                        <select aria-label="Routing" value={gateFilter} onChange={(e) => setGateFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-[13px] bg-white">
                          <option value="ALL">{c.allRouting}</option>
                          <option value="AUTO_ROUTED">{c.autoRouted}</option>
                          <option value="HUMAN_REVIEW_REQUIRED">{c.needsReview}</option>
                        </select>
                        <button
                          type="button"
                          aria-pressed={atRiskOnly}
                          onClick={() => setAtRiskOnly((v) => !v)}
                          className={`h-8 px-2.5 rounded-sm border text-[13px] font-semibold inline-flex items-center gap-1 cursor-pointer ${
                            atRiskOnly ? 'bg-[#FDECEC] border-[#D32F2F] text-[#D32F2F]' : 'bg-white border-transparent text-[#202B2C] hover:bg-[#F4F6F6]'
                          }`}
                        >
                          <ShieldAlert className="w-3.5 h-3.5" />
                          <span>{c.atRisk}</span>
                        </button>
                        <button type="button" onClick={clearAllFilters} className="ml-auto h-8 px-2.5 rounded-sm border border-[#CBD5D7] bg-white text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer">
                          <RefreshCw className="w-3 h-3" />
                          <span>{c.clearFilters}</span>
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Queue Content */}
                  {loading ? (
                    <div className="h-48 bg-white border border-[#DCE3E3] rounded animate-pulse" />
                  ) : filtered.length === 0 ? (
                    <div className="p-6 bg-white border border-[#DCE3E3] rounded text-sm text-[#556466] flex flex-wrap items-center justify-between gap-2">
                      <span>{activeFilterCount > 0 ? `${c.noMatch} (${activeFilterCount}).` : c.noTickets}</span>
                      {activeFilterCount > 0 && (
                        <button type="button" onClick={clearAllFilters} className="h-9 px-3 rounded bg-[#F4C542] text-[#073B3E] text-xs font-bold cursor-pointer">
                          {c.clearFilters}
                        </button>
                      )}
                    </div>
                  ) : viewMode === 'table' ? (
                    <div className="bg-white border border-[#DCE3E3] rounded overflow-hidden">
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse text-sm">
                          <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
                            <tr className="text-xs font-bold tracking-wide">
                              <th className="py-3 px-4 whitespace-nowrap">{c.colCaseId}</th>
                              <th className="py-3 px-4">{c.colSummary}</th>
                              {isEscalationReviewer && <th className="py-3 px-4 whitespace-nowrap">{c.colDept}</th>}
                              <th className="py-3 px-4 whitespace-nowrap">{c.colLoc}</th>
                              <th className="py-3 px-4 whitespace-nowrap">{c.colPrio}</th>
                              <th className="py-3 px-4 whitespace-nowrap">{c.colDeadline}</th>
                              <th className="py-3 px-4 whitespace-nowrap">{c.colStatus}</th>
                              <th className="py-3 px-4 text-right whitespace-nowrap">{c.colAction}</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#E6ECEC]">
                            {paginated.map((item) => {
                              const deadline = getDeadlinePhrase(item, lang);
                              const dueDate = getFormattedDueDate(item);
                              const isUrgentDeadline = /today|overdue|hour|मुदतबाह्य|आज|अतिदेय/i.test(deadline);
                              const isProt = Boolean(item.sensitive || item.identity_hiding);
                              return (
                                <tr
                                  key={item.grievance_id}
                                  onClick={() => openComplaint(item.grievance_id)}
                                  className={`hover:bg-[#F8FAFA] cursor-pointer transition-colors align-middle ${getRowAccentClass(item)}`}
                                >
                                  <td className="py-3.5 px-4 whitespace-nowrap">
                                    <a
                                      href={`#/${rolePrefix}/complaints/${encodeURIComponent(item.grievance_id)}`}
                                      onClick={(e) => { e.stopPropagation(); openComplaint(item.grievance_id); }}
                                      className={`inline-block px-2.5 py-1 rounded-full border font-mono text-xs font-bold no-underline ${getCaseIdBadgeClass(item)}`}
                                    >
                                      {item.grievance_id}
                                    </a>
                                    {(() => {
                                      const mixTask = deptTasks.find((tk) => tk.grievance_id === item.grievance_id);
                                      if (!mixTask) return null;
                                      const label = mixTask.readiness === 'BLOCKED' ? 'UPCOMING' : mixTask.readiness;
                                      const mixBadgeClass = mixTask.readiness === 'READY'
                                        ? 'bg-[#D1FAE5] text-[#065F46] border border-[#6EE7B7]'
                                        : mixTask.readiness === 'BLOCKED'
                                          ? 'bg-[#FEF3C7] text-[#92400E] border border-[#FCD34D]'
                                          : 'bg-[#E6F4EF] text-[#13805C] border border-[#B7DEC9]';
                                      return (
                                        <span
                                          title={`${mixTask.title}${mixTask.deadline ? ` · Due ${String(mixTask.deadline).slice(0, 10)}` : ''}${mixTask.depends_on_id ? ` · Waiting on task #${mixTask.depends_on_id}` : ''}`}
                                          className={`ml-1.5 inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide ${mixBadgeClass}`}
                                        >
                                          MIX · {label}
                                        </span>
                                      );
                                    })()}
                                    {(item.stars || 1) > 1 && <span className="ml-1.5 text-xs font-bold text-amber-800">★×{item.stars}</span>}
                                    {(item.open_info_requests_count || 0) > 0 && (
                                      <span className="block text-[10px] font-bold text-amber-800 mt-0.5">{c.awaitingCitizen}</span>
                                    )}
                                  </td>
                                  <td className="py-3.5 px-4 max-w-sm">
                                    <p className="text-[13px] text-[#202B2C] font-medium line-clamp-1">
                                      {((item.sensitive || item.identity_hiding) && String(item.ai_summary || '').startsWith('Confidential '))
                                        ? (item.original_text || item.complaint_text || item.ai_summary)
                                        : (item.english_translation || item.ai_summary || item.complaint_text)}
                                    </p>
                                  </td>
                                  {isEscalationReviewer && <td className="py-3.5 px-4 text-xs whitespace-nowrap">{getDepartmentName(item, deptList, '—')}</td>}
                                  <td className="py-3.5 px-4 whitespace-nowrap text-xs text-[#202B2C]">
                                    <span className="inline-flex items-center gap-1.5">
                                      <MapPin className="w-3.5 h-3.5 text-[#D32F2F] flex-shrink-0" aria-hidden="true" />
                                      <span>{isProt ? c.hidden : (item.broad_location_taluka || 'Nanded')}</span>
                                    </span>
                                  </td>
                                  <td className="py-3.5 px-4 whitespace-nowrap">{renderPriorityBadge(item.priority)}</td>
                                  <td className="py-3.5 px-4 whitespace-nowrap text-xs">
                                    <span className={`inline-flex items-center gap-1.5 font-medium ${isUrgentDeadline ? 'text-[#D32F2F]' : 'text-[#202B2C]'}`}>
                                      <Clock className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />
                                      <span>{deadline}</span>
                                    </span>
                                    {dueDate && <div className="text-[11px] font-mono text-[#556466] mt-0.5">{dueDate}</div>}
                                  </td>
                                  <td className="py-3.5 px-4 whitespace-nowrap">{renderStatusBadge(item)}</td>
                                  <td className="py-3.5 px-4 text-right whitespace-nowrap">
                                    <div className="inline-flex items-center justify-end gap-1.5">
                                      <button
                                        type="button"
                                        onClick={(e) => { e.stopPropagation(); openComplaint(item.grievance_id); }}
                                        className="h-8 w-8 rounded-md bg-[#E8C15A] hover:bg-[#DCB246] text-[#073B3E] inline-flex items-center justify-center cursor-pointer transition-colors"
                                        aria-label={`${c.view} ${item.grievance_id}`}
                                      >
                                        <Eye className="w-4 h-4" />
                                      </button>
                                      <button
                                        type="button"
                                        disabled={isProt}
                                        title={isProt ? 'Location hidden for sensitive/protected case' : c.locationDetails}
                                        aria-label={`${c.locationDetails} ${item.grievance_id}`}
                                        onClick={(e) => { e.stopPropagation(); if (!isProt) setShowLocationFor(item); }}
                                        className={`h-8 w-8 rounded inline-flex items-center justify-center ${
                                          isProt
                                            ? 'text-[#94A3B8] opacity-40 cursor-not-allowed'
                                            : 'hover:bg-[#EEF2F2] text-[#556466] cursor-pointer'
                                        }`}
                                      >
                                        <MoreVertical className="w-4 h-4" />
                                      </button>
                                    </div>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>

                      <div className="px-4 py-3 border-t border-[#E6ECEC] bg-[#FAFBFB] flex flex-wrap items-center justify-between gap-2 text-xs text-[#556466]">
                        <span>
                          {c.showing} <strong className="text-[#202B2C]">{filtered.length === 0 ? 0 : startIdx + 1}–{Math.min(startIdx + PAGE_SIZE, filtered.length)}</strong> {c.of} <strong className="text-[#202B2C]">{filtered.length}</strong> {c.complaintsWord}
                        </span>
                        <div className="inline-flex items-center gap-1">
                          <button type="button" disabled={safePage <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))} aria-label={c.prev} className="h-8 w-8 rounded border border-[#D6DFDF] bg-white flex items-center justify-center disabled:opacity-40 cursor-pointer">
                            <ChevronLeft className="w-4 h-4" />
                          </button>
                          {Array.from({ length: totalPages }, (_, i) => i + 1).slice(0, 5).map((n) => (
                            <button key={n} type="button" onClick={() => setPage(n)} aria-current={safePage === n ? 'page' : undefined} className={`h-8 min-w-[2rem] px-2 rounded text-xs font-bold cursor-pointer ${safePage === n ? 'bg-[#E8C15A] text-[#073B3E]' : 'border border-[#D6DFDF] bg-white text-[#202B2C]'}`}>
                              {n}
                            </button>
                          ))}
                          <button type="button" disabled={safePage >= totalPages} onClick={() => setPage((p) => Math.min(totalPages, p + 1))} aria-label={c.next} className="h-8 w-8 rounded border border-[#D6DFDF] bg-white flex items-center justify-center disabled:opacity-40 cursor-pointer">
                            <ChevronRight className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {paginated.map((item) => {
                        const isProt = Boolean(item.sensitive || item.identity_hiding);
                        return (
                          <article key={item.grievance_id} onClick={() => openComplaint(item.grievance_id)} className={`p-4 bg-white border border-[#DCE3E3] rounded space-y-2.5 cursor-pointer hover:shadow-sm transition-shadow ${getRowAccentClass(item)}`}>
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <a href={`#/${rolePrefix}/complaints/${encodeURIComponent(item.grievance_id)}`} onClick={(e) => { e.stopPropagation(); openComplaint(item.grievance_id); }} className={`inline-block px-2.5 py-0.5 rounded-full border font-mono text-xs font-bold no-underline ${getCaseIdBadgeClass(item)}`}>
                                {item.grievance_id}
                              </a>
                              <div className="flex items-center gap-2">{renderPriorityBadge(item.priority)}{renderStatusBadge(item)}</div>
                            </div>
                            <p className="text-[13px] font-medium text-[#202B2C] leading-snug line-clamp-2">{((item.sensitive || item.identity_hiding) && String(item.ai_summary || '').startsWith('Confidential ')) ? (item.original_text || item.complaint_text || item.ai_summary) : (item.english_translation || item.ai_summary || item.complaint_text)}</p>
                            <div className="flex items-center justify-between text-xs text-[#556466] pt-2 border-t border-[#EDF1F1]">
                              <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5 text-[#D32F2F]" /> {isProt ? c.hidden : (item.broad_location_taluka || 'Nanded')}</span>
                              <button type="button" onClick={(e) => { e.stopPropagation(); openComplaint(item.grievance_id); }} className="h-7 px-3 rounded-full bg-[#F4C542] text-[#073B3E] text-xs font-bold inline-flex items-center gap-1 cursor-pointer">
                                <Eye className="w-3 h-3" /> {c.view}
                              </button>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {section === 'groups' && !isEscalationReviewer && (
                <div className="space-y-3">
                  {clusters.length === 0 ? (
                    <div className="p-6 bg-white border border-[#DCE3E3] rounded-sm text-sm text-[#556466]">{c.noDups}</div>
                  ) : clusters.map((cl, groupIdx) => {
                    const groupId = cl.incident_group_id || cl.cluster_id;
                    const problemTitle = cl.summary || cl.title || cl.category || cl.taluka || groupId;
                    const embeddedMembers = Array.isArray(cl.members) ? cl.members : [];
                    const localMembers = tickets.filter((t) => t.incident_group_id === groupId || t.cluster_id === groupId);
                    const members = groupMembersMap[groupId] || (embeddedMembers.length > 0 ? embeddedMembers : localMembers);
                    const memberCount = cl.count || cl.member_count || cl.complaint_count || members.length || 0;
                    const isOpen = expandedGroupId === groupId;

                    const toggleGroup = async () => {
                      if (isOpen) { setExpandedGroupId(null); return; }
                      setExpandedGroupId(groupId);
                      if (!groupMembersMap[groupId] && embeddedMembers.length === 0) {
                        setGroupMembersLoading(true);
                        try {
                          const res = await fetchClusterMembers(groupId);
                          const list = Array.isArray(res?.members) ? res.members : (Array.isArray(res) ? res : []);
                          setGroupMembersMap((prev) => ({ ...prev, [groupId]: list }));
                        } catch {
                          setGroupMembersMap((prev) => ({ ...prev, [groupId]: localMembers }));
                        } finally {
                          setGroupMembersLoading(false);
                        }
                      }
                    };

                    return (
                      <div key={groupId} className="bg-white border border-[#DCE3E3] rounded-sm overflow-hidden">
                        <button type="button" aria-expanded={isOpen} onClick={toggleGroup} className="w-full px-4 py-3.5 flex items-center justify-between gap-3 text-left hover:bg-[#F4F7F7] cursor-pointer transition-colors">
                          <div className="flex items-center gap-3 min-w-0">
                            <span className="w-6 h-6 rounded-sm bg-[#073B3E] text-white text-xs font-bold font-mono flex items-center justify-center flex-shrink-0">{groupIdx + 1}</span>
                            <div className="min-w-0">
                              <div className="text-sm font-bold text-[#073B3E] truncate">{problemTitle}</div>
                              <div className="text-[11px] font-mono text-[#556466] mt-0.5">{groupId}</div>
                            </div>
                          </div>
                          <div className="flex items-center gap-2.5 flex-shrink-0">
                            <span className="px-2.5 py-0.5 rounded-full bg-[#E8C15A] text-[#073B3E] text-xs font-bold whitespace-nowrap">
                              {memberCount} {c.complaintsCountWord(memberCount)}
                            </span>
                            <ChevronDown className={`w-4 h-4 text-[#073B3E] transition-transform ${isOpen ? 'rotate-180' : ''}`} />
                          </div>
                        </button>

                        {isOpen && (
                          <div className="border-t border-[#E6ECEC] bg-[#FAFBFB]">
                            {groupMembersLoading && members.length === 0 ? (
                              <div className="px-4 py-3 text-xs text-[#556466]">{c.loadingDetail}</div>
                            ) : members.length === 0 ? (
                              <div className="px-4 py-3 text-xs text-[#556466]">{c.noDups}</div>
                            ) : (
                              <ul className="divide-y divide-[#E6ECEC]">
                                {members.map((m, idx) => {
                                  const cid = m.grievance_id || m.id;
                                  const citizen = m.citizen_name || (m.sensitive || m.identity_hiding ? c.hidden : 'Citizen');
                                  return (
                                    <li key={cid} className="px-4 py-3 flex flex-wrap items-center justify-between gap-3 hover:bg-[#F0F5F5]">
                                      <button type="button" onClick={() => openComplaint(cid)} className="flex items-center gap-3 min-w-0 flex-1 text-left cursor-pointer">
                                        <span className="w-5 text-xs font-bold font-mono text-[#556466] flex-shrink-0">{idx + 1}.</span>
                                        <span className="px-2 py-0.5 rounded-sm bg-[#F2F6F6] border border-[#CBD7D7] text-[#073B3E] font-mono text-xs font-bold flex-shrink-0">{cid}</span>
                                        <span className="text-xs font-semibold text-[#202B2C] truncate">{citizen} — {m.ai_summary || m.complaint_text}</span>
                                      </button>
                                      <div className="flex items-center gap-2">
                                        <button type="button" onClick={() => openComplaint(cid)} className="text-[11px] font-semibold text-[#073B3E] underline cursor-pointer">
                                          {c.openComplaint}
                                        </button>
                                      </div>
                                    </li>
                                  );
                                })}
                              </ul>
                            )}

                            {/* Bulk Update Entire Cluster (Individual Citizen Notifications) */}
                            {members.length > 0 && (
                              <form
                                onSubmit={async (e) => {
                                  e.preventDefault();
                                  setError('');
                                  setClusterBulkBusy(true);
                                  try {
                                    const res = await bulkUpdateCluster(groupId, {
                                      status: clusterBulkStatus,
                                      resolution_text: clusterBulkNote.trim() || undefined,
                                    });
                                    setClusterBulkNote('');
                                    setNotice(`Updated ${res.updated_count} ticket(s) in cluster ${groupId}; each citizen notified individually.`);
                                    setGroupMembersMap((prev) => {
                                      const next = { ...prev };
                                      delete next[groupId];
                                      return next;
                                    });
                                    await loadData();
                                  } catch (err) {
                                    setError(err?.message || 'Cluster update failed.');
                                  } finally {
                                    setClusterBulkBusy(false);
                                  }
                                }}
                                className="px-4 py-3 border-t border-[#DCE3E3] bg-[#F4F7F7] flex flex-wrap items-center gap-2"
                              >
                                <span className="text-xs font-bold text-[#073B3E] mr-1">
                                  {lang === 'mr' ? 'गट एकत्रित अपडेट:' : lang === 'hi' ? 'समूह एकसाथ अपडेट:' : 'Update Entire Cluster:'}
                                </span>
                                <select
                                  value={clusterBulkStatus}
                                  onChange={(e) => setClusterBulkStatus(e.target.value)}
                                  className="h-9 px-2.5 border border-[#CBD5D7] rounded bg-white text-xs font-semibold"
                                >
                                  <option value="In Progress">In Progress</option>
                                  <option value="Resolved">Resolved</option>
                                </select>
                                <input
                                  type="text"
                                  value={clusterBulkNote}
                                  onChange={(e) => setClusterBulkNote(e.target.value)}
                                  placeholder={lang === 'mr' ? 'सर्व नागरिकांना जाणारा संदेश...' : lang === 'hi' ? 'सभी नागरिकों के लिए अपडेट...' : 'Note sent individually to each citizen...'}
                                  className="flex-1 min-w-[200px] h-9 px-3 border border-[#CBD5D7] rounded bg-white text-xs"
                                />
                                <button
                                  type="submit"
                                  disabled={clusterBulkBusy}
                                  className="h-9 px-3.5 rounded bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                                >
                                  {clusterBulkBusy ? c.saving : (lang === 'mr' ? 'सर्वांना अपडेट पाठवा' : lang === 'hi' ? 'सभी को अपडेट भेजें' : 'Update All & Notify')}
                                </button>
                              </form>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {section === 'officers' && isSupervisor && (
                <div className="space-y-5">
                  <div className="p-3 rounded border border-[#DCE3E3] bg-[#F4F7F7] text-xs text-[#073B3E] font-medium">
                    {isDeptSupervisor
                      ? `Departmental Supervisor Scope: You can create and manage Officers and Field Workers for ${deptName} (${currentUser.department_id}) only.`
                      : 'All-Department Supervisor Scope: You can create and manage Officers and Field Workers across all departments.'}
                  </div>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      setError('');
                      setNotice('');
                      try {
                        await createOfficerAccount({
                          name: offName.trim(),
                          role: offRole,
                          department_id: isDeptSupervisor ? currentUser.department_id : offDept,
                          username: offUser.trim() || undefined,
                          phone: offPhone.trim() || undefined,
                          temporary_password: offPw,
                          force_password_change: true,
                        });
                        setOffName(''); setOffRole('officer'); setOffUser(''); setOffPhone(''); setOffPw('');
                        setNotice(c.officerCreated);
                        await loadData();
                      } catch (err) {
                        setError(err?.message || c.errSave);
                      }
                    }}
                    className="p-4 bg-white border border-[#DCE3E3] rounded grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end"
                  >
                    <div>
                      <label className="block text-xs font-bold mb-1">Role *</label>
                      <select value={offRole} onChange={(e) => setOffRole(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-sm">
                        <option value="officer">Officer</option>
                        <option value="field_worker">Field Worker</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">{c.fullNameReq}</label>
                      <input required value={offName} onChange={(e) => setOffName(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">{c.deptReq}</label>
                      <select
                        value={isDeptSupervisor ? currentUser.department_id : offDept}
                        disabled={isDeptSupervisor}
                        onChange={(e) => setOffDept(e.target.value)}
                        className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white disabled:bg-[#F4F7F7] text-sm"
                      >
                        {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">{c.usernameLbl}</label>
                      <input value={offUser} onChange={(e) => setOffUser(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">{c.phoneLbl}</label>
                      <input value={offPhone} onChange={(e) => setOffPhone(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-sm" />
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">{c.tempPwReq}</label>
                      <input type="password" required minLength={6} value={offPw} onChange={(e) => setOffPw(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white text-sm" />
                    </div>
                    <div className="sm:col-span-2 lg:col-span-6 flex justify-end">
                      <button type="submit" className="h-10 px-5 bg-[#073B3E] text-white text-xs font-bold rounded cursor-pointer">
                        {offRole === 'field_worker' ? 'Create Field Worker' : c.addOfficerBtn}
                      </button>
                    </div>
                  </form>

                  <div className="overflow-x-auto bg-white border border-[#DCE3E3] rounded">
                    <table className="w-full text-sm text-left">
                      <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3] text-xs font-bold">
                        <tr>
                          <th className="py-3 px-4">{c.fullNameReq.replace(' *', '')}</th>
                          <th className="py-3 px-4">{c.usernameLbl}</th>
                          <th className="py-3 px-4">{c.phoneLbl}</th>
                          <th className="py-3 px-4">{c.colDept}</th>
                          <th className="py-3 px-4">{c.colStatus}</th>
                          <th className="py-3 px-4 text-right">{c.colAction}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E6ECEC]">
                        {officersList.map((o) => (
                          <tr key={o.user_id} className="hover:bg-[#F8FAFA]">
                            <td className="py-3 px-4 font-semibold">
                              {o.name}
                              <span className={`ml-2 px-1.5 py-0.5 text-[10px] font-bold rounded uppercase ${o.role === 'field_worker' ? 'bg-amber-100 text-amber-900' : 'bg-slate-100 text-slate-700'}`}>
                                {o.role === 'field_worker' ? 'Field Worker' : 'Officer'}
                              </span>
                            </td>
                            <td className="py-3 px-4 font-mono text-xs">{o.username}</td>
                            <td className="py-3 px-4 font-mono text-xs">{o.phone || '—'}</td>
                            <td className="py-3 px-4 text-xs">{getDepartmentName(o, deptList, '—')}</td>
                            <td className="py-3 px-4 text-xs">{o.is_active ? c.activeWord : c.disabledWord}</td>
                            <td className="py-3 px-4 text-right space-x-3 whitespace-nowrap text-xs">
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingOfficer(o);
                                  setEditForm({ name: o.name || '', department_id: o.department_id || 'D001', phone: o.phone || '', username: o.username || '' });
                                }}
                                className="text-[#073B3E] font-bold underline cursor-pointer"
                              >
                                {c.editBtn}
                              </button>
                              <button type="button" onClick={() => { setResetPwOfficer(o); setNewPasswordInput(''); }} className="text-amber-800 font-bold underline cursor-pointer">
                                {c.resetPwBtn}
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
                                  await loadData();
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
              )}

              {section === 'map' && (
                <div className="bg-white border border-[#DCE3E3] rounded p-2">
                  <HotspotMap grievances={tickets} onViewDetails={(t) => openComplaint(typeof t === 'string' ? t : t?.grievance_id)} />
                </div>
              )}

              {section === 'performance' && (
                <PerformanceTracker showBottlenecks={!isSupervisor} currentUser={currentUser} />
              )}

              {section === 'reports' && (
                <div className="space-y-4">
                  <div className="flex flex-wrap gap-1.5 border-b border-[#DCE3E3] pb-2" role="tablist">
                    {[
                      ['weekly', c.tabWeekly],
                      ['actions', c.tabActions],
                      ['performance', c.tabPerformance],
                      ['audit', c.tabAudit],
                    ].map(([id, label]) => (
                      <button key={id} type="button" role="tab" aria-selected={reportTab === id} onClick={() => setReportTab(id)} className={`h-9 px-3.5 rounded border text-xs font-semibold cursor-pointer ${reportTab === id ? 'bg-[#073B3E] text-white border-[#073B3E]' : 'bg-white text-[#202B2C] border-[#D6DFDF]'}`}>
                        {label}
                      </button>
                    ))}
                  </div>

                  {reportTab === 'weekly' && (() => {
                    const total = tickets.length;
                    const resolvedCount = tickets.filter((t) => getTicketState(t) === 'resolved').length;
                    const overdueCount = tickets.filter((t) => getTicketState(t) === 'overdue').length;
                    const reopenedCount = tickets.filter((t) => getTicketState(t) === 'reopened').length;
                    const openCount = total - resolvedCount;
                    const rate = total > 0 ? ((resolvedCount / total) * 100).toFixed(1) : '0.0';
                    const byPriority = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((p) => ({
                      label: p,
                      count: tickets.filter((t) => String(t.priority || 'MEDIUM').toUpperCase() === p).length,
                    }));
                    const talukaCounts = Object.entries(
                      tickets.reduce((acc, t) => {
                        const tk = t.broad_location_taluka || 'Unspecified';
                        acc[tk] = (acc[tk] || 0) + 1;
                        return acc;
                      }, {})
                    ).sort((a, b) => b[1] - a[1]);

                    return (
                      <div className="space-y-4">
                        <div className="px-4 py-3 bg-white border border-[#DCE3E3] rounded-sm flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-bold text-[#073B3E]">{c.weeklyReportTitle} — {deptName}</div>
                            <div className="text-xs text-[#556466]">{isSupervisor ? c.weeklySubSup : c.weeklySubOfficer}</div>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <select
                              aria-label="Report period"
                              value={reportPeriod}
                              onChange={(e) => setReportPeriod(e.target.value)}
                              className="h-9 px-2.5 rounded-sm border border-[#CBD5D7] bg-white text-[#073B3E] text-xs font-semibold"
                            >
                              <option value="weekly">Weekly (Last 7 Days)</option>
                              <option value="monthly">Monthly (Last 30 Days)</option>
                              <option value="yearly">Yearly (Last 365 Days)</option>
                            </select>
                            <button
                              type="button"
                              onClick={() => (isAllDeptSupervisor ? downloadAllDepartmentsWeeklyReport('Nanded District', reportPeriod) : downloadWeeklyReport('Nanded District', reportPeriod)).catch(() => setError(c.errLoad))}
                              className="h-9 px-3.5 rounded-sm bg-[#E8C15A] hover:bg-[#DCB246] text-[#073B3E] text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
                            >
                              <Download className="w-3.5 h-3.5" />
                              <span>{`Download ${reportPeriod.charAt(0).toUpperCase() + reportPeriod.slice(1)} PDF`}</span>
                            </button>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 lg:grid-cols-5 gap-2.5">
                          <div className="px-3 py-2 bg-white border border-[#DCE3E3] rounded-sm"><div className="text-xs font-semibold text-[#4A5B5E]">{c.totalAssigned}</div><div className="text-2xl font-bold font-mono text-[#073B3E]">{total}</div></div>
                          <div className="px-3 py-2 bg-white border border-[#DCE3E3] rounded-sm"><div className="text-xs font-semibold text-[#4A5B5E]">{c.openActive}</div><div className="text-2xl font-bold font-mono text-[#2563EB]">{openCount}</div></div>
                          <div className="px-3 py-2 bg-white border border-[#DCE3E3] rounded-sm"><div className="text-xs font-semibold text-[#4A5B5E]">{c.resolved}</div><div className="text-2xl font-bold font-mono text-[#13805C]">{resolvedCount}</div></div>
                          <div className="px-3 py-2 bg-white border border-[#DCE3E3] rounded-sm"><div className="text-xs font-semibold text-[#4A5B5E]">{c.overdueReopened}</div><div className="text-2xl font-bold font-mono text-[#D32F2F]">{overdueCount + reopenedCount}</div></div>
                          <div className="px-3 py-2 bg-white border border-[#DCE3E3] rounded-sm"><div className="text-xs font-semibold text-[#4A5B5E]">{c.resRate}</div><div className="text-2xl font-bold font-mono text-[#073B3E]">{rate}%</div></div>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div className="bg-white border border-[#DCE3E3] rounded-sm p-4 space-y-2.5">
                            <div className="text-sm font-bold text-[#073B3E]">{c.byPriority}</div>
                            {total === 0 ? (
                              <div className="text-xs text-[#556466]">{c.noLiveYet}</div>
                            ) : byPriority.map((row) => (
                              <div key={row.label} className="space-y-1">
                                <div className="flex justify-between text-xs font-medium text-[#202B2C]">
                                  <span>{row.label}</span>
                                  <span className="font-mono font-bold">{row.count}</span>
                                </div>
                                <div className="h-2 bg-[#EEF3F3] rounded-full overflow-hidden">
                                  <div className={`h-full rounded-full ${row.label === 'CRITICAL' || row.label === 'HIGH' ? 'bg-[#D32F2F]' : row.label === 'MEDIUM' ? 'bg-[#E8C15A]' : 'bg-[#64748B]'}`} style={{ width: `${total > 0 ? Math.round((row.count / total) * 100) : 0}%` }} />
                                </div>
                              </div>
                            ))}
                          </div>
                          <div className="bg-white border border-[#DCE3E3] rounded-sm p-4 space-y-2.5">
                            <div className="text-sm font-bold text-[#073B3E]">{c.byTaluka}</div>
                            {talukaCounts.length === 0 ? (
                              <div className="text-xs text-[#556466]">{c.noLiveYet}</div>
                            ) : talukaCounts.map(([tk, cnt]) => (
                              <div key={tk} className="space-y-1">
                                <div className="flex justify-between text-xs font-medium text-[#202B2C]">
                                  <span>{tk}</span>
                                  <span className="font-mono font-bold">{cnt}</span>
                                </div>
                                <div className="h-2 bg-[#EEF3F3] rounded-full overflow-hidden">
                                  <div className="h-full rounded-full bg-[#073B3E]" style={{ width: `${total > 0 ? Math.round((cnt / total) * 100) : 0}%` }} />
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      </div>
                    );
                  })()}

                  {reportTab === 'actions' && <ActionCenter />}
                  {reportTab === 'performance' && <PerformanceTracker showBottlenecks={!isSupervisor} currentUser={currentUser} />}

                  {reportTab === 'audit' && (() => {
                    const actorOptions = ['ALL', ...Array.from(new Set(auditLogs.map((l) => l.actor).filter(Boolean))).sort()];
                    const aq = auditSearch.trim().toLowerCase();
                    const filteredAudit = auditLogs.filter((log) => {
                      if (auditActorFilter !== 'ALL' && log.actor !== auditActorFilter) return false;
                      if (aq) {
                        const hay = [log.actor, log.grievance_id, log.policy_rule, log.reasoning].filter(Boolean).join(' ').toLowerCase();
                        if (!hay.includes(aq)) return false;
                      }
                      return true;
                    });
                    return (
                      <div className="bg-white border border-[#DCE3E3] rounded-sm overflow-hidden">
                        <div className="px-4 py-2.5 border-b border-[#E6ECEC] flex flex-wrap items-center justify-between gap-2">
                          <div className="min-w-0">
                            <div className="text-sm font-bold text-[#073B3E]">{c.auditTitle}</div>
                            <div className="text-xs text-[#556466]">{c.auditSub}</div>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <div className="relative flex items-center">
                              <Search className="w-3.5 h-3.5 absolute left-2.5 text-[#64748B] pointer-events-none" />
                              <input type="search" value={auditSearch} onChange={(e) => setAuditSearch(e.target.value)} placeholder={c.auditSearchPh} className="h-8 w-44 sm:w-52 pl-8 pr-2.5 border border-[#CBD5D7] rounded-sm text-xs bg-white" />
                            </div>
                            <select aria-label="Filter by actor" value={auditActorFilter} onChange={(e) => setAuditActorFilter(e.target.value)} className="h-8 px-2 border border-[#CBD5D7] rounded-sm text-xs bg-white">
                              {actorOptions.map((act) => <option key={act} value={act}>{act === 'ALL' ? c.allActors : act}</option>)}
                            </select>
                            <button
                              type="button"
                              onClick={() => downloadAuditLogExport('csv', { grievance_id: auditSearch.trim() || undefined, actor: auditActorFilter !== 'ALL' ? auditActorFilter : undefined }).catch((e) => notify({ type: 'error', message: e.message }))}
                              className="h-8 px-2.5 rounded-sm border border-[#CBD5D7] bg-white hover:bg-[#F4F7F7] text-xs font-semibold text-[#073B3E] cursor-pointer"
                            >
                              {c.exportCsv}
                            </button>
                            <button
                              type="button"
                              onClick={() => downloadAuditLogExport('pdf', { grievance_id: auditSearch.trim() || undefined, actor: auditActorFilter !== 'ALL' ? auditActorFilter : undefined }).catch((e) => notify({ type: 'error', message: e.message }))}
                              className="h-8 px-2.5 rounded-sm border border-[#CBD5D7] bg-white hover:bg-[#F4F7F7] text-xs font-semibold text-[#073B3E] cursor-pointer"
                            >
                              {c.exportPdf}
                            </button>
                            {(auditSearch || auditActorFilter !== 'ALL') && (
                              <button type="button" onClick={() => { setAuditSearch(''); setAuditActorFilter('ALL'); }} className="h-8 px-2.5 rounded-sm border border-[#CBD5D7] bg-white text-xs font-semibold text-[#073B3E] cursor-pointer">
                                {c.clearFilters}
                              </button>
                            )}
                            <span className="px-2.5 py-0.5 rounded-full bg-[#F4F7F7] border border-[#D6DFDF] text-xs font-semibold text-[#073B3E] whitespace-nowrap">
                              {filteredAudit.length} / {auditLogs.length}
                            </span>
                          </div>
                        </div>
                        {filteredAudit.length === 0 ? (
                          <div className="p-6 text-sm text-[#556466] text-center">{c.noAudit}</div>
                        ) : (
                          <div className="overflow-x-auto">
                            <table className="w-full text-left text-xs border-collapse">
                              <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
                                <tr>
                                  <th className="py-2.5 px-4 font-bold whitespace-nowrap">{c.colActor}</th>
                                  <th className="py-2.5 px-4 font-bold whitespace-nowrap">{c.colCaseId}</th>
                                  <th className="py-2.5 px-4 font-bold whitespace-nowrap">{c.colPolicyRule}</th>
                                  <th className="py-2.5 px-4 font-bold">{c.colReasoning}</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#E6ECEC]">
                                {filteredAudit.map((log, i) => (
                                  <tr key={log.log_id || i} className="hover:bg-[#F8FAFA] align-top transition-colors">
                                    <td className="py-3 px-4 whitespace-nowrap"><span className="inline-block px-2 py-0.5 rounded-sm bg-[#EEF3F3] border border-[#D0DBDB] text-[#073B3E] font-mono text-[11px] font-bold">{log.actor}</span></td>
                                    <td className="py-3 px-4 whitespace-nowrap">
                                      {log.grievance_id ? (
                                        <button type="button" onClick={() => openComplaint(log.grievance_id)} className="px-2 py-0.5 rounded-sm bg-[#FFF5D6] border border-[#F4DC94] text-[#8A5A00] font-mono text-[11px] font-bold hover:bg-[#E8C15A] hover:text-[#073B3E] cursor-pointer transition-colors">
                                          {log.grievance_id}
                                        </button>
                                      ) : '—'}
                                    </td>
                                    <td className="py-3 px-4 whitespace-nowrap font-medium text-[#202B2C]">{log.policy_rule || '—'}</td>
                                    <td className="py-3 px-4 text-[#4A5B5E] leading-relaxed">{log.reasoning || '—'}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    );
                  })()}
                </div>
              )}

              {section === 'alerts' && (
                <div className="space-y-3">
                  {totalNotifCount === 0 ? (
                    <p className="p-4 bg-white border border-[#DCE3E3] rounded text-sm text-[#556466]">{c.noAlerts}</p>
                  ) : (
                    <>
                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={markAllAlertsSeen}
                          className="h-9 px-3 rounded border border-[#D6DFDF] bg-white hover:bg-slate-50 text-xs font-semibold text-[#073B3E] cursor-pointer"
                        >
                          {c.markSeen} (All)
                        </button>
                      </div>
                      {reopenAlerts.map((t) => (
                        <div key={`r-${t.grievance_id}`} className="p-4 bg-white border border-[#DCE3E3] border-l-4 border-l-[#D32F2F] rounded flex flex-wrap items-center justify-between gap-3">
                          <div className="space-y-1">
                            <div className="font-mono font-bold text-sm text-[#073B3E]">{t.grievance_id} — {c.reopened}</div>
                            <div className="text-xs text-[#556466]">{c.reopenedBanner(t.dispute_count || 1)} · {t.priority || 'MEDIUM'}</div>
                          </div>
                          <div className="flex gap-2">
                            <button type="button" onClick={() => openComplaint(t.grievance_id)} className="h-9 px-3 rounded bg-[#F4C542] text-[#073B3E] text-xs font-bold cursor-pointer">{c.openBtn}</button>
                            <button type="button" onClick={() => saveSeen({ ...seenMap, [t.grievance_id]: t.dispute_count || 1 })} className="h-9 px-3 rounded border border-[#D6DFDF] bg-white text-xs font-semibold cursor-pointer">{c.markSeen}</button>
                          </div>
                        </div>
                      ))}
                      {filteredAlerts.map((n) => (
                        <div key={`n-${n.id}`} className="p-4 bg-white border border-[#DCE3E3] border-l-4 border-l-[#073B3E] rounded flex flex-wrap items-center justify-between gap-3">
                          <div className="space-y-1">
                            <div className="font-bold text-sm text-[#073B3E]">{n.title}</div>
                            <div className="text-xs text-[#556466]">{n.message}</div>
                          </div>
                          <div className="flex gap-2">
                            {n.grievance_id && (
                              <button type="button" onClick={() => openComplaint(n.grievance_id)} className="h-9 px-3 rounded bg-[#073B3E] text-white text-xs font-bold cursor-pointer">{n.grievance_id}</button>
                            )}
                            <button type="button" onClick={() => markAlertSeen(n)} className="h-9 px-3 rounded border border-[#D6DFDF] bg-white text-xs font-semibold cursor-pointer">{c.markSeen}</button>
                          </div>
                        </div>
                      ))}
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </main>
      </div>

      {showReassign && !isEscalationReviewer && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label={c.reassignBtn}>
          <div className="bg-white border border-[#D6DFDF] rounded p-5 max-w-sm w-full space-y-4">
            <h3 className="text-base font-bold text-[#073B3E]">{c.reassignBtn} {activeTicket?.grievance_id}</h3>
            <select value={reassignDept} onChange={(e) => setReassignDept(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded text-sm bg-white">
              {deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
            </select>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowReassign(false)} className="h-9 px-4 border border-[#D6DFDF] rounded text-xs font-semibold cursor-pointer">{c.cancel}</button>
              <button type="button" disabled={submitting} onClick={handleModalReassign} className="h-9 px-4 bg-[#073B3E] text-white rounded text-xs font-bold cursor-pointer">{c.confirmBtn}</button>
            </div>
          </div>
        </div>
      )}

      {editingOfficer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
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
                await loadData();
              } catch (err) {
                setError(err?.message || c.errSave);
              }
            }}
            className="bg-white rounded max-w-md w-full p-5 border border-[#D6DFDF] shadow-2xl space-y-3 text-sm"
          >
            <h3 className="font-bold text-base text-[#073B3E]">{c.editOfficerTitle} ({editingOfficer.username})</h3>
            <div><label className="block font-bold text-xs mb-1">{c.fullNameReq}</label><input required value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="w-full h-10 px-3 border border-[#CBD5D7] rounded" /></div>
            <div><label className="block font-bold text-xs mb-1">{c.deptReq}</label><select value={editForm.department_id} onChange={(e) => setEditForm({ ...editForm, department_id: e.target.value })} className="w-full h-10 px-3 border border-[#CBD5D7] rounded bg-white">{deptList.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}</select></div>
            <div><label className="block font-bold text-xs mb-1">{c.usernameLbl}</label><input required value={editForm.username} onChange={(e) => setEditForm({ ...editForm, username: e.target.value })} className="w-full h-10 px-3 border border-[#CBD5D7] rounded" /></div>
            <div><label className="block font-bold text-xs mb-1">{c.phoneLbl}</label><input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} className="w-full h-10 px-3 border border-[#CBD5D7] rounded" /></div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditingOfficer(null)} className="h-9 px-4 border border-[#D6DFDF] rounded font-semibold cursor-pointer">{c.cancel}</button>
              <button type="submit" className="h-9 px-4 bg-[#073B3E] text-white rounded font-semibold cursor-pointer">{c.saveChanges}</button>
            </div>
          </form>
        </div>
      )}

      {resetPwOfficer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (newPasswordInput.length < 6) { setError(c.newPwLbl); return; }
              setError('');
              try {
                await resetOfficerPassword(resetPwOfficer.user_id, newPasswordInput);
                setNotice(c.pwResetDone);
                setResetPwOfficer(null);
                setNewPasswordInput('');
                await loadData();
              } catch (err) {
                setError(err?.message || c.errSave);
              }
            }}
            className="bg-white rounded max-w-sm w-full p-5 border border-[#D6DFDF] shadow-2xl space-y-3 text-sm"
          >
            <h3 className="font-bold text-base text-[#073B3E]">{c.resetPwTitle}</h3>
            <p className="text-xs text-[#556466]">{resetPwOfficer.name} (@{resetPwOfficer.username})</p>
            <div><label className="block font-bold text-xs mb-1">{c.newPwLbl}</label><input type="password" required minLength={6} autoComplete="new-password" value={newPasswordInput} onChange={(e) => setNewPasswordInput(e.target.value)} className="w-full h-10 px-3 border border-[#CBD5D7] rounded" /></div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setResetPwOfficer(null)} className="h-9 px-4 border border-[#D6DFDF] rounded font-semibold cursor-pointer">{c.cancel}</button>
              <button type="submit" className="h-9 px-4 bg-amber-700 text-white rounded font-semibold cursor-pointer">{c.resetPwBtn}</button>
            </div>
          </form>
        </div>
      )}

      {resolvedPopup && (
        <div
          className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="resolved-popup-title"
        >
          <div className="bg-white rounded-lg max-w-sm w-full p-6 border border-[#D6DFDF] shadow-2xl text-center space-y-4">
            <div className="w-12 h-12 mx-auto rounded-full bg-[#E6F4EF] flex items-center justify-center">
              <CheckCircle2 className="w-7 h-7 text-[#13805C]" />
            </div>
            <div className="space-y-1">
              <h3 id="resolved-popup-title" className="text-lg font-bold text-[#073B3E]">
                Case Resolved
              </h3>
              <p className="text-xs font-mono font-semibold text-[#13805C]">
                {resolvedPopup.gid}
              </p>
              <p className="text-sm text-[#334144]">
                {resolvedPopup.message}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setResolvedPopup(null)}
              className="w-full h-10 bg-[#073B3E] hover:bg-[#0A4D51] text-white rounded font-semibold text-sm cursor-pointer transition-colors"
            >
              OK
            </button>
          </div>
        </div>
      )}

      <OfficerAccountModal isOpen={showProfile} onClose={() => setShowProfile(false)} currentUser={currentUser} />
      <ComplaintReceiptModal grievanceId={showReceiptFor} isOpen={Boolean(showReceiptFor)} onClose={() => setShowReceiptFor(null)} />
      {showLocationFor && <LocationDetailsModal ticket={showLocationFor} onClose={() => setShowLocationFor(null)} />}
    </div>
  );
}
