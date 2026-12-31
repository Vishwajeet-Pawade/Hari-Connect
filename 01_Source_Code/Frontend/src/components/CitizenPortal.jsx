import React, { useState, useEffect, useRef } from 'react';
import { 
  Mic, MicOff, CheckCircle, CheckCircle2, AlertTriangle, ShieldAlert,
  Clock, RefreshCw, FileCheck, MapPin, Eye, MessageSquare,
  Globe, Users, Link2, Info, Camera, Navigation, Trash2, ExternalLink,
  User, Phone, Landmark, HelpCircle, ArrowRight, Volume2, VolumeX, ThumbsUp,
  Square, Play, RotateCcw, Activity, FileAudio, Upload, Bot, FileText, Calendar, QrCode,
  Bell, Edit3, Copy, Home, Sparkles
} from 'lucide-react';
import {
  analyzeIntake, cleanupVoiceTranscript, submitGrievance, fetchGrievanceById,
  fetchLiveGrievances, trackGuestGrievance,
  updateGrievanceStatus, resubmitFlaggedGrievance, fetchInfoRequests, respondToInfoRequest,
  fetchNotifications, editCitizenGrievance, downloadComplaintReceiptPdf
} from '../api';
import { useUi } from '../context/UiContext';
import CommunityFeed from './CommunityFeed';
import CitizenAccountModal from './CitizenAccountModal';
import CitizenChatbot from './CitizenChatbot';
import ComplaintTimeline from './ComplaintTimeline';
import ComplaintReceiptModal from './ComplaintReceiptModal';
import StatusBadge from './StatusBadge';
import ProgressStepper from './ProgressStepper';
import { HELPLINE_CONTACT, getHelpFaqItems } from '../data/helpFaq';
import { getDepartmentName } from '../ui2/ui2Helpers';
import { resolveNearestLandmark } from '../utils/locationResolver';
import { captureVoiceSelection, spliceVoiceSegment, setCaretPosition } from '../utils/voiceInsert';

