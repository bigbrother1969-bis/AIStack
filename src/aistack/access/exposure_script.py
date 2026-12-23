"""
The script that makes the tunnel say what the owner wants (`ADR-0038` § 7, X4).

AIStack never writes to the host: it generates a script, shows it, and the owner runs it as root on the machine
that holds `/etc/cloudflared/config.yml`. The script is simulation by default (it shows the diff), asks for a
word before it writes, keeps a dated copy, validates the new configuration with cloudflared, restarts it and
puts the copy back if anything fails; `--annuler` restores the last copy.

What it does to the ingress rules, name by name:

- a name wanted public whose rule answers 403 gets its destination back (remembered in a comment when this
  script closed it, `http://localhost:80` otherwise: the reverse proxy); a wanted name with no rule gets one,
  before the catch-all;
- a name not wanted whose rule goes to an application answers 403, the destination kept in a comment;
- a path rule (`^/admin`) is never touched, and a declared administration path of a public name gets its
  403 rule if it has none;
- names that no service of the house carries (the landing page, wildcards) are left as they are.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable

HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
PATH = re.compile(r"^/[A-Za-z0-9._~/-]*$")
DEFAULT_APP = "http://localhost:80"

# The part that edits the configuration. Run by `python3 -I -` with: config, output, then three words lists.
CORE = r"""
import re, sys
conf, out, public, private, guards, default = sys.argv[1:7]
public, private = set(public.split()), set(private.split())
guards = [g.split("|", 1) for g in guards.split() if "|" in g]
lines = open(conf, encoding="utf-8").read().split("\n")
item = re.compile(r"^(\s*)-\s+hostname:\s*[\"']?([^\s\"']+)[\"']?\s*(#.*)?$")
was = re.compile(r"\s+#\s*aistack-etait:\s*(\S+)\s*$")
res, i, seen, stats = [], 0, set(), {"open": [], "close": [], "keep": [], "guard": [], "add": []}
indent = None
while i < len(lines):
    m = item.match(lines[i])
    if not m:
        res.append(lines[i]); i += 1; continue
    ind, host = m.group(1), m.group(2)
    indent = indent if indent is not None else ind
    j = i + 1
    while j < len(lines) and lines[j].strip() and not re.match(r"^\s*-\s", lines[j]) and (len(lines[j]) - len(lines[j].lstrip())) > len(ind):
        j += 1
    block = lines[i:j]
    has_path = any(re.match(r"^\s*path:", b) for b in block)
    k = next((n for n, b in enumerate(block) if re.match(r"^\s*service:", b)), None)
    svc_line = block[k] if k is not None else ""
    svc = re.sub(r"\s+#.*$", "", re.sub(r"^\s*service:\s*", "", svc_line)).strip().strip("\"'")
    comment = was.search(svc_line)
    closed = svc.startswith("http_status:")
    if not has_path and "*" not in host:
        seen.add(host)
        if host in public and closed:
            dest = comment.group(1) if comment else default
            block[k] = re.sub(r"^(\s*service:\s*).*$", lambda mm: mm.group(1) + dest, svc_line)
            stats["open"].append(f"{host} -> {dest}" + ("" if comment else "  (destination par défaut)"))
        elif host in private and not closed and k is not None:
            block[k] = re.sub(r"^(\s*service:\s*).*$", lambda mm: mm.group(1) + "http_status:403   # aistack-etait: " + svc, svc_line)
            stats["close"].append(f"{host} (était {svc})")
        else:
            stats["keep"].append(host)
    res.extend(block)
    i = j

# guards: a path rule must exist before the main rule of the name
text = "\n".join(res)
for g_host, g_path in guards:
    if g_host not in public:
        continue
    pattern = re.compile(r"hostname:\s*[\"']?" + re.escape(g_host) + r"[\"']?\s*\n\s+path:\s*[\"']?" + re.escape(g_path))
    if pattern.search(text):
        continue
    lines2 = text.split("\n")
    for n, l in enumerate(lines2):
        mm = item.match(l)
        if mm and mm.group(2) == g_host:
            ind = mm.group(1); pad = " " * (len(ind) + 2)
            lines2[n:n] = [f"{ind}- hostname: {g_host}", f"{pad}path: '{g_path}'", f"{pad}service: http_status:403"]
            stats["guard"].append(f"{g_host} {g_path}")
            break
    text = "\n".join(lines2)

# names wanted public that have no rule: one is added before the catch-all
lines3 = text.split("\n")
missing = sorted(public - seen)
if missing:
    last = max((n for n, l in enumerate(lines3) if re.match(r"^\s*-\s+service:", l)), default=None)
    if last is not None:
        ind = re.match(r"^(\s*)", lines3[last]).group(1)
        pad = " " * (len(ind) + 2)
        add = []
        for h in missing:
            add += [f"{ind}- hostname: {h}", f"{pad}service: {default}"]
            stats["add"].append(f"{h} -> {default}  (nouvelle règle, destination par défaut)")
        lines3[last:last] = add
