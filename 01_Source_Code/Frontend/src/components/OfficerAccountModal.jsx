import React, { useState } from 'react';
import { Landmark, ShieldCheck, Building2, CheckCircle2, FileCheck2, KeyRound, Eye, EyeOff, AlertTriangle } from 'lucide-react';
import { EnterpriseModal, MetaField } from './officer/OfficerUi';
import { changeOwnPassword } from '../api';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    title: 'Officer Account Dossier',
    subtitle: 'Nanded District Grievance Console · Verified Session Profile',
    footerNote: 'Demo Operational Session · Role-Scoped Clearance',
    closeBtn: 'Close Dossier',
    roleHeading: 'Authenticated Department Officer',
    deptRole: (d, r) => `Department: ${d || 'General'} · Role: ${(r || '').toUpperCase()}`,
    activeSession: 'Active Session',
    accountId: 'Account ID',
    username: 'Username',
    deptCode: 'Department Code',
    contact: 'Contact',
    officialAccount: 'Official Account',
    jurisdictionLbl: 'Jurisdiction Scope',
    jurisdictionVal: 'District Grievance Redressal Console · Nanded Division (16 Talukas)',
    capHeading: 'Authorized Officer Capabilities',
    cap1Title: 'Departmental Triage:',
    cap1Desc: 'Inspect assigned complaints, add timeline milestones, request citizen clarification, and propose resolutions.',
    cap2Title: 'Incident Cluster Oversight:',
    cap2Desc: 'Review multilingual duplicate clusters and confirm consolidated incident groups without hiding individual reports.',
    cap3Title: 'SLA & Governance Reporting:',
    cap3Desc: 'Monitor deadline risk, trigger Action Center escalations, and export weekly PDF audit reports.',
    talukasHeading: 'Covered Administrative Talukas',
    rbacTitle: 'Role-Based Access Enforcement',
    rbacSub: 'Department isolation & protected-case PII masking enforced server-side',
    verified: 'Verified',
  },
  mr: {
    title: 'अधिकारी खाते प्रोफाइल',
    subtitle: 'नांदेड जिल्हा तक्रार निवारण कक्ष · सत्यापित सत्र',
    footerNote: 'सक्रिय सत्र · भूमिका-आधारित प्रवेश',
    closeBtn: 'प्रोफाइल बंद करा',
    roleHeading: 'अधिकृत विभाग अधिकारी',
    deptRole: (d, r) => `विभाग: ${d || 'सामान्य'} · भूमिका: ${(r || '').toUpperCase()}`,
    activeSession: 'सक्रिय सत्र',
    accountId: 'खाते क्रमांक',
    username: 'युझरनेम',
    deptCode: 'विभाग कोड',
    contact: 'संपर्क',
    officialAccount: 'अधिकृत खाते',
    jurisdictionLbl: 'कार्यक्षेत्र',
    jurisdictionVal: 'जिल्हा तक्रार निवारण कक्ष · नांदेड विभाग (१६ तालुके)',
    capHeading: 'अधिकाऱ्यांचे अधिकृत अधिकार',
    cap1Title: 'विभागीय तपासणी:',
    cap1Desc: 'नेमलेल्या तक्रारी पहा, प्रगती नोंदी जोडा, नागरिकांकडे खुलासा मागा व निराकरण प्रस्तावित करा.',
    cap2Title: 'दुबार तक्रार गट देखरेख:',
    cap2Desc: 'मराठी, हिंदी व इंग्रजीतील समान तक्रारींचे गट तपासा आणि स्वतंत्र नोंद न लपवता एकत्र करा.',
    cap3Title: 'SLA व प्रशासन अहवाल:',
    cap3Desc: 'मुदत धोका निरीक्षण करा, कृती केंद्र चालवा आणि साप्ताहिक PDF अहवाल तयार करा.',
    talukasHeading: 'अंतर्भूत तालुके',
    rbacTitle: 'भूमिका-आधारित सुरक्षा नियंत्रण',
    rbacSub: 'विभाग मर्यादा व गोपनीय तक्रारींची ओळख-सुरक्षा सर्व्हरवर लागू केली आहे',
    verified: 'सत्यापित',
  },
  hi: {
    title: 'अधिकारी खाता विवरण',
    subtitle: 'नांदेड़ जिला शिकायत निवारण कक्ष · सत्यापित सत्र',
    footerNote: 'सक्रिय सत्र · भूमिका-आधारित पहुँच',
    closeBtn: 'प्रोफ़ाइल बंद करें',
    roleHeading: 'प्रमाणित विभाग अधिकारी',
    deptRole: (d, r) => `विभाग: ${d || 'सामान्य'} · भूमिका: ${(r || '').toUpperCase()}`,
    activeSession: 'सक्रिय सत्र',
    accountId: 'खाता आईडी',
    username: 'यूज़रनेम',
    deptCode: 'विभाग कोड',
    contact: 'संपर्क',
    officialAccount: 'आधिकारिक खाता',
    jurisdictionLbl: 'कार्यक्षेत्र',
    jurisdictionVal: 'जिला शिकायत निवारण कक्ष · नांदेड़ मंडल (16 तालुके)',
    capHeading: 'अधिकारी के अधिकृत कार्य',
    cap1Title: 'विभागीय कार्रवाई:',
    cap1Desc: 'आवंटित शिकायतें देखें, प्रगति अपडेट जोड़ें, नागरिक से स्पष्टीकरण माँगें और समाधान प्रस्तावित करें।',
    cap2Title: 'डुप्लिकेट समूह निगरानी:',
    cap2Desc: 'विभिन्न भाषाओं की समान शिकायतों की समीक्षा करें और व्यक्तिगत रिकॉर्ड सुरक्षित रखते हुए समूह पक्का करें।',
    cap3Title: 'SLA और प्रशासन रिपोर्ट:',
    cap3Desc: 'समय-सीमा जोखिम देखें, कार्रवाई केंद्र चलाएँ और साप्ताहिक PDF रिपोर्ट डाउनलोड करें।',
    talukasHeading: 'अंतर्गत प्रशासनिक तालुके',
    rbacTitle: 'भूमिका-आधारित सुरक्षा नियंत्रण',
    rbacSub: 'विभाग सीमा और गोपनीय मामलों की पहचान सुरक्षा सर्वर द्वारा नियंत्रित है',
    verified: 'सत्यापित',
  },
};

