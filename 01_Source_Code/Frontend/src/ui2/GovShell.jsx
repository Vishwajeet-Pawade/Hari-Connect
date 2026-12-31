import React, { useState, useRef, useEffect } from 'react';
import { Sun, Moon } from 'lucide-react';
import { useUi } from '../context/UiContext';
import Footer from '../components/Footer';

const SHELL_COPY = {
  en: {
    portalName: 'Nanded District Grievance Portal',
    subtitle: 'Public Grievance Portal — Nanded District',
    lightMode: 'Light',
    darkMode: 'Dark',
    myProfile: 'My Profile',
    signOut: 'Sign out',
    menu: 'Menu',
    closeMenu: 'Close Menu',
    skip: 'Skip to main content',
  },
  mr: {
    portalName: 'नांदेड जिल्हा तक्रार निवारण पोर्टल',
    subtitle: 'सार्वजनिक तक्रार निवारण पोर्टल — नांदेड जिल्हा',
    lightMode: 'प्रकाश',
    darkMode: 'गडद',
    myProfile: 'माझी प्रोफाइल',
    signOut: 'लॉग आउट',
    menu: 'मेनू',
    closeMenu: 'मेनू बंद करा',
    skip: 'मुख्य सामग्रीकडे जा',
  },
  hi: {
    portalName: 'नांदेड़ जिला शिकायत निवारण पोर्टल',
    subtitle: 'सार्वजनिक शिकायत निवारण पोर्टल — नांदेड़ जिला',
    lightMode: 'लाइट',
    darkMode: 'डार्क',
    myProfile: 'मेरी प्रोफाइल',
    signOut: 'साइन आउट',
    menu: 'मेनू',
    closeMenu: 'मेनू बंद करें',
    skip: 'मुख्य सामग्री पर जाएं',
  },
};

const NAV_LABELS = {
  mr: {
    'Home': 'मुख्यपृष्ठ',
    'Lodge Complaint': 'तक्रार नोंदवा',
    'Track Complaint': 'तक्रार ट्रॅक करा',
    'My Complaints': 'माझ्या तक्रारी',
    'Community Issues': 'समुदाय समस्या',
    'Help': 'मदत',
    'Complaints': 'तक्रारी',
    'Duplicate Groups': 'दुबार गट',
    'Map': 'नकाशा',
    'Reports': 'अहवाल',
    'Performance': 'कामगिरी',
    'Alerts': 'सूचना',
    'Officers': 'अधिकारी',
    'Departments': 'विभाग',
    'Departments and Performance': 'विभाग व कामगिरी',
    'Audit Log': 'ऑडिट नोंदवही',
    'Policy Versions': 'धोरण आवृत्त्या',
    'Weekly report': 'साप्ताहिक अहवाल',
    'Action Center': 'कृती केंद्र',
    'Prediction Accuracy Report': 'अंदाज अचूकता अहवाल',
    'Audit entries': 'ऑडिट नोंदी',
  },
  hi: {
    'Home': 'होम',
    'Lodge Complaint': 'शिकायत दर्ज करें',
    'Track Complaint': 'शिकायत ट्रैक करें',
    'My Complaints': 'मेरी शिकायतें',
    'Community Issues': 'सामुदायिक समस्याएं',
    'Help': 'मदद',
    'Complaints': 'शिकायतें',
    'Duplicate Groups': 'डुप्लिकेट समूह',
    'Map': 'मानचित्र',
    'Reports': 'रिपोर्ट',
    'Performance': 'प्रदर्शन',
    'Alerts': 'अलर्ट',
    'Officers': 'अधिकारी',
    'Departments': 'विभाग',
    'Departments and Performance': 'विभाग व प्रदर्शन',
    'Audit Log': 'ऑडिट लॉग',
    'Policy Versions': 'नीति संस्करण',
    'Weekly report': 'साप्ताहिक रिपोर्ट',
    'Action Center': 'कार्रवाई केंद्र',
    'Prediction Accuracy Report': 'पूर्वानुमान सटीकता रिपोर्ट',
    'Audit entries': 'ऑडिट प्रविष्टियां',
  },
};

