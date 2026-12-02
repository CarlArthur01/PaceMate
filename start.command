#!/bin/bash
# Dubbelklicka för att starta Pacemate. Avsluta genom att stänga fönstret.
# caffeinate håller datorn vaken medan appen körs, så att mobilen når den via Tailscale.
cd "$(dirname "$0")"
# Körs Pacemate redan i bakgrunden? Öppna bara webbläsaren.
if curl -s -o /dev/null -m 2 http://localhost:8765/; then open "http://localhost:8765"; exit 0; fi
(sleep 1.5; open "http://localhost:8765") &
exec caffeinate -i python3 -m server
