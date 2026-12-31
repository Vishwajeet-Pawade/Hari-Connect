import React, { useState, useEffect } from 'react';
import {
  User, Shield, Lock, Phone, KeyRound,
  LogIn, UserPlus, AlertCircle, RefreshCw, Settings, Eye, EyeOff
} from 'lucide-react';
import { loginUser, signupCitizen, guestLogin, requestCitizenOtp, verifyCitizenOtp } from '../api';
import { useUi } from '../context/UiContext';

const LOGIN_COPY = {
  en: {
    needPhoneOtp: 'Please enter your mobile phone number.',
    otpSentToast: '6-digit verification OTP sent.',
    otpSendErr: 'Unable to send OTP.',
    needPhoneAndOtp: 'Please enter your phone number and 6-digit OTP.',
    welcomeCitizen: (n) => `Welcome, ${n || 'Citizen'}`,
    otpVerifyErr: 'OTP verification failed.',
    needIdPw: 'Please enter your phone number/username and password.',
    signedInAs: (n) => `Signed in as ${n}`,
    signInErr: 'Sign in failed.',
    needSignupFields: 'Please fill in your full name, phone number, and password.',
    signupOkToast: 'Citizen account created. Welcome!',
    signupErr: 'Citizen sign-up failed.',
    guestErr: 'Guest access unavailable.',
    identCitizenLbl: 'Phone Number / Username',
    identStaffLbl: 'Username',
    identCitizenPh: 'Enter 10-digit phone or username',
    identStaffPh: 'Enter username',
    createCitizenHeading: 'Create Citizen Account',
    fullNameLbl: 'Full Name',
    fullNamePh: 'Enter full name',
    phoneLbl: 'Phone Number',
    phonePh: '10-digit mobile number',
    signupPwLbl: 'Password (min 6 chars)',
    signupPwPh: 'Create password',
    showPw: 'Show password',
    hidePw: 'Hide password',
    registerSignIn: 'Register & Sign In',
    backToLogin: 'Already registered? Back to Login',
    phoneOtpHeading: 'Phone + OTP Sign In',
    usePassword: 'Use Password',
    otpNameLbl: 'Full Name (optional for new citizens)',
    otpNamePh: 'Your name if first time',
    sendOtpBtn: 'Send 6-Digit OTP',
    demoOtpLabel: 'Demo OTP for testing:',
    enterOtpFor: (p) => `Enter 6-Digit OTP sent to ${p}`,
    otpPh: '6-digit OTP',
    showOtp: 'Show OTP',
    hideOtp: 'Hide OTP',
    verifyOtpBtn: 'Verify OTP & Sign In',
    changeNumber: 'Change Number',
    resendOtp: 'Resend OTP',
    pwLbl: 'Password',
    pwPh: 'Enter password',
    officerHint: 'For officer, supervisor, senior officer, and field worker accounts. Provisioned by District Administration.',
    otherHint: 'For admin and developer accounts. Enter your username and password to continue.',
  },
  mr: {
    needPhoneOtp: 'कृपया आपला मोबाईल क्रमांक टाका.',
    otpSentToast: '६ अंकी पडताळणी OTP पाठवला आहे.',
    otpSendErr: 'OTP पाठवता आला नाही.',
    needPhoneAndOtp: 'कृपया मोबाईल क्रमांक आणि ६ अंकी OTP टाका.',
    welcomeCitizen: (n) => `स्वागत आहे, ${n || 'नागरिक'}`,
    otpVerifyErr: 'OTP पडताळणी अयशस्वी झाली.',
    needIdPw: 'कृपया मोबाईल क्रमांक / युझरनेम आणि पासवर्ड टाका.',
    signedInAs: (n) => `${n} म्हणून लॉगिन झाले`,
    signInErr: 'लॉगिन अयशस्वी झाले.',
    needSignupFields: 'कृपया पूर्ण नाव, मोबाईल क्रमांक आणि पासवर्ड भरा.',
    signupOkToast: 'नागरिक खाते तयार झाले. स्वागत आहे!',
    signupErr: 'नागरिक नोंदणी अयशस्वी झाली.',
    guestErr: 'अतिथी प्रवेश सध्या उपलब्ध नाही.',
    identCitizenLbl: 'मोबाईल क्रमांक / युझरनेम',
    identStaffLbl: 'युझरनेम',
    identCitizenPh: '१० अंकी मोबाईल किंवा युझरनेम टाका',
    identStaffPh: 'युझरनेम टाका',
    createCitizenHeading: 'नागरिक खाते तयार करा',
    fullNameLbl: 'पूर्ण नाव',
    fullNamePh: 'पूर्ण नाव टाका',
    phoneLbl: 'मोबाईल क्रमांक',
    phonePh: '१० अंकी मोबाईल क्रमांक',
    signupPwLbl: 'पासवर्ड (किमान ६ अक्षरे)',
    signupPwPh: 'पासवर्ड तयार करा',
    showPw: 'पासवर्ड दाखवा',
    hidePw: 'पासवर्ड लपवा',
    registerSignIn: 'नोंदणी करा आणि लॉगिन करा',
    backToLogin: 'आधीच नोंदणी झाली आहे? लॉगिनवर परत जा',
    phoneOtpHeading: 'फोन + OTP लॉगिन',
    usePassword: 'पासवर्ड वापरा',
    otpNameLbl: 'पूर्ण नाव (नवीन नागरिकांसाठी ऐच्छिक)',
    otpNamePh: 'पहिल्यांदाच असल्यास आपले नाव',
    sendOtpBtn: '६ अंकी OTP पाठवा',
    demoOtpLabel: 'चाचणीसाठी डेमो OTP:',
    enterOtpFor: (p) => `${p} वर पाठवलेला ६ अंकी OTP टाका`,
    otpPh: '६ अंकी OTP',
    showOtp: 'OTP दाखवा',
    hideOtp: 'OTP लपवा',
    verifyOtpBtn: 'OTP तपासा आणि लॉगिन करा',
    changeNumber: 'क्रमांक बदला',
    resendOtp: 'पुन्हा OTP पाठवा',
    pwLbl: 'पासवर्ड',
    pwPh: 'पासवर्ड टाका',
    officerHint: 'अधिकारी, पर्यवेक्षक, वरिष्ठ अधिकारी आणि फिल्ड वर्कर खात्यांसाठी. जिल्हा प्रशासनामार्फत तयार केलेली खाती.',
    otherHint: 'प्रशासक आणि डेव्हलपर खात्यांसाठी. पुढे जाण्यासाठी आपले युझरनेम आणि पासवर्ड टाका.',
  },
  hi: {
    needPhoneOtp: 'कृपया अपना मोबाइल नंबर दर्ज करें।',
    otpSentToast: '6 अंकों का सत्यापन OTP भेजा गया।',
    otpSendErr: 'OTP नहीं भेजा जा सका।',
    needPhoneAndOtp: 'कृपया मोबाइल नंबर और 6 अंकों का OTP दर्ज करें।',
    welcomeCitizen: (n) => `स्वागत है, ${n || 'नागरिक'}`,
    otpVerifyErr: 'OTP सत्यापन विफल रहा।',
    needIdPw: 'कृपया मोबाइल नंबर / यूज़रनेम और पासवर्ड दर्ज करें।',
    signedInAs: (n) => `${n} के रूप में लॉगिन हुआ`,
    signInErr: 'लॉगिन विफल रहा।',
    needSignupFields: 'कृपया पूरा नाम, मोबाइल नंबर और पासवर्ड भरें।',
    signupOkToast: 'नागरिक खाता बन गया। स्वागत है!',
    signupErr: 'नागरिक पंजीकरण विफल रहा।',
    guestErr: 'गेस्ट प्रवेश अभी उपलब्ध नहीं है।',
    identCitizenLbl: 'मोबाइल नंबर / यूज़रनेम',
    identStaffLbl: 'यूज़रनेम',
    identCitizenPh: '10 अंकों का मोबाइल या यूज़रनेम दर्ज करें',
    identStaffPh: 'यूज़रनेम दर्ज करें',
    createCitizenHeading: 'नागरिक खाता बनाएँ',
    fullNameLbl: 'पूरा नाम',
    fullNamePh: 'पूरा नाम दर्ज करें',
    phoneLbl: 'मोबाइल नंबर',
    phonePh: '10 अंकों का मोबाइल नंबर',
    signupPwLbl: 'पासवर्ड (न्यूनतम 6 अक्षर)',
    signupPwPh: 'पासवर्ड बनाएँ',
    showPw: 'पासवर्ड दिखाएँ',
    hidePw: 'पासवर्ड छिपाएँ',
    registerSignIn: 'पंजीकरण करें और लॉगिन करें',
    backToLogin: 'पहले से पंजीकृत हैं? लॉगिन पर वापस जाएँ',
    phoneOtpHeading: 'फ़ोन + OTP लॉगिन',
    usePassword: 'पासवर्ड का उपयोग करें',
    otpNameLbl: 'पूरा नाम (नए नागरिकों के लिए वैकल्पिक)',
    otpNamePh: 'पहली बार हों तो अपना नाम',
    sendOtpBtn: '6 अंकों का OTP भेजें',
    demoOtpLabel: 'परीक्षण के लिए डेमो OTP:',
    enterOtpFor: (p) => `${p} पर भेजा गया 6 अंकों का OTP दर्ज करें`,
    otpPh: '6 अंकों का OTP',
    showOtp: 'OTP दिखाएँ',
    hideOtp: 'OTP छिपाएँ',
    verifyOtpBtn: 'OTP सत्यापित करें और लॉगिन करें',
    changeNumber: 'नंबर बदलें',
    resendOtp: 'OTP पुनः भेजें',
    pwLbl: 'पासवर्ड',
    pwPh: 'पासवर्ड दर्ज करें',
    officerHint: 'अधिकारी, पर्यवेक्षक, वरिष्ठ अधिकारी और फ़ील्ड वर्कर खातों के लिए। जिला प्रशासन द्वारा आवंटित।',
    otherHint: 'प्रशासक और डेवलपर खातों के लिए। आगे बढ़ने के लिए यूज़रनेम और पासवर्ड दर्ज करें।',
  },
};

