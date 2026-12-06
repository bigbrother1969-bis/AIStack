---
artifact:
  id: ADR-0038
  title: Three profiles, three homepages, three consoles (release 2.7)
  type: ADR
  semantic_type: ADR
  domain: Architecture
  criticality: C2
  confidence: Declared
  version: 1.0
  status: Proposed
  owner: Architecture
  created: 2026-12-06
  updated: 2026-12-06

relations:
  references:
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

## Consequences

- A profile that no code knows is treated as `user` by every guard that asks
  for an administrator: adding `advanced` takes no right away.
- `config/authentication.yml` gains an optional key; an installation that does
  not have it keeps working with the default group.
- The simplified console stays the landing page of `user` and of anyone with
  no session; the others land on their own homepage, and a page asked for
  before signing in is always honoured.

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

## Open Points

- Which service of the house is shown to whom is the owner's choice, made on
  the settings page (B3): nothing is opened by default.
- A container found by *Nouveautés* and declared enters the table as
  "unclassified", shown to administrators only; whether the declaration
  also writes its `category` is to be decided with B3.
- Whether the full console page stays open to any signed-in person or becomes
  administrators-only is to be checked against the reverse proxy's bookmarks
  before B6.
