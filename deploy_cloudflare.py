#!/usr/bin/env python3
"""Scrape, sync static assets to R2, deploy Worker + slim public/ to Cloudflare.

Usage:
  python3 deploy_cloudflare.py
  python3 deploy_cloudflare.py --no-scrape --no-r2
  python3 deploy_cloudflare.py --dry-run

Env:
  R2_ACCOUNT_ID, R2_BUCKET, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_PUBLIC_BASE
  CLOUDFLARE_API_TOKEN (and optionally CLOUDFLARE_ACCOUNT_ID) for wrangler deploy
  Worker secrets (FEED_KEY, TORLINK_URL, TORLINK_TOKEN, R2_*, …) via dashboard or wrangler secret put
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(cmd: list[str], **kwargs) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, **kwargs)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-scrape", action="store_true")
    ap.add_argument("--no-r2", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--name", default=os.environ.get("CF_WORKER_NAME", "jav-archives"))
    args = ap.parse_args()

    if not args.no_scrape:
        run([sys.executable, str(ROOT / "scrape.py")])

    if not args.no_r2:
        r2_cmd = [sys.executable, str(ROOT / "r2_sync.py"), "--write-asset-base"]
        if args.dry_run:
            r2_cmd.append("--dry-run")
        run(r2_cmd)

    deploy = ["npx", "--yes", "wrangler@4", "deploy", "--config", str(ROOT / "wrangler.jsonc")]
    if args.name:
        deploy.extend(["--name", args.name])
    if args.dry_run:
        print("dry-run: would run", " ".join(deploy))
        return 0
    run(deploy, cwd=str(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())