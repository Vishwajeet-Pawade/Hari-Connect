import React, { useState, useMemo, useEffect } from 'react';
import {
  Route, Droplets, Zap, Lightbulb, Trash2, HeartPulse, GraduationCap,
  MoreHorizontal, ArrowRight, X, Globe, Search,
  ChevronDown, Phone, Clock, Mail, Sun, Moon
} from 'lucide-react';
import { useUi } from '../context/UiContext';
import InfoPagesModal from '../components/InfoPagesModal';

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

const LANDING_COPY = {
  en: {
    skip: 'Skip to main content',
    portalName: 'Nanded District Grievance Portal',
    demoNotice: 'Hackathon prototype (demo) - not an official government website',
    aboutPortal: 'About this portal',
    departments: 'Departments',
    search: 'Search',
    typesAZ: 'Complaint Types A-Z',
    howToGuides: 'How-To Guides',
    contactUs: 'Contact Us',
    signIn: 'Sign in',
    district: 'Nanded District',
    heroTitle: 'Welcome to SamadhanAI',
    heroSub: 'Your starting place to report civic issues in Marathi, Hindi, or English for Nanded District and track every update.',
    heroImgAlt: 'Nanded Waghala City Municipal Corporation headquarters building with Marathi signage',
    heroCaption: 'Nanded Waghala City Municipal Corporation, Nanded',
    lodgeCta: 'Lodge a Complaint',
    trackCta: 'Track a Complaint',
    quickServices: 'Quick Services',
    quickServicesList: [
      { id: 'lodge', title: 'Lodge a Complaint', desc: 'Submit a new civic grievance online' },
      { id: 'track', title: 'Track a Complaint', desc: 'Check live status with your reference ID' },
      { id: 'types', title: 'View Complaint Categories', desc: 'Browse all supported complaint types A-Z' },
      { id: 'depts', title: 'Find Departments', desc: 'Check responsible district departments' },
      { id: 'guide', title: 'How to File a Complaint', desc: 'Read the step-by-step citizen guide' },
      { id: 'contact', title: 'Contact Support', desc: 'Send a message to the grievance desk' },
    ],
    complaintTypesTitle: 'Complaint types',
    browseAllTypes: 'Browse all complaint types',
    popularTiles: [
      { id: 'Roads', title: 'Roads', desc: 'Potholes, damaged surfaces, footpaths' },
      { id: 'Water Supply', title: 'Water supply', desc: 'Leaks, low pressure, irregular supply' },
      { id: 'Electricity', title: 'Electricity', desc: 'Power outages, exposed wires, poles' },
      { id: 'Street Lighting', title: 'Street lights', desc: 'Non-working street lamps, dark lanes' },
      { id: 'Sanitation', title: 'Sanitation', desc: 'Garbage collection, blocked drains' },
      { id: 'Public Health', title: 'Health', desc: 'Clinic facilities, mosquito control' },
      { id: 'Education', title: 'Education', desc: 'School buildings, drinking water' },
      { id: 'Other', title: 'Other', desc: 'Any other local civic issue' },
    ],
    howItWorksTitle: 'How it works',
    stepWord: 'Step',
    howItWorksSteps: [
      { num: 1, title: 'Submit Complaint', desc: 'Type or speak in Marathi, Hindi, or English.' },
      { num: 2, title: 'Complaint Verification', desc: 'Review your draft and add location details.' },
      { num: 3, title: 'Department Assignment', desc: 'Routed to the responsible district department.' },
      { num: 4, title: 'Officer Action', desc: 'Assigned officer inspects and updates progress.' },
      { num: 5, title: 'Resolution', desc: 'Work is completed with a target deadline.' },
      { num: 6, title: 'Citizen Feedback', desc: 'Confirm the fix or reopen if unresolved.' },
    ],
    noticesTitle: 'Notices',
    notices: [
      {
        date: '27 Dec 2026',
        title: 'Multilingual grievance intake active',
        text: 'File and track civic complaints in Marathi, Hindi, and English across Nanded District.',
      },
      {
        date: '25 Dec 2026',
        title: 'Guest status tracking available',
        text: 'Check complaint status using your complaint number and the last 4 digits of the registered phone number.',
      },
    ],
    sensitiveTitle: 'Sensitive complaints notice:',
    sensitiveText: 'Complaints about harassment, threats, or bribery are handled privately and strictly by a human officer.',
    homeCrumb: 'Home',
    quickChips: [
      { q: 'Road', label: 'Road' },
      { q: 'Water', label: 'Water' },
      { q: 'Street', label: 'Street' },
      { q: 'Garbage', label: 'Garbage' },
      { q: 'Health', label: 'Health' },
    ],
    searchPh: 'Search complaint types...',
    allCategoriesOpt: 'All Categories',
    noTypesMatch: 'No complaint types match your search.',
    deptPrefix: 'Department:',
    targetPrefix: 'Target:',
    daysUnit: 'days',
    pageOf: (p, tot, len) => `Page ${p} of ${tot} (${len} types)`,
    previous: 'Previous',
    next: 'Next',
    catLabel: 'Category',
    respDeptLabel: 'Responsible department',
    targetTimeLabel: 'Target resolution time',
    sensitiveDetailAlert: 'This complaint type is handled privately by a human officer. Identity and exact location details are masked.',
    lodgeThisBtn: 'Lodge this complaint',
    contactSentAlert: 'Message recorded (demonstration mode — no external email sent).',
    fullNameReq: 'Full Name *',
    emailOpt: 'Email (optional)',
    msgReq: 'Message *',
    sendMsgBtn: 'Send message',
    sitemapTitle: 'Sitemap',
    officerAdminLogin: 'Officer / Admin Login',
    helpFaqs: 'Help & FAQs',
    accessibilityStmt: 'Accessibility Statement',
    privacyNotice: 'Privacy Notice',
    policiesTerms: 'Website Policies & Terms',
    lightMode: 'Light',
    darkMode: 'Dark',
    chatbotTitle: 'SamadhanAI Chatbot',
    chatbotDesc: 'Welcome. I can help you file a civic complaint in Marathi, Hindi, or English, or track your existing complaint.',
    chatbotPlaceholder: 'How can I help you?',
    chatSendLabel: 'Start Chat',
    aboutText: 'Public civic grievance intake portal for Nanded District supporting Marathi, Hindi, and English with tracking, routing, and privacy masking.',
    footerHelpHeading: 'How can we help?',
    footerHelpline: 'Helpline: 1800-000-0000 (placeholder - demonstration only)',
    footerHours: 'Hours: Mon–Fri, 09:45 AM – 06:15 PM',
    footerSendMsg: 'Send a message',
    footerDisclaimer: 'Hackathon prototype (demo) - not an official government website. SamadhanAI — Nanded District Grievance Portal.',
    footerAcc: 'Accessibility',
    footerPrivacy: 'Privacy',
    footerTerms: 'Terms',
    closeChat: 'Close chatbot',
  },
  mr: {
    skip: 'मुख्य सामग्रीकडे जा',
    portalName: 'नांदेड जिल्हा तक्रार निवारण पोर्टल',
    demoNotice: 'हॅकाथॉन प्रोटोटाइप (डेमो) - ही अधिकृत शासकीय वेबसाइट नाही',
    aboutPortal: 'या पोर्टलबद्दल',
    departments: 'विभाग',
    search: 'शोधा',
    typesAZ: 'तक्रार प्रकार अ-ज्ञ',
    howToGuides: 'मार्गदर्शक सूचना',
    contactUs: 'संपर्क साधा',
    signIn: 'लॉगिन करा',
    district: 'नांदेड जिल्हा',
    heroTitle: 'समाधानAI मध्ये आपले स्वागत आहे',
    heroSub: 'नांदेड जिल्ह्यासाठी मराठी, हिंदी किंवा इंग्रजीमध्ये नागरी समस्या नोंदवा आणि प्रत्येक अपडेट ट्रॅक करा.',
    heroImgAlt: 'नांदेड वाघाळा शहर महानगरपालिका मुख्य इमारतीचे छायाचित्र',
    heroCaption: 'नांदेड वाघाळा शहर महानगरपालिका, नांदेड',
    lodgeCta: 'तक्रार नोंदवा',
    trackCta: 'तक्रार ट्रॅक करा',
    quickServices: 'त्वरित सेवा',
    quickServicesList: [
      { id: 'lodge', title: 'तक्रार नोंदवा', desc: 'ऑनलाइन नवीन नागरी तक्रार दाखल करा' },
      { id: 'track', title: 'तक्रार ट्रॅक करा', desc: 'तक्रार क्रमांकाद्वारे सद्यस्थिती पहा' },
      { id: 'types', title: 'तक्रार प्रकार पहा', desc: 'सर्व समर्थित तक्रार प्रकार अ-ज्ञ क्रमाने पहा' },
      { id: 'depts', title: 'विभाग शोधा', desc: 'संबंधित जिल्हा विभाग तपासा' },
      { id: 'guide', title: 'तक्रार कशी नोंदवावी', desc: 'टप्प्याटप्प्याने नागरिक मार्गदर्शक वाचा' },
      { id: 'contact', title: 'सहाय्य संपर्क', desc: 'तक्रार मदत केंद्राशी संपर्क साधा' },
    ],
    complaintTypesTitle: 'तक्रारींचे प्रकार',
    browseAllTypes: 'सर्व तक्रार प्रकार पहा',
    popularTiles: [
      { id: 'Roads', title: 'रस्ते', desc: 'खड्डे, खराब रस्ते, फूटपाथ' },
      { id: 'Water Supply', title: 'पाणीपुरवठा', desc: 'गळती, कमी दाब, अनियमित पुरवठा' },
      { id: 'Electricity', title: 'विद्युत', desc: 'वीज खंडित, उघड्या तारा, खांब' },
      { id: 'Street Lighting', title: 'पथदिवे', desc: 'बंद पथदिवे, अंधारे रस्ते' },
      { id: 'Sanitation', title: 'स्वच्छता', desc: 'कचरा संकलन, तुंबलेली गटारे' },
      { id: 'Public Health', title: 'आरोग्य', desc: 'दवाखाने, डास नियंत्रण' },
      { id: 'Education', title: 'शिक्षण', desc: 'शाळा इमारती, पिण्याचे पाणी' },
      { id: 'Other', title: 'इतर', desc: 'इतर कोणतीही स्थानिक नागरी समस्या' },
    ],
    howItWorksTitle: 'प्रणाली कशी काम करते',
    stepWord: 'टप्पा',
    howItWorksSteps: [
      { num: 1, title: 'तक्रार सबमिट करा', desc: 'मराठी, हिंदी किंवा इंग्रजीमध्ये टाइप करा किंवा बोला.' },
      { num: 2, title: 'तक्रार पडताळणी', desc: 'मसुदा तपासा आणि ठिकाणाचा तपशील जोडा.' },
      { num: 3, title: 'विभाग नेमणूक', desc: 'संबंधित जिल्हा विभागाकडे तक्रार पाठवली जाते.' },
      { num: 4, title: 'अधिकारी कार्यवाही', desc: 'नेमलेले अधिकारी तपासणी करून प्रगती नोंदवतात.' },
      { num: 5, title: 'निराकरण', desc: 'निर्धारित मुदतीत दुरुस्ती काम पूर्ण केले जाते.' },
      { num: 6, title: 'नागरिक अभिप्राय', desc: 'काम पूर्ण झाल्याची पुष्टी करा किंवा पुन्हा उघडा.' },
    ],
    noticesTitle: 'सूचना',
    notices: [
      {
        date: '२७ डिसेंबर २०२६',
        title: 'बहुभाषिक तक्रार नोंदणी सुरू आहे',
        text: 'नांदेड जिल्ह्यात मराठी, हिंदी आणि इंग्रजीतून नागरी तक्रारी नोंदवा व ट्रॅक करा.',
      },
      {
        date: '२५ डिसेंबर २०२६',
        title: 'अतिथी (Guest) तक्रार ट्रॅकिंग उपलब्ध',
        text: 'तक्रार क्रमांक आणि नोंदणीकृत मोबाइलच्या शेवटच्या ४ अंकांनी तक्रार स्थिती पहा.',
      },
    ],
    sensitiveTitle: 'संवेदनशील तक्रार सूचना:',
    sensitiveText: 'छळ, धमकी किंवा लाचखोरीसंबंधी तक्रारी गोपनीय ठेवून केवळ मानवी अधिकाऱ्यांमार्फत हाताळल्या जातात.',
    homeCrumb: 'मुख्यपृष्ठ',
    quickChips: [
      { q: 'Road', label: 'रस्ते' },
      { q: 'Water', label: 'पाणी' },
      { q: 'Street', label: 'पथदिवे' },
      { q: 'Garbage', label: 'कचरा' },
      { q: 'Health', label: 'आरोग्य' },
    ],
    searchPh: 'तक्रार प्रकार शोधा...',
    allCategoriesOpt: 'सर्व प्रवर्ग',
    noTypesMatch: 'शोधलेल्या निकषानुसार तक्रार प्रकार आढळले नाहीत.',
    deptPrefix: 'विभाग:',
    targetPrefix: 'लक्ष्य मुदत:',
    daysUnit: 'दिवस',
    pageOf: (p, tot, len) => `पृष्ठ ${p} / ${tot} (एकूण ${len} प्रकार)`,
    previous: 'मागील',
    next: 'पुढील',
    catLabel: 'प्रवर्ग',
    respDeptLabel: 'जबाबदार विभाग',
    targetTimeLabel: 'अपेक्षित निवारण कालावधी',
    sensitiveDetailAlert: 'हा तक्रार प्रकार मानवी अधिकाऱ्यांमार्फत गोपनीयरीत्या हाताळला जातो. ओळख व अचूक ठिकाण लपवले जाते.',
    lodgeThisBtn: 'ही तक्रार नोंदवा',
    contactSentAlert: 'संदेश नोंदवला आहे (नमुना प्रणाली — कोणताही बाह्य ईमेल पाठवला नाही).',
    fullNameReq: 'पूर्ण नाव *',
    emailOpt: 'ईमेल (ऐच्छिक)',
    msgReq: 'संदेश *',
    sendMsgBtn: 'संदेश पाठवा',
    sitemapTitle: 'साइट नकाशा',
    officerAdminLogin: 'अधिकारी / प्रशासक लॉगिन',
    helpFaqs: 'मदत व सामान्य प्रश्न',
    accessibilityStmt: 'सुलभता निवेदन',
    privacyNotice: 'गोपनीयता सूचना',
    policiesTerms: 'वेबसाइट धोरणे व अटी',
    lightMode: 'प्रकाश',
    darkMode: 'गडद',
    chatbotTitle: 'समाधानAI चॅटबॉट',
    chatbotDesc: 'स्वागत आहे. मराठी, हिंदी किंवा इंग्रजीत नागरी तक्रार नोंदवण्यासाठी किंवा तक्रार ट्रॅक करण्यासाठी मी मदत करू शकतो.',
    chatbotPlaceholder: 'मी तुम्हाला कशी मदत करू शकतो?',
    chatSendLabel: 'चॅट सुरू करा',
    aboutText: 'नांदेड जिल्ह्यासाठी मराठी, हिंदी आणि इंग्रजीमध्ये तक्रार नोंदणी, ट्रॅकिंग आणि गोपनीयता संरक्षणासह नागरी तक्रार पोर्टल.',
    footerHelpHeading: 'आम्ही कशी मदत करू शकतो?',
    footerHelpline: 'हेल्पलाइन: 1800-000-0000 (नमुना क्रमांक — केवळ प्रात्यक्षिकासाठी)',
    footerHours: 'वेळ: सोमवार–शुक्रवार, सकाळी ०९:४५ – सायं. ०६:१५',
    footerSendMsg: 'संदेश पाठवा',
    footerDisclaimer: 'हॅकाथॉन प्रोटोटाइप (डेमो) - ही अधिकृत शासकीय वेबसाइट नाही. समाधानAI — नांदेड जिल्हा तक्रार निवारण पोर्टल.',
    footerAcc: 'सुलभता',
    footerPrivacy: 'गोपनीयता',
    footerTerms: 'अटी',
    closeChat: 'चॅटबॉट बंद करा',
  },
  hi: {
    skip: 'मुख्य सामग्री पर जाएं',
    portalName: 'नांदेड़ जिला शिकायत निवारण पोर्टल',
    demoNotice: 'हैकाथॉन प्रोटोटाइप (डेमो) - यह आधिकारिक सरकारी वेबसाइट नहीं है',
    aboutPortal: 'इस पोर्टल के बारे में',
    departments: 'विभाग',
    search: 'खोजें',
    typesAZ: 'शिकायत प्रकार A-Z',
    howToGuides: 'दिशानिर्देश',
    contactUs: 'संपर्क करें',
    signIn: 'साइन इन करें',
    district: 'नांदेड़ जिला',
    heroTitle: 'समाधानAI में आपका स्वागत है',
    heroSub: 'नांदेड़ जिले के लिए मराठी, हिंदी या अंग्रेजी में नागरिक समस्याएं दर्ज करें और हर अपडेट ट्रैक करें।',
    heroImgAlt: 'नांदेड़ वाघाला शहर महानगरपालिका मुख्य भवन की तस्वीर',
    heroCaption: 'नांदेड़ वाघाला शहर महानगरपालिका, नांदेड़',
    lodgeCta: 'शिकायत दर्ज करें',
    trackCta: 'शिकायत ट्रैक करें',
    quickServices: 'त्वरित सेवाएं',
    quickServicesList: [
      { id: 'lodge', title: 'शिकायत दर्ज करें', desc: 'ऑनलाइन नई नागरिक शिकायत सबमिट करें' },
      { id: 'track', title: 'शिकायत ट्रैक करें', desc: 'शिकायत संख्या से लाइव स्थिति देखें' },
      { id: 'types', title: 'शिकायत श्रेणियां देखें', desc: 'सभी समर्थित शिकायत प्रकार A-Z देखें' },
      { id: 'depts', title: 'विभाग खोजें', desc: 'जिम्मेदार जिला विभाग जांचें' },
      { id: 'guide', title: 'शिकायत कैसे दर्ज करें', desc: 'चरण-दर-चरण नागरिक मार्गदर्शिका पढ़ें' },
      { id: 'contact', title: 'सहायता संपर्क', desc: 'शिकायत सहायता डेस्क को संदेश भेजें' },
    ],
    complaintTypesTitle: 'शिकायत के प्रकार',
    browseAllTypes: 'सभी शिकायत प्रकार देखें',
    popularTiles: [
      { id: 'Roads', title: 'सड़कें', desc: 'गड्ढे, टूटी सड़कें, फुटपाथ' },
      { id: 'Water Supply', title: 'जल आपूर्ति', desc: 'रिसाव, कम दबाव, अनियमित पानी' },
      { id: 'Electricity', title: 'बिजली', desc: 'बिजली कटौती, खुले तार, खंभे' },
      { id: 'Street Lighting', title: 'स्ट्रीट लाइट', desc: 'बंद स्ट्रीट लाइट, अंधेरी गलियां' },
      { id: 'Sanitation', title: 'स्वच्छता', desc: 'कचरा संग्रहण, जाम नालियां' },
      { id: 'Public Health', title: 'स्वास्थ्य', desc: 'क्लिनिक सुविधाएं, मच्छर नियंत्रण' },
      { id: 'Education', title: 'शिक्षा', desc: 'स्कूल भवन, पेयजल व्यवस्था' },
      { id: 'Other', title: 'अन्य', desc: 'कोई भी अन्य स्थानीय नागरिक समस्या' },
    ],
    howItWorksTitle: 'यह कैसे काम करता है',
    stepWord: 'चरण',
    howItWorksSteps: [
      { num: 1, title: 'शिकायत दर्ज करें', desc: 'मराठी, हिंदी या अंग्रेज़ी में लिखें या बोलें।' },
      { num: 2, title: 'शिकायत सत्यापन', desc: 'ड्राफ्ट जांचें और स्थान का विवरण जोड़ें।' },
      { num: 3, title: 'विभाग आवंटन', desc: 'संबंधित जिला विभाग को भेजी जाती है।' },
      { num: 4, title: 'अधिकारी कार्रवाई', desc: 'नामित अधिकारी निरीक्षण कर प्रगति अपडेट करते हैं।' },
      { num: 5, title: 'समाधान', desc: 'निर्धारित समय-सीमा में कार्य पूरा किया जाता है।' },
      { num: 6, title: 'नागरिक प्रतिक्रिया', desc: 'समाधान की पुष्टि करें या न होने पर पुनः खोलें।' },
    ],
    noticesTitle: 'सूचनाएं',
    notices: [
      {
        date: '27 दिसंबर 2026',
        title: 'बहुभाषी शिकायत पंजीकरण सक्रिय',
        text: 'नांदेड़ जिले में मराठी, हिंदी और अंग्रेज़ी में नागरिक शिकायतें दर्ज और ट्रैक करें।',
      },
      {
        date: '25 दिसंबर 2026',
        title: 'गेस्ट स्थिति ट्रैकिंग उपलब्ध',
        text: 'शिकायत संख्या और पंजीकृत फ़ोन के अंतिम 4 अंकों से शिकायत स्थिति देखें।',
      },
    ],
    sensitiveTitle: 'संवेदनशील शिकायत सूचना:',
    sensitiveText: 'उत्पीड़न, धमकी या रिश्वत से जुड़ी शिकायतें गोपनीय रूप से केवल मानव अधिकारी द्वारा संभाली जाती हैं।',
    homeCrumb: 'होम',
    quickChips: [
      { q: 'Road', label: 'सड़क' },
      { q: 'Water', label: 'पानी' },
      { q: 'Street', label: 'स्ट्रीट लाइट' },
      { q: 'Garbage', label: 'कचरा' },
      { q: 'Health', label: 'स्वास्थ्य' },
    ],
    searchPh: 'शिकायत प्रकार खोजें...',
    allCategoriesOpt: 'सभी श्रेणियां',
    noTypesMatch: 'आपकी खोज से कोई शिकायत प्रकार मेल नहीं खाता।',
    deptPrefix: 'विभाग:',
    targetPrefix: 'लक्ष्य समय:',
    daysUnit: 'दिन',
    pageOf: (p, tot, len) => `पृष्ठ ${p} / ${tot} (${len} प्रकार)`,
    previous: 'पिछला',
    next: 'अगला',
    catLabel: 'श्रेणी',
    respDeptLabel: 'जिम्मेदार विभाग',
    targetTimeLabel: 'अपेक्षित समाधान समय',
    sensitiveDetailAlert: 'यह शिकायत प्रकार मानव अधिकारी द्वारा गोपनीय रूप से संभाला जाता है। पहचान और सटीक स्थान छिपाया जाता है।',
    lodgeThisBtn: 'यह शिकायत दर्ज करें',
    contactSentAlert: 'संदेश दर्ज किया गया (डेमो मोड — कोई बाहरी ईमेल नहीं भेजा गया)।',
    fullNameReq: 'पूरा नाम *',
    emailOpt: 'ईमेल (वैकल्पिक)',
    msgReq: 'संदेश *',
    sendMsgBtn: 'संदेश भेजें',
    sitemapTitle: 'साइटमैप',
    officerAdminLogin: 'अधिकारी / प्रशासक लॉगिन',
    helpFaqs: 'सहायता एवं प्रश्न',
    accessibilityStmt: 'सुगम्यता विवरण',
    privacyNotice: 'गोपनीयता सूचना',
    policiesTerms: 'वेबसाइट नीतियां एवं शर्तें',
    lightMode: 'लाइट',
    darkMode: 'डार्क',
    chatbotTitle: 'समाधानAI चैटबॉट',
    chatbotDesc: 'स्वागत है। मैं मराठी, हिंदी या अंग्रेज़ी में नागरिक शिकायत दर्ज करने या ट्रैक करने में आपकी मदद कर सकता हूँ।',
    chatbotPlaceholder: 'मैं आपकी क्या मदद कर सकता हूँ?',
    chatSendLabel: 'चैट शुरू करें',
    aboutText: 'नांदेड़ जिले के लिए मराठी, हिंदी और अंग्रेजी में शिकायत दर्ज करने, ट्रैकिंग और गोपनीयता सुरक्षा वाला नागरिक पोर्टल।',
    footerHelpHeading: 'हम कैसे मदद कर सकते हैं?',
    footerHelpline: 'हेल्पलाइन: 1800-000-0000 (केवल डेमो उदाहरण)',
    footerHours: 'समय: सोम–शुक्र, सुबह 09:45 – शाम 06:15',
    footerSendMsg: 'संदेश भेजें',
    footerDisclaimer: 'हैकाथॉन प्रोटोटाइप (डेमो) - यह आधिकारिक सरकारी वेबसाइट नहीं है। समाधानAI — नांदेड़ जिला शिकायत निवारण पोर्टल।',
    footerAcc: 'सुगम्यता',
    footerPrivacy: 'गोपनीयता',
    footerTerms: 'शर्तें',
    closeChat: 'चैटबॉट बंद करें',
  },
};

