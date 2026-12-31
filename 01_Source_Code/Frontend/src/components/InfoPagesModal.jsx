import React, { useEffect } from 'react';
import { X } from 'lucide-react';
import { useUi } from '../context/UiContext';

const INFO_PAGES_I18N = {
  en: {
    close: 'Close',
    about: {
      title: 'About SamadhanAI',
      sections: [
        {
          heading: 'Purpose',
          body: 'SamadhanAI is a demonstration public grievance redressal portal for Nanded District. It shows how citizens can lodge civic complaints in Marathi, Hindi, or English, track progress step by step, and confirm whether an issue has been resolved.',
        },
        {
          heading: 'Demonstration Notice',
          body: 'This is a demonstration system — not an official government portal. It does not submit real statutory filings.',
        },
        {
          heading: 'How Sensitive Complaints Are Handled',
          body: 'Complaints involving harassment, threats, safety, or bribery are marked as protected and routed strictly for private human officer review. Reporter identity and exact location details are masked.',
        },
      ],
    },
    faq: {
      title: 'Help & Frequently Asked Questions',
      sections: [
        {
          heading: 'Who can lodge a complaint?',
          body: 'Any citizen can register with a mobile number and password (or Phone + OTP in demo mode) to lodge and track complaints. Guests can browse public community issues, read FAQs, and track a complaint with its ID and last 4 phone digits.',
        },
        {
          heading: 'Which languages are supported?',
          body: 'You can switch the interface and submit complaints in Marathi (मराठी), Hindi (हिंदी), and English using the language selector in the top utility bar.',
        },
        {
          heading: 'How do I confirm or dispute a fix?',
          body: 'When an officer marks a complaint as fixed, open Track Complaint and choose "Yes, it is fixed" to close it, or "No, not fixed" with a short reason to reopen it for review.',
        },
        {
          heading: 'What happens if my complaint is flagged?',
          body: 'Flagged complaints are held safely for human review — never deleted. You can edit the complaint text or add location/photo on the same ticket ID.',
        },
      ],
    },
    contact: {
      title: 'Contact & Helpline',
      sections: [
        {
          heading: 'Demo Grievance Helpline',
          body: 'Helpline (Demo): 1800-233-0199\nScope: Nanded District Demonstration Prototype\nSupport Email: demo-dept@example.invalid\nOffice Hours: Monday – Friday, 09:45 AM – 06:15 PM (IST)',
        },
        {
          heading: 'Official Government Services',
          body: 'For real statutory grievances, please use your state or national official public grievance portal.',
        },
      ],
    },
    accessibility: {
      title: 'Accessibility Statement',
      sections: [
        {
          heading: 'Standards & Controls',
          body: 'Includes top utility bar controls: Skip to main content, text size (A-, A, A+), Light/Dark theme, keyboard focus outlines, semantic landmarks, and minimum 44px touch targets.',
        },
        {
          heading: 'Languages & Offline Fonts',
          body: 'Noto Sans Devanagari is bundled locally so Marathi and Hindi scripts remain clear and readable even offline.',
        },
      ],
    },
    policies: {
      title: 'Website Policies',
      sections: [
        {
          heading: 'Terms of Use',
          body: 'This website is provided strictly as a technical demonstration. Do not submit confidential legal records or real emergencies.',
        },
        {
          heading: 'Printing & Browsers',
          body: 'Supported on Chrome, Edge, Firefox, and Safari. Use Ctrl+P to print clean A4 summaries.',
        },
      ],
    },
    privacy: {
      title: 'Privacy Notice',
      sections: [
        {
          heading: 'Data Minimization & Masking',
          body: 'Public community feeds never expose citizen names, phone numbers, exact addresses, GPS coordinates, or photos. Sensitive complaints automatically mask reporter identity and locality.',
        },
        {
          heading: 'Local Preferences',
          body: 'Selected language, font scale, and Light/Dark theme are stored in localStorage only.',
        },
      ],
    },
  },
  mr: {
    close: 'बंद करा',
    about: {
      title: 'समाधानAI बद्दल माहिती',
      sections: [
        {
          heading: 'उद्देश',
          body: 'समाधानAI हे नांदेड जिल्ह्यासाठी नागरी तक्रार निवारण पोर्टलचे नमुना प्रात्यक्षिक आहे. नागरिक मराठी, हिंदी किंवा इंग्रजीत तक्रार नोंदवून प्रगती ट्रॅक करू शकतात आणि काम पूर्ण झाल्याची खात्री करू शकतात.',
        },
        {
          heading: 'डेमो सूचना',
          body: 'ही एक नमुना प्रणाली आहे — अधिकृत शासकीय पोर्टल नाही.',
        },
        {
          heading: 'संवेदनशील तक्रारींची सुरक्षा',
          body: 'लाचखोरी, धमकी किंवा छळाशी संबंधित तक्रारी सुरक्षित ठेवून फक्त अधिकारी तपासणीसाठी पाठवल्या जातात. तक्रारदाराचे नाव, फोन व नेमके ठिकाण लपवले जाते.',
        },
      ],
    },
    faq: {
      title: 'मदत व सामान्य प्रश्न',
      sections: [
        {
          heading: 'तक्रार कोण नोंदवू शकते?',
          body: 'कोणताही नागरिक मोबाइल क्रमांक व पासवर्ड (किंवा OTP) वापरून तक्रार नोंदवू शकतो. अतिथी (Guest) मोडमध्ये सार्वजनिक तक्रारी आणि क्रमांक + शेवटचे ४ अंक टाकून स्थिती पाहता येते.',
        },
        {
          heading: 'कोणत्या भाषा उपलब्ध आहेत?',
          body: 'वरच्या पट्टीवरून तुम्ही मराठी, हिंदी किंवा इंग्रजी भाषा निवडू शकता आणि त्याच भाषेत तक्रार नोंदवू शकता.',
        },
        {
          heading: 'समस्या सुटल्याची पुष्टी किंवा तक्रार पुन्हा कशी उघडायची?',
          body: 'अधिकाऱ्याने काम पूर्ण नोंदवल्यावर "तक्रार ट्रॅक करा" मध्ये जाऊन "होय, दुरुस्त झाले" किंवा "नाही, दुरुस्त झालेले नाही" निवडा.',
        },
        {
          heading: 'माझी तक्रार तपासणीसाठी थांबवली गेली तर?',
          body: 'ती कधीही रद्द होत नाही; अधिकारी तपासणीसाठी सुरक्षित राहते व तुम्ही त्याच क्रमांकावर तपशील किंवा ठिकाण सुधारून पुन्हा पाठवू शकता.',
        },
      ],
    },
    contact: {
      title: 'संपर्क व हेल्पलाइन',
      sections: [
        {
          heading: 'डेमो हेल्पलाइन कक्ष',
          body: 'हेल्पलाइन (डेमो): 1800-233-0199\nकार्यक्षेत्र: नांदेड जिल्हा नमुना प्रणाली\nईमेल: demo-dept@example.invalid\nकार्यालय वेळ: सोमवार – शुक्रवार, सकाळी ०९:४५ – सायंकाळी ०६:१५',
        },
        {
          heading: 'अधिकृत शासकीय सेवा',
          body: 'खऱ्या शासकीय तक्रारींसाठी कृपया अधिकृत राज्य किंवा केंद्रीय तक्रार पोर्टलचा वापर करा.',
        },
      ],
    },
    accessibility: {
      title: 'सुलभता निवेदन',
      sections: [
        {
          heading: 'मानके व सुविधा',
          body: 'वरच्या पट्टीवर अक्षर आकार (A-, A, A+), उच्च कॉन्ट्रास्ट मोड, कीबोर्ड नेव्हिगेशन आणि ४४px बटणे उपलब्ध आहेत.',
        },
        {
          heading: 'मराठी व हिंदी फॉन्ट',
          body: 'Noto Sans Devanagari फॉन्ट स्थानिक पातळीवर जोडलेला असल्याने मराठी व हिंदी मजकूर स्पष्ट दिसतो.',
        },
      ],
    },
    policies: {
      title: 'वेबसाइट धोरणे',
      sections: [
        {
          heading: 'वापर अटी',
          body: 'ही प्रणाली केवळ तांत्रिक प्रात्यक्षिकासाठी आहे. वैयक्तिक गोपनीय किंवा आपत्कालीन तक्रारी येथे देऊ नयेत.',
        },
        {
          heading: 'प्रिंट व ब्राउझर',
          body: 'Chrome, Edge, Firefox आणि Safari वर चालते. A4 प्रतीसाठी Ctrl+P वापरा.',
        },
      ],
    },
    privacy: {
      title: 'गोपनीयता सूचना',
      sections: [
        {
          heading: 'माहिती संरक्षण',
          body: 'परिसर तक्रारींमध्ये नाव, फोन, नेमका पत्ता, GPS किंवा फोटो कधीही दाखवले जात नाहीत. संवेदनशील तक्रारींत ओळख आपोआप लपवली जाते.',
        },
        {
          heading: 'स्थानिक प्राधान्ये',
          body: 'निवडलेली भाषा, फॉन्ट आकार आणि कॉन्ट्रास्ट प्राधान्ये केवळ तुमच्या ब्राउझरमध्ये जतन केली जातात.',
        },
      ],
    },
  },
  hi: {
    close: 'बंद करें',
    about: {
      title: 'समाधानAI का परिचय',
      sections: [
        {
          heading: 'उद्देश्य',
          body: 'समाधानAI नांदेड़ जिले के लिए नागरिक शिकायत निवारण पोर्टल का एक डेमो है। नागरिक मराठी, हिंदी या अंग्रेज़ी में शिकायत दर्ज करके प्रगति ट्रैक कर सकते हैं।',
        },
        {
          heading: 'डेमो सूचना',
          body: 'यह एक प्रदर्शन प्रणाली है — कोई आधिकारिक सरकारी पोर्टल नहीं है।',
        },
        {
          heading: 'संवेदनशील शिकायतों की सुरक्षा',
          body: 'रिश्वत, धमकी या उत्पीड़न से जुड़ी शिकायतें मानवीय अधिकारी समीक्षा के लिए सुरक्षित रखी जाती हैं और पहचान व स्थान गोपनीय रखे जाते हैं।',
        },
      ],
    },
    faq: {
      title: 'सहायता व सामान्य प्रश्न',
      sections: [
        {
          heading: 'शिकायत कौन दर्ज कर सकता है?',
          body: 'कोई भी नागरिक मोबाइल नंबर व पासवर्ड (या OTP) से लॉग इन कर शिकायत दर्ज कर सकता है। अतिथि मोड में सार्वजनिक मुद्दे और नंबर + अंतिम 4 अंकों से स्थिति देखी जा सकती है।',
        },
        {
          heading: 'कौन-सी भाषाएं उपलब्ध हैं?',
          body: 'ऊपरी बार से आप मराठी, हिंदी या अंग्रेज़ी चुन सकते हैं और उसी भाषा में शिकायत दर्ज कर सकते हैं।',
        },
        {
          heading: 'समाधान की पुष्टि या पुनः खोलना कैसे करें?',
          body: 'अधिकारी द्वारा कार्य पूर्ण चिह्नित होने पर "शिकायत ट्रैक करें" में "हाँ, ठीक हो गया" या "नहीं, ठीक नहीं हुआ" चुनें।',
        },
        {
          heading: 'यदि मेरी शिकायत समीक्षा के लिए रोकी जाए तो?',
          body: 'यह कभी स्वतः हटाई नहीं जाती; आप उसी शिकायत क्रमांक पर विवरण या स्थान सुधारकर पुनः भेज सकते हैं।',
        },
      ],
    },
    contact: {
      title: 'संपर्क व हेल्पलाइन',
      sections: [
        {
          heading: 'डेमो हेल्पलाइन कक्ष',
          body: 'हेल्पलाइन (डेमो): 1800-233-0199\nकार्यक्षेत्र: नांदेड़ जिला डेमो प्रोटोटाइप\nईमेल: demo-dept@example.invalid\nकार्यालय समय: सोमवार – शुक्रवार, सुबह 09:45 – शाम 06:15',
        },
        {
          heading: 'आधिकारिक सरकारी सेवाएं',
          body: 'वास्तविक सरकारी शिकायतों के लिए कृपया आधिकारिक राज्य या राष्ट्रीय पोर्टल का उपयोग करें।',
        },
      ],
    },
    accessibility: {
      title: 'सुगम्यता विवरण',
      sections: [
        {
          heading: 'मानक व नियंत्रण',
          body: 'ऊपरी बार में फ़ॉन्ट आकार (A-, A, A+), उच्च कॉन्ट्रास्ट मोड, कीबोर्ड नेविगेशन और 44px टच लक्ष्य शामिल हैं।',
        },
        {
          heading: 'देवनागरी फ़ॉन्ट',
          body: 'मराठी और हिंदी की स्पष्ट पठनीयता के लिए Noto Sans Devanagari स्थानीय रूप से संलग्न है।',
        },
      ],
    },
    policies: {
      title: 'वेबसाइट नीतियां',
      sections: [
        {
          heading: 'उपयोग की शर्तें',
          body: 'यह वेबसाइट केवल तकनीकी प्रदर्शन के लिए है। वास्तविक आपातकालीन या गोपनीय कानूनी रिकॉर्ड दर्ज न करें।',
        },
        {
          heading: 'प्रिंट व ब्राउज़र',
          body: 'Chrome, Edge, Firefox और Safari पर समर्थित। A4 प्रिंट के लिए Ctrl+P उपयोग करें।',
        },
      ],
    },
    privacy: {
      title: 'गोपनीयता सूचना',
      sections: [
        {
          heading: 'डेटा गोपनीयता',
          body: 'सामुदायिक फ़ीड में नाम, फ़ोन, सटीक पता, GPS या फ़ोटो कभी नहीं दिखते। संवेदनशील शिकायतों में पहचान स्वतः छुपाई जाती है।',
        },
        {
          heading: 'स्थानीय प्राथमिकताएं',
          body: 'आपकी भाषा, फ़ॉन्ट आकार और कॉन्ट्रास्ट प्राथमिकताएं केवल ब्राउज़र के localStorage में सहेजी जाती हैं।',
        },
      ],
    },
  },
};

