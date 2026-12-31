import React, { useEffect, useState } from 'react';
import { RefreshCw, Upload, CheckCircle2, AlertTriangle, ShieldCheck, Eye } from 'lucide-react';
import { useUi } from '../context/UiContext';
import {
  fetchPolicyVersions,
  fetchDepartments,
  activatePolicyVersion,
  activatePolicyFiles,
  previewPolicyImpact,
  previewPolicyFiles,
} from '../api';

const COPY = {
  en: {
    title: 'Policy Versions & Live Rules',
    subtitle: 'Activate V1/V2/V3/V4 policy snapshots at runtime with zero restart and all-or-nothing validation.',
    activeLabel: 'Active Version',
    presetsTitle: 'Activate Built-in Snapshot',
    activating: 'Activating...',
    uploadTitle: 'Activate Uploaded 4-CSV Snapshot (Test / Custom)',
    verNameLbl: 'Version Label',
    deptFileLbl: 'department_directory.csv',
    catFileLbl: 'grievance_category_master.csv',
    lrFileLbl: 'local_rules.csv',
    fieldsFileLbl: 'fields.csv',
    uploadBtn: 'Validate & Activate Uploaded Files',
    historyTitle: 'Version Activation Log',
    verCol: 'Version',
    statusCol: 'Status',
    atCol: 'Timestamp',
    byCol: 'By',
    countsCol: 'Counts (Dept / Cat / Rules / Fields)',
    reevalCol: 'Open Cases Re-evaluated',
    errHeader: 'Policy Validation Rejected (Previous Version Remains Active)',
    errFile: 'File',
    errRow: 'Row',
    errCause: 'Cause',
    allFilesReq: 'Please select all 4 configuration CSV files (never upload policy_cases.csv).',
    activatedMsg: (v, n) => `Activated ${v}. Re-evaluated ${n} open case(s).`,
    refresh: 'Refresh',
    previewBtn: 'Preview impact',
    previewing: 'Previewing...',
    previewTargetLbl: 'Candidate Version',
    previewDeptFilterLbl: 'Filter by Current Department',
    allDeptsOpt: 'All departments',
    previewTitle: 'Impact Preview (Read-Only Dry Run)',
    previewReadOnlyBadge: 'Read-only · No DB changes made',
    previewSummary: (ver, changed, checked) => `Candidate ${ver}: ${changed} of ${checked} open case(s) would change upon activation.`,
    previewNoChanges: 'No open cases in this filter would change under these rules.',
    colCaseId: 'Case ID',
    colDeptChange: 'Old -> New Department',
    colDueChange: 'Old -> New Due Date',
    colNewQuestions: 'New Questions',
    noneWord: 'None',
    unchangedBadge: 'Unchanged',
  },
  hi: {
    title: 'नीति संस्करण और लाइव नियम',
    subtitle: 'बिना रीस्टार्ट के V1/V2/V3/V4 नीति स्नैपशॉट सक्रिय करें (पूर्ण सत्यापन के साथ)।',
    activeLabel: 'सक्रिय संस्करण',
    presetsTitle: 'उपलब्ध नीति स्नैपशॉट सक्रिय करें',
    activating: 'सक्रिय हो रहा है...',
    uploadTitle: '4-CSV नीति फ़ाइलें अपलोड कर सक्रिय करें',
    verNameLbl: 'संस्करण नाम',
    deptFileLbl: 'department_directory.csv',
    catFileLbl: 'grievance_category_master.csv',
    lrFileLbl: 'local_rules.csv',
    fieldsFileLbl: 'fields.csv',
    uploadBtn: 'सत्यापित करें और सक्रिय करें',
    historyTitle: 'संस्करण लॉग',
    verCol: 'संस्करण',
    statusCol: 'स्थिति',
    atCol: 'समय',
    byCol: 'द्वारा',
    countsCol: 'संख्या (विभाग / श्रेणी / नियम / फ़ील्ड)',
    reevalCol: 'पुनः मूल्यांकित खुले मामले',
    errHeader: 'नीति सत्यापन अस्वीकृत (पिछला संस्करण सक्रिय बना हुआ है)',
    errFile: 'फ़ाइल',
    errRow: 'पंक्ति',
    errCause: 'कारण',
    allFilesReq: 'कृपया सभी 4 नीति CSV फ़ाइलें चुनें (policy_cases.csv न चुनें)।',
    activatedMsg: (v, n) => `${v} सक्रिय हो गया। ${n} खुले मामलों का पुनः मूल्यांकन किया गया।`,
    refresh: 'रिफ्रेश',
    previewBtn: 'प्रभाव पूर्वावलोकन',
    previewing: 'जांच हो रही है...',
    previewTargetLbl: 'प्रस्तावित संस्करण',
    previewDeptFilterLbl: 'वर्तमान विभाग के अनुसार फ़िल्टर',
    allDeptsOpt: 'सभी विभाग',
    previewTitle: 'प्रभाव पूर्वावलोकन (केवल पठनीय — डेटाबेस में कोई बदलाव नहीं)',
    previewReadOnlyBadge: 'केवल पठनीय · कोई बदलाव सहेजा नहीं गया',
    previewSummary: (ver, changed, checked) => `संस्करण ${ver}: सक्रिय करने पर ${checked} में से ${changed} खुले मामले बदलेंगे।`,
    previewNoChanges: 'इस फ़िल्टर में कोई खुला मामला नहीं बदलेगा।',
    colCaseId: 'मामला ID',
    colDeptChange: 'पुराना -> नया विभाग',
    colDueChange: 'पुरानी -> नई समय-सीमा',
    colNewQuestions: 'नए प्रश्न',
    noneWord: 'कोई नहीं',
    unchangedBadge: 'अपरिवर्तित',
  },
  mr: {
    title: 'धोरण आवृत्त्या आणि थेट नियम',
    subtitle: 'रीस्टार्टशिवाय V1/V2/V3/V4 धोरण स्नॅपशॉट त्वरित लागू करा (संपूर्ण पडताळणीसह).',
    activeLabel: 'सक्रिय आवृत्ती',
    presetsTitle: 'उपलब्ध धोरण स्नॅपशॉट सक्रिय करा',
    activating: 'सक्रिय होत आहे...',
    uploadTitle: '4-CSV धोरण फाइल्स अपलोड करून सक्रिय करा',
    verNameLbl: 'आवृत्तीचे नाव',
    deptFileLbl: 'department_directory.csv',
    catFileLbl: 'grievance_category_master.csv',
    lrFileLbl: 'local_rules.csv',
    fieldsFileLbl: 'fields.csv',
    uploadBtn: 'तपासा आणि सक्रिय करा',
    historyTitle: 'आवृत्ती नोंद तक्ता',
    verCol: 'आवृत्ती',
    statusCol: 'स्थिती',
    atCol: 'वेळ',
    byCol: 'द्वारे',
    countsCol: 'संख्या (विभाग / प्रवर्ग / नियम / फील्ड्स)',
    reevalCol: 'पुन्हा तपासलेली खुली प्रकरणे',
    errHeader: 'धोरण पडताळणी नाकारली (मागील आवृत्ती सक्रिय आहे)',
    errFile: 'फाइल',
    errRow: 'ओळ',
    errCause: 'कारण',
    allFilesReq: 'कृपया चारही धोरण CSV फाइल्स निवडा (policy_cases.csv अपलोड करू नका).',
    activatedMsg: (v, n) => `${v} सक्रिय झाले. ${n} खुली प्रकरणे पुन्हा तपासली.`,
    refresh: 'रीफ्रेश',
    previewBtn: 'प्रभाव पूर्वावलोकन',
    previewing: 'तपासणी सुरू आहे...',
    previewTargetLbl: 'प्रस्तावित आवृत्ती',
    previewDeptFilterLbl: 'सध्याच्या विभागानुसार गाळा',
    allDeptsOpt: 'सर्व विभाग',
    previewTitle: 'प्रभाव पूर्वावलोकन (फक्त वाचनासाठी — कोणताही बदल जतन केलेला नाही)',
    previewReadOnlyBadge: 'फक्त वाचनासाठी · डेटाबेसमध्ये बदल नाही',
    previewSummary: (ver, changed, checked) => `आवृत्ती ${ver}: लागू केल्यास ${checked} पैकी ${changed} खुली प्रकरणे बदलतील.`,
    previewNoChanges: 'या गाळणीत कोणतेही खुले प्रकरण बदलणार नाही.',
    colCaseId: 'प्रकरण क्रमांक',
    colDeptChange: 'जुना -> नवीन विभाग',
    colDueChange: 'जुनी -> नवीन मुदत',
    colNewQuestions: 'नवीन प्रश्न',
    noneWord: 'काहीही नाही',
    unchangedBadge: 'बदल नाही',
  },
};

