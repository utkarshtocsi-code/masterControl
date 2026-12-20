"""SHA-256 verified self-updater for NEXUS ADMIN Desktop Console."""

import sys
from pathlib import Path

# Reuse identical updater logic
_AGENT_CORE = Path(__file__).resolve().parent.parent / "agent"
if str(_AGENT_CORE) not in sys.path:
    sys.path.insert(0, str(_AGENT_CORE))

from core.updater import (  # noqa: E402,F401
    APP_VERSION,
    check_for_update,
    cleanup_old_binary,
    download_and_apply_update,
)
