# Hosting the Studio on Coolify

The Studio runs as one Docker container: the web Studio, headless Chromium (records the slides), ffmpeg and the Kokoro voice.
Everything it writes (modules, media, videos, settings, caches) goes under `/data`, which is a persistent volume.

This setup deploys the branch `studio-coolify` of `akash-adhikary/narrated-slides-to-video` with Coolify's Dockerfile build pack.
The desktop Studio is unchanged: none of this applies when it runs on a laptop.

## The container

| | |
| --- | --- |
| Image | `Dockerfile` at the repository root (python:3.11-slim, CPU-only PyTorch, headless Chromium, ffmpeg, fonts, Kokoro model) |
| Size | about 5–6 GB; the first build takes several minutes, later code-only builds seconds |
| Process | `studio-entrypoint` → `html2mp4-studio`, one process and one worker (design and video jobs live in its memory) |
| Listens on | `0.0.0.0:$PORT` (`PORT=8765` by default) |
| Health | `GET /healthz` → `{"ok": true}`, no sign-in (also the image's `HEALTHCHECK`) |
| Data | `/data/{videos,modules,media,config,cache,brand}`; Hugging Face downloads at run time go to `/data/cache/hf` |
| User | `studio` (uid 1000), never root |

## Coolify settings

| Setting | Value |
| --- | --- |
| Source | Public repository `https://github.com/akash-adhikary/narrated-slides-to-video`, branch `studio-coolify` |
| Build pack | Dockerfile, base directory `/`, Dockerfile `/Dockerfile` |
| Ports exposes | `8765` |
| Domain | `https://spotter-studio.coolify.thoughtspot.com` (the server's wildcard is `coolify.thoughtspot.com`) |
| Persistent storage | a volume mounted at `/data` |
| Health check | path `/healthz`, port `8765` |
| Resource limits | 4 CPUs, 8 GB memory (the server is shared); shared memory 1 GB for Chromium (`--shm-size=1g` in custom Docker options) |
| Auto deploy | on push to `studio-coolify` |

Environment variables (plain): `PORT=8765`, `RENDER_CONCURRENCY=1`, `HTML2MP4_LOGIN=1`. The `HTML2MP4_*` paths are already set in
the image. Secrets: `ADMIN_USERNAME` and `ADMIN_INITIAL_PASSWORD` (see Sign-in); later `SECRET_KEY` and, optionally, the
organisation's `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`. Secrets are typed into Coolify by a
person, never committed.

## Sign-in

With `HTML2MP4_LOGIN=1` the Studio asks everyone to sign in (without it, as on a laptop, there are no accounts at all).

- **The first admin** is created at start-up from `ADMIN_USERNAME` and `ADMIN_INITIAL_PASSWORD`, only while there are no users
  yet. They must choose a new password at their first sign-in, so the initial one stops working; it can then be removed from
  Coolify's variables.
- **The admin page** (`/admin`, admins only) adds people, each with a temporary password shown once (they choose their own at first
  sign-in), resets passwords, disables people and makes or removes admins. There is always at least one admin, and nobody can
  disable themselves.
- **Who can change what:** everyone can use Write and Create video, and change their own Settings (see Settings below). Only
  admins change the team's defaults, the backup keys and the brand kit.
- **How it's protected:** passwords are hashed with scrypt; sessions are random tokens stored as hashes, in an HttpOnly, Secure,
  SameSite=Lax cookie lasting 14 days. Every write must carry the Studio's `X-Studio-Request` header (cross-site forms can't),
  and failed sign-ins are limited per IP address and per username. Users live in `/data/config/users.sqlite3`.
- `HTML2MP4_COOKIE_SECURE=0` drops the Secure flag, only for testing over plain http on a host other than localhost.

## Private workspaces

Each person's modules, media library, uploads and videos live in their own folder, `/data/users/<id>/{modules,media,uploads,videos}`
(`HTML2MP4_USERS` moves it). Nobody sees anyone else's work: module and picture ids can be guessed, so every lookup searches only
the signed-in person's folders, and every video, preview, design, chat, media-edit and voice job records its owner and answers
only them. Background work (designing, the assistant, voicing, the video queue) runs in its owner's folders and with their
settings. The voice and render caches are shared (they hold nothing that identifies anyone). "Show in folder" is hidden, since
the folders are on the server.

## Settings and keys

- **Layers:** what a person sees is their own choice, over the team's defaults, over the built-in ones. A change goes into their own
  file (`/data/users/<id>/settings.json`, only what differs from the team's), and "Reset to the team's defaults" removes it again
  (their own API keys stay). The team's defaults are `/data/config/settings.json`.
- **Team defaults:** an admin switches Settings to **Team defaults** (the page then sends `X-Settings-Scope: team`, which the server
  refuses to anyone else). Settings that spend the team's money (the Groq backup key, the Google fallback keys, and their limits) and
  the brand kit's files exist only there.
- **Keys:** stored encrypted with Fernet, from a key derived from `SECRET_KEY` (keys already stored in plain text are encrypted at
  start-up). Without `SECRET_KEY` a random key is made once in `/data/config/secret.key`, which protects less: set `SECRET_KEY`.
  Changing or losing it makes every saved key read as not set, so they have to be entered again. Nobody, admins included, is ever
  sent any part of a team key or a key from the environment; a person's own key shows only its last four characters, to them.
  A person may add their own keys, which are then used only for their work.

Backups: for now the `/data` volume stays on the server's own disk (no S3). Coolify can add a scheduled S3 backup later.

## Where it runs now: the VM, behind the BizApps Portal

The pilot runs on `vdi-ts-akashad.thoughtspot.int` (Docker Compose, not Coolify) and is reached at
**https://bizapps.thoughtspot.dev/studio/**.

- **Container:** `~/spotter-studio` on the VM is a clone of this branch. `docker-compose.override.yml` (on the VM only, not in git)
  publishes it on `127.0.0.1:8765` only, turns sign-in on, sets `HTML2MP4_BASE_PATH=/studio` (see `basepath.py`), and caps it at
  4 CPUs and 8 GB. Its `.env` (owner-readable only) holds `ADMIN_USERNAME`, `ADMIN_INITIAL_PASSWORD` and `SECRET_KEY`.
- **BizApps Portal** (`~/arr-governance-portal`, Flask on port 5001, which bizapps.thoughtspot.dev forwards to): its `/studio` route
  passes requests through to the container, streaming both ways, and its home page has a Narrated Slides Studio card
  (`narrated_studio` in `TILE_ROLES`). Restart it fully detached, or it dies with the SSH session that started it:

  ```bash
  cd ~/arr-governance-portal && ./run.sh stop; sleep 30; setsid nohup ./run.sh start > /dev/null 2>&1 < /dev/null &
  ```

- **Direct address:** Apache also serves it at `https://vdi-ts-akashad.thoughtspot.int:8443/studio/` (`/etc/httpd/conf.d/spotter-studio.conf`,
  the VM's self-signed certificate, firewall port 8443).

To update it: push to `studio-coolify`, then on the VM

```bash
cd ~/spotter-studio && git pull --ff-only && docker compose up -d --build
```

## Setting it up with Coolify's API

Coolify's REST API (`https://ts.coolify.thoughtspot.com/api/v1`) can do all of the above. Create a token in Coolify under
**Keys & Tokens → API tokens** while the team that owns the server is selected, with the *write* and *deploy* permissions, and
keep it in a file only you can read (for example `~/.config/coolify/token`, mode 600). Never paste it into chat or commit it.

## Running the same container locally

```bash
docker compose up --build
```

Then open http://localhost:8765. Keys can go in Settings, or in an untracked `.env` file next to `docker-compose.yml`.

## Updating

Push to `studio-coolify`: Coolify rebuilds and redeploys. Videos, modules and settings in `/data` are kept. To bring in the latest
desktop work, merge `natural-voice` into `studio-coolify`.
