const STATUS_I18N = {
  en: {
    resolved: 'Resolved',
    confirm: 'Fixed - please confirm',
    reopened: 'Reopened',
    review: 'Under review',
    in_progress: 'In progress',
    assigned: 'Assigned',
    received: 'Received',
    rejected: 'Rejected',
  },
  mr: {
    resolved: 'निराकरण पूर्ण',
    confirm: 'दुरुस्त - कृपया खात्री करा',
    reopened: 'पुन्हा उघडले',
    review: 'तपासणी सुरू',
    in_progress: 'काम सुरू',
    assigned: 'नेमलेले',
    received: 'नोंदवले',
    rejected: 'नाकारले',
  },
  hi: {
    resolved: 'निस्तारित',
    confirm: 'ठीक हो गया - पुष्टि करें',
    reopened: 'पुनः खोला गया',
    review: 'समीक्षाधीन',
    in_progress: 'प्रगति पर',
    assigned: 'आवंटित',
    received: 'दर्ज',
    rejected: 'अस्वीकृत',
  },
};

const DEADLINE_I18N = {
  en: {
    met: 'Met',
    awaiting: 'Awaiting confirmation',
    overdue: (n) => `Overdue by ${n} ${n === 1 ? 'day' : 'days'}`,
    dueToday: 'Due today',
    daysLeft: (n) => `${n} ${n === 1 ? 'day' : 'days'} left`,
    days: (n) => `${n} days`,
    onTrack: 'On track',
  },
  mr: {
    met: 'पूर्ण झाले',
    awaiting: 'खात्री प्रतीक्षेत',
    overdue: (n) => `${n} ${n === 1 ? 'दिवस' : 'दिवस'} उशीर`,
    dueToday: 'आज शेवटची तारीख',
    daysLeft: (n) => `${n} दिवस शिल्लक`,
    days: (n) => `${n} दिवस`,
    onTrack: 'वेळेवर',
  },
  hi: {
    met: 'समय पर पूर्ण',
    awaiting: 'पुष्टि लंबित',
    overdue: (n) => `${n} दिन विलंबित`,
    dueToday: 'आज अंतिम तिथि',
    daysLeft: (n) => `${n} दिन शेष`,
    days: (n) => `${n} दिन`,
    onTrack: 'समय पर',
  },
};

export function isTicketResolved(ticket) {
  if (!ticket) return false;
  const st = String(ticket.status || '').toLowerCase();
  return (
    st === 'resolved' ||
    st === 'closed' ||
    st === 'auto_resolved' ||
    st.startsWith('rejected')
  );
}

export function isAwaitingConfirmation(ticket) {
  if (!ticket) return false;
  const st = String(ticket.status || '').toLowerCase();
  return st.includes('awaiting') || st === 'proposed resolved';
}

export function getDepartmentName(itemOrDeptId, departments = [], fallback = '—') {
  if (!itemOrDeptId) return fallback;
  if (typeof itemOrDeptId === 'object') {
    const directName = String(itemOrDeptId.department_name || '').trim();
    if (directName) return directName;
    const deptId = String(itemOrDeptId.department_id || '').trim();
    if (!deptId) return fallback;
    const matched = (Array.isArray(departments) ? departments : []).find((d) => d.department_id === deptId);
    return matched?.department_name || deptId || fallback;
  }
  const deptId = String(itemOrDeptId || '').trim();
  if (!deptId) return fallback;
  const matched = (Array.isArray(departments) ? departments : []).find((d) => d.department_id === deptId);
  return matched?.department_name || deptId || fallback;
}

export function getFormattedDueDate(ticket) {
  const raw = ticket?.sla_due_date || ticket?.sla_deadline;
  if (!raw) return '';
  return String(raw).trim().slice(0, 10);
}

export function getDeadlineMetrics(ticket) {
  if (!ticket) return { kind: 'none', days: null, dueDate: '' };
  const dueDate = getFormattedDueDate(ticket);
  if (isTicketResolved(ticket)) return { kind: 'met', days: 0, dueDate };
  if (isAwaitingConfirmation(ticket)) return { kind: 'awaiting', days: 0, dueDate };

  let daysLeft = null;
  const dueStr = ticket.sla_due_date || ticket.sla_deadline;
  if (dueStr) {
    const dueMs = new Date(String(dueStr).replace(' ', 'T')).getTime();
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

  if (ticket.is_overdue || (daysLeft !== null && daysLeft < 0)) {
    const past = daysLeft !== null && daysLeft < 0 ? Math.abs(daysLeft) : 1;
    return { kind: 'overdue', days: past, dueDate };
  }
  if (daysLeft === 0) return { kind: 'due_today', days: 0, dueDate };
  if (daysLeft !== null) return { kind: 'days_left', days: daysLeft, dueDate };
  if (ticket.sla_days) return { kind: 'days', days: Number(ticket.sla_days), dueDate };
  return { kind: 'on_track', days: null, dueDate };
}

export function getDeadlinePhrase(ticket, lang = 'en') {
  if (!ticket) return '—';
  const loc = DEADLINE_I18N[lang] || DEADLINE_I18N.en;
  const m = getDeadlineMetrics(ticket);
  if (m.kind === 'met') return loc.met;
  if (m.kind === 'awaiting') return loc.awaiting;
  if (m.kind === 'overdue') return loc.overdue(m.days);
  if (m.kind === 'due_today') return loc.dueToday;
  if (m.kind === 'days_left') return loc.daysLeft(m.days);
  if (m.kind === 'days') return loc.days(m.days);
  return loc.onTrack;
}

export function getDeadlineColorClass(ticket) {
  const m = getDeadlineMetrics(ticket);
  if (m.kind === 'met') return 'text-[#166534] font-semibold';
  if (m.kind === 'overdue') return 'text-[#991b1b] font-semibold';
  if (m.kind === 'due_today' || m.kind === 'awaiting' || (m.kind === 'days_left' && m.days <= 2)) {
    return 'text-[#92400e] font-semibold';
  }
  return 'text-[#1a1a1a]';
}

function resolveStatusKey(status = '') {
  const st = String(status || '').toLowerCase();
  if (st.startsWith('rejected')) return 'rejected';
  if (st === 'resolved' || st === 'closed' || st === 'auto_resolved') return 'resolved';
  if (st.includes('awaiting') || st === 'proposed resolved') return 'confirm';
  if (st.includes('dispute') || st.includes('reopen')) return 'reopened';
  if (st.includes('spam') || st.includes('review')) return 'review';
  if (st === 'in progress') return 'in_progress';
  if (st === 'assigned') return 'assigned';
  return 'received';
}

export function getPlainStatusLabel(status = '', lang = 'en') {
  const loc = STATUS_I18N[lang] || STATUS_I18N.en;
  const key = resolveStatusKey(status);
  return loc[key] || status || loc.received;
}

export function getStatusColorClass(status = '') {
  const key = resolveStatusKey(status);
  if (key === 'resolved') return 'text-[#166534] font-semibold';
  if (key === 'reopened' || key === 'rejected') return 'text-[#991b1b] font-semibold';
  if (key === 'confirm' || key === 'review') return 'text-[#92400e] font-semibold';
  return 'text-[#0a3a40] font-semibold';
}

export function getProgressStepIndex(ticket) {
  if (!ticket) return 0;
  const st = String(ticket.status || '').toLowerCase();
  if (st === 'resolved' || st === 'closed' || st === 'auto_resolved') return 4;
  if (st.includes('awaiting') || st === 'proposed resolved') return 3;
  if (st === 'in progress' || st.includes('dispute') || st.includes('reopen')) return 2;
  if (ticket.department_id || st === 'assigned') return 1;
  return 0;
}

export function getTicketState(ticket) {
  if (!ticket) return 'in_progress';
  const raw = String(ticket.status || '').toLowerCase();
  if (isTicketResolved(ticket)) return 'resolved';
  if (isAwaitingConfirmation(ticket)) return 'awaiting_citizen_confirmation';
  if (raw.includes('reopen') || (Number(ticket.dispute_count || 0) > 0 && !raw.includes('resolved'))) return 'reopened';
  if (String(ticket.policy_gate_status || ticket.policy_status || '').toUpperCase() === 'HUMAN_REVIEW_REQUIRED') return 'needs_review';
  const metrics = getDeadlineMetrics(ticket);
  if (metrics?.kind === 'overdue' || raw.includes('overdue')) return 'overdue';
  if (metrics?.kind === 'due_today' || (metrics?.kind === 'days_left' && typeof metrics.days === 'number' && metrics.days <= 2)) return 'due_soon';
  return 'in_progress';
}

export function compareTickets(a, b) {
  const rank = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
  const pa = rank[String(a?.priority || 'MEDIUM').toUpperCase()] ?? 2;
  const pb = rank[String(b?.priority || 'MEDIUM').toUpperCase()] ?? 2;
  if (pa !== pb) return pa - pb;
  const stateRank = { reopened: 0, overdue: 1, needs_review: 2, due_soon: 3, in_progress: 4, awaiting_citizen_confirmation: 5, resolved: 6 };
  const sa = stateRank[getTicketState(a)] ?? 4;
  const sb = stateRank[getTicketState(b)] ?? 4;
  if (sa !== sb) return sa - sb;
  return (b?.id || 0) - (a?.id || 0);
}

export function canOfficerAct(ticket) {
  const st = getTicketState(ticket);
  return {
    canResolve: st !== 'resolved' && st !== 'awaiting_citizen_confirmation',
    canReassign: st !== 'resolved',
  };
}

export function getAgeBucket(ticket, lang = 'en') {
  let days = 0;
  if (ticket?.submission_date) {
    const subMs = new Date(String(ticket.submission_date).replace(' ', 'T')).getTime();
    if (!Number.isNaN(subMs)) {
      days = Math.max(0, Math.floor((Date.now() - subMs) / (1000 * 60 * 60 * 24)));
    }
  }
  const suffix = lang === 'mr' ? 'दिवस' : lang === 'hi' ? 'दिन' : 'days';
  if (days <= 2) return `0-2 ${suffix}`;
  if (days <= 7) return `3-7 ${suffix}`;
  if (days <= 14) return `8-14 ${suffix}`;
  return `15+ ${suffix}`;
}
