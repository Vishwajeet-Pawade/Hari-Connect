# Indian Government Grievance Portal Design Notes (Step 1)

Notes on layout, colours, typography, spacing, wording, and accessibility standards informing the **SamadhanAI** `gov-ui` redesign.

> **Environment Note:** Direct headless browsing of external government domains (`pgportal.gov.in`, `grievances.maharashtra.gov.in`, `aaplesarkar.mahaonline.gov.in`, `nanded.gov.in`, `guidelines.india.gov.in`) was not executed in this offline/sandboxed step, so these notes capture established GIGW 3.0 and Indian public-service portal patterns without fabricating live screenshots.

## 1. Reference Patterns

### CPGRAMS (`pgportal.gov.in`)
- **Structure:** Top utility bar (Skip to main content, accessibility controls, language selector) → institutional header with portal title and clear login/register entry → plain horizontal primary nav → hero/intro with **3 primary actions** (*Lodge a Public Grievance*, *View Status*, *Login*).
- **Colours:** Deep institutional navy/blue primary, white/light-grey canvas (`#F7F8FA`), restrained amber/saffron highlight for notices and active navigation.
- **Wording:** Direct, task-oriented verbs (*Lodge*, *Track*, *View*, *Download*), zero AI/ML jargon on citizen screens.

### Maharashtra Grievance Portal (`grievances.maharashtra.gov.in/en`)
- **Structure:** Bilingual/multilingual switcher in the top utility strip (Marathi / English / Hindi), clear department & category overview, prominent status lookup by grievance ID.
- **Tone:** Calm, flat, tabular presentation for submitted complaints and tracking timelines.

### Aaple Sarkar (`aaplesarkar.mahaonline.gov.in`) & District Portals (`nanded.gov.in`)
- **Structure:** Service-first grouping, simple numbered steps (*How it works*), district notices block (*What's new*), and structured multi-column footer with policies, privacy, accessibility statement, and last-updated date.
- **Typography:** Clean sans-serif paired with Devanagari-capable font (`Noto Sans Devanagari`) so Marathi and Hindi render sharply at 16px+ body size.

### GIGW 3.0 (`guidelines.india.gov.in`)
- **Landmarks & Keyboard:** Semantic `<header>`, `<nav>`, `<main id="main-content">`, `<footer>`, visible **Skip to main content** link, clear focus outlines, Escape/focus restoration in dialogs.
- **Accessibility Controls:** Persistent **A- / A / A+** text size scaling, **High-contrast** toggle, and language switcher remembered in `localStorage`.
- **Contrast & Tap Targets:** Minimum `4.5:1` contrast (`#1A1A1A` on `#FFFFFF` / `#F7F8FA`), `44px` minimum interactive height, zero horizontal scrolling at `360px`–`1920px`.
- **Printability:** Clean `@media print` rules hiding navigation bars, utility strips, and action chrome for A4 printing.

## 2. SamadhanAI `gov-ui` Design System Decisions

- **Palette:**
  - Primary Navy: `#1F3A6E` (hover `#162C54`) — header accents, links, primary buttons
  - Saffron / Amber Accent: `#B45309` / `#D97706` — active tab underline & important notices only
  - Canvas: `#F7F8FA` | Surface: `#FFFFFF` | Ink: `#1A1A1A` | Muted: `#4B5563` | Border: `#D1D5DB`
  - Status (meaning only): Resolved `#166534` / `#F0FDF4`, Due soon `#92400E` / `#FFFBEB`, Overdue `#991B1B` / `#FEF2F2`
  - **Explicitly removed:** gradients, glows, purple, teal, rainbow accents, decorative emojis, nested card-in-card boxes.
- **Shape & Elevation:** Flat `1px` borders, `4px` corner radius (`rounded`), minimal/zero shadows.
- **Plain-Language Citizen Mapping:**
  - `RAG evidence` → `Similar past complaints`
  - `Policy gate` → `Routing decision`
  - `SLA risk` → `Deadline status`
  - `HUMAN_REVIEW_REQUIRED` → `Needs officer review`
  - `AUTO_ROUTED` → `Sent to department`
- **Branding Notice:** Simple text wordmark **SamadhanAI** + *"Demonstration system - not an official government portal"* (no national emblem, Ashoka lions, or official government seals).
