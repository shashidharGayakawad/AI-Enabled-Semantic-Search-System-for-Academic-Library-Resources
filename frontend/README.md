# Frontend

React 19 + Vite + React Router + Tailwind CSS 4 single-page app for the library search system. See the [project README](../README.md) for setup, architecture and the backend.

```bash
npm install
npm run dev      # http://localhost:5173 (the API must be running on http://localhost:8000)
npm test         # Vitest + Testing Library
npm run lint
npm run build    # production build in dist/
```

The API address comes from `VITE_API_URL` (default `http://localhost:8000`) and is the address the **browser** uses, so it must be reachable from the user's machine and listed in the backend's `CORS_ORIGINS`.

Pages: `/login`, `/register`, `/` (search), `/resources/:id`, `/ask`, `/bookmarks`, `/history`, `/manage` (librarian, admin), `/users` (admin).
