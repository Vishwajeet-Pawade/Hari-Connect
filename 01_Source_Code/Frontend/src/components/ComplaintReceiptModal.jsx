import React, { useState, useEffect } from 'react';
import { 
  X, Printer, Download, Copy, Check, QrCode, Shield, FileCheck, 
  Building2, MapPin, Calendar, Clock, AlertCircle, RefreshCw, ExternalLink
} from 'lucide-react';
import { fetchComplaintReceipt, downloadComplaintReceiptPdf } from '../api';
import { useUi } from '../context/UiContext';

export default function ComplaintReceiptModal({ grievanceId, isOpen, onClose }) {
  const { lang, notify } = useUi();
  const c = lang === 'mr' ? {
    barTitle: 'नमुना पोचपावती',
    generating: 'तक्रार पोचपावती तयार होत आहे...',
    protoTag: 'डेमो · नमुना पावती',
    headerTitle: 'जिल्हा सार्वजनिक तक्रार निवारण प्रणाली (डेमो)',
    headerSub: 'डेमो प्रोटोटाइप · जिल्हा तक्रार कक्ष',
    targetEst: 'नमुना मुदत ट्रॅकिंग (अंदाज)',
    refLabel: 'तक्रार नोंदणी क्रमांक',
    lodged: 'नोंदणी:',
    citPart: 'तक्रारदार तपशील',
    phone: 'फोन:',
    assDept: 'नेमलेला विभाग',
    deptId: 'विभाग:',
    priority: 'प्राधान्य:',
    catSub: 'प्रकार व उपप्रकार',
    targetDate: 'अपेक्षित निवारण तारीख (डेमो)',
    targetDays: 'अपेक्षित कालावधी:',
    workDays: 'दिवस',
    locLabel: 'तक्रारीचे ठिकाण',
    addrLabel: 'पत्ता:',
    stmtLabel: 'तक्रार तपशील',
    qrTitle: 'डेमो ट्रॅकिंग व QR पडताळणी',
    qrDesc: 'डेमो पोर्टलवर स्थिती पाहण्यासाठी हा QR कोड स्कॅन करा.',
    copyLink: 'लिंक कॉपी करा',
    copiedLink: 'लिंक कॉपी झाली!',
    print: 'प्रिंट करा',
    dlPdf: 'अधिकृत PDF डाउनलोड',
    downloading: 'PDF डाउनलोड होत आहे...',
    close: 'बंद करा',
  } : lang === 'hi' ? {
    barTitle: 'डेमो पावती रसीद',
    generating: 'शिकायत पावती रसीद तैयार की जा रही है...',
    protoTag: 'डेमो · प्रोटोटाइप रसीद',
    headerTitle: 'जिला जनशिकायत निवारण प्रणाली (डेमो)',
    headerSub: 'डेमो प्रोटोटाइप · जिला शिकायत प्रकोष्ठ',
    targetEst: 'केवल डेमो ट्रैकिंग लक्ष्य (अनुमान)',
    refLabel: 'शिकायत संदर्भ संख्या',
    lodged: 'दर्ज:',
    citPart: 'शिकायतकर्ता विवरण',
    phone: 'फ़ोन:',
    assDept: 'आवंटित विभाग',
    deptId: 'विभाग:',
    priority: 'प्राथमिकता:',
    catSub: 'श्रेणी व उपश्रेणी',
    targetDate: 'लक्षित समाधान तिथि (डेमो)',
    targetDays: 'लक्षित समयसीमा:',
    workDays: 'कार्य दिवस',
    locLabel: 'शिकायत स्थान',
    addrLabel: 'पता:',
    stmtLabel: 'शिकायत विवरण',
    qrTitle: 'डेमो ट्रैकिंग व QR सत्यापन',
    qrDesc: 'डेमो पोर्टल पर स्थिति देखने के लिए इस QR कोड को स्कैन करें।',
    copyLink: 'लिंक कॉपी करें',
    copiedLink: 'लिंक कॉपी हुआ!',
    print: 'प्रिंट करें',
    dlPdf: 'आधिकारिक PDF डाउनलोड',
    downloading: 'PDF डाउनलोड हो रहा है...',
    close: 'बंद करें',
  } : {
    barTitle: 'Demo Acknowledgment Receipt',
    generating: 'Generating authenticated complaint acknowledgment receipt...',
    protoTag: 'Demo · Prototype Receipt',
    headerTitle: 'DISTRICT PUBLIC GRIEVANCE REDRESSAL SYSTEM (DEMO)',
    headerSub: 'Demo Prototype · District Grievance Cell',
    targetEst: 'Demo target tracking only (prototype estimate)',
    refLabel: 'Complaint Reference No.',
    lodged: 'Lodged:',
    citPart: 'Citizen Particulars',
    phone: 'Phone:',
    assDept: 'Assigned Department',
    deptId: 'Dept ID:',
    priority: 'Priority:',
    catSub: 'Category & Subcategory',
    targetDate: 'Target Resolution Date (Demo)',
    targetDays: 'Target SLA window:',
    workDays: 'Working Days',
    locLabel: 'Location of Grievance',
    addrLabel: 'Address:',
    stmtLabel: 'Complaint Statement',
    qrTitle: 'Demo Tracking & QR Verification',
    qrDesc: 'Scan this QR code with any smartphone camera to view ticket updates and timeline progress in the demo portal.',
    copyLink: 'Copy Link',
    copiedLink: 'Link Copied!',
    print: 'Print',
    dlPdf: 'Download Official PDF',
    downloading: 'Downloading PDF...',
    close: 'Close',
  };
  const [receipt, setReceipt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (isOpen && grievanceId) {
      loadReceipt();
    } else {
      setReceipt(null);
      setError(null);
    }
  }, [isOpen, grievanceId]);

  const loadReceipt = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchComplaintReceipt(grievanceId);
      setReceipt(data);
    } catch (err) {
      console.error('Failed to load receipt:', err);
      setError(err.message || 'Unable to load official complaint receipt.');
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!grievanceId) return;
    setDownloading(true);
    try {
      await downloadComplaintReceiptPdf(grievanceId);
      notify({ type: 'success', message: `Receipt PDF downloaded for ${grievanceId}.` });
    } catch (err) {
      notify({ type: 'error', message: `Download failed: ${err.message}` });
    } finally {
      setDownloading(false);
    }
  };

  const handleCopyLink = () => {
    const fullUrl = `${window.location.origin}/track/${grievanceId}`;
    navigator.clipboard.writeText(fullUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handlePrint = () => {
    window.print();
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/70 backdrop-blur-xs flex items-center justify-center p-3 sm:p-4 overflow-y-auto">
      <div className="relative bg-white rounded-2xl max-w-2xl w-full shadow-2xl border border-slate-300 my-8 overflow-hidden animate-in fade-in zoom-in duration-200">
        
        {/* Modal Controls Bar */}
        <div className="flex items-center justify-between px-5 py-3.5 bg-slate-900 text-white border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Shield className="w-4 h-4 text-amber-400" />
            <span className="text-xs font-bold tracking-wide uppercase">
              {c.barTitle}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center text-slate-200 hover:text-white rounded-lg hover:bg-slate-800 transition cursor-pointer"
            aria-label={c.close}
          >
            <X size={18} />
          </button>
        </div>

        {/* Receipt Content Body */}
        <div className="p-5 sm:p-6 max-h-[80vh] overflow-y-auto space-y-5">
          {loading ? (
            <div className="py-16 text-center space-y-3">
              <RefreshCw className="w-8 h-8 animate-spin text-blue-800 mx-auto" />
              <p className="text-xs font-semibold text-slate-600">{c.generating}</p>
            </div>
          ) : error ? (
            <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs flex items-center gap-2">
              <AlertCircle size={16} className="flex-shrink-0" />
              <span>{error}</span>
            </div>
          ) : receipt ? (
            <div id="printable-receipt" className="space-y-5">
              
              {/* Demo Header (no national emblem) */}
              <div className="text-center pb-4 border-b-2 border-slate-900 space-y-1">
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-100 text-amber-900 border border-amber-300 text-xs font-bold uppercase tracking-wider mb-1">
                  <span>{c.protoTag}</span>
                </div>
                <h2 className="text-base sm:text-lg font-black text-slate-900 tracking-tight">
                  {c.headerTitle}
                </h2>
                <p className="text-xs text-slate-600 font-semibold">{c.headerSub}</p>
                <p className="text-xs text-blue-900 font-bold">{c.targetEst}</p>
              </div>

              {/* High-priority Ticket Identification Banner */}
              <div className="p-4 bg-slate-50 border border-slate-300 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <span className="text-xs uppercase font-bold text-slate-600 tracking-wider block">
                    {c.refLabel}
                  </span>
                  <span className="text-lg sm:text-xl font-mono font-black text-blue-900">
                    {receipt.grievance_id}
                  </span>
                </div>
                <div className="flex sm:flex-col items-start sm:items-end justify-between">
                  <span className={`px-3 py-1 rounded-full text-xs font-bold border ${
                    receipt.status === 'Resolved' ? 'bg-emerald-100 text-emerald-900 border-emerald-300' :
                    receipt.status?.includes('Dispute') ? 'bg-rose-100 text-rose-900 border-rose-300' :
                    'bg-blue-100 text-blue-900 border-blue-300'
                  }`}>
                    {receipt.status}
                  </span>
                  <span className="text-xs text-slate-600 font-mono mt-1">
                    {c.lodged} {receipt.submission_date}
                  </span>
                </div>
              </div>

              {/* Main Information Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 bg-white rounded-lg border border-slate-200 space-y-1">
                  <span className="text-xs font-bold text-slate-600 uppercase tracking-wide block">{c.citPart}</span>
                  <p className="font-bold text-slate-900">{receipt.citizen_name}</p>
                  <p className="text-slate-600 font-mono">{c.phone} {receipt.citizen_contact}</p>
                </div>

                <div className="p-3 bg-white rounded-lg border border-slate-200 space-y-1">
                  <span className="text-xs font-bold text-slate-600 uppercase tracking-wide block">{c.assDept}</span>
                  <p className="font-bold text-slate-900">{receipt.department}</p>
                  <p className="text-slate-600 font-mono">{c.deptId} {receipt.department_id} · {c.priority} {receipt.priority}</p>
                </div>

                <div className="p-3 bg-white rounded-lg border border-slate-200 space-y-1">
                  <span className="text-xs font-bold text-slate-600 uppercase tracking-wide block">{c.catSub}</span>
                  <p className="font-bold text-slate-900">{receipt.category}</p>
                  <p className="text-slate-600">{receipt.subcategory}</p>
                </div>

                <div className="p-3 bg-amber-50/70 rounded-lg border border-amber-300 space-y-1">
                  <span className="text-xs font-bold text-amber-900 uppercase tracking-wide block">{c.targetDate}</span>
                  <p className="font-black text-amber-950 text-sm">{receipt.sla_due_date}</p>
                  <p className="text-amber-800">{c.targetDays} {receipt.sla_days} {c.workDays}</p>
                </div>

                <div className="p-3 bg-white rounded-lg border border-slate-200 space-y-1 sm:col-span-2">
                  <span className="text-xs font-bold text-slate-600 uppercase tracking-wide block">{c.locLabel}</span>
                  <p className="font-bold text-slate-900">
                    {receipt.locality}, {receipt.taluka}, {receipt.district}
                  </p>
                  <p className="text-slate-600">
                    {c.addrLabel} {receipt.gps_address}
                  </p>
                </div>
              </div>

              {/* Grievance Statement */}
              <div className="p-3.5 bg-slate-50 rounded-lg border border-slate-300 space-y-1.5 text-xs">
                <span className="text-xs font-bold text-slate-600 uppercase tracking-wide block">{c.stmtLabel}</span>
                <p className="text-slate-800 leading-relaxed font-medium">
                  {receipt.description}
                </p>
              </div>

              {/* QR Code & Demo Verification */}
              <div className="p-4 bg-slate-100 rounded-xl border border-slate-300 flex flex-col sm:flex-row items-center gap-4">
                {receipt.qr_data_url ? (
                  <div className="p-2 bg-white rounded-lg border border-slate-300 shadow-xs flex-shrink-0">
                    <img 
                      src={receipt.qr_data_url} 
                      alt="Complaint Tracking QR Code" 
                      className="w-28 h-28 object-contain"
                    />
                  </div>
                ) : (
                  <div className="w-28 h-28 bg-slate-200 rounded-lg flex items-center justify-center text-slate-600">
                    <QrCode size={40} />
                  </div>
                )}

                <div className="text-xs space-y-1.5 text-slate-700 leading-relaxed text-center sm:text-left">
                  <div className="font-bold text-slate-900 flex items-center justify-center sm:justify-start gap-1">
                    <FileCheck size={14} className="text-emerald-700" />
                    <span>{c.qrTitle}</span>
                  </div>
                  <p className="text-slate-600">{c.qrDesc}</p>
                  <div className="pt-1 text-xs text-slate-600 font-mono">{receipt.tracking_url}</div>
                </div>
              </div>

            </div>
          ) : null}
        </div>

        {/* Modal Actions Footer */}
        <div className="px-5 py-3 bg-slate-100 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopyLink}
              className="min-h-[44px] flex items-center gap-1.5 px-3 py-2 border border-slate-300 hover:bg-white text-slate-800 rounded-xl text-xs font-bold transition cursor-pointer"
            >
              {copied ? <Check size={14} className="text-emerald-600" /> : <Copy size={14} />}
              <span>{copied ? c.copiedLink : c.copyLink}</span>
            </button>

            <button
              type="button"
              onClick={handlePrint}
              className="min-h-[44px] flex items-center gap-1.5 px-3 py-2 border border-slate-300 hover:bg-white text-slate-800 rounded-xl text-xs font-bold transition cursor-pointer"
            >
              <Printer size={14} />
              <span>{c.print}</span>
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleDownloadPdf}
              disabled={downloading || !receipt}
              className="min-h-[44px] flex items-center gap-1.5 px-4 py-2 bg-blue-900 hover:bg-blue-800 text-white rounded-xl text-xs font-bold transition shadow-xs disabled:bg-slate-400 cursor-pointer"
            >
              {downloading ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}
              <span>{downloading ? c.downloading : c.dlPdf}</span>
            </button>

            <button
              type="button"
              onClick={onClose}
              className="min-h-[44px] px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-900 rounded-xl text-xs font-bold transition cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>

      </div>
    </div>
  );
}
