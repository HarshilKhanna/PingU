<div align="center">

# ⚡ PingU

**Enterprise-grade uptime & API monitoring — built as a distributed microservices platform.**

[![Next.js](https://img.shields.io/badge/Next.js-15-black?logo=next.js)](https://nextjs.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![TimescaleDB](https://img.shields.io/badge/TimescaleDB-PostgreSQL-orange?logo=postgresql)](https://www.timescale.com)
[![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3.13-FF6600?logo=rabbitmq)](https://www.rabbitmq.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker)](https://www.docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Live Demo](#demo-credentials) · [Quick Start](#quick-start) · [Architecture](#system-architecture) · [API Docs](#api-reference) · [Deployment](#deployment)

</div>

---

## What is PingU?

PingU is a **full-stack uptime monitoring SaaS** that checks your websites, APIs, and services from multiple geographic regions every 30 seconds and alerts you the moment something breaks.

Built with a production-grade distributed architecture — **7 independent Python microservices** communicating over a RabbitMQ message bus, a TimescaleDB time-series database for metrics, and a slick Next.js 15 frontend.

### Key Features

- 🌍 **Multi-region monitoring** — HTTP, TCP Port, and ICMP Ping probes from 4 global regions
- ⚡ **Real-time alerting** — Statistical anomaly detection (consecutive failures + latency spikes via Z-score)
- 📧 **Beautiful email notifications** — HTML alerts with monitor name, severity, and incident timeline
- 📊 **Live dashboard** — Uptime %, active incidents, latency charts, and regional breakdowns
- 🔒 **JWT authentication** — Email/password + Google OAuth with silent token refresh
- 💳 **Billing system** — Full Razorpay integration with Free / Standard / Pro plans
- 🔁 **Horizontally scalable** — Scale executors to handle 1,000+ concurrent monitors
- 📤 **Excel export** — Export full incident history with one click
- 🐳 **One-command deployment** — `docker compose up` starts the entire stack

---

## Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/your-username/PingU.git
cd PingU

# 2. Configure environment
cp .env.example .env
# Edit .env and set JWT_SECRET to a strong random string

# 3. Launch the entire backend (DB, Redis, RabbitMQ + 5 microservices)
docker compose up -d

# 4. Seed the demo tenant (wait ~20s for services to become healthy first)
python backend/seed.py

# 5. Start the Next.js frontend
npm install
npm run dev
```

| Service | URL |
|---------|-----|
| **Frontend** | http://localhost:3000 |
| **API Gateway** | http://localhost:8000 |
| **RabbitMQ UI** | http://localhost:15672 |

> **Demo credentials** — Email: `admin@pingu.app` · Password: `demo1234`

---

## System Architecture

PingU is composed of **7 independent services** connected by a RabbitMQ topic exchange. Each service owns its own database schema and communicates asynchronously with the rest.

```mermaid
graph TB
    Browser["🖥️ Next.js Frontend\n(Vercel / localhost:3000)"]

    subgraph API["API Layer"]
        GW["🔐 Gateway\n:8000\nAuth · Rate Limiting · Proxy"]
        MC["📋 Monitor Config\n:8001\nCRUD · Integrations · Notifications"]
        ME["📈 Metrics\n:8002\nTimescaleDB · Uptime · Latency"]
        AL["🚨 Alerting\n:8003\nIncidents · Anomaly Detection"]
    end

    subgraph Workers["Background Workers"]
        SC["🕐 Scheduler\nInterval dispatching"]
        EX["⚡ Executor\n×2 replicas\nHTTP · TCP · ICMP"]
        NO["📬 Notification\nEmail · Slack · Webhook"]
    end

    subgraph Infra["Infrastructure"]
        PG[("🐘 PostgreSQL\n+ TimescaleDB")]
        RD[("⚡ Redis\nLocks · Rate Limits\nAlert State")]
        MQ[("🐇 RabbitMQ\nTopic Exchange\npingu.events")]
    end

    Browser -->|"HTTP REST"| GW
    GW -->|"internal REST"| MC
    GW -->|"internal REST"| ME
    GW -->|"internal REST"| AL
    GW --- RD
    GW --- PG

    SC -->|"check.scheduled"| MQ
    MQ -->|"check.scheduled"| EX
    EX -->|"check.result"| MQ
    MQ -->|"check.result"| ME
    MQ -->|"check.result"| AL
    AL -->|"alert.fired"| MQ
    MQ -->|"alert.fired"| NO

    SC --- RD
    SC --- MC
    ME --- PG
    AL --- PG
    AL --- RD
    NO --- MQ
    MC --- PG
```

---

## Message Flow

Every monitoring check follows a strict, predictable pipeline through the message bus:

```mermaid
sequenceDiagram
    participant SC as 🕐 Scheduler
    participant MQ as 🐇 RabbitMQ
    participant EX as ⚡ Executor
    participant ME as 📈 Metrics
    participant AL as 🚨 Alerting
    participant NO as 📬 Notification

    SC->>MQ: check.scheduled<br/>{monitor_id, url, type, regions}
    MQ->>EX: Dispatch to worker pool
    EX->>EX: Run HTTP/TCP/ICMP probe
    EX->>MQ: check.result<br/>{status, latency_ms, error}
    par Parallel consumers
        MQ->>ME: Ingest into TimescaleDB
        MQ->>AL: Sliding window analysis
    end
    AL->>AL: 3 consecutive failures?<br/>Latency > mean + 2σ?
    AL->>MQ: alert.fired<br/>{incident_id, severity, monitor_name}
    MQ->>NO: Dispatch notification
    NO->>NO: Send email / Slack / webhook
```

---

## Service Map

| Service | Port | Database | Responsibility |
|---------|------|----------|----------------|
| **Gateway** | `8000` | `pingu_auth` (PostgreSQL) | JWT auth, Google OAuth, rate limiting (Redis), reverse proxy to all internal services |
| **Monitor Config** | `8001` | `pingu_config` (PostgreSQL) | Monitor CRUD, check intervals, regions, notification preferences, integrations |
| **Scheduler** | — | — | Polls Monitor Config every 5s, dispatches `check.scheduled` events to RabbitMQ with Redis distributed locks |
| **Executor** | — | — | Consumes `check.scheduled`, runs HTTP / TCP / ICMP probes concurrently (50 slots per replica), publishes `check.result` |
| **Metrics** | `8002` | `pingu_metrics` (TimescaleDB) | Ingests `check.result` into hypertables, serves `/metrics`, `/uptime`, `/dashboard/summary`, `/analytics` |
| **Alerting** | `8003` | `pingu_alerting` (PostgreSQL) | Sliding-window anomaly detection, manages incident lifecycle, publishes `alert.fired` |
| **Notification** | — | — | Consumes `alert.fired`, dispatches styled HTML email / Slack message / webhook POST with retry backoff |

---

## Alerting Engine

PingU's alerting uses **pure statistical detection** — no ML models, no false positives from cold starts.

```mermaid
flowchart TD
    A["check.result received"] --> B{Status = DOWN?}
    B -->|Yes| C["Increment consecutive_failures counter\n(Redis)"]
    C --> D{failures >= 3?}
    D -->|Yes| E["Open CRITICAL incident\nPublish alert.fired"]
    D -->|No| F["Wait for next check"]
    B -->|No| G["Fetch last 10 latency samples\n(TimescaleDB)"]
    G --> H{n >= 10 samples?}
    H -->|Yes| I["Calculate rolling mean + 2σ"]
    I --> J{latency > mean + 2σ?}
    J -->|Yes| K["Open WARNING incident\nPublish alert.fired"]
    J -->|No| L["Reset failure counter\n(Redis)"]
    H -->|No| L
    E --> M{Incident already open?}
    M -->|Yes| N["De-duplicate — skip"]
    M -->|No| O["Create DB record\nSend email + Slack"]

    P["New check.result: UP"] --> Q{Open incident exists?}
    Q -->|Yes| R{2 consecutive UP?}
    R -->|Yes| S["Resolve incident\nPublish recovery alert"]
    R -->|No| T["Increment recovery counter"]
    Q -->|No| U["No action needed"]
```

---

## Scaling the Executor

The Executor is designed for horizontal scale from day one. Each replica holds up to **50 concurrent async probe slots**:

```bash
# Scale to 10 executor replicas = 500 concurrent probe slots
docker compose up --scale executor=10 -d
```

**Capacity math:**
| Replicas | Concurrent Slots | Monitors (30s interval, 2 regions) |
|----------|-----------------|-------------------------------------|
| 2 (default) | 100 | ~1,500 |
| 5 | 250 | ~3,750 |
| 10 | 500 | ~7,500 |

---

## Environment Variables

Copy `.env.example` to `.env` and fill in the values:

```env
# ─── Required ────────────────────────────────────────────────────────────────
JWT_SECRET=change_me_to_a_long_random_string_in_production

# ─── Google OAuth (optional — for social login) ──────────────────────────────
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=

# ─── Razorpay Billing (optional — for paid plans) ────────────────────────────
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=

# ─── Email Notifications (optional — console log if not set) ─────────────────
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASS=your_gmail_app_password
SMTP_FROM=alerts@yourdomain.com

# ─── Frontend URL (used for OAuth redirect) ──────────────────────────────────
FRONTEND_URL=http://localhost:3000
```

---

## API Reference

All authenticated endpoints require `Authorization: Bearer <access_token>`.

### Authentication
```
POST /auth/signup      { name, email, password }  → { access_token, refresh_token }
POST /auth/login       { email, password }         → { access_token, refresh_token }
POST /auth/refresh     { refresh_token }           → { access_token, refresh_token }
GET  /auth/me                                      → { id, email, tenant_name, plan }
PUT  /auth/me          { tenant_name }             → updated user
GET  /auth/google      → OAuth redirect
GET  /auth/google/callback
```

### Monitors
```
GET    /monitors
POST   /monitors       { name, url, check_type, interval_seconds, regions }
GET    /monitors/{id}
PUT    /monitors/{id}
DELETE /monitors/{id}
```

### Metrics & Analytics
```
GET /monitors/{id}/metrics?range=24h|7d|30d
GET /monitors/{id}/uptime
GET /dashboard/summary
GET /analytics?range=24h|7d|30d
```

### Incidents
```
GET  /incidents
GET  /incidents/{id}
POST /incidents/{id}/resolve
```

### Billing
```
GET  /billing/status
GET  /billing/plans
POST /billing/checkout   { plan }
POST /billing/verify     { razorpay_order_id, razorpay_payment_id, razorpay_signature, plan }
POST /billing/activate   { plan }
```

### Settings & Notifications
```
GET /settings/notifications
PUT /settings/notifications  { incident_alerts, recovery_alerts, security_alerts, weekly_summary }
GET /regions
GET /health
```

---

## Monitor Types

| Type | Target | Use Case |
|------|--------|----------|
| **HTTP(s)** | A full URL (e.g. `https://api.example.com/health`) | REST APIs, websites, endpoints |
| **TCP Port** | `hostname:port` (e.g. `db.example.com:5432`) | Databases, SMTP servers, raw TCP services |
| **Ping (ICMP)** | A hostname or IP (e.g. `8.8.8.8`) | Server reachability, raw connectivity checks |

---

## Deployment

### Option 1: Vercel (Frontend) + Cloud VM (Backend)

The recommended production setup:

```
┌─────────────────────────────┐    ┌──────────────────────────────────┐
│  Vercel (Free)              │    │  Cloud VM (DigitalOcean / Azure)  │
│                             │    │                                    │
│  Next.js Frontend           │───▶│  docker compose up -d --build     │
│  NEXT_PUBLIC_API_URL=       │    │                                    │
│    http://<VM_IP>:8000      │    │  Gateway    :8000                  │
│                             │    │  TimescaleDB :5432                 │
│  pingu.vercel.app           │    │  RabbitMQ   :5672                  │
│  or your custom domain      │    │  Redis      :6379                  │
└─────────────────────────────┘    └──────────────────────────────────┘
```

**Step 1 — Provision a VM** (Ubuntu 22.04, min 2GB RAM):
```bash
# Install Docker
sudo snap install docker
sudo apt update && sudo apt install git -y

# Clone and configure
git clone https://github.com/your-username/PingU.git
cd PingU
nano .env   # Fill in JWT_SECRET and SMTP credentials
```

**Step 2 — Launch the backend:**
```bash
sudo docker compose up -d --build
```

**Step 3 — Deploy frontend to Vercel:**
1. Push your repo to GitHub
2. Go to [vercel.com](https://vercel.com) → New Project → Import your repo
3. Add environment variable: `NEXT_PUBLIC_API_URL=http://<YOUR_VM_IP>:8000`
4. Click Deploy ✅

### Option 2: Local Development
```bash
# Backend (all services)
docker compose up -d

# Seed demo data
python backend/seed.py

# Frontend
npm run dev
```

### Option 3: Run a Single Service Locally
```bash
cd backend/gateway
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## Project Structure

```
PingU/
├── src/                          # Next.js frontend (App Router)
│   ├── app/
│   │   ├── page.tsx              # Landing page
│   │   ├── (auth)/               # Login, signup, OAuth callback
│   │   └── (app)/                # Protected app routes
│   │       ├── dashboard/        # Main dashboard
│   │       ├── monitors/         # Monitor list + detail pages
│   │       ├── incidents/        # Incident management
│   │       └── settings/         # Profile, billing, general
│   ├── components/
│   │   ├── dashboard/            # Stat cards, charts, monitor table, modal
│   │   └── layout/               # Sidebar, topbar
│   ├── hooks/useApi.ts           # SWR data fetching hooks
│   └── lib/
│       ├── api.ts                # Authenticated fetch wrapper
│       └── auth.ts               # Token management
│
├── backend/
│   ├── gateway/                  # FastAPI — auth, proxy, billing
│   ├── monitor_config/           # FastAPI — monitor CRUD
│   ├── scheduler/                # Async — check dispatcher
│   ├── executor/                 # Async — HTTP/TCP/ICMP prober
│   ├── metrics/                  # FastAPI — TimescaleDB ingestion & queries
│   ├── alerting/                 # FastAPI — incident engine
│   ├── notification/             # Async — email/Slack/webhook dispatcher
│   ├── shared/                   # Shared message schemas (Pydantic)
│   ├── init_db/                  # PostgreSQL init SQL scripts
│   └── seed.py                   # Demo data seeder
│
├── scripts/                      # Performance benchmarking & verification scripts
├── docker-compose.yml            # Full stack orchestration
└── .env.example                  # Environment variable template
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | Next.js 15 (App Router), TypeScript, Tailwind CSS, shadcn/ui, Framer Motion, Recharts, SWR |
| **API Gateway** | FastAPI, Python 3.12, PyJWT, passlib, httpx |
| **Message Bus** | RabbitMQ 3.13 (topic exchange `pingu.events`) via `aio-pika` |
| **Time-Series DB** | TimescaleDB (PostgreSQL extension) via `asyncpg` |
| **Relational DB** | PostgreSQL 16 via `asyncpg` / SQLAlchemy |
| **Cache & Locks** | Redis 7 via `redis-py` |
| **Probing** | `httpx` (HTTP), `asyncio` sockets (TCP), `asyncio` ICMP (Ping) |
| **Email** | `aiosmtplib` with HTML templates |
| **Billing** | Razorpay (UPI, Cards, Net Banking) |
| **Auth** | JWT (HS256) + Google OAuth 2.0 |
| **Containerization** | Docker Compose |

---

## Demo Credentials

After running `python backend/seed.py`:

| Field | Value |
|-------|-------|
| **Email** | `admin@pingu.app` |
| **Password** | `demo1234` |
| **RabbitMQ UI** | http://localhost:15672 (`pingu` / `pingu_secret`) |

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

<div align="center">

Built with ⚡ by [Harshil Khanna](https://github.com/HarshilKhanna)

</div>
