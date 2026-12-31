import React, { useEffect, useRef, useState, useMemo } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { MapPin, AlertTriangle, RefreshCw } from 'lucide-react';
import { fetchLiveGrievances } from '../api';
import { SectionPanel, ErrorState } from './officer/OfficerUi';
import { useUi } from '../context/UiContext';

const MAP_COPY = {
  en: {
    title: 'District Spatial Distribution & Hotspot Zones',
    subtitle: 'Protected / sensitive complaints are omitted from map markers; tickets without GPS plot to their reported taluka center',
    allCats: 'All Categories',
    allStatuses: 'All Statuses',
    refresh: 'Refresh',
    highCrit: 'High / Critical',
    medium: 'Medium',
    low: 'Low',
    clusterZone: '3+ Cluster Zone',
    showingOf: (a, b) => `Showing ${a} of ${b} public markers`,
    hotspots: (n) => `${n} Hotspot Zone(s)`,
    errTitle: 'Unable to Load Map Records',
    loading: 'Loading geospatial complaint markers...',
    popupHotspot: 'Civic Hotspot Zone',
    popupActive: (n) => `${n} Active Grievances`,
    popupWithin: 'within 3.5 km',
    popupCat: 'Category:',
    popupStatus: 'Status:',
    popupCitizen: 'Citizen:',
    popupDate: 'Date:',
    popupViewBtn: 'View Case Dossier',
    errLoad: 'Unable to load spatial grievance data.',
  },
  mr: {
    title: 'जिल्हा भौगोलिक वितरण आणि हॉटस्पॉट क्षेत्रे',
    subtitle: 'गोपनीय तक्रारी नकाशावरून वगळल्या आहेत; GPS नसलेल्या तक्रारी त्यांच्या तालुका केंद्रावर दर्शवल्या आहेत',
    allCats: 'सर्व प्रवर्ग',
    allStatuses: 'सर्व स्थिती',
    refresh: 'ताजे करा',
    highCrit: 'उच्च / अतितातडी',
    medium: 'मध्यम',
    low: 'कमी',
    clusterZone: '३+ गट क्षेत्र',
    showingOf: (a, b) => `${b} पैकी ${a} सार्वजनिक खुणा दिसत आहेत`,
    hotspots: (n) => `${n} हॉटस्पॉट क्षेत्र(े)`,
    errTitle: 'नकाशा माहिती लोड करता आली नाही',
    loading: 'नकाशावरील तक्रार खुणा लोड होत आहेत...',
    popupHotspot: 'हॉटस्पॉट क्षेत्र',
    popupActive: (n) => `${n} सक्रिय तक्रारी`,
    popupWithin: '३.५ किमी परिसरात',
    popupCat: 'प्रवर्ग:',
    popupStatus: 'स्थिती:',
    popupCitizen: 'नागरिक:',
    popupDate: 'दिनांक:',
    popupViewBtn: 'सविस्तर तक्रार पहा',
    errLoad: 'नकाशावरील तक्रार माहिती लोड करता आली नाही.',
  },
  hi: {
    title: 'जिला भौगोलिक वितरण एवं हॉटस्पॉट क्षेत्र',
    subtitle: 'गोपनीय शिकायतें मानचित्र से हटाई गई हैं; बिना GPS वाली शिकायतें तालुका केंद्र पर दिखाई जाती हैं',
    allCats: 'सभी श्रेणियाँ',
    allStatuses: 'सभी स्थितियाँ',
    refresh: 'रीफ़्रेश करें',
    highCrit: 'उच्च / गंभीर',
    medium: 'मध्यम',
    low: 'सामान्य',
    clusterZone: '3+ समूह क्षेत्र',
    showingOf: (a, b) => `${b} में से ${a} सार्वजनिक चिह्न दिख रहे हैं`,
    hotspots: (n) => `${n} हॉटस्पॉट क्षेत्र`,
    errTitle: 'मानचित्र डेटा लोड नहीं हो सका',
    loading: 'भौगोलिक शिकायत चिह्न लोड हो रहे हैं...',
    popupHotspot: 'हॉटस्पॉट क्षेत्र',
    popupActive: (n) => `${n} सक्रिय शिकायतें`,
    popupWithin: '3.5 किमी के भीतर',
    popupCat: 'श्रेणी:',
    popupStatus: 'स्थिति:',
    popupCitizen: 'नागरिक:',
    popupDate: 'दिनांक:',
    popupViewBtn: 'पूरा विवरण देखें',
    errLoad: 'भौगोलिक शिकायत डेटा लोड नहीं हो सका।',
  },
};