export default function PolicyManagerPanel({ onActivated }) {
  const { lang, notify } = useUi();
  const c = COPY[lang] || COPY.en;

  const [data, setData] = useState({ active_version: 'V1', available_presets: ['V1'], versions: [] });
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyVersion, setBusyVersion] = useState('');
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewTargetVer, setPreviewTargetVer] = useState('');
  const [filterDept, setFilterDept] = useState('ALL');
  const [previewSource, setPreviewSource] = useState(null); // 'preset' | 'upload'
  const [previewResult, setPreviewResult] = useState(null);
  const [validationErr, setValidationErr] = useState(null);
  const [verLabel, setVerLabel] = useState('V3-TEST');
  const [files, setFiles] = useState({
    departmentDirectory: null,
    grievanceCategoryMaster: null,
    localRules: null,
    fields: null,
  });

  const load = async () => {
    setLoading(true);
    try {
      const [res, deptsRes] = await Promise.all([
        fetchPolicyVersions(),
        fetchDepartments().catch(() => []),
      ]);
      const policyData = res || { active_version: 'V1', available_presets: ['V1'], versions: [] };
      setData(policyData);
      setDepartments(Array.isArray(deptsRes) ? deptsRes : []);
      const presets = policyData.available_presets || ['V1'];
      setPreviewTargetVer((prev) => (prev && presets.includes(prev) ? prev : (presets.find((v) => v !== policyData.active_version) || presets[0] || 'V1')));
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to load policy versions.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleActivatePreset = async (ver) => {
    setValidationErr(null);
    setBusyVersion(ver);
    try {
      const res = await activatePolicyVersion(ver);
      notify({ type: 'success', message: c.activatedMsg(res.version_name, res.reevaluated_open_cases || 0) });
      setPreviewResult(null);
      await load();
      if (onActivated) await onActivated();
    } catch (err) {
      setValidationErr(err?.policyError || { file: 'policy', row: '-', cause: err?.message || 'Validation failed' });
      await load();
    } finally {
      setBusyVersion('');
    }
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    setValidationErr(null);
    if (!files.departmentDirectory || !files.grievanceCategoryMaster || !files.localRules || !files.fields) {
      setValidationErr({ file: 'upload', row: '-', cause: c.allFilesReq });
      return;
    }
    setBusyVersion('UPLOAD');
    try {
      const res = await activatePolicyFiles({
        versionName: verLabel.trim() || 'CUSTOM',
        ...files,
      });
      notify({ type: 'success', message: c.activatedMsg(res.version_name, res.reevaluated_open_cases || 0) });
      setPreviewResult(null);
      await load();
      if (onActivated) await onActivated();
    } catch (err) {
      setValidationErr(err?.policyError || { file: 'upload', row: '-', cause: err?.message || 'Validation failed' });
      await load();
    } finally {
      setBusyVersion('');
    }
  };

  const handlePreviewPreset = async (deptOverride = filterDept) => {
    const targetVer = previewTargetVer || data.available_presets?.[0] || 'V1';
    setValidationErr(null);
    setPreviewBusy(true);
    try {
      const res = await previewPolicyImpact(targetVer, deptOverride);
      setPreviewSource('preset');
      setPreviewResult(res);
    } catch (err) {
      setPreviewResult(null);
      setValidationErr(err?.policyError || { file: 'policy', row: '-', cause: err?.message || 'Validation failed' });
    } finally {
      setPreviewBusy(false);
    }
  };

  const handlePreviewUpload = async (deptOverride = filterDept) => {
    setValidationErr(null);
    if (!files.departmentDirectory || !files.grievanceCategoryMaster || !files.localRules || !files.fields) {
      setValidationErr({ file: 'upload', row: '-', cause: c.allFilesReq });
      return;
    }
    setPreviewBusy(true);
    try {
      const res = await previewPolicyFiles({
        versionName: verLabel.trim() || 'CUSTOM',
        departmentId: deptOverride,
        ...files,
      });
      setPreviewSource('upload');
      setPreviewResult(res);
    } catch (err) {
      setPreviewResult(null);
      setValidationErr(err?.policyError || { file: 'upload', row: '-', cause: err?.message || 'Validation failed' });
    } finally {
      setPreviewBusy(false);
    }
  };

  const handleFilterChange = async (nextDept) => {
    setFilterDept(nextDept);
    if (previewResult) {
      if (previewSource === 'upload') await handlePreviewUpload(nextDept);
      else await handlePreviewPreset(nextDept);
    }
  };

  return (
    <div className="max-w-[1200px] mx-auto px-4 sm:px-6 py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <span className="w-1.5 h-8 rounded-sm bg-[#F4C542] flex-shrink-0" aria-hidden="true" />
            <h1 className="text-2xl font-bold text-[#073B3E]" style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
              {c.title}
            </h1>
          </div>
          <p className="text-sm text-[#4A5B5E] mt-1">{c.subtitle}</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm bg-[#F0F7F7] border border-[#073B3E] text-xs font-bold text-[#073B3E]">
            <ShieldCheck size={15} />
            <span>{c.activeLabel}: {data.active_version}</span>
          </span>
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="min-h-[40px] px-3 py-1.5 border border-[#DCE3E3] bg-white rounded-sm text-xs font-bold text-[#073B3E] inline-flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>{c.refresh}</span>
          </button>
        </div>
      </div>

      {validationErr && (
        <div className="p-4 rounded-sm bg-rose-50 border border-rose-300 text-rose-950 text-xs space-y-1">
          <div className="font-bold flex items-center gap-1.5 text-sm">
            <AlertTriangle size={16} />
            <span>{c.errHeader}</span>
          </div>
          <div>
            <strong>{c.errFile}:</strong> <span className="font-mono">{validationErr.file}</span> ·{' '}
            <strong>{c.errRow}:</strong> <span className="font-mono">{validationErr.row}</span>
          </div>
          <div>
            <strong>{c.errCause}:</strong> {validationErr.cause || validationErr.detail}
          </div>
        </div>
      )}

      {/* Quick preset activation + read-only Preview impact */}
      <div className="bg-white border border-[#DCE3E3] rounded-sm p-4 space-y-4">
        <h2 className="text-sm font-bold text-[#073B3E]">{c.presetsTitle}</h2>
        <div className="flex flex-wrap gap-3">
          {(data.available_presets || []).map((ver) => {
            const isCurrent = data.active_version === ver;
            return (
              <button
                key={ver}
                type="button"
                disabled={Boolean(busyVersion) || previewBusy}
                onClick={() => handleActivatePreset(ver)}
                className={`min-h-[44px] px-4 py-2 rounded-sm text-xs font-bold inline-flex items-center gap-2 cursor-pointer border transition ${
                  isCurrent
                    ? 'bg-[#073B3E] text-white border-[#073B3E]'
                    : 'bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] border-[#d3ad49]'
                } disabled:opacity-60`}
              >
                {isCurrent && <CheckCircle2 size={14} />}
                <span>{busyVersion === ver ? c.activating : ver}</span>
              </button>
            );
          })}
        </div>

        <div className="pt-3 border-t border-[#E6ECEC] flex flex-wrap items-end gap-3 text-xs">
          <div>
            <label htmlFor="policy-preview-ver" className="block font-bold text-[#073B3E] mb-1">{c.previewTargetLbl}</label>
            <select
              id="policy-preview-ver"
              value={previewTargetVer}
              onChange={(e) => setPreviewTargetVer(e.target.value)}
              className="min-h-[40px] px-3 py-1.5 border border-[#CBD5D7] rounded-sm bg-white font-bold text-[#073B3E]"
            >
              {(data.available_presets || []).map((v) => (
                <option key={v} value={v}>{v}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="policy-preview-dept" className="block font-bold text-[#073B3E] mb-1">{c.previewDeptFilterLbl}</label>
            <select
              id="policy-preview-dept"
              value={filterDept}
              onChange={(e) => handleFilterChange(e.target.value)}
              className="min-h-[40px] px-3 py-1.5 border border-[#CBD5D7] rounded-sm bg-white text-[#1A1A1A]"
            >
              <option value="ALL">{c.allDeptsOpt}</option>
              {departments.map((d) => (
                <option key={d.department_id} value={d.department_id}>{d.department_name}</option>
              ))}
            </select>
          </div>
          <button
            type="button"
            disabled={Boolean(busyVersion) || previewBusy}
            onClick={() => handlePreviewPreset(filterDept)}
            className="min-h-[40px] px-4 py-2 bg-white hover:bg-[#F0F7F7] border border-[#073B3E] text-[#073B3E] font-bold rounded-sm inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            <Eye size={14} />
            <span>{previewBusy ? c.previewing : c.previewBtn}</span>
          </button>
        </div>
      </div>

      {/* 4-CSV upload activation */}
      <form onSubmit={handleUploadSubmit} className="bg-white border border-[#DCE3E3] rounded-sm p-4 space-y-3 text-xs">
        <h2 className="text-sm font-bold text-[#073B3E] flex items-center gap-2">
          <Upload size={15} />
          <span>{c.uploadTitle}</span>
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="block font-bold mb-1">{c.verNameLbl}</label>
            <input
              type="text"
              required
              value={verLabel}
              onChange={(e) => setVerLabel(e.target.value)}
              className="w-full min-h-[38px] px-2.5 border border-slate-300 rounded-sm bg-white"
            />
          </div>
          <div>
            <label className="block font-bold mb-1">{c.deptFileLbl}</label>
            <input type="file" accept=".csv" onChange={(e) => setFiles((p) => ({ ...p, departmentDirectory: e.target.files?.[0] || null }))} />
          </div>
          <div>
            <label className="block font-bold mb-1">{c.catFileLbl}</label>
            <input type="file" accept=".csv" onChange={(e) => setFiles((p) => ({ ...p, grievanceCategoryMaster: e.target.files?.[0] || null }))} />
          </div>
          <div>
            <label className="block font-bold mb-1">{c.lrFileLbl}</label>
            <input type="file" accept=".csv" onChange={(e) => setFiles((p) => ({ ...p, localRules: e.target.files?.[0] || null }))} />
          </div>
          <div>
            <label className="block font-bold mb-1">{c.fieldsFileLbl}</label>
            <input type="file" accept=".csv" onChange={(e) => setFiles((p) => ({ ...p, fields: e.target.files?.[0] || null }))} />
          </div>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            disabled={Boolean(busyVersion) || previewBusy}
            onClick={() => handlePreviewUpload(filterDept)}
            className="min-h-[42px] px-4 py-2 bg-white hover:bg-[#F0F7F7] border border-[#073B3E] text-[#073B3E] font-bold rounded-sm inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            <Eye size={14} />
            <span>{previewBusy ? c.previewing : c.previewBtn}</span>
          </button>
          <button
            type="submit"
            disabled={Boolean(busyVersion) || previewBusy}
            className="min-h-[42px] px-4 py-2 bg-[#073B3E] hover:bg-[#052a2c] text-white font-bold rounded-sm cursor-pointer disabled:opacity-60"
          >
            {busyVersion === 'UPLOAD' ? c.activating : c.uploadBtn}
          </button>
        </div>
      </form>

      {/* Read-only Impact Preview results */}
      {previewResult && (
        <div className="bg-white border border-[#073B3E] rounded-sm overflow-hidden">
          <div className="px-4 py-3 bg-[#F0F7F7] border-b border-[#DCE3E3] flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-sm font-bold text-[#073B3E]">{c.previewTitle}</div>
              <p className="text-xs text-[#334144] mt-0.5">
                {c.previewSummary(
                  previewResult.version_name,
                  previewResult.changed_cases_count,
                  previewResult.open_cases_checked
                )}
              </p>
            </div>
            <span className="px-2.5 py-1 rounded bg-white border border-[#073B3E] text-[11px] font-bold text-[#073B3E]">
              {c.previewReadOnlyBadge}
            </span>
          </div>

          {(!previewResult.changed_cases || previewResult.changed_cases.length === 0) ? (
            <p className="p-4 text-xs text-[#556466]">{c.previewNoChanges}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
                  <tr>
                    <th className="py-2.5 px-4 font-bold">{c.colCaseId}</th>
                    <th className="py-2.5 px-4 font-bold">{c.colDeptChange}</th>
                    <th className="py-2.5 px-4 font-bold">{c.colDueChange}</th>
                    <th className="py-2.5 px-4 font-bold">{c.colNewQuestions}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6ECEC]">
                  {previewResult.changed_cases.map((row) => (
                    <tr key={row.grievance_id} className="hover:bg-[#F8FAFA] align-top">
                      <td className="py-2.5 px-4 font-mono font-bold text-[#073B3E] whitespace-nowrap">{row.grievance_id}</td>
                      <td className="py-2.5 px-4">
                        {row.department_changed ? (
                          <span>
                            <span className="text-[#556466]">{row.old_department_name}</span>
                            <span className="mx-1.5 font-bold text-[#073B3E]">→</span>
                            <strong className="text-[#073B3E]">{row.new_department_name}</strong>
                          </span>
                        ) : (
                          <span className="text-[#556466]">{row.new_department_name} ({c.unchangedBadge})</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 font-mono whitespace-nowrap">
                        {row.due_date_changed ? (
                          <span>
                            <span className="text-[#556466]">{row.old_sla_due_date || '—'}</span>
                            <span className="mx-1.5 font-bold text-[#073B3E]">→</span>
                            <strong className="text-[#073B3E]">{row.new_sla_due_date || '—'}</strong>
                          </span>
                        ) : (
                          <span className="text-[#556466]">{row.new_sla_due_date || '—'} ({c.unchangedBadge})</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4">
                        {Array.isArray(row.new_questions) && row.new_questions.length > 0 ? (
                          <ul className="list-disc pl-4 space-y-0.5 text-[#1A1A1A]">
                            {row.new_questions.map((q) => (
                              <li key={q.field_id}>{q.prompt}</li>
                            ))}
                          </ul>
                        ) : (
                          <span className="text-[#556466]">{c.noneWord}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Version history log */}
      <div className="bg-white border border-[#DCE3E3] rounded-sm overflow-x-auto">
        <div className="px-4 py-3 border-b border-[#E6ECEC] font-bold text-sm text-[#073B3E]">{c.historyTitle}</div>
        <table className="w-full text-xs text-left">
          <thead className="bg-[#F2F6F6] text-[#073B3E] border-b border-[#DCE3E3]">
            <tr>
              <th className="py-2.5 px-4 font-bold">{c.verCol}</th>
              <th className="py-2.5 px-4 font-bold">{c.statusCol}</th>
              <th className="py-2.5 px-4 font-bold">{c.atCol}</th>
              <th className="py-2.5 px-4 font-bold">{c.byCol}</th>
              <th className="py-2.5 px-4 font-bold">{c.countsCol}</th>
              <th className="py-2.5 px-4 font-bold">{c.reevalCol}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E6ECEC]">
            {(data.versions || []).map((v) => (
              <tr key={v.id}>
                <td className="py-2.5 px-4 font-mono font-bold text-[#073B3E]">{v.version_name}</td>
                <td className="py-2.5 px-4">
                  <span
                    className={`px-2 py-0.5 rounded font-bold ${
                      v.status === 'ACTIVE'
                        ? 'bg-emerald-100 text-emerald-900'
                        : v.status === 'REJECTED'
                          ? 'bg-rose-100 text-rose-900'
                          : 'bg-slate-100 text-slate-700'
                    }`}
                  >
                    {v.status}
                  </span>
                </td>
                <td className="py-2.5 px-4 font-mono">{v.activated_at}</td>
                <td className="py-2.5 px-4">{v.activated_by}</td>
                <td className="py-2.5 px-4 font-mono">
                  {v.departments_count} / {v.categories_count} / {v.local_rules_count} / {v.fields_count}
                </td>
                <td className="py-2.5 px-4">
                  {v.status === 'REJECTED' && v.error_detail
                    ? `${v.error_detail.file} row ${v.error_detail.row}: ${v.error_detail.cause}`
                    : v.reevaluated_open_cases}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
