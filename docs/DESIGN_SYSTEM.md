# CiteVault Design System Tokens & Conventions (Phase 0–8)

Tokens are defined in `frontend/src/index.css` using Tailwind CSS v4 `@theme inline`.

## Typography
- `--font-sans` / `--font-heading`: `'Geist Variable', ui-sans-serif, system-ui, sans-serif` (locally bundled via `@fontsource-variable/geist`).
- `--font-mono`: `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace` for code spans, file paths, and line-range citations.

## Surface & Accent Tokens (`:root` / `.dark`)
- Primary accent: `#0d74e7` (`--primary`)
- Secondary / confirmation accent: `#2fbb4f` (`--secondary` / `--accent`)
- Neutral surfaces: `#FAFAFA` / `#FFFFFF` (`:root`) and dark theme surface tokens under `.dark`
- Border radius scale: `--radius-sm` (`6px`) through `--radius-4xl` (`28px`)

## Citation & Navigation Conventions
- Workspace switcher isolates documents, repositories, and retrieval queries per workspace.
- Query mode segmented control supports `All`, `Docs`, and `Code` scopes (plus API-level `auto` intent routing).
- Document citations display filename and page/section indicators; repository code citations display clickable `L<start>-<end>` ranges linking directly into the Code Explorer view.
