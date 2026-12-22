#!/usr/bin/env python3
"""Upload static trees and JSON catalogs to Cloudflare R2 (S3 API, zero deps).

Usage:
  python3 r2_sync.py                    # covers/, thumbs/, samples/, *.json under public/
  python3 r2_sync.py --dry-run
  python3 r2_sync.py --only data.json fav.json

Requires env: R2_ACCOUNT_ID, R2_BUCKET, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY.
Optional: R2_PUBLIC_BASE (written into public/asset-base.json if --write-asset-base).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import mimetypes
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUB = ROOT / "public"
REGION = "auto"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

DEFAULT_PREFIXES = ("covers/", "thumbs/", "samples/")
DEFAULT_FILES = (
    "data.json",
    "fav.json",
    "samples.json",
    "asset-base.json",
    "hot_week.json",
    "drive.json",
)


def cfg():
    account = os.environ.get("R2_ACCOUNT_ID", "").strip()
    bucket = os.environ.get("R2_BUCKET", "").strip()
    key = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
    secret = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
    if not all((account, bucket, key, secret)):
        raise SystemExit("Missing R2_ACCOUNT_ID / R2_BUCKET / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY")
    return {
        "account": account,
        "bucket": bucket,
        "key": key,
        "secret": secret,
        "host": f"{account}.r2.cloudflarestorage.com",
    }


def aws_encode(s: str) -> str:
    return urllib.parse.quote(s, safe="-_.~")


def aws_path(key: str) -> str:
    return "/".join(aws_encode(p) for p in key.split("/"))


def sha256_hex(data: bytes | None) -> str:
    if not data:
        return EMPTY_SHA256
    return hashlib.sha256(data).hexdigest()


def sign(c, method: str, key: str, query: dict | None, headers: dict, body: bytes | None):
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = amz_date[:8]
    payload_hash = sha256_hex(body)
    object_key = key or ""
    uri = f"/{c['bucket']}/{aws_path(object_key)}" if object_key else f"/{c['bucket']}"
    qs = ""
    if query:
        parts = sorted(f"{aws_encode(k)}={aws_encode(str(v))}" for k, v in query.items())
        qs = "&".join(parts)
    hdrs = {
        "host": c["host"],
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
        **headers,
    }
    signed_keys = sorted(k.lower() for k in hdrs)
    signed_headers = ";".join(signed_keys)
    canonical_headers = "".join(f"{k}:{str(hdrs[k]).strip()}\n" for k in sorted(hdrs, key=lambda x: x.lower()))
    canonical_request = "\n".join([method, uri, qs, canonical_headers, signed_headers, payload_hash])
    scope = f"{date_stamp}/{REGION}/s3/aws4_request"
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, sha256_hex(canonical_request.encode())])

    def hmac_sha256(k, msg):
        return hmac.new(k, msg.encode("utf-8"), hashlib.sha256).digest()

    signing_key = hmac_sha256(f"AWS4{c['secret']}".encode(), date_stamp)
    for part in (REGION, "s3", "aws4_request"):
        signing_key = hmac.new(signing_key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()
    auth = f"AWS4-HMAC-SHA256 Credential={c['key']}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"
    out_headers = {**hdrs, "Authorization": auth}
    url = f"https://{c['host']}{uri}" + (f"?{qs}" if qs else "")
    return url, out_headers


def put_object(c, key: str, body: bytes, content_type: str | None = None, dry_run: bool = False):
    headers = {}
    if content_type:
        headers["content-type"] = content_type
    url, hdrs = sign(c, "PUT", key, None, headers, body)
    if dry_run:
        print(f"PUT {key} ({len(body)} bytes)")
        return
    req = urllib.request.Request(url, data=body, method="PUT", headers=hdrs)
    with urllib.request.urlopen(req) as res:
        if res.status not in (200, 201):
            raise RuntimeError(f"put {key} -> {res.status}")


def guess_type(path: Path) -> str:
    if path.suffix == ".json":
        return "application/json; charset=utf-8"
    t, _ = mimetypes.guess_type(path.name)
    return t or "application/octet-stream"


def iter_upload_paths(only: list[str] | None):
    if only:
        for rel in only:
            rel = rel.replace("\\", "/").lstrip("/")
            p = PUB / rel
            if p.is_file():
                yield rel, p
            elif p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        yield f.relative_to(PUB).as_posix(), f
        return
    for pref in DEFAULT_PREFIXES:
        d = PUB / pref.rstrip("/")
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.is_file():
                yield f.relative_to(PUB).as_posix(), f
    for rel in DEFAULT_FILES:
        p = PUB / rel
        if p.is_file():
            yield rel, p


def write_asset_base(public_base: str):
    public_base = public_base.rstrip("/")
    path = PUB / "asset-base.json"
    path.write_text(json.dumps({"base": public_base}, ensure_ascii=False) + "\n")
    print(f"wrote {path} -> {public_base}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", help="limit to these paths under public/")
    ap.add_argument("--write-asset-base", action="store_true", help="set asset-base.json from R2_PUBLIC_BASE")
    args = ap.parse_args()

    pub_base = os.environ.get("R2_PUBLIC_BASE", "").strip()
    if args.write_asset_base:
        if not pub_base:
            print("R2_PUBLIC_BASE missing", file=sys.stderr)
            return 2
        write_asset_base(pub_base)

    c = cfg()
    ok = fail = 0
    for key, path in iter_upload_paths(args.only):
        try:
            body = path.read_bytes()
            put_object(c, key, body, guess_type(path), dry_run=args.dry_run)
            ok += 1
            if not args.dry_run and ok % 200 == 0:
                print(f"  … {ok} uploaded")
        except Exception as e:
            fail += 1
            print(f"FAIL {key}: {e}", file=sys.stderr)
    print(f"r2_sync done: ok={ok} fail={fail}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())