#!/usr/bin/env bash
# Martorii urcarii, pe server (plicul 308): portul partilor de pe server din P67 p67-martori-productie.sh
# (1b, 1c-a...1c-h, 1d, datele oamenilor cu md5, MIGRAREA) si p67-e0-baza-live.sh (baza, redis, imaginile de intoarcere).
# Fara `docker compose`: containerele se gasesc dupa etichetele Compose, ca sa mearga si inaintea schimbarii.
# Scrie <dir-stare>/martori-<eticheta>.txt cu umask 077; erorile comenzilor in <dir-stare>/erori.log.
# Plicul 310: in aceeasi tranzactie (repeatable read, read only) si <dir-stare>/randuri-<eticheta>.txt (600):
#   NUMAR|<tabel>|<n> si RAND|<tabel>|<id>|<md5 al randului>, ordonat, pentru questionnaire_assignments,
#   questionnaire_responses, scoring_results, result_publications (fara updated_at); ultimul rand `cod randuri: <cod psql>`.
# Pe ecran: numai „scris <fisier> <sha256>” (doua randuri). Se ruleaza din dosarul de lucru (unde sunt .env si .env.rollback).
# Folosire: codrut_capture_witnesses.sh <eticheta> <dir-stare> [--asteptari F] [--proiect P]
#           [--db S] [--backend S] [--worker S] [--frontend S] [--redis S] [--traefik S]
# Iesire: 0 = fisierul scris (ce nu s-a putut citi e scris ca NEMASURAT/EROARE in el); 2 = argumente.
set -u

ET="${1:-}"; STARE="${2:-}"
case "$ET" in ''|*[!a-z0-9-]*) echo "folosire: codrut_capture_witnesses.sh <eticheta> <dir-stare> [optiuni]"; exit 2;; esac
[ -n "$STARE" ] || { echo "folosire: codrut_capture_witnesses.sh <eticheta> <dir-stare> [optiuni]"; exit 2; }
shift 2
ASTEPTARI="./release-expectations.env"; PROIECT="codrut-platform"
SV_DB=db; SV_BACKEND=backend; SV_WORKER=worker; SV_FRONTEND=frontend; SV_REDIS=redis; SV_TRAEFIK=traefik
while [ "$#" -gt 0 ]; do
  case "$1" in
    --asteptari) ASTEPTARI="${2:-}"; shift 2;;
    --proiect) PROIECT="${2:-}"; shift 2;;
    --db) SV_DB="${2:-}"; shift 2;;
    --backend) SV_BACKEND="${2:-}"; shift 2;;
    --worker) SV_WORKER="${2:-}"; shift 2;;
    --frontend) SV_FRONTEND="${2:-}"; shift 2;;
    --redis) SV_REDIS="${2:-}"; shift 2;;
    --traefik) SV_TRAEFIK="${2:-}"; shift 2;;
    *) echo "argument necunoscut"; exit 2;;
  esac
done

umask 077
mkdir -p "$STARE" || exit 2
ERR="$STARE/erori.log"
OUT="$STARE/martori-$ET.txt"
RANDURI="$STARE/randuri-$ET.txt"
PSQL_TMP="$STARE/.psql-$ET.tmp"
rm -f "$RANDURI" "$PSQL_TMP"

incarca_asteptari() {
  local k v
  [ -f "$1" ] || return 1
  while IFS='=' read -r k v || [ -n "$k" ]; do
    case "$k" in EXPECT_[A-Za-z0-9_]*) printf -v "$k" '%s' "$v";; esac
  done < "$1"
}
incarca_asteptari "$ASTEPTARI" || true
SETARI=$(grep -oE '^EXPECT_SETTING_[A-Za-z0-9_]+' "$ASTEPTARI" 2>/dev/null | sed 's/^EXPECT_SETTING_//' | tr '\n' ' ')

cid() { # un singur container al serviciului, altfel gol
  local ids
  ids=$(docker ps -q --filter "label=com.docker.compose.project=$PROIECT" --filter "label=com.docker.compose.service=$1" 2>>"$ERR")
  [ "$(printf '%s\n' "$ids" | grep -c .)" = "1" ] && printf '%s' "$ids"
}
py() { # py <container> <sonda> [argumente]; codul Python vine pe intrarea standard
  local c="$1"; shift; shift
  docker exec -i "$c" python - "$@" 2>>"$ERR"
}

