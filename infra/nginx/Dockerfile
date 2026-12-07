# syntax=docker/dockerfile:1
# CityPulse gateway: nginx + the built web console (D8-2). Build context = repo root:
#   docker build -f infra/nginx/Dockerfile .

# ---------------------------------------------------------------- console build
FROM node:26-slim AS console
WORKDIR /web
COPY frontend/web/package.json frontend/web/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/web/ ./
# Public values only. VITE_API_BASE / VITE_WS_BASE stay unset: their defaults (/api, /ws) are
# same-origin, which is what the gateway serves.
ARG VITE_MAP_STYLE_URL=https://tiles.openfreemap.org/styles/liberty
ENV VITE_MAP_STYLE_URL=${VITE_MAP_STYLE_URL}
RUN npm run build
# The CSP must allow the inline theme script by hash, taken from the file that is really served.
COPY infra/nginx/render-csp.mjs infra/nginx/snippets/csp.conf /csp/
RUN node /csp/render-csp.mjs dist/index.html /csp/csp.conf

# ---------------------------------------------------------------- gateway
FROM nginx:1.30
RUN rm -rf /etc/nginx/conf.d/* /usr/share/nginx/html/*
COPY infra/nginx/nginx.conf /etc/nginx/nginx.conf
COPY infra/nginx/conf.d/ /etc/nginx/conf.d/
COPY infra/nginx/snippets/ /etc/nginx/snippets/
COPY infra/nginx/errors/ /etc/nginx/errors/
# The CSP with the inline-script hashes is kept as a template outside snippets/; at every start
# 40-storage-origin.sh writes snippets/csp.conf from it with the storage origin (P3-04 R9).
COPY --from=console /csp/csp.conf /etc/nginx/csp/csp.conf.tmpl
COPY --chmod=755 infra/nginx/docker-entrypoint.d/40-storage-origin.sh /docker-entrypoint.d/40-storage-origin.sh
COPY --from=console /web/dist/ /usr/share/nginx/html/
# Render once with the default origin so the image's config is complete and `nginx -t` checks it.
RUN STORAGE_PUBLIC_ENDPOINT=http://localhost:9000 /docker-entrypoint.d/40-storage-origin.sh && nginx -t
