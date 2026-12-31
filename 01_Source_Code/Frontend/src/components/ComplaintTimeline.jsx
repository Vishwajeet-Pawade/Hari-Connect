import React, { useState, useEffect } from 'react';
import { 
  CheckCircle2, Clock, AlertTriangle, ArrowRight, ShieldCheck, 
  UserCheck, Building2, FileText, Plus, RefreshCw, Eye, MessageSquare, AlertCircle
} from 'lucide-react';
import { fetchComplaintTimeline, addTimelineMilestone } from '../api';
import { useUi } from '../context/UiContext';

const PROGRESS_STAGES = [
  { key: 'filed', label: 'Filed' },
  { key: 'triaged', label: 'Triaged' },
  { key: 'assigned', label: 'Assigned' },
  { key: 'work_done', label: 'Work Done' },
  { key: 'confirmed', label: 'Confirmed' },
];

function computeStageIndex(timeline = [], currentStatus = '') {
  if (!Array.isArray(timeline) || timeline.length === 0) {
    const cs = (currentStatus || '').toLowerCase();
    if (cs === 'resolved' || cs === 'closed') return 4;
    if (cs.includes('awaiting') || cs === 'proposed resolved' || cs === 'auto_resolved') return 3;
    if (cs === 'assigned' || cs === 'in progress') return 2;
    return 0;
  }

  const latestStatus = (currentStatus || timeline[timeline.length - 1]?.new_status || '').toLowerCase();
  let stageIdx = 0;

  for (const ev of timeline) {
    const st = (ev?.new_status || '').toLowerCase();
    const name = (ev?.stage_name || '').toLowerCase();
    if (name.includes('triage') || name.includes('review') || st.includes('review')) {
      stageIdx = Math.max(stageIdx, 1);
    }
    if (
      st === 'assigned' ||
      st === 'in progress' ||
      name.includes('allocat') ||
      name.includes('inspection') ||
      name.includes('work order') ||
      name.includes('repair')
    ) {
      stageIdx = Math.max(stageIdx, 2);
    }
    if (
      st.includes('awaiting') ||
      st === 'proposed resolved' ||
      st === 'auto_resolved' ||
      name.includes('resolution proposed')
    ) {
      stageIdx = Math.max(stageIdx, 3);
    }
    if (st === 'resolved' || st === 'closed') {
      stageIdx = 4;
    }
  }

  if (latestStatus === 'resolved' || latestStatus === 'closed') return 4;
  if (latestStatus.includes('awaiting') || latestStatus === 'proposed resolved' || latestStatus === 'auto_resolved') {
    return Math.max(stageIdx, 3);
  }
  if (latestStatus.includes('dispute') || latestStatus.includes('reopen')) {
    return 2;
  }
  if (timeline.length >= 2 && stageIdx < 1) {
    return 1;
  }
  return stageIdx;
}

