# AIStack user manual

AIStack observes the infrastructure it is installed on, keeps what it
observes with its date and its origin, measures its health, and helps the
person who runs it understand, explain and fix it. This manual describes
every screen and how to set up a new installation.

## The basics

### Two addresses

AIStack answers on two addresses:

- **the public address** (for example `https://aistack.<domain_name>`),
  reachable from the internet: the console, help, legal notice, licence,
  Settings and — once signed in — Architecture and the Health Cockpit;
- **the local-network address** (for example `http://server:8186`):
  everything above, plus the screens that show the infrastructure's history
  or act on it (CPU priority, music selection, network discovery, the
  troubleshooting assistant, the Time Machine).

On the console, a card's border says where its screen is reachable from:
blue-grey for the local network, gold for the internet.

### Signing in

The **Sign in** button, at the top of every page, opens the identity
provider's sign-in page (Pocket ID). Once signed in, you come back to the
page you asked for, with your name at the top. **Sign out** ends the session
on AIStack and at the provider.

On the local network only, a **fallback account** lets you in when the
provider or the internet is down: the **Fallback administrator** link next
to *Sign in*. After five wrong passwords within fifteen minutes, it refuses
every attempt until those fifteen minutes have passed.

A session ends after **8 hours without activity** or **7 days** at most.

### Profiles

| Profile | Who | May |
|---|---|---|
| **Administrator** | a member of the provider's `aistack_admins` group, or the fallback account | read everything and act, open the full console, decide what each profile may open |
| **Advanced** | a member of the provider's `aistack_advanced` group, or an account the administrator gave this profile | read and diagnose: the enriched light console, with the health banner and the diagnostic screens |
| **User** | any other provider account | the light console: the gauges, the disks, what needs attention, and the screens opened to them |
| *Signed out* | — | the homepage (cards only), help, legal notice, licence, language |