{
echo "ORA|$(date -u '+%Y-%m-%dT%H:%M:%SZ')|$ET"

# ---- baza (fara compose) ----
DB=$(cid "$SV_DB")
if [ -z "$DB" ]; then echo "BAZA|NEMASURAT: containerul bazei nu se gaseste"; else
  IMGID=$(docker inspect -f '{{.Image}}' "$DB" 2>>"$ERR")
  echo "BAZA|image_id|$IMGID"
  echo "BAZA|config_image|$(docker inspect -f '{{.Config.Image}}' "$DB" 2>>"$ERR")"
  echo "BAZA|repodigests|$(docker image inspect -f '{{json .RepoDigests}}' "$IMGID" 2>>"$ERR")"
  echo "BAZA|ref_fixata_id|$( [ -n "${EXPECT_PG_REF:-}" ] && docker image inspect -f '{{.Id}}' "$EXPECT_PG_REF" 2>>"$ERR" | head -1)"
  echo "BAZA|postgres_version|$(docker exec "$DB" postgres --version 2>>"$ERR" </dev/null | head -1)"
  SA=$(docker inspect -f '{{.State.StartedAt}}' "$DB" 2>>"$ERR")
  echo "BAZA|started_at|$SA"
  echo "BAZA|restart_count|$(docker inspect -f '{{.RestartCount}}' "$DB" 2>>"$ERR")"
  echo "BAZA|health|$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}fara{{end}}' "$DB" 2>>"$ERR")"
  docker inspect -f '{{range .Mounts}}{{.Type}} {{.Destination}}{{println}}{{end}}' "$DB" 2>>"$ERR" | grep . | sed 's/^/BAZA|mount|/'
  docker exec -u postgres "$DB" pg_controldata 2>>"$ERR" </dev/null | grep -E '^(pg_control version number|Catalog version number|Database system identifier|Database block size|WAL block size|Bytes per WAL segment|Maximum data alignment|Data page checksum version|Database cluster state):' | sed -E 's/: +/|/; s/^/CTRL|/'
  if [ -n "$SA" ]; then
    JR=$(docker logs --since "$SA" "$DB" 2>&1 </dev/null)
    echo "JURNAL|ready|$(printf '%s\n' "$JR" | grep -c 'database system is ready to accept connections')"
    echo "JURNAL|incompatible|$(printf '%s\n' "$JR" | grep -c 'incompatible')"
    echo "JURNAL|panic|$(printf '%s\n' "$JR" | grep -c 'PANIC')"
    JR=""
  fi
fi
RD=$(cid "$SV_REDIS")
if [ -n "$RD" ]; then
  echo "REDIS|image_id|$(docker inspect -f '{{.Image}}' "$RD" 2>>"$ERR")"
  echo "REDIS|started_at|$(docker inspect -f '{{.State.StartedAt}}' "$RD" 2>>"$ERR")"
  echo "REDIS|restart_count|$(docker inspect -f '{{.RestartCount}}' "$RD" 2>>"$ERR")"
else echo "REDIS|NEMASURAT: containerul redis nu se gaseste"; fi

# ---- serviciile aplicatiei: imaginea, sanatatea, rotatia jurnalelor ----
for pereche in "backend:$SV_BACKEND" "worker:$SV_WORKER" "frontend:$SV_FRONTEND" "db:$SV_DB" "redis:$SV_REDIS" "traefik:$SV_TRAEFIK"; do
  nume="${pereche%%:*}"; sv="${pereche#*:}"
  C=$(cid "$sv")
  if [ -z "$C" ]; then echo "PS|$nume|NEMASURAT: serviciul nu ruleaza"; continue; fi
  case "$nume" in backend|worker|frontend)
    echo "PS|$nume|$(docker inspect -f '{{.Config.Image}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}fara{{end}}|{{.State.StartedAt}}|{{.RestartCount}}' "$C" 2>>"$ERR")";;
  esac
  echo "LOG|$nume|$(docker inspect -f '{{.HostConfig.LogConfig.Type}}|{{index .HostConfig.LogConfig.Config "max-size"}}|{{index .HostConfig.LogConfig.Config "max-file"}}' "$C" 2>>"$ERR")"
