#!/usr/bin/env bash
# Hotararea urcarii, pe masina GitHub (plicul 310, obs. 6, 8, 9; tabelul §3.6, CI-308-9).
# Fara ssh, fara retea; nu se copiaza pe server. Intrarile vin numai din mediu:
#   PREGATIRE, SCHIMBARE (outcome-ul pasilor), ETAPA (ultima etapa a pregatirii), ETAPA_SCHIMBARE (ultima etapa
#   a schimbarii), RAMURA, DECIZIE, MOTIV (iesirile verificarii), INTOARCERE, INTOARCERE_COD (ale intoarcerii).
# Iesirea: exact trei randuri
#   REZULTAT|<URCAT|INTORS|OPRIT_R0|NEMASURAT|N_A_URCAT|LIVE_JOS>|<motiv>
#   PASTRARE|<DA|NU>      (DA numai la URCAT)
#   IESIRE|<0|1>          (0 numai la URCAT)
# Motivul e compus numai din nume fixe (etape, numele portilor din MOTIV, filtrate); fara valori citite (CI-308-8).
# Cod: 0 = o hotarare scrisa; 2 = intrari de alta forma (pasul final scrie atunci rezerva lui).
set -u

ETAPE_SCHIMBARE="mutarea-env pornirea-serviciilor imaginile-serviciilor sanatatea-serviciilor sanatatea-interna assert-release sanatatea-publica"

forma_buna() { case "$1" in *[!A-Za-z0-9_-]*) return 1;; esac; return 0; }
for x in "${PREGATIRE:-}" "${SCHIMBARE:-}" "${RAMURA:-}" "${DECIZIE:-}" "${INTOARCERE:-}"; do
  forma_buna "$x" || { echo "intrari de alta forma"; exit 2; }
done

# numele portilor, fara adrese, fara siruri lungi de cifre, numai caractere sigure (ca `tr -cd` din 308)
curata() {
  printf '%s' "$1" | tr '\n' ' ' | sed -E 's/[^ ;|]*@[^ ;|]*/adresa/g; s/[0-9]{3,}//g' \
    | tr -cd 'A-Za-z0-9 .,:;=/_()-' | sed -E 's/  +/ /g; s/^ //; s/ $//' | cut -c1-200
}

ETAPA_P="$(printf '%s' "${ETAPA:-}" | tr -cd 'a-z0-9-' | cut -c1-40)"
[ -n "$ETAPA_P" ] || ETAPA_P=necunoscut
ES=necunoscuta
for e in $ETAPE_SCHIMBARE; do
  [ "${ETAPA_SCHIMBARE:-}" = "$e" ] && ES="$e"
done
COD="${INTOARCERE_COD:-}"
case "$COD" in ''|*[!0-9]*) COD=necitit;; esac
MOTIV_C="$(curata "${MOTIV:-}")"

PASTRARE=NU
case "${RAMURA:-}|${DECIZIE:-}" in
  nimic\|*|\|N_A_URCAT) REZ=N_A_URCAT; MOT="pasul ${ETAPA_P} nu a trecut; nimic schimbat pe live" ;;
  r0\|TRECE) REZ=N_A_URCAT; MOT="baza a fost repornita si verificata (pasul ${ETAPA_P})" ;;
  r0\|OPRIT_R0) REZ=OPRIT_R0; MOT="baza atinsa fara schimbare; ${MOTIV_C}" ;;
  r0\|LIVE_JOS) REZ=LIVE_JOS; MOT="baza atinsa fara schimbare; sanatatea publica picata" ;;
  dupa\|TRECE)
    if [ "${SCHIMBARE:-}" = success ]; then
      REZ=URCAT; MOT="toate verificarile dupa au trecut"; PASTRARE=DA
    else
      REZ=NEMASURAT; MOT="pasul schimbare a picat (etapa ${ES}); verificarea de dupa a trecut; imaginile nepastrate"
    fi ;;
  dupa\|OPRIT_R0) REZ=OPRIT_R0; MOT="${MOTIV_C}; fara intoarcere" ;;
  dupa\|INTOARCERE)
    case "${INTOARCERE:-}" in
      INTORS) REZ=INTORS; MOT="${MOTIV_C}" ;;
      INTORS_NECITIT) REZ=INTORS; MOT="sanatatea necitita; ${MOTIV_C}" ;;
      LIVE_JOS) REZ=LIVE_JOS; MOT="intoarcerea (cod ${COD}) sau sanatatea de dupa ea a picat" ;;
      OPRIT_R0) REZ=OPRIT_R0; MOT="intoarcerea nu a pornit (cod ${COD}); candidatul ramane pe live" ;;
      *) REZ=NEMASURAT; MOT="intoarcerea fara rezultat citit" ;;
    esac ;;
  *) REZ=NEMASURAT; MOT="${MOTIV_C:-verificarea fara rezultat citit}" ;;
esac
MOT="$(printf '%s' "$MOT" | tr -d '|\n')"
IESIRE=1
[ "$REZ" = URCAT ] && IESIRE=0
printf 'REZULTAT|%s|%s\nPASTRARE|%s\nIESIRE|%s\n' "$REZ" "$MOT" "$PASTRARE" "$IESIRE"
exit 0
