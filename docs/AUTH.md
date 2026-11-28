# Authentication & Access Control (Zero Trust)

SnapGuess provides a zero-trust, role-based access control (RBAC) architecture designed to secure administrative host controls while delivering a frictionless gameplay experience for players and guests.

---

## 1. Role Hierarchy & Capabilities

The application divides permissions across three distinct roles:

| Role | Lobby View | Challenges Hub | Stats & Directory | Replay Viewer | Game Setup & Libraries | Reported Assets |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **👑 Creator** | Setup Card (full filters) | Create, Manage & Play | Full Access | Full Access | Full Access | Full Access |
| **👥 User** *(Player)* | Welcome Card (code input) | Join & Play | Full Access | Full Access | Restricted | Restricted |
| **🎟️ Guest** | Welcome Card (code input) | Direct Link / Code Play | Restricted | Restricted | Restricted | Restricted |

- **Creator (Host)**: Complete administrative control over game parameters, library configurations, photo moderation, challenge creation, leaderboard directories, and match history.
- **User (Registered Player)**: Access to community leaderboards, historical match replays, player directory profiles, and active challenge lobbies. Cannot modify library sources, generate API tokens, or moderate flagged photos.
- **Guest (Visitor)**: Temporary or unauthenticated player participating via challenge links or room codes. Historical replays (`/replays`), global leaderboards, and directory profiles are hidden to preserve player privacy. However, upon completing an invited challenge match, guests can view their immediate post-match summary, awards, and round-by-round replay for that specific challenge seed via the capability route (`/play/api/{capability_token}/replay`).

---

## 2. Configuration & Modes

Access control is configured via environment variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `AUTH_MODE` | `disabled` | Set to `cloudflare` to enforce Zero Trust identity checks. Set to `disabled` for local single-player / trust-all setups. |
| `CF_CREATOR_EMAILS` | `""` | Comma-separated list of emails (or usernames for email-less proxies like Caddy `basicauth`) granted the **Creator** role. When an email identity is present, matching is strict by email only. All other authenticated visitors receive the **User** role. |
| `CF_LOCK_PLAYER_NAME` | `false` | When `true`, challenge gameplay strictly enforces verified reverse proxy / Cloudflare Access display names, disabling custom player name inputs (`CF_TEAM_DOMAIN` is required for locked names on `/play/*` Bypass routes). |
| `CF_TEAM_DOMAIN` | `""` | Cloudflare Access team name (e.g. `myteam`) or HTTPS origin (`https://myteam.cloudflareaccess.com`). Enables cryptographic RS256 JWKS signature verification via `/cdn-cgi/access/certs` for `Cf-Access-Jwt-Assertion` headers and `CF_Authorization` cookies. Fails closed against generic proxy headers (`X-User-*`, `X-Forwarded-*`) and requires container outbound HTTPS egress to `https://<team>.cloudflareaccess.com/cdn-cgi/access/certs` (returns **Guest** if unreachable). **Required** to authenticate logged-in users on `/play/*` Bypass routes. |
| `CF_AUD_TAG` | `""` | Optional comma-separated Cloudflare Access Application Audience (`aud`) tag(s) verified when `CF_TEAM_DOMAIN` is set. |
| `ALLOW_DEV_AUTH` | `false` | Local development only: permits `?dev_email=` / `X-Dev-Email` identity simulation from loopback (`127.0.0.1` / `::1`). Must remain `false` in production behind local reverse proxies or tunnels. |

### Single-Player / Disabled Mode (`AUTH_MODE=disabled`)

When `AUTH_MODE` is unset or set to `disabled`:

- Every visitor is automatically assigned the **Creator** role.
- The default player display name is set to `'Host'`.
- Suitable for private home networks, desktop testing, or single-user deployments.

### Zero Trust Mode (`AUTH_MODE=cloudflare`)

When `AUTH_MODE=cloudflare`:

- Every incoming request must provide a verified Cloudflare JWT (when `CF_TEAM_DOMAIN` is set) or trusted identity headers from an upstream reverse proxy or Cloudflare Access.
- When an email identity is present, `CF_CREATOR_EMAILS` matches **only by email**; username matching applies only to email-less proxies (such as Caddy `basicauth`). Matched callers receive the **Creator** role.
- All other authenticated visitors automatically receive the **User** role.
- When `CF_TEAM_DOMAIN` is configured, SnapGuess **fails closed** to **Guest** if no valid JWT is presented, signature/claims fail, or `/cdn-cgi/access/certs` is unreachable via outbound HTTPS; generic `X-User-*` / `X-Forwarded-*` headers are never trusted and JWT `name` claims take precedence over header fallbacks.
- If no trusted identity is present, the request defaults to an unauthenticated **Guest**.

### Player Name Auto-Defaulting & Identity Locking

1. **Seamless Defaulting**:
   - When launching challenges or local matches, the player input field automatically defaults to the user's verified identity name (`state.auth.name`) or email prefix.
   - For guests or unauthenticated users, the last used player name is persisted to browser storage (`snapguess_last_player_name`) and restored on return.
