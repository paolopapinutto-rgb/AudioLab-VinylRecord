#!/usr/bin/env bash
# Carica i file nella pre-release "sviluppo" (link fisso), spostando il tag
# sul commit appena compilato. Uso: pubblica_sviluppo.sh FILE [FILE...]
# Se la compilazione parte da un tag v… (es. v1.0), pubblica invece la release
# ufficiale con le note di NOTE_RELEASE.md. Dal ramo main, se NOTE_RELEASE.md è
# intestato alla versione appena compilata e quella release non esiste ancora,
# la crea (tag v<versione> su questo commit) oltre ad aggiornare "sviluppo".
set -euo pipefail
REPO="$GITHUB_REPOSITORY"
if [ "${GITHUB_REF_TYPE:-}" = "tag" ] && [[ "${GITHUB_REF_NAME:-}" == v* ]]; then
  TAG="$GITHUB_REF_NAME"
  if ! gh release view "$TAG" -R "$REPO" >/dev/null 2>&1; then
    gh release create "$TAG" -R "$REPO" --verify-tag --title "VinylRecord ${TAG#v}" \
      --notes-file NOTE_RELEASE.md >/dev/null || true   # due lavori insieme: lo crea il primo
  fi
  for FILE in "$@"; do
    for prova in 1 2 3 4 5; do
      if gh release upload "$TAG" "$FILE" -R "$REPO" --clobber; then break; fi
      [ "$prova" = 5 ] && exit 1
      sleep 10
      gh release view "$TAG" -R "$REPO" >/dev/null 2>&1 || gh release create "$TAG" -R "$REPO" \
        --verify-tag --title "VinylRecord ${TAG#v}" --notes-file NOTE_RELEASE.md >/dev/null || true
    done
    echo "Pubblicato: https://github.com/$REPO/releases/download/$TAG/$(basename "$FILE")"
  done
  exit 0
fi
TAG=sviluppo
VERSIONE=$(grep -m1 '^VERSIONE = ' src/main.py | cut -d'"' -f2)
BASE_MINIMA=$(grep -m1 '^BASE_MINIMA = ' src/main.py | sed 's/[^0-9]*\([0-9]*\).*/\1/')
BASE=$(grep -m1 '^BASE_VERSIONE = ' base/avvio.py | sed 's/[^0-9]*\([0-9]*\).*/\1/')
# ora di Roma (su Windows il bash di GitHub non conosce i fusi orari)
if [ "${RUNNER_OS:-}" = "Windows" ]; then
  QUANDO=$(pwsh -NoProfile -Command "[System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow, 'W. Europe Standard Time').ToString('dd/MM/yyyy HH:mm')" | tr -d '\r')
else
  QUANDO=$(TZ=Europe/Rome date '+%d/%m/%Y %H:%M')
fi
BREVE="${GITHUB_SHA:0:7}"

# tag sul commit compilato
if gh api "repos/$REPO/git/refs/tags/$TAG" >/dev/null 2>&1; then
  gh api -X PATCH "repos/$REPO/git/refs/tags/$TAG" -f sha="$GITHUB_SHA" -F force=true >/dev/null
else
  gh api -X POST "repos/$REPO/git/refs" -f ref="refs/tags/$TAG" -f sha="$GITHUB_SHA" >/dev/null
fi

URL="https://github.com/$REPO/releases/download/$TAG"
NOTE="Ultima versione compilata dal ramo main: **App $VERSIONE**, richiede **base $BASE_MINIMA** (commit $BREVE, $QUANDO).

**Hai già la base $BASE_MINIMA o più nuova?** (la vedi in alto a destra nel programma: «versione … · base …»)
Scarica solo [VinylRecord_App.zip]($URL/VinylRecord_App.zip) (meno di 1 MB) ed estrailo dentro la cartella VinylRecord, sostituendo i file della cartella app.

