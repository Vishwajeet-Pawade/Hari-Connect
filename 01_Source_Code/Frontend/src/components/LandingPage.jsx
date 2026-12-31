import React from 'react';
import { FilePlus2, Search, Shield, CheckCircle2, Info, ChevronRight } from 'lucide-react';

export default function LandingPage({ categories = [], onLodgeComplaint, onTrackComplaint, onOfficerLogin }) {
  const uniqueCategoryGroups = Array.from(
    new Map(
      (Array.isArray(categories) ? categories : [])
        .filter((c) => c && c.category)
        .map((c) => [c.category, c])
    ).values()
  );

  const steps = [
    {
      num: '1',
      title: 'Describe the problem',
      desc: 'Write or speak your complaint in Marathi, Hindi, or English and add the location.',
    },
    {
      num: '2',
      title: 'Confirm the summary',
      desc: 'Review the prepared draft, edit any detail if needed, and attach an optional photo or PDF.',
    },
    {
      num: '3',
      title: 'We route it to the right department',
      desc: 'Your complaint receives a tracking ID and deadline, and is sent to the responsible department.',
    },
    {
      num: '4',
      title: 'Track and confirm the fix',
      desc: 'Follow updates on the timeline. Once fixed, confirm resolution or reopen it if not solved.',
    },
  ];

  const notices = [
    {
      date: '26 Dec 2026',
      text: 'Demonstration portal updated with accessibility controls: text size (A-, A, A+) and Light/Dark theme.',
    },
    {
      date: '25 Dec 2026',
      text: 'Marathi, Hindi, and English complaint intake and tracking are active across all listed categories.',
    },
    {
      date: '24 Dec 2026',
      text: 'Guests can track a complaint status using the Complaint ID and the last 4 digits of the registered phone number.',
    },
  ];

  const faqs = [
    {
      q: 'How do I lodge a complaint?',
      a: 'Select "Lodge a Complaint" above, sign in as a citizen (or create an account using your mobile number), and follow the 3-step form.',
    },
    {
      q: 'Can I track a complaint without logging in?',
      a: 'Yes. Select "Track Your Complaint", continue as Guest, and enter your Complaint ID along with the last 4 digits of the phone number.',
    },
    {
      q: 'What if the complaint is not actually fixed?',
      a: 'When marked as fixed, open your complaint in Track Complaint and click "No, it is not fixed" with a short reason. It will reopen for officer review.',
    },
    {
      q: 'Is this an official government portal?',
      a: 'No. SamadhanAI is a demonstration system and is not an official government portal. Do not submit real confidential or emergency reports.',
    },
  ];

  return (
    <div className="space-y-8 text-[#1A1A1A]">
      {/* Intro & 3 Primary Actions (CPGRAMS Style) */}
      <section className="bg-white border border-slate-300 rounded p-6 sm:p-8">
        <div className="max-w-3xl space-y-3">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#17513A] leading-tight">
            Public Grievance Redressal Portal
          </h1>
          <p className="text-base text-[#1A1A1A] leading-relaxed">
            Report civic issues such as roads, water supply, street lighting, sanitation, and public health in Nanded District.
            Submit in Marathi, Hindi, or English, receive a tracking number, and follow progress until the issue is resolved.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-6">
          <button
            type="button"
            onClick={onLodgeComplaint}
            className="min-h-[60px] px-5 py-4 bg-[#17513A] hover:bg-[#0F3D2B] text-white rounded border border-[#17513A] text-left flex items-center justify-between gap-3 cursor-pointer"
          >
            <span className="flex items-center gap-3">
              <FilePlus2 className="w-6 h-6 flex-shrink-0" aria-hidden="true" />
              <span>
                <span className="block text-base font-bold">Lodge a Complaint</span>
                <span className="block text-xs text-white/85">Citizen sign in or register</span>
              </span>
            </span>
            <ChevronRight className="w-5 h-5 flex-shrink-0" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={onTrackComplaint}
            className="min-h-[60px] px-5 py-4 bg-white hover:bg-[#F7F8FA] text-[#17513A] rounded border border-[#17513A] text-left flex items-center justify-between gap-3 cursor-pointer"
          >
            <span className="flex items-center gap-3">
              <Search className="w-6 h-6 flex-shrink-0" aria-hidden="true" />
              <span>
                <span className="block text-base font-bold">Track Your Complaint</span>
                <span className="block text-xs text-[#4B5563]">Check status by Complaint ID</span>
              </span>
            </span>
            <ChevronRight className="w-5 h-5 flex-shrink-0" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={onOfficerLogin}
            className="min-h-[60px] px-5 py-4 bg-white hover:bg-[#F7F8FA] text-[#1A1A1A] rounded border border-slate-400 text-left flex items-center justify-between gap-3 cursor-pointer"
          >
            <span className="flex items-center gap-3">
              <Shield className="w-6 h-6 text-[#17513A] flex-shrink-0" aria-hidden="true" />
              <span>
                <span className="block text-base font-bold">Officer / Admin Login</span>
                <span className="block text-xs text-[#4B5563]">Department &amp; supervisory desk</span>
              </span>
            </span>
            <ChevronRight className="w-5 h-5 text-[#4B5563] flex-shrink-0" aria-hidden="true" />
          </button>
        </div>

        {/* Sensitive Complaints Notice */}
        <div className="mt-6 p-4 bg-amber-50 border border-amber-300 border-l-4 border-l-amber-700 rounded text-sm text-[#1A1A1A] flex items-start gap-3">
          <Info className="w-5 h-5 text-amber-800 flex-shrink-0 mt-0.5" aria-hidden="true" />
          <p>
            <strong>Sensitive complaints notice:</strong> Complaints about harassment, threats or bribery are handled privately and by a human officer. Reporter identity and exact location are protected.
          </p>
        </div>
      </section>

      {/* How It Works (4 Numbered Steps) */}
      <section className="bg-white border border-slate-300 rounded p-6">
        <h2 className="text-lg font-bold text-[#17513A] border-b border-slate-200 pb-3 mb-5">
          How it works
        </h2>
        <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {steps.map((s) => (
            <li key={s.num} className="space-y-1.5 border-l-2 border-[#17513A] pl-4">
              <div className="text-xs font-bold uppercase tracking-wider text-amber-800">
                Step {s.num}
              </div>
              <h3 className="text-base font-bold text-[#1A1A1A]">{s.title}</h3>
              <p className="text-sm text-[#4B5563] leading-relaxed">{s.desc}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Two-Column: Complaint Categories + What's New */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 bg-white border border-slate-300 rounded p-6">
          <h2 className="text-lg font-bold text-[#17513A] border-b border-slate-200 pb-3 mb-4">
            Complaint Categories
          </h2>
          {uniqueCategoryGroups.length === 0 ? (
            <p className="text-sm text-[#4B5563]">Categories are loading from the portal service.</p>
          ) : (
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2.5 text-sm">
              {uniqueCategoryGroups.map((cat) => (
                <li key={cat.category} className="flex items-start gap-2 py-1 border-b border-slate-100">
                  <CheckCircle2 className="w-4 h-4 text-[#17513A] flex-shrink-0 mt-0.5" aria-hidden="true" />
                  <span className="font-medium text-[#1A1A1A]">{cat.category}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="bg-white border border-slate-300 rounded p-6">
          <h2 className="text-lg font-bold text-[#17513A] border-b border-slate-200 pb-3 mb-4">
            What&apos;s New &amp; Notices
          </h2>
          <ul className="divide-y divide-slate-200 text-sm">
            {notices.map((n, i) => (
              <li key={i} className="py-3 first:pt-0 last:pb-0 space-y-1">
                <div className="text-xs font-bold text-amber-800 tabular-nums">{n.date}</div>
                <p className="text-[#1A1A1A] leading-relaxed">{n.text}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {/* FAQ Section */}
      <section className="bg-white border border-slate-300 rounded p-6">
        <h2 className="text-lg font-bold text-[#17513A] border-b border-slate-200 pb-3 mb-4">
          Frequently Asked Questions
        </h2>
        <div className="divide-y divide-slate-200">
          {faqs.map((item, idx) => (
            <details key={idx} className="py-3 group">
              <summary className="text-base font-semibold text-[#1A1A1A] cursor-pointer min-h-[44px] flex items-center">
                {item.q}
              </summary>
              <p className="text-sm text-[#4B5563] leading-relaxed mt-1.5 pl-4 border-l-2 border-slate-300">
                {item.a}
              </p>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
