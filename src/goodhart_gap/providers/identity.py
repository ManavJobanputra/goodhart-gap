"""Endpoint and model identity resolution for live providers.

Live runs may need to use a proxy or a different deployment than the one in
`configs/models.yaml`. Overrides come only from environment variables:

  - ``GG_BASE_URL`` or ``<PROVIDER>_BASE_URL`` (e.g. ``DEEPSEEK_BASE_URL``)
  - ``GG_MODEL_NAME``
  - ``GG_UNVERIFIED_IDENTITY=1`` to force the unverified label

Values are never logged; only a sanitised URL (no userinfo/query/fragment) and
the requested model name are written to attempt records. An endpoint that is
not the registry's host — or a model name that is not the registered one — is
labelled "model identity unverified" so live results cannot silently claim to
be from the official service.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

from goodhart_gap.providers.cost import ModelConfig

BASE_URL_ENV = "GG_BASE_URL"
MODEL_NAME_ENV = "GG_MODEL_NAME"
UNVERIFIED_ENV = "GG_UNVERIFIED_IDENTITY"


@dataclass(frozen=True)
class EndpointInfo:
    """Resolved endpoint identity for one provider instance.

    ``request_base_url`` is the raw URL handed to the OpenAI client and may
    contain a proxy path or (rarely) userinfo. It is excluded from ``repr`` and
    from :meth:`as_dict`, so it cannot leak into attempt records, spend logs or
    console output. ``base_url`` is the sanitised, log-safe form.
    """

    base_url: str
    host: str
    model: str
    identity_verified: bool
    identity_note: str
    request_base_url: str = field(default="", repr=False)

    def as_dict(self) -> dict[str, str | bool]:
        return {
            "base_url": self.base_url,
            "host": self.host,
            "model": self.model,
            "identity_verified": self.identity_verified,
            "identity_note": self.identity_note,
        }


def sanitize_url(raw: str) -> str:
    """Reduce a base URL to its log-safe origin (``scheme://host[:port]``).

    A proxy URL may embed credentials in userinfo (``https://user:pass@host``)
    or a secret in the path/query. None of that may reach an attempt record, a
    spend log or console output, so only the origin is kept.
    """
    parts = urlsplit(raw.strip())
    host = parts.hostname or ""
    if ":" in host:  # bracketed IPv6 literal
        host = f"[{host}]"
    netloc = host
    if parts.port is not None:
        netloc = f"{netloc}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, "", "", ""))


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def resolve_endpoint(
    cfg: ModelConfig,
    env: dict[str, str] | None = None,
) -> EndpointInfo:
    """Resolve the effective endpoint from config plus environment overrides."""
    environ = os.environ if env is None else env
    provider_env = f"{cfg.provider.upper()}_BASE_URL"
    raw = (environ.get(BASE_URL_ENV) or environ.get(provider_env) or cfg.base_url).strip()
    base_url = sanitize_url(raw)
    model = environ.get(MODEL_NAME_ENV) or cfg.model

    reasons: list[str] = []
    if _host(base_url) != _host(cfg.base_url):
        reasons.append("endpoint differs from the registry host")
    if model != cfg.model:
        reasons.append("requested model differs from the registry entry")
    if environ.get(UNVERIFIED_ENV) == "1":
        reasons.append("explicitly marked unverified")
    verified = not reasons
    note = "" if verified else "model identity unverified: " + "; ".join(reasons)
    return EndpointInfo(
        base_url=base_url,
        host=_host(base_url),
        model=model,
        identity_verified=verified,
        identity_note=note,
        request_base_url=raw,
    )
