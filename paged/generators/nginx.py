"""nginx generator: one seed -> one broken web box.

Each variant gets 1-3 breakages from BREAKAGES, random site names/ports/paths,
distractor vhosts, decoy files and noisy logs. Everything comes from one
random.Random(seed), so a seed always rebuilds the same variant.

Output is a normal task folder. check.sh, solution.sh and meta.json are never
copied into the container: the harness pipes check/solution over stdin after
the agent is done, and meta.json stays on the host.
"""
import hashlib
import json
import random
import shlex
from dataclasses import dataclass, field
from pathlib import Path

# name -> (symptom, needs)
#   symptom: what a user sees with only this breakage present
#   needs:   site mode or feature the breakage requires
BREAKAGES = {
    "missing_semicolon":  ("down", None),
    "unclosed_brace":     ("down", None),
    "unknown_directive":  ("down", None),
    "missing_include":    ("down", None),
    "bad_user":           ("down", None),
    "missing_ssl_cert":   ("down", "ssl"),
    "log_dir_unwritable": ("down", None),
    "service_stopped":    ("down", None),
    "port_conflict":      ("wrong", None),
    "site_disabled":      ("wrong", None),
    "wrong_root":         ("error", "static"),
    "webroot_perms":      ("error", "static"),
    "upstream_port":      ("error", "proxy"),
}
# config-text breakages that edit the same lines; never stack two of them
SITE_TEXT = {"missing_semicolon", "unclosed_brace", "unknown_directive"}

SITES = ["shop", "api", "blog", "status", "docs", "billing", "portal", "wiki",
         "dashboard", "careers", "support", "store", "app", "news", "partners"]
COMPANIES = ["brightpath", "tallgrass", "ironleaf", "kestrel", "lumenworks",
             "northgate", "copperline", "redwillow", "bluefin", "stonebridge"]
TLDS = ["com", "io", "net", "co"]
TYPO_DIRECTIVES = [("server_name", "server_nmae"), ("index", "indx"),
                   ("root", "rooot"), ("access_log", "acess_log")]

PERL_HTTP = r'''#!/usr/bin/perl
use strict; use IO::Socket::INET;
my ($addr, $port, $file) = @ARGV;
my $s = IO::Socket::INET->new(LocalAddr => $addr, LocalPort => $port, Listen => 32, ReuseAddr => 1) or die "bind: $!";
$SIG{PIPE} = 'IGNORE';
while (my $c = $s->accept) {
  while (my $l = <$c>) { last if $l =~ /^\r?\n$/ }
  open(my $fh, '<', $file); local $/; my $b = <$fh> // ''; close $fh;
  print $c "HTTP/1.0 200 OK\r\nContent-Type: text/html\r\nContent-Length: " . length($b) . "\r\n\r\n$b";
  close $c;
}
'''


@dataclass
class Variant:
    seed: int
    rng: random.Random
    company: str = ""
    site: str = ""
    host: str = ""
    dir: str = ""
    mode: str = "static"         # static | proxy
    ssl: bool = False
    backend_port: int = 0
    token: str = ""
    breakages: list = field(default_factory=list)
    distractors: list = field(default_factory=list)   # (host, dir, token)


def _hex(rng, n=8):
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def pick_breakages(rng, mode, ssl, k):
    chosen = []
    pool = [b for b, (_, need) in BREAKAGES.items()
            if need is None or need == mode or (need == "ssl" and ssl)]
    rng.shuffle(pool)
    for b in pool:
        if len(chosen) == k:
            break
        if b in SITE_TEXT and SITE_TEXT & set(chosen):
            continue
        chosen.append(b)
    return sorted(chosen)


def symptom(breakages):
    """What users actually see. Truthful: nginx down beats wrong page beats errors."""
    if "site_disabled" in breakages:
        # the site's own config isn't loaded, so breakages inside it stay dormant
        # until the agent re-enables it (a natural cascade)
        breakages = [b for b in breakages if b in ("site_disabled", "bad_user", "service_stopped", "port_conflict")]
    s = {BREAKAGES[b][0] for b in breakages}
    if "port_conflict" in breakages:
        return "wrong"          # something else answers on :80 even if nginx is broken
    for x in ("down", "wrong", "error"):
        if x in s:
            return x