The network caps the profile. The administrator administers only from the local
network, Tailscale or WireGuard (AIStack's local address, port 8186): through
the public address they have the Advanced profile, they read and act on
nothing. The network never gives more rights, it can only take some away; it is
judged at every page, not at sign-in. To administer, open AIStack by its local
address; the fallback account is already a local one.

A refused action shows a page saying why. The profile is read at each
sign-in: removing someone from the group at the provider takes effect at
their next sign-in.

### Language

The flags at the top of every page change the language of every page;
Settings lets you choose it explicitly. The choice is kept in this browser by
a single cookie.

### Tooltips

Every button, link and field says what it does when hovered.

## The console

The full console, the administrator's: at the root and after signing in, each profile lands on a page of
its own (see *Each profile's page*). It gathers:

- **the health frame**: the score out of 100 from the Health Cockpit's last
  run, the technical-debt mark (the lower it is, the more domains carry debt)
  and one badge per domain — green without findings, red with at least one
  (a click opens its detail in the Cockpit), grey when the domain is not
  measured on this host;
- **the screens' cards**, grouped by address (local network or internet),
  each with a description;
- **the left column**: help (which leads to this manual), the legal notice,
  the licence and the sources (code repositories and Docker image).

The console is regenerated every time the web service starts, and by
`python -m aistack.cli.console_render`.

## Each profile's page

At the root (`/`) and after signing in, everyone lands on their own page; a page asked for before signing in is still
honoured. The four pages share the same left column: the logo, the notices, the link to the GHE method, the session,
the language and Settings.

| Profile | Its page | What it shows |
|---|---|---|
| *Signed out* | the homepage `/home` | cards only: the AIStack screens and the home's services the administrator opened to everyone. No gauge, no finding, no machine state |
| **User** | the light console `/simple` | the four gauges, the occupation of the disks, what needs attention, the cards of what is open to them |
| **Advanced** | the enriched light console `/simple` | the same, plus the homelab's health banner, read only, and the diagnostic cards |
| **Administrator** | the full console `/console.html` | everything; only the administrator opens it, from the local network, the others are sent to their own page |

The advanced person's health banner is the full console's, written beside it each time the console is generated: it
appears after the first generation that follows the upgrade.

## Access by profile

The `/access/` page (Settings, administrator) is the table of everything AIStack offers and of every service of the
home. On each row, one box per profile — *Signed out*, *User*, *Advanced* — says who may open it; the homepages and the
consoles are made from this table.

- **Unticking an AIStack screen**: its card disappears and the server refuses it, within what the code allows (a screen
  reserved to the administrator cannot be opened to another profile).
- **Unticking a home service**: only the card disappears. The service stays protected by its own access.
- **A new container** enters the table as "unclassified", reserved to the administrator until you tick it.
- The choice is kept in `access_owner.yml`, with its history, a `.avant-` copy at each change and the journal of the
  changes.

## Service exposure

The page `/access/exposure` (Settings, *Access by profile*, link *Choose what is reachable from the Internet*) sets what
the Cloudflare tunnel lets in from the Internet against what you want. It opens from the local network, Tailscale or
WireGuard, like any administrator page; on the public address an administrator is an advanced person and only reads.

The tunnel is the only truth: a name no rule mentions falls on the final rule (404) and is not reachable.
**A new container is therefore private until you do something.**

- **The snapshot.** A small service on the tunnel's machine writes, every ten minutes, the names the tunnel knows and what
  each one does (an application, a refusal). It writes neither where a name is sent, nor the tunnel's identifier, nor its
  credentials. A snapshot older than 30 minutes is not used: nothing is judged and no script is offered.
- **Choosing.** For each service: its protection (*None*, *Own sign-in*, *Public by design*) and the *On the Internet* box.
  A service is wanted on the Internet only if it is asked for **and** protected; a request with no protection is refused and
  said. *Save* writes `exposure_owner.yml` (a `.avant-exposition-` copy of the previous file and the change record) but
  **does not change the tunnel**.
- **Names outside the catalogue.** The names the tunnel knows and no service carries (the home page, a site of another
  stack, leftovers) are listed apart. Until a name is classed it is *unmanaged*: shown, never judged, never touched by the
  script. Wildcards (`*.example.org`) are listed but neither classed nor changed; the bare name of a domain (the home
  page) is never closed by the script.
- **The gaps.** *Reachable from the Internet and not wanted there*; *wanted on the Internet but closed*; *asked for on the
  Internet but no protection*; *an administration path answers from the Internet* (paths are declared by hand in
  `admin_paths` of `exposure_owner.yml`).
- **The tunnel script.** *Download the tunnel script* gives `exposition-appliquer.sh`, to copy to the tunnel's machine:

```bash
sudo bash exposition-appliquer.sh              # simulation: shows the change, touches nothing
sudo bash exposition-appliquer.sh --appliquer  # applies (confirmation word: EXPOSER)
sudo bash exposition-appliquer.sh --annuler    # puts the last copy back
bash exposition-appliquer.sh --verifier        # probes every name from the Internet (public DNS)
```

  It keeps a dated copy of the configuration, validates it (`cloudflared tunnel ingress validate`), restarts the tunnel and
  backs out by itself if anything fails. Closing a name turns its main rule into `http_status:403` and keeps the former
  destination in a comment; reopening restores it. Path rules, wildcards and unmanaged names are left as they are. AIStack
  never writes to the host.
- **In the Health Cockpit.** The *Exposure* domain (weight 25) counts one finding per gap. With no recent snapshot or an
  unreadable file it is "not instrumented" and says why, never "nothing to report".

The tunnel snapshot is installed once, as root, on the tunnel's machine:

```bash
sudo install -m 0755 src/aistack/tunnel_snapshot.py /usr/local/sbin/aistack-tunnel-snapshot
sudo cp deploy/tunnel-snapshot/aistack-tunnel-snapshot.service deploy/tunnel-snapshot/aistack-tunnel-snapshot.timer /etc/systemd/system/
sudo install -d -o <owner> -g <group> <data>/security-host   # the account AIStack reads its data with
sudo mkdir -p /etc/systemd/system/aistack-tunnel-snapshot.service.d
# host.conf: [Service], Environment=OUTPUT=<data>/security-host and ReadWritePaths=<the same>
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-tunnel-snapshot.timer
```

What it did: `journalctl -u aistack-tunnel-snapshot -n 5`.

## Settings

Opened from the **Settings** button at the top of every page.

- **Interface language** — for everyone.
- **My profile** — once signed in: name, e-mail, profile, groups, when and
  how the session was opened, when it ends at the latest.
- **Open sessions** — administrators: who is signed in, how, on which
  address, since when, last activity, and **Close** to end someone else's
  session.
- **Sign-in journal** — administrators: sign-ins, refusals, sign-outs and
  fallback failures of the last 30 days.
- **Disks and mounts** — administrators: the disks and mount points the
  server sees, their size, their free space, and what AIStack already keeps
  on them.
- **Where AIStack's data lives** — administrators: where all of
  AIStack's data (histories, explications, graph, sessions, generated
  pages) lives, as one block. Choose another disk from the list: it
  holds only the local disks open for writing, with their free space,
  except the one the data is already on (no network share: the
  sessions database is not safe there). The data goes to `AIStack/data`:
  a dedicated `AIStack` directory at the root of the disk. AIStack refuses a disk without enough room,
  then records the choice and shows **the commands to run**, in order. It never moves
  anything itself. On a git installation the services are stopped, the
  data copied, `reports/generated` becomes a link to the new directory
  and the old one is kept as `reports/generated.avant-deplacement`;
  with Docker, the data is copied and `AISTACK_DATA_DIR` is declared in
  `.env`. The state turns to **done** once the services are restarted.

## Architecture

*Sign-in required.* The map of the infrastructure, regenerated by
`python -m aistack.cli.architecture_render`:

- the topology graph of the containers and their real dependencies
  (`depends_on:`);
- the external network topology and each machine's hardware;
- each machine's live state as reported by Beszel;
- the **real-time CMDB**: every declared HTTP endpoint, asked at generation
  time.

## Health Cockpit

*Sign-in required.* Regenerated by `python -m aistack.cli.health_render`.

The score out of 100 combines seven domains, each weighted per `OPS-0008`:
storage, services, backups and disaster recovery, GPU, restore tests,
persistent state (does every service that keeps data have a real backup
strategy?) and inventory gaps (declared services against containers really
discovered). A separate card gives the technical debt: each domain
with at least one debt finding takes 15 points off, once (`OPS-0008`),
and its findings are listed.
A service started only when needed is declared with `on_demand: true` in
`service_categorization.yml`: stopped, it is not counted as an inventory
gap.

A click on a score's badge ("to watch", "action required"), on the
console as in the cockpit, opens the **action plan**: what to do first,
domain by domain, ranked by what each action gains on the score, with
where to act (the file to edit, the command to run) and, for each
finding, the link to the AI assistant. Nothing is applied from it; it is
recomputed at every run of the cockpit.

Each finding gives its subject, its interpretation, the proposed fix and its
confidence. The **Diagnose with the AI assistant** link opens that finding in the troubleshooting
assistant, on the local network.

After a change that moves the score, regenerate the console and the Cockpit
together, so that they show the same figure:

```
python -m aistack.cli.console_render && python -m aistack.cli.health_render
```

## CPU priority

*Local network, sign-in required, saving reserved to administrators.* Each
container gets a class:

- **Ignored, left untouched** — no limit;
- **Throttled** — limited to little CPU (the default is shown at the top; a
  field changes it for this container);
- **Priority** — gets more CPU while active, with its activity detector
  (Jellyfin playback in progress, or sustained CPU use) and its normal and
  boosted limits.

**Save the classification** writes `resource_priority.yml`. The
`aistack-resource-priority-monitor` service then applies the limits: when a
priority application becomes active, throttled containers are limited; once
it is quiet again, after the grace window, everything goes back to normal.
Every decision is recorded and visible in the Time Machine.

## Sync to a device

*Local network, sign-in required, recording reserved to administrators.*
The **Selection UI** page lists, for every device paired with the server's
Syncthing (the phone, the laptop…), every content declared in
`./config/sync.yml`: music, photos, pictures, videos, films, series, books,
comics, manga, documents. For one content and one device:

- tick folders in the tree (search and *Collapse all* / *Expand all* help);
  a sub-folder of a ticked folder is included; excluded folders
  (`restricted`, `lost+found`…) are never offered;
- the **Capacity** card compares the selection with the device's quota,
  shared by all its contents (`quota_gb` in `sync.yml`);
- **Record the selection** records it; the executor on the server
  (`aistack-sync.timer`, every two minutes) applies it with hard links, on
  the content's own disk — no extra room taken —, and Syncthing sends it to
  the device; nothing comes back to the server;
- when the Syncthing folder does not exist yet, **Create and share the
  folder** adds it to Syncthing (send only) and shares it with the device:
  accept it on the device afterwards.

Install, once, on the server, from a copy of the repository: a
`.aistack-sync` folder at the root of each content disk, owned by the
account that owns the files, then the executor; the Syncthing container
must see each disk under `/data` (`/media/Music` → `/data/Music`…):

```
cd <copy of the repository>
for d in /media/Music /media/Photos; do        # your content disks
  sudo install -d -o "$USER" -g "$USER" "$d/.aistack-sync"
done
sudo cp deploy/systemd/aistack-sync.service deploy/systemd/aistack-sync.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-sync.timer
./run_sync.sh --list
```

The e-reader and USB keys come next (ADR-0022).

## Network discovery

*Local network, sign-in required, changes reserved to administrators.* The
list of SSH user names the network scan tries, in order, on every machine it
finds, to discover the Docker containers there. Add only real accounts you
control: the scan tries them unattended.

The scan itself runs from the server:
`python -m aistack.cli.network_docker_discover`.

To compare the restored backup with the running service, add
`--compare`: `python -m aistack.cli.sandbox restore wordpress --compare`.
The report shows, with no verdict, the rows per table and the files per
folder on the backup side and the live side, the biggest gaps first. A
backup from last night is always a little behind: you judge the gap. The
live side is only read (files on the host, counts in the container's
database with its own environment).

## Dock: updating a service the governed way

The services declared in `dock.yml` (WordPress, for instance) change
image only through the dock, from the console → *Dock* (local network,
signed in). The page shows, for each container, the image it runs and
whether a newer image is published for the same tag; it pulls nothing.

When an update is available, an administrator proposes it, writing why
(mandatory: it becomes the change's explication). An administrator
validates it — in production, someone other than the author. The
validated proposal is then taken by the dock's executor on the host:
a sandbox restore of the latest backup, a rehearsal with the new image,
then the change with the way back ready. A proposal can be rejected as
long as it has not started.

A governed service must no longer carry Watchtower's label: the page
reports those that still do. Remove it from their compose file.

The dock's executor runs on the host as a systemd service and takes
validated proposals one at a time. Install it once, as root:

```
cp deploy/systemd/aistack-dock.service deploy/systemd/aistack-dock.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now aistack-dock.timer
```

For each proposal, in order: preconditions (the container still runs
the original image, without Watchtower's label); a successful sandbox
restore less than 24 hours old, or one run now; the new image fetched
by its digest; the restore rehearsed with it; the previous image kept
(`aistack-dock/<container>:<proposal>`); the change applied with the
service's compose project; checks on the live service. A failure before
the change stops everything with nothing touched; a failure after puts
the previous image back and checks again. Every step shows on the page
with its duration and what it found. From the command line:

```
python -m aistack.cli.dock list
python -m aistack.cli.dock show <proposal>
journalctl -u aistack-dock -n 50
```

Once a proposal is executed, its why enters the Time Machine as the
explication of the container it changed (subject
`<compose project>/<service>`, for example `wordpress/wordpress`), with
its author, its outcome and the proposal's name. After the graph is
rebuilt, the change appears there as an activity tied to the people who
proposed and validated it, to the images before and after, and to its
explication.

## Going back to the image before an upgrade

When a service misbehaves after its image was upgraded (by Watchtower,
for instance), rehearse the rollback in a sandbox first:

```
python -m aistack.cli.sandbox rollback wordpress
python -m aistack.cli.sandbox rollback wordpress --container wp_app
```

The command finds the image each container of the recipe ran before its
last upgrade (the digest history), pulls it by its digest if it is no
longer on the host, restores the latest backup with it and checks it
like any restore. If everything passes, it prints the `image: …@sha256:…`
line to put in the service's compose file and the command to apply it.
Going back for real stays your act; an image pinned by its digest is no
longer upgraded by Watchtower, remove the pin once the problem is fixed.

## Troubleshooting assistant

*Local network, sign-in required, actions reserved to administrators.* The
list of real faults detected right now by the Health Cockpit and the CPU
watch. **Start →** opens a fault in four steps:

1. **the fault** detected;
2. **what AIStack knows of it**: the readings and declarations it cites,
   read just now — nothing generated;
3. **what you do**: the steps, the block to write and the file to write it
   in, the command that shows it is fixed. For the one fix AIStack knows
   how to apply in one click (declaring a container "throttled" in the CPU
   priorities), **Apply** writes it, then a new diagnosis checks it really
   worked. For a restore test, which you make yourself, **Record the
   result** keeps it with the scheduled tests (`pra/scheduled.jsonl`,
   without touching your `pra_tests.yml`) and checks the finding is gone;
4. **the AI's opinion**, optional: only if you click **Ask the AI's
   opinion** — a reasoning, an explanation and a suggestion, never a source
   of truth.

The question goes, with the facts of step 2, first to **Google Gemini** when
a key is declared, otherwise — or when Gemini does not answer — to the local
Ollama model. With Gemini the question **leaves your network**: host names,
paths, services, backup mechanisms (never a password); step 4 says so
before the click. To turn it on, create a key in Google AI Studio and enter
it in **Settings → API keys** (see below), or add it to `.env.web` then
`docker compose up -d`:

```
AISTACK_GEMINI_API_KEY=<your key>
```
 The model is chosen in `./config/ai_runtime.yml`
(the `gemini:` block); remove that block to keep everything on the machine.

Every AI reasoning is kept in the subject's history. **Need help opening a
terminal?** explains how to connect to the server.

An answer from the local AI can take several minutes: there is no need to
wait on the page. As soon as an answer is ready, a notice appears at the
bottom right of whatever page you are on (on the local network, signed in);
a click opens the answer, the cross closes it.

## API keys

*Administrators, from both addresses.* In **Settings → API keys**: every key and
credential AIStack's components read (Gemini, Gotify, Syncthing, Jellyfin,
Beszel…), declared in `api_keys.yml`. For each: where the value comes from
(entered here, `.env.web` or absent), its last four characters — never the
whole key —, a field to replace it, **Clear** and, when the service allows
it, **Test**. A value entered here is kept in the data directory
(`secrets/api_keys.json`, readable by AIStack only) and wins over `.env.web`;
cleared, the `.env.web` value comes back. Each key's line says when it is
taken into account (at once, at the vigil's next pass, when a container
restarts). Each key also says how to get it ("How to get it"). The sign-in secrets
(Pocket ID, local administrator) are not there: they stay in `.env.web`, or
in what the installation assistant kept.

## Time Machine

*Local network, sign-in required.* What AIStack observed, kept in a
provenance graph (PROV-O). The graph is rebuilt in full, on demand, from the
histories:

```
python -m aistack.cli.timemachine_rebuild
```

Until it has been built, every page says so and gives that command. Four
views, linked by the menu at the top of every page:

### Streams

One stream per history (CPU decisions, Docker observations, Docker events,
file drift, image digests, package inventories, AI reasoning…). A stream
opens the list of its instants; an instant opens everything the graph knows
about it.

### Tree

Network → Host → Stack → Container, read live from Docker and Compose, with
a search by name. **History** opens an element's node in the graph; **View
in ribbon** opens its chronology.

### Ribbon

Every recorded instant on a time axis, one lane per stream, filterable by
stream and by subject. A click or a drag opens the nearest instant; a group
of instants too close together unfolds into a list. The full list below is
paginated and grouped by stream.

### Explications

Every subject that has an explanation — the *why* — with the status,
confidence, author, validator, date and number of versions of its current
version. The **Status** filter shows the explanations to handle
(*Proposed*), validated or discarded; the search filters by name. A subject
opens its Why page.

### A node

A node's page shows three columns: the network tree, the subject's
chronology (with **Reconstitute at this instant** and **See the why**), and
the node's known facts with its provenance diagram.

### Reconstitute

What was known about a subject at a given instant, stream by stream: the
latest observation at or before that instant, or "nothing observed yet".
AIStack never restores anything from this screen.

### Why

Every version of a subject's explanation, from the oldest to the current
one, with its confidence, status, author, validator and, for a discarded
version, who discarded it and why. Explanations are written by
administrators, or imported at each rebuild of the graph from the AI's
answers and from the dated comments of `pra_tests.yml`, as proposals to
validate.

An administrator has three actions; each adds a version, none deletes:

- **Write** — a new text, starting from the current version; recording the
  same text twice is refused;
- **Validate** — confirm the current version, as a second author;
- **Discard** — set the current version aside, with a required reason.

The rules depend on the instance's **phase**:

| | Development phase | Production phase |
|---|---|---|
| A written text | is validated as recorded, in your name | waits for another person's validation |
| Validating one's own text | allowed | refused |
| Deleting a subject's versions | `python -m aistack.cli.explications_admin purge <subject>` | impossible |

If someone changed the explanation since your page was opened, your action
is refused and the page says so: read the current version, then try again.
The graph sees each action at the next `timemachine_rebuild`.

## Setting up a new installation

A new installation runs with Docker, in two stages: a script lays the
base on the server, then the **installation assistant**, in the
browser, asks for everything else, one step after the other. No file
needs editing by hand.

### With Docker

**Before you start.**

- A Linux server of the Debian family: Debian, Ubuntu, Linux Mint or
  LMDE. Any other system gets the list of what to install, and the
  script stops.
- Your usual account, with `sudo`. Not `root`.
- To sign in from outside with Pocket ID (passkeys): a domain name, an
  HTTPS reverse proxy (Nginx Proxy Manager, for example), and the router
  forwarding ports 80 and 443 to it. Without them, only the fallback
  administrator signs in, from the local network.

**1. The script.** On the server, with the version to install in place
of `<version>`:

```
curl -fsSLO https://raw.githubusercontent.com/bigbrother1969-bis/AIStack/v<version>/scripts/install.sh
bash install.sh --dry-run      # says what it would do, changes nothing
bash install.sh --version <version>
```

It reads first, then asks before each change:

1. **the system**;
2. **Docker and Docker Compose**, from Docker's repository, when
   missing; your account is added to the `docker` group;
3. **AIStack's directory**, `/srv/aistack` (or the one given with
   `--dir`): `docker-compose.yml`, `.env`, `config/`, `data/`, `.env.web`;
4. **the prerequisites**, each optional, each in its own directory
   `/srv/<name>`: **Pocket ID** (it asks for the domain name), **Gotify**
   (notifications), **Syncthing** (sync to devices) and **Ollama** with
   the `qwen2.5:3b` model (the local AI, standing in for Gemini);
5. **AIStack started**, then the assistant's address.

The script never prints a secret: the ones it creates go to a file
readable by you only, and it says which. Run again, it redoes only what
is missing.

**2. The installation assistant.** The script ends with an address like
`http://<server address>:8186/setup/open?token=…`: open it from a
computer on the local network. The token it carries opens the assistant,
and nothing else; it stays valid until the assistant is finished. Lost
the address? On the server:

```
cd /srv/aistack
docker compose exec web python -m aistack.cli.setup_token
```

Six steps, each saved from its page:

1. **The host**: the server's name on the local network (its IP address
   if the name does not answer from another computer), the public port
   (8183), the local-network port (8186) and the phase. Keep
   **Development** during the installation.
