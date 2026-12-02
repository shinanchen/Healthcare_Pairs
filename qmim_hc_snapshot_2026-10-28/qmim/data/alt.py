"""JPM DataQuery and GS Marquee through the monitor hub's shared client (``_monitor_hub/alt_sources.py``).

Credentials stay inside the hub client; this module only ever reports ``SET`` / ``MISSING`` and never
prints, logs or stores secrets or tokens.
"""

from __future__ import annotations

from qmim.data.lseg import hub


def credential_status() -> dict[str, str]:
    return hub().credential_status()


def dataquery():
    return hub().DataQuery.from_config()


def marquee():
    return hub().Marquee.from_config()


def safe_error(exc: BaseException) -> str:
    """Short, secret-free description of a source error plus the hub's classification."""
    a = hub()
    return f"{a.error_kind(exc)}: {str(exc)[:160]}"
