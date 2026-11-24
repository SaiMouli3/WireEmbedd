# WireEmbedd

WireEmbedd is a workspace for developing printable parts and small electronic devices. Describe a design, supply photos or measurements, and work with its geometry, circuit, enclosure, and firmware in one browser interface.

## What you can work on

- Parametric 3D parts with editable dimensions and downloadable STL or 3MF files.
- Electronic assemblies with component selection, schematic editing, PCB placement, routing, and manufacturing exports.
- Enclosures built around board geometry and connector positions.
- Firmware drafts with compilation and simulated circuit checks.
- Saved design sessions, replay views, and workshop order workflows.

Available features depend on configured model services, installed tools, and external integrations. Simulation results do not establish that a physical device works; prototypes need hardware testing.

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

## Local setup

Use Python 3.12 or later and Node.js 24 or later. The commands below target macOS and Linux. AI features currently use the Meta model configuration in `.env.example`; an arbitrary model key is not a direct replacement.

From the project root, create your settings file:

```bash
cp .env.example .env
```

Set `META_API_KEY` in `.env` to a credential with access to the configured models. Keep this file private.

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
| `FW_PUBLIC_URL` | Address used in share links and return links |
| `FW_DATA_DIR` | Database and generated-file storage location |
| `FW_DAILY_BUDGET_USD` | Application-level model spending limit |
| `FW_OPEN_BASE_URL`, `FW_OPEN_API_KEY`, `FW_OPEN_MODEL` | Optional compatible endpoint for selected model roles |
| `FW_PARTNER_API_URL`, `FW_PARTNER_API_KEY` | Optional external shop connection |
| `FW_TELEGRAM_TOKEN` | Optional Telegram integration |

The shop settings are separate from AI credentials. Leave them empty unless you have a compatible order service. Example domains in the code are placeholders, not hosted WireEmbedd services. Connecting a shop also requires matching its request formats and return-link conventions.

Additional tools support specific workflows:

- A C++ compiler supports native firmware compilation checks.
- OrcaSlicer supports slicing and print quotes; configure `FW_ORCA_BIN` and `FW_ORCA_PROFILES` for your installation.
- FFmpeg supports media processing.

Project data defaults to `data/` at the repository root. Back up that directory when retaining uploaded files, saved projects, or orders.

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

Some component fixtures are currently absent, so their associated tests may fail until those fixtures are supplied. Live API tests require credentials and explicit opt-in through `FW_LIVE_TESTS=1`. Other external tools may be required for individual test groups.

## Deployment status

The deployment directory contains Compose configuration, but its referenced root `Containerfile` is currently absent. Restore or create a matching container build before using that deployment flow. Local installation is the documented starting point; successful syntax checks alone do not verify a running installation.

## Licensing

The Python package declares `PolyForm-Noncommercial-1.0.0`. Project renaming does not change the applicable license. The license text and bundled-font notices are currently missing from this checkout and need to be restored for complete licensing documentation. Dependencies and bundled assets retain their respective terms.
