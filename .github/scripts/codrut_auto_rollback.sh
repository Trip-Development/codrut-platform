#!/usr/bin/env bash
# Intoarcerea automata la imaginile de dinainte (plicul 308; portul lui P67 p67-intoarcere.sh, CI-P67-3, CI-P67R-3).
# Numai imaginile backend/worker/frontend; baza si redis nu se recreeaza; nu se coboara nimic in baza.
# O SINGURA incercare. Se ruleaza din dosarul de lucru (compose.yaml, compose.prod.yaml, .env, .env.rollback).
# Folosire: codrut_auto_rollback.sh <dir-stare> [--asteptari F] [--proiect P] [--db S]
#           [--backend S] [--worker S] [--frontend S]
# Codurile (CI-308-9):
#   0  = intors si verificat (randul INTOARCERE|GATA);
#   13 = semnul CUTOVER lipseste; 11 = motivul.txt lipsa/gol; 3 = migrarea nu e cea de dinainte;
#   10 = baza nu ruleaza pe referinta fixata; 14 = .env.rollback lipsa sau cu imaginile candidatului;
#   5  = imaginile de intoarcere lipsesc local; 4 = .env.rollback fara cele doua imagini;
#   6  = copierea .env a picat (.env pus la loc)            -> toate: nimic recreat, candidatul ramane pe live;
#   7  = `up` a iesit != 0; 8 = baza a fost repornita; 9 = un serviciu nu e pe imaginea de intoarcere;
#   12 = iesire fara randul de final                         -> recreat, dar ceva nu e bine (LIVE_JOS);
#   2  = argumente.
# Erorile comenzilor in <dir-stare>/erori.log; jurnalul pasilor in <dir-stare>/intoarcere.txt (600).
set -u

STARE="${1:-}"
[ -n "$STARE" ] || { echo "folosire: codrut_auto_rollback.sh <dir-stare> [optiuni]"; exit 2; }
shift
ASTEPTARI="./release-expectations.env"; PROIECT="codrut-platform"
SV_DB=db; SV_BACKEND=backend; SV_WORKER=worker; SV_FRONTEND=frontend
while [ "$#" -gt 0 ]; do
  case "$1" in
    --asteptari) ASTEPTARI="${2:-}"; shift 2;;
    --proiect) PROIECT="${2:-}"; shift 2;;
    --db) SV_DB="${2:-}"; shift 2;;
    --backend) SV_BACKEND="${2:-}"; shift 2;;
    --worker) SV_WORKER="${2:-}"; shift 2;;
    --frontend) SV_FRONTEND="${2:-}"; shift 2;;
    *) echo "argument necunoscut"; exit 2;;
  esac
done
umask 077
ERR="$STARE/erori.log"
LOG="$STARE/intoarcere.txt"
pas() { echo "$1"; echo "$(date -u '+%H:%M:%S') $1" >> "$LOG"; }
iesire() { pas "INTOARCERE|COD|$1"; exit "$1"; }

incarca_asteptari() {
  local k v
  [ -f "$1" ] || return 1
  while IFS='=' read -r k v || [ -n "$k" ]; do
    case "$k" in EXPECT_[A-Za-z0-9_]*) printf -v "$k" '%s' "$v";; esac
  done < "$1"
}

[ -f "$STARE/CUTOVER" ] || { pas "OPRIT: semnul CUTOVER lipseste"; iesire 13; }
[ -s "$STARE/motivul.txt" ] && grep -q '[^[:space:]]' "$STARE/motivul.txt" || { pas "OPRIT: motivul lipseste sau e gol"; iesire 11; }
incarca_asteptari "$ASTEPTARI" && [ -n "${EXPECT_PG_REF:-}" ] || { pas "OPRIT: asteptarile pachetului nu se pot citi"; iesire 10; }

cid() {
  local ids
  ids=$(docker ps -q --filter "label=com.docker.compose.project=$PROIECT" --filter "label=com.docker.compose.service=$1" 2>>"$ERR")
  [ "$(printf '%s\n' "$ids" | grep -c .)" = "1" ] && printf '%s' "$ids"
}

# R1. migrarea = cea de dinainte de urcare (nu se coboara nimic in baza)
DB=$(cid "$SV_DB")
[ -n "$DB" ] || { pas "OPRIT: baza nu se gaseste"; iesire 10; }
INAINTE=$(cat "$STARE/migrare-inainte.txt" 2>/dev/null)
ACUM=$(docker exec "$DB" sh -c 'psql -X -A -t -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select version_num from alembic_version"' </dev/null 2>>"$ERR" | head -1)
[ -n "$INAINTE" ] && [ "$ACUM" = "$INAINTE" ] || { pas "OPRIT: migrarea nu e cea de dinainte"; iesire 3; }
pas "R1|migrarea neschimbata"

