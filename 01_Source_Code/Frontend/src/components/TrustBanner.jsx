import React from 'react';
import { Landmark, ShieldCheck, HelpCircle, Phone } from 'lucide-react';
import { useUi } from '../context/UiContext';
import { HELPLINE_CONTACT } from '../data/helpFaq';

export default function TrustBanner({ departmentLabel = '' }) {
  const { lang, openHelp } = useUi();

  const deptHeading =
    lang === 'mr'
      ? 'नांदेड जिल्हा प्रशासन · जनतक्रार निवारण विभाग'
      : lang === 'hi'
      ? 'नांदेड़ जिला प्रशासन · जनशिकायत निवारण विभाग'
      : 'District Administration · Public Grievance Redressal';

  const helpLabel =
    lang === 'mr'
      ? 'मदत व FAQ'
      : lang === 'hi'
      ? 'सहायता व FAQ'
      : 'Help & FAQ';

  return (
    <div
      role="region"
      aria-label="Official pilot banner"
      className="bg-civic-900 text-slate-100 px-3 sm:px-6 lg:px-8 py-1.5 border-b border-civic-800"
    >
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 min-w-0 font-semibold">
          <Landmark className="w-3.5 h-3.5 text-slate-200 flex-shrink-0" aria-hidden="true" />
          <span className="truncate text-slate-100">{deptHeading}</span>
          {departmentLabel && (
            <span className="hidden md:inline text-slate-300 truncate">
              · {departmentLabel}
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 text-slate-100 font-semibold whitespace-nowrap">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-accent-600 flex-shrink-0" aria-hidden="true" />
            <span>Nanded District - Pilot</span>
          </span>
          <span className="hidden sm:inline-flex items-center gap-1 text-slate-200">
            <Phone className="w-3 h-3 text-slate-300" aria-hidden="true" />
            <span>{HELPLINE_CONTACT.shortPhone}</span>
          </span>
          <button
            type="button"
            onClick={openHelp}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-civic-800 hover:bg-civic-700 text-white border border-civic-700 text-xs font-semibold cursor-pointer transition"
          >
            <HelpCircle className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{helpLabel}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