text = "\n".join(lines3)
open(out, "w", encoding="utf-8").write(text)
for title, key in (("passent en public", "open"), ("passent en privé (403)", "close"), ("règle d'administration ajoutée", "guard"), ("règle ajoutée", "add")):
    print(f"== {title} ({len(stats[key])})")
    for x in stats[key]:
        print("   ", x)
print(f"== inchangés : {len(stats['keep'])}")
"""


def valid_host(host: str) -> bool:
    if not HOST.match(host):
        return False

    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True

    return False


def _clean(hosts: Iterable[str]) -> list[str]:
    found = sorted({host.strip().lower() for host in hosts})
    bad = [host for host in found if not valid_host(host)]

    if bad:
        raise ValueError(f"not a tunnel name: {', '.join(bad)}")

    return found


def build_script(
    public: Iterable[str],
    private: Iterable[str],
    guards: Iterable[tuple[str, str]],
    generated_at: str,
) -> str:
    """The script for these names. `public` wins over `private` for a name given in both; names are checked."""

    wanted = _clean(public)
    closed = [host for host in _clean(private) if host not in wanted]
    paths: list[str] = []

    for host, path in sorted(set(guards)):
        if not valid_host(host) or not PATH.match(path):
            raise ValueError(f"not a guard: {host} {path}")

        if host in wanted:
            paths.append(f"{host}|^{re.escape(path)}")

    return TEMPLATE.format(
        generated_at=generated_at,
        public=" ".join(wanted),
        private=" ".join(closed),
        guards=" ".join(paths),
        default=DEFAULT_APP,
        core=CORE,
    )


TEMPLATE = r"""#!/usr/bin/env bash
# AIStack — makes the Cloudflare tunnel say what the exposure page says (ADR-0038 § 7, X4).
# Generated on {generated_at}. AIStack does not run it: you do, as root, on the machine that holds the tunnel.
#
#   sudo bash exposition-appliquer.sh              simulation (shows the diff, changes nothing)
#   sudo bash exposition-appliquer.sh --appliquer  applies (confirmation word: EXPOSER)
#   sudo bash exposition-appliquer.sh --annuler    puts the last copy back
#   bash exposition-appliquer.sh --verifier        probes every name from the Internet (public DNS)
set -eu
CONF=${{CONF:-/etc/cloudflared/config.yml}}
PUBLIC="{public}"
PRIVATE="{private}"
GUARDS="{guards}"
DEFAULT_APP="{default}"
mode=${{1:-simulation}}

verifier() {{
  echo "== Probes from the Internet (public DNS)"
  for n in $PUBLIC; do printf '  wanted public   %-40s %s\n' "$n" "$(curl -s -o /dev/null -m 10 -w '%{{http_code}}' --doh-url https://1.1.1.1/dns-query "https://$n/" || true)"; done
  for n in $PRIVATE; do printf '  wanted private  %-40s %s\n' "$n" "$(curl -s -o /dev/null -m 10 -w '%{{http_code}}' --doh-url https://1.1.1.1/dns-query "https://$n/" || true)"; done
  echo "  Expected: public = 200/30x/401 ; private = 403 or 404."
}}

[ "$mode" = "--verifier" ] && {{ verifier; exit 0; }}
[ "$(id -u)" = 0 ] || {{ echo "Run with sudo."; exit 1; }}

if [ "$mode" = "--annuler" ]; then
  copy=$(ls -1t "$CONF".avant-exposition-* 2>/dev/null | head -1)
  [ -n "$copy" ] || {{ echo "No copy."; exit 1; }}
  cp -a "$copy" "$CONF"; systemctl restart cloudflared; echo "Restored from $copy ; cloudflared restarted."; exit 0
fi

NEW=$(mktemp)
python3 -I - "$CONF" "$NEW" "$PUBLIC" "$PRIVATE" "$GUARDS" "$DEFAULT_APP" <<'PY'
{core}
PY
echo
echo "== Diff (-old +new)"
diff -u "$CONF" "$NEW" | tail -n +3 || true

if [ "$mode" != "--appliquer" ]; then
  rm -f "$NEW"; echo; echo "Simulation: nothing was changed. To apply: sudo bash $0 --appliquer"; exit 0
fi
read -r -p "Type EXPOSER to apply: " word
[ "$word" = "EXPOSER" ] || {{ rm -f "$NEW"; echo "Aborted."; exit 1; }}
ts=$(date +%Y%m%d-%H%M%S)
cp -a "$CONF" "$CONF.avant-exposition-$ts"
install -m "$(stat -c %a "$CONF")" -o "$(stat -c %u "$CONF")" -g "$(stat -c %g "$CONF")" "$NEW" "$CONF"; rm -f "$NEW"
if ! cloudflared tunnel --config "$CONF" ingress validate; then
  cp -a "$CONF.avant-exposition-$ts" "$CONF"; echo "Invalid configuration: restored, nothing changed."; exit 1
fi
systemctl restart cloudflared; sleep 6
systemctl is-active --quiet cloudflared || {{ cp -a "$CONF.avant-exposition-$ts" "$CONF"; systemctl restart cloudflared; echo "cloudflared does not start: restored."; exit 1; }}
echo "Applied. Copy: $CONF.avant-exposition-$ts"
verifier
echo "Back out: sudo bash $0 --annuler"
"""
