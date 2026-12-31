import React, { useState, useEffect } from 'react';
import { useUi } from '../context/UiContext';

// TODO: Ask a native speaker to confirm Marathi and Hindi greeting wording.
const GREETING_TEXT = {
  en: {
    morning: 'Good morning',
    afternoon: 'Good afternoon',
    evening: 'Good evening',
    night: 'Hello',
    locale: 'en-IN',
  },
  mr: {
    morning: 'सुप्रभात',
    afternoon: 'शुभ दुपार',
    evening: 'शुभ संध्याकाळ',
    night: 'नमस्कार',
    locale: 'mr-IN',
  },
  hi: {
    morning: 'सुप्रभात',
    afternoon: 'शुभ दोपहर',
    evening: 'शुभ संध्या',
    night: 'नमस्ते',
    locale: 'hi-IN',
  },
};

function getPeriod(date = new Date()) {
  const h = date.getHours();
  if (h >= 5 && h < 12) return 'morning';
  if (h >= 12 && h < 17) return 'afternoon';
  if (h >= 17 && h < 21) return 'evening';
  return 'night';
}

export function useGreeting() {
  const { lang } = useUi();
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const update = () => setNow(new Date());
    const id = window.setInterval(update, 5 * 60 * 1000);
    window.addEventListener('focus', update);
    return () => {
      window.clearInterval(id);
      window.removeEventListener('focus', update);
    };
  }, []);

  const dict = GREETING_TEXT[lang] || GREETING_TEXT.en;
  const period = getPeriod(now);
  let dateText = '';
  try {
    dateText = new Intl.DateTimeFormat(dict.locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    }).format(now);
  } catch {
    dateText = now.toDateString();
  }

  return {
    greeting: dict[period],
    dateText,
    period,
  };
}

export default function Greeting({
  name = '',
  subtitlePrefix = '',
  className = '',
  headingClassName = 'text-sm font-semibold text-[#073B3E]',
  metaClassName = 'text-xs text-[#556466]',
}) {
  const { greeting, dateText } = useGreeting();
  const metaLine = subtitlePrefix ? `${subtitlePrefix} - ${dateText}` : dateText;

  return (
    <div className={className}>
      <div className={headingClassName}>
        {greeting}{name ? `, ${name}` : ''}
      </div>
      <div className={metaClassName}>{metaLine}</div>
    </div>
  );
}
