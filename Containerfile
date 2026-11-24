# syntax=docker/dockerfile:1
# WireEmbedd: build browser assets and isolated workers, then serve with FastAPI.
FROM node:24-bookworm-slim AS ui
WORKDIR /workspace
COPY package.json package-lock.json ./
COPY packages/geom/package.json packages/geom/package.json
COPY web/package.json web/package.json
RUN npm ci --no-audit --no-fund
COPY packages/geom/ packages/geom/
COPY web/ web/
RUN npm run build -w web

FROM node:24-bookworm-slim AS circuits
WORKDIR /workspace/packages/pcb
COPY packages/pcb/package.json packages/pcb/package-lock.json ./
# The copper-pour bundle needs an accessible copy of the geometry WASM asset.
RUN npm ci --ignore-scripts --no-audit --no-fund \
    && npm install --no-save --ignore-scripts --no-audit --no-fund manifold-3d@3.5.4
COPY packages/geom/src/boards.json /workspace/packages/geom/src/boards.json
COPY packages/pcb/src/ src/
COPY packages/pcb/scripts/ scripts/
RUN npm run bundle

FROM python:3.12-slim-trixie AS runtime
ARG ORCA_APPIMAGE_URL=""
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/server \
    FW_DATA_DIR=/app/data \
    FW_ORCA_BIN=/opt/orca/AppRun \
    FW_ORCA_PROFILES=/opt/orca/resources/profiles \
    FW_PROXY_HOPS=1 \
    FORWARDED_ALLOW_IPS="127.0.0.1,172.16.0.0/12,10.0.0.0/8,192.168.0.0/16"

# Media processing, native firmware checks, and optional headless slicing.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates curl ffmpeg g++ xvfb xauth file \
       libgl1 libegl1 libopengl0 libglu1-mesa libglib2.0-0t64 \
       libgtk-3-0t64 libwebkit2gtk-4.1-0 libgstreamer1.0-0 \
       libgstreamer-plugins-base1.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ui /usr/local/bin/node /usr/local/bin/node
RUN if [ -n "$ORCA_APPIMAGE_URL" ]; then \
      curl --fail --location --silent --show-error "$ORCA_APPIMAGE_URL" -o /tmp/slicer.AppImage \
      && chmod +x /tmp/slicer.AppImage \
      && cd /opt \
      && /tmp/slicer.AppImage --appimage-extract >/dev/null \
      && mv squashfs-root orca \
      && rm /tmp/slicer.AppImage; \
    fi

WORKDIR /app
COPY server/pyproject.toml server/constraints.txt server/
RUN python -c "import pathlib,tomllib; p=tomllib.loads(pathlib.Path('server/pyproject.toml').read_text()); pathlib.Path('/tmp/runtime-requirements.txt').write_text('\n'.join(p['project']['dependencies']))" \
    && python -m pip install --no-cache-dir -r /tmp/runtime-requirements.txt -c server/constraints.txt \
    && rm /tmp/runtime-requirements.txt
COPY server/ server/
COPY --from=ui /workspace/node_modules/ node_modules/
COPY --from=ui /workspace/packages/geom/ packages/geom/
COPY --from=ui /workspace/web/build/ web/build/
COPY --from=circuits /workspace/packages/pcb/dist/ packages/pcb/dist/

RUN useradd --create-home --uid 10001 wireembedd \
    && mkdir -p /app/data \
    && chown wireembedd:wireembedd /app/data
USER wireembedd
WORKDIR /app/server
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=300s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:8000/api/examples >/dev/null || exit 1
CMD ["python", "-m", "uvicorn", "wireembedd.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
