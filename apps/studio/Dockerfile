# Editor OpenCut (fork classic) per Shotloom — Next standalone in Bun.
# Build context = ROOT del repo: serve packages/shotloom-bridge (import ../../).
# Cloud (DB/auth/upstash/cloudflare) NON usata a runtime: Shotloom e' 100% locale;
# gli env sotto sono stub solo per passare la validazione zod al build.

FROM oven/bun:1.2.18 AS builder
WORKDIR /app/apps/studio

# bridge sorella (referenziato via tsconfig path ../../packages/shotloom-bridge)
COPY packages/shotloom-bridge /app/packages/shotloom-bridge
# manifest prima delle sorgenti: cache del layer di install
COPY apps/studio/package.json apps/studio/bun.lock ./
RUN bun install

COPY apps/studio/ ./

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    DATABASE_URL=postgresql://x:x@localhost:5432/x \
    BETTER_AUTH_SECRET=build-time-secret \
    UPSTASH_REDIS_REST_URL=http://localhost:8079 \
    UPSTASH_REDIS_REST_TOKEN=build-time-token \
    NEXT_PUBLIC_SITE_URL=http://localhost:3000 \
    NEXT_PUBLIC_MARBLE_API_URL=https://api.marblecms.com \
    MARBLE_WORKSPACE_KEY=build-time \
    FREESOUND_CLIENT_ID=build-time \
    FREESOUND_API_KEY=build-time
RUN bun run build

# --- runtime ---
FROM oven/bun:1.2.18 AS runner
WORKDIR /app
# Gli stessi env stub del build servono ANCHE a runtime: lo studio rivalida l'ambiente
# (zod) al primo render SSR e senza questi va in 500 su ogni pagina editor. Sono stub:
# DB/auth/upstash/marble/freesound NON si usano (Shotloom è 100% locale).
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0 \
    DATABASE_URL=postgresql://x:x@localhost:5432/x \
    BETTER_AUTH_SECRET=shotloom-runtime-secret-0123456789abcd \
    UPSTASH_REDIS_REST_URL=http://localhost:8079 \
    UPSTASH_REDIS_REST_TOKEN=runtime-token \
    NEXT_PUBLIC_SITE_URL=http://localhost:3000 \
    NEXT_PUBLIC_MARBLE_API_URL=https://api.marblecms.com \
    MARBLE_WORKSPACE_KEY=runtime \
    FREESOUND_CLIENT_ID=runtime \
    FREESOUND_API_KEY=runtime
# standalone traccia la root monorepo → server sotto apps/studio/
COPY --from=builder /app/apps/studio/public ./apps/studio/public
COPY --from=builder /app/apps/studio/.next/standalone ./
COPY --from=builder /app/apps/studio/.next/static ./apps/studio/.next/static
EXPOSE 3000
CMD ["bun", "apps/studio/server.js"]
