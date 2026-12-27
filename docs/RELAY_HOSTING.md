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

Set database credentials and provider secrets in Render. Cloudflare receives the public API origin and Node version. Use [the backend environment example](../backend/.env.example) for local configuration.

Relay uses the configured Groq model for intake and diagnostic review. The dashboard streams Relay’s shared daily token budget, including in-flight reservations. Provider rate limits are separate. Without a validated intake response, the saved ticket requires analyst review.

The runtime login uses the restricted `ticket_api` role. Prepare migrations and evidence with a separate database owner connection. The repository bundles 1,178 v2 sources. Check the active hosted corpus before replacing it.

## Verification

Check `/health` on the backend, then exercise session creation, ticket creation, analysis, feedback, resolution/reopening, audit export, manual search, and session isolation through the frontend. The backend must permit the exact frontend origin in `CORS_ORIGINS`. Verify the deployed commit after changing either provider's configuration.

This remains a synthetic-data demo with 24-hour sessions. It has no enterprise sign-in flow, and the free API can take time to wake on the first request.
