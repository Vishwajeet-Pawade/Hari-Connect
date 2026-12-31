import { Capacitor } from '@capacitor/core';
import { saveAndShareNativeDownload } from './native/capacitorBridge';

function resolveApiBase() {
  const raw = (
    (typeof import.meta !== 'undefined' && import.meta.env && (import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL)) ||
    ''
  )
    .trim()
    .replace(/\/+$/, '');
  if (!raw) return '/api';
  return raw.endsWith('/api') ? raw : `${raw}/api`;
}

export const API_BASE = resolveApiBase();
const TOKEN_KEY = 'grievance_auth_token';
const DEFAULT_TIMEOUT_MS = 25000;

const _nativeFetch = typeof window !== 'undefined' && window.fetch ? window.fetch.bind(window) : globalThis.fetch;

async function fetch(url, options = {}) {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new Error('You appear to be offline. Please check your internet connection and retry.');
  }
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timeoutMs = Number(options.timeoutMs || DEFAULT_TIMEOUT_MS);
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const fetchOpts = { ...options };
    delete fetchOpts.timeoutMs;
    if (controller && !fetchOpts.signal) {
      fetchOpts.signal = controller.signal;
    }
    return await _nativeFetch(url, fetchOpts);
  } catch (err) {
    if (err && err.name === 'AbortError') {
      throw new Error('The server took too long to respond. Please retry.');
    }
    if (err instanceof TypeError || /failed to fetch|networkerror/i.test(String(err?.message || ''))) {
      throw new Error('Unable to reach the server right now. Please check your connection and try again.');
    }
    throw err;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

export function getAuthToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setAuthToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

export function authHeaders(extra = {}) {
  const token = getAuthToken();
  const headers = { ...extra };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

function formatFriendlyApiError(data, status, fallbackMsg) {
  if (status >= 500) {
    return 'A temporary server issue occurred while processing your request. Please try again shortly.';
  }
  const detail = data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const msgs = detail
      .map((item) => (typeof item === 'string' ? item : item?.msg))
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join('; ');
  }
  return fallbackMsg || 'Request could not be completed. Please try again.';
}

async function parseJsonOrThrow(res, fallbackMsg = 'Request failed') {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const hadToken = Boolean(getAuthToken());
    const urlStr = String(res.url || '');
    const isAuthAttempt = urlStr.includes('/auth/login') || urlStr.includes('/auth/signup') || urlStr.includes('/auth/citizen/otp');
    if (res.status === 401 && hadToken && !isAuthAttempt && typeof window !== 'undefined') {
      setAuthToken('');
      window.dispatchEvent(new CustomEvent('samadhan:session-expired', {
        detail: { message: 'Your session has expired. Please sign in again.' },
      }));
    }
    throw new Error(formatFriendlyApiError(data, res.status, fallbackMsg));
  }
  return data;
}

// ── Auth APIs ─────────────────────────────────────────────────────────────────
export async function signupCitizen(payload) {
  const res = await fetch(`${API_BASE}/auth/signup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await parseJsonOrThrow(res, 'Sign-up failed');
  if (data.token) setAuthToken(data.token);
  return data;
}

export async function loginUser(payload) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await parseJsonOrThrow(res, 'Login failed');
  if (data.token) setAuthToken(data.token);
  return data;
}

export async function requestCitizenOtp(phone, name) {
  const res = await fetch(`${API_BASE}/auth/citizen/otp/request`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phone, name: name || undefined }),
  });
  return parseJsonOrThrow(res, 'Failed to send OTP');
}

export async function verifyCitizenOtp(payload) {
  const res = await fetch(`${API_BASE}/auth/citizen/otp/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await parseJsonOrThrow(res, 'OTP verification failed');
  if (data.token) setAuthToken(data.token);
  return data;
}

export async function guestLogin() {
  const res = await fetch(`${API_BASE}/auth/guest`, {
    method: 'POST',
  });
  const data = await parseJsonOrThrow(res, 'Guest sign-in failed');
  if (data.token) setAuthToken(data.token);
  return data;
}

export async function changeOwnPassword({ current_password, new_password }) {
  const res = await fetch(`${API_BASE}/auth/change-password`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ current_password, new_password }),
  });
  return parseJsonOrThrow(res, 'Failed to change password');
}

