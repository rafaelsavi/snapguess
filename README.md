# 📸 SnapGuess

<p align="center">
  <strong>Turn your personal photo library (Immich or local folders) into an interactive, multiplayer trivia game.</strong>
</p>

<p align="center">
  <a href="https://github.com/rafaelsavi/snapguess/releases"><img src="https://img.shields.io/github/v/release/rafaelsavi/snapguess?color=blue&logo=github&label=release" alt="GitHub Release"></a>
  <a href="https://github.com/rafaelsavi/snapguess/pkgs/container/snapguess"><img src="https://img.shields.io/badge/docker-ghcr.io%2Frafaelsavi%2Fsnapguess-blue?logo=docker" alt="GHCR Container"></a>
  <a href="https://github.com/rafaelsavi/snapguess/actions/workflows/ci.yml"><img src="https://github.com/rafaelsavi/snapguess/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI Status"></a>
  <a href="https://github.com/immich-app/immich"><img src="https://img.shields.io/badge/immich-v3.2.0+-5c6bc0?logo=googlephotos" alt="Immich Compatibility"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/i18n-en--US%20%7C%20pt--BR-orange" alt="Supported Locales">
</p>

<p align="center">
  <a href="#-key-features">Key Features</a> •
  <a href="#-screenshots">Screenshots</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#-game-modes">Game Modes</a> •
  <a href="#-self-hosting">Self-Hosting</a> •
  <a href="#-role-based-access-control-zero-trust">RBAC & Security</a> •
  <a href="#-documentation">Documentation</a>
</p>

---

<p align="center">
  <img src="docs/assets/gameplay.gif" alt="SnapGuess Gameplay Showcase" width="100%">
</p>

<p align="center">
  <em>Challenge your memory of where and when your photos were taken. See distance vectors, score rollups, and exact capture dates.</em>
</p>

---

## ✨ Key Features

- **🌍 GeoGuessr for Your Personal Photos**: Guess where and when your photos were taken using interactive Leaflet maps with dynamic auto-zoom and month/year timeline selectors.
- **🔀 Unshuffle Mode**: Match photo clusters to geographic markers and arrange your memories into chronological sequence along a timeline.
- **🕹️ Couch Multiplayer (Pass & Play)**: Gather friends around a single TV or tablet. A privacy curtain protects upcoming photos between player turns.
- **⚔️ Asynchronous & Hybrid Challenges**: Share capability URLs (`/play/ch_...`) or instant QR codes with customizable expiration periods. Opponents play at their own pace on their own devices with live opponent updates.
- **📊 Lifetime Player Directory & KPIs**: Track player records, win rates, podium medals, and 4-tier accuracy distributions for Location and Date across player profiles.
- **🎬 Match Replays & Photo Journey**: Relive past matches with full route replays, stage cards, and high-res photo memories.
- **⚡ Sub-Millisecond SQLite Metadata Engine**: Fast, local SQLite indexing with automatic delta and full background syncs from Immich or local folders. Zero lag during matches.
- **🛡️ Anti-Cheat & Privacy-First**: All EXIF, GPS coordinates, and camera metadata are stripped server-side before client delivery.
- **🔐 Granular Role-Based Access Control**: Native Cloudflare Zero Trust and reverse proxy integration with three permission tiers (👑 Creator, 👥 Player, 🎟️ Guest).
- **🌓 Clear & Dark Themes + i18n**: Aesthetic design with automatic dark/light theme switching and bilingual support in English (`en-US`) and Brazilian Portuguese (`pt-BR`).

---

## 📸 Screenshots

|                                      🎮 Setup Lobby & Smart Filters                                       |                                      🎯 Pinpoint Interactive Guessing                                      |
|:---------------------------------------------------------------------------------------------------------:|:----------------------------------------------------------------------------------------------------------:|
|                      [![Setup Lobby](docs/assets/home.webp)](docs/assets/home.webp)                       |       [![Pinpoint Gameplay](docs/assets/gameplay_pinpoint.webp)](docs/assets/gameplay_pinpoint.webp)       |
| *Bento setup grid, cascade filters (album, date range, country, city, people), and live preflight count.* | *High-res photo preview, interactive Leaflet world map with drop pin, date selector, and countdown timer.* |