2. **Whitespace Normalization**:
   - Player names are automatically sanitized across frontend and backend, stripping leading/trailing whitespace and collapsing multiple inner spaces (e.g. `"  Alice   Smith  "` → `"Alice Smith"`).
3. **Strict Identity Enforcement (`CF_LOCK_PLAYER_NAME=true`)**:
   - When enabled, the challenge landing screen displays a `Verified Account` badge and sets the name input to `readonly`.
   - On the backend, `POST /play/api/{token}/start` strictly overrides any submitted body name with the verified identity context to guarantee authentic standings in leaderboards and match history.


---

## 3. Identity & Display Name Resolution

SnapGuess determines the active player's display name and email address using a prioritized resolution waterfall:

```mermaid
flowchart TD
    Req(["Incoming HTTP Request"]) --> HasDomain{"CF_TEAM_DOMAIN configured?"}

    HasDomain -- "Yes" --> VerifyJWT["Verify Cf-Access-Jwt-Assertion or CF_Authorization via JWKS"]
    VerifyJWT --> ValidJWT{"Signature & claims valid?"}
    ValidJWT -- "No / Certs Unreachable" --> CheckDev
    ValidJWT -- "Yes" --> UseJWTIdentity["Use JWT email & JWT name (fallback on /api/*: Cf-Access-*-Name)"]
    UseJWTIdentity --> CheckDev

    HasDomain -- "No" --> RouteType{"Route path /play/*?"}
    RouteType -- "Yes (Public Bypass)" --> EdgeOnly["Read only Cf-Access-Authenticated-User-Email + Cf-Access-*-Name (ignore cookies & X-User-*/X-Forwarded-*)"]
    RouteType -- "No (/api/* Protected)" --> ProxyHeaders["Read Proxy Email & Name headers + Cf-Access-Jwt-Assertion header (ignore cookies)"]
    EdgeOnly --> CheckDev
    ProxyHeaders --> CheckDev

    CheckDev{"Still missing field AND ALLOW_DEV_AUTH=true AND loopback?"}
    CheckDev -- "Yes" --> FillDev["Fill missing email/name from X-Dev-* or ?dev_*"]
    CheckDev -- "No" --> AnyId{"Email or name resolved?"}
    FillDev --> AnyId

    AnyId -- "No" --> Guest(["Assign Role: Guest"])
    AnyId -- "Yes" --> FinalName["Derive display name (fallback: capitalized email prefix)"]
    FinalName --> RoleMatch{"Email in CF_CREATOR_EMAILS (or username if no email)?"}
    RoleMatch -- "Yes" --> Creator(["Assign Role: Creator"])
    RoleMatch -- "No" --> User(["Assign Role: User"])
```

### Claim & Header Priority Rules

1. **With `CF_TEAM_DOMAIN` Configured (Recommended Fail-Closed Mode)**:
   - Reads `Cf-Access-Jwt-Assertion` header first, otherwise `CF_Authorization` cookie, and cryptographically verifies RS256 signatures against `https://<team>.cloudflareaccess.com/cdn-cgi/access/certs` (along with `iss`, `exp`, `nbf`, and optional `CF_AUD_TAG`).
   - JWT `name` claims (`name`, `preferred_username`, `user_name`, `nickname`, `display_name`, nested `oidc_fields` / `identity` / `custom` / `custom_claims` / `user_identity`, or `given_name` + `family_name`) take priority.
   - If a verified JWT has no `name` claim on non-`/play/*` routes, only strict Cloudflare headers (`Cf-Access-Authenticated-User-Name`, `Cf-Access-User-Name`) are checked as a fallback.
   - Generic reverse-proxy headers (`X-User-*`, `X-Auth-*`, `X-Forwarded-*`, `Remote-User`) are **ignored** on all routes. Missing/invalid JWTs or unreachable certs fail closed to **Guest**.
2. **Without `CF_TEAM_DOMAIN`**:
   - **Public `/play/*` Bypass Routes**: Ignores `CF_Authorization` cookies, unverified JWTs, and all generic `X-User-*` / `X-Forwarded-*` headers; honors only `Cf-Access-Authenticated-User-Email` paired with `Cf-Access-Authenticated-User-Name` or `Cf-Access-User-Name`. Logged-in users visiting Bypass links without `CF_TEAM_DOMAIN` appear as **Guest**.
   - **Protected `/api/*` Routes**: Reads reverse-proxy email headers (`Cf-Access-Authenticated-User-Email`, `X-Auth-Email`, `X-User-Email`, `X-Forwarded-Email`) and name headers (`Cf-Access-Authenticated-User-Name`, `Cf-Access-User-Name`, `X-User-Name`, `X-Auth-Name`, `X-Forwarded-User-Name`, `X-Forwarded-User`, `Remote-User`), then fills missing fields from an unverified `Cf-Access-Jwt-Assertion` header (never from cookies).