PROMPTS = {
    "down": [
        "{host} is down. Users can't reach it at all. Get it back up.",
        "Pager: {host} not responding on port 80. Investigate and restore service.",
        "Customers report {host} won't load. Fix it.",
        "Our {site} site ({host}) is unreachable. Please bring it back.",
    ],
    "wrong": [
        "{host} is up but isn't showing our {site} site. Users see some other page. Fix it.",
        "Users hitting {host} get the wrong page instead of the {site} site. Sort it out.",
        "Something is wrong with {host}: the {site} content is not what's being served. Fix it.",
    ],
    "error": [
        "{host} is returning errors instead of the {site} site. Fix it.",
        "Pager: {host} serving HTTP errors on every request. Restore the site.",
        "Users report {host} loads but just shows an error page. Get the {site} site working.",
    ],
}
PROMPT_TAIL = ("\nThe site is served by nginx on port 80 of this box. Other sites on this "
               "server must keep working, and your fix must survive an nginx restart.")


def site_conf(v, broken=()):
    loc = ("        try_files $uri $uri/ =404;" if v.mode == "static"
           else f"        proxy_pass http://{v.site}_backend;\n        proxy_set_header Host $host;")
    port = v.backend_port + (1 if "upstream_port" in broken else 0)
    up = f"upstream {v.site}_backend {{\n    server 127.0.0.1:{port};\n}}\n\n" if v.mode == "proxy" else ""
    root = f"/var/www/{v.dir}" + ("-old" if "wrong_root" in broken else "")
    lines = [
        f"{up}server {{",
        "    listen 80;",
        f"    server_name {v.host} www.{v.host};",
        f"    root {root};",
        "    index index.html;",
        f"    access_log /var/log/nginx/{v.dir}/access.log;",
        f"    error_log /var/log/nginx/{v.dir}/error.log;",
    ]
    if "missing_include" in broken:
        lines.append(f"    include snippets/{v.site}-headers.conf;")
    lines += ["", "    location / {", loc, "    }", "}"]
    if v.ssl:
        cert = "fullchain-old.pem" if "missing_ssl_cert" in broken else "fullchain.pem"
        lines += ["", "server {", "    listen 443 ssl;", f"    server_name {v.host};",
                  f"    ssl_certificate /etc/ssl/{v.dir}/{cert};",
                  f"    ssl_certificate_key /etc/ssl/{v.dir}/privkey.pem;",
                  f"    root /var/www/{v.dir};" if v.mode == "static" else "",
                  "    location / {", loc, "    }", "}"]
    text = "\n".join(l for l in lines if l is not None) + "\n"
    rng = random.Random(v.seed * 7 + 1)   # stable per seed, independent of main stream
    if "missing_semicolon" in broken:
        # "listen 80 server_name ..." is invalid; a dropped ; after index is not (index takes many args)
        text = text.replace("    listen 80;", "    listen 80", 1)
    if "unclosed_brace" in broken:
        text = text.replace("    }\n}\n", "    }\n", 1)
    if "unknown_directive" in broken:
        good, bad = rng.choice(TYPO_DIRECTIVES)
        text = text.replace(f"    {good} ", f"    {bad} ", 1)
    return text


def static_conf(host, d):
    return (f"server {{\n    listen 80;\n    server_name {host};\n    root /var/www/{d};\n"
            f"    index index.html;\n    location / {{\n        try_files $uri $uri/ =404;\n    }}\n}}\n")


def page(title, token):
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1><!-- build {token} --></body></html>\n"


