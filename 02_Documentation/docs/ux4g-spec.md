# UX4G Specification Reference (Verified from `ux4g-web-components@3.4.0`)

Values recorded strictly from installed package metadata (`frontend/node_modules/ux4g-web-components/package.json`, `README.md`, and `styles/ux4g.css`).

- **Package Version:** `3.4.0` (MIT Licence)
- **Exports Wired into React 18 + Vite 6:**
  - `ux4g-web-components/styles.css` → `./styles/ux4g.css`
  - `ux4g-web-components/design-system` → `./dist/runtime/design-system.mjs`
- **Included Scope:**
  - 57 CSS components (`ux4g-btn-*`, `ux4g-icon-btn`, `ux4g-spinner-*`, `ux4g-text-link-*`, `ux4g-badge-*`, `ux4g-avatar`, `ux4g-ratio-*`, `ux4g-*-chip-*`, `ux4g-tag-*`, `ux4g-divider-*`, `ux4g-breadcrumb`, `ux4g-input-container`, `ux4g-checkbox`, `ux4g-radio`, `ux4g-switch`, `ux4g-card`, `ux4g-dropdown`, `ux4g-modal-backdrop`, `ux4g-alert`, `ux4g-accordion`, `ux4g-tab`, `ux4g-drawer`, `ux4g-tooltip`, `ux4g-popover`, `ux4g-table`, `ux4g-pagination`, `ux4g-stepper`, `ux4g-navbar`, `ux4g-carousel`, `ux4g-footer-wrapper`)
  - 66 citizen journey patterns & 8 service patterns
  - 37 utility modules (`ux4g-heading-*`, `ux4g-body-*`, `ux4g-d-*`, `ux4g-flex-*`, `ux4g-gap-*`, `ux4g-border*`, `ux4g-radius-*`, `ux4g-shadow-*`)
  - 594 primitive + 554 semantic design tokens (all values in `rem` for accessible scaling)
- **Bundled Local Fonts (Zero CDN Requests):** `NotoSans`, `NotoSansDisplay`, `NotoSansDevanagari`, `NotoSansTamil`, `NotoSansTelugu`, `NotoSansKannada`, `NotoSansMalayalam`, `NotoSansGujarati`, `NotoSansBengali`, `NotoSansGurmukhi`, `NotoSansOriya`, `NotoSansArabic`, `NotoSansMeeteiMayek`, `NotoSansOlChiki`, `MaterialIcons`, `MaterialIconsOutlined`.
- **Tailwind / CSP Compatibility:**
  - Supports `data-ux4g-isolated` on `<html>` with CSS cascade layers so Tailwind utilities remain predictable.
  - Strict CSP safe: runtime is bundled as ES module code (`script-src 'self'`), no inline scripts or event handlers required.
- **Confirmed Sample Token:** `--ux4g-color-primary-50: #f2efff` (from `styles/ux4g.css`).
