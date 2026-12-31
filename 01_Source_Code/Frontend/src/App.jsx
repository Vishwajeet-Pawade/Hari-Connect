import React, { useState, useEffect, useCallback } from 'react';
import Navbar from './components/Navbar';
import LandingPageUx4g from './ui2/LandingPageUx4g';
import LoginScreen from './components/LoginScreen';
import CitizenPortal from './components/CitizenPortal';
import OfficerDashboard from './components/OfficerDashboard';
import AdminDashboard from './components/AdminDashboard';
import DeveloperConsole from './components/DeveloperConsole';
import CitizenApp2 from './ui2/CitizenApp2';
import OfficerApp2 from './ui2/OfficerApp2';
import AdminApp2 from './ui2/AdminApp2';
import FieldWorkerView from './components/FieldWorkerView';
import FieldWorkerApp2 from './ui2/FieldWorkerApp2';
import Footer from './components/Footer';
import HelpFaqModal from './components/HelpFaqModal';
import ForcePasswordChangeModal from './components/ForcePasswordChangeModal';
import { UiProvider, useUi } from './context/UiContext';
import {
  fetchCategories, fetchDepartments, fetchLiveGrievances,
  fetchCurrentUser, logoutUser, setAuthToken
} from './api';

const KNOWN_HASH_PREFIXES = [
  '', '#', '#/', '#/login', '#/track', '#/lodge',
  '#/officer', '#/citizen', '#/admin', '#/developer', '#/worker', '#/field-worker',
  '#/departments', '#/complaint-types', '#/guides', '#/notices', '#/contact', '#/sitemap',
];

function isUnknownHashRoute(hashStr) {
  const h = String(hashStr || '').split('?')[0].trim();
  if (!h.startsWith('#/') || h === '#/') return false;
  return !KNOWN_HASH_PREFIXES.some((p) => p.length > 2 && (h === p || h.startsWith(`${p}/`)));
}