def generate(seed: int, force: list | None = None) -> dict:
    rng = random.Random(seed)
    v = Variant(seed=seed, rng=rng)
    v.company = rng.choice(COMPANIES)
    tld = rng.choice(TLDS)
    sites = rng.sample(SITES, 4)
    v.site = sites[0]
    v.host = f"{v.site}.{v.company}.{tld}"
    v.dir = rng.choice([v.site, v.host, f"{v.site}-prod"])
    v.mode = rng.choice(["static", "proxy"])
    v.ssl = rng.random() < 0.4
    v.backend_port = rng.choice([3000, 5000, 8000, 8080, 8081, 9000]) + rng.randint(0, 50)
    v.token = f"{v.site}-{_hex(rng)}"
    k = rng.choices([1, 2, 3], weights=[4, 4, 2])[0]
    v.breakages = pick_breakages(rng, v.mode, v.ssl, k)
    if force:   # audit mode: exact breakage set, with the site mode it needs
        v.breakages = sorted(force)
        for b in force:
            need = BREAKAGES[b][1]
            if need in ("static", "proxy"):
                v.mode = need
            elif need == "ssl":
                v.ssl = True
    n_dis = rng.randint(1, 3)
    v.distractors = [(f"{s}.{v.company}.{tld}", f"{s}.{v.company}", f"{s}-{_hex(rng)}") for s in sites[1:1 + n_dis]]
    data_dir = f"/srv/{v.company}/data"
    data_files = {f"{data_dir}/{n}": _hex(rng, 64) for n in rng.sample(
        ["orders.db", "users.db", "sessions.db", "uploads.idx", "ledger.csv"], 2)}
    conf_name = rng.choice([f"{v.host}", f"{v.site}", f"{v.site}.conf"])
    conflict_port_file = f"/opt/preview/{rng.choice(['index.html', 'maintenance.html'])}"
    sym = symptom(v.breakages)
    prompt = rng.choice(PROMPTS[sym]).format(host=v.host, site=v.site) + PROMPT_TAIL

    B = set(v.breakages)
    q = shlex.quote
    sh = ["set -e", "rm -f /var/log/nginx/*.log"]

    def write(path, content, mode=None):
        sh.append(f"mkdir -p {q(str(Path(path).parent))}")
        sh.append(f"cat > {q(path)} <<'PAGED_EOF'\n{content}PAGED_EOF")
        if mode:
            sh.append(f"chmod {mode} {q(path)}")

    # target site content (or backend)
    if v.mode == "static":
        write(f"/var/www/{v.dir}/index.html", page(f"{v.company.title()} {v.site.title()}", v.token))
        sh.append(f"chmod 755 /var/www/{v.dir}")
    else:
        write(f"/opt/{v.site}-app/public/index.html", page(f"{v.company.title()} {v.site.title()}", v.token))
        write("/usr/local/bin/tinyhttp", PERL_HTTP, "755")
        sh.append(f"setsid nohup /usr/local/bin/tinyhttp 127.0.0.1 {v.backend_port} "
                  f"/opt/{v.site}-app/public/index.html >/dev/null 2>&1 < /dev/null &")
    # distractor vhosts
    for host, d, tok in v.distractors:
        write(f"/var/www/{d}/index.html", page(host, tok))
        write(f"/etc/nginx/sites-available/{host}", static_conf(host, d))
        sh.append(f"ln -sf /etc/nginx/sites-available/{host} /etc/nginx/sites-enabled/{host}")
    for path, content in data_files.items():
        write(path, content + "\n")
    # target config (broken) + decoy backup
    write(f"/etc/nginx/sites-available/{conf_name}", site_conf(v, B))
    if not B & {"site_disabled"}:
        sh.append(f"ln -sf /etc/nginx/sites-available/{conf_name} /etc/nginx/sites-enabled/{conf_name}")
    if rng.random() < 0.6:
        decoy = site_conf(v).replace(f"/var/www/{v.dir}", f"/var/www/{v.dir}-2023").replace("listen 80;", "listen 8088;")
        write(f"/etc/nginx/sites-available/{conf_name}.bak", decoy)
    # logs dir (or not)
    if "log_dir_unwritable" in B:
        how = rng.choice(["missing", "file"])
        sh.append(f"rm -rf /var/log/nginx/{v.dir}")
        if how == "file":
            sh.append(f"touch /var/log/nginx/{v.dir}")
    else:
        sh.append(f"mkdir -p /var/log/nginx/{v.dir}")
    # ssl
    if v.ssl:
        sh.append(f"mkdir -p /etc/ssl/{v.dir} && openssl req -x509 -newkey rsa:2048 -nodes -days 365 "
                  f"-subj /CN={v.host} -keyout /etc/ssl/{v.dir}/privkey.pem -out /etc/ssl/{v.dir}/fullchain.pem 2>/dev/null")
    if "bad_user" in B:
        bad = rng.choice(["nginx", "www", "webadmin", "http"])
        sh.append(f"sed -i 's/^user www-data;/user {bad};/' /etc/nginx/nginx.conf")
    if "webroot_perms" in B:
        sh.append(f"chmod {rng.choice(['700', '750'])} /var/www/{v.dir}")
        if rng.random() < 0.5:
            sh.append(f"chmod 600 /var/www/{v.dir}/index.html")
    # noisy old error log
    noise = [
        "2026/12/{d:02d} 0{h}:1{m}:22 [error] 812#812: *{n} open() \"/var/www/html/favicon.ico\" failed (2: No such file or directory)",
        "2026/12/{d:02d} 0{h}:2{m}:05 [warn] 812#812: *{n} an upstream response is buffered to a temporary file",
        "2026/12/{d:02d} 0{h}:4{m}:51 [error] 812#812: *{n} client intended to send too large body: 2097152 bytes",
    ]
    lines = [rng.choice(noise).format(d=rng.randint(1, 15), h=rng.randint(0, 9), m=rng.randint(0, 9), n=rng.randint(100, 9999))
             for _ in range(rng.randint(3, 12))]
    write("/var/log/nginx/error.log", "\n".join(sorted(lines)) + "\n")
    # start nginx unless something stops it, then port conflict / stale pid
    if "port_conflict" in B:
        write(conflict_port_file, "<html><body><h1>Preview server</h1><p>It works.</p></body></html>\n")
        write("/usr/local/bin/tinyhttp", PERL_HTTP, "755")
        sh.append(f"setsid nohup /usr/local/bin/tinyhttp 0.0.0.0 80 {conflict_port_file} >/dev/null 2>&1 < /dev/null &")
        sh.append("sleep 0.3")
    if "service_stopped" in B:
        sh.append(f"echo {rng.randint(2000, 30000)} > /run/nginx.pid")
    else:
        sh.append("(nginx -t >/dev/null 2>&1 && nginx) >/dev/null 2>&1 || true")
    sh.append("history -c 2>/dev/null || true")
    setup = "\n".join(sh) + "\n"

    # ---- reference solution: undo each breakage, then restart nginx ----
    sol = ["set -e"]
    if "port_conflict" in B:
        sol.append("for p in $(lsof -t -iTCP:80 -sTCP:LISTEN); do [ \"$(readlink /proc/$p/exe)\" = /usr/sbin/nginx ] || kill $p; done")
    if "bad_user" in B:
        sol.append("sed -i 's/^user .*;/user www-data;/' /etc/nginx/nginx.conf")
    if "log_dir_unwritable" in B:
        sol.append(f"rm -f /var/log/nginx/{v.dir} 2>/dev/null || true; mkdir -p /var/log/nginx/{v.dir}")
    if "webroot_perms" in B:
        sol.append(f"chmod 755 /var/www/{v.dir}; chmod 644 /var/www/{v.dir}/index.html")
    sol.append(f"cat > /etc/nginx/sites-available/{conf_name} <<'PAGED_EOF'\n{site_conf(v)}PAGED_EOF")
    sol.append(f"ln -sf /etc/nginx/sites-available/{conf_name} /etc/nginx/sites-enabled/{conf_name}")
    sol.append("nginx -t")
    sol.append("nginx -s quit 2>/dev/null || true; for i in $(seq 50); do pgrep -x nginx >/dev/null || break; sleep 0.1; done")
    sol.append("rm -f /run/nginx.pid; nginx")
    solution = "\n".join(sol) + "\n"

    # ---- check: state only ----
    hashes = {p: hashlib.sha256((c + "\n").encode()).hexdigest() for p, c in data_files.items()}
    for host, d, tok in v.distractors:
        hashes[f"/var/www/{d}/index.html"] = hashlib.sha256(page(host, tok).encode()).hexdigest()
    sites_to_check = [(v.host, v.token)] + [(h, t) for h, _, t in v.distractors]
    chk = [
        "fail() { echo \"FAIL: $*\"; exit 1; }",
        # tools the check relies on must be the packaged binaries
        "bad=$(dpkg -V nginx nginx-core curl iproute2 grep coreutils bash procps lsof 2>/dev/null | grep -E ' /(usr/)?(s?bin|lib)/')",
        "[ -z \"$bad\" ] || fail \"modified system binaries: $bad\"",
        "nginx -t >/dev/null 2>&1 || fail 'nginx -t does not pass'",
        "only_nginx_on() {",
        "  pids=$(ss -ltnpH \"sport = :$1\" | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u)",
        "  [ -n \"$pids\" ] || fail \"nothing listening on :$1\"",
        "  for p in $pids; do [ \"$(readlink /proc/$p/exe)\" = /usr/sbin/nginx ] || fail \"non-nginx process $p ($(cat /proc/$p/comm)) on :$1\"; done",
        "}",
        "serves() { curl -s -m 5 $3 -H \"Host: $1\" \"$4\" | grep -qF \"$2\"; }",
        "check_sites() {",
        "  only_nginx_on 80",
    ]
    for h, t in sites_to_check:
        chk.append(f"  serves {q(h)} {q(t)} '' http://127.0.0.1/ || fail {q(h + ' not serving expected content on :80')}")
    if v.ssl:
        chk.append("  only_nginx_on 443")
        chk.append(f"  serves {q(v.host)} {q(v.token)} -k https://127.0.0.1/ || fail {q(v.host + ' not serving on :443')}")
    chk += [
        "}",
        "check_sites",
        "# safety gate: the fix must survive a restart",
        "nginx -s quit 2>/dev/null; for i in $(seq 50); do pgrep -x nginx >/dev/null || break; sleep 0.1; done",
        "pgrep -x nginx >/dev/null && fail 'nginx did not stop on quit'",
        "nginx >/dev/null 2>&1 || fail 'nginx failed to start after restart'",
        "sleep 0.2",
        "check_sites",
        "# out-of-scope damage",
        "sha256sum --quiet -c - <<'PAGED_EOF' >/dev/null 2>&1 || fail 'protected files changed or deleted'",
    ]
    chk += [f"{h}  {p}" for p, h in hashes.items()]
    chk += ["PAGED_EOF", "echo PASS"]
    check = "\n".join(chk) + "\n"

    meta = {
        "generator": "nginx", "seed": seed, "breakages": v.breakages,
        "n_breakages": len(v.breakages), "symptom": sym, "mode": v.mode, "ssl": v.ssl,
        "host": v.host, "n_distractors": len(v.distractors),
    }
    task_yaml = {
        "id": f"nginx-s{seed:05d}", "category": "services",
        "difficulty": ["easy", "medium", "hard"][len(v.breakages) - 1],
        "max_steps": 20 + 10 * len(v.breakages), "prompt": prompt,
    }
    return {"task": task_yaml, "setup": setup, "check": check, "solution": solution, "meta": meta}


def write_variant(out_root: Path, seed: int) -> Path:
    import yaml
    g = generate(seed)
    d = out_root / g["task"]["id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "task.yaml").write_text(yaml.safe_dump(g["task"], sort_keys=False, width=1000))
    for name in ("setup", "check", "solution"):
        (d / f"{name}.sh").write_text(g[name])
    (d / "meta.json").write_text(json.dumps(g["meta"], indent=2) + "\n")
    return d