2. **The public address**: the domain name, the reverse proxy and the
   two names, `aistack.<domain>` and `id.<domain>`. The page then gives
   the two hosts to create in the reverse proxy, with the address and
   port each forwards to, and checks that they answer.
3. **Signing in**: the procedure in Pocket ID (the first account at
   `https://id.<domain>/setup`, the `aistack_admins` group, the OIDC
   client and its **four addresses**, which the page writes for you),
   then the client's ID and secret, and the **fallback administrator**'s
   password. The secret is never shown again; the password is hashed,
   never kept in clear.
4. **Storage**: `/media`, `/srv` and `/opt` are always read; tick the
   server's other disks, or type other folders (one per line). AIStack
   reads them, read-only, at the same path.
5. **API keys**: each key with how to get it (Gemini, Gotify,
   Syncthing…), **Test** to check it. None is required.
6. **The check**: each prerequisite is asked once (Gotify sends a test
   message to your phone); what does not answer is said, with what is
   lost without it. **Finish the assistant** deletes the token.

**3. Restart and sign in.** The last page gives the command:

```
cd /srv/aistack
docker compose up -d --force-recreate
```

Then sign in with Pocket ID at the public address, or, from the local
network, with the fallback administrator (`/login/local`). In
**Settings**, your profile must read **Administrator**. The rest — the
topology, the backups, the console's links — is declared as you go, in
`./config`.

**What the assistant writes, and where.** The declarations in `./config`
(`instance_config.yml`, `authentication.yml`, `volumes.yml`, which
`docker compose` reads through the `COMPOSE_FILE` line of `.env`); the
secrets in the data directory, readable by AIStack only
(`secrets/sign_in.json` for signing in, `secrets/api_keys.json` for the
API keys). Afterwards, the declarations are edited in their files, the
API keys in **Settings → API keys**. Another folder to read: add it to
`./config/volumes.yml`, then `docker compose up -d`.

While a required declaration keeps the reference host's values, **every
page shows "⚠ To configure"** at the top: that link opens the **First
start** page (`/setup`), which says what is still to declare and, on the
local network, leads to the assistant while it is open.

When a new version changes a shipped declaration: a copy you never
edited follows the new version at start; a file you edited, or put there
yourself, is never touched, but **Settings → Shipped declarations** shows
the difference and the command that takes the shipped version, until you
click "Seen, I keep my file".

**What a Docker installation does not run yet.** Four executors work
on the host itself, started by systemd from a copy of the repository
(`deploy/systemd/`): the Dock (governed updates), the scheduled restore
tests, the executor of the sync to devices and AIStack's nightly backup.
`install.sh` does not install them: without them, those screens show and
record, but nothing is applied on the host. The Architecture page and
the Time Machine's graph are made by the vigil at its first pass.

The `web` service has a healthcheck: `docker ps` shows it `healthy`
when the application answers on the local-network port. A dashboard
reading Docker (Homepage, for example) then shows "healthy" on its
tile, as long as the tile names the container `aistack-web` (in
Homepage: `server:` and `container: aistack-web`).

### From the git repository (development)

To work on AIStack itself, without Docker. The details are in the *How
to install* section of the repository's README. In order:

1. **Prerequisites**: a Linux host with systemd, Python 3.13, git, an
   OpenID Connect provider (Pocket ID) reachable over HTTPS, and a
   reverse proxy with TLS for the public address. Optional: Ollama (AI),
   Syncthing, Beszel (metrics).
2. **The code**: clone the repository into `/srv/aistack`, create the Python
   environment (`python3.13 -m venv .venv`, then
   `.venv/bin/python -m pip install -e ".[dev]"`), and check that `pytest -q`
   passes.
3. **The declarations**: under `src/aistack/*/definitions/`, at least the
   host name and the two ports (`instance_config.yml`), the provider's
   address and the public address (`authentication.yml`), the topology, the
   network to scan and the console's links. Keep `phase: development` while
   setting up.
4. **The identity provider**: a group named exactly `aistack_admins` (its
   *name*, not its display name), a confidential client with PKCE and **four
   addresses** — the two callback URLs (`/auth/callback`) and the two
   after-logout URLs (`/console.html`), for the public and the local-network
   address, written letter for letter.
5. **The secrets** in `.env.web`, without displaying them: the client's ID
   and secret, then the fallback account's password with
   `python -m aistack.cli.web_admin_password >> .env.web`; then
   `chmod 600 .env.web`.
6. **The services**: adapt the user and path in the units under
   `deploy/systemd/`, copy them to `/etc/systemd/system/`, then
   `systemctl enable --now` `aistack-web` and the collectors.
7. **The reverse proxy**: publish **only** the public port (8183); never the
   local-network port.
8. **First pages**: `architecture_render`, `health_render`, `console_render`,
   the explanation imports, then `timemachine_rebuild`.
9. **Check**: open the local-network address and sign in; in Settings, your
   profile must read **Administrator**.

### Moving to production

Once other people use AIStack: `phase: production` in
`instance_config.yml`, then restart AIStack (`docker compose restart`,
or `sudo systemctl restart aistack-web` on a git installation). A second
person then validates the Explications, and nothing is ever deleted.

## Backing up and restoring AIStack

AIStack backs itself up every night at 03:00, hot, stopping nothing:
`scripts/backup_aistack.sh`, run by the systemd timer
`aistack-backup.timer`. The archive goes to `/media/BACKUP/AIStack/`
(readable by you only, kept 30 days) and holds the data (except the Time
Machine graph, which is rebuilt), `./config` and the `.env` files,
secrets included.

Setting it up, once, on the server (as root):

```
install -d -o <user> -g <user> -m 700 /media/BACKUP/AIStack
cp deploy/systemd/aistack-backup.service deploy/systemd/aistack-backup.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now aistack-backup.timer
```

The Health cockpit's Backup/DR domain reports a missing backup, or one
older than 2 days.

**Testing a restore**, without touching the installation in service:

```
scripts/restore_aistack.sh /media/BACKUP/AIStack/aistack-<date>.tar.gz /tmp/aistack-restore
```

The script restores into a new directory, checks the session database and
the explications, then prints the command that rebuilds the Time Machine
graph from the restored files, in a throwaway container with no network.
If it succeeds, record the date and the duration in `pra_tests.yml`
(service `aistack`). Putting a restored copy back in service stays a
manual act.

Simpler: `python -m aistack.cli.sandbox restore aistack` does all of this
in a sandbox (next section), also starts the application on the restored
data and measures the recovery time. The environment files (secrets) are
restored and counted, never given to the sandbox: sign-in is not
available there, the console is what is checked.

## Testing a service's restore in a sandbox

For the services that have a recipe (WordPress, AIStack itself, Nextcloud and Immich), a command
on the host restores the latest backup beside the running service, never
in its place:

```
cd <AIStack directory>
source scripts/dev-env.sh
python -m aistack.cli.sandbox recipes
python -m aistack.cli.sandbox restore wordpress
```

The command runs on the host, from a checkout of the repository (git
installation, `scripts/dev-env.sh`): it needs Docker and, for Immich,
`duplicity`. A Docker-only installation does not have it.

The sandbox has its own internal Docker network (no Internet, no access
to the services, no published port), its own containers
(`aistack-sandbox-…`) and its own throwaway passwords. It reuses the
images of the running containers and reads nothing else from them. The
restored files go to the local disk (`run_root` in `sandbox.yml`); the
command checks the free space first and refuses when it is short. At the
end, success or failure, everything is removed except the report,
written to the data directory, under `sandbox/`.

The command prints each step, each check, the measured recovery time and
the entry it proposes for `pra_tests.yml`. It does not write it: copy it
if you agree with it. For Nextcloud and Immich, the whole database is
restored; for Immich, a few photos of the external library are taken
back from the Deja Dup backup and compared with the checksum the database
keeps of them. What no backup holds is said in the report. If a run was
interrupted,
`python -m aistack.cli.sandbox cleanup` removes what it left.

### Scheduled restore tests

Every Sunday morning, after the night's backups, the timer
`aistack-pra.timer` runs this test again for every service that has a
recipe and was not tested in the last six days. The outcome is
**recorded by AIStack** in the data directory (`pra/scheduled.jsonl`)
and counts in the Health cockpit's DR tests domain: a success refreshes
the service's date, a failure becomes a finding until the next
successful test. `pra_tests.yml` stays your file: AIStack never rewrites
it, and keeps for each service the more recent outcome of the two. The
test waits for the Dock to finish, and the Dock waits for the test.

Install, once, on the host (as root):

```
cd /srv/aistack/AIStack
cp deploy/systemd/aistack-pra.service deploy/systemd/aistack-pra.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now aistack-pra.timer
```

To run a test now and see the outcomes:

```
./run_pra_schedule.sh wordpress
./run_pra_schedule.sh --all
./run_pra_schedule.sh --list
```

## Vigil and notifications

The vigil renders the Health cockpit and the console again every 15
minutes, and sends to **Gotify** what changed since its previous pass:
- a silent host (its collector no longer writes);
- a failed restore test;
- the health going down, with the new findings;
- the Dock: an update proposed and waiting for your validation, then
  applied, rolled back or failed.

Each event is said once: a finding that stays is not repeated. The
events of one pass go out as one message; a silent host, a failed test
or a rollback make it ring. The first pass only notes what is already
there.

In Gotify, create an "AIStack" application and copy its token; add to
`.env.web`, without displaying them:

```
AISTACK_GOTIFY_URL=https://gotify.<nom_de_domaine>
AISTACK_GOTIFY_TOKEN=<the application's token>
```

With Docker, the vigil is the `vigil` service: `docker compose up -d`,
then `docker compose exec vigil python -m aistack.cli.vigil --test` for
a test message and `docker compose logs -f vigil` to follow it. In a
git installation: `deploy/systemd/aistack-vigil.service`. Without these
two variables the vigil still runs, and says notifications are off.

## Restart after boot

When the machine starts, dozens of containers start at once. A few come up
"running" but unusable: a program stuck at initialisation, or a container
sharing another one's network (`network_mode: container:…`) whose network
has been replaced since. Docker's restart policy sees nothing, since
nothing fell over. The `restart-watch` service finds them and restarts
them in the order their dependencies need.

A container is judged stuck by one of four signs: its healthcheck says
"unhealthy"; it shares the network of a container started after it; with
no healthcheck, the probe you declared for it gets no answer; or it was
left stopped though its restart policy (`always` or `unless-stopped`)
says it should run.

That last case is an `apt upgrade` or a start that stopped containers:
only a container that stopped within 5 minutes after the watch began is
restarted. A container started on demand (`restart: "no"`) is never
touched, nor one you stop while the watch is running. To keep an
`unless-stopped` container stopped, give it `docker update --restart=no
<name>` or put it under `never`.

An `apt` that installed, upgraded or removed packages can also stop
containers with nothing restarting. The watch then reads the apt run in the
host collector's records (the machine of `hosts.yml` that carries this
host's name) and reopens its 30-minute window: it restarts, the same way,
the containers stopped during the apt or within 5 minutes after it. The
collector passes every 15 minutes: allow up to a quarter of an hour before
it opens.

