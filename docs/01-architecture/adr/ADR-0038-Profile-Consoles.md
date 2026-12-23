---
artifact:
  id: ADR-0038
  title: Three profiles, three homepages, three consoles (release 2.7)
  type: ADR
  semantic_type: ADR
  domain: Architecture
  criticality: C2
  confidence: Declared
  version: 1.2
  status: Proposed
  owner: Architecture
  created: 2026-12-06
  updated: 2026-12-23

relations:
  references:
    - ADR-0012
    - ADR-0013
    - ADR-0014
    - ADR-0033
    - ADR-0034
    - ADR-0037
---

# ADR-0038 — Three profiles, three homepages, three consoles (release 2.7)

## Status

Proposed, 2026-12-06, by the owner. Scope and choices decided the same day
(`CADRAGE-2026-12-06-ergonomie-profils-consoles-2-7.md`).

Version 1.1, 2026-12-07: § 7, the channel caps the profile, decided by the owner the same day.

## Context

Everyone lands on the same place. The simplified console (`ADR-0033`) is the
landing page of every signed-in person, and the full console is one click away
behind "Mode avancé". Three kinds of people use the house: someone passing
through, who has no account; someone who lives in it and wants to see how it
goes; and the owner, who looks after it. The owner asked that each one gets a
homepage and a console made for them, and that these are generated from what
the person may do, not written three times.

## Decision

### 1. Three profiles above nobody

`admin` and `user` stay (`ADR-0014`, `ADR-0034`); `advanced` is added between
them. A person is `advanced` when they are in the provider's group
`aistack_advanced` (declared by `advanced_group` in `authentication.yml`,
`aistack_advanced` when the file does not say), or when an administrator gave
them the profile in Settings. The order of resolution is the one of
`ADR-0034`: the individual assignment first (`revoked` denies), then the group
(`aistack_admins` before `aistack_advanced`), then `user`; the fallback local
account stays an administrator.

### 2. One homepage per profile, made of cards

The homepage is a page of cards, one per function the profile may reach. A
person with no session sees the public one: only what needs no sign-in (the
simplified console, the services of the house that are open to everyone, the
help and the legal pages). A signed-in `user` sees the simplified console with
its gauges. An `advanced` and an `admin` see their own, richer, page.

### 3. Three consoles

- **Anonymous and `user`**: the simplified console (`ADR-0033`).
- **`advanced`**: an intermediate console, to read and to diagnose: health,
  security, start-up checks, troubleshooting, backups, the dock's proposals;
  nothing that changes a declaration or acts on a machine.
- **`admin`**: the complete console.

The screens of the local network that are only read today are kept for
`advanced` and above: reading is no longer open to every signed-in person.

### 4. Generated from the rights, not written three times

A declared catalogue of cards says, for each function, the minimum profile and
the exposure it needs. The homepage and the consoles are built from it for the
profile of the person. A test checks that the catalogue agrees with the guard
each route really declares, so that a card is never shown for a screen the
person would be refused, nor a screen left without a card by mistake.

### 5. A right to read for advanced people

A new dependency, `ADVANCED_READ`, asks for a session and a profile of at
least `advanced`; an unsigned person is sent to sign in, a `user` is refused
with the reason in the reader's language. It is a right to read: it carries no
CSRF token, as `SIGNED_IN_ONLY` does not. Actions keep `USER_ACTION` and
`ADMIN_ACTION`; `advanced` does not act.

### 6. The access table

Which profile reaches which function is not written in the code of each page
but in one table, which lists every screen of AIStack and every service of the
house. It replaces the catalogue of cards of § 4.

- **The screens** come from a catalogue in the code (`aistack.access.catalogue`).
  Each has the lowest profile the code allows it to be opened to and the
  audience it ships with. The code fixes that limit: Security can be shown to
  advanced people and administrators, never to the public, whatever is ticked.
- **The services of the house** come from the owner's `cmdb_probe_targets.yml`,
  one entry per target, with an optional `category` (the owner's own word:
  "Supervision", "Téléchargements"…). A service with no category is
  "unclassified". Every service is closed to all but administrators until an
  administrator ticks it.
- **The owner's choices** are kept in `access_owner.yml`, a declaration written
  by the settings page through the governed write (history, copy of the
  previous file, record of who changed what). It holds only the choices; what
  it does not mention keeps the default of the version, so a screen added by a
  new release is never hidden by an old file. The shipped defaults are code and
  are never replaced by a file of the configuration directory.
- **The audience of an entry** is what was ticked, cut down to what its limit
  allows. An administrator reaches everything and has no box to tick; an entry
  the table does not know is closed to everyone else.
- **What a box decides.** For a screen of AIStack, the card disappears and the
  server refuses (B2). For a service of the house, only the card: the service
  stays protected by what protects it already (its tunnel, the reverse proxy,
  its own sign-in), and the settings page says so.
