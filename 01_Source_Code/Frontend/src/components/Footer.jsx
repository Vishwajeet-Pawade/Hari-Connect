import React, { useState } from 'react';
import InfoPagesModal from './InfoPagesModal';
import { useUi } from '../context/UiContext';
import { HELPLINE_CONTACT } from '../data/helpFaq';

const FOOTER_I18N = {
  en: {
    subtitle: 'Hackathon prototype (demo) - not an official government website. Nanded District Public Grievance Prototype.',
    helplineLbl: 'Helpline:',
    browsers: 'Supported browsers: Chrome, Edge, Firefox, Safari (desktop & mobile). Use browser Print (Ctrl+P) for A4 copy.',
    version: 'Last updated: 27 Dec 2026 | Version 2.0 (Demo)',
    links: {
      about: 'About',
      faq: 'Help / FAQs',
      contact: 'Contact & Helpline',
      accessibility: 'Accessibility Statement',
      policies: 'Website Policies',
      privacy: 'Privacy Notice',
    },
  },
  mr: {
    subtitle: 'हॅकाथॉन प्रोटोटाइप (डेमो) - ही अधिकृत शासकीय वेबसाइट नाही. नांदेड जिल्हा सार्वजनिक तक्रार निवारण प्रोटोटाइप.',
    helplineLbl: 'हेल्पलाइन:',
    browsers: 'समर्थित ब्राउझर: Chrome, Edge, Firefox, Safari. A4 प्रतीसाठी प्रिंट (Ctrl+P) वापरा.',
    version: 'अद्ययावत: २७ डिसेंबर २०२६ | आवृत्ती २.० (डेमो)',
    links: {
      about: 'पोर्टलबद्दल',
      faq: 'मदत / सामान्य प्रश्न',
      contact: 'संपर्क व हेल्पलाइन',
      accessibility: 'सुलभता निवेदन',
      policies: 'वेबसाइट धोरणे',
      privacy: 'गोपनीयता सूचना',
    },
  },
  hi: {
    subtitle: 'हैकाथॉन प्रोटोटाइप (डेमो) - यह आधिकारिक सरकारी वेबसाइट नहीं है। नांदेड़ जिला जनशिकायत निवारण प्रोटोटाइप।',
    helplineLbl: 'हेल्पलाइन:',
    browsers: 'समर्थित ब्राउज़र: Chrome, Edge, Firefox, Safari। A4 प्रति के लिए प्रिंट (Ctrl+P) उपयोग करें।',
    version: 'अद्यतन: 27 दिसंबर 2026 | संस्करण 2.0 (डेमो)',
    links: {
      about: 'परिचय',
      faq: 'सहायता / सामान्य प्रश्न',
      contact: 'संपर्क व हेल्पलाइन',
      accessibility: 'सुगम्यता विवरण',
      policies: 'वेबसाइट नीतियां',
      privacy: 'गोपनीयता सूचना',
    },
  },
};

export default function Footer() {
  const { lang, openHelp } = useUi();
  const f = FOOTER_I18N[lang] || FOOTER_I18N.en;
  const [activeInfoPage, setActiveInfoPage] = useState(null);

  const linkKeys = ['about', 'faq', 'contact', 'accessibility', 'policies', 'privacy'];

  return (
    <footer className="bg-white border-t-2 border-[#05333A] text-[#1A1A1A] mt-12 no-print">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-300 pb-5">
          <div>
            <div className="text-lg font-bold text-[#05333A]">SamadhanAI</div>
            <p className="text-xs text-[#4B5563] mt-0.5">{f.subtitle}</p>
            <p className="text-xs text-[#05333A] font-semibold mt-1">
              {f.helplineLbl} {HELPLINE_CONTACT.phone} · {HELPLINE_CONTACT.email}
            </p>
          </div>
          <nav aria-label="Footer links" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            {linkKeys.map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => (key === 'faq' && openHelp ? openHelp() : setActiveInfoPage(key))}
                className="min-h-[44px] text-[#05333A] hover:underline font-semibold cursor-pointer"
              >
                {f.links[key]}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-[#4B5563]">
          <p>{f.browsers}</p>
          <p className="tabular-nums">{f.version}</p>
        </div>
      </div>

      <InfoPagesModal pageKey={activeInfoPage} onClose={() => setActiveInfoPage(null)} />
    </footer>
  );
}
