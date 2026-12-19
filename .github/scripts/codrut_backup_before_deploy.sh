#!/usr/bin/env bash
# Copia bazei + restaurarea de proba, in acelasi job, cu minute inainte de schimbare (plicul 308;
# P67 p67-copia-bazei.sh + p67-copia-restaurarea.sh, cu reparatia POSTGRES_USER a lui P66).
# - numaratorile-martor (9) inainte si dupa pg_dump; diferite -> o reincercare; tot diferite -> PICAT;
# - pg_dump -Fc din containerul bazei (variabilele desfacute IN container), chmod 600, sha256;
# - restaurarea intr-un container separat pe aceeasi imagine fixata: --network none, --pull never, datele in tmpfs,
#   parola de unica folosinta; aceleasi 9 numaratori + alembic_version; containerul sters (verificat).
# Fara `docker compose`. Erorile comenzilor merg in <dir-stare>/erori.log (600), niciodata pe ecran.
# Pe ecran: numai `POARTA|<nume>|TRECE|PICAT`, sha256 si marimea copiei.
# Folosire: codrut_backup_before_deploy.sh <dir-copii> <release> [--stare D] [--asteptari F] [--proiect P] [--db S]
# Iesire: 0 = copia facuta si dovedita prin restaurare; 1 = o poarta picata; 2 = argumente/asteptari;
#         3 = loc liber prea putin; 4 = pg_dump picat; 5 = copia goala; 6 = chmod 600 picat.
set -u

DIR="${1:-}"; REL="${2:-}"
[ -n "$DIR" ] && [ -n "$REL" ] || { echo "folosire: codrut_backup_before_deploy.sh <dir-copii> <release> [optiuni]"; exit 2; }
shift 2
STARE=""; ASTEPTARI="./release-expectations.env"; PROIECT="codrut-platform"; SV_DB="db"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --stare) STARE="${2:-}"; shift 2;;
    --asteptari) ASTEPTARI="${2:-}"; shift 2;;
    --proiect) PROIECT="${2:-}"; shift 2;;
    --db) SV_DB="${2:-}"; shift 2;;
    *) echo "argument necunoscut"; exit 2;;
  esac
done
STARE="${STARE:-$DIR/urcare-$REL}"

umask 077
mkdir -p "$DIR" "$STARE" || exit 2
chmod 700 "$DIR" "$STARE" || exit 2
ERR="$STARE/erori.log"
OUT="$STARE/copia.txt"
: > "$OUT"

incarca_asteptari() {
  local k v
  [ -f "$1" ] || return 1
  while IFS='=' read -r k v || [ -n "$k" ]; do
    case "$k" in EXPECT_[A-Za-z0-9_]*) printf -v "$k" '%s' "$v";; esac
  done < "$1"
}
incarca_asteptari "$ASTEPTARI" && [ -n "${EXPECT_PG_REF:-}" ] || { echo "POARTA|asteptarile pachetului citite|PICAT"; exit 2; }

PICATE=0
poarta() {
  if [ -n "$2" ] && [ "$2" = "$3" ]; then echo "POARTA|$1|TRECE"
  else echo "POARTA|$1|PICAT"; PICATE=$((PICATE+1)); fi
  printf 'POARTA|%s|cerut=%s|obtinut=%s\n' "$1" "$2" "$3" >> "$OUT"
}

IDS=$(docker ps -q --filter "label=com.docker.compose.project=$PROIECT" --filter "label=com.docker.compose.service=$SV_DB" 2>>"$ERR")
N=$(printf '%s\n' "$IDS" | grep -c . || true)
poarta "un singur container al bazei" "1" "$N"
[ "$N" = "1" ] || { echo "VERDICT COPIA BAZEI: PICAT"; exit 1; }
DB="$IDS"

MARTORI_SQL="begin transaction read only;
select 'M|questionnaire_assignments|' || count(*) from questionnaire_assignments;
select 'M|questionnaire_responses|' || count(*) from questionnaire_responses;
select 'M|scoring_results|' || count(*) from scoring_results;
select 'M|email_sends|' || count(*) from email_sends;
select 'M|practice_sessions|' || count(*) from practice_sessions;
select 'M|competency_scores|' || count(*) from competency_scores;
select 'M|users|' || count(*) from users;
select 'M|company_projects|' || count(*) from company_projects;
select 'M|alembic_version|' || version_num from alembic_version;
rollback;"

martori_live() {
  printf '%s\n' "$MARTORI_SQL" | docker exec -i "$DB" sh -c 'psql -X -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' 2>>"$ERR" | grep '^M|' | sort
}

