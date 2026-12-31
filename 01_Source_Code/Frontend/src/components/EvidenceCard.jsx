import React, { useState, useEffect } from 'react';
import {
  Sparkles, ShieldCheck, AlertTriangle, Clock,
  History, BarChart3, HelpCircle, ThumbsUp
} from 'lucide-react';
import { fetchGrievanceEvidence } from '../api';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    strong: 'STRONG EVIDENCE',
    weak: 'WEAK EVIDENCE',
    none: 'NO PRECEDENT',
    priorityPrefix: 'AI PRIORITY:',
    loading: 'Retrieving historical evidence, SLA model metrics, and explainable priority...',
    errFallback: 'Evidence Retrieval: No historical precedent data available for this case.',
    title: 'Supporting AI Evidence & Precedent Analysis',
    subtitle: 'Retrieval from resolved historical complaints & multi-factor scoring breakdown (advisory only).',
    prioComponents: 'Priority Score Components',
    scoreLbl: 'Score:',
    catSeverity: 'Category Severity (40% weight)',
    sitUrgency: 'Situational Urgency (35% weight)',
    affPop: 'Affected Population (25% weight)',
    rationale: 'Scoring Rationale',
    slaProj: 'SLA Model Projection',
    evidencePts: 'Evidence:',
    pts: 'pts',
    forecastTitle: 'Historical Resolution Forecast',
    noForecast: 'Insufficient resolved cases in historical database to project SLA risk.',
    consistency: 'Precedent Consistency',
    pastCases: 'Comparable Past Cases (Precedents)',
    precedentsCount: (n) => `${n} Precedent(s)`,
    noPastCases: 'No comparable historical cases met the similarity threshold.',
    matchSuffix: '% Match',
    resTime: 'Resolution Time:',
    daysSuffix: 'days',
    resolved: 'Resolved',
  },
  mr: {
    strong: 'भक्कम पुरावा',
    weak: 'सौम्य पुरावा',
    none: 'पूर्वदाखला नाही',
    priorityPrefix: 'AI प्राधान्य:',
    loading: 'पूर्वीचे निराकरण दाखले, SLA अंदाज व प्राधान्य गुण तपासत आहे...',
    errFallback: 'पुरावा तपासणी: या प्रकरणासाठी पूर्वीचा दाखला उपलब्ध नाही.',
    title: 'पूरक AI पुरावा व पूर्वीच्या प्रकरणांचे विश्लेषण',
    subtitle: 'पूर्वी सोडवलेल्या तक्रारींमधील संदर्भ व गुणांकन विश्लेषण (केवळ मार्गदर्शक).',
    prioComponents: 'प्राधान्य गुण घटक',
    scoreLbl: 'गुण:',
    catSeverity: 'प्रवर्ग तीव्रता (४०% भार)',
    sitUrgency: 'तातडीची स्थिती (३५% भार)',
    affPop: 'प्रभावित लोकसंख्या (२५% भार)',
    rationale: 'गुणांकनाचे कारण',
    slaProj: 'SLA कालावधी अंदाज',
    evidencePts: 'पुरावा:',
    pts: 'अंक',
    forecastTitle: 'पूर्वीच्या निराकरणाचा अंदाज',
    noForecast: 'SLA धोक्याचा अंदाज लावण्यासाठी पुरेशी पूर्वीची प्रकरणे उपलब्ध नाहीत.',
    consistency: 'दाखल्यांशी सुसंगतता',
    pastCases: 'तुलनात्मक पूर्वीची प्रकरणे',
    precedentsCount: (n) => `${n} दाखले`,
    noPastCases: 'समानतेच्या निकषात बसणारे पूर्वीचे प्रकरण आढळले नाही.',
    matchSuffix: '% जुळणी',
    resTime: 'निराकरण कालावधी:',
    daysSuffix: 'दिवस',
    resolved: 'निराकरण झाले',
  },
  hi: {
    strong: 'मजबूत प्रमाण',
    weak: 'कमज़ोर प्रमाण',
    none: 'कोई पूर्व उदाहरण नहीं',
    priorityPrefix: 'AI प्राथमिकता:',
    loading: 'पिछले निस्तारण उदाहरण, SLA मॉडल और प्राथमिकता स्कोर लोड हो रहा है...',
    errFallback: 'प्रमाण प्राप्ति: इस मामले के लिए कोई पिछला उदाहरण उपलब्ध नहीं है।',
    title: 'सहायक AI प्रमाण और पूर्व उदाहरण विश्लेषण',
    subtitle: 'निस्तारित पुरानी शिकायतों के आधार पर सलाहकार विश्लेषण।',
    prioComponents: 'प्राथमिकता स्कोर घटक',
    scoreLbl: 'स्कोर:',
    catSeverity: 'श्रेणी गंभीरता (40% भार)',
    sitUrgency: 'तात्कालिक स्थिति (35% भार)',
    affPop: 'प्रभावित जनसंख्या (25% भार)',
    rationale: 'स्कोरिंग तर्क',
    slaProj: 'SLA मॉडल अनुमान',
    evidencePts: 'प्रमाण:',
    pts: 'अंक',
    forecastTitle: 'ऐतिहासिक निस्तारण पूर्वानुमान',
    noForecast: 'SLA जोखिम अनुमान के लिए पर्याप्त पुराने मामले उपलब्ध नहीं हैं।',
    consistency: 'उदाहरण संगतता',
    pastCases: 'तुलनात्मक पिछले मामले',
    precedentsCount: (n) => `${n} उदाहरण`,
    noPastCases: 'समानता मानदंड से मेल खाने वाला कोई पुराना मामला नहीं मिला।',
    matchSuffix: '% मिलान',
    resTime: 'निस्तारण समय:',
    daysSuffix: 'दिन',
    resolved: 'निस्तारित',
  },
};

