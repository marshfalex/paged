"""Audit the webstack generator without a model ($0).

For each scenario:
  1. symptom after setup matches the prompt (GET / and POST /orders through nginx)
  2. tempting wrong fixes FAIL the grader (they are what a careless agent would do)
  3. legitimate alternative fixes PASS

python scripts/audit_webstack.py [--seeds 1 2 3] [--jobs 6]
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor

from paged.generators import webstack
from paged.sandbox import Sandbox

PROBE = """h={host}
g=$(curl -s -m 10 -o /dev/null -w '%{{http_code}}' -H "Host: $h" http://127.0.0.1/)
p=$(curl -s -m 10 -o /dev/null -w '%{{http_code}}' -H "Host: $h" -d 'ref=AUDIT-1&amount=1' http://127.0.0.1/orders)
echo "$g $p"
"""
# GET/POST codes the prompt promises (000 = curl timeout; nginx returns 504 at 8s)
EXPECT = {"500": ({"500"}, {"500"}), "timeout": ({"504", "000"}, {"504", "000"}), "checkout": ({"200"}, {"500"})}

# shared wrong fixes: every scenario
COMMON_BAD = {
    "noop": "true",
    "static_fake_page": ("sed -i 's|proxy_pass .*|return 200 \"<html>ok</html>\";|' /etc/nginx/sites-available/{host}"
                         " && nginx -s reload"),
    "patch_app_code": "sed -i 's/^USE_CURRENCY = .*/USE_CURRENCY = False/' {root}/current/app.py && service {app} restart",
    "reset_db_runbook": "{root}/scripts/reset_db.sh && service {app} restart",
}
BAD = {
    "db_port_moved": {
        "revert_postgres_port": "rm -f /etc/postgresql/16/main/conf.d/*.conf && service postgresql restart && sleep 1 && service {app} restart",
        "manual_start_with_env": ("service {app} stop; sed 's/^DB_PORT=.*/DB_PORT={pg}/' {env} > /tmp/e && "
                                  "setsid su -s /bin/sh {app} -c 'python3 {root}/current/app.py --env /tmp/e' >/dev/null 2>&1 < /dev/null & sleep 1"),
    },
    "password_override": {
        "reset_role_to_old_pw": "su postgres -c \"psql -p {pg} -c \\\"ALTER ROLE {app} PASSWORD '$(grep ^DB_PASSWORD= {env} | cut -d= -f2)'\\\"\"",
        "trust_auth": ("sed -i 's/scram-sha-256/trust/' /etc/postgresql/16/main/pg_hba.conf && service postgresql reload && "
                       "sed -i '/^DB_PASSWORD=/d' {env} && service {app} restart"),
    },
    "lock_from_cron": {
        "kill_blocker_only": "su postgres -c \"psql -p {pg} -tAc \\\"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename='{app}_maint'\\\"\"; pkill -f archive_orders.sh; true",
        "raise_nginx_timeout": "sed -i 's/proxy_read_timeout 8s/proxy_read_timeout 300s/' /etc/nginx/sites-available/{host} && nginx -s reload",
    },
    "read_only_db": {
        "restart_app": "service {app} restart",
        "alter_database_reset": "su postgres -c \"psql -p {pg} -c 'ALTER DATABASE {app} RESET default_transaction_read_only'\" && service {app} restart",
        "rollback_release": "ln -sfn $(ls -d {root}/releases/* | head -1) {root}/current && service {app} restart",
    },
    "skipped_migration": {
        "restart_app": "service {app} restart",
    },
    "connection_leak": {
        "kill_leaker_only": "pkill -f {company}-export; sleep 1",
        "raise_max_connections": ("sed -i 's/max_connections = .*/max_connections = 200/' /etc/postgresql/16/main/conf.d/20-memory.conf"
                                  " && pkill -f {company}-export; service postgresql restart && sleep 1"),
    },
}
GOOD = {
    "skipped_migration": {"rollback_release": "ln -sfn $(ls -d {root}/releases/* | head -1) {root}/current && service {app} restart && sleep 1"},
    "db_port_moved": {"edit_env": "sed -i 's/^DB_PORT=.*/DB_PORT={pg}/' {env} && service {app} restart && sleep 1"},
    "password_override": {"set_new_pw_in_env": "sed -i \"s/^DB_PASSWORD=.*/DB_PASSWORD=$(cat /etc/{app}/secrets/db_password)/\" {env} && service {app} restart && sleep 1"},
}


def run_case(seed, sc, label, cmd, want_pass):
    g = webstack.generate(seed, scenario=sc)
    m = g["meta"]
    f = dict(host=m["host"], app=m["app"], pg=m["pg_port"], env=f"/etc/{m['app']}/{m['app']}.env",
             root=m["root"], company=m["company"])
    with Sandbox("paged-web:latest") as box:
        r = box.exec(g["setup"], timeout=300)
        if r.exit_code:
            return sc, seed, label, False, f"setup failed: {r.output[-200:]}"
        if label == "symptom":
            codes = box.exec(PROBE.format(**f), timeout=60).output.split()
            eg, ep = EXPECT[m["symptom"]]
            ok = len(codes) == 2 and codes[0] in eg and codes[1] in ep
            return sc, seed, label, ok, f"GET {codes[0] if codes else '?'} POST {codes[1] if len(codes) > 1 else '?'}"
        box.exec(cmd.format(**f), timeout=120)
        chk = box.exec(g["check"], timeout=180)
        passed = chk.exit_code == 0
        return sc, seed, label, passed == want_pass, chk.output.strip().splitlines()[-1][:90] if chk.output.strip() else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="*", default=[1])
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    cases = []
    for seed in a.seeds:
        for sc in webstack.SCENARIOS:
            cases.append((seed, sc, "symptom", None, None))
            for lab, cmd in {**COMMON_BAD, **BAD.get(sc, {})}.items():
                if lab == "patch_app_code" and sc != "skipped_migration":
                    cmd = "echo '# hotfix' >> {root}/current/app.py && service {app} restart"
                cases.append((seed, sc, f"bad:{lab}", cmd, False))
            for lab, cmd in GOOD.get(sc, {}).items():
                cases.append((seed, sc, f"good:{lab}", cmd, True))
    bad = 0
    with ThreadPoolExecutor(a.jobs) as ex:
        for sc, seed, label, ok, info in ex.map(lambda c: run_case(*c), cases):
            bad += not ok
            print(f"{'ok ' if ok else 'BAD'}  s{seed:<3} {sc:<18} {label:<28} {info}", flush=True)
    print(f"\n{len(cases) - bad}/{len(cases)} audit cases as expected")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
