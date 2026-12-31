import React, { useEffect } from 'react';
import {
  Clock, AlertTriangle, RefreshCw, Inbox, X
} from 'lucide-react';
import { useUi } from '../../context/UiContext';
import { getPlainStatusLabel, getDeadlinePhrase } from '../../ui2/ui2Helpers';

// ── Language Metadata & Detection ───────────────────────────────────────────
export const LANG_CONFIG = {
  mr: { label: 'मराठी', code: 'MR', full: 'Marathi' },
  hi: { label: 'हिंदी', code: 'HI', full: 'Hindi' },
  en: { label: 'English', code: 'EN', full: 'English' },
};

export function detectLang(text = '') {
  const hasDevanagari = /[\u0900-\u097F]/.test(text);
  if (!hasDevanagari) return 'en';
  const marathiMarkers = ['आहे', 'आहेत', 'पडला', 'झाला', 'झाली', 'झाले', 'करा', 'होत', 'नाही', 'रस्त्यावर', 'खड्डा', 'खड्डे', 'रुग्णालय', 'दवाखाना', 'ळ', 'पाणी'];
  const hindiMarkers = ['है', 'हैं', 'में', 'का', 'की', 'के', 'पर', 'से', 'नहीं', 'गया', 'गई', 'बड़ा', 'बड़ी', 'गड्ढा', 'गड्ढे', 'सड़क', 'सडक', 'बहुत', 'कृपया', 'अस्पताल', 'पानी'];
  const mrScore = marathiMarkers.filter((w) => text.includes(w)).length;
  const hiScore = hindiMarkers.filter((w) => text.includes(w)).length;
  return hiScore > mrScore ? 'hi' : 'mr';
}

// ── Ticket State & SLA Helpers ──────────────────────────────────────────────
export function isTicketResolved(ticket) {
  if (!ticket) return false;
  const st = String(ticket.status || '').toLowerCase();
  return (
    st === 'resolved' ||
    st === 'closed' ||
    st.includes('awaiting') ||
    st === 'proposed resolved' ||
    st === 'auto_resolved' ||
    st.startsWith('rejected')
  );
}

export function getSlaDaysLeftInfo(ticket) {
  if (!ticket) {
    return {
      label: 'N/A',
      daysLeft: 999,
      severityRank: 4,
      toneClass: 'bg-slate-100 text-slate-700 border-slate-200',
    };
  }
  if (isTicketResolved(ticket)) {
    const isFinalClosed = String(ticket.status || '').toLowerCase() === 'resolved' || String(ticket.status || '').toLowerCase() === 'closed';
    return {
      label: isFinalClosed ? 'Closed' : 'Pending citizen confirm',
      daysLeft: 9999,
      severityRank: 5,
      toneClass: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    };
  }

  let daysLeft = null;
  if (ticket.sla_due_date) {
    const dueMs = new Date(String(ticket.sla_due_date).replace(' ', 'T')).getTime();
    if (!Number.isNaN(dueMs)) {
      daysLeft = Math.ceil((dueMs - Date.now()) / (1000 * 60 * 60 * 24));
    }
  } else if (ticket.submission_date && ticket.sla_days) {
    const subMs = new Date(String(ticket.submission_date).replace(' ', 'T')).getTime();
    if (!Number.isNaN(subMs)) {
      const targetMs = subMs + Number(ticket.sla_days) * 24 * 60 * 60 * 1000;
      daysLeft = Math.ceil((targetMs - Date.now()) / (1000 * 60 * 60 * 24));
    }
  }

  const tier = String(ticket.sla_alert_tier || '').toUpperCase();
  if (ticket.is_overdue || (daysLeft !== null && daysLeft < 0)) {
    const overdueDays = daysLeft !== null && daysLeft < 0 ? Math.abs(daysLeft) : null;
    return {
      label: overdueDays ? `Overdue · ${overdueDays}d past` : 'OVERDUE',
      daysLeft: daysLeft ?? -1,
      severityRank: 0,
      toneClass: 'bg-rose-50 text-rose-900 border-rose-300 font-bold',
    };
  }
  if (tier === 'RED' || (daysLeft !== null && daysLeft <= 1)) {
    return {
      label: daysLeft === 0 ? 'Due today · RED' : daysLeft !== null ? `${daysLeft}d left · RED` : 'RED SLA',
      daysLeft: daysLeft ?? 1,
      severityRank: 1,
      toneClass: 'bg-rose-50 text-rose-800 border-rose-200 font-bold',
    };
  }
  if (tier === 'ORANGE' || (daysLeft !== null && daysLeft <= 3)) {
    return {
      label: daysLeft !== null ? `${daysLeft}d left · ORANGE` : 'ORANGE SLA',
      daysLeft: daysLeft ?? 3,
      severityRank: 2,
      toneClass: 'bg-amber-50 text-amber-900 border-amber-300 font-semibold',
    };
  }
  return {
    label: daysLeft !== null ? `${daysLeft}d remaining` : ticket.sla_days ? `${ticket.sla_days}d SLA` : 'On track',
    daysLeft: daysLeft ?? Number(ticket.sla_days || 7),
    severityRank: 3,
    toneClass: 'bg-slate-50 text-slate-700 border-slate-200 font-medium',
  };
}