done

# ---- punctul de intoarcere: numai liniile de imagine ----
for f in .env.rollback .env; do
  e="${f#.}"; e="${e//./-}"
  if [ -f "$f" ]; then awk -F= '$1 == "BACKEND_IMAGE" || $1 == "FRONTEND_IMAGE"' "$f" | sed "s/^/ENV|$e|/"
  else echo "ENV|$e|LIPSESTE"; fi
done
if [ -f .env.rollback ]; then
  for k in BACKEND_IMAGE FRONTEND_IMAGE; do
    R=$(awk -F= -v k="$k" '$1 == k { print $2 }' .env.rollback)
    if [ -n "$R" ] && docker image inspect "$R" >/dev/null 2>>"$ERR"; then echo "INTOARCERE|$k|GASITA"; else echo "INTOARCERE|$k|LIPSA"; fi
  done
fi

# ---- 1b: setarile din procese (valori numai pentru numele nesecrete) ----
VIZ="CODRUT_VERTEX_REGION CODRUT_VERTEX_TIMEOUT_SECONDS CODRUT_VERTEX_TIMEOUT_EVALUATOR_REPLICA_SECONDS CODRUT_VERTEX_ACTOR_MODEL CODRUT_VERTEX_EVALUATOR_MODEL CODRUT_GENERATION_PROVIDER CODRUT_PRACTICE_TWO_CALLS CODRUT_PRACTICE_NOTA_IN_FUNDAL CODRUT_GENERATION_ENGINES CODRUT_THINKING_BUDGET_EVALUATOR CODRUT_THINKING_BUDGET_ACTOR CODRUT_VERTEX_MAX_OUTPUT_TOKENS_EVALUATOR CODRUT_CLAUDE_VERTEX_MODEL CODRUT_CLAUDE_VERTEX_REGION CODRUT_MOTOR2_CURSA_ENABLED CODRUT_REPLICA_ZILEI_RASPUNS_IN_FUNDAL"
# plicul 311: comutatorul „O replica pe zi” nu se numeste sub .github (testul 298 c6). Valoarea lui efectiva
# o citeste 1c-d din setari (replica_zilei_enabled, backend si worker), comparata cu EXPECT_SETTING_...=False.
MASC="CODRUT_TTS_ENABLED CODRUT_TTS_ENDPOINT CODRUT_ANTHROPIC_MODEL CODRUT_ANTHROPIC_API_KEY_PATH CODRUT_PUSH_VAPID_PUBLIC_KEY CODRUT_PUSH_VAPID_PRIVATE_KEY CODRUT_PUSH_VAPID_SUBJECT"
BE=$(cid "$SV_BACKEND"); WK=$(cid "$SV_WORKER"); FE=$(cid "$SV_FRONTEND")
for pereche in "backend:$BE" "worker:$WK"; do
  srv="${pereche%%:*}"; C="${pereche#*:}"
  if [ -z "$C" ]; then echo "1b|$srv|NEMASURAT: serviciul nu ruleaza"; continue; fi
  docker exec "$C" sh -c 'for v in '"$VIZ"'; do printf "%s=" "$v"; printenv "$v" || echo "(nesetat)"; done
    for v in '"$MASC"'; do if printenv "$v" >/dev/null 2>&1; then echo "$v=setat"; else echo "$v=(nesetat)"; fi; done
    if test -e /run/codrut-anthropic/cheie; then echo "fisierul_cheii_anthropic=exista"; else echo "fisierul_cheii_anthropic=lipsa"; fi' \
    </dev/null 2>>"$ERR" | sed "s/^/1b|$srv|/"
done

# ---- 1c: valorile efective, din procesele Python (fara apel spre model) ----
if [ -z "$BE" ]; then echo "1c-a|NEMASURAT: backend nu ruleaza"; echo "cod 1c-a: 99"; else
  echo "1c-a:"
  py "$BE" 1c-a <<'PY' | sed 's/^/1c-a|/'