# (a) locul liber: 3 x ultima copie + 2 GB (P67 A2a). Copiile vechi NU se sterg; se scrie marimea lor.
ULTIMA=$(ls -t "$DIR"/*.dump 2>/dev/null | head -1)
MU=0; [ -n "$ULTIMA" ] && MU=$(stat -c '%s' "$ULTIMA" 2>>"$ERR" || echo 0)
LIBER=$(df -B1 --output=avail "$DIR" 2>>"$ERR" | tail -1 | tr -d ' ')
echo "COPII_VECHI|numar|$(ls "$DIR"/*.dump 2>/dev/null | wc -l | tr -d ' ')|octeti|$(du -cb "$DIR"/*.dump 2>/dev/null | tail -1 | cut -f1)" >> "$OUT"
echo "LOC|liber=$LIBER|ultima_copie=$MU" >> "$OUT"
if ! [ "${LIBER:-0}" -ge $((3 * MU + 2147483648)) ] 2>/dev/null; then
  echo "POARTA|loc liber pentru copie|PICAT"; echo "VERDICT COPIA BAZEI: PICAT"; exit 3
fi
echo "POARTA|loc liber pentru copie|TRECE"

D="$DIR/pre-$REL-$(date -u '+%Y%m%dT%H%M%SZ').dump"
INAINTE=""; DUPA=""
for incercare in 1 2; do
  INAINTE=$(martori_live)
  printf '%s\n' "$INAINTE" | sed "s/^M|/INAINTE_DUMP_$incercare|/" >> "$OUT"
  docker exec "$DB" sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' </dev/null > "$D" 2>>"$ERR"
  COD=$?
  echo "cod_pg_dump|$incercare|$COD" >> "$OUT"
  if [ "$COD" -ne 0 ]; then rm -f "$D"; echo "POARTA|pg_dump|PICAT"; echo "VERDICT COPIA BAZEI: PICAT"; exit 4; fi
  chmod 600 "$D" || { echo "POARTA|copia cu drepturile 600|PICAT"; echo "VERDICT COPIA BAZEI: PICAT"; exit 6; }
  DUPA=$(martori_live)
  printf '%s\n' "$DUPA" | sed "s/^M|/DUPA_DUMP_$incercare|/" >> "$OUT"
  if [ -n "$INAINTE" ] && [ "$INAINTE" = "$DUPA" ]; then break; fi
done
poarta "pg_dump" "0" "$COD"
poarta "copia cu drepturile 600" "600" "$(stat -c '%a' "$D" 2>>"$ERR")"
MAR=$(stat -c '%s' "$D" 2>>"$ERR" || echo 0)
[ "${MAR:-0}" -gt 0 ] 2>/dev/null || { echo "POARTA|copia nu e goala|PICAT"; echo "VERDICT COPIA BAZEI: PICAT"; exit 5; }
echo "POARTA|copia nu e goala|TRECE"
poarta "martorii citit inainte de copie (9)" "9" "$(printf '%s\n' "$INAINTE" | grep -c '^M|' || true)"
poarta "martorii neschimbati in timpul copiei" "$INAINTE" "$DUPA"
SHA=$(sha256sum "$D" 2>>"$ERR" | cut -d' ' -f1)
echo "COPIA|fisier|$D" >> "$OUT"; echo "COPIA|sha256|$SHA" >> "$OUT"; echo "COPIA|octeti|$MAR" >> "$OUT"
echo "COPIA|sha256|$SHA"
echo "COPIA|octeti|$MAR"

# (d) restaurarea de proba: aceeasi imagine ca baza vie, fara pull, fara retea, date in tmpfs.
CT="codrut-restaurare-$(printf '%s' "$REL" | cut -c1-12)-$$"
PAROLA=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
IMG_BAZA=$(docker inspect -f '{{.Image}}' "$DB" 2>>"$ERR")
IMG_REF=$(docker image inspect -f '{{.Id}}' "$EXPECT_PG_REF" 2>>"$ERR" | head -1)
poarta "restaurarea pe imaginea bazei vii" "$IMG_BAZA" "$IMG_REF"
docker run -d --name "$CT" --network none --pull never --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_PASSWORD="$PAROLA" "$EXPECT_PG_REF" >/dev/null 2>>"$ERR"
echo "cod_pornire_restaurare|$?" >> "$OUT"
GATA=nu
# pg_isready raspunde si serverului temporar de initializare; se asteapta sfarsitul initializarii, apoi serverul final.
for _ in $(seq 1 90); do
  if docker logs "$CT" 2>&1 | grep -q 'init process complete' \
     && docker exec "$CT" pg_isready -U postgres >/dev/null 2>>"$ERR"; then GATA=da; break; fi
  sleep 1
done
poarta "Postgres-ul de restaurare a pornit" "da" "$GATA"
REST=""
if [ "$GATA" = "da" ]; then
  docker exec "$CT" createdb -U postgres proba >/dev/null 2>>"$ERR"
  echo "cod_createdb|$?" >> "$OUT"
  # Copia scrisa printr-o teava nu are pozitiile blocurilor: pg_restore cere un fisier (nu intrarea standard).
  docker cp "$D" "$CT:/tmp/copia.dump" >/dev/null 2>>"$ERR"
  echo "cod_docker_cp|$?" >> "$OUT"
  docker exec "$CT" pg_restore --no-owner --no-privileges -U postgres -d proba /tmp/copia.dump >/dev/null 2>>"$ERR"
  CR=$?
  echo "cod_pg_restore|$CR" >> "$OUT"
  poarta "pg_restore" "0" "$CR"
  REST=$(printf '%s\n' "$MARTORI_SQL" | docker exec -i "$CT" psql -X -A -t -v ON_ERROR_STOP=1 -U postgres -d proba 2>>"$ERR" | grep '^M|' | sort)
  printf '%s\n' "$REST" | sed 's/^M|/RESTAURAT|/' >> "$OUT"
fi
docker rm -f "$CT" >/dev/null 2>>"$ERR"
poarta "containerul de restaurare sters" "0" "$(docker ps -a --filter "name=^/$CT\$" -q 2>>"$ERR" | grep -c . || true)"
poarta "restaurarea = martorii de pe live (9)" "$INAINTE" "$REST"
poarta "migrarea in copie = cea de pe live" "$(printf '%s\n' "$INAINTE" | grep '^M|alembic_version|')" "$(printf '%s\n' "$REST" | grep '^M|alembic_version|')"
echo "PICATE: $PICATE"
if [ "$PICATE" -eq 0 ]; then echo "VERDICT COPIA BAZEI: TRECE"; exit 0; fi
echo "VERDICT COPIA BAZEI: PICAT"; exit 1