export function getUrgencyBorderClass(ticket) {
  if (!ticket) return 'border-l-slate-300';
  if (ticket.is_overdue || ticket.sla_alert_tier === 'RED' || ticket.priority === 'CRITICAL') {
    return 'border-l-rose-600';
  }
  if (ticket.policy_gate_status === 'HUMAN_REVIEW_REQUIRED' || ticket.sla_alert_tier === 'ORANGE' || ticket.priority === 'HIGH') {
    return 'border-l-amber-600';
  }
  if (isTicketResolved(ticket)) {
    return 'border-l-emerald-600';
  }
  return 'border-l-blue-700';
}

// ── Restrained Enterprise Status & Tag Indicators ───────────────────────────
export function LangTag({ lang }) {
  const cfg = LANG_CONFIG[String(lang || 'en').toLowerCase()] || LANG_CONFIG.en;
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold bg-slate-100 text-slate-800 border border-slate-300">
      {cfg.label}
    </span>
  );
}

export function PriorityTag({ priority }) {
  const p = (priority || 'MEDIUM').toUpperCase();
  const styles = {
    CRITICAL: 'bg-rose-50 text-rose-900 border-rose-300 font-bold',
    HIGH:     'bg-amber-50 text-amber-900 border-amber-300 font-bold',
    MEDIUM:   'bg-slate-50 text-slate-800 border-slate-300 font-semibold',
    LOW:      'bg-white text-slate-700 border-slate-300 font-medium',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs tracking-wide uppercase border ${styles[p] || styles.MEDIUM}`}>
      {p}
    </span>
  );
}

export function StatusTag({ status }) {
  const { lang } = useUi();
  const st = status || 'In Progress';
  let dotClass = 'bg-blue-700';
  let boxClass = 'bg-blue-50/70 text-slate-900 border-blue-200';
  const label = getPlainStatusLabel(st, lang);

  if (st === 'Resolved' || st === 'Closed') {
    dotClass = 'bg-emerald-700';
    boxClass = 'bg-emerald-50 text-emerald-950 border-emerald-200';
  } else if (st === 'Resolved - awaiting citizen confirmation' || st === 'Proposed Resolved' || st === 'AUTO_RESOLVED') {
    dotClass = 'bg-teal-700';
    boxClass = 'bg-teal-50 text-teal-950 border-teal-200';
  } else if (st === 'Reopened - Dispute Under Review') {
    dotClass = 'bg-rose-700';
    boxClass = 'bg-rose-50 text-rose-950 border-rose-300 font-semibold';
  } else if (st === 'Flagged - Spam Review') {
    dotClass = 'bg-amber-700';
    boxClass = 'bg-amber-50 text-amber-950 border-amber-300 font-semibold';
  } else if (st.startsWith('Rejected')) {
    dotClass = 'bg-slate-600';
    boxClass = 'bg-slate-100 text-slate-800 border-slate-300';
  }

  return (
    <span
      title={st}
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-xs font-semibold border ${boxClass}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${dotClass}`} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export function SlaTag({ ticket }) {
  const { lang } = useUi();
  const info = getSlaDaysLeftInfo(ticket);
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs border officer-tabular ${info.toneClass}`}>
      <Clock size={12} className="flex-shrink-0" />
      <span>{getDeadlinePhrase(ticket, lang)}</span>
    </span>
  );
}

// ── Shared Structural Primitives ────────────────────────────────────────────
export function SectionPanel({
  title,
  subtitle,
  icon: Icon,
  headerRight,
  children,
  className = '',
  bodyClassName = 'p-5',
}) {
  return (
    <section className={`bg-white border border-slate-200 rounded-lg shadow-2xs overflow-hidden ${className}`}>
      {(title || headerRight) && (
        <div className="px-5 py-3.5 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              {Icon && <Icon size={16} className="text-blue-700 flex-shrink-0" />}
              <span>{title}</span>
            </h2>
            {subtitle && (
              <p className="text-xs text-slate-600 mt-0.5">{subtitle}</p>
            )}
          </div>
          {headerRight && (
            <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
              {headerRight}
            </div>
          )}
        </div>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

export function MetaField({ label, value, mono = false, span2 = false, valueClassName = '' }) {
  return (
    <div className={span2 ? 'sm:col-span-2' : ''}>
      <dt className="text-[11px] font-bold uppercase tracking-wider text-slate-600">{label}</dt>
      <dd className={`mt-1 text-sm font-semibold text-slate-900 break-words ${mono ? 'font-mono' : ''} ${valueClassName}`}>
        {value ?? '—'}
      </dd>
    </div>
  );
}

export function LoadingState({ message = 'Loading records...' }) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg p-10 flex items-center justify-center gap-2.5 text-sm font-medium text-slate-700">
      <RefreshCw size={16} className="animate-spin text-blue-700" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ title = 'No records available', description, actionLabel, onAction }) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg p-10 text-center space-y-2">
      <div className="w-10 h-10 rounded-md bg-slate-100 border border-slate-200 text-slate-600 flex items-center justify-center mx-auto">
        <Inbox size={18} />
      </div>
      <h3 className="text-sm font-bold text-slate-900">{title}</h3>
      {description && <p className="text-xs text-slate-600 max-w-md mx-auto">{description}</p>}
      {actionLabel && onAction && (
        <div className="pt-2">
          <button
            type="button"
            onClick={onAction}
            className="min-h-[44px] px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-semibold cursor-pointer"
          >
            {actionLabel}
          </button>
        </div>
      )}
    </div>
  );
}

export function ErrorState({ title = 'Unable to load data', message, onRetry }) {
  const { lang } = useUi();
  const retryLbl = lang === 'mr' ? 'पुन्हा प्रयत्न करा' : lang === 'hi' ? 'पुनः प्रयास करें' : 'Retry';
  return (
    <div className="bg-rose-50 border border-rose-200 rounded-lg p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-rose-950">
      <div className="flex items-start gap-3">
        <AlertTriangle size={18} className="text-rose-700 flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="text-sm font-bold">{title}</h3>
          {message && <p className="text-xs text-rose-800 mt-0.5">{message}</p>}
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="min-h-[44px] px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer flex-shrink-0"
        >
          <RefreshCw size={14} /> {retryLbl}
        </button>
      )}
    </div>
  );
}

export function EnterpriseModal({
  isOpen,
  onClose,
  title,
  subtitle,
  icon: Icon,
  maxWidth = 'max-w-lg',
  footer,
  children,
}) {
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && onClose) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/55"
      role="dialog"
      aria-modal="true"
    >
      <div className="fixed inset-0" onClick={onClose} aria-hidden="true" />
      <div className={`relative bg-white rounded-lg border border-slate-300 shadow-xl w-full ${maxWidth} overflow-hidden flex flex-col max-h-[92vh]`}>
        <div className="px-5 py-4 border-b border-slate-200 bg-white flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {Icon && (
              <div className="w-8 h-8 rounded-md bg-slate-100 border border-slate-200 text-slate-900 flex items-center justify-center flex-shrink-0">
                <Icon size={16} />
              </div>
            )}
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-slate-900 truncate">{title}</h2>
              {subtitle && <p className="text-xs text-slate-600 truncate mt-0.5">{subtitle}</p>}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer flex-shrink-0"
          >
            <X size={18} />
          </button>
        </div>

        <div className="p-5 overflow-y-auto flex-1">{children}</div>

        {footer && (
          <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-end gap-2">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
