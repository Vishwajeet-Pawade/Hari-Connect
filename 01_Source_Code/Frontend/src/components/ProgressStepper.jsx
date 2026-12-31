import React from 'react';
import { CheckCircle2 } from 'lucide-react';
import { useUi } from '../context/UiContext';

export const PROGRESS_STAGES = [
  {
    key: 'filed',
    labels: { en: 'Filed', mr: 'नोंदवले', hi: 'दर्ज' },
  },
  {
    key: 'triaged',
    labels: { en: 'Triaged', mr: 'वर्गीकृत', hi: 'समीक्षित' },
  },
  {
    key: 'assigned',
    labels: { en: 'Assigned', mr: 'नेमलेले', hi: 'आवंटित' },
  },
  {
    key: 'work_done',
    labels: { en: 'Work Done', mr: 'काम पूर्ण', hi: 'कार्य पूर्ण' },
  },
];

export function getProgressStageIndex(ticketOrStatus, timeline = []) {
  const isObj = ticketOrStatus && typeof ticketOrStatus === 'object';
  const ticket = isObj ? ticketOrStatus : null;
  const rawStatus = isObj ? (ticket.status || '') : String(ticketOrStatus || '');
  const cs = rawStatus.toLowerCase().trim();

  if (cs === 'resolved' || cs === 'closed') return 3;
  if (
    cs.includes('awaiting') ||
    cs === 'proposed resolved' ||
    cs === 'auto_resolved' ||
    cs.includes('work done')
  ) {
    return 3;
  }
  if (
    cs === 'assigned' ||
    cs === 'in progress' ||
    cs.includes('dispute') ||
    cs.includes('reopen') ||
    (ticket?.assigned_officer && !cs.includes('review') && !cs.includes('spam'))
  ) {
    return 2;
  }

  if (Array.isArray(timeline) && timeline.length > 0) {
    let idx = 0;
    for (const ev of timeline) {
      const st = (ev?.new_status || '').toLowerCase();
      const name = (ev?.stage_name || '').toLowerCase();
      if (st === 'resolved' || st === 'closed') return 4;
      if (st.includes('awaiting') || st === 'proposed resolved' || st === 'auto_resolved' || name.includes('resolution proposed')) {
        idx = Math.max(idx, 3);
      } else if (st === 'assigned' || st === 'in progress' || name.includes('allocat') || name.includes('inspection') || name.includes('work order')) {
        idx = Math.max(idx, 2);
      } else if (name.includes('triage') || name.includes('review') || st.includes('review') || st === 'pending' || st === 'open') {
        idx = Math.max(idx, 1);
      }
    }
    if (idx > 0) return idx;
  }

  if (
    cs.includes('review') ||
    cs.includes('spam') ||
    cs === 'pending' ||
    cs === 'open' ||
    Boolean(ticket?.policy_gate_status) ||
    Boolean(ticket?.department_id) ||
    Boolean(ticket?.category)
  ) {
    return 1;
  }

  return 0;
}

export default function ProgressStepper({ ticket, currentStatus, timeline, compact = false, className = '' }) {
  const { lang } = useUi();
  const locale = lang === 'mr' ? 'mr' : lang === 'hi' ? 'hi' : 'en';
  const activeIdx = getProgressStageIndex(ticket || currentStatus, timeline);
  const isConfirmed = activeIdx === 4;

  const heading =
    locale === 'mr'
      ? 'तक्रार प्रगती टप्पे'
      : locale === 'hi'
        ? 'शिकायत प्रगति चरण'
        : 'Complaint Progress';

  return (
    <nav
      aria-label={heading}
      className={`bg-slate-50 border border-slate-200 rounded-lg ${compact ? 'px-2.5 py-2.5' : 'px-3 sm:px-4 py-3'} ${className}`}
    >
      <div className="flex items-center justify-between gap-2 mb-2">
        <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">{heading}</span>
        <span className="text-xs font-semibold text-civic-800">
          {PROGRESS_STAGES[activeIdx]?.labels[locale] || PROGRESS_STAGES[activeIdx]?.labels.en} ({activeIdx + 1}/5)
        </span>
      </div>
      <ol className="flex items-start justify-between">
        {PROGRESS_STAGES.map((stage, idx) => {
          const done = isConfirmed ? idx <= 4 : idx < activeIdx;
          const current = !isConfirmed && idx === activeIdx;
          const label = stage.labels[locale] || stage.labels.en;

          return (
            <React.Fragment key={stage.key}>
              <li
                aria-current={current ? 'step' : undefined}
                className="flex flex-col items-center text-center min-w-[52px] sm:min-w-[74px] flex-shrink-0"
              >
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold border-2 transition ${
                    done
                      ? 'bg-emerald-700 border-emerald-700 text-white'
                      : current
                        ? 'bg-civic-800 border-civic-800 text-white ring-2 ring-civic-200'
                        : 'bg-white border-slate-300 text-slate-600'
                  }`}
                >
                  {done ? <CheckCircle2 size={14} aria-hidden="true" /> : idx + 1}
                </div>
                <span
                  className={`mt-1.5 text-xs leading-tight ${
                    done
                      ? 'font-bold text-emerald-900'
                      : current
                        ? 'font-bold text-civic-900'
                        : 'font-medium text-slate-600'
                  }`}
                >
                  {label}
                </span>
              </li>
              {idx < PROGRESS_STAGES.length - 1 && (
                <li
                  aria-hidden="true"
                  className={`h-0.5 flex-1 mx-1 sm:mx-2 mt-3.5 rounded ${
                    idx < activeIdx ? 'bg-emerald-600' : 'bg-slate-300'
                  }`}
                />
              )}
            </React.Fragment>
          );
        })}
      </ol>
    </nav>
  );
}
