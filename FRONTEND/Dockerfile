# Multi-stage production build for AMYPO React/Vite frontend
FROM node:22-alpine AS builder
WORKDIR /app

COPY FRONTEND/package.json FRONTEND/pnpm-lock.yaml* ./
RUN corepack enable && (pnpm install --frozen-lockfile || npm install)

COPY FRONTEND/ ./
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY FRONTEND/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
