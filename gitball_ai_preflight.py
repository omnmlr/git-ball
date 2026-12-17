"""Offline, operator-only check of the optional AI configuration format."""
import json
import sys

from gitball_ai_local import LocalAISettings

_MAX_CONFIG_BYTES = 4096


def _unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate configuration field.")
        fields[key] = value
    return fields


def main():
    # Accept only stdin. Never repeat an argument, raw input, a model name,
    # a credential reference name, or a parser diagnostic in the output.
    if len(sys.argv) != 1:
        print("Read a JSON configuration from standard input; no arguments accepted.", file=sys.stderr)
        return 2
    try:
        raw = sys.stdin.buffer.read(_MAX_CONFIG_BYTES + 1)
        if len(raw) > _MAX_CONFIG_BYTES:
            raise ValueError("Configuration exceeds the size limit.")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
        if not isinstance(data, dict):
            raise ValueError("Pass a JSON object.")
        settings = LocalAISettings.parse(data)
    except (OSError, ValueError, TypeError, RecursionError):
        print("Invalid AI configuration. Use one JSON object with supported settings and references only.",
              file=sys.stderr)
        return 2

    prerequisites = []
    if settings.provider is not None:
        prerequisites.extend(["operator-enable", "user-opt-in", "public-evidence", "available-quota"])
    if settings.provider == "local":
        prerequisites.extend(["operator-approved-model", "operator-verified-offline-ollama"])
    elif settings.provider == "openrouter-free":
        prerequisites.extend(["per-request-remote-consent", "available-valid-credential", "provider-quota-and-access"])
    print(json.dumps({
        "configuration_valid": True,
        "mode": settings.mode,
        "provider": settings.provider,
        "credential_reference_kind": settings.credential.kind if settings.credential else None,
        "runtime_prerequisites_not_checked": prerequisites,
        "credentials_checked": False,
        "network_checked": False,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
