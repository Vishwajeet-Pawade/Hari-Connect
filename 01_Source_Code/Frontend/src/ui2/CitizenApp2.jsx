import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Route, Droplets, Zap, Lightbulb, Trash2, HeartPulse, GraduationCap,
  MoreHorizontal, Mic, Square, Copy, Check, Download, Camera, Navigation,
  Users, Bell, Edit3, ShieldAlert, FileText, Scan, MessageSquare
} from 'lucide-react';
import { useUi } from '../context/UiContext';
import GovShell from './GovShell';
import Greeting from './Greeting';
import ProgressSteps from './ProgressSteps';
import CommunityFeed from '../components/CommunityFeed';
import CitizenChatbot from '../components/CitizenChatbot';
import AiPipelineVisualizer from '../components/AiPipelineVisualizer';
import AiCameraScannerModal from '../components/AiCameraScannerModal';
import CitizenAccountModal from '../components/CitizenAccountModal';
import ComplaintReceiptModal from '../components/ComplaintReceiptModal';
import EscalationTimelineCard from '../components/EscalationTimelineCard';
import InterDeptCustodyCard from '../components/InterDeptCustodyCard';
import {
  saveDraft, loadDraft, clearDraft, makeIdempotencyKey,
  enqueueOfflineSubmission, flushPendingSubmissions,
  buildOfflineSmsPacket, buildOfflineSmsUri,
} from '../utils/offlineQueue';
import {
  fetchLiveGrievances, fetchGrievanceById, fetchComplaintTimeline, fetchInfoRequests,
  fetchDepartments, respondToInfoRequest, analyzeIntake, cleanupVoiceTranscript, precheckSimilarOpenComplaint, submitGrievance,
  updateGrievanceStatus, resubmitFlaggedGrievance, editCitizenGrievance,
  downloadComplaintReceiptPdf, trackGuestGrievance, fetchNotifications,
  fetchActivePolicy, fetchCasePolicyFields, submitCasePolicyAnswers, fetchResolutionPhoto,
  fetchSmsGatewayConfig
} from '../api';
import {
  getDeadlinePhrase, getDeadlineColorClass, getPlainStatusLabel,
  getStatusColorClass, getProgressStepIndex, isAwaitingConfirmation,
  getDepartmentName, getFormattedDueDate
} from './ui2Helpers';
import { resolveNearestLandmark } from '../utils/locationResolver';
import { startAudioFallbackRecorder } from '../utils/audioRecorder';

const MAX_ATTACHMENT_BYTES = 6 * 1024 * 1024;

const TILE_ICONS = {
  Roads: Route,
  'Water Supply': Droplets,
  Electricity: Zap,
  'Street Lighting': Lightbulb,
  Sanitation: Trash2,
  'Public Health': HeartPulse,
  Education: GraduationCap,
  Other: MoreHorizontal,
};

const TILES_I18N = {
  en: [
    { id: 'Roads', label: 'Roads', desc: 'Potholes, broken roads, footpaths' },
    { id: 'Water Supply', label: 'Water supply', desc: 'Pipeline leaks, low pressure, irregular supply' },
    { id: 'Electricity', label: 'Electricity', desc: 'Power cuts, exposed wires, poles' },
    { id: 'Street Lighting', label: 'Street lights', desc: 'Dark streets, non-working lamps' },
    { id: 'Sanitation', label: 'Sanitation', desc: 'Garbage collection, clogged drains' },
    { id: 'Public Health', label: 'Health', desc: 'Clinic facilities, vector control' },
    { id: 'Education', label: 'Education', desc: 'School buildings, drinking water' },
    { id: 'Other', label: 'Other', desc: 'Any other civic service issue' },
  ],
  mr: [
    { id: 'Roads', label: 'रस्ते', desc: 'खड्डे, खराब रस्ते, फूटपाथ' },
    { id: 'Water Supply', label: 'पाणीपुरवठा', desc: 'गळती, कमी दाब, अनियमित पाणी' },
    { id: 'Electricity', label: 'वीज', desc: 'वीज खंडित, उघड्या तारा, खांब' },
    { id: 'Street Lighting', label: 'पथदिवे', desc: 'बंद पथदिवे, अंधारे रस्ते' },
    { id: 'Sanitation', label: 'स्वच्छता', desc: 'कचरा संकलन, तुंबलेली गटारे' },
    { id: 'Public Health', label: 'आरोग्य', desc: 'दवाखाने, डास नियंत्रण' },
    { id: 'Education', label: 'शिक्षण', desc: 'शाळा इमारत, पिण्याचे पाणी' },
    { id: 'Other', label: 'इतर', desc: 'इतर कोणतीही नागरी समस्या' },
  ],
  hi: [
    { id: 'Roads', label: 'सड़कें', desc: 'गड्ढे, टूटी सड़कें, फुटपाथ' },
    { id: 'Water Supply', label: 'जल आपूर्ति', desc: 'पाइप रिसाव, कम दबाव, अनियमित पानी' },
    { id: 'Electricity', label: 'बिजली', desc: 'बिजली कटौती, खुले तार, खंभे' },
    { id: 'Street Lighting', label: 'स्ट्रीट लाइट', desc: 'खराब लाइट, अंधेरी गलियां' },
    { id: 'Sanitation', label: 'स्वच्छता', desc: 'कचरा संग्रहण, बंद नालियां' },
    { id: 'Public Health', label: 'स्वास्थ्य', desc: 'क्लिनिक सुविधाएं, मच्छर नियंत्रण' },
    { id: 'Education', label: 'शिक्षा', desc: 'स्कूल भवन, पेयजल' },
    { id: 'Other', label: 'अन्य', desc: 'कोई अन्य स्थानीय नागरिक समस्या' },
  ],
};

const QUICK_PRESETS_I18N = {
  en: [
    ['Roads', 'Road Pothole', 'Large potholes on the main road causing traffic and safety risk.'],
    ['Water Supply', 'Water Supply', 'No drinking water supply in our locality for the last 2 days.'],
    ['Sanitation', 'Garbage Overflow', 'Garbage has not been collected and is overflowing near the main chowk.'],
    ['Street Lighting', 'Streetlights', 'Multiple streetlights in our lane are non-working at night.'],
  ],
  mr: [
    ['Roads', 'रस्त्यावरील खड्डे', 'मुख्य रस्त्यावर मोठे खड्डे पडले असून वाहतूक आणि अपघाताचा धोका निर्माण झाला आहे.'],
    ['Water Supply', 'पाणीपुरवठा बंद', 'आमच्या परिसरात मागील २ दिवसांपासून पिण्याचे पाणी आलेले नाही.'],
    ['Sanitation', 'कचरा साचला', 'मुख्य चौकाजवळ कचरा उचलला नसल्याने दुर्गंधी पसरली आहे.'],
    ['Street Lighting', 'बंद पथदिवे', 'आमच्या गल्लीतील अनेक पथदिवे रात्री बंद असतात.'],
  ],
  hi: [
    ['Roads', 'सड़क पर गड्ढे', 'मुख्य सड़क पर बड़े गड्ढे हो गए हैं जिससे यातायात और दुर्घटना का खतरा है।'],
    ['Water Supply', 'जल आपूर्ति बाधित', 'हमारे मोहल्ले में पिछले 2 दिनों से पीने का पानी नहीं आ रहा है।'],
    ['Sanitation', 'कचरा जमा', 'मुख्य चौक के पास कचरा नहीं उठाया गया है और गंदगी फैल रही है।'],
    ['Street Lighting', 'खराब स्ट्रीट लाइट', 'हमारी गली में कई स्ट्रीट लाइटें रात में बंद रहती हैं।'],
  ],
};

const CITIZEN_NAV = [
  { id: 'home', label: 'Home' },
  { id: 'lodge', label: 'Lodge Complaint' },
  { id: 'track', label: 'Track Complaint' },
  { id: 'mine', label: 'My Complaints' },
  { id: 'community', label: 'Community Issues' },
  { id: 'help', label: 'Help' },
];