export default function CitizenPortal({ categories, departments = [], currentUser, liveTickets = [], onTicketSubmitted }) {
  const { lang: uiLang, setLang: setUiLang, notify, confirmAction, t } = useUi();
  const isGuest = currentUser?.role === 'guest';
  const [portalTab, setPortalTab] = useState(() => (
    currentUser?.role === 'guest' ? 'community' : 'home'
  )); // 'home' | 'chatbot' | 'submit' | 'my_complaints' | 'citizen_track' | 'community' | 'track' | 'faq'
  const [formStep, setFormStep] = useState(1); // 1 | 2 | 3 (Guided Filing flow)
  const [myTickets, setMyTickets] = useState(() => (Array.isArray(liveTickets) ? liveTickets : []));
  const [myTicketsLoading, setMyTicketsLoading] = useState(false);
  const [myTicketsError, setMyTicketsError] = useState('');
  const [myStatusFilter, setMyStatusFilter] = useState('ALL');
  const [mySearchQuery, setMySearchQuery] = useState('');
  const [notifications, setNotifications] = useState([]);
  const [notifUnreadCount, setNotifUnreadCount] = useState(0);

  // Guest read-only ticket tracker state
  const [guestTrackId, setGuestTrackId] = useState('');
  const [guestPhoneLast4, setGuestPhoneLast4] = useState('');
  const [guestTrackResult, setGuestTrackResult] = useState(null);
  const [guestTrackLoading, setGuestTrackLoading] = useState(false);
  const [guestTrackError, setGuestTrackError] = useState('');
  const [showReceiptModal, setShowReceiptModal] = useState(false);
  const [receiptGrievanceId, setReceiptGrievanceId] = useState(null);
  const [language, setLanguage] = useState(() => uiLang || 'mr');
  useEffect(() => {
    if (uiLang && uiLang !== language) setLanguage(uiLang);
  }, [uiLang]);
  const handleSwitchLang = (next) => {
    setLanguage(next);
    setUiLang(next);
  };
  const [inputText, setInputText] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [recordingDuration, setRecordingDuration] = useState(0);
  const [isGeminiProcessingVoice, setIsGeminiProcessingVoice] = useState(false);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const recordingTimerRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const [speechSupported, setSpeechSupported] = useState(false);
  const [voiceError, setVoiceError] = useState(null);
  const [voiceSuccessNotice, setVoiceSuccessNotice] = useState(null);
  const [intakeError, setIntakeError] = useState(null);
  const speechTranscriptRef = useRef('');

  const [analyzing, setAnalyzing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [showCitizenAccountModal, setShowCitizenAccountModal] = useState(false);

  const [citizenName, setCitizenName] = useState(currentUser?.name || '');
  const [citizenContact, setCitizenContact] = useState(currentUser?.phone || '');

  // Feature C: Voice Response Settings & Intake Toggles
  const [voiceResponseEnabled, setVoiceResponseEnabled] = useState(true);
  const [voiceVolume, setVoiceVolume] = useState(1.0);
  const [fileAnonymously, setFileAnonymously] = useState(false);
  const [smsWhatsappOptIn, setSmsWhatsappOptIn] = useState(true);
  
  // Location details
  const [district, setDistrict] = useState('Nanded');
  const [taluka, setTaluka] = useState('');
  const [placeProblem, setPlaceProblem] = useState('');

  // Sync state if authenticated user changes
  useEffect(() => {
    if (currentUser) {
      if (currentUser.name) setCitizenName(currentUser.name);
      if (currentUser.phone) setCitizenContact(currentUser.phone);
    }
  }, [currentUser]);

  const loadMyComplaints = async () => {
    if (!currentUser || currentUser.role === 'guest') {
      setMyTickets([]);
      return;
    }
    setMyTicketsLoading(true);
    setMyTicketsError('');
    try {
      const list = await fetchLiveGrievances();
      setMyTickets(Array.isArray(list) ? list : []);
    } catch (err) {
      setMyTicketsError(err?.message || 'Unable to load your complaints.');
    } finally {
      setMyTicketsLoading(false);
    }
  };

  useEffect(() => {
    if (Array.isArray(liveTickets) && liveTickets.length > 0) {
      setMyTickets(liveTickets);
    }
  }, [liveTickets]);

  const loadCitizenNotifications = async () => {
    if (!currentUser || currentUser.role === 'guest') {
      setNotifications([]);
      setNotifUnreadCount(0);
      return;
    }
    try {
      const res = await fetchNotifications();
      setNotifications(Array.isArray(res?.notifications) ? res.notifications : []);
      setNotifUnreadCount(Number(res?.unread_count || 0));
    } catch {
      // Non-fatal notification polling failure
    }
  };

  useEffect(() => {
    if (isGuest) {
      if (!['community', 'track', 'faq'].includes(portalTab)) {
        setPortalTab('community');
      }
      setMyTickets([]);
      setNotifications([]);
      setNotifUnreadCount(0);
    } else if (currentUser) {
      loadMyComplaints();
      loadCitizenNotifications();
      const timer = setInterval(loadCitizenNotifications, 15000);
      return () => clearInterval(timer);
    }
  }, [isGuest, currentUser?.user_id]);

  const handleGuestTrack = async (e) => {
    if (e) e.preventDefault();
    const gid = guestTrackId.trim();
    const digits = guestPhoneLast4.replace(/\D/g, '');
    setGuestTrackError('');
    setGuestTrackResult(null);
    if (!gid) {
      setGuestTrackError('Please enter your Grievance ID (e.g. GRV-LIVE-0001).');
      return;
    }
    if (digits.length !== 4) {
      setGuestTrackError('Please enter the exact last 4 digits of the registered phone number.');
      return;
    }
    setGuestTrackLoading(true);
    try {
      const res = await trackGuestGrievance(gid, digits);
      setGuestTrackResult(res);
    } catch (err) {
      setGuestTrackError(err?.message || 'Unable to verify ticket tracking details.');
    } finally {
      setGuestTrackLoading(false);
    }
  };

  // Photo Evidence & GPS Tagging
  const [photoPreview, setPhotoPreview] = useState(null);
  const [photoCategoryHint, setPhotoCategoryHint] = useState(null);
  const photoHintReqRef = useRef(0);
  const [gpsCoords, setGpsCoords] = useState(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsAddress, setGpsAddress] = useState('');
  const fileInputRef = useRef(null);

  const [extractedDraft, setExtractedDraft] = useState(null);
  const [trackingId, setTrackingId] = useState('');
  const [trackedTicket, setTrackedTicket] = useState(null);
  const [trackingLoading, setTrackingLoading] = useState(false);
  const [disputeReason, setDisputeReason] = useState('');
  const [showDisputeModal, setShowDisputeModal] = useState(false);
  const [submittedTicket, setSubmittedTicket] = useState(null);
  const [resubmitText, setResubmitText] = useState('');
  const [resubmitting, setResubmitting] = useState(false);
  const [resubmitNotice, setResubmitNotice] = useState(null);
  const [infoRequests, setInfoRequests] = useState([]);
  const [infoTextAnswers, setInfoTextAnswers] = useState({});
  const [infoPhotoAnswers, setInfoPhotoAnswers] = useState({});
  const [infoGpsAnswers, setInfoGpsAnswers] = useState({});
  const [infoGpsLoadingId, setInfoGpsLoadingId] = useState(null);
  const [infoSubmittingId, setInfoSubmittingId] = useState(null);
  const [infoActionMsg, setInfoActionMsg] = useState('');

  // Direct Citizen Report Edit & Channel-Specific Manage State
  const [isEditingReport, setIsEditingReport] = useState(false);
  const [managedChatbotTicket, setManagedChatbotTicket] = useState(null);
  const [managedFormTicket, setManagedFormTicket] = useState(null);
  const [editText, setEditText] = useState('');
  const [editTaluka, setEditTaluka] = useState('');
  const [editLocality, setEditLocality] = useState('');
  const [editPhoto, setEditPhoto] = useState(null);
  const [editGps, setEditGps] = useState(null);
  const [editGpsLoading, setEditGpsLoading] = useState(false);
  const [editSaving, setEditSaving] = useState(false);
  const [editMsg, setEditMsg] = useState('');
  const [editError, setEditError] = useState('');

  const loadTrackedInfoRequests = async (gid) => {
    if (!gid) {
      setInfoRequests([]);
      return;
    }
    try {
      const list = await fetchInfoRequests(gid);
      setInfoRequests(Array.isArray(list) ? list : []);
    } catch {
      setInfoRequests([]);
    }
  };

  useEffect(() => {
    if (trackedTicket?.grievance_id) {
      loadTrackedInfoRequests(trackedTicket.grievance_id);
    } else {
      setInfoRequests([]);
    }
  }, [trackedTicket?.grievance_id]);

  const handleInfoPhotoSelect = (reqId, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const isPdf = file.type === 'application/pdf' || file.name?.toLowerCase().endsWith('.pdf');
    const isImg = file.type?.startsWith('image/');
    if (!isPdf && !isImg) {
      notify({ type: 'error', message: 'Only image files or PDF documents are supported.' });
      e.target.value = '';
      return;
    }
    if (file.size >= 6 * 1024 * 1024) {
      notify({ type: 'error', message: 'Attachment size must be strictly less than 6 MB.' });
      e.target.value = '';
      return;
    }
    const reader = new FileReader();
    reader.onload = (ev) => {
      setInfoPhotoAnswers(prev => ({ ...prev, [reqId]: ev.target?.result || null }));
    };
    reader.readAsDataURL(file);
  };

  const handleInfoGpsTag = (reqId) => {
    if (!navigator.geolocation) {
      notify({ type: 'error', message: 'Geolocation is not supported by your browser.' });
      return;
    }
    setInfoGpsLoadingId(reqId);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        setInfoGpsAnswers(prev => ({
          ...prev,
          [reqId]: {
            lat,
            lng,
            accuracy: Math.round(pos.coords.accuracy),
            address: resolveNearestLandmark(lat, lng) || '',
          },
        }));
        setInfoGpsLoadingId(null);
      },
      (err) => {
        setInfoGpsLoadingId(null);
        notify({ type: 'warning', message: `Could not capture live GPS (${err.message}).` });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleAnswerInfoRequest = async (req) => {
    if (!trackedTicket) return;
    setInfoActionMsg('');
    const payload = { action: 'ANSWER' };
    if (req.type === 'PHOTO') {
      const p = infoPhotoAnswers[req.id];
      if (!p) {
        notify({ type: 'warning', message: 'Please upload a photo or PDF (< 6 MB) first.' });
        return;
      }
      payload.photo_url = p;
    } else if (req.type === 'GPS') {
      const g = infoGpsAnswers[req.id];
      if (!g) {
        notify({ type: 'warning', message: 'Please tag your live GPS location first.' });
        return;
      }
      payload.gps_latitude = g.lat;
      payload.gps_longitude = g.lng;
      payload.gps_address = g.address || undefined;
    } else if (req.type === 'LOCATION_TEXT') {
      const txt = (infoTextAnswers[req.id] || '').trim();
      if (!txt) {
        notify({ type: 'warning', message: 'Please enter the location details.' });
        return;
      }
      payload.location_text = txt;
    } else {
      const txt = (infoTextAnswers[req.id] || '').trim();
      if (!txt) {
        notify({ type: 'warning', message: 'Please enter the requested details.' });
        return;
      }
      payload.details_text = txt;
    }

    setInfoSubmittingId(req.id);
    try {
      const res = await respondToInfoRequest(trackedTicket.grievance_id, req.id, payload);
      if (res?.ticket) {
        setTrackedTicket(res.ticket);
        if (onTicketSubmitted) onTicketSubmitted(res.ticket);
      }
      setInfoTextAnswers(prev => { const n = { ...prev }; delete n[req.id]; return n; });
      setInfoPhotoAnswers(prev => { const n = { ...prev }; delete n[req.id]; return n; });
      setInfoGpsAnswers(prev => { const n = { ...prev }; delete n[req.id]; return n; });
      setInfoActionMsg('Response submitted and attached to your grievance.');
      notify({ type: 'success', message: 'Response sent to department officer.' });
      await loadTrackedInfoRequests(trackedTicket.grievance_id);
      await loadCitizenNotifications();
      await loadMyComplaints();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to submit response.' });
    } finally {
      setInfoSubmittingId(null);
    }
  };

  const handleDeclineInfoRequest = async (req) => {
    if (!trackedTicket) return;
    setInfoActionMsg('');
    setInfoSubmittingId(req.id);
    try {
      const res = await respondToInfoRequest(trackedTicket.grievance_id, req.id, { action: 'DECLINE' });
      if (res?.ticket) {
        setTrackedTicket(res.ticket);
      }
      setInfoActionMsg('Marked as unable to provide. Your ticket remains active.');
      notify({ type: 'info', message: 'Marked as unable to provide. Ticket stays active.' });
      await loadTrackedInfoRequests(trackedTicket.grievance_id);
      await loadCitizenNotifications();
      await loadMyComplaints();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to update request.' });
    } finally {
      setInfoSubmittingId(null);
    }
  };

  const openReportEditor = (ticketArg = null) => {
    const target = ticketArg || trackedTicket;
    if (!target) return;
    setEditText(target.original_text || target.original_complaint_text || target.complaint_text || '');
    setEditTaluka(target.broad_location_taluka || '');
    setEditLocality(target.broad_location_locality || '');
    setEditPhoto(null);
    setEditGps(
      target.gps_latitude != null && target.gps_longitude != null
        ? { lat: target.gps_latitude, lng: target.gps_longitude, address: target.gps_address || '' }
        : null
    );
    setEditError('');
    setEditMsg('');
    setIsEditingReport(true);
  };

  const resolveTicketRecord = async (ticketOrId) => {
    if (ticketOrId && typeof ticketOrId === 'object' && ticketOrId.grievance_id) {
      return ticketOrId;
    }
    const gid = String(ticketOrId || '').trim();
    if (!gid) return null;
    const found = myTickets.find((t) => t.grievance_id === gid);
    if (found) return found;
    try {
      return await fetchGrievanceById(gid);
    } catch {
      return null;
    }
  };

  const openTicketTrack = async (ticketOrId) => {
    const t = await resolveTicketRecord(ticketOrId);
    if (!t) return;
    setTrackingId(t.grievance_id);
    setTrackedTicket(t);
    setManagedFormTicket(null);
    setIsEditingReport(false);
    setPortalTab('citizen_track');
  };

  const openTicketManage = async (ticketOrId) => {
    const t = await resolveTicketRecord(ticketOrId);
    if (!t) return;
    setTrackingId(t.grievance_id);
    setTrackedTicket(t);
    if (t.status === 'Flagged - Spam Review') {
      setResubmitText(t.original_text || t.complaint_text || '');
    }
    if (t.data_origin === 'AI_CHATBOT') {
      setManagedFormTicket(null);
      setManagedChatbotTicket(t);
      setPortalTab('chatbot');
    } else {
      setManagedChatbotTicket(null);
      setManagedFormTicket(t);
      openReportEditor(t);
      setPortalTab('submit');
    }
  };

  const handleEditPhotoSelect = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const isPdf = file.type === 'application/pdf' || file.name?.toLowerCase().endsWith('.pdf');
    const isImg = file.type?.startsWith('image/');
    if (!isPdf && !isImg) {
      setEditError('Only image files or PDF documents are supported.');
      e.target.value = '';
      return;
    }
    if (file.size >= 6 * 1024 * 1024) {
      setEditError('Attachment size must be strictly less than 6 MB.');
      e.target.value = '';
      return;
    }
    setEditError('');
    const reader = new FileReader();
    reader.onload = (ev) => setEditPhoto(ev.target?.result || null);
    reader.readAsDataURL(file);
  };

  const handleCaptureEditGPS = () => {
    if (!navigator.geolocation) {
      setEditError('Geolocation is not supported by your browser.');
      return;
    }
    setEditError('');
    setEditGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        setEditGps({ lat, lng, address: resolveNearestLandmark(lat, lng, editTaluka || 'Nanded', 'Nanded') || '' });
        setEditGpsLoading(false);
      },
      (err) => {
        setEditGpsLoading(false);
        setEditError(`Could not capture GPS location (${err.message}).`);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleSaveCitizenEdit = async (e) => {
    e.preventDefault();
    if (!trackedTicket) return;
    setEditError('');
    setEditMsg('');
    const payload = {};
    const origExisting = (trackedTicket.original_text || trackedTicket.original_complaint_text || trackedTicket.complaint_text || '').trim();
    if (editText.trim() && editText.trim() !== origExisting) {
      payload.complaint_text = editText.trim();
    }
    if (editTaluka.trim() && editTaluka.trim() !== (trackedTicket.broad_location_taluka || '').trim()) {
      payload.broad_location_taluka = editTaluka.trim();
    }
    if (editLocality.trim() && editLocality.trim() !== (trackedTicket.broad_location_locality || '').trim()) {
      payload.broad_location_locality = editLocality.trim();
    }
    if (editPhoto) {
      payload.photo_url = editPhoto;
    }
    if (
      editGps &&
      (editGps.lat !== trackedTicket.gps_latitude || editGps.lng !== trackedTicket.gps_longitude)
    ) {
      payload.gps_latitude = editGps.lat;
      payload.gps_longitude = editGps.lng;
      if (editGps.address) payload.gps_address = editGps.address;
    }
    if (Object.keys(payload).length === 0) {
      setEditError('Modify description, location, photo, or GPS before saving.');
      return;
    }
    setEditSaving(true);
    try {
      const updated = await editCitizenGrievance(trackedTicket.grievance_id, payload);
      setTrackedTicket(updated);
      setIsEditingReport(false);
      setEditPhoto(null);
      setEditMsg('Report updated! The department officer has been notified.');
      if (onTicketSubmitted) onTicketSubmitted(updated);
      await loadMyComplaints();
      await loadCitizenNotifications();
    } catch (err) {
      setEditError(err?.message || 'Failed to update report.');
    } finally {
      setEditSaving(false);
    }
  };

  const recognitionRef = useRef(null);
  const speechCancelledRef = useRef(false);
  const complaintTextareaRef = useRef(null);
  const voiceRangeRef = useRef({ prefix: '', suffix: '', originalText: '' });

  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition || (navigator.mediaDevices?.getUserMedia && window.MediaRecorder)) {
      setSpeechSupported(true);
    }
    return () => {
      if (recognitionRef.current) {
        try { recognitionRef.current.stop(); } catch (e) {}
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        try { mediaRecorderRef.current.stop(); } catch (e) {}
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((tr) => tr.stop());
      }
    };
  }, []);

  // Feature C: Browser SpeechSynthesis Voice Confirmation
  const speakConfirmation = (ticket) => {
    if (!voiceResponseEnabled || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    try {
      window.speechSynthesis.cancel();
      const id = ticket?.grievance_id || 'GRV';
      const dept = ticket?.category || 'संबंधित';
      let text = '';
      let langCode = 'mr-IN';

      if (language === 'mr') {
        text = `तुमची तक्रार नोंदवली गेली आहे. तक्रार क्रमांक ${id}. ${dept} विभागाकडे पाठवण्यात आली आहे.`;
        langCode = 'mr-IN';
      } else if (language === 'hi') {
        text = `आपकी शिकायत दर्ज हो गई है। शिकायत संख्या ${id}। ${dept} विभाग को भेजी गई है।`;
        langCode = 'hi-IN';
      } else {
        text = `Your complaint has been registered. Complaint number ${id}. Assigned to ${dept} department.`;
        langCode = 'en-IN';
      }

      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = langCode;
      utterance.volume = Number(voiceVolume);
      utterance.rate = 0.95;
      window.speechSynthesis.speak(utterance);
    } catch (e) {
      console.warn('SpeechSynthesis error:', e);
    }
  };

  const applyDraftResponse = (res) => {
    if (!res) return null;
    const isSensitive = Boolean(res.sensitive_flag) || Boolean(res.identity_hiding_flag) || Boolean(fileAnonymously);
    const keepConfirmed =
      photoCategoryHint?.confirmed &&
      photoCategoryHint?.id &&
      !isSensitive;
    if (res.photo_category_hint_id && !isSensitive) {
      setPhotoCategoryHint((prev) => ({
        id: res.photo_category_hint_id,
        name: res.photo_category_hint_name || res.photo_category_hint_id,
        reason: res.photo_category_hint_reason || '',
        confirmed: Boolean(prev?.confirmed && prev?.id === res.photo_category_hint_id),
      }));
    } else if (isSensitive) {
      setPhotoCategoryHint(null);
    }
    const normalized = {
      ...res,
      description: res.description || res.original_text || inputText.trim(),
      category_id_suggestion: keepConfirmed ? photoCategoryHint.id : res.category_id_suggestion,
      category_name_suggestion: keepConfirmed
        ? photoCategoryHint.name
        : (res.category_name_suggestion || res.category_id_suggestion || 'General Grievance'),
      urgency: res.urgency || 'MEDIUM',
      missing_details: Array.isArray(res.missing_details) ? res.missing_details : [],
      detected_language: res.detected_language || language || 'en',
      ai_confidence: typeof res.ai_confidence === 'number' ? res.ai_confidence : 0.9,
      sensitive_flag: Boolean(res.sensitive_flag),
      identity_hiding_flag: Boolean(res.identity_hiding_flag),
    };
    setExtractedDraft(normalized);
    if (normalized.district_suggestion) setDistrict(normalized.district_suggestion);
    if (normalized.broad_location_taluka) setTaluka(normalized.broad_location_taluka);
    if (
      normalized.broad_location_locality &&
      normalized.broad_location_locality !== 'Main Ward Area' &&
      normalized.broad_location_locality !== 'District Area'
    ) {
      setPlaceProblem(normalized.broad_location_locality);
    }
    return normalized;
  };

  const handleStartRecording = async () => {
    setVoiceError(null);
    setVoiceSuccessNotice(null);
    setIntakeError(null);
    speechTranscriptRef.current = '';
    voiceRangeRef.current = captureVoiceSelection(complaintTextareaRef.current, inputText);

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        setVoiceError('Voice recording is not supported in this browser. Please type your complaint below.');
        return;
      }
      try {
        speechCancelledRef.current = false;
        audioChunksRef.current = [];
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaStreamRef.current = stream;
        const mimeType = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '';
        const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        mediaRecorderRef.current = recorder;

        recorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) {
            audioChunksRef.current.push(ev.data);
          }
        };

        recorder.onstop = async () => {
          setIsRecording(false);
          clearInterval(recordingTimerRef.current);
          if (mediaStreamRef.current) {
            mediaStreamRef.current.getTracks().forEach((tr) => tr.stop());
            mediaStreamRef.current = null;
          }
          if (speechCancelledRef.current) {
            speechCancelledRef.current = false;
            audioChunksRef.current = [];
            return;
          }
          const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || 'audio/webm' });
          audioChunksRef.current = [];
          if (!blob.size) {
            setVoiceError('No audio captured. Please speak clearly or type your complaint.');
            return;
          }
          setVoiceError(null);
          setIsGeminiProcessingVoice(true);
          try {
            const audioBase64 = await new Promise((resolve, reject) => {
              const reader = new FileReader();
              reader.onloadend = () => resolve(reader.result);
              reader.onerror = reject;
              reader.readAsDataURL(blob);
            });
            const res = await analyzeIntake({ audio_base64: audioBase64, language });
            const transcript = (res?.original_text || res?.description || '').trim();
            if (transcript) {
              const spliced = spliceVoiceSegment(voiceRangeRef.current, transcript);
              setInputText(spliced.text);
              setCaretPosition(complaintTextareaRef.current, spliced.cursorPos);
              applyDraftResponse(res);
              setVoiceSuccessNotice('Voice transcribed via audio intake - please check and edit before submitting');
            } else {
              setVoiceError('Audio could not be transcribed right now. Please type your complaint.');
            }
          } catch (intakeErr) {
            setVoiceError(intakeErr?.message || 'Audio transcription failed. Please type your complaint below.');
          } finally {
            setIsGeminiProcessingVoice(false);
          }
        };

        recorder.start();
        setIsRecording(true);
        setRecordingDuration(0);
        recordingTimerRef.current = setInterval(() => setRecordingDuration(prev => prev + 1), 1000);
        return;
      } catch (micErr) {
        setVoiceError(`Microphone access issue (${micErr.message || 'Unavailable'}). Please allow microphone access or type below.`);
        setIsRecording(false);
        return;
      }
    }

    try {
      const rec = new SpeechRecognition();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = language === 'mr' ? 'mr-IN' : language === 'hi' ? 'hi-IN' : 'en-IN';
      speechCancelledRef.current = false;

      rec.onresult = (event) => {
        const parts = [];
        for (let i = 0; i < event.results.length; i++) {
          const tr = event.results[i]?.[0]?.transcript;
          if (tr) parts.push(tr.trim());
        }
        const liveSegment = parts.join(' ').trim();
        speechTranscriptRef.current = liveSegment;
        if (liveSegment) {
          const spliced = spliceVoiceSegment(voiceRangeRef.current, liveSegment);
          setInputText(spliced.text);
        }
      };

      rec.onerror = (ev) => {
        if (ev?.error === 'not-allowed' || ev?.error === 'service-not-allowed') {
          setVoiceError('Microphone permission denied. Please allow microphone access or type your complaint.');
          setIsRecording(false);
          clearInterval(recordingTimerRef.current);
        }
      };

      rec.onend = async () => {
        setIsRecording(false);
        clearInterval(recordingTimerRef.current);
        if (speechCancelledRef.current) {
          speechCancelledRef.current = false;
          return;
        }
        const rawSegment = (speechTranscriptRef.current || '').trim();
        if (!rawSegment) {
          setInputText(voiceRangeRef.current.originalText);
          setVoiceError('No speech transcript detected. Please speak clearly or type your grievance.');
          return;
        }
        setVoiceError(null);
        setIsGeminiProcessingVoice(true);
        let finalSegment = rawSegment;
        try {
          const res = await cleanupVoiceTranscript(rawSegment, language);
          if (res?.cleaned_text && res.cleaned_text.trim()) {
            finalSegment = res.cleaned_text.trim();
          }
        } catch {
          finalSegment = rawSegment;
        } finally {
          const spliced = spliceVoiceSegment(voiceRangeRef.current, finalSegment);
          setInputText(spliced.text);
          setCaretPosition(complaintTextareaRef.current, spliced.cursorPos);
          setVoiceError(null);
          setVoiceSuccessNotice('Voice text - please check and correct before verifying');
          setIsGeminiProcessingVoice(false);
        }
      };

      recognitionRef.current = rec;
      rec.start();
      setIsRecording(true);
      setRecordingDuration(0);
      recordingTimerRef.current = setInterval(() => setRecordingDuration(prev => prev + 1), 1000);
    } catch (err) {
      setVoiceError(`Microphone access issue (${err.message || 'Unavailable'}). Please allow microphone access or type below.`);
      setIsRecording(false);
    }
  };

  const handleStopRecording = () => {
    clearInterval(recordingTimerRef.current);
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        setIsRecording(false);
      }
    } else if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop();
      } catch {
        setIsRecording(false);
      }
    } else {
      setIsRecording(false);
    }
  };

  const handleCancelRecording = () => {
    speechCancelledRef.current = true;
    clearInterval(recordingTimerRef.current);
    if (recognitionRef.current) {
      try { recognitionRef.current.stop(); } catch (e) {}
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try { mediaRecorderRef.current.stop(); } catch (e) {}
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((tr) => tr.stop());
      mediaStreamRef.current = null;
    }
    audioChunksRef.current = [];
    speechTranscriptRef.current = '';
    setInputText(voiceRangeRef.current.originalText);
    setIsRecording(false);
    setIsGeminiProcessingVoice(false);
  };

  const handleToggleVoice = () => {
    if (isRecording) {
      handleStopRecording();
    } else {
      handleStartRecording();
    }
  };

  const getLanguagePresets = () => {
    if (language === 'mr') {
      return [
        {
          label: '🚧 रस्ता खड्डा',
          text: 'नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे, वाहनांचा अपघात होत आहे. तात्काळ डांबरीकरण करावे.',
          taluka: 'Nanded'
        },
        {
          label: '💧 पाणी पुरवठा',
          text: 'मुखेड शहरात गेल्या ३ दिवसांपासून पिण्याचे पाणी आलेले नाही. नागरिकांचे हाल होत आहेत.',
          taluka: 'Mukhed'
        },
        {
          label: '🗑️ कचरा समस्या',
          text: 'देगलूर मुख्य बाजारपेठेत कचऱ्याचे ढीग साचले असून प्रचंड दुर्गंधी पसरली आहे. त्वरित स्वच्छता करा.',
          taluka: 'Degloor'
        },
        {
          label: '💡 पथदिवे बंद',
          text: 'कंधार बस स्टॉप परिसरातील सर्व पथदिवे बंद आहेत. रात्रीच्या वेळी अंधारामुळे अपघात होत आहेत.',
          taluka: 'Kandhar'
        }
      ];
    } else if (language === 'hi') {
      return [
        {
          label: '🚧 सड़क गड्ढा',
          text: 'नांदेड स्टेशन रोड पर बड़ा गड्ढा है, जिससे लगातार दुर्घटनाएं हो रही हैं। तत्काल मरम्मत की जाए।',
          taluka: 'Nanded'
        },
        {
          label: '💧 जल आपूर्ति',
          text: 'मुखेड शहर में पिछले ३ दिनों से पीने का पानी नहीं आया है। नागरिक परेशान हैं, जलापूर्ति शुरू करें।',
          taluka: 'Mukhed'
        },
        {
          label: '🗑️ कचरा ढेर',
          text: 'देगलूर मुख्य मार्ग पर कचरा जमा है और बदबू फैल रही है। स्वच्छता अभियान चलाया जाए।',
          taluka: 'Degloor'
        },
        {
          label: '💡 स्ट्रीट लाइट',
          text: 'कंधार बस स्टैंड के पास स्ट्रीट लाइट खराब है, रात में अंधेरा रहता है।',
          taluka: 'Kandhar'
        }
      ];
    } else {
      return [
        {
          label: '🚧 Road Pothole',
          text: 'Dangerous large pothole on Nanded Station Road causing severe vehicle damage and accidents.',
          taluka: 'Nanded'
        },
        {
          label: '💧 Water Supply',
          text: 'Drinking water supply interrupted in Mukhed for the past 3 days. Clean water needed urgently.',
          taluka: 'Mukhed'
        },
        {
          label: '🗑️ Garbage Overflow',
          text: 'Overflowing garbage heap on Degloor Main Bazaar road spreading foul smell. Please clean.',
          taluka: 'Degloor'
        },
        {
          label: '💡 Streetlights',
          text: 'Streetlights not functioning near Kandhar bus stand area, causing severe safety concerns at night.',
          taluka: 'Kandhar'
        }
      ];
    }
  };

  const loadScenario = (type) => {
    setSubmittedTicket(null);
    if (type === 'routine') {
      setLanguage('mr'); setInputText('नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे. सरकारी हॉस्पिटल समोर रस्ता खूप खराब झाला आहे आणि अपघात होत आहेत.'); setCitizenName('Ramesh Kumar'); setCitizenContact('9823012345');
    } else if (type === 'sensitive') {
      setLanguage('en'); setInputText('Urgent confidential report: child safety and protection concern near Bahadarpura school. Contact parent confidentially at 9876543210.'); setCitizenName('Suresh Patil'); setCitizenContact('9876543210');
    } else if (type === 'duplicate') {
      setLanguage('mr'); setInputText('स्टेशन रोडवर सरकारी हॉस्पिटल समोर रस्ता तुटला आहे आणि मोठा खड्डा आहे, त्वरित दुरुस्ती करावी.'); setCitizenName('Vijay Deshmukh'); setCitizenContact('9123456789');
    } else if (type === 'duplicate_hi') {
      setLanguage('hi'); setInputText('नांदेड स्टेशन रोड पर बड़ा गड्ढा है, सरकारी अस्पताल के सामने सड़क बहुत खराब हो गई है।'); setCitizenName('Rajesh Sharma'); setCitizenContact('9988776655');
    } else if (type === 'duplicate_en') {
      setLanguage('en'); setInputText('There is a large dangerous pothole on Station Road right in front of the government hospital entrance.'); setCitizenName('John Smith'); setCitizenContact('9876543212');
    }
  };

  const handlePhotoChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const isPdf = file.type === 'application/pdf' || file.name?.toLowerCase().endsWith('.pdf');
    const isImg = file.type?.startsWith('image/');
    if (!isPdf && !isImg) {
      setIntakeError('Only image files or PDF documents are allowed.');
      e.target.value = '';
      return;
    }
    if (file.size >= 6 * 1024 * 1024) {
      setIntakeError('Attachment size must be strictly less than 6 MB.');
      e.target.value = '';
      return;
    }
    setIntakeError(null);
    setPhotoCategoryHint(null);
    const reader = new FileReader();
    reader.onload = (event) => {
      const result = event.target?.result;
      setPhotoPreview(result);
      if (result && isImg && !fileAnonymously) {
        const reqId = ++photoHintReqRef.current;
        analyzeIntake({
          text: (inputText || '').trim() || undefined,
          language,
          photo_url: result,
          identity_hiding: false,
        })
          .then((res) => {
            if (photoHintReqRef.current !== reqId) return;
            if (res?.photo_category_hint_id && !res?.sensitive_flag && !res?.identity_hiding_flag) {
              setPhotoCategoryHint({
                id: res.photo_category_hint_id,
                name: res.photo_category_hint_name || res.photo_category_hint_id,
                reason: res.photo_category_hint_reason || '',
                confirmed: false,
              });
            }
          })
          .catch(() => {
            /* Skip silently if Gemini fails */
          });
      }
    };
    reader.readAsDataURL(file);
  };

  const handleCaptureGPS = () => {
    if (!navigator.geolocation) {
      setIntakeError('Geolocation is not supported by your browser. Please enter your Taluka & Locality below.');
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsLoading(false);
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        setGpsCoords({
          lat,
          lng,
          accuracy: Math.round(pos.coords.accuracy)
        });
        const resolvedAddress = resolveNearestLandmark(lat, lng, taluka, district);
        setGpsAddress(resolvedAddress);
        notify({ type: 'success', message: 'Live GPS location tagged.' });
      },
      (err) => {
        setGpsLoading(false);
        setIntakeError(`Could not capture live GPS (${err.message}). Please type your Taluka and Locality instead.`);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleAnalyzeDraft = async () => {
    const textToAnalyze = (inputText || '').trim();
    setIntakeError(null);
    if (!textToAnalyze) {
      setIntakeError('Please enter your complaint description or click the microphone to speak.');
      return;
    }

    setAnalyzing(true);
    try {
      const res = await analyzeIntake({
        text: textToAnalyze,
        language,
        photo_url: fileAnonymously ? null : photoPreview,
        identity_hiding: fileAnonymously,
      });
      if (!res || typeof res !== 'object') {
        throw new Error('Empty response from intake service.');
      }
      applyDraftResponse(res);
      setFormStep(3);
    } catch (err) {
      setIntakeError(`Draft analysis failed: ${err.message || 'Please check that the backend is running.'}`);
    } finally {
      setAnalyzing(false);
    }
  };

  const handleConfirmAndSubmit = async () => {
    if (!extractedDraft || submitting) return;
    setSubmitting(true);
    setIntakeError(null);
    try {
      const payload = {
        complaint_text: extractedDraft.original_text || inputText.trim(),
        citizen_name: fileAnonymously ? undefined : citizenName,
        citizen_contact: fileAnonymously ? undefined : citizenContact,
        category_id: extractedDraft.category_id_suggestion,
        district: district.trim() || extractedDraft.district_suggestion || 'Nanded',
        broad_location_taluka: taluka.trim() || extractedDraft.broad_location_taluka || 'Unspecified',
        broad_location_locality: placeProblem.trim() || extractedDraft.broad_location_locality || 'District Area',
        priority: extractedDraft.urgency,
        identity_hiding: fileAnonymously,
        sms_whatsapp_opt_in: smsWhatsappOptIn,
        photo_url: fileAnonymously ? null : photoPreview,
        gps_latitude: fileAnonymously ? null : (gpsCoords?.lat || null),
        gps_longitude: fileAnonymously ? null : (gpsCoords?.lng || null),
        gps_address: fileAnonymously ? undefined : (gpsAddress || `${placeProblem || ''}, ${taluka || ''}, ${district || ''}`.replace(/^[\s,]+|[\s,]+$/g, ''))
      };
      const created = await submitGrievance(payload);
      setExtractedDraft(null);
      setFormStep(1);
      setInputText('');
      photoHintReqRef.current += 1;
      setPhotoPreview(null);
      setPhotoCategoryHint(null);
      setGpsCoords(null);
      setGpsAddress('');
      setPlaceProblem('');
      setFileAnonymously(false);
      setSmsWhatsappOptIn(true);
      setTrackingId(created.grievance_id);
      setTrackedTicket(created);
      setSubmittedTicket(created);
      setReceiptGrievanceId(created.grievance_id);
      if (created.status === 'Flagged - Spam Review') {
        setResubmitText(created.original_text || created.complaint_text || '');
      }
      speakConfirmation(created);
      notify({ type: 'success', message: `Complaint ${created.grievance_id} registered!` });
      if (onTicketSubmitted) onTicketSubmitted(created);
      loadMyComplaints();
    } catch (err) {
      setIntakeError(`Failed to submit grievance: ${err.message || 'Please check that the backend is running.'}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleTrackTicket = async (idToTrack = trackingId) => {
    if (!idToTrack.trim()) return;
    setTrackingLoading(true);
    setResubmitNotice(null);
    try {
      const res = await fetchGrievanceById(idToTrack.trim());
      setTrackedTicket(res);
      if (res?.status === 'Flagged - Spam Review') {
        setResubmitText(res.original_text || res.complaint_text || '');
      }
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Grievance ticket not found. Please check the ID.' });
    }
    finally { setTrackingLoading(false); }
  };

  const handleResubmitFlagged = async () => {
    if (!trackedTicket || !resubmitText.trim()) return;
    setResubmitting(true);
    setResubmitNotice(null);
    try {
      const updated = await resubmitFlaggedGrievance(trackedTicket.grievance_id, {
        complaint_text: resubmitText.trim(),
        broad_location_taluka: trackedTicket.broad_location_taluka,
        broad_location_locality: trackedTicket.broad_location_locality,
      });
      setTrackedTicket(updated);
      setSubmittedTicket(updated);
      if (updated.status === 'Flagged - Spam Review') {
        setResubmitNotice(updated.spam_reason || updated.message || 'Still flagged for review.');
      } else {
        setResubmitNotice('Your edited complaint passed review and has been routed.');
      }
      if (onTicketSubmitted) onTicketSubmitted(updated);
      loadMyComplaints();
    } catch (err) {
      setResubmitNotice(err?.message || 'Failed to resubmit complaint.');
    } finally {
      setResubmitting(false);
    }
  };

  const toPlainCitizenStatus = (ticket) => {
    if (!ticket) return 'Received';
    const st = (ticket.status || '').trim();
    const dept = ticket.category ? `${ticket.category} Dept` : 'Department';
    if (st === 'Resolved' || st === 'Closed') return 'Confirmed fixed';
    if (st === 'Resolved - awaiting citizen confirmation' || st === 'Proposed Resolved' || st === 'AUTO_RESOLVED') {
      return 'Fixed — please confirm';
    }
    if (st === 'Flagged - Spam Review') return 'Needs your clarification';
    if (st === 'Pending Review') return 'Held for officer review';
    if (st.includes('Dispute') || st.includes('Reopen')) return 'Reopened for priority review';
    if ((ticket.open_info_requests_count || 0) > 0) return 'Officer asked a question';
    if (st === 'Assigned') return `Assigned to ${dept}`;
    if (st === 'In Progress' || st === 'Under Review') return 'Being worked on';
    return st || 'Received';
  };

  const formatPlainSlaText = (ticket) => {
    if (!ticket?.sla_due_date) return 'Target response window active';
    if (ticket.is_overdue) return `Expected by ${ticket.sla_due_date} (Target date passed — prioritized)`;
    const dueMs = Date.parse(ticket.sla_due_date);
    if (!Number.isNaN(dueMs)) {
      const diffDays = Math.ceil((dueMs - Date.now()) / (1000 * 60 * 60 * 24));
      if (diffDays === 0) return `Expected by ${ticket.sla_due_date} (Due today)`;
      if (diffDays === 1) return `Expected by ${ticket.sla_due_date} (1 day left)`;
      if (diffDays > 1) return `Expected by ${ticket.sla_due_date} (${diffDays} days left)`;
    }
    return `Expected resolution by ${ticket.sla_due_date}`;
  };

  const handleDisputeResolution = async () => {
    if (!trackedTicket || !disputeReason.trim()) return;
    try {
      const updated = await updateGrievanceStatus(trackedTicket.grievance_id, {
        status: 'Disputed', actor: 'CITIZEN', dispute_reason: disputeReason
      });
      setTrackedTicket(updated);
      setShowDisputeModal(false);
      setDisputeReason('');
      notify({ type: 'success', message: `Reopened (+1 star, now ${updated.stars || 1}/5 stars) with a new SLA deadline.` });
      if (onTicketSubmitted) onTicketSubmitted(updated);
      loadMyComplaints();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to log dispute.' });
    }
  };

  const handleConfirmResolution = async () => {
    if (!trackedTicket) return;
    const { confirmed } = await confirmAction({
      title: 'Confirm Problem Fixed',
      message: `Confirm that complaint ${trackedTicket.grievance_id} has been resolved to your satisfaction?`,
      confirmLabel: 'Yes, it is fixed',
      cancelLabel: 'Not yet',
      tone: 'success',
    });
    if (!confirmed) return;
    try {
      const updated = await updateGrievanceStatus(trackedTicket.grievance_id, {
        status: 'Resolved', actor: 'CITIZEN', citizen_feedback: 'Confirmed fixed by citizen'
      });
      setTrackedTicket(updated);
      notify({ type: 'success', message: 'Thank you! Complaint confirmed fixed and closed.' });
      if (onTicketSubmitted) onTicketSubmitted(updated);
      loadMyComplaints();
    } catch (err) {
      notify({ type: 'error', message: err?.message || 'Failed to confirm resolution.' });
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5 sm:space-y-6 pb-12">

      {/* ── Sub-Navigation Tabs ── */}
      {isGuest && (
        <div className="bg-amber-50 border border-amber-300 rounded-xl px-4 py-3 text-sm text-amber-950 flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong>Guest Read-Only Mode:</strong> Browse the Community Feed, read FAQs, or track a ticket using its ID and last 4 phone digits.
          </span>
        </div>
      )}

      <nav aria-label="Citizen portal sections" className="flex flex-wrap items-center gap-1.5 border border-slate-300 bg-white p-2 rounded-2xl shadow-xs">
        {!isGuest && (
          <>
            <button
              type="button"
              onClick={() => setPortalTab('home')}
              className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
                portalTab === 'home'
                  ? 'bg-slate-900 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <Home size={16} />
              <span>{t('home')}</span>
            </button>

            <button
              type="button"
              onClick={() => setPortalTab('chatbot')}
              className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
                portalTab === 'chatbot'
                  ? 'bg-blue-800 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <Bot size={16} />
              <span>{t('chatbotTab')}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                setManagedFormTicket(null);
                setPortalTab('submit');
              }}
              className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
                portalTab === 'submit'
                  ? 'bg-blue-800 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <FileCheck size={16} />
              <span>{t('standardFormTab')}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                setPortalTab('my_complaints');
                loadMyComplaints();
              }}
              className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
                portalTab === 'my_complaints'
                  ? 'bg-blue-800 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <FileText size={16} />
              <span>{t('myComplaints')} ({myTickets.length})</span>
            </button>

            <button
              type="button"
              onClick={() => setPortalTab('citizen_track')}
              className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
                portalTab === 'citizen_track'
                  ? 'bg-blue-800 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              <Clock size={16} />
              <span>{t('trackComplaintTab')}</span>
            </button>
          </>
        )}

        <button
          type="button"
          onClick={() => setPortalTab('community')}
          className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
            portalTab === 'community'
              ? 'bg-blue-800 text-white shadow-xs'
              : 'text-slate-700 hover:bg-slate-100'
          }`}
        >
          <ThumbsUp size={16} />
          <span>{t('communityFeed')}</span>
        </button>

        {isGuest && (
          <button
            type="button"
            onClick={() => setPortalTab('track')}
            className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
              portalTab === 'track'
                ? 'bg-blue-800 text-white shadow-xs'
                : 'text-slate-700 hover:bg-slate-100'
            }`}
          >
            <Clock size={16} />
            <span>{t('trackTicketTab')}</span>
          </button>
        )}

        <button
          type="button"
          onClick={() => setPortalTab('faq')}
          className={`min-h-[44px] flex items-center gap-2 px-3.5 py-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer ${
            portalTab === 'faq'
              ? 'bg-blue-800 text-white shadow-xs'
              : 'text-slate-700 hover:bg-slate-100'
          }`}
        >
          <HelpCircle size={16} />
          <span>{t('faq')}</span>
        </button>
      </nav>

      {/* ── Citizen Home (One-tap Guided Entry + Recent Complaints + Alerts) ── */}
      {!isGuest && portalTab === 'home' ? (
        <div className="space-y-6">
          <div className="bg-slate-900 rounded-2xl p-5 sm:p-7 text-white border border-slate-800 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-amber-400">
                  {t('demoStrip')} · Nanded District
                </p>
                <h1 className="text-xl sm:text-2xl font-extrabold mt-1">
                  {t('citizenGreeting')}, {currentUser?.name || citizenName || t('citizen')}
                </h1>
                <p className="text-sm text-slate-300 mt-1">
                  {t('citizenHomeSub')}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowCitizenAccountModal(true)}
                className="min-h-[44px] px-4 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-xs sm:text-sm font-bold text-white cursor-pointer self-start"
              >
                {t('myAccount')}
              </button>
            </div>

            {/* Single Dominant Primary Action: File a Complaint */}
            <button
              type="button"
              onClick={() => {
                setManagedFormTicket(null);
                setSubmittedTicket(null);
                setFormStep(1);
                setPortalTab('submit');
              }}
              className="w-full min-h-[112px] p-6 rounded-2xl bg-accent-700 hover:bg-accent-800 text-left text-white border border-accent-600 transition cursor-pointer flex items-center justify-between gap-4 shadow-sm"
            >
              <div className="space-y-1">
                <span className="text-xl sm:text-2xl font-bold block">{t('fileComplaintTitle')}</span>
                <span className="text-sm text-teal-50 block">{t('fileComplaintDesc')}</span>
                <span className="text-xs text-teal-100 block pt-0.5">
                  {t('fileComplaintReassure')}
                </span>
              </div>
              <div className="w-12 h-12 rounded-xl bg-white/15 flex items-center justify-center flex-shrink-0">
                <Mic className="w-6 h-6" aria-hidden="true" />
              </div>
            </button>

            {/* Secondary Actions */}
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={() => {
                  if (!trackedTicket && myTickets.length > 0) {
                    setTrackedTicket(myTickets[0]);
                    setTrackingId(myTickets[0].grievance_id);
                  }
                  setPortalTab('citizen_track');
                }}
                className="min-h-[44px] px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-600 text-xs sm:text-sm font-bold text-white cursor-pointer inline-flex items-center gap-2"
              >
                <Clock size={16} className="text-slate-300" aria-hidden="true" />
                <span>{t('trackComplaintTitle')}</span>
              </button>
              <button
                type="button"
                onClick={() => setPortalTab('chatbot')}
                className="min-h-[44px] px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-bold text-slate-100 cursor-pointer inline-flex items-center gap-2"
              >
                <Bot size={16} className="text-blue-400" aria-hidden="true" />
                <span>{t('openAiAssistant')}</span>
              </button>
              <button
                type="button"
                onClick={() => setPortalTab('community')}
                className="min-h-[44px] px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-bold text-slate-100 cursor-pointer inline-flex items-center gap-2"
              >
                <ThumbsUp size={16} className="text-slate-300" aria-hidden="true" />
                <span>{t('browseCommunityFeed')}</span>
              </button>
            </div>
          </div>

          {/* Unread Officer Alerts on Home */}
          {notifications.length > 0 && (
            <div className={`rounded-2xl border p-4 sm:p-5 space-y-3 ${
              notifUnreadCount > 0 ? 'bg-amber-50 border-amber-300' : 'bg-blue-50/70 border-blue-200'
            }`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Bell size={18} className={notifUnreadCount > 0 ? 'text-amber-800' : 'text-blue-800'} />
                  <h2 className="text-sm sm:text-base font-bold text-slate-900">
                    {t('officerUpdatesTitle')}
                  </h2>
                  {notifUnreadCount > 0 && (
                    <span className="px-2.5 py-0.5 rounded-full bg-amber-700 text-white text-xs font-bold">
                      {notifUnreadCount} {t('actionNeededSuffix')}
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  onClick={loadCitizenNotifications}
                  className="min-h-[44px] px-3 text-xs sm:text-sm font-bold text-blue-900 hover:underline cursor-pointer"
                >
                  {t('refresh')}
                </button>
              </div>
              <div className="space-y-2">
                {notifications.slice(0, 3).map((n) => (
                  <div key={n.id} className="p-3 bg-white rounded-xl border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-bold text-xs text-blue-900 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded">
                          {n.grievance_id}
                        </span>
                        <span className="text-sm font-bold text-slate-900">{n.title}</span>
                      </div>
                      <p className="text-xs sm:text-sm text-slate-700 mt-1">{n.message}</p>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <button
                        type="button"
                        onClick={() => openTicketTrack(n.grievance_id)}
                        className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-100 border border-slate-300 text-slate-900 rounded-xl text-xs font-bold cursor-pointer"
                      >
                        {t('track')}
                      </button>
                      <button
                        type="button"
                        onClick={() => openTicketManage(n.grievance_id)}
                        className="min-h-[44px] px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold cursor-pointer"
                      >
                        {t('respondEdit')}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Short List of Recent Complaints with Plain-Language Status */}
          <div className="bg-white rounded-2xl border border-slate-300 p-5 sm:p-6 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
              <div>
                <h2 className="text-base sm:text-lg font-bold text-slate-900">{t('recentComplaints')}</h2>
                <p className="text-xs sm:text-sm text-slate-600">{t('recentComplaintsSub')}</p>
              </div>
              <button
                type="button"
                onClick={() => { setPortalTab('my_complaints'); loadMyComplaints(); }}
                className="min-h-[44px] px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-900 rounded-xl text-xs sm:text-sm font-bold cursor-pointer"
              >
                View All ({myTickets.length})
              </button>
            </div>

            {myTicketsLoading && myTickets.length === 0 ? (
              <div className="py-10 text-center text-sm font-semibold text-slate-600">Loading recent complaints...</div>
            ) : myTickets.length === 0 ? (
              <div className="py-10 text-center space-y-3">
                <p className="text-base font-bold text-slate-800">You have not filed any complaints yet.</p>
                <p className="text-sm text-slate-600">Tap &ldquo;File a Complaint&rdquo; above to report your first civic issue.</p>
              </div>
            ) : (
              <div className="space-y-3">
                {myTickets.slice(0, 3).map((tItem) => (
                  <div key={tItem.grievance_id} className="p-4 rounded-xl border border-slate-200 bg-slate-50 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-bold text-xs text-blue-900 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded">
                          {tItem.grievance_id}
                        </span>
                        <StatusBadge ticket={tItem} />
                        {tItem.sla_breach_risk && <StatusBadge variant="sla_breach_risk" />}
                      </div>
                      <p className="text-sm font-semibold text-slate-900 line-clamp-2">
                        {tItem.original_text || tItem.original_complaint_text || tItem.complaint_text}
                      </p>
                      <p className="text-xs text-slate-600">
                        {tItem.broad_location_taluka || 'Nanded'} · {formatPlainSlaText(tItem)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <button
                        type="button"
                        onClick={() => openTicketTrack(tItem)}
                        className="min-h-[44px] px-4 py-2 bg-white hover:bg-slate-100 border border-slate-300 text-slate-900 rounded-xl text-xs sm:text-sm font-bold cursor-pointer"
                      >
                        Track
                      </button>
                      <button
                        type="button"
                        onClick={() => openTicketManage(tItem)}
                        className="min-h-[44px] px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs sm:text-sm font-bold cursor-pointer"
                      >
                        Manage
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : !isGuest && portalTab === 'chatbot' ? (
        <CitizenChatbot
          currentUser={currentUser}
          currentCitizen={{ name: citizenName, phone: citizenContact, taluka, district }}
          categories={categories}
          managedTicket={managedChatbotTicket}
          onClearManagedTicket={() => setManagedChatbotTicket(null)}
          onTrackTicket={(t) => openTicketTrack(t)}
          onTicketUpdated={(t) => {
            if (!t) return;
            setTrackedTicket(t);
            setManagedChatbotTicket(t);
            if (onTicketSubmitted) onTicketSubmitted(t);
            loadMyComplaints();
            loadCitizenNotifications();
          }}
          onComplaintSubmitted={(t) => {
            if (onTicketSubmitted) onTicketSubmitted(t);
            setTrackedTicket(t);
            setSubmittedTicket(t);
            setReceiptGrievanceId(t?.grievance_id);
            loadMyComplaints();
          }}
        />
      ) : !isGuest && portalTab === 'citizen_track' ? (
        <div className="bg-white rounded-2xl border border-slate-300 p-6 shadow-xs space-y-5 max-w-4xl mx-auto">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-200">
            <div>
              <h2 className="font-bold text-slate-900 text-base flex items-center gap-2">
                <Clock className="w-5 h-5 text-blue-800" />
                <span>{t('trackHeading')}</span>
              </h2>
              <p className="text-xs text-slate-600 mt-0.5">
                {t('trackSub')}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={trackingId}
                onChange={(e) => setTrackingId(e.target.value)}
                placeholder={t('enterGrievanceIdPlaceholder')}
                className="px-3 py-2 border border-slate-300 rounded-lg text-xs font-mono font-bold uppercase outline-none focus:ring-2 focus:ring-blue-600"
              />
              <button
                type="button"
                onClick={() => handleTrackTicket(trackingId)}
                disabled={trackingLoading}
                className="min-h-[44px] px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold cursor-pointer"
              >
                {trackingLoading ? t('loading') : t('track')}
              </button>
            </div>
          </div>

          {!trackedTicket ? (
            <div className="py-12 text-center space-y-2 text-xs text-slate-600">
              <p className="font-semibold text-slate-700">{t('selectComplaintEmpty')}</p>
              <button
                type="button"
                onClick={() => { setPortalTab('my_complaints'); loadMyComplaints(); }}
                className="min-h-[44px] px-3.5 py-2 bg-blue-50 text-blue-800 border border-blue-200 rounded-lg font-bold cursor-pointer"
              >
                {t('goToMyComplaints')}
              </button>
            </div>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-bold text-sm text-blue-950 bg-blue-50 border border-blue-200 px-2.5 py-1 rounded">
                    {trackedTicket.grievance_id}
                  </span>
                  <span className="px-2.5 py-1 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-bold text-xs">
                    {'★'.repeat(trackedTicket.stars || 1)}{'☆'.repeat(Math.max(0, 5 - (trackedTicket.stars || 1)))} ({trackedTicket.stars || 1}/5)
                  </span>
                  <span className="px-2.5 py-1 rounded border border-slate-200 bg-slate-50 text-slate-700 font-semibold text-xs">
                    Filed via: {trackedTicket.data_origin === 'AI_CHATBOT' ? 'AI Chatbot' : 'Standard Form'}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge ticket={trackedTicket} size="md" />
                  {trackedTicket.sla_breach_risk && <StatusBadge variant="sla_breach_risk" />}
                  <button
                    type="button"
                    onClick={() => openTicketManage(trackedTicket)}
                    className="min-h-[44px] px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold cursor-pointer"
                  >
                    {t('manageComplaintBtn')}
                  </button>
                </div>
              </div>

              <ProgressStepper ticket={trackedTicket} compact />

              {(trackedTicket.sensitive || trackedTicket.identity_hiding) && (
                <div className="p-3.5 rounded-xl bg-blue-50 border border-blue-200 text-blue-950 text-xs sm:text-sm font-semibold flex items-start gap-2.5">
                  <ShieldAlert className="w-5 h-5 text-blue-800 flex-shrink-0 mt-0.5" />
                  <span>
                    <strong>Your identity is protected.</strong> Your name, contact number, photo, and exact street location are redacted from public feeds, cluster views, and developer diagnostics.
                  </span>
                </div>
              )}

              {trackedTicket.status === 'Flagged - Spam Review' && (
                <div className="p-4 rounded-xl bg-amber-50 border border-amber-300 text-amber-950 text-xs sm:text-sm space-y-2">
                  <p className="font-bold">This complaint needs a little more detail before routing.</p>
                  <p>
                    {trackedTicket.spam_reason || 'Our intake check flagged this submission for clarification. Your complaint has not been deleted — simply edit the description with the issue and street/landmark to send it straight to the department.'}
                  </p>
                  <button
                    type="button"
                    onClick={() => openTicketManage(trackedTicket)}
                    className="min-h-[44px] px-4 py-2 bg-amber-700 hover:bg-amber-800 text-white rounded-xl font-bold text-xs cursor-pointer"
                  >
                    {t('editResubmitBtn')}
                  </button>
                </div>
              )}

              {trackedTicket.status === 'Pending Review' && !trackedTicket.sensitive && (
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-950 text-xs sm:text-sm">
                  <strong>Held for officer review:</strong> A duty officer is verifying the details before field assignment. You will be notified if any extra detail is needed.
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-200 text-sm">
                <div>
                  <span className="text-xs text-slate-600 block">{t('deptCategoryLabel')}</span>
                  <strong className="text-slate-900">{trackedTicket.category} {trackedTicket.subcategory ? `· ${trackedTicket.subcategory}` : ''}</strong>
                </div>
                <div>
                  <span className="text-xs text-slate-600 block">{t('locationLabel')}</span>
                  <strong className="text-slate-900">{trackedTicket.broad_location_taluka}{trackedTicket.broad_location_locality ? `, ${trackedTicket.broad_location_locality}` : ''}</strong>
                </div>
                <div>
                  <span className="text-xs text-slate-600 block">{t('expectedWindowLabel')}</span>
                  <strong className="text-slate-900">{formatPlainSlaText(trackedTicket)}</strong>
                </div>
              </div>

              {(trackedTicket.status === 'Resolved - awaiting citizen confirmation' || trackedTicket.status === 'Proposed Resolved') && (
                <div className="p-4 rounded-xl bg-teal-50 border-2 border-teal-300 space-y-3">
                  <p className="text-sm font-bold text-teal-950">
                    {t('confirmFixPrompt')}
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <button
                      type="button"
                      onClick={handleConfirmResolution}
                      className="min-h-[48px] px-4 py-2.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl font-bold text-sm cursor-pointer"
                    >
                      {t('yesFixed')}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowDisputeModal(true)}
                      className="min-h-[48px] px-4 py-2.5 bg-white hover:bg-rose-50 text-rose-800 border-2 border-rose-400 rounded-xl font-bold text-sm cursor-pointer"
                    >
                      {t('noNotFixed')}
                    </button>
                  </div>
                </div>
              )}

              <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200">
                <span className="text-xs font-bold text-slate-600 uppercase block mb-1">{t('originalSubmittedLabel')}</span>
                <p className="text-sm text-slate-900 font-medium italic leading-relaxed">
                  &ldquo;{trackedTicket.original_text || trackedTicket.original_complaint_text || trackedTicket.complaint_text}&rdquo;
                </p>
              </div>

              {(trackedTicket.incident_group_id || trackedTicket.suggested_incident_id) && (
                <div className="bg-blue-50 p-3.5 rounded-xl border border-blue-200 flex items-center justify-between flex-wrap gap-2 text-xs sm:text-sm">
                  <span className="text-blue-900 font-bold flex items-center gap-1.5">
                    <Users className="w-4 h-4 text-blue-700" />
                    <span>
                      {Number(trackedTicket.other_reporters_count || 0) > 0
                        ? `${trackedTicket.other_reporters_count} other ${Number(trackedTicket.other_reporters_count) === 1 ? 'citizen' : 'citizens'} reported the same issue; you are in the same group`
                        : 'Consolidated Incident Group'}
                    </span>
                  </span>
                  <span className="font-mono font-bold text-blue-950">{trackedTicket.incident_group_id || trackedTicket.suggested_incident_id}</span>
                </div>
              )}

              {trackedTicket.resolution_text && (
                <div className="bg-emerald-50 p-3.5 rounded-xl border border-emerald-200 text-sm">
                  <span className="text-emerald-900 font-bold block mb-0.5">
                    {trackedTicket.ai_auto_closed ? 'AI-Suggested Resolution:' : 'Official Department Resolution:'}
                  </span>
                  <p className="text-emerald-950 font-medium">{trackedTicket.resolution_text}</p>
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => { setReceiptGrievanceId(trackedTicket.grievance_id); setShowReceiptModal(true); }}
                  className="min-h-[44px] px-4 py-2 bg-blue-900 hover:bg-blue-800 text-white rounded-xl font-bold text-xs sm:text-sm flex items-center gap-1.5 cursor-pointer"
                >
                  <FileText size={15} />
                  <span>View Receipt &amp; QR</span>
                </button>
                <button
                  type="button"
                  onClick={() => openTicketManage(trackedTicket)}
                  className="min-h-[44px] px-4 py-2 bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-900 rounded-xl font-bold text-xs sm:text-sm flex items-center gap-1.5 cursor-pointer"
                >
                  <Edit3 size={15} />
                  <span>Open in {trackedTicket.data_origin === 'AI_CHATBOT' ? 'AI Chatbot' : 'Standard Form'} to Manage</span>
                </button>
              </div>

              <div className="pt-3 border-t border-slate-200">
                <ComplaintTimeline
                  grievanceId={trackedTicket.grievance_id}
                  role="citizen"
                  currentStatus={trackedTicket.status || ''}
                />
              </div>
            </div>
          )}
        </div>
      ) : !isGuest && portalTab === 'my_complaints' ? (
        <div className="bg-white rounded-2xl border border-slate-300 p-6 shadow-xs space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-200">
            <div>
              <h2 className="text-base font-bold text-slate-900">
                {t('myComplaints')} ({myTickets.length})
              </h2>
              <p className="text-xs text-slate-600 mt-0.5">
                All grievances submitted from your citizen account (including pending, grouped, flagged, and resolved cases).
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={mySearchQuery}
                onChange={(e) => setMySearchQuery(e.target.value)}
                placeholder="Search ID, category, taluka..."
                className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg outline-none focus:ring-2 focus:ring-blue-600"
              />
              <select
                value={myStatusFilter}
                onChange={(e) => setMyStatusFilter(e.target.value)}
                className="px-3 py-1.5 text-xs font-semibold border border-slate-300 rounded-lg bg-white"
              >
                <option value="ALL">All Statuses</option>
                <option value="In Progress">In Progress</option>
                <option value="Pending Review">Pending Review</option>
                <option value="Flagged - Spam Review">Flagged - Spam Review</option>
                <option value="Resolved - awaiting citizen confirmation">Awaiting Confirmation</option>
                <option value="Resolved">Resolved</option>
              </select>
              <button
                type="button"
                onClick={loadMyComplaints}
                disabled={myTicketsLoading}
                className="p-2 border border-slate-300 rounded-lg bg-slate-50 hover:bg-slate-100 cursor-pointer"
                title="Refresh My Complaints"
              >
                <RefreshCw size={14} className={myTicketsLoading ? 'animate-spin' : ''} />
              </button>
            </div>
          </div>

          {myTicketsError && (
            <div className="p-3 bg-rose-50 border border-rose-300 rounded-xl text-xs font-semibold text-rose-900">
              {myTicketsError}
            </div>
          )}

          {myTicketsLoading && myTickets.length === 0 ? (
            <div className="py-12 text-center text-xs font-semibold text-slate-500">
              Loading your complaints...
            </div>
          ) : (() => {
            const q = mySearchQuery.trim().toLowerCase();
            const filteredMine = myTickets.filter((t) => {
              const statusOk = myStatusFilter === 'ALL' || (t.status || '').toLowerCase() === myStatusFilter.toLowerCase();
              const textOk = !q || [t.grievance_id, t.category, t.broad_location_taluka, t.broad_location_locality, t.original_text, t.complaint_text]
                .some(v => String(v || '').toLowerCase().includes(q));
              return statusOk && textOk;
            });
            if (filteredMine.length === 0) {
              return (
                <div className="py-12 text-center text-xs text-slate-500">
                  No complaints match this filter yet.
                </div>
              );
            }
            return (
              <div className="space-y-3">
                {filteredMine.map((t) => {
                  const otherCnt = Number(t.other_reporters_count || 0);
                  return (
                    <div key={t.grievance_id} className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-bold text-xs text-blue-900 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded">
                            {t.grievance_id}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-semibold text-slate-700 inline-flex items-center gap-1">
                            {t.data_origin === 'AI_CHATBOT' ? <Bot size={11} className="text-blue-700" /> : <FileCheck size={11} className="text-emerald-700" />}
                            <span>{t.data_origin === 'AI_CHATBOT' ? 'AI Chatbot' : 'Standard Form'}</span>
                          </span>
                          <span className="text-xs font-bold text-slate-900">{t.category || 'Civic Grievance'}</span>
                          <span className="text-[11px] text-slate-500">{t.broad_location_taluka || ''} {t.broad_location_locality ? `· ${t.broad_location_locality}` : ''}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge ticket={t} />
                          {t.sla_breach_risk && <StatusBadge variant="sla_breach_risk" />}
                          <button
                            type="button"
                            onClick={() => openTicketTrack(t)}
                            className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-slate-100 text-slate-900 border border-slate-300 rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
                          >
                            <Clock size={14} className="text-blue-700" />
                            <span>Track</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => openTicketManage(t)}
                            className="min-h-[44px] px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
                          >
                            <Edit3 size={14} />
                            <span>Manage</span>
                          </button>
                        </div>
                      </div>
                      <p className="text-xs text-slate-800 leading-relaxed">
                        {t.original_text || t.original_complaint_text || t.complaint_text}
                      </p>
                      <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-600">
                        <span>Department: <strong>{getDepartmentName(t, departments, 'Pending')}</strong></span>
                        <span>Submitted: <strong>{t.submission_date}</strong></span>
                        <span>Priority: <strong>{t.priority}</strong></span>
                        {t.sla_due_date && <span>Target SLA: <strong>{t.sla_due_date}</strong></span>}
                        {(t.incident_group_id || t.suggested_incident_id) && otherCnt > 0 && (
                          <span className="text-blue-800 font-semibold">
                            {otherCnt} other {otherCnt === 1 ? 'citizen' : 'citizens'} reported the same issue; you are in the same group
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })()}
        </div>
      ) : portalTab === 'track' ? (
        <div className="bg-white rounded-2xl border border-slate-300 p-6 shadow-xs space-y-5 max-w-2xl mx-auto">
          <div>
            <h2 className="font-bold text-slate-900 text-base flex items-center gap-2">
              <Clock className="w-5 h-5 text-blue-800" />
              <span>Track Ticket Status (Guest Verification)</span>
            </h2>
            <p className="text-xs text-slate-600 mt-1">
              Enter your Ticket ID and the <strong>last 4 digits</strong> of the phone number used when filing. Strictly non-personal status and timeline metadata are displayed.
            </p>
          </div>

          <form onSubmit={handleGuestTrack} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              type="text"
              value={guestTrackId}
              onChange={(e) => setGuestTrackId(e.target.value)}
              placeholder="Ticket ID (e.g. GRV-LIVE-0001)"
              className="px-3 py-2 border border-slate-300 rounded-lg text-xs font-mono font-bold uppercase outline-none focus:ring-2 focus:ring-blue-600"
            />
            <input
              type="text"
              maxLength={4}
              value={guestPhoneLast4}
              onChange={(e) => setGuestPhoneLast4(e.target.value)}
              placeholder="Last 4 phone digits"
              className="px-3 py-2 border border-slate-300 rounded-lg text-xs font-mono font-bold outline-none focus:ring-2 focus:ring-blue-600"
            />
            <button
              type="submit"
              disabled={guestTrackLoading}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 disabled:bg-slate-300 text-white rounded-lg text-xs font-bold cursor-pointer"
            >
              {guestTrackLoading ? 'Checking...' : 'Check Status'}
            </button>
          </form>

          {guestTrackError && (
            <div className="p-3 bg-rose-50 border border-rose-300 rounded-xl text-xs font-semibold text-rose-900">
              {guestTrackError}
            </div>
          )}

          {guestTrackResult && (
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50 space-y-3 text-xs">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                <span className="font-mono font-bold text-sm text-slate-900">{guestTrackResult.grievance_id}</span>
                <span className="px-2.5 py-0.5 rounded-full font-bold bg-blue-100 text-blue-900">{guestTrackResult.status}</span>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><span className="text-slate-500 block">Taluka</span><strong>{guestTrackResult.broad_location_taluka || 'District Area'}</strong></div>
                <div><span className="text-slate-500 block">Priority</span><strong>{guestTrackResult.priority}</strong></div>
                <div><span className="text-slate-500 block">Department</span><strong>{getDepartmentName(guestTrackResult, departments, 'Assigned')}</strong></div>
                <div><span className="text-slate-500 block">Target SLA</span><strong>{guestTrackResult.sla_due_date || guestTrackResult.sla_deadline || 'Standard Target'}</strong></div>
              </div>
              {Array.isArray(guestTrackResult.timeline) && guestTrackResult.timeline.length > 0 && (
                <div className="pt-2 border-t border-slate-200 space-y-1.5">
                  <span className="font-bold text-slate-700 block">Public Status Timeline</span>
                  {guestTrackResult.timeline.map((ev, idx) => (
                    <div key={idx} className="bg-white border border-slate-200 rounded p-2 flex items-center justify-between gap-2">
                      <span><strong>{ev.stage_name || ev.new_status}</strong></span>
                      <span className="text-slate-500 font-mono text-[11px]">{ev.timestamp}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      ) : portalTab === 'faq' ? (
        <div className="bg-white rounded-2xl border border-slate-300 p-6 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <HelpCircle className="w-5 h-5 text-civic-800" aria-hidden="true" />
              <span>{t('faq')}</span>
            </h2>
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-civic-50 border border-civic-200 text-xs font-bold text-civic-950">
              <Phone className="w-3.5 h-3.5 text-accent-700" aria-hidden="true" />
              <span>{HELPLINE_CONTACT.phone}</span>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {getHelpFaqItems(uiLang).map((item, idx) => (
              <div key={idx} className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-slate-900">{item.q}</h3>
                <p className="text-xs sm:text-sm text-slate-700 leading-relaxed">{item.a}</p>
              </div>
            ))}
          </div>
        </div>
      ) : portalTab === 'community' ? (
        <CommunityFeed defaultTaluka={taluka} readOnly={isGuest} />
      ) : (
        <>

      {/* ── Post-Submit Group Notification (Counts Only, No Other-Citizen PII) ── */}
      {submittedTicket && (submittedTicket.incident_group_id || submittedTicket.suggested_incident_id) && (
        <div className="bg-blue-50 border-2 border-blue-300 rounded-2xl p-5 shadow-sm">
          <div className="flex items-start space-x-3.5">
            <div className="bg-blue-100 rounded-full p-2.5 mt-0.5">
              <Users className="w-5 h-5 text-blue-800" />
            </div>
            <div className="flex-1">
              <h3 className="font-bold text-blue-950 text-base mb-1 flex items-center space-x-2 flex-wrap">
                <span>
                  {Number(submittedTicket.other_reporters_count || 0) > 0
                    ? `${submittedTicket.other_reporters_count} other ${Number(submittedTicket.other_reporters_count) === 1 ? 'citizen' : 'citizens'} reported the same issue; you are in the same group`
                    : 'Your complaint has been linked to an incident group in your area'}
                </span>
                <span className="px-2.5 py-0.5 bg-blue-200 text-blue-900 text-xs font-bold rounded-full">
                  Consolidated Incident
                </span>
              </h3>
              <p className="text-blue-900 text-xs leading-relaxed mb-3">
                Related reports in <strong>{submittedTicket.broad_location_taluka || 'your area'}</strong> are grouped under one incident cluster for coordinated action while preserving your individual ticket ID.
              </p>
              <div className="bg-white rounded-xl border border-blue-200 p-3.5 flex flex-col sm:flex-row sm:items-center gap-3">
                <div className="flex-1">
                  <span className="text-xs text-slate-500 font-semibold block mb-0.5">Your Individual Ticket ID</span>
                  <span className="font-bold text-slate-900 text-sm">{submittedTicket.grievance_id}</span>
                </div>
                <div className="w-px bg-blue-200 hidden sm:block h-8" />
                <div className="flex-1">
                  <span className="text-xs text-slate-500 font-semibold block mb-0.5">Consolidated Incident Group</span>
                  <span className="font-bold text-blue-800 text-sm flex items-center space-x-1">
                    <Link2 className="w-3.5 h-3.5" />
                    <span>{submittedTicket.incident_group_id || submittedTicket.suggested_incident_id}</span>
                  </span>
                </div>
                <div className="w-px bg-blue-200 hidden sm:block h-8" />
                <div className="flex-1">
                  <span className="text-xs text-slate-500 font-semibold block mb-0.5">Other Citizens in Group</span>
                  <span className="text-xs font-bold text-emerald-800">{Number(submittedTicket.other_reporters_count || 0)}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Post-Submit Success / Repeat Reminder Banner ── */}
      {submittedTicket && submittedTicket.repeat_detected && (
        <div className="bg-amber-50 border-2 border-amber-300 rounded-2xl p-5 shadow-sm">
          <div className="flex items-start space-x-3.5">
            <AlertTriangle className="w-6 h-6 text-amber-700 mt-0.5" />
            <div>
              <h3 className="font-bold text-amber-950 text-base flex items-center gap-2">
                <span>{submittedTicket.reminder_added ? 'Repeat Reminder Logged' : 'Grievance Already Registered'}</span>
                <span className="px-2 py-0.5 rounded-full text-xs bg-amber-200 text-amber-950 font-bold">
                  {'★'.repeat(submittedTicket.stars || 1)}{'☆'.repeat(Math.max(0, 5 - (submittedTicket.stars || 1)))} ({submittedTicket.stars || 1}/5)
                </span>
              </h3>
              <p className="text-amber-900 text-xs mt-1 font-semibold">
                {submittedTicket.message || `Already registered as ${submittedTicket.grievance_id}, expected by ${submittedTicket.sla_due_date}.`}
              </p>
            </div>
          </div>
        </div>
      )}

      {submittedTicket && (
        <div className="bg-emerald-50 border-2 border-emerald-300 rounded-2xl p-5 shadow-xs space-y-3">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="w-7 h-7 text-emerald-700 flex-shrink-0 mt-0.5" />
            <div>
              <h3 className="font-bold text-emerald-950 text-base sm:text-lg">Complaint Registered Successfully</h3>
              <p className="text-emerald-900 text-sm mt-0.5 font-medium">
                Ticket ID <strong className="font-mono">{submittedTicket.grievance_id}</strong> · {formatPlainSlaText(submittedTicket)}.
              </p>
              {(submittedTicket.sensitive || submittedTicket.identity_hiding) && (
                <p className="text-xs font-bold text-blue-900 mt-1">
                  Your identity is protected and private details remain redacted.
                </p>
              )}
            </div>
          </div>
          <ProgressStepper ticket={submittedTicket} compact />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                navigator.clipboard?.writeText(submittedTicket.grievance_id);
                notify({ type: 'success', message: `Copied ID ${submittedTicket.grievance_id}` });
              }}
              className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-emerald-100 border border-emerald-400 text-emerald-950 rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
            >
              <Copy size={14} />
              <span>Copy ID</span>
            </button>
            <button
              type="button"
              onClick={() => downloadComplaintReceiptPdf(submittedTicket.grievance_id).catch((e) => notify({ type: 'error', message: e.message }))}
              className="min-h-[44px] px-3.5 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
            >
              <FileText size={14} />
              <span>Download PDF Receipt</span>
            </button>
            <button
              type="button"
              onClick={() => { setReceiptGrievanceId(submittedTicket.grievance_id); setShowReceiptModal(true); }}
              className="min-h-[44px] px-3.5 py-2 bg-white hover:bg-emerald-100 border border-emerald-400 text-emerald-950 rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
            >
              <QrCode size={14} />
              <span>QR Receipt</span>
            </button>
            <button
              type="button"
              onClick={() => openTicketTrack(submittedTicket)}
              className="min-h-[44px] px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold cursor-pointer inline-flex items-center gap-1.5"
            >
              <Clock size={14} />
              <span>Track Progress</span>
            </button>
          </div>
        </div>
      )}

      {/* ── Main Two-Column Layout ── */}
      {managedFormTicket && trackedTicket && trackedTicket.grievance_id === managedFormTicket.grievance_id && (
        <div className="bg-blue-50 border-2 border-blue-300 rounded-2xl px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs">
            <span className="font-extrabold text-blue-950 block">
              Managing Standard Form Complaint · <span className="font-mono">{managedFormTicket.grievance_id}</span>
            </span>
            <span className="text-blue-900">
              Edit your description/evidence on the right panel or respond to any officer information requests below.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => openTicketTrack(trackedTicket)}
              className="px-3 py-1.5 bg-white hover:bg-slate-100 border border-blue-300 text-blue-950 rounded-lg text-xs font-bold cursor-pointer"
            >
              View Tracing
            </button>
            <button
              type="button"
              onClick={() => {
                setManagedFormTicket(null);
                setIsEditingReport(false);
              }}
              className="px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold cursor-pointer"
            >
              Switch to New Complaint Form
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Left Column: Intake Form (2 spans; hidden while managing an existing Standard Form ticket so citizen doesn't see a blank new form) */}
        {!(managedFormTicket && trackedTicket && trackedTicket.grievance_id === managedFormTicket.grievance_id) && (
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-white rounded-2xl border border-slate-300 p-6 sm:p-7 shadow-xs">
            {/* Citizen Profile & Identity Banner */}
            <div className="mb-5 p-3.5 rounded-xl bg-slate-50 border border-slate-300 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
              <div className="flex items-center space-x-3">
                <div className="w-9 h-9 rounded-xl bg-blue-800 text-white flex items-center justify-center font-bold text-xs flex-shrink-0">
                  <User className="w-4 h-4" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-slate-900 text-xs">
                      {currentUser?.name || citizenName}
                    </span>
                    <span className="text-[10px] font-bold bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded border border-emerald-300">
                      Authenticated Citizen
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-600 mt-0.5">
                    ID: <strong className="font-mono text-blue-900">{currentUser?.user_id || 'CITIZEN'}</strong> · Mob: {currentUser?.phone || citizenContact} · {taluka}, {district}
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setShowCitizenAccountModal(true)}
                className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-800 rounded-lg text-xs font-bold border border-slate-300 transition cursor-pointer flex-shrink-0"
              >
                View Account Profile
              </button>
            </div>

            {/* 3-Step Guided Progress Bar (Phase 2) */}
            <div className="mb-5 bg-slate-50 border border-slate-200 rounded-xl p-3 sm:p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs font-bold text-slate-800">
                <span>Step {formStep} of 3</span>
                <span className="text-blue-900">
                  {formStep === 1 ? 'Describe Issue' : formStep === 2 ? 'Location & Photo' : 'Review & Confirm'}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {[
                  [1, t('step1Short')],
                  [2, t('step2Short')],
                  [3, t('step3Short')],
                ].map(([sNum, lbl]) => (
                  <button
                    key={sNum}
                    type="button"
                    onClick={() => {
                      if (sNum === 3 && !extractedDraft) return;
                      if (sNum === 2 && !inputText.trim()) return;
                      setFormStep(sNum);
                    }}
                    className={`min-h-[44px] rounded-xl text-xs font-bold border transition cursor-pointer ${
                      formStep === sNum
                        ? 'bg-blue-800 text-white border-blue-800'
                        : formStep > sNum
                          ? 'bg-emerald-50 text-emerald-900 border-emerald-300'
                          : 'bg-white text-slate-600 border-slate-200'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            {formStep === 1 && (
            <>
            {/* Header with Language Pills */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-200 mb-5 gap-3">
              <div>
                <h2 className="font-bold text-slate-900 text-base sm:text-lg flex items-center space-x-2">
                  <MessageSquare className="w-5 h-5 text-blue-800" />
                  <span>{t('step1Title')}</span>
                </h2>
                <p className="text-xs sm:text-sm text-slate-600 mt-0.5">{t('step1Sub')}</p>
              </div>

              {/* Language Selector */}
              <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200 self-start">
                {[['mr','मराठी'],['hi','हिंदी'],['en','EN']].map(([code, label]) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => handleSwitchLang(code)}
                    className={`min-h-[44px] min-w-[44px] px-3 text-xs sm:text-sm font-bold rounded-lg transition cursor-pointer ${
                      language === code
                        ? 'bg-blue-800 text-white shadow-xs'
                        : 'text-slate-700 hover:text-slate-900 hover:bg-slate-200'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Feature C: Spoken Voice Response Controls */}
            <div className="mb-5 p-3.5 bg-slate-50 border border-slate-200 rounded-xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
              <div className="flex items-center gap-2">
                <Volume2 size={16} className="text-blue-800" />
                <div>
                  <span className="font-bold text-slate-900">Spoken Voice Confirmation</span>
                  <span className="text-slate-500 text-[11px] block sm:inline sm:ml-1.5">
                    (Speaks confirmation in your language upon filing)
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <label className="flex items-center gap-1.5 cursor-pointer font-bold text-slate-800">
                  <input
                    type="checkbox"
                    checked={voiceResponseEnabled}
                    onChange={e => setVoiceResponseEnabled(e.target.checked)}
                    className="w-4 h-4 rounded text-blue-800 focus:ring-blue-600 cursor-pointer"
                  />
                  <span>{voiceResponseEnabled ? 'Voice Enabled' : 'Voice Muted'}</span>
                </label>

                {voiceResponseEnabled && (
                  <div className="flex items-center gap-2 text-slate-600">
                    <span className="text-[11px] font-semibold">Volume:</span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.1"
                      value={voiceVolume}
                      onChange={e => setVoiceVolume(parseFloat(e.target.value))}
                      className="w-20 h-1.5 bg-slate-300 rounded-lg appearance-none cursor-pointer accent-blue-800"
                      title="Adjust Speech Volume"
                    />
                    <span className="text-[10px] font-mono font-bold w-6">{Math.round(voiceVolume * 100)}%</span>
                  </div>
                )}
              </div>
            </div>

            <div className="space-y-5">
              {/* Complaint Textarea + Voice Button */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-xs font-bold text-slate-800 uppercase tracking-wide">
                    Complaint Description / समस्या वर्णन:
                  </label>
                  <span className="text-[11px] text-slate-500 font-medium">
                    Active: {language === 'mr' ? 'मराठी (Marathi)' : language === 'hi' ? 'हिंदी (Hindi)' : 'English'}
                  </span>
                </div>
                <div className="relative">
                  <textarea
                    ref={complaintTextareaRef}
                    rows={4}
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    placeholder={
                      language === 'mr'
                        ? 'येथे आपली तक्रार लिहा किंवा खालील माईकवर क्लिक करून बोला... (उदा. रस्त्यावर खड्डा, पाण्याची गळती, कचरा)'
                        : language === 'hi'
                        ? 'अपनी शिकायत यहाँ लिखें या नीचे माइक बटन दबाकर बोलें... (जैसे सड़क पर गड्ढा, पानी लीकेज, कचरा)'
                        : 'Describe your civic grievance here or click the microphone to speak... (e.g. broken road, water leakage, garbage overflow)'
                    }
                    className="w-full px-4 py-3.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-blue-600 focus:border-blue-600 text-sm outline-none resize-none leading-relaxed text-slate-900 bg-white font-medium"
                  />
                  <button
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={handleToggleVoice}
                    title={isRecording ? 'Click to stop listening' : `Click to speak grievance in ${language === 'mr' ? 'मराठी' : language === 'hi' ? 'हिंदी' : 'English'}`}
                    className={`absolute right-3 bottom-3 rounded-full transition shadow-md cursor-pointer ${
                      isRecording
                        ? 'px-3.5 py-2 bg-rose-600 hover:bg-rose-700 text-white flex items-center gap-1.5 animate-pulse ring-4 ring-rose-200'
                        : 'p-3 bg-blue-50 text-blue-800 hover:bg-blue-100 border border-blue-200'
                    }`}
                  >
                    {isRecording ? (
                      <>
                        <Square className="w-4 h-4 fill-current" />
                        <span className="text-xs font-bold font-mono">STOP</span>
                      </>
                    ) : (
                      <Mic className="w-5 h-5" />
                    )}
                  </button>
                </div>

                {/* Live Voice Recording Status Banner (Gemini Multimodal) */}
                {isRecording && (
                  <div className="mt-2.5 p-3.5 rounded-xl bg-rose-50 border-2 border-rose-400 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs shadow-md">
                    <div className="flex items-center space-x-3">
                      <span className="relative flex h-3 w-3">
                        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-75"></span>
                        <span className="relative inline-flex rounded-full h-3 w-3 bg-rose-600"></span>
                      </span>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-extrabold text-rose-950 text-sm">
                            Listening Live (Speech-to-Text)
                          </span>
                          <span className="font-mono bg-rose-200 text-rose-900 px-2 py-0.5 rounded font-bold text-xs">
                            00:{recordingDuration < 10 ? `0${recordingDuration}` : recordingDuration}
                          </span>
                        </div>
                        <p className="text-rose-800 text-xs mt-0.5 font-medium">
                          Speak in {language === 'mr' ? 'मराठी (Marathi)' : language === 'hi' ? 'हिंदी (Hindi)' : 'English'} — live text appears in the box above (no audio stored). Click Stop when finished.
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <button
                        type="button"
                        onClick={handleStopRecording}
                        className="min-h-[44px] px-3.5 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-lg text-xs font-bold cursor-pointer flex items-center gap-1.5 shadow-sm"
                      >
                        <Square size={12} className="fill-current" aria-hidden="true" />
                        <span>Stop &amp; Clean Transcript</span>
                      </button>
                      <button
                        type="button"
                        onClick={handleCancelRecording}
                        className="min-h-[44px] px-3 py-2 bg-white hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg text-xs font-semibold cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {/* Gemini Multimodal Voice Processing Banner */}
                {isGeminiProcessingVoice && (
                  <div className="mt-2.5 p-3 rounded-xl bg-blue-50 border border-blue-300 flex items-center space-x-3 text-xs shadow-xs animate-pulse">
                    <RefreshCw size={16} className="animate-spin text-blue-700 flex-shrink-0" />
                    <div className="flex-1">
                      <span className="font-extrabold text-blue-950 block text-xs">
                        Cleaning Voice Transcript...
                      </span>
                      <span className="text-blue-800 text-[11px]">
                        Fixing speech-recognition word errors in {language === 'mr' ? 'मराठी' : language === 'hi' ? 'हिंदी' : 'English'} without adding facts.
                      </span>
                    </div>
                  </div>
                )}

                {/* Voice Error Alert */}
                {voiceError && (
                  <div className="mt-2.5 p-2.5 rounded-lg bg-amber-50 border border-amber-300 flex items-center justify-between text-xs text-amber-900 font-medium shadow-2xs">
                    <div className="flex items-center gap-2">
                      <AlertTriangle size={15} className="text-amber-700 flex-shrink-0" />
                      <span>{voiceError}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setVoiceError(null)}
                      className="text-amber-800 hover:text-amber-950 text-[11px] font-bold cursor-pointer ml-2"
                    >
                      Dismiss
                    </button>
                  </div>
                )}

                {/* Voice Success Alert */}
                {voiceSuccessNotice && (
                  <div className="mt-2.5 p-2.5 rounded-lg bg-emerald-50 border border-emerald-300 flex items-center justify-between text-xs text-emerald-900 font-medium shadow-2xs">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 size={15} className="text-emerald-700 flex-shrink-0" />
                      <span>{voiceSuccessNotice}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setVoiceSuccessNotice(null)}
                      className="text-emerald-800 hover:text-emerald-950 text-[11px] font-bold cursor-pointer ml-2"
                    >
                      Dismiss
                    </button>
                  </div>
                )}

                {/* Quick Voice / Text Topic Presets (Dynamic for Active Language) */}
                <div className="mt-3 pt-2 border-t border-slate-200">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[11px] text-slate-600 font-bold uppercase tracking-wider">
                      Quick Grievance Topic Presets ({language === 'mr' ? 'मराठी' : language === 'hi' ? 'हिंदी' : 'English'}):
                    </span>
                    <span className="text-xs text-slate-600 font-medium">Click to populate description in {language === 'mr' ? 'मराठी' : language === 'hi' ? 'हिंदी' : 'English'}</span>
                  </div>
                  <div className="flex items-center gap-1.5 flex-wrap text-xs">
                    {getLanguagePresets().map((preset, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => {
                          setInputText(preset.text);
                          if (preset.taluka) setTaluka(preset.taluka);
                        }}
                        className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-blue-50 text-slate-800 hover:text-blue-900 border border-slate-200 hover:border-blue-300 font-medium cursor-pointer transition text-xs shadow-2xs"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Citizen Details Row */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
                <div>
                  <label className="block text-xs font-bold text-slate-800 mb-1">Citizen Full Name / नागरिकाचे पूर्ण नाव</label>
                  <div className="relative flex items-center">
                    <User className="w-4 h-4 text-slate-600 absolute left-3 pointer-events-none" aria-hidden="true" />
                    <input
                      type="text"
                      value={citizenName}
                      onChange={(e) => setCitizenName(e.target.value)}
                      className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-900 focus:ring-2 focus:ring-blue-600 outline-none"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-800 mb-1">Contact Phone Number / संपर्क क्रमांक</label>
                  <div className="relative flex items-center">
                    <Phone className="w-4 h-4 text-slate-600 absolute left-3 pointer-events-none" aria-hidden="true" />
                    <input
                      type="text"
                      value={citizenContact}
                      onChange={(e) => setCitizenContact(e.target.value)}
                      className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-900 focus:ring-2 focus:ring-blue-600 outline-none"
                    />
                  </div>
                </div>
                {/* Citizen Privacy & Notification Toggles */}
                <div className="sm:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <label className="flex items-start gap-2.5 p-3 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100/70 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={fileAnonymously}
                      onChange={(e) => {
                        const checked = e.target.checked;
                        setFileAnonymously(checked);
                        if (checked) {
                          photoHintReqRef.current += 1;
                          setPhotoPreview(null);
                          setPhotoCategoryHint(null);
                          setGpsCoords(null);
                          setGpsAddress('');
                        }
                      }}
                      className="mt-0.5 rounded text-blue-700"
                    />
                    <span className="text-xs">
                      <strong className="text-slate-900 block">File Anonymously</strong>
                      <span className="text-[11px] text-slate-600">Redact name, phone &amp; exact street spot from public/officer display</span>
                    </span>
                  </label>

                  <label className="flex items-start gap-2.5 p-3 rounded-xl border border-slate-300 bg-slate-50 hover:bg-slate-100/70 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={smsWhatsappOptIn}
                      onChange={(e) => setSmsWhatsappOptIn(e.target.checked)}
                      className="mt-0.5 rounded text-blue-700"
                    />
                    <span className="text-xs">
                      <strong className="text-slate-900 block">SMS / WhatsApp Opt-In</strong>
                      <span className="text-[11px] text-slate-600">Receive status updates and SLA milestone alerts on your phone</span>
                    </span>
                  </label>
                </div>
              </div>

              {/* Step 1 Next Action */}
              <div className="pt-2 flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setPortalTab('chatbot')}
                  className="min-h-[44px] px-4 py-2 bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-900 rounded-xl text-xs sm:text-sm font-bold cursor-pointer"
                >
                  Use AI Voice Chat Instead
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!inputText.trim()) {
                      setIntakeError('Please describe your complaint or record voice before continuing.');
                      return;
                    }
                    setIntakeError(null);
                    setFormStep(2);
                  }}
                  className="min-h-[48px] flex-1 sm:flex-initial px-6 py-2.5 bg-blue-800 hover:bg-blue-900 text-white rounded-xl font-bold text-sm cursor-pointer inline-flex items-center justify-center gap-2"
                >
                  <span>{t('nextLocationPhoto')}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </div>
            </>
            )}

              {/* Step 2: Location & Incident Evidence Details */}
              {formStep === 2 && (
              <div className="bg-slate-50 border border-slate-300 rounded-xl p-4 sm:p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center space-x-2">
                    <MapPin className="w-5 h-5 text-rose-600" />
                    <h2 className="text-base font-bold text-slate-900">
                      Step 2 of 3: Location &amp; Optional Photo / PDF
                    </h2>
                  </div>
                  <span className="text-xs text-slate-600 font-semibold">Edit auto-detected fields below</span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label htmlFor="step2-district" className="block text-xs font-bold text-slate-800 mb-1">District / जिल्हा</label>
                    <input
                      id="step2-district"
                      type="text"
                      placeholder="e.g. Nanded"
                      value={district}
                      onChange={(e) => setDistrict(e.target.value)}
                      className="w-full min-h-[44px] px-3 py-2 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold text-slate-900 focus:ring-2 focus:ring-blue-600 outline-none bg-white"
                    />
                  </div>
                  <div>
                    <label htmlFor="step2-taluka" className="block text-xs font-bold text-slate-800 mb-1">Taluka / तालुका</label>
                    <input
                      id="step2-taluka"
                      type="text"
                      placeholder="e.g. Nanded, Mukhed, Bhokar"
                      value={taluka}
                      onChange={(e) => setTaluka(e.target.value)}
                      className="w-full min-h-[44px] px-3 py-2 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold text-slate-900 focus:ring-2 focus:ring-blue-600 outline-none bg-white"
                    />
                  </div>
                  <div>
                    <label htmlFor="step2-locality" className="block text-xs font-bold text-slate-800 mb-1">Place / Landmark / ठिकाण</label>
                    <input
                      id="step2-locality"
                      type="text"
                      placeholder="e.g. Station Road, Ward 4"
                      value={placeProblem}
                      onChange={(e) => setPlaceProblem(e.target.value)}
                      className="w-full min-h-[44px] px-3 py-2 rounded-xl border border-slate-300 text-base sm:text-sm font-semibold text-slate-900 focus:ring-2 focus:ring-blue-600 outline-none bg-white"
                    />
                  </div>
                </div>

                {/* Photo & GPS Capture Buttons */}
                <div className="pt-2 border-t border-slate-200 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[#05333A] bg-[#F4F7F7] border border-[#05333A]/20 rounded-sm px-3 py-2">
                    <Camera className="w-4 h-4 text-[#0A3A40] flex-shrink-0" />
                    <span>
                      Please upload a <strong>geo-tagged photo</strong> (with real location metadata) and tag your live GPS location so we can verify whether the complaint and image are genuine.
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2.5 items-center">
                  <input
                    type="file"
                    accept="image/*,.pdf"
                    ref={fileInputRef}
                    onChange={handlePhotoChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={fileAnonymously}
                    onClick={() => fileInputRef.current?.click()}
                    className="min-h-[44px] px-3.5 py-2 rounded-sm border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-50 text-slate-900 text-xs sm:text-sm font-bold flex items-center gap-1.5 transition cursor-pointer"
                  >
                    <Camera className="w-4 h-4 text-[#0A3A40]" />
                    <span>{photoPreview ? 'Change Attachment' : 'Upload Geo-Tagged Photo / PDF (<6MB)'}</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleCaptureGPS}
                    disabled={gpsLoading || fileAnonymously}
                    className="min-h-[44px] px-3.5 py-2 rounded-xl border border-blue-300 bg-blue-50 hover:bg-blue-100 text-blue-900 text-xs sm:text-sm font-bold flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
                  >
                    {gpsLoading ? (
                      <RefreshCw className="w-4 h-4 animate-spin text-blue-700" />
                    ) : (
                      <Navigation className="w-4 h-4 text-blue-700" />
                    )}
                    <span>{gpsCoords ? 'Update GPS Location' : 'Tag Live GPS Location'}</span>
                  </button>
                  </div>
                </div>

                {(photoPreview || gpsCoords) && (
                  <div className="pt-2 flex flex-wrap items-center gap-3">
                    {photoPreview && (
                      <div className="relative group inline-block">
                        {photoPreview.startsWith('data:application/pdf') ? (
                          <div className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-xs font-bold text-slate-800 flex items-center gap-1.5">
                            <FileText className="w-4 h-4 text-rose-700" />
                            <span>PDF Document Attached</span>
                          </div>
                        ) : (
                          <img
                            src={photoPreview}
                            alt="Evidence preview"
                            className="w-20 h-20 object-cover rounded-lg border border-slate-300"
                          />
                        )}
                        <button
                          type="button"
                          aria-label="Remove attachment"
                          onClick={() => {
                            photoHintReqRef.current += 1;
                            setPhotoPreview(null);
                            setPhotoCategoryHint(null);
                          }}
                          className="min-w-[36px] min-h-[36px] -top-2 -right-2 absolute p-1 bg-rose-700 text-white rounded-full hover:bg-rose-800 shadow flex items-center justify-center"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                    {gpsCoords && (
                      <div className="bg-blue-100/80 border border-blue-300 text-blue-950 rounded-xl px-3 py-2 text-xs flex flex-wrap items-center gap-2">
                        <Navigation className="w-4 h-4 text-blue-700 flex-shrink-0" />
                        <div>
                          <span className="font-bold">GPS Tagged:</span> {gpsCoords.lat.toFixed(5)}, {gpsCoords.lng.toFixed(5)}
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setGpsCoords(null);
                            setGpsAddress('');
                          }}
                          className="min-h-[36px] px-2.5 py-1 bg-rose-700 hover:bg-rose-800 text-white rounded-lg text-xs font-bold inline-flex items-center gap-1 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Remove</span>
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {photoCategoryHint && photoPreview && !fileAnonymously && (
                  <div className="mt-2 p-3 rounded-xl border border-indigo-200 bg-indigo-50/90 text-xs flex flex-wrap items-center justify-between gap-2">
                    <div className="space-y-0.5">
                      <span className="font-bold text-indigo-950 flex items-center gap-1.5">
                        <Sparkles className="w-3.5 h-3.5 text-indigo-700" />
                        Photo Category Suggestion: {photoCategoryHint.name}
                      </span>
                      {photoCategoryHint.reason && (
                        <p className="text-[11px] text-indigo-900">{photoCategoryHint.reason}</p>
                      )}
                    </div>
                    {photoCategoryHint.confirmed ? (
                      <span className="px-2.5 py-1 rounded-lg bg-emerald-100 text-emerald-900 font-bold border border-emerald-300">
                        Confirmed by you
                      </span>
                    ) : (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setPhotoCategoryHint({ ...photoCategoryHint, confirmed: true });
                            setExtractedDraft((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    category_id_suggestion: photoCategoryHint.id,
                                    category_name_suggestion: photoCategoryHint.name,
                                  }
                                : prev
                            );
                          }}
                          className="min-h-[36px] px-3 py-1 rounded-lg bg-indigo-700 hover:bg-indigo-800 text-white font-bold cursor-pointer"
                        >
                          Confirm &amp; Use Category
                        </button>
                        <button
                          type="button"
                          onClick={() => setPhotoCategoryHint(null)}
                          className="min-h-[36px] px-2.5 py-1 rounded-lg border border-indigo-300 text-indigo-900 font-semibold hover:bg-indigo-100 cursor-pointer"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                  </div>
                )}

              {intakeError && (
                <div role="alert" className="p-3 rounded-xl bg-rose-50 border border-rose-300 flex items-start justify-between text-xs sm:text-sm text-rose-900 font-semibold">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-rose-700 flex-shrink-0 mt-0.5" />
                    <span>{intakeError}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setIntakeError(null)}
                    className="min-h-[44px] px-2 text-rose-800 hover:text-rose-950 font-bold cursor-pointer"
                  >
                    Dismiss
                  </button>
                </div>
              )}

              <div className="pt-2 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setFormStep(1)}
                  className="min-h-[48px] px-5 py-2.5 bg-white hover:bg-slate-100 border border-slate-300 text-slate-900 font-bold text-sm rounded-xl cursor-pointer"
                >
                  Back
                </button>
                <button
                  type="button"
                  onClick={handleAnalyzeDraft}
                  disabled={analyzing || submitting || !inputText.trim()}
                  className="min-h-[48px] flex-1 py-2.5 px-5 bg-blue-800 hover:bg-blue-900 disabled:bg-slate-300 text-white font-bold text-sm rounded-xl transition flex items-center justify-center gap-2 cursor-pointer"
                >
                  {analyzing ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>Preparing AI Review...</span>
                    </>
                  ) : (
                    <>
                      <FileCheck className="w-4 h-4" />
                      <span>{t('nextReviewDraft')}</span>
                    </>
                  )}
                </button>
              </div>
            </div>
            )}
          </div>

          {/* ── Step 3 Pre-Submission Verification Gate ── */}
          {formStep === 3 && extractedDraft && (
            <div className="bg-amber-50/90 border-2 border-amber-300 rounded-2xl p-6 shadow-sm">
              <div className="flex items-center justify-between pb-3 border-b border-amber-200 mb-4">
                <div className="flex items-center space-x-2">
                  <FileCheck className="w-5 h-5 text-amber-800" />
                  <h3 className="font-bold text-amber-950 text-base">Step 3: Verification & Pre-Submission Review</h3>
                </div>
                <div className="flex items-center space-x-2">
                  <span className="px-2.5 py-0.5 text-xs font-bold rounded-full bg-emerald-100 text-emerald-900 border border-emerald-300">
                    Language: {extractedDraft.detected_language?.toUpperCase() || 'EN'}
                  </span>
                  <span className="px-2.5 py-0.5 text-xs font-bold rounded-full bg-amber-200 text-amber-950">
                    Reliability: {Math.round((extractedDraft.ai_confidence || 0.9) * 100)}%
                  </span>
                </div>
              </div>

              <div className="space-y-3.5 text-sm text-slate-800">
                {extractedDraft.original_text && (
                  <div className="bg-white p-3 rounded-xl border border-amber-200">
                    <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wide block mb-1">
                      Citizen Original Statement
                    </span>
                    <p className="text-slate-900 font-semibold italic">"{extractedDraft.original_text}"</p>
                  </div>
                )}
                
                <div className="bg-white p-3.5 rounded-xl border-2 border-emerald-300 shadow-2xs">
                  <div className="flex items-center space-x-1 mb-1">
                    <Globe className="w-3.5 h-3.5 text-emerald-700" />
                    <span className="text-[11px] font-bold text-emerald-900 uppercase tracking-wide">Standardized Case Description</span>
                  </div>
                  <p className="font-bold text-slate-900 leading-relaxed">{extractedDraft.description}</p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="bg-white p-3 rounded-xl border border-amber-200">
                    <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wide block mb-1">Department Category</span>
                    <p className="font-bold text-emerald-900">{extractedDraft.category_name_suggestion || extractedDraft.category_id_suggestion}</p>
                    {photoCategoryHint &&
                      photoPreview &&
                      !fileAnonymously &&
                      !extractedDraft.sensitive_flag &&
                      !photoCategoryHint.confirmed &&
                      photoCategoryHint.id !== extractedDraft.category_id_suggestion && (
                        <div className="mt-2 p-2 rounded-lg bg-indigo-50 border border-indigo-200 text-[11px] space-y-1.5">
                          <p className="font-bold text-indigo-950">
                            Photo suggests: {photoCategoryHint.name}
                          </p>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setPhotoCategoryHint({ ...photoCategoryHint, confirmed: true });
                                setExtractedDraft({
                                  ...extractedDraft,
                                  category_id_suggestion: photoCategoryHint.id,
                                  category_name_suggestion: photoCategoryHint.name,
                                });
                              }}
                              className="px-2 py-1 rounded bg-indigo-700 hover:bg-indigo-800 text-white font-bold cursor-pointer"
                            >
                              Confirm &amp; Use Category
                            </button>
                            <button
                              type="button"
                              onClick={() => setPhotoCategoryHint(null)}
                              className="px-2 py-1 rounded border border-indigo-300 text-indigo-900 hover:bg-indigo-100 cursor-pointer"
                            >
                              Dismiss
                            </button>
                          </div>
                        </div>
                      )}
                  </div>
                  <div className="bg-white p-3 rounded-xl border border-amber-200">
                    <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wide block mb-1">Confirmed Location</span>
                    <p className="font-bold text-slate-900 flex items-center space-x-1">
                      <MapPin className="w-4 h-4 text-rose-600" />
                      <span>{district || 'Nanded'} District · {taluka || 'Unspecified'} {placeProblem ? `· ${placeProblem}` : ''}</span>
                    </p>
                  </div>
                </div>

                {/* Evidence preview in verification box */}
                {(photoPreview || gpsCoords || fileAnonymously) && (
                  <div className="bg-white p-3 rounded-xl border border-amber-200 flex flex-wrap items-center gap-3">
                    {fileAnonymously && (
                      <span className="text-xs font-bold text-blue-900 bg-blue-50 border border-blue-200 px-2.5 py-1 rounded-lg">
                        Anonymous Filing Active (Identity Hidden)
                      </span>
                    )}
                    {photoPreview && (
                      <div className="flex items-center space-x-2">
                        {photoPreview.startsWith('data:application/pdf') ? (
                          <FileText className="w-5 h-5 text-rose-700" />
                        ) : (
                          <img src={photoPreview} alt="Evidence" className="w-12 h-12 object-cover rounded-lg border border-slate-300" />
                        )}
                        <span className="text-xs font-bold text-slate-800">
                          {photoPreview.startsWith('data:application/pdf') ? 'PDF Evidence Attached' : 'Photo Evidence Tagged'}
                        </span>
                      </div>
                    )}
                    {gpsCoords && (
                      <div className="text-xs text-blue-900 font-bold flex items-center space-x-1 bg-blue-50 px-2.5 py-1.5 rounded-lg border border-blue-200">
                        <Navigation className="w-3.5 h-3.5 text-blue-700" />
                        <span>GPS: {gpsCoords.lat.toFixed(4)}, {gpsCoords.lng.toFixed(4)}</span>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  {extractedDraft.sensitive_flag && (
                    <span className="flex items-center space-x-1 px-3 py-1 rounded-full bg-rose-100 text-rose-900 font-bold text-xs border border-rose-300">
                      <ShieldAlert className="w-3.5 h-3.5" />
                      <span>Sensitive / Mandatory Confidential Review</span>
                    </span>
                  )}
                  {extractedDraft.identity_hiding_flag && (
                    <span className="flex items-center space-x-1 px-3 py-1 rounded-full bg-blue-100 text-blue-900 font-bold text-xs border border-blue-300">
                      <Eye className="w-3.5 h-3.5" />
                      <span>Identity Protection Active</span>
                    </span>
                  )}
                  <span className={`px-3 py-1 rounded-full font-bold text-xs ${
                    extractedDraft.urgency === 'CRITICAL' ? 'bg-red-100 text-red-900' :
                    extractedDraft.urgency === 'HIGH' ? 'bg-orange-100 text-orange-900' :
                    'bg-slate-100 text-slate-800'
                  }`}>
                    Urgency: {extractedDraft.urgency}
                  </span>
                </div>

                {/* Missing Details Checklist */}
                <div className="bg-white p-3 rounded-xl border border-amber-200 text-xs">
                  <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wide block mb-1">
                    Missing Details Check
                  </span>
                  {Array.isArray(extractedDraft.missing_details) && extractedDraft.missing_details.length > 0 ? (
                    <ul className="list-disc list-inside text-amber-900 font-medium space-y-0.5">
                      {extractedDraft.missing_details.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-emerald-800 font-semibold">None — key details captured for review.</span>
                  )}
                </div>

                <div className="flex flex-wrap gap-3 pt-3">
                  <button
                    type="button"
                    onClick={() => {
                      setExtractedDraft(null);
                      setFormStep(2);
                    }}
                    className="min-h-[48px] px-5 py-2.5 bg-white hover:bg-slate-100 border border-slate-300 text-slate-900 font-bold text-sm rounded-xl transition cursor-pointer"
                  >
                    Back &amp; Edit
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmAndSubmit}
                    disabled={submitting}
                    className="min-h-[48px] flex-1 py-3 px-5 bg-emerald-700 hover:bg-emerald-800 text-white font-bold text-sm rounded-xl transition flex items-center justify-center gap-2 shadow-xs cursor-pointer disabled:bg-slate-400"
                  >
                    {submitting ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        <span>Submitting...</span>
                      </>
                    ) : (
                      <>
                        <CheckCircle className="w-4 h-4" />
                        <span>{t('confirmSubmitComplaint')}</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
        )}

        {/* Right Column: Grievance Tracker / Manage Panel (1 span, or full-width when managing a Standard Form ticket) */}
        <div className={`space-y-6 ${managedFormTicket && trackedTicket && trackedTicket.grievance_id === managedFormTicket.grievance_id ? 'lg:col-span-3 max-w-3xl mx-auto w-full' : ''}`}>
          <div className="bg-white rounded-2xl border border-slate-300 p-6 shadow-xs">
            <h2 className="font-bold text-slate-900 text-base flex items-center space-x-2 mb-2">
              <Clock className="w-5 h-5 text-blue-800" />
              <span>Track Grievance Status</span>
            </h2>
            <p className="text-xs text-slate-600 mb-4 leading-relaxed">
              Enter your Grievance ID (e.g. <strong>GRV-LIVE-0015</strong>) to view official case status, assigned department, and dispute resolution.
            </p>

            <div className="flex space-x-2 mb-4">
              <input
                type="text"
                placeholder="GRV-LIVE-0015"
                value={trackingId}
                onChange={(e) => setTrackingId(e.target.value)}
                className="flex-1 px-3 py-2.5 border border-slate-300 rounded-lg text-xs uppercase font-bold focus:ring-2 focus:ring-blue-600 outline-none"
              />
              <button
                type="button"
                onClick={() => handleTrackTicket()}
                disabled={trackingLoading || !trackingId.trim()}
                className="px-4 py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition disabled:bg-slate-300 cursor-pointer shadow-xs"
              >
                {trackingLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : 'Track'}
              </button>
            </div>

            {trackedTicket && (
              <div className="p-4 rounded-xl border border-slate-300 bg-slate-50 space-y-3 text-xs">
                <div className="flex items-center justify-between pb-2 border-b border-slate-200 flex-wrap gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900 text-sm">{trackedTicket.grievance_id}</span>
                    <span
                      className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-bold text-[11px]"
                      title="Citizen repeat urgency stars"
                    >
                      {'★'.repeat(trackedTicket.stars || 1)}{'☆'.repeat(Math.max(0, 5 - (trackedTicket.stars || 1)))} ({trackedTicket.stars || 1}/5)
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <StatusBadge ticket={trackedTicket} />
                    {trackedTicket.sla_breach_risk && <StatusBadge variant="sla_breach_risk" />}
                  </div>
                </div>
                <ProgressStepper ticket={trackedTicket} compact />
                <div>
                  <span className="text-slate-500 font-medium block">Category:</span>
                  <p className="font-bold text-slate-900">{trackedTicket.category} - {trackedTicket.subcategory}</p>
                </div>
                <div className="bg-white p-3 rounded-lg border border-slate-200">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="text-slate-500 font-semibold">Your Submitted Complaint:</span>
                    {(trackedTicket.detected_language || trackedTicket.original_language) && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[10px] uppercase">
                        {trackedTicket.detected_language || trackedTicket.original_language}
                      </span>
                    )}
                  </div>
                  <p className="text-slate-900 font-medium italic">
                    "{trackedTicket.original_text || trackedTicket.original_complaint_text || trackedTicket.complaint_text}"
                  </p>
                </div>
                <div>
                  <span className="text-slate-500 font-medium block">Location:</span>
                  <p className="font-bold text-slate-900">{trackedTicket.broad_location_taluka}, {trackedTicket.broad_location_locality}</p>
                </div>
                <div>
                  <span className="text-slate-500 font-medium block">Department:</span>
                  <p className="font-bold text-slate-900">{getDepartmentName(trackedTicket, departments, 'Pending')}</p>
                </div>
                <div>
                  <span className="text-slate-500 font-medium block">Target SLA Due Date (Demo):</span>
                  <p className="font-bold text-slate-900">{trackedTicket.sla_due_date || 'Demo target active'}</p>
                </div>

                {/* Group notice in tracker (counts only, no other-citizen PII) */}
                {(trackedTicket.incident_group_id || trackedTicket.suggested_incident_id) && (
                  <div className="bg-blue-50 p-2.5 rounded-lg border border-blue-200">
                    <span className="text-blue-900 font-bold flex items-center space-x-1 mb-0.5">
                      <Users className="w-3.5 h-3.5 text-blue-700" />
                      <span>
                        {Number(trackedTicket.other_reporters_count || 0) > 0
                          ? `${trackedTicket.other_reporters_count} other ${Number(trackedTicket.other_reporters_count) === 1 ? 'citizen' : 'citizens'} reported the same issue; you are in the same group:`
                          : 'Consolidated Incident Group:'}
                      </span>
                    </span>
                    <p className="text-blue-900 font-mono font-bold text-xs">{trackedTicket.incident_group_id || trackedTicket.suggested_incident_id}</p>
                  </div>
                )}

                {trackedTicket.status === 'Flagged - Spam Review' && (
                  <div className="bg-amber-50 border border-amber-300 rounded-lg p-3 space-y-2">
                    <span className="text-amber-950 font-bold block">
                      Flagged for Spam Review: {trackedTicket.spam_reason || 'Please clarify your civic issue and location.'}
                    </span>
                    <textarea
                      rows={3}
                      value={resubmitText}
                      onChange={(e) => setResubmitText(e.target.value)}
                      placeholder="Edit your complaint with clear civic issue and location details..."
                      className="w-full p-2 border border-amber-300 rounded bg-white text-xs text-slate-900"
                    />
                    <button
                      type="button"
                      onClick={handleResubmitFlagged}
                      disabled={resubmitting || !resubmitText.trim()}
                      className="w-full py-2 bg-amber-700 hover:bg-amber-800 text-white rounded-lg font-bold text-xs cursor-pointer disabled:bg-slate-300"
                    >
                      {resubmitting ? 'Resubmitting...' : 'Edit & Resubmit Complaint'}
                    </button>
                    {resubmitNotice && (
                      <p className="text-[11px] font-semibold text-amber-900">{resubmitNotice}</p>
                    )}
                  </div>
                )}

                {trackedTicket.resolution_text && (
                  <div className="bg-white p-3 rounded-lg border border-slate-300">
                    <span className="text-emerald-800 font-bold block mb-1">
                      {trackedTicket.ai_auto_closed ? 'AI-Suggested Resolution (Awaiting Confirmation):' : 'Official Department Resolution:'}
                    </span>
                    <p className="text-slate-800 font-medium">{trackedTicket.resolution_text}</p>
                  </div>
                )}

                {/* Citizen Direct Report Edit (Same Ticket) */}
                {editMsg && (
                  <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold">
                    {editMsg}
                  </div>
                )}
                {!isGuest && !['Resolved', 'Closed', 'Flagged - Spam Review'].includes(trackedTicket.status) && (
                  <div className="bg-white border border-slate-300 rounded-xl p-3 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                        <Edit3 className="w-3.5 h-3.5 text-blue-700" />
                        <span>Modify Your Report Details</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => (isEditingReport ? setIsEditingReport(false) : openReportEditor())}
                        className="px-2.5 py-1 bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-900 rounded-lg text-[11px] font-bold cursor-pointer"
                      >
                        {isEditingReport ? 'Cancel Edit' : 'Edit Report'}
                      </button>
                    </div>

                    {isEditingReport && (
                      <form onSubmit={handleSaveCitizenEdit} className="space-y-2.5 pt-2 border-t border-slate-200">
                        <div>
                          <label className="block text-[11px] font-bold text-slate-700 mb-1">
                            Complaint Description (Original Language Preserved)
                          </label>
                          <textarea
                            rows={3}
                            value={editText}
                            onChange={(e) => setEditText(e.target.value)}
                            className="w-full p-2.5 border border-slate-300 rounded-lg text-xs outline-none focus:ring-2 focus:ring-blue-600"
                          />
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          <div>
                            <label className="block text-[11px] font-bold text-slate-700 mb-1">Taluka</label>
                            <input
                              type="text"
                              value={editTaluka}
                              onChange={(e) => setEditTaluka(e.target.value)}
                              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs outline-none focus:ring-2 focus:ring-blue-600"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-bold text-slate-700 mb-1">Locality / Landmark</label>
                            <input
                              type="text"
                              value={editLocality}
                              onChange={(e) => setEditLocality(e.target.value)}
                              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs outline-none focus:ring-2 focus:ring-blue-600"
                            />
                          </div>
                        </div>

                        {!(trackedTicket.sensitive || trackedTicket.identity_hiding) && (
                          <div className="flex flex-wrap items-center gap-2 pt-1">
                            <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 bg-slate-100 hover:bg-slate-200 border border-slate-300 rounded-lg text-[11px] font-bold text-slate-800 cursor-pointer">
                              <Camera className="w-3.5 h-3.5 text-emerald-700" />
                              <span>{editPhoto ? 'Change Attachment' : 'Attach Photo / PDF (<6MB)'}</span>
                              <input type="file" accept="image/*,.pdf" className="hidden" onChange={handleEditPhotoSelect} />
                            </label>
                            <button
                              type="button"
                              disabled={editGpsLoading}
                              onClick={handleCaptureEditGPS}
                              className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg text-xs font-bold text-blue-900 cursor-pointer"
                            >
                              {editGpsLoading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> : <Navigation className="w-3.5 h-3.5" aria-hidden="true" />}
                              <span>{editGps ? 'Update Live GPS' : 'Tag Live GPS'}</span>
                            </button>
                            {editPhoto && (
                              <span className="inline-flex items-center gap-1 text-xs text-emerald-800 font-bold">
                                ✓ New photo ready
                                <button type="button" onClick={() => setEditPhoto(null)} className="min-h-[44px] px-1.5 text-rose-700 underline cursor-pointer">Remove</button>
                              </span>
                            )}
                            {editGps && (
                              <span className="text-xs font-mono text-blue-900 font-bold">
                                📍 {Number(editGps.lat).toFixed(4)}, {Number(editGps.lng).toFixed(4)}
                              </span>
                            )}
                          </div>
                        )}

                        {editError && (
                          <p className="text-[11px] font-semibold text-rose-700">{editError}</p>
                        )}
                        <button
                          type="submit"
                          disabled={editSaving}
                          className="w-full py-2 bg-blue-900 hover:bg-blue-800 disabled:bg-slate-400 text-white rounded-lg font-bold text-xs cursor-pointer"
                        >
                          {editSaving ? 'Saving Updates...' : 'Save Changes & Notify Officer'}
                        </button>
                      </form>
                    )}
                  </div>
                )}

                {/* Open Information Requests on Same Ticket */}
                {infoActionMsg && (
                  <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold">
                    {infoActionMsg}
                  </div>
                )}
                {infoRequests.filter(r => r.status === 'OPEN').length > 0 && (() => {
                  const tLang = (trackedTicket.detected_language || trackedTicket.original_language || language || 'en').toLowerCase();
                  const openTitle = tLang === 'mr'
                    ? 'अतिरिक्त माहिती विनंती'
                    : tLang === 'hi'
                      ? 'अतिरिक्त जानकारी अनुरोध'
                      : 'Additional Information Requested';
                  const cantProvideLabel = tLang === 'mr'
                    ? 'मी ही माहिती देऊ शकत नाही'
                    : tLang === 'hi'
                      ? 'मैं यह जानकारी नहीं दे सकता'
                      : "I can't provide this";
                  const submitLabel = tLang === 'mr' ? 'उत्तर पाठवा' : tLang === 'hi' ? 'जवाब भेजें' : 'Submit Answer';
                  return (
                    <div className="bg-amber-50 border border-amber-300 rounded-xl p-3 space-y-3">
                      <div className="font-bold text-amber-950 text-xs flex items-center gap-1.5">
                        <AlertTriangle className="w-4 h-4 text-amber-700" />
                        <span>{openTitle} ({infoRequests.filter(r => r.status === 'OPEN').length})</span>
                      </div>
                      {infoRequests.filter(r => r.status === 'OPEN').map(req => {
                        const ansPhoto = infoPhotoAnswers[req.id];
                        const ansGps = infoGpsAnswers[req.id];
                        return (
                          <div key={req.id} className="bg-white border border-amber-200 rounded-lg p-3 space-y-2.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-mono font-bold text-xs border border-amber-300">
                                {req.type}
                              </span>
                              <span className="text-xs text-slate-600">{req.created_at}</span>
                            </div>
                            <p className="text-slate-900 font-medium text-xs leading-relaxed">{req.note}</p>

                            {req.type === 'PHOTO' ? (
                              <div className="space-y-2">
                                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 border border-slate-300 rounded-lg text-xs font-bold text-slate-800 cursor-pointer">
                                  <Camera className="w-3.5 h-3.5 text-emerald-700" />
                                  <span>{ansPhoto ? 'Change Attachment' : 'Upload Photo / PDF (< 6 MB)'}</span>
                                  <input
                                    type="file"
                                    accept="image/*,.pdf"
                                    className="hidden"
                                    onChange={(e) => handleInfoPhotoSelect(req.id, e)}
                                  />
                                </label>
                                {ansPhoto && (
                                  <div className="relative inline-block ml-2 align-middle">
                                    {ansPhoto.startsWith('data:application/pdf') ? (
                                      <span className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-slate-50 text-[11px] font-bold text-slate-800">
                                        <FileText className="w-3.5 h-3.5 text-rose-700" /> PDF attached
                                      </span>
                                    ) : (
                                      <img src={ansPhoto} alt="Response preview" className="w-12 h-12 object-cover rounded border border-slate-300" />
                                    )}
                                    <button
                                      type="button"
                                      onClick={() => setInfoPhotoAnswers(prev => { const n = { ...prev }; delete n[req.id]; return n; })}
                                      className="ml-1.5 text-[11px] text-rose-700 font-bold underline cursor-pointer"
                                    >
                                      Remove photo
                                    </button>
                                  </div>
                                )}
                              </div>
                            ) : req.type === 'GPS' ? (
                              <div className="space-y-2">
                                <button
                                  type="button"
                                  onClick={() => handleInfoGpsTag(req.id)}
                                  disabled={infoGpsLoadingId === req.id}
                                  className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg text-xs font-bold text-blue-900 cursor-pointer"
                                >
                                  <Navigation className="w-3.5 h-3.5 text-rose-600" />
                                  <span>{infoGpsLoadingId === req.id ? 'Tagging GPS...' : (ansGps ? 'Update GPS Location' : 'Tag Live GPS Location')}</span>
                                </button>
                                {ansGps && (
                                  <div className="flex flex-wrap items-center gap-2 text-[11px] bg-blue-50 border border-blue-200 rounded px-2.5 py-1.5 text-blue-950">
                                    <span className="font-bold">GPS: {ansGps.lat.toFixed(5)}, {ansGps.lng.toFixed(5)}</span>
                                    <button
                                      type="button"
                                      onClick={() => setInfoGpsAnswers(prev => { const n = { ...prev }; delete n[req.id]; return n; })}
                                      className="inline-flex items-center gap-1 text-rose-700 font-bold hover:underline cursor-pointer"
                                    >
                                      <Trash2 className="w-3 h-3" /> Remove location
                                    </button>
                                  </div>
                                )}
                              </div>
                            ) : (
                              <input
                                type="text"
                                value={infoTextAnswers[req.id] || ''}
                                onChange={(e) => setInfoTextAnswers(prev => ({ ...prev, [req.id]: e.target.value }))}
                                placeholder={req.type === 'LOCATION_TEXT' ? 'Enter street, landmark, or broad area...' : 'Enter additional details...'}
                                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs outline-none focus:ring-2 focus:ring-blue-600"
                              />
                            )}

                            <div className="flex flex-wrap gap-2 pt-1">
                              <button
                                type="button"
                                disabled={infoSubmittingId === req.id}
                                onClick={() => handleAnswerInfoRequest(req)}
                                className="px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 disabled:bg-slate-400 text-white rounded-lg text-xs font-bold cursor-pointer"
                              >
                                {infoSubmittingId === req.id ? 'Saving...' : submitLabel}
                              </button>
                              <button
                                type="button"
                                disabled={infoSubmittingId === req.id}
                                onClick={() => handleDeclineInfoRequest(req)}
                                className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-700 rounded-lg text-xs font-bold cursor-pointer"
                              >
                                {cantProvideLabel}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}

                {(trackedTicket.status === 'Resolved - awaiting citizen confirmation' || trackedTicket.status === 'Proposed Resolved') && (
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={handleConfirmResolution}
                      className="py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold transition cursor-pointer text-xs"
                    >
                      Confirm Fixed
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowDisputeModal(true)}
                      className="py-2.5 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg font-bold transition cursor-pointer text-xs"
                    >
                      Not fixed (+1 ★)
                    </button>
                  </div>
                )}

                {/* Demo Receipt Button */}
                <button
                  type="button"
                  onClick={() => {
                    setReceiptGrievanceId(trackedTicket.grievance_id);
                    setShowReceiptModal(true);
                  }}
                  className="w-full py-2.5 bg-blue-900 hover:bg-blue-800 text-white rounded-lg font-bold transition cursor-pointer text-xs flex items-center justify-center gap-1.5 shadow-xs"
                >
                  <FileText size={14} />
                  <span>View Receipt & QR Code (Demo)</span>
                </button>

                {!(trackedTicket.status === 'Resolved - awaiting citizen confirmation' || trackedTicket.status === 'Proposed Resolved') && (
                  <button
                    type="button"
                    onClick={() => setShowDisputeModal(true)}
                    className="w-full py-2.5 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg font-bold transition cursor-pointer text-xs"
                  >
                    Not fixed / Dispute Resolution
                  </button>
                )}

                {/* Embedded Live Lifecycle Timeline */}
                <div className="pt-3 border-t border-slate-200">
                  <ComplaintTimeline
                    grievanceId={trackedTicket.grievance_id}
                    role="citizen"
                    currentStatus={trackedTicket.status || ''}
                  />
                </div>
              </div>
            )}
          </div>
        </div>

      </div>
      </>
      )}

      {/* ── Official Complaint Receipt Modal ── */}
      {receiptGrievanceId && (
        <ComplaintReceiptModal
          grievanceId={receiptGrievanceId}
          isOpen={showReceiptModal}
          onClose={() => setShowReceiptModal(false)}
        />
      )}

      {/* ── Dispute Modal ── */}
      {showDisputeModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 border border-slate-300">
            <div className="flex items-center space-x-2 text-rose-700">
              <AlertTriangle className="w-5 h-5" />
              <h3 className="font-bold text-slate-900 text-base">Dispute Grievance Resolution</h3>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              You can dispute any unsatisfactory resolution in this demo portal to reopen the complaint and escalate it for supervisory officer review.
            </p>
            <div>
              <label className="block text-xs font-bold text-slate-800 mb-1">Reason for Dispute / असंतोषाचे कारण:</label>
              <textarea
                rows={3}
                value={disputeReason}
                onChange={(e) => setDisputeReason(e.target.value)}
                placeholder="State clearly why the resolution was incomplete or unsatisfactory..."
                className="w-full p-2.5 border border-slate-300 rounded-lg text-xs outline-none focus:ring-2 focus:ring-rose-500 font-medium"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowDisputeModal(false)}
                className="min-h-[44px] px-4 py-2 border border-slate-300 text-slate-800 rounded-xl text-sm font-bold hover:bg-slate-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleDisputeResolution}
                disabled={!disputeReason.trim()}
                className="min-h-[44px] px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-xl text-sm font-bold transition disabled:bg-slate-300 cursor-pointer shadow-xs"
              >
                Confirm Reopen &amp; Appeal
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Citizen Account Modal */}
      <CitizenAccountModal
        isOpen={showCitizenAccountModal}
        onClose={() => setShowCitizenAccountModal(false)}
        currentUser={currentUser}
      />

    </div>
  );
}
