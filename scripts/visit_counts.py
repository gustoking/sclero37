"""Read SCLERO37 event totals for the last seven days using the operator's Wrangler login."""
import json
import os
import shutil
import subprocess
import urllib.request


def wrangler(*args):
    command = ["wrangler"] if shutil.which("wrangler") else ["npx", "--offline", "--yes", "wrangler"]
    output = subprocess.check_output(
        [*command, *args, "--json"],
        env={**os.environ, "WRANGLER_SEND_METRICS": "false", "WRANGLER_HIDE_BANNER": "true"},
    )
    return json.loads(output)


def main():
    accounts = wrangler("whoami")["accounts"]
    if len(accounts) != 1:
        raise SystemExit("Use a Wrangler profile with just the SCLERO37 account.")
    account = accounts[0]["id"]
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