# R2. baza pe referinta fixata
[ "$(docker inspect -f '{{.Config.Image}}' "$DB" 2>>"$ERR")" = "$EXPECT_PG_REF" ] || { pas "OPRIT: baza nu e pe referinta fixata"; iesire 10; }
DBS=$(docker inspect -f '{{.State.StartedAt}}' "$DB" 2>>"$ERR")
[ -n "$DBS" ] || { pas "OPRIT: StartedAt al bazei nu se poate citi"; iesire 10; }
pas "R2|baza pe referinta fixata"

# R3. .env.rollback: cele doua imagini, diferite de ale candidatului, prezente local
[ -f .env.rollback ] || { pas "OPRIT: .env.rollback lipseste"; iesire 14; }
RB=$(awk -F= '$1 == "BACKEND_IMAGE" { print $2 }' .env.rollback)
RF=$(awk -F= '$1 == "FRONTEND_IMAGE" { print $2 }' .env.rollback)
[ -n "$RB" ] && [ -n "$RF" ] || { pas "OPRIT: .env.rollback fara cele doua imagini"; iesire 4; }
CB=$(awk -F= '$1 == "BACKEND_IMAGE" { print $2 }' "$STARE/imagini-asteptate.env" 2>/dev/null)
CF=$(awk -F= '$1 == "FRONTEND_IMAGE" { print $2 }' "$STARE/imagini-asteptate.env" 2>/dev/null)
[ -n "$CB" ] && [ "$RB" != "$CB" ] && [ "$RF" != "$CF" ] || { pas "OPRIT: .env.rollback are imaginile candidatului"; iesire 14; }
docker image inspect "$RB" >/dev/null 2>>"$ERR" && docker image inspect "$RF" >/dev/null 2>>"$ERR" || { pas "OPRIT: imaginile de intoarcere lipsesc"; iesire 5; }
pas "R3|imaginile de intoarcere prezente"

# R4. .env -> .env.inainte-de-intoarcere-<release>; .env.rollback peste .env
REL=$(cat "$STARE/release.txt" 2>/dev/null); REL="${REL:-necunoscut}"
if ! { cp -p .env ".env.inainte-de-intoarcere-$REL" && chmod 600 ".env.inainte-de-intoarcere-$REL" \
       && cp .env.rollback .env.intoarcere.next && chmod 600 .env.intoarcere.next && mv .env.intoarcere.next .env; } 2>>"$ERR"; then
  rm -f .env.intoarcere.next
  [ -f ".env.inainte-de-intoarcere-$REL" ] && cp -p ".env.inainte-de-intoarcere-$REL" .env 2>>"$ERR"
  pas "OPRIT: copierea .env a picat; .env pus la loc"; iesire 6
fi
pas "R4|.env = .env.rollback"

# R5. recrearea celor trei servicii pe imaginile de intoarcere (db si redis neatinse)
compose=(docker compose --env-file .env -f compose.yaml -f compose.prod.yaml)
"${compose[@]}" up -d --force-recreate --no-build --pull never --wait "$SV_BACKEND" "$SV_WORKER" "$SV_FRONTEND" </dev/null >>"$LOG" 2>>"$ERR"
UP=$?
pas "R5|cod up: $UP"
GRESITE=0
for pereche in "$SV_BACKEND:$RB" "$SV_WORKER:$RB" "$SV_FRONTEND:$RF"; do
  sv="${pereche%%:*}"; asteptat="${pereche#*:}"
  C=$(cid "$sv")
  I=$( [ -n "$C" ] && docker inspect -f '{{.Config.Image}}' "$C" 2>>"$ERR")
  [ "$I" = "$asteptat" ] || GRESITE=$((GRESITE+1))
done
DB2=$(cid "$SV_DB")
DBS2=$( [ -n "$DB2" ] && docker inspect -f '{{.State.StartedAt}}' "$DB2" 2>>"$ERR")
[ "$UP" -eq 0 ] || { pas "PICAT: up a iesit cu $UP"; iesire 7; }
[ "$DBS2" = "$DBS" ] || { pas "PICAT: baza a fost repornita"; iesire 8; }
[ "$GRESITE" -eq 0 ] || { pas "PICAT: $GRESITE din 3 servicii nu sunt pe imaginile de intoarcere"; iesire 9; }
pas "INTOARCERE|GATA|up=0|baza neatinsa|3/3 pe imaginile de intoarcere"
exit 0
