import React, { useState, useEffect } from 'react';
import {
  Webhook, Mail, MessageCircle, RefreshCw, Zap, AlertTriangle,
  CheckCircle2, Lock, Send
} from 'lucide-react';
import { API_BASE, authHeaders } from '../api';
import { SectionPanel, EmptyState, ErrorState, LoadingState } from './officer/OfficerUi';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    title: 'Autonomous Action & Notification Center',
    subtitle: 'Audit of departmental assignments, simulated multilingual alerts, and webhook dispatch payloads',
    placeholder: 'GRV-LIVE-0001',
    execBtn: 'Execute Actions',
    escalateBtn: 'Escalate SLA',
    refreshAria: 'Refresh action logs',
    whatsappTab: 'WhatsApp',
    emailTab: 'Email Outbox',
    webhooksTab: 'Webhooks',
    unavailable: 'Action Center Unavailable',
    loadingLogs: 'Loading action center logs...',
    noWa: 'No WhatsApp notifications logged',
    noWaDesc: 'Simulated WhatsApp alerts appear here when complaints are routed or updated.',
    noEmail: 'No email alerts logged',
    noEmailDesc: 'Departmental dispatch emails are recorded here when actions run.',
    noWh: 'No webhook dispatches recorded',
    noWhDesc: 'Enter a complaint ID above and click Execute Actions to inspect webhook payloads.',
    piiMasked: 'PII Masked',
    toLbl: 'To:',
    errLoad: 'Failed to load action logs from server.',
    errConnect: 'Unable to connect to Action Center logs.',
    errExec: 'Failed to execute actions.',
    errEsc: 'SLA escalation failed.',
    execOk: (gid, mode) => `Executed actions for ${gid} (${mode}).`,
    escOk: (n) => `SLA Escalation sweep complete: ${n} ticket(s) escalated.`,
  },
  mr: {
    title: 'स्वयंचलित कृती व सूचना केंद्र',
    subtitle: 'विभागीय नेमणुका, बहुभाषिक नागरिक संदेश आणि वेबहूक नोंदींचा आढावा',
    placeholder: 'GRV-LIVE-0001',
    execBtn: 'कृती चालवा',
    escalateBtn: 'SLA वाढवा (Escalate)',
    refreshAria: 'ताजे करा',
    whatsappTab: 'WhatsApp',
    emailTab: 'ईमेल आऊटबॉक्स',
    webhooksTab: 'वेबहूक (Webhooks)',
    unavailable: 'कृती केंद्र उपलब्ध नाही',
    loadingLogs: 'कृती केंद्र नोंदी लोड होत आहेत...',
    noWa: 'कोणतेही WhatsApp संदेश नोंदवलेले नाहीत',
    noWaDesc: 'तक्रार विभागाकडे गेल्यास किंवा स्थिती बदलल्यास संदेश येथे दिसतात.',
    noEmail: 'कोणतेही ईमेल संदेश नाहीत',
    noEmailDesc: 'विभागीय सूचनेचे ईमेल येथे नोंदवले जातात.',
    noWh: 'कोणत्याही वेबहूक नोंदी नाहीत',
    noWhDesc: 'वरील बॉक्समध्ये तक्रार क्रमांक टाकून "कृती चालवा" वर क्लिक करा.',
    piiMasked: 'ओळख लपवलेली',
    toLbl: 'प्रति:',
    errLoad: 'कृती केंद्र नोंदी लोड करता आल्या नाहीत.',
    errConnect: 'कृती केंद्राशी संपर्क साधता आला नाही.',
    errExec: 'कृती चालवण्यात अयशस्वी.',
    errEsc: 'SLA वाढवण्यात अयशस्वी.',
    execOk: (gid, mode) => `${gid} साठी कृती पूर्ण (${mode}).`,
    escOk: (n) => `SLA तपासणी पूर्ण: ${n} तक्रार(री) पुढे पाठवल्या.`,
  },
  hi: {
    title: 'स्वचालित कार्रवाई और सूचना केंद्र',
    subtitle: 'विभागीय आवंटन, बहुभाषी अलर्ट और वेबहूक लॉग का विवरण',
    placeholder: 'GRV-LIVE-0001',
    execBtn: 'कार्रवाई चलाएँ',
    escalateBtn: 'SLA एस्केलेट करें',
    refreshAria: 'रीफ़्रेश करें',
    whatsappTab: 'WhatsApp',
    emailTab: 'ईमेल आउटबॉक्स',
    webhooksTab: 'वेबहूक (Webhooks)',
    unavailable: 'कार्रवाई केंद्र उपलब्ध नहीं',
    loadingLogs: 'कार्रवाई केंद्र लॉग लोड हो रहे हैं...',
    noWa: 'कोई WhatsApp संदेश दर्ज नहीं है',
    noWaDesc: 'शिकायत आवंटित या अपडेट होने पर संदेश यहाँ दिखाई देते हैं।',
    noEmail: 'कोई ईमेल अलर्ट दर्ज नहीं है',
    noEmailDesc: 'कार्रवाई चलने पर विभागीय ईमेल यहाँ दर्ज होते हैं।',
    noWh: 'कोई वेबहूक लॉग दर्ज नहीं है',
    noWhDesc: 'ऊपर शिकायत ID डालकर "कार्रवाई चलाएँ" पर क्लिक करें।',
    piiMasked: 'पहचान सुरक्षित',
    toLbl: 'प्राप्तकर्ता:',
    errLoad: 'कार्रवाई लॉग लोड नहीं हो सके।',
    errConnect: 'कार्रवाई केंद्र से जुड़ने में समस्या।',
    errExec: 'कार्रवाई चलाने में विफल।',
    errEsc: 'SLA एस्केलेशन विफल रहा।',
    execOk: (gid, mode) => `${gid} के लिए कार्रवाई पूर्ण (${mode})।`,
    escOk: (n) => `SLA जांच पूर्ण: ${n} शिकायत(तें) एस्केलेट की गईं।`,
  },
};