|                                🗺️ Round Reveal & Distance Vectors                                 |                                  🏆 Winner Podium & Review Deck                                   |
|:-------------------------------------------------------------------------------------------------:|:-------------------------------------------------------------------------------------------------:|
|          [![Round Reveal](docs/assets/round_reveal.webp)](docs/assets/round_reveal.webp)          |       [![Summary Podium](docs/assets/summary_podium.webp)](docs/assets/summary_podium.webp)       |
| *True photo location star, player pins, dashed distance vectors, and itemized scoring breakdown.* | *Winner podium with metallic rank badges (1st, 2nd, 3rd), dynamic performance awards, standings table, and 3-tab review deck.* |

---

## 🎮 Game Modes

### Modes & Targets

- **🎯 Pinpoint Mode**: 1 photo per round. Place a pin on the interactive Leaflet map and/or guess the capture month and year.
- **🔀 Unshuffle Mode**: 3 photos per round. Match photos to lettered map pins and/or arrange them in chronological sequence along a timeline.
- **Target Selection**: Play with **Location only**, **Date only**, or **Location & Date**.

### Play Formats

- **🕹️ Local Match (Pass & Play)**: Gather friends around a single screen. Players take turns passing the device between rounds with an overlay privacy curtain protecting upcoming photos.
- **⚔️ Multiplayer Challenges (Async & Hybrid)**: Click **Prepare Game** to generate an unguessable capability link (e.g. `/play/ch_...`) and QR code with a custom expiration window. Friends join from their own mobile or desktop browsers, see live opponent pin drops as rounds complete, and view the final 3D podium.

### Explore

- **⚔️ Challenges Hub (`/challenges`)**: Browse, join, share, and track active online challenges.
- **📊 Player Statistics & Profiles (`/players`)**: Explore lifetime stats, win rates, medal podiums, 4-tier accuracy distributions for Location & Date, and player match histories.
- **🎬 Match Reviews & Replays (`/replays` & `/game/{match_id}/replay`)**: Review completed games with an outcome hero (winner podium, final standings) and interactive segmented review deck featuring round-by-round replays, full-game journey maps, and photo memories.
- **Reported Assets Dashboard (`/reported`)**: Review reported photo metadata inconsistencies (GPS, date, notes), open direct Immich Web edit links, and resolve reports in real time.

### Select your media pool

Optionally filter photos by album, custom date range, country, city, or tagged people (with Any / All matching). A live preflight indicator verifies that enough diverse, geotagged, and dated photos exist before the match starts.

See [docs/GAMEPLAY.md](docs/GAMEPLAY.md) for the full gameplay walkthrough, [docs/CHALLENGES.md](docs/CHALLENGES.md) for the multiplayer challenge guide, and [docs/SCORING.md](docs/SCORING.md) for mathematical scoring details.

---

## 🐳 Self-Hosting

### Container Image & Tag Reference

The official Docker image is published to GitHub Container Registry (GHCR):

`ghcr.io/rafaelsavi/snapguess`

| Tag                  | Description                                                | Command                                             |
|----------------------|------------------------------------------------------------|-----------------------------------------------------|
| `:latest`            | Latest official stable release (multi-arch: amd64 / arm64) | `docker pull ghcr.io/rafaelsavi/snapguess:latest` |
| `:rc`                | Latest Release Candidate build                             | `docker pull ghcr.io/rafaelsavi/snapguess:rc`     |
| `:v4.3.5` / `:4.3.5` | Specific semantic release version                          | `docker pull ghcr.io/rafaelsavi/snapguess:v4.3.5` |
| `:<sha>`             | Exact commit hash build                                    | `docker pull ghcr.io/rafaelsavi/snapguess:<sha>`  |

### Quick Start

Use the example files:

- [.env.example](.env.example)
- [docker-compose.example.yml](docker-compose.example.yml)
- [Unraid Community Applications XML Template](deploy/unraid/snapguess.xml) *(for Unraid Docker / Community Applications; TrueNAS SCALE 24.10+ users can paste `docker-compose.example.yml` directly into **Apps > Discover Apps > Custom App (YAML)**)*

### Environment Variables

