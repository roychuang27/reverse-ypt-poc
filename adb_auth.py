#!/usr/bin/env python3
"""Import the active YPT JWT from a USB-connected Android device via ADB.

Order of attempts:
1. Rooted read of FlutterSharedPreferences.xml
2. Existing `adb logcat -d` for `Authorization: JWT <token>`
3. Live `adb logcat -T 1` while launching YPT MainActivity

Never prints or logs the raw JWT token. Writes session.json atomically (mode 0600)
and emits a single secret-free JSON object on stdout.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PKG = "com.pallo.passiontimerscoped"
MAIN_ACTIVITY = f"{PKG}/.MainActivity"
PREFS_PATH = f"/data/data/{PKG}/shared_prefs/FlutterSharedPreferences.xml"
DEFAULT_API_BASE = "https://pi.tgclab.com"
DEFAULT_SESSION_FILE = (
    Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    / "ypt"
    / "session.json"
)

JWT_HEADER_RE = re.compile(
    r"Authorization:\s*JWT\s+([A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)",
    re.IGNORECASE,
)
HOST_RE = re.compile(r"https://(pi\.(?:tgclab\.com|pallo\.cn))")
PREF_JWT_RE = re.compile(r'<string\s+name="flutter\.jwt">([^<]+)</string>')
PREF_API_RE = re.compile(r'<string\s+name="flutter\.mainApiUrl">([^<]+)</string>')


def _redact_jwt(text: str) -> str:
    text = JWT_HEADER_RE.sub("Authorization: JWT [REDACTED]", text)
    return re.sub(
        r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b",
        "[REDACTED]",
        text,
    )


def write_session_atomic(path: Path | str, data: dict[str, Any]) -> None:
    """Write session JSON atomically with 0700 parent dir and 0600 file perms."""
    target = Path(path).expanduser()
    parent = target.resolve().parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(parent, 0o700)
    fd, tmp_path = tempfile.mkstemp(prefix=".ypt-session-", dir=str(parent))
    fd_closed = False
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fd_closed = True
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp_path, target)
        os.chmod(target, 0o600)
    except BaseException:
        if not fd_closed:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def find_adb() -> str | None:
    """Locate the adb executable."""
    found = shutil.which("adb")
    if found:
        return found
    for candidate in (
        "/opt/android-sdk/platform-tools/adb",
        os.path.expanduser("~/Android/Sdk/platform-tools/adb"),
    ):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def adb_cmd(adb: str, serial: str | None, *args: str) -> list[str]:
    """Build an adb command list with optional device serial."""
    cmd = [adb]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return cmd


def check_device(adb: str, serial: str | None) -> tuple[bool, str]:
    """Return (True, online_serial) or (False, error_message)."""
    try:
        proc = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=10)
    except Exception as exc:
        return False, f"Failed to run adb devices: {exc}"
    if proc.returncode != 0:
        return False, proc.stderr.strip() or "adb devices failed"

    online: list[str] = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            online.append(parts[0])
    if serial:
        if serial not in online:
            return False, f"ADB device '{serial}' not online (found: {online})"
        return True, serial
    if not online:
        return False, "No authorized ADB device connected"
    return True, online[0]


def try_root_prefs(adb: str, serial: str) -> tuple[str | None, str | None]:
    """Try reading YPT JWT and API URL from rooted shared preferences."""
    try:
        proc = subprocess.run(
            adb_cmd(adb, serial, "shell", "su", "-c", f"cat {PREFS_PATH}"),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except Exception:
        return None, None
    if proc.returncode != 0 or not proc.stdout:
        return None, None
    m_jwt = PREF_JWT_RE.search(proc.stdout)
    if not m_jwt:
        return None, None
    token = html.unescape(m_jwt.group(1)).strip()
    if token.count(".") != 2:
        return None, None
    m_api = PREF_API_RE.search(proc.stdout)
    api_base = html.unescape(m_api.group(1)).strip() if m_api else None
    return token, api_base


def scan_text_for_jwt(text: str) -> tuple[str | None, str | None]:
    """Scan log text for the most recent (jwt_token, api_host)."""
    token: str | None = None
    host: str | None = None
    for line in text.splitlines():
        hm = HOST_RE.search(line)
        if hm:
            host = "https://" + hm.group(1)
        jm = JWT_HEADER_RE.search(line)
        if jm:
            token = jm.group(1)
    return token, host


def try_existing_logcat(adb: str, serial: str) -> tuple[str | None, str | None]:
    """Scan dumped `adb logcat -d` for a JWT header."""
    try:
        proc = subprocess.run(
            adb_cmd(adb, serial, "logcat", "-d"),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
        )
    except Exception:
        return None, None
    if proc.returncode != 0 or not proc.stdout:
        return None, None
    return scan_text_for_jwt(proc.stdout)


def try_live_logcat(
    adb: str, serial: str, timeout: int, launch: bool
) -> tuple[str | None, str | None]:
    """Watch live `adb logcat -T 1`, optionally launching YPT to trigger a request."""
    proc = subprocess.Popen(
        adb_cmd(adb, serial, "logcat", "-T", "1"),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    host: str | None = None
    try:
        if launch:
            try:
                subprocess.run(
                    adb_cmd(adb, serial, "shell", "am", "start", "-n", MAIN_ACTIVITY),
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except Exception:
                pass
        deadline = time.monotonic() + max(5, timeout)
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        buf = ""
        while time.monotonic() < deadline:
            remaining = max(0.1, deadline - time.monotonic())
            ready, _, _ = select.select([fd], [], [], min(1.0, remaining))
            if not ready:
                continue
            chunk = os.read(fd, 8192)
            if not chunk:
                break
            buf += chunk.decode("utf-8", errors="replace")
            lines = buf.splitlines(keepends=True)
            buf = lines.pop() if lines and not lines[-1].endswith(("\n", "\r")) else ""
            for line in lines:
                hm = HOST_RE.search(line)
                if hm:
                    host = "https://" + hm.group(1)
                jm = JWT_HEADER_RE.search(line)
                if jm:
                    return jm.group(1), host
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
    return None, host


def verify_jwt(api_base: str, token: str, timeout: int = 15) -> tuple[bool, str, str]:
    """Verify JWT via GET /widget/log/day-week-month. Returns (ok, raw_body, err)."""
    url = api_base.rstrip("/") + "/widget/log/day-week-month"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/json",
            "Authorization": f"JWT {token}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(resp.getcode() or 0)
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        finally:
            exc.close()
        return False, err_body, _redact_jwt(f"HTTP {exc.code}")
    except Exception as exc:
        return False, "", _redact_jwt(str(exc))

    if status < 200 or status >= 300:
        return False, raw, f"HTTP {status}"
    try:
        parsed = json.loads(raw)
    except Exception:
        return False, raw, "Invalid JSON from /widget/log/day-week-month"
    if not isinstance(parsed, dict) or parsed.get("s") is False:
        return False, raw, "Server rejected JWT on /widget/log/day-week-month"
    return True, raw, ""


def _load_existing_session(path: Path | str) -> dict[str, Any]:
    try:
        raw = Path(path).expanduser().read_text(encoding="utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, ValueError):
        return {}


def import_jwt(
    *,
    api_base: str = DEFAULT_API_BASE,
    session_file: Path | str = DEFAULT_SESSION_FILE,
    timeout: int = 25,
    launch: bool = True,
    serial: str | None = None,
) -> tuple[int, dict[str, Any]]:
    """Run ADB JWT import and return (exit_code, secret_free_result)."""
    adb = find_adb()
    if not adb:
        return 1, {"ok": False, "error": "adb binary not found"}

    ok_dev, dev_or_err = check_device(adb, serial.strip() if serial else None)
    if not ok_dev:
        return 1, {"ok": False, "error": _redact_jwt(dev_or_err)}

    method = ""
    token, detected_host = try_root_prefs(adb, dev_or_err)
    if token:
        method = "root"
    if not token:
        tok, host = try_existing_logcat(adb, dev_or_err)
        detected_host = host or detected_host
        if tok:
            token, method = tok, "logcat"
    if not token:
        tok, host = try_live_logcat(adb, dev_or_err, timeout=timeout, launch=launch)
        detected_host = host or detected_host
        if tok:
            token, method = tok, "logcat"

    if not token:
        return 1, {
            "ok": False,
            "error": (
                "No 'Authorization: JWT ...' line found in ADB logcat. "
                "Unlock the phone, open YPT (or tap the YPT widget to refresh), and retry."
            ),
        }

    resolved_base = (api_base or "").strip().rstrip("/") or detected_host or DEFAULT_API_BASE
    if detected_host and resolved_base == DEFAULT_API_BASE and detected_host != DEFAULT_API_BASE:
        resolved_base = detected_host

    verified, raw_body, err = verify_jwt(resolved_base, token)
    if not verified:
        return 1, {
            "ok": False,
            "method": method,
            "apiBase": resolved_base,
            "error": _redact_jwt(f"Captured JWT failed verification on {resolved_base}: {err}"),
        }

    target = Path(session_file).expanduser()
    existing = _load_existing_session(target)
    existing.update(
        {
            "accessToken": token,
            "refreshToken": "",
            "provider": "adb",
            "apiBase": resolved_base,
        }
    )
    try:
        write_session_atomic(target, existing)
    except Exception as exc:
        return 1, {"ok": False, "error": _redact_jwt(f"Failed to write session.json: {exc}")}

    totals = json.loads(raw_body)
    return 0, {
        "ok": True,
        "method": method,
        "verified": True,
        "apiBase": resolved_base,
        "dayMs": totals.get("d"),
        "weekMs": totals.get("w"),
        "monthMs": totals.get("m"),
        "sessionFile": str(target),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint emitting a single secret-free JSON object."""
    parser = argparse.ArgumentParser(
        description="Import YPT JWT from a connected Android phone via ADB."
    )
    parser.add_argument("--api-base", default=DEFAULT_API_BASE, help="YPT API base URL")
    parser.add_argument(
        "--session-file",
        default=str(DEFAULT_SESSION_FILE),
        help="Destination session.json (mode 0600)",
    )
    parser.add_argument(
        "--timeout", type=int, default=25, help="Live logcat wait timeout in seconds"
    )
    parser.add_argument(
        "--no-launch", action="store_true", help="Do not launch YPT MainActivity to trigger refresh"
    )
    parser.add_argument("--serial", default="", help="Optional ADB device serial")
    args = parser.parse_args(argv)

    code, payload = import_jwt(
        api_base=args.api_base,
        session_file=args.session_file,
        timeout=args.timeout,
        launch=not args.no_launch,
        serial=args.serial or None,
    )
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
