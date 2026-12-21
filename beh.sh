#!/bin/bash
# Každých 5 minút skontroluje zdroje a zverejní správy do vetvy data. Skončí po zadanom počte minút.
set -uo pipefail
KONIEC=$((SECONDS + $1 * 60)); CHYBY=0
export GIT_AUTHOR_NAME=monitor GIT_AUTHOR_EMAIL=monitor@localhost GIT_COMMITTER_NAME=monitor GIT_COMMITTER_EMAIL=monitor@localhost
zverejni() {
  local subor strom commit
  subor=$(git hash-object -w data/web/spravy.json) &&
  strom=$(printf '100644 blob %s\tspravy.json\n' "$subor" | git mktree) &&
  commit=$(git commit-tree "$strom" -m Aktualizácia) &&
  git push -q --force origin "$commit:refs/heads/data"
}
while :; do
  ZACIATOK=$SECONDS
  if python3 monitor.py --raz && zverejni; then CHYBY=0; else CHYBY=$((CHYBY + 1)); echo "Kontrola zlyhala ($CHYBY)"; fi
  [ "$CHYBY" -ge 6 ] && exit 1
  # nová verzia kódu: skončiť, ďalší beh ju už použije
  [ -n "${GITHUB_SHA:-}" ] && [ "$(git ls-remote origin refs/heads/main | cut -f1)" != "$GITHUB_SHA" ] && break
  DALSI=$((ZACIATOK + ${INTERVAL:-300}))
  [ "$DALSI" -ge "$KONIEC" ] && break
  [ "$DALSI" -gt "$SECONDS" ] && sleep $((DALSI - SECONDS))
done
exit 0