| Variable                         | Required | Default       | Notes                                                                                                                                                                                                            |
|----------------------------------|----------|---------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `PHOTO_PROVIDER`                 | No          | `immich`      | Photo source backend architecture (`immich` for Immich server; `local` for local photo directories)                                                                            |
| `IMMICH_SERVER_URL`              | When immich | —             | Full URL to the Immich API, e.g. `https://photos.example.com/api` (required when `PHOTO_PROVIDER=immich`)                                                                       |
| `IMMICH_LIBRARIES`               | When immich | —             | JSON object mapping display names to API keys, e.g. `{"Family": "key123"}` (required when `PHOTO_PROVIDER=immich`)                                                             |
| `LOCAL_LIBRARIES`               | When local  | —             | JSON object mapping display names to local filesystem directory paths, e.g. `{"Family": "/photos/family"}` (required when `PHOTO_PROVIDER=local`)                               |
| `APP_HOST`                       | No       | `127.0.0.1`   | Set to `0.0.0.0` in Docker so the port is reachable from the host                                                                                                                                                |
| `APP_PORT`                       | No       | `8010`        | Port the app listens on                                                                                                                                                                                          |
| `LANGUAGE`                       | No       | `en-US`       | UI language (`en-US` for English, `pt-BR` for Brazilian Portuguese)                                                                                                                                              |
| `AUTH_MODE`                      | No       | `disabled`    | Access control mode (`disabled` for single-tenant / full host access; `cloudflare` for Zero Trust header enforcement)                                                                                            |
| `CF_CREATOR_EMAILS`              | No       | —             | Comma-separated emails granted Creator role (game creation, filter setup, library inspection, reported asset moderation). Matches verified email strictly when present; username matching applies only to email-less proxies (e.g. Caddy `basicauth`)          |
| `CF_LOCK_PLAYER_NAME`            | No       | `false`       | Strictly enforce verified reverse proxy / Cloudflare Access display names for challenge players (disabling custom nickname inputs). Requires `CF_TEAM_DOMAIN` on `/play/*` Bypass routes                                                                |
| `CF_TEAM_DOMAIN`                 | No       | —             | Cloudflare Access team name or origin (e.g. `myteam` or `https://myteam.cloudflareaccess.com`). **Required** to recognize signed-in players and enforce `CF_LOCK_PLAYER_NAME` on `/play/*` Bypass links; fails closed against generic `X-User-*` / `X-Forwarded-*` headers and requires outbound HTTPS egress to `/cdn-cgi/access/certs` |
| `CF_AUD_TAG`                     | No       | —             | Optional comma-separated Cloudflare Access Application Audience (`aud`) tag(s) verified alongside `CF_TEAM_DOMAIN`                                                                                               |
| `ALLOW_DEV_AUTH`                 | No       | `false`       | Local development only: allow `?dev_email=` / `X-Dev-Email` identity simulation from loopback (`127.0.0.1` / `::1`); keep `false` in production                                                                  |
| `DATA_PATH`                      | No       | `data`        | Directory for SQLite persistence (`metadata.db` and `leaderboard.db`)                                                                                                                                            |
| `PUID`                           | No       | `1000`        | Container user ID used by Docker entrypoint to own `DATA_PATH` and read photo mounts (Unraid template defaults to `99`)                                                                                         |
| `PGID`                           | No       | `1000`        | Container group ID used by Docker entrypoint to own `DATA_PATH` and read photo mounts (Unraid template defaults to `100`)                                                                                       |
| `AUTO_SYNC_ON_STARTUP`           | No       | `true`        | Auto-trigger metadata sync in the background on server startup                                                                                                                                                   |
| `AUTO_DELTA_SYNC_INTERVAL_HOURS` | No       | `6`           | Interval in hours for periodic delta metadata sync (`0` disables)                                                                                                                                                |
| `AUTO_FULL_SYNC_INTERVAL_HOURS`  | No       | `120`         | Interval in hours for periodic full metadata sync & pruning (`0` disables)                                                                                                                                       |
| `SYNC_COOLDOWN_SECONDS`          | No       | `60`          | Cooldown period in seconds between manual sync triggers (`0` disables)                                                                                                                                           |
| `LOG_LEVEL`                      | No       | `INFO`        | Global logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). Optional subsystem overrides: `LOG_LEVEL_SCORING`, `LOG_LEVEL_SYNC`, `LOG_LEVEL_IMMICH`, `LOG_LEVEL_MATCH`, `LOG_LEVEL_API`, `LOG_LEVEL_STORAGE` |
| `COUNTRY_WHITELIST`              | No       | —             | Comma-separated list of allowed countries in filters (case-insensitive)                                                                                                                                          |
| `COUNTRY_BLACKLIST`              | No       | —             | Comma-separated list of excluded countries in filters (case-insensitive)                                                                                                                                         |
| `CITY_WHITELIST`                 | No       | —             | Comma-separated list of allowed cities/regions in filters (case-insensitive)                                                                                                                                     |
| `CITY_BLACKLIST`                 | No       | —             | Comma-separated list of excluded cities/regions in filters (case-insensitive)                                                                                                                                    |
| `PEOPLE_WHITELIST`               | No       | —             | Comma-separated list of allowed people names or IDs in filters (case-insensitive)                                                                                                                                |
| `PEOPLE_BLACKLIST`               | No       | —             | Comma-separated list of excluded people names or IDs in filters (case-insensitive)                                                                                                                               |
| `TAG_WHITELIST`                  | No       | —             | Comma-separated list of allowed asset tag names or IDs in filters (case-insensitive)                                                                                                                             |
| `TAG_BLACKLIST`                  | No       | —             | Comma-separated list of excluded asset tag names or IDs in filters (case-insensitive)                                                                                                                            |
| `EXCLUDE_FLAGGED_ASSETS`         | No       | `true`        | Exclude reported photos with metadata inconsistencies from question pools (default: true)                                                                                                                        |
| `DATE_LOWER_BOUND`               | No       | —             | Inclusive lower date bound (`YYYY-MM-DD`) for photos fetched into quiz rounds                                                                                                                                    |
| `DATE_UPPER_BOUND`               | No       | —             | Inclusive upper date bound (`YYYY-MM-DD`) for photos fetched into quiz rounds                                                                                                                                    |
| `TILE_URL_STREETS`               | No       | OpenStreetMap | Custom map tile URL template for street view (e.g. Mapbox, self-hosted tile server)                                                                                                                               |
| `TILE_ATTRIBUTION_STREETS`       | No       | `&copy; OpenStreetMap` | Custom HTML attribution string for street map tiles                                                                                                                                                       |
| `TILE_URL_SATELLITE`             | No       | Esri World    | Custom map tile URL template for satellite imagery view                                                                                                                                                           |
| `TILE_ATTRIBUTION_SATELLITE`     | No       | `Tiles &copy; Esri...` | Custom HTML attribution string for satellite map tiles                                                                                                                                                   |
| `TILE_URL_HYBRID_BOUNDARIES`     | No       | Esri Boundaries | Custom map tile URL template for hybrid overlay boundaries                                                                                                                                                       |
| `TILE_URL_HYBRID_ROADS`          | No       | Esri Transport | Custom map tile URL template for hybrid overlay roads                                                                                                                                                            |