export default function ComplaintTimeline({ grievanceId, role = 'citizen', variant = 'citizen', currentStatus = '', onMilestoneAdded }) {
  const isOfficerVariant = variant === 'officer';
  const { lang, notify } = useUi();
  const ct = lang === 'mr' ? {
    aiGov: 'AI प्रशासन',
    deptOff: 'विभाग अधिकारी',
    citizen: 'नागरिक',
    loading: 'तक्रार प्रगती टप्पे लोड होत आहेत...',
    title: 'तक्रार प्रगती इतिहास',
    logBtn: 'टप्पा नोंदवा',
    cancelBtn: 'रद्द करा',
    stages: ['नोंदवले', 'वर्गीकृत', 'नेमलेले', 'काम पूर्ण', 'निश्चित पूर्ण'],
    recAction: 'विभाग कार्यवाही नोंदवा',
    stageTitle: 'टप्पा शीर्षक',
    updStatus: 'स्थिती अद्ययावत करा',
    descLabel: 'कारवाईचे वर्णन *',
    remLabel: 'शेरा (ऐच्छिक)',
    visibleCitizen: 'नागरिक ट्रॅकिंग पोर्टलवर दिसावे',
    commitBtn: 'नोंद जतन करा',
  } : lang === 'hi' ? {
    aiGov: 'AI प्रशासन',
    deptOff: 'विभाग अधिकारी',
    citizen: 'नागरिक',
    loading: 'शिकायत प्रगति चरण लोड हो रहे हैं...',
    title: 'शिकायत समयरेखा',
    logBtn: 'चरण जोड़ें',
    cancelBtn: 'रद्द करें',
    stages: ['दर्ज', 'समीक्षित', 'आवंटित', 'कार्य पूर्ण', 'पुष्ट पूर्ण'],
    recAction: 'विभागीय कार्रवाई दर्ज करें',
    stageTitle: 'चरण शीर्षक',
    updStatus: 'स्थिति अपडेट करें',
    descLabel: 'आधिकारिक कार्रवाई विवरण *',
    remLabel: 'टिप्पणी (वैकल्पिक)',
    visibleCitizen: 'नागरिक ट्रैकिंग पोर्टल पर दिखाएं',
    commitBtn: 'चरण सहेजें',
  } : {
    aiGov: 'AI Governance',
    deptOff: 'Department Officer',
    citizen: 'Citizen',
    loading: 'Loading complaint lifecycle milestones...',
    title: 'Complaint Timeline',
    logBtn: 'Log Milestone',
    cancelBtn: 'Cancel Entry',
    stages: ['Filed', 'Triaged', 'Assigned', 'Work Done', 'Confirmed'],
    recAction: 'Record Departmental Action',
    stageTitle: 'Stage Title',
    updStatus: 'Update Status To',
    descLabel: 'Official Action Description *',
    remLabel: 'Internal / Public Remarks',
    visibleCitizen: 'Visible to citizen tracking portal',
    commitBtn: 'Commit Milestone',
  };
  const [timeline, setTimeline] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Officer add-event form
  const [showAddForm, setShowAddForm] = useState(false);
  const [stageName, setStageName] = useState('Field Inspection');
  const [newStatus, setNewStatus] = useState('In Progress');
  const [description, setDescription] = useState('');
  const [remarks, setRemarks] = useState('');
  const [isPublic, setIsPublic] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const loadTimeline = async () => {
    if (!grievanceId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchComplaintTimeline(grievanceId, role);
      setTimeline(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Error loading timeline:', err);
      setError('Unable to load lifecycle timeline history.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTimeline();
  }, [grievanceId, role]);

  const handleAddMilestone = async (e) => {
    e.preventDefault();
    if (!description.trim()) return;
    setSubmitting(true);
    try {
      const payload = {
        stage_name: stageName,
        new_status: newStatus,
        description: description.trim(),
        remarks: remarks.trim() || undefined,
        updated_by: role === 'officer' ? 'Duty Officer' : 'Citizen',
        updated_by_role: role.toUpperCase(),
        is_public: isPublic
      };
      await addTimelineMilestone(grievanceId, payload);
      setDescription('');
      setRemarks('');
      setShowAddForm(false);
      await loadTimeline();
      notify({ type: 'success', message: 'Timeline milestone recorded.' });
      if (onMilestoneAdded) onMilestoneAdded();
    } catch (err) {
      notify({ type: 'error', message: `Error logging milestone: ${err.message}` });
    } finally {
      setSubmitting(false);
    }
  };

  const getStatusBadgeColor = (status) => {
    const s = (status || '').toLowerCase();
    if (s.includes('resolved') || s.includes('closed')) return 'bg-emerald-100 text-emerald-900 border-emerald-300';
    if (s.includes('reopen') || s.includes('dispute')) return 'bg-rose-100 text-rose-900 border-rose-300';
    if (s.includes('progress') || s.includes('investigation')) return 'bg-blue-100 text-blue-900 border-blue-300';
    if (s.includes('assign')) return 'bg-indigo-100 text-indigo-900 border-indigo-300';
    return 'bg-amber-100 text-amber-900 border-amber-300';
  };

  const getRoleBadge = (r) => {
    const roleKey = (r || '').toUpperCase();
    if (roleKey === 'AI_SYSTEM') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-900 border border-amber-200">
          <ShieldCheck size={11} className="text-amber-700" />
          <span>{ct.aiGov}</span>
        </span>
      );
    }
    if (roleKey === 'HUMAN_OFFICER' || roleKey === 'OFFICER') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-50 text-blue-900 border border-blue-200">
          <Building2 size={11} className="text-blue-700" />
          <span>{ct.deptOff}</span>
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-900 border border-emerald-200">
        <UserCheck size={11} className="text-emerald-700" />
        <span>{ct.citizen}</span>
      </span>
    );
  };

  if (loading) {
    return (
      <div className="py-8 flex items-center justify-center space-x-2 text-slate-600 text-sm">
        <RefreshCw className="w-4 h-4 animate-spin text-blue-700" />
        <span>{ct.loading}</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs flex items-center space-x-2">
        <AlertTriangle className="w-4 h-4 flex-shrink-0" />
        <span>{error}</span>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200">
        <div className="flex items-center gap-2">
          <Clock className={`w-4 h-4 ${isOfficerVariant ? 'text-blue-700' : 'text-blue-900'}`} />
          <h4 className="text-sm font-bold text-slate-900 uppercase tracking-wider">
            {ct.title}
          </h4>
          <span className={`text-xs px-2 py-0.5 rounded font-bold font-mono ${isOfficerVariant ? 'bg-slate-100 text-slate-800 border border-slate-300' : 'bg-slate-200 text-slate-800'}`}>
            {timeline.length}
          </span>
        </div>
        
        {role === 'officer' && (
          <button
            type="button"
            onClick={() => setShowAddForm(!showAddForm)}
            className={`min-h-[44px] flex items-center space-x-1.5 px-3.5 py-2 text-white text-xs font-semibold transition cursor-pointer ${
              isOfficerVariant ? 'bg-slate-900 hover:bg-slate-800 rounded-md' : 'bg-blue-900 hover:bg-blue-800 rounded-xl shadow-xs'
            }`}
          >
            <Plus className="w-4 h-4" />
            <span>{showAddForm ? ct.cancelBtn : ct.logBtn}</span>
          </button>
        )}
      </div>

      {/* 5-Stage Horizontal Progress Stepper */}
      {(() => {
        const activeIdx = computeStageIndex(timeline, currentStatus);
        const isConfirmed = activeIdx === 4;
        const plainLabels = ct.stages;
        return (
          <div className={`bg-slate-50 border border-slate-200 px-2.5 sm:px-4 py-3.5 ${isOfficerVariant ? 'rounded-md' : 'rounded-xl'}`}>
            <div className="flex items-center justify-between">
              {PROGRESS_STAGES.map((stage, idx) => {
                const done = isConfirmed ? true : idx < activeIdx;
                const current = !isConfirmed && idx === activeIdx;
                return (
                  <React.Fragment key={stage.key}>
                    <div className="flex flex-col items-center text-center min-w-[52px] sm:min-w-[74px] flex-shrink-0">
                      <div
                        className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold border-2 transition ${
                          done
                            ? 'bg-emerald-600 border-emerald-600 text-white'
                            : current
                              ? 'bg-blue-800 border-blue-800 text-white ring-4 ring-blue-100'
                              : 'bg-white border-slate-300 text-slate-500'
                        }`}
                      >
                        {done ? <CheckCircle2 size={14} /> : idx + 1}
                      </div>
                      <span
                        className={`mt-1.5 text-xs leading-tight ${
                          done
                            ? 'font-bold text-emerald-900'
                            : current
                              ? 'font-bold text-blue-900'
                              : 'font-medium text-slate-600'
                        }`}
                      >
                        {plainLabels[idx] || stage.label}
                      </span>
                    </div>
                    {idx < PROGRESS_STAGES.length - 1 && (
                      <div
                        className={`h-0.5 flex-1 mx-0.5 sm:mx-1.5 -mt-5 rounded ${
                          idx < activeIdx ? 'bg-emerald-500' : 'bg-slate-300'
                        }`}
                      />
                    )}
                  </React.Fragment>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* Officer Manual Add Milestone Form */}
      {role === 'officer' && showAddForm && (
        <form onSubmit={handleAddMilestone} className="p-4 bg-slate-50 rounded-xl border border-slate-300 space-y-3 text-xs">
          <div className="font-bold text-slate-900 flex items-center gap-1.5">
            <FileText size={14} className="text-blue-800" />
            <span>{ct.recAction}</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-bold text-slate-700 mb-1">{ct.stageTitle}</label>
              <select
                value={stageName}
                onChange={(e) => setStageName(e.target.value)}
                className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white outline-none focus:ring-1 focus:ring-blue-600 font-semibold"
              >
                <option value="Field Inspection">Field Inspection / जागेची पाहणी</option>
                <option value="Work Order Issued">Work Order Issued / कामाचा आदेश</option>
                <option value="Repair In Progress">Repair In Progress / दुरुस्ती सुरू</option>
                <option value="Department Inter-coordination">Inter-Departmental Referral</option>
                <option value="Resolution Proposed">Resolution Proposed / निवारण प्रस्तावित</option>
                <option value="Administrative Review">Administrative Review</option>
              </select>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">{ct.updStatus}</label>
              <select
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value)}
                className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white outline-none focus:ring-1 focus:ring-blue-600 font-semibold"
              >
                <option value="In Progress">In Progress</option>
                <option value="Assigned">Assigned</option>
                <option value="Under Review">Under Review</option>
                <option value="Resolved">Resolved</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">{ct.descLabel}</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="..."
              className="w-full p-2.5 border border-slate-300 rounded-lg bg-white outline-none focus:ring-1 focus:ring-blue-600"
              required
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">{ct.remLabel}</label>
            <input
              type="text"
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder="..."
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white outline-none focus:ring-1 focus:ring-blue-600"
            />
          </div>
          <div className="flex items-center justify-between pt-1">
            <label className="flex items-center space-x-2 text-slate-700 font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={isPublic}
                onChange={(e) => setIsPublic(e.target.checked)}
                className="rounded text-blue-600"
              />
              <span>{ct.visibleCitizen}</span>
            </label>
            <button
              type="submit"
              disabled={submitting || !description.trim()}
              className="px-4 py-2 bg-blue-900 hover:bg-blue-800 text-white rounded-lg font-bold transition disabled:bg-slate-300 cursor-pointer shadow-xs"
            >
              {submitting ? '...' : ct.commitBtn}
            </button>
          </div>
        </form>
      )}

      {/* Timeline Steps View */}
      {timeline.length === 0 ? (
        <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-center text-xs text-slate-500">
          {ct.loading.replace('...', '')}
        </div>
      ) : (
        <div className="relative pl-6 sm:pl-8 space-y-6 before:absolute before:left-3 sm:before:left-4 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-300">
          {timeline.map((event, idx) => {
            const isLast = idx === timeline.length - 1;
            const isResolved = (event.new_status || '').toLowerCase() === 'resolved';
            const isDispute = (event.new_status || '').toLowerCase().includes('dispute') || (event.new_status || '').toLowerCase().includes('reopen');

            let dotColor = 'bg-blue-700 ring-blue-100';
            if (isResolved) dotColor = 'bg-emerald-600 ring-emerald-100';
            else if (isDispute) dotColor = 'bg-rose-600 ring-rose-100';
            else if (idx === 0) dotColor = 'bg-slate-800 ring-slate-100';

            return (
              <div key={event.id || idx} className="relative group">
                {/* Connecting Dot */}
                <div className={`absolute -left-6 sm:-left-8 top-1 w-5 h-5 rounded-full border-2 border-white ring-4 flex items-center justify-center text-white ${dotColor} shadow-xs`}>
                  {isResolved ? (
                    <CheckCircle2 size={12} className="stroke-[3]" />
                  ) : isDispute ? (
                    <AlertCircle size={12} className="stroke-[3]" />
                  ) : (
                    <div className="w-1.5 h-1.5 rounded-full bg-white" />
                  )}
                </div>

                {/* Event Card */}
                <div className={`p-3.5 border transition-all ${isOfficerVariant ? 'rounded-md' : 'rounded-xl'} ${
                  isLast 
                    ? (isOfficerVariant ? 'bg-white border-blue-300 shadow-2xs ring-1 ring-blue-100' : 'bg-white border-blue-300 shadow-md ring-1 ring-blue-100')
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}>
                  <div className="flex flex-wrap items-center justify-between gap-1.5 mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900 text-xs sm:text-sm">
                        {event.stage_name}
                      </span>
                      {getRoleBadge(event.updated_by_role)}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${getStatusBadgeColor(event.new_status)}`}>
                        {event.new_status}
                      </span>
                      <span className="text-[10px] text-slate-500 font-mono">
                        {event.timestamp}
                      </span>
                    </div>
                  </div>

                  {/* Description */}
                  {event.description && (
                    <p className="text-xs text-slate-700 leading-relaxed font-medium mb-1.5">
                      {event.description}
                    </p>
                  )}

                  {/* Remarks / Notes */}
                  {event.remarks && (
                    <div className="mt-2 text-[11px] bg-slate-50 p-2 rounded-lg border border-slate-200 text-slate-600 flex items-start gap-1.5">
                      <MessageSquare size={13} className="text-slate-400 mt-0.5 flex-shrink-0" />
                      <span className="italic">{event.remarks}</span>
                    </div>
                  )}

                  {/* Supporting / After-Fix Photo */}
                  {event.supporting_photo_url && (
                    <div className="mt-2.5 space-y-1">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-800">
                        After-Fix / Supporting Photo
                      </div>
                      <img
                        src={event.supporting_photo_url}
                        alt="After-fix supporting evidence"
                        className="max-h-56 rounded-lg border border-slate-200 object-contain bg-slate-50"
                      />
                    </div>
                  )}

                  {/* Officer meta info */}
                  <div className="mt-2 pt-1.5 border-t border-slate-100 flex items-center justify-between text-[10px] text-slate-500">
                    <span>Recorded by: <strong className="text-slate-700">{event.updated_by || 'System'}</strong></span>
                    {event.department_id && (
                      <span>Dept: <strong className="text-slate-700">{event.department_id}</strong></span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
