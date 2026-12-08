# Wood of a Kind — Headless 3D E-Commerce Architecture (Zero-Shopify Lock-In)

This static preview (`docs/`) is structured with a clean, portable data & event boundary so every UI surface (3D viewer, Collector Bag, Checkout, Inquiry AI Draft Engine, Marketing & Analytics) drops straight into **TanStack Start** (matching `woodofakind.com`'s existing TanStack Router + Supabase stack) or **Next.js App Router**.

## Recommended Production Stack (No Shopify Tax)

| Layer | Recommended Service | Why |
|---|---|---|
| **Frontend / Routing** | **TanStack Start** (React + TanStack Router) or **Next.js** | `woodofakind.com` already runs TanStack Router + Supabase; zero rewrite of existing catalog data. |
| **Database & Catalog** | **Supabase Postgres + Storage** (already live) | Stores `pieces`, `inventory_status` (`available` / `reserved` / `sold`), `orders`, `inquiries`, and `email_drafts`. |
| **Payments & Freight** | **Stripe Checkout / Payment Element** (Apple Pay, Link, ACH, Cards) | 2.9% + 30¢, zero monthly Shopify plan, supports high-ticket wire/ACH + white-glove freight line items and automatic one-of-one inventory locks via `checkout.session.completed` webhook. |
| **3D & Media CDN** | **Cloudflare R2 / Supabase CDN** (or GitHub Pages for Draco GLBs) | Serves Draco + WebP `.glb` (~1.2–2.0 MB), `+faststart` MP4 films, and `Unbroken Line` SVGs with global edge caching and `CORS *`. |
| **Inbound Email & Notifications** | **Resend Inbound + Twilio SMS / Push** | Routes `inquiries@woodofakind.com` and website form submissions into Supabase, notifies Tommy immediately via SMS/email. |
| **AI Studio Draft Responder** | **Supabase Edge Function / Worker (Claude / Gemini)** | Reads the incoming inquiry + matched `piece` metadata (species, dimensions, availability, freight policy) and writes a ready-to-approve draft reply into `email_drafts`. Tommy taps **Approve & Send** — zero auto-hallucinated promises. |
| **Analytics & Marketing Engine** | **PostHog + Resend Broadcasts + Meta/Pinterest Feeds** | Tracks 3D orbit engagement, AR launches, One-Line SVG downloads, cart abandonment recovery emails, and syncs a single product JSON feed to Instagram Shopping, Pinterest, 1stDibs, and Chairish. |

## Portable Schema (`docs/pieces.json`)
Every product record already carries:
- `sku`, `slug`, `title`, `category`, `subtitle`
- `price`, `status`, `dimensions`, `species[]`, `shipping`
- `model` (Draco + WebP `.glb`), `photo`, `has3d`, `hasGrain`