const TALUKA_COORDINATES = {
  nanded:      [19.1383, 77.3210],
  mukhed:      [18.1234, 77.6789],
  degloor:     [18.5432, 77.8901],
  biloli:      [18.7654, 77.5432],
  kandhar:     [18.3456, 77.6543],
  ardhapur:    [19.2600, 77.4100],
  mudkhed:     [19.1700, 77.5200],
  bhokar:      [19.2200, 77.6700],
  loha:        [18.9500, 77.1200],
  hadgaon:     [19.4900, 77.6500],
  kinwat:      [19.6300, 78.2000],
  himayatnagar:[19.3400, 77.8900],
  dharmabad:   [18.9000, 77.8500],
  umri:        [19.0500, 77.7000],
  naigaon:     [18.8500, 77.5300],
  nashik:      [19.9975, 73.7898],
  pune:        [18.5204, 73.8567],
};

const DEFAULT_CENTER = [19.1383, 77.3210];

function getCoordinatesForTicket(ticket, index) {
  if (ticket.gps_latitude && ticket.gps_longitude) {
    const lat = Number(ticket.gps_latitude);
    const lng = Number(ticket.gps_longitude);
    if (!isNaN(lat) && !isNaN(lng) && lat !== 0 && lng !== 0) {
      return [lat, lng];
    }
  }

  const talukaKey = (ticket.broad_location_taluka || 'nanded').toLowerCase().trim();
  const base = TALUKA_COORDINATES[talukaKey] || DEFAULT_CENTER;

  const hash = Math.abs(
    (ticket.grievance_id || `${index}`).split('').reduce((acc, c) => acc + c.charCodeAt(0), index * 37)
  );
  const angle = (hash % 360) * (Math.PI / 180);
  const radius = 0.008 + ((hash % 15) * 0.002);

  return [
    base[0] + radius * Math.cos(angle),
    base[1] + (radius * 1.2) * Math.sin(angle),
  ];
}

function getPriorityColor(priority = '') {
  const p = (priority || '').toUpperCase();
  if (p === 'CRITICAL' || p === 'HIGH') return '#dc2626';
  if (p === 'MEDIUM') return '#d97706';
  return '#16a34a';
}

function createPinIcon(priority) {
  const color = getPriorityColor(priority);
  const html = `
    <div style="position:relative;width:26px;height:26px;display:flex;align-items:center;justify-content:center;">
      <div style="width:22px;height:22px;background-color:${color};border:2.5px solid #ffffff;border-radius:50% 50% 50% 0;transform:rotate(-45deg);box-shadow:0 2px 6px rgba(15,23,42,0.3);"></div>
      <div style="position:absolute;top:6px;width:7px;height:7px;background-color:#ffffff;border-radius:50%;"></div>
    </div>
  `;
  return L.divIcon({
    html,
    className: 'custom-map-pin',
    iconSize: [26, 26],
    iconAnchor: [13, 26],
    popupAnchor: [0, -26]
  });
}

