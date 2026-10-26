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

```
src/app/            shell, routes, theme
src/api/            client.ts (only place that calls fetch), hooks/<area>.ts, schema.d.ts (generated)
src/components/ui/  shared components (member 5)
src/pages/<area>/   one folder per area, <Name>Page.tsx default export
src/i18n/           en.json + vi.json (add every key to both)
src/styles/         tokens.css: the only place with raw colors
```
