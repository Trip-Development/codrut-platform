#!/usr/bin/env bash
# Verificarile DUPA, pe server (plicul 308): portul lui P67 p67-verde-dupa.sh + seria de sanatate din p67-sanatatea.sh,
# cu reparatiile CI-P67-2, CI-P67R-1, R-2, R-3, R-5, R-6 (citirea goala, EROARE, text strain de eroare,
# suma fisierului gol e3b0c442... = NECITIT).
# Clasele: [R0] picata -> oprire fara intoarcere; [R1] picata [CITIT] -> intoarcere; [J] -> numai se scrie;
# o valoare goala / EROARE / NEMASURAT / text de eroare = [NECITIT] (nu intoarce).
# Intrari, toate din <dir-stare>: martori-inainte.txt, martori-dupa.txt (codrut_capture_witnesses.sh),
#   randuri-inainte.txt, randuri-dupa.txt (plicul 310: RAND|<tabel>|<id>|<md5>, NUMAR|<tabel>|<n>, `cod randuri:`;
#   numele urmeaza fisierul martorilor: martori-X.txt -> randuri-X.txt),
#   sanatate.txt (randuri SANATATE|<eticheta>|<epoca>|<cod HTTP>, scrise de workflow),
#   imagini-asteptate.env (BACKEND_IMAGE / FRONTEND_IMAGE ale candidatului), candidat-sume.txt (sumele din checkout).
# Moduri: dupa (implicit) · inainte (perechea inainte/inainte: sare portile cu sens numai dupa schimbare si le numeste)
#   · r0 (baza a fost atinsa fara CUTOVER: numai [R0] si sanatatea).
# Pe ecran: numai `POARTA|<clasa>|<nume>|TRECE|PICAT [CITIT|NECITIT]|SARITA`, `MOTIV|<nume de porti>` si
#   ultimul rand `DECIZIE|<TRECE|INTOARCERE|OPRIT_R0|NEMASURAT|LIVE_JOS>|<n>`. Valorile citite raman in
#   <dir-stare>/verificare-<mod>.txt (600). La INTOARCERE, portile [R1] [CITIT] se scriu in <dir-stare>/motivul.txt.
# Folosire: codrut_verify_after_deploy.sh <dir-stare> <release-expectations> [--mod dupa|inainte|r0]
#           [--inainte F] [--dupa F]
# Iesire: 0 = TRECE (si cu [J]); 20 = INTOARCERE; 30 = OPRIT_R0; 40 = NEMASURAT; 50 = LIVE_JOS (numai in modul r0);
#         2 = argumente.
set -u

STARE="${1:-}"; ASTEPTARI="${2:-}"
[ -n "$STARE" ] && [ -n "$ASTEPTARI" ] || { echo "folosire: codrut_verify_after_deploy.sh <dir-stare> <asteptari> [--mod M]"; exit 2; }
shift 2
MOD=dupa; I=""; D=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --mod) MOD="${2:-}"; shift 2;;
    --inainte) I="${2:-}"; shift 2;;
    --dupa) D="${2:-}"; shift 2;;
    *) echo "argument necunoscut"; exit 2;;
  esac
done
case "$MOD" in dupa|inainte|r0) ;; *) echo "mod necunoscut"; exit 2;; esac
I="${I:-$STARE/martori-inainte.txt}"; D="${D:-$STARE/martori-dupa.txt}"
randuri_pentru() { local b; b="$(basename "$1")"; printf '%s/randuri-%s' "$(dirname "$1")" "${b#martori-}"; }
RI="$(randuri_pentru "$I")"; RD="$(randuri_pentru "$D")"
umask 077
OUT="$STARE/verificare-$MOD.txt"
: > "$OUT" || exit 2
[ "$MOD" = inainte ] || rm -f "$STARE/motivul.txt"