const COPY = {
  en: {
    greeting: 'Namaste',
    subtitle: 'Report a civic issue in Marathi, Hindi, or English, or follow your complaint.',
    lodgeBtn: 'Lodge a complaint',
    trackBtn: 'Track a complaint',
    whatReport: 'What do you want to report?',
    recentTitle: 'My recent complaints',
    viewAll: 'View all',
    noTickets: 'You have not lodged any complaints yet.',
    colNum: 'Number',
    colSubj: 'Subject',
    colDept: 'Department',
    colExp: 'Expected by',
    colStatus: 'Status',
    colAction: 'Action',
    pending: 'Pending',
    view: 'View',
    viewDetails: 'View details',
    latestProgress: 'Latest complaint progress:',
    expectedBy: 'Expected by:',
    confirmPrompt: 'Please confirm the fix for',
    replyPrompt: 'An officer has asked for your reply on',
    yesFixed: 'Yes, it is fixed',
    noNotFixed: 'No, not fixed',
    reply: 'Reply',
    updatesTitle: 'Officer Updates & Notifications',
    howWorksTitle: 'How it works',
    stepWord: 'Step',
    steps: [
      ['Describe the problem', 'Write or speak in Marathi, Hindi, or English.'],
      ['Review and add location', 'Check the summary, add GPS or photo (< 6 MB).'],
      ['Sent to department', 'Receive a complaint number and expected date.'],
      ['Track and confirm', 'Follow updates and confirm when fixed.'],
    ],
    needHelpTitle: 'Need help?',
    needHelpSub: 'Read common questions on filing, tracking, and guest privacy.',
    helpFaqBtn: 'Help / FAQ',
    helplineTitle: 'Citizen Helpline (Demo)',
    helplineSub: '1800-233-0199 · Mon–Fri, 09:45 AM – 06:15 PM · Prototype support only.',
    lodgeTitle: 'Lodge a complaint',
    speakChat: 'Speak or chat',
    fillForm: 'Fill a form',
    useVoiceChatInstead: 'Use AI Voice Chat Instead',
    stepLabels: ['Describe', 'Review & Location', 'Confirm'],
    voiceConfirmToggle: 'Spoken Voice Confirmation',
    volumeLabel: 'Volume:',
    catLabel: 'Category',
    catOpt: 'Select a category (optional)',
    descLabel: 'Describe your complaint *',
    descPh: 'Write or speak your complaint in English...',
    descHint: 'Include what the problem is, where it is located, and how long it has lasted.',
    presetsLabel: 'Quick Topic Presets',
    nameLabel: 'Citizen Full Name',
    namePh: 'Full name',
    phoneLabel: 'Contact Phone Number',
    phonePh: '10-digit mobile number',
    speak: 'Speak',
    listening: 'Listening...',
    stopVoice: 'Stop & Clean',
    cleaningVoice: 'Cleaning transcript...',
    continueReview: 'Continue to review →',
    preparing: 'Preparing summary...',
    summaryLabel: 'Summary (English / Administrative)',
    talukaLabel: 'Taluka *',
    localityLabel: 'Area / Landmark',
    anonTitle: 'File Anonymously',
    anonDesc: 'Hide name, phone, photo & exact location',
    smsTitle: 'SMS / WhatsApp Opt-In',
    smsDesc: 'Receive status & deadline updates on phone',
    evidenceHint: 'Optional: attach a photo/PDF (< 6 MB) and tag live GPS in the next step to help verify faster.',
    gpsBtn: 'Tag Live GPS Location',
    gpsUpdating: 'Tagging GPS...',
    gpsRemove: 'Remove location',
    gpsLabel: 'GPS Tagged:',
    photoBtn: 'Attach Photo / PDF (< 6 MB)',
    photoChange: 'Change Photo / PDF',
    photoRemove: 'Remove photo',
    pdfAttached: 'PDF Attached',
    visionHintPrefix: 'Suggested category from photo:',
    visionConfirm: 'Use suggestion',
    visionDismiss: 'Dismiss',
    similarOpenTitle: 'You already have an open complaint in this category & taluka:',
    sameSpotBtn: 'Same spot',
    diffSpotBtn: 'Different spot',
    diffSpotHint: 'Different spot selected: enter a specific landmark/area above or tag optional GPS below before submitting.',
    diffSpotHiddenHint: 'Different spot selected: enter a landmark/area above (GPS/photo remain hidden for privacy).',
    diffSpotNeedLocErr: 'For a different spot, please enter a landmark/area or tag optional GPS first.',
    back: 'Back',
    submitBtn: 'Submit complaint',
    submitting: 'Submitting...',
    submittedTitle: 'Complaint submitted',
    repeatTitle: 'Already Registered — Reminder Logged',
    starsLabel: 'Priority urgency:',
    groupNotice: (n, gid) =>
      n > 0
        ? `${n} other ${n === 1 ? 'citizen' : 'citizens'} reported the same issue; grouped under ${gid}.`
        : `Linked to incident group ${gid} while keeping your tracking ID separate.`,
    copyNum: 'Copy number',
    copied: 'Copied',
    dlReceipt: 'Download receipt (PDF)',
    qrReceipt: 'Receipt (QR & PDF)',
    trackThis: 'Track this complaint',
    lodgeAnother: 'Lodge another complaint',
    trackTitle: 'Track a complaint',
    trackSub: 'Enter your complaint number to see live progress, target deadline, and officer updates.',
    complaintNo: 'Complaint number',
    last4Label: 'Last 4 phone digits',
    searchBtn: 'Search',
    deptLabel: 'Department',
    statusLabel: 'Status',
    deadlineLabel: 'Deadline',
    origTextLabel: 'Submitted complaint',
    summaryRowLabel: 'Summary',
    resTextLabel: 'Official Resolution',
    protectedWarn: 'Your identity is protected. Personal details, exact locality, photo, and GPS remain redacted.',
    flaggedWarn: 'This complaint is held for review. Edit the description with issue & landmark details and resubmit on the same ticket:',
    resubmitBtn: 'Edit & Resubmit Complaint',
    resubmitting: 'Resubmitting...',
    modifyBtn: 'Edit Complaint Details',
    cancelEdit: 'Cancel Edit',
    saveEditBtn: 'Save Updates',
    infoOpenTitle: 'Additional Information Requested by Officer',
    policyFieldsTitle: 'Required Policy Details',
    policyFollowupTitle: 'Additional Policy Details Needed',
    saveFieldsBtn: 'Save Policy Details',
    selectOpt: '-- Select --',
    yesOpt: 'Yes',
    noOpt: 'No',
    submitAns: 'Submit Answer',
    cantProvide: "I can't provide this",
    ansPh: 'Enter your answer details...',
    confirmFixQ: 'Issue not solved? Reopen & escalate this case',
    disputeLabel: 'Reason why it is not fixed',
    reopenBtn: 'Reopen & Escalate Case',
    reopenTriggerBtn: 'Not solved? Reopen & Escalate',
    timelineTitle: 'Timeline',
    noUpdates: 'No updates recorded yet.',
    colDate: 'Date',
    colEvent: 'Event',
    colBy: 'By',
    mineTitle: 'My Complaints',
    mineEmpty: 'No complaints found under your account.',
    commTitle: 'Community Issues',
    helpTitle: 'Help & Frequently Asked Questions',
    faqs: [
      ['How do I lodge a complaint?', 'Open Lodge Complaint, choose Speak or chat or Fill a form, add location/photo if helpful, and submit in 3 steps.'],
      ['How do I track a complaint?', 'Open Track Complaint and enter your Complaint number to view live status, progress stages, and officer updates.'],
      ['Can I use Marathi, Hindi, or English?', 'Yes. Switch MR, HI, or EN in the top utility bar at any time.'],
      ['What does Guest mode show?', 'Guests can read public community complaints, FAQs, and check limited ticket status with Grievance ID + last 4 phone digits (personal data hidden).'],
      ['What happens if my complaint is flagged for review?', 'Flagged complaints are never deleted — edit the description on the same ticket ID to resubmit for routing.'],
      ['What if an officer requests more information?', 'Open Track Complaint for that ticket to upload a photo, share GPS, reply with details, or select "I can\'t provide this".'],
      ['What if the fix is incomplete?', 'Choose "No, not fixed" and add a short reason to reopen the case with an additional urgency star.'],
      ['Citizen Helpline (Demo)', 'Call 1800-233-0199 (Mon–Fri, 09:45 AM – 06:15 PM) or email demo-dept@example.invalid. Demonstration system only.'],
    ],
  },
  mr: {
    greeting: 'नमस्ते',
    subtitle: 'मराठी, हिंदी किंवा इंग्रजीत नागरी तक्रार नोंदवा किंवा आपल्या तक्रारीचा पाठपुरावा करा.',
    lodgeBtn: 'तक्रार नोंदवा',
    trackBtn: 'तक्रार ट्रॅक करा',
    whatReport: 'तुम्हाला कोणती समस्या नोंदवायची आहे?',
    recentTitle: 'माझ्या अलीकडील तक्रारी',
    viewAll: 'सर्व पहा',
    noTickets: 'तुम्ही अद्याप कोणतीही तक्रार नोंदवलेली नाही.',
    colNum: 'क्रमांक',
    colSubj: 'विषय',
    colDept: 'विभाग',
    colExp: 'अपेक्षित तारीख',
    colStatus: 'स्थिती',
    colAction: 'कृती',
    pending: 'प्रलंबित',
    view: 'पहा',
    viewDetails: 'तपशील पहा',
    latestProgress: 'शेवटच्या तक्रारीची प्रगती:',
    expectedBy: 'अपेक्षित तारीख:',
    confirmPrompt: 'कृपया या तक्रारीच्या निराकरणाची खात्री करा:',
    replyPrompt: 'अधिकाऱ्याने या तक्रारीवर तुमचे उत्तर मागितले आहे:',
    yesFixed: 'होय, दुरुस्त झाले आहे',
    noNotFixed: 'नाही, दुरुस्त झालेले नाही',
    reply: 'उत्तर द्या',
    updatesTitle: 'अधिकाऱ्यांचे अपडेट्स व सूचना',
    howWorksTitle: 'प्रक्रिया कशी चालते',
    stepWord: 'टप्पा',
    steps: [
      ['समस्येचे वर्णन करा', 'मराठी, हिंदी किंवा इंग्रजीत लिहा किंवा बोला.'],
      ['तपासा व ठिकाण जोडा', 'मसुदा तपासा आणि GPS किंवा फोटो (< 6 MB) जोडा.'],
      ['विभागाकडे वर्ग', 'तक्रार क्रमांक आणि अपेक्षित तारीख मिळवा.'],
      ['ट्रॅक व खात्री करा', 'प्रगती पहा आणि काम झाल्यावर खात्री करा.'],
    ],
    needHelpTitle: 'मदत हवी आहे का?',
    needHelpSub: 'तक्रार नोंदणी, ट्रॅकिंग आणि अतिथी गोपनीयतेबद्दल प्रश्न वाचा.',
    helpFaqBtn: 'मदत / प्रश्न',
    helplineTitle: 'नागरिक हेल्पलाइन (डेमो)',
    helplineSub: '1800-233-0199 · सोमवार–शुक्रवार, ०९:४५ – ०६:१५ · केवळ नमुना मदत कक्ष.',
    lodgeTitle: 'तक्रार नोंदवा',
    speakChat: 'बोलून किंवा चॅटने',
    fillForm: 'फॉर्म भरा',
    useVoiceChatInstead: 'ऐवजी AI व्हॉइस चॅट वापरा',
    stepLabels: ['वर्णन', 'पडताळणी व ठिकाण', 'खात्री'],
    voiceConfirmToggle: 'बोलून पुष्टी (Voice Confirmation)',
    volumeLabel: 'आवाज:',
    catLabel: 'विषय',
    catOpt: 'विषय निवडा (ऐच्छिक)',
    descLabel: 'आपल्या तक्रारीचे वर्णन करा *',
    descPh: 'येथे तुमची तक्रार लिहा किंवा बोला...',
    descHint: 'समस्या काय आहे, ती कोठे आहे आणि किती दिवसांपासून आहे ते लिहा.',
    presetsLabel: 'त्वरित विषय नमुने',
    nameLabel: 'नागरिकाचे पूर्ण नाव',
    namePh: 'पूर्ण नाव',
    phoneLabel: 'संपर्क मोबाइल क्रमांक',
    phonePh: '१०-अंकी मोबाइल क्रमांक',
    speak: 'बोला',
    listening: 'ऐकत आहे...',
    stopVoice: 'थांबवा व स्वच्छ करा',
    cleaningVoice: 'मजकूर दुरुस्त होत आहे...',
    continueReview: 'पडताळणीसाठी पुढे जा →',
    preparing: 'सारांश तयार होत आहे...',
    summaryLabel: 'सारांश (प्रशासकीय)',
    talukaLabel: 'तालुका *',
    localityLabel: 'परिसर / खूण',
    anonTitle: 'निनावी तक्रार नोंदवा',
    anonDesc: 'नाव, फोन, फोटो व अचूक ठिकाण लपवा',
    smsTitle: 'SMS / WhatsApp सूचना',
    smsDesc: 'फोनवर स्थिती व मुदत अपडेट्स मिळवा',
    evidenceHint: 'ऐच्छिक: जलद पडताळणीसाठी फोटो/PDF (< 6 MB) जोडा आणि पुढच्या टप्प्यात थेट GPS जोडा.',
    gpsBtn: 'थेट GPS ठिकाण जोडा',
    gpsUpdating: 'GPS शोधत आहे...',
    gpsRemove: 'ठिकाण काढा',
    gpsLabel: 'GPS जोडले:',
    photoBtn: 'फोटो / PDF जोडा (< 6 MB)',
    photoChange: 'फोटो / PDF बदला',
    photoRemove: 'फोटो काढा',
    pdfAttached: 'PDF जोडली आहे',
    visionHintPrefix: 'फोटोवरून सुचवलेला विषय:',
    visionConfirm: 'सूचना स्वीकारा',
    visionDismiss: 'बंद करा',
    similarOpenTitle: 'या प्रवर्गात आणि तालुक्यात तुमची एक तक्रार आधीच सुरू आहे:',
    sameSpotBtn: 'तेच ठिकाण',
    diffSpotBtn: 'वेगळे ठिकाण',
    diffSpotHint: 'वेगळे ठिकाण निवडले: कृपया वर अचूक खूण/परिसर टाका किंवा खाली ऐच्छिक GPS जोडा.',
    diffSpotHiddenHint: 'वेगळे ठिकाण निवडले: कृपया वर सर्वसाधारण परिसर/खूण टाका (गोपनीयतेसाठी GPS/फोटो लपवले आहेत).',
    diffSpotNeedLocErr: 'वेगळ्या ठिकाणासाठी कृपया खूण/परिसर टाका किंवा GPS जोडा.',
    back: 'मागे',
    submitBtn: 'तक्रार पाठवा',
    submitting: 'पाठवत आहे...',
    submittedTitle: 'तक्रार नोंदवली गेली',
    repeatTitle: 'तक्रार आधीच नोंदवली आहे — स्मरणपत्र नोंदले',
    starsLabel: 'प्राधान्य तारे:',
    groupNotice: (n, gid) =>
      n > 0
        ? `आणखी ${n} नागरिकांनी हीच तक्रार दिली आहे; समूह क्रमांक ${gid} मध्ये जोडले.`
        : `समन्वित कारवाईसाठी समूह ${gid} शी जोडलेले (तुमचा क्रमांक स्वतंत्र राहील).`,
    copyNum: 'क्रमांक कॉपी करा',
    copied: 'कॉपी केले',
    dlReceipt: 'पावती डाउनलोड (PDF)',
    qrReceipt: 'पावती (QR व PDF)',
    trackThis: 'ही तक्रार ट्रॅक करा',
    lodgeAnother: 'नवीन तक्रार नोंदवा',
    trackTitle: 'तक्रार ट्रॅक करा',
    trackSub: 'थेट स्थिती, अपेक्षित मुदत आणि अधिकाऱ्यांचे अपडेट पाहण्यासाठी तक्रार क्रमांक टाका.',
    complaintNo: 'तक्रार क्रमांक',
    last4Label: 'मोबाइलचे शेवटचे ४ अंक',
    searchBtn: 'शोधा',
    deptLabel: 'विभाग',
    statusLabel: 'स्थिती',
    deadlineLabel: 'मुदत',
    origTextLabel: 'नोंदवलेली तक्रार',
    summaryRowLabel: 'सारांश',
    resTextLabel: 'अधिकृत निवारण',
    protectedWarn: 'तुमची ओळख गोपनीय ठेवली आहे. वैयक्तिक माहिती, नेमके ठिकाण, फोटो व GPS लपवले आहेत.',
    flaggedWarn: 'ही तक्रार तपासणीसाठी ठेवली आहे. समस्या व ठिकाणासह वर्णन सुधारून याच तक्रार क्रमांकावर पुन्हा पाठवा:',
    resubmitBtn: 'तक्रार सुधारून पुन्हा पाठवा',
    resubmitting: 'पुन्हा पाठवत आहे...',
    modifyBtn: 'तपशील संपादित करा',
    cancelEdit: 'रद्द करा',
    saveEditBtn: 'बदल जतन करा',
    infoOpenTitle: 'अधिकाऱ्याने अतिरिक्त माहिती मागितली आहे',
    policyFieldsTitle: 'आवश्यक धोरण तपशील',
    policyFollowupTitle: 'अतिरिक्त धोरण तपशील आवश्यक',
    saveFieldsBtn: 'तपशील जतन करा',
    selectOpt: '-- निवडा --',
    yesOpt: 'होय',
    noOpt: 'नाही',
    submitAns: 'उत्तर पाठवा',
    cantProvide: 'मी ही माहिती देऊ शकत नाही',
    ansPh: 'आपले उत्तर लिहा...',
    confirmFixQ: 'समस्या अजूनही सुटली नाही का? तक्रार पुन्हा उघडा व वरच्या स्तरावर पाठवा',
    disputeLabel: 'समस्या का सुटली नाही याचे कारण',
    reopenBtn: 'तक्रार पुन्हा उघडा आणि एस्केलेट करा',
    reopenTriggerBtn: 'सुटली नाही? पुन्हा उघडा व एस्केलेट करा',
    timelineTitle: 'प्रगती इतिहास',
    noUpdates: 'अद्याप कोणतेही अपडेट नाहीत.',
    colDate: 'दिनांक',
    colEvent: 'टप्पा',
    colBy: 'कोणाकडून',
    mineTitle: 'माझ्या तक्रारी',
    mineEmpty: 'तुमच्या खात्यावर कोणतीही तक्रार सापडली नाही.',
    commTitle: 'परिसर तक्रारी',
    helpTitle: 'मदत व सामान्य प्रश्न',
    faqs: [
      ['तक्रार कशी नोंदवायची?', '"तक्रार नोंदवा" मध्ये जाऊन बोलून/चॅटने किंवा फॉर्मद्वारे ३ टप्प्यांत तक्रार पाठवा.'],
      ['तक्रार कशी ट्रॅक करायची?', '"तक्रार ट्रॅक करा" मध्ये तुमचा तक्रार क्रमांक टाकून थेट स्थिती व प्रगती पहा.'],
      ['मराठी, हिंदी किंवा इंग्रजी वापरता येते का?', 'होय. वरच्या पट्टीवरून कधीही MR, HI किंवा EN निवडा.'],
      ['अतिथी (Guest) मोडमध्ये काय दिसते?', 'सार्वजनिक तक्रारी, मदत आणि क्रमांक + शेवटचे ४ अंक टाकून मर्यादित स्थिती (गोपनीय माहितीशिवाय).'],
      ['तक्रार तपासणीसाठी थांबवली गेल्यास काय होते?', 'तक्रार कधीही हटवली जात नाही; त्याच क्रमांकावर माहिती सुधारून पुन्हा पाठवता येते.'],
      ['अधिकाऱ्याने अधिक माहिती मागितल्यास?', 'ट्रॅक पानावर फोटो अपलोड करा, GPS जोडा, उत्तर लिहा किंवा "मी ही माहिती देऊ शकत नाही" दाबा.'],
      ['काम अपूर्ण असल्यास?', '"नाही, दुरुस्त झालेले नाही" निवडून कारण लिहिल्यास तक्रार अधिक प्राधान्याने पुन्हा उघडते.'],
      ['नागरिक हेल्पलाइन (डेमो)', '1800-233-0199 (सोम–शुक्र, ०९:४५ – ०६:१५) किंवा demo-dept@example.invalid. केवळ नमुना प्रणाली.'],
    ],
  },
  hi: {
    greeting: 'नमस्ते',
    subtitle: 'मराठी, हिंदी या अंग्रेज़ी में नागरिक समस्या दर्ज करें या अपनी शिकायत की स्थिति देखें।',
    lodgeBtn: 'शिकायत दर्ज करें',
    trackBtn: 'शिकायत ट्रैक करें',
    whatReport: 'आप किस समस्या की रिपोर्ट करना चाहते हैं?',
    recentTitle: 'मेरी हाल की शिकायतें',
    viewAll: 'सभी देखें',
    noTickets: 'आपने अभी तक कोई शिकायत दर्ज नहीं की है।',
    colNum: 'संख्या',
    colSubj: 'विषय',
    colDept: 'विभाग',
    colExp: 'अपेक्षित तिथि',
    colStatus: 'स्थिति',
    colAction: 'कार्रवाई',
    pending: 'लंबित',
    view: 'देखें',
    viewDetails: 'विवरण देखें',
    latestProgress: 'नवीनतम शिकायत प्रगति:',
    expectedBy: 'अपेक्षित तिथि:',
    confirmPrompt: 'कृपया इस शिकायत के समाधान की पुष्टि करें:',
    replyPrompt: 'अधिकारी ने इस शिकायत पर आपका जवाब मांगा है:',
    yesFixed: 'हाँ, ठीक हो गया है',
    noNotFixed: 'नहीं, ठीक नहीं हुआ',
    reply: 'जवाब दें',
    updatesTitle: 'अधिकारी अपडेट व सूचनाएं',
    howWorksTitle: 'यह कैसे काम करता है',
    stepWord: 'चरण',
    steps: [
      ['समस्या बताएं', 'मराठी, हिंदी या अंग्रेज़ी में लिखें या बोलें।'],
      ['जांचें व स्थान जोड़ें', 'सारांश जांचें, GPS या फ़ोटो (< 6 MB) जोड़ें।'],
      ['विभाग को प्रेषित', 'शिकायत संख्या और अपेक्षित तिथि प्राप्त करें।'],
      ['ट्रैक व पुष्टि करें', 'अपडेट देखें और ठीक होने पर पुष्टि करें।'],
    ],
    needHelpTitle: 'मदद चाहिए?',
    needHelpSub: 'शिकायत दर्ज करने, ट्रैकिंग और अतिथि गोपनीयता से जुड़े प्रश्न पढ़ें।',
    helpFaqBtn: 'सहायता / प्रश्न',
    helplineTitle: 'नागरिक हेल्पलाइन (डेमो)',
    helplineSub: '1800-233-0199 · सोम–शुक्र, 09:45 – 18:15 · केवल डेमो सहायता केंद्र।',
    lodgeTitle: 'शिकायत दर्ज करें',
    speakChat: 'बोलें या चैट करें',
    fillForm: 'फ़ॉर्म भरें',
    useVoiceChatInstead: 'इसके बजाय AI वॉइस चैट का उपयोग करें',
    stepLabels: ['विवरण', 'समीक्षा व स्थान', 'पुष्टि'],
    voiceConfirmToggle: 'आवाज़ से पुष्टि (Voice Confirmation)',
    volumeLabel: 'आवाज़:',
    catLabel: 'श्रेणी',
    catOpt: 'श्रेणी चुनें (वैकल्पिक)',
    descLabel: 'अपनी शिकायत लिखें *',
    descPh: 'यहाँ अपनी शिकायत लिखें या बोलें...',
    descHint: 'समस्या क्या है, कहाँ है और कब से है, यह लिखें।',
    presetsLabel: 'त्वरित विषय नमूने',
    nameLabel: 'नागरिक का पूरा नाम',
    namePh: 'पूरा नाम',
    phoneLabel: 'संपर्क मोबाइल नंबर',
    phonePh: '10-अंकीय मोबाइल नंबर',
    speak: 'बोलें',
    listening: 'सुन रहा है...',
    stopVoice: 'रोकें व साफ़ करें',
    cleaningVoice: 'पाठ सुधारा जा रहा है...',
    continueReview: 'समीक्षा पर जाएं →',
    preparing: 'सारांश तैयार हो रहा है...',
    summaryLabel: 'सारांश (प्रशासनिक)',
    talukaLabel: 'तालुका *',
    localityLabel: 'क्षेत्र / लैंडमार्क',
    anonTitle: 'गुमनाम रूप से दर्ज करें',
    anonDesc: 'नाम, फ़ोन, फ़ोटो व सटीक स्थान छुपाएं',
    smsTitle: 'SMS / WhatsApp सूचना',
    smsDesc: 'फ़ोन पर स्थिति व समयसीमा अपडेट पाएं',
    evidenceHint: 'वैकल्पिक: त्वरित जांच हेतु फ़ोटो/PDF (< 6 MB) जोड़ें और अगले चरण में लाइव GPS जोड़ें।',
    gpsBtn: 'लाइव GPS स्थान जोड़ें',
    gpsUpdating: 'GPS खोज रहा है...',
    gpsRemove: 'स्थान हटाएं',
    gpsLabel: 'GPS जुड़ा:',
    photoBtn: 'फ़ोटो / PDF संलग्न करें (< 6 MB)',
    photoChange: 'फ़ोटो / PDF बदलें',
    photoRemove: 'फ़ोटो हटाएं',
    pdfAttached: 'PDF संलग्न है',
    visionHintPrefix: 'फ़ोटो से सुझाई गई श्रेणी:',
    visionConfirm: 'सुझाव चुनें',
    visionDismiss: 'ख़ारिज करें',
    similarOpenTitle: 'इस श्रेणी और तालुका में आपकी एक शिकायत पहले से खुली है:',
    sameSpotBtn: 'यही स्थान',
    diffSpotBtn: 'अलग स्थान',
    diffSpotHint: 'अलग स्थान चुना गया: कृपया ऊपर लैंडमार्क/क्षेत्र दर्ज करें या नीचे वैकल्पिक GPS जोड़ें।',
    diffSpotHiddenHint: 'अलग स्थान चुना गया: कृपया ऊपर सामान्य लैंडमार्क/क्षेत्र दर्ज करें (गोपनीयता हेतु GPS/फ़ोटो छिपे रहेंगे)।',
    diffSpotNeedLocErr: 'अलग स्थान के लिए कृपया पहले लैंडमार्क/क्षेत्र लिखें या GPS जोड़ें।',
    back: 'पीछे',
    submitBtn: 'शिकायत सबमिट करें',
    submitting: 'भेजा जा रहा है...',
    submittedTitle: 'शिकायत दर्ज हो गई',
    repeatTitle: 'पहले से दर्ज — अनुस्मारक जोड़ा गया',
    starsLabel: 'प्राथमिकता स्तर:',
    groupNotice: (n, gid) =>
      n > 0
        ? `${n} अन्य नागरिकों ने यही समस्या दर्ज की है; समूह ${gid} में जोड़ा गया।`
        : `त्वरित कार्रवाई हेतु समूह ${gid} से जोड़ा गया (आपकी संख्या अलग रहेगी)।`,
    copyNum: 'संख्या कॉपी करें',
    copied: 'कॉपी हो गई',
    dlReceipt: 'रसीद डाउनलोड (PDF)',
    qrReceipt: 'रसीद (QR व PDF)',
    trackThis: 'इस शिकायत को ट्रैक करें',
    lodgeAnother: 'नई शिकायत दर्ज करें',
    trackTitle: 'शिकायत ट्रैक करें',
    trackSub: 'लाइव प्रगति, समयसीमा और अधिकारी के अपडेट देखने के लिए शिकायत संख्या दर्ज करें।',
    complaintNo: 'शिकायत संख्या',
    last4Label: 'फ़ोन के अंतिम 4 अंक',
    searchBtn: 'खोजें',
    deptLabel: 'विभाग',
    statusLabel: 'स्थिति',
    deadlineLabel: 'समयसीमा',
    origTextLabel: 'मूल शिकायत',
    summaryRowLabel: 'सारांश',
    resTextLabel: 'आधिकारिक निस्तारण',
    protectedWarn: 'आपकी पहचान सुरक्षित है। व्यक्तिगत विवरण, सटीक स्थान, फ़ोटो व GPS छुपाए गए हैं।',
    flaggedWarn: 'यह शिकायत समीक्षा हेतु रोकी गई है। स्पष्ट विवरण व स्थान जोड़कर इसी शिकायत संख्या पर पुनः भेजें:',
    resubmitBtn: 'शिकायत सुधारकर पुनः भेजें',
    resubmitting: 'पुनः भेजा जा रहा है...',
    modifyBtn: 'विवरण संपादित करें',
    cancelEdit: 'रद्द करें',
    saveEditBtn: 'अपडेट सहेजें',
    infoOpenTitle: 'अधिकारी द्वारा अतिरिक्त जानकारी मांगी गई है',
    policyFieldsTitle: 'आवश्यक नीति विवरण',
    policyFollowupTitle: 'अतिरिक्त नीति विवरण आवश्यक',
    saveFieldsBtn: 'विवरण सहेजें',
    selectOpt: '-- चुनें --',
    yesOpt: 'हाँ',
    noOpt: 'नहीं',
    submitAns: 'जवाब भेजें',
    cantProvide: 'मैं यह जानकारी नहीं दे सकता',
    ansPh: 'अपना उत्तर लिखें...',
    confirmFixQ: 'समस्या अभी भी हल नहीं हुई? शिकायत पुनः खोलें और आगे बढ़ाएं',
    disputeLabel: 'ठीक न होने का कारण',
    reopenBtn: 'शिकायत पुनः खोलें और एस्केलेट करें',
    reopenTriggerBtn: 'हल नहीं हुई? पुनः खोलें और एस्केलेट करें',
    timelineTitle: 'समयरेखा',
    noUpdates: 'अभी कोई अपडेट दर्ज नहीं है।',
    colDate: 'दिनांक',
    colEvent: 'घटना',
    colBy: 'द्वारा',
    mineTitle: 'मेरी शिकायतें',
    mineEmpty: 'आपके खाते में कोई शिकायत नहीं मिली।',
    commTitle: 'सामुदायिक समस्याएं',
    helpTitle: 'सहायता व सामान्य प्रश्न',
    faqs: [
      ['शिकायत कैसे दर्ज करें?', '"शिकायत दर्ज करें" खोलें, बोलें/चैट या फ़ॉर्म चुनें और 3 चरणों में सबमिट करें।'],
      ['शिकायत कैसे ट्रैक करें?', '"शिकायत ट्रैक करें" में शिकायत संख्या डालकर लाइव स्थिति व प्रगति देखें।'],
      ['क्या मराठी, हिंदी या अंग्रेज़ी चुन सकते हैं?', 'हाँ। ऊपर के बार से कभी भी MR, HI या EN बदलें।'],
      ['अतिथि मोड में क्या दिखता है?', 'सार्वजनिक मुद्दे, प्रश्न और संख्या + अंतिम 4 अंकों से सीमित स्थिति (निजी विवरण नहीं)।'],
      ['यदि शिकायत समीक्षा हेतु रोकी जाए तो?', 'यह कभी नहीं हटाई जाती; उसी संख्या पर विवरण सुधारकर पुनः भेज सकते हैं।'],
      ['अधिकारी अतिरिक्त जानकारी मांगे तो?', 'ट्रैक पेज पर फ़ोटो अपलोड करें, GPS जोड़ें, जवाब लिखें या "मैं यह जानकारी नहीं दे सकता" चुनें।'],
      ['काम अधूरा होने पर क्या करें?', '"नहीं, ठीक नहीं हुआ" चुनकर कारण लिखें; केस अतिरिक्त प्राथमिकता के साथ फिर खुलेगा।'],
      ['नागरिक हेल्पलाइन (डेमो)', '1800-233-0199 (सोम–शुक्र, 09:45 – 18:15) या demo-dept@example.invalid। केवल डेमो प्रणाली।'],
    ],
  },
};