export async function updateOwnProfile({ name, phone, email }) {
  const res = await fetch(`${API_BASE}/auth/profile`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ name, phone, email }),
  });
  return parseJsonOrThrow(res, 'Failed to update profile');
}

export async function registerPushToken(fcm_token) {
  const res = await fetch(`${API_BASE}/auth/push-token`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ fcm_token }),
  });
  return parseJsonOrThrow(res, 'Failed to register push token');
}

export async function requestSlaExtension(grievanceId, { proposed_due_date, reason }) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/sla-extension`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ proposed_due_date, reason }),
  });
  return parseJsonOrThrow(res, 'Failed to request SLA extension');
}

export async function fetchSlaExtensions(params = {}) {
  const qs = new URLSearchParams();
  if (params.grievance_id) qs.set('grievance_id', params.grievance_id);
  if (params.status) qs.set('status', params.status);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  const res = await fetch(`${API_BASE}/sla-extensions${query}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch SLA extensions');
}

export async function decideSlaExtension(requestId, { decision, note }) {
  const res = await fetch(`${API_BASE}/sla-extensions/${encodeURIComponent(requestId)}/decision`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ decision, note }),
  });
  return parseJsonOrThrow(res, 'Failed to review SLA extension');
}

export async function trackGuestGrievance(grievanceId, phoneLast4) {
  const query = new URLSearchParams({
    grievance_id: (grievanceId || '').trim(),
    phone_last4: (phoneLast4 || '').trim(),
  }).toString();
  const res = await fetch(`${API_BASE}/grievances/guest-track?${query}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Unable to verify ticket tracking details');
}

export async function logoutUser() {
  try {
    await fetch(`${API_BASE}/auth/logout`, {
      method: 'POST',
      headers: authHeaders(),
    });
  } finally {
    setAuthToken('');
  }
}

export async function fetchCurrentUser() {
  const token = getAuthToken();
  if (!token) return null;
  const res = await fetch(`${API_BASE}/auth/me`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    setAuthToken('');
    return null;
  }
  return res.json();
}

// ── Public Master APIs ────────────────────────────────────────────────────────
export async function fetchCategories() {
  try {
    const res = await fetch(`${API_BASE}/categories`);
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data) ? data : [];
  } catch (e) {
    console.warn('fetchCategories failed:', e);
    return [];
  }
}

export async function fetchDepartments() {
  try {
    const res = await fetch(`${API_BASE}/departments`);
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data) ? data : [];
  } catch (e) {
    console.warn('fetchDepartments failed:', e);
    return [];
  }
}

// ── Grievance APIs ────────────────────────────────────────────────────────────
export async function fetchLiveGrievances(params = {}) {
  const query = new URLSearchParams(params).toString();
  const res = await fetch(`${API_BASE}/grievances${query ? `?${query}` : ''}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch grievances');
}

export async function fetchGrievanceById(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Grievance not found');
}

export async function analyzeIntake(data) {
  const res = await fetch(`${API_BASE}/intake`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(data),
  });
  return parseJsonOrThrow(res, 'Intake analysis failed');
}

export async function analyzeVisionFrame(payload) {
  const res = await fetch(`${API_BASE}/vision/analyze-frame`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'AI Vision scan failed');
}

export async function cleanupVoiceTranscript(transcript, language = 'mr') {
  const res = await fetch(`${API_BASE}/voice/cleanup`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ transcript, language }),
  });
  return parseJsonOrThrow(res, 'Voice cleanup failed');
}

export async function precheckSimilarOpenComplaint(payload) {
  const res = await fetch(`${API_BASE}/grievances/precheck-open-similar`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Precheck failed');
}

export async function submitGrievance(payload, idempotencyKey = '') {
  const bodyPayload = idempotencyKey
    ? { ...payload, idempotency_key: payload?.idempotency_key || idempotencyKey }
    : payload;
  const res = await fetch(`${API_BASE}/grievances`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(bodyPayload),
  });
  return parseJsonOrThrow(res, 'Grievance submission failed');
}