incarca_asteptari() {
  local k v
  [ -f "$1" ] || return 1
  while IFS='=' read -r k v || [ -n "$k" ]; do
    case "$k" in EXPECT_[A-Za-z0-9_]*) printf -v "$k" '%s' "$v";; esac
  done < "$1"
}
incarca_asteptari "$ASTEPTARI" || echo "LIPSESTE asteptarile: $ASTEPTARI" >> "$OUT"

P_R0=0; P_R0C=0; P_R1=0; P_R1C=0; P_R1N=0; P_J=0; P_S=0; P_SC=0
MOTIVE=""
SUMA_GOALA="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
necitit() { # adevarat daca valoarea NU e o citire
  local u; u=$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')
  [ -z "$u" ] && return 0
  case "$u" in *EROARE*|*NEMASURAT*|*LIPSESTE*|*TRACEBACK*|*ERROR*|*NOT\ RUNNING*|*NO\ SUCH*) return 0;; esac
  return 1
}
sare() { echo "POARTA|$1|$2|SARITA (mod $MOD)"; echo "SARITA|$1|$2" >> "$OUT"; }
poarta() { # poarta <R0|R1|J|S> <nume> <cerut> <obtinut> [CITIT: obtinutul e o lista de sume bine formata]
  local cls="$1" nume="$2" cer="$3" obt="$4" forta="${5:-}" fel
  if [ "$MOD" = r0 ] && [ "$cls" = R1 ]; then sare "$cls" "$nume"; return; fi
  if [ -n "$cer$obt" ] && [ "$cer" = "$obt" ] && { [ "$forta" = CITIT ] || ! necitit "$obt"; }; then
    echo "POARTA|$cls|$nume|TRECE"; printf 'OK|%s|%s|%s\n' "$cls" "$nume" "$obt" >> "$OUT"; return
  fi
  fel=CITIT
  if [ "$forta" = CITIT ]; then [ -n "$obt" ] && [ -n "$cer" ] || fel=NECITIT
  else { necitit "$obt" || necitit "$cer"; } && fel=NECITIT; fi
  echo "POARTA|$cls|$nume|PICAT [$fel]"
  printf 'PICAT|%s|%s|%s|cerut=%s|obtinut=%s\n' "$cls" "$fel" "$nume" "$cer" "$obt" >> "$OUT"
  case "$cls" in
    R0) P_R0=$((P_R0+1)); [ "$fel" = CITIT ] && P_R0C=$((P_R0C+1));;
    J) P_J=$((P_J+1));;
    S) P_S=$((P_S+1)); [ "$fel" = CITIT ] && P_SC=$((P_SC+1)); [ "$fel" = CITIT ] && MOTIVE="$MOTIVE$nume; ";;
    *) P_R1=$((P_R1+1)); if [ "$fel" = CITIT ]; then P_R1C=$((P_R1C+1)); MOTIVE="$MOTIVE$nume; "; else P_R1N=$((P_R1N+1)); fi;;
  esac
}
v() { # v <prefix> <fisier> <primul camp>; prefixul care se termina in litera/cifra primeste "|"
  local p="$1"
  case "$p" in *[A-Za-z0-9_]) p="$p|";; esac
  awk -v p="$p" 'index($0, p) == 1 { print; exit }' "$2" 2>/dev/null | cut -d'|' -f"$3"-
}
g() { grep "^$1" "$2" 2>/dev/null; }
DUPA_MOD() { [ "$MOD" = dupa ]; }

for f in "$I" "$D"; do [ -s "$f" ] || echo "LIPSESTE: $f" >> "$OUT"; done