export default function LoginScreen({ onAuthenticated, initialPortal = 'citizen', onPortalChange }) {
  const { lang, t, notify } = useUi();
  const c = LOGIN_COPY[lang] || LOGIN_COPY.en;
  const [portalChoice, setPortalChoice] = useState(initialPortal); // 'citizen' | 'officer' | 'other'
  const [isSignup, setIsSignup] = useState(false);
  const [citizenAuthMode, setCitizenAuthMode] = useState('password'); // 'password' | 'otp'

  useEffect(() => {
    setPortalChoice(initialPortal);
    setErrorMsg('');
    if (initialPortal !== 'citizen') {
      setIsSignup(false);
    }
  }, [initialPortal]);

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');

  // Citizen Phone + OTP fields
  const [otpPhone, setOtpPhone] = useState('');
  const [otpName, setOtpName] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [demoOtpHint, setDemoOtpHint] = useState('');

  // Citizen sign-up fields
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [signupPassword, setSignupPassword] = useState('');

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showSignupPassword, setShowSignupPassword] = useState(false);
  const [showOtp, setShowOtp] = useState(true);

  const handlePortalSwitch = (choice) => {
    setPortalChoice(choice);
    setErrorMsg('');
    if (choice !== 'citizen') {
      setIsSignup(false);
      setCitizenAuthMode('password');
    }
    if (onPortalChange) {
      onPortalChange(choice);
    }
  };

  const handleRequestOtp = async (e) => {
    if (e) e.preventDefault();
    if (loading) return;
    setErrorMsg('');
    if (!otpPhone.trim()) {
      setErrorMsg(c.needPhoneOtp);
      return;
    }
    setLoading(true);
    try {
      const res = await requestCitizenOtp(otpPhone.trim(), otpName.trim());
      setOtpSent(true);
      setDemoOtpHint(res?.demo_otp || '');
      notify({ type: 'success', message: c.otpSentToast });
    } catch (err) {
      setErrorMsg(err.message || c.otpSendErr);
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    if (loading) return;
    setErrorMsg('');
    if (!otpPhone.trim() || !otpCode.trim()) {
      setErrorMsg(c.needPhoneAndOtp);
      return;
    }
    setLoading(true);
    try {
      const res = await verifyCitizenOtp({
        phone: otpPhone.trim(),
        otp: otpCode.trim(),
        name: otpName.trim() || undefined,
      });
      notify({ type: 'success', message: c.welcomeCitizen(res.user?.name) });
      if (onAuthenticated) onAuthenticated(res.user);
    } catch (err) {
      setErrorMsg(err.message || c.otpVerifyErr);
    } finally {
      setLoading(false);
    }
  };

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    if (loading) return;
    setErrorMsg('');
    if (!identifier.trim() || !password) {
      setErrorMsg(c.needIdPw);
      return;
    }
    setLoading(true);
    try {
      const res = await loginUser({
        identifier: identifier.trim(),
        password,
        login_type: portalChoice,
      });
      notify({ type: 'success', message: c.signedInAs(res.user?.name || res.user?.role) });
      if (onAuthenticated) onAuthenticated(res.user);
    } catch (err) {
      setErrorMsg(err.message || c.signInErr);
    } finally {
      setLoading(false);
    }
  };

  const handleSignupSubmit = async (e) => {
    e.preventDefault();
    if (loading) return;
    setErrorMsg('');
    if (!name.trim() || !phone.trim() || !signupPassword) {
      setErrorMsg(c.needSignupFields);
      return;
    }
    setLoading(true);
    try {
      const res = await signupCitizen({
        name: name.trim(),
        phone: phone.trim(),
        email: email.trim() || undefined,
        password: signupPassword,
      });
      notify({ type: 'success', message: c.signupOkToast });
      if (onAuthenticated) onAuthenticated(res.user);
    } catch (err) {
      setErrorMsg(err.message || c.signupErr);
    } finally {
      setLoading(false);
    }
  };

  const handleGuestContinue = async () => {
    if (loading) return;
    setErrorMsg('');
    setLoading(true);
    try {
      const res = await guestLogin();
      if (onAuthenticated) onAuthenticated(res.user);
    } catch (err) {
      setErrorMsg(err.message || c.guestErr);
    } finally {
      setLoading(false);
    }
  };

  const loginHeading =
    portalChoice === 'citizen'
      ? t('citizenSignIn')
      : portalChoice === 'officer'
      ? t('officerSignIn')
      : t('otherSignIn');

  const identifierLabel = portalChoice === 'citizen' ? c.identCitizenLbl : c.identStaffLbl;
  const identifierPlaceholder = portalChoice === 'citizen' ? c.identCitizenPh : c.identStaffPh;

  return (
    <div className="max-w-md mx-auto my-6 sm:my-10 bg-white rounded-sm border border-[#DCE3E3] shadow-sm overflow-hidden">
      {/* Header */}
      <div className="bg-[#05333A] p-6 text-white border-b-4 border-[#E8C15A]">
        <div className="flex items-center gap-3">
          <img
            src="/brand/nmc-logo.png"
            alt="Nanded Waghala City Municipal Corporation logo"
            width={44}
            height={44}
            className="w-11 h-11 rounded-sm object-contain bg-white p-0.5 border border-white/25 flex-shrink-0"
          />
          <div>
            <h1
              className="text-xl font-bold tracking-wide"
              style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
            >
              {t('brandTitle')}
            </h1>
            <p className="text-xs text-white/80 uppercase tracking-wider mt-0.5">{t('brandSub')}</p>
          </div>
        </div>

        {/* Citizen / Officer / Other Selector */}
        <div className="grid grid-cols-3 gap-1.5 mt-5 bg-[#0A3A40] p-1 rounded-sm border border-white/15">
          <button
            type="button"
            onClick={() => handlePortalSwitch('citizen')}
            className={`min-h-[42px] px-2 rounded-sm text-xs font-bold uppercase tracking-wider flex items-center justify-center gap-1.5 transition cursor-pointer ${
              portalChoice === 'citizen'
                ? 'bg-[#E8C15A] text-[#073B3E]'
                : 'text-white/85 hover:text-white hover:bg-white/10'
            }`}
          >
            <User className="w-4 h-4" />
            <span>{t('citizen')}</span>
          </button>
          <button
            type="button"
            onClick={() => handlePortalSwitch('officer')}
            className={`min-h-[42px] px-2 rounded-sm text-xs font-bold uppercase tracking-wider flex items-center justify-center gap-1.5 transition cursor-pointer ${
              portalChoice === 'officer'
                ? 'bg-[#E8C15A] text-[#073B3E]'
                : 'text-white/85 hover:text-white hover:bg-white/10'
            }`}
          >
            <Shield className="w-4 h-4" />
            <span>{t('officer')}</span>
          </button>
          <button
            type="button"
            onClick={() => handlePortalSwitch('other')}
            className={`min-h-[42px] px-2 rounded-sm text-xs font-bold uppercase tracking-wider flex items-center justify-center gap-1.5 transition cursor-pointer ${
              portalChoice === 'other'
                ? 'bg-[#E8C15A] text-[#073B3E]'
                : 'text-white/85 hover:text-white hover:bg-white/10'
            }`}
          >
            <Settings className="w-4 h-4" />
            <span>{t('other')}</span>
          </button>
        </div>
      </div>

      <div className="p-5 sm:p-6 space-y-5">
        {errorMsg && (
          <div role="alert" className="p-3.5 rounded-sm bg-rose-50 border border-rose-300 text-rose-900 text-sm font-semibold flex items-start gap-2">
            <AlertCircle className="w-5 h-5 text-rose-700 flex-shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        )}

        {isSignup && portalChoice === 'citizen' ? (
          <form onSubmit={handleSignupSubmit} className="space-y-4">
            <div className="text-base font-bold text-[#073B3E] flex items-center gap-2">
              <UserPlus className="w-5 h-5 text-[#073B3E]" />
              <span>{c.createCitizenHeading}</span>
            </div>

            <div>
              <label htmlFor="signup-name" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.fullNameLbl}</label>
              <div className="relative flex items-center">
                <User className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                <input
                  id="signup-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={c.fullNamePh}
                  className="w-full min-h-[44px] pl-10 pr-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="signup-phone" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.phoneLbl}</label>
              <div className="relative flex items-center">
                <Phone className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                <input
                  id="signup-phone"
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder={c.phonePh}
                  className="w-full min-h-[44px] pl-10 pr-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="signup-email" className="block text-sm font-bold text-[#1A1A1A] mb-1">
                {lang === 'mr' ? 'ईमेल (ऐच्छिक)' : lang === 'hi' ? 'ईमेल (वैकल्पिक)' : 'Email (optional)'}
              </label>
              <input
                id="signup-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com"
                className="w-full min-h-[44px] px-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
              />
            </div>

            <div>
              <label htmlFor="signup-pw" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.signupPwLbl}</label>
              <div className="relative flex items-center">
                <KeyRound className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                <input
                  id="signup-pw"
                  type={showSignupPassword ? 'text' : 'password'}
                  value={signupPassword}
                  onChange={(e) => setSignupPassword(e.target.value)}
                  placeholder={c.signupPwPh}
                  className="w-full min-h-[44px] pl-10 pr-11 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                />
                <button
                  type="button"
                  onClick={() => setShowSignupPassword((v) => !v)}
                  aria-label={showSignupPassword ? c.hidePw : c.showPw}
                  className="absolute right-2.5 p-1 text-[#556466] hover:text-[#073B3E] cursor-pointer"
                >
                  {showSignupPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[48px] py-2.5 bg-[#E8C15A] hover:bg-[#dfb547] disabled:bg-slate-400 text-[#073B3E] font-bold text-base rounded-sm transition flex items-center justify-center gap-2 cursor-pointer"
            >
              {loading ? <RefreshCw className="w-5 h-5 animate-spin" /> : <UserPlus className="w-5 h-5" />}
              <span>{c.registerSignIn}</span>
            </button>

            <div className="text-center pt-2 border-t border-[#DCE3E3]">
              <button
                type="button"
                onClick={() => { setIsSignup(false); setErrorMsg(''); }}
                className="min-h-[44px] px-3 text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
              >
                {c.backToLogin}
              </button>
            </div>
          </form>
        ) : portalChoice === 'citizen' && citizenAuthMode === 'otp' ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-base font-bold text-[#073B3E] flex items-center gap-2">
                <Phone className="w-5 h-5 text-[#073B3E]" />
                <span>{c.phoneOtpHeading}</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setCitizenAuthMode('password');
                  setErrorMsg('');
                  setOtpSent(false);
                  setDemoOtpHint('');
                }}
                className="min-h-[44px] px-2 text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
              >
                {c.usePassword}
              </button>
            </div>

            {!otpSent ? (
              <form onSubmit={handleRequestOtp} className="space-y-3.5">
                <div>
                  <label htmlFor="otp-phone" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.phoneLbl}</label>
                  <div className="relative flex items-center">
                    <Phone className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                    <input
                      id="otp-phone"
                      type="tel"
                      value={otpPhone}
                      onChange={(e) => setOtpPhone(e.target.value)}
                      placeholder={c.phonePh}
                      className="w-full min-h-[44px] pl-10 pr-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="otp-name" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.otpNameLbl}</label>
                  <div className="relative flex items-center">
                    <User className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                    <input
                      id="otp-name"
                      type="text"
                      value={otpName}
                      onChange={(e) => setOtpName(e.target.value)}
                      placeholder={c.otpNamePh}
                      className="w-full min-h-[44px] pl-10 pr-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full min-h-[48px] py-2.5 bg-[#E8C15A] hover:bg-[#dfb547] disabled:bg-slate-400 text-[#073B3E] font-bold text-base rounded-sm transition flex items-center justify-center gap-2 cursor-pointer"
                >
                  {loading ? <RefreshCw className="w-5 h-5 animate-spin" /> : <Phone className="w-5 h-5" />}
                  <span>{c.sendOtpBtn}</span>
                </button>
              </form>
            ) : (
              <form onSubmit={handleVerifyOtp} className="space-y-3.5">
                {demoOtpHint && (
                  <div className="p-3 rounded-sm bg-amber-50 border border-[#E8C15A] text-amber-950 text-sm font-semibold">
                    {c.demoOtpLabel} <span className="font-mono font-extrabold tracking-widest">{demoOtpHint}</span>
                  </div>
                )}
                <div>
                  <label htmlFor="otp-code" className="block text-sm font-bold text-[#1A1A1A] mb-1">
                    {c.enterOtpFor(otpPhone)}
                  </label>
                  <div className="relative flex items-center">
                    <KeyRound className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                    <input
                      id="otp-code"
                      type={showOtp ? 'text' : 'password'}
                      inputMode="numeric"
                      maxLength={6}
                      value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value)}
                      placeholder={c.otpPh}
                      className="w-full min-h-[44px] pl-10 pr-11 py-2.5 rounded-sm border border-[#DCE3E3] text-base font-mono font-bold tracking-widest outline-none focus:ring-2 focus:ring-[#073B3E]"
                    />
                    <button
                      type="button"
                      onClick={() => setShowOtp((v) => !v)}
                      aria-label={showOtp ? c.hideOtp : c.showOtp}
                      className="absolute right-2.5 p-1 text-[#556466] hover:text-[#073B3E] cursor-pointer"
                    >
                      {showOtp ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full min-h-[48px] py-2.5 bg-[#073B3E] hover:bg-[#052a2c] disabled:bg-slate-400 text-white font-bold text-base rounded-sm transition flex items-center justify-center gap-2 cursor-pointer"
                >
                  {loading ? <RefreshCw className="w-5 h-5 animate-spin" /> : <LogIn className="w-5 h-5" />}
                  <span>{c.verifyOtpBtn}</span>
                </button>
                <div className="flex items-center justify-between pt-1">
                  <button
                    type="button"
                    onClick={() => { setOtpSent(false); setOtpCode(''); setDemoOtpHint(''); }}
                    className="min-h-[44px] px-2 text-sm text-[#556466] hover:underline font-semibold cursor-pointer"
                  >
                    {c.changeNumber}
                  </button>
                  <button
                    type="button"
                    onClick={handleRequestOtp}
                    disabled={loading}
                    className="min-h-[44px] px-2 text-sm text-[#073B3E] hover:underline font-bold cursor-pointer"
                  >
                    {c.resendOtp}
                  </button>
                </div>
              </form>
            )}

            <div className="space-y-3 pt-2 border-t border-[#DCE3E3]">
              <div className="text-center">
                <button
                  type="button"
                  onClick={() => { setIsSignup(true); setErrorMsg(''); }}
                  className="min-h-[44px] px-3 text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
                >
                  {t('signUp')}
                </button>
              </div>
              <button
                type="button"
                onClick={handleGuestContinue}
                disabled={loading}
                className="w-full min-h-[44px] py-2.5 px-3 bg-[#F4F7F7] hover:bg-[#e8efef] disabled:bg-slate-50 text-[#073B3E] border border-[#DCE3E3] rounded-sm text-sm font-bold transition cursor-pointer"
              >
                {t('continueGuest')}
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleLoginSubmit} className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[#073B3E] flex items-center gap-2">
                <LogIn className="w-5 h-5 text-[#073B3E]" />
                <span>{loginHeading}</span>
              </h2>
              {portalChoice === 'citizen' && (
                <button
                  type="button"
                  onClick={() => {
                    setCitizenAuthMode('otp');
                    setErrorMsg('');
                    setOtpSent(false);
                    setDemoOtpHint('');
                  }}
                  className="min-h-[44px] px-2 text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
                >
                  {t('phoneOtpSignIn')}
                </button>
              )}
            </div>

            <div>
              <label htmlFor="login-ident" className="block text-sm font-bold text-[#1A1A1A] mb-1">
                {identifierLabel}
              </label>
              <div className="relative flex items-center">
                <User className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                <input
                  id="login-ident"
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={identifierPlaceholder}
                  className="w-full min-h-[44px] pl-10 pr-3 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="login-pw" className="block text-sm font-bold text-[#1A1A1A] mb-1">{c.pwLbl}</label>
              <div className="relative flex items-center">
                <Lock className="w-4 h-4 text-[#556466] absolute left-3 pointer-events-none" />
                <input
                  id="login-pw"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={c.pwPh}
                  className="w-full min-h-[44px] pl-10 pr-11 py-2.5 rounded-sm border border-[#DCE3E3] text-base outline-none focus:ring-2 focus:ring-[#073B3E]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? c.hidePw : c.showPw}
                  className="absolute right-2.5 p-1 text-[#556466] hover:text-[#073B3E] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[48px] py-2.5 bg-[#E8C15A] hover:bg-[#dfb547] disabled:bg-slate-400 text-[#073B3E] font-bold text-base rounded-sm transition flex items-center justify-center gap-2 cursor-pointer"
            >
              {loading ? <RefreshCw className="w-5 h-5 animate-spin" /> : <LogIn className="w-5 h-5" />}
              <span>{t('signIn')}</span>
            </button>

            {portalChoice === 'citizen' ? (
              <div className="space-y-3 pt-2 border-t border-[#DCE3E3]">
                <div className="text-center">
                  <button
                    type="button"
                    onClick={() => { setIsSignup(true); setErrorMsg(''); }}
                    className="min-h-[44px] px-3 text-sm font-bold text-[#073B3E] hover:underline cursor-pointer"
                  >
                    {t('signUp')}
                  </button>
                </div>
                <button
                  type="button"
                  onClick={handleGuestContinue}
                  disabled={loading}
                  className="w-full min-h-[44px] py-2.5 px-3 bg-[#F4F7F7] hover:bg-[#e8efef] disabled:bg-slate-50 text-[#073B3E] border border-[#DCE3E3] rounded-sm text-sm font-bold transition cursor-pointer"
                >
                  {t('continueGuest')}
                </button>
              </div>
            ) : portalChoice === 'officer' ? (
              <p className="text-xs text-[#556466] text-center pt-2 border-t border-[#DCE3E3]">
                {c.officerHint}
              </p>
            ) : (
              <p className="text-xs text-[#556466] text-center pt-2 border-t border-[#DCE3E3]">
                {c.otherHint}
              </p>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
