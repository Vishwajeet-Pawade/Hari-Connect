import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { WifiOff, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

const LANG_STORAGE_KEY = 'samadhan_ui_lang';
const LANG_CHOSEN_KEY = 'samadhan_ui_lang_chosen';
const LANG_DAILY_KEY = 'samadhan_ui_lang_popup_date';
const THEME_STORAGE_KEY = 'samadhan_ui_theme';
const FONT_SCALE_STORAGE_KEY = 'samadhan_font_scale';

function getTodayDateKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const UI_STRINGS = {
  en: {
    brandTitle: 'SamadhanAI · Nanded',
    brandSub: 'Civic Grievance Portal (Demo)',
    demoStrip: 'Hackathon prototype (demo) - not an official government website',
    signOut: 'Sign Out',
    offlineBanner: 'You are offline. Reconnect to submit complaints or load fresh updates.',
    sessionExpired: 'Your session expired or was revoked. Please sign in again.',
    retry: 'Retry',
    cancel: 'Cancel',
    confirm: 'Confirm',
    close: 'Close',
    back: 'Back',
    refresh: 'Refresh',
    reset: 'Reset',
    citizen: 'Citizen',
    officer: 'Officer',
    other: 'Other',
    citizenSignIn: 'Citizen Sign In',
    officerSignIn: 'Officer Sign In',
    otherSignIn: 'Admin / Developer Sign In',
    signIn: 'Sign In',
    signUp: 'New citizen? Sign up',
    phoneOtpSignIn: 'Sign in with Phone + OTP',
    continueGuest: 'Continue as Guest (Feed, FAQ & Track)',
    home: 'Home',
    fileComplaintTitle: 'File a Complaint',
    fileComplaintDesc: 'Speak or type in Marathi, Hindi, or English.',
    trackComplaintTitle: 'Track My Complaint',
    trackComplaintDesc: 'View plain-language progress, SLA date & timeline.',
    citizenGreeting: 'Hello',
    citizenHomeSub: 'File a civic issue by voice or text, or track progress on an existing complaint.',
    myAccount: 'My Account',
    openAiAssistant: 'Open AI Voice & Chat Assistant',
    browseCommunityFeed: 'Browse Community Feed',
    officerUpdatesTitle: 'Officer Updates & Action Requests',
    recentComplaints: 'Your Recent Complaints',
    recentComplaintsSub: 'Plain-language status of your latest reports.',
    track: 'Track',
    manage: 'Manage',
    respondEdit: 'Respond / Edit',
    trackComplaintTab: 'Track Complaint',
    trackTicketTab: 'Track Ticket',
    chatbotTab: 'Multilingual AI Chatbot',
    standardFormTab: 'Standard Form Filing',
    myComplaints: 'My Complaints',
    communityFeed: 'Community Feed',
    communityFeedDesc: 'Public civic problems in your district (all personal details hidden). Tap "I have this problem too" to raise priority.',
    iHaveThisProblemToo: 'I have this problem too',
    faq: 'FAQ',
    aiAssistant: 'AI Voice & Chat',
    standardForm: 'Guided Form',
    step1Short: '1. Issue',
    step2Short: '2. Location',
    step3Short: '3. Confirm',
    step1Title: 'Step 1 of 3: Speak or Write Complaint',
    step1Sub: 'Choose your language and describe the problem.',
    step2Title: 'Step 2 of 3: Location & Optional Photo / PDF',
    nextLocationPhoto: 'Next: Location & Photo',
    nextReviewDraft: 'Next: Review AI Draft',
    confirmSubmitComplaint: 'Confirm & Submit Complaint',
    yesFixed: 'Yes, it is fixed',
    noNotFixed: 'No, not fixed',
    manageComplaint: 'Manage Complaint',
    editResubmit: 'Edit & Resubmit Complaint',
    // Officer Console
    civicOperations: 'Civic Operations',
    officerConsoleSub: 'Nanded Officer Console',
    operationsWorkspace: 'Operations Workspace',
    dashboardTab: 'Dashboard',
    allComplaintsTab: 'All Complaints',
    incidentClustersTab: 'Incident Clusters',
    hotspotMapTab: 'GIS Hotspot Map',
    actionCenterTab: 'Action Center',
    performanceTab: 'Performance',
    backtestTab: 'SLA Verification',
    reportsAuditTab: 'Reports & Audit',
    viewAccountDossier: 'View Account Dossier',
    alerts: 'Alerts',
    weeklyPdf: 'Weekly PDF',
    allTab: 'All',
    needsAction: 'Needs Action',
    dueSoon: 'Due Soon',
    inProgress: 'In Progress',
    resolved: 'Resolved',
    tableView: 'Table View',
    detailedCards: 'Detailed Cards',
    totalComplaints: 'Total Complaints',
    needsActionQueue: 'Needs Action Queue',
    dueSoonOverdue: 'Due Soon / Overdue',
    openFullQueue: 'Open Full Queue',
    priorityAttention: 'Priority & Deadline Attention',
    activeClusters: 'Active Incident Clusters',
    quickModules: 'Quick Modules',
    markAsFixed: 'Mark as Fixed',
    markFixedShort: 'Mark Fixed',
    reassign: 'Reassign',
    addUpdateNote: 'Add Update Note',
    noteShort: 'Note',
    auditTrail: 'Audit Trail',
    requestInfo: 'Request Info',
    receiptQr: 'Receipt & QR',
    citizenDeadlineHeading: 'Citizen & Deadline',
    summaryAssignmentHeading: 'Summary & Assignment',
    citizenSubmissionHeading: 'Citizen Submission',
    originalTextLabel: 'Original Text',
    englishTranslationLabel: 'English Translation',
    aiEvidenceHeading: 'AI Evidence & Routing Rationale',
    inspectAiEvidence: 'Inspect AI Evidence',
    hideAiEvidence: 'Hide AI Evidence',
    viewBtn: 'View',
    fixBtn: 'Fix',
    reopenCase: 'Reopen Complaint',
    complaintInfoHeading: 'Complaint Record',
    locationInfoHeading: 'Location & Jurisdiction',
    classificationAssignmentHeading: 'Classification & Assignment',
    officerActionsHeading: 'Officer Actions',
    slaTimelineHeading: 'SLA & Lifecycle Timeline',
    aiAdvisoryNotice: 'AI advisory only — verify against submitted facts before final action.',
    backToQueue: 'Back to Queue',
    lightMode: 'Light',
    darkMode: 'Dark',
    // Admin & Developer
    adminConsoleTitle: 'Admin Control Console',
    adminHome: 'Admin Home',
    allTicketsTab: 'All Tickets',
    officerAccountsTab: 'Officer Accounts',
    auditLog: 'Audit Log',
    openTicketsKpi: 'Open Tickets',
    overdueKpi: 'Overdue',
    resolvedWeekKpi: 'Resolved This Week',
    highSlaRiskKpi: 'High SLA Risk',
    deptPerformanceTitle: 'Department Performance',
    bottlenecksTitle: 'Taluka × Category Bottlenecks',
    createOfficerTitle: 'Create Officer Account',
    provisionOfficerBtn: 'Provision Officer',
    editBtn: 'Edit',
    resetPasswordBtn: 'Reset Password',
    disableBtn: 'Disable',
    enableBtn: 'Enable',
    devConsoleTitle: 'System Health, Logs & Demo Tools',
    runtimeStatus: 'Runtime Status',
    sqliteVectorCounts: 'SQLite & Vector Counts',
    demoTools: 'Demo Tools',
    liveTicketsMasked: 'Live Tickets (Protected Citizens Masked)',
    systemAuditLogs: 'System & Agent Audit Logs',
    expireSla: 'Expire SLA',
    resetLiveDb: 'Reset Live Database',
    citizenServicesFooter: 'Citizen Services',
    officerMgmt: 'Officer Management',
    fileComplaintReassure: 'You will receive a tracking number right away and can check progress anytime.',
    actionNeededSuffix: 'Action Needed',
    deptCategoryLabel: 'Department / Category',
    locationLabel: 'Location',
    expectedWindowLabel: 'Expected Resolution Window',
    manageComplaintBtn: 'Manage Complaint',
    confirmFixPrompt: 'The department marked this issue as fixed. Please confirm whether the work is complete:',
    originalSubmittedLabel: 'Original Submitted Complaint',
    trackHeading: 'Track Complaint Progress & Tracing',
    trackSub: 'Live status, 5-stage progress bar, assigned department, deadline timeline, and officer updates.',
    enterGrievanceIdPlaceholder: 'Enter Grievance ID (e.g. GRV-LIVE-0001)',
    selectComplaintEmpty: 'Select any complaint from "My Complaints" or enter a Grievance ID above to view its live tracing.',
    goToMyComplaints: 'Go to My Complaints',
    editResubmitBtn: 'Edit & Resubmit Complaint',
    supervisorDashboardTitle: 'Supervisor Dashboard',
  },
  mr: {
    brandTitle: 'समाधान AI · नांदेड',
    brandSub: 'नागरी तक्रार पोर्टल (डेमो)',
    demoStrip: 'हॅकाथॉन प्रोटोटाइप (डेमो) - ही अधिकृत शासकीय वेबसाइट नाही',
    signOut: 'बाहेर पडा',
    offlineBanner: 'आपण ऑफलाइन आहात. तक्रार नोंदवण्यासाठी किंवा ताजी माहिती पाहण्यासाठी इंटरनेट जोडा.',
    sessionExpired: 'आपले सत्र संपले आहे. कृपया पुन्हा लॉग इन करा.',
    retry: 'पुन्हा प्रयत्न करा',
    cancel: 'रद्द करा',
    confirm: 'निश्चित करा',
    close: 'बंद करा',
    back: 'मागे',
    refresh: 'ताजे करा',
    reset: 'रीसेट करा',
    citizen: 'नागरिक',
    officer: 'अधिकारी',
    other: 'प्रशासन',
    citizenSignIn: 'नागरिक लॉग इन',
    officerSignIn: 'अधिकारी लॉग इन',
    otherSignIn: 'प्रशासन / डेव्हलपर लॉग इन',
    signIn: 'लॉग इन करा',
    signUp: 'नवीन नागरिक? नोंदणी करा',
    phoneOtpSignIn: 'फोन + OTP द्वारे लॉग इन',
    continueGuest: 'अतिथी म्हणून पहा (फीड, प्रश्न व ट्रॅक)',
    home: 'मुख्यपृष्ठ',
    fileComplaintTitle: 'तक्रार नोंदवा',
    fileComplaintDesc: 'मराठी, हिंदी किंवा इंग्रजीत बोलून किंवा लिहून सांगा.',
    trackComplaintTitle: 'तक्रार ट्रॅक करा',
    trackComplaintDesc: 'सोप्या भाषेत सद्यस्थिती, SLA तारीख व टप्पे पहा.',
    citizenGreeting: 'नमस्कार',
    citizenHomeSub: 'बोलून किंवा लिहून नागरी तक्रार नोंदवा किंवा आपल्या तक्रारीची सद्यस्थिती पहा.',
    myAccount: 'माझे खाते',
    openAiAssistant: 'AI व्हॉइस आणि चॅट सहाय्यक उघडा',
    browseCommunityFeed: 'परिसर तक्रारी पहा',
    officerUpdatesTitle: 'अधिकाऱ्यांचे अपडेट्स व सूचना',
    recentComplaints: 'आपल्या अलीकडील तक्रारी',
    recentComplaintsSub: 'आपल्या तक्रारींची सोप्या शब्दांतील सद्यस्थिती.',
    track: 'ट्रॅक करा',
    manage: 'व्यवस्थापित करा',
    respondEdit: 'उत्तर / दुरुस्ती करा',
    trackComplaintTab: 'तक्रार ट्रॅक करा',
    trackTicketTab: 'तक्रार ट्रॅक करा',
    chatbotTab: 'बहुभाषिक AI चॅटबॉट',
    standardFormTab: 'सोपा तक्रार फॉर्म',
    myComplaints: 'माझ्या तक्रारी',
    communityFeed: 'परिसर तक्रारी',
    communityFeedDesc: 'जिल्ह्यातील सार्वजनिक नागरी समस्या (वैयक्तिक माहिती गोपनीय). प्राधान्य वाढवण्यासाठी "मलाही हीच समस्या आहे" दाबा.',
    iHaveThisProblemToo: 'मलाही हीच समस्या आहे',
    faq: 'मदत व प्रश्न',
    aiAssistant: 'AI व्हॉइस चॅट',
    standardForm: 'सोपा फॉर्म',
    step1Short: '१. समस्या',
    step2Short: '२. ठिकाण',
    step3Short: '३. खात्री',
    step1Title: 'पायरी १ / ३: तक्रार बोला किंवा लिहा',
    step1Sub: 'भाषा निवडा आणि आपल्या समस्येचे वर्णन करा.',
    step2Title: 'पायरी २ / ३: ठिकाण व पर्यायी फोटो / PDF',
    nextLocationPhoto: 'पुढे: ठिकाण आणि फोटो',
    nextReviewDraft: 'पुढे: AI मसुदा तपासा',
    confirmSubmitComplaint: 'खात्री करा व तक्रार पाठवा',
    yesFixed: 'होय, समस्या सुटली',
    noNotFixed: 'नाही, अद्याप सुटली नाही',
    manageComplaint: 'तक्रार संपादित करा',
    editResubmit: 'दुरुस्ती करून पुन्हा पाठवा',
    // Officer Console
    civicOperations: 'नागरी कार्यप्रणाली',
    officerConsoleSub: 'नांदेड अधिकारी कक्ष',
    operationsWorkspace: 'अधिकारी कार्यक्षेत्र',
    dashboardTab: 'डॅशबोर्ड',
    allComplaintsTab: 'सर्व तक्रारी',
    incidentClustersTab: 'समूह तक्रारी',
    hotspotMapTab: 'GIS नकाशा',
    actionCenterTab: 'कृती केंद्र',
    performanceTab: 'कामगिरी',
    backtestTab: 'SLA पडताळणी',
    reportsAuditTab: 'अहवाल व ऑडिट',
    viewAccountDossier: 'खाते तपशील पहा',
    alerts: 'सूचना',
    weeklyPdf: 'साप्ताहिक PDF',
    allTab: 'सर्व',
    needsAction: 'कारवाई आवश्यक',
    dueSoon: 'मुदत जवळ',
    inProgress: 'काम सुरू',
    resolved: 'पूर्ण झाले',
    tableView: 'तक्ता दृश्य',
    detailedCards: 'सविस्तर कार्ड्स',
    totalComplaints: 'एकूण तक्रारी',
    needsActionQueue: 'तत्काळ कारवाई रांग',
    dueSoonOverdue: 'मुदत जवळ / थकीत',
    openFullQueue: 'संपूर्ण यादी पहा',
    priorityAttention: 'प्राधान्य व मुदत लक्ष',
    activeClusters: 'सक्रिय तक्रार समूह',
    quickModules: 'त्वरित विभाग',
    markAsFixed: 'पूर्ण झाले म्हणून नोंदवा',
    markFixedShort: 'पूर्ण झाले',
    reassign: 'विभाग बदला',
    addUpdateNote: 'प्रगती नोंद जोडा',
    noteShort: 'नोंद',
    auditTrail: 'ऑडिट नोंद',
    requestInfo: 'माहिती मागवा',
    receiptQr: 'पावती व QR',
    citizenDeadlineHeading: 'नागरिक व मुदत तपशील',
    summaryAssignmentHeading: 'सारांश व विभाग',
    citizenSubmissionHeading: 'नागरिकाची तक्रार',
    originalTextLabel: 'मूळ तक्रार',
    englishTranslationLabel: 'इंग्रजी भाषांतर',
    aiEvidenceHeading: 'AI पुरावा आणि वर्गीकरण कारण',
    inspectAiEvidence: 'AI पुरावा पहा',
    hideAiEvidence: 'AI पुरावा लपवा',
    viewBtn: 'पहा',
    fixBtn: 'पूर्ण',
    reopenCase: 'तक्रार पुन्हा उघडा',
    complaintInfoHeading: 'तक्रारीचा तपशील',
    locationInfoHeading: 'ठिकाण व कार्यक्षेत्र',
    classificationAssignmentHeading: 'वर्गीकरण व नेमणूक',
    officerActionsHeading: 'अधिकारी कार्यवाही',
    slaTimelineHeading: 'SLA व टप्पे इतिहास',
    aiAdvisoryNotice: 'केवळ AI शिफारस — अंतिम कारवाईपूर्वी तथ्ये तपासा.',
    backToQueue: 'यादीकडे परत जा',
    lightMode: 'लाइट',
    darkMode: 'डार्क',
    // Admin & Developer
    adminConsoleTitle: 'प्रशासन नियंत्रण कक्ष',
    adminHome: 'प्रशासन आढावा',
    allTicketsTab: 'सर्व तक्रारी',
    officerAccountsTab: 'अधिकारी खाती',
    auditLog: 'ऑडिट नोंदवही',
    openTicketsKpi: 'प्रलंबित तक्रारी',
    overdueKpi: 'मुदतबाह्य',
    resolvedWeekKpi: 'या आठवड्यात पूर्ण',
    highSlaRiskKpi: 'उच्च SLA धोका',
    deptPerformanceTitle: 'विभागवार कामगिरी',
    bottlenecksTitle: 'तालुका × विषय अडथळे',
    createOfficerTitle: 'नवीन अधिकारी खाते तयार करा',
    provisionOfficerBtn: 'अधिकारी खाते जोडा',
    editBtn: 'संपादन',
    resetPasswordBtn: 'पासवर्ड बदला',
    disableBtn: 'बंद करा',
    enableBtn: 'सुरू करा',
    devConsoleTitle: 'प्रणाली स्थिती, नोंदी व डेमो साधने',
    runtimeStatus: 'रनटाइम स्थिती',
    sqliteVectorCounts: 'डेटाबेस व वेक्टर संख्या',
    demoTools: 'डेमो साधने',
    liveTicketsMasked: 'थेट तक्रारी (संवेदनशील माहिती गोपनीय)',
    systemAuditLogs: 'प्रणाली व एजंट ऑडिट नोंदी',
    expireSla: 'SLA मुदत संपवा',
    resetLiveDb: 'थेट डेटाबेस रीसेट करा',
    citizenServicesFooter: 'नागरी सेवा',
    officerMgmt: 'अधिकारी व्यवस्थापन',
    fileComplaintReassure: 'तुम्हाला लगेच ट्रॅकिंग क्रमांक मिळेल आणि तुम्ही कधीही प्रगती तपासू शकाल.',
    actionNeededSuffix: 'कारवाई आवश्यक',
    deptCategoryLabel: 'विभाग / विषय',
    locationLabel: 'ठिकाण',
    expectedWindowLabel: 'अपेक्षित निवारण कालावधी',
    manageComplaintBtn: 'तक्रार व्यवस्थापित करा',
    confirmFixPrompt: 'संबंधित विभागाने ही समस्या सुटल्याचे नोंदवले आहे. काम पूर्ण झाले का ते कळवा:',
    originalSubmittedLabel: 'मूळ नोंदवलेली तक्रार',
    trackHeading: 'तक्रार प्रगती व सद्यस्थिती पहा',
    trackSub: 'थेट स्थिती, ५-टप्प्यांची प्रगती, नेमलेला विभाग, मुदत आणि अधिकाऱ्यांचे अपडेट्स.',
    enterGrievanceIdPlaceholder: 'तक्रार क्रमांक टाका (उदा. GRV-LIVE-0001)',
    selectComplaintEmpty: '"माझ्या तक्रारी" मधून तक्रार निवडा किंवा वर तक्रार क्रमांक टाका.',
    goToMyComplaints: 'माझ्या तक्रारी पहा',
    editResubmitBtn: 'तक्रार दुरुस्त करून पुन्हा पाठवा',
    supervisorDashboardTitle: 'पर्यवेक्षक डॅशबोर्ड',
  },
  hi: {
    brandTitle: 'समाधान AI · नांदेड़',
    brandSub: 'नागरिक शिकायत पोर्टल (डेमो)',
    demoStrip: 'हैकाथॉन प्रोटोटाइप (डेमो) - यह आधिकारिक सरकारी वेबसाइट नहीं है',
    signOut: 'लॉग आउट',
    offlineBanner: 'आप ऑफ़लाइन हैं। शिकायत दर्ज करने या ताज़ा स्थिति देखने के लिए इंटरनेट से जुड़ें।',
    sessionExpired: 'आपका सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।',
    retry: 'पुनः प्रयास करें',
    cancel: 'रद्द करें',
    confirm: 'पुष्टि करें',
    close: 'बंद करें',
    back: 'वापस',
    refresh: 'रीफ़्रेश करें',
    reset: 'रीसेट करें',
    citizen: 'नागरिक',
    officer: 'अधिकारी',
    other: 'प्रशासन',
    citizenSignIn: 'नागरिक साइन इन',
    officerSignIn: 'अधिकारी साइन इन',
    otherSignIn: 'प्रशासन / डेवलपर साइन इन',
    signIn: 'साइन इन करें',
    signUp: 'नए नागरिक? पंजीकरण करें',
    phoneOtpSignIn: 'फ़ोन + OTP से लॉग इन',
    continueGuest: 'अतिथि के रूप में देखें (फ़ीड, प्रश्न व ट्रैक)',
    home: 'होम',
    fileComplaintTitle: 'शिकायत दर्ज करें',
    fileComplaintDesc: 'मराठी, हिंदी या अंग्रेज़ी में बोलकर या लिखकर बताएं।',
    trackComplaintTitle: 'शिकायत ट्रैक करें',
    trackComplaintDesc: 'सरल शब्दों में प्रगति, SLA तिथि व चरण देखें।',
    citizenGreeting: 'नमस्ते',
    citizenHomeSub: 'बोलकर या लिखकर नागरिक शिकायत दर्ज करें या अपनी शिकायत की स्थिति देखें।',
    myAccount: 'मेरा खाता',
    openAiAssistant: 'AI वॉइस और चैट सहायक खोलें',
    browseCommunityFeed: 'क्षेत्रीय शिकायतें देखें',
    officerUpdatesTitle: 'अधिकारी अपडेट व अनुरोध',
    recentComplaints: 'आपकी हालिया शिकायतें',
    recentComplaintsSub: 'आपकी शिकायतों की सरल भाषा में स्थिति।',
    track: 'ट्रैक करें',
    manage: 'प्रबंधित करें',
    respondEdit: 'उत्तर / संपादन करें',
    trackComplaintTab: 'शिकायत ट्रैक करें',
    trackTicketTab: 'शिकायत ट्रैक करें',
    chatbotTab: 'बहुभाषी AI चैटबॉट',
    standardFormTab: 'सरल शिकायत फ़ॉर्म',
    myComplaints: 'मेरी शिकायतें',
    communityFeed: 'क्षेत्रीय शिकायतें',
    communityFeedDesc: 'जिले की सार्वजनिक समस्याएं (व्यक्तिगत विवरण गोपनीय)। प्राथमिकता बढ़ाने के लिए "मुझे भी यही समस्या है" दबाएं।',
    iHaveThisProblemToo: 'मुझे भी यही समस्या है',
    faq: 'सहायता व प्रश्न',
    aiAssistant: 'AI वॉइस चैट',
    standardForm: 'निर्देशित फ़ॉर्म',
    step1Short: '1. समस्या',
    step2Short: '2. स्थान',
    step3Short: '3. पुष्टि',
    step1Title: 'चरण 1 / 3: शिकायत बोलें या लिखें',
    step1Sub: 'अपनी भाषा चुनें और समस्या का विवरण दें।',
    step2Title: 'चरण 2 / 3: स्थान और वैकल्पिक फ़ोटो / PDF',
    nextLocationPhoto: 'आगे: स्थान और फ़ोटो',
    nextReviewDraft: 'आगे: AI ड्राफ़्ट जांचें',
    confirmSubmitComplaint: 'पुष्टि करें व शिकायत भेजें',
    yesFixed: 'हाँ, समस्या हल हो गई',
    noNotFixed: 'नहीं, अभी हल नहीं हुई',
    manageComplaint: 'शिकायत प्रबंधित करें',
    editResubmit: 'सुधार कर पुनः भेजें',
    // Officer Console
    civicOperations: 'नागरिक संचालन',
    officerConsoleSub: 'नांदेड़ अधिकारी कक्ष',
    operationsWorkspace: 'अधिकारी कार्यक्षेत्र',
    dashboardTab: 'डैशबोर्ड',
    allComplaintsTab: 'सभी शिकायतें',
    incidentClustersTab: 'समूह शिकायतें',
    hotspotMapTab: 'GIS मानचित्र',
    actionCenterTab: 'कार्रवाई केंद्र',
    performanceTab: 'प्रदर्शन',
    backtestTab: 'SLA सत्यापन',
    reportsAuditTab: 'रिपोर्ट व ऑडिट',
    viewAccountDossier: 'खाता विवरण देखें',
    alerts: 'चेतावनी',
    weeklyPdf: 'साप्ताहिक PDF',
    allTab: 'सभी',
    needsAction: 'कार्रवाई आवश्यक',
    dueSoon: 'समय-सीमा निकट',
    inProgress: 'प्रगति पर',
    resolved: 'निस्तारित',
    tableView: 'तालिका दृश्य',
    detailedCards: 'विस्तृत कार्ड',
    totalComplaints: 'कुल शिकायतें',
    needsActionQueue: 'कार्रवाई कतार',
    dueSoonOverdue: 'समय-सीमा निकट / लंबित',
    openFullQueue: 'पूरी सूची खोलें',
    priorityAttention: 'प्राथमिकता और समय-सीमा',
    activeClusters: 'सक्रिय शिकायत समूह',
    quickModules: 'त्वरित अनुभाग',
    markAsFixed: 'समाधान चिह्नित करें',
    markFixedShort: 'समाधान',
    reassign: 'विभाग बदलें',
    addUpdateNote: 'प्रगति नोट जोड़ें',
    noteShort: 'नोट',
    auditTrail: 'ऑडिट रिकॉर्ड',
    requestInfo: 'जानकारी मांगें',
    receiptQr: 'रसीद व QR',
    citizenDeadlineHeading: 'नागरिक व समय-सीमा',
    summaryAssignmentHeading: 'सारांश व विभाग',
    citizenSubmissionHeading: 'नागरिक शिकायत विवरण',
    originalTextLabel: 'मूल शिकायत',
    englishTranslationLabel: 'अंग्रेज़ी अनुवाद',
    aiEvidenceHeading: 'AI साक्ष्य व रूटिंग तर्क',
    inspectAiEvidence: 'AI साक्ष्य देखें',
    hideAiEvidence: 'AI साक्ष्य छिपाएं',
    viewBtn: 'देखें',
    fixBtn: 'हल करें',
    reopenCase: 'शिकायत पुनः खोलें',
    complaintInfoHeading: 'शिकायत विवरण',
    locationInfoHeading: 'स्थान व क्षेत्राधिकार',
    classificationAssignmentHeading: 'वर्गीकरण व आवंटन',
    officerActionsHeading: 'अधिकारी कार्रवाई',
    slaTimelineHeading: 'SLA व प्रगति इतिहास',
    aiAdvisoryNotice: 'केवल AI सुझाव — अंतिम निर्णय से पहले तथ्यों की पुष्टि करें।',
    backToQueue: 'सूची पर वापस जाएं',
    lightMode: 'लाइट',
    darkMode: 'डार्क',
    // Admin & Developer
    adminConsoleTitle: 'प्रशासन नियंत्रण कक्ष',
    adminHome: 'प्रशासन सारांश',
    allTicketsTab: 'सभी शिकायतें',
    officerAccountsTab: 'अधिकारी खाते',
    auditLog: 'ऑडिट लॉग',
    openTicketsKpi: 'खुली शिकायतें',
    overdueKpi: 'अवधि समाप्त',
    resolvedWeekKpi: 'इस सप्ताह निस्तारित',
    highSlaRiskKpi: 'उच्च SLA जोखिम',
    deptPerformanceTitle: 'विभाग प्रदर्शन',
    bottlenecksTitle: 'तालुका × श्रेणी बाधाएं',
    createOfficerTitle: 'नया अधिकारी खाता बनाएं',
    provisionOfficerBtn: 'अधिकारी जोड़ें',
    editBtn: 'संपादन',
    resetPasswordBtn: 'पासवर्ड रीसेट',
    disableBtn: 'निष्क्रिय करें',
    enableBtn: 'सक्रिय करें',
    devConsoleTitle: 'सिस्टम स्वास्थ्य, लॉग व डेमो टूल',
    runtimeStatus: 'रनटाइम स्थिति',
    sqliteVectorCounts: 'डेटाबेस व वेक्टर संख्या',
    demoTools: 'डेमो टूल',
    liveTicketsMasked: 'लाइव शिकायतें (गोपनीय पहचान सुरक्षित)',
    systemAuditLogs: 'सिस्टम व एजेंट ऑडिट लॉग',
    expireSla: 'SLA समाप्त करें',
    resetLiveDb: 'लाइव डेटाबेस रीसेट करें',
    citizenServicesFooter: 'नागरिक सेवाएं',
    officerMgmt: 'अधिकारी प्रबंधन',
    fileComplaintReassure: 'आपको तुरंत एक ट्रैकिंग क्रमांक मिलेगा और आप कभी भी प्रगति देख सकेंगे।',
    actionNeededSuffix: 'कार्रवाई आवश्यक',
    deptCategoryLabel: 'विभाग / श्रेणी',
    locationLabel: 'स्थान',
    expectedWindowLabel: 'अपेक्षित निवारण समयसीमा',
    manageComplaintBtn: 'शिकायत प्रबंधित करें',
    confirmFixPrompt: 'विभाग ने इस समस्या के समाधान की सूचना दी है। कृपया पुष्टि करें कि कार्य पूरा हुआ या नहीं:',
    originalSubmittedLabel: 'मूल दर्ज शिकायत',
    trackHeading: 'शिकायत प्रगति व ट्रैकिंग',
    trackSub: 'लाइव स्थिति, 5-चरणीय प्रगति, विभाग आवंटन, समयसीमा और अधिकारी अपडेट।',
    enterGrievanceIdPlaceholder: 'शिकायत क्रमांक दर्ज करें (जैसे GRV-LIVE-0001)',
    selectComplaintEmpty: '"मेरी शिकायतें" से कोई शिकायत चुनें या ऊपर शिकायत क्रमांक दर्ज करें।',
    goToMyComplaints: 'मेरी शिकायतें देखें',
    editResubmitBtn: 'शिकायत सुधारकर पुनः भेजें',
    supervisorDashboardTitle: 'पर्यवेक्षक डैशबोर्ड',
  },
};

const UiContext = createContext(null);

export function UiProvider({ children, onSessionExpired }) {
  const [lang, setLangState] = useState(() => {
    try {
      const saved = localStorage.getItem(LANG_STORAGE_KEY);
      if (saved === 'mr' || saved === 'hi' || saved === 'en') return saved;
    } catch {}
    return 'mr';
  });

  const [theme, setThemeState] = useState(() => {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'dark' || saved === 'light') return saved;
      if (localStorage.getItem('samadhan_high_contrast') === 'true') return 'dark';
    } catch {}
    return 'light';
  });

  const [fontScale, setFontScaleState] = useState(() => {
    try {
      const saved = localStorage.getItem(FONT_SCALE_STORAGE_KEY);
      if (saved === 'sm' || saved === 'md' || saved === 'lg') return saved;
    } catch {}
    return 'md';
  });

  const [showLangPrompt, setShowLangPrompt] = useState(false);
  const [isOffline, setIsOffline] = useState(() => (typeof navigator !== 'undefined' ? !navigator.onLine : false));
  const [sessionNotice, setSessionNotice] = useState('');
  const [helpOpen, setHelpOpen] = useState(false);
  const openHelp = useCallback(() => setHelpOpen(true), []);
  const closeHelp = useCallback(() => setHelpOpen(false), []);
  const [toasts, setToasts] = useState([]);
  const [dialog, setDialog] = useState(null);
  const [reasonInput, setReasonInput] = useState('');
  const [dialogError, setDialogError] = useState('');
  const resolverRef = useRef(null);

  const setLang = useCallback((nextLang) => {
    const valid = ['mr', 'hi', 'en'].includes(nextLang) ? nextLang : 'mr';
    setLangState(valid);
    try {
      localStorage.setItem(LANG_STORAGE_KEY, valid);
      localStorage.setItem(LANG_CHOSEN_KEY, 'true');
      localStorage.setItem(LANG_DAILY_KEY, getTodayDateKey());
    } catch {}
    setShowLangPrompt(false);
  }, []);

  const triggerDailyHomeLangPrompt = useCallback(() => {
    try {
      const alreadyChosen =
        localStorage.getItem(LANG_CHOSEN_KEY) === 'true' ||
        Boolean(localStorage.getItem(LANG_DAILY_KEY));
      if (!alreadyChosen) {
        setShowLangPrompt(true);
      }
    } catch {
      setShowLangPrompt(true);
    }
  }, []);

  const triggerCitizenLoginLangPrompt = useCallback(() => {
    try {
      const alreadyChosen =
        localStorage.getItem(LANG_CHOSEN_KEY) === 'true' ||
        Boolean(localStorage.getItem(LANG_DAILY_KEY));
      if (!alreadyChosen) {
        setShowLangPrompt(true);
      }
    } catch {
      setShowLangPrompt(true);
    }
  }, []);

  const hideLangPrompt = useCallback(() => {
    setShowLangPrompt(false);
  }, []);

  const setTheme = useCallback((nextTheme) => {
    const valid = nextTheme === 'dark' ? 'dark' : 'light';
    setThemeState(valid);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, valid);
    } catch {}
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      try {
        localStorage.setItem(THEME_STORAGE_KEY, next);
      } catch {}
      return next;
    });
  }, []);

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.lang = lang;
    }
  }, [lang]);

  const setFontScale = useCallback((scale) => {
    const valid = ['sm', 'md', 'lg'].includes(scale) ? scale : 'md';
    setFontScaleState(valid);
    try {
      localStorage.setItem(FONT_SCALE_STORAGE_KEY, valid);
    } catch {}
  }, []);

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.classList.toggle('dark', theme === 'dark');
      document.documentElement.classList.remove('high-contrast');
      document.documentElement.setAttribute('data-theme', theme);
    }
  }, [theme]);

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.setAttribute('data-font-scale', fontScale);
    }
  }, [fontScale]);

  const t = useCallback(
    (key) => UI_STRINGS[lang]?.[key] || UI_STRINGS.en[key] || key,
    [lang]
  );

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback((arg, typeFallback = 'info') => {
    const opts = typeof arg === 'string' ? { message: arg, type: typeFallback } : (arg || {});
    if (!opts.message) return;
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const item = {
      id,
      type: opts.type || 'info',
      message: String(opts.message),
    };
    setToasts((prev) => [...prev.slice(-3), item]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((x) => x.id !== id));
    }, opts.duration || 5000);
  }, []);

  const confirmAction = useCallback((options = {}) => {
    return new Promise((resolve) => {
      resolverRef.current = resolve;
      setReasonInput(options.defaultReason || '');
      setDialogError('');
      setDialog({
        title: options.title || 'Confirm Action',
        message: options.message || 'Please confirm you want to proceed.',
        confirmLabel: options.confirmLabel || 'Confirm',
        cancelLabel: options.cancelLabel || 'Cancel',
        tone: options.tone || 'primary', // primary | danger | success
        requireReason: Boolean(options.requireReason),
        optionalReason: Boolean(options.optionalReason),
        reasonLabel: options.reasonLabel || 'Reason / Notes',
        reasonPlaceholder: options.reasonPlaceholder || 'Enter details...',
      });
    });
  }, []);

  const closeDialog = (confirmed) => {
    if (confirmed && dialog?.requireReason && !reasonInput.trim()) {
      setDialogError('Please enter a brief reason before confirming.');
      return;
    }
    const resolve = resolverRef.current;
    resolverRef.current = null;
    const finalReason = reasonInput.trim();
    setDialog(null);
    setReasonInput('');
    setDialogError('');
    if (resolve) resolve({ confirmed: Boolean(confirmed), reason: finalReason });
  };

  useEffect(() => {
    if (!sessionNotice) return;
    const timer = setTimeout(() => setSessionNotice(''), 8000);
    return () => clearTimeout(timer);
  }, [sessionNotice]);

  useEffect(() => {
    const onOnline = () => {
      setIsOffline(false);
      notify({ type: 'success', message: 'Internet connection restored.' });
    };
    const onOffline = () => setIsOffline(true);
    const onExpired = (ev) => {
      const msg = ev?.detail?.message || t('sessionExpired');
      setSessionNotice(msg);
      if (onSessionExpired) onSessionExpired(msg);
    };
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    window.addEventListener('samadhan:session-expired', onExpired);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
      window.removeEventListener('samadhan:session-expired', onExpired);
    };
  }, [notify, onSessionExpired, t]);

  useEffect(() => {
    if (!dialog) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') closeDialog(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  return (
    <UiContext.Provider
      value={{
        lang,
        setLang,
        triggerDailyHomeLangPrompt,
        triggerCitizenLoginLangPrompt,
        hideLangPrompt,
        theme,
        setTheme,
        toggleTheme,
        fontScale,
        setFontScale,
        highContrast: theme === 'dark',
        toggleHighContrast: toggleTheme,
        t,
        isOffline,
        sessionNotice,
        setSessionNotice,
        notify,
        confirmAction,
        helpOpen,
        openHelp,
        closeHelp,
      }}
    >
      {/* Global Offline Warning Banner */}
      {isOffline && (
        <div
          role="alert"
          className="bg-rose-800 text-white px-4 py-3 text-sm font-bold flex items-center justify-center gap-2 sticky top-0 z-50 shadow"
        >
          <WifiOff className="w-5 h-5 flex-shrink-0" />
          <span>{t('offlineBanner')}</span>
        </div>
      )}

      {/* UX4G Animated Session Expiry Notification Bar */}
      {sessionNotice && (
        <div
          role="alert"
          aria-live="assertive"
          className="ux4g-session-bar sticky top-0 z-[110] relative overflow-hidden bg-[var(--ux4g-bg-warning-soft,#FEF3C7)] border-b border-l-4 border-amber-500 text-[var(--ux4g-text-warning-default,#78350F)] px-4 py-3 shadow-md"
        >
          <div className="max-w-7xl mx-auto flex items-center justify-between gap-3 text-sm font-semibold">
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-600 animate-pulse flex-shrink-0" aria-hidden="true" />
              <AlertTriangle className="w-5 h-5 text-amber-700 flex-shrink-0" aria-hidden="true" />
              <span className="leading-snug">{sessionNotice}</span>
            </div>
            <button
              type="button"
              aria-label="Dismiss session warning"
              onClick={() => setSessionNotice('')}
              className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-sm hover:bg-amber-200/60 text-amber-900 cursor-pointer flex-shrink-0"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
          <div
            aria-hidden="true"
            className="ux4g-session-bar-progress absolute bottom-0 left-0 right-0 h-1 bg-amber-600/80"
          />
        </div>
      )}

      {children}

      {/* Accessible In-Page Toast Stack */}
      {toasts.length > 0 && (
        <div
          aria-live="polite"
          className="fixed top-16 sm:top-4 right-4 left-4 sm:left-auto sm:w-96 z-50 flex flex-col gap-2 pointer-events-none"
        >
          {toasts.map((toast) => {
            const palette =
              toast.type === 'success'
                ? 'bg-emerald-900 text-white border-emerald-700'
                : toast.type === 'error'
                ? 'bg-rose-900 text-white border-rose-700'
                : toast.type === 'warning'
                ? 'bg-amber-900 text-white border-amber-700'
                : 'bg-slate-900 text-white border-slate-700';
            const Icon =
              toast.type === 'success'
                ? CheckCircle2
                : toast.type === 'error' || toast.type === 'warning'
                ? AlertTriangle
                : Info;
            return (
              <div
                key={toast.id}
                role="status"
                className={`pointer-events-auto rounded-xl border px-4 py-3 shadow-lg flex items-center justify-between gap-3 text-sm font-semibold ${palette}`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Icon className="w-5 h-5 flex-shrink-0" />
                  <span className="leading-snug break-words">{toast.message}</span>
                </div>
                <button
                  type="button"
                  aria-label="Dismiss message"
                  onClick={() => dismissToast(toast.id)}
                  className="min-w-[44px] min-h-[44px] -mr-2 flex items-center justify-center rounded-lg hover:bg-white/10 cursor-pointer flex-shrink-0"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            );
          })}
        </div>
      )}

      {/* Accessible In-Page Confirmation Dialog */}
      {dialog && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="ui-confirm-title"
          className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
        >
          <div className="bg-white w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl border border-slate-300 shadow-2xl p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <h2 id="ui-confirm-title" className="text-lg font-bold text-slate-900">
                {dialog.title}
              </h2>
              <button
                type="button"
                aria-label="Close dialog"
                onClick={() => closeDialog(false)}
                className="min-w-[44px] min-h-[44px] -mt-2 -mr-2 flex items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-sm text-slate-700 leading-relaxed">{dialog.message}</p>

            {(dialog.requireReason || dialog.optionalReason) && (
              <div className="space-y-1.5">
                <label className="block text-sm font-bold text-slate-800">
                  {dialog.reasonLabel} {dialog.requireReason ? '*' : ''}
                </label>
                <textarea
                  rows={3}
                  value={reasonInput}
                  onChange={(e) => {
                    setReasonInput(e.target.value);
                    if (dialogError) setDialogError('');
                  }}
                  placeholder={dialog.reasonPlaceholder}
                  className="w-full p-3 border border-slate-300 rounded-xl text-base text-slate-900 outline-none focus:ring-2 focus:ring-blue-700"
                />
                {dialogError && (
                  <p className="text-sm font-semibold text-rose-700">{dialogError}</p>
                )}
              </div>
            )}

            <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => closeDialog(false)}
                className="min-h-[44px] px-5 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-slate-800 font-bold text-sm cursor-pointer"
              >
                {dialog.cancelLabel}
              </button>
              <button
                type="button"
                onClick={() => closeDialog(true)}
                className={`min-h-[44px] px-5 py-2.5 rounded-xl font-bold text-sm text-white cursor-pointer ${
                  dialog.tone === 'danger'
                    ? 'bg-rose-700 hover:bg-rose-800'
                    : dialog.tone === 'success'
                    ? 'bg-emerald-700 hover:bg-emerald-800'
                    : 'bg-blue-800 hover:bg-blue-900'
                }`}
              >
                {dialog.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
      {showLangPrompt && (
        <div
          className="fixed inset-0 z-[120] bg-[#05333A]/85 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="lang-picker-title"
        >
          <div className="bg-white border border-[#D6DFDF] rounded-md max-w-md w-full p-6 space-y-5 text-center shadow-lg">
            <div className="space-y-1">
              <div
                className="text-xl font-bold text-[#05333A] tracking-[0.06em] uppercase"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                SamadhanAI
              </div>
              <h2 id="lang-picker-title" className="text-base font-bold text-[#202B2C]">
                भाषा निवडा / भाषा चुनें / Choose your language
              </h2>
              <p className="text-xs text-[#556466]">
                तुम्ही ही भाषा नंतर वरच्या पट्टीतून बदलू शकता · आप इसे कभी भी ऊपर से बदल सकते हैं · You can change this anytime from the top bar.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-2.5">
              {[
                ['mr', 'मराठी (Marathi)'],
                ['hi', 'हिंदी (Hindi)'],
                ['en', 'English'],
              ].map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLang(code)}
                  className={`min-h-[48px] px-4 py-2.5 rounded-sm border-2 font-bold text-base cursor-pointer transition-colors ${
                    lang === code
                      ? 'bg-[#E8C15A] border-[#073B3E] text-[#073B3E]'
                      : 'border-[#073B3E] bg-white hover:bg-[#073B3E] hover:text-white text-[#073B3E]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <p className="text-[11px] font-medium text-[#556466]">
              {t('demoStrip')}
            </p>
          </div>
        </div>
      )}
    </UiContext.Provider>
  );
}

export function useUi() {
  const ctx = useContext(UiContext);
  if (!ctx) {
    throw new Error('useUi must be used inside UiProvider');
  }
  return ctx;
}