# SONDA:1c-a
from codrut.core.config import get_settings as g
from codrut.modules.practice.prompts import CODY_PROMPT_VERSION as v
s = g()
f = lambda n: getattr(s, n, "LIPSA")
print(s.generation_provider, s.vertex_actor_model, s.vertex_evaluator_model, s.vertex_region, s.thinking_budget_evaluator, v)
print(*[n + "=" + str(f(n)) for n in ("thinking_budget_actor", "vertex_timeout_seconds", "vertex_timeout_evaluator_replica_seconds", "vertex_max_output_tokens_evaluator", "practice_two_calls", "practice_nota_in_fundal", "generation_engines")])
print("prompt=" + str(v))
PY
  echo "cod 1c-a: ${PIPESTATUS[0]}"
  py "$BE" 1c-b <<'PY' | sed 's/^/1c-b|/'
# SONDA:1c-b
try:
    from codrut.core.config import get_settings as g
    from codrut.modules.practice import motoare as m
    print("motoare", ",".join(m.citeste_lista(g())))
except Exception as e:
    print("motoare EROARE " + type(e).__name__)
PY
  py "$BE" 1c-c $EXPECT_SUME_COD <<'PY' | sed 's/^/1c-c|/'
# SONDA:1c-c
import hashlib, importlib.util, pathlib, sys
h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
spec = importlib.util.find_spec("codrut.modules.practice.prompts")
if spec is None or not spec.origin:
    print("prompts|NEMASURAT")
else:
    d = pathlib.Path(spec.origin).parent
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix in (".md", ".txt", ".py") and "__pycache__" not in p.parts:
            print("prompts/" + str(p.relative_to(d)) + "|" + h(p))
root = pathlib.Path(importlib.util.find_spec("codrut").submodule_search_locations[0])
for rel in sys.argv[1:]:
    p = root / rel
    print("cod/" + rel + "|" + (h(p) if p.is_file() else "LIPSESTE"))
mig = pathlib.Path("/app/migrations/versions")
if not mig.is_dir():
    print("py_in_versions|NEMASURAT")
else:
    for p in sorted(mig.glob("*.py")):
        print("migratii/" + p.name + "|" + h(p))
    print("py_in_versions|" + str(len(list(mig.glob("*.py")))))
PY
  echo "cod 1c-c: ${PIPESTATUS[0]}"
fi
for pereche in "backend:$BE" "worker:$WK"; do
  srv="${pereche%%:*}"; C="${pereche#*:}"
  if [ -z "$C" ]; then echo "1c-d|$srv|NEMASURAT: serviciul nu ruleaza"; echo "1c-e|$srv|NEMASURAT: serviciul nu ruleaza"; continue; fi
  py "$C" 1c-d $SETARI <<'PY' | sed "s/^/1c-d|$srv|/"
# SONDA:1c-d
import sys
from codrut.core.config import get_settings as g
s = g()
for n in sys.argv[1:]:
    v = getattr(s, n, "LIPSA")
    if v is None or isinstance(v, (bool, int, float)) or v in ("", "LIPSA"):
        print(n + "=" + str(v))
    else:
        print(n + "=setat")
PY
  py "$C" 1c-efg <<'PY' | sed "s/^/$srv|/" | awk -F'|' '{ print $2 "|" $1 "|" substr($0, length($1 "|" $2 "|") + 1) }'
# SONDA:1c-efg
try:
    from importlib.metadata import version as v
    print("1c-e|" + " ".join(p + "=" + v(p) for p in ("certifi", "anyio", "PyJWT", "dnspython", "pyasn1", "pillow")))
    import PIL
    print("1c-e|PIL=" + PIL.__version__)
except Exception as e:
    print("1c-e|EROARE " + type(e).__name__)
try:
    from codrut.modules.practice import acord
    print("1c-g|acord_amprenta=" + str(getattr(acord, "AMPRENTA", "LIPSA")))
except Exception as e:
    print("1c-g|EROARE " + type(e).__name__)
PY
done
if [ -z "$FE" ]; then echo "1c-h|frontend|NEMASURAT: serviciul nu ruleaza"; else
  docker exec -w /workspace/frontend "$FE" node -e "const r=require('module').createRequire(require.resolve('next/package.json')); const s=r('sharp'); console.log('next=' + require('next/package.json').version + ' sharp=' + s.versions.sharp)" </dev/null 2>>"$ERR" | tail -1 | sed 's/^/1c-h|frontend|/'
fi