export default function ActionCenter({ apiBase = `${API_BASE}/actions` }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const [webhooks, setWebhooks] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [activeView, setActiveView] = useState('whatsapp');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [grievanceIdInput, setGrievanceIdInput] = useState('');
  const [actionMsg, setActionMsg] = useState('');
  const [actionIsError, setActionIsError] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [whRes, notifRes] = await Promise.all([
        fetch(`${apiBase}/webhooks`, { headers: authHeaders() }),
        fetch(`${apiBase}/notifications`, { headers: authHeaders() }),
      ]);
      if (!whRes.ok || !notifRes.ok) throw new Error(c.errLoad);
      setWebhooks(await whRes.json());
      setNotifications(await notifRes.json());
    } catch (err) {
      console.error('ActionCenter load error:', err);
      setLoadError(err?.message || c.errConnect);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, []);

  const handleRunForTicket = async (e) => {
    if (e) e.preventDefault();
    if (!grievanceIdInput.trim() || loading) return;
    setLoading(true);
    setActionMsg('');
    setActionIsError(false);
    try {
      const res = await fetch(`${apiBase}/execute/${grievanceIdInput.trim()}`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ language: lang || 'mr', force_webhook: true }),
      });
      const data = await res.json();
      if (!res.ok) {
        setActionIsError(true);
        setActionMsg(data?.detail || c.errExec);
      } else {
        setActionMsg(c.execOk(data.grievance_id, data.assignment?.mode));
      }
      await loadData();
    } catch {
      setActionIsError(true);
      setActionMsg(c.errExec);
    } finally {
      setLoading(false);
    }
  };

  const handleEscalateSla = async () => {
    if (loading) return;
    setLoading(true);
    setActionMsg('');
    setActionIsError(false);
    try {
      const res = await fetch(`${apiBase}/escalate-sla`, { method: 'POST', headers: authHeaders() });
      const data = await res.json();
      if (!res.ok) {
        setActionIsError(true);
        setActionMsg(data?.detail || c.errEsc);
      } else {
        setActionMsg(c.escOk(data.escalated_count));
      }
      await loadData();
    } catch {
      setActionIsError(true);
      setActionMsg(c.errEsc);
    } finally {
      setLoading(false);
    }
  };

  const whatsappList = notifications.filter((n) => n.channel === 'WHATSAPP');
  const emailList = notifications.filter((n) => n.channel === 'EMAIL');

  return (
    <SectionPanel
      title={c.title}
      subtitle={c.subtitle}
      icon={Zap}
      headerRight={
        <form onSubmit={handleRunForTicket} className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            aria-label={c.placeholder}
            value={grievanceIdInput}
            onChange={(e) => setGrievanceIdInput(e.target.value)}
            placeholder={c.placeholder}
            className="min-h-[44px] w-40 px-3 py-2 text-xs font-mono border border-slate-300 bg-slate-50 focus:bg-white rounded-md uppercase outline-none focus:ring-2 focus:ring-blue-700"
          />
          <button
            type="submit"
            disabled={loading || !grievanceIdInput.trim()}
            className="min-h-[44px] px-3.5 py-2 bg-slate-900 hover:bg-slate-800 disabled:bg-slate-300 text-white text-xs font-semibold rounded-md inline-flex items-center gap-1.5 cursor-pointer transition"
          >
            <Send className="w-3.5 h-3.5" />
            <span>{c.execBtn}</span>
          </button>
          <button
            type="button"
            onClick={handleEscalateSla}
            disabled={loading}
            className="min-h-[44px] px-3.5 py-2 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 text-xs font-semibold rounded-md inline-flex items-center gap-1.5 cursor-pointer transition"
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>{c.escalateBtn}</span>
          </button>
          <button
            type="button"
            onClick={loadData}
            aria-label={c.refreshAria}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center border border-slate-300 rounded-md hover:bg-slate-50 text-slate-800 cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </form>
      }
    >
      <div className="space-y-4">
        {actionMsg && (
          <div
            role="status"
            className={`px-4 py-3 border rounded-md text-xs font-semibold flex items-center gap-2 ${
              actionIsError ? 'bg-rose-50 border-rose-300 text-rose-900' : 'bg-emerald-50 border-emerald-300 text-emerald-900'
            }`}
          >
            {actionIsError ? <AlertTriangle className="w-4 h-4 flex-shrink-0" /> : <CheckCircle2 className="w-4 h-4 flex-shrink-0" />}
            <span>{actionMsg}</span>
          </div>
        )}

        <div className="flex flex-wrap gap-1.5 bg-slate-100 p-1 rounded-md border border-slate-200 w-fit" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeView === 'whatsapp'}
            onClick={() => setActiveView('whatsapp')}
            className={`min-h-[40px] px-3.5 py-1.5 rounded text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition ${
              activeView === 'whatsapp' ? 'bg-white text-slate-950 shadow-2xs border border-slate-200' : 'text-slate-700 hover:text-slate-950'
            }`}
          >
            <MessageCircle className="w-3.5 h-3.5 text-emerald-700" />
            <span className="officer-tabular">{c.whatsappTab} ({whatsappList.length})</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeView === 'email'}
            onClick={() => setActiveView('email')}
            className={`min-h-[40px] px-3.5 py-1.5 rounded text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition ${
              activeView === 'email' ? 'bg-white text-slate-950 shadow-2xs border border-slate-200' : 'text-slate-700 hover:text-slate-950'
            }`}
          >
            <Mail className="w-3.5 h-3.5 text-blue-700" />
            <span className="officer-tabular">{c.emailTab} ({emailList.length})</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeView === 'webhooks'}
            onClick={() => setActiveView('webhooks')}
            className={`min-h-[40px] px-3.5 py-1.5 rounded text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition ${
              activeView === 'webhooks' ? 'bg-white text-slate-950 shadow-2xs border border-slate-200' : 'text-slate-700 hover:text-slate-950'
            }`}
          >
            <Webhook className="w-3.5 h-3.5 text-amber-700" />
            <span className="officer-tabular">{c.webhooksTab} ({webhooks.length})</span>
          </button>
        </div>

        {loadError ? (
          <ErrorState title={c.unavailable} message={loadError} onRetry={loadData} />
        ) : loading && notifications.length === 0 && webhooks.length === 0 ? (
          <LoadingState message={c.loadingLogs} />
        ) : activeView === 'whatsapp' ? (
          <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
            {whatsappList.length === 0 ? (
              <EmptyState title={c.noWa} description={c.noWaDesc} />
            ) : (
              whatsappList.map((n) => (
                <div key={n.notification_id} className="p-4 rounded-md bg-slate-50 border border-slate-200 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-bold text-slate-900 inline-flex items-center gap-2">
                      <span>{n.grievance_id}</span>
                      {n.recipient_address?.includes('MASKED') && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-300 font-sans text-[11px] font-semibold">
                          <Lock className="w-3 h-3" /> {c.piiMasked}
                        </span>
                      )}
                    </span>
                    <span className="text-slate-600 font-medium officer-tabular">
                      {n.recipient_address} · {String(n.language || 'en').toUpperCase()} · {n.created_at}
                    </span>
                  </div>
                  <pre className="whitespace-pre-wrap font-sans text-sm text-slate-900 bg-white p-3 rounded border border-slate-200 leading-relaxed">
                    {n.message_body}
                  </pre>
                </div>
              ))
            )}
          </div>
        ) : activeView === 'email' ? (
          <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
            {emailList.length === 0 ? (
              <EmptyState title={c.noEmail} description={c.noEmailDesc} />
            ) : (
              emailList.map((n) => (
                <div key={n.notification_id} className="p-4 rounded-md bg-slate-50 border border-slate-200 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-900 text-sm">{n.subject}</span>
                    <span className="text-slate-600 font-medium officer-tabular">
                      {c.toLbl} {n.recipient_address} · {n.created_at}
                    </span>
                  </div>
                  <pre className="whitespace-pre-wrap font-sans text-sm text-slate-800 bg-white p-3 rounded border border-slate-200 leading-relaxed">
                    {n.message_body}
                  </pre>
                </div>
              ))
            )}
          </div>
        ) : (
          <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
            {webhooks.length === 0 ? (
              <EmptyState title={c.noWh} description={c.noWhDesc} />
            ) : (
              webhooks.map((w) => (
                <div key={w.webhook_log_id} className="p-4 rounded-md bg-slate-50 border border-slate-200 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-900 border border-emerald-300 font-bold officer-tabular">
                        HTTP {w.http_status}
                      </span>
                      <span className="font-mono font-bold text-slate-900">{w.mock_webhook_id}</span>
                      <span className="text-slate-600">({w.execution_mode})</span>
                    </div>
                    <span className="text-slate-600 font-mono officer-tabular">{w.created_at}</span>
                  </div>
                  <pre className="text-xs bg-slate-900 text-emerald-300 p-3 rounded overflow-x-auto">{w.payload_json}</pre>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </SectionPanel>
  );
}