export default function LandingPageUx4g({
  categories = [],
  onSignIn,
  onLodgeComplaint,
  onTrackComplaint,
  onOfficerLogin,
}) {
  const { lang, setLang, fontScale, setFontScale, theme, toggleTheme } = useUi();
  const c = LANDING_COPY[lang] || LANDING_COPY.en;
  const [page, setPage] = useState('home'); // 'home' | 'types' | 'type-detail' | 'contact' | 'sitemap'
  const [selectedType, setSelectedType] = useState(null);
  const [typeSearch, setTypeSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [typePage, setTypePage] = useState(1);
  const [showAboutBar, setShowAboutBar] = useState(false);
  const [activeInfo, setActiveInfo] = useState(null);

  useEffect(() => {
    const onAndroidBack = (e) => {
      if (activeInfo) {
        setActiveInfo(null);
        e.preventDefault();
      } else if (page === 'type-detail') {
        setPage('types');
        e.preventDefault();
      } else if (page !== 'home') {
        setPage('home');
        e.preventDefault();
      }
    };
    window.addEventListener('samadhan:android-back', onAndroidBack);
    return () => window.removeEventListener('samadhan:android-back', onAndroidBack);
  }, [activeInfo, page]);

  // Contact form
  const [contactName, setContactName] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [contactMsg, setContactMsg] = useState('');
  const [contactSent, setContactSent] = useState(false);

  const safeCategories = Array.isArray(categories) ? categories : [];
  const categoryGroups = useMemo(() => {
    return ['ALL', ...Array.from(new Set(safeCategories.map((cat) => cat.category).filter(Boolean))).sort()];
  }, [safeCategories]);

  const filteredTypes = useMemo(() => {
    const q = typeSearch.trim().toLowerCase();
    return safeCategories.filter((cat) => {
      if (typeFilter !== 'ALL' && cat.category !== typeFilter) return false;
      if (q) {
        const hay = [cat.category, cat.subcategory, cat.department_name, cat.category_id].filter(Boolean).join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [safeCategories, typeSearch, typeFilter]);

  const pageSize = 10;
  const totalPages = Math.max(1, Math.ceil(filteredTypes.length / pageSize));
  const pagedTypes = filteredTypes.slice((typePage - 1) * pageSize, typePage * pageSize);

  const openTypeDetail = (cat) => {
    setSelectedType(cat);
    setPage('type-detail');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleContactSubmit = (e) => {
    e.preventDefault();
    if (!contactName.trim() || !contactMsg.trim()) return;
    setContactSent(true);
    setContactName('');
    setContactEmail('');
    setContactMsg('');
  };

  return (
    <div
      className="ux4g-scope min-h-screen flex flex-col bg-[#F4F7F7] text-[#1A1A1A]"
      style={{
        fontFamily: 'var(--ux4g-font-family-base, "Noto Sans Devanagari", system-ui, sans-serif)',
      }}
    >
      {/* Top Utility Bar */}
      <div className="w-full py-2.5 px-4 sm:px-8 text-xs bg-[#05333A] text-white border-b border-white/10 no-print">
        <div className="max-w-[1280px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <a href="#main-content" className="sr-only focus:not-sr-only underline font-semibold text-white">
              {c.skip}
            </a>
            <span className="truncate opacity-95 font-medium">
              {c.portalName} · <strong className="text-[#E8C15A] font-semibold">{c.demoNotice}</strong>
            </span>
            <button
              type="button"
              aria-expanded={showAboutBar}
              onClick={() => setShowAboutBar((v) => !v)}
              className="inline-flex items-center gap-1 font-bold hover:underline cursor-pointer text-white"
            >
              <span>{c.aboutPortal}</span>
              <ChevronDown size={13} aria-hidden="true" />
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div role="group" aria-label="Language" className="inline-flex items-center gap-1.5">
              <Globe size={13} aria-hidden="true" />
              {[['en', 'English'], ['mr', 'मराठी'], ['hi', 'हिंदी']].map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  aria-pressed={lang === code}
                  onClick={() => setLang(code)}
                  className={`px-2 py-0.5 rounded-sm text-xs cursor-pointer transition-colors ${
                    lang === code
                      ? 'bg-[#E8C15A] text-[#073B3E] font-bold'
                      : 'text-white hover:bg-white/10 font-medium'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setPage('types')}
              className="hidden sm:inline-flex items-center gap-1 text-xs font-semibold cursor-pointer text-white hover:underline"
            >
              <span>{c.departments}</span>
            </button>

            <button
              type="button"
              onClick={() => setPage('types')}
              className="inline-flex items-center gap-1 text-xs font-semibold cursor-pointer text-white hover:underline"
            >
              <Search size={13} aria-hidden="true" />
              <span>{c.search}</span>
            </button>

            <div className="inline-flex items-center border border-white/30 rounded-sm overflow-hidden" role="group" aria-label="Text size">
              {[{ id: 'sm', label: 'A-' }, { id: 'md', label: 'A' }, { id: 'lg', label: 'A+' }].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  aria-pressed={fontScale === opt.id}
                  onClick={() => setFontScale(opt.id)}
                  className={`px-2 py-0.5 text-xs font-bold cursor-pointer ${
                    fontScale === opt.id ? 'bg-[#E8C15A] text-[#073B3E]' : 'text-white hover:bg-white/10'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              aria-pressed={theme === 'dark'}
              aria-label={theme === 'dark' ? c.lightMode : c.darkMode}
              onClick={toggleTheme}
              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-sm border text-xs font-bold cursor-pointer ${
                theme === 'dark'
                  ? 'bg-[#E8C15A] text-[#073B3E] border-[#E8C15A]'
                  : 'border-white/30 text-white hover:bg-white/10'
              }`}
            >
              {theme === 'dark' ? <Sun size={13} aria-hidden="true" /> : <Moon size={13} aria-hidden="true" />}
              <span>{theme === 'dark' ? c.lightMode : c.darkMode}</span>
            </button>
          </div>
        </div>

        {showAboutBar && (
          <div className="mt-2 py-2.5 px-4 border-t border-white/20 text-xs max-w-[1280px] mx-auto text-white/95">
            {c.aboutText}
          </div>
        )}
      </div>

      {/* Institutional Header with NMC Logo */}
      <header className="w-full bg-white border-b border-[#DCE3E3]">
        <div className="max-w-[1280px] mx-auto px-4 sm:px-8 py-4 flex flex-col md:flex-row items-center justify-between gap-4">
          <nav aria-label="Left navigation" className="flex items-center gap-8 text-sm font-semibold text-[#1A1A1A]">
            <button
              type="button"
              onClick={() => setPage('types')}
              className="cursor-pointer hover:text-[#073B3E] border-b-2 border-transparent hover:border-[#E8C15A] pb-0.5 transition-colors"
            >
              {c.typesAZ}
            </button>
            <button
              type="button"
              onClick={() => { setPage('home'); setTimeout(() => document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' }), 50); }}
              className="cursor-pointer hover:text-[#073B3E] border-b-2 border-transparent hover:border-[#E8C15A] pb-0.5 transition-colors"
            >
              {c.howToGuides}
            </button>
          </nav>

          {/* Centered NMC logo + wordmark */}
          <button
            type="button"
            onClick={() => setPage('home')}
            className="flex items-center gap-3 cursor-pointer"
          >
            <img
              src="/brand/nmc-logo.png"
              alt="Nanded Waghala City Municipal Corporation logo"
              width={44}
              height={44}
              className="w-11 h-11 rounded-sm object-contain bg-white p-0.5 border border-[#DCE3E3] flex-shrink-0"
            />
            <div className="flex flex-col items-start">
              <span
                className="text-2xl font-bold tracking-[0.12em] uppercase text-[#073B3E]"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                SamadhanAI
              </span>
              <span className="text-[11px] uppercase tracking-widest text-[#556466]">{c.district}</span>
            </div>
          </button>

          <nav aria-label="Right navigation" className="flex flex-wrap items-center justify-center gap-5 text-sm font-semibold text-[#1A1A1A]">
            <button
              type="button"
              onClick={() => setPage('types')}
              className="cursor-pointer hover:text-[#073B3E] border-b-2 border-transparent hover:border-[#E8C15A] pb-0.5 transition-colors"
            >
              {c.departments}
            </button>
            <button
              type="button"
              onClick={() => setPage('contact')}
              className="cursor-pointer hover:text-[#073B3E] border-b-2 border-transparent hover:border-[#E8C15A] pb-0.5 transition-colors"
            >
              {c.contactUs}
            </button>
            <button
              type="button"
              onClick={onSignIn || onTrackComplaint}
              className="px-4 py-2 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-xs font-bold uppercase tracking-wider cursor-pointer transition shadow-sm"
            >
              {c.signIn}
            </button>
          </nav>
        </div>
      </header>

      <main id="main-content" className="flex-1 w-full">
        {page === 'home' && (
          <>
            {/* Restored Split Overlapping Hero Banner: large photo left, white welcome card overlapping right tree edge, teal/green panel right. Never covers "नांदेड वाघाळा शहर महानगरपालिका" on desktop or phone. */}
            <section className="relative w-full overflow-hidden bg-[#0A3A40] lg:min-h-[450px] lg:flex lg:items-center border-b-4 border-[#E8C15A]">
              {/* Desktop: Large full-bleed building image on left (0%..67%) with right rotunda kept left of the overlapping card */}
              <div className="hidden lg:block absolute inset-y-0 left-0 w-[67%]">
                <img
                  src="/brand/nmc-building.jpg"
                  alt={c.heroImgAlt}
                  className="w-full h-full object-cover object-[78%_48%]"
                />
              </div>

              {/* Desktop: Deep teal/green panel on the right */}
              <div className="hidden lg:block absolute inset-y-0 right-0 w-[33%] bg-[#073B3E]" />

              {/* Mobile & Tablet (<lg): Full-width uncropped building photo above; card slightly overlaps bottom wall edge only so building signage stays 100% clear */}
              <div className="lg:hidden w-full bg-[#05333A]">
                <img
                  src="/brand/nmc-building.jpg"
                  alt={c.heroImgAlt}
                  className="w-full h-auto block object-cover"
                />
              </div>

              {/* Overlapping White Welcome Card */}
              <div className="relative z-10 w-full max-w-[1360px] mx-auto px-4 sm:px-8 -mt-4 pb-8 lg:mt-0 lg:py-12 flex justify-end">
                <div className="w-full lg:w-[37%] bg-white text-[#1A1A1A] p-6 sm:p-8 lg:p-10 rounded-sm shadow-xl border border-[#DCE3E3] border-l-4 border-l-[#F4C542]">
                  <h1
                    className="text-3xl sm:text-4xl font-bold leading-tight text-[#073B3E]"
                    style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
                  >
                    {c.heroTitle}
                  </h1>
                  <p className="mt-3 text-base leading-relaxed text-[#4A5B5E]">
                    {c.heroSub}
                  </p>
                  <div className="mt-6 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      onClick={() => onLodgeComplaint('')}
                      className="group inline-flex items-center gap-2.5 px-5 py-3 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold text-xs uppercase tracking-[0.12em] cursor-pointer transition min-h-[48px] shadow-sm"
                    >
                      <span>{c.lodgeCta}</span>
                      <ArrowRight size={16} className="transition-transform duration-150 group-hover:translate-x-1" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={onTrackComplaint}
                      className="inline-flex items-center px-5 py-3 rounded-sm border border-[#073B3E] text-[#073B3E] hover:bg-[#073B3E] hover:text-white text-sm font-bold cursor-pointer transition min-h-[48px]"
                    >
                      {c.trackCta}
                    </button>
                  </div>
                </div>
              </div>
            </section>

            {/* Quick Services (6 cards) */}
            <section className="max-w-[1200px] mx-auto px-4 sm:px-8 pt-10 pb-2">
              <div className="flex items-center gap-3 mb-5">
                <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                <h2 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {c.quickServices}
                </h2>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {c.quickServicesList.map((qs) => (
                  <button
                    key={qs.id}
                    type="button"
                    onClick={() => {
                      if (qs.id === 'lodge') onLodgeComplaint('');
                      else if (qs.id === 'track') onTrackComplaint();
                      else if (qs.id === 'types' || qs.id === 'depts') setPage('types');
                      else if (qs.id === 'guide') document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' });
                      else if (qs.id === 'contact') setPage('contact');
                    }}
                    className="group p-4 border border-[#DCE3E3] border-l-4 border-l-transparent hover:border-[#E8C15A] hover:border-l-[#F4C542] hover:shadow-sm bg-white rounded-sm text-left cursor-pointer transition-all flex items-start justify-between gap-2"
                  >
                    <div>
                      <div className="text-sm font-bold text-[#073B3E]">{qs.title}</div>
                      <div className="text-xs text-[#556466] mt-1">{qs.desc}</div>
                    </div>
                    <ArrowRight size={15} className="mt-1 flex-shrink-0 text-[#E8C15A] opacity-70 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all" aria-hidden="true" />
                  </button>
                ))}
              </div>
            </section>

            {/* Complaint types (8 popular tiles) */}
            <section className="max-w-[1200px] mx-auto px-4 sm:px-8 py-12">
              <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
                <div className="flex items-center gap-3">
                  <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                  <h2 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                    {c.complaintTypesTitle}
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setPage('types')}
                  className="text-sm font-bold text-[#073B3E] underline hover:text-[#0A3A40] cursor-pointer"
                >
                  {c.browseAllTypes}
                </button>
              </div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {c.popularTiles.map((tile) => {
                  const Icon = TILE_ICONS[tile.id] || MoreHorizontal;
                  return (
                    <button
                      key={tile.id}
                      type="button"
                      onClick={() => onLodgeComplaint(tile.id)}
                      className="group p-5 rounded-sm bg-white border border-[#DCE3E3] hover:border-[#E8C15A] hover:shadow-sm text-left flex flex-col gap-2 cursor-pointer transition-all"
                    >
                      <span className="w-10 h-10 rounded-sm bg-[#F2F6F6] border border-[#DCE3E3] text-[#073B3E] flex items-center justify-center transition-colors group-hover:bg-[#E8C15A] group-hover:text-[#073B3E]">
                        <Icon size={19} aria-hidden="true" />
                      </span>
                      <span className="text-base font-bold text-[#073B3E]">{tile.title}</span>
                      <span className="text-xs text-[#556466] leading-snug">{tile.desc}</span>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* How it works */}
            <section
              id="how-it-works"
              className="w-full py-12 px-4 sm:px-8 border-y bg-white border-[#DCE3E3]"
            >
              <div className="max-w-[1200px] mx-auto">
                <div className="flex items-center gap-3 mb-6">
                  <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                  <h2 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                    {c.howItWorksTitle}
                  </h2>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                  {c.howItWorksSteps.map((s) => (
                    <div
                      key={s.num}
                      className="p-5 rounded-sm bg-[#F4F7F7] border border-[#DCE3E3] space-y-2"
                    >
                      <span className="inline-block px-2.5 py-0.5 rounded-sm bg-[#E8C15A] text-[#073B3E] text-xs font-bold">
                        {c.stepWord} {s.num}
                      </span>
                      <h3 className="text-base font-bold text-[#073B3E]">{s.title}</h3>
                      <p className="text-sm text-[#4A5B5E] leading-relaxed">{s.desc}</p>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Notices (2 cards) + Sensitive Complaints Alert */}
            <section className="max-w-[1200px] mx-auto px-4 sm:px-8 py-12 space-y-6">
              <div className="flex items-center gap-3">
                <span className="w-1.5 h-7 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
                <h2 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {c.noticesTitle}
                </h2>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {c.notices.map((n, i) => (
                  <article
                    key={i}
                    className="p-5 rounded-sm bg-white border border-[#DCE3E3] border-l-4 border-l-[#073B3E] space-y-2"
                  >
                    <span className="text-xs font-bold text-[#8A5A00]">{n.date}</span>
                    <h3 className="text-base font-bold text-[#073B3E]">{n.title}</h3>
                    <p className="text-sm text-[#4A5B5E] leading-relaxed">{n.text}</p>
                  </article>
                ))}
              </div>
              <div role="note" className="p-4 rounded-sm bg-[#FFFBEB] border border-[#E8C15A] text-sm text-[#1A1A1A]">
                <strong className="text-[#8A5A00]">{c.sensitiveTitle} </strong>
                {c.sensitiveText}
              </div>
            </section>
          </>
        )}

        {page === 'types' && (
          <section className="max-w-[1200px] mx-auto px-4 sm:px-8 py-10 space-y-6">
            <nav aria-label="Breadcrumb" className="text-xs flex items-center gap-2 text-[#556466]">
              <button type="button" onClick={() => setPage('home')} className="underline cursor-pointer">{c.homeCrumb}</button>
              <span>/</span>
              <span>{c.typesAZ}</span>
            </nav>

            <div className="flex items-center gap-3">
              <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
              <h1 className="text-3xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {c.typesAZ}
              </h1>
            </div>

            <div className="flex flex-wrap gap-2">
              {c.quickChips.map((chip) => (
                <button
                  key={chip.q}
                  type="button"
                  onClick={() => { setTypeSearch(chip.q); setTypePage(1); }}
                  className="px-3 py-1.5 rounded-sm border border-[#DCE3E3] bg-white hover:border-[#E8C15A] text-[#073B3E] text-xs font-bold cursor-pointer"
                >
                  {chip.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <input
                type="text"
                aria-label={c.searchPh}
                value={typeSearch}
                onChange={(e) => { setTypeSearch(e.target.value); setTypePage(1); }}
                placeholder={c.searchPh}
                className="sm:col-span-2 min-h-[44px] px-3 py-2 border border-[#DCE3E3] bg-white rounded-sm"
              />
              <select
                aria-label={c.allCategoriesOpt}
                value={typeFilter}
                onChange={(e) => { setTypeFilter(e.target.value); setTypePage(1); }}
                className="min-h-[44px] px-3 py-2 border border-[#DCE3E3] bg-white rounded-sm"
              >
                {categoryGroups.map((g) => <option key={g} value={g}>{g === 'ALL' ? c.allCategoriesOpt : g}</option>)}
              </select>
            </div>

            {pagedTypes.length === 0 ? (
              <p className="text-sm text-[#556466]">{c.noTypesMatch}</p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {pagedTypes.map((cat) => (
                  <button
                    key={cat.category_id}
                    type="button"
                    onClick={() => openTypeDetail(cat)}
                    className="p-5 rounded-sm bg-white border border-[#DCE3E3] hover:border-[#E8C15A] text-left space-y-1 cursor-pointer transition-colors"
                  >
                    <div className="text-xs font-bold uppercase text-[#556466]">{cat.category}</div>
                    <div className="text-base font-bold text-[#073B3E]">
                      {cat.subcategory || cat.category}
                    </div>
                    <div className="text-xs text-[#556466]">
                      {c.deptPrefix} {cat.department_name || cat.department_id} · {c.targetPrefix} {cat.sla_days || 7} {c.daysUnit}
                    </div>
                  </button>
                ))}
              </div>
            )}

            <nav aria-label="Pagination" className="flex items-center justify-between pt-4 border-t border-[#DCE3E3]">
              <span className="text-xs text-[#556466]">{c.pageOf(typePage, totalPages, filteredTypes.length)}</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={typePage <= 1}
                  onClick={() => setTypePage((p) => p - 1)}
                  className="px-3.5 py-2 rounded-sm border border-[#DCE3E3] bg-white text-[#073B3E] text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {c.previous}
                </button>
                <button
                  type="button"
                  disabled={typePage >= totalPages}
                  onClick={() => setTypePage((p) => p + 1)}
                  className="px-3.5 py-2 rounded-sm border border-[#DCE3E3] bg-white text-[#073B3E] text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {c.next}
                </button>
              </div>
            </nav>
          </section>
        )}

        {page === 'type-detail' && selectedType && (
          <section className="max-w-[900px] mx-auto px-4 sm:px-8 py-10 space-y-6">
            <nav aria-label="Breadcrumb" className="text-xs flex items-center gap-2 text-[#556466]">
              <button type="button" onClick={() => setPage('home')} className="underline cursor-pointer">{c.homeCrumb}</button>
              <span>/</span>
              <button type="button" onClick={() => setPage('types')} className="underline cursor-pointer">{c.typesAZ}</button>
              <span>/</span>
              <span>{selectedType.subcategory || selectedType.category}</span>
            </nav>

            <div className="flex items-center gap-3">
              <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
              <h1 className="text-3xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {selectedType.subcategory || selectedType.category}
              </h1>
            </div>

            <table className="w-full text-sm border border-[#DCE3E3] bg-white">
              <tbody>
                <tr className="border-b border-[#DCE3E3]">
                  <th className="p-3 text-left font-bold w-56 bg-[#F2F6F6] text-[#073B3E]">{c.catLabel}</th>
                  <td className="p-3">{selectedType.category}</td>
                </tr>
                <tr className="border-b border-[#DCE3E3]">
                  <th className="p-3 text-left font-bold w-56 bg-[#F2F6F6] text-[#073B3E]">{c.respDeptLabel}</th>
                  <td className="p-3">{selectedType.department_name || selectedType.department_id}</td>
                </tr>
                <tr className="border-b border-[#DCE3E3]">
                  <th className="p-3 text-left font-bold w-56 bg-[#F2F6F6] text-[#073B3E]">{c.targetTimeLabel}</th>
                  <td className="p-3">{selectedType.sla_days || 7} {c.daysUnit}</td>
                </tr>
              </tbody>
            </table>

            {(selectedType.sensitive || selectedType.identity_hiding) && (
              <div className="p-4 rounded-sm border border-[#E8C15A] bg-[#FFFBEB] text-sm">
                {c.sensitiveDetailAlert}
              </div>
            )}

            <button
              type="button"
              onClick={() => onLodgeComplaint(selectedType.category)}
              className="px-6 py-3 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold cursor-pointer min-h-[48px] shadow-sm"
            >
              {c.lodgeThisBtn}
            </button>
          </section>
        )}

        {page === 'contact' && (
          <section className="max-w-[900px] mx-auto px-4 sm:px-8 py-10 space-y-6">
            <nav aria-label="Breadcrumb" className="text-xs flex items-center gap-2 text-[#556466]">
              <button type="button" onClick={() => setPage('home')} className="underline cursor-pointer">{c.homeCrumb}</button>
              <span>/</span>
              <span>{c.contactUs}</span>
            </nav>
            <div className="flex items-center gap-3">
              <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
              <h1 className="text-3xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {c.contactUs}
              </h1>
            </div>

            {contactSent && (
              <div role="status" className="p-4 rounded-sm border border-[#B7D7C8] bg-[#F0F7F4] text-[#14533D] text-sm font-semibold">
                {c.contactSentAlert}
              </div>
            )}

            <form onSubmit={handleContactSubmit} className="space-y-4 border border-[#DCE3E3] bg-white p-6 rounded-sm">
              <div>
                <label htmlFor="c-name" className="block text-sm font-bold mb-1 text-[#073B3E]">{c.fullNameReq}</label>
                <input id="c-name" required value={contactName} onChange={(e) => setContactName(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white" />
              </div>
              <div>
                <label htmlFor="c-email" className="block text-sm font-bold mb-1 text-[#073B3E]">{c.emailOpt}</label>
                <input id="c-email" type="email" value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} className="w-full min-h-[44px] px-3 py-2 border border-[#DCE3E3] rounded-sm bg-white" />
              </div>
              <div>
                <label htmlFor="c-msg" className="block text-sm font-bold mb-1 text-[#073B3E]">{c.msgReq}</label>
                <textarea id="c-msg" required rows={4} value={contactMsg} onChange={(e) => setContactMsg(e.target.value)} className="w-full p-3 border border-[#DCE3E3] rounded-sm bg-white" />
              </div>
              <button type="submit" className="px-5 py-2.5 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] font-bold cursor-pointer min-h-[44px]">
                {c.sendMsgBtn}
              </button>
            </form>
          </section>
        )}

        {page === 'sitemap' && (
          <section className="max-w-[900px] mx-auto px-4 sm:px-8 py-10 space-y-6">
            <nav aria-label="Breadcrumb" className="text-xs flex items-center gap-2 text-[#556466]">
              <button type="button" onClick={() => setPage('home')} className="underline cursor-pointer">{c.homeCrumb}</button>
              <span>/</span>
              <span>{c.sitemapTitle}</span>
            </nav>
            <div className="flex items-center gap-3">
              <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
              <h1 className="text-3xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {c.sitemapTitle}
              </h1>
            </div>
            <ul className="space-y-2 text-sm underline bg-white border border-[#DCE3E3] p-6 rounded-sm text-[#073B3E]">
              <li><button type="button" onClick={() => setPage('home')} className="cursor-pointer">{c.homeCrumb}</button></li>
              <li><button type="button" onClick={() => setPage('types')} className="cursor-pointer">{c.typesAZ} ({safeCategories.length})</button></li>
              <li><button type="button" onClick={() => setPage('contact')} className="cursor-pointer">{c.contactUs}</button></li>
              <li><button type="button" onClick={() => onLodgeComplaint('')} className="cursor-pointer">{c.lodgeCta}</button></li>
              <li><button type="button" onClick={onTrackComplaint} className="cursor-pointer">{c.trackCta}</button></li>
              <li><button type="button" onClick={onOfficerLogin} className="cursor-pointer">{c.officerAdminLogin}</button></li>
              <li><button type="button" onClick={() => setActiveInfo('faq')} className="cursor-pointer">{c.helpFaqs}</button></li>
              <li><button type="button" onClick={() => setActiveInfo('accessibility')} className="cursor-pointer">{c.accessibilityStmt}</button></li>
              <li><button type="button" onClick={() => setActiveInfo('privacy')} className="cursor-pointer">{c.privacyNotice}</button></li>
              <li><button type="button" onClick={() => setActiveInfo('policies')} className="cursor-pointer">{c.policiesTerms}</button></li>
            </ul>
          </section>
        )}
      </main>

      {/* Footer */}
      <footer className="w-full py-10 px-4 sm:px-8 mt-auto bg-[#05333A] text-white border-t-4 border-[#E8C15A]">
        <div className="max-w-[1280px] mx-auto grid grid-cols-1 md:grid-cols-2 gap-8 pb-6 border-b border-white/20">
          <div className="space-y-2 text-sm">
            <h2 className="text-base font-bold text-white">{c.footerHelpHeading}</h2>
            <p className="inline-flex items-center gap-2 text-xs text-white/90">
              <Phone size={13} aria-hidden="true" /> {c.footerHelpline}
            </p>
            <p className="inline-flex items-center gap-2 text-xs text-white/90 block">
              <Clock size={13} aria-hidden="true" /> {c.footerHours}
            </p>
            <button
              type="button"
              onClick={() => setPage('contact')}
              className="inline-flex items-center gap-1.5 text-xs font-bold underline cursor-pointer text-[#E8C15A] hover:text-white"
            >
              <Mail size={13} aria-hidden="true" /> {c.footerSendMsg}
            </button>
          </div>

          <div className="space-y-2 text-sm">
            <h2 className="text-base font-bold text-white">{c.district}</h2>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-xs underline text-white/90">
              <li><button type="button" onClick={() => setPage('types')} className="cursor-pointer hover:text-[#E8C15A]">{c.departments}</button></li>
              <li><button type="button" onClick={() => setPage('types')} className="cursor-pointer hover:text-[#E8C15A]">{c.complaintTypesTitle}</button></li>
              <li><button type="button" onClick={() => setPage('home')} className="cursor-pointer hover:text-[#E8C15A]">{c.noticesTitle}</button></li>
              <li><button type="button" onClick={() => setPage('sitemap')} className="cursor-pointer hover:text-[#E8C15A]">{c.sitemapTitle}</button></li>
            </ul>
          </div>
        </div>

        <div className="max-w-[1280px] mx-auto pt-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-white/85">
          <p>{c.footerDisclaimer}</p>
          <div className="flex flex-wrap gap-4 underline">
            <button type="button" onClick={() => setActiveInfo('accessibility')} className="cursor-pointer hover:text-[#E8C15A]">{c.footerAcc}</button>
            <button type="button" onClick={() => setActiveInfo('privacy')} className="cursor-pointer hover:text-[#E8C15A]">{c.footerPrivacy}</button>
            <button type="button" onClick={() => setActiveInfo('policies')} className="cursor-pointer hover:text-[#E8C15A]">{c.footerTerms}</button>
            <button type="button" onClick={() => setPage('sitemap')} className="cursor-pointer hover:text-[#E8C15A]">{c.sitemapTitle}</button>
          </div>
        </div>
      </footer>

      <InfoPagesModal pageKey={activeInfo} onClose={() => setActiveInfo(null)} />
    </div>
  );
}