**Prima installazione o base più vecchia:** scarica il programma completo (contiene la base $BASE e l'app $VERSIONE):
- Windows: installatore [VinylRecord_Setup.exe]($URL/VinylRecord_Setup.exe) (oppure lo zip [VinylRecord_Windows.zip]($URL/VinylRecord_Windows.zip))
- Mac Intel: immagine disco [VinylRecord_Mac_Intel.dmg]($URL/VinylRecord_Mac_Intel.dmg) (oppure lo zip [VinylRecord_Mac_Intel.zip]($URL/VinylRecord_Mac_Intel.zip))
- Mac Apple Silicon (M1, M2…): VinylRecord_Mac_AppleSilicon.dmg / .zip, se presenti qui sotto (si compilano su richiesta)

L'aggiornamento VinylRecord_App.zip è lo stesso per Windows e Mac.

Guida all'uso: [Guida_VinylRecord.pdf]($URL/Guida_VinylRecord.pdf)

Versione di prova, aggiornata automaticamente a ogni modifica. Non è una versione ufficiale."

if gh release view "$TAG" -R "$REPO" >/dev/null 2>&1; then
  gh release edit "$TAG" -R "$REPO" --prerelease --title "Versione di sviluppo" --notes "$NOTE" >/dev/null
else
  gh release create "$TAG" -R "$REPO" --prerelease --title "Versione di sviluppo" --notes "$NOTE" --verify-tag >/dev/null
fi
for FILE in "$@"; do
  gh release upload "$TAG" "$FILE" -R "$REPO" --clobber
  echo "Pubblicato: https://github.com/$REPO/releases/download/$TAG/$(basename "$FILE")"
done

# release ufficiale dalla versione scritta in NOTE_RELEASE.md
if [ -f NOTE_RELEASE.md ] && head -1 NOTE_RELEASE.md | grep -qx "# AudioLab - VinylRecord $VERSIONE" \
   && [[ "$VERSIONE" =~ ^[0-9]+(\.[0-9]+)+$ ]]; then
  UFF="v$VERSIONE"
  commit_del_tag() {  # commit del tag, oppure niente se il tag non esiste
    local v
    v=$(gh api "repos/$REPO/git/refs/tags/$1" --jq '.object.sha // empty' 2>/dev/null) || v=""
    [[ "$v" =~ ^[0-9a-f]{40}$ ]] && echo "$v" || true
  }
  COMMIT_UFF=$(commit_del_tag "$UFF")
  if [ -z "$COMMIT_UFF" ]; then
    gh release create "$UFF" -R "$REPO" --target "$GITHUB_SHA" --title "VinylRecord $VERSIONE" \
      --notes-file NOTE_RELEASE.md || true   # due lavori insieme: lo crea il primo
    sleep 5
    COMMIT_UFF=$(commit_del_tag "$UFF")
  fi
  if [ "$COMMIT_UFF" = "$GITHUB_SHA" ]; then
    for FILE in "$@"; do
      for prova in 1 2 3 4 5; do
        if gh release upload "$UFF" "$FILE" -R "$REPO" --clobber; then break; fi
        [ "$prova" = 5 ] && exit 1
        sleep 10
      done
      echo "Release $UFF: https://github.com/$REPO/releases/download/$UFF/$(basename "$FILE")"
    done
  else
    # release già pubblicata da un altro commit: si aggiungono solo i file che
    # mancano (per esempio una piattaforma compilata dopo), senza toccare gli altri
    PRESENTI=$(gh release view "$UFF" -R "$REPO" --json assets --jq '.assets[].name' 2>/dev/null || true)
    AGGIUNTI=0
    for FILE in "$@"; do
      if printf '%s\n' "$PRESENTI" | grep -qx "$(basename "$FILE")"; then
        echo "Release $UFF: $(basename "$FILE") c'è già, non lo tocco."
      else
        gh release upload "$UFF" "$FILE" -R "$REPO"
        AGGIUNTI=1
        echo "Release $UFF: aggiunto https://github.com/$REPO/releases/download/$UFF/$(basename "$FILE")"
      fi
    done
    # le note restano allineate a NOTE_RELEASE.md (stessa versione)
    gh release edit "$UFF" -R "$REPO" --notes-file NOTE_RELEASE.md >/dev/null
  fi
fi
