import React, { useState } from 'react';
import { KeyRound, ShieldCheck, AlertTriangle, Eye, EyeOff } from 'lucide-react';
import { changeOwnPassword } from '../api';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    title: 'Password Change Required',
    subtitle: (u) => `Signed in as ${u}. For account security, set a new password before continuing.`,
    curPwLbl: 'Temporary / Current Password',
    newPwLbl: 'New Password (minimum 6 characters)',
    confirmPwLbl: 'Confirm New Password',
    signOut: 'Sign Out',
    updating: 'Updating...',
    submitBtn: 'Update Password & Continue',
    errLen: 'New password must be at least 6 characters long.',
    errMatch: 'New password and confirmation do not match.',
    errSame: 'Please choose a different password from your temporary password.',
    errFail: 'Unable to update password. Please check your current password.',
    okToast: 'Password updated successfully.',
  },
  mr: {
    title: 'पासवर्ड बदलणे आवश्यक आहे',
    subtitle: (u) => `${u} म्हणून लॉगिन केले आहे. खाते सुरक्षेसाठी पुढे जाण्यापूर्वी नवीन पासवर्ड सेट करा.`,
    curPwLbl: 'तात्पुरता / सध्याचा पासवर्ड',
    newPwLbl: 'नवीन पासवर्ड (किमान ६ अक्षरे)',
    confirmPwLbl: 'नवीन पासवर्डची पुष्टी करा',
    signOut: 'लॉग आउट',
    updating: 'अद्ययावत होत आहे...',
    submitBtn: 'पासवर्ड बदला व पुढे जा',
    errLen: 'नवीन पासवर्ड किमान ६ अक्षरांचा असावा.',
    errMatch: 'नवीन पासवर्ड आणि पुष्टी पासवर्ड जुळत नाहीत.',
    errSame: 'कृपया तात्पुरत्या पासवर्डपेक्षा वेगळा पासवर्ड निवडा.',
    errFail: 'पासवर्ड अद्ययावत करता आला नाही. कृपया सध्याचा पासवर्ड तपासा.',
    okToast: 'पासवर्ड यशस्वीरित्या बदलला आहे.',
  },
  hi: {
    title: 'पासवर्ड बदलना आवश्यक है',
    subtitle: (u) => `${u} के रूप में लॉगिन किया गया है। खाता सुरक्षा के लिए आगे बढ़ने से पहले नया पासवर्ड सेट करें।`,
    curPwLbl: 'अस्थायी / वर्तमान पासवर्ड',
    newPwLbl: 'नया पासवर्ड (न्यूनतम 6 अक्षर)',
    confirmPwLbl: 'नए पासवर्ड की पुष्टि करें',
    signOut: 'साइन आउट',
    updating: 'अपडेट हो रहा है...',
    submitBtn: 'पासवर्ड अपडेट करें व आगे बढ़ें',
    errLen: 'नया पासवर्ड कम से कम 6 अक्षरों का होना चाहिए।',
    errMatch: 'नया पासवर्ड और पुष्टि पासवर्ड मेल नहीं खाते।',
    errSame: 'कृपया अपने अस्थायी पासवर्ड से अलग पासवर्ड चुनें।',
    errFail: 'पासवर्ड अपडेट नहीं हो सका। कृपया वर्तमान पासवर्ड जांचें।',
    okToast: 'पासवर्ड सफलतापूर्वक अपडेट हो गया।',
  },
};

export default function ForcePasswordChangeModal({ currentUser, onPasswordChanged, onLogout }) {
  const { lang, notify } = useUi();
  const c = COPY[lang] || COPY.en;
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurPw, setShowCurPw] = useState(false);
  const [showNewPw, setShowNewPw] = useState(false);
  const [showConfirmPw, setShowConfirmPw] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (newPassword.length < 6) {
      setError(c.errLen);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(c.errMatch);
      return;
    }
    if (newPassword === currentPassword) {
      setError(c.errSame);
      return;
    }

    setSubmitting(true);
    try {
      const updatedUser = await changeOwnPassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      notify({ type: 'success', message: c.okToast });
      if (onPasswordChanged) onPasswordChanged(updatedUser);
    } catch (err) {
      setError(err?.message || c.errFail);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="force-pw-title"
      className="min-h-[70vh] flex items-center justify-center p-4"
    >
      <div className="bg-white rounded-xl border border-slate-300 shadow-lg max-w-md w-full p-6 space-y-4">
        <div className="flex items-start gap-3 pb-3 border-b border-slate-200">
          <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-800 flex-shrink-0">
            <KeyRound size={20} aria-hidden="true" />
          </div>
          <div>
            <h2 id="force-pw-title" className="text-base font-bold text-slate-900">
              {c.title}
            </h2>
            <p className="text-xs text-slate-600 mt-0.5">
              {c.subtitle(currentUser?.username || '')}
            </p>
          </div>
        </div>

        {error && (
          <div role="alert" className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-900 text-xs font-semibold flex items-start gap-2">
            <AlertTriangle size={15} className="text-rose-700 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3 text-xs">
          <div>
            <label htmlFor="force-cur-pw" className="block font-bold text-slate-700 mb-1">
              {c.curPwLbl}
            </label>
            <div className="relative">
              <input
                id="force-cur-pw"
                type={showCurPw ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full min-h-[44px] px-3 pr-11 py-2 rounded-lg border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-civic-700"
              />
              <button
                type="button"
                onClick={() => setShowCurPw((v) => !v)}
                aria-label={showCurPw ? 'Hide password' : 'Show password'}
                className="absolute right-0 top-0 h-[44px] w-[44px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                {showCurPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
          </div>
          <div>
            <label htmlFor="force-new-pw" className="block font-bold text-slate-700 mb-1">
              {c.newPwLbl}
            </label>
            <div className="relative">
              <input
                id="force-new-pw"
                type={showNewPw ? 'text' : 'password'}
                required
                minLength={6}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full min-h-[44px] px-3 pr-11 py-2 rounded-lg border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-civic-700"
              />
              <button
                type="button"
                onClick={() => setShowNewPw((v) => !v)}
                aria-label={showNewPw ? 'Hide password' : 'Show password'}
                className="absolute right-0 top-0 h-[44px] w-[44px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                {showNewPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
          </div>
          <div>
            <label htmlFor="force-confirm-pw" className="block font-bold text-slate-700 mb-1">
              {c.confirmPwLbl}
            </label>
            <div className="relative">
              <input
                id="force-confirm-pw"
                type={showConfirmPw ? 'text' : 'password'}
                required
                minLength={6}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full min-h-[44px] px-3 pr-11 py-2 rounded-lg border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-civic-700"
              />
              <button
                type="button"
                onClick={() => setShowConfirmPw((v) => !v)}
                aria-label={showConfirmPw ? 'Hide password' : 'Show password'}
                className="absolute right-0 top-0 h-[44px] w-[44px] flex items-center justify-center text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                {showConfirmPw ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
          </div>
          <div className="flex items-center justify-between gap-2 pt-2">
            {onLogout && (
              <button
                type="button"
                onClick={onLogout}
                className="min-h-[44px] px-4 py-2 rounded-lg border border-slate-300 text-slate-700 font-bold hover:bg-slate-50 cursor-pointer"
              >
                {c.signOut}
              </button>
            )}
            <button
              type="submit"
              disabled={submitting}
              className="min-h-[44px] flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-[#05333A] hover:bg-[#0A3A40] disabled:bg-slate-300 text-white rounded-lg font-bold cursor-pointer"
            >
              <ShieldCheck size={16} aria-hidden="true" />
              <span>{submitting ? c.updating : c.submitBtn}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