export async function fetchSmsGatewayConfig() {
  const res = await fetch(`${API_BASE}/webhooks/sms-config`);
  return parseJsonOrThrow(res, 'Failed to load SMS gateway config');
}

export async function assignGrievance(id, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/assign`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Assign failed');
}

export async function updateGrievanceStatus(id, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/status`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Status update failed');
}

export async function confirmIncidentGroup(id, payload = {}) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/confirm-group`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Confirm group failed');
}

export async function resubmitFlaggedGrievance(id, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/resubmit`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Resubmit failed');
}

export async function releaseFlaggedGrievance(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/release-spam`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Release spam failed');
}

// ── MCP Cluster & Audit APIs ──────────────────────────────────────────────────
export async function fetchClusterReport(minCount = 2) {
  const res = await fetch(`${API_BASE}/mcp/cluster-report?min_count=${minCount}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch cluster report');
}

export async function fetchClusterMembers(incidentGroupId) {
  const res = await fetch(`${API_BASE}/mcp/cluster-members/${encodeURIComponent(incidentGroupId)}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch cluster members');
}

export async function bulkUpdateCluster(incidentGroupId, payload) {
  const res = await fetch(`${API_BASE}/clusters/${encodeURIComponent(incidentGroupId)}/bulk-update`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to bulk update cluster');
}

export async function fetchAuditLogs(params = {}) {
  const query = new URLSearchParams(params).toString();
  const res = await fetch(`${API_BASE}/audit-logs${query ? `?${query}` : ''}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch audit logs');
}

export async function fetchGrievanceEvidence(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/evidence`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch evidence dossier');
}

export async function fetchInfoRequests(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/info-requests`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch information requests');
}

export async function createInfoRequest(id, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/info-requests`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to create information request');
}

export async function respondToInfoRequest(id, requestId, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/info-requests/${encodeURIComponent(requestId)}/respond`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to respond to information request');
}

// ── Admin APIs ────────────────────────────────────────────────────────────────
export async function fetchAdminOfficers() {
  const res = await fetch(`${API_BASE}/admin/officers`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch officer accounts');
}

export async function createOfficerAccount(payload) {
  const res = await fetch(`${API_BASE}/admin/officers`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to create officer account');
}

export async function toggleOfficerStatus(userId, isActive) {
  const res = await fetch(`${API_BASE}/admin/officers/${encodeURIComponent(userId)}/status`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ is_active: isActive }),
  });
  return parseJsonOrThrow(res, 'Failed to update officer status');
}