export default function CitizenApp2({
  currentUser,
  categories = [],
  departments = [],
  liveTickets = [],
  initialCategory = '',
  onTicketSubmitted,
  onRefreshMasterData,
  onUserUpdated,
  onLogout,
}) {
  const { lang } = useUi();
  const h = COPY[lang] || COPY.en;
  const tiles = TILES_I18N[lang] || TILES_I18N.en;
  const quickPresets = QUICK_PRESETS_I18N[lang] || QUICK_PRESETS_I18N.en;
  const isGuest = currentUser?.role === 'guest';
  const [nav, setNav] = useState(initialCategory ? 'lodge' : 'home');
  const [tickets, setTickets] = useState(Array.isArray(liveTickets) ? liveTickets : []);
  const [deptList, setDeptList] = useState(Array.isArray(departments) ? departments : []);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');
  const [infoMap, setInfoMap] = useState({});
  const [notifications, setNotifications] = useState([]);
  const [showProfile, setShowProfile] = useState(false);
  const [showReceiptFor, setShowReceiptFor] = useState(null);

  // Lodge state (AI chat default when navigating from Lodge tab; form when picking category or CTA)
  const [lodgeMode, setLodgeMode] = useState(initialCategory ? 'form' : 'chat');
  const [step, setStep] = useState(1);
  const [selectedCategory, setSelectedCategory] = useState(initialCategory || '');
  const [complaintText, setComplaintText] = useState('');
  const [taluka, setTaluka] = useState('Nanded');
  const [locality, setLocality] = useState('');
  const [citizenNameInput, setCitizenNameInput] = useState(currentUser?.name || '');
  const [citizenPhoneInput, setCitizenPhoneInput] = useState(currentUser?.phone || '');
  const [fileAnonymously, setFileAnonymously] = useState(true);
  const [smsWhatsappOptIn, setSmsWhatsappOptIn] = useState(true);
  const [voiceConfirmEnabled, setVoiceConfirmEnabled] = useState(true);
  const [voiceVolume, setVoiceVolume] = useState(100);
  const [photoPreview, setPhotoPreview] = useState(null);
  const [aiScannerOpen, setAiScannerOpen] = useState(false);
  const [aiVisionScan, setAiVisionScan] = useState(null);
  const [gpsCoords, setGpsCoords] = useState(null);
  const [gpsAddress, setGpsAddress] = useState('');
  const [gpsLoading, setGpsLoading] = useState(false);
  const [draft, setDraft] = useState(null);
  const [policyMeta, setPolicyMeta] = useState(null);
  const [draftAnswers, setDraftAnswers] = useState({});
  const [trackedPolicyFields, setTrackedPolicyFields] = useState(null);
  const [trackedFieldInputs, setTrackedFieldInputs] = useState({});
  const [savingPolicyFields, setSavingPolicyFields] = useState(false);
  const [visionHint, setVisionHint] = useState(null);
  const [similarOpenMatch, setSimilarOpenMatch] = useState(null);
  const [spotChoice, setSpotChoice] = useState(null); // null | 'different'
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submittedTicket, setSubmittedTicket] = useState(null);
  const [isOffline, setIsOffline] = useState(() => (typeof navigator !== 'undefined' ? !navigator.onLine : false));
  const [smsGatewayNumber, setSmsGatewayNumber] = useState(() => {
    try { return localStorage.getItem('samadhan_sms_gateway') || ''; } catch { return ''; }
  });
  const [offlineSmsInfo, setOfflineSmsInfo] = useState(null);

  useEffect(() => {
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    fetchSmsGatewayConfig()
      .then((cfg) => {
        if (cfg?.gateway_number) {
          setSmsGatewayNumber(cfg.gateway_number);
          try { localStorage.setItem('samadhan_sms_gateway', cfg.gateway_number); } catch {}
        }
      })
      .catch(() => {});
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  // E5: Restore saved offline draft only when actually offline & auto-flush offline queue when back online
  useEffect(() => {
    const isOfflineNow = typeof navigator !== 'undefined' && navigator.onLine === false;
    if (isOfflineNow) {
      const saved = loadDraft('citizen_lodge');
      if (saved) {
        if (saved.complaintText) setComplaintText(saved.complaintText);
        if (saved.taluka) setTaluka(saved.taluka);
        if (saved.locality) setLocality(saved.locality);
      }
    }
    const onOnline = async () => {
      const { succeeded } = await flushPendingSubmissions(submitGrievance);
      if (succeeded.length > 0) {
        const last = succeeded[succeeded.length - 1].response;
        setNotice(
          lang === 'mr'
            ? `ऑफलाइन तक्रार पाठवली गेली: ${last?.grievance_id || ''}`
            : lang === 'hi'
              ? `ऑफ़लाइन शिकायत भेजी गई: ${last?.grievance_id || ''}`
              : `Offline complaint submitted: ${last?.grievance_id || ''}`
        );
        refreshTickets();
      }
    };
    window.addEventListener('online', onOnline);
    if (typeof navigator === 'undefined' || navigator.onLine !== false) {
      onOnline();
    }
    return () => window.removeEventListener('online', onOnline);
  }, []);

  useEffect(() => {
    const isOfflineNow = typeof navigator !== 'undefined' && navigator.onLine === false;
    if (isOfflineNow && (complaintText || locality)) {
      saveDraft('citizen_lodge', { complaintText, taluka, locality });
    }
  }, [complaintText, taluka, locality]);
  const [copiedId, setCopiedId] = useState(false);
  const [listening, setListening] = useState(false);
  const [cleaningVoice, setCleaningVoice] = useState(false);
  const [micNote, setMicNote] = useState('');
  const speechRef = useRef(null);
  const rawVoiceRef = useRef('');
  const audioFallbackRef = useRef(null);

  useEffect(() => {
    const onAndroidBack = (e) => {
      if (showReceiptFor) {
        setShowReceiptFor(null);
        e.preventDefault();
      } else if (showProfile) {
        setShowProfile(false);
        e.preventDefault();
      } else if (nav === 'lodge' && step > 1) {
        setStep((prev) => Math.max(1, prev - 1));
        e.preventDefault();
      } else if (nav !== 'home') {
        setNav('home');
        e.preventDefault();
      }
    };
    window.addEventListener('samadhan:android-back', onAndroidBack);
    return () => window.removeEventListener('samadhan:android-back', onAndroidBack);
  }, [showReceiptFor, showProfile, nav, step]);

  // Track & InfoRequest & Edit state
  const [trackQuery, setTrackQuery] = useState('');
  const [trackPhoneLast4, setTrackPhoneLast4] = useState('');
  const [trackedTicket, setTrackedTicket] = useState(null);
  const [trackedTimeline, setTrackedTimeline] = useState([]);
  const [trackedInfoReqs, setTrackedInfoReqs] = useState([]);
  const [resolutionPhoto, setResolutionPhoto] = useState(null);
  const [trackError, setTrackError] = useState('');
  const [trackLoading, setTrackLoading] = useState(false);
  const [disputeReason, setDisputeReason] = useState('');
  const [showDisputeBox, setShowDisputeBox] = useState(false);
  const [managedChatbotTicket, setManagedChatbotTicket] = useState(null);

  // Info request answer states
  const [infoTextAns, setInfoTextAns] = useState({});
  const [infoPhotoAns, setInfoPhotoAns] = useState({});
  const [infoGpsAns, setInfoGpsAns] = useState({});
  const [infoGpsBusyId, setInfoGpsBusyId] = useState(null);
  const [infoSavingId, setInfoSavingId] = useState(null);

  // Edit / resubmit flagged states
  const [editingReport, setEditingReport] = useState(false);
  const [editText, setEditText] = useState('');
  const [editTaluka, setEditTaluka] = useState('');
  const [editLocality, setEditLocality] = useState('');
  const [editSaving, setEditSaving] = useState(false);

  const firstName = (currentUser?.name || 'Citizen').split(' ')[0];

  const speakConfirmation = (text) => {
    if (!voiceConfirmEnabled || typeof window === 'undefined' || !window.speechSynthesis) return;
    try {
      const utt = new SpeechSynthesisUtterance(text);
      utt.lang = lang === 'hi' ? 'hi-IN' : lang === 'mr' ? 'mr-IN' : 'en-IN';
      utt.volume = Math.max(0, Math.min(1, voiceVolume / 100));
      window.speechSynthesis.speak(utt);
    } catch {}
  };

  useEffect(() => {
    if (Array.isArray(departments) && departments.length > 0) {
      setDeptList(departments);
    }
  }, [departments]);

  const refreshTickets = async () => {
    const deptsPromise = fetchDepartments().catch(() => null);
    if (isGuest) {
      const deptsRes = await deptsPromise;
      if (Array.isArray(deptsRes)) setDeptList(deptsRes);
      return;
    }
    setLoading(true);
    try {
      const [data, notifRes, deptsRes] = await Promise.all([
        fetchLiveGrievances(),
        fetchNotifications().catch(() => ({ notifications: [] })),
        deptsPromise,
      ]);
      if (Array.isArray(deptsRes)) setDeptList(deptsRes);
      const list = Array.isArray(data) ? data : [];
      setTickets(list);
      setNotifications(Array.isArray(notifRes?.notifications) ? notifRes.notifications : []);
      const pendingInfo = {};
      await Promise.all(
        list.slice(0, 6).map(async (item) => {
          try {
            const reqs = await fetchInfoRequests(item.grievance_id);
            const open = (Array.isArray(reqs) ? reqs : []).filter((r) => r.status === 'OPEN');
            if (open.length > 0) pendingInfo[item.grievance_id] = open;
          } catch {}
        })
      );
      setInfoMap(pendingInfo);
    } catch {
      // keep existing state
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchActivePolicy().then((p) => setPolicyMeta(p || null)).catch(() => {});
    refreshTickets();
  }, [isGuest]);

  useEffect(() => {
    if (!isGuest && (nav === 'home' || nav === 'mine')) {
      refreshTickets();
    }
  }, [nav, isGuest]);

  useEffect(() => {
    if (isGuest) return;
    const onFocusOrVisible = () => {
      if (document.visibilityState === 'visible') {
        refreshTickets();
      }
    };
    window.addEventListener('focus', onFocusOrVisible);
    document.addEventListener('visibilitychange', onFocusOrVisible);
    return () => {
      window.removeEventListener('focus', onFocusOrVisible);
      document.removeEventListener('visibilitychange', onFocusOrVisible);
    };
  }, [isGuest]);

  const actionNeededItem = useMemo(() => {
    const infoTicket = tickets.find((t) => infoMap[t.grievance_id]?.length > 0);
    if (infoTicket) return { type: 'reply', ticket: infoTicket };
    return null;
  }, [tickets, infoMap]);

  const openTrackFor = async (ticketOrId) => {
    const gid = typeof ticketOrId === 'string' ? ticketOrId : ticketOrId?.grievance_id;
    if (!gid) return;
    setTrackQuery(gid);
    setNav('track');
    setTrackError('');
    setShowDisputeBox(false);
    setEditingReport(false);
    setTrackLoading(true);
    try {
      if (isGuest) {
        if (!/^\d{4}$/.test(trackPhoneLast4.trim())) {
          setTrackError(
            lang === 'mr'
              ? 'कृपया नोंदणीकृत मोबाइलचे शेवटचे ४ अंक टाका.'
              : lang === 'hi'
                ? 'कृपया पंजीकृत फ़ोन के अंतिम 4 अंक दर्ज करें।'
                : 'Please enter the last 4 digits of the registered phone number.'
          );
          setTrackedTicket(null);
          return;
        }
        const res = await trackGuestGrievance(gid.trim(), trackPhoneLast4.trim());
        setTrackedTicket(res?.ticket || res);
        setTrackedTimeline(Array.isArray(res?.timeline) ? res.timeline : []);
        setTrackedInfoReqs([]);
      } else {
        let fresh = null;
        try {
          fresh = await fetchGrievanceById(gid);
        } catch (primaryErr) {
          const msg = String(primaryErr?.message || '');
          const isDenied = msg.includes('403') || /access denied|forbidden/i.test(msg);
          if (isDenied) {
            setTrackedTicket(null);
            setTrackedTimeline([]);
            setTrackedInfoReqs([]);
            setResolutionPhoto(null);
            setTrackError(msg || 'Access denied: you can only track your own complaints.');
            return;
          }
          fresh = tickets.find((t) => t.grievance_id === gid) || { grievance_id: gid };
        }
        const [tl, reqs, pf, deptsRes, resPhoto] = await Promise.all([
          fetchComplaintTimeline(gid, 'citizen').catch(() => []),
          fetchInfoRequests(gid).catch(() => []),
          fetchCasePolicyFields(gid).catch(() => null),
          fetchDepartments().catch(() => null),
          fetchResolutionPhoto(gid).catch(() => null),
        ]);
        if (Array.isArray(deptsRes)) setDeptList(deptsRes);
        setTrackedTicket(fresh);
        setResolutionPhoto(resPhoto?.photo_b64 ? resPhoto : null);
        if (fresh && fresh.grievance_id) {
          setTickets((prev) => {
            const idx = prev.findIndex((t) => t.grievance_id === fresh.grievance_id);
            if (idx === -1) return prev;
            const next = [...prev];
            next[idx] = { ...next[idx], ...fresh };
            return next;
          });
        }
        setTrackedTimeline(Array.isArray(tl) ? tl : []);
        setTrackedInfoReqs((Array.isArray(reqs) ? reqs : []).filter((r) => !String(r.type || '').startsWith('FIELD:')));
        setTrackedPolicyFields(pf || null);
        if (pf?.answers) setTrackedFieldInputs(pf.answers);
        setEditText(fresh?.original_text || fresh?.complaint_text || '');
        setEditTaluka(fresh?.broad_location_taluka || '');
        setEditLocality(fresh?.broad_location_locality || '');
      }
    } catch (err) {
      setTrackError(err?.message || 'Complaint not found.');
      setTrackedTicket(null);
      setTrackedTimeline([]);
      setTrackedInfoReqs([]);
    } finally {
      setTrackLoading(false);
    }
  };

  const handleConfirmFix = async (ticket, fixed) => {
    if (!ticket) return;
    if (!fixed && !disputeReason.trim()) {
      setShowDisputeBox(true);
      return;
    }
    try {
      await updateGrievanceStatus(
        ticket.grievance_id,
        fixed
          ? { status: 'Resolved', actor: 'CITIZEN', citizen_feedback: 'Confirmed fixed by citizen' }
          : { status: 'Reopened', actor: 'CITIZEN', dispute_reason: disputeReason.trim() }
      );
      setNotice(
        fixed
          ? `${ticket.grievance_id} · ${h.yesFixed}`
          : `${ticket.grievance_id} · ${h.reopenBtn}`
      );
      setShowDisputeBox(false);
      setDisputeReason('');
      await refreshTickets();
      if (trackedTicket?.grievance_id === ticket.grievance_id) {
        await openTrackFor(ticket.grievance_id);
      }
    } catch (err) {
      setTrackError(err?.message || 'Unable to update complaint status.');
    }
  };

  const readFileAsDataUrl = (file, onLoaded, onError) => {
    if (!file) return;
    if (file.size > MAX_ATTACHMENT_BYTES) {
      onError(
        lang === 'mr'
          ? 'फाइल ६ MB पेक्षा कमी असावी.'
          : lang === 'hi'
            ? 'फ़ाइल 6 MB से कम होनी चाहिए।'
            : 'File size must be under 6 MB.'
      );
      return;
    }
    const reader = new FileReader();
    reader.onload = () => onLoaded(reader.result);
    reader.readAsDataURL(file);
  };

  const handleCaptureGps = () => {
    if (fileAnonymously) return;
    setFormError('');
    if (!navigator?.geolocation) {
      setFormError('Geolocation is not supported in this browser.');
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const coords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setGpsCoords(coords);
        try {
          const lm = await resolveNearestLandmark(coords.lat, coords.lng);
          if (lm?.address) setGpsAddress(lm.address);
          if (lm?.taluka) setTaluka(lm.taluka);
          if (lm?.locality && !locality) setLocality(lm.locality);
        } catch {}
        setGpsLoading(false);
      },
      () => {
        setGpsLoading(false);
        setFormError('Unable to read GPS location. Please enter Taluka/Area manually.');
      },
      { timeout: 8000 }
    );
  };

  const startVoice = async () => {
    setMicNote('');
    if (listening && audioFallbackRef.current) {
      audioFallbackRef.current.stop();
      audioFallbackRef.current = null;
      return;
    }
    if (listening && speechRef.current) {
      try { speechRef.current.stop(); } catch {}
      return;
    }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      setCleaningVoice(false);
      const handle = await startAudioFallbackRecorder({
        language: lang,
        onStart: () => setListening(true),
        onStop: () => {
          setListening(false);
          setCleaningVoice(true);
        },
        onTranscript: (transcript) => {
          setCleaningVoice(false);
          setComplaintText((prev) => (prev ? `${prev} ${transcript}` : transcript));
        },
        onError: (msg) => {
          setCleaningVoice(false);
          setListening(false);
          setMicNote(msg);
        },
      });
      audioFallbackRef.current = handle;
      return;
    }
    try {
      const rec = new SR();
      speechRef.current = rec;
      rawVoiceRef.current = '';
      rec.lang = lang === 'hi' ? 'hi-IN' : lang === 'en' ? 'en-IN' : 'mr-IN';
      rec.interimResults = false;
      rec.onstart = () => setListening(true);
      rec.onend = async () => {
        setListening(false);
        const captured = rawVoiceRef.current.trim();
        if (captured) {
          setCleaningVoice(true);
          try {
            const cleanRes = await cleanupVoiceTranscript(captured, lang);
            const finalText = cleanRes?.cleaned_text || captured;
            setComplaintText((prev) => (prev ? `${prev} ${finalText}` : finalText));
          } catch {
            setComplaintText((prev) => (prev ? `${prev} ${captured}` : captured));
          } finally {
            setCleaningVoice(false);
          }
        }
      };
      rec.onerror = () => {
        setListening(false);
        setMicNote('Microphone blocked or unavailable. Please type your complaint.');
      };
      rec.onresult = (e) => {
        const text = e.results?.[0]?.[0]?.transcript || '';
        if (text) rawVoiceRef.current = text;
      };
      rec.start();
    } catch {
      setListening(false);
      setMicNote('Unable to start microphone.');
    }
  };

  const handlePrepareDraft = async (e) => {
    e.preventDefault();
    setFormError('');
    setVisionHint(null);
    if (!complaintText.trim() || complaintText.trim().length < 10) {
      setFormError(
        lang === 'mr'
          ? 'कृपया किमान १० अक्षरांत तक्रार लिहा.'
          : lang === 'hi'
            ? 'कृपया कम से कम 10 अक्षरों में शिकायत लिखें।'
            : 'Please describe your complaint in at least 10 characters.'
      );
      return;
    }
    setSubmitting(true);
    try {
      const res = await analyzeIntake({
        text: complaintText.trim(),
        language: lang,
        photo_url: fileAnonymously ? null : photoPreview,
      });
      setDraft({
        complaint_text: res?.description || complaintText.trim(),
        category_id: res?.category_id || '',
        category: selectedCategory || res?.category_name_suggestion || 'Civic Issue',
        taluka: res?.broad_location_taluka || taluka || 'Nanded',
        locality: res?.broad_location_locality || locality || '',
        sensitive_flag: Boolean(res?.sensitive_flag),
        identity_hiding_flag: Boolean(res?.identity_hiding_flag),
      });
      if (!fileAnonymously && !res?.sensitive_flag && res?.vision_category_hint) {
        setVisionHint(res.vision_category_hint);
      }
      setStep(2);
    } catch {
      setDraft({
        complaint_text: complaintText.trim(),
        category_id: '',
        category: selectedCategory || 'Other',
        taluka: taluka || 'Nanded',
        locality: locality || '',
        sensitive_flag: false,
        identity_hiding_flag: false,
      });
      setStep(2);
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    if (nav !== 'lodge' || step !== 2 || !draft || isGuest) {
      setSimilarOpenMatch(null);
      setSpotChoice(null);
      return;
    }
    const talukaNow = (draft.taluka || '').trim();
    const catMatch = categories.find(
      (c) =>
        (draft.category_id && c.category_id === draft.category_id) ||
        (selectedCategory && c.category?.toLowerCase() === selectedCategory.toLowerCase())
    );
    const catIdNow = catMatch?.category_id || draft.category_id || '';
    const catNameNow = selectedCategory || draft.category || '';
    if (!talukaNow || (!catIdNow && !catNameNow)) {
      setSimilarOpenMatch(null);
      return;
    }
    let cancelled = false;
    precheckSimilarOpenComplaint({
      category_id: catIdNow || undefined,
      category: catNameNow || undefined,
      broad_location_taluka: talukaNow,
      identity_hiding: fileAnonymously,
      sensitive: Boolean(draft.sensitive_flag || draft.identity_hiding_flag),
    })
      .then((res) => {
        if (cancelled) return;
        const m = res?.has_similar_open ? res.match : null;
        setSimilarOpenMatch(m);
        if (!m) setSpotChoice(null);
      })
      .catch(() => {
        if (cancelled) return;
        setSimilarOpenMatch(null);
      });
    return () => { cancelled = true; };
  }, [nav, step, draft?.category_id, draft?.category, draft?.taluka, draft?.sensitive_flag, draft?.identity_hiding_flag, selectedCategory, fileAnonymously, isGuest, categories]);

  const handleSubmitFinal = async () => {
    if (submitting || !draft) return;
    setFormError('');
    if (!draft.taluka?.trim()) {
      setFormError(
        lang === 'mr' ? 'कृपया तालुका टाका.' : lang === 'hi' ? 'कृपया तालुका दर्ज करें।' : 'Please enter your taluka.'
      );
      return;
    }
    const hideMedia = fileAnonymously || draft.sensitive_flag || draft.identity_hiding_flag;
    if (spotChoice === 'different') {
      const locVal = (draft.locality || '').trim();
      const hasLandmark = Boolean(locVal && locVal.toLowerCase() !== 'district area');
      const hasGps = Boolean(!hideMedia && gpsCoords);
      if (!hasLandmark && !hasGps) {
        setFormError(h.diffSpotNeedLocErr);
        return;
      }
    }
    setSubmitting(true);
    try {
      const catMatch = categories.find(
        (c) =>
          (draft.category_id && c.category_id === draft.category_id) ||
          (selectedCategory && c.category?.toLowerCase() === selectedCategory.toLowerCase())
      );
      const submitPayload = {
        complaint_text: draft.complaint_text,
        original_text: complaintText.trim(),
        category_id: catMatch?.category_id || draft.category_id || undefined,
        broad_location_taluka: draft.taluka.trim(),
        broad_location_locality: draft.locality?.trim() || 'District Area',
        citizen_name: fileAnonymously ? 'Anonymous' : (citizenNameInput.trim() || currentUser?.name || 'Citizen'),
        citizen_contact: fileAnonymously ? '' : (citizenPhoneInput.trim() || currentUser?.phone || ''),
        identity_hiding: fileAnonymously,
        sms_whatsapp_opt_in: smsWhatsappOptIn,
        photo_url: photoPreview,
        gps_latitude: hideMedia || !gpsCoords ? null : gpsCoords.lat,
        gps_longitude: hideMedia || !gpsCoords ? null : gpsCoords.lng,
        gps_address: hideMedia ? '' : gpsAddress,
        answers_json: Object.keys(draftAnswers).length > 0 ? draftAnswers : undefined,
        different_spot: spotChoice === 'different',
      };
      const idemKey = makeIdempotencyKey();
      if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        enqueueOfflineSubmission(submitPayload, idemKey);
        const packet = buildOfflineSmsPacket(submitPayload, idemKey);
        setOfflineSmsInfo({
          packet,
          uri: buildOfflineSmsUri(smsGatewayNumber, packet),
          idemKey,
        });
        clearDraft('citizen_lodge');
        setNotice(
          lang === 'mr'
            ? 'ऑफलाइन सेव्ह केले. तुम्ही खालील SMS बटणाने त्वरित पाठवू शकता किंवा नेटवर्क येताच आपोआप सिंक होईल.'
            : lang === 'hi'
              ? 'ऑफ़लाइन सहेजा गया। आप नीचे दिए SMS बटन से तुरंत भेज सकते हैं या नेटवर्क आने पर अपने-आप सिंक होगा।'
              : 'Saved offline. Send immediately via Offline SMS below, or wait for auto-sync when online.'
        );
        return;
      }
      const created = await submitGrievance(submitPayload, idemKey);
      setOfflineSmsInfo(null);
      clearDraft('citizen_lodge');
      setComplaintText('');
      setSelectedCategory('');
      setLocality('');
      setPhotoPreview(null);
      setGpsCoords(null);
      setGpsAddress('');
      setDraft(null);
      setDraftAnswers({});
      setPolicyMeta(null);
      setVisionHint(null);
      setSimilarOpenMatch(null);
      setSpotChoice(null);
      setSubmittedTicket(created);
      setStep(3);
      setNotice(`${created.grievance_id} · ${h.submittedTitle}`);
      speakConfirmation(`${h.submittedTitle}. ${created.grievance_id}`);
      if (onTicketSubmitted) onTicketSubmitted(created);
      await refreshTickets();
    } catch (err) {
      if (/offline|unable to reach the server|failed to fetch|network/i.test(String(err?.message || ''))) {
        const hideMedia = fileAnonymously || draft.sensitive_flag || draft.identity_hiding_flag;
        const offlinePayload = {
          complaint_text: draft.complaint_text,
          original_text: complaintText.trim(),
          category_id: draft.category_id || undefined,
          broad_location_taluka: draft.taluka.trim(),
          broad_location_locality: draft.locality?.trim() || 'District Area',
          citizen_name: fileAnonymously ? 'Anonymous' : (citizenNameInput.trim() || currentUser?.name || 'Citizen'),
          citizen_contact: fileAnonymously ? '' : (citizenPhoneInput.trim() || currentUser?.phone || ''),
          identity_hiding: fileAnonymously,
          sms_whatsapp_opt_in: smsWhatsappOptIn,
          photo_url: photoPreview,
          gps_latitude: hideMedia || !gpsCoords ? null : gpsCoords.lat,
          gps_longitude: hideMedia || !gpsCoords ? null : gpsCoords.lng,
          gps_address: hideMedia ? '' : gpsAddress,
        };
        const offlineIdem = makeIdempotencyKey();
        enqueueOfflineSubmission(offlinePayload, offlineIdem);
        const packet = buildOfflineSmsPacket(offlinePayload, offlineIdem);
        setOfflineSmsInfo({
          packet,
          uri: buildOfflineSmsUri(smsGatewayNumber, packet),
          idemKey: offlineIdem,
        });
        setNotice(
          lang === 'mr'
            ? 'ऑफलाइन सेव्ह केले. तुम्ही खालील SMS बटणाने त्वरित पाठवू शकता किंवा नेटवर्क येताच आपोआप सिंक होईल.'
            : lang === 'hi'
              ? 'ऑफ़लाइन सहेजा गया। आप नीचे दिए SMS बटन से तुरंत भेज सकते हैं या नेटवर्क आने पर अपने-आप सिंक होगा।'
              : 'Saved offline. Send immediately via Offline SMS below, or wait for auto-sync when online.'
        );
      } else {
        setFormError(err?.message || 'Unable to submit complaint.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleAnswerInfoRequest = async (req, action) => {
    if (!trackedTicket) return;
    setInfoSavingId(req.id);
    setTrackError('');
    try {
      const payload = { action };
      if (action === 'ANSWER') {
        if (req.type === 'PHOTO') {
          if (!infoPhotoAns[req.id]) {
            setTrackError('Please attach a photo or PDF (< 6 MB).');
            setInfoSavingId(null);
            return;
          }
          payload.photo_url = infoPhotoAns[req.id];
        } else if (req.type === 'GPS') {
          if (!infoGpsAns[req.id]) {
            setTrackError('Please tag your live GPS location.');
            setInfoSavingId(null);
            return;
          }
          payload.gps_latitude = infoGpsAns[req.id].lat;
          payload.gps_longitude = infoGpsAns[req.id].lng;
          payload.gps_address = infoGpsAns[req.id].address || '';
        } else {
          const val = (infoTextAns[req.id] || '').trim();
          if (!val) {
            setTrackError('Please enter your response details.');
            setInfoSavingId(null);
            return;
          }
          payload.answer_text = val;
        }
      }
      await respondToInfoRequest(trackedTicket.grievance_id, req.id, payload);
      await openTrackFor(trackedTicket.grievance_id);
      await refreshTickets();
    } catch (err) {
      setTrackError(err?.message || 'Unable to save response.');
    } finally {
      setInfoSavingId(null);
    }
  };

  const handleSaveCitizenEdit = async (e) => {
    e.preventDefault();
    if (!trackedTicket || editSaving) return;
    setEditSaving(true);
    setTrackError('');
    try {
      if (trackedTicket.status === 'Flagged - Spam Review') {
        await resubmitFlaggedGrievance(trackedTicket.grievance_id, {
          complaint_text: editText.trim(),
          broad_location_taluka: editTaluka.trim() || undefined,
          broad_location_locality: editLocality.trim() || undefined,
        });
      } else {
        await editCitizenGrievance(trackedTicket.grievance_id, {
          complaint_text: editText.trim(),
          broad_location_taluka: editTaluka.trim() || undefined,
          broad_location_locality: editLocality.trim() || undefined,
        });
      }
      setEditingReport(false);
      await openTrackFor(trackedTicket.grievance_id);
      await refreshTickets();
    } catch (err) {
      setTrackError(err?.message || 'Unable to save complaint updates.');
    } finally {
      setEditSaving(false);
    }
  };

  const openLodgeWithCategory = (catId) => {
    setSelectedCategory(catId || '');
    setComplaintText('');
    setLocality('');
    setPhotoPreview(null);
    setGpsCoords(null);
    setGpsAddress('');
    setDraft(null);
    setDraftAnswers({});
    setPolicyMeta(null);
    setSimilarOpenMatch(null);
    setSpotChoice(null);
    setFormError('');
    setSubmittedTicket(null);
    setVisionHint(null);
    setStep(1);
    setLodgeMode('form');
    setNotice('');
    setNav('lodge');
  };

  const renderContent = () => {
    if (nav === 'home') {
      const recent = tickets.slice(0, 5);
      const latest = recent[0];
      return (
        <div>
          {/* 1. Officer-matched Hero band */}
          <section className="bg-white border-b border-[#DCE3E3]">
            <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8 sm:py-10 flex flex-col md:flex-row items-center justify-between gap-8">
              <div className="max-w-xl space-y-3 border-l-4 border-[#F4C542] pl-4">
                <Greeting
                  name={firstName}
                  headingClassName="text-2xl sm:text-3xl font-bold text-[#073B3E]"
                  metaClassName="text-xs text-[#556466] mt-0.5"
                />
                <p className="text-base text-[#1A1A1A]">
                  {h.subtitle}
                </p>
                <div className="flex flex-wrap items-center gap-3 pt-2">
                  {!isGuest && (
                    <button
                      type="button"
                      onClick={() => openLodgeWithCategory('')}
                      className="min-h-[52px] px-7 py-3 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold text-base cursor-pointer transition-colors duration-150 shadow-sm"
                    >
                      {h.lodgeBtn}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setNav('track')}
                    className={`min-h-[44px] px-5 py-2.5 rounded-sm font-bold text-sm cursor-pointer transition-colors duration-150 ${
                      isGuest
                        ? 'bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E]'
                        : 'bg-white border border-[#073B3E] text-[#073B3E] hover:bg-[#073B3E] hover:text-white'
                    }`}
                  >
                    {h.trackBtn}
                  </button>
                </div>
              </div>
              <div className="hidden md:block flex-shrink-0">
                <img
                  src="/brand/nmc-building.jpg"
                  alt="Nanded Waghala City Municipal Corporation building"
                  className="w-[340px] h-[200px] object-contain bg-[#073B3E] rounded-sm border-2 border-[#E8C15A]/70 shadow-sm"
                />
              </div>
            </div>
          </section>

          <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8 space-y-10">
            {notice && (
              <div role="status" className="p-3.5 bg-[#F0F7F4] border border-[#B7D7C8] border-l-4 border-l-[#13805C] text-[#14533D] text-sm font-semibold rounded-sm">
                {notice}
              </div>
            )}

            {/* 2. Conditional "Action needed" band (confirm fix OR officer info reply) */}
            {actionNeededItem && (
              <section className="bg-[#FFFBEB] border border-[#DCE3E3] border-l-4 border-l-[#E8C15A] rounded-sm px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="space-y-1 min-w-0">
                  <p className="text-sm font-semibold text-[#1A1A1A]">
                    {actionNeededItem.type === 'confirm'
                      ? `${h.confirmPrompt} ${actionNeededItem.ticket.grievance_id}`
                      : `${h.replyPrompt} ${actionNeededItem.ticket.grievance_id}`}
                  </p>
                  <p className="text-xs text-[#556466] truncate max-w-xl">
                    {actionNeededItem.ticket.ai_summary || actionNeededItem.ticket.english_translation || actionNeededItem.ticket.complaint_text}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {actionNeededItem.type === 'confirm' ? (
                    <>
                      <button
                        type="button"
                        onClick={() => openTrackFor(actionNeededItem.ticket.grievance_id)}
                        className="min-h-[44px] px-4 py-2 rounded-sm bg-white border border-[#073B3E] text-[#073B3E] hover:bg-[#F4F7F7] text-sm font-semibold cursor-pointer"
                      >
                        {h.viewDetails}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleConfirmFix(actionNeededItem.ticket, true)}
                        className="min-h-[44px] px-4 py-2 rounded-sm bg-[#166534] text-white text-sm font-semibold cursor-pointer"
                      >
                        {h.yesFixed}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setShowDisputeBox(true);
                          openTrackFor(actionNeededItem.ticket.grievance_id);
                        }}
                        className="min-h-[44px] px-4 py-2 rounded-sm bg-white border border-[#991b1b] text-[#991b1b] text-sm font-semibold cursor-pointer"
                      >
                        {h.noNotFixed}
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => openTrackFor(actionNeededItem.ticket.grievance_id)}
                      className="min-h-[44px] px-4 py-2 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold cursor-pointer"
                    >
                      {h.reply}
                    </button>
                  )}
                </div>
              </section>
            )}

            {/* Officer Updates & Notifications */}
            {!isGuest && notifications.length > 0 && (
              <section className="border border-slate-300 bg-white rounded-[4px] p-4 space-y-2">
                <h2 className="text-sm font-bold text-[#05333A] flex items-center gap-2">
                  <Bell size={16} aria-hidden="true" />
                  <span>{h.updatesTitle} ({notifications.length})</span>
                </h2>
                <div className="divide-y divide-slate-200">
                  {notifications.slice(0, 3).map((n) => (
                    <div key={n.id} className="py-2 flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm">
                      <div>
                        <span className="font-mono font-bold text-[#05333A] mr-2">{n.grievance_id}</span>
                        <span>{n.message}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => openTrackFor(n.grievance_id)}
                        className="text-[#05333A] font-bold underline cursor-pointer"
                      >
                        {h.view}
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* 3. Category Tiles */}
            <section>
              <div className="flex items-center gap-3 mb-4">
                <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                <h2 className="text-xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {h.whatReport}
                </h2>
              </div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {tiles.map((tile) => {
                  const Icon = TILE_ICONS[tile.id] || MoreHorizontal;
                  return (
                    <button
                      key={tile.id}
                      type="button"
                      onClick={() => openLodgeWithCategory(tile.id)}
                      className="group min-h-[120px] p-4 bg-white border border-[#DCE3E3] hover:border-[#E8C15A] focus-visible:border-[#E8C15A] rounded-sm text-left flex flex-col gap-2 cursor-pointer transition-colors duration-150"
                    >
                      <span className="w-10 h-10 rounded-sm bg-[#F2F6F6] border border-[#DCE3E3] flex items-center justify-center text-[#073B3E] group-hover:bg-[#E8C15A] group-hover:text-[#073B3E] transition-colors">
                        <Icon className="w-5 h-5" aria-hidden="true" />
                      </span>
                      <span className="text-base font-bold text-[#073B3E]">{tile.label}</span>
                      <span className="text-xs text-[#556466] leading-snug">{tile.desc}</span>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* 4. My recent complaints */}
            {!isGuest && (
              <section>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-3">
                    <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                    <h2 className="text-xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                      {h.recentTitle}
                    </h2>
                  </div>
                  {tickets.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setNav('mine')}
                      className="text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
                    >
                      {h.viewAll} ({tickets.length})
                    </button>
                  )}
                </div>

                {loading ? (
                  <div className="h-24 bg-[#F2F6F6] rounded-sm animate-pulse" />
                ) : recent.length === 0 ? (
                  <p className="text-sm text-[#556466] bg-white border border-[#DCE3E3] rounded-sm p-4">
                    {h.noTickets}
                  </p>
                ) : (
                  <>
                    <div className="hidden md:block overflow-x-auto border border-[#DCE3E3] rounded-sm bg-white">
                      <table className="w-full text-left border-collapse text-sm">
                        <thead className="bg-[#F2F6F6] border-b border-[#DCE3E3] text-[#073B3E] text-xs uppercase tracking-wider">
                          <tr>
                            <th className="py-3 px-4 font-bold">{h.colNum}</th>
                            <th className="py-3 px-4 font-bold">{h.colSubj}</th>
                            <th className="py-3 px-4 font-bold">{h.colDept}</th>
                            <th className="py-3 px-4 font-bold">{h.colExp}</th>
                            <th className="py-3 px-4 font-bold">{h.colStatus}</th>
                            <th className="py-3 px-4 font-bold text-right">{h.colAction}</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#E6ECEC]">
                          {recent.map((item) => {
                            const dueDate = getFormattedDueDate(item);
                            return (
                              <tr key={item.grievance_id} className="hover:bg-[#F8FAFA]">
                                <td className="py-3 px-4 font-mono font-bold text-[#073B3E]">{item.grievance_id}</td>
                                <td className="py-3 px-4 max-w-xs truncate">{item.original_text || item.complaint_text || item.ai_summary}</td>
                                <td className="py-3 px-4">{getDepartmentName(item, deptList, h.pending)}</td>
                                <td className={`py-3 px-4 tabular-nums ${getDeadlineColorClass(item)}`}>
                                  <div>{getDeadlinePhrase(item, lang)}</div>
                                  {dueDate && <div className="text-[11px] font-mono font-normal text-[#556466]">{dueDate}</div>}
                                </td>
                                <td className={`py-3 px-4 ${getStatusColorClass(item.status)}`}>{getPlainStatusLabel(item.status, lang)}</td>
                                <td className="py-3 px-4 text-right">
                                  <button
                                    type="button"
                                    onClick={() => openTrackFor(item.grievance_id)}
                                    className="px-3.5 py-1.5 rounded-sm bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-bold cursor-pointer transition"
                                  >
                                    {h.view}
                                  </button>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {latest && (
                      <div className="mt-4 p-4 bg-white border border-[#DCE3E3] rounded-sm space-y-3">
                        <div className="text-sm font-semibold text-[#073B3E]">
                          {h.latestProgress} <span className="font-mono">{latest.grievance_id}</span>
                        </div>
                        <ProgressSteps activeIndex={getProgressStepIndex(latest)} />
                      </div>
                    )}

                    <div className="md:hidden space-y-3">
                      {recent.map((item) => {
                        const dueDate = getFormattedDueDate(item);
                        return (
                          <div key={item.grievance_id} className="p-4 border border-[#DCE3E3] rounded-sm space-y-2 bg-white">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-sm font-bold text-[#073B3E]">{item.grievance_id}</span>
                              <span className={`text-xs ${getStatusColorClass(item.status)}`}>{getPlainStatusLabel(item.status, lang)}</span>
                            </div>
                            <p className="text-sm text-[#1A1A1A] line-clamp-2">{item.ai_summary || item.complaint_text}</p>
                            <div className="text-xs text-[#556466]">
                              {h.deptLabel}: <strong className="text-[#1A1A1A]">{getDepartmentName(item, deptList, h.pending)}</strong>
                            </div>
                            <div className="text-xs text-[#556466]">
                              {h.expectedBy} <span className={getDeadlineColorClass(item)}>{getDeadlinePhrase(item, lang)}</span>
                              {dueDate && <span className="ml-1.5 font-mono text-[11px]">({dueDate})</span>}
                            </div>
                            <ProgressSteps activeIndex={getProgressStepIndex(item)} />
                            <button
                              type="button"
                              onClick={() => openTrackFor(item.grievance_id)}
                              className="min-h-[40px] px-4 py-1.5 rounded-sm bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-bold cursor-pointer transition"
                            >
                              {h.view}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </section>
            )}

            {/* 5. How it works + Help/Helpline strip */}
            <section className="border-t border-[#DCE3E3] pt-8 space-y-6">
              <div className="flex items-center gap-3">
                <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                <h2 className="text-xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {h.howWorksTitle}
                </h2>
              </div>
              <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
                {h.steps.map(([title, desc], idx) => (
                  <li key={idx} className="bg-white border border-[#DCE3E3] border-l-4 border-l-[#073B3E] p-4 rounded-sm space-y-1">
                    <div className="inline-block px-2 py-0.5 rounded-sm bg-[#E8C15A] text-[#073B3E] text-xs font-bold">{h.stepWord} {idx + 1}</div>
                    <div className="font-bold text-[#073B3E]">{title}</div>
                    <p className="text-[#556466]">{desc}</p>
                  </li>
                ))}
              </ol>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-4 border-t border-[#DCE3E3]">
                <div className="p-4 bg-white border border-[#DCE3E3] rounded-sm flex items-center justify-between gap-3">
                  <div>
                    <div className="font-bold text-[#073B3E]">{h.needHelpTitle}</div>
                    <p className="text-xs text-[#556466]">{h.needHelpSub}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setNav('help')}
                    className="min-h-[44px] px-4 py-2 bg-[#073B3E] hover:bg-[#052a2c] text-white rounded-sm text-sm font-bold cursor-pointer"
                  >
                    {h.helpFaqBtn}
                  </button>
                </div>
                <div className="p-4 bg-[#FFFBEB] border border-[#E8C15A] rounded-sm">
                  <div className="font-bold text-[#073B3E]">{h.helplineTitle}</div>
                  <p className="text-xs text-[#556466] mt-0.5">{h.helplineSub}</p>
                </div>
              </div>
            </section>
          </div>
        </div>
      );
    }

    if (nav === 'lodge') {
      return (
        <div className={`max-w-[1200px] mx-auto px-4 sm:px-6 ${lodgeMode === 'chat' ? 'pt-8 pb-2' : 'py-8'} space-y-6`}>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#DCE3E3] pb-4">
            <div className="flex items-center gap-3">
              <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
              <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {h.lodgeTitle}
              </h1>
            </div>
            <div className="inline-flex border border-[#DCE3E3] rounded-sm overflow-hidden" role="group" aria-label="Filing mode">
              <button
                type="button"
                onClick={() => setLodgeMode('chat')}
                className={`min-h-[44px] px-4 py-2 text-sm font-bold cursor-pointer ${
                  lodgeMode === 'chat' ? 'bg-[#E8C15A] text-[#073B3E]' : 'bg-white text-[#073B3E] hover:bg-[#F4F7F7]'
                }`}
              >
                {h.speakChat}
              </button>
              <button
                type="button"
                onClick={() => setLodgeMode('form')}
                className={`min-h-[44px] px-4 py-2 text-sm font-bold cursor-pointer border-l border-[#DCE3E3] ${
                  lodgeMode === 'form' ? 'bg-[#E8C15A] text-[#073B3E]' : 'bg-white text-[#073B3E] hover:bg-[#F4F7F7]'
                }`}
              >
                {h.fillForm}
              </button>
            </div>
          </div>

          {lodgeMode === 'chat' ? null : (
            <div className="max-w-3xl bg-white border border-slate-200 rounded-sm shadow-sm p-5 sm:p-8 space-y-6">
              {/* Connected 3-step progress stepper */}
              <ol className="flex items-center justify-between gap-2 pb-4 border-b border-slate-200">
                {h.stepLabels.map((label, idx) => {
                  const n = idx + 1;
                  return (
                    <React.Fragment key={n}>
                      <li className="flex items-center gap-2">
                        <span
                          className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold border-2 flex-shrink-0 ${
                            step > n
                              ? 'bg-emerald-700 border-emerald-700 text-white'
                              : step === n
                                ? 'bg-[#05333A] border-[#05333A] text-white'
                                : 'bg-white border-slate-300 text-slate-600'
                          }`}
                        >
                          {n}
                        </span>
                        <span
                          className={`text-xs sm:text-sm font-semibold ${
                            step > n ? 'text-emerald-800' : step === n ? 'text-[#05333A]' : 'text-slate-500'
                          }`}
                        >
                          {label}
                        </span>
                      </li>
                      {idx < 2 && (
                        <div className={`h-1 flex-1 rounded-full ${step > n ? 'bg-emerald-700' : 'bg-slate-200'}`} />
                      )}
                    </React.Fragment>
                  );
                })}
              </ol>

              {formError && (
                <div role="alert" className="p-3 bg-[var(--ux4g-bg-warning-soft,#fffbeb)] border border-[var(--ux4g-text-error-default,#991b1b)] text-[var(--ux4g-text-error-default,#991b1b)] text-sm font-semibold rounded-[4px]">
                  {formError}
                </div>
              )}

              {step === 1 && (
                <form onSubmit={handlePrepareDraft} className="space-y-4">
                  {/* Spoken Voice Confirmation + Volume */}
                  <div className="p-3 bg-[#F4F7F7] border border-slate-200 rounded-sm flex flex-wrap items-center justify-between gap-3 text-xs">
                    <label className="inline-flex items-center gap-2 font-semibold text-[#05333A] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={voiceConfirmEnabled}
                        onChange={(e) => setVoiceConfirmEnabled(e.target.checked)}
                        className="w-4 h-4 accent-[#05333A]"
                      />
                      <span>{h.voiceConfirmToggle}</span>
                    </label>
                    <label className="inline-flex items-center gap-2 text-slate-700 font-medium">
                      <span>{h.volumeLabel}</span>
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={voiceVolume}
                        onChange={(e) => setVoiceVolume(Number(e.target.value))}
                        className="w-24 accent-[#05333A]"
                      />
                      <span className="font-mono font-bold text-[#05333A]">{voiceVolume}%</span>
                    </label>
                  </div>

                  <div>
                    <label htmlFor="u2-cat" className="block text-sm font-bold text-[#1A1A1A] mb-1">{h.catLabel}</label>
                    <select
                      id="u2-cat"
                      value={selectedCategory}
                      onChange={(e) => setSelectedCategory(e.target.value)}
                      className="w-full min-h-[44px] px-3 py-2 border border-slate-300 rounded-sm bg-white text-sm"
                    >
                      <option value="">{h.catOpt}</option>
                      {tiles.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                    </select>
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label htmlFor="u2-desc" className="block text-sm font-bold text-[#1A1A1A]">
                        {h.descLabel} <span className="text-xs font-medium text-slate-500 ml-1">({lang === 'mr' ? 'मराठी' : lang === 'hi' ? 'हिंदी' : 'English'})</span>
                      </label>
                      <button
                        type="button"
                        onClick={startVoice}
                        className="min-h-[40px] px-3 py-1.5 border border-[#05333A] text-[#05333A] hover:bg-[#05333A] hover:text-white rounded-sm text-sm font-semibold inline-flex items-center gap-1.5 cursor-pointer transition"
                      >
                        {listening ? <Square className="w-4 h-4 fill-current text-[#991b1b]" aria-hidden="true" /> : <Mic className="w-4 h-4" aria-hidden="true" />}
                        <span>{cleaningVoice ? h.cleaningVoice : listening ? h.stopVoice : h.speak}</span>
                      </button>
                    </div>
                    <textarea
                      id="u2-desc"
                      rows={4}
                      value={complaintText}
                      onChange={(e) => setComplaintText(e.target.value)}
                      placeholder={h.descPh}
                      className="w-full p-3 border border-slate-300 rounded-sm text-base bg-white"
                    />
                    <p className="text-xs text-slate-600 mt-1">{h.descHint}</p>
                    {micNote && <p className="text-xs text-amber-800 font-semibold mt-1">{micNote}</p>}
                  </div>

                  {/* Quick Topic Presets */}
                  <div>
                    <span className="block text-xs font-bold uppercase tracking-wider text-slate-600 mb-2">{h.presetsLabel}</span>
                    <div className="flex flex-wrap gap-2">
                      {quickPresets.map(([catId, label, sample]) => (
                        <button
                          key={label}
                          type="button"
                          onClick={() => { setSelectedCategory(catId); setComplaintText(sample); }}
                          className="px-3 py-1.5 rounded-sm border border-slate-300 bg-white hover:border-[#05333A] hover:bg-[#F4F7F7] text-xs font-semibold text-[#05333A] cursor-pointer"
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Citizen Name & Phone */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label htmlFor="u2-name" className="block text-xs font-bold text-[#1A1A1A] mb-1">{h.nameLabel}</label>
                      <input
                        id="u2-name"
                        type="text"
                        value={citizenNameInput}
                        disabled={fileAnonymously}
                        onChange={(e) => setCitizenNameInput(e.target.value)}
                        placeholder={h.namePh}
                        className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm bg-white disabled:opacity-50"
                      />
                    </div>
                    <div>
                      <label htmlFor="u2-phone" className="block text-xs font-bold text-[#1A1A1A] mb-1">{h.phoneLabel}</label>
                      <input
                        id="u2-phone"
                        type="tel"
                        value={citizenPhoneInput}
                        disabled={fileAnonymously}
                        onChange={(e) => setCitizenPhoneInput(e.target.value)}
                        placeholder={h.phonePh}
                        className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm bg-white disabled:opacity-50"
                      />
                    </div>
                  </div>

                  {/* File Anonymously + SMS/WhatsApp Opt-In */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className="p-3 rounded-sm border border-slate-200 bg-[#F4F7F7] flex items-start gap-2.5 cursor-pointer text-xs">
                      <input
                        type="checkbox"
                        checked={fileAnonymously}
                        onChange={(e) => {
                          const checked = e.target.checked;
                          setFileAnonymously(checked);
                          if (checked) {
                            setPhotoPreview(null);
                            setGpsCoords(null);
                            setGpsAddress('');
                          }
                        }}
                        className="mt-0.5 w-4 h-4 accent-[#05333A]"
                      />
                      <span>
                        <strong className="block text-[#05333A]">{h.anonTitle}</strong>
                        <span className="text-slate-600">{h.anonDesc}</span>
                      </span>
                    </label>
                    <label className="p-3 rounded-sm border border-slate-200 bg-[#F4F7F7] flex items-start gap-2.5 cursor-pointer text-xs">
                      <input
                        type="checkbox"
                        checked={smsWhatsappOptIn}
                        onChange={(e) => setSmsWhatsappOptIn(e.target.checked)}
                        className="mt-0.5 w-4 h-4 accent-[#05333A]"
                      />
                      <span>
                        <strong className="block text-[#05333A]">{h.smsTitle}</strong>
                        <span className="text-slate-600">{h.smsDesc}</span>
                      </span>
                    </label>
                  </div>

                  {/* Photo / PDF attachment (< 6 MB) with Preview & Remove */}
                  <div className="p-3 rounded-sm border border-slate-200 bg-white space-y-2">
                    <p className="text-xs text-[#05333A] font-semibold">
                      {fileAnonymously
                        ? (lang === 'mr'
                            ? 'पुरावा जोडता येतो — ओळख सुरक्षित ठेवण्यासाठी EXIF व GPS माहिती आपोआप काढली जाते.'
                            : lang === 'hi'
                              ? 'सबूत जोड़ा जा सकता है — पहचान सुरक्षित रखने के लिए EXIF और GPS डेटा अपने-आप हटाया जाता है।'
                              : 'Evidence allowed — EXIF & GPS metadata are automatically stripped to protect your identity.')
                        : h.evidenceHint}
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={() => {
                          setFormError('');
                          setAiScannerOpen(true);
                        }}
                        className="min-h-[40px] inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm border border-[#05333A] bg-[#05333A] hover:bg-[#074852] text-xs font-bold text-[#E8C15A] cursor-pointer shadow-sm"
                      >
                        <Scan className="w-4 h-4" aria-hidden="true" />
                        <span>
                          {lang === 'mr'
                            ? 'AI कॅमेरा / व्हिडिओ स्कॅन'
                            : lang === 'hi'
                              ? 'AI कैमरा / वीडियो स्कैन'
                              : 'AI Camera / Video Scan'}
                        </span>
                      </button>
                      <label className="min-h-[40px] inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm border border-slate-300 bg-[#F4F7F7] hover:bg-slate-200 text-xs font-bold text-[#05333A] cursor-pointer">
                        <Camera className="w-4 h-4" aria-hidden="true" />
                        <span>{photoPreview ? h.photoChange : h.photoBtn}</span>
                        <input
                          type="file"
                          accept="image/*,.pdf"
                          className="hidden"
                          onChange={(e) => {
                            setFormError('');
                            readFileAsDataUrl(e.target.files?.[0], (val) => setPhotoPreview(val), setFormError);
                          }}
                        />
                      </label>
                      {photoPreview && (
                        <div className="flex items-center gap-2">
                          {photoPreview.startsWith('data:application/pdf') ? (
                            <span className="text-xs font-bold text-[#05333A] inline-flex items-center gap-1">
                              <FileText className="w-4 h-4" /> {h.pdfAttached}
                            </span>
                          ) : (
                            <img src={photoPreview} alt="Complaint attachment" className="w-11 h-11 object-cover rounded border border-slate-300" />
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setPhotoPreview(null);
                              setAiVisionScan(null);
                            }}
                            className="min-h-[40px] px-2 text-xs font-bold text-[#991b1b] underline cursor-pointer"
                          >
                            {h.photoRemove}
                          </button>
                        </div>
                      )}
                    </div>
                    {aiVisionScan?.hazard_detected && (
                      <div className="mt-2 p-2.5 rounded border border-amber-300 bg-amber-50 text-xs text-slate-800 space-y-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-[#05333A]">
                            AI Vision: {aiVisionScan.hazard_title || 'Hazard Detected'}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                              aiVisionScan.overall_severity === 'CRITICAL'
                                ? 'bg-red-600 text-white'
                                : aiVisionScan.overall_severity === 'HIGH'
                                  ? 'bg-amber-500 text-slate-950'
                                  : 'bg-sky-600 text-white'
                            }`}
                          >
                            {aiVisionScan.overall_severity} · {aiVisionScan.severity_score}/100
                          </span>
                        </div>
                        {aiVisionScan.safety_warning && (
                          <p className="text-[11px] font-semibold text-red-800">
                            ⚠ {aiVisionScan.safety_warning}
                          </p>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                    <button
                      type="button"
                      onClick={() => setLodgeMode('chat')}
                      className="min-h-[44px] px-4 py-2 bg-[#073B3E] hover:bg-[#052a2c] text-white font-bold text-sm rounded-sm cursor-pointer"
                    >
                      {h.useVoiceChatInstead}
                    </button>
                    <button
                      type="submit"
                      disabled={submitting}
                      className="min-h-[44px] px-6 py-2.5 bg-[#E8C15A] hover:bg-[#dfb547] disabled:opacity-60 text-[#073B3E] font-bold text-sm rounded-sm cursor-pointer"
                    >
                      {submitting ? h.preparing : h.continueReview}
                    </button>
                  </div>
                </form>
              )}

              {step === 2 && draft && (
                <div className="space-y-4">
                  {similarOpenMatch && (
                    <div role="status" className="p-3.5 bg-[#FFFBEB] border border-[#E8C15A] border-l-4 border-l-[#92400e] rounded-[4px] space-y-2 text-xs">
                      <div className="font-bold text-[#1A1A1A]">
                        {h.similarOpenTitle}{' '}
                        <span className="font-mono text-[#073B3E] underline">{similarOpenMatch.grievance_id}</span>
                        {similarOpenMatch.department_name ? ` (${similarOpenMatch.department_name})` : ''}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => openTrackFor(similarOpenMatch.grievance_id)}
                          className="min-h-[38px] px-3 py-1.5 bg-[#073B3E] text-white font-bold rounded-sm cursor-pointer"
                        >
                          {h.sameSpotBtn} ({similarOpenMatch.grievance_id})
                        </button>
                        <button
                          type="button"
                          onClick={() => { setSpotChoice('different'); setFormError(''); }}
                          className={`min-h-[38px] px-3 py-1.5 border font-bold rounded-sm cursor-pointer ${
                            spotChoice === 'different'
                              ? 'bg-[#E8C15A] border-[#073B3E] text-[#073B3E]'
                              : 'bg-white border-slate-300 text-[#1A1A1A]'
                          }`}
                        >
                          {h.diffSpotBtn}
                        </button>
                      </div>
                      {spotChoice === 'different' && (
                        <p className="font-semibold text-[#073B3E]">
                          {(fileAnonymously || draft.sensitive_flag || draft.identity_hiding_flag || similarOpenMatch.sensitive)
                            ? h.diffSpotHiddenHint
                            : h.diffSpotHint}
                        </p>
                      )}
                    </div>
                  )}

                  {visionHint && (
                    <div className="p-3 bg-[#f0f5f5] border border-[#0a3a40] rounded-[4px] flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span>
                        <strong>{h.visionHintPrefix}</strong> {visionHint.category_name}
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setDraft({ ...draft, category_id: visionHint.category_id, category: visionHint.category_name });
                            setSelectedCategory(visionHint.category_name);
                            setVisionHint(null);
                          }}
                          className="min-h-[40px] px-3 py-1 bg-[#05333A] text-white font-bold rounded-[4px] cursor-pointer"
                        >
                          {h.visionConfirm}
                        </button>
                        <button
                          type="button"
                          onClick={() => setVisionHint(null)}
                          className="min-h-[40px] px-3 py-1 bg-white border border-slate-300 font-bold rounded-[4px] cursor-pointer"
                        >
                          {h.visionDismiss}
                        </button>
                      </div>
                    </div>
                  )}

                  <div>
                    <label htmlFor="u2-summary" className="block text-sm font-bold text-[var(--ux4g-text-neutral-primary)] mb-1">{h.summaryLabel}</label>
                    <textarea
                      id="u2-summary"
                      rows={4}
                      value={draft.complaint_text}
                      onChange={(e) => setDraft({ ...draft, complaint_text: e.target.value })}
                      className="w-full p-3 border border-[var(--ux4g-border-color-neutral-subtle)] rounded-[4px] text-base bg-white"
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label htmlFor="u2-taluka" className="block text-sm font-bold text-[var(--ux4g-text-neutral-primary)] mb-1">{h.talukaLabel}</label>
                      <input
                        id="u2-taluka"
                        type="text"
                        value={draft.taluka}
                        onChange={(e) => setDraft({ ...draft, taluka: e.target.value })}
                        className="w-full min-h-[44px] px-3 py-2 border border-[var(--ux4g-border-color-neutral-subtle)] rounded-[4px] bg-white"
                      />
                    </div>
                    <div>
                      <label htmlFor="u2-loc" className="block text-sm font-bold text-[var(--ux4g-text-neutral-primary)] mb-1">{h.localityLabel}</label>
                      <input
                        id="u2-loc"
                        type="text"
                        value={draft.locality}
                        onChange={(e) => setDraft({ ...draft, locality: e.target.value })}
                        className="w-full min-h-[44px] px-3 py-2 border border-[var(--ux4g-border-color-neutral-subtle)] rounded-[4px] bg-white"
                      />
                    </div>
                  </div>

                  {/* Active Policy Required Fields for Selected Category */}
                  {(() => {
                    const catObj = (policyMeta?.categories || []).find(
                      (c) => c.category_id === draft.category_id || c.category === draft.category
                    ) || (categories || []).find((c) => c.category_id === draft.category_id);
                    const reqFids = Array.isArray(catObj?.required_fields)
                      ? catObj.required_fields
                      : String(catObj?.required_fields || '').split('|').map((x) => x.trim()).filter(Boolean);
                    if (!reqFids.length) return null;
                    const fieldMap = Object.fromEntries((policyMeta?.fields || []).map((f) => [f.field_id, f]));
                    return (
                      <div className="p-3 bg-[#F4F7F7] border border-[#CBD5D7] rounded-[4px] space-y-3">
                        <div className="text-xs font-bold text-[#073B3E]">{h.policyFieldsTitle} ({policyMeta?.version_name || 'V1'})</div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          {reqFids.map((fid) => {
                            const fdef = fieldMap[fid] || { field_id: fid, prompt: fid, type: 'text', choices: [] };
                            const val = draftAnswers[fid];
                            return (
                              <div key={fid}>
                                <label className="block font-bold text-[#1A1A1A] mb-1">
                                  {fdef.prompt} {fdef.constraint ? <span className="text-slate-500 font-normal">({fdef.constraint})</span> : null}
                                </label>
                                {fdef.type === 'boolean' ? (
                                  <select
                                    value={val === true ? 'true' : val === false ? 'false' : ''}
                                    onChange={(e) => setDraftAnswers((p) => {
                                      const next = { ...p };
                                      if (e.target.value === '') delete next[fid];
                                      else next[fid] = e.target.value === 'true';
                                      return next;
                                    })}
                                    className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                                  >
                                    <option value="">{h.selectOpt}</option>
                                    <option value="true">{h.yesOpt}</option>
                                    <option value="false">{h.noOpt}</option>
                                  </select>
                                ) : fdef.type === 'enum' ? (
                                  <select
                                    value={val || ''}
                                    onChange={(e) => setDraftAnswers((p) => {
                                      const next = { ...p };
                                      if (!e.target.value) delete next[fid];
                                      else next[fid] = e.target.value;
                                      return next;
                                    })}
                                    className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                                  >
                                    <option value="">{h.selectOpt}</option>
                                    {(fdef.choices || String(fdef.constraint || '').split('|').filter(Boolean)).map((ch) => (
                                      <option key={ch} value={ch}>{ch}</option>
                                    ))}
                                  </select>
                                ) : fdef.type === 'integer' ? (
                                  <input
                                    type="number"
                                    value={val !== undefined && val !== null ? val : ''}
                                    onChange={(e) => setDraftAnswers((p) => {
                                      const next = { ...p };
                                      if (e.target.value === '') delete next[fid];
                                      else next[fid] = parseInt(e.target.value, 10);
                                      return next;
                                    })}
                                    className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                                  />
                                ) : (
                                  <input
                                    type="text"
                                    value={val || ''}
                                    onChange={(e) => setDraftAnswers((p) => ({ ...p, [fid]: e.target.value }))}
                                    className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                                  />
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })()}

                  {/* Live GPS Tag + Remove Location */}
                  {!(fileAnonymously || draft.sensitive_flag || draft.identity_hiding_flag) && (
                    <div className="p-3 bg-white border border-slate-300 rounded-[4px] flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={handleCaptureGps}
                        disabled={gpsLoading}
                        className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 bg-[#f0f5f5] border border-[#0a3a40] text-[#05333A] rounded-[4px] text-xs font-bold cursor-pointer"
                      >
                        <Navigation className="w-4 h-4" aria-hidden="true" />
                        <span>{gpsLoading ? h.gpsUpdating : h.gpsBtn}</span>
                      </button>
                      {gpsCoords && (
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-mono font-bold text-[#05333A]">
                            {h.gpsLabel} {gpsCoords.lat.toFixed(5)}, {gpsCoords.lng.toFixed(5)}
                          </span>
                          <button
                            type="button"
                            onClick={() => { setGpsCoords(null); setGpsAddress(''); }}
                            className="min-h-[40px] px-2 text-[#991b1b] font-bold underline cursor-pointer"
                          >
                            {h.gpsRemove}
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {(isOffline || offlineSmsInfo) && (() => {
                    const livePayload = {
                      complaint_text: draft.complaint_text,
                      original_text: complaintText.trim(),
                      category_id: draft.category_id || undefined,
                      broad_location_taluka: draft.taluka.trim(),
                      broad_location_locality: draft.locality?.trim() || 'District Area',
                      identity_hiding: fileAnonymously,
                      gps_latitude: fileAnonymously || !gpsCoords ? null : gpsCoords.lat,
                      gps_longitude: fileAnonymously || !gpsCoords ? null : gpsCoords.lng,
                    };
                    const activeSms = offlineSmsInfo || (() => {
                      const k = makeIdempotencyKey();
                      const pkt = buildOfflineSmsPacket(livePayload, k);
                      return { packet: pkt, uri: buildOfflineSmsUri(smsGatewayNumber, pkt), idemKey: k };
                    })();
                    return (
                      <div className="p-3.5 rounded-[4px] border border-amber-400 bg-amber-50 space-y-2 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-[#05333A] flex items-center gap-1.5">
                            <MessageSquare className="w-4 h-4 text-amber-700" />
                            {lang === 'mr'
                              ? 'इंटरनेट नाही? ऑफलाइन SMS द्वारे तक्रार पाठवा'
                              : lang === 'hi'
                                ? 'इंटरनेट नहीं है? ऑफ़लाइन SMS से शिकायत भेजें'
                                : 'No Internet? Send Complaint via Offline SMS'}
                          </span>
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white border border-amber-300 text-amber-900">
                            {activeSms.packet.length} chars · Photo omitted
                          </span>
                        </div>
                        <p className="text-slate-700">
                          {lang === 'mr'
                            ? 'सर्व माहिती (फोटो वगळून) एका SMS मध्ये पॅक केली आहे. नेटवर्क येताच ऑटो-सिंक झाल्यास दुहेरी तक्रार तयार होणार नाही.'
                            : lang === 'hi'
                              ? 'सभी विवरण (फ़ोटो छोड़कर) एक SMS में पैक हैं। नेटवर्क आने पर ऑटो-सिंक होने से डुप्लिकेट शिकायत नहीं बनेगी।'
                              : 'All details (except photo) are packed into a compact SMS. Auto-sync later will deduplicate automatically.'}
                        </p>
                        <div className="flex flex-wrap items-center gap-2">
                          <a
                            href={activeSms.uri}
                            className="min-h-[40px] px-3.5 py-2 rounded-sm bg-[#05333A] hover:bg-[#074852] text-[#E8C15A] font-bold inline-flex items-center gap-1.5"
                          >
                            <MessageSquare className="w-3.5 h-3.5" />
                            {lang === 'mr' ? 'SMS अॅप उघडा व पाठवा' : lang === 'hi' ? 'SMS ऐप खोलें व भेजें' : 'Open SMS App & Send'}
                          </a>
                          <button
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(activeSms.packet);
                              setNotice('Offline SMS packet copied to clipboard.');
                            }}
                            className="min-h-[40px] px-3 py-2 rounded-sm border border-slate-300 bg-white hover:bg-slate-100 text-[#05333A] font-bold inline-flex items-center gap-1.5 cursor-pointer"
                          >
                            <Copy className="w-3.5 h-3.5" /> Copy SMS Text
                          </button>
                        </div>
                      </div>
                    );
                  })()}

                  <AiPipelineVisualizer active={submitting} lang={lang} />

                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setStep(1)}
                      className="min-h-[44px] px-5 py-2 border border-[#DCE3E3] text-[#073B3E] bg-white hover:bg-[#F4F7F7] rounded-sm text-sm font-semibold cursor-pointer disabled:opacity-50"
                    >
                      {h.back}
                    </button>
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={handleSubmitFinal}
                      className="min-h-[44px] px-6 py-2 bg-[#E8C15A] hover:bg-[#dfb547] disabled:opacity-60 text-[#073B3E] font-bold text-sm rounded-sm cursor-pointer"
                    >
                      {submitting ? h.submitting : h.submitBtn}
                    </button>
                  </div>
                </div>
              )}

              {step === 3 && submittedTicket && (
                <div className="p-6 bg-[#f0f5f5] border border-[#166534] rounded-[4px] space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-xl font-bold text-[#166534]">
                      {submittedTicket.repeat_detected ? h.repeatTitle : h.submittedTitle}
                    </h2>
                    <span className="px-2.5 py-1 rounded bg-[#fffbeb] border border-amber-300 text-amber-900 font-bold text-xs">
                      {h.starsLabel} {'★'.repeat(submittedTicket.stars || 1)} ({submittedTicket.stars || 1}/5)
                    </span>
                  </div>
                  <p className="text-sm text-[#1A1A1A]">
                    <strong className="font-mono">{submittedTicket.grievance_id}</strong> · {h.expectedBy}{' '}
                    <strong>{submittedTicket.sla_due_date || getDeadlinePhrase(submittedTicket, lang)}</strong>
                  </p>
                  {(submittedTicket.incident_group_id || submittedTicket.suggested_incident_id) && (
                    <div className="p-3 bg-white border border-slate-300 rounded text-xs font-semibold text-[#05333A] flex items-center gap-2">
                      <Users size={15} aria-hidden="true" />
                      <span>
                        {h.groupNotice(
                          Number(submittedTicket.other_reporters_count || 0),
                          submittedTicket.incident_group_id || submittedTicket.suggested_incident_id
                        )}
                      </span>
                    </div>
                  )}
                  {submittedTicket.pipeline_timings?.measured && (
                    <AiPipelineVisualizer
                      active={false}
                      timings={submittedTicket.pipeline_timings}
                      lang={lang}
                    />
                  )}
                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard?.writeText(submittedTicket.grievance_id);
                        setCopiedId(true);
                        setTimeout(() => setCopiedId(false), 2000);
                      }}
                      className="min-h-[44px] px-4 py-2 bg-white border border-[#05333A] text-[#05333A] rounded-[4px] text-sm font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      {copiedId ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                      <span>{copiedId ? h.copied : h.copyNum}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadComplaintReceiptPdf(submittedTicket.grievance_id)}
                      className="min-h-[44px] px-4 py-2 bg-white border border-[#05333A] text-[#05333A] rounded-[4px] text-sm font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-4 h-4" />
                      <span>{h.dlReceipt}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => openTrackFor(submittedTicket.grievance_id)}
                      className="min-h-[44px] px-4 py-2 bg-[#05333A] text-white rounded-[4px] text-sm font-semibold cursor-pointer"
                    >
                      {h.trackThis}
                    </button>
                    <button
                      type="button"
                      onClick={() => openLodgeWithCategory('')}
                      className="min-h-[44px] px-4 py-2 bg-white border border-slate-300 text-[#1A1A1A] rounded-[4px] text-sm font-semibold cursor-pointer"
                    >
                      {h.lodgeAnother}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      );
    }

    if (nav === 'track') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8 space-y-6 transition-all duration-200">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-9 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <div className="space-y-0.5">
              <h1
                className="text-2xl sm:text-3xl font-bold text-[#073B3E]"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                {h.trackTitle}
              </h1>
              <p className="text-sm text-[#4A5B5E]">{h.trackSub}</p>
            </div>
          </div>
          {notice && (
            <div role="status" className="p-3.5 bg-[#F0F7F4] border border-[#B7D7C8] border-l-4 border-l-[#13805C] text-[#14533D] text-sm font-semibold rounded-sm transition-opacity duration-200">
              {notice}
            </div>
          )}
          <form
            onSubmit={(e) => { e.preventDefault(); openTrackFor(trackQuery.trim()); }}
            className="flex flex-col sm:flex-row gap-3 items-end p-5 bg-[#F4F7F7] border border-[#D6DFDF] rounded-sm transition-shadow hover:shadow-sm"
          >
            <div className="flex-1 w-full">
              <label htmlFor="u2-track-id" className="block text-sm font-bold text-[#05333A] mb-1.5">{h.complaintNo}</label>
              <input
                id="u2-track-id"
                type="text"
                value={trackQuery}
                onChange={(e) => setTrackQuery(e.target.value)}
                placeholder={lang === 'mr' ? 'उदा. GRV-LIVE-0006' : lang === 'hi' ? 'जैसे: GRV-LIVE-0006' : 'e.g. GRV-LIVE-0006'}
                className="w-full min-h-[44px] px-3.5 py-2 border border-[#CBD5D7] rounded-sm bg-white font-mono text-sm focus:outline-none focus:border-[#05333A] focus:ring-1 focus:ring-[#05333A] transition-colors"
              />
            </div>
            {isGuest && (
              <div className="w-full sm:w-48">
                <label htmlFor="u2-last4" className="block text-sm font-bold text-[#05333A] mb-1.5">{h.last4Label}</label>
                <input
                  id="u2-last4"
                  type="text"
                  maxLength={4}
                  value={trackPhoneLast4}
                  onChange={(e) => setTrackPhoneLast4(e.target.value)}
                  className="w-full min-h-[44px] px-3.5 py-2 border border-[#CBD5D7] rounded-sm bg-white font-mono text-sm focus:outline-none focus:border-[#05333A] focus:ring-1 focus:ring-[#05333A] transition-colors"
                />
              </div>
            )}
            <button
              type="submit"
              className="min-h-[44px] px-7 py-2 bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold text-sm rounded-sm cursor-pointer transition-colors duration-150 shadow-sm"
            >
              {h.searchBtn}
            </button>
          </form>

          {trackError && (
            <p role="alert" className="p-3 bg-[#FEF2F2] border border-[#E8B4B4] rounded-sm text-sm text-[#991B1B] font-semibold">{trackError}</p>
          )}
          {trackLoading && <div className="h-24 bg-[#EEF3F3] rounded-sm animate-pulse" />}

          {trackedTicket && !trackLoading && (
            <div className="space-y-6 transition-all duration-200">
              {(trackedTicket.sensitive || trackedTicket.identity_hiding) && (
                <div className="p-3.5 bg-blue-50 border border-blue-300 rounded-sm text-xs sm:text-sm font-semibold text-blue-950 flex items-center gap-2">
                  <ShieldAlert size={16} aria-hidden="true" />
                  <span>{h.protectedWarn}</span>
                </div>
              )}

              <div className="p-5 bg-white border border-[#D6DFDF] rounded-sm shadow-sm flex flex-wrap items-center justify-between gap-3">
                <div className="flex-1 min-w-[240px]">
                  <ProgressSteps activeIndex={getProgressStepIndex(trackedTicket)} />
                </div>
                {!isGuest && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => downloadComplaintReceiptPdf(trackedTicket.grievance_id)}
                      className="min-h-[44px] px-4 py-2 bg-[#05333A] text-white rounded-sm text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
                    >
                      <Download size={14} /> {h.dlReceipt}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowReceiptFor(trackedTicket.grievance_id)}
                      className="min-h-[44px] px-4 py-2 border border-[#05333A] text-[#05333A] bg-white rounded-sm text-xs font-semibold cursor-pointer"
                    >
                      {h.qrReceipt}
                    </button>
                  </div>
                )}
              </div>

              <div className="overflow-x-auto bg-white border border-[#D6DFDF] rounded-sm shadow-sm">
                <table className="w-full text-sm text-left">
                  <tbody className="divide-y divide-[#E6ECEC]">
                    <tr>
                      <th className="py-3 px-4 bg-[#F4F7F7] w-48 font-semibold text-[#05333A]">{h.complaintNo}</th>
                      <td className="py-3 px-4 font-mono font-bold text-[#05333A]">
                        {trackedTicket.grievance_id}{' '}
                        <span className="ml-2 px-2 py-0.5 rounded bg-[#fffbeb] border border-amber-300 text-amber-900 font-sans text-xs">
                          {'★'.repeat(trackedTicket.stars || 1)} ({trackedTicket.stars || 1}/5)
                        </span>
                      </td>
                    </tr>
                    <tr><th className="py-3 px-4 bg-[#F4F7F7] font-semibold text-[#05333A]">{h.deptLabel}</th><td className="py-3 px-4 text-[#202B2C]">{getDepartmentName(trackedTicket, deptList, h.pending)}</td></tr>
                    <tr><th className="py-3 px-4 bg-[#F4F7F7] font-semibold text-[#05333A]">{h.statusLabel}</th><td className={`py-3 px-4 font-semibold ${getStatusColorClass(trackedTicket.status)}`}>{getPlainStatusLabel(trackedTicket.status, lang)}</td></tr>
                    <tr>
                      <th className="py-3 px-4 bg-[#F4F7F7] font-semibold text-[#05333A]">{h.deadlineLabel}</th>
                      <td className={`py-3 px-4 font-medium ${getDeadlineColorClass(trackedTicket)}`}>
                        <span>{getDeadlinePhrase(trackedTicket, lang)}</span>
                        {getFormattedDueDate(trackedTicket) && (
                          <span className="ml-2 text-xs font-mono font-normal text-[#556466]">({getFormattedDueDate(trackedTicket)})</span>
                        )}
                        {trackedTicket.original_sla_due_date && trackedTicket.sla_due_date && trackedTicket.original_sla_due_date !== trackedTicket.sla_due_date && (
                          <div className="text-[11px] font-mono text-[#556466] mt-0.5">
                            {lang === 'mr' ? 'मूळ मुदत:' : lang === 'hi' ? 'मूल समयसीमा:' : 'Original SLA:'} {String(trackedTicket.original_sla_due_date).slice(0, 10)}
                            {' · '}
                            {lang === 'mr' ? 'सुधारित:' : lang === 'hi' ? 'संशोधित:' : 'Revised:'} {getFormattedDueDate(trackedTicket)}
                          </div>
                        )}
                      </td>
                    </tr>
                    {(trackedTicket.original_text || trackedTicket.complaint_text) && (
                      <tr><th className="py-3 px-4 bg-[#F4F7F7] font-semibold text-[#05333A]">{h.origTextLabel}</th><td className="py-3 px-4 text-[#202B2C]">{trackedTicket.original_text || trackedTicket.complaint_text}</td></tr>
                    )}
                    {trackedTicket.resolution_text && (
                      <tr><th className="py-3 px-4 bg-[#F4F7F7] font-semibold text-[#05333A]">{h.resTextLabel}</th><td className="py-3 px-4 font-medium text-[#166534]">{trackedTicket.resolution_text}</td></tr>
                    )}
                  </tbody>
                </table>
              </div>

              {!isGuest && (
                <InterDeptCustodyCard
                  grievanceId={trackedTicket.grievance_id}
                  currentUser={currentUser}
                  mode="citizen"
                  refreshKey={`${trackedTicket.status || ''}|${trackedTicket.department_id || ''}|${trackedTicket.sla_due_date || ''}`}
                />
              )}

              {!isGuest && (
                <EscalationTimelineCard
                  grievanceId={trackedTicket.grievance_id}
                  refreshKey={`${trackedTicket.dispute_count || 0}|${trackedTicket.escalation_level || ''}|${trackedTicket.level_due_at || ''}|${trackedTicket.sla_due_date || ''}|${trackedTicket.policy_version || ''}`}
                />
              )}

              {(trackedTicket.incident_group_id || trackedTicket.suggested_incident_id) && (
                <div className="p-3 bg-[#F4F7F7] border border-[#D6DFDF] rounded-sm text-xs font-semibold text-[#05333A] flex items-center gap-2">
                  <Users size={15} aria-hidden="true" />
                  <span>
                    {h.groupNotice(
                      Number(trackedTicket.other_reporters_count || 0),
                      trackedTicket.incident_group_id || trackedTicket.suggested_incident_id
                    )}
                  </span>
                </div>
              )}

              {/* Open Citizen Info Requests */}
              {!isGuest && trackedInfoReqs.filter((r) => r.status === 'OPEN').length > 0 && (
                <div className="p-4 bg-[#fffbeb] border border-amber-300 rounded-sm space-y-3">
                  <h2 className="text-sm font-bold text-amber-950">{h.infoOpenTitle}</h2>
                  {trackedInfoReqs.filter((r) => r.status === 'OPEN').map((req) => (
                    <div key={req.id} className="bg-white border border-amber-200 rounded-sm p-3 space-y-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-mono font-bold">{req.type}</span>
                        <span className="text-slate-600">{req.created_at}</span>
                      </div>
                      <p className="text-sm font-medium text-[#1A1A1A]">{req.note}</p>
                      {req.type === 'PHOTO' ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <label className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 bg-[#f0f5f5] border border-slate-300 rounded-sm font-bold cursor-pointer">
                            <Camera size={14} /> <span>{infoPhotoAns[req.id] ? h.photoChange : h.photoBtn}</span>
                            <input
                              type="file"
                              accept="image/*,.pdf"
                              className="hidden"
                              onChange={(e) => readFileAsDataUrl(e.target.files?.[0], (v) => setInfoPhotoAns((p) => ({ ...p, [req.id]: v })), setTrackError)}
                            />
                          </label>
                          {infoPhotoAns[req.id] && (
                            <button
                              type="button"
                              onClick={() => setInfoPhotoAns((p) => { const n = { ...p }; delete n[req.id]; return n; })}
                              className="text-[#991b1b] font-bold underline cursor-pointer"
                            >
                              {h.photoRemove}
                            </button>
                          )}
                        </div>
                      ) : req.type === 'GPS' ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            disabled={infoGpsBusyId === req.id}
                            onClick={() => {
                              if (!navigator?.geolocation) return setTrackError('Geolocation unavailable');
                              setInfoGpsBusyId(req.id);
                              navigator.geolocation.getCurrentPosition(
                                async (pos) => {
                                  const coords = { lat: pos.coords.latitude, lng: pos.coords.longitude, address: '' };
                                  try { const lm = await resolveNearestLandmark(coords.lat, coords.lng); if (lm?.address) coords.address = lm.address; } catch {}
                                  setInfoGpsAns((p) => ({ ...p, [req.id]: coords }));
                                  setInfoGpsBusyId(null);
                                },
                                () => { setInfoGpsBusyId(null); setTrackError('Unable to read GPS location.'); }
                              );
                            }}
                            className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 bg-[#f0f5f5] border border-[#05333A] text-[#05333A] rounded-sm font-bold cursor-pointer"
                          >
                            <Navigation size={14} /> <span>{infoGpsBusyId === req.id ? h.gpsUpdating : h.gpsBtn}</span>
                          </button>
                          {infoGpsAns[req.id] && (
                            <span className="font-mono font-bold text-[#05333A]">
                              {infoGpsAns[req.id].lat.toFixed(5)}, {infoGpsAns[req.id].lng.toFixed(5)}{' '}
                              <button
                                type="button"
                                onClick={() => setInfoGpsAns((p) => { const n = { ...p }; delete n[req.id]; return n; })}
                                className="text-[#991b1b] underline ml-1 cursor-pointer"
                              >
                                {h.gpsRemove}
                              </button>
                            </span>
                          )}
                        </div>
                      ) : (
                        <input
                          type="text"
                          value={infoTextAns[req.id] || ''}
                          onChange={(e) => setInfoTextAns((p) => ({ ...p, [req.id]: e.target.value }))}
                          placeholder={h.ansPh}
                          className="w-full min-h-[44px] px-3 py-2 border border-slate-300 rounded-sm text-sm bg-white"
                        />
                      )}
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={infoSavingId === req.id}
                          onClick={() => handleAnswerInfoRequest(req, 'ANSWER')}
                          className="min-h-[44px] px-4 py-2 bg-[#05333A] text-white rounded-sm font-bold cursor-pointer"
                        >
                          {h.submitAns}
                        </button>
                        <button
                          type="button"
                          disabled={infoSavingId === req.id}
                          onClick={() => handleAnswerInfoRequest(req, 'DECLINE')}
                          className="min-h-[44px] px-4 py-2 bg-white border border-slate-300 text-[#1A1A1A] rounded-sm font-bold cursor-pointer"
                        >
                          {h.cantProvide}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Missing/Invalid Policy Fields Follow-up (E1) */}
              {!isGuest && trackedPolicyFields?.missing_or_invalid?.length > 0 && (
                <div className="p-4 bg-[#F0F7F7] border border-[#073B3E] rounded-sm space-y-3 text-xs">
                  <div className="font-bold text-sm text-[#073B3E]">
                    {h.policyFollowupTitle} ({trackedPolicyFields.policy_version})
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {trackedPolicyFields.missing_or_invalid.map((item) => {
                      const fdef = (trackedPolicyFields.field_definitions || []).find((f) => f.field_id === item.field_id) || {
                        field_id: item.field_id,
                        prompt: item.prompt || item.field_id,
                        type: 'text',
                        constraint: '',
                      };
                      const val = trackedFieldInputs[item.field_id];
                      return (
                        <div key={item.field_id} className="p-2.5 bg-white border border-slate-200 rounded space-y-1.5">
                          <label className="block font-bold text-[#073B3E]">
                            {fdef.prompt} {fdef.constraint ? <span className="text-slate-500 font-normal">({fdef.constraint})</span> : null}
                          </label>
                          {item.status === 'invalid' && (
                            <p className="text-rose-800 font-semibold">{item.error}</p>
                          )}
                          {fdef.type === 'boolean' ? (
                            <select
                              value={val === true ? 'true' : val === false ? 'false' : ''}
                              onChange={(e) => setTrackedFieldInputs((p) => {
                                const next = { ...p };
                                if (e.target.value === '') delete next[item.field_id];
                                else next[item.field_id] = e.target.value === 'true';
                                return next;
                              })}
                              className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                            >
                              <option value="">{h.selectOpt}</option>
                              <option value="true">{h.yesOpt}</option>
                              <option value="false">{h.noOpt}</option>
                            </select>
                          ) : fdef.type === 'enum' ? (
                            <select
                              value={val || ''}
                              onChange={(e) => setTrackedFieldInputs((p) => ({ ...p, [item.field_id]: e.target.value }))}
                              className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                            >
                              <option value="">{h.selectOpt}</option>
                              {String(fdef.constraint || '').split('|').filter(Boolean).map((ch) => (
                                <option key={ch} value={ch}>{ch}</option>
                              ))}
                            </select>
                          ) : fdef.type === 'integer' ? (
                            <input
                              type="number"
                              value={val !== undefined && val !== null ? val : ''}
                              onChange={(e) => setTrackedFieldInputs((p) => ({ ...p, [item.field_id]: e.target.value === '' ? null : parseInt(e.target.value, 10) }))}
                              className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                            />
                          ) : (
                            <input
                              type="text"
                              value={val || ''}
                              onChange={(e) => setTrackedFieldInputs((p) => ({ ...p, [item.field_id]: e.target.value }))}
                              className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded bg-white"
                            />
                          )}
                        </div>
                      );
                    })}
                  </div>
                  <button
                    type="button"
                    disabled={savingPolicyFields}
                    onClick={async () => {
                      setSavingPolicyFields(true);
                      setTrackError('');
                      try {
                        const updated = await submitCasePolicyAnswers(trackedTicket.grievance_id, trackedFieldInputs);
                        setTrackedPolicyFields((prev) => ({ ...(prev || {}), ...updated }));
                        await openTrackFor(trackedTicket.grievance_id);
                      } catch (err) {
                        setTrackError(err?.message || 'Unable to save details.');
                      } finally {
                        setSavingPolicyFields(false);
                      }
                    }}
                    className="min-h-[40px] px-4 py-2 bg-[#073B3E] text-white rounded-sm font-bold cursor-pointer disabled:opacity-60"
                  >
                    {h.saveFieldsBtn}
                  </button>
                </div>
              )}

              {/* Citizen Edit or Resubmit Flagged Complaint */}
              {!isGuest && !['Resolved', 'Closed'].includes(trackedTicket.status) && (
                <div className="p-4 bg-white border border-[#D6DFDF] rounded-sm space-y-3 text-xs">
                  {trackedTicket.status === 'Flagged - Spam Review' && (
                    <p className="font-bold text-amber-950">{h.flaggedWarn}</p>
                  )}
                  <div className="flex justify-between items-center">
                    <span className="font-bold text-sm text-[#05333A] flex items-center gap-1.5">
                      <Edit3 size={15} aria-hidden="true" />
                      <span>{trackedTicket.status === 'Flagged - Spam Review' ? h.resubmitBtn : h.modifyBtn}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setEditingReport((v) => !v)}
                      className="min-h-[44px] px-3 py-1.5 bg-[#f0f5f5] border border-[#05333A] text-[#05333A] rounded-sm font-bold cursor-pointer"
                    >
                      {editingReport ? h.cancelEdit : (trackedTicket.status === 'Flagged - Spam Review' ? h.resubmitBtn : h.modifyBtn)}
                    </button>
                  </div>
                  {editingReport && (
                    <form onSubmit={handleSaveCitizenEdit} className="space-y-3 pt-2 border-t border-slate-200">
                      <textarea rows={3} value={editText} onChange={(e) => setEditText(e.target.value)} className="w-full p-2.5 border border-slate-300 rounded-sm text-sm bg-white" />
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <input type="text" value={editTaluka} onChange={(e) => setEditTaluka(e.target.value)} placeholder={h.talukaLabel} className="min-h-[44px] px-3 py-2 border border-slate-300 rounded-sm text-sm bg-white" />
                        <input type="text" value={editLocality} onChange={(e) => setEditLocality(e.target.value)} placeholder={h.localityLabel} className="min-h-[44px] px-3 py-2 border border-slate-300 rounded-sm text-sm bg-white" />
                      </div>
                      <button type="submit" disabled={editSaving} className="min-h-[44px] px-5 py-2 bg-[#05333A] text-white rounded-sm font-bold cursor-pointer">
                        {editSaving ? h.resubmitting : (trackedTicket.status === 'Flagged - Spam Review' ? h.resubmitBtn : h.saveEditBtn)}
                      </button>
                    </form>
                  )}
                </div>
              )}

              {/* Verified After-Fix Resolution Photo */}
              {!isGuest && resolutionPhoto?.photo_b64 && (
                <div className="p-4 bg-[#F0FDF4] border border-[#BBF7D0] rounded-sm space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-[#166534]">
                      {lang === 'mr' ? 'अधिकारी-सत्यापित दुरुस्तीनंतरचा फोटो' : lang === 'hi' ? 'अधिकारी-सत्यापित मरम्मत के बाद का फ़ोटो' : 'Officer-Verified After-Fix Photo Proof'}
                    </h3>
                    {resolutionPhoto.verified_by && (
                      <span className="text-[11px] font-semibold text-[#15803D]">
                        Verified by {resolutionPhoto.verified_by}
                      </span>
                    )}
                  </div>
                  <img
                    src={resolutionPhoto.photo_b64}
                    alt={`Verified after-fix resolution photo for ${trackedTicket.grievance_id}`}
                    className="max-h-64 rounded border border-[#BBF7D0] object-contain bg-white"
                  />
                  {resolutionPhoto.note && (
                    <p className="text-xs text-[#166534]">{resolutionPhoto.note}</p>
                  )}
                </div>
              )}

              {/* Reopen & Escalate Resolved Case (if citizen feels issue is not solved) */}
              {!isGuest && ['Resolved', 'Closed', 'Proposed Resolved', 'Resolved - awaiting citizen confirmation'].includes(trackedTicket.status) && (
                <div className="p-4 bg-[#FFFBEB] border border-[#DCE3E3] border-l-4 border-l-[#991b1b] rounded-sm space-y-3">
                  <p className="text-sm font-bold text-[#1A1A1A]">{h.confirmFixQ}</p>
                  {!showDisputeBox && (
                    <button
                      type="button"
                      onClick={() => setShowDisputeBox(true)}
                      className="min-h-[44px] px-4 py-2 bg-white border border-[#991b1b] text-[#991b1b] hover:bg-rose-50 text-sm font-semibold rounded-sm cursor-pointer"
                    >
                      {h.reopenTriggerBtn}
                    </button>
                  )}
                  {showDisputeBox && (
                    <div className="space-y-2 pt-1">
                      <label htmlFor="u2-dispute" className="block text-xs font-bold text-[#1A1A1A]">{h.disputeLabel}</label>
                      <textarea
                        id="u2-dispute"
                        rows={2}
                        value={disputeReason}
                        onChange={(e) => setDisputeReason(e.target.value)}
                        className="w-full p-2 border border-[#DCE3E3] rounded-sm bg-white text-sm"
                      />
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleConfirmFix(trackedTicket, false)}
                          className="min-h-[44px] px-4 py-2 bg-[#991b1b] text-white text-sm font-semibold rounded-sm cursor-pointer"
                        >
                          {h.reopenBtn}
                        </button>
                        <button
                          type="button"
                          onClick={() => { setShowDisputeBox(false); setDisputeReason(''); }}
                          className="min-h-[44px] px-4 py-2 bg-white border border-slate-300 text-slate-700 text-sm font-semibold rounded-sm cursor-pointer"
                        >
                          {h.cancelEdit}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div>
                <h2 className="text-lg font-bold text-[#073B3E] mb-2" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {h.timelineTitle}
                </h2>
                {trackedTimeline.length === 0 ? (
                  <p className="text-sm text-[#556466]">{h.noUpdates}</p>
                ) : (
                  <div className="overflow-x-auto border border-[#D6DFDF] rounded-sm bg-white">
                    <table className="w-full text-sm text-left">
                      <thead className="bg-[#F4F7F7] border-b border-[#D6DFDF]">
                        <tr>
                          <th className="py-2.5 px-4 font-bold">{h.colDate}</th>
                          <th className="py-2.5 px-4 font-bold">{h.colEvent}</th>
                          <th className="py-2.5 px-4 font-bold">{h.colBy}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E6ECEC]">
                        {trackedTimeline.map((ev, i) => (
                          <tr key={ev.id || i}>
                            <td className="py-2.5 px-4 font-mono text-xs whitespace-nowrap">{ev.timestamp}</td>
                            <td className="py-2.5 px-4">{ev.stage_name}{ev.description ? ` — ${ev.description}` : ''}</td>
                            <td className="py-2.5 px-4">{ev.updated_by || 'System'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      );
    }

    if (nav === 'mine') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8 space-y-4">
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
              {h.mineTitle}
            </h1>
          </div>
          {tickets.length === 0 ? (
            <p className="text-sm text-[#556466] bg-white border border-[#DCE3E3] rounded-sm p-4">{h.mineEmpty}</p>
          ) : (
            <div className="overflow-x-auto border border-[#DCE3E3] rounded-sm bg-white">
              <table className="w-full text-left border-collapse text-sm">
                <thead className="bg-[#F2F6F6] border-b border-[#DCE3E3] text-[#073B3E] text-xs uppercase tracking-wider">
                  <tr>
                    <th className="py-3 px-4 font-bold">{h.colNum}</th>
                    <th className="py-3 px-4 font-bold">{h.colSubj}</th>
                    <th className="py-3 px-4 font-bold">{h.colDept}</th>
                    <th className="py-3 px-4 font-bold">{h.colExp}</th>
                    <th className="py-3 px-4 font-bold">{h.colStatus}</th>
                    <th className="py-3 px-4 font-bold text-right">{h.colAction}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6ECEC]">
                  {tickets.map((item) => {
                    const dueDate = getFormattedDueDate(item);
                    return (
                      <tr key={item.grievance_id} className="hover:bg-[#F8FAFA]">
                        <td className="py-3 px-4 font-mono font-bold text-[#073B3E]">{item.grievance_id}</td>
                        <td className="py-3 px-4 max-w-xs truncate">{item.original_text || item.complaint_text || item.ai_summary}</td>
                        <td className="py-3 px-4">{getDepartmentName(item, deptList, h.pending)}</td>
                        <td className={`py-3 px-4 tabular-nums ${getDeadlineColorClass(item)}`}>
                          <div>{getDeadlinePhrase(item, lang)}</div>
                          {dueDate && <div className="text-[11px] font-mono font-normal text-[#556466]">{dueDate}</div>}
                        </td>
                        <td className={`py-3 px-4 ${getStatusColorClass(item.status)}`}>{getPlainStatusLabel(item.status, lang)}</td>
                        <td className="py-3 px-4 text-right">
                          <button
                            type="button"
                            onClick={() => openTrackFor(item.grievance_id)}
                            className="px-3.5 py-1.5 rounded-sm bg-[#073B3E] hover:bg-[#052a2c] text-white text-xs font-bold cursor-pointer transition"
                          >
                            {h.view}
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

    if (nav === 'community') {
      return (
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8">
          <div className="flex items-center gap-3 mb-4">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
              {h.commTitle}
            </h1>
          </div>
          <CommunityFeed currentUser={currentUser} />
        </div>
      );
    }

    return (
      <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-8 space-y-4">
        <div className="flex items-center gap-3">
          <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
          <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
            {h.helpTitle}
          </h1>
        </div>
        <div className="divide-y divide-[#DCE3E3] border border-[#DCE3E3] rounded-sm bg-white px-4">
          {h.faqs.map(([q, a]) => (
            <details key={q} className="py-3">
              <summary className="text-base font-semibold cursor-pointer min-h-[44px] flex items-center text-[#073B3E]">{q}</summary>
              <p className="text-sm text-[#4A5B5E] mt-1 pl-3 border-l-2 border-[#E8C15A]">{a}</p>
            </details>
          ))}
        </div>
      </div>
    );
  };

  return (
    <GovShell
      currentUser={currentUser}
      navItems={isGuest ? CITIZEN_NAV.filter((i) => i.id !== 'lodge' && i.id !== 'mine') : CITIZEN_NAV}
      activeNav={nav}
      onSelectNav={(id) => {
        setNotice('');
        setNav(id);
      }}
      onOpenProfile={() => setShowProfile(true)}
      onLogout={onLogout}
    >
      {renderContent()}
      {!isGuest && (
        <div className={nav === 'lodge' && lodgeMode === 'chat' ? 'max-w-[1200px] mx-auto px-4 sm:px-6 pb-8 pt-4' : 'hidden'}>
          <CitizenChatbot
            currentUser={currentUser}
            categories={categories}
            managedTicket={managedChatbotTicket}
            onClearManagedTicket={() => setManagedChatbotTicket(null)}
            onTrackTicket={(t) => openTrackFor(t)}
            onTicketUpdated={(t) => {
              if (t && onTicketSubmitted) onTicketSubmitted(t);
              refreshTickets();
            }}
            onComplaintSubmitted={(t) => {
              setSubmittedTicket(t);
              if (onTicketSubmitted) onTicketSubmitted(t);
              refreshTickets();
            }}
            onTicketCreated={(t) => {
              setSubmittedTicket(t);
              if (onTicketSubmitted) onTicketSubmitted(t);
              refreshTickets();
            }}
          />
        </div>
      )}
      <CitizenAccountModal
        isOpen={showProfile}
        onClose={() => setShowProfile(false)}
        currentUser={currentUser}
        onUserUpdated={onUserUpdated}
      />
      <ComplaintReceiptModal grievanceId={showReceiptFor} isOpen={Boolean(showReceiptFor)} onClose={() => setShowReceiptFor(null)} />
      <AiCameraScannerModal
        open={aiScannerOpen}
        lang={lang}
        onClose={() => setAiScannerOpen(false)}
        onApplyCapture={({ photoDataUrl, detection }) => {
          if (photoDataUrl) {
            setPhotoPreview(photoDataUrl);
          }
          if (detection?.ok) {
            setAiVisionScan(detection);
            if (detection.recommended_category_id) {
              setSelectedCategory(detection.recommended_category_id);
            }
            if (detection.citizen_summary) {
              setComplaintText((prev) =>
                prev && prev.trim().length > 0
                  ? `${prev.trim()}\n[AI Vision]: ${detection.citizen_summary}`
                  : detection.citizen_summary
              );
            }
          }
          setAiScannerOpen(false);
        }}
      />
    </GovShell>
  );
}