# ===== [R0] datele oamenilor =====
# Plicul 310 (obs. 7, [310-randuri-vii] = B, CI-310-3/4): pe cele patru tabele ale oamenilor, rand cu rand.
#   [R0] orice rand disparut; [R0] peste 10 randuri existente schimbate intr-un tabel (raspunsuri, scoruri, publicari);
#   [J] pana la 10 randuri schimbate, randurile noi; questionnaire_assignments: schimbarile sunt [J] la orice numar.
#   Fisier lipsa, fara `cod randuri: 0` sau cu alt numar de randuri decat NUMAR = [R0] NECITIT (niciodata TRECE).
numar() { case "$1" in ''|*[!0-9]*) return 1;; esac; return 0; }
randuri_citite() { # randuri_citite <fisier> <tabel>: adevarat daca fisierul e intreg pentru tabel
  local n r
  [ -f "$1" ] || return 1
  grep -qx 'cod randuri: 0' "$1" || return 1
  n=$(awk -F'|' -v t="$2" '$1 == "NUMAR" && $2 == t { print $3; exit }' "$1")
  numar "$n" || return 1
  r=$(awk -F'|' -v t="$2" '$1 == "RAND" && $2 == t { k++ } END { print k + 0 }' "$1")
  [ "$r" = "$n" ]
}
compara_randuri() { # -> "<disparute> <schimbate> <noi>" (numai numere)
  awk -F'|' -v t="$1" '
    FNR == NR { if ($1 == "RAND" && $2 == t) a[$3] = $4; next }
    $1 == "RAND" && $2 == t { if ($3 in a) { if (a[$3] != $4) s++; delete a[$3] } else n++ }
    END { d = 0; for (k in a) d++; print d + 0, s + 0, n + 0 }' "$RI" "$RD"
}
for t in questionnaire_assignments questionnaire_responses scoring_results result_publications; do
  if ! randuri_citite "$RI" "$t" || ! randuri_citite "$RD" "$t"; then
    poarta R0 "datele: $t niciun rand disparut" "0" "NEMASURAT: fisierul de randuri"
    continue
  fi
  read -r dis sch noi <<< "$(compara_randuri "$t")"
  poarta R0 "datele: $t niciun rand disparut" "0" "$dis"
  if [ "$t" = questionnaire_assignments ]; then
    poarta J "datele: $t randuri existente neschimbate" "0" "$sch"
    poarta J "datele: $t schimbari in masa" "NU" "$([ "$sch" -gt 10 ] && echo DA || echo NU)"
  else
    poarta R0 "datele: $t fara schimbari in masa" "DA" "$([ "$sch" -le 10 ] && echo DA || echo NU)"
    poarta J "datele: $t randuri existente neschimbate" "0" "$sch"
  fi
  poarta J "datele: $t fara randuri noi" "0" "$noi"
done
# email_sends: numai numarul; o scadere opreste, un mail nou se scrie
EA=$(v "MARTOR|email_sends" "$I" 3 | cut -d'|' -f1); ED=$(v "MARTOR|email_sends" "$D" 3 | cut -d'|' -f1)
if numar "$EA" && numar "$ED"; then
  poarta R0 "datele: email_sends nu a scazut" "DA" "$([ "$ED" -ge "$EA" ] && echo DA || echo NU)"
  poarta J "datele: email_sends fara mailuri noi" "0" "$([ "$ED" -gt "$EA" ] && echo $((ED - EA)) || echo 0)"
else
  poarta R0 "datele: email_sends nu a scazut" "DA" "NEMASURAT"
fi
for m in company_projects_show_results practice_max_sessions; do
  a=$(g "MARTOR|$m|" "$I" | head -1); c=$(g "MARTOR|$m|" "$D" | head -1)
  [ -n "$c" ] || c="NEMASURAT"
  poarta R0 "datele: $m identice" "$a" "$c"
done
for m in competency_scores practice_sessions; do
  a=$(v "MARTOR|$m" "$I" 3 | cut -d'|' -f1); c=$(v "MARTOR|$m" "$D" 3 | cut -d'|' -f1)
  if [ -z "$a" ] || [ -z "$c" ]; then poarta R0 "datele: $m nu a scazut" "DA" "NEMASURAT"
  else poarta R0 "datele: $m nu a scazut" "DA" "$([ "$c" -ge "$a" ] 2>/dev/null && echo DA || echo NU)"; fi
