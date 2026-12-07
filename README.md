---
artifact:
  id: README-AISTACK
  owner: Foundation
  status: Draft
  title: AIStack Main README
  type: Entry Point Documentation
  semantic_type: Knowledge Artifact
  domain: Foundation
  criticality: C2
  confidence: Declared
  version: 26
  created: 2026-07-04
  updated: 2026-12-07
---

# AIStack

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE.txt)

**AIStack** is an open-source **Infrastructure Knowledge Platform (IKP)** designed to transform digital infrastructures into governed, explainable, portable, and sustainable knowledge.

*IKP is the category this project presents itself in. What AIStack **is** is
defined once, in `FDN-0002` § *AIStack*: a semantic system for building,
governing and exploiting the Governed Heritage of Digital Ecosystems. The
architecture it is built toward is named a Knowledge Operating System —
`ARCH-0010`.*

AIStack does not aim to build the most powerful infrastructure.

**Its ambition is to build the best understood and most sustainable one.**

**New in 2.8 — the restart watch brings back the containers that a start or an `apt` left stopped,
where it used to restart only the ones that came up stuck: see [What is new in 2.8](#what-is-new-in-28)
below.** Since 2.7: every person opening a page of their own, and the administrator deciding what each
profile may open, in [What was new in 2.7](#what-was-new-in-27). Since 2.6: AIStack acting, for the first
time, on a failed systemd unit the start-up checks found, in [What was new in 2.6](#what-was-new-in-26).
Since 2.5: AIStack watching its own
console, judging its own AI answers, and the start-up checks open to everyone, in
[What was new in 2.5](#what-was-new-in-25). Since 2.4: profiles, the Linux services found
outside Docker, and the simplified console's AI button answering for real, in
[What was new in 2.4](#what-was-new-in-24). Since 2.3: the start-up checks. Since
2.2: the read-only Cybersecurity Manager, the AI policy and the footprint, in
[What was new in 2.2](#what-was-new-in-22). Since 2.1: why AIStack brings its own
principles back, and how, in
[Governed Heritage Engineering in AIStack 2.1](docs/04-handbook/GHE-IN-AISTACK.md).

---

## What is new in 2.8

AIStack 2.8 teaches the restart watch two more cases. Until now it restarted only containers that
came up *running but stuck*; a container that stayed *stopped* — after an upgrade of the GPU driver,
on 2026-12-07 — was left to nobody.

- **A container left stopped is started again after a start.** Stopped though its restart policy
  (`always`, `unless-stopped`) says it should run, and down when Docker came up or within five minutes
  after the watch began: it is restarted like the stuck ones, in the order its dependencies need, in
  the same window and with the same limits. One started on demand (`restart: "no"`) is never touched.
  `ADR-0025` § 7.
- **And after an `apt`.** An `apt` that installed, upgraded or removed packages reopens the watch's
  30-minute window; the containers it stopped are restarted the same way. The watch reads the apt runs
  from the host collector's records, so the machine must be traced in `hosts.yml` under its own name.
  `ADR-0025` § 8.
- **Scope, for now.** A container you stopped by hand while it is `unless-stopped` is started again
  too: keep it stopped with `docker update --restart=no <name>` or `never`. The five minutes allowed
  after an `apt` are a margin not yet measured on a real run.

*Everything that changed, version by version, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

## What was new in 2.7

AIStack 2.7 gave each person a page of their own. Someone who was not signed in saw a homepage of
cards and nothing about the machine; a user, the light console; an advanced person, the same enriched
with the health banner and the diagnostic cards; an administrator, the full console — and the
administrator decided, on one page, what each profile may open.

- **The root leads everyone to their page.** `/`, and the page you land on after signing in, follow
  the profile. Not signed in: the homepage `/home`, made of cards only — the AIStack screens and the
  home's services opened to everyone. A user or an advanced person: the light console `/simple`. An
  administrator: the full console `/console.html`, which no one else opens. A page asked for before
  signing in is still honoured. `ADR-0038`.
- **A new page, "Accès par profil" (`/access/`), for the administrator.** It lists every AIStack
  screen and every service of the home, read from the declarations AIStack already has, with one box
  per profile; the homepages and the consoles are built from it. An unticked AIStack screen
  disappears from the cards and is refused by the server, within what the code allows; an unticked
  home service only loses its card. The choice is kept in `access_owner.yml`, with its history, a
  `.avant-` copy at each change and a journal.
- **A fourth profile, "Avancé".** Members of the provider's `aistack_advanced` group, or an account
  the administrator gave this profile to, read and diagnose: the light console enriched with the
  health banner, read only, and the diagnostic cards. They act on nothing.
- **The same left column, and the disks, on every console.** The logo, the notices, the link to the
  GHE method, the session, the language and Settings are drawn once and shared by the full console,
  the light console and the homepages; each console shows the occupation of the data disks.
- **Also in 2.7.0, told here since 2.8.** A data disk crossing a level is told to Gotify at once; every
  data disk has a gauge on the consoles and the health page; a start-up check reads the download
  folders; and the light console lets you set a finding aside (1, 7 or 30 days, "it is done", "it is
  wanted"). See the capabilities below and the release notes.
- **Scope, for now.** A home service is only a card: unticking it removes the card, it does not close
  the service, which keeps its own access. `access_owner.yml` edited by hand is not validated against
  the declarations; the page is the supported way.

*Everything that changed, version by version, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

## What was new in 2.6

AIStack 2.6 took the first step of its directive axis: for one closed action, on one explicit
click, it became allowed to act on something it had found broken — not merely explain it.

- **AIStack can restart a systemd unit it has itself found failed.** On `/boot-check/`, a failed
  unit now carries its own "Appliquer" button, next to the existing "Demander à l'IA" one, visible
  to an admin only. One click asks a new, separate root-level component —
  `aistack-boot-actions`, with no privilege beyond this one catalogue action — to restart that
  one unit. It always re-checks `systemctl --failed` itself, both before acting (refusing if the
  unit is no longer actually failed) and after (reporting an error if it still is), rather than
  trusting what the web container last saw. The outcome — done, refused, error, or no answer
  within 10 seconds — is shown in the page and journaled into the same history `/boot-check/`
  already keeps for that control. `ADR-0036`.
- **The web container still cannot touch the host.** `aistack-boot-facts` (read-only) and
  `aistack-boot-actions` (this release's write path) stay two separate root components for the
  same reason: AIStack's own container runs with zero host privileges, by design, and nothing
  about this chantier changes that. The container only ever writes a request file and reads a
  result file; a host-side `systemd` path unit does the actual restart.
- **Scope, for now: this host, this one action.** The MSI is the only host wired with
  `aistack-boot-actions` in this release; the Raspberry companion host is not yet, and the
  catalogue holds exactly one action. Both are open decisions for a later chantier, not technical
  limits of the design.

*Everything that changed, version by version, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

## What was new in 2.5

AIStack 2.5 started watching itself: it noticed when its own console stopped rendering, and it
judged — and improved on — the relevance of the AI answers it already gave elsewhere. It also
opened the start-up checks to everyone, not only the local network, and gave an admin more of
Settings without reaching for Pocket ID.

- **AIStack notices when its own console stops rendering.** An exception inside the two renders
  a person depends on to see anything at all used to be swallowed or merely logged — exactly
  what let a production console sit frozen on a stale version for over 19 hours, unnoticed, until
  this release. The vigil now records every pass of each render on its own, independently of
  whether it has ever actually produced a page; a new "Auto-surveillance" tile says so, with the
  same per-anomaly "Demander à l'IA" button as the start-up checks.
- **AIStack judges its own AI answers.** A 4th AI Runtime operation, `evaluate`, reads the three
  answers already given for a finding and judges whether they are pertinent — relevant / needs
  review / off-topic, plus a short detail — never answering the finding itself. The vigil runs it
  every pass and automatically asks again, with a different prompt, for an answer judged not
  relevant, capped at two rounds. The aggregated rate joins "Qualité d'AIStack" on
  `/boot-check/`.
- **The start-up checks, open to anyone signed in — with an AI button.** `/boot-check/` moves
  from LAN-only to public, signed-in-only; an admin additionally gets a "Demander à l'IA" button
  on each control in anomaly, the same pipeline CN4's simplified console and `/security` already
  use.
- **The local emergency admin, managed from Settings.** A new panel lets an admin change the
  local emergency-admin password without touching a file or restarting anything, and links
  directly to Pocket ID's own admin screen.
- **One pill, not one per host, for the start-up checks.** The health banner's indicator is now a
  single merged pill across every host, naming whichever one carries the worst level — each
  host's own detail stays the tooltip.
- **The simplified console opens by default for everyone, admins included.** "Mode avancé" stays
  one click away; a page requested directly is still honoured for every profile, as before.
- **An AI button that can now name the specific fact it found.** Verifying this release's own
  "Ask the AI" answers before publishing surfaced a gap: those prompts read a finding's short
  summary but never the specific fact behind it (which domain, which container). Fixed for the
  start-up checks, the auto-surveillance tile, and the simplified console.

Version 2.4.1 was a patch release: the Sauvegardes button now answers for the worst anomaly
among all the start-up checks, the same ones the gauge above it reads — it used to answer
only when one specific control was itself in anomaly. Version 2.4.2 was a further patch: the
button now shows a hand cursor on hover, like anything else you can click.

---

## What was new in 2.4

AIStack 2.4 answered who may do what, gave a plain console to someone who is not an
administrator, and found what runs on a host outside Docker.

- **Profiles.** An admin assigns or revokes the admin or user role for any sign-in account you
  already have, even before its first connection, from Settings; a revocation closes a session
  already open. `ADR-0034`.
- **Linux services, outside Docker.** The scan that already finds your Docker hosts also asks
  each one about MariaDB/MySQL, PostgreSQL, Apache and PHP, keeps its own catalog, and notices a
  failed unit, one installed but not running, or one running unconfigured. `ADR-0035`.
- **The simplified console answers for real.** Its "Ask the AI" button asks the same AI Runtime
  used elsewhere for a plain-language explanation and a suggestion — never an action taken on
  its own. `ADR-0033`.

---

## What was new in 2.3

AIStack 2.3 answers the question asked after every restart or power cut: *is
everything back, and is anything about to fail?* It reads the facts of the host, the code
judges them against a declaration you own, and the AI only explains. Version 2.3.1 is a patch
release of the same checks: what comes back, what happened just before an anomaly, explanations
that rest on cleaned lines of the logs, the quality of the AI engine itself, and the wear of an
SSD.

- **Start-up checks.** The health strip says *Start: all well for 5 h 12*, or what is to
  watch or to fix; the *Start-up checks* screen says which control, which names, and since
  when. A control with nothing declared is *skipped*, a source that did not answer is
  *not read*: neither is ever shown as fine. One Gotify message at 08:00 sums up each
  machine. `ADR-0032`.
- **What is read.** The containers, failed units, mounts, firewall rules, the previous run's
  end (a power cut) and the UPS, through a small host service that only reads; Uptime Kuma's
  monitors; the disks (SMART through Scrutiny, including counters that rise and heat; Beszel's
  machines; the trend of every disk, in days before full).
- **Copies and dates.** Each copy you declare (a backup folder, a rescue image, Timeshift's
  snapshots) must be recent; the restore tests you recorded must have passed lately; a
  certificate or a domain that is about to expire is said weeks before.
- **A history.** What changed, machine by machine, with its date, and never a line of a log.

*Everything that changed, version by version, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

## What was new in 2.2

AIStack 2.2 learns to watch its own security and to choose which AI answers,
and it says what the AI calls cost. Versions 2.2.1 and 2.2.2 are patch releases
of the same line.

- **A read-only Cybersecurity Manager.** The *Sécurité* screen says what the host
  exposes, what the containers may do to it, how old the running images are, what
  changed on the traced hosts and who tried to get in. Nothing is closed or purged;
  the vigil tells Gotify what deserves it. The web application no longer holds the
  Docker socket.
- **A policy for which AI answers.** Each use of an AI has a class (stays on your
  machines, or may go outside), and a table says which engine suits which kind of
  request: local engines, one of them started only when needed, and Gemini, ChatGPT or
  Claude when their key is set. Every call leaves a line saying who asked, which engine
  and why — never the question or the answer. The *Moteurs IA* screen reads it.
- **Ask a question in your own words.** *Poser une question* looks for personal data
  before anything is sent; if it finds some, the question stays on your machines. The
  words it looks for follow the families rgpd.com lists (2.2.1), and since 2.2.2 you can
  list the first names of your house.
- **Usage and footprint.** *Usage et empreinte* counts the AI calls and their energy and
  greenhouse gases, every figure a range with its origin. The method is inspired by the
  AFNOR SPEC 2314 and does not claim conformity. Since 2.2.2 the page says when the
  permanent load is measured rather than declared.
- **Decisions.** `ADR-0029` (the AI-Engine Manager) and `ADR-0030` (usage and footprint)
  are accepted; `ADR-0028` (the Cybersecurity Manager) stays proposed until its response
  levels are decided.

*Everything that changed, version by version, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

## What was new in 2.1

AIStack 2.1 changes little of what you click and a lot of what happens when you
click. It brings back, inside the product, the principles the project is
governed by — and makes the code answer to them, measurably.

- **Every chain leaves a trace.** Health, console, architecture, Time Machine,
  network discovery, the AI's reasoning, the observation of declarations and
  the integrity check run through one Runtime, and each run keeps a trace
  (what asked, when, what came back — never a secret).
- **A change made from a screen keeps its history.** The CPU priorities, a
  selection, the SSH user names, a declared container, the place chosen for
  the data: each is written whole and atomically, the previous file is kept
  beside it with its date, and the author, the reason and the fingerprints
  before and after are recorded.
- **A declaration edited by hand is seen.** The vigil notices it within 15
  minutes, keeps the previous file, records the change, and tells Gotify —
  once, urgently — when a file no longer reads, with the loader's own words
  and the last copy that did. Settings shows it all in a new section.
- **The selection screen says why.** Each item says whether it is ticked,
  already covered by a ticked parent, inherited, or excluded — and by which
  rule.
- **The project can check its own heritage again.** The Context Bundle, its
  eighteen integrity checks and the protocol an AI agent follows to acquire
  the project's knowledge (`FDN-0013`) are back.
- **A fault of the sync is gone**: a file whose name carries an accent was
  linked and unlinked again at every pass.

*Why these, and how each works:*
[`docs/04-handbook/GHE-IN-AISTACK.md`](docs/04-handbook/GHE-IN-AISTACK.md).
*Everything that changed, in plain language:*
[`docs/04-handbook/RELEASE-NOTES.md`](docs/04-handbook/RELEASE-NOTES.md).

---

# Human Guide

## Why AIStack?

Modern information systems have become increasingly complex.

Their knowledge is often:

- scattered across multiple tools;
- partially undocumented;
- dependent on individuals;
- difficult to maintain;
- difficult to transmit.

AIStack addresses this challenge by transforming infrastructure knowledge into a governed and sustainable heritage.

The objective is not merely to operate infrastructures.

The objective is to **understand**, **preserve**, and **transmit** them.

---

## What AIStack Does

AIStack watches a self-hosted infrastructure, keeps what it observes as
governed, dated knowledge, and helps the person who runs it understand,
explain and act on it:

- **Observe** — discover what really runs (Docker hosts, Compose stacks,
  the machines of the local network) and collect evidence about it
  continuously.
- **Check** — score the infrastructure's health against declared,
  grounded expectations, and say plainly where it falls short.
- **Remember** — keep every observation, decision and explanation with
  its date and its origin, never overwritten, in a provenance graph.
- **Explain** — record *why* things are the way they are, whether a
  commit, a model or a person said so, and let people confirm or set
  aside each explanation.
- **Assist** — reason about a real finding with a local AI model, never
  as a source of truth, and apply only the fixes this project trusts a
  button to make.
- **Govern** — every rule, decision and figure lives in versioned,
  integrity-checked documentation, so the infrastructure's knowledge
  outlives any one person or session.

AIStack transforms observations into sustainable knowledge assets.

### Concrete capabilities, as of 2.8.0

- **Disks told at once, and a gauge for each — new as of 2.7.0** — a data disk that crosses 90 % (or has 200 GB or less free, or would be full within 6 hours at its recent pace) is told to Gotify when the vigil sees it, urgently at 97 % or 100 GB left, once while it lasts and once more when it recovers; every data disk has a gauge on the consoles and, with its trend over several days, on the health page. Thresholds in `boot_checks.yml`; `data_disk_alerts: false` turns the message off. `ADR-0032` § 8 and § 10.
- **A start-up check on the download folders — new as of 2.7.0** — the folders you declare as `downloads` are read, never written, and compared with `downloads_libraries`: duplicates of a library file (same size), files waiting for more than 72 hours, executables. A folder that cannot be read is *not read*, never clean. `ADR-0032` § 9.
- **Set a finding aside — new as of 2.7.0** — on the light console, "1 day / 7 days / 30 days", "It is done" and, for an administrator, "It is wanted" (with a reason, reviewed after 90 days); a finding that gets worse comes back, nothing is hidden for good, every gesture is journaled; the administrator may ask the AI whether a finding is probably wanted — an opinion, never a decision. `ADR-0037`.
- **One page per profile, decided from one table — new as of 2.7.0** — the root leads each person to a page of their own: a homepage of cards for someone not signed in (nothing about the machine), the light console for a user, the same enriched with the health banner and the diagnostic cards for the new *advanced* profile, the full console for an administrator. The administrator decides on `/access/` what each profile may open: an unticked AIStack screen disappears and is refused by the server, an unticked home service only loses its card; the choice is kept in `access_owner.yml` with its history. The four pages share the same left column, and every console shows the disks. [`ADR-0038`](docs/01-architecture/adr/ADR-0038-Profile-Consoles.md).
- **Restarting a failed systemd unit the start-up checks found — new as of 2.6.0** — an admin
  clicks "Appliquer" next to a failed unit on `/boot-check/`; a separate, privilege-minimal
  root component (`aistack-boot-actions`) re-checks `systemctl --failed` itself before and
  after acting, restarts only that one unit from a closed catalogue, and journals the outcome
  (done, refused, error, or timed out) into the same history the control already keeps. The web
  container itself still has no host privilege — it only exchanges request/result files with
  the host-side component. MSI only for this release; the Raspberry companion host and any
  further catalogue action are open decisions. [`ADR-0036`](docs/01-architecture/adr/ADR-0036-Boot-Actions.md).
- **Self-monitoring of AIStack's own render pipeline — new as of 2.5.0** — the vigil records
  every pass of `console_render`/`health_render` to its own state, independently of whether
  either has ever actually produced a page; a new "Auto-surveillance" tile in the health banner
  says so, with the same per-anomaly "Demander à l'IA" button as the start-up checks (caller
  `self_monitoring.detail`, internal only).
- **A quality loop for AIStack's own AI answers — new as of 2.5.0** — a 4th AI Runtime
  operation, `evaluate`, judges whether the three answers already given for a finding are
  pertinent (relevant / needs review / off-topic, plus a detail), run by the vigil every pass
  over every answer not yet judged; one judged not relevant is asked again, with a different
  prompt, capped at two rounds. The aggregated rate joins "Qualité d'AIStack" on
  `/boot-check/`.
- **Start-up checks open to every signed-in profile, with an AI button — new as of 2.5.0** —
  `/boot-check/` moves from LAN-only to public, signed-in-only; an admin additionally sees a
  "Demander à l'IA" button on each control in anomaly, including on companion hosts, journaled
  the same way as the simplified console's own button (caller `boot_check.detail`, internal
  only).
- **The local emergency admin, managed from Settings — new as of 2.5.0** — an admin changes
  the local emergency-admin password (12 characters or more, with confirmation), applied
  immediately, and reaches Pocket ID's own admin screen directly, from the same panel.
- **One pill for the start-up checks, merged across hosts — new as of 2.5.0** — `/boot-state`
  returns a single pill — one host's own line when it is the only one known, otherwise the
  worst level among them, naming which host or hosts carry it; the full per-machine detail on
  `/boot-check/` is unchanged.
- **The simplified console, the default for everyone — new as of 2.5.0** — signing in lands
  every profile, admin included, on the simplified console by default; "Mode avancé" stays one
  click away, and a page requested directly before signing in is still honoured, for every
  profile.
- **Profiles — new as of 2.4.0** — an admin assigns or revokes, from Settings, the admin or
  user role of any sign-in account you already have, even before its first connection; every
  change is logged, who did what and when. A revocation closes a session already open, not only
  a future sign-in. At sign-in, a `user` now lands on the simplified console by default, an
  admin on the full one; a page asked for directly is always honoured instead.
  [`ADR-0034`](docs/01-architecture/adr/ADR-0034-Managing-User-Profiles.md).
- **The simplified console, for someone who is not an administrator — new as of 2.4.0** — four
  gauges (Sécurité, Sauvegardes, Espace disque, Mises à jour) read the same facts the rest of
  AIStack already judges. Under Sécurité, Sauvegardes or Espace disque, "Demander à l'IA" asks
  the AI Runtime, in the background, for a plain-language explanation and a suggestion to
  read — never an action taken on its own; Mises à jour points to the Quai instead, where that
  domain is already governed for real. **New as of 2.4.1**: Sauvegardes answers for the worst
  anomaly among *all* the start-up checks, the same ones the gauge itself reads, instead of
  only when one specific control was in anomaly. **New as of 2.5.0**: its answers, like the
  start-up checks' and the auto-surveillance tile's, now draw on the finding's own evidence —
  the specific fact a summary alone did not name — not only its short interpretation.
  [`ADR-0033`](docs/01-architecture/adr/ADR-0033-Console-Simplifiee.md).
- **Linux services, outside Docker — new as of 2.4.0** — the network scan that already finds
  your Docker hosts also asks each one, for MariaDB/MySQL, PostgreSQL, Apache and PHP: installed,
  running, listening, configured, kept in its own catalog, on request. A failed unit, one
  installed but not running, or one running with no configuration found shows up in the health
  cockpit and on a new *Services Linux* screen; an optional declaration, host by host, compares
  the catalog with what you expect.
  [`ADR-0035`](docs/01-architecture/adr/ADR-0035-Linux-Services-Provider.md).
- **Start-up checks — new as of 2.3.0** — after every start of a machine, AIStack reads
  the facts of the host (containers, failed units, mounts, firewall, how the previous run
  ended, the UPS), of Uptime Kuma, Scrutiny and Beszel, of your copies, restore tests,
  certificates and domains, and judges them against `boot_checks.yml`: a badge in the
  health strip, a page with what is to watch or to fix and since when, a history, and one
  Gotify message at 08:00. What nobody declared is *skipped* and what could not be read is
  *not read*; neither is ever shown as healthy. The AI engine of the house may explain an
  anomaly on the page, marked as not verified; it never judges and never sends.
  `ADR-0032`, and the manual under *Start-up checks*. **New as of 2.3.1**: what comes back
  at several starts is said as a finding of its own; each anomaly lists what was recorded just
  before it (said *before*, never *because*); the explanations rest on a few cleaned lines of the
  logs, used once and never kept; the page measures how the AI engine itself is doing; and an
  SSD whose life-left attribute you declared says its life left and a rough time at the pace
  since new.
- **A read-only Cybersecurity Manager — new as of 2.2.0** — the *Sécurité* screen says
  what the host exposes (sockets, published ports, firewall), what the containers may do
  to it, how old the running images are, which packages and sensitive files changed on the
  traced hosts, and who tried to get in (counted from the host's logs). Nothing is closed
  or purged; the vigil tells Gotify what deserves it, with a maintenance window for your
  own work. The web application reads Docker through a read-only proxy and holds no socket
  ([ADR-0028](docs/01-architecture/adr/ADR-0028-Cybersecurity-Manager.md)).
- **A policy for which AI answers — new as of 2.2.0** — `ai_policy.yml` gives each use of an
  AI a class (`internal_only` or `external_allowed`) and a table of the engine that suits
  each kind of request: local engines (Ollama, and a second one started on demand by a host
  service) and, when their key is set, Gemini, ChatGPT or Claude. Every call leaves a line in
  `ai-calls.jsonl` — who asked, which engine, why — never the question or the answer; the
  *Moteurs IA* screen reads it
  ([ADR-0029](docs/01-architecture/adr/ADR-0029-AI-Engine-Manager.md)).
- **Ask a question in your own words — new as of 2.2.0** — *Poser une question* is open to
  anyone signed in on the local network. At the moment of sending, AIStack looks for personal
  data in the question; if it finds any the question stays on your machines, otherwise the
  policy decides, and the page says which engine answered and why. **New as of 2.2.2**: you can
  list the first names of your house (`names:` in `config/personal_data.yml`), and a question
  that holds one stays inside. Each card of the console says whether its screen asks an AI.
- **Usage and footprint — new as of 2.2.0** — *Usage et empreinte* counts the AI calls of the
  last 30 days and their energy and greenhouse gases by level (machine that answers, network,
  terminal, permanent load), every figure a range with its origin: measured, published by a
  source, or declared. The GPU power is read during a local call. **New as of 2.2.2**: the
  permanent load can be declared measured in your own `config/footprint.yml`, and the page then
  says so instead of calling it a hypothesis. The method is inspired by
  the AFNOR SPEC 2314 and does not claim conformity
  ([ADR-0030](docs/01-architecture/adr/ADR-0030-Usage-and-Footprint.md)).
- **Governed Heritage Engineering — new as of 2.2.0** — a page and a block of the console
  tell the method AIStack applies to itself, with the manifesto and its principles.

- **Governed by its own principles — new as of 2.1.0** — the Kernel names no
  technology and builds itself from declared registrations; application code
  asks it for a provider; the chains run through its Runtime as Tasks; the
  modifications of knowledge go through transactions. Each of these is counted
  by `scripts/ghe_audit.py` and held by a test, not only written in a document.
  [Governed Heritage Engineering in AIStack 2.1](docs/04-handbook/GHE-IN-AISTACK.md)
  says why and how, one concept at a time.
- **Every chain leaves a trace — new as of 2.1.0** — eight Tasks (`health.render`,
  `architecture.render`, `console.render`, `timemachine.rebuild`,
  `network_docker.discover`, `ai.reason`, `declarations.observe`,
  `knowledge.integrity`) run through the Runtime; each run keeps a trace under
  `reports/generated/history/execution-trace/`: the request, the observation,
  the time — never a secret, never the content of a file.
- **A change from a screen keeps its history — new as of 2.1.0** — the CPU
  priorities, a pair's selection, the SSH user names, a container declared from
  *Nouveautés* and the place chosen for the data are written through one
  operation, `declaration.write`: the file is replaced whole or not at all, the
  previous one is kept as `<name>.avant-<date>-<time>`, nothing is written when
  the content is identical, and `declaration-change.json` records who, when, why
  and the fingerprints before and after. The hard links of a selection are made
  by their own operation, `selection.materialise`.
- **A declaration edited by hand is seen — new as of 2.1.0** — the vigil compares
  each of the 31 declarations with the copy it saw last. A hand edit is kept
  (`<name>.avant-observe-<date>`) and recorded as made *by hand on the host*,
  by its fingerprints and never its content. A file its loader no longer reads is
  reported once to Gotify, urgently, with the loader's own words and the last copy
  that read; AIStack never refuses an edit and never restores one. Settings →
  *Déclarations modifiées à la main* lists what is unreadable now and the last
  twenty edits with their difference.
- **The selection screen says why — new as of 2.1.0** — each item tells which rule
  decided it: ticked directly, ticked but already covered by a parent, inherited,
  or excluded, with a tooltip in French and in English.
- **Knowledge integrity and the Context Bundle — back as of 2.1.0** — the
  heritage is projected as a Context Bundle (`python scripts/export_project_sources.py`)
  and eighteen checks read it; `python -m aistack.cli.knowledge_integrity <bundle>`
  prints what they observed and exits 1 when something blocks. The protocol an AI
  agent follows to acquire that knowledge is `FDN-0013`. These run from a checkout
  of the repository: the Docker image carries the product, not its documentation.
- **Restart after boot — as of 2.0.0** — after a start of the machine, the
  `restart-watch` service finds the containers that came up *running but stuck*
  (unhealthy, holding the network of a container restarted after them, or failing
  a probe you declare) and restarts them in the order their dependencies need. It
  acts for 30 minutes, only on a container seen stuck twice in a row, at most twice
  an hour each, and tells Gotify when one does not come back. **New as of 2.8.0**
  (`ADR-0025` § 7): a fourth sign, the container *left behind* — stopped, though its
  restart policy (`always`, `unless-stopped`) says it should run, and stopped when
  the watch began (an `apt upgrade` that stopped containers, a start that failed
  with the others). One started on demand (`restart: "no"`) is never touched. The
  window also reopens, for 30 minutes, after an `apt` run that changed packages
  (`ADR-0025` § 8), read from the host collector's records.
- **New arrivals — as of 2.0.0** — the vigil says, once, a container that no service
  declares (seen on two passes in a row), and the *Nouveautés* screen proposes it
  with a prefilled name, category and description and one click that declares it; a
  machine that answers SSH and runs Docker and that nothing declares is proposed
  too.
- **A new installation, from nothing — new as of 2.0.0-rc1** — on a
  Debian-family server, `install.sh` installs Docker and Compose when
  missing, offers Pocket ID, Gotify, Syncthing and Ollama, starts AIStack
  and gives an address carrying an installation token; that address opens
  the **installation assistant**, on the local network only: the host,
  the public address (the reverse-proxy hosts to create, then checked),
  signing in (the Pocket ID procedure with the four addresses written
  out, the client, a fallback administrator whose password is hashed in
  the request), the folders AIStack reads, every API key with how to get
  it, and a check of every prerequisite. Nothing is edited by hand, and
  **a new installation carries nothing of the reference host**: AIStack
  ships neutral declarations and discovers the rest — its containers,
  the local network to scan.
- **Faults handled with the facts first — new as of 2.0.0-rc1** — the
  troubleshooting assistant states what AIStack knows of a finding (its
  evidence, the backup strategy and restore tests declared, the CPU
  classes), then what to do (the how-to, the YAML to add, the command
  that verifies it, a one-click fix where there is one, the PRA test's
  result recorded from the page); the AI's opinion is asked on a click —
  Google Gemini first, given those facts, a local Ollama model as the
  fallback — and a clickable notice says when it is ready.
- **The health kept fresh, and told — new as of 2.0.0-rc1** — the vigil
  renders the health cockpit and the console every 15 minutes and sends
  Gotify what changed: the score going down, a silent host, a failed
  restore test, the Dock's steps. Restore tests run every Sunday in the
  sandbox and are recorded; a host whose collector went silent is a
  health finding; AIStack's own data has a disk budget, old observations
  compressed, never deleted.
- **Contents to devices — new as of 2.0.0-rc1** — every content of the
  server (music, photos, videos, books, comics, documents…) to every
  device paired with Syncthing, ticked directory by directory, with a
  quota per device; applied on the host with hard links.
- **Settings for the administrators** — every API key entered,
  replaced, tested from Settings (write-only, the last four characters
  shown), with how to get it; the console's cards show what waits for
  someone (the Dock's proposals, the troubleshooting assistant's
  findings, the explications to validate) and which screens use AI.
- **What changes on the hosts themselves — as of 1.11.0** — a
  collector on each host, one file using the Python standard library only, run
  by systemd every 15 minutes as root but read-only and with no network,
  records every package installed, upgraded or removed (with eight
  months of history taken from the hosts' own logs at the first run),
  every apt run and who asked for it, every file added, removed or
  modified under `/etc`, `/usr/local/bin` and `/usr/local/sbin`, in the
  crontabs and among the compose and `.env` files of the projects, and
  every systemd unit enabled or disabled. A file is known by its size,
  mode, owner and a fingerprint keyed with the host's own secret — never
  by its content. The Time Machine shows each host as its own lane in a
  *Hosts* group; `python -m aistack.cli.hosts` says when each collector
  last ran and whether one has gone silent.
- **Governed image updates, the Quai — as of 1.10.0** — a service
  declared in `dock.yml` (WordPress on the reference host) no longer
  updates itself at night: the Quai page shows when a newer image is
  published for the tag it runs, an administrator proposes the update
  with its reason in writing, and another validates it (one may do both
  while AIStack is being set up). An executor on the host then takes it:
  a sandbox restore of the latest backup within the last 24 hours, the
  new image fetched by its registry digest and rehearsed in the sandbox,
  the previous image kept, the container recreated with its own compose
  project, checks on the live service — and the previous image put back
  if they fail. Each step shows on the page as it runs; the reason is
  recorded in the Time Machine as the change's explication, and the
  change enters the provenance graph with the people behind it, the
  images before and after and its outcome. The web container answers a
  healthcheck, so `docker ps` and dashboards reading Docker show it
  `healthy`.
- **Restore tests in a sandbox — as of 1.9.0** — one command on the
  host restores a service's latest backup beside the running service,
  never in its place: its own internal Docker network, no port, its own
  throwaway passwords, the same image the service runs, everything
  removed at the end but the report. It checks what was restored (the
  site answers, the tables are there, a photo taken back from the backup
  matches its database), measures the real time to recovery and proposes
  the PRA-test entry — which enters `pra_tests.yml` only once the owner
  agrees. Recipes for WordPress, Nextcloud, Immich and AIStack itself; on
  the reference host all four were tested this way on 2026-10-08. On
  demand, the restored backup is compared with the running service (rows
  per table, files per folder, no verdict), and going back to the image a
  container ran before its last upgrade is rehearsed the same way before
  it is done by hand. AIStack backs itself up every night (data,
  declarations, environment), and the Health Cockpit's two score badges
  lead to an action plan: what to do first, ranked by what it gains.
- **Ready to run from Docker Hub — as of 1.8.0** — one image,
  `bigbrother1969/aistack-core`, runs the whole of AIStack: the web
  application and the five collectors are services of one
  `docker-compose.yml` (eight since 2.0, with the vigil and the restart
  watch), on the host's network, reading their
  declarations from `./config` (copied at first start, never
  overwritten) and keeping their data in one directory. A new
  installation starts on the reference host's values and says, on every
  page, what is still to declare — host, identity provider, client
  secrets — until it is. From Settings, an administrator sees every disk
  and mount the server has and picks the disk AIStack's data should move
  to; AIStack shows the commands and never moves anything itself. A user
  manual, reached from Help, describes every screen and the setup. The
  reference host runs this way since 2026-10-04.
- **One web application, signed in — as of 1.7.0** — the console and
  every screen (Architecture, Health Cockpit, Priority CPU, music
  selection, network discovery, the troubleshooting assistant, the Time
  Machine) are one application, every route of it in the test suite. It
  answers on two addresses: the public one, reachable from the internet,
  and the local network's. People sign in with the owner's identity
  provider (Pocket ID, OpenID Connect); a fallback administrator account
  exists on the local network only, for when the provider is down.
  Signed out, only the homepage, help and legal pages are public;
  Architecture and the Health Cockpit need a session, and the screens
  that change something stay on the local network. Four profiles, from the
  provider's groups: an **administrator** reads and acts, an **advanced**
  person reads and diagnoses, a **user** reads the light console, and
  anyone not signed in sees a homepage of cards; the administrator decides
  what each profile may open. Every action carries a token bound to the
  session. Settings show
  each person their profile and session, and show an administrator every
  open session (and can close it) and a 30-day sign-in journal. Every
  control on every page says what it does when hovered.
- **Docker infrastructure discovery** — a governed catalog of a live
  Docker host: identity, image, state, ports, mounts, and the real
  `depends_on:` relationships between containers, regenerated from the
  host itself every time.
- **Architecture, visualized** — `architecture.html` renders that same
  discovery as a self-contained topology graph, plus a Docker dependency
  view, a section naming the external network topology and each
  machine's hardware, a live Beszel health-metrics section, and a
  real-time section asking every declared HTTP endpoint on the homelab
  for its status right now.
- **Network-wide Docker discovery** — an explicitly-triggered LAN scan,
  over SSH, that reports Docker containers running on machines other
  than the one AIStack itself runs on, with a LAN-only screen to manage
  the candidate SSH usernames it tries.
- **Health Cockpit** — a scored dashboard across seven domains (Storage,
  Services, Backup/DR, GPU, PRA tests, persistent state, inventory gaps),
  plus a separate technical-debt card, each instrumented against a real
  incident or a real declared threshold. As of 1.6.0: the homelab's
  operational inventory is declared and checked against what actually
  runs — a per-service backup strategy (SQL dump, stop-and-archive, or
  live file backup, each grounded in a real script or tool, a missing
  one flagged rather than guessed), an inventory reconciliation in both
  directions between declared services and the containers really
  discovered on the network, and a PRA-test list proposed from that
  discovery, where a stateful service with no restore test on record is
  flagged and a result only ever comes from a real test. Every finding
  in red is a link into the troubleshooting assistant. As of 1.6.1:
  the Services domain also counts restarts over the last hour from the
  Docker event history, so a container crash-looping while reading
  "running" between two crashes is flagged, not missed. As of 1.8.0:
  the technical-debt card costs a domain's weight once per domain
  carrying debt, so it moves when a domain is cleared; a service started
  only on demand is no inventory gap when stopped. As of 1.9.0: a backup
  disk that cannot be read, or does not answer, is a finding, never a
  page that fails to render; code waiting in quarantine before deletion
  counts as technical debt; a declaration shipped with a new version is
  taken automatically when yours is untouched, and shown in Settings when
  you changed it.
- **Runtime diagnosis** — a sweep of the Docker host, no container
  named, qualifies log lines against declared signatures, correlates
  unexplained CPU consumption against host temperature and against the
  container's own logs (to tell a container plausibly at rest apart
  from one merely unclassified but busy), and flags development options
  (like `--reload`, the bug that started this capability) left enabled
  in a service — grounded, where declared, against the same lifecycle
  context every finding type now reads.
- **AI Runtime and a guided troubleshooting assistant** — a real
  qualified finding can be reasoned about, explained in plain language
  (in French), and given a suggested next step by a local Ollama model —
  never a source of truth, never an executor on its own, by design of
  the prompts themselves, not only the surrounding code. A step-by-step
  guided screen walks a real finding through that chain and can apply
  the one safe, single-click fix this project trusts a button to make
  (declaring a container "background" in the resource-priority
  definition), always re-verified against a fresh diagnostic afterward
  rather than assumed to have worked. Every reasoning call is kept in a
  durable, per-subject history. As of 1.6.0: the assistant reads every
  finding the Health Cockpit raises, not only CPU and temperature —
  still applying a fix by itself only for the one CPU-priority action it
  was built for.
- **Console** — one entry point to every screen, each card described for
  the person using it, in plain French, and grouped by whether it is
  reachable from the local network or from the internet; a domain's
  alert badge opens the matching section of the Health Cockpit, and every
  address AIStack links to is read from one declared instance
  configuration. As of 1.7.0: it shows who is signed in, and its licence
  page gives the published Docker image and the command to pull it.
- **French and English interface** — every page (console, Settings,
  Architecture, Health Cockpit and every screen) switches between French
  and English, the choice following the visitor from page to page. The
  AI Runtime's own answers follow it too: enforced by a second, fast
  model's translation pass whenever the display language is not English.
- **Time Machine and Explications** — AIStack's own histories projected
  as a PROV-O provenance graph (Oxigraph), rebuilt in full on demand and
  browsed on the local network; and Explications, the recorded *why* of
  each subject. What each version brought:
  - **1.3.0** — the graph itself: five histories projected as a real
    PROV-O graph, browsable by stream, by the instants each one
    recorded, and by every fact known about one instant, with the
    provenance edges back to whoever or whatever caused it.
    Explications are read for the first time from four real sources:
    the AI Runtime's own answers, `pra_tests.yml`'s dated comments, this
    project's `claude/` session notes, and its commit history.
  - **1.4.0** — a foldable network tree (Réseau → Hôte → Stack →
    Conteneur, with search) read from the live Docker/Compose catalogs,
    and a Mermaid provenance diagram on every node page, centred on the
    node being viewed.
  - **1.5.0** — three passive collectors feed the graph in real time:
    Docker events (exec, pull, create, recreate, destroy), periodic
    `docker diff` (filesystem drift since creation, mount noise filtered
    out) and image-digest drift (a purely local upgrade signal, no
    registry call) — each its own governed systemd poll, a stream's
    collection gaps recorded as a fact when it stops and restarts.
  - **1.5.1** — a fourth collector, package inventory (`dpkg`/`apk`,
    `"none"` rather than a silent empty list); the time ribbon, a
    chronological, per-stream-filterable, gap-aware view across every
    stream; and an upgrade correlation linking the package inventories
    nearest before and after each image-digest change.
  - **1.5.2** — the ribbon gains a real per-category time axis,
    label-aware clustering with a whole-lane summary for very
    high-volume streams, touch support, a by-name cross-link with the
    network tree in both directions, and a filter that survives a
    language switch; every page shares one adaptive layout and one
    charte graphique.
  - **1.6.0** — a node's page shows the network tree, that subject's
    chronology and its facts side by side; *Reconstituer* shows a
    subject as it stood at a past instant, stream by stream, saying so
    honestly where nothing was observed yet; *Pourquoi* lists a
    subject's Explications, version by version, read-only; a ribbon
    cluster unfolds into its members, and the full list is paginated and
    grouped by stream.
  - **1.6.1** — the Docker event stream keeps what a person or a real
    state change caused, leaving out AIStack's own probes and declared
    healthchecks (99 % of it on the reference host); package inventories
    once per image, filesystem drift every 15 minutes; earlier history
    archived and refiltered in one command; and the graph rebuilds in
    about a minute instead of scanning its history quadratically.
  - **1.7.0** — the Time Machine moves into the one web application,
    behind sign-in. The *why* is no longer only imported: an
    administrator **writes** an Explication (recorded as `Declared`,
    waiting for a second person), **validates** one written by someone
    else or imported (the validator becomes a second author), or
    **discards** one with a stated reason — every act one more version,
    nothing ever deleted, and the graph links each version to the one it
    revises at its next rebuild. A new **Explications** view lists every
    subject that has one, filtered by status and by name.
  - **1.8.0** — while an instance is in its development phase, what an
    administrator writes is validated as written and test entries can
    be purged; the strict two-person rule returns in production
    (`ADR-0016`). AIStack's own containers appear in the tree and the
    streams like any other Compose project.
- **CPU resource priority scheduling** — declared priority applications
  get more CPU while active and give it back once idle, background
  containers throttle down for the duration, and every decision is
  recorded.
- **Music sync selection** — choosing, under a real capacity limit, what
  part of a media library syncs to a device.
- **Knowledge integrity validation** — eighteen checks read the Context Bundle on
  every test suite and before every publication (`python -m aistack.cli.knowledge_integrity`).

**Full history of what changed release by release: `docs/04-handbook/RELEASE-NOTES.md`.**

---

## Screenshots

*Taken on the reference host, in English; names and addresses masked.*

**The console** — the health frame on top (score, technical debt, one
badge per domain), the screens below, grouped by whether they are
reachable from the local network or from the internet.

![The console](docs/assets/screenshots/console.png)

**The Health Cockpit** — seven domains, the technical-debt card, and
every finding with its interpretation, its remediation, its
qualifications and the reading it cites; each one opens in the
troubleshooting assistant.

![The Health Cockpit](docs/assets/screenshots/health-cockpit.png)

**Architecture** — the homelab's services by category, observed in
Docker or Compose, declared but not observed, or with no container of
their own.

![Architecture](docs/assets/screenshots/architecture.png)

**Time Machine — a node** — the network tree, the subject's chronology,
and the node's facts with its provenance graph (here, an Explication
attributed to the commit that wrote it).

![A Time Machine node](docs/assets/screenshots/timemachine-node.png)

**Explications** — every subject that has a recorded *why*, its status,
confidence, author and validator, filtered by status and by name.

![Explications](docs/assets/screenshots/explications.png)

**Troubleshooting assistant** — a real finding walked through step by
step; here the local AI model's reasoning about it, an explanation never
taken as a source of truth.

![The troubleshooting assistant](docs/assets/screenshots/troubleshooting.png)

**CPU priority** — every container classified as left alone, throttled
or priority, AIStack's own containers among them.

![CPU priority](docs/assets/screenshots/cpu-priority.png)

**Settings — disks and mounts** — what the server sees from inside the
container, its free space, and what AIStack keeps where.

![Disks and mounts](docs/assets/screenshots/settings-disks.png)

**Settings — declarations edited by hand (new in 2.1)** — an edit made
with an editor to a file of the configuration directory is seen at each
pass of the vigil and kept here, with the difference; a file its loader
does not read is shown first. Nothing is refused, nothing is restored.

![Declarations edited by hand](docs/assets/screenshots/settings-hand-edits.png)

**Selection — why each line is what it is (back in 2.1)** — a folder
ticked directly, one included because its parent is ticked, one left out
and why, and what is already materialised on the target.

![The selection screen, with the reason of each line](docs/assets/screenshots/selection-explanation.png)

---

## Quality Approach

Nothing ships on the strength of one look. Three governed gates run before
any change is published, and each exists because something specific once
got past its absence.

- **Tests, "cave au grenier."** Every generator has its own test, asserted
  through its own `generate()` — not only through the shared utility it
  calls or the CLI command that drives it at the front door. The project's
  own phrase for this, from the test suite itself: *"cave au grenier" per
  generator, not just at the shared utility and at the CLI's front door* —
  written after four provider CLIs raised on their second line for forty
  days, unnoticed, because nothing had ever imported them end to end.
- **Static checks — ruff and mypy.** `ruff check src tests` and `mypy src`
  run on every patch, alongside the test suite. Adopted 2026-09-10, after
  evaluating both against this codebase: on their very first run, before
  either had a configuration file to tune them, mypy found two real defects
  (an incompatible method override, two builders passing the wrong
  container type) and ruff found a genuine `zip()` truncation risk and
  four regex-escaping ambiguities in test assertions — not hypothetical
  findings, real ones, still in the commit history.
- **Publication — governed, and never automated.** `docs/05-development/
  OPS-0002-Heritage-Publication.md` states the procedure command by
  command. Before an image is built: a clean tree, on `main`, `HEAD` equal
  to `origin/main`, and `ruff`, `mypy`, `pytest` and the knowledge-integrity
  validator all clean — four preconditions, each refusing a different way
  of publishing something nobody could check. Every previous "current"
  image is re-pulled and its digest re-verified before a new one is built,
  so a published tag cannot quietly drift from what it once meant
  (`GOV-0002/OS-047`). Published images are pinned by digest in
  `docker-compose.yml`, one comment block per version, and a retracted or
  superseded entry is kept and explained, never deleted. The agent that
  helps write this heritage never builds or pushes an image itself — by
  design, not caution: the owner authenticates to the registry personally,
  for this step as for every other.

- **Verified twice, on two machines.** The same chain — `ruff`, `mypy`,
  `pytest`, the knowledge-integrity validator — runs on the workstation
  before a change reaches the SPOT, and again on the publisher right
  after it pulls, before `sync_mirrors.sh` may publish to GitHub and
  Codeberg. A commit no machine has verified never reaches a mirror, and
  the publisher's run is the one the image build relies on (OPS-0002).
- **The image is the product, from 1.8.0.** It now runs the whole
  application, so the published tag is what people actually run: it is
  built only from a commit both machines verified, labelled with that
  commit (`org.opencontainers.image.revision`), pushed under its version
  and as `latest`, and the reference host itself runs that exact image
  through `docker-compose.yml` — the first user of every release.

- **The principles are measured, not only written.** `python scripts/ghe_audit.py`
  reads the source and the documents and counts every departure from the
  project's own principles: a technology named in the Kernel, an entry point that
  never goes through it, a chain never executed, a write on the disk outside a
  transaction, a document cited and absent. `tests/reference/ghe_audit_baseline.json`
  records what is left; the suite fails on a departure that is not in it, and on
  an entry that no longer exists — so the list can only get shorter.
- **The heritage checks itself.** The Context Bundle is projected from the
  documents and eighteen integrity checks read it
  (`python -m aistack.cli.knowledge_integrity`); one test of the suite runs them,
  and criteria 2.5 and 2.6 of the official validation suite (`STD-0300`) fail the
  day the bundle is no longer `clean: True`.

**As of 2.8.0**: `pytest -q` — **5077 passed**; `ruff check src tests` — all
checks passed; `mypy` — no issues found in **735 source files**;
`python -m aistack.cli.knowledge_integrity` — **76 knowledge artifacts**,
`blocking: 0   warnings: 0   clean: True`.

The metrics quoted above and in `docs/04-handbook/RELEASE-NOTES.md` — test
counts, artifact counts, `clean: True` — are recorded by hand at each
publication, read off that publication's own `pytest`/knowledge-integrity
run. There is no CI pipeline in this repository yet to record them
automatically on every push (2026-11-18): the discipline is manual, applied
consistently rather than enforced by a hook.

---

## Core Principles

AIStack is built upon a small set of fundamental principles:

- Knowledge before Artificial Intelligence.
- Observation before Understanding.
- Governance before Automation.
- Architecture before Implementation.
- Documentation First.
- Generated artifacts are disposable.
- Sustainability over complexity.
- Explainability before optimization.
- Open standards before vendor lock-in.

---

## High-Level Architecture

```text
Applications
        │
        ▼
Interfaces
        │
        ▼
Kernel Services
        │
        ▼
Kernel
├── Engines
├── Registries
├── Repositories
└── Capabilities
```

The Kernel orchestrates the platform.

Capabilities implement technical operations.

Providers observe infrastructures.

Knowledge Artifacts preserve governed knowledge.

---

## How to install

AIStack runs **on the host it observes**: it reads the Docker socket, the host's
disks and its containers, and serves pages generated on that host. It installs
three ways: **with the installation script and assistant** (the simplest, on a
Debian-family server), **with Docker** — the published image
(`bigbrother1969/aistack-core`) runs the whole application, eight services of one
image — or **from a git checkout**, with a Python virtual environment and systemd
units. The reference installation runs the Docker image.

### Prerequisites

| What | Why | Notes |
|---|---|---|
| A Linux host with **systemd** | every AIStack service is a systemd unit | the reference host runs Debian-based Linux |
| **Docker** and **Docker Compose** | AIStack observes the containers on this host | the account AIStack runs as must be in the `docker` group — it never needs root |
| **Python 3.13** | the only version this code is verified on (`requires-python`) | most distributions ship an older `python3`; install 3.13 alongside it |
| **git** | installation and updates come from the repository | |
| An **OpenID Connect provider** — the reference host uses **Pocket ID** | people sign in with it (`ADR-0013`) | reachable over HTTPS from the host *and* from the browsers; must announce `RS256`, PKCE `S256` and a `groups` claim |
| A **reverse proxy with TLS** (the reference host uses Nginx Proxy Manager, behind Cloudflare) | the public address | it points at the public port (8183) only — **never** at the local-network port |
| *Optional:* **Ollama** on the host | the AI Runtime and the troubleshooting assistant | `ai_runtime.yml` names the endpoint and models |
| *Optional:* **Syncthing** | the music-selection screen | its API key goes in `.env.web` |
| *Optional:* **Beszel** | the health-metrics section of Architecture | |

### Precautions

- **Two ports, two audiences.** `service_ports.console` (8183) is the
  public listener; `service_ports.web_lan` (8186) answers every screen,
  including those that change the host (CPU priorities, SSH user names,
  fixes). Publish 8183 through the proxy; never publish 8186, and keep it
  reachable from the local network only (firewall).
- **Secrets stay in `.env.web`**, at the repository root, never
  committed (`.gitignore` already excludes it). Append to it without
  displaying it (`read -rs`, `>> .env.web`), and keep it readable by the
  service account only (`chmod 600 .env.web`).
- **Docker group = root-equivalent.** The account in the `docker` group
  can control every container; give it to the AIStack service account
  and nobody else.
- **Back up what AIStack keeps**: `reports/generated/` (histories,
  explications, the sessions database, the graph) and `.env.web`. The
  graph can be rebuilt; the histories cannot.
- **Start in the development phase.** `instance_config.yml`'s
  `phase: development` lightens the Explication rules while you set
  AIStack up (`ADR-0016`); set `phase: production` when people other than
  you start using it.

### 1. Get the code and the environment

```bash
sudo mkdir -p /srv/aistack && sudo chown "$USER": /srv/aistack
cd /srv/aistack
git clone https://github.com/bigbrother1969-bis/AIStack.git    # or Codeberg
cd AIStack
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[dev]"
source scripts/dev-env.sh
ruff check src tests && mypy && pytest -q                    # the suite runs the integrity check too
```

### 2. Declare your instance

The declarations live under `src/aistack/*/definitions/`; the values in
the repository describe the reference host. Review at least:

| File | What to set |
|---|---|
| `instance/definitions/instance_config.yml` | `lan_hostname` (this host's name on the LAN), the two ports, `phase` |
| `authentication/definitions/authentication.yml` | `issuer` (your OIDC provider), `public_base_url` (your public address), `admin_group` |
| `architecture/definitions/infrastructure_topology.yml` | your machines and network |
| `network_discovery/definitions/network_discovery.yml` | the LAN range to scan |
| `console/definitions/console_links.yml`, `console_identity.yml` | the console's cards and its identity |
| `architecture/definitions/service_categorization.yml`, `cmdb_probe_targets.yml` | your services and the endpoints to probe |
| `backup_strategy/…`, `pra/…`, `priority/…`, `providers/*/…thresholds.yml` | backups, restore tests, CPU priorities, thresholds |
| `ai_runtime/definitions/ai_runtime.yml` | the Ollama endpoint and models, if you use it |

### 3. Create the client in the identity provider

In Pocket ID (or any OIDC provider):

1. Create a **group** named exactly as `admin_group` says
   (`aistack_admins`) and add the administrators to it — the *name*, not
   the display name, is what the token carries. Optionally, a second group
   named `aistack_advanced` for the people who may read and diagnose
   without being administrators.
2. Create a **confidential client** with PKCE, and declare **four**
   addresses — providers compare them letter for letter:
   - callback URLs: `https://<public address>/auth/callback` and
     `http://<lan_hostname>:<web_lan>/auth/callback`;
   - after-logout URLs: `https://<public address>/console.html` and
     `http://<lan_hostname>:<web_lan>/console.html`.
3. Allow the group (and any reader group) on the client.

Then write the client's credentials and the fallback administrator's
password hash into `.env.web`, without showing them:

```bash
read -rs -p "Client ID: " V && echo "AISTACK_OIDC_CLIENT_ID=$V" >> .env.web && unset V && echo
read -rs -p "Client secret: " V && echo "AISTACK_OIDC_CLIENT_SECRET=$V" >> .env.web && unset V && echo
python -m aistack.cli.web_admin_password >> .env.web    # asks twice, prints only the hash
chmod 600 .env.web
```

The fallback administrator signs in on the local network only, for when
the provider or the proxy is down.

### 4. Install the services

Each unit under `deploy/systemd/` names `User=big-brother` and
`/srv/aistack/AIStack`: edit both to your account and path first.

```bash
sudo cp deploy/systemd/aistack-*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aistack-web
sudo systemctl enable --now aistack-docker-events-monitor aistack-docker-diff-monitor \
  aistack-docker-digest-monitor aistack-docker-packages-monitor aistack-resource-priority-monitor \
  aistack-restart-watch aistack-vigil
ss -ltnp | grep -E ':8183|:8186'          # both listeners answer
```

### 5. First pages and first graph

```bash
python -m aistack.cli.architecture_render
python -m aistack.cli.health_render
python -m aistack.cli.console_render
python -m aistack.cli.explications_import          # and the other explications_import_* sources
python -m aistack.cli.timemachine_rebuild
```

Open `http://<lan_hostname>:<web_lan>/` on the local network, sign in,
and check *Settings*: your profile must read **Administrator**. The
user manual (*Help* in the console) walks through every screen.

### Updating

```bash
cd /srv/aistack/AIStack && git pull
source scripts/dev-env.sh
.venv/bin/python -m pip install -e ".[dev]"
ruff check src tests && mypy && pytest -q
sudo systemctl restart aistack-web
```

### With the installation script and assistant (2.0)

The simplest way (`ADR-0023`), on a Debian-family host (Debian, Ubuntu,
Linux Mint, LMDE), as your usual account with `sudo`:

```bash
curl -fsSLO https://raw.githubusercontent.com/bigbrother1969-bis/AIStack/v<version>/scripts/install.sh
bash install.sh --dry-run          # says what it would do, changes nothing
bash install.sh --version <version>
```

The script installs Docker and Compose when missing, lays out
`/srv/aistack` (with `COMPOSE_FILE=docker-compose.yml:config/volumes.yml`
in `.env`), offers Pocket ID, Gotify, Syncthing and Ollama, starts
AIStack and prints `http://<server>:8186/setup/open?token=…`. That
address opens the **installation assistant**, on the local network only:
the host, the public address (with the reverse-proxy hosts to create),
signing in (the Pocket ID procedure, the client, the fallback
administrator), the folders AIStack reads, the API keys with how to get
each, then a check of every prerequisite. Nothing is edited by hand;
the manual's *Setting up a new installation* follows the same path.
With `COMPOSE_FILE` set, Compose no longer loads a
`docker-compose.override.yml` by itself: add it to that line if you use one.

### With Docker (from 1.8)

From 1.8 on, the image runs AIStack itself (`ADR-0017`): the web application, the five collectors, the vigil and the restart watch are eight services of
`docker-compose.yml`, one image, on the host's network, with a
configuration directory and a data directory, and the Docker socket —
except the web application, the one with a public listener, which reads
Docker through a ninth service, a read-only proxy on the host's loopback
(`ADR-0028` § 10). The
prerequisites, precautions, declarations and identity-provider steps
above are the same; the services replace step 4.

```bash
mkdir -p /srv/aistack && cd /srv/aistack
curl -fsSLO https://raw.githubusercontent.com/bigbrother1969-bis/AIStack/main/docker-compose.yml
curl -fsSLO https://raw.githubusercontent.com/bigbrother1969-bis/AIStack/main/.env.example
cp .env.example .env               # AISTACK_VERSION (1.8.0 or later), your user and group ids, the socket's group
mkdir -p config data               # created by you, so your account owns them
touch .env.web && chmod 600 .env.web
docker compose pull && docker compose up -d
```

At first start `./config` receives every declaration AIStack ships,
with the reference host's values. AIStack starts on them, and every
page shows **⚠ To configure** until the host, the identity provider and
the OpenID Connect client are declared: the link opens `/setup`, which
says what is left, in which file, and the values in use. Edit
them in `./config` and `.env.web` (step 2 above), then
`docker compose restart`. Add, at
the end of `x-aistack`'s `volumes:`, every host directory your
declarations name, at the same path, read-only. One-off commands run in
the image:

```bash
docker compose exec web python -m aistack.cli.web_admin_password   # then paste the line into .env.web
docker compose exec web python -m aistack.cli.health_render
docker compose exec web python -m aistack.cli.timemachine_rebuild
```

Never run the compose services and the systemd units on one host.
`docker-compose.yml` also records every published image by digest.

**Upgrading** to a newer version: set it in `.env`
(`AISTACK_VERSION=…`), then `docker compose pull && docker compose up -d`.
Your `./config` and data are kept; a declaration a new version brings is
added at the next start. A declaration a new version *changes* follows it
when you never edited your copy; when you did, your file is kept and
Settings → *Shipped declarations* shows the difference and the command
that takes the new one.

**Moving a git + systemd installation to compose** (`ADR-0017` § 5),
from the checkout, which stays and keeps the data where it is:

```bash
./scripts/compose_preflight.sh                       # reads, changes nothing
mkdir -p config/examples/selections
find src/aistack -path '*/definitions/*.yml' -exec cp {} config/ \;   # your declarations, placed before the first start
cp -a examples/selections/. config/examples/selections/
printf 'AISTACK_VERSION=dev\nAISTACK_UID=%s\nAISTACK_GID=%s\nDOCKER_GID=%s\nAISTACK_DATA_DIR=%s\n' \
  "$(id -u)" "$(id -g)" "$(stat -c %g /var/run/docker.sock)" "$PWD/reports/generated" > .env
cp docker-compose.override.example.yml docker-compose.override.yml   # then adapt it
docker compose build && docker compose config --quiet
sudo systemctl disable --now aistack-web aistack-docker-events-monitor aistack-docker-diff-monitor \
  aistack-docker-digest-monitor aistack-docker-packages-monitor aistack-resource-priority-monitor \
  aistack-restart-watch aistack-vigil
docker compose up -d
```

The way back: `docker compose down`, then `sudo systemctl enable --now`
the same units; copy back from `./config` what a screen saved
meanwhile.

---

## Getting Started (development)

Clone the repository:

```bash
git clone <repository-url>
cd AIStack
```

Run the validation suite:

```bash
source scripts/dev-env.sh
ruff check src tests && mypy && pytest -q
```

Project the heritage as a Context Bundle and check it. The output directory is
yours to choose, so that nothing is written into the repository:

```bash
AISTACK_BUNDLE_OUTPUT_DIR=/tmp/aistack-bundle python3 scripts/export_project_sources.py
python3 -m aistack.cli.knowledge_integrity /tmp/aistack-bundle/AIStack-Context-Bundle.zip   # ends with clean: True
python3 scripts/ghe_audit.py                                                                 # the principles, measured
```

`bin/aistack_env.sh` declares the execution environment (ADR-0001,
ENG-TEST-0002) and `scripts/dev-env.sh` provides it — it sources the
first, then puts the project virtual environment ahead of the system
interpreter, which on most distributions is not the 3.13 this heritage
is verified on. `pytest` with no argument runs the AIStack suite and
only it: the paths are declared in `pyproject.toml`, per STD-0002.

---

## Project Documentation

The governed heritage lives in `docs/`; the repository README is the entry point.

| Where | What |
|---|---|
| `docs/00-foundation/` | The Constitution, the Glossary, the Manifesto, the principles registry (`FDN-0012`), the protocols (`FDN-0009`, `FDN-0013`) |
| `docs/01-architecture/` | Architecture Decision Records (`adr/`) and the architecture concepts (`concepts/`) |
| `docs/02-standards/` | The documentation standard (`STD-0100`) and the official validation suite (`STD-0300`) |
| `docs/03-governance/` | The Open State Register (`GOV-0002`): every known gap, decided or waiting |
| [`docs/04-handbook/`](docs/04-handbook/) | The [release notes](docs/04-handbook/RELEASE-NOTES.md) and [the account of the principles brought back in 2.1](docs/04-handbook/GHE-IN-AISTACK.md) |
| `docs/05-development/` | The operations procedures and declarations' rules, among them the publication of a version (`OPS-0002`) |

What stays at the tag `archive/heritage-2.0.0-rc1` — and does not return until
something uses it — is declared in `FDN-0001`, § *Kept at the tag*.

---

---

## For an AI agent

AIStack is documented to be understood by an AI assistant as well as by a person
— and an assistant is never its source of truth.

- **Two points of truth, one each.** The Git repository on Gitea is the
  **Governance SPOT**: where the heritage is decided and written. GitHub and
  Codeberg are publication mirrors; they are not authoritative. The **Context
  Bundle** is the **Acquisition SPOT**: the portable projection of the governed
  heritage an agent reads before it reasons. The most recent bundle supersedes
  the previous ones.
- **The bundle says what it is.** Its `manifest.json` carries `source_commit`
  (the commit it was taken from), `repository_url` and `content_hash` — the
  SHA-256 of every artifact's own content hash, sorted and written one per line
  (`aistack.context_bundle.manifest.content_hash`), independent of generation
  time, machine, path and artifact order. An agent reads these first, and states
  which bundle it is operating from.
- **The protocol is `FDN-0013`**
  ([`docs/00-foundation/`](docs/00-foundation/FDN-0013-Knowledge-Acquisition-Protocol.md)):
  seven acquisition states from *uninitialized* to *ready*, an operational
  context rather than recommendations, and a **Boot Report** in eight sections
  (identity, vocabulary, governance, architecture, operational context, known
  uncertainties, integrity warnings, READY / NOT READY). The verdict is *NOT
  READY* when the integrity check reports a blocking finding or an acquisition
  state was not reached. The report is evidence, never governed knowledge.
- **The principles an agent respects**: understand before modifying; respect the
  Single Point Of Truth; never invent unknown knowledge; distinguish what was
  observed from what is assumed; explain its reasoning; preserve governance.
  *The AI never creates authoritative knowledge* (`GOV-P-001`).

On 2026-11-18 an agent given nothing but the bundle of `main` produced a Boot
Report with its eight sections, stated the bundle's `source_commit` and
`content_hash`, and named the two points of truth and the mirrors correctly
(`STD-0300`, criteria 2.1 to 2.3).

---

## Development Workflow

Every significant modification follows the same governed workflow:

```text
Proposal
      │
      ▼
Validation
      │
      ▼
SPOT Update
      │
      ▼
Git Commit
      │
      ▼
Context Bundle Regeneration
```

Knowledge is always validated before becoming part of the project's heritage.

*This is `FDN-0007`'s Governed Engineering Cycle at the scope of a repository
change. `FDN-0007` is the SPOT of the lifecycle; `FDN-0001` § *Working Workflow*
is its other instance, for Foundation contributions. The last two steps are
carried out by the procedure `OPS-0002` § 1 states command by command.*

---

## AIStack Architectural Model

AI assistants should understand the following responsibilities:

- Applications expose user-oriented functionality.
- Interfaces connect external systems.
- Kernel Services coordinate business operations.
- The Kernel composes platform capabilities.
- Engines perform core reasoning and orchestration.
- Registries maintain governed references.
- Repositories manage persistent knowledge.
- Capabilities implement technical mechanisms.
- Providers observe infrastructures.
- Knowledge Artifacts preserve and transmit knowledge.

Understanding the architecture always takes precedence over writing code.

---

## Engineering Philosophy

AIStack follows a Knowledge-Centric Engineering approach.

Engineering begins with understanding.

Implementation is only one consequence of sufficient understanding.

The platform therefore prioritizes:

- Architecture
- Documentation
- Governance
- Knowledge
- Implementation

rather than the opposite.

---

## Contributing

Contributions are welcome.

Before contributing, please ensure that:

- architectural consistency is preserved;
- documentation is updated when necessary;
- governance principles are respected;
- validation tests pass successfully;
- knowledge remains traceable and explainable.

---

## License

AIStack is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

The AGPL v3 guarantees that AIStack and any derivative work remain free and open, including when the software is provided as a network service. Any modifications distributed or made available through a server must also be released under the same license.

For the complete license terms, please refer to the **LICENSE.txt** file included in this repository.

---

## Vision

AIStack is not simply another infrastructure management platform.

Its mission is to transform digital infrastructures into governed, explainable, portable, and sustainable knowledge.

**Knowledge is the primary asset.**

Everything else exists to serve it.

