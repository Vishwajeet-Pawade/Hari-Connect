import React, { useState, useEffect } from 'react';
import {
  User, ShieldCheck, Phone, MapPin, CheckCircle2, X,
  Lock, Eye, EyeOff, Save
} from 'lucide-react';
import { useUi } from '../context/UiContext';
import { updateOwnProfile, changeOwnPassword } from '../api';

const ACCOUNT_I18N = {
  en: {
    title: 'Citizen Profile & Account Dossier',
    authBadge: 'Authenticated',
    portalSub: 'Nanded District Grievance Portal',
    closeTitle: 'Close Profile',
    regName: 'Registered Citizen Name',
    sessionActive: 'Session Active',
    mobileLabel: 'Primary Mobile:',
    notProvided: 'Not provided',
    roleLabel: 'Account Role:',
    scopeLabel: 'Portal Scope:',
    scopeText: 'Authenticated Citizen Grievance Filing & Tracking',
    editProfileTitle: 'Edit Profile Details',
    fullNameLabel: 'Full Name',
    phoneLabel: 'Mobile Number',
    saveProfileBtn: 'Save Profile',
    savingProfile: 'Saving...',
    profileSaved: 'Profile details updated.',
    nameMinErr: 'Full name must be at least 2 characters.',
    phoneMinErr: 'Please enter a valid mobile number (at least 8 digits).',
    changePwTitle: 'Change Password',
    curPwLabel: 'Current Password',
    newPwLabel: 'New Password',
    confirmPwLabel: 'Confirm New Password',
    updatePwBtn: 'Update Password',
    updatingPw: 'Updating...',
    pwUpdated: 'Password updated successfully.',
    pwMinErr: 'New password must be at least 6 characters.',
    pwMismatchErr: 'New passwords do not match.',
    pwSameErr: 'New password must be different from your current password.',
    rightsTitle: 'Demo Portal Workflow & SLA Notice',
    slaTitle: 'Target SLA Window (Demo):',
    slaDesc: 'Civic grievances are tracked against prototype category targets (3 to 7 days).',
    confirmTitle: 'Citizen Confirmation & Dispute:',
    confirmDesc: 'Proposed resolutions require citizen confirmation or reopen with priority stars.',
    verifiedFooter: 'Authenticated via active session',
    closeBtn: 'Close',
  },
  mr: {
    title: 'नागरिक प्रोफाइल आणि खाते तपशील',
    authBadge: 'पडताळलेले',
    portalSub: 'नांदेड जिल्हा तक्रार निवारण पोर्टल',
    closeTitle: 'प्रोफाइल बंद करा',
    regName: 'नोंदणीकृत नागरिकाचे नाव',
    sessionActive: 'सत्र सक्रिय',
    mobileLabel: 'प्राथमिक मोबाइल:',
    notProvided: 'दिलेले नाही',
    roleLabel: 'खाते भूमिका:',
    scopeLabel: 'पोर्टल कार्यक्षेत्र:',
    scopeText: 'अधिकृत नागरिक तक्रार नोंदणी व ट्रॅकिंग',
    editProfileTitle: 'प्रोफाइल माहिती संपादित करा',
    fullNameLabel: 'पूर्ण नाव',
    phoneLabel: 'मोबाइल क्रमांक',
    saveProfileBtn: 'प्रोफाइल जतन करा',
    savingProfile: 'जतन होत आहे...',
    profileSaved: 'प्रोफाइल माहिती अद्यतनित केली.',
    nameMinErr: 'पूर्ण नाव किमान २ अक्षरांचे असावे.',
    phoneMinErr: 'कृपया वैध मोबाइल क्रमांक (किमान ८ अंक) प्रविष्ट करा.',
    changePwTitle: 'पासवर्ड बदला',
    curPwLabel: 'सध्याचा पासवर्ड',
    newPwLabel: 'नवीन पासवर्ड',
    confirmPwLabel: 'नवीन पासवर्डची खात्री करा',
    updatePwBtn: 'पासवर्ड अद्यतनित करा',
    updatingPw: 'अद्यतनित होत आहे...',
    pwUpdated: 'पासवर्ड यशस्वीरित्या बदलला.',
    pwMinErr: 'नवीन पासवर्ड किमान ६ अक्षरांचा असावा.',
    pwMismatchErr: 'नवीन पासवर्ड जुळत नाहीत.',
    pwSameErr: 'नवीन पासवर्ड सध्याच्या पासवर्डपेक्षा वेगळा असावा.',
    rightsTitle: 'डेमो पोर्टल कार्यपद्धती व मुदत सूचना',
    slaTitle: 'अपेक्षित मुदत कालावधी (डेमो):',
    slaDesc: 'नागरी तक्रारी नमुना विषय मुदतीनुसार (३ ते ७ दिवस) ट्रैक केल्या जातात.',
    confirmTitle: 'नागरिक खात्री व तक्रार पुन्हा उघडणे:',
    confirmDesc: 'निवारण नोंदवल्यानंतर नागरिकांची खात्री आवश्यक असते किंवा प्राधान्यांसह तक्रार पुन्हा उघडते.',
    verifiedFooter: 'सक्रिय सत्राद्वारे पडताळलेले',
    closeBtn: 'बंद करा',
  },
  hi: {
    title: 'नागरिक प्रोफाइल व खाता विवरण',
    authBadge: 'सत्यापित',
    portalSub: 'नांदेड़ जिला शिकायत निवारण पोर्टल',
    closeTitle: 'प्रोफाइल बंद करें',
    regName: 'पंजीकृत नागरिक का नाम',
    sessionActive: 'सत्र सक्रिय',
    mobileLabel: 'प्राथमिक मोबाइल:',
    notProvided: 'उपलब्ध नहीं',
    roleLabel: 'खाता भूमिका:',
    scopeLabel: 'पोर्टल कार्यक्षेत्र:',
    scopeText: 'सत्यापित नागरिक शिकायत पंजीकरण व ट्रैकिंग',
    editProfileTitle: 'प्रोफाइल विवरण संपादित करें',
    fullNameLabel: 'पूरा नाम',
    phoneLabel: 'मोबाइल नंबर',
    saveProfileBtn: 'प्रोफाइल सहेजें',
    savingProfile: 'सहेजा जा रहा है...',
    profileSaved: 'प्रोफाइल विवरण अपडेट हो गया।',
    nameMinErr: 'पूरा नाम कम से कम 2 अक्षरों का होना चाहिए।',
    phoneMinErr: 'कृपया वैध मोबाइल नंबर (कम से कम 8 अंक) दर्ज करें।',
    changePwTitle: 'पासवर्ड बदलें',
    curPwLabel: 'वर्तमान पासवर्ड',
    newPwLabel: 'नया पासवर्ड',
    confirmPwLabel: 'नए पासवर्ड की पुष्टि करें',
    updatePwBtn: 'पासवर्ड अपडेट करें',
    updatingPw: 'अपडेट हो रहा है...',
    pwUpdated: 'पासवर्ड सफलतापूर्वक बदल दिया गया।',
    pwMinErr: 'नया पासवर्ड कम से कम 6 अक्षरों का होना चाहिए।',
    pwMismatchErr: 'नए पासवर्ड मेल नहीं खाते।',
    pwSameErr: 'नया पासवर्ड वर्तमान पासवर्ड से अलग होना चाहिए।',
    rightsTitle: 'डेमो पोर्टल कार्यप्रणाली व समयसीमा सूचना',
    slaTitle: 'लक्षित समयसीमा (डेमो):',
    slaDesc: 'नागरिक शिकायतें प्रोटोटाइप श्रेणी लक्ष्य (3 से 7 दिन) के अनुसार ट्रैक की जाती हैं।',
    confirmTitle: 'नागरिक पुष्टि व पुनः खोलना:',
    confirmDesc: 'समाधान प्रस्तावित होने पर नागरिक की पुष्टि आवश्यक होती है या प्राथमिकता के साथ पुनः खुलता है।',
    verifiedFooter: 'सक्रिय सत्र द्वारा सत्यापित',
    closeBtn: 'बंद करें',
  },
};