done
MI=$(v MIGRAREA "$I" 2); MD=$(v MIGRAREA "$D" 2)
poarta R0 "migrarea neschimbata" "$MI" "${MD:-NEMASURAT}"
if [ "${EXPECT_MIGRATIONS:-}" = "0" ]; then poarta R0 "migrarea = cea asteptata" "${EXPECT_ALEMBIC:-}" "${MD:-NEMASURAT}"; fi

# ===== [R0] baza si redis =====
for k in image_id repodigests ref_fixata_id postgres_version; do
  a=$(v "BAZA|$k" "$I" 3); c=$(v "BAZA|$k" "$D" 3)
  poarta R0 "baza: $k la fel ca inainte" "$a" "${c:-NEMASURAT}"
done
if DUPA_MOD; then
  poarta R0 "baza: Config.Image = referinta fixata" "${EXPECT_PG_REF:-}" "$(v 'BAZA|config_image' "$D" 3)"
  SI=$(v 'BAZA|started_at' "$I" 3); SD=$(v 'BAZA|started_at' "$D" 3)
  if [ -z "$SD" ]; then o=NEMASURAT; elif [ "$SI" != "$SD" ]; then o=DA; else o=NU; fi
  poarta R0 "baza: recreata (StartedAt nou)" "${EXPECT_DB_RECREATA:-NU}" "$o"
  poarta R0 "baza: RestartCount 0" "0" "$(v 'BAZA|restart_count' "$D" 3)"
else
  sare R0 "baza: Config.Image = referinta fixata"; sare R0 "baza: recreata (StartedAt nou)"; sare R0 "baza: RestartCount 0"
fi
poarta R0 "baza: healthy" "healthy" "$(v 'BAZA|health' "$D" 3)"
poarta R0 "baza: acelasi volum" "$(g 'BAZA|mount|' "$I")" "$(g 'BAZA|mount|' "$D")"
for k in "pg_control version number" "Catalog version number" "Database system identifier" "Database block size" "WAL block size" "Bytes per WAL segment" "Maximum data alignment" "Data page checksum version" "Database cluster state"; do
  poarta R0 "pg_controldata: $k" "$(v "CTRL|$k" "$I" 3)" "$(v "CTRL|$k" "$D" 3)"
done
RDY=$(v 'JURNAL|ready' "$D" 3)
poarta R0 "jurnalul bazei: ready" "DA" "$([ -z "$RDY" ] && echo NEMASURAT || { [ "$RDY" -ge 1 ] 2>/dev/null && echo DA || echo NU; })"
poarta R0 "jurnalul bazei: 0 incompatible" "0" "$(v 'JURNAL|incompatible' "$D" 3)"
poarta R0 "jurnalul bazei: 0 PANIC" "0" "$(v 'JURNAL|panic' "$D" 3)"
poarta R0 "redis: aceeasi imagine" "$(v 'REDIS|image_id' "$I" 3)" "$(v 'REDIS|image_id' "$D" 3)"
poarta R0 "redis: neatins (StartedAt)" "$(v 'REDIS|started_at' "$I" 3)" "$(v 'REDIS|started_at' "$D" 3)"
for k in BACKEND_IMAGE FRONTEND_IMAGE; do
  poarta R0 "imaginea de intoarcere $k pe server" "GASITA" "$(v "INTOARCERE|$k" "$D" 3)"
done
# .env.rollback = imaginile care rulau inainte de schimbare
poarta R0 ".env.rollback backend = imaginea de dinainte" "$(v 'PS|backend' "$I" 3 | cut -d'|' -f1)" "$(v 'ENV|env-rollback|BACKEND_IMAGE=' "$D" 3 | sed 's/^BACKEND_IMAGE=//')"
poarta R0 ".env.rollback frontend = imaginea de dinainte" "$(v 'PS|frontend' "$I" 3 | cut -d'|' -f1)" "$(v 'ENV|env-rollback|FRONTEND_IMAGE=' "$D" 3 | sed 's/^FRONTEND_IMAGE=//')"

