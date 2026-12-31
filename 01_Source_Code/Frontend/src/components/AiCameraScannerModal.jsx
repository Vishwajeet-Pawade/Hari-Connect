import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Film,
  Image as ImageIcon,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Scan,
  ShieldAlert,
  Sparkles,
  SwitchCamera,
  X,
} from 'lucide-react';
import { analyzeVisionFrame } from '../api';

const MAX_AUTO_SCANS_PER_SESSION = 6;
const AUTO_SCAN_COOLDOWN_MS = 4500;
const PIXEL_DIFF_THRESHOLD = 0.07; // 7% scene change required for auto-scan

const SEVERITY_STYLES = {
  CRITICAL: {
    stroke: '#ef4444',
    fill: 'rgba(239, 68, 68, 0.14)',
    badge: 'bg-red-600 text-white border-red-700',
    card: 'bg-red-50 border-red-300 text-red-900',
  },
  HIGH: {
    stroke: '#f59e0b',
    fill: 'rgba(245, 158, 11, 0.14)',
    badge: 'bg-amber-500 text-slate-950 border-amber-600',
    card: 'bg-amber-50 border-amber-300 text-amber-950',
  },
  MEDIUM: {
    stroke: '#0ea5e9',
    fill: 'rgba(14, 165, 233, 0.14)',
    badge: 'bg-sky-600 text-white border-sky-700',
    card: 'bg-sky-50 border-sky-300 text-sky-950',
  },
  LOW: {
    stroke: '#14b8a6',
    fill: 'rgba(20, 184, 166, 0.14)',
    badge: 'bg-teal-600 text-white border-teal-700',
    card: 'bg-teal-50 border-teal-300 text-teal-950',
  },
  NONE: {
    stroke: '#64748b',
    fill: 'rgba(100, 116, 139, 0.08)',
    badge: 'bg-slate-600 text-white border-slate-700',
    card: 'bg-slate-50 border-slate-200 text-slate-800',
  },
};

function computeThumbSignature(sourceEl, thumbCanvas) {
  const ctx = thumbCanvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  ctx.drawImage(sourceEl, 0, 0, 32, 32);
  const { data } = ctx.getImageData(0, 0, 32, 32);
  const gray = new Uint8Array(32 * 32);
  for (let i = 0, p = 0; i < data.length; i += 4, p += 1) {
    gray[p] = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8;
  }
  return gray;
}

function calcSignatureDiff(a, b) {
  if (!a || !b || a.length !== b.length) return 1;
  let changed = 0;
  for (let i = 0; i < a.length; i += 1) {
    if (Math.abs(a[i] - b[i]) > 22) changed += 1;
  }
  return changed / a.length;
}

