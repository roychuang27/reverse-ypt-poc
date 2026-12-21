#!/usr/bin/env python3
"""Minimal YPT (Yeolpumta) API PoC CLI returning raw, unparsed API responses."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from adb_auth import DEFAULT_SESSION_FILE, import_jwt, write_session_atomic  # noqa: E402

REGION_URLS = {
    "global": "https://pi.tgclab.com",
    "china": "https://pi.pallo.cn",
}
_JWT_PREFIX_RE = re.compile(r"^JWT\s+", re.IGNORECASE)


def _clean_token(raw: str | None) -> str:
    if not raw:
        return ""
    return _JWT_PREFIX_RE.sub("", raw.strip()).strip()


def _load_session(path: Path | str) -> dict[str, Any]:
    try:
        raw = Path(path).expanduser().read_text(encoding="utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, ValueError):
        return {}


def _resolve_token(jwt_override: str | None, session_file: Path | str) -> str:
    cleaned = _clean_token(jwt_override)
    if cleaned:
        return cleaned
    saved = _load_session(session_file)
    for key in ("accessToken", "access_token", "token", "jwt"):
        val = saved.get(key)
        if isinstance(val, str):
            tok = _clean_token(val)
            if tok:
                return tok
    return ""


def _resolve_base_url(region: str, api_base: str | None) -> str:
    if api_base and api_base.strip():
        return api_base.strip().rstrip("/")
    return REGION_URLS[region]


def _ypt_today_date() -> str:
    return datetime.fromtimestamp(time.time() - 5 * 3600).strftime("%Y-%m-%d")


def raw_request(
    method: str,
    url: str,
    *,
    token: str,
    body: str | None = None,
    timeout: float = 15.0,
) -> tuple[int, str]:
    """Send an HTTP request and return (status_code, exact_raw_response_body)."""
    upper_method = method.upper()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
        "Authorization": f"JWT {token}",
    }
    if body is None and upper_method == "POST":
        body = "{}"
    data = body.encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=upper_method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(resp.getcode() or 200)
            raw = resp.read().decode("utf-8", errors="replace")
            return status, raw
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        finally:
            exc.close()
        return int(exc.code), raw
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(str(exc)) from exc


def _write_raw(text: str, stream: Any) -> None:
    stream.write(text)
    if text and not text.endswith("\n"):
        stream.write("\n")
    stream.flush()


def build_parser() -> argparse.ArgumentParser:
    """Build the PoC CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="poc.py",
        description="Minimal YPT API CLI that prints the original unparsed response body.",
    )
    parser.add_argument("--region", choices=("global", "china"), default="global")
    parser.add_argument("--api-base", default=None, help="Override API base URL")
    parser.add_argument("--jwt", default=None, help="Override JWT token")
    parser.add_argument(
        "--session-file",
        default=os.fspath(DEFAULT_SESSION_FILE),
        help="Path to session.json",
    )
    parser.add_argument("--device-model", default="ypt-poc", help="deviceModel for start/stop")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in seconds")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("totals", help="GET /widget/log/day-week-month")
    sub.add_parser("subjects", help="GET /widget/subjects-sm")
    day_p = sub.add_parser("day-log", help="GET /logs/day?date=YYYY-MM-DD")
    day_p.add_argument("--date", default=None, help="Override YYYY-MM-DD date")
    sub.add_parser("start", help="POST /study/start").add_argument("subject")
    sub.add_parser("stop", help="POST /study/stop").add_argument("subject")
    sub.add_parser("groups", help="GET /group/groups/v2")
    sub.add_parser("room", help="POST /logs/group-member/today").add_argument("group_id")
    sub.add_parser("room-v2", help="GET /logs/group/members/v2?groupID=<id>").add_argument(
        "group_id"
    )

    raw_p = sub.add_parser("raw", help="Send arbitrary METHOD PATH request")
    raw_p.add_argument("method")
    raw_p.add_argument("path")
    raw_p.add_argument("--body", default=None, help="Raw JSON request body string")

    sub.add_parser("auth", help="Verify JWT (arg or stdin) and save session.json").add_argument(
        "token", nargs="?", default=None
    )

    adb_p = sub.add_parser("adb", help="Import JWT from Android device via adb_auth.py")
    adb_p.add_argument("--timeout", type=int, default=25, dest="adb_timeout")
    adb_p.add_argument("--no-launch", action="store_true")
    adb_p.add_argument("--serial", default=None)
    return parser


