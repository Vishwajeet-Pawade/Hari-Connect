import React, { useEffect, useState } from 'react';
import { ShieldAlert, Clock, ArrowUpRight, AlertTriangle } from 'lucide-react';
import { useUi } from '../context/UiContext';
import { fetchGrievanceEscalation } from '../api';

const COPY = {
  en: {
    title: 'Escalation Ladder & Preserved Deadlines',
    levelLbl: 'Current Level',
    ownerLbl: 'Current Escalation Owner',
    windowsLbl: 'Escalation Windows (Supervisor | Senior)',
    origAgeLbl: 'Original Submission Date',
    origDueLbl: 'Original SLA Deadline',
    revisedDueLbl: 'Revised SLA Deadline',
    activeTimerLbl: 'Active Level Timer',
    humanFlag: 'Flagged for Mandatory Human Intervention',
    levels: {
      OFFICER: 'Officer',
      SUPERVISOR: 'Supervisor',
      SENIOR: 'Senior Officer',
      HUMAN_INTERVENTION: 'Human Intervention',
    },
    histTitle: 'Escalation History',
    noHist: 'Still at initial Officer level; no escalations triggered yet.',
    colFromTo: 'Level Transition',
    colTrigger: 'Trigger',
    colPrevDue: 'Preserved Prev. Deadline',
    colNewDue: 'New Level Deadline',
    colTime: 'Recorded At',
  },
  hi: {
    title: 'एस्केलेशन स्तर और सुरक्षित समय-सीमा',
    levelLbl: 'वर्तमान स्तर',
    ownerLbl: 'वर्तमान प्रभारी',
    windowsLbl: 'एस्केलेशन अवधि (पर्यवेक्षक | वरिष्ठ)',
    origAgeLbl: 'मूल शिकायत तिथि',
    origDueLbl: 'मूल SLA समय-सीमा',
    revisedDueLbl: 'संशोधित SLA समय-सीमा',
    activeTimerLbl: 'सक्रिय स्तर टाइमर',
    humanFlag: 'अनिवार्य मानवीय हस्तक्षेप के लिए चिह्नित',
    levels: {
      OFFICER: 'अधिकारी',
      SUPERVISOR: 'पर्यवेक्षक',
      SENIOR: 'वरिष्ठ अधिकारी',
      HUMAN_INTERVENTION: 'मानवीय हस्तक्षेप',
    },
    histTitle: 'एस्केलेशन इतिहास',
    noHist: 'वर्तमान में प्रारंभिक अधिकारी स्तर पर है; कोई एस्केलेशन नहीं हुआ।',
    colFromTo: 'स्तर परिवर्तन',
    colTrigger: 'कारण',
    colPrevDue: 'सुरक्षित पिछली समय-सीमा',
    colNewDue: 'नई स्तर समय-सीमा',
    colTime: 'तिथि/समय',
  },
  mr: {
    title: 'एस्केलेशन टप्पे आणि जतन केलेल्या मुदती',
    levelLbl: 'सध्याचा स्तर',
    ownerLbl: 'सध्याचे जबाबदार अधिकारी',
    windowsLbl: 'एस्केलेशन कालावधी (पर्यवेक्षक | वरिष्ठ)',
    origAgeLbl: 'मूळ तक्रार दिनांक',
    origDueLbl: 'मूळ SLA मुदत',
    revisedDueLbl: 'सुधारित SLA मुदत',
    activeTimerLbl: 'सक्रिय स्तर टाइमर',
    humanFlag: 'अनिवार्य मानवी हस्तक्षेपासाठी चिन्हांकित',
    levels: {
      OFFICER: 'अधिकारी',
      SUPERVISOR: 'पर्यवेक्षक',
      SENIOR: 'वरिष्ठ अधिकारी',
      HUMAN_INTERVENTION: 'मानवी हस्तक्षेप',
    },
    histTitle: 'एस्केलेशन इतिहास',
    noHist: 'सध्या प्रारंभिक अधिकारी स्तरावर आहे; अद्याप एस्केलेशन झालेले नाही.',
    colFromTo: 'स्तर बदल',
    colTrigger: 'ट्रिगर',
    colPrevDue: 'मागील जतन मुदत',
    colNewDue: 'नवीन स्तर मुदत',
    colTime: 'नोंद वेळ',
  },
};