export default function OfficerAccountModal({ isOpen, onClose, currentUser }) {
  const { lang, notify } = useUi();
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showCur, setShowCur] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [pwSubmitting, setPwSubmitting] = useState(false);
  const [pwError, setPwError] = useState('');
  const [pwSuccess, setPwSuccess] = useState('');
  if (!isOpen || !currentUser) return null;
  const c = COPY[lang] || COPY.en;

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    setPwError('');
    setPwSuccess('');
    if (newPw.length < 6) {
      setPwError('New password must be at least 6 characters long.');
      return;
    }
    if (newPw !== confirmPw) {
      setPwError('New password and confirmation do not match.');
      return;
    }
    if (newPw === curPw) {
      setPwError('Please choose a different password from your current password.');
      return;
    }
    setPwSubmitting(true);
    try {
      await changeOwnPassword({ current_password: curPw, new_password: newPw });
      setCurPw('');
      setNewPw('');
      setConfirmPw('');
      setPwSuccess('Password updated successfully. Your new password is now active.');
      if (notify) notify({ type: 'success', message: 'Password updated successfully.' });
    } catch (err) {
      setPwError(err?.message || 'Unable to update password. Please check your current password.');
    } finally {
      setPwSubmitting(false);
    }
  };

  return (
    <EnterpriseModal
      isOpen={isOpen}
      onClose={onClose}
      title={c.title}
      subtitle={c.subtitle}
      icon={Landmark}
      maxWidth="max-w-xl"
      footer={
        <div className="w-full flex items-center justify-between gap-3">
          <span className="text-xs text-slate-600 font-medium">{c.footerNote}</span>
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-4 py-2 bg-[#05333A] hover:bg-[#0A3A40] text-white rounded-sm text-xs font-semibold transition cursor-pointer"
          >
            {c.closeBtn}
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="p-4 rounded-sm bg-[#F4F7F7] border border-slate-200 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <span className="text-[11px] uppercase font-bold text-slate-600 tracking-wider">{c.roleHeading}</span>
              <h3 className="text-lg font-bold text-[#05333A] mt-0.5" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                {currentUser.name}
              </h3>
              <p className="text-xs font-semibold text-[#0A3A40] mt-0.5">
                {c.deptRole(currentUser.department_name ? `${currentUser.department_name} (${currentUser.department_id})` : currentUser.department_id, currentUser.role)}
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-900 bg-emerald-50 px-2.5 py-1 rounded border border-emerald-300">
              <ShieldCheck className="w-3.5 h-3.5" /> {c.activeSession}
            </span>
          </div>

          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-200">
            <MetaField label={c.accountId} value={currentUser.user_id} mono />
            <MetaField label={c.username} value={`@${currentUser.username}`} mono />
            <MetaField label={c.deptCode} value={currentUser.department_name ? `${currentUser.department_name} (${currentUser.department_id})` : (currentUser.department_id || 'ALL')} />
            <MetaField label={c.contact} value={currentUser.phone || c.officialAccount} mono={Boolean(currentUser.phone)} />
            <MetaField span2 label={c.jurisdictionLbl} value={c.jurisdictionVal} />
          </dl>
        </div>

        <div className="p-4 rounded-md bg-white border border-slate-200 space-y-2.5">
          <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider">{c.capHeading}</h4>
          <ul className="space-y-2 text-xs text-slate-800">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 flex-shrink-0 mt-0.5" />
              <span><strong>{c.cap1Title}</strong> {c.cap1Desc}</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 flex-shrink-0 mt-0.5" />
              <span><strong>{c.cap2Title}</strong> {c.cap2Desc}</span>
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 flex-shrink-0 mt-0.5" />
              <span><strong>{c.cap3Title}</strong> {c.cap3Desc}</span>
            </li>
          </ul>
        </div>

        <div className="p-3.5 rounded-md bg-slate-50 border border-slate-200 text-xs text-slate-700 space-y-1">
          <div className="font-bold text-slate-900 flex items-center gap-1.5">
            <Building2 className="w-3.5 h-3.5 text-blue-700" />
            <span>{c.talukasHeading}</span>
          </div>
          <p className="leading-relaxed">
            Nanded, Mukhed, Degloor, Biloli, Kandhar, Bhokar, Loha, Hadgaon, Kinwat, Mudkhed, Ardhapur, Himayatnagar, Dharmabad, Umri, Naigaon, Mahur.
          </p>
        </div>

        <div className="p-4 rounded-md bg-white border border-slate-200 space-y-3">
          <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-1.5">
            <KeyRound className="w-3.5 h-3.5 text-[#05333A]" />
            <span>Change Password</span>
          </h4>
          {pwError && (
            <div role="alert" className="p-2.5 rounded-md bg-rose-50 border border-rose-200 text-rose-900 text-xs font-semibold flex items-start gap-2">
              <AlertTriangle size={14} className="text-rose-700 flex-shrink-0 mt-0.5" aria-hidden="true" />
              <span>{pwError}</span>
            </div>
          )}
          {pwSuccess && (
            <div role="status" className="p-2.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold flex items-start gap-2">
              <CheckCircle2 size={14} className="text-emerald-700 flex-shrink-0 mt-0.5" aria-hidden="true" />
              <span>{pwSuccess}</span>
            </div>
          )}
          <form onSubmit={handlePasswordSubmit} className="space-y-2.5 text-xs">
            <div>
              <label htmlFor="off-cur-pw" className="block font-bold text-slate-700 mb-1">Current Password</label>
              <div className="relative">
                <input
                  id="off-cur-pw"
                  type={showCur ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={curPw}
                  onChange={(e) => setCurPw(e.target.value)}
                  className="w-full min-h-[40px] px-3 pr-10 py-1.5 rounded-md border border-slate-300 text-xs outline-none focus:ring-2 focus:ring-civic-700"
                />
                <button
                  type="button"
                  onClick={() => setShowCur((v) => !v)}
                  aria-label={showCur ? 'Hide password' : 'Show password'}
                  className="absolute right-0 top-0 h-[40px] w-[40px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
                >
                  {showCur ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label htmlFor="off-new-pw" className="block font-bold text-slate-700 mb-1">New Password (min 6 chars)</label>
                <div className="relative">
                  <input
                    id="off-new-pw"
                    type={showNew ? 'text' : 'password'}
                    required
                    minLength={6}
                    autoComplete="new-password"
                    value={newPw}
                    onChange={(e) => setNewPw(e.target.value)}
                    className="w-full min-h-[40px] px-3 pr-10 py-1.5 rounded-md border border-slate-300 text-xs outline-none focus:ring-2 focus:ring-civic-700"
                  />
                  <button
                    type="button"
                    onClick={() => setShowNew((v) => !v)}
                    aria-label={showNew ? 'Hide password' : 'Show password'}
                    className="absolute right-0 top-0 h-[40px] w-[40px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
                  >
                    {showNew ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
                  </button>
                </div>
              </div>
              <div>
                <label htmlFor="off-confirm-pw" className="block font-bold text-slate-700 mb-1">Confirm New Password</label>
                <div className="relative">
                  <input
                    id="off-confirm-pw"
                    type={showConfirm ? 'text' : 'password'}
                    required
                    minLength={6}
                    autoComplete="new-password"
                    value={confirmPw}
                    onChange={(e) => setConfirmPw(e.target.value)}
                    className="w-full min-h-[40px] px-3 pr-10 py-1.5 rounded-md border border-slate-300 text-xs outline-none focus:ring-2 focus:ring-civic-700"
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm((v) => !v)}
                    aria-label={showConfirm ? 'Hide password' : 'Show password'}
                    className="absolute right-0 top-0 h-[40px] w-[40px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
                  >
                    {showConfirm ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
                  </button>
                </div>
              </div>
            </div>
            <div className="pt-1 flex justify-end">
              <button
                type="submit"
                disabled={pwSubmitting}
                className="min-h-[40px] px-4 py-1.5 bg-[#05333A] hover:bg-[#0A3A40] disabled:bg-slate-300 text-white rounded-sm text-xs font-semibold transition cursor-pointer"
              >
                {pwSubmitting ? 'Updating...' : 'Update Password'}
              </button>
            </div>
          </form>
        </div>

        <div className="flex items-center justify-between p-3 rounded-md bg-emerald-50 border border-emerald-200 text-xs">
          <div className="flex items-center gap-2.5">
            <FileCheck2 className="w-4 h-4 text-emerald-700" />
            <div>
              <span className="font-bold text-emerald-950 block">{c.rbacTitle}</span>
              <span className="text-[11px] text-emerald-900">{c.rbacSub}</span>
            </div>
          </div>
          <span className="text-[11px] font-bold uppercase px-2 py-0.5 bg-emerald-800 text-white rounded">{c.verified}</span>
        </div>
      </div>
    </EnterpriseModal>
  );
}
