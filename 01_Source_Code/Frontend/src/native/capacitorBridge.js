import { Capacitor } from '@capacitor/core';
import { App as CapApp } from '@capacitor/app';
import { StatusBar, Style } from '@capacitor/status-bar';
import { Browser } from '@capacitor/browser';
import { Filesystem, Directory } from '@capacitor/filesystem';
import { Share } from '@capacitor/share';

let initialized = false;
let lastRootBackAt = 0;

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || '');
      const commaIdx = result.indexOf(',');
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
    };
    reader.onerror = () => reject(new Error('Failed to encode file for download.'));
    reader.readAsDataURL(blob);
  });
}

export async function saveAndShareNativeDownload(blob, filename) {
  const safeName = String(filename || 'download.pdf').replace(/[^A-Za-z0-9._-]/g, '_');
  const base64Data = await blobToBase64(blob);
  const written = await Filesystem.writeFile({
    path: safeName,
    data: base64Data,
    directory: Directory.Cache,
    recursive: true,
  });
  await Share.share({
    title: safeName,
    url: written.uri,
    dialogTitle: safeName,
  });
  return true;
}

export function initCapacitorShell() {
  if (initialized || typeof window === 'undefined') return;
  initialized = true;

  if (!Capacitor.isNativePlatform()) {
    return;
  }

  // Configure native status bar cleanly inside safe bounds
  (async () => {
    try {
      await StatusBar.setOverlaysWebView({ overlay: false });
      await StatusBar.setBackgroundColor({ color: '#05333A' });
      await StatusBar.setStyle({ style: Style.Dark });
    } catch {
      // Safe fallback when status bar API is restricted by OS version
    }
  })();

  // Intercept external links so target="_blank" opens in Android Custom Tabs / Browser
  document.addEventListener(
    'click',
    (event) => {
      const anchor = event.target?.closest?.('a[href]');
      if (!anchor) return;
      const href = anchor.getAttribute('href') || '';
      if (!href || href.startsWith('#') || href.startsWith('tel:') || href.startsWith('mailto:') || href.startsWith('blob:') || href.startsWith('data:')) {
        return;
      }
      let parsed;
      try {
        parsed = new URL(href, window.location.href);
      } catch {
        return;
      }
      const isHttp = parsed.protocol === 'http:' || parsed.protocol === 'https:';
      const isSameWebViewOrigin = parsed.origin === window.location.origin;
      const wantsNewTab = anchor.getAttribute('target') === '_blank';
      if (isHttp && (!isSameWebViewOrigin || wantsNewTab)) {
        event.preventDefault();
        Browser.open({ url: parsed.toString() }).catch(() => {
          window.location.href = parsed.toString();
        });
      }
    },
    true
  );

  // Hardware Android back button routing
  CapApp.addListener('backButton', ({ canGoBack }) => {
    const backEvent = new CustomEvent('samadhan:android-back', {
      cancelable: true,
      detail: { canGoBack: Boolean(canGoBack) },
    });
    const notHandled = window.dispatchEvent(backEvent);
    if (!notHandled) {
      return;
    }

    if (canGoBack && window.history.length > 1) {
      window.history.back();
      return;
    }

    const now = Date.now();
    if (now - lastRootBackAt < 2000) {
      CapApp.exitApp();
    } else {
      lastRootBackAt = now;
    }
  });
}
