<p align="center">
  <img src="docs/assets/wireembedd-atlassian-banner.png" alt="WireEmbedd — From requirements to real-world design. Exploded hardware prototype with Jira, Confluence, and Rovo integrations, built with Atlassian Forge." width="100%" />
</p>

<h1 align="center">WireEmbedd</h1>

<p align="center"><strong>Turn an idea into a design you can inspect, refine, and export.</strong></p>

<p align="center">
  <a href="#what-you-can-build"><img src="https://img.shields.io/badge/Features-172B4D?style=for-the-badge" alt="Features" /></a>&nbsp;
  <a href="#local-setup"><img src="https://img.shields.io/badge/Quick_Start-0052CC?style=for-the-badge" alt="Quick start" /></a>&nbsp;
  <a href="#configuration"><img src="https://img.shields.io/badge/Configuration-172B4D?style=for-the-badge" alt="Configuration" /></a>&nbsp;
  <a href="#development-checks"><img src="https://img.shields.io/badge/Development-172B4D?style=for-the-badge" alt="Development" /></a>
</p>

WireEmbedd is a workspace for developing printable parts and small electronic devices. Describe a design, supply photos or measurements, and work with its geometry, circuit, enclosure, and firmware in one browser interface.

## What you can build

| Workflow | Tools and outputs |
| --- | --- |
| **Printable parts** | Parametric geometry, editable dimensions, STL and 3MF exports |
| **Circuit boards** | Component selection, schematic editing, PCB placement, routing, and manufacturing files |
| **Enclosures** | Cases shaped around board dimensions and connector positions |
| **Firmware** | Code drafts, compilation checks, and circuit simulation |
| **UWB distance tags** | Tag and anchor boards with a fab-soldered Qorvo DWM3000, antenna keep-out on the board and in the case, two-way ranging firmware, and a phone page that shows the distance over Bluetooth |
| **Design review** | Saved sessions, replay views, and visual inspection |
| **Jira, Confluence and Rovo** | A Forge app: generate a design from a Jira issue, track its requirements, flag designs a requirement change made outdated, publish reports to Confluence, see every prototype on a *Hardware designs* project page, ask Rovo what needs review ([atlassian/README.md](atlassian/README.md)) |

Describe → generate → inspect → refine → export. The browser editors let you adjust a design as it develops.

Available features depend on configured model services and installed tools. Simulation results do not establish that a physical device works; prototypes need hardware testing.

## Repository layout

| Folder | Contents |
| --- | --- |
| `web/` | SvelteKit interface, 3D previews, and editors |
| `server/wireembedd/` | FastAPI application, agent tools, storage, and integrations |
| `packages/geom/` | Shared TypeScript geometry engine and design checks |
| `packages/pcb/` | Separate PCB processing package and worker bundle |
| `server/tests/` | Backend tests and fixtures |
| `deploy/` | Deployment settings and supporting scripts |
| `infra/` | Optional model infrastructure |
| `atlassian/` | Forge app for Jira, Confluence and Rovo |

## Local setup

Use Python 3.12 or later and Node.js 24 or later. The commands below target macOS and Linux. AI features need one model provider key; the supported providers and their default models are listed in `.env.example`.

From the project root, create your settings file:

```bash
cp .env.example .env
```

Set `META_API_KEY` in `.env` to a credential with access to the configured models. Keep this file private.
Instead of Meta you can use ChatGPT, Claude, Gemini, OpenRouter or Hugging Face: set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` or `HF_TOKEN` and that provider's default models are used (see `.env.example`). Photo measuring (SAM 3.1) stays Meta-only.

Install the web and geometry dependencies:

```bash
npm ci
```

Prepare the PCB worker separately:

```bash
cd packages/pcb
npm ci --ignore-scripts
npm run bundle
cd ../..
```

Install the backend in a virtual environment:

```bash
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
```

Start the API from `server/`:

```bash
.venv/bin/python -m uvicorn wireembedd.app:app --host 127.0.0.1 --port 8400
```

In a second terminal, start the interface from the project root:

```bash
npm run dev
```

Open <http://localhost:5400>. The development server forwards API and file requests to port 8400. Set `FW_API` if the backend uses another address.

On Windows, the root `dev.ps1` script provides an alternative development launcher. For manual setup, virtual-environment executables are under `.venv\Scripts\`.

## Configuration

Settings are documented in `.env.example` and implemented in `server/wireembedd/config.py`.

| Setting | Use |
| --- | --- |
| `META_API_KEY` | Credentials for the primary AI service |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `OPENROUTER_API_KEY` / `HF_TOKEN` | Another model provider instead of Meta (`FW_LLM_PROVIDER` picks one when several are set) |
| `FW_PUBLIC_URL` | Address used in share links and return links |
| `FW_DATA_DIR` | Database and generated-file storage location |
| `FW_DAILY_BUDGET_USD` | Application-level model spending limit |
| `FW_OPEN_BASE_URL`, `FW_OPEN_API_KEY`, `FW_OPEN_MODEL` | Optional compatible endpoint for selected model roles |
| `FW_TELEGRAM_TOKEN` | Optional Telegram integration |
| `FW_ATLASSIAN_SECRET` | Shared secret of the Forge app; enables `/api/atlassian` |

Additional tools support specific workflows:

- A C++ compiler supports native firmware compilation checks.
- OrcaSlicer supports print preparation and slicing; configure `FW_ORCA_BIN` and `FW_ORCA_PROFILES` for your installation.
- FFmpeg supports media processing.

Project data defaults to `data/` at the repository root. Back up that directory when retaining uploaded files and saved projects.

## Development checks

Run these commands from the project root:

```bash
npm run check
npm test
npm run check -w web
npm run test -w web
npm run build
```

Run package and backend tests from their respective folders:

```bash
cd packages/pcb
npm test
cd ../../server
.venv/bin/python -m pytest
```

Live API tests require credentials and explicit opt-in through `FW_LIVE_TESTS=1`. Other external tools may be required for individual test groups.

## Deployment status

The root `Containerfile` builds the interface and PCB worker and packages them with the Python API. It runs as an unprivileged user on port 8000; persistent files belong in `/app/data`.

Build and run from the project root:

```bash
docker build -f Containerfile -t wireembedd .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env -e FW_PUBLIC_URL=http://localhost:8000 -v wireembedd-data:/app/data wireembedd
```

The direct build omits OrcaSlicer unless `ORCA_APPIMAGE_URL` is passed as a build argument. The Compose configuration in `deploy/` supplies that argument and adds an HTTPS proxy; fill in `deploy/.env` using its template before using Compose. Its default slicer download targets Linux x86-64.