---

## 🔐 Role-Based Access Control (Zero Trust)

SnapGuess features a zero-trust, role-based access control (RBAC) architecture to separate host administration from player gameplay:

| Role | Lobby View | Challenges Hub | Stats & Directory | Replay Viewer | Library Config & Moderation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **👑 Creator** | Setup Card (full filters) | Create, Manage & Play | Full Access | Full Access | Full Access |
| **👥 Player (User)** | Welcome Card (code input) | Join & Play | Full Access | Full Access | Restricted |
| **🎟️ Guest** | Welcome Card (code input) | Direct Link / Code Play | Restricted | Restricted | Restricted |

- **Local / Single-Player**: Default mode (`AUTH_MODE=disabled`) automatically grants full Creator access with display name `'Host'`.
- **Zero Trust / Production**: Set `AUTH_MODE=cloudflare` to enforce verified identity headers from Cloudflare Access or a reverse proxy. When an email identity is present, `CF_CREATOR_EMAILS` matches verified email strictly (username matching applies only to email-less proxies like Caddy `basicauth`). Unrecognized callers receive the Guest role.
- **Cloudflare `/play/*` Bypass Verification (`CF_TEAM_DOMAIN` & `CF_AUD_TAG`)**: Without `CF_TEAM_DOMAIN`, logged-in users opening public `/play/*` challenge links appear as `Guest` (generic `X-User-*` / `X-Forwarded-*` headers and unverified `CF_Authorization` cookies are ignored). Setting `CF_TEAM_DOMAIN` (and optionally `CF_AUD_TAG`) cryptographically verifies `Cf-Access-Jwt-Assertion` headers and `CF_Authorization` cookies via `/cdn-cgi/access/certs`, fails closed against generic proxy headers, and requires container outbound HTTPS egress to `https://<team>.cloudflareaccess.com/cdn-cgi/access/certs`.
- **Identity Locking**: Set `CF_LOCK_PLAYER_NAME=true` to enforce verified reverse proxy or Cloudflare Access display names in challenge matches (`CF_TEAM_DOMAIN` is required for locked verified names on `/play/*` Bypass routes), preventing nickname collisions or impersonation on leaderboards and in replay archives.

📖 **For complete Cloudflare Access setup, OIDC display name mapping, and reverse proxy configs (Caddy, Nginx, Traefik), see [`docs/AUTH.md`](docs/AUTH.md).**