# ===== [R1] imaginile si sanatatea serviciilor =====
BEX=$(awk -F= '$1 == "BACKEND_IMAGE" { print $2 }' "$STARE/imagini-asteptate.env" 2>/dev/null)
FEX=$(awk -F= '$1 == "FRONTEND_IMAGE" { print $2 }' "$STARE/imagini-asteptate.env" 2>/dev/null)
if DUPA_MOD; then
  poarta R1 "backend pe imaginea candidatului" "$BEX" "$(v 'PS|backend' "$D" 3 | cut -d'|' -f1)"
  poarta R1 "worker pe imaginea candidatului" "$BEX" "$(v 'PS|worker' "$D" 3 | cut -d'|' -f1)"
  poarta R1 "frontend pe imaginea candidatului" "$FEX" "$(v 'PS|frontend' "$D" 3 | cut -d'|' -f1)"
  poarta R1 ".env backend = candidatul" "BACKEND_IMAGE=$BEX" "$(v 'ENV|env|BACKEND_IMAGE=' "$D" 3)"
  poarta R1 ".env frontend = candidatul" "FRONTEND_IMAGE=$FEX" "$(v 'ENV|env|FRONTEND_IMAGE=' "$D" 3)"
else
  for x in "backend pe imaginea candidatului" "worker pe imaginea candidatului" "frontend pe imaginea candidatului" ".env backend = candidatul" ".env frontend = candidatul"; do sare R1 "$x"; done
fi
for s in backend worker frontend; do
  r=$(v "PS|$s" "$D" 3)
  if necitit "$r" || [ -z "$r" ]; then o="NEMASURAT"
  elif [ "$(printf '%s' "$r" | cut -d'|' -f2)" = unhealthy ]; then o=unhealthy
  else o="fara unhealthy"; fi
  poarta R1 "$s fara unhealthy" "fara unhealthy" "$o"
done
for s in backend worker frontend db redis traefik; do
  poarta J "rotatia jurnalelor $s (json-file 10m x 5)" "json-file|10m|5" "$(v "LOG|$s" "$D" 3)"
done

# ===== [R1] setarile, versiunile, sumele =====
if [ -z "$(g '1b|' "$D")" ]; then poarta R1 "1b setarile din procese identice" "IDENTIC" "NEMASURAT"
elif [ "$(g '1b|' "$I")" = "$(g '1b|' "$D")" ]; then poarta R1 "1b setarile din procese identice" "IDENTIC" "IDENTIC"
elif g '1b|' "$D" | tr '[:lower:]' '[:upper:]' | grep -qE 'EROARE|NEMASURAT|LIPSESTE'; then poarta R1 "1b setarile din procese identice" "IDENTIC" "NEMASURAT"
else poarta R1 "1b setarile din procese identice" "IDENTIC" "DIFERA"; fi
A1=$(g '1c-a|' "$I"); B1=$(g '1c-a|' "$D")
grep -q '^cod 1c-a: 0$' "$I" || A1=""
grep -q '^cod 1c-a: 0$' "$D" || B1="NEMASURAT: cod 1c-a nu e 0"
poarta R1 "1c-a valorile efective identice" "$A1" "$B1"
poarta R1 "1c-a versiunea promptului" "prompt=${EXPECT_PROMPT:-}" "$(grep -q '^cod 1c-a: 0$' "$D" && v '1c-a|prompt=' "$D" 2)"
poarta R1 "1c-b motoarele identice" "$(v '1c-b' "$I" 2)" "$(v '1c-b' "$D" 2)"
for s in backend worker; do
  while IFS='=' read -r k val; do
    case "$k" in EXPECT_SETTING_*) n="${k#EXPECT_SETTING_}"
      poarta R1 "1c-d $s $n" "$n=$val" "$(v "1c-d|$s|$n=" "$D" 3)";;
    esac
  done < "$ASTEPTARI"
  poarta R1 "1c-e $s versiunile pachetului" "${EXPECT_PY_VERS:-}" "$(g "1c-e|$s|" "$D" | grep -v '|PIL=' | head -1 | cut -d'|' -f3-)"
  poarta R1 "1c-e $s Pillow" "PIL=${EXPECT_PIL:-}" "$(v "1c-e|$s|PIL=" "$D" 3)"
  poarta R1 "1c-g $s amprenta acordului" "acord_amprenta=${EXPECT_ACORD_AMPRENTA:-}" "$(v "1c-g|$s" "$D" 3)"
  poarta R1 "1c-g $s la fel ca inainte" "$(v "1c-g|$s" "$I" 3)" "$(v "1c-g|$s" "$D" 3)"
