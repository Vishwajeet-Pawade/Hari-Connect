import { analyzeIntake } from '../api';

/**
 * Shared MediaRecorder fallback for environments without Web SpeechRecognition
 * (such as Android WebView). Records audio in memory without storing files on disk
 * and sends base64 audio to the backend /intake endpoint for transcription.
 */
export async function startAudioFallbackRecorder({
  language = 'mr',
  onStart,
  onStop,
  onTranscript,
  onError,
}) {
  if (!navigator.mediaDevices?.getUserMedia || typeof window.MediaRecorder === 'undefined') {
    onError?.(
      language === 'mr'
        ? 'या डिव्हाइसवर व्हॉइस रेकॉर्डिंग उपलब्ध नाही. कृपया लिहा.'
        : language === 'hi'
          ? 'इस डिवाइस पर वॉइस रिकॉर्डिंग उपलब्ध नहीं है। कृपया लिखें।'
          : 'Voice recording is unavailable on this device. Please type your complaint.'
    );
    return null;
  }

  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (micErr) {
    onError?.(`Microphone permission or access issue (${micErr?.message || 'Unavailable'}).`);
    return null;
  }

  const mimeType = window.MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '';
  const recorder = mimeType ? new window.MediaRecorder(stream, { mimeType }) : new window.MediaRecorder(stream);
  const chunks = [];

  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) {
      chunks.push(ev.data);
    }
  };

  recorder.onstop = async () => {
    onStop?.();
    stream.getTracks().forEach((tr) => tr.stop());
    const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
    if (!blob.size) {
      onError?.('No audio captured. Please speak clearly or type your complaint.');
      return;
    }
    try {
      const audioBase64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onloadend = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
      });
      const res = await analyzeIntake({ audio_base64: audioBase64, language });
      const transcript = String(res?.original_text || res?.description || '').trim();
      if (transcript) {
        onTranscript?.(transcript, res);
      } else {
        onError?.('Audio could not be transcribed right now. Please type your complaint.');
      }
    } catch (err) {
      onError?.(err?.message || 'Audio transcription failed. Please type your complaint.');
    }
  };

  recorder.start();
  onStart?.();
  return {
    stop: () => {
      try {
        if (recorder.state !== 'inactive') recorder.stop();
      } catch {}
    },
  };
}
