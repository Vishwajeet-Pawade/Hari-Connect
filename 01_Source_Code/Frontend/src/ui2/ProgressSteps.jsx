import React from 'react';
import { useUi } from '../context/UiContext';

const STEPS_BY_LANG = {
  en: ['Filed', 'Triaged', 'Assigned', 'Work Done'],
  mr: ['नोंदवले', 'वर्गीकृत', 'नेमलेले', 'काम पूर्ण'],
  hi: ['दर्ज', 'समीक्षित', 'आवंटित', 'कार्य पूर्ण'],
};

const LABEL_TITLE = {
  en: 'Complaint progress',
  mr: 'तक्रार प्रगती',
  hi: 'शिकायत प्रगति',
};

export default function ProgressSteps({ activeIndex = 0 }) {
  const { lang } = useUi();
  const steps = STEPS_BY_LANG[lang] || STEPS_BY_LANG.en;
  const aria = LABEL_TITLE[lang] || LABEL_TITLE.en;
  const clamped = Math.min(activeIndex, steps.length - 1);

  return (
    <ol aria-label={aria} className="flex items-center justify-between gap-1 sm:gap-2 w-full">
      {steps.map((label, idx) => {
        const done = idx < clamped || activeIndex >= steps.length;
        const current = activeIndex < steps.length && idx === clamped;
        return (
          <li key={label} aria-current={current ? 'step' : undefined} className="flex-1 min-w-0 flex flex-col items-center text-center">
            <div className="w-full flex items-center">
              <div
                className={`h-1 flex-1 ${
                  idx === 0 ? 'bg-transparent' : idx <= activeIndex ? 'bg-[#166534]' : 'bg-slate-300'
                }`}
              />
              <span
                className={`w-6 h-6 rounded-[4px] flex items-center justify-center text-xs font-bold border flex-shrink-0 ${
                  done
                    ? 'bg-[#166534] border-[#166534] text-white'
                    : current
                      ? 'bg-[#0a3a40] border-[#05333a] text-white'
                      : 'bg-white border-slate-300 text-slate-700'
                }`}
              >
                {idx + 1}
              </span>
              <div
                className={`h-1 flex-1 ${
                  idx === steps.length - 1 ? 'bg-transparent' : idx < activeIndex ? 'bg-[#166534]' : 'bg-slate-300'
                }`}
              />
            </div>
            <span
              className={`mt-1.5 text-[11px] sm:text-xs leading-tight truncate max-w-full ${
                done
                  ? 'text-[#166534] font-semibold'
                  : current
                    ? 'text-[#1a1a1a] font-bold'
                    : 'text-[#4b5563]'
              }`}
            >
              {label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