def _resolve_endpoint(args: argparse.Namespace) -> tuple[str, str, str | None]:
    cmd = args.command
    if cmd == "totals":
        return "GET", "/widget/log/day-week-month", None
    if cmd == "subjects":
        return "GET", "/widget/subjects-sm", None
    if cmd == "day-log":
        date_str = args.date or _ypt_today_date()
        return "GET", f"/logs/day?date={urllib.parse.quote(date_str, safe='')}", None
    if cmd == "start":
        return "POST", "/study/start", json.dumps(
            {"subject": args.subject, "deviceModel": args.device_model}, ensure_ascii=False
        )
    if cmd == "stop":
        return "POST", "/study/stop", json.dumps(
            {"subject": args.subject, "deviceModel": args.device_model}, ensure_ascii=False
        )
    if cmd == "groups":
        return "GET", "/group/groups/v2", None
    if cmd == "room":
        try:
            gid = int(str(args.group_id).strip())
        except ValueError as exc:
            raise ValueError(f"Invalid group ID: {args.group_id!r}") from exc
        if gid <= 0:
            raise ValueError(f"Invalid group ID: {args.group_id!r}")
        return "POST", "/logs/group-member/today", json.dumps({"id": gid})
    if cmd == "room-v2":
        gid_str = str(args.group_id).strip()
        if not gid_str.isdigit() or int(gid_str) <= 0:
            raise ValueError(f"Invalid group ID: {args.group_id!r}")
        return "GET", f"/logs/group/members/v2?groupID={gid_str}", None
    if cmd == "raw":
        path = args.path if args.path.startswith("/") else "/" + args.path
        return args.method.upper(), path, args.body
    raise ValueError(f"Unknown command: {cmd}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    base_url = _resolve_base_url(args.region, args.api_base)

    if args.command == "adb":
        code, payload = import_jwt(
            api_base=base_url,
            session_file=args.session_file,
            timeout=args.adb_timeout,
            launch=not args.no_launch,
            serial=args.serial,
        )
        _write_raw(json.dumps(payload, ensure_ascii=False), sys.stdout)
        return code

    if args.command == "auth":
        raw_tok = args.token if args.token is not None else sys.stdin.read()
        token = _clean_token(raw_tok)
        if not token:
            sys.stderr.write("Missing JWT token\n")
            return 1
        try:
            status, body = raw_request(
                "GET", f"{base_url}/widget/log/day-week-month", token=token, timeout=args.timeout
            )
        except RuntimeError as exc:
            sys.stderr.write(f"Network error: {exc}\n")
            return 1
        if 200 <= status < 300:
            existing = _load_session(args.session_file)
            existing.update(
                {
                    "accessToken": token,
                    "refreshToken": "",
                    "provider": "jwt",
                    "apiBase": base_url,
                }
            )
            write_session_atomic(args.session_file, existing)
            _write_raw(body, sys.stdout)
            return 0
        _write_raw(body or f"HTTP {status}", sys.stderr)
        return 1

    token = _resolve_token(args.jwt, args.session_file)
    if not token:
        sys.stderr.write("Missing JWT token (run 'auth', 'adb', or pass --jwt)\n")
        return 1

    try:
        method, path, body_str = _resolve_endpoint(args)
        status, raw_body = raw_request(
            method, f"{base_url}{path}", token=token, body=body_str, timeout=args.timeout
        )
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    except RuntimeError as exc:
        sys.stderr.write(f"Network error: {exc}\n")
        return 1

    if 200 <= status < 300:
        _write_raw(raw_body, sys.stdout)
        return 0
    _write_raw(raw_body or f"HTTP {status}", sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
