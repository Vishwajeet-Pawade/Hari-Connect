import React from 'react';

export default function TownIllustration() {
  return (
    <svg
      viewBox="0 0 360 200"
      role="img"
      aria-label="Illustration of a district town with road, water tank, street light, and citizen using a phone"
      className="w-full max-w-[340px] h-auto"
    >
      {/* Sky / base frame */}
      <rect x="0" y="0" width="360" height="200" rx="6" fill="#EAF4EE" />
      {/* Horizon ground */}
      <rect x="0" y="152" width="360" height="48" fill="#D5DCE6" />
      {/* Road */}
      <rect x="0" y="164" width="360" height="24" fill="#17513A" />
      <rect x="20" y="174" width="36" height="4" fill="#FFFFFF" />
      <rect x="86" y="174" width="36" height="4" fill="#FFFFFF" />
      <rect x="152" y="174" width="36" height="4" fill="#FFFFFF" />
      <rect x="218" y="174" width="36" height="4" fill="#FFFFFF" />
      <rect x="284" y="174" width="36" height="4" fill="#FFFFFF" />

      {/* Water tank */}
      <rect x="44" y="76" width="6" height="76" fill="#1F6B3A" />
      <rect x="82" y="76" width="6" height="76" fill="#1F6B3A" />
      <line x1="47" y1="100" x2="85" y2="124" stroke="#1F6B3A" strokeWidth="3" />
      <line x1="85" y1="100" x2="47" y2="124" stroke="#1F6B3A" strokeWidth="3" />
      <rect x="34" y="42" width="64" height="36" rx="4" fill="#FFFFFF" stroke="#17513A" strokeWidth="3" />
      <rect x="36" y="54" width="60" height="22" fill="#1F6B3A" />
      <rect x="28" y="36" width="76" height="8" rx="2" fill="#17513A" />

      {/* Municipal building */}
      <rect x="128" y="92" width="84" height="60" fill="#FFFFFF" stroke="#17513A" strokeWidth="2.5" />
      <rect x="122" y="84" width="96" height="10" fill="#17513A" />
      <rect x="142" y="106" width="14" height="16" fill="#EAF4EE" stroke="#1F6B3A" strokeWidth="2" />
      <rect x="163" y="106" width="14" height="16" fill="#EAF4EE" stroke="#1F6B3A" strokeWidth="2" />
      <rect x="184" y="106" width="14" height="16" fill="#EAF4EE" stroke="#1F6B3A" strokeWidth="2" />
      <rect x="160" y="128" width="20" height="24" fill="#1F6B3A" />

      {/* Street light */}
      <rect x="242" y="56" width="5" height="96" fill="#17513A" />
      <path d="M244 56 L268 56 L274 62" fill="none" stroke="#17513A" strokeWidth="4" strokeLinecap="round" />
      <rect x="266" y="61" width="18" height="7" rx="2" fill="#F28C28" />

      {/* Citizen using phone */}
      <circle cx="308" cy="100" r="11" fill="#17513A" />
      <rect x="296" y="114" width="24" height="28" rx="4" fill="#1F6B3A" />
      <rect x="300" y="142" width="6" height="22" fill="#17513A" />
      <rect x="310" y="142" width="6" height="22" fill="#17513A" />
      {/* Phone */}
      <rect x="284" y="118" width="10" height="16" rx="2" fill="#FFFFFF" stroke="#17513A" strokeWidth="2" />
      <rect x="286" y="121" width="6" height="9" fill="#F28C28" />
    </svg>
  );
}
