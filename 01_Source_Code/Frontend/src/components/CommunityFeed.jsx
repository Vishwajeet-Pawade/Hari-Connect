import React, { useState, useEffect } from 'react';
import { ThumbsUp, Check, MapPin, Clock, Users, RefreshCw, AlertCircle } from 'lucide-react';
import { fetchCommunityFeed, upvoteGrievance } from '../api';
import { useUi } from '../context/UiContext';

export default function CommunityFeed({ defaultTaluka = 'ALL', readOnly = false }) {
  const { lang, notify, t } = useUi();
  const cf = lang === 'mr' ? {
    filterLabel: 'तालुक्यानुसार फिल्टर करा',
    allTalukas: 'सर्व तालुके (नांदेड जिल्हा)',
    dismiss: 'बंद करा',
    loadingFeed: 'परिसर तक्रारी लोड होत आहेत...',
    emptyFeed: 'सध्या कोणत्याही सार्वजनिक तक्रारी नाहीत.',
    reported: 'नोंदवले:',
    supported: 'पाठिंबा दिला',
    savingVote: 'जतन होत आहे...',
    affected: 'प्रभावित नागरिक',
    guestReadOnly: 'अतिथी पाहणी दृश्य',
    civicInfra: 'नागरी पायाभूत सुविधा',
    recentLbl: 'अलीकडील',
    districtArea: 'जिल्हा परिसर',
    emptySub: 'सर्व तालुके निवडा किंवा नवीन तक्रार नोंदवा.',
    voteOk: 'या नागरी समस्येला तुमचा पाठिंबा नोंदवला आहे.',
    voteErr: 'पाठिंबा नोंदवता आला नाही. कृपया पुन्हा प्रयत्न करा.',
    loadErr: 'समुदाय फीड लोड करता आला नाही. कृपया पुन्हा प्रयत्न करा.',
  } : lang === 'hi' ? {
    filterLabel: 'तालुका के अनुसार फ़िल्टर करें',
    allTalukas: 'सभी तालुका (नांदेड़ जिला)',
    dismiss: 'बंद करें',
    loadingFeed: 'सामुदायिक शिकायतें लोड हो रही हैं...',
    emptyFeed: 'इस तालुका में अभी कोई सार्वजनिक नागरिक शिकायत नहीं मिली।',
    reported: 'दर्ज:',
    supported: 'समर्थन दिया',
    savingVote: 'सहेजा जा रहा है...',
    affected: 'प्रभावित नागरिक',
    guestReadOnly: 'केवल पढ़ने योग्य अतिथि दृश्य',
    civicInfra: 'नागरिक बुनियादी ढाँचा',
    recentLbl: 'हालिया',
    districtArea: 'जिला क्षेत्र',
    emptySub: 'सभी तालुका चुनें या नई शिकायत दर्ज करें।',
    voteOk: 'इस नागरिक समस्या को आपका समर्थन जोड़ा गया।',
    voteErr: 'समर्थन दर्ज नहीं हो सका। कृपया पुनः प्रयास करें।',
    loadErr: 'सामुदायिक फ़ीड लोड नहीं हो सका। कृपया पुनः प्रयास करें।',
  } : {
    filterLabel: 'Filter by Taluka',
    allTalukas: 'All Talukas (Nanded District)',
    dismiss: 'Dismiss',
    loadingFeed: 'Loading public community issues...',
    emptyFeed: 'No active public issues found in this taluka.',
    reported: 'Reported:',
    supported: 'Supported',
    savingVote: 'Saving...',
    affected: 'Affected',
    guestReadOnly: 'Read-only guest view',
    civicInfra: 'Civic Infrastructure',
    recentLbl: 'Recent',
    districtArea: 'District Area',
    emptySub: 'Try selecting All Talukas or file a new grievance.',
    voteOk: 'Your support was added to this civic issue.',
    voteErr: 'Unable to submit vote. Please try again.',
    loadErr: 'Unable to load community feed. Please retry.',
  };
  const [feed, setFeed] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [talukaFilter, setTalukaFilter] = useState(defaultTaluka || 'ALL');
  const [votedMap, setVotedMap] = useState({});
  const [votingId, setVotingId] = useState(null);
  const [voteError, setVoteError] = useState(null);

  useEffect(() => {
    try {
      const stored = localStorage.getItem('district_citizen_voted_grievances');
      if (stored) setVotedMap(JSON.parse(stored));
    } catch {}
  }, []);

  const loadFeed = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await fetchCommunityFeed(talukaFilter);
      setFeed(Array.isArray(data) ? data : []);
    } catch (err) {
      setLoadError(err?.message || 'Unable to load community feed. Please retry.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFeed();
  }, [talukaFilter]);

  const handleVote = async (ticketId) => {
    if (votedMap[ticketId] || votingId) return;
    setVotingId(ticketId);
    setVoteError(null);
    try {
      const res = await upvoteGrievance(ticketId);
      setFeed(prev => prev.map(t => t.grievance_id === ticketId ? { ...t, vote_count: res.vote_count } : t));
      const nextMap = { ...votedMap, [ticketId]: true };
      setVotedMap(nextMap);
      try {
        localStorage.setItem('district_citizen_voted_grievances', JSON.stringify(nextMap));
      } catch {}
      notify({ type: 'success', message: cf.voteOk });
    } catch (err) {
      setVoteError(err?.message || cf.voteErr);
    } finally {
      setVotingId(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header & Filter Bar */}
      <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-300 shadow-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Users className="text-blue-800" size={20} />
            <span>{t('communityFeed')}</span>
          </h2>
          <p className="text-sm text-slate-600 mt-0.5 leading-relaxed">
            {t('communityFeedDesc')}
          </p>
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <label htmlFor="community-taluka-filter" className="sr-only">{cf.filterLabel}</label>
          <select
            id="community-taluka-filter"
            value={talukaFilter}
            onChange={e => setTalukaFilter(e.target.value)}
            className="flex-1 sm:flex-initial min-h-[44px] px-3 py-2 text-sm font-semibold bg-white border border-slate-300 rounded-xl text-slate-900 outline-none focus:ring-2 focus:ring-blue-700 cursor-pointer"
          >
            <option value="ALL">{cf.allTalukas}</option>
            <option value="Nanded">Nanded</option>
            <option value="Mukhed">Mukhed</option>
            <option value="Degloor">Degloor</option>
            <option value="Kandhar">Kandhar</option>
            <option value="Biloli">Biloli</option>
            <option value="Bhokar">Bhokar</option>
          </select>

          <button
            type="button"
            onClick={loadFeed}
            disabled={loading}
            aria-label="Refresh Community Feed"
            className="min-w-[44px] min-h-[44px] flex items-center justify-center text-slate-800 bg-slate-100 hover:bg-slate-200 border border-slate-300 rounded-xl transition cursor-pointer"
          >
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {voteError && (
        <div role="alert" className="p-3.5 rounded-xl bg-rose-50 border border-rose-300 text-sm text-rose-900 font-semibold flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle size={18} className="text-rose-700 flex-shrink-0" />
            <span>{voteError}</span>
          </div>
          <button
            type="button"
            onClick={() => setVoteError(null)}
            className="min-h-[44px] px-3 text-rose-800 hover:text-rose-950 font-bold cursor-pointer"
          >
            {cf.dismiss}
          </button>
        </div>
      )}

      {loading ? (
        <div className="py-16 flex items-center justify-center text-slate-600 text-sm font-semibold bg-white rounded-2xl border border-slate-200">
          <RefreshCw size={18} className="animate-spin mr-2 text-blue-700" />
          {cf.loadingFeed}
        </div>
      ) : loadError ? (
        <div className="py-14 text-center bg-white rounded-2xl border border-rose-300 p-6 space-y-3">
          <p className="text-base font-bold text-rose-900">{loadError}</p>
          <button
            type="button"
            onClick={loadFeed}
            className="min-h-[44px] px-5 py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-sm font-bold cursor-pointer"
          >
            {t('retry')}
          </button>
        </div>
      ) : feed.length === 0 ? (
        <div className="py-14 text-center text-slate-600 bg-white rounded-2xl border border-slate-200 p-6">
          <AlertCircle size={28} className="mx-auto text-slate-400 mb-2" />
          <p className="font-bold text-base text-slate-800">{cf.emptyFeed}</p>
          <p className="text-sm text-slate-600 mt-1">{cf.emptySub}</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {feed.map((ticket) => {
            const hasVoted = Boolean(votedMap[ticket.grievance_id]);
            const isSubmittingVote = votingId === ticket.grievance_id;

            return (
              <div
                key={ticket.grievance_id}
                className="bg-white rounded-2xl border border-slate-300 p-5 shadow-xs hover:border-slate-400 transition flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2.5 mb-3">
                    <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-blue-50 text-blue-900 border border-blue-200">
                      {ticket.category || cf.civicInfra}
                    </span>
                    <span className="text-xs font-semibold text-slate-600 flex items-center gap-1">
                      <Clock size={14} /> {ticket.submission_date ? ticket.submission_date.split(' ')[0] : cf.recentLbl}
                    </span>
                  </div>

                  <p className="text-sm sm:text-base text-slate-900 font-medium leading-relaxed">
                    &ldquo;{ticket.complaint_text}&rdquo;
                  </p>

                  <div className="mt-3 flex items-center gap-1.5 text-xs sm:text-sm text-slate-700 font-semibold">
                    <MapPin size={15} className="text-rose-600 flex-shrink-0" />
                    <span>
                      {ticket.broad_location_locality && ticket.broad_location_locality !== 'District Area'
                        ? `${ticket.broad_location_locality}, `
                        : ''}
                      {ticket.broad_location_taluka || cf.districtArea} ({ticket.district || 'Maharashtra'})
                    </span>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
                    <span className="w-8 h-8 rounded-full bg-slate-100 border border-slate-300 flex items-center justify-center text-sm text-blue-900">
                      👍
                    </span>
                    <span>{ticket.vote_count || 0} {cf.affected}</span>
                  </div>

                  {readOnly ? (
                    <span className="text-xs font-semibold text-slate-600">
                      {cf.guestReadOnly}
                    </span>
                  ) : hasVoted ? (
                    <button
                      type="button"
                      disabled
                      className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-bold bg-emerald-50 text-emerald-900 border border-emerald-300 cursor-default"
                    >
                      <Check size={16} className="text-emerald-700" />
                      <span>{cf.supported}</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleVote(ticket.grievance_id)}
                      disabled={isSubmittingVote}
                      className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-sm text-sm font-bold bg-[#E8C15A] hover:bg-[#dfb547] text-[#073B3E] transition cursor-pointer disabled:opacity-50"
                    >
                      <ThumbsUp size={15} />
                      <span>{isSubmittingVote ? cf.savingVote : t('iHaveThisProblemToo')}</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
