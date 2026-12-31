import React, { useEffect, useState, useCallback } from 'react';
import { ClipboardList, User, LogOut, RefreshCw, UploadCloud, CheckCircle2, AlertTriangle, KeyRound, Eye, EyeOff } from 'lucide-react';
import { API_BASE, authHeaders, changeOwnPassword, updateOwnProfile } from '../api';
import { useUi } from '../context/UiContext';

export default function FieldWorkerApp2({ currentUser, onLogout }) {
  const { lang } = useUi();
  const [tab, setTab] = useState('queue'); // queue | account
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [uploadingId, setUploadingId] = useState(null);

  // Account & password state
  const [profileName, setProfileName] = useState(currentUser?.name || '');
  const [profilePhone, setProfilePhone] = useState(currentUser?.phone || '');
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadAssignments = useCallback(async () => {
    if (!currentUser?.user_id) return;
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${API_BASE}/field-worker/${encodeURIComponent(currentUser.user_id)}/photo-requests`, {
        headers: authHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      setRequests(Array.isArray(data?.requests) ? data.requests : []);
    } catch (err) {
      setError(err?.message || 'Unable to load assigned complaints.');
    } finally {
      setLoading(false);
    }
  }, [currentUser?.user_id]);

  useEffect(() => {
    loadAssignments();
  }, [loadAssignments]);

  const handlePhotoUpload = async (reqItem, file) => {
    if (!file) return;
    setUploadingId(reqItem.id);
    setError('');
    setNotice('');
    try {
      const b64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => reject(new Error('Could not read image file.'));
        reader.readAsDataURL(file);
      });
      const res = await fetch(`${API_BASE}/field-worker/photo-requests/${reqItem.id}/upload`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ image_b64: b64 }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data?.detail || 'Upload failed.');
      } else if (data?.warning?.warning_message) {
        setError(data.warning.warning_message);
      } else {
        setNotice(`Photo uploaded for ${reqItem.grievance_id} (${data?.evidence?.verdict || 'UPLOADED'}).`);
      }
      await loadAssignments();
    } catch (err) {
      setError(err?.message || 'Photo upload failed.');
    } finally {
      setUploadingId(null);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await updateOwnProfile({ name: profileName.trim(), phone: profilePhone.trim() });
      setNotice('Profile updated successfully.');
    } catch (err) {
      setError(err?.message || 'Failed to update profile.');
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    if (newPw.length < 6) return setError('New password must be at least 6 characters.');
    if (newPw !== confirmPw) return setError('New password and confirmation do not match.');
    setSaving(true);
    try {
      await changeOwnPassword({ current_password: curPw, new_password: newPw });
      setCurPw(''); setNewPw(''); setConfirmPw('');
      setNotice('Password updated in the database. Your new password is active immediately.');
    } catch (err) {
      setError(err?.message || 'Failed to change password.');
    } finally {
      setSaving(false);
    }
  };

  const title = lang === 'mr' ? 'फील्ड वर्कर पोर्टल' : lang === 'hi' ? 'फ़ील्ड वर्कर पोर्टल' : 'Field Worker Portal';

  return (
    <div className="w-full min-h-screen flex bg-[#F4F7F7] text-[#1E2B2D]">
      {/* Fixed-height Sticky Dark Teal Sidebar */}
      <aside className="w-64 sticky top-0 h-screen overflow-y-auto bg-[#073B3E] text-white flex flex-col justify-between p-4 shrink-0">
        <div className="space-y-6">
          <div className="flex items-center gap-3 pb-4 border-b border-white/15">
            <img src="/brand/nanded-logo.png" alt="SamadhanAI" className="w-10 h-10 rounded bg-white p-0.5 object-contain" />
            <div>
              <div className="font-bold text-sm tracking-wide">SamadhanAI</div>
              <div className="text-[11px] text-white/75">{title}</div>
            </div>
          </div>
          <nav className="space-y-1 text-sm">
            <button
              type="button"
              onClick={() => setTab('queue')}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded font-semibold cursor-pointer ${
                tab === 'queue' ? 'bg-[#E8C15A] text-[#073B3E]' : 'text-white/90 hover:bg-white/10'
              }`}
            >
              <ClipboardList size={16} />
              <span>{lang === 'mr' ? 'नेमलेली कामे' : lang === 'hi' ? 'आवंटित कार्य' : 'Assigned Queue'}</span>
              <span className="ml-auto text-xs px-2 py-0.5 rounded bg-[#073B3E] text-white">{requests.length}</span>
            </button>
            <button
              type="button"
              onClick={() => setTab('account')}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded font-semibold cursor-pointer ${
                tab === 'account' ? 'bg-[#E8C15A] text-[#073B3E]' : 'text-white/90 hover:bg-white/10'
              }`}
            >
              <User size={16} />
              <span>{lang === 'mr' ? 'माझे खाते व पासवर्ड' : lang === 'hi' ? 'मेरा खाता व पासवर्ड' : 'My Account & Password'}</span>
            </button>
          </nav>
        </div>

        <div className="pt-4 border-t border-white/15 space-y-2">
          <div className="text-xs px-2">
            <div className="font-bold truncate">{currentUser?.name}</div>
            <div className="text-white/70 font-mono">{currentUser?.department_id || '-'} · field_worker</div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded border border-white/25 text-xs font-semibold hover:bg-white/10 cursor-pointer"
          >
            <LogOut size={14} />
            <span>{lang === 'mr' ? 'लॉग आउट' : lang === 'hi' ? 'साइन आउट' : 'Sign out'}</span>
          </button>
        </div>
      </aside>

      {/* Full-width Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-[#DCE3E3] px-6 flex items-center justify-between">
          <div>
            <div className="text-xs text-[#556466]">Welcome, {currentUser?.name}</div>
            <h1 className="text-lg font-bold text-[#073B3E]">{tab === 'queue' ? title : 'My Account & Password'}</h1>
          </div>
          {tab === 'queue' && (
            <button
              type="button"
              onClick={loadAssignments}
              className="h-9 px-3 rounded bg-[#F4C542] text-[#073B3E] text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <RefreshCw size={14} />
              <span>{lang === 'mr' ? 'रिफ्रेश' : lang === 'hi' ? 'रिफ्रेश' : 'Refresh'}</span>
            </button>
          )}
        </header>

        <main className="flex-1 p-6 space-y-4 w-full">
          {notice && (
            <div className="p-3 rounded bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold flex items-center gap-2">
              <CheckCircle2 size={16} />
              <span>{notice}</span>
            </div>
          )}
          {error && (
            <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-900 text-xs font-semibold flex items-center gap-2">
              <AlertTriangle size={16} />
              <span>{error}</span>
            </div>
          )}

          {tab === 'queue' ? (
            <div className="bg-white border border-[#DCE3E3] rounded-lg overflow-hidden w-full">
              <div className="px-4 py-3 border-b border-[#DCE3E3]">
                <h2 className="text-sm font-bold text-[#073B3E]">
                  {lang === 'mr' ? 'अधिकाऱ्यांनी नेमलेल्या तक्रारी (फोटो पुरावा)' : lang === 'hi' ? 'अधिकारी द्वारा आवंटित शिकायतें (फ़ोटो प्रमाण)' : 'Officer-Assigned Complaints (Photo Evidence Queue)'}
                </h2>
              </div>
              {loading ? (
                <div className="p-8 text-center text-sm text-[#556466]">Loading assignments...</div>
              ) : requests.length === 0 ? (
                <div className="p-8 text-center text-sm text-[#556466]">
                  No complaints assigned by your officer yet.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[#F8FAFA] border-b border-[#DCE3E3] text-[#073B3E] uppercase tracking-wider">
                      <tr>
                        <th className="px-4 py-3">Case ID</th>
                        <th className="px-4 py-3">Instruction</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3">Photo Check</th>
                        <th className="px-4 py-3">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EEF2F2]">
                      {requests.map((r) => (
                        <tr key={r.id}>
                          <td className="px-4 py-3 font-mono font-bold text-[#073B3E]">{r.grievance_id}</td>
                          <td className="px-4 py-3 text-[#334144]">{r.instruction}</td>
                          <td className="px-4 py-3">
                            <span
                              className={`px-2 py-0.5 rounded font-bold ${
                                r.status === 'REJECTED'
                                  ? 'bg-rose-100 text-rose-800'
                                  : r.status === 'VERIFIED' || r.status === 'UPLOADED'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : 'bg-[#EEF2F2] text-[#073B3E]'
                              }`}
                            >
                              {r.status}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <div
                              className={`font-bold ${
                                r.verdict === 'MATCHED'
                                  ? 'text-emerald-700'
                                  : r.verdict === 'SUSPICIOUS'
                                  ? 'text-rose-700'
                                  : r.verdict === 'UNCERTAIN'
                                  ? 'text-amber-700'
                                  : 'text-[#556466]'
                              }`}
                            >
                              {r.verdict || '-'}
                            </div>
                            {r.status === 'REJECTED' && Array.isArray(r.reasons) && r.reasons.length > 0 && (
                              <div className="text-[11px] text-rose-700 mt-0.5 max-w-xs">
                                {r.reasons.join('; ')}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <label className="inline-flex items-center gap-1.5 h-8 px-3 rounded bg-[#073B3E] hover:bg-[#0A4D51] text-white font-semibold cursor-pointer">
                              <UploadCloud size={14} />
                              <span>{uploadingId === r.id ? 'Uploading...' : 'Upload Photo'}</span>
                              <input
                                type="file"
                                accept="image/*"
                                className="hidden"
                                disabled={uploadingId === r.id}
                                onChange={(e) => {
                                  const f = e.target.files?.[0];
                                  e.target.value = '';
                                  handlePhotoUpload(r, f);
                                }}
                              />
                            </label>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 w-full">
              <form onSubmit={handleSaveProfile} className="bg-white border border-[#DCE3E3] rounded-lg p-5 space-y-3 text-xs">
                <h2 className="text-sm font-bold text-[#073B3E] flex items-center gap-2"><User size={16} /> Edit Profile</h2>
                <div className="grid grid-cols-2 gap-3 text-[#556466]">
                  <div><span className="font-bold">Username:</span> <span className="font-mono">{currentUser?.username}</span></div>
                  <div><span className="font-bold">Department:</span> <span className="font-mono">{currentUser?.department_id}</span></div>
                </div>
                <div>
                  <label className="block font-bold text-[#073B3E] mb-1">Full Name</label>
                  <input value={profileName} onChange={(e) => setProfileName(e.target.value)} className="w-full h-10 px-3 border border-[#DCE3E3] rounded text-sm" required />
                </div>
                <div>
                  <label className="block font-bold text-[#073B3E] mb-1">Phone</label>
                  <input value={profilePhone} onChange={(e) => setProfilePhone(e.target.value)} className="w-full h-10 px-3 border border-[#DCE3E3] rounded text-sm" />
                </div>
                <button type="submit" disabled={saving} className="h-10 px-4 rounded bg-[#073B3E] text-white font-bold cursor-pointer">
                  Save Profile
                </button>
              </form>

              <form onSubmit={handleChangePassword} className="bg-white border border-[#DCE3E3] rounded-lg p-5 space-y-3 text-xs">
                <h2 className="text-sm font-bold text-[#073B3E] flex items-center gap-2"><KeyRound size={16} /> Change Password</h2>
                <div>
                  <label className="block font-bold text-[#073B3E] mb-1">Current Password</label>
                  <input type={showPw ? 'text' : 'password'} value={curPw} onChange={(e) => setCurPw(e.target.value)} className="w-full h-10 px-3 border border-[#DCE3E3] rounded text-sm" required />
                </div>
                <div>
                  <label className="block font-bold text-[#073B3E] mb-1">New Password (min 6 chars)</label>
                  <input type={showPw ? 'text' : 'password'} value={newPw} onChange={(e) => setNewPw(e.target.value)} className="w-full h-10 px-3 border border-[#DCE3E3] rounded text-sm" minLength={6} required />
                </div>
                <div>
                  <label className="block font-bold text-[#073B3E] mb-1">Confirm New Password</label>
                  <input type={showPw ? 'text' : 'password'} value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} className="w-full h-10 px-3 border border-[#DCE3E3] rounded text-sm" minLength={6} required />
                </div>
                <div className="flex items-center justify-between pt-1">
                  <button type="button" onClick={() => setShowPw((v) => !v)} className="inline-flex items-center gap-1 text-[#073B3E] font-semibold cursor-pointer">
                    {showPw ? <EyeOff size={14} /> : <Eye size={14} />}
                    <span>{showPw ? 'Hide passwords' : 'Show passwords'}</span>
                  </button>
                  <button type="submit" disabled={saving} className="h-10 px-4 rounded bg-[#073B3E] text-white font-bold cursor-pointer">
                    Update Password
                  </button>
                </div>
              </form>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
