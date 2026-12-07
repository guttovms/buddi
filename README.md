# Buddi — quotes for service businesses

A SaaS for small service businesses to build and send quotes in minutes. The owner registers their services and clients, assembles a quote, and shares a public link where the client can review, print and approve it. A paid Pro plan is sold through PIX checkout.

## Features

- Email sign-up and login (Supabase Auth)
- Clients and services catalog
- Quotes with line items, editing and status tracking (approval date recorded when the client approves)
- Public quote page with approve and print buttons, plus a PDF endpoint
- Branding: business logo upload and brand color
- Pro plan checkout via AbacatePay (PIX) with a webhook that activates the plan
- Row Level Security on every table, so each business only sees its own data

## Stack

- **Next.js 16** (App Router, Server Actions, Route Handlers) · **React 19** · **TypeScript**
- **Supabase**: Postgres, Auth, Storage, SQL migrations in `supabase/migrations`
- **Tailwind CSS 4**
- **AbacatePay** SDK for payments
- **Vitest**: 110 unit tests for services, server actions and utilities

## Running locally

```bash
npm install
cp .env.local.example .env.local   # fill in Supabase and AbacatePay keys
npm run dev                        # http://localhost:3000
```

Apply the migrations in `supabase/migrations` to your Supabase project before the first run.

```bash
npm test               # unit tests (no external services needed)
npm run test:coverage
```

## Project structure

```
src/app/(marketing)    landing page
src/app/(auth)         login, sign-up, auth callback
src/app/(dashboard)    clients, services, quotes, settings
src/app/orcamento/[id] public quote page
src/app/api            checkout, quote PDF, payment webhook
src/lib/services       data access layer (tested)
supabase/migrations    database schema, storage and RLS
```
