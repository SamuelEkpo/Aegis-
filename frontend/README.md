# AEGIS PWA (web app)

Installable Progressive Web App — replaces the crashing native APK as the
phone client. Same backend, same Google sign-in (single **Continue with
Google** button), offline app shell via service worker.

## Run / build

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173 (proxies /api to 127.0.0.1:8000)
npm test           # API wiring + PWA installability checks
npm run build      # generates PNG icons, then dist/
```

## Deploy (Vercel)

1. Import the `SamuelEkpo/Aegis-` repo in Vercel, **Root Directory = `frontend`**
   (`vercel.json` already sets framework/build/output, SPA rewrite, SW headers).
2. Env (see `.env.example`): set `VITE_API_BASE` to the Railway backend's
   public domain, e.g. `VITE_API_BASE=https://<your-railway-domain>.up.railway.app`
   (no trailing slash), and optionally `VITE_GOOGLE_CLIENT_ID=<web client ID>`
   (a default is baked in). `VITE_API_BASE` is a build-time value — after
   changing it in Vercel you must redeploy for it to take effect.
3. After deploy, two one-time activations:
   - **Google Cloud** (project `aegis-518519`): add the deployed origin
     (e.g. `https://aegis-….vercel.app`) to the **Web** OAuth client's
     *Authorized JavaScript origins*, or Google sign-in will refuse.
   - **Backend (Railway)**: deploy per `backend/README.md` (Root Directory
     = `backend`), set `CORS_ORIGINS` to include the deployed origin
     (`https://aegis-ebon-psi.vercel.app` is the built-in default), and
     `GOOGLE_CLIENT_ID` to the web client ID. Then put the Railway domain
     in Vercel as `VITE_API_BASE` (step 2) and redeploy the frontend.

## Install on the phone

Open the deployed URL in Chrome → **Install AEGIS app** button in the app,
or browser menu ⋮ → **Install app / Add to Home screen**. It then launches
full-screen from the home screen like a native app and works offline for the
app shell (chat/tools still need the backend reachable).

## API base

Blank = same origin. In the app under **Backend API base URL** you can point
it at a reachable backend, e.g. `http://127.0.0.1:8000` for the Termux
backend on the same phone. Only valid http(s) URLs are saved.