Safeguards: the watch acts only for 30 minutes after it starts (which
follows Docker's start), only on a container seen stuck two passes in a
row, at most twice an hour per container. It restarts one container after
the other, each only once the previous one answers; if one does not come
back, it stops there and tells you through Gotify. Outside the window it
writes down without acting.

The "Restart after boot" screen of the console shows the window, the
stuck containers and the decision journal. The settings (window,
attempts, containers never touched, imposed order, probes) are in
`./config/restart_watch.yml`. To see what it would do without restarting
anything: `docker compose exec restart-watch python -m
aistack.cli.restart_watch --once --dry-run --ignore-window`. On a git
installation: `deploy/systemd/aistack-restart-watch.service`.

## New arrivals

When you add a container, AIStack already sees it as an inventory gap in
the Cockpit. The vigil now tells you through Gotify, and the console
screen *Nouveautés* (“New arrivals”) proposes it.

The vigil, which passes every 15 minutes, announces a container that no
service declares, once, when it has seen it on **two passes in a row**: a
container that lives a few minutes is never announced. At its very first
pass it only notes what is there: the containers undeclared on the day of
the installation are not news, they stay listed on the screen.

The screen shows each container waiting (where it runs, its image, its
ports, whether it asks for the GPU) with a prefilled form: the name, the
category (an existing one, or a new one) and a description. **Declare**
adds the service to `./config/service_categorization.yml` without touching
the rest of the file (your comments and layout stay) and keeps a dated
copy beside it (`service_categorization.yml.avant-arrivals-…`). If the
file has a shape the screen cannot edit (a category with `services: []`),
it says so and changes nothing. **Ignore** sets the container aside; it is
taken back from the “Set aside” list. Only an administrator can write.

A machine that answers SSH, runs Docker and is declared nowhere is
proposed the same way, with the lines to add to `hosts.yml` once the
collector runs on it (see “Traceability of the hosts”). It is never added
with a click: without a collector it would be a silent host. A machine
already traced is recognized by `address:` in `hosts.yml`; “Already known”
sets the others aside.

The machine scan is **off**: it tries every declared SSH user against
every machine of the network, which is an action. For the vigil to run it,
set for instance `machine_scan_hours: 24` in `./config/arrivals.yml`; the
image needs `nmap` (shipped since this version, rebuild the image) and the
key named in `network_discovery.yml` must be readable inside the
container. You can also run it by hand: `docker compose exec vigil python
-m aistack.cli.network_docker_discover`. The machines found by the
**first** observation that holds any are the baseline: they are not news.

Settings in `./config/arrivals.yml`: `confirm_passes`, `machine_scan_hours`,
`ignore` (containers never proposed) and `known_hosts` (known addresses).

## Disk budget of AIStack's data

AIStack's data (the data directory: history, the Time Machine's graph,
the collectors' records) has a budget declared in
`./config/data_budget.yml`: 2 GB by default. The Health cockpit has an
**AIStack's data** domain: a finding at 80 % of the budget, with the
number of days before it is reached at the pace of the last seven days,
and an urgent finding past it, which the vigil sends to Gotify.

Every day, the vigil **compresses** the observations older than 90 days
(`compress_after_days`) of `history`, `docker-diff` and `docker-events`,
in place: nothing is deleted, AIStack reads them as before and the Time
Machine rebuilds the same graph.

```
docker compose exec web python -m aistack.cli.data_budget
docker compose exec web python -m aistack.cli.data_budget --compress --dry-run
docker compose exec web python -m aistack.cli.data_budget --compress
```

## Traceability of the hosts

What changes on the hosts themselves — the server, and the other
machines you follow —, not in their containers, enters the Time Machine:
- packages installed, upgraded or removed (dpkg, apt), dated by the
  hosts' own logs;
- the files of `/etc`, of `/usr/local/bin` and `/usr/local/sbin`, the
  crontabs, and the compose and `.env` files of the projects under
  `/srv` and `/opt`;
- systemd units enabled or disabled.

Of a file, AIStack keeps its size, mode, owner and a fingerprint made
with a key of the host's own, **never its content**. At the first run,
the package history still in the logs is taken in, about eight months.

The collector is one file, run on each host as root every 15 minutes:
it only reads, has no network, and writes only to its directory.
Installing it on the server, from a copy of the repository, for a host
named `server` whose records go to AIStack's data directory
(`/srv/aistack/data` with Docker):

```
cd <copy of the repository>
OUT=/srv/aistack/data/hosts/server
install -d -m 0750 "$OUT"
sudo install -m 0755 src/aistack/host_collector.py /usr/local/sbin/aistack-host-collector
sudo cp deploy/host-collector/aistack-host-collector.service deploy/host-collector/aistack-host-collector.timer /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/aistack-host-collector.service.d
printf '[Service]\nEnvironment=HOST=server\nEnvironment=OUTPUT=%s\nReadWritePaths=%s\n' "$OUT" "$OUT" \
  | sudo tee /etc/systemd/system/aistack-host-collector.service.d/host.conf
sudo systemctl daemon-reload && sudo systemctl start aistack-host-collector
journalctl -u aistack-host-collector -n 5 --no-pager
sudo systemctl enable --now aistack-host-collector.timer
```

Then declare the host in `./config/hosts.yml` (`server:` with
`directory: hosts/server`). On another machine, the same three files
(copied with `scp`) and a directory the server reads, an NFS-shared disk
for instance, declared in `hosts.yml` by its absolute path. What should not be followed (a file that
changes on its own) goes into `/etc/aistack-host-collector.conf`
(`ignore = <path>`), as does what should be followed as well
(`watch = <directory>`, `glob = <pattern>`).

To see where each host stands — last run, events by kind, a silent host
(no run for an hour) or an unreadable one (a shared disk not
mounted):

```
python -m aistack.cli.hosts
python -m aistack.cli.hosts --last 10
```

Once the graph is rebuilt
(`docker compose exec web python -m aistack.cli.timemachine_rebuild`),
the Time Machine's ribbon has a **Hosts** group: one lane per host, one
mark per event; an event's node says what changed (versions, a unit's
state, an apt command line, what changed of a file: size, mode, owner,
content).

A silent host is also a finding of the Health cockpit, in the **Hosts**
domain: it counts in the score, appears in the action plan and opens in
the troubleshooting assistant. The delay is set in `./config/hosts.yml`
(`silent_after_minutes`).

## Comparing the local AI engines

`python -m aistack.cli.ai_compare --engine ollama@127.0.0.1:11434/qwen2.5:7b --engine 'openai_chat@127.0.0.1:18095/olala?effort=low&label=Olala'` asks each engine, one at a time, what the Security page asks, on the worst findings of the last report (`--finding` to name some, `--max` to change how many), and writes a markdown report under `ai-compare/` of the data directory: time, answer and a few automatic flags (a "vous" where the page uses "tu", the word "owner", a command that modifies, an empty answer). `--dry-run` asks nothing. Nothing is changed on any machine. Reading and choosing the engine is up to you.

## Security assessment

`python -m aistack.cli.security_assess` (or `docker compose exec web python
-m aistack.cli.security_assess`) says what the host exposes: the ports
that listen on every interface, who owns them, and — once the firewall
snapshot is installed — from where each can be reached. It only reads. It
exits with 1 when a finding is to be fixed or urgent. `--propose` prints
the `declared_ports` block for `security.yml` and applies nothing.

Declare what is yours in `security.yml` (`declared_ports`: port and
purpose); a declared port is no longer reported. Sensitive ports (SSH,
shares, databases) are best left undeclared until you have read what the
firewall lets in.

The container cannot read the firewall, so a small unit on the host
writes it, every ten minutes, where AIStack reads it. It changes no rule.
Install it once (as root):

```bash
sudo install -m 0755 src/aistack/firewall_snapshot.py /usr/local/sbin/aistack-firewall-snapshot
sudo cp deploy/firewall-snapshot/aistack-firewall-snapshot.service deploy/firewall-snapshot/aistack-firewall-snapshot.timer /etc/systemd/system/
sudo install -d -o <owner> -g <group> <data>/security-host   # the account AIStack reads its data as
sudo mkdir -p /etc/systemd/system/aistack-firewall-snapshot.service.d
# host.conf there: [Service], Environment=OUTPUT=<data>/security-host and ReadWritePaths=<same>
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-firewall-snapshot.timer
```

`<data>` is the directory behind `reports/generated` (`./data` unless
Settings moved it). A snapshot older than two hours is not used; the
report says so.

Refusals (T3b): each run also asks the counters (`iptables-save -c`) and
appends to `firewall-refusals.jsonl`, kept seven days, how many packets
were refused by `DOCKER-USER` (from outside the LAN and the VPN, to a
published port), by the default policy of `INPUT`, by ufw and by other
chains. The report adds them up over `refusal_window_hours` (24) and says
how many, never who: a counter holds no address. Counters start again at a
reboot or a rule reload, which the report takes into account. An unit
installed before this version only needs its script copied again (the
`install` line above). `refusal_watch_per_hour` in `security.yml` ships at
0, so the figure stays information until you have seen the usual one and
set a threshold above it.

Logs (T3c): a third unit, `aistack-host-logs`, counts what the host's logs
say about who tried to get in, over the last 24 hours and by kind of network
(the LAN, the VPN, outside): SSH logins that failed, `DOCKER-USER` packets
that were refused and logged, and, where Nginx Proxy Manager keeps its logs
on the host, the requests by status class per virtual host, the probes (`/.env`,
`/.git`: nobody but a scanner asks for them) and the application paths
(`wp-login.php`, `xmlrpc.php`), with how many of each were answered with a
success (2xx). A probe that a virtual host answers with a success is a finding
to watch whatever the threshold (a host that answers 200 to every path, a
single-page application, is accepted by name under `accepted_proxy_hosts`). It writes
counts only, never an address, a path, a user name or a log line. Install it
like the host hygiene:

