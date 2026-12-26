# ADR 0022: the v2 UI is the design team's v9 file, wired to the API as it is

- **Status:** accepted (Khoa, 2026-12-12; Khôi agreed, as Khoa reported in chat)
- **Replaces:** ADR 0021 (React port of the v7 prototype) for the UI the app opens.

## Context

ADR 0021 ported the design team's prototype v7 to React. On 2026-12-12 the design team sent a
newer file, `studymate_studio_v9.html` (one HTML file, about 19,700 lines, vanilla JS, Tailwind
from a CDN, Gallery Wings shelf). Khoa asked to add it and wire it to the backend **without
changing anything in the UI**, keep v9 and remove v7. Khôi agreed.

Porting v9 to React again would change the UI and would not fit the deadline (2026-12-12 22:00).

## Decision

1. **v9 is the app entry, byte for byte.** `frontend/index.html` is the v9 file. Its markup, CSS
   and layout are not edited. Only data logic changes: each place where v9 reads or writes its
   demo `SM.state` calls the API instead, behind `window.SMApi.live` (signed in). Signed out,
   v9 still runs on its demo data, so the design file keeps working on its own.
2. **One adapter file**, `frontend/public/studio/api.js` (`window.SMApi`): fetch with the session
   cookie, mappers API ↔ v9 state, loaders, and saving. For the whiteboard it compares v9's
   objects with the last saved snapshot after any input, click or drag and sends only the
   changes (assets, arrows, positions, trash, Book fields, session moves, mission status,
   language and AI switch, read notifications). Explicit calls are used where the server must
   decide (file upload, exams, quiz, Butler, stars).
3. **The only UI addition is the sign-in / sign-up screen**, built from v9's own Account modal
   classes. v9 has no sign-in and no sign-out button.
4. **Stars, grading, plans and replans come from the server.** `SM.awardStars` reloads the
   server's stars instead of adding its own; v9's local grading, pull-forward and demo
   timetable import are off when signed in.
5. **What v9 shows but the API does not do yet** keeps its UI and shows "Chưa hỗ trợ" /
   "Not supported yet". Every case was listed in the working notes (no longer in the repository).
6. **The React v7 UI stayed at `/v7.html` until v9's Lecture page was wired**, so no working
   feature was dropped ("Removed features" rule). The Lecture page was wired on 2026-12-12
   (UI16) and v7 was deleted the same day (UI17: `v7.html`, `frontend/src/`, the TypeScript,
   oxlint and prettier configs and the React-only npm scripts). It stays in git history.

## Outside the team rules (accepted here)

- §7 frontend rules (React pages, TanStack Query hooks, `t()` keys in en/vi JSON, tokens, dark
  mode) do not apply to the v9 file: it has its own `SM.t(en, vi)`, raw colours and no dark mode.
- Frontend TypeScript types are not used by v9; the adapter follows `docs/openapi.json`.
- Tailwind comes from v9's CDN link, as in the design file.

## Consequences

- One HTML file is hard to review; diffs of `index.html` are kept small and marked with
  `window.SMApi && window.SMApi.live`.
- Shelf positions stay a per-device preference (localStorage `sm.v9.shelf`), as in ADR 0021.
- The Butler's own-words confirmation and plan runs need a real AI model; with the stub only the
  answer path can be checked.