export async function updateOfficerAccount(userId, payload) {
  const res = await fetch(`${API_BASE}/admin/officers/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to update officer account');
}

export async function resetOfficerPassword(userId, newPassword) {
  const res = await fetch(`${API_BASE}/admin/officers/${encodeURIComponent(userId)}/reset-password`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ new_password: newPassword }),
  });
  return parseJsonOrThrow(res, 'Failed to reset officer password');
}

// ── Developer APIs ────────────────────────────────────────────────────────────
export async function fetchDevSystemHealth() {
  const res = await fetch(`${API_BASE}/dev/system`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch system health');
}

export async function resetDevDatabase() {
  const res = await fetch(`${API_BASE}/dev/reset-db`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to reset database');
}

export async function expireTicketSla(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/expire-sla`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to expire SLA');
}

// ── Feature 06 Autonomous Action APIs ─────────────────────────────────────────
export async function executeActions(grievanceId, payload = { language: 'mr', force_webhook: true }) {
  const res = await fetch(`${API_BASE}/actions/execute/${encodeURIComponent(grievanceId)}`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Action execution failed');
}

export async function escalateSLA() {
  const res = await fetch(`${API_BASE}/actions/escalate-sla`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'SLA escalation failed');
}

export async function fetchWebhookLogs(grievanceId = null) {
  const url = grievanceId
    ? `${API_BASE}/actions/webhooks?grievance_id=${encodeURIComponent(grievanceId)}`
    : `${API_BASE}/actions/webhooks`;
  const res = await fetch(url, { headers: authHeaders() });
  return parseJsonOrThrow(res, 'Failed to fetch webhook logs');
}

export async function fetchNotificationLogs(grievanceId = null, channel = null) {
  const params = new URLSearchParams();
  if (grievanceId) params.append('grievance_id', grievanceId);
  if (channel) params.append('channel', channel);
  const q = params.toString();
  const res = await fetch(`${API_BASE}/actions/notifications${q ? `?${q}` : ''}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch notification logs');
}

// ── Officer Performance APIs ──────────────────────────────────────────────────
export async function fetchOfficerPerformance() {
  const res = await fetch(`${API_BASE}/performance/officers`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch officer performance');
}

export async function fetchPerformanceLeaderboard() {
  const res = await fetch(`${API_BASE}/performance/leaderboard`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch performance leaderboard');
}

export async function fetchDepartmentFieldWorkers() {
  const res = await fetch(`${API_BASE}/officer/field-workers`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch field workers');
}

export async function createDepartmentFieldWorker(payload) {
  const res = await fetch(`${API_BASE}/officer/field-workers`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to create field worker');
}

export async function dispatchToFieldWorker(grievanceId, payload = {}) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/dispatch-worker`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to dispatch to field worker');
}

export async function fetchSupervisorBottlenecks(limit = 30) {
  const res = await fetch(`${API_BASE}/performance/bottlenecks?limit=${limit}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch supervisor bottlenecks');
}

export async function fetchDepartmentOfficerPerformance(departmentId) {
  const res = await fetch(`${API_BASE}/performance/department/${encodeURIComponent(departmentId)}/officers`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch department officer performance');
}

// ── Community Voting APIs ─────────────────────────────────────────────────────
export async function fetchCommunityFeed(taluka = null) {
  const url = taluka && taluka !== 'ALL'
    ? `${API_BASE}/grievances/community-feed?taluka=${encodeURIComponent(taluka)}`
    : `${API_BASE}/grievances/community-feed`;
  const res = await fetch(url, { headers: authHeaders() });
  return parseJsonOrThrow(res, 'Failed to fetch community feed');
}

export async function upvoteGrievance(id) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/vote`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to record vote');
}

// ── Multilingual AI Chatbot & Timeline APIs ───────────────────────────────────
export async function sendChatMessage(payload) {
  const res = await fetch(`${API_BASE}/chatbot/message`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Chatbot request failed');
}

export async function fetchChatSession(sessionId) {
  const res = await fetch(`${API_BASE}/chatbot/session/${encodeURIComponent(sessionId)}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to retrieve chat session');
}

export async function confirmChatbotComplaint(payload) {
  const res = await fetch(`${API_BASE}/chatbot/confirm`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Confirmation failed');
}

export async function fetchChatbotTts(text, language = 'mr') {
  const res = await fetch(`${API_BASE}/chatbot/tts`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ text, language }),
  });
  if (!res.ok) return { available: false };
  return res.json().catch(() => ({ available: false }));
}

export async function fetchComplaintTimeline(grievanceId, role = 'citizen') {
  const res = await fetch(
    `${API_BASE}/complaints/${encodeURIComponent(grievanceId)}/timeline?role=${encodeURIComponent(role)}`,
    { headers: authHeaders() }
  );
  if (!res.ok) return [];
  const data = await res.json();
  return Array.isArray(data) ? data : [];
}

export async function addTimelineMilestone(grievanceId, payload) {
  const res = await fetch(`${API_BASE}/complaints/${encodeURIComponent(grievanceId)}/timeline`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to append timeline event');
}

export async function fetchComplaintReceipt(grievanceId) {
  const res = await fetch(`${API_BASE}/complaints/${encodeURIComponent(grievanceId)}/receipt`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to generate receipt');
}

async function downloadAuthenticatedFile(url, filename, fallbackMsg) {
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(formatFriendlyApiError(err, res.status, fallbackMsg));
  }
  const blob = await res.blob();
  if (Capacitor.isNativePlatform()) {
    return saveAndShareNativeDownload(blob, filename);
  }
  const downloadUrl = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = downloadUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.URL.revokeObjectURL(downloadUrl);
  return true;
}

export async function downloadComplaintReceiptPdf(grievanceId) {
  const url = `${API_BASE}/complaints/${encodeURIComponent(grievanceId)}/receipt/pdf`;
  return downloadAuthenticatedFile(url, `Demo_Receipt_${grievanceId}.pdf`, 'Failed to download receipt PDF');
}

// ── Weekly Report Download API ────────────────────────────────────────────────
export async function downloadWeeklyReport(district = 'Nanded District', period = 'weekly') {
  const url = `${API_BASE}/reports/weekly?district=${encodeURIComponent(district)}&period=${encodeURIComponent(period)}`;
  return downloadAuthenticatedFile(
    url,
    `${period}_grievance_report_${new Date().toISOString().slice(0, 10)}.pdf`,
    'Failed to generate report'
  );
}

export async function downloadAllDepartmentsWeeklyReport(district = 'Nanded District', period = 'weekly', departmentId = '') {
  const deptParam = departmentId ? `&department_id=${encodeURIComponent(departmentId)}` : '';
  const url = `${API_BASE}/reports/weekly/all?district=${encodeURIComponent(district)}&period=${encodeURIComponent(period)}${deptParam}`;
  return downloadAuthenticatedFile(
    url,
    `${period}_grievance_report_${departmentId || 'all'}_${new Date().toISOString().slice(0, 10)}.pdf`,
    'Failed to generate report'
  );
}

export async function downloadAuditLogExport(format = 'csv', filters = {}) {
  const params = new URLSearchParams({ format });
  if (filters.grievance_id) params.set('grievance_id', filters.grievance_id);
  if (filters.actor && filters.actor !== 'ALL') params.set('actor', filters.actor);
  const ext = format === 'pdf' ? 'pdf' : 'csv';
  return downloadAuthenticatedFile(
    `${API_BASE}/audit-logs/export?${params.toString()}`,
    `audit_log_export_${new Date().toISOString().slice(0, 10)}.${ext}`,
    'Failed to export audit logs'
  );
}

export async function fetchSLABacktest(params = {}) {
  const query = new URLSearchParams(params).toString();
  const res = await fetch(`${API_BASE}/sla/backtest${query ? `?${query}` : ''}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch SLA backtest');
}

export async function fetchSLARisk(id) {
  const res = await fetch(`${API_BASE}/sla/risk/${id}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch SLA risk');
}

export async function fetchSLAPreMortem(id) {
  const res = await fetch(`${API_BASE}/sla/premortem/${id}`, {
    method: 'POST',
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch SLA pre-mortem');
}

export async function fetchNotifications() {
  const res = await fetch(`${API_BASE}/notifications`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch notifications');
}

export async function editCitizenGrievance(id, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(id)}/edit`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to update grievance report');
}

// ── E1 Live Policy Versioning APIs ────────────────────────────────────────────
export async function fetchActivePolicy() {
  const res = await fetch(`${API_BASE}/policy/active`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to load active policy');
}

export async function fetchPolicyVersions() {
  const res = await fetch(`${API_BASE}/policy/versions`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to load policy versions');
}

async function parsePolicyJsonOrThrow(res, fallbackMsg) {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data?.detail || data?.cause || fallbackMsg);
    err.policyError = data;
    throw err;
  }
  return data;
}

export async function activatePolicyVersion(versionName) {
  const res = await fetch(`${API_BASE}/admin/policy/activate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ version: versionName }),
  });
  return parsePolicyJsonOrThrow(res, 'Failed to activate policy version');
}

export async function activatePolicyFiles({
  versionName,
  departmentDirectory,
  grievanceCategoryMaster,
  localRules,
  fields,
}) {
  const formData = new FormData();
  formData.append('version_name', versionName);
  formData.append('department_directory', departmentDirectory);
  formData.append('grievance_category_master', grievanceCategoryMaster);
  formData.append('local_rules', localRules);
  formData.append('fields', fields);

  const res = await fetch(`${API_BASE}/admin/policy/activate-files`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });
  return parsePolicyJsonOrThrow(res, 'Policy validation failed');
}

export async function previewPolicyImpact(versionName, departmentId = '') {
  const payload = { version: versionName };
  if (departmentId && departmentId !== 'ALL') payload.department_id = departmentId;
  const res = await fetch(`${API_BASE}/admin/policy/preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  });
  return parsePolicyJsonOrThrow(res, 'Failed to preview policy impact');
}

export async function previewPolicyFiles({
  versionName,
  departmentId = '',
  departmentDirectory,
  grievanceCategoryMaster,
  localRules,
  fields,
}) {
  const formData = new FormData();
  formData.append('version_name', versionName);
  if (departmentId && departmentId !== 'ALL') formData.append('department_id', departmentId);
  formData.append('department_directory', departmentDirectory);
  formData.append('grievance_category_master', grievanceCategoryMaster);
  formData.append('local_rules', localRules);
  formData.append('fields', fields);

  const res = await fetch(`${API_BASE}/admin/policy/preview-files`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  });
  return parsePolicyJsonOrThrow(res, 'Failed to preview uploaded policy files');
}

export async function fetchCasePolicyFields(grievanceId) {
  const res = await fetch(`${API_BASE}/policy/grievances/${encodeURIComponent(grievanceId)}/fields`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch case policy fields');
}

export async function submitCasePolicyAnswers(grievanceId, answersJson) {
  const res = await fetch(`${API_BASE}/policy/grievances/${encodeURIComponent(grievanceId)}/answers`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ answers_json: answersJson }),
  });
  return parseJsonOrThrow(res, 'Failed to save field answers');
}

export async function fetchPolicyWorkOrders(grievanceId = '') {
  const q = grievanceId ? `?grievance_id=${encodeURIComponent(grievanceId)}` : '';
  const res = await fetch(`${API_BASE}/policy/work-orders${q}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to load work orders');
}

// ── E7 Escalation Ladder & Admin Simulated Clock APIs ─────────────────────────
export async function fetchGrievanceEscalation(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/escalation`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to load escalation history');
}

export async function runSlaScheduler(asOf = null) {
  const body = asOf && String(asOf).trim() ? { as_of: String(asOf).trim() } : {};
  const res = await fetch(`${API_BASE}/sla/run-scheduler`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(body),
  });
  return parseJsonOrThrow(res, 'Failed to run SLA scheduler');
}

// ── E3: Linked Tasks APIs ─────────────────────────────────────────────────────
export async function fetchGrievanceTasks(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/tasks`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch linked tasks');
}

export async function fetchDepartmentTasks(deptId) {
  const res = await fetch(`${API_BASE}/tasks/department/${encodeURIComponent(deptId)}`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch department tasks');
}

export async function fetchChainOfCustody(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/chain-of-custody`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch chain of custody');
}

export async function completeStageAndHandoff(taskId, payload = {}) {
  const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/complete-and-handoff`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to complete stage and hand off');
}

export async function updateLinkedTaskStatus(taskId, status) {
  const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/status`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ status }),
  });
  return parseJsonOrThrow(res, 'Failed to update task status');
}

export async function transferLinkedTask(taskId, payload) {
  const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/transfer`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to transfer task');
}

export async function fetchGrievanceFieldWorkerPhotoRequests(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/field-worker-photo-requests`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch field worker photo requests');
}

export async function verifyFieldWorkerPhoto(reqId, { approve = true, note = '' } = {}) {
  const res = await fetch(`${API_BASE}/field-worker/photo-requests/${encodeURIComponent(reqId)}/verify`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ approve, note }),
  });
  return parseJsonOrThrow(res, 'Failed to verify field worker photo');
}

export async function fetchResolutionPhoto(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/resolution-photo`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch resolution photo');
}

export async function fetchUnmaskQuorum(grievanceId) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/unmask-quorum`, {
    headers: authHeaders(),
  });
  return parseJsonOrThrow(res, 'Failed to fetch unmask quorum');
}

export async function submitUnmaskVote(grievanceId, payload) {
  const res = await fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/unmask-vote`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow(res, 'Failed to submit unmask vote');
}
