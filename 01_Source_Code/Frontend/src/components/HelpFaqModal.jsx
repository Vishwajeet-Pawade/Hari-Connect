import React from 'react';
import { HelpCircle, Phone, Mail, Clock, ShieldCheck, X } from 'lucide-react';
import { useUi } from '../context/UiContext';
import { HELPLINE_CONTACT, getHelpFaqItems } from '../data/helpFaq';

export default function HelpFaqModal({ isOpen, onClose }) {
  const { lang } = useUi();
  if (!isOpen) return null;

  const locale = lang === 'mr' ? 'mr' : lang === 'hi' ? 'hi' : 'en';
  const items = getHelpFaqItems(locale);
  const title =
    locale === 'mr'
      ? 'मदत, सामान्य प्रश्न व हेल्पलाइन'
      : locale === 'hi'
        ? 'सहायता, सामान्य प्रश्न और हेल्पलाइन'
        : 'Help, Frequently Asked Questions & Helpline';
  const closeLabel = locale === 'mr' ? 'बंद करा' : locale === 'hi' ? 'बंद करें' : 'Close';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="global-help-faq-title"
      className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4"
    >
      <div className="bg-white w-full sm:max-w-2xl rounded-t-2xl sm:rounded-xl border border-slate-300 shadow-2xl overflow-hidden flex flex-col max-h-[88vh]">
        <div className="bg-civic-900 text-white px-5 py-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <HelpCircle className="w-5 h-5 text-slate-200 flex-shrink-0" aria-hidden="true" />
            <h2 id="global-help-faq-title" className="text-base font-bold text-white truncate">
              {title}
            </h2>
          </div>
          <button
            type="button"
            aria-label={closeLabel}
            onClick={onClose}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-lg text-slate-200 hover:text-white hover:bg-civic-800 cursor-pointer"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4">
          {/* Visible Helpline Card */}
          <div className="bg-civic-50 border border-civic-200 rounded-lg p-4 space-y-2 text-xs sm:text-sm text-slate-900">
            <div className="font-bold text-civic-950 flex items-center gap-2">
              <Phone className="w-4 h-4 text-accent-700" aria-hidden="true" />
              <span>{HELPLINE_CONTACT.phone}</span>
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-700">
              <span className="inline-flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-civic-700" aria-hidden="true" />
                <strong>{HELPLINE_CONTACT.email}</strong>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-civic-700" aria-hidden="true" />
                <span>{HELPLINE_CONTACT.hours[locale]}</span>
              </span>
            </div>
            <p className="text-xs text-slate-600 flex items-center gap-1.5 pt-1">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-700 flex-shrink-0" aria-hidden="true" />
              <span>{HELPLINE_CONTACT.disclaimer[locale]}</span>
            </p>
          </div>

          <div className="space-y-3">
            {items.map((item) => (
              <div key={item.q} className="p-4 rounded-lg bg-slate-50 border border-slate-200">
                <h3 className="font-bold text-slate-900 text-sm mb-1">{item.q}</h3>
                <p className="text-slate-700 text-xs sm:text-sm leading-relaxed">{item.a}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="px-5 py-3 border-t border-slate-200 bg-slate-50 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-5 py-2 bg-civic-900 hover:bg-civic-800 text-white rounded-lg text-xs sm:text-sm font-bold cursor-pointer"
          >
            {closeLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