const IDLE_TIMEOUT_MS = 30 * 60 * 1000;
const LAST_ACTIVITY_KEY = 'samadhan_last_activity_at';

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }
  componentDidCatch(error, errorInfo) {
    console.error('App ErrorBoundary caught an error:', error, errorInfo);
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="p-8 bg-white rounded-2xl border border-slate-300 shadow-md text-center max-w-xl mx-auto my-12">
          <div className="w-12 h-12 rounded-xl bg-amber-100 text-amber-800 flex items-center justify-center mx-auto mb-4 text-xl font-bold">
            ⚠️
          </div>
          <h2 className="text-lg font-bold text-slate-900 mb-2">Portal Session Notice</h2>
          <p className="text-xs sm:text-sm text-slate-700 mb-4 leading-relaxed">
            This screen could not load cleanly right now. Your data is safe—please reload the page to continue.
          </p>
          <button
            onClick={() => {
              this.setState({ hasError: false, error: null });
              window.location.reload();
            }}
            className="px-4 py-2 bg-slate-900 text-white rounded-xl text-xs font-bold hover:bg-slate-800 transition cursor-pointer"
          >
            Reload Interface
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

function normalizePath(rawPath = '/') {
  const cleaned = String(rawPath || '/').replace(/\/+$/, '');
  return cleaned || '/';
}

function getInitialPortalForPath(pathname) {
  const p = normalizePath(pathname);
  if (p === '/officer/login') return 'officer';
  if (p === '/admin/login') return 'other';
  return 'citizen';
}

function getPathForPortal(portal) {
  if (portal === 'officer') return '/officer/login';
  if (portal === 'other') return '/admin/login';
  return '/';
}

function AppShell() {
  const {
    setSessionNotice,
    lang,
    t,
    helpOpen,
    closeHelp,
    triggerDailyHomeLangPrompt,
    triggerCitizenLoginLangPrompt,
    hideLangPrompt,
  } = useUi();
  const [currentUser, setCurrentUser] = useState(null);
  const [categories, setCategories] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [liveTickets, setLiveTickets] = useState([]);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [bootError, setBootError] = useState('');
  const [showAuth, setShowAuth] = useState(false);
  const [pendingCategory, setPendingCategory] = useState('');
  const [pathname, setPathname] = useState(() => normalizePath(window.location.pathname));

  const navigate = (nextPath, { replace = false } = {}) => {
    const target = normalizePath(nextPath);
    if (normalizePath(window.location.pathname) !== target) {
      if (replace) window.history.replaceState({}, '', target);
      else window.history.pushState({}, '', target);
    }
    setPathname(target);
  };

  useEffect(() => {
    const onPopState = () => {
      setPathname(normalizePath(window.location.pathname));
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const loadMasterAndSession = useCallback(async () => {
    setLoadingInitial(true);
    setBootError('');
    try {
      const [cats, depts, me] = await Promise.all([
        fetchCategories(),
        fetchDepartments(),
        fetchCurrentUser(),
      ]);
      setCategories(Array.isArray(cats) ? cats : []);
      setDepartments(Array.isArray(depts) ? depts : []);
      setCurrentUser(me || null);
      if (me && me.role !== 'guest') {
        const live = await fetchLiveGrievances().catch(() => []);
        setLiveTickets(Array.isArray(live) ? live : []);
      } else {
        setLiveTickets([]);
      }
    } catch (err) {
      console.error('Initial load failed:', err);
      setBootError(err?.message || 'Unable to connect to the server.');
    } finally {
      setLoadingInitial(false);
    }
  }, []);

  const refreshMasterData = useCallback(async () => {
    try {
      const [cats, depts] = await Promise.all([
        fetchCategories().catch(() => null),
        fetchDepartments().catch(() => null),
      ]);
      if (Array.isArray(cats)) setCategories(cats);
      if (Array.isArray(depts)) setDepartments(depts);
      if (currentUser && currentUser.role !== 'guest') {
        const live = await fetchLiveGrievances().catch(() => null);
        if (Array.isArray(live)) setLiveTickets(live);
      }
    } catch {}
  }, [currentUser]);

  useEffect(() => {
    loadMasterAndSession();
  }, [loadMasterAndSession]);

  useEffect(() => {
    const onExpired = () => {
      setCurrentUser(null);
      setLiveTickets([]);
    };
    window.addEventListener('samadhan:session-expired', onExpired);
    return () => window.removeEventListener('samadhan:session-expired', onExpired);
  }, []);

  useEffect(() => {
    const onAndroidBack = (e) => {
      if (helpOpen) {
        closeHelp();
        e.preventDefault();
        return;
      }
      if (!currentUser && showAuth) {
        setShowAuth(false);
        navigate('/', { replace: true });
        e.preventDefault();
      }
    };
    window.addEventListener('samadhan:android-back', onAndroidBack);
    return () => window.removeEventListener('samadhan:android-back', onAndroidBack);
  }, [helpOpen, closeHelp, currentUser, showAuth]);
  // 30-minute idle/background session expiry: expire on first interaction after 30m idle
  useEffect(() => {
    if (!currentUser) return;
    const now = Date.now();
    try {
      const prev = Number(localStorage.getItem(LAST_ACTIVITY_KEY) || 0);
      if (!prev) localStorage.setItem(LAST_ACTIVITY_KEY, String(now));
    } catch {}

    let expiredTriggered = false;
    const checkOrTouchActivity = () => {
      if (expiredTriggered) return;
      const ts = Date.now();
      let last = ts;
      try {
        last = Number(localStorage.getItem(LAST_ACTIVITY_KEY) || ts);
      } catch {}
      if (ts - last >= IDLE_TIMEOUT_MS) {
        expiredTriggered = true;
        setAuthToken('');
        try { localStorage.removeItem(LAST_ACTIVITY_KEY); } catch {}
        const msg =
          lang === 'mr'
            ? '३० मिनिटे निष्क्रिय राहिल्यामुळे तुमचे सत्र समाप्त झाले आहे. कृपया पुन्हा लॉगिन करा.'
            : lang === 'hi'
            ? '30 मिनट तक निष्क्रिय रहने के कारण आपका सत्र समाप्त हो गया है। कृपया फिर से साइन इन करें।'
            : 'Your session expired after 30 minutes of inactivity. Please sign in again.';
        window.dispatchEvent(new CustomEvent('samadhan:session-expired', { detail: { message: msg } }));
        return;
      }
      try {
        localStorage.setItem(LAST_ACTIVITY_KEY, String(ts));
      } catch {}
    };

    const events = ['pointerdown', 'keydown', 'touchstart', 'focus'];
    const onVisibility = () => {
      if (document.visibilityState === 'visible') checkOrTouchActivity();
    };
    const keepAliveId = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      try {
        const last = Number(localStorage.getItem(LAST_ACTIVITY_KEY) || 0);
        if (last && Date.now() - last < IDLE_TIMEOUT_MS) {
          fetchCurrentUser().catch(() => {});
        }
      } catch {}
    }, 10 * 60 * 1000);
    events.forEach((ev) => window.addEventListener(ev, checkOrTouchActivity, { passive: true }));
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      window.clearInterval(keepAliveId);
      events.forEach((ev) => window.removeEventListener(ev, checkOrTouchActivity));
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [currentUser, lang]);

  const useOldUi = typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('ui') === 'old';

  useEffect(() => {
    if (loadingInitial) return;
    if (currentUser) {
      if (['officer', 'supervisor', 'senior', 'admin', 'developer', 'field_worker'].includes(currentUser.role)) {
        hideLangPrompt();
      }
      return;
    }
    const isStaffLoginPath = pathname === '/officer/login' || pathname === '/admin/login';
    if (!showAuth && !useOldUi && !isStaffLoginPath) {
      triggerDailyHomeLangPrompt();
    } else {
      hideLangPrompt();
    }
  }, [loadingInitial, currentUser, showAuth, useOldUi, pathname, triggerDailyHomeLangPrompt, hideLangPrompt]);

  const handleAuthenticated = async (user) => {
    setSessionNotice('');
    setShowAuth(false);
    setCurrentUser(user);
    try { localStorage.setItem(LAST_ACTIVITY_KEY, String(Date.now())); } catch {}
    if (pathname === '/officer/login' || pathname === '/admin/login') {
      navigate('/', { replace: true });
    }
    if (user?.role === 'citizen') {
      triggerCitizenLoginLangPrompt();
    } else {
      hideLangPrompt();
    }
    if (user?.role === 'guest') {
      setLiveTickets([]);
      return;
    }
    try {
      const [cats, depts, live] = await Promise.all([
        fetchCategories().catch(() => null),
        fetchDepartments().catch(() => null),
        fetchLiveGrievances().catch(() => []),
      ]);
      if (Array.isArray(cats)) setCategories(cats);
      if (Array.isArray(depts)) setDepartments(depts);
      setLiveTickets(live || []);
    } catch {
      setLiveTickets([]);
    }
  };

  const handleLogout = async () => {
    await logoutUser();
    try { localStorage.removeItem(LAST_ACTIVITY_KEY); } catch {}
    setCurrentUser(null);
    setShowAuth(false);
    setPendingCategory('');
    setLiveTickets([]);
    navigate('/', { replace: true });
  };

  const handleTicketSubmitted = (newTicket) => {
    if (!newTicket) return;
    setLiveTickets(prev => {
      const list = Array.isArray(prev) ? prev : [];
      const exists = list.some(t => t.grievance_id === newTicket.grievance_id);
      if (exists) {
        return list.map(t => (t.grievance_id === newTicket.grievance_id ? newTicket : t));
      }
      return [newTicket, ...list];
    });
  };

  const renderLoginScreen = () => (
    <LoginScreen
      onAuthenticated={handleAuthenticated}
      initialPortal={getInitialPortalForPath(pathname)}
      onPortalChange={(portal) => navigate(getPathForPortal(portal))}
    />
  );

  const renderRoleView = () => {
    if (!currentUser) {
      if (!showAuth && !useOldUi) {
        return (
          <LandingPageUx4g
            categories={categories}
            onSignIn={() => {
              setPendingCategory('');
              navigate('/', { replace: true });
              setShowAuth(true);
            }}
            onLodgeComplaint={(cat = '') => {
              setPendingCategory(typeof cat === 'string' ? cat : '');
              navigate('/', { replace: true });
              setShowAuth(true);
            }}
            onTrackComplaint={() => {
              navigate('/', { replace: true });
              setShowAuth(true);
            }}
            onOfficerLogin={() => {
              navigate('/officer/login');
              setShowAuth(true);
            }}
          />
        );
      }
      return (
        <div className="space-y-4">
          {!useOldUi && (
            <button
              type="button"
              onClick={() => setShowAuth(false)}
              className="min-h-[44px] px-4 py-2 text-sm font-semibold text-[#05333A] bg-white border border-slate-300 rounded-sm hover:bg-[#F4F7F7] cursor-pointer"
            >
              {lang === 'mr' ? '← मुख्यपृष्ठावर परत जा' : lang === 'hi' ? '← होम पर लौटें' : '← Back to Home'}
            </button>
          )}
          {renderLoginScreen()}
        </div>
      );
    }
    if (currentUser.must_change_password) {
      return (
        <ForcePasswordChangeModal
          currentUser={currentUser}
          onPasswordChanged={async (updatedUser) => {
            setCurrentUser(updatedUser);
            if (updatedUser?.role && updatedUser.role !== 'guest') {
              const live = await fetchLiveGrievances().catch(() => []);
              setLiveTickets(Array.isArray(live) ? live : []);
            }
          }}
          onLogout={handleLogout}
        />
      );
    }
    if (currentUser.role === 'citizen' || currentUser.role === 'guest') {
      if (!useOldUi) {
        return (
          <CitizenApp2
            categories={categories}
            departments={departments}
            currentUser={currentUser}
            liveTickets={liveTickets}
            initialCategory={pendingCategory}
            onTicketSubmitted={handleTicketSubmitted}
            onRefreshMasterData={refreshMasterData}
            onUserUpdated={(updatedUser) => setCurrentUser(updatedUser)}
            onLogout={handleLogout}
          />
        );
      }
      return (
        <CitizenPortal
          categories={categories}
          departments={departments}
          currentUser={currentUser}
          liveTickets={liveTickets}
          onTicketSubmitted={handleTicketSubmitted}
        />
      );
    }
    if (currentUser.role === 'officer' || currentUser.role === 'supervisor' || currentUser.role === 'senior') {
      if (!useOldUi) {
        return (
          <OfficerApp2
            departments={departments}
            currentUser={currentUser}
            onRefreshMasterData={refreshMasterData}
            onLogout={handleLogout}
          />
        );
      }
      return (
        <OfficerDashboard
          departments={departments}
          currentUser={currentUser}
          liveCount={Array.isArray(liveTickets) ? liveTickets.length : 0}
          onLogout={handleLogout}
        />
      );
    }
    if (currentUser.role === 'admin') {
      if (!useOldUi) {
        return (
          <AdminApp2
            departments={departments}
            currentUser={currentUser}
            onRefreshMasterData={refreshMasterData}
            onLogout={handleLogout}
          />
        );
      }
      return <AdminDashboard departments={departments} />;
    }
    if (currentUser.role === 'developer') {
      return <DeveloperConsole />;
    }
    if (currentUser.role === 'field_worker') {
      return (
        <FieldWorkerApp2
          currentUser={currentUser}
          departments={departments}
          onLogout={handleLogout}
          onUserUpdated={(updatedUser) => setCurrentUser(updatedUser)}
        />
      );
    }
    return renderLoginScreen();
  };

  const isOfficerSession =
    !loadingInitial &&
    !currentUser?.must_change_password &&
    (currentUser?.role === 'officer' || currentUser?.role === 'supervisor' || currentUser?.role === 'senior');
  const usesOwnShell =
    !loadingInitial &&
    !currentUser?.must_change_password &&
    (
      (!currentUser && !showAuth && !useOldUi) ||
      (!useOldUi && ['citizen', 'guest', 'admin'].includes(currentUser?.role)) ||
      isOfficerSession
    );

  if (usesOwnShell) {
    return (
      <ErrorBoundary>
        <ErrorBoundary>
          {renderRoleView()}
        </ErrorBoundary>
        <HelpFaqModal isOpen={helpOpen} onClose={closeHelp} />
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
      <div className="min-h-screen bg-[#F7F8FA] text-[#1A1A1A] flex flex-col font-sans">
        <Navbar
          currentUser={currentUser}
          liveCount={Array.isArray(liveTickets) ? liveTickets.length : 0}
          onLogout={handleLogout}
          onNavigateLogin={!currentUser ? () => setShowAuth(true) : undefined}
        />

        <main id="main-content" className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
          {loadingInitial ? (
            <div className="flex flex-col items-center justify-center py-24 gap-3 text-slate-700 text-base font-semibold">
              <div className="w-8 h-8 border-4 border-blue-700 border-t-transparent rounded-full animate-spin" />
              <span>{lang === 'mr' ? 'समाधानAI पोर्टल लोड होत आहे...' : lang === 'hi' ? 'समाधानAI पोर्टल लोड हो रहा है...' : 'Loading SamadhanAI Portal...'}</span>
            </div>
          ) : bootError ? (
            <div className="max-w-md mx-auto bg-white border border-rose-300 rounded-2xl p-6 text-center space-y-4 my-12">
              <p className="text-base font-bold text-rose-900">{bootError}</p>
              <button
                type="button"
                onClick={loadMasterAndSession}
                className="min-h-[44px] px-5 py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-sm font-bold cursor-pointer"
              >
                {t('retry')}
              </button>
            </div>
          ) : isUnknownHashRoute(typeof window !== 'undefined' ? window.location.hash : '') ? (
            <div className="max-w-lg mx-auto my-16 p-8 bg-white border border-[#D6DFDF] rounded-xl shadow-sm text-center space-y-4">
              <div className="text-4xl font-bold font-mono text-[#073B3E]">404</div>
              <h1 className="text-xl font-bold text-[#073B3E]">Page not found</h1>
              <p className="text-sm text-[#4A5B5E]">
                The page you requested (<code className="font-mono text-xs bg-[#F4F7F7] px-1.5 py-0.5 rounded">{window.location.hash}</code>) does not exist.
              </p>
              <button
                type="button"
                onClick={() => {
                  window.location.hash = '#/';
                  window.dispatchEvent(new HashChangeEvent('hashchange'));
                }}
                className="min-h-[40px] px-5 py-2 bg-[#073B3E] hover:bg-[#0A4D51] text-white rounded text-sm font-semibold cursor-pointer"
              >
                Go to Home
              </button>
            </div>
          ) : (
            <ErrorBoundary>
              {renderRoleView()}
            </ErrorBoundary>
          )}
        </main>

        <Footer />
        <HelpFaqModal isOpen={helpOpen} onClose={closeHelp} />
      </div>
    </ErrorBoundary>
  );
}

export default function App() {
  return (
    <UiProvider>
      <AppShell />
    </UiProvider>
  );
}