done
poarta R1 "1c-h frontend next si sharp" "next=${EXPECT_NEXT:-} sharp=${EXPECT_SHARP:-}" "$(v '1c-h|frontend|next=' "$D" 3)"
CS="$STARE/candidat-sume.txt"
suma() { # suma <nume> <candidat> <container>: suma fisierului gol pe partea candidatului, intr-un rand diferit = NECITIT
  # (in container suma e facuta de Python pe fisier: goala = fisier gol, citit — CI-P67R-1)
  local o="$3" f=""
  # numele fisierelor pot contine „error” (ex. ..._add_error_details_...): o lista de randuri <nume>|<sha256> e o citire
  sume_bune "$2" && sume_bune "$3" && f=CITIT
  if [ "$2" != "$3" ] && diff <(printf '%s\n' "$2") <(printf '%s\n' "$3") | grep -E '^<' | grep -q "$SUMA_GOALA"; then o="NEMASURAT: suma fisierului gol"; f=""; fi
  poarta R1 "$1" "$2" "$o" "$f"
}
sume_bune() { [ -n "$1" ] && ! printf '%s\n' "$1" | grep -qvE '^(1c-c\|)?[^|]+\|([0-9a-f]{64}|LIPSESTE)$'; }
if DUPA_MOD; then
  if [ ! -s "$CS" ]; then
    poarta R1 "sumele candidatului citite" "DA" "NEMASURAT"
  else
    grep -q '^cod 1c-c: 0$' "$D" && CC=1 || CC=0
    for pref in prompts/ cod/ migratii/; do
      CAND=$(grep "^candidat|$pref" "$CS" | sed 's/^candidat|//' | sort)
      CONT=$(g "1c-c|$pref" "$D" | sed 's/^1c-c|//' | sort)
      [ "$CC" = 1 ] || CONT="NEMASURAT: cod 1c-c nu e 0"
      suma "sumele ${pref%/}: container = candidat" "$CAND" "$CONT"
    done
    poarta R1 ".py in migrations/versions" "${EXPECT_PY_IN_VERSIONS:-}" "$(v '1c-c|py_in_versions' "$D" 3)"
  fi
else
  for x in "sumele prompts: container = candidat" "sumele cod: container = candidat" "sumele migratii: container = candidat" ".py in migrations/versions"; do sare R1 "$x"; done
fi
PI=$(g '1c-c|prompts/' "$I" | sort); PD=$(g '1c-c|prompts/' "$D" | sort)
poarta R1 "prompturile neschimbate fata de inainte" "$PI" "$PD" "$(sume_bune "$PI" && sume_bune "$PD" && echo CITIT)"

# ===== [J] jurnalele aplicatiei (numaratori) =====
for x in "1d|backend|Traceback" "1d|worker|Traceback" "1d|backend|model_cursa" "1d|backend|practice_voce" "1d|worker|model_cursa" "1d|worker|practice_voce"; do
  poarta J "${x//|/ } = 0" "0" "$(g "$x: " "$D" | head -1 | sed 's/.*: //')"
done
W=$(v '1d|worker|rand: ' "$D" 3)
poarta R1 "worker: cheile notificarii (asteptat: ${EXPECT_NOTIFICARE_CHEI:-nu})" "cheile se pot citi: ${EXPECT_NOTIFICARE_CHEI:-nu}" "${W#rand: }"

