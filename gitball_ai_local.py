"""Operator-only AI selection and bounded credential references for self-hosting."""
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import stat

from gitball_ai import ChatCompletion, grounded_answer

_MODES = {"sports-only", "minimal-ai", "full-ai"}
_ENV = re.compile(r"GITBALL_AI_KEY_[A-Z0-9_]{1,60}\Z")
_BASENAME = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,79}\Z")
_MODEL = re.compile(r"[a-zA-Z0-9_.:/-]{1,100}\Z")
_CLOUD_MODEL = re.compile(r"(?:^|[._:/-])cloud(?:$|[._:/-])", re.IGNORECASE)
_KEY = re.compile(r"[a-zA-Z0-9._~-]{8,512}\Z")


@dataclass(frozen=True)
class CredentialRef:
    kind: str
    name: str = field(repr=False)

    def __post_init__(self):
        pattern = {"env": _ENV, "file": _BASENAME}.get(self.kind) if isinstance(self.kind, str) else None
        if pattern is None or not isinstance(self.name, str) or pattern.fullmatch(self.name) is None:
            raise ValueError("Use a valid operator credential reference.")

    @classmethod
    def parse(cls, data):
        if not isinstance(data, Mapping) or set(data) != {"kind", "name"}:
            raise ValueError("Use a credential reference, not a raw key.")
        return cls(data["kind"], data["name"])


@dataclass(frozen=True)
class LocalAISettings:
    mode: str = "sports-only"
    provider: str | None = None
    model: str | None = None
    credential: CredentialRef | None = field(default=None, repr=False)

    def __post_init__(self):
        if not isinstance(self.mode, str) or self.mode not in _MODES:
            raise ValueError("Unknown local AI mode.")
        if self.mode == "sports-only":
            if any(item is not None for item in (self.provider, self.model, self.credential)):
                raise ValueError("Sports Only must not configure an AI provider.")
        elif self.provider == "local":
            if (not isinstance(self.model, str) or _MODEL.fullmatch(self.model) is None
                    or _CLOUD_MODEL.search(self.model) is not None
                    or "://" in self.model or self.credential is not None):
                raise ValueError("Use an approved local model without a hosted credential.")
        elif (self.mode != "minimal-ai" or self.provider != "openrouter-free"
              or self.model != "openrouter/free" or not isinstance(self.credential, CredentialRef)):
            raise ValueError("This provider, model and mode combination is not permitted.")

    @classmethod
    def parse(cls, data=None):
        if data is None:
            return cls()
        if not isinstance(data, Mapping) or set(data) - {"mode", "provider", "model", "credential"}:
            raise ValueError("Unknown AI configuration field.")
        ref = data.get("credential")
        return cls(data.get("mode", "sports-only"), data.get("provider"),
                   data.get("model"), CredentialRef.parse(ref) if ref is not None else None)


def _private_bytes(root, basename):
    if root is None or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("Private file credential access is unavailable.")
    root = Path(root)
    if not root.is_absolute() or len(root.parts) < 2 or ".." in root.parts:
        raise OSError("Use an absolute private credential directory.")
    folder_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with ExitStack() as close:
        directory = os.open("/", folder_flags)
        close.callback(os.close, directory)
        # Walk with directory descriptors so replaced/symlinked path elements
        # cannot redirect the final open. Only the final root must be private.
        for piece in root.parts[1:]:
            directory = os.open(piece, folder_flags, dir_fd=directory)
            close.callback(os.close, directory)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise OSError("Credential directory permissions are not private.")
        fd = os.open(basename, file_flags, dir_fd=directory)
        close.callback(os.close, fd)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or not 8 <= info.st_size <= 514):
            raise OSError("Credential file did not meet private-file requirements.")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read(515)


def _read_key(ref, root, environ):
    if ref.kind == "env":
        key = environ.get(ref.name)
    else:
        try:
            key = _private_bytes(root, ref.name).decode("ascii").removesuffix("\n").removesuffix("\r")
        except (OSError, UnicodeError, NotImplementedError, TypeError, ValueError):
            return None
    if not isinstance(key, str) or _KEY.fullmatch(key) is None:
        return None
    return key


def answer_local(question, candidates, settings, quota, *, deterministic_answer,
                 operator_enabled=False, user_opt_in=False, public_evidence=False,
                 remote_opt_in=False, offline_ollama_attested=False,
                 approved_local_models=(), credential_root=None, environ=None,
                 provider_factory=ChatCompletion):
    """Run deterministic sports first and only then consider an explicitly enabled AI.

    Configuration is operator-owned, not a bot argument. Provider and key
    objects are kept only for this call. None means the normal no-answer
    path after a deterministic miss; rendering and preferences remain with
    the caller. A trusted operator must attest to verified offline Ollama; a
    loopback HTTP address alone cannot establish that it never forwards.
    This module does not expose a CLI or a hosted settings route.
    """
    normal = deterministic_answer()
    if normal is not None:
        return normal
    if not (operator_enabled is True and user_opt_in is True and public_evidence is True and quota):
        return None
    if not isinstance(settings, LocalAISettings) or settings.mode == "sports-only":
        return None
    key = None
    if settings.provider == "local":
        if (offline_ollama_attested is not True
                or not isinstance(approved_local_models, (tuple, list, frozenset, set))
                or settings.model not in approved_local_models):
            return None
    else:
        if remote_opt_in is not True:
            return None
        key = _read_key(settings.credential, credential_root, os.environ if environ is None else environ)
        if key is None:
            return None
    try:
        provider = provider_factory(settings.provider, settings.model, key)
    except (OSError, ValueError, TypeError):
        return None
    return grounded_answer(question, candidates, provider, quota, operator_enabled=True,
                           user_opt_in=True, public_evidence=True)
