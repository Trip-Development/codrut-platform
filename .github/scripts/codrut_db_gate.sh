#!/usr/bin/env bash
# Poarta amprentei bazei, INAINTEA oricarei comenzi `docker compose` (plicul 308; P67 p67-e0-baza-live.sh).
# Nu contine nicio comanda `docker compose`: containerul bazei se gaseste dupa etichetele Compose.
# Nu scrie nimic in afara de <dir-stare>/baza-poarta.txt si <dir-stare>/erori.log (umask 077).
# Pe ecran: numai `POARTA|<nume>|TRECE|PICAT` (fara valorile citite) si verdictul.
# Folosire: codrut_db_gate.sh <dir-stare> [--asteptari F] [--proiect P] [--db SERVICIU]
# Iesire: 0 = toate portile trec; 1 = cel putin una picata; 2 = argumente sau asteptari lipsa.
set -u

STARE="${1:-}"
[ -n "$STARE" ] || { echo "folosire: codrut_db_gate.sh <dir-stare> [--asteptari F] [--proiect P] [--db S]"; exit 2; }
shift
ASTEPTARI="./release-expectations.env"; PROIECT="codrut-platform"; SV_DB="db"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --asteptari) ASTEPTARI="${2:-}"; shift 2;;
    --proiect) PROIECT="${2:-}"; shift 2;;
    --db) SV_DB="${2:-}"; shift 2;;
    *) echo "argument necunoscut"; exit 2;;
  esac
done

umask 077
mkdir -p "$STARE" || exit 2
ERR="$STARE/erori.log"
OUT="$STARE/baza-poarta.txt"

incarca_asteptari() { # numai randurile EXPECT_*=..., fara `source`
  local k v
  [ -f "$1" ] || return 1
  while IFS='=' read -r k v || [ -n "$k" ]; do
    case "$k" in EXPECT_[A-Za-z0-9_]*) printf -v "$k" '%s' "$v";; esac
  done < "$1"
}
incarca_asteptari "$ASTEPTARI" || { echo "POARTA|asteptarile pachetului citite|PICAT"; exit 2; }
for k in EXPECT_PG_REF EXPECT_PG_DIGEST EXPECT_PG_VERSION; do
  [ -n "${!k:-}" ] || { echo "POARTA|asteptarile pachetului citite|PICAT"; exit 2; }
done

PICATE=0
poarta() { # poarta <nume> <cerut> <obtinut>; cerut gol = NECITIT = picata
  if [ -n "$2" ] && [ "$2" = "$3" ]; then echo "POARTA|$1|TRECE"
  else echo "POARTA|$1|PICAT"; PICATE=$((PICATE+1)); fi
  printf 'POARTA|%s|cerut=%s|obtinut=%s\n' "$1" "$2" "$3" >> "$OUT"
}

: > "$OUT"
echo "ora|$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >> "$OUT"
IDS=$(docker ps -q --filter "label=com.docker.compose.project=$PROIECT" --filter "label=com.docker.compose.service=$SV_DB" 2>>"$ERR")
N=$(printf '%s\n' "$IDS" | grep -c . || true)
poarta "un singur container al bazei" "1" "$N"
if [ "$N" != "1" ]; then
  echo "PICATE: $PICATE"; echo "VERDICT POARTA BAZEI: PICAT"; exit 1
fi
DB="$IDS"
IMGID=$(docker inspect -f '{{.Image}}' "$DB" 2>>"$ERR")
echo "BAZA|image_id|$IMGID" >> "$OUT"
echo "BAZA|config_image|$(docker inspect -f '{{.Config.Image}}' "$DB" 2>>"$ERR")" >> "$OUT"
RD=$(docker image inspect -f '{{json .RepoDigests}}' "$IMGID" 2>>"$ERR")
echo "BAZA|repodigests|$RD" >> "$OUT"
REFID=$(docker image inspect -f '{{.Id}}' "$EXPECT_PG_REF" 2>>"$ERR" | head -1)
VER=$(docker exec "$DB" postgres --version 2>>"$ERR" </dev/null | head -1)
echo "BAZA|postgres_version|$VER" >> "$OUT"
HEALTH=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}fara{{end}}' "$DB" 2>>"$ERR")
MOUNTS=$(docker inspect -f '{{range .Mounts}}{{.Type}} {{.Destination}}{{println}}{{end}}' "$DB" 2>>"$ERR")
printf '%s\n' "$MOUNTS" | grep . | sed 's/^/BAZA|mount|/' >> "$OUT"
CTRL=$(docker exec -u postgres "$DB" pg_controldata 2>>"$ERR" </dev/null | grep -E '^(pg_control version number|Catalog version number|Database system identifier|Database block size|WAL block size|Bytes per WAL segment|Maximum data alignment|Data page checksum version|Database cluster state):' | sed -E 's/: +/|/; s/^/CTRL|/')
printf '%s\n' "$CTRL" | grep . >> "$OUT"

poarta "(a) amprenta imaginii bazei citita" "DA" "$(printf '%s' "$IMGID" | grep -qE '^sha256:[0-9a-f]{64}$' && echo DA || echo NU)"
poarta "(b) RepoDigests contine amprenta asteptata" "DA" "$(printf '%s' "$RD" | grep -qF "postgres@$EXPECT_PG_DIGEST" && echo DA || echo NU)"
poarta "(c) referinta fixata = imaginea bazei" "$IMGID" "$REFID"
poarta "(d) versiunea Postgres asteptata" "DA" "$(printf '%s' "$VER" | grep -qE "PostgreSQL\) ${EXPECT_PG_VERSION//./\\.}( |$)" && echo DA || echo NU)"
poarta "baza healthy" "healthy" "$HEALTH"
poarta "volumul pe /var/lib/postgresql/data" "1" "$(printf '%s\n' "$MOUNTS" | grep -c ' /var/lib/postgresql/data$' || true)"
poarta "pg_controldata citit (9 randuri)" "9" "$(printf '%s\n' "$CTRL" | grep -c '^CTRL|' || true)"
poarta "starea clusterului: in production" "in production" "$(printf '%s\n' "$CTRL" | grep -m1 '^CTRL|Database cluster state|' | cut -d'|' -f3)"
echo "PICATE: $PICATE"
if [ "$PICATE" -eq 0 ]; then echo "VERDICT POARTA BAZEI: TRECE"; exit 0; fi
echo "VERDICT POARTA BAZEI: PICAT"; exit 1