- **Reading only.** The table decides who may see a screen. An action keeps its
  own right (`USER_ACTION`, `ADMIN_ACTION`), whatever the table says of the
  screen that offers it.
- **The guard.** `screen_access(id)` (`aistack.web.access`) is the route
  dependency that asks the table. Someone with no session is sent to sign in,
  unless the table opens the entry to everyone; a profile the table does not
  open it to is refused with the reason in their language. The table is read
  again only when `cmdb_probe_targets.yml` or `access_owner.yml` changes; a file
  that cannot be read falls back on what AIStack ships, and never shuts the
  owner out. It replaces `SIGNED_IN_ONLY` on every screen of the catalogue.

### 7. The channel caps the profile

*Added on 2026-12-07 (version 1.1), decided by the owner.*

Who a person is comes from the identity provider (§ 1); where they come from is the port their request reached
(`ADR-0012` § 3, `aistack.web.exposure`). The two are put together in one place, `current_profile`, which every guard
already asks: the identity gives the profile, the channel can lower it and never raise it.

| Identity | Public address (internet) | Local network, Tailscale or WireGuard |
|---|---|---|
| nobody signed in | anonymous | anonymous |
| `user` | user | user |
| `advanced` | advanced | advanced |
| `admin` | **advanced** | admin |

- **The channel is the port.** A request is "on the local network" when it reached the LAN listener
  (`service_ports.web_lan`, 8186); every other request is "on the public address". No header is read (`proxy_headers`
  stays off), so nothing a client sends changes the channel. Which networks may reach the LAN listener (the local
  network, Tailscale's, the WireGuard tunnel's) is the firewall's rule, the same one that keeps the screens of the
  local network (`LAN_ONLY`) off the internet (`ADR-0012` § 3).
- **Asked at every request**, never kept in the session: an administrator who leaves the local network is an advanced
  person on the next page, and a cookie replayed from outside opens nothing more than an advanced person's.
- **What an administrator does not have on the public address**: every `ADMIN_ACTION`, the full console, the access
  page and the administrators' sections of Settings. What `advanced` reads stays readable. A refusal says why and where
  to go (`auth.forbidden.admin_network`), and *My profile* says it too.
- **The fallback administrator** is already a local-network account (`ADR-0014` § 4): nothing changes for it.
- **Signing in on the local address** needs that address among the callbacks of the AIStack client at the provider
  (`lan_base_url`, `ADR-0013`): the address `instance_config.yml` gives the LAN listener (`lan_hostname`,
  `service_ports.web_lan`).

### 8. What reaches the Internet is the owner's choice, measured from the tunnel

*Added on 2026-12-23 (version 1.2), decided by the owner.*

Which services answer from the Internet is decided in one place and measured in another: the owner says what he wants
on the exposure page; the Cloudflare tunnel of the host says what it does; AIStack sets the two side by side and names
the gaps. It never changes the tunnel itself.

- **The tunnel is the only truth.** A collector on the tunnel's host (`aistack.tunnel_snapshot`, every ten minutes, as
  root since `/etc/cloudflared` is not readable from the container) writes the names the ingress rules carry and what each
  one does (an application, a refusal, another action) — never where a name is sent, the tunnel's identifier or its
  credentials. The first rule that matches answers; the last one, without a name, is the catch-all (404). A snapshot
  older than 30 minutes, cut short or unreadable judges nothing: no gap is reported on a stale answer, and no script is
  offered. The exemption of the collector from the audit of disk writes is recorded in `ADR-0027` § 11.
- **A new container is private by construction.** No rule names it, so the catch-all answers: it is *absent*, not open.
  Nothing has to be done to keep it off the Internet, and nothing the owner has not asked for ever opens it.
- **The owner's wishes** are `exposure_owner.yml` (the configuration directory, written through the governed write:
  a copy of the previous file and a record of who changed what): `internet` (wanted on the Internet), `own_account` (the
  service has a sign-in of its own), `public_by_design` (a site made for everyone, such as a public website) and
  `admin_paths` (paths that must never answer from the Internet). A service is a `service:<slug>` of the catalogue or,
  for a name of the tunnel that no service carries (the home page, a site of another stack), a `host:<name>`.
- **The ceiling is the code's.** A service is wanted on the Internet only if it is asked for **and** protected, by a
  sign-in of its own or by design. A request for a service with neither is refused and said, never kept; the file can
  only ask for less than the code allows. When a service is in both classes, the sign-in of its own is what counts.
- **Names outside the catalogue** are shown and classed like a service, but are *unmanaged* until the owner has classed
  or asked for them: shown, never judged, never touched by the script. Wildcards (`*.example.org`) are listed apart and
  never classed or changed; the bare name of a zone (the home page) is never closed by the script.
