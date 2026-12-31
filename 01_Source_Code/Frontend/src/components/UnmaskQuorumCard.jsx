import React, { useEffect, useState } from 'react';
import { Lock, ShieldAlert, CheckCircle2 } from 'lucide-react';
import { fetchUnmaskQuorum, submitUnmaskVote } from '../api';

const LEGAL_BASES = [
  ['VIGILANCE_INQUIRY', 'Formal Vigilance / Anti-Corruption Inquiry'],
  ['COURT_ORDER', 'Judicial / Magistrate / Court Order'],
  ['POLICE_FIR', 'Police Investigation / FIR Verification'],
  ['MALICIOUS_FALSE_CLAIM_PROBE', 'Verified False / Defamatory Accusation Probe'],
];

export default function UnmaskQuorumCard({ grievanceId, isProtected, currentUser = null, onUnmasked = null }) {
  const isEligibleRole = !currentUser
    ? true
    : currentUser.role === 'admin' ||
      currentUser.role === 'senior' ||
      (currentUser.role === 'supervisor' && !currentUser.department_id);

  const [quorum, setQuorum] = useState(null);
  const [forbidden, setForbidden] = useState(false);
  const [legalBasis, setLegalBasis] = useState('VIGILANCE_INQUIRY');
  const [caseRef, setCaseRef] = useState('');
  const [justification, setJustification] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const loadQuorum = async () => {
    if (!grievanceId || !isProtected || !isEligibleRole) return;
    setErr('');
    try {
      const res = await fetchUnmaskQuorum(grievanceId);
      setQuorum(res);
      setForbidden(false);
    } catch (e) {
      if (/403|only all-department/i.test(String(e?.message || ''))) {
        setForbidden(true);
      }
    }
  };

  useEffect(() => {
    setQuorum(null);
    setForbidden(false);
    loadQuorum();
  }, [grievanceId, isProtected]);

  if (!isProtected || !isEligibleRole || forbidden) return null;

  if (!quorum) {
    return (
      <div className="p-4 border border-[#E8B4B4] rounded bg-[#FFF8F8] text-xs text-[#7F1D1D]">
        <div className="font-bold flex items-center gap-2">
          <Lock className="w-4 h-4" />
          <span>Whistleblower Identity Reveal (Legal Majority Quorum)</span>
        </div>
        <p className="mt-1 text-[#556466]">{err || 'Loading quorum status...'}</p>
      </div>
    );
  }

  const handleVote = async (vote) => {
    setErr('');
    if (caseRef.trim().length < 4) {
      setErr('Mandatory Case / Order Reference (min 4 characters) is required.');
      return;
    }
    if (justification.trim().length < 15) {
      setErr('Mandatory legal justification (min 15 characters) is required.');
      return;
    }
    setBusy(true);
    try {
      const res = await submitUnmaskVote(grievanceId, {
        vote,
        legal_basis: legalBasis,
        case_reference: caseRef.trim(),
        justification: justification.trim(),
      });
      setQuorum(res);
      setCaseRef('');
      setJustification('');
      if (res?.unmasked && onUnmasked) onUnmasked(res);
    } catch (e) {
      setErr(e?.message || 'Unable to record vote.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-4 border border-[#E8B4B4] rounded bg-[#FFF8F8] space-y-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-bold text-sm text-[#7F1D1D]">
          <Lock className="w-4 h-4" />
          <span>Whistleblower Identity Reveal (Legal Majority Quorum)</span>
        </div>
        <span className={`px-2 py-0.5 rounded font-bold text-[11px] ${
          quorum.unmasked ? 'bg-[#DCFCE7] text-[#166534]' : 'bg-[#FEF3C7] text-[#92400E]'
        }`}>
          {quorum.approve_count} / {quorum.required_majority} Majority Votes ({quorum.eligible_voters} Eligible)
        </span>
      </div>

      <p className="text-[#4A5B5E]">
        Requires a strict majority (&gt;50%) of All-Department Supervisors, Senior Officers, and Admin with mandatory statutory justification.
      </p>

      {quorum.unmasked && (
        <div className="p-3 rounded bg-[#F0FDF4] border border-[#BBF7D0] space-y-1 text-[#166534]">
          <div className="font-bold flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            <span>Majority Quorum Reached — Identity Unmasked for Inquiry</span>
          </div>
          <div><strong>Name:</strong> {quorum.revealed_citizen_name || '—'}</div>
          <div><strong>Contact:</strong> <span className="font-mono">{quorum.revealed_citizen_contact || '—'}</span></div>
          {quorum.revealed_citizen_email && <div><strong>Email:</strong> {quorum.revealed_citizen_email}</div>}
        </div>
      )}

      {!quorum.has_voted && !quorum.unmasked && (
        <div className="space-y-2 pt-1">
          <div>
            <label className="block font-bold text-[#073B3E] mb-1">Mandatory Legal Basis *</label>
            <select
              value={legalBasis}
              onChange={(e) => setLegalBasis(e.target.value)}
              className="w-full h-9 px-2.5 border border-[#CBD5D7] rounded bg-white text-xs"
            >
              {LEGAL_BASES.map(([val, lbl]) => (
                <option key={val} value={val}>{lbl}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-bold text-[#073B3E] mb-1">Mandatory Case / Court / FIR Reference *</label>
            <input
              type="text"
              value={caseRef}
              onChange={(e) => setCaseRef(e.target.value)}
              placeholder="e.g., VIG-2026-041 or FIR-112/2026"
              className="w-full h-9 px-2.5 border border-[#CBD5D7] rounded bg-white text-xs"
            />
          </div>
          <div>
            <label className="block font-bold text-[#073B3E] mb-1">Mandatory Legal Justification (min 15 chars) *</label>
            <textarea
              rows={2}
              value={justification}
              onChange={(e) => setJustification(e.target.value)}
              placeholder="Explain why whistleblower identity is legally required for this inquiry..."
              className="w-full p-2 border border-[#CBD5D7] rounded bg-white text-xs"
            />
          </div>
          {err && (
            <div className="p-2 rounded bg-[#FEE2E2] text-[#991B1B] font-semibold flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4 flex-shrink-0" />
              <span>{err}</span>
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => handleVote('APPROVE')}
              className="h-8 px-3 rounded bg-[#991B1B] hover:bg-[#7F1D1D] text-white font-bold cursor-pointer disabled:opacity-50"
            >
              {busy ? 'Recording...' : 'Vote to Reveal Identity'}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleVote('REJECT')}
              className="h-8 px-3 rounded border border-[#CBD5D7] bg-white text-[#073B3E] font-bold cursor-pointer disabled:opacity-50"
            >
              Keep Protected (Reject)
            </button>
          </div>
        </div>
      )}

      {Array.isArray(quorum.votes) && quorum.votes.length > 0 && (
        <div className="space-y-1.5 pt-2 border-t border-[#E8B4B4]">
          <div className="font-bold text-[#7F1D1D]">Recorded Quorum Votes ({quorum.votes.length})</div>
          {quorum.votes.map((v) => (
            <div key={v.id} className="p-2 rounded bg-white border border-[#E6ECEC] space-y-0.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-[#073B3E]">
                  {v.voter_name} ({v.voter_role})
                </span>
                <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                  v.vote === 'APPROVE' ? 'bg-[#FEE2E2] text-[#991B1B]' : 'bg-slate-100 text-slate-700'
                }`}>
                  {v.vote}
                </span>
              </div>
              <div className="text-[11px] text-[#4A5B5E]">
                <strong>{v.legal_basis_label}</strong> · Ref: <span className="font-mono">{v.case_reference}</span>
              </div>
              <div className="text-[11px] text-[#556466]">{v.justification}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
