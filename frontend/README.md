# StudyMate frontend

The UI is the design team's v9 studio file, used as it is ([ADR 0022](../docs/decisions/0022-v2-ui-v9-studio-file.md)):

- `index.html`: the v9 file (all pages, styles and demo data in one file). Its markup and look
  are not changed; only small hooks behind `window.SMApi.live` call the adapter.
- `public/studio/api.js`: the adapter (`window.SMApi`). Sign-in, loading the API data into
  `SM.state`, and saving what the student changes.
- What is not wired yet: [docs/v2/07 Build/UI v9 not wired.md](../docs/v2/07%20Build/UI%20v9%20not%20wired.md).

```bash
npm install
npm run dev        # http://localhost:5173 (proxies /api to http://localhost:8000)
npm run build      # production build into dist/
```

Run the backend on port 8000 first. Signed out, the file runs its own demo data.
