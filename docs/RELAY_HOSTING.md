# Relay hosting

The deployment source is `devyanshnandeshwar/IT-ticket-analysis1`, branch `main`.

| Component | Configuration |
| --- | --- |
| Frontend | Cloudflare Pages project `relay-devyansh` |
| Public URL | `https://relay.devyansh.tech` |
| Pages URL | `https://relay-devyansh.pages.dev` |
| Frontend build | Root `frontend`; `npm ci && npm run build`; output `out`; Node 22 |
| Build variable | `NEXT_PUBLIC_API_BASE_URL=https://relay-api-vahs.onrender.com` |
| Backend | Existing Render service `relay-api-vahs`, Free plan, Singapore |
| Backend URL | `https://relay-api-vahs.onrender.com` |
| Database | Existing HCLTech Supabase project, Tokyo, TLS session pooler |

Cloudflare and Render follow pushes to `main` automatically. Render is allowed to sleep when idle. Cloudflare manages the custom domain certificate and its proxied CNAME to `relay-devyansh.pages.dev`.

The old Render Blueprint linked to `akhilt2/IT-Ticket-Analysis` has automatic syncing paused so it cannot overwrite the new repository settings. The existing Render service is managed directly; `render.yaml` records its intended configuration. Do not apply it as a new Blueprint without reviewing resource adoption, because that can create a duplicate service. Changes to backend environment values must also be saved in the service's Render Environment settings and deployed.

## Environment files and secrets

The separate local checkout contains ignored, mode-600 `backend/.env` and `frontend/.env.local` files. The backend file uses the restricted hosted database login and OpenAI key. Neither file belongs in Git. Render retains its server-side database and OpenAI secrets; Cloudflare receives only the public API URL and Node version.

Classification and resolution selection use `gpt-4.1-mini`; semantic search uses the seeded `text-embedding-3-small` vectors. All three features are enabled. The USD 5/day target is not a hard spending cap: the one-million-token daily reservation limit applies only to classification, while embeddings and resolution calls are billed separately.

The database contains 1,048 synthetic evidence sources with embeddings. The temporary seed login is disabled. The runtime login cannot change schema objects or modify evidence.

## Verification

Check `/health` on the backend, then exercise session creation, ticket creation, analysis, feedback, resolution/reopening, audit export, manual search, and session isolation through the frontend. The backend must permit the exact frontend origin in `CORS_ORIGINS`. Verify the deployed commit after changing either provider's configuration.

This remains a synthetic-data demo with 24-hour sessions. It has no enterprise sign-in flow, and the free API can take time to wake on the first request.