function drawBoundingBoxes(canvas, detections, width, height) {
  if (!canvas) return;
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0, 0, width, height);

  if (!Array.isArray(detections) || detections.length === 0) return;

  detections.forEach((det) => {
    const box = det?.box_2d;
    if (!Array.isArray(box) || box.length !== 4) return;
    const [ymin, xmin, ymax, xmax] = box;
    const x = (xmin / 1000) * width;
    const y = (ymin / 1000) * height;
    const w = Math.max(16, ((xmax - xmin) / 1000) * width);
    const h = Math.max(16, ((ymax - ymin) / 1000) * height);

    const style = SEVERITY_STYLES[det.severity] || SEVERITY_STYLES.MEDIUM;

    // Translucent hazard fill
    ctx.fillStyle = style.fill;
    ctx.fillRect(x, y, w, h);

    // Outer box
    ctx.strokeStyle = style.stroke;
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x, y, w, h);

    // Corner brackets for AR / HUD feel
    const corner = Math.min(18, w * 0.22, h * 0.22);
    ctx.lineWidth = 4;
    ctx.beginPath();
    // Top-left
    ctx.moveTo(x, y + corner); ctx.lineTo(x, y); ctx.lineTo(x + corner, y);
    // Top-right
    ctx.moveTo(x + w - corner, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + corner);
    // Bottom-left
    ctx.moveTo(x, y + h - corner); ctx.lineTo(x, y + h); ctx.lineTo(x + corner, y + h);
    // Bottom-right
    ctx.moveTo(x + w - corner, y + h); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w, y + h - corner);
    ctx.stroke();

    // Label pill
    const pct = Math.round((Number(det.confidence) || 0.85) * 100);
    const labelText = `${det.label} · ${pct}% · ${det.severity}`;
    ctx.font = 'bold 12px Inter, system-ui, sans-serif';
    const textW = ctx.measureText(labelText).width;
    const pillW = textW + 14;
    const pillH = 22;
    const pillX = Math.max(4, Math.min(x, width - pillW - 4));
    const pillY = y >= pillH + 4 ? y - pillH - 2 : y + 4;

    ctx.fillStyle = style.stroke;
    ctx.beginPath();
    ctx.roundRect(pillX, pillY, pillW, pillH, 4);
    ctx.fill();

    ctx.fillStyle = det.severity === 'HIGH' ? '#09090b' : '#ffffff';
    ctx.fillText(labelText, pillX + 7, pillY + 15);
  });
}

