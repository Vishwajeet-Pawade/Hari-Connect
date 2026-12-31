import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { MapPin, ExternalLink, Navigation, Copy, Check } from 'lucide-react';
import { resolveLocationName } from '../utils/locationResolver';
import { EnterpriseModal, MetaField } from './officer/OfficerUi';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    title: 'Geographical Evidence & Location Details',
    subtitle: (gid) => `Geotagged Complaint Location · ${gid}`,
    copied: 'Copied',
    copyBtn: 'Copy Location Details',
    hotspotBtn: 'View in Hotspot Map',
    gmapsBtn: 'Open in Google Maps',
    closeBtn: 'Close',
    identifiedLbl: 'Identified Location / Address',
    localityLbl: 'Locality:',
    talukaLbl: 'Taluka:',
    districtLbl: 'District:',
    notSpec: 'Not specified',
    mapPreviewLbl: 'Geotag Map Preview',
    noGpsMsg: (t, d) => `GPS coordinates were not captured on submission. Registered under ${t} Taluka, ${d} District.`,
    latLbl: 'Latitude',
    lngLbl: 'Longitude',
    unitLbl: 'Administrative Unit',
    subDiv: (t) => `${t} Sub-Division`,
    na: 'Not available',
    contextLbl: 'Reported Complaint Context',
  },
  mr: {
    title: 'भौगोलिक पुरावा व ठिकाणाचा तपशील',
    subtitle: (gid) => `जिओ-टॅग तक्रार ठिकाण · ${gid}`,
    copied: 'कॉपी केले',
    copyBtn: 'ठिकाणाचा तपशील कॉपी करा',
    hotspotBtn: 'हॉटस्पॉट नकाशावर पहा',
    gmapsBtn: 'Google Maps मध्ये उघडा',
    closeBtn: 'बंद करा',
    identifiedLbl: 'ओळखलेले ठिकाण / पत्ता',
    localityLbl: 'परिसर:',
    talukaLbl: 'तालुका:',
    districtLbl: 'जिल्हा:',
    notSpec: 'नमूद नाही',
    mapPreviewLbl: 'जिओ-टॅग नकाशा दृश्य',
    noGpsMsg: (t, d) => `नोंदणीवेळी GPS निर्देशांक जोडलेले नाहीत. तक्रार ${t} तालुका, ${d} जिल्हा येथे नोंदवली आहे.`,
    latLbl: 'अक्षांश (Latitude)',
    lngLbl: 'रेखांश (Longitude)',
    unitLbl: 'प्रशासकीय विभाग',
    subDiv: (t) => `${t} उपविभाग`,
    na: 'उपलब्ध नाही',
    contextLbl: 'नोंदवलेल्या तक्रारीचा संदर्भ',
  },
  hi: {
    title: 'भौगोलिक प्रमाण और स्थान विवरण',
    subtitle: (gid) => `जियो-टैग शिकायत स्थान · ${gid}`,
    copied: 'कॉपी हुआ',
    copyBtn: 'स्थान विवरण कॉपी करें',
    hotspotBtn: 'हॉटस्पॉट मानचित्र में देखें',
    gmapsBtn: 'Google Maps में खोलें',
    closeBtn: 'बंद करें',
    identifiedLbl: 'चिह्नित स्थान / पता',
    localityLbl: 'इलाका:',
    talukaLbl: 'तालुका:',
    districtLbl: 'जिला:',
    notSpec: 'उल्लिखित नहीं',
    mapPreviewLbl: 'जियो-टैग मानचित्र झलक',
    noGpsMsg: (t, d) => `दर्ज करते समय GPS निर्देशांक संलग्न नहीं किए गए थे। ${t} तालुका, ${d} जिला के अंतर्गत दर्ज।`,
    latLbl: 'अक्षांश (Latitude)',
    lngLbl: 'देशांतर (Longitude)',
    unitLbl: 'प्रशासनिक इकाई',
    subDiv: (t) => `${t} उप-संभाग`,
    na: 'उपलब्ध नहीं',
    contextLbl: 'दर्ज शिकायत का संदर्भ',
  },
};