export default function CitizenAccountModal({ isOpen, onClose, currentUser, onUserUpdated, customTitle, customScope }) {
  const { lang, notify } = useUi();
  const c = ACCOUNT_I18N[lang] || ACCOUNT_I18N.en;

  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileMsg, setProfileMsg] = useState({ type: '', text: '' });

  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showCurPw, setShowCurPw] = useState(false);
  const [showNewPw, setShowNewPw] = useState(false);
  const [pwSaving, setPwSaving] = useState(false);
  const [pwMsg, setPwMsg] = useState({ type: '', text: '' });

  useEffect(() => {
    if (isOpen && currentUser) {
      setName(currentUser.name || '');
      setPhone(currentUser.phone || '');
      setEmail(currentUser.email || '');
      setProfileMsg({ type: '', text: '' });
      setCurPw('');
      setNewPw('');
      setConfirmPw('');
      setPwMsg({ type: '', text: '' });
    }
  }, [isOpen, currentUser]);

  if (!isOpen || !currentUser) return null;

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileMsg({ type: '', text: '' });
    const cleanName = name.trim();
    const digits = phone.replace(/\D/g, '');
    if (cleanName.length < 2) {
      setProfileMsg({ type: 'error', text: c.nameMinErr });
      return;
    }
    if (digits.length < 8) {
      setProfileMsg({ type: 'error', text: c.phoneMinErr });
      return;
    }
    setProfileSaving(true);
    try {
      const updated = await updateOwnProfile({ name: cleanName, phone: phone.trim(), email: email.trim() });
      if (onUserUpdated) onUserUpdated(updated);
      setProfileMsg({ type: 'success', text: c.profileSaved });
      notify({ type: 'success', message: c.profileSaved });
    } catch (err) {
      setProfileMsg({ type: 'error', text: err.message || 'Failed to update profile' });
    } finally {
      setProfileSaving(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwMsg({ type: '', text: '' });
    if (newPw.length < 6) {
      setPwMsg({ type: 'error', text: c.pwMinErr });
      return;
    }
    if (newPw !== confirmPw) {
      setPwMsg({ type: 'error', text: c.pwMismatchErr });
      return;
    }
    if (newPw === curPw) {
      setPwMsg({ type: 'error', text: c.pwSameErr });
      return;
    }
    setPwSaving(true);
    try {
      const updated = await changeOwnPassword({ current_password: curPw, new_password: newPw });
      if (onUserUpdated) onUserUpdated(updated);
      setCurPw('');
      setNewPw('');
      setConfirmPw('');
      setPwMsg({ type: 'success', text: c.pwUpdated });
      notify({ type: 'success', message: c.pwUpdated });
    } catch (err) {
      setPwMsg({ type: 'error', text: err.message || 'Failed to update password' });
    } finally {
      setPwSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" role="dialog" aria-modal="true" aria-labelledby="cit-acc-title">
      <div className="bg-white rounded-sm border border-slate-200 shadow-2xl max-w-xl w-full overflow-hidden flex flex-col max-h-[92vh]">
        <div className="px-6 py-4 bg-[#05333A] text-white flex items-center justify-between border-b border-[#0A3A40]">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-sm bg-[#0A3A40] border border-white/20 text-white flex items-center justify-center font-bold">
              <User className="w-5 h-5 text-white" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 id="cit-acc-title" className="text-base font-bold text-white tracking-wide" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {customTitle || c.title}
                </h2>
                <span className="px-2 py-0.5 text-[10px] font-bold bg-white/15 border border-white/25 text-white rounded-sm">
                  {c.authBadge}
                </span>
              </div>
              <p className="text-[11px] text-white/80 font-medium">{c.portalSub}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={c.closeTitle}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-sm text-white/80 hover:text-white hover:bg-white/10 transition cursor-pointer"
            title={c.closeTitle}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {/* Account Summary */}
          <div className="p-4 rounded-sm bg-[#F4F7F7] border border-slate-200 relative">
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs uppercase font-bold text-slate-600 tracking-wider">{c.regName}</span>
                <h3 className="text-lg font-bold text-[#05333A]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
                  {currentUser.name}
                </h3>
                <div className="flex items-center gap-2 mt-1 text-xs text-slate-600">
                  <span className="font-mono bg-white px-2 py-0.5 rounded-sm border border-slate-200 font-bold text-[#05333A]">
                    ID: {currentUser.user_id}
                  </span>
                  <span>·</span>
                  <span className="text-slate-700 font-semibold">@{currentUser.username}</span>
                </div>
              </div>
              <div className="text-right">
                <span className="inline-flex items-center gap-1 text-xs font-bold text-[#05333A] bg-white px-2 py-1 rounded-sm border border-slate-200">
                  <ShieldCheck className="w-3.5 h-3.5 text-[#0A3A40]" aria-hidden="true" />
                  {c.sessionActive}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 mt-4 pt-3 border-t border-slate-200 text-xs">
              <div>
                <span className="text-slate-600 block">{c.mobileLabel}</span>
                <span className="font-bold text-slate-900 flex items-center gap-1">
                  <Phone className="w-3 h-3 text-slate-600" aria-hidden="true" /> {currentUser.phone || c.notProvided}
                </span>
              </div>
              <div>
                <span className="text-slate-600 block">{c.roleLabel}</span>
                <span className="font-mono font-bold text-slate-900 uppercase">{currentUser.role}</span>
              </div>
              <div className="col-span-2">
                <span className="text-slate-600 block">{c.scopeLabel}</span>
                <span className="font-medium text-slate-800 flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-rose-600 flex-shrink-0" aria-hidden="true" />
                  {customScope || c.scopeText}
                </span>
              </div>
            </div>
          </div>

          {/* Edit Profile Section */}
          <form onSubmit={handleSaveProfile} className="p-4 rounded-sm border border-slate-200 bg-white space-y-3">
            <h4 className="text-xs font-bold text-[#05333A] uppercase tracking-wide flex items-center gap-1.5">
              <User className="w-4 h-4 text-[#0A3A40]" aria-hidden="true" />
              {c.editProfileTitle}
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">{c.fullNameLabel}</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">{c.phoneLabel}</label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                  required
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {lang === 'mr' ? 'ईमेल (ऐच्छिक)' : lang === 'hi' ? 'ईमेल (वैकल्पिक)' : 'Email (optional — for updates & PDF receipt)'}
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                />
              </div>
            </div>
            {profileMsg.text && (
              <p className={`text-xs font-semibold ${profileMsg.type === 'error' ? 'text-rose-700' : 'text-emerald-700'}`}>
                {profileMsg.text}
              </p>
            )}
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={profileSaving}
                className="min-h-[44px] px-4 py-2 bg-[#05333A] hover:bg-[#0A3A40] disabled:opacity-60 text-white rounded-sm text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" aria-hidden="true" />
                {profileSaving ? c.savingProfile : c.saveProfileBtn}
              </button>
            </div>
          </form>

          {/* Change Password Section */}
          <form onSubmit={handleChangePassword} className="p-4 rounded-sm border border-slate-200 bg-white space-y-3">
            <h4 className="text-xs font-bold text-[#05333A] uppercase tracking-wide flex items-center gap-1.5">
              <Lock className="w-4 h-4 text-[#0A3A40]" aria-hidden="true" />
              {c.changePwTitle}
            </h4>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">{c.curPwLabel}</label>
              <div className="relative">
                <input
                  type={showCurPw ? 'text' : 'password'}
                  value={curPw}
                  onChange={(e) => setCurPw(e.target.value)}
                  className="w-full min-h-[42px] pl-3 pr-11 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowCurPw((v) => !v)}
                  className="absolute right-1 top-1/2 -translate-y-1/2 min-h-[36px] min-w-[36px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
                  aria-label="Toggle current password visibility"
                >
                  {showCurPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">{c.newPwLabel}</label>
                <div className="relative">
                  <input
                    type={showNewPw ? 'text' : 'password'}
                    value={newPw}
                    onChange={(e) => setNewPw(e.target.value)}
                    minLength={6}
                    className="w-full min-h-[42px] pl-3 pr-11 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPw((v) => !v)}
                    className="absolute right-1 top-1/2 -translate-y-1/2 min-h-[36px] min-w-[36px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
                    aria-label="Toggle new password visibility"
                  >
                    {showNewPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">{c.confirmPwLabel}</label>
                <input
                  type={showNewPw ? 'text' : 'password'}
                  value={confirmPw}
                  onChange={(e) => setConfirmPw(e.target.value)}
                  minLength={6}
                  className="w-full min-h-[42px] px-3 py-2 border border-slate-300 rounded-sm text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-[#05333A]"
                  required
                />
              </div>
            </div>
            {pwMsg.text && (
              <p className={`text-xs font-semibold ${pwMsg.type === 'error' ? 'text-rose-700' : 'text-emerald-700'}`}>
                {pwMsg.text}
              </p>
            )}
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={pwSaving}
                className="min-h-[44px] px-4 py-2 bg-[#05333A] hover:bg-[#0A3A40] disabled:opacity-60 text-white rounded-sm text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Lock className="w-3.5 h-3.5" aria-hidden="true" />
                {pwSaving ? c.updatingPw : c.updatePwBtn}
              </button>
            </div>
          </form>

          {/* Notice */}
          <div className="p-4 rounded-xl bg-blue-50/60 border border-blue-200">
            <h4 className="text-xs font-bold text-blue-950 uppercase tracking-wide flex items-center gap-1.5 mb-2.5">
              <ShieldCheck className="w-4 h-4 text-blue-800" aria-hidden="true" />
              {c.rightsTitle}
            </h4>
            <ul className="space-y-1.5 text-xs text-slate-700">
              <li className="flex items-start gap-2">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700 flex-shrink-0 mt-0.5" aria-hidden="true" />
                <span><strong>{c.slaTitle}</strong> {c.slaDesc}</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700 flex-shrink-0 mt-0.5" aria-hidden="true" />
                <span><strong>{c.confirmTitle}</strong> {c.confirmDesc}</span>
              </li>
            </ul>
          </div>
        </div>

        <div className="px-6 py-3.5 bg-slate-100 border-t border-slate-200 flex items-center justify-between">
          <span className="text-xs text-slate-600 font-semibold">{c.verifiedFooter}</span>
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-4 py-2 bg-[#05333A] hover:bg-[#0A3A40] text-white rounded-sm text-xs font-bold cursor-pointer"
          >
            {c.closeBtn}
          </button>
        </div>
      </div>
    </div>
  );
}