export default function GovShell({
  currentUser,
  navItems = [],
  activeNav,
  onSelectNav,
  onLogout,
  onOpenProfile,
  children,
}) {
  const { lang, setLang, fontScale, setFontScale, theme, toggleTheme, t } = useUi();
  const s = SHELL_COPY[lang] || SHELL_COPY.en;
  const trNav = (label) => (NAV_LABELS[lang] && NAV_LABELS[lang][label]) || label;
  const [menuOpen, setMenuOpen] = useState(false);
  const [openDropdown, setOpenDropdown] = useState(null);
  const navRef = useRef(null);

  useEffect(() => {
    const onDocClick = (e) => {
      if (navRef.current && !navRef.current.contains(e.target)) {
        setOpenDropdown(null);
      }
    };
    const onKey = (e) => {
      if (e.key === 'Escape') setOpenDropdown(null);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-[#F4F7F7] text-[#1A1A1A] font-sans">
      {/* Utility bar (Georgia.gov deep slate-teal, NO dark mode toggle) */}
      <div className="bg-[#05333A] text-white text-xs no-print">
        <div className="max-w-[1280px] mx-auto px-4 sm:px-8 py-2 flex flex-wrap items-center justify-between gap-2">
          <a href="#main-content" className="sr-only focus:not-sr-only underline font-semibold text-white">
            {s.skip}
          </a>
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 min-w-0">
            <span className="truncate opacity-95 font-medium">
              {s.portalName}
            </span>
            <span className="text-white/40">|</span>
            <span className="text-[#E8C15A] font-semibold">
              {t('demoStrip')}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex border border-white/25 rounded-sm overflow-hidden" role="group" aria-label="Language">
              {[['mr', 'MR'], ['hi', 'HI'], ['en', 'EN']].map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  aria-pressed={lang === code}
                  onClick={() => setLang(code)}
                  className={`min-h-[30px] px-2.5 text-xs font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                    lang === code ? 'bg-white text-[#05333A]' : 'text-white hover:bg-white/10'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="inline-flex border border-white/25 rounded-sm overflow-hidden" role="group" aria-label="Text size">
              {[['sm', 'A-'], ['md', 'A'], ['lg', 'A+']].map(([scale, label]) => (
                <button
                  key={scale}
                  type="button"
                  aria-pressed={fontScale === scale}
                  onClick={() => setFontScale(scale)}
                  className={`min-h-[30px] px-2.5 text-xs font-bold cursor-pointer border-r border-white/20 last:border-r-0 ${
                    fontScale === scale ? 'bg-white text-[#05333A]' : 'text-white hover:bg-white/10'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              type="button"
              aria-pressed={theme === 'dark'}
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              onClick={toggleTheme}
              className={`min-h-[30px] inline-flex items-center gap-1.5 px-2.5 rounded-sm border text-xs font-bold cursor-pointer ${
                theme === 'dark'
                  ? 'bg-[#E8C15A] text-[#05333A] border-[#E8C15A]'
                  : 'border-white/25 text-white hover:bg-white/10'
              }`}
            >
              {theme === 'dark' ? <Sun size={13} aria-hidden="true" /> : <Moon size={13} aria-hidden="true" />}
              <span>{theme === 'dark' ? s.lightMode : s.darkMode}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Institutional header */}
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-[1280px] mx-auto px-4 sm:px-8 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <img src="/brand/nmc-logo.png" alt="Nanded Waghala City Municipal Corporation logo" width={40} height={40} className="w-10 h-10 rounded-sm object-contain bg-white p-0.5 border border-slate-200 flex-shrink-0" />
            <div className="min-w-0">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                <span
                  className="text-2xl font-bold text-[#05333A] tracking-[0.08em] uppercase"
                  style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}
                >
                  SamadhanAI
                </span>
                <span className="text-sm sm:text-base font-medium text-slate-700">
                  {s.subtitle}
                </span>
              </div>
            </div>
          </div>

          {currentUser && (
            <div className="flex flex-wrap items-center gap-3 text-sm no-print">
              <div className="text-right">
                <div className="font-semibold text-[#1A1A1A]">{currentUser.name}</div>
                <div className="text-xs uppercase tracking-wider text-slate-500">{currentUser.role}</div>
              </div>
              {onOpenProfile && (
                <button
                  type="button"
                  onClick={onOpenProfile}
                  className="min-h-[40px] px-3.5 py-1.5 rounded-sm border border-[#DCE3E3] bg-[#F4F7F7] text-[#073B3E] hover:bg-[#e7eeee] text-sm font-semibold cursor-pointer"
                >
                  {s.myProfile}
                </button>
              )}
              {onLogout && (
                <button
                  type="button"
                  onClick={onLogout}
                  className="min-h-[40px] px-4 py-1.5 rounded-sm bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] text-sm font-bold cursor-pointer transition-colors duration-150"
                >
                  {s.signOut}
                </button>
              )}
            </div>
          )}
        </div>

        {/* Plain deep slate-teal navigation bar with keyboard-accessible dropdowns */}
        {navItems.length > 0 && (
          <nav ref={navRef} aria-label="Main navigation" className="bg-[#0A3A40] text-white no-print">
            <div className="max-w-[1280px] mx-auto px-4 sm:px-8">
              {/* Mobile Menu toggle */}
              <div className="flex md:hidden py-2">
                <button
                  type="button"
                  aria-expanded={menuOpen}
                  onClick={() => setMenuOpen((v) => !v)}
                  className="min-h-[44px] px-4 py-2 border border-white/40 rounded-sm text-sm font-semibold text-white cursor-pointer"
                >
                  {menuOpen ? s.closeMenu : s.menu}
                </button>
              </div>

              {/* Desktop horizontal bar */}
              <ul className="hidden md:flex items-center gap-1 flex-wrap">
                {navItems.map((item) => {
                  const hasChildren = Array.isArray(item.children) && item.children.length > 0;
                  const childActive = hasChildren && item.children.some((c) => c.id === activeNav);
                  const active = activeNav === item.id || childActive;

                  if (hasChildren) {
                    const isOpen = openDropdown === item.id;
                    return (
                      <li key={item.id} className="relative">
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          aria-haspopup="menu"
                          onClick={() => setOpenDropdown(isOpen ? null : item.id)}
                          className={`min-h-[48px] px-4 py-2 text-sm font-semibold cursor-pointer transition-colors duration-150 border-b-[3px] ${
                            active
                              ? 'border-[#E8C15A] text-[#E8C15A] bg-white/10'
                              : 'border-transparent text-white/90 hover:text-white hover:bg-white/10'
                          }`}
                        >
                          {trNav(item.label)} ▾
                        </button>
                        {isOpen && (
                          <ul
                            role="menu"
                            className="absolute left-0 top-full z-40 min-w-[230px] bg-white text-[#1A1A1A] border border-slate-200 rounded-b-sm shadow-md py-1"
                          >
                            {item.children.map((child) => (
                              <li key={child.id} role="none">
                                <button
                                  type="button"
                                  role="menuitem"
                                  onClick={() => {
                                    onSelectNav(child.id);
                                    setOpenDropdown(null);
                                  }}
                                  className={`w-full text-left min-h-[44px] px-4 py-2 text-sm cursor-pointer hover:bg-[#F4F7F7] ${
                                    activeNav === child.id ? 'font-bold text-[#05333A] bg-[#F4F7F7]' : 'text-[#1A1A1A]'
                                  }`}
                                >
                                  {trNav(child.label)}
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    );
                  }

                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        aria-current={active ? 'page' : undefined}
                        onClick={() => {
                          setOpenDropdown(null);
                          onSelectNav(item.id);
                        }}
                        className={`min-h-[48px] px-4 py-2 text-sm font-semibold cursor-pointer transition-colors duration-150 border-b-[3px] ${
                          active
                            ? 'border-[#E8C15A] text-[#E8C15A] bg-white/10'
                            : 'border-transparent text-white/90 hover:text-white hover:bg-white/10'
                        }`}
                      >
                        {trNav(item.label)}
                      </button>
                    </li>
                  );
                })}
              </ul>

              {/* Mobile expanded list */}
              {menuOpen && (
                <ul className="md:hidden pb-3 space-y-1 border-t border-white/20 pt-2">
                  {navItems.map((item) => {
                    if (Array.isArray(item.children) && item.children.length > 0) {
                      return (
                        <li key={item.id} className="space-y-1 pt-1">
                          <div className="px-3 py-1 text-xs font-bold uppercase text-white/75">{trNav(item.label)}</div>
                          {item.children.map((child) => (
                            <button
                              key={child.id}
                              type="button"
                              onClick={() => {
                                onSelectNav(child.id);
                                setMenuOpen(false);
                              }}
                              className={`w-full text-left min-h-[44px] pl-6 pr-3 py-2 text-sm font-semibold cursor-pointer border-l-[3px] ${
                                activeNav === child.id
                                  ? 'border-[#E8C15A] bg-white/10 text-[#E8C15A]'
                                  : 'border-transparent text-white/90 hover:bg-white/10'
                              }`}
                            >
                              {trNav(child.label)}
                            </button>
                          ))}
                        </li>
                      );
                    }
                    const active = activeNav === item.id;
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          aria-current={active ? 'page' : undefined}
                          onClick={() => {
                            onSelectNav(item.id);
                            setMenuOpen(false);
                          }}
                          className={`w-full text-left min-h-[44px] px-3 py-2 text-sm font-semibold cursor-pointer border-l-[3px] ${
                            active
                              ? 'border-[#E8C15A] bg-white/10 text-[#E8C15A]'
                              : 'border-transparent text-white/90 hover:bg-white/10'
                          }`}
                        >
                          {trNav(item.label)}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </nav>
        )}
      </header>

      <main id="main-content" className="flex-1 w-full">
        {children}
      </main>

      <Footer />
    </div>
  );
}
