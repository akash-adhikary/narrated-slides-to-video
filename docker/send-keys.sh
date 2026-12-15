#!/bin/sh
# Copy the API keys saved in the Studio on this computer to the hosted Studio, as the team's keys. Run it yourself:
#     bash docker/send-keys.sh
# They go over SSH, straight from one settings file to the other: never shown, never in a command line or a log. Only names are printed.
set -eu
HOST="${STUDIO_HOST:-vdi-ts-akashad.thoughtspot.int}"
export KEYS_FROM="${HTML2MP4_CONFIG:-$HOME/.config/html2mp4}/settings.json"
RECEIVE='
import json, sys
from html2mp4 import config
d = json.load(sys.stdin); done = []
for name, save in (("anthropic", config.set_api_key), ("elevenlabs", config.set_elevenlabs_key), ("groq", config.set_groq_key)):
    if d.get(name): save(d[name]); done.append(name)
if d.get("google"): config.set_google_key(d["google"], d.get("google_models") or ()); done.append("google")
print("Saved on the server:", ", ".join(done) or "nothing")
'
read_keys() {
  python3 -c '
import json, os
d = json.load(open(os.environ["KEYS_FROM"]))
out = {n: d.get(n + "_api_key") for n in ("anthropic", "elevenlabs", "groq", "google")}
print(json.dumps({**{k: v for k, v in out.items() if v}, "google_models": d.get("google_models") or []}))'
}
if [ -n "${RECEIVE_LOCALLY:-}" ]; then read_keys | HTML2MP4_CONFIG="$RECEIVE_LOCALLY" "$PYTHON" -c "$RECEIVE"      # for testing
else read_keys | ssh -o BatchMode=yes "$HOST" "cd ~/spotter-studio && docker compose exec -T studio python -c '$RECEIVE'"
fi
