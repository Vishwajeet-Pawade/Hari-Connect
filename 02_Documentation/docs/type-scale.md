# Shared Type Scale & Spacing Tokens (`SamadhanAI`)

Base root font size at **A (default)**: `100%` (`16px`). All tokens live in `frontend/src/index.css`.

| Token | Value | px at A (16px) | Usage |
|---|---|---|---|
| `--text-xs` | `0.75rem` | `12px` | Count badges, captions, chips |
| `--text-sm` | `0.875rem` | `14px` | Navigation links, buttons, table headers/cells, form labels |
| `--text-base` | `1rem` | `16px` | Body text, form inputs |
| `--text-lg` | `1.125rem` | `18px` | `h3` / card headings |
| `--text-xl` | `1.25rem` | `20px` | `h2` / section headings |
| `--text-2xl` | `1.5rem` | `24px` | `h1` / page titles |
| `--text-3xl` | `1.875rem` | `30px` | Hero display heading |

## Compact Frame Targets (at `1366x768`, text size `A`)
- **Top bar height:** `<= 3.25rem` (`52px`)
- **Page header height:** `<= 6rem` (`96px`)
- **Sidebar expanded width:** `12rem` (`192px`) via `--sidebar-width`
- **Sidebar collapsed rail width:** `3.5rem` (`56px`) via `--sidebar-width-collapsed`
- **Spacing scale:** `0.25rem` (`4px`), `0.5rem` (`8px`), `0.75rem` (`12px`), `1rem` (`16px`), `1.5rem` (`24px`), `2rem` (`32px`), `3rem` (`48px`)
- **Border radius:** `--radius: 4px`