---

### Immich API Key Permissions

The `IMMICH_LIBRARIES` variable is a JSON object where keys are display names for your libraries and values are Immich API keys (e.g. `{"Family": "apiKey123"}`).

API keys can be generated in Immich under **Account Settings > API Keys**. Following the principle of least privilege, each API key only requires read/view access:

| Permission Scope | Required For                | Endpoints Used                                       | Description                                                                                                                           |
|:-----------------|:----------------------------|:-----------------------------------------------------|:--------------------------------------------------------------------------------------------------------------------------------------|
| `asset.read`     | Asset Metadata & Sync       | `POST /search/metadata`<br>`POST /search/statistics` | Discovers photos, extracts EXIF coordinates/dates, computes library statistics, and validates connection.                             |
| `asset.view`     | Gameplay Image Previews     | `GET /assets/{id}/thumbnail`                         | Streams compressed preview thumbnails during active quiz rounds. *(Original full-resolution files are never accessed or downloaded).* |
| `album.read`     | Album Filtering & Shuffle   | `GET /albums`<br>`POST /search/metadata`             | Fetches album listings and album asset associations for setup filters and Unshuffle mode.                                             |
| `person.read`    | People / Face Filters       | `GET /people`                                        | Discovers recognized people and names for setup filtering (Any / All matching) and whitelist/blacklist rules.                         |
| `tag.read`       | Asset Tag Filters           | `GET /tags`                                          | Retrieves custom asset tags for setup filtering and tag whitelist/blacklist rules.                                                    |
| `user.read`      | Ownership & Sharing Context | `GET /users/me`                                      | Identifies the authenticated account to distinguish personal photos from shared albums and partner assets.                            |

### Local Folder Configuration

When using standalone folder mode (`PHOTO_PROVIDER=local`), configure `LOCAL_LIBRARIES` as a JSON map of library names to filesystem paths:

```bash
PHOTO_PROVIDER=local
LOCAL_LIBRARIES={"Family": "/photos/family", "Travel": "/photos/travel"}
```

- **Standalone & Offline**: Scans directories recursively, extracts EXIF GPS and timestamps, and maps subfolders to hierarchical albums (e.g. `2023 / Summer / Hawaii`).
- **Docker Read-Only Mounts**: In `docker-compose.yml`, mount your photo directories as read-only volumes (e.g. `- /path/to/photos:/photos:ro`).

---

## 🛠️ Development

### Local Setup

1. Install dependencies and browser binaries:

```bash
uv sync --extra dev
uv run playwright install chromium
```

1. Start the dev server:

```bash
uv run python -m src.main
```

### Automated Tests & Quality Gates

```bash
# Run unit and API tests
uv run pytest tests/ -k "not e2e"

# Run Playwright end-to-end browser tests
uv run pytest tests/e2e

# Run linters and type checkers
uv run ruff check .
uv run ruff format --check
uv run mypy src

# Generate documentation screenshots and animated gameplay GIF (100% anonymized synthetic artwork)
uv run python scripts/generate_screenshots.py
```

---

## 📚 Documentation

- [CHANGELOG.md](CHANGELOG.md) — Release history and notable changes
- [docs/AUTH.md](docs/AUTH.md) — Authentication architecture, Cloudflare Zero Trust setup, and reverse proxy guides
- [docs/GAMEPLAY.md](docs/GAMEPLAY.md) — Gameplay rules, setup parameters, and UI walkthrough
- [docs/CHALLENGES.md](docs/CHALLENGES.md) — Multiplayer challenge mode guide, capability tokens, and architecture
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Module design, anti-cheat boundary, and data flow
- [docs/FILTERS.md](docs/FILTERS.md) — Setup filter architecture, cascading multi-selects, and live preflight validation
- [docs/SYNC.md](docs/SYNC.md) — Metadata synchronization engine, SQLite schema, and background worker architecture
- [docs/API.md](docs/API.md) — Full API contract and response schemas
- [docs/SCORING.md](docs/SCORING.md) — Mathematical scoring formulas and decay reference tables
- [docs/AWARDS.md](docs/AWARDS.md) — Guide to performance awards, criteria, and customization instructions
- [docs/RELEASES.md](docs/RELEASES.md) — Release workflow, semantic versioning rules, and CI/CD pipelines
- [docs/TODO.md](docs/TODO.md) — Project roadmap and backlog for planned features and technical tasks

---

<p align="center">
  Released under the <a href="LICENSE">MIT License</a>. Made for the self-hosted community.
</p>