export default function InfoPagesModal({ pageKey, onClose }) {
  const { lang } = useUi();
  useEffect(() => {
    if (!pageKey) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && onClose) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [pageKey, onClose]);

  const pack = INFO_PAGES_I18N[lang] || INFO_PAGES_I18N.en;
  const page = pageKey ? pack[pageKey] : null;
  if (!page) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-labelledby="info-page-title"
    >
      <div className="fixed inset-0" onClick={onClose} aria-hidden="true" />
      <div className="relative bg-white border border-slate-300 rounded w-full max-w-2xl max-h-[88vh] flex flex-col">
        <div className="px-6 py-4 border-b border-slate-300 flex items-center justify-between gap-4 bg-[#05333A] text-white">
          <h2 id="info-page-title" className="text-base font-bold">{page.title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={pack.close}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded border border-white/30 text-white hover:bg-white/10 cursor-pointer"
          >
            <X size={18} />
          </button>
        </div>
        <div className="p-6 overflow-y-auto space-y-5 text-[#1A1A1A]">
          {page.sections.map((s) => (
            <section key={s.heading} className="space-y-1.5 border-b border-slate-200 pb-4 last:border-b-0 last:pb-0">
              <h3 className="text-sm font-bold text-[#05333A] uppercase tracking-wide">{s.heading}</h3>
              <p className="text-base leading-relaxed whitespace-pre-line">{s.body}</p>
            </section>
          ))}
        </div>
        <div className="px-6 py-3 border-t border-slate-300 bg-[#F7F8FA] flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-5 py-2 bg-[#05333A] hover:bg-[#0A3A40] text-white rounded text-sm font-bold cursor-pointer"
          >
            {pack.close}
          </button>
        </div>
      </div>
    </div>
  );
}