export default function EscalationTimelineCard({ grievanceId, refreshKey = '' }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const [data, setData] = useState(null);

  useEffect(() => {
    if (!grievanceId) return;
    let cancelled = false;
    fetchGrievanceEscalation(grievanceId)
      .then((res) => {
        if (!cancelled) setData(res || null);
      })
      .catch(() => {
        if (!cancelled) setData(null);
      });
    return () => {
      cancelled = true;
    };
  }, [grievanceId, refreshKey]);

  if (!data) return null;

  const levelKey = data.escalation_level || 'OFFICER';
  const levelLabel = c.levels[levelKey] || levelKey;

  return (
    <div className="bg-slate-50 border border-slate-300 rounded-md p-4 space-y-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-bold text-sm text-[#073B3E] flex items-center gap-2">
          <ArrowUpRight size={16} />
          <span>{c.title}</span>
        </div>
        <span
          className={`px-2.5 py-0.5 rounded font-bold border ${
            data.human_intervention_flagged || levelKey === 'HUMAN_INTERVENTION'
              ? 'bg-rose-100 text-rose-900 border-rose-300'
              : levelKey === 'SENIOR'
                ? 'bg-amber-100 text-amber-950 border-amber-300'
                : levelKey === 'SUPERVISOR'
                  ? 'bg-blue-100 text-blue-900 border-blue-300'
                  : 'bg-white text-slate-800 border-slate-300'
          }`}
        >
          {levelLabel}
        </span>
      </div>

      {data.human_intervention_flagged && (
        <div className="p-2.5 bg-rose-50 border border-rose-300 rounded flex items-center gap-2 text-rose-950 font-bold">
          <AlertTriangle size={15} />
          <span>{c.humanFlag}</span>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-white border border-slate-200 rounded p-3">
        <div>
          <div className="text-slate-500 font-semibold">{c.ownerLbl}</div>
          <div className="font-bold text-slate-900 mt-0.5">
            {data.escalation_owner_name} ({data.escalation_owner_role})
          </div>
        </div>
        <div>
          <div className="text-slate-500 font-semibold">{c.origAgeLbl}</div>
          <div className="font-mono font-bold text-slate-900 mt-0.5">{data.original_submission_date || '—'}</div>
        </div>
        <div>
          <div className="text-slate-500 font-semibold">{c.origDueLbl}</div>
          <div className="font-mono font-bold text-slate-900 mt-0.5">{data.original_sla_due_date || '—'}</div>
        </div>
        {data.revised_sla_due_date && data.revised_sla_due_date !== data.original_sla_due_date && (
          <div>
            <div className="text-slate-500 font-semibold">
              {c.revisedDueLbl} {data.policy_version ? `(${data.policy_version})` : ''}
            </div>
            <div className="font-mono font-bold text-[#073B3E] mt-0.5">{data.revised_sla_due_date}</div>
          </div>
        )}
        <div>
          <div className="text-slate-500 font-semibold">{c.activeTimerLbl}</div>
          <div className="font-mono font-bold text-[#073B3E] mt-0.5 flex items-center gap-1">
            <Clock size={12} />
            <span>{data.level_due_at || data.revised_sla_due_date || data.original_sla_due_date || '—'}</span>
          </div>
        </div>
        <div className="sm:col-span-2">
          <div className="text-slate-500 font-semibold">{c.windowsLbl}</div>
          <div className="font-mono font-bold text-slate-900 mt-0.5">
            {data.supervisor_hours}h | {data.senior_hours}h
          </div>
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="font-bold text-[#073B3E] flex items-center gap-1.5">
          <ShieldAlert size={14} />
          <span>{c.histTitle} ({(data.history || []).length})</span>
        </div>
        {(data.history || []).length === 0 ? (
          <p className="text-slate-600 italic">{c.noHist}</p>
        ) : (
          <div className="overflow-x-auto bg-white border border-slate-200 rounded">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 text-slate-800 border-b border-slate-200">
                <tr>
                  <th className="py-2 px-3 font-bold">{c.colFromTo}</th>
                  <th className="py-2 px-3 font-bold">{c.colTrigger}</th>
                  <th className="py-2 px-3 font-bold">{c.colPrevDue}</th>
                  <th className="py-2 px-3 font-bold">{c.colNewDue}</th>
                  <th className="py-2 px-3 font-bold">{c.colTime}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {data.history.map((item) => (
                  <tr key={item.id}>
                    <td className="py-2 px-3 font-semibold">
                      {(c.levels[item.from_level] || item.from_level)} → {(c.levels[item.to_level] || item.to_level)}
                    </td>
                    <td className="py-2 px-3 font-mono">{item.trigger_key}</td>
                    <td className="py-2 px-3 font-mono">{item.previous_deadline || '—'}</td>
                    <td className="py-2 px-3 font-mono">{item.new_deadline || c.levels.HUMAN_INTERVENTION}</td>
                    <td className="py-2 px-3 font-mono">{item.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