```
sudo install -m 0755 src/aistack/host_logs.py /usr/local/sbin/aistack-host-logs
sudo cp deploy/host-logs/aistack-host-logs.service deploy/host-logs/aistack-host-logs.timer /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/aistack-host-logs.service.d
# host.conf there: OUTPUT and ReadWritePaths (the same folder as the firewall snapshot),
# AISTACK_LOGS_VPN (the VPN's network) and, with a proxy on the host, AISTACK_LOGS_NPM
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-host-logs.timer
```

On another host the output is `/var/lib/aistack-hotes/<host>/security`, as for
the host hygiene. The figures are information until you set
`ssh_failed_outside_watch` and `npm_scans_outside_watch` in `security.yml`
above the usual figure of the report; then the figure from outside, or from an
unknown origin, is a finding to watch. A log source that cannot be read is a
finding, not a quiet host.

Alerts (T4a): the vigil runs the assessment at each pass (15 minutes) and
reads the report it has just written. A finding **to fix** or an **urgent** one
is told at once on Gotify (urgent rings), once while it stands; one that goes
and comes back is told again. The findings **to watch** go in one message a
day, at `digest_hour` (8) in `digest_timezone` (Europe/Paris), with how long
each has stood, and only when there are some; one that appears after that hour
waits for the next day. The day's message also says when the report has not
been redone for more than three hours. The first pass after the update only
notes what is there.

Your own changes: `python -m aistack.cli.security_window --for 2h` opens a
**maintenance window** (4 hours at most, `window_max_hours`), `--show` says
whether one is open, `--end` closes it; it closes by itself and says so once.
While it is open, the drift of files and units is counted and not told,
whatever its severity but urgent; the rest (an open port, a secret, failed
logins, the proxy) is told as usual. A finding held back that way is told when
the window ends if it still stands. Openings and closings are kept in
`security-window.jsonl`. It changes nothing on any host: a false alert costs a
message, never an outage.