export default function LocationDetailsModal({ ticket, onClose, onNavigateToHotspot }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const [copied, setCopied] = React.useState(false);

  if (!ticket) return null;

  const lat = Number(ticket.gps_latitude);
  const lng = Number(ticket.gps_longitude);
  const hasCoords = !isNaN(lat) && !isNaN(lng) && lat !== 0 && lng !== 0;
  const locationName = resolveLocationName(ticket);
  const taluka = ticket.broad_location_taluka || ticket.taluka || 'Nanded';
  const district = ticket.district || 'Nanded';
  const locality = ticket.broad_location_locality || ticket.locality || c.notSpec;

  useEffect(() => {
    if (!hasCoords || !mapContainerRef.current) return;
    if (mapInstanceRef.current) {
      mapInstanceRef.current.remove();
      mapInstanceRef.current = null;
    }
    try {
      const map = L.map(mapContainerRef.current, { center: [lat, lng], zoom: 15, zoomControl: true, attributionControl: false });
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19 }).addTo(map);
      const pinIcon = L.divIcon({
        className: 'custom-gps-pin',
        html: `<div style="background-color:#dc2626;width:28px;height:28px;border-radius:50%;border:3px solid #fff;box-shadow:0 4px 8px rgba(0,0,0,0.3);display:flex;align-items:center;justify-content:center;color:white;"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg></div>`,
        iconSize: [28, 28], iconAnchor: [14, 14], popupAnchor: [0, -14],
      });
      L.marker([lat, lng], { icon: pinIcon }).addTo(map)
        .bindPopup(`<div style="font-size:12px;"><strong>${locationName}</strong><div>${ticket.grievance_id || 'N/A'}</div><div>GPS: ${lat.toFixed(5)}, ${lng.toFixed(5)}</div></div>`)
        .openPopup();
      L.circle([lat, lng], { color: '#dc2626', fillColor: '#ef4444', fillOpacity: 0.15, radius: 120 }).addTo(map);
      mapInstanceRef.current = map;
      setTimeout(() => map.invalidateSize(), 200);
    } catch (err) {
      console.error('Error initializing GPS modal map:', err);
    }
    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [lat, lng, hasCoords, locationName, ticket.grievance_id]);

  const handleCopy = () => {
    const coordsLine = hasCoords ? `${lat}, ${lng}` : c.na;
    navigator.clipboard.writeText(`${locationName}\nGPS: ${coordsLine}\nTaluka: ${taluka}, District: ${district}\nID: ${ticket.grievance_id || 'N/A'}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const googleMapsUrl = hasCoords ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${lat},${lng}`)}` : null;

  return (
    <EnterpriseModal
      isOpen={Boolean(ticket)}
      onClose={onClose}
      title={c.title}
      subtitle={c.subtitle(ticket.grievance_id)}
      icon={MapPin}
      maxWidth="max-w-2xl"
      footer={
        <div className="w-full flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={handleCopy} className="min-h-[44px] inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold bg-white text-slate-900 border border-slate-300 hover:bg-slate-100 cursor-pointer">
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-700" /> : <Copy className="w-3.5 h-3.5 text-slate-600" />}
              <span>{copied ? c.copied : c.copyBtn}</span>
            </button>
            {onNavigateToHotspot && (
              <button type="button" onClick={() => { onClose(); onNavigateToHotspot(); }} className="min-h-[44px] inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold bg-blue-700 text-white hover:bg-blue-800 cursor-pointer">
                <MapPin className="w-3.5 h-3.5" />
                <span>{c.hotspotBtn}</span>
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            {googleMapsUrl && (
              <a href={googleMapsUrl} target="_blank" rel="noopener noreferrer" className="min-h-[44px] inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold bg-slate-900 text-white hover:bg-slate-800">
                <ExternalLink className="w-3.5 h-3.5" />
                <span>{c.gmapsBtn}</span>
              </a>
            )}
            <button type="button" onClick={onClose} className="min-h-[44px] px-4 py-2 rounded-md text-xs font-semibold text-slate-800 bg-white border border-slate-300 hover:bg-slate-100 cursor-pointer">
              {c.closeBtn}
            </button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="p-4 rounded-md bg-slate-50 border border-slate-200 border-l-[3px] border-l-blue-700">
          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-600 block">{c.identifiedLbl}</span>
          <h3 className="text-base font-bold text-slate-950 leading-snug mt-0.5">{locationName}</h3>
          <p className="text-xs text-slate-700 mt-1">
            {c.localityLbl} <strong className="text-slate-900">{locality}</strong> · {c.talukaLbl} <strong className="text-slate-900">{taluka}</strong> · {c.districtLbl} <strong className="text-slate-900">{district}</strong>
          </p>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <Navigation className="w-3.5 h-3.5 text-blue-700" />
              <span>{c.mapPreviewLbl}</span>
            </span>
            <span className="text-xs font-mono text-slate-600">WGS84 GPS</span>
          </div>
          {hasCoords ? (
            <div ref={mapContainerRef} className="w-full h-56 rounded-md border border-slate-300 overflow-hidden relative z-0" />
          ) : (
            <div className="w-full h-40 rounded-md border border-slate-200 bg-slate-50 flex items-center justify-center text-xs text-slate-700 font-medium px-4 text-center">
              {c.noGpsMsg(taluka, district)}
            </div>
          )}
        </div>

        <dl className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50 border border-slate-200 rounded-md p-3.5">
          <MetaField label={c.latLbl} value={hasCoords ? `${lat.toFixed(5)}° N` : c.na} mono />
          <MetaField label={c.lngLbl} value={hasCoords ? `${lng.toFixed(5)}° E` : c.na} mono />
          <MetaField label={c.unitLbl} value={c.subDiv(taluka)} />
        </dl>

        <div className="p-3.5 rounded-md bg-slate-50 border border-slate-200 text-xs">
          <span className="font-bold text-slate-800 uppercase tracking-wider block mb-1">{c.contextLbl}</span>
          <p className="text-slate-900 leading-relaxed">"{ticket.complaint_text}"</p>
        </div>
      </div>
    </EnterpriseModal>
  );
}
