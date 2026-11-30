# syntax=docker/dockerfile:1.7
# Build context is the repository root:
#   docker build -f frontend/Dockerfile --build-arg VITE_USE_MOCKS=true .

ARG NODE_IMAGE=node:22-alpine
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.27-alpine

# ---------- build ----------
FROM ${NODE_IMAGE} AS build
WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund

COPY frontend/ ./

# Vite inlines VITE_* variables at build time.
ARG VITE_USE_MOCKS=true
ENV VITE_USE_MOCKS=${VITE_USE_MOCKS}
RUN npm run build

# ---------- runtime: static files served by unprivileged nginx on :8080 ----------
FROM ${NGINX_IMAGE} AS runtime
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