- **Four gaps** are named: *exposed* (answers from the Internet and is not wanted there), *not open* (wanted, but refused
  or with no rule), *not allowed* (asked for without protection) and *admin open* (an administration path answers from
  the Internet).
- **The script that makes the tunnel say what is wanted** is generated by the page and downloaded (`exposition-appliquer.sh`),
  then run by the owner on the tunnel's host: simulation by default, the word `EXPOSER` to apply, a dated copy of the
  configuration, `cloudflared tunnel ingress validate`, a restart, an automatic back-out if anything fails, `--annuler`
  and `--verifier` (a probe of every name from the Internet). Closing a name turns its main rule into `http_status:403`
  and keeps the former destination in a comment; reopening restores it. Rules of a path, wildcards and unmanaged names
  are left as they are. AIStack never writes to the host.
- **The page is the administrator's** and so follows § 7: it opens from the local network, Tailscale or WireGuard; on
  the public address an administrator is an advanced person and only reads.
- **The health cockpit carries it.** Each gap is one finding of a domain *Exposition* (weight 25, `OPS-0008`), qualified
  `OPS-0004/deployment-misconfiguration`. With no recent snapshot or an unreadable file, the domain is *not instrumented*
  and says why, never read as healthy.

## Consequences

- A profile that no code knows is treated as `user` by every guard that asks
  for an administrator: adding `advanced` takes no right away.
- `config/authentication.yml` gains an optional key; an installation that does
  not have it keeps working with the default group.
- The simplified console stays the landing page of `user` and of anyone with
  no session; the others land on their own homepage, and a page asked for
  before signing in is always honoured.
- An administrator working through the public address is an advanced person there: to administer, they open
  AIStack by its local address. The fallback administrator signs in at `/login/local` on that address, whatever
  the provider does.

## Implementation state

| Step | State |
|---|---|
| B0 — the `advanced` profile, its group, the right to read and this decision | done — 2026-12-06 |
| B1 — the access table: the catalogue of screens, the services of the house, the owner's choices, the limit fixed by the code, and the test that the catalogue and the routers name the same screens | done — 2026-12-06 |
| B2 — the guard that asks the table, the screens read by the local network kept for `advanced` and above | done — 2026-12-06 |
| B3 — the settings page "Access by profile": ticking, governed write, record of changes | done — 2026-12-06 |
| B4 — the three homepages, made from the table | done — 2026-12-06 |
| B5 — the three consoles: the light one for users, the simplified console enriched with the read-and-diagnose cards for `advanced`, the full one for administrators (kept) | done — 2026-12-06 |
| B6 — the landing by profile, at the root and after signing in; the full console page | done — 2026-12-06 |
| B7 — the manuals and the release notes of 2.7 | done — 2026-12-06 |
| B8 — the channel caps the profile (§ 7): `aistack.access.channel`, `current_profile`, the refusal, the texts of the access page | done — 2026-12-07 |
| X1 — the collector of the tunnel's snapshot on the host (`aistack.tunnel_snapshot`) | done — 2026-12-23 |
| X2 — the exposure model: the measure of a name, the owner's wishes, the ceiling, the gaps | done — 2026-12-23 |
| X3 — the page *Service exposure*, read only | done — 2026-12-23 |
| X4 — choosing: the protection classes, the form, the script of the tunnel | done — 2026-12-23 |
| X4b — the names of the tunnel outside the catalogue, the wildcards | done — 2026-12-23 |
| X5 — the *Exposition* domain of the health cockpit (weight 25, `OPS-0008`) | done — 2026-12-23 |
| B9 — the manuals (fr, en), carrying § 7 and § 8 | done — 2026-12-23 |
| B10 — the README and the release notes of the version that carries § 7 and § 8 | planned |

## Open Points

- Which service of the house is shown to whom is the owner's choice, made on
  the settings page (B3): nothing is opened by default.
- A container found by *Nouveautés* and declared enters the table as
  "unclassified", shown to administrators only; whether the declaration
  also writes its `category` is to be decided with B3.
- Whether the full console page stays open to any signed-in person or becomes
  administrators-only is to be checked against the reverse proxy's bookmarks
  before B6.
- The peer's address is not checked (§ 7): the LAN listener is protected by its port and by the firewall, as the
  screens of the local network are. A second condition (the address of the peer is a private one, Tailscale's or
  WireGuard's) is possible; it would be decided with a review of the firewall.
- Whether `aistack.persiaut-family.fr` is reachable from the internet at all (the tunnel answered 403 for it on
  2026-11-01) is not decided here; § 7 holds either way.
- Left as they are by the owner on 2026-12-23: the remote access of the Freebox (port 15277) and the tab of incoming
  connections, the wildcard `*.persiaut-consulting.eu` and `www`, a large video of Immich over 5G, a leftover rule of
  the tunnel for a name no longer served. None is judged by § 8 until the owner classes the name.
