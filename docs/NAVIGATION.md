# SnapGuess — Navigation & Flow Reference

A 3-layer reference of every screen, route, history transition (`push` vs `replace`), role permission, and edge case in SnapGuess.

---

## Layer 1 — Screen, Route & Role Inventory

All client routes are defined in [router.js](../static/js/modules/router.js#L10-L116) and dispatched by `handleRoute()` in [app.js](../static/js/app.js#L188-L316).

| Route | `RouteType` | Tier | Min Role | DOM Card | Header Navbar | Back Button & Cold-Start Fallback |
|---|---|---|---|---|---|---|
| `/` | `LOBBY` | Top-Level Hub | `guest` | `#setup-card` + `#leaderboard-card` (Creator) / `#home-card` (User & Guest) | Visible (Home only for Guest; all 4 tabs for User/Creator) | None |
| `/challenges` | `CHALLENGES` | Top-Level Hub | `user` | `#challenges-page-card` | Visible (`#challenges-nav-btn` active) | None |
| `/replays` | `REPLAYS` | Top-Level Hub | `user` | `#replays-page-card` | Visible (`#replays-nav-btn` active) | None |
| `/players` | `PLAYERS` | Top-Level Hub | `user` | `#stats-page-card` (directory view) | Visible (`#stats-nav-btn` active) | Hidden (`#profile-back-to-hub-btn.hidden`) |
| `/reported` | `REPORTED` | Top-Level Admin | `creator` | `#reported-page-card` | Visible (no active tab; URL-only) | None |
| `/players/:name` | `PLAYER_PROFILE` | Detail Sub-Page | `user` | `#stats-page-card` (profile view) | Visible (`#stats-nav-btn` active) | `#profile-back-to-hub-btn` → fallback `/players` |
| `/game/:id/replay` | `GAME_REPLAY` | Detail Sub-Page | `user` | `#summary-card` (`replay` mode) | Visible (`#replays-nav-btn` active) | `#replay-back-btn` → fallback `/replays` |
| `/game/:id` | `GAME_ACTIVE` | Linear Gameplay | `guest` | `#game-card` (guessing / reveal) | **Hidden** (`html.game-mode-active`) | None (Exit / Restart buttons + `popstate` guard) |
| `/game/:id/summary` | `GAME_SUMMARY` | Match Results | `guest` | `#summary-card` (`summary` mode) | Visible | `#summary-back-btn` → fallback `/` |
| `/play/:token` | `CHALLENGE` | Linear Gameplay | `guest` | `#challenge-card` (landing / intermission / error) & `#game-card` (play / reveal) | Visible on landing & intermission; **Hidden** on `#game-card` | None (Exit button during play; Back Home on error) |
| `/play/:token/summary` | `CHALLENGE_SUMMARY` | Match Results | `guest` | `#summary-card` (`summary` mode, challenge) | Visible | `#summary-back-btn` → fallback `/challenges` (User/Creator) or `/` (Guest) |
| `/*` (unmatched) | `UNKNOWN` | Error Fallback | `guest` | `#game-ended-card` | Visible | `#game-ended-lobby-btn` ("Return to Home") → `/` |

**Query-param synchronization (does not push history):**
- `/players?search=…&sort=…` updates URL via `navigate(newPath, { replace: true, silent: true, force: true })` ([stats.js](../static/js/modules/screens/stats.js)).
- `/replays?player=…&search=…&mode=…&type=…&sort=…` updates URL via `navigate(newPath, { replace: true, silent: true, force: true })` ([replay.js](../static/js/modules/screens/replay.js)).
- Clicking the top navbar tabs (`#stats-nav-btn`, `#replays-nav-btn`) navigates to `/players` or `/replays` without query params, resetting filters while keeping `appIndex` intact.
- All `[data-action="back"]` buttons (`#replay-back-btn`, `#replay-error-back-btn`, `#summary-back-btn`, `#profile-back-to-hub-btn`, `#profile-back-btn`) share the single global delegated handler in [app.js](../static/js/app.js#L788-L796), playing tap audio and calling `navigateBack(fallback)`.

---

## Layer 2 — Focused Per-Journey Flow Diagrams

### Diagram 1 — App Sitemap, Hubs & Drill-Downs

```mermaid
flowchart TD
    subgraph Hubs["Top-Level Hubs (No Back Button)"]
        Home["/ Lobby - Setup (Creator) or Home (User/Guest)"]
        Challenges["/challenges Challenges Hub (User+)"]
        Replays["/replays Match Replays Catalog (User+)"]
        Players["/players Player Directory (User+)"]
        Reported["/reported Moderation Dashboard (Creator, URL-only)"]
    end

    subgraph Details["Detail Sub-Pages (Contextual Back Button)"]
        Profile["/players/:name Player Profile (User+)"]
        ReplayView["/game/:id/replay Match Replay (User+)"]
        ChalSummary["/play/:token/summary Challenge Results (Guest+)"]
    end

    Home -->|"Quick link / Navbar"| Challenges
    Home -->|"Quick link / Navbar"| Replays
    Home -->|"Quick link / Navbar"| Players
    Home -->|"Leaderboard player click (push)"| Profile
    Home -->|"Leaderboard match click (push)"| ReplayView

    Challenges -->|"Results button (push)"| ChalSummary
    Challenges -->|"Recreate (push)"| Home

    Replays -->|"Watch Replay (push)"| ReplayView
    Players -->|"Player card (push)"| Profile

    Profile -->|"Recent match replay (push)"| ReplayView
    Profile -->|"View all replays (push)"| Replays
    ReplayView -->|"Standings player link (push, User+)"| Profile
    ReplayView -->|"Recreate (push)"| Home
    ChalSummary -->|"Standings player link (push, User+)"| Profile
    ChalSummary -->|"Recreate concluded (push, Creator)"| Home

    Profile -.->|"Back: history.back() or /players"| Players
    ReplayView -.->|"Back: history.back() or /replays"| Replays
    ChalSummary -.->|"Back: history.back() or /challenges (User+) or / (Guest)"| Challenges
```

---

### Diagram 2 — Local Match Lifecycle (`push` vs `replace`)

```mermaid
flowchart LR
    Lobby["/ Game Setup (appIndex 0)"]
    Active["/game/:id Active Round and Reveal"]
    Summary["/game/:id/summary Game Results"]
    Ended["#game-ended-card Match in Progress or Not Found"]

    Lobby -->|"Start Match (push -> appIndex 1)"| Active
    Active -->|"Mid-game Restart + confirm (replace -> appIndex 1)"| Active
    Active -->|"Finish final round (replace -> appIndex 1)"| Summary
    Active -->|"Mid-game Exit + confirm (replace -> appIndex 1)"| Lobby
    Active -->|"Browser Back + confirm (pop -> appIndex 0)"| Lobby

    Summary -->|"Play Again (replace -> appIndex 1)"| Active
    Summary -->|"Recreate Game (push -> / + modal)"| Lobby
    Summary -->|"Back button or Browser Back (history.back -> appIndex 0)"| Lobby

    Active -.->|"Open /game/:id in new tab while active"| Ended
    Active -.->|"Visit /game/:id after finish (replace)"| Summary
    Ended -->|"Return to Home (push)"| Lobby
```

---

### Diagram 3 — Challenge Lifecycle (Creator, User & Guest)

```mermaid
flowchart TD
    subgraph Entry["Entry Points"]
        FromHub["/challenges Play button (push)"]
        FromHome["/ Home code input (push)"]
        FromModal["Prepare Modal Play Now (SPA push -> appIndex 1)"]
        ColdLink["Shared link /play/:token (Cold start -> appIndex 0)"]
        ColdSum["Shared link /play/:token/summary (Cold start -> appIndex 0)"]
    end

    subgraph PlayRoute["Single URL: /play/:token (Multi-Screen)"]
        Landing["Landing Screen (Join / Resume / Expired)"]
        Playing["Active Rounds & Live Social Reveal (navbar hidden)"]
        Invite["Invite Friends Intermission (navbar visible)"]
        ChalErr["Error Screen (Expired / Invalid)"]
    end

    Summary["/play/:token/summary Grand Reveal Results"]
    BackHub["/challenges (User/Creator)"]
    BackHome["/ Home (Guest or from Home)"]

    FromHub --> Landing
    FromHome --> Landing
    FromModal --> Landing
    ColdLink --> Landing

    Landing -->|"Start / Resume"| Playing
    Landing -->|"Expired -> See Results (replace)"| Summary
    Landing -->|"404 / Invalid"| ChalErr
    ChalErr -->|"Back to Home (push)"| BackHome

    Playing -->|"Exit + confirm (replace)"| BackHome
    Playing -->|"Final round (active challenge)"| Invite
    Playing -->|"Final round (concluded) or 409 (replace)"| Summary
    Invite -->|"See Results (replace)"| Summary
    ColdSum --> Summary

    Summary -.->|"Back when appIndex > 0 (history.back)"| Entry
    Summary -.->|"Back when appIndex == 0 (User/Creator)"| BackHub
    Summary -.->|"Back when appIndex == 0 (Guest)"| BackHome
```

---

## Layer 3 — Edge-Case, Reload & Back-Navigation Matrix

| Scenario | Route & Role | Behavior |
|---|---|---|
| **Finish local game → click `← Back`** | `/game/:id/summary` (Creator) | `reveal.js` replaces `/game/:id` with `/game/:id/summary`; single Back click returns to `/`. |
| **Mid-game Restart → finish → click `← Back`** | `/game/:id/summary` (Creator) | `restartSameGame()` replaces `/game/:oldId`; single Back click returns to `/`. |
| **Play Again → finish → click `← Back`** | `/game/:id/summary` (Creator) | `restartSameGame()` replaces old summary; single Back click returns to `/`. |
| **Abandon local game via Exit → press Browser Back** | `/` (Creator) | `handleAbandonGame` calls `returnToSetup({ replace: true })` so abandoned `/game/:id` is removed from history. |
| **Press Browser Back mid-game → Cancel or Confirm** | `/game/:id` or `/play/:token` | `popstate` guard restores exact `_trackedAppIndex` via `window.history.go(delta)` while prompting; **Cancel** preserves current URL & `appIndex`, **Confirm** completes the pop cleanly via `window.history.go(-delta)` without duplicating entries. |
| **Reload page mid-round or mid-reveal (local)** | `/game/:id` (Creator) | Restores session from `sessionStorage` (pass overlay re-prompts, reveal restores without skipping round, timer resumes from remaining time). |
| **Open active local `/game/:id` in a second tab** | `/game/:id` (Any) | No `sessionStorage` in new tab → shows `#game-ended-card` ("Match in Progress") without spoiling or breaking original tab. |
| **Reload page on `/game/:id/summary` or `/play/:token/summary`** | Summary (Any) | Re-fetches summary/replay from backend and restores full review deck. |
| **Creator creates challenge → clicks "Play Now" → finishes → clicks `← Back`** | Prepare Modal → `/play/:token` | Same-origin SPA `navigate()` closes modal and pushes `/play/:token` (`appIndex: 1`), preserving return-to-Setup back context. |
| **Guest cold-start on `/play/:token/summary` → click `← Back`** | `/play/:token/summary` (Guest) | `data-fallback="/"` → navigates cleanly to `#home-card` with no error toast. |
| **User/Creator cold-start on `/play/:token/summary` → click `← Back`** | `/play/:token/summary` (User+) | `data-fallback="/challenges"` → navigates cleanly to Challenges Hub. |
| **Guest views `/play/:token/summary` podium & standings** | `/play/:token/summary` (Guest) | Player names render as plain text instead of `/players/:name` links (`User+`-only). |
| **New `User` (0 matches) opens `/replays` or `/players`** | `/replays`, `/players` (User) | Empty state hides host-only "Play a Match" / "Start a Game" button and spotlights "Browse Challenges" as the primary CTA. |
| **Share Results on local match (`/game/:id/replay`)** | `/game/:id/summary` | Copies `/game/:id/replay` for Creators and participating `User`s; non-participating `User`s receive 404 by privacy design ([routes.py](../src/api/routes.py#L369-L377)). |
| **Direct URL to restricted route (e.g. Guest → `/players`, User → `/reported`)** | Any guarded route | `handleRoute()` shows access-restricted toast and `navigate("/", { replace: true })`. |
| **404 / Unknown path** | `/does/not/exist` | Renders `#game-ended-card` ("Not Found") with "Return to Home" button. |