# ===== [S] sanatatea publica (seria: doua coduri HTTP primite != 200, consecutive, la >= 270 s) =====
SAN="$STARE/sanatate.txt"
SERIE=$(grep -E '^SANATATE\|' "$SAN" 2>/dev/null | awk -F'|' '
  $2 ~ /^(inainte|intoarcere)/ { next }
  { cod = $4; t = $3 + 0; n++
    if (cod ~ /^[0-9][0-9][0-9]$/ && cod != "000") {
      if (cod == "200") { ultim = "200"; prev = 0 }
      else { if (prev > 0 && t - prev >= 270) pereche = 1; if (prev == 0) prev = t; ultim = cod }
    } else { ultim = "NECITIT" }
  }
  END { if (n == 0) print "NEMASURAT: nicio citire"; else if (pereche) print "DOUA_CITIRI_GRESITE"; else if (ultim == "200") print "200"; else if (ultim == "NECITIT") print "NEMASURAT: ultima citire goala"; else print "PRIMA_CITIRE_GRESITA" }')
if [ "$MOD" = inainte ]; then sare S "sanatatea publica"
else
  case "$SERIE" in
    PRIMA_CITIRE_GRESITA) poarta S "sanatatea publica" "200" "NEMASURAT: o singura citire gresita, fara a doua";;
    *) poarta S "sanatatea publica" "200" "$SERIE";;
  esac
fi

# ===== decizia =====
{
  echo "PICATE R0=$P_R0 (citite $P_R0C) R1=$P_R1 (citite $P_R1C, necitite $P_R1N) J=$P_J S=$P_S (citite $P_SC)"
} >> "$OUT"
if [ "$MOD" = r0 ]; then
  if [ "$P_R0C" -gt 0 ]; then DEC=OPRIT_R0; RC=30
  elif [ "$P_SC" -gt 0 ]; then DEC=LIVE_JOS; RC=50
  elif [ "$P_R0" -gt 0 ] || [ "$P_S" -gt 0 ]; then DEC=NEMASURAT; RC=40
  else DEC=TRECE; RC=0; fi
else
  if [ "$P_R0C" -gt 0 ]; then DEC=OPRIT_R0; RC=30
  elif [ "$P_R0" -gt 0 ]; then DEC=NEMASURAT; RC=40
  elif [ "$P_R1C" -gt 0 ] || [ "$P_SC" -gt 0 ]; then DEC=INTOARCERE; RC=20
  elif [ "$P_R1N" -gt 0 ] || [ "$P_S" -gt 0 ]; then DEC=NEMASURAT; RC=40
  else DEC=TRECE; RC=0; fi
  if [ "$MOD" = inainte ] && [ "$RC" -ne 0 ]; then DEC=NEMASURAT; RC=40; fi
fi
if [ "$DEC" = INTOARCERE ]; then
  printf '%s\n' "$MOTIVE" | tr ';' '\n' | sed 's/^ *//' | grep . > "$STARE/motivul.txt"
  chmod 600 "$STARE/motivul.txt"
fi
N=$((P_R0 + P_R1 + P_J + P_S))
case "$DEC" in
  OPRIT_R0) echo "MOTIV|$(grep '^PICAT|R0|CITIT|' "$OUT" | cut -d'|' -f4 | head -3 | paste -sd ';' -)";;
  INTOARCERE) echo "MOTIV|$(printf '%s' "$MOTIVE" | cut -c1-300)";;
  LIVE_JOS) echo "MOTIV|sanatatea publica";;
  NEMASURAT) echo "MOTIV|$(grep '^PICAT|' "$OUT" | grep -v '^PICAT|J|' | cut -d'|' -f4 | head -3 | paste -sd ';' -)";;
esac
echo "DECIZIE|$DEC|$N"
exit "$RC"