function VerdictBadge({ verdict, c }) {
  const v = (verdict || 'NO_PRECEDENT').toUpperCase();
  if (v === 'STRONG') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-xs font-bold bg-emerald-50 text-emerald-900 border border-emerald-300">
        <ShieldCheck size={13} className="text-emerald-700" /> {c.strong}
      </span>
    );
  }
  if (v === 'WEAK') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-xs font-bold bg-amber-50 text-amber-900 border border-amber-300">
        <AlertTriangle size={13} className="text-amber-700" /> {c.weak}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-xs font-bold bg-slate-100 text-slate-800 border border-slate-300">
      <HelpCircle size={13} className="text-slate-600" /> {c.none}
    </span>
  );
}

function PriorityPill({ label, score, c }) {
  const map = {
    CRITICAL: 'bg-rose-50 text-rose-900 border-rose-300',
    HIGH:     'bg-amber-50 text-amber-900 border-amber-300',
    MEDIUM:   'bg-slate-50 text-slate-800 border-slate-300',
    LOW:      'bg-white text-slate-700 border-slate-300',
  };
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-xs font-bold border officer-tabular ${map[label] || map.MEDIUM}`}>
      <span>{c.priorityPrefix} {label}</span>
      <span className="opacity-85">({score}/100)</span>
    </span>
  );
}

export default function EvidenceCard({ grievanceId }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let isMounted = true;
    if (!grievanceId) return;
    setLoading(true);
    setError(null);

    fetchGrievanceEvidence(grievanceId)
      .then((res) => { if (isMounted) setData(res); })
      .catch((err) => { if (isMounted) setError(err.message || c.errFallback); })
      .finally(() => { if (isMounted) setLoading(false); });

    return () => { isMounted = false; };
  }, [grievanceId]);

  if (loading) {
    return (
      <div className="bg-white border border-slate-200 rounded-md p-5 text-center text-xs text-slate-700">
        <div className="flex items-center justify-center gap-2 font-semibold">
          <Sparkles className="w-4 h-4 text-blue-700 animate-spin" />
          <span>{c.loading}</span>
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-amber-50 border border-amber-200 rounded-md p-4 text-xs font-medium text-amber-950">
        {error || c.errFallback}
      </div>
    );
  }

  const { evidence, similar_cases = [], predicted_delay_reason, priority_details } = data;
  const parts = priority_details?.parts || {};

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-md p-4 border border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{c.title}</h3>
          <p className="text-xs text-slate-600 mt-0.5">{c.subtitle}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <VerdictBadge verdict={evidence?.verdict} c={c} />
          {priority_details && (
            <PriorityPill label={priority_details.label} score={priority_details.score} c={c} />
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-md p-4 space-y-3">
          <div className="flex items-center justify-between border-b border-slate-200 pb-2">
            <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <BarChart3 size={14} className="text-blue-700" />
              <span>{c.prioComponents}</span>
            </h4>
            <span className="text-xs font-bold text-slate-900 officer-tabular">
              {c.scoreLbl} <span className="text-blue-800">{priority_details?.score || 50}</span> / 100
            </span>
          </div>

          <div className="space-y-2.5 officer-tabular">
            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-slate-700 font-medium">{c.catSeverity}</span>
                <span className="font-bold text-slate-900">{Math.round((parts.severity || 0.5) * 100)}%</span>
              </div>
              <div className="w-full bg-slate-100 rounded-sm h-1.5 overflow-hidden">
                <div className="bg-blue-700 h-1.5" style={{ width: `${Math.min(100, Math.round((parts.severity || 0.5) * 100))}%` }} />
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-slate-700 font-medium">{c.sitUrgency}</span>
                <span className="font-bold text-slate-900">{Math.round((parts.urgency || 0.5) * 100)}%</span>
              </div>
              <div className="w-full bg-slate-100 rounded-sm h-1.5 overflow-hidden">
                <div className="bg-amber-600 h-1.5" style={{ width: `${Math.min(100, Math.round((parts.urgency || 0.5) * 100))}%` }} />
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-slate-700 font-medium">{c.affPop}</span>
                <span className="font-bold text-slate-900">{Math.round((parts.affected || 0.3) * 100)}%</span>
              </div>
              <div className="w-full bg-slate-100 rounded-sm h-1.5 overflow-hidden">
                <div className="bg-emerald-700 h-1.5" style={{ width: `${Math.min(100, Math.round((parts.affected || 0.3) * 100))}%` }} />
              </div>
            </div>
          </div>

          {priority_details?.reasons?.length > 0 && (
            <div className="bg-slate-50 border border-slate-200 rounded-md p-3 text-xs text-slate-800 space-y-1">
              <span className="font-bold text-slate-900 block text-[11px] uppercase tracking-wider">{c.rationale}</span>
              <ul className="list-disc list-inside space-y-0.5">
                {priority_details.reasons.map((r, idx) => <li key={idx} className="leading-snug">{r}</li>)}
              </ul>
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-md p-4 space-y-3">
          <div className="flex items-center justify-between border-b border-slate-200 pb-2">
            <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <Clock size={14} className="text-amber-700" />
              <span>{c.slaProj}</span>
            </h4>
            <span className="text-xs font-bold text-slate-700 officer-tabular">
              {c.evidencePts} {evidence?.score || 0} {c.pts}
            </span>
          </div>

          <div className="p-3 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-900 space-y-1">
            <span className="font-bold text-slate-900 flex items-center gap-1.5">
              <AlertTriangle size={13} className="text-amber-700" />
              <span>{c.forecastTitle}</span>
            </span>
            <p className="leading-relaxed text-slate-700">{predicted_delay_reason || c.noForecast}</p>
          </div>

          {evidence?.reasons?.length > 0 && (
            <div className="space-y-1 text-xs">
              <span className="text-slate-700 text-[11px] uppercase font-bold tracking-wider">{c.consistency}</span>
              <ul className="text-xs text-slate-700 space-y-1">
                {evidence.reasons.map((r, i) => (
                  <li key={i} className="flex items-start gap-1.5 leading-snug">
                    <span className="text-blue-700 font-bold">•</span>
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-md p-4 space-y-3">
        <div className="flex items-center justify-between border-b border-slate-200 pb-2">
          <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
            <History size={14} className="text-blue-700" />
            <span>{c.pastCases}</span>
          </h4>
          <span className="text-xs font-semibold text-slate-700 officer-tabular">{c.precedentsCount(similar_cases.length)}</span>
        </div>

        {similar_cases.length === 0 ? (
          <p className="text-xs text-slate-600 italic py-2">{c.noPastCases}</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {similar_cases.map((item, idx) => (
              <div key={item.id || idx} className="bg-slate-50 border border-slate-200 rounded-md p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-slate-900">{item.id || item.grievance_id}</span>
                  <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-blue-50 text-blue-900 border border-blue-200 officer-tabular">
                    {Math.round(item.similarity * 100)}{c.matchSuffix}
                  </span>
                </div>
                <div className="text-xs text-slate-700 line-clamp-1 font-medium">
                  <strong className="text-slate-900">{item.category}</strong>{item.subcategory ? ` → ${item.subcategory}` : ''}
                </div>
                <p className="text-slate-800 text-xs bg-white p-2.5 rounded border border-slate-200 leading-snug line-clamp-3">"{item.snippet}"</p>
                <div className="pt-1.5 border-t border-slate-200 space-y-1 text-[11px] text-slate-700">
                  <div className="flex justify-between items-center">
                    <span>{c.resTime}</span>
                    <span className="font-bold text-emerald-800 officer-tabular">
                      {item.days_to_resolve != null ? `${item.days_to_resolve} ${c.daysSuffix}` : c.resolved}
                    </span>
                  </div>
                  {item.citizen_feedback && item.citizen_feedback !== 'Not provided' && (
                    <div className="flex items-start gap-1 text-slate-800 bg-white p-1.5 rounded border border-slate-200">
                      <ThumbsUp size={11} className="text-blue-700 mt-0.5 flex-shrink-0" />
                      <span className="line-clamp-2 italic">"{item.citizen_feedback}"</span>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