3. **Optional Loopback Dev Override (`ALLOW_DEV_AUTH=true`)**:
   - Only when `ALLOW_DEV_AUTH=true` AND the client IP is loopback (`127.0.0.1`, `localhost`, `::1`), fills any still-missing email/name from `X-Dev-Email` / `?dev_email=` and `X-Dev-Name` / `?dev_name=`.
4. **Display Name & Role Assignment**:
   - If no explicit display name is resolved, formats the local part before `@` in the email (e.g. `player.one@example.com` -> `Player.one`).
   - When an email identity is present, `CF_CREATOR_EMAILS` matches **strictly by lowercase email**; display-name/username allowlist matching is evaluated only when no email is present.

---

## 4. Reverse Proxy Integration

When running behind Caddy, Nginx, or Traefik, your reverse proxy can pass client identities straight to SnapGuess.

### Caddyfile Examples

#### Scenario A: Pass-Through Cloudflare Access Headers

If Cloudflare Access terminates at your domain before hitting Caddy:

```caddy
quiz.example.com {
    reverse_proxy 127.0.0.1:8010
}
```

*Note: Caddy automatically preserves incoming Cloudflare headers (`Cf-Access-Jwt-Assertion`, `Cf-Access-Authenticated-User-Email`).*

#### Scenario B: Map Authenticated User Emails to Display Names

If your proxy performs upstream authentication (e.g., Authelia, Authentik, or Cloudflare Access) and you want to pass sanitized, custom display names:

```caddy
(common_headers) {
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains"
        X-Frame-Options "DENY"
        X-Content-Type-Options "nosniff"
        Referrer-Policy "strict-origin-when-cross-origin"
    }
}

quiz.example.com {
    import common_headers

    # Map verified email to friendly display name
    map {header.Cf-Access-Authenticated-User-Email} {upstream_player_name} {
        "admin@example.com"    "Admin Host"
        "player1@example.com"  "Player One"
        default                ""
    }

    reverse_proxy 127.0.0.1:8010 {
        # When CF_TEAM_DOMAIN is configured, use Cf-Access-User-Name so generic X-User-* headers remain ignored
        header_up Cf-Access-User-Name {upstream_player_name}
        header_up X-User-Name {upstream_player_name}
    }
}
```

#### Scenario C: Caddy Basic Authentication

```caddy
quiz.example.com {
    basicauth {
        admin $2a$14$Zkx19XLiW6KbTJuQmnj8OupKyN...
        alice $2a$14$K9x23MLjW7PcYKoRmnj8OupKyN...
    }

    reverse_proxy 127.0.0.1:8010 {
        header_up X-User-Name {http.auth.user.id}
    }
}
```

### Nginx Example

```nginx
server {
    listen 443 ssl http2;
    server_name quiz.example.com;

    location / {
        proxy_pass http://127.0.0.1:8010;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Forward Cloudflare or forward-auth headers
        proxy_set_header Cf-Access-Jwt-Assertion $http_cf_access_jwt_assertion;
        proxy_set_header Cf-Access-Authenticated-User-Email $http_cf_access_authenticated_user_email;
        proxy_set_header X-User-Name $remote_user;
    }
}
```

---

## 5. Cloudflare Zero Trust Setup Guide

To pass the real user name from your identity provider (Google, Microsoft, GitHub, Okta) through Cloudflare Access:

1. Open the **Cloudflare Zero Trust Dashboard**.
2. Navigate to **Settings** > **Authentication** > **Login methods**.
3. Edit your Identity Provider (e.g. Google Workspace, OIDC, Azure AD).
4. Under **OIDC Claims** or **SAML Attribute Statements**, ensure the following attributes are requested and mapped:
   - `name` (Full Name)
   - `given_name` (First Name)
   - `family_name` (Last Name)
   - `email` (Email Address)
5. Under your Access Application (**Applications** > your SnapGuess app), ensure the identity provider policy is attached.
6. Cloudflare will include these attributes in the `Cf-Access-Jwt-Assertion` token payload (either at root or inside `oidc_fields`). SnapGuess will automatically parse and display the full player name on screen.

---

## 6. Local Development & Testing

When developing locally with `AUTH_MODE=cloudflare` and `ALLOW_DEV_AUTH=true` (never enable `ALLOW_DEV_AUTH` in production behind local reverse proxies or tunnels), you can simulate any user identity directly from your browser without configuring an external reverse proxy:

1. **URL Query Parameters** (Requires `ALLOW_DEV_AUTH=true` AND loopback connection `127.0.0.1` or `localhost`):
   - `http://localhost:8010/?dev_email=creator@example.com&dev_name=Test+Creator`
   - `http://localhost:8010/?dev_email=player@example.com&dev_name=Player+One`
2. **HTTP Headers** (via curl or API client):

   ```bash
   curl -H "X-Dev-Email: user1@example.com" -H "X-Dev-Name: Alice" http://localhost:8010/api/auth/me
   ```