export default function AiCameraScannerModal({
  open,
  lang = 'en',
  onClose,
  onApplyCapture,
}) {
  const [mode, setMode] = useState('camera'); // 'camera' | 'video' | 'photo'
  const [cameras, setCameras] = useState([]);
  const [cameraIndex, setCameraIndex] = useState(0);
  const [cameraError, setCameraError] = useState('');
  const [autoScan, setAutoScan] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [scanCount, setScanCount] = useState(0);
  const [detection, setDetection] = useState(null);
  const [frozenFrameUrl, setFrozenFrameUrl] = useState('');
  const [uploadedMediaUrl, setUploadedMediaUrl] = useState('');
  const [statusMessage, setStatusMessage] = useState('');

  const videoRef = useRef(null);
  const imgRef = useRef(null);
  const frozenImgRef = useRef(null);
  const overlayCanvasRef = useRef(null);
  const streamRef = useRef(null);
  const lastSigRef = useRef(null);
  const thumbCanvasRef = useRef(null);
  const scanningRef = useRef(false);

  useEffect(() => {
    if (!thumbCanvasRef.current) {
      const c = document.createElement('canvas');
      c.width = 32;
      c.height = 32;
      thumbCanvasRef.current = c;
    }
  }, []);

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  const startCamera = useCallback(
    async (preferredDeviceId = null) => {
      stopStream();
      setCameraError('');
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError(
          'Camera API is unavailable in this browser/context. Use Photo or Video Upload mode.'
        );
        return;
      }
      try {
        const videoConstraint = preferredDeviceId
          ? { deviceId: { exact: preferredDeviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } };

        const stream = await navigator.mediaDevices.getUserMedia({
          video: videoConstraint,
          audio: false,
        });
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
        const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
        const videoInputs = devices.filter((d) => d.kind === 'videoinput');
        setCameras(videoInputs);
      } catch (err) {
        setCameraError(
          err?.name === 'NotAllowedError'
            ? 'Camera permission denied. Allow camera access or switch to Photo / Video upload.'
            : 'No live camera detected on this device. Switch to Photo or Video upload.'
        );
      }
    },
    [stopStream]
  );

  // Lifecycle when modal opens/closes or mode changes
  useEffect(() => {
    if (!open) {
      stopStream();
      setFrozenFrameUrl('');
      setDetection(null);
      setStatusMessage('');
      setScanCount(0);
      lastSigRef.current = null;
      return;
    }
    if (mode === 'camera' && !frozenFrameUrl) {
      const selectedId = cameras[cameraIndex]?.deviceId || null;
      startCamera(selectedId);
    } else {
      stopStream();
    }
    return () => {
      stopStream();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, mode, cameraIndex, frozenFrameUrl]);

  // Redraw bounding boxes aligned to the exact rendered media area (accounting for object-contain letterboxing)
  const redrawOverlay = useCallback(() => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    const activeEl = frozenFrameUrl
      ? frozenImgRef.current
      : mode === 'photo'
        ? imgRef.current
        : videoRef.current;
    if (!activeEl) return;
    const rect = activeEl.getBoundingClientRect();
    const boxW = Math.max(1, rect.width);
    const boxH = Math.max(1, rect.height);
    const srcW = activeEl.videoWidth || activeEl.naturalWidth || boxW;
    const srcH = activeEl.videoHeight || activeEl.naturalHeight || boxH;

    // Compute actual rendered image dimensions inside object-contain
    const scale = Math.min(boxW / srcW, boxH / srcH);
    const renderW = Math.max(1, Math.round(srcW * scale));
    const renderH = Math.max(1, Math.round(srcH * scale));
    canvas.style.width = `${renderW}px`;
    canvas.style.height = `${renderH}px`;
    drawBoundingBoxes(canvas, detection?.detections || [], renderW, renderH);
  }, [detection, frozenFrameUrl, mode]);

  useEffect(() => {
    redrawOverlay();
    window.addEventListener('resize', redrawOverlay);
    const activeEl = frozenFrameUrl
      ? frozenImgRef.current
      : mode === 'photo'
        ? imgRef.current
        : videoRef.current;
    let ro = null;
    if (activeEl && typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(() => redrawOverlay());
      ro.observe(activeEl);
    }
    return () => {
      window.removeEventListener('resize', redrawOverlay);
      if (ro) ro.disconnect();
    };
  }, [redrawOverlay, frozenFrameUrl, mode]);

  const captureCurrentFrameDataUrl = useCallback((maxDim = 768, quality = 0.8) => {
    const source = frozenFrameUrl
      ? frozenImgRef.current
      : mode === 'photo'
        ? imgRef.current
        : videoRef.current;
    if (!source) return null;

    const srcW = source.videoWidth || source.naturalWidth || 0;
    const srcH = source.videoHeight || source.naturalHeight || 0;
    if (!srcW || !srcH) return null;

    const scale = Math.min(1, maxDim / Math.max(srcW, srcH));
    const outW = Math.max(1, Math.round(srcW * scale));
    const outH = Math.max(1, Math.round(srcH * scale));

    const offscreen = document.createElement('canvas');
    offscreen.width = outW;
    offscreen.height = outH;
    const ctx = offscreen.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(source, 0, 0, outW, outH);
    return offscreen.toDataURL('image/jpeg', quality);
  }, [frozenFrameUrl, mode]);

  const runScan = useCallback(
    async ({ force = false, freezeAfter = false, applyAfter = false } = {}) => {
      if (scanningRef.current) return;
      const sourceEl = frozenFrameUrl
        ? frozenImgRef.current
        : mode === 'photo'
          ? imgRef.current
          : videoRef.current;
      if (!sourceEl) return;

      const srcW = sourceEl.videoWidth || sourceEl.naturalWidth || 0;
      if (!srcW) return;

      if (!force && scanCount >= MAX_AUTO_SCANS_PER_SESSION) {
        setAutoScan(false);
        setStatusMessage(
          `Auto-scan paused after ${MAX_AUTO_SCANS_PER_SESSION} scans to protect API quota. Tap "Scan Now" anytime.`
        );
        return;
      }

      // Pixel-diff gate to avoid wasting tokens when camera is stationary
      if (!force && thumbCanvasRef.current) {
        const sig = computeThumbSignature(sourceEl, thumbCanvasRef.current);
        const diff = calcSignatureDiff(lastSigRef.current, sig);
        if (lastSigRef.current && diff < PIXEL_DIFF_THRESHOLD) {
          return;
        }
        lastSigRef.current = sig;
      }

      // Use lighter 512px payload for live scans to minimize upload latency & tokens
      const frameDataUrl = frozenFrameUrl || captureCurrentFrameDataUrl(512, 0.72);
      if (!frameDataUrl) return;

      if (freezeAfter && !frozenFrameUrl) {
        setFrozenFrameUrl(frameDataUrl);
      }

      scanningRef.current = true;
      setScanning(true);
      setStatusMessage('');

      try {
        const res = await analyzeVisionFrame({
          image_base64: frameDataUrl,
          language: lang,
          mode: freezeAfter ? 'capture' : mode,
        });
        setScanCount((c) => c + 1);
        setDetection(res);

        if (!res.ok) {
          setStatusMessage(res.error_message || 'AI Vision scan unavailable.');
          if (res.rate_limited) setAutoScan(false);
        } else if (res.hazard_detected) {
          setStatusMessage(
            `${res.hazard_title || 'Hazard detected'} · ${res.overall_severity} (${res.severity_score}/100)`
          );
          // Lock auto-scan once a HIGH/CRITICAL hazard is found to save quota
          if (res.overall_severity === 'CRITICAL' || res.overall_severity === 'HIGH') {
            setAutoScan(false);
          }
        } else {
          setStatusMessage('No clear civic hazard detected in this frame. Aim closer and rescan.');
        }

        if (applyAfter) {
          onApplyCapture({
            photoDataUrl: frameDataUrl,
            detection: res,
          });
        }
      } catch (err) {
        setStatusMessage(err?.message || 'Failed to analyze frame.');
      } finally {
        scanningRef.current = false;
        setScanning(false);
      }
    },
    [captureCurrentFrameDataUrl, frozenFrameUrl, lang, mode, onApplyCapture, scanCount]
  );

  // Smart Auto-Scan: quick 1.2s initial scan + 4.5s cooldown interval (never when frozen)
  useEffect(() => {
    if (!open || !autoScan || frozenFrameUrl) return;
    if (mode !== 'camera' && mode !== 'video') return;
    const initialTimer = setTimeout(() => {
      if (mode === 'video' && videoRef.current?.paused) return;
      if (scanCount === 0) runScan({ force: false });
    }, 1200);
    const timer = setInterval(() => {
      if (mode === 'video' && videoRef.current?.paused) return;
      runScan({ force: false });
    }, AUTO_SCAN_COOLDOWN_MS);
    return () => {
      clearTimeout(initialTimer);
      clearInterval(timer);
    };
  }, [open, autoScan, frozenFrameUrl, mode, runScan, scanCount]);

  const handleFileUpload = (e, targetMode) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (uploadedMediaUrl && uploadedMediaUrl.startsWith('blob:')) {
      URL.revokeObjectURL(uploadedMediaUrl);
    }
    setFrozenFrameUrl('');
    setDetection(null);
    setStatusMessage('');
    lastSigRef.current = null;

    if (targetMode === 'photo') {
      const reader = new FileReader();
      reader.onload = () => {
        setUploadedMediaUrl(String(reader.result || ''));
        setMode('photo');
      };
      reader.readAsDataURL(file);
    } else {
      const objUrl = URL.createObjectURL(file);
      setUploadedMediaUrl(objUrl);
      setMode('video');
    }
  };

  const handleCaptureAndApply = async () => {
    const frameUrl = frozenFrameUrl || captureCurrentFrameDataUrl(800, 0.85);
    if (!frameUrl) return;

    // Always freeze so the user sees the captured image + AI detection overlay
    if (!frozenFrameUrl) {
      setFrozenFrameUrl(frameUrl);
    }

    // If we don't have a detection yet, scan the captured frame live right now
    if (!detection || !detection.ok) {
      await runScan({ force: true, freezeAfter: true, applyAfter: false });
      return;
    }

    onApplyCapture({
      photoDataUrl: frameUrl,
      detection,
    });
  };

  if (!open) return null;

  const sevStyle = SEVERITY_STYLES[detection?.overall_severity || 'NONE'] || SEVERITY_STYLES.NONE;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-label="AI Live Hazard Camera Scanner"
    >
      <div className="w-full max-w-4xl bg-white rounded-md shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[94vh]">
        {/* Header */}
        <div className="px-4 py-3 bg-[#05333A] text-white flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded bg-[#E8C15A] text-[#05333A] flex items-center justify-center">
              <Scan className="w-5 h-5" />
            </span>
            <div>
              <h3 className="text-sm sm:text-base font-bold leading-tight flex items-center gap-2">
                AI Live Hazard & Severity Scanner
                <span className="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-emerald-500/20 text-emerald-200 border border-emerald-400/30">
                  Live AR Detection
                </span>
              </h3>
              <p className="text-[11px] text-slate-300">
                Detects potholes, burst water pipes, fallen electric poles, exposed wires & computes severity
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-[11px] font-mono bg-white/10 px-2.5 py-1 rounded border border-white/15">
              Scans: {scanCount}/{MAX_AUTO_SCANS_PER_SESSION}
              {detection?.latency_ms ? ` · ${detection.latency_ms}ms` : ''}
            </span>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded hover:bg-white/15 text-white cursor-pointer"
              aria-label="Close scanner"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Mode Switcher */}
        <div className="px-4 py-2 bg-[#F4F7F7] border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setFrozenFrameUrl('');
                setDetection(null);
                setMode('camera');
              }}
              className={`px-3 py-1.5 rounded text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
                mode === 'camera'
                  ? 'bg-[#05333A] text-white'
                  : 'bg-white border border-slate-300 text-[#05333A] hover:bg-slate-100'
              }`}
            >
              <Camera className="w-3.5 h-3.5" /> Live Camera
            </button>

            <label className="px-3 py-1.5 rounded text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer bg-white border border-slate-300 text-[#05333A] hover:bg-slate-100">
              <Film className="w-3.5 h-3.5" /> Upload Video
              <input
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => handleFileUpload(e, 'video')}
              />
            </label>

            <label className="px-3 py-1.5 rounded text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer bg-white border border-slate-300 text-[#05333A] hover:bg-slate-100">
              <ImageIcon className="w-3.5 h-3.5" /> Upload Photo
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => handleFileUpload(e, 'photo')}
              />
            </label>
          </div>

          <div className="flex items-center gap-2">
            {mode === 'camera' && cameras.length > 1 && !frozenFrameUrl && (
              <button
                type="button"
                onClick={() => setCameraIndex((i) => (i + 1) % cameras.length)}
                className="px-2.5 py-1.5 rounded text-xs font-bold bg-white border border-slate-300 text-[#05333A] hover:bg-slate-100 inline-flex items-center gap-1 cursor-pointer"
              >
                <SwitchCamera className="w-3.5 h-3.5" /> Switch Camera
              </button>
            )}

            {(mode === 'camera' || mode === 'video') && !frozenFrameUrl && (
              <button
                type="button"
                onClick={() => setAutoScan((v) => !v)}
                className={`px-2.5 py-1.5 rounded text-xs font-bold border inline-flex items-center gap-1 cursor-pointer ${
                  autoScan
                    ? 'bg-emerald-50 border-emerald-400 text-emerald-900'
                    : 'bg-white border-slate-300 text-slate-700'
                }`}
              >
                {autoScan ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                Auto-Scan: {autoScan ? 'ON' : 'OFF'}
              </button>
            )}
          </div>
        </div>

        {/* Main Viewport + AI Detection Sidebar */}
        <div className="grid grid-cols-1 lg:grid-cols-12 flex-1 overflow-y-auto">
          {/* Viewport */}
          <div className="lg:col-span-7 bg-slate-950 relative flex items-center justify-center min-h-[280px] sm:min-h-[360px] overflow-hidden">
            {cameraError && mode === 'camera' && !frozenFrameUrl ? (
              <div className="p-6 text-center text-slate-200 max-w-sm space-y-3">
                <AlertTriangle className="w-10 h-10 text-amber-400 mx-auto" />
                <p className="text-sm font-semibold">{cameraError}</p>
              </div>
            ) : frozenFrameUrl ? (
              <img
                ref={frozenImgRef}
                src={frozenFrameUrl}
                alt="Captured hazard frame"
                onLoad={redrawOverlay}
                className="max-h-[420px] w-full object-contain select-none"
              />
            ) : mode === 'photo' && uploadedMediaUrl ? (
              <img
                ref={imgRef}
                src={uploadedMediaUrl}
                alt="Uploaded hazard"
                onLoad={() => {
                  redrawOverlay();
                  runScan({ force: true });
                }}
                className="max-h-[420px] w-full object-contain select-none"
              />
            ) : mode === 'video' && uploadedMediaUrl ? (
              <video
                ref={videoRef}
                src={uploadedMediaUrl}
                controls
                playsInline
                onLoadedData={redrawOverlay}
                className="max-h-[420px] w-full object-contain"
              />
            ) : (
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                onLoadedMetadata={redrawOverlay}
                className="max-h-[420px] w-full object-contain"
              />
            )}

            {/* AR Bounding Box Overlay Canvas */}
            <canvas
              ref={overlayCanvasRef}
              className="pointer-events-none absolute inset-0 m-auto max-h-[420px]"
            />

            {/* Live Scanning Sweep Animation */}
            {scanning && (
              <div className="pointer-events-none absolute inset-0 bg-emerald-950/20 flex flex-col items-center justify-center">
                <div className="px-3.5 py-2 rounded-full bg-slate-950/85 border border-emerald-400/60 text-emerald-200 text-xs font-bold flex items-center gap-2 shadow-lg">
                  <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
                  Scanning frame for hazards & severity...
                </div>
              </div>
            )}

            {/* Top-left live indicator */}
            <div className="pointer-events-none absolute top-3 left-3 flex items-center gap-2">
              <span className="px-2.5 py-1 rounded bg-slate-950/80 text-white text-[11px] font-bold border border-white/15 flex items-center gap-1.5">
                <span
                  className={`w-2 h-2 rounded-full ${
                    frozenFrameUrl
                      ? 'bg-amber-400'
                      : scanning
                        ? 'bg-emerald-400 animate-ping'
                        : 'bg-emerald-400'
                  }`}
                />
                {frozenFrameUrl ? 'CAPTURED FRAME' : mode === 'camera' ? 'LIVE CAMERA' : mode.toUpperCase()}
              </span>
              {detection?.hazard_detected && (
                <span className={`px-2.5 py-1 rounded text-[11px] font-bold border ${sevStyle.badge}`}>
                  {detection.overall_severity} · {detection.severity_score}/100
                </span>
              )}
            </div>
          </div>

          {/* Right Panel: AI Detection Readout */}
          <div className="lg:col-span-5 p-4 bg-white border-t lg:border-t-0 lg:border-l border-slate-200 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-[#05333A]" /> AI Detection & Severity
                </h4>
                {detection?.model_used && (
                  <span className="text-[10px] font-mono text-slate-500">{detection.model_used}</span>
                )}
              </div>

              {!detection && !scanning && (
                <div className="p-3.5 rounded border border-dashed border-slate-300 bg-[#F4F7F7] text-xs text-slate-700 space-y-1">
                  <p className="font-bold text-[#05333A]">Point camera at the damage</p>
                  <p>
                    Tap <strong>Scan Frame</strong> or <strong>Capture & Detect</strong> to identify hazards, draw bounding boxes, and compute severity.
                  </p>
                </div>
              )}

              {statusMessage && (
                <div className={`p-3 rounded border text-xs font-semibold ${sevStyle.card}`}>
                  {statusMessage}
                </div>
              )}

              {detection?.ok && detection.hazard_detected && (
                <div className="space-y-2.5 text-xs">
                  {/* Severity Bar */}
                  <div className="p-3 rounded border border-slate-200 bg-[#F4F7F7] space-y-1.5">
                    <div className="flex items-center justify-between font-bold text-[#05333A]">
                      <span>Severity Index</span>
                      <span>{detection.severity_score} / 100 ({detection.overall_severity})</span>
                    </div>
                    <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                      <div
                        className="h-full transition-all duration-300"
                        style={{
                          width: `${detection.severity_score}%`,
                          backgroundColor: sevStyle.stroke,
                        }}
                      />
                    </div>
                  </div>

                  {/* Mapped Department & Category */}
                  {(detection.department_name || detection.recommended_category_name) && (
                    <div className="p-2.5 rounded border border-slate-200 bg-white space-y-1">
                      {detection.department_name && (
                        <div>
                          <span className="text-slate-500 font-semibold">Department: </span>
                          <strong className="text-[#05333A]">{detection.department_name}</strong>
                        </div>
                      )}
                      {detection.recommended_category_name && (
                        <div>
                          <span className="text-slate-500 font-semibold">Category: </span>
                          <strong className="text-[#05333A]">{detection.recommended_category_name}</strong>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Citizen Summary */}
                  {detection.citizen_summary && (
                    <div className="p-2.5 rounded border border-slate-200 bg-white">
                      <span className="block text-[11px] font-bold text-slate-500 mb-0.5">
                        Auto-Generated Complaint Summary
                      </span>
                      <p className="text-slate-800 leading-relaxed">{detection.citizen_summary}</p>
                    </div>
                  )}

                  {/* Safety Warning */}
                  {detection.safety_warning && (
                    <div className="p-2.5 rounded border border-red-300 bg-red-50 text-red-900 flex items-start gap-2">
                      <ShieldAlert className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="block">Safety Alert</strong>
                        <span>{detection.safety_warning}</span>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Action Buttons */}
            <div className="space-y-2 pt-2 border-t border-slate-200">
              <div className="flex flex-wrap gap-2">
                {frozenFrameUrl ? (
                  <button
                    type="button"
                    onClick={() => {
                      setFrozenFrameUrl('');
                      setDetection(null);
                      setStatusMessage('');
                    }}
                    className="flex-1 min-h-[40px] px-3 py-2 rounded border border-slate-300 bg-white hover:bg-slate-100 text-xs font-bold text-[#05333A] inline-flex items-center justify-center gap-1.5 cursor-pointer"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Retake
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={scanning}
                    onClick={() => runScan({ force: true })}
                    className="flex-1 min-h-[40px] px-3 py-2 rounded border border-[#05333A] bg-white hover:bg-[#F4F7F7] disabled:opacity-60 text-xs font-bold text-[#05333A] inline-flex items-center justify-center gap-1.5 cursor-pointer"
                  >
                    <Scan className="w-3.5 h-3.5" /> {scanning ? 'Scanning...' : 'Scan Frame'}
                  </button>
                )}

                <button
                  type="button"
                  disabled={scanning}
                  onClick={handleCaptureAndApply}
                  className="flex-[1.4] min-h-[42px] px-4 py-2 rounded bg-[#E8C15A] hover:bg-[#dfb547] disabled:opacity-60 text-[#05333A] text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer shadow-sm"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  {frozenFrameUrl && detection?.ok
                    ? 'Apply Photo & Details'
                    : 'Capture & Detect'}
                </button>
              </div>
              <p className="text-[10px] text-slate-500 text-center">
                EXIF/GPS metadata is automatically stripped on capture. Auto-scan pauses on high-severity lock to save quota.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
