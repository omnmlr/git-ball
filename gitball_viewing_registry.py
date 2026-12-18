"""Preview and apply operator-reviewed viewing links. No URLs are fetched."""
import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from gitball_presentation import ViewingRegistry, _country, _text, _time


_FIXTURE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")


class RegistryConflict(RuntimeError):
    """Changes were not applied; preview again from the current registry."""


def _private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
        raise PermissionError("Use an operator-owned regular registry file, not a link.")
    if info.st_mode & 0o022:
        raise PermissionError("The registry must not be writable by group or others.")


@contextmanager
def _write_lock(path):
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise PermissionError("Applying changes currently requires private POSIX storage.")
    import fcntl

    _private_file(path)
    parent = path.parent.stat()
    if parent.st_uid != os.geteuid() or parent.st_mode & 0o022:
        raise PermissionError("Place the registry in an operator-owned directory.")
    lock = path.with_name("." + path.name + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise PermissionError("Use an operator-owned private registry lock.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RegistryConflict("The registry is being updated; preview again.") from exc
        yield
    finally:
        os.close(fd)


def _publish(path, content):
    # Keep the prior world/group read bits if the operator configured them
    # for a separate reader. Applying never widens the existing permissions.
    mode = stat.S_IMODE(path.lstat().st_mode) & 0o644
    fd, temp = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def _target(args):
    if _FIXTURE_ID.fullmatch(args.fixture_id) is None:
        raise ValueError("Use a fixture ID accepted by /watch (1–80 letters, numbers, underscores or hyphens).")
    return args.fixture_id, _country(args.country.upper()), _text(args.service, 80)


def _plan(args, original, registry):
    if args.command == "approve-host":
        # Shared registry parser is authoritative on exact host syntax.
        if args.host in original["approved_hosts"]:
            raise ValueError("Host is already on the exact allowlist.")
        original["approved_hosts"].append(args.host)
        return {"approved_host": args.host}
    fixture, country, service = _target(args)
    wanted = fixture, country, service
    index = next((i for i, item in enumerate(registry.entries)
                  if (item.fixture_id, item.country, item.service) == wanted), None)
    if args.command == "add":
        if index is not None:
            raise ValueError("Listing already exists; use update.")
        row = {"fixture_id": fixture, "country": country, "service": service,
               "watch_url": args.watch_url, "source_url": args.source_url,
               "verified_at": args.verified_at, "expires_at": args.expires_at}
        original["entries"].append(row)
        return row
    if index is None:
        raise ValueError("No exact fixture, country, and service listing matches.")
    row = original["entries"][index]
    if args.command == "disable":
        row["enabled"] = False
    else:
        fields = ("watch_url", "source_url", "verified_at", "expires_at")
        changes = {field: getattr(args, field) for field in fields if getattr(args, field) is not None}
        if not changes and not args.enable:
            raise ValueError("Supply at least one correction.")
        if args.enable or {"watch_url", "source_url", "expires_at"}.intersection(changes):
            if args.verified_at is None or _time(args.verified_at) <= _time(row["verified_at"]):
                raise ValueError("Changes to a link, expiry or visibility require a newer review timestamp.")
        row.update(changes)
        if args.enable:
            row["enabled"] = True
    return row


def _report(registry, at):
    return [
        {"fixture_id": row.fixture_id, "country": row.country, "service": row.service,
         "watch_url": row.watch_url, "source_url": row.source_url,
         "verified_at": row.verified_at.isoformat(), "expires_at": row.expires_at.isoformat(),
         "status": row.status(at)}
        for row in registry.entries
    ]


def _audit(registry, at, country, horizon):
    """Summarize review work without exposing link fields or probing a link."""
    if not 1 <= horizon <= 168:
        raise ValueError("Review horizon must be 1–168 hours.")
    country = _country(country.upper()) if country is not None else None
    counts = dict.fromkeys(("active", "expires-soon", "expired", "not-yet-in-window", "disabled"), 0)
    actions = []
    for row in registry.entries:
        if country is not None and row.country != country:
            continue
        status = row.status(at)
        if status == "active" and row.expires_at - at <= timedelta(hours=horizon):
            status = "expires-soon"
        counts[status] += 1
        reasons = []
        if status in ("expired", "expires-soon"):
            reasons.append(status)
        if _FIXTURE_ID.fullmatch(row.fixture_id) is None:
            reasons.append("unreachable-watch-code")
        if reasons:
            actions.append({
                "fixture_id": row.fixture_id, "country": row.country, "service": row.service,
                "expires_at": row.expires_at.isoformat(), "reasons": reasons,
            })
    actions.sort(key=lambda row: (row["country"], row["fixture_id"], row["service"]))
    return {"at": at.isoformat(), "country": country, "horizon_hours": horizon,
            "counts": counts, "review": actions, "network_checked": False}


def execute(args):
    at = _time(args.at) if args.at else datetime.now(timezone.utc)
    if args.apply and not args.expect:
        raise ValueError("Apply requires the exact --expect digest from a preview.")
    if args.expect and not args.apply:
        raise ValueError("--expect is only used with --apply.")
    with _write_lock(args.registry) if args.apply else nullcontext():
        raw = ViewingRegistry.read_raw(args.registry)
        current = hashlib.sha256(raw).hexdigest()
        if args.apply and current != args.expect:
            raise RegistryConflict("Registry changed since preview; no writes applied.")
        registry = ViewingRegistry.parse(raw)
        if args.command == "audit":
            return {"revision": current, **_audit(registry, at, args.country, args.horizon_hours)}
        original = json.loads(raw)
        if args.command == "validate":
            return {"revision": current, "approved_hosts": original["approved_hosts"],
                    "links": "operator-reviewed; network not checked", "entries": _report(registry, at)}
        changed = _plan(args, original, registry)
        next_raw = (json.dumps(original, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
        parsed = ViewingRegistry.parse(next_raw)
        out = {"revision": current, "applied": args.apply, "change": changed,
               "new_revision": hashlib.sha256(next_raw).hexdigest()}
        if args.command != "approve-host":
            find = (changed["fixture_id"], changed["country"], changed["service"])
            out["status"] = next(e.status(at) for e in parsed.entries if (e.fixture_id, e.country, e.service) == find)
        if args.apply:
            _publish(args.registry, next_raw)
        return out


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--at", help="RFC 3339 timestamp for offline review-status reporting")
    commands = parser.add_subparsers(dest="command", required=True)
    parser_validate = commands.add_parser("validate", help="validate and report active, expired and disabled entries")
    parser_validate.set_defaults(apply=False, expect=None)
    audit = commands.add_parser("audit", help="summarize renewals and codes without separate watch/source link fields")
    audit.set_defaults(apply=False, expect=None)
    audit.add_argument("--country", help="report only this country code")
    audit.add_argument("--horizon-hours", type=int, default=48, help="flag active listings expiring within 1–168 hours")
    for name in ("approve-host", "add", "update", "disable"):
        command = commands.add_parser(name, help="preview by default; add --apply and reviewed revision to write")
        command.add_argument("--apply", action="store_true")
        command.add_argument("--expect", help="exact revision reported by preview")
        if name == "approve-host":
            command.add_argument("host")
            continue
        command.add_argument("fixture_id")
        command.add_argument("country")
        command.add_argument("service")
        if name in ("add", "update"):
            for field in ("watch-url", "source-url", "verified-at", "expires-at"):
                command.add_argument("--" + field, required=name == "add")
        if name == "update":
            command.add_argument("--enable", action="store_true", help="re-enable only after fresh review")
    return parser


def main():
    parser = build_parser()
    try:
        print(json.dumps(execute(parser.parse_args()), indent=2, ensure_ascii=False))
    except RegistryConflict as exc:
        parser.exit(3, str(exc) + "\n")
    except (ValueError, PermissionError) as exc:
        parser.exit(2, str(exc) + "\n")
    except (OSError, RecursionError):
        parser.exit(2, "Registry unavailable. Check the operator-owned path and file permissions.\n")


if __name__ == "__main__":
    main()
