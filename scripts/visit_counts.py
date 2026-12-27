"""Read SCLERO37 event totals for the last seven days using the operator's Wrangler login."""
import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path

ACCOUNT_FILE = Path(__file__).resolve().parent.parent / "state" / "cloudflare-account-id"


def wrangler(*args):
    command = ["wrangler"] if shutil.which("wrangler") else ["npx", "--offline", "--yes", "wrangler"]
    output = subprocess.check_output(
        [*command, *args, "--json"],
        env={**os.environ, "WRANGLER_SEND_METRICS": "false", "WRANGLER_HIDE_BANNER": "true"},
    )
    return json.loads(output)


def account_id():
    """The project's own Cloudflare account: env var, then the untracked local file, then the only account."""
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        return os.environ["CLOUDFLARE_ACCOUNT_ID"]
    if ACCOUNT_FILE.exists():
        return ACCOUNT_FILE.read_text().strip()
    accounts = wrangler("whoami")["accounts"]
    if len(accounts) != 1:
        raise SystemExit("Put the SCLERO37 Cloudflare account id in state/cloudflare-account-id.")
    return accounts[0]["id"]


def main():
    account = account_id()
    token = wrangler("auth", "token")["token"]
    query = """SELECT blob1 AS kind, blob2 AS label, SUM(_sample_interval) AS total
               FROM sclero37_counts WHERE timestamp >= NOW() - INTERVAL '7' DAY
               GROUP BY blob1, blob2 ORDER BY kind, total DESC"""
    request = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/analytics_engine/sql",
        data=query.encode(), headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        rows = json.load(response)["data"]
    print("SCLERO37 events in the last 7 days (repeat visits included)")
    for row in rows:
        print(f"{row['kind']:6} {row['total']:>8}  {row['label']}")


if __name__ == "__main__":
    main()
