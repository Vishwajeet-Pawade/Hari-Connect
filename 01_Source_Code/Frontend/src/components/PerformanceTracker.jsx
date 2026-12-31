import React, { useState, useEffect, useMemo } from 'react';
import {
  Trophy, AlertTriangle, CheckCircle2,
  Clock, RefreshCw, Search, Building2, ChevronUp, ChevronDown
} from 'lucide-react';
import { fetchPerformanceLeaderboard, fetchSupervisorBottlenecks, fetchDepartmentOfficerPerformance } from '../api';
import { SectionPanel, EmptyState, ErrorState, LoadingState } from './officer/OfficerUi';
import { useUi } from '../context/UiContext';

const COPY = {
  en: {
    errTitle: 'Performance Metrics Unavailable',
    errLoad: 'Unable to load departmental performance metrics.',
    totalAssigned: 'Total Assigned',
    acrossDepts: 'Across all departments',
    totalResolved: 'Total Resolved',
    overallRate: 'Overall rate:',
    slaBreaches: 'SLA Breaches',
    requiresReview: 'Requires supervisory review',
    topPerforming: 'Top Performing',
    noData: 'No data',
    avgSuffix: 'd avg',
    rateSuffix: '% rate',
    lbTitle: 'Department & Officer SLA Leaderboard',
    lbSub: 'Departmental redressal velocity and SLA compliance rankings (live operational data)',
    searchPh: 'Search department...',
    refreshAria: 'Refresh Leaderboard',
    compKey: 'Compliance Key:',
    compHigh: '≥ 80% Compliant',
    compMod: '50–79% Moderate',
    compLow: '< 50% Lagging',
    sortHint: 'Click column headers to sort',
    loadingLb: 'Loading department leaderboard...',
    noMatch: 'No departments match your search',
    emptyLiveTitle: 'No live grievances recorded yet',
    emptyLiveSub: 'Performance metrics will appear here once citizens submit live complaints.',
    emptyBnTitle: 'No taluka or category bottlenecks yet',
    emptyBnSub: 'Live grievance volume by taluka and category will populate here once tickets exist.',
    clearSearch: 'Clear search',
    cols: {
      rank: 'Rank',
      department_name: 'Department',
      total_assigned: 'Assigned',
      resolved: 'Resolved',
      avg_days: 'Avg Days',
      sla_breached: 'SLA Breached',
      resolution_rate: 'Rate %',
    },
    bnTitle: 'Supervisor Bottleneck Matrix (Taluka × Category)',
    bnSub: 'High-friction taluka and grievance category intersections ranked by SLA breach risk and backlog',
    bnTaluka: 'Taluka',
    bnCat: 'Category',
    bnTotal: 'Total',
    bnOpen: 'Open',
    bnBreach: 'SLA Breached / Risk',
    bnRate: 'Breach Rate',
    bnAvg: 'Avg Days',
  },
  mr: {
    errTitle: 'कामगिरी आकडेवारी उपलब्ध नाही',
    errLoad: 'विभागीय कामगिरी आकडेवारी लोड करता आली नाही.',
    totalAssigned: 'एकूण नेमलेल्या तक्रारी',
    acrossDepts: 'सर्व विभागांमध्ये',
    totalResolved: 'एकूण सोडवलेल्या',
    overallRate: 'एकूण दर:',
    slaBreaches: 'SLA मुदतबाह्य',
    requiresReview: 'पर्यवेक्षक तपासणी आवश्यक',
    topPerforming: 'सर्वोत्तम कामगिरी',
    noData: 'माहिती नाही',
    avgSuffix: 'दि. सरासरी',
    rateSuffix: '% दर',
    lbTitle: 'विभाग व अधिकारी SLA कामगिरी तक्ता',
    lbSub: 'विभागीय निराकरण वेग आणि SLA पूर्तता क्रमवारी',
    searchPh: 'विभाग शोधा...',
    refreshAria: 'ताजे करा',
    compKey: 'पूर्तता श्रेणी:',
    compHigh: '≥ ८०% उत्तम',
    compMod: '५०–७९% मध्यम',
    compLow: '< ५०% मागे',
    sortHint: 'क्रमवारीसाठी रकान्यावर क्लिक करा',
    loadingLb: 'विभाग कामगिरी तक्ता लोड होत आहे...',
    noMatch: 'शोधानुसार विभाग आढळला नाही',
    emptyLiveTitle: 'अद्याप थेट तक्रारी नोंदवलेल्या नाहीत',
    emptyLiveSub: 'नागरिकांनी थेट तक्रारी दाखल केल्यावर कामगिरी आकडेवारी येथे दिसेल.',
    emptyBnTitle: 'अद्याप तालुका किंवा प्रवर्ग अडथळे नाहीत',
    emptyBnSub: 'थेट तक्रारी नोंदवल्यानंतर तालुका व प्रवर्गनिहाय विश्लेषण येथे दिसेल.',
    clearSearch: 'शोध रिकामा करा',
    cols: {
      rank: 'क्रमांक',
      department_name: 'विभाग',
      total_assigned: 'नेमलेल्या',
      resolved: 'सोडवलेल्या',
      avg_days: 'सरासरी दिवस',
      sla_breached: 'मुदतबाह्य',
      resolution_rate: 'दर %',
    },
    bnTitle: 'अडथळा विश्लेषण तक्ता (तालुका × प्रवर्ग)',
    bnSub: 'SLA मुदतबाह्य धोका व प्रलंबित संख्येनुसार तालुका आणि प्रवर्गांची क्रमवारी',
    bnTaluka: 'तालुका',
    bnCat: 'प्रवर्ग',
    bnTotal: 'एकूण',
    bnOpen: 'प्रलंबित',
    bnBreach: 'मुदतबाह्य / धोका',
    bnRate: 'उल्लंघन दर',
    bnAvg: 'सरासरी दिवस',
  },
  hi: {
    errTitle: 'प्रदर्शन आंकड़े उपलब्ध नहीं हैं',
    errLoad: 'विभागीय प्रदर्शन आंकड़े लोड नहीं हो सके।',
    totalAssigned: 'कुल आवंटित',
    acrossDepts: 'सभी विभागों में',
    totalResolved: 'कुल निस्तारित',
    overallRate: 'कुल दर:',
    slaBreaches: 'SLA उल्लंघन',
    requiresReview: 'पर्यवेक्षक समीक्षा आवश्यक',
    topPerforming: 'सर्वश्रेष्ठ प्रदर्शन',
    noData: 'कोई डेटा नहीं',
    avgSuffix: 'दिन औसत',
    rateSuffix: '% दर',
    lbTitle: 'विभाग एवं अधिकारी SLA लीडरबोर्ड',
    lbSub: 'विभागीय निस्तारण गति और SLA अनुपालन रैंकिंग',
    searchPh: 'विभाग खोजें...',
    refreshAria: 'रीफ़्रेश करें',
    compKey: 'अनुपालन स्तर:',
    compHigh: '≥ 80% उत्तम',
    compMod: '50–79% मध्यम',
    compLow: '< 50% पिछड़ा',
    sortHint: 'क्रम बदलने के लिए कॉलम शीर्षक पर क्लिक करें',
    loadingLb: 'विभाग लीडरबोर्ड लोड हो रहा है...',
    noMatch: 'खोज के अनुसार कोई विभाग नहीं मिला',
    emptyLiveTitle: 'अभी तक कोई लाइव शिकायत दर्ज नहीं है',
    emptyLiveSub: 'नागरिकों द्वारा लाइव शिकायत दर्ज करने पर प्रदर्शन आंकड़े यहाँ दिखेंगे।',
    emptyBnTitle: 'अभी तक कोई तालुका या श्रेणी अवरोध नहीं है',
    emptyBnSub: 'लाइव शिकायतें दर्ज होने पर तालुका और श्रेणी विश्लेषण यहाँ दिखाई देगा।',
    clearSearch: 'खोज साफ़ करें',
    cols: {
      rank: 'रैंक',
      department_name: 'विभाग',
      total_assigned: 'आवंटित',
      resolved: 'निस्तारित',
      avg_days: 'औसत दिन',
      sla_breached: 'अतिदेय',
      resolution_rate: 'दर %',
    },
    bnTitle: 'अवरोध मैट्रिक्स (तालुका × श्रेणी)',
    bnSub: 'SLA जोखिम और लंबित मामलों के अनुसार तालुका व श्रेणी का विश्लेषण',
    bnTaluka: 'तालुका',
    bnCat: 'श्रेणी',
    bnTotal: 'कुल',
    bnOpen: 'सक्रिय',
    bnBreach: 'अतिदेय / जोखिम',
    bnRate: 'उल्लंघन दर',
    bnAvg: 'औसत दिन',
  },
};

