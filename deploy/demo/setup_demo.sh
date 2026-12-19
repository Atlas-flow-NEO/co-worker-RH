#!/usr/bin/env bash
# First-time setup (and safe re-run) of the Atam demo on the VPS, with its own self-hosted database.  From /opt/atam:
#   LIVE_DATABASE_URL='postgresql://…company project…' bash deploy/demo/setup_demo.sh
# LIVE_DATABASE_URL is read for the table STRUCTURE only (pg_dump --schema-only): not one row of company data is copied.
set -euo pipefail
cd "$(dirname "$0")/../.."
C="docker compose -f deploy/demo/docker-compose.yml"

# 1. Secrets (generated once, kept on the server only)
if [ ! -f deploy/demo/.env ]; then
  JWT=$(openssl rand -hex 32)
  key() {  # HS256 JWT for a Supabase role, valid 10 years
    local h p s
    h=$(printf '{"alg":"HS256","typ":"JWT"}' | openssl base64 -A | tr '+/' '-_' | tr -d '=')
    p=$(printf '{"role":"%s","iss":"supabase","iat":%d,"exp":%d}' "$1" "$(date +%s)" "$(( $(date +%s) + 315360000 ))" | openssl base64 -A | tr '+/' '-_' | tr -d '=')
    s=$(printf '%s.%s' "$h" "$p" | openssl dgst -sha256 -hmac "$JWT" -binary | openssl base64 -A | tr '+/' '-_' | tr -d '=')
    printf '%s.%s.%s' "$h" "$p" "$s"
  }
  umask 077
  printf 'POSTGRES_PASSWORD=%s\nJWT_SECRET=%s\n' "$(openssl rand -hex 24)" "$JWT" > deploy/demo/.env
  {
    echo "SUPABASE_ANON_KEY=$(key anon)"
    echo "SUPABASE_SERVICE_ROLE_KEY=$(key service_role)"
    echo "DEMO_PASSWORD=Demo-Atam-2026"
    echo "DEMO_AI_DAILY_LIMIT=150"
    echo "DEMO_RESET_HOUR=3"
    # AI of the demo = the company's keys, capped by DEMO_AI_DAILY_LIMIT
    grep -E '^(OPENAI_API_KEY|ANTHROPIC_API_KEY|OPENAI_MODEL|CV_AI_MODEL)=' backend/.env || true
  } > backend/.env.demo
  echo "→ Secrets générés (deploy/demo/.env, backend/.env.demo)"
fi
C="$C --env-file deploy/demo/.env"

# 2. Database, Auth (creates auth.users), REST, gateway
$C up -d db auth rest gateway
echo "→ Attente du service d'authentification…"
for i in $(seq 1 60); do
  $C exec -T db psql -U supabase_admin -d postgres -tAc "select to_regclass('auth.users') is not null" 2>/dev/null | grep -q t && break
  sleep 3
done

# 3. Table structure of schema rh, copied from the company project WITHOUT data (first time only)
if ! $C exec -T db psql -U supabase_admin -d postgres -tAc "select to_regclass('rh.employees') is not null" | grep -q t; then
  : "${LIVE_DATABASE_URL:?LIVE_DATABASE_URL manquant (structure des tables)}"
  echo "→ Copie de la structure des tables (aucune donnée)…"
  docker run --rm -e L="$LIVE_DATABASE_URL" postgres:17-alpine \
      sh -c 'pg_dump "$L" --schema-only --schema=rh --no-owner --no-privileges --no-comments' \
    | grep -vE '^(SET transaction_timeout|\\(un)?restrict )' \
    | $C exec -T db psql -U supabase_admin -d postgres -q -v ON_ERROR_STOP=1
  $C exec -T db psql -U supabase_admin -d postgres -q -c "
    grant usage on schema rh to anon, authenticated, service_role;
    grant all on all tables in schema rh to service_role;
    grant all on all sequences in schema rh to service_role;
    grant all on all functions in schema rh to service_role;
    alter default privileges in schema rh grant all on tables to service_role;
    notify pgrst, 'reload schema';"
fi
$C restart rest >/dev/null

# 4. The app, then the demo company
$C up -d --build backend frontend
sleep 5
$C exec -T backend python scripts/demo_seed.py --yes

# 5. Nightly reset at DEMO_RESET_HOUR, Moroccan time, whatever the server's time zone
HOUR=$(grep -E '^DEMO_RESET_HOUR=' backend/.env.demo | cut -d= -f2- || true); HOUR=$(printf '%02d' "${HOUR:-3}")
LINE="0 * * * * [ \"\$(TZ=Africa/Casablanca date +\\%H)\" = \"$HOUR\" ] && cd /opt/atam && docker compose -f deploy/demo/docker-compose.yml --env-file deploy/demo/.env exec -T backend python scripts/demo_seed.py --yes >> /var/log/atam-demo-reset.log 2>&1"
( crontab -l 2>/dev/null | grep -v 'demo_seed.py' || true; echo "$LINE" ) | crontab -
echo "✓ Démo prête sur 127.0.0.1:8121. Remise à zéro chaque nuit à ${HOUR} h (heure du Maroc)."
