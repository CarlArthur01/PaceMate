#!/bin/bash
# Dubbelklicka en gång. Pacemate startar sedan automatiskt varje gång du loggar in på datorn.
# Kör filen igen för att stänga av autostarten.
DIR="$(cd "$(dirname "$0")" && pwd)"
F="$DIR/pacemate-i-bakgrunden.command"
chmod +x "$F"
if osascript -e 'tell application "System Events" to get the name of every login item' | grep -q "pacemate-i-bakgrunden"; then
  osascript -e 'tell application "System Events" to delete login item "pacemate-i-bakgrunden.command"'
  echo "Autostarten är avstängd."
else
  osascript -e "tell application \"System Events\" to make login item at end with properties {path:\"$F\", hidden:true}" >/dev/null
  echo "Klart. Pacemate startar nu automatiskt när du loggar in."
  echo "Starta den direkt nu? (j/n)"; read -r a
  [ "$a" = "j" ] && open "$F"
fi
echo; echo "Du kan stänga det här fönstret."