export default function PerformanceTracker({ showBottlenecks = true, currentUser = null }) {
  const { lang } = useUi();
  const c = COPY[lang] || COPY.en;
  const isDeptSupervisor = currentUser?.role === 'supervisor' && Boolean(currentUser?.department_id);
  const isDeptOfficer = currentUser?.role === 'officer' && Boolean(currentUser?.department_id);
  const isSingleDeptScoped = isDeptSupervisor || isDeptOfficer;
  const canDrillDown = currentUser?.role === 'admin' || (currentUser?.role === 'supervisor' && !currentUser?.department_id);
  const [data, setData] = useState([]);
  const [bottlenecks, setBottlenecks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [sortField, setSortField] = useState('rank');
  const [sortAsc, setSortAsc] = useState(true);
  const [selectedDept, setSelectedDept] = useState(null);
  const [deptOfficers, setDeptOfficers] = useState([]);
  const [deptOfficersLoading, setDeptOfficersLoading] = useState(false);

  const openDepartmentOfficers = async (deptId, deptName) => {
    setSelectedDept({ department_id: deptId, department_name: deptName || deptId });
    setDeptOfficersLoading(true);
    try {
      const res = await fetchDepartmentOfficerPerformance(deptId);
      setSelectedDept({
        department_id: res?.department_id || deptId,
        department_name: res?.department_name || deptName || deptId,
      });
      setDeptOfficers(Array.isArray(res?.officers) ? res.officers : []);
    } catch (err) {
      setLoadError(err?.message || c.errLoad);
    } finally {
      setDeptOfficersLoading(false);
    }
  };

  const loadPerformanceData = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [leaderboard, bnRes] = await Promise.all([
        fetchPerformanceLeaderboard(),
        showBottlenecks
          ? fetchSupervisorBottlenecks().catch(() => ({ rows: [] }))
          : Promise.resolve({ rows: [] }),
      ]);
      setData(Array.isArray(leaderboard) ? leaderboard : []);
      setBottlenecks(Array.isArray(bnRes?.rows) ? bnRes.rows : []);
      if (isSingleDeptScoped && currentUser?.department_id) {
        await openDepartmentOfficers(currentUser.department_id, currentUser.department_name || currentUser.department_id);
      }
    } catch (err) {
      console.error('Failed to load performance leaderboard:', err);
      setLoadError(err?.message || c.errLoad);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPerformanceData();
  }, []);

  const filteredData = useMemo(() => {
    const result = data.filter((d) =>
      (d.department_name || '').toLowerCase().includes(searchTerm.toLowerCase()) ||
      (d.department_id || '').toLowerCase().includes(searchTerm.toLowerCase())
    );
    result.sort((a, b) => {
      let valA = a[sortField];
      let valB = b[sortField];
      if (typeof valA === 'string') valA = valA.toLowerCase();
      if (typeof valB === 'string') valB = valB.toLowerCase();
      if (valA < valB) return sortAsc ? -1 : 1;
      if (valA > valB) return sortAsc ? 1 : -1;
      return 0;
    });
    return result;
  }, [data, searchTerm, sortField, sortAsc]);

  const handleSort = (field) => {
    if (sortField === field) {
      setSortAsc(!sortAsc);
    } else {
      setSortField(field);
      setSortAsc(true);
    }
  };

  const totals = useMemo(() => {
    const totalAssigned = data.reduce((acc, d) => acc + (d.total_assigned || 0), 0);
    const totalResolved = data.reduce((acc, d) => acc + (d.resolved || 0), 0);
    const totalBreached = data.reduce((acc, d) => acc + (d.sla_breached || 0), 0);
    const overallRate = totalAssigned > 0 ? ((totalResolved / totalAssigned) * 100).toFixed(1) : 0;
    const topDept = data.length > 0 ? data[0] : null;
    return { totalAssigned, totalResolved, totalBreached, overallRate, topDept };
  }, [data]);

  const getRateBadge = (rate) => {
    const num = Number(rate);
    if (num >= 80) {
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-bold bg-emerald-50 text-emerald-900 border border-emerald-200 officer-tabular">
          <CheckCircle2 size={12} /> {num}%
        </span>
      );
    }
    if (num >= 50) {
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-bold bg-amber-50 text-amber-900 border border-amber-300 officer-tabular">
          {num}%
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-bold bg-rose-50 text-rose-900 border border-rose-300 officer-tabular">
        <AlertTriangle size={12} /> {num}%
      </span>
    );
  };

  const getRankBadge = (rank) => {
    if (rank === 1) {
      return <span className="inline-flex items-center justify-center px-2 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-300 font-bold text-xs officer-tabular">#1</span>;
    }
    if (rank === 2 || rank === 3) {
      return <span className="inline-flex items-center justify-center px-2 py-0.5 rounded bg-slate-100 text-slate-900 border border-slate-300 font-bold text-xs officer-tabular">#{rank}</span>;
    }
    return <span className="text-xs font-bold text-slate-700 pl-1 officer-tabular">#{rank}</span>;
  };

  return (
    <div className="space-y-5">
      {loadError && (
        <ErrorState title={c.errTitle} message={loadError} onRetry={loadPerformanceData} />
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-lg border border-slate-200 shadow-2xs">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center justify-between">
            <span>{c.totalAssigned}</span>
            <Building2 size={15} className="text-blue-700" />
          </div>
          <div className="text-2xl font-extrabold text-slate-950 mt-2 officer-tabular">{totals.totalAssigned}</div>
          <div className="text-xs text-slate-600 mt-1">{c.acrossDepts}</div>
        </div>

        <div className="bg-white p-4 rounded-lg border border-slate-200 shadow-2xs">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center justify-between">
            <span>{c.totalResolved}</span>
            <CheckCircle2 size={15} className="text-emerald-700" />
          </div>
          <div className="text-2xl font-extrabold text-emerald-800 mt-2 officer-tabular">{totals.totalResolved}</div>
          <div className="text-xs text-slate-600 mt-1 officer-tabular">{c.overallRate} <strong className="text-slate-900">{totals.overallRate}%</strong></div>
        </div>

        <div className="bg-white p-4 rounded-lg border border-slate-200 shadow-2xs">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center justify-between">
            <span>{c.slaBreaches}</span>
            <AlertTriangle size={15} className="text-rose-700" />
          </div>
          <div className="text-2xl font-extrabold text-rose-800 mt-2 officer-tabular">{totals.totalBreached}</div>
          <div className="text-xs text-slate-600 mt-1">{c.requiresReview}</div>
        </div>

        <div className="bg-white p-4 rounded-lg border border-slate-200 shadow-2xs">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center justify-between">
            <span>{c.topPerforming}</span>
            <Trophy size={15} className="text-amber-600" />
          </div>
          <div className="text-sm font-bold text-slate-950 truncate mt-2">
            {totals.topDept ? totals.topDept.department_name : c.noData}
          </div>
          <div className="text-xs text-emerald-800 font-semibold mt-1 officer-tabular">
            {totals.topDept ? `${totals.topDept.resolution_rate}${c.rateSuffix} · ${totals.topDept.avg_days} ${c.avgSuffix}` : c.noData}
          </div>
        </div>
      </div>

      {selectedDept ? (
        <SectionPanel
          title={`Officer Performance — ${selectedDept.department_name} (${selectedDept.department_id})`}
          subtitle={isSingleDeptScoped ? 'Department-scoped view: officers in your department only' : 'Individual officer breakdown for the selected department'}
          icon={Trophy}
          bodyClassName="p-0"
          headerRight={
            !isSingleDeptScoped && (
              <button
                type="button"
                onClick={() => { setSelectedDept(null); setDeptOfficers([]); }}
                className="min-h-[38px] px-3 py-1.5 text-xs font-bold text-[#073B3E] bg-white hover:bg-slate-50 border border-slate-300 rounded-md cursor-pointer"
              >
                ← Back to All Departments
              </button>
            )
          }
        >
          {deptOfficersLoading ? (
            <div className="p-6"><LoadingState message="Loading department officer metrics..." /></div>
          ) : deptOfficers.length === 0 ? (
            <div className="p-6"><EmptyState title="No officers found in this department." /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-700 text-xs font-bold uppercase tracking-wider">
                    <th className="py-3 px-4">Officer</th>
                    <th className="py-3 px-4 text-center">{c.cols.total_assigned}</th>
                    <th className="py-3 px-4 text-center">{c.cols.resolved}</th>
                    <th className="py-3 px-4 text-center">Open</th>
                    <th className="py-3 px-4 text-center">{c.cols.avg_days}</th>
                    <th className="py-3 px-4 text-center">{c.cols.sla_breached}</th>
                    <th className="py-3 px-4 text-center">{c.cols.resolution_rate}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 text-sm">
                  {deptOfficers.map((off) => (
                    <tr key={off.user_id} className="hover:bg-slate-50">
                      <td className="py-3 px-4">
                        <div className="font-bold text-slate-950">{off.name}</div>
                        <div className="text-xs text-slate-600 font-mono">@{off.username}</div>
                      </td>
                      <td className="py-3 px-4 text-center font-bold officer-tabular">{off.total_assigned}</td>
                      <td className="py-3 px-4 text-center font-bold text-emerald-800 officer-tabular">{off.resolved}</td>
                      <td className="py-3 px-4 text-center text-slate-700 officer-tabular">{off.open_cases}</td>
                      <td className="py-3 px-4 text-center officer-tabular">{off.avg_days} d</td>
                      <td className="py-3 px-4 text-center officer-tabular">
                        {off.sla_breached > 0 ? (
                          <span className="text-rose-900 bg-rose-50 px-2 py-0.5 rounded border border-rose-300 font-bold text-xs">{off.sla_breached}</span>
                        ) : (
                          <span className="text-slate-600">0</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-center">{getRateBadge(off.resolution_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionPanel>
      ) : (
      <SectionPanel
        title={c.lbTitle}
        subtitle={c.lbSub}
        icon={Trophy}
        bodyClassName="p-0"
        headerRight={
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-3.5 text-slate-500" />
              <input
                type="text"
                aria-label={c.searchPh}
                placeholder={c.searchPh}
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="min-h-[44px] pl-8 pr-3 py-2 text-xs bg-slate-50 border border-slate-300 rounded-md outline-none focus:bg-white focus:ring-2 focus:ring-blue-700"
              />
            </div>

            <button
              type="button"
              onClick={loadPerformanceData}
              disabled={loading}
              aria-label={c.refreshAria}
              className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center text-slate-800 bg-white hover:bg-slate-50 border border-slate-300 rounded-md transition cursor-pointer"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            </button>
          </div>
        }
      >
        <div className="bg-slate-50 px-5 py-2.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700">
          <div className="flex flex-wrap items-center gap-4">
            <span className="font-bold text-slate-800">{c.compKey}</span>
            <span className="inline-flex items-center gap-1.5 text-emerald-900 font-semibold">
              <span className="w-2 h-2 rounded-full bg-emerald-700" /> {c.compHigh}
            </span>
            <span className="inline-flex items-center gap-1.5 text-amber-900 font-semibold">
              <span className="w-2 h-2 rounded-full bg-amber-600" /> {c.compMod}
            </span>
            <span className="inline-flex items-center gap-1.5 text-rose-900 font-semibold">
              <span className="w-2 h-2 rounded-full bg-rose-700" /> {c.compLow}
            </span>
          </div>
          <span className="hidden md:inline text-slate-600 font-medium">{c.sortHint}</span>
        </div>

        {loading ? (
          <div className="p-6"><LoadingState message={c.loadingLb} /></div>
        ) : filteredData.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title={c.noMatch}
              actionLabel={searchTerm ? c.clearSearch : undefined}
              onAction={searchTerm ? () => setSearchTerm('') : undefined}
            />
          </div>
        ) : totals.totalAssigned === 0 && !searchTerm ? (
          <div className="p-6">
            <EmptyState
              title={c.emptyLiveTitle}
              description={c.emptyLiveSub}
            />
          </div>
        ) : (
          <>
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-700 text-xs font-bold uppercase tracking-wider">
                    {[
                      { key: 'rank', label: c.cols.rank, align: 'text-left' },
                      { key: 'department_name', label: c.cols.department_name, align: 'text-left' },
                      { key: 'total_assigned', label: c.cols.total_assigned, align: 'text-center' },
                      { key: 'resolved', label: c.cols.resolved, align: 'text-center' },
                      { key: 'avg_days', label: c.cols.avg_days, align: 'text-center' },
                      { key: 'sla_breached', label: c.cols.sla_breached, align: 'text-center' },
                      { key: 'resolution_rate', label: c.cols.resolution_rate, align: 'text-center' },
                    ].map((col) => (
                      <th key={col.key} className={`py-3 px-4 ${col.align}`}>
                        <button
                          type="button"
                          onClick={() => handleSort(col.key)}
                          className="inline-flex items-center gap-1 font-bold uppercase tracking-wider text-slate-700 hover:text-slate-950 cursor-pointer"
                        >
                          <span>{col.label}</span>
                          {sortField === col.key && (sortAsc ? <ChevronUp size={13} /> : <ChevronDown size={13} />)}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 text-sm">
                  {filteredData.map((d) => (
                    <tr
                      key={d.department_id}
                      onClick={() => canDrillDown && openDepartmentOfficers(d.department_id, d.department_name)}
                      className={`hover:bg-slate-50 transition-colors ${canDrillDown ? 'cursor-pointer' : ''}`}
                    >
                      <td className="py-3 px-4">{getRankBadge(d.rank)}</td>
                      <td className="py-3 px-4">
                        <div className="font-bold text-slate-950 flex items-center gap-2">
                          <span>{d.department_name}</span>
                          {canDrillDown && <span className="text-[11px] font-semibold text-[#0F766E] underline">View Officers →</span>}
                        </div>
                        <div className="text-xs text-slate-600 font-mono">{d.department_id}</div>
                      </td>
                      <td className="py-3 px-4 text-center font-bold text-slate-900 officer-tabular">{d.total_assigned}</td>
                      <td className="py-3 px-4 text-center font-bold text-emerald-800 officer-tabular">{d.resolved}</td>
                      <td className="py-3 px-4 text-center text-slate-800 officer-tabular">
                        <span className="inline-flex items-center gap-1">
                          <Clock size={13} className="text-slate-600" /> {d.avg_days} d
                        </span>
                      </td>
                      <td className="py-3 px-4 text-center officer-tabular">
                        {d.sla_breached > 0 ? (
                          <span className="text-rose-900 bg-rose-50 px-2 py-0.5 rounded border border-rose-300 font-bold text-xs">
                            {d.sla_breached}
                          </span>
                        ) : (
                          <span className="text-slate-600">0</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-center">{getRateBadge(d.resolution_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="md:hidden divide-y divide-slate-200">
              {filteredData.map((d) => (
                <div key={d.department_id} className="p-4 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        {getRankBadge(d.rank)}
                        <span className="font-mono text-xs text-slate-600">{d.department_id}</span>
                      </div>
                      <div className="font-bold text-sm text-slate-950 mt-1">{d.department_name}</div>
                    </div>
                    {getRateBadge(d.resolution_rate)}
                  </div>
                  <div className="grid grid-cols-4 gap-2 pt-2 text-xs text-slate-700 officer-tabular">
                    <div><span className="text-slate-600 block text-[11px]">{c.cols.total_assigned}</span><strong>{d.total_assigned}</strong></div>
                    <div><span className="text-slate-600 block text-[11px]">{c.cols.resolved}</span><strong className="text-emerald-800">{d.resolved}</strong></div>
                    <div><span className="text-slate-600 block text-[11px]">{c.cols.avg_days}</span><strong>{d.avg_days}d</strong></div>
                    <div><span className="text-slate-600 block text-[11px]">{c.cols.sla_breached}</span><strong className="text-rose-800">{d.sla_breached}</strong></div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </SectionPanel>
      )}

      {showBottlenecks && bottlenecks.length === 0 && !loading && (
        <SectionPanel title={c.bnTitle} subtitle={c.bnSub} bodyClassName="p-6">
          <EmptyState title={c.emptyBnTitle} description={c.emptyBnSub} />
        </SectionPanel>
      )}

      {bottlenecks.length > 0 && (
        <SectionPanel title={c.bnTitle} subtitle={c.bnSub} bodyClassName="p-0">
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs font-bold text-slate-700 uppercase tracking-wider">
                  <th className="py-3 px-4">{c.bnTaluka}</th>
                  <th className="py-3 px-4">{c.bnCat}</th>
                  <th className="py-3 px-4 text-center">{c.bnTotal}</th>
                  <th className="py-3 px-4 text-center">{c.bnOpen}</th>
                  <th className="py-3 px-4 text-center">{c.bnBreach}</th>
                  <th className="py-3 px-4 text-center">{c.bnRate}</th>
                  <th className="py-3 px-4 text-center">{c.bnAvg}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 text-sm">
                {bottlenecks.slice(0, 20).map((b) => (
                  <tr key={`${b.taluka}-${b.category_id}`} className="hover:bg-slate-50 transition-colors">
                    <td className="py-3 px-4 font-bold text-slate-950">{b.taluka}</td>
                    <td className="py-3 px-4">
                      <span className="font-semibold text-slate-900">{b.category}</span>
                      <span className="ml-1.5 text-xs font-mono text-slate-600">({b.category_id})</span>
                    </td>
                    <td className="py-3 px-4 text-center font-bold text-slate-900 officer-tabular">{b.total}</td>
                    <td className="py-3 px-4 text-center font-bold text-amber-800 officer-tabular">{b.open_count}</td>
                    <td className="py-3 px-4 text-center officer-tabular">
                      {b.breach_count > 0 ? (
                        <span className="text-rose-900 bg-rose-50 px-2 py-0.5 rounded border border-rose-300 font-bold text-xs">{b.breach_count}</span>
                      ) : (
                        <span className="text-slate-600">0</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-center font-semibold text-slate-800 officer-tabular">{b.breach_rate}%</td>
                    <td className="py-3 px-4 text-center text-slate-700 officer-tabular">{b.avg_resolution_days} d</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="md:hidden divide-y divide-slate-200">
            {bottlenecks.slice(0, 15).map((b) => (
              <div key={`${b.taluka}-${b.category_id}`} className="p-4 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-950">{b.taluka}</span>
                  <span className="font-mono text-slate-600">{b.category_id}</span>
                </div>
                <div className="font-semibold text-slate-800">{b.category}</div>
                <div className="grid grid-cols-4 gap-2 pt-1 text-slate-700 officer-tabular">
                  <div>{c.bnTotal}: <strong>{b.total}</strong></div>
                  <div>{c.bnOpen}: <strong className="text-amber-800">{b.open_count}</strong></div>
                  <div>{c.bnBreach}: <strong className="text-rose-800">{b.breach_count}</strong></div>
                  <div>{c.bnRate}: <strong>{b.breach_rate}%</strong></div>
                </div>
              </div>
            ))}
          </div>
        </SectionPanel>
      )}
    </div>
  );
}
