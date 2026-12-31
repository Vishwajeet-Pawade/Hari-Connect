import React, { useState } from 'react';
import { User, LogOut, Sun, Moon, LogIn } from 'lucide-react';
import CitizenAccountModal from './CitizenAccountModal';
import OfficerAccountModal from './OfficerAccountModal';
import { useUi } from '../context/UiContext';

export default function Navbar({ currentUser, liveCount = 0, onLogout, onNavigateLogin }) {
  const [showCitizenModal, setShowCitizenModal] = useState(false);
  const [showOfficerModal, setShowOfficerModal] = useState(false);
  const { lang, setLang, theme, toggleTheme, fontScale, setFontScale, t } = useUi();

  const roleColors = {
    citizen: 'bg-blue-100 text-blue-900 border-blue-300',
    guest: 'bg-slate-100 text-slate-800 border-slate-300',
    officer: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    field_worker: 'bg-teal-100 text-teal-900 border-teal-300',
    supervisor: 'bg-indigo-100 text-indigo-900 border-indigo-300',
    admin: 'bg-amber-100 text-amber-900 border-amber-300',
    developer: 'bg-slate-800 text-emerald-300 border-slate-700',
  };

  return (
    <header className="bg-white border-b border-slate-300">
      {/* 1. Institutional Top Utility Bar */}
      <div className="bg-[#05333A] text-white border-b border-[#0A3A40] no-print">
        <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 py-1 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-3 flex-wrap">
            <a
              href="#main-content"
              className="underline underline-offset-2 font-semibold hover:text-amber-300 focus-visible:outline-amber-300 py-1"
            >
              {lang === 'mr' ? 'मुख्य मजकुराकडे जा' : lang === 'hi' ? 'मुख्य सामग्री पर जाएं' : 'Skip to main content'}
            </a>
            <span className="text-white/40">|</span>
            <span className="text-[#E8C15A] font-semibold">
              {t('demoStrip')}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Text size controls: A- A A+ */}
            <div className="inline-flex items-center border border-white/30 rounded overflow-hidden" role="group" aria-label="Text size">
              {[
                ['sm', 'A-', 'Decrease text size'],
                ['md', 'A', 'Default text size'],
                ['lg', 'A+', 'Increase text size'],
              ].map(([id, label, aria]) => (
                <button
                  key={id}
                  type="button"
                  aria-label={aria}
                  aria-pressed={fontScale === id}
                  onClick={() => setFontScale(id)}
                  className={`min-h-[32px] min-w-[32px] px-2 text-xs font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                    fontScale === id ? 'bg-white text-[#05333A]' : 'text-white hover:bg-white/10'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Light / Dark Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              aria-pressed={theme === 'dark'}
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              className={`min-h-[32px] inline-flex items-center gap-1 px-2.5 rounded border text-xs font-bold cursor-pointer ${
                theme === 'dark'
                  ? 'bg-[#E8C15A] text-[#05333A] border-[#E8C15A]'
                  : 'border-white/30 text-white hover:bg-white/10'
              }`}
            >
              {theme === 'dark' ? <Sun className="w-3.5 h-3.5" aria-hidden="true" /> : <Moon className="w-3.5 h-3.5" aria-hidden="true" />}
              <span className="hidden sm:inline">{theme === 'dark' ? t('lightMode') : t('darkMode')}</span>
            </button>

            {/* Language Switcher */}
            <div className="inline-flex items-center border border-white/30 rounded overflow-hidden" role="group" aria-label="Language switcher">
              {[
                ['mr', 'मराठी'],
                ['hi', 'हिंदी'],
                ['en', 'EN'],
              ].map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  aria-pressed={lang === code}
                  onClick={() => setLang(code)}
                  className={`min-h-[32px] px-2.5 text-xs font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                    lang === code ? 'bg-white text-[#17513A]' : 'text-white hover:bg-white/10'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* 2. Institutional Header Band */}
      <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <img src="/brand/nmc-logo.png" alt="Nanded Waghala City Municipal Corporation logo" width={40} height={40} className="w-10 h-10 rounded-sm object-contain bg-white p-0.5 border border-[#DCE3E3] flex-shrink-0" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
              <span
                className="text-2xl font-bold tracking-[0.08em] uppercase text-[#05333A]"
                style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
              >
                SamadhanAI
              </span>
              <span className="text-sm sm:text-base font-medium text-[#1A1A1A]">
                {lang === 'mr'
                  ? 'सार्वजनिक तक्रार निवारण पोर्टल — नांदेड जिल्हा'
                  : lang === 'hi'
                    ? 'सार्वजनिक शिकायत निवारण पोर्टल — नांदेड़ जिला'
                    : 'Public Grievance Redressal Portal — Nanded District'}
              </span>
            </div>
            <p className="text-xs text-[#4B5563] mt-0.5">
              {t('demoStrip')}
            </p>
          </div>
        </div>

        {/* Auth Action / Current User */}
        <div className="flex flex-wrap items-center gap-2 no-print">
          {currentUser ? (
            <>
              {(currentUser.role === 'citizen' || currentUser.role === 'officer') && (
                <button
                  type="button"
                  onClick={() => {
                    if (currentUser.role === 'citizen') setShowCitizenModal(true);
                    else if (currentUser.role === 'officer') setShowOfficerModal(true);
                  }}
                  className="min-h-[44px] inline-flex items-center gap-2 px-3.5 py-2 border border-slate-300 bg-[#F7F8FA] hover:bg-slate-200 rounded text-sm font-semibold text-[#1A1A1A] cursor-pointer"
                >
                  <User className="w-4 h-4 text-[#05333A]" aria-hidden="true" />
                  <span className="max-w-[160px] truncate">{currentUser.name}</span>
                  <span className="text-xs uppercase font-bold text-[#4B5563] border-l border-slate-300 pl-2">
                    {currentUser.role}
                  </span>
                </button>
              )}
              <button
                type="button"
                onClick={onLogout}
                className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold cursor-pointer"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
                <span>{t('signOut')}</span>
              </button>
            </>
          ) : (
            onNavigateLogin && (
              <button
                type="button"
                onClick={onNavigateLogin}
                className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold cursor-pointer"
              >
                <LogIn className="w-4 h-4" aria-hidden="true" />
                <span>{t('signIn')}</span>
              </button>
            )
          )}
        </div>
      </div>

      {/* Account Modals */}
      {currentUser?.role === 'citizen' && (
        <CitizenAccountModal
          isOpen={showCitizenModal}
          onClose={() => setShowCitizenModal(false)}
          currentUser={currentUser}
        />
      )}

      {currentUser?.role === 'officer' && (
        <OfficerAccountModal
          isOpen={showOfficerModal}
          onClose={() => setShowOfficerModal(false)}
          currentUser={currentUser}
        />
      )}
    </header>
  );
}