Series: at each pass the vigil appends a line to `security-series.jsonl`
(findings by severity and by area, ports, firewall refusals, SSH attempts, the
proxy's probes and application paths, drift, pending updates): counts, never an
address, a path or a content. `series_days` (90) sets how many days are kept.
They feed the graphs of the Security page. A report that was not
redone is not appended twice: a gap, not a flat line. The image must be rebuilt
(`docker compose build && docker compose up -d`).

The Security page (T4b): the console's **Security** card (local network only)
shows a badge when a finding **to watch** or worse stands that no maintenance
window holds back. The number counts them; the colour is the worst one's
(yellow to watch, orange to fix, red urgent) and its word is written in the
badge; no badge means nothing to look at. The page `/security/` lists the
findings under *Possible attacks* (logs, refusals, changes of files and
services) and *Vulnerabilities* (open ports, containers, updates, images,
file rights), the sources the watch could not read, the maintenance window
(open it for 30 minutes to 4 hours, or close it, from the page) and graphs
over 24 hours, 7 or 30 days. A hole in a curve means a source was not read.
Each finding has a sheet: what it means, how to check it with read-only
commands, what to do in general: text written by hand, the same for
everyone. On your click, the **local** AI (the Ollama model of
`ai_runtime.yml`, never Gemini) explains and suggests; it receives only the
title, the severity and a few cut evidence lines, nothing leaves your
machine, and nothing it says is ever run: read a command before you copy it.
The page needs the web application rebuilt
(`docker compose build && docker compose up -d`), and the card needs an entry
in your `config/console_links.yml` if you keep your own copy.

The web application, the one service with a public listener, holds no
Docker socket: `docker-compose.yml` has it read Docker through
`docker-proxy`, a read-only proxy on the host's loopback
(`127.0.0.1:2376`; `AISTACK_DOCKER_PROXY_PORT` moves it). It refuses
every write with an error 403. The other services keep the socket; the
report lists them under `accepted`, and `aistack-docker-proxy` with
them. A reader of the proxy still sees each container's environment
variables.

A second unit does the same for the host's packages and the rights of
the files that hold secrets, every hour. It reads (`apt-get -s` plans and
changes nothing; only the mode, owner and group of each file are read,
never its content) and changes nothing:

```bash
sudo install -m 0755 src/aistack/host_hygiene.py /usr/local/sbin/aistack-host-hygiene
sudo cp deploy/host-hygiene/aistack-host-hygiene.service deploy/host-hygiene/aistack-host-hygiene.timer /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/aistack-host-hygiene.service.d
# host.conf there: [Service], Environment=OUTPUT=<data>/security-host and ReadWritePaths=<same>
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-host-hygiene.timer
```

A security update that waits, a reboot required for more than
`max_reboot_pending_days`, package lists older than `max_apt_age_days`, and
a secret file a group can reach are findings to watch; a secret file any user
can reach is to fix. `accepted_files` in `security.yml` accepts a file by path.

Drift (T3a): the report also reads what the host collectors of `ADR-0020`
saw change in the last `drift_window_hours` (24) on each traced host. A
change to a sensitive path (accounts, sudo, SSH, firewall, VPN, UPS, tunnel,
`/usr/local`, scheduled jobs) or a unit newly enabled is to watch, unless an
apt run on the host explains it; a printer queue, the hardware clock and
`*.dpkg-new` files are counted, and `accepted_drift` in `security.yml`
accepts paths you change on purpose. The finding names the path and what
happened to it, never a content. Nothing is installed for it.

On the other hosts the same unit sends nothing by itself: it writes in
the folder of that host's collector, under `security`
(`OUTPUT=/var/lib/aistack-hotes/<host>/security`, and the same path as
`ReadWritePaths`), and the push of the hosts' records (every 15 minutes)
brings it to the MSI. The report then names each finding with its host. A
snapshot older than 25 hours is set aside and the report says so; the host
may simply be off. A host with no `security` folder is not reported.

## Start-up checks

After a reboot you run the same controls by hand. AIStack is taking them over
in slices (`ADR-0032`); the first one installs a small unit on the host that
writes the facts those controls read: when the host started, the failed
units, the mounted file systems, each container with its state and health,
the rules of `DOCKER-USER`, the KVM modules, how the previous run ended, the
UPS and the HTTP status of the probes you declare. It writes **facts only**,
never a verdict, and no address, URL, user name or log line; a probe is
written under its label. Its commands are a closed list in the script, none
through a shell, and it changes nothing on the host. The checks and the
indicator of the health strip come in the next slices; until then the file
is read by nothing, so installing the unit is harmless.

```
sudo install -m 0755 src/aistack/boot_facts.py /usr/local/sbin/aistack-boot-facts
sudo cp deploy/boot-facts/aistack-boot-facts.service deploy/boot-facts/aistack-boot-facts.timer /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/aistack-boot-facts.service.d
# host.conf there: OUTPUT and ReadWritePaths (a folder of its own, e.g. <data>/boot-host),
# and, if you want them, AISTACK_BOOT_UPS (the UPS name for upsc) and AISTACK_BOOT_PROBES (label=url)
sudo systemctl daemon-reload && sudo systemctl enable --now aistack-boot-facts.timer
sudo systemctl start aistack-boot-facts.service && journalctl -u aistack-boot-facts -n 5
```

A source that cannot be read (Docker, the firewall, the UPS) says so in the
file under `sources`; it is never taken for a healthy host.

The checks themselves are run by `python -m aistack.cli.boot_check` (from the
installation folder, as the user who owns AIStack): it reads the facts, judges
them against `boot_checks.yml` and writes `boot-check.json` in
`reports/generated`. A control you declared nothing for is *skipped* and says
so; one whose source did not answer is *unknown*; neither is a pass. Before
`settle_minutes` after the start, what fails is *pending*, not an anomaly. The
exit code says how the start looks (0 well, 1 to watch, 2 to fix, 3 not
judged). `--suggest` prints what the facts say as a declaration (containers,
mounts, `DOCKER-USER` rules, probes) to copy into your `boot_checks.yml`; read
it first, since AIStack never guesses what a healthy start is.

**The indicator and the page.** The vigil runs these checks at every pass
(every 15 minutes). In the health strip of the console a signed-in person
sees one more badge: *Start: all well for 5 h 12* while every control passes
now (the time is counted from the start of the host, and is right at each
load), followed by *(n not declared)* when some controls have nothing declared
to compare with and are therefore not checked, *being checked* during the settling minutes, *n to watch* or *n to
fix* in amber or red when controls fail, and *not judged* (grey) when there is
no verdict, the facts are missing or the last check is old: a green that stopped
being renewed is never shown. It opens the **Start-up checks** screen (local
network only): each control and its result, the names behind it (the
containers missing, the units failed), and the incidents since the start. An
incident that has resolved stays listed, marked *resolved*, until the next
start, so a green badge does not hide what happened. Without a session the
badge keeps its plain label and says nothing about the state. Nothing is
sent to Gotify at this stage.

**Uptime Kuma.** With its address and an API key entered in Settings
(*Uptime Kuma — address* and *API key*; in Uptime Kuma: Settings → API Keys),
the checks read the state of its monitors with one request on `/metrics` and
show them as one more control: a monitor that is down is to watch, and so is
one of `expected_monitors` that is missing. Uptime Kuma does not publish a
paused monitor, so a paused one counts as missing. Without the address and the
key the control says it is not connected. Note that once Uptime Kuma has a first
API key it no longer accepts the user name and password on `/metrics`.
`boot_check --suggest` prints `expected_monitors` from what it reads.

**Disk health (Scrutiny).** With Scrutiny's address entered in Settings (*Scrutiny — address*, for example `http://127.0.0.1:8110`; no key), the checks read the disks' SMART readings (a few read requests) and show a "Disk health" control. A **SMART failure** is to fix; a critical attribute above zero (reallocated, pending or uncorrectable sectors, spin retries) is to watch. The rest is said without alerting: the disks that only Scrutiny's statistics flag and, if you declare `disk_old_hours`, the old disks. Counters such as CRC errors only count when they grow: a history will say so later. A disk archived in Scrutiny is not judged; a disk is known by its WWN, not by `sda`, and Scrutiny's `smart_support` field, false even for disks it reads, is not used. A report older than `disk_report_hours` (36 by default; Scrutiny reads once a day) or a disk without attributes is "not read", never healthy. Without the address, the control says it is not connected.

**Machines (Beszel).** With Beszel's read-only account already entered for the Architecture page (*Beszel — e-mail address* and *password*, in Settings), the checks list the machines the hub watches and show a "Machines (Beszel)" control. A machine Beszel calls **down** is to watch; so is a machine whose disk or memory use reaches `system_disk_percent` or `system_memory_percent` (90 % by default) or whose temperature reaches `system_temperature_celsius` (80 °C). These limits are yours, in `boot_checks.yml`, and how much each finding weighs (`system_down`, `system_pressure`) is set in `severity`. A paused or pending machine is not judged; a value Beszel does not send is not judged either, and a machine with no reading at all is "not read", never healthy. For a machine called "down", the detail says since when Beszel has received no measure ("no reading since 2026-11-26 12:50 UTC"), read from the history of its measures and not from the date of its record, which your edits change. The CPU is not judged: a single instant says nothing of a start. Without the account, or if Beszel's address is not declared, the control says it is not connected.

**Disk trend.** From what Beszel measured (the used space of each machine's system disk, every 8 hours, about 27 days kept), the checks take the median of the day-to-day growth over the last 14 days (so a copy that jumps the disk once or twice is not a trend) and derive a rate (GB per day) and the days before the disk is full. A machine whose disk would be full within 30 days is *to watch*, with its rate and the room left. With less than 7 days of measures, or measures that are too old, the line says "not read", never "all well". Only the system disk of a machine Beszel follows is seen: a data disk Beszel does not follow is not in it. The days are set by `disk_full_days`, `disk_trend_days` and `disk_trend_min_days`, the weight by `disk_full_soon`.

**Data disks.** What the machine mounts under `/media` or `/mnt` is read without any declaration (the system disk is Beszel's, above). One sample of each disk is kept about every 7 hours for 60 days, and the line says how many disks are at 90 % or more and how many would be full within 30 days (the same trend as above, with "without enough history" for the first 7 days), with the room left for each. The per-disk thresholds declared for storage (OPS-0005) keep working next to it; `data_disk_full: ignore` in `severity` leaves the percent to them. Settings: `data_disk_percent`, `usage_points` (to name the disks yourself) and `usage_days`.

**Copies and restore tests.** A backup nobody looks at is a hope. The host unit is told where each copy of the machine lives (`AISTACK_BOOT_COPIES` in its `host.conf`, `label=/absolute/path`, comma-separated: a backup folder, the rescue image, the folder of snapshots; for a folder the newest entry directly inside counts; `label=timeshift:/var/log/timeshift` reads the logs of Timeshift, which mounts its disk only while it runs, for the last run that says it saved a snapshot) and writes only when its newest file was made, never its name or its size. Here you declare, for each label, the most days that may pass (`copies: {rescue-image: 9, snapshots: 3}`): an older copy is late (to watch), a path with nothing in it is missing (to fix), a label the host does not report is *not read*, never fine. The restore tests you recorded in `pra_tests.yml` (OPS-0009) are read in the same place: a test that failed is to fix, one older than its limit or never done is to redo. Nothing is declared by default, so both controls are skipped until you do. A job that failed outright is already caught by the failed units.

**Certificates and domains.** A certificate that expires unnoticed takes a site down on a Saturday, and a domain that lapses takes everything with it. Declare what you serve and what you rent: `certificates` lists hosts (`www.example.org`, or `host:8443`; AIStack asks for the certificate the host presents, so it reads what visitors see) and absolute paths of PEM files (a wildcard certificate a reverse proxy keeps in a folder); `domains` lists the names you rent, each asked of its registry through RDAP (the public successor of whois, at most twice a day). Only the end date is read, never the subject. A certificate ending within `certificate_days` (21) is to watch, within `certificate_urgent_days` (7) or past is to fix, and one a browser would not trust is to watch; domains do the same with `domain_days` (60) and `domain_urgent_days` (14). A thing that cannot be read is *not read*, never fine. Some registries (certain country domains) publish no expiry: for those, write the date by hand (`example.eu: 2027-03-01`), used only when the registry says nothing. Nothing is declared by default, so nothing is asked on the network.

**Disk health over time.** Scrutiny keeps about 24 days of SMART reports per disk; the checks read three more things in them. A counter that rose within the last 30 days (reallocated or pending sectors, but also command timeouts and interface CRC errors, which point rather at a cable or a supply) puts the disk *to watch*, with the start value, the end value and the date, and what to do: back up and plan the replacement for sectors, check the SATA cable and the supply for the rest. A disk at 55 °C or more is to watch; one that went above it in the reports kept and is not now is only said, with the date. On a single-board computer, an under-voltage (now or since the start) adds the advice to change the supply. Settings: `disk_temperature_celsius`, `disk_rising_days`, severities `disk_counter_rising` and `disk_hot`.

**History.** The *Start-up checks* page now keeps what changed, machine by machine: one line when a control starts to fail, changes its weight or comes back, with its names (which machine, which container), and nothing when a pass changes nothing. Each anomaly says since when it has lasted, for instance "since 2026-11-22 04:51"; one already under way when the journal began is dated by its incident in this start, for lack of better. The journal is bounded: `history_days` (180 days by default) and `history_events` (2000 lines), the oldest going first, in `boot_checks.yml`. It holds names and the control's sentence only, never a line of a system log.

**What comes back.** One failure is an incident; the same one at several starts is a cause nobody has found. The checks read the history above for a second question: which control began to fail again at `recurrence_starts` distinct starts of the machine (3 by default) within `recurrence_days` days (60). A control that fails at every start without ever being quiet is one long failure, not a recurrence, and the screen already says since when. Several failures in one start count as one. While one of those controls fails now, the *What comes back* control is *to watch* (`anomaly_recurring` in `severity`, to make heavier or set to `ignore`), each line saying how many starts and the date of the last; when they are all quiet at present, it is only said, in *information*. With nothing recorded yet it says so rather than pass, and when nothing came back it says since when it has looked. It reads names and dates the journal already keeps, never a line of a log.

**What happened just before.** When a control starts to fail, the first question is "what changed just before?". The page answers it under each anomaly: a frieze of what AIStack had already recorded in the previous `frieze_hours` hours (6 by default), the nearest `frieze_events` at most (8): the host starting, a container that exited with an error code, was removed or turned unhealthy, packages or files changed on a traced machine, a declaration written from a screen, another control that began to fail. It says "before", never "because": two facts one after the other are not one the cause of the other. Only names and times are kept, never a log line or a variable. The frieze is built once, when the anomaly appears, and kept with it; "Nothing was recorded" means nothing was recorded, not that nothing happened.

**Log lines.** For the anomalies that name a container (the databases that recovered, an unhealthy container), the vigil reads the last useful lines of that container's log since the start (3 containers at most, 6 lines each), cleans them and gives them to the AI engine with the question. Masked: passwords, tokens, keys, credentials in an address, e-mail addresses, IP addresses, long opaque strings; every line is cut. The engine is internal: the lines do not leave your machines. They serve that one question and are then dropped: neither the verdict, nor the history, nor the page keeps them, the page only says "N log line(s) of X kept". A log that cannot be read adds nothing, the anomaly is explained without it.

**An SSD's wear.** Scrutiny sends the SMART attributes by number only, and what a number means depends on the maker, so AIStack guesses nothing. For an SSD, you declare in `config/boot_checks.yml` a part of its model and the number of the attribute that gives its life left (100 new, 0 worn), for example `ssd_life: {SUV400S37240G: 231}`. The checks then say the life left and, after a month of use and some wear, an estimate of how long it lasts at the pace since new (an estimate, said as such). At or under `ssd_life_percent` (20) it is to watch, with what to do: back up and plan the replacement. Nothing declared, nothing judged: the life left of an undeclared SSD is never shown as good.

**AIStack's own quality.** At the top of the page, a small section measures AIStack itself, never your host: how many calls to the AI engine in `quality_days` days (7 by default), how many answered, the median and the longest duration; how many anomalies have no explanation for now; how long the last pass took, the wait for the engine included. Nothing is written for it: the page reads the journal of the engine's calls (which never keeps a question or an answer) and the last verdict. With fewer than `quality_min_calls` calls (5), it says it cannot judge instead of showing a rate made of two calls. It never changes a verdict. A slow local engine is a signal: a pass gives the engine 300 s (the vigil stops a whole pass at 420 s), and three explanations of 90 s exceed that budget, the last one then waits for the next pass.

**The disk gauges.** The console shows, under the health strip, one gauge per data disk: the bar, the percent, the GB free of the total and the level written (normal, to watch, critical). The level is that of the Gotify alert, computed by the same code with the same thresholds and the same hysteresis: the console and the phone never say two different things. Next to it, the rate of the last hours ("+X GB/h"), with "full in about N h" only when that is under 72 hours. The Health cockpit shows the same section with one more line per disk: the trend over several days, the one the morning checks use (over `disk_trend_days` (14) days, with at least `disk_trend_min_days` (7) days of history): "+X GB/day — full in about N days", "no fill foreseen within a year", "no steady growth measured" or "not measured yet — history too short". A trend that is not measured is never said "stable", and a disk that cannot be read is never drawn as fine: the section then says "not measured".

**The download folders.** A file that was downloaded and then imported must not stay in the download folder: with one mount for the downloader and the importer, an import is a hard link, the file has two links and costs nothing. The "Downloads" control reads (without opening, moving or deleting anything) the folders declared in `downloads` and compares them with the libraries declared in `downloads_libraries`. It says three things. A *duplicate*: a file of one link whose exact size is that of a library file (the import copied instead of linking), from `downloads_duplicate_gb` (1 GB) in all. A file *waiting*: one link, no twin in a library, unchanged for `downloads_waiting_hours` (72) hours; it is told by folder (how many files, how many GB, the age of the oldest). An *executable* (`.exe`, `.scr`, `.bat`, `.com`, `.msi`), whatever its size: critical. Only files of at least `downloads_min_mb` (100) MB are judged as duplicates or waiting (the small ones are subtitles and covers). Without `downloads` the control is skipped and says so. A folder that is not there, or more than `downloads_max_files` (200000) files, or more than 20 seconds to read: the control says "not read", never "clean". Like the other findings they do not ring by themselves: the morning summary tells them, and `severity:` can change or ignore them (`downloads_duplicates`, `downloads_waiting`, `downloads_executable`).

**Disk capacity, told at once.** A disk that fills in a few hours cannot wait for the 08:00 summary, so the vigil reads the data disks at every pass (every 15 minutes) and sends a Gotify message when the level of a disk rises, once, and another when it is back to normal. *Alert* (the message shows): at or above `data_disk_percent` (90 %), or at or under `data_disk_free_gb` (200 GB) free (only for a disk of at least four times that size: a 50 GB volume is never "under 200 GB free"), or full within `data_disk_rate_hours` (6) hours at the rate of the last two hours while under `data_disk_rate_free_gb` (300) GB free. *Critical* (the message rings): at or above `data_disk_critical_percent` (97 %) or at or under `data_disk_critical_free_gb` (100 GB) free. *Back to normal*: under `data_disk_recovery_percent` (85 %) and over `data_disk_recovery_free_gb` (250 GB) free; in between, nothing is said again. This is the one exception to the rule that a finding of the checks never rings by itself. `data_disk_alerts: false` switches these messages off (the morning summary stays). A Gotify that does not answer is tried again at the next pass.

**The morning summary.** At the hour of `summary.at` (08:00 by default, in the
time zone of the security digest), and only then, the vigil sends one Gotify
message: for each machine, how long all has been well or what is to watch, and
what failed since the start and has been resolved, three of each at most. A
finding of the checks never rings by itself. The message rings only when a
machine is critical, and it is sent once a day: Gotify that does not answer is
tried again at the next pass. `summary: enabled: false` turns it off. Nothing
is sent while there is no verdict.

**Extra controls.** Besides the base controls, the checks add some only when
the circumstances call for them, and the page lists the circumstances and marks
those controls "extra". A stop that was not clean looks at the databases'
recovery (the containers in `database_containers`, whose log the host unit
counts: `AISTACK_BOOT_DATABASES` in its `host.conf`) and at the kernel's disk
errors; a recent start tells the cause of the previous stop (the UPS or a
shutdown that was asked for); a start inside `backup_window` looks at the
backup; memory under pressure looks at memory and swap. The circumstances are
computed from the facts, the catalogue of five controls is closed, and
`catalogue:` in `boot_checks.yml` only changes which circumstance justifies
which control; at most `ai.max_extra_controls` run. The log lines themselves
never leave the machine: the host unit writes only counts. These controls look since the start: the "databases recovered"
warning therefore stays shown until the next restart. For example, after the hard
stop of 26 November, six databases out of eight recovered and the page names them;
the other two are not listed. A test replays that morning.

The sentences of the controls are shown in your language on the page and in the morning message. The verdict file and the `boot_check` command keep them in English, which keeps them stable; the names (containers, mounts, probes) and notes that come from elsewhere are shown as they are.

**Who chooses the extra controls.** The rules above give a floor. When `ai.enabled` is true, the vigil also asks the AI engine of the house (a local engine: the `boot_checks` caller is internal, nothing leaves your machines) whether it wants to add other controls of the same catalogue, up to `ai.max_extra_controls` in all, and it says why in one sentence. It can never take away a control the rules call for, and the code drops any identifier outside the catalogue: an engine that is silent, slow or wrong hides nothing, and the rules alone decide. The engine is asked once for a start and a set of circumstances; when the rules decided for lack of an answer, it is tried again after an hour. The page says who chose, with the engine's sentence marked "the AI's explanation, not verified"; the "AI engines" page and the journal of calls show the `boot_checks` caller. The command `boot_check --ai` does the same by hand (the vigil passes it); without `--ai` only the rules choose. The verdict of each control is still computed by code.

**The AI's explanations of the anomalies.** For each control to watch or to fix (three at most per pass), the AI engine of the house may say in a few lines, in plain language, what it means. This text only appears on the "Start-up checks" page, under the anomaly, marked "The AI's explanation, not verified": it is never sent in the 08:00 Gotify message, never executed, and never changes a verdict. The explanation is asked once while the control keeps the same status and sentence during a start; a silent or slow engine is not asked again at every pass but after an hour, and the total time asked of the engine (choice and explanations) is capped at 240 s.

**A second machine.** The same unit runs on a companion machine (a single-board computer,
say): the script is a single file of the standard library, no copy of AIStack
is needed. Install it as above, with `OUTPUT` (and the same path in
`ReadWritePaths`) set to the `boot` folder of that host's collector,
`/var/lib/aistack-hotes/<host>/boot`; the push of the hosts' records brings it
to the MSI, where it is read under the `directory` that `hosts.yml` gives that
host. AIStack then judges it on what it has: reachable (its facts are less than
`companion_silent_minutes` old, 45 by default, otherwise the machine is
*unreachable*, to fix), failed units, the mounts you name for it in
`companion_mounts` (by the host's name in `hosts.yml`), and, on a board that has the `vcgencmd` command,
power and temperature: a limit active *now* is to watch, one reached earlier
since the start is only information. The clock is shown too: a machine with no
clock of its own starts from the last saved time, so a start time is marked
*the clock is not set by the network yet* until it is. The machine gets its
own badge, *Start of <host>*, and its own part of the screen; the command
`boot_check --suggest` also prints the mounts it shows.

## Troubleshooting

- **The installation assistant answers "This link does not open the
  assistant"**: it needs the address with the token;
  `docker compose exec web python -m aistack.cli.setup_token` shows it again
  (`--new` makes a new one, `--reopen` reopens a finished assistant).
- **The public address check fails from the server, but the address answers
  from a phone on 4G**: the router does not send a public address asked from
  inside back inside (NAT loopback); not a blocker.
- **"Invalid callback URL" at the provider**: the callback of the address
  used is not declared identically on the client.
- **"not allowed" at the provider**: your account is in no group allowed on
  the client.
- **User profile instead of Administrator**: the provider's group is not
  named exactly `aistack_admins`.
- **Signing in no longer answers**: use the fallback account on the local
  network, then read `journalctl -u aistack-web -n 50 --no-pager`.
- **The Cockpit and the console show different scores**: regenerate them
  together.
- **A Time Machine page says the graph does not exist**: run
  `python -m aistack.cli.timemachine_rebuild`.