# ---- 1d: jurnalele backend si worker de la pornire: numai numaratori ----
for pereche in "backend:$BE" "worker:$WK"; do
  srv="${pereche%%:*}"; C="${pereche#*:}"
  if [ -z "$C" ]; then echo "1d|$srv|NEMASURAT: serviciul nu ruleaza"; continue; fi
  L=$(docker logs "$C" 2>&1 </dev/null)
  echo "1d|$srv|Traceback: $(printf '%s\n' "$L" | grep -c 'Traceback')"
  echo "1d|$srv|model_cursa: $(printf '%s\n' "$L" | grep -c 'model_cursa')"
  echo "1d|$srv|practice_voce: $(printf '%s\n' "$L" | grep -c 'practice_voce')"
  if [ "$srv" = worker ]; then
    printf '%s\n' "$L" | grep 'notificarea zilnica: cheile se pot citi:' | tail -1 | sed 's/.*\(cheile se pot citi: [a-z]*\).*/\1/; s/^/1d|worker|rand: /'
  fi
  L=""
done

# ---- datele oamenilor: numar | md5 pe randuri (tranzactie read only), migrarea; randurile in fisierul lor ----
if [ -z "$DB" ]; then echo "MIGRAREA|NEMASURAT"; echo "cod randuri: 99" > "$RANDURI"; else
  docker exec -i "$DB" sh -c 'psql -X -A -t -F "|" -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' 2>>"$ERR" >"$PSQL_TMP" <<'SQL'
begin transaction isolation level repeatable read read only;
select 'MARTOR|questionnaire_assignments', count(*)::text, md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from questionnaire_assignments t;
select 'MARTOR|questionnaire_responses', count(*)::text, md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from questionnaire_responses t;
select 'MARTOR|scoring_results', count(*)::text, md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from scoring_results t;
select 'MARTOR|result_publications_fara_updated_at', count(*)::text, md5(coalesce(string_agg((to_jsonb(t) - 'updated_at')::text, '|' order by (to_jsonb(t) - 'updated_at')::text), '')) from result_publications t;
select 'MARTOR|competency_scores', count(*)::text, md5(coalesce(string_agg(id::text, '|' order by id), '')) from competency_scores;
select 'MARTOR|practice_sessions', count(*)::text from practice_sessions;
select 'MARTOR|email_sends', count(*)::text from email_sends;
select 'MARTOR|company_projects_show_results', count(*) filter (where show_participant_results)::text from company_projects;
select 'MARTOR|practice_max_sessions', string_agg(max_sessions_per_day::text, ',' order by max_sessions_per_day) from practice_program_settings;
select 'MIGRAREA', version_num from alembic_version;
select 'NUMAR|questionnaire_assignments|' || count(*) from questionnaire_assignments;
select 'RAND|questionnaire_assignments|' || t.id::text || '|' || md5(t::text) from questionnaire_assignments t order by t.id::text;
select 'NUMAR|questionnaire_responses|' || count(*) from questionnaire_responses;
select 'RAND|questionnaire_responses|' || t.id::text || '|' || md5(t::text) from questionnaire_responses t order by t.id::text;
select 'NUMAR|scoring_results|' || count(*) from scoring_results;
select 'RAND|scoring_results|' || t.id::text || '|' || md5(t::text) from scoring_results t order by t.id::text;
select 'NUMAR|result_publications|' || count(*) from result_publications;
select 'RAND|result_publications|' || t.id::text || '|' || md5((to_jsonb(t) - 'updated_at')::text) from result_publications t order by t.id::text;
rollback;
SQL
  RC_PSQL=$?
  grep -v -E '^(RAND|NUMAR)\|' "$PSQL_TMP"
  echo "cod psql: $RC_PSQL"
  { grep -E '^(RAND|NUMAR)\|' "$PSQL_TMP"; echo "cod randuri: $RC_PSQL"; } > "$RANDURI"
  rm -f "$PSQL_TMP"
fi
} > "$OUT" 2>>"$ERR"
chmod 600 "$OUT"
[ -f "$RANDURI" ] || echo "cod randuri: 98" > "$RANDURI"
chmod 600 "$RANDURI"
echo "scris $OUT $(sha256sum "$OUT" | cut -d' ' -f1)"
echo "scris $RANDURI $(sha256sum "$RANDURI" | cut -d' ' -f1)"
exit 0
