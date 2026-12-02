#!/bin/bash
# Kör Pacemate i bakgrunden, utan att öppna webbläsaren. Den här filen läggs som
# inloggningsobjekt av "installera-autostart.command". Stäng inte fönstret (minimera det).
# caffeinate -s håller datorn vaken när den sitter i laddaren, men låter den somna på batteri.
cd "$(dirname "$0")"
exec caffeinate -s python3 -m server