export default function HotspotMap({ onViewDetails }) {
  const { lang } = useUi();
  const c = MAP_COPY[lang] || MAP_COPY.en;
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const layerGroupRef = useRef(null);

  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const onViewDetailsRef = useRef(onViewDetails);
  const ticketsByIdRef = useRef({});
  useEffect(() => {
    onViewDetailsRef.current = onViewDetails;
  }, [onViewDetails]);

  const loadGrievances = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await fetchLiveGrievances();
      setTickets(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load tickets for map:', err);
      setLoadError(err?.message || c.errLoad);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGrievances();
  }, []);

  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: DEFAULT_CENTER,
      zoom: 10,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 18,
    }).addTo(map);

    const layerGroup = L.layerGroup().addTo(map);
    layerGroupRef.current = layerGroup;
    mapInstanceRef.current = map;

    const handlePopupClick = (e) => {
      const btn = e.target?.closest?.('[data-view-ticket]');
      if (!btn) return;
      const gid = btn.getAttribute('data-view-ticket');
      const ticketObj = ticketsByIdRef.current[gid];
      if (ticketObj && onViewDetailsRef.current) {
        onViewDetailsRef.current(ticketObj);
      }
    };
    const containerEl = mapContainerRef.current;
    containerEl?.addEventListener('click', handlePopupClick);

    return () => {
      containerEl?.removeEventListener('click', handlePopupClick);
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  const uniqueCategories = useMemo(() => {
    const set = new Set();
    tickets.forEach((t) => { if (t.category) set.add(t.category); });
    return Array.from(set).sort();
  }, [tickets]);

  const uniqueStatuses = useMemo(() => {
    const set = new Set();
    tickets.forEach((t) => { if (t.status) set.add(t.status); });
    return Array.from(set).sort();
  }, [tickets]);

  const filteredTickets = useMemo(() => {
    return tickets.filter((t) => {
      if (t.sensitive || t.identity_hiding || t.policy_gate_status === 'HUMAN_REVIEW_REQUIRED') {
        return false;
      }
      const matchesCat = categoryFilter === 'ALL' || t.category === categoryFilter;
      const matchesStatus = statusFilter === 'ALL' || t.status === statusFilter;
      return matchesCat && matchesStatus;
    });
  }, [tickets, categoryFilter, statusFilter]);

  const hotspots = useMemo(() => {
    const clusters = [];
    const pointsWithCoords = filteredTickets.map((t, idx) => ({
      ticket: t,
      coords: getCoordinatesForTicket(t, idx)
    }));

    const visited = new Set();
    const thresholdKm = 3.5;

    for (let i = 0; i < pointsWithCoords.length; i++) {
      if (visited.has(i)) continue;
      const group = [pointsWithCoords[i]];

      for (let j = i + 1; j < pointsWithCoords.length; j++) {
        const dLat = (pointsWithCoords[i].coords[0] - pointsWithCoords[j].coords[0]) * 111;
        const dLng = (pointsWithCoords[i].coords[1] - pointsWithCoords[j].coords[1]) * 111 * Math.cos(pointsWithCoords[i].coords[0] * Math.PI / 180);
        const dist = Math.sqrt(dLat * dLat + dLng * dLng);

        if (dist <= thresholdKm) {
          group.push(pointsWithCoords[j]);
          visited.add(j);
        }
      }

      if (group.length >= 3) {
        const avgLat = group.reduce((s, p) => s + p.coords[0], 0) / group.length;
        const avgLng = group.reduce((s, p) => s + p.coords[1], 0) / group.length;
        clusters.push({
          lat: avgLat,
          lng: avgLng,
          count: group.length,
          taluka: group[0].ticket.broad_location_taluka || 'District Area',
          locality: group[0].ticket.broad_location_locality || 'Civic Zone'
        });
      }
    }
    return clusters;
  }, [filteredTickets]);

  useEffect(() => {
    const map = mapInstanceRef.current;
    const layerGroup = layerGroupRef.current;
    if (!map || !layerGroup) return;

    layerGroup.clearLayers();

    hotspots.forEach((hs) => {
      const circle = L.circle([hs.lat, hs.lng], {
        color: '#dc2626',
        fillColor: '#ef4444',
        fillOpacity: 0.16,
        radius: 2800,
        weight: 2,
        dashArray: '4, 6'
      });

      circle.bindPopup(`
        <div style="font-family:system-ui,sans-serif;font-size:12px;line-height:1.45;">
          <div style="font-weight:700;color:#991b1b;">${c.popupHotspot}</div>
          <div style="margin-top:4px;color:#0f172a;"><strong>${c.popupActive(hs.count)}</strong> ${c.popupWithin}</div>
          <div style="color:#475569;font-size:11px;margin-top:2px;">${hs.taluka} · ${hs.locality}</div>
        </div>
      `);
      circle.addTo(layerGroup);
    });

    const nextById = {};
    filteredTickets.forEach((ticket, idx) => {
      if (ticket.grievance_id) nextById[ticket.grievance_id] = ticket;
      const coords = getCoordinatesForTicket(ticket, idx);
      const icon = createPinIcon(ticket.priority);
      const marker = L.marker(coords, { icon });

      const citizenName = ticket.citizen_name || 'Citizen';
      const submissionDate = ticket.submission_date || '—';
      const category = ticket.category || 'General';
      const status = ticket.status || 'In Progress';
      const priority = (ticket.priority || 'MEDIUM').toUpperCase();
      const priorityColor = getPriorityColor(priority);

      const popupContent = `
        <div style="font-family:system-ui,sans-serif;font-size:12px;min-width:220px;line-height:1.45;">
          <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:6px;margin-bottom:6px;">
            <strong style="color:#0f172a;font-size:13px;font-family:monospace;">${ticket.grievance_id}</strong>
            <span style="font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;background-color:${priorityColor}15;color:${priorityColor};border:1px solid ${priorityColor}40;">${priority}</span>
          </div>
          <div style="margin-bottom:3px;"><span style="color:#475569;">${c.popupCat}</span> <strong style="color:#0f172a;">${category}</strong></div>
          <div style="margin-bottom:3px;"><span style="color:#475569;">${c.popupStatus}</span> <span style="color:#1e293b;font-weight:600;">${status}</span></div>
          <div style="margin-bottom:3px;"><span style="color:#475569;">${c.popupCitizen}</span> <strong style="color:#0f172a;">${citizenName}</strong></div>
          <div style="margin-bottom:3px;"><span style="color:#475569;">${c.popupDate}</span> <span style="color:#334155;">${submissionDate}</span></div>
          <div style="margin-top:6px;padding-top:6px;border-top:1px solid #f1f5f9;font-size:11px;color:#475569;">
            ${ticket.broad_location_taluka || 'Nanded'} · ${ticket.broad_location_locality || 'District Area'}
          </div>
          ${onViewDetailsRef.current ? `
            <button type="button" data-view-ticket="${ticket.grievance_id}" style="margin-top:8px;width:100%;padding:8px 10px;background-color:#0f172a;color:#ffffff;border:none;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer;">${c.popupViewBtn}</button>
          ` : ''}
        </div>
      `;

      marker.bindPopup(popupContent);
      marker.addTo(layerGroup);
    });
    ticketsByIdRef.current = nextById;
  }, [filteredTickets, hotspots, lang]);

  return (
    <div className="space-y-4">
      <SectionPanel
        title={c.title}
        subtitle={c.subtitle}
        icon={MapPin}
        headerRight={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={c.allCats}
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="min-h-[44px] px-3 py-2 text-xs font-semibold bg-slate-50 border border-slate-300 rounded-md outline-none focus:bg-white focus:ring-2 focus:ring-blue-700 text-slate-900 cursor-pointer"
            >
              <option value="ALL">{c.allCats} ({tickets.length})</option>
              {uniqueCategories.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>

            <select
              aria-label={c.allStatuses}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="min-h-[44px] px-3 py-2 text-xs font-semibold bg-slate-50 border border-slate-300 rounded-md outline-none focus:bg-white focus:ring-2 focus:ring-blue-700 text-slate-900 cursor-pointer"
            >
              <option value="ALL">{c.allStatuses}</option>
              {uniqueStatuses.map((st) => (
                <option key={st} value={st}>{st}</option>
              ))}
            </select>

            <button
              type="button"
              onClick={loadGrievances}
              disabled={loading}
              className="min-h-[44px] px-3.5 py-2 text-slate-900 bg-white hover:bg-slate-50 border border-slate-300 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> {c.refresh}
            </button>
          </div>
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-700">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <span className="w-2.5 h-2.5 rounded-full bg-red-600 inline-block" /> {c.highCrit}
            </span>
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-600 inline-block" /> {c.medium}
            </span>
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <span className="w-2.5 h-2.5 rounded-full bg-green-600 inline-block" /> {c.low}
            </span>
            <span className="inline-flex items-center gap-1.5 font-bold text-rose-800">
              <span className="w-3 h-3 rounded-full border-2 border-dashed border-red-600 bg-red-100 inline-block" /> {c.clusterZone}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3 officer-tabular">
            <span>{c.showingOf(filteredTickets.length, tickets.length)}</span>
            {hotspots.length > 0 && (
              <span className="inline-flex items-center gap-1.5 text-rose-900 font-bold bg-rose-50 px-2.5 py-0.5 rounded border border-rose-300">
                <AlertTriangle size={12} /> {c.hotspots(hotspots.length)}
              </span>
            )}
          </div>
        </div>
      </SectionPanel>

      {loadError && (
        <ErrorState title={c.errTitle} message={loadError} onRetry={loadGrievances} />
      )}

      {/* Map Canvas */}
      <div className="relative bg-white rounded-lg border border-slate-200 shadow-2xs overflow-hidden h-[560px]">
        {loading && (
          <div className="absolute inset-0 bg-white/80 z-[1000] flex items-center justify-center text-slate-800 text-xs font-semibold">
            <RefreshCw size={16} className="animate-spin mr-2 text-blue-700" />
            {c.loading}
          </div>
        )}
        <div ref={mapContainerRef} className="w-full h-full z-10" />
      </div>
    </div>
  );
}
