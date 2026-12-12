# StudyMate frontend

React + TypeScript + Vite + Tailwind CSS v4. Rules: [../AGENTS.md](../AGENTS.md) section 7 and
[../docs/frontend-design.md](../docs/frontend-design.md).

```bash
npm install
npm run dev        # http://localhost:5173 (proxies /api to http://localhost:8000)
npm run build      # type-check + production build
npm run lint       # oxlint
npm run format     # prettier
npm run gen:types  # regenerate src/api/schema.d.ts from the backend
```

The v2 UI follows the design team's prototype (ADR 0021). Run the backend on port 8000 first;
the dev server proxies `/api` (and the Book live socket) to it.

```
src/app/            Shell (header, ticker, bell, nav rail, butler, settings drawer), routes, theme
src/pages/dashboard 3D shelf (shelfEngine.ts, canvas) + widgets
src/pages/books/    whiteboard, asset studio, live co-editing (useLive, useTextMerge)
src/styles/modules/ each page's stylesheet ported from the prototype, colours as tokens
src/api/            client.ts (only place that calls fetch), hooks/<area>.ts, schema.d.ts (generated)
src/components/ui/  shared components (member 5)
src/pages/<area>/   one folder per area, <Name>Page.tsx default export
src/i18n/           en.json + vi.json (add every key to both)
src/styles/         tokens.css: the only place with raw colors
```
