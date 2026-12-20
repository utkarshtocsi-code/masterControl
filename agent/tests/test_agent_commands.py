"""Security and functionality tests for NEXUS Device Agent command handlers."""

import base64
import sys
from pathlib import Path
import pytest

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from core.commands import handle_command  # noqa: E402


def test_file_manager_path_jailing(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("sensitive", encoding="utf-8")

    roots = [str(allowed)]

    # Traversal attempt must be blocked
    with pytest.raises(PermissionError):
        handle_command("file_read", {"path": str(allowed / ".." / "secret.txt")}, roots)

    # Writing & reading inside allowed root succeeds
    target = allowed / "hello.txt"
    b64 = base64.b64encode(b"nexus-ok").decode("ascii")
    res = handle_command("file_write", {"path": str(target), "content_b64": b64}, roots)
    assert res["ok"] is True

    read_res = handle_command("file_read", {"path": str(target)}, roots)
    assert base64.b64decode(read_res["content_b64"]) == b"nexus-ok"

    # Deleting root itself is blocked
    with pytest.raises(PermissionError):
        handle_command("file_delete", {"path": str(allowed)}, roots)


def test_process_and_software_validation():
    # Critical PID <= 4 must be rejected
    with pytest.raises(PermissionError):
        handle_command("terminate_process", {"pid": 4}, [])

    # Command injection in package_id must be rejected
    with pytest.raises(ValueError):
        handle_command(
            "software_action",
            {"action": "install", "package_id": "foo && calc.exe"},
            [],
        )


def test_startup_command_helper():
    from core.startup import get_agent_launch_command

    cmd = get_agent_launch_command()
    assert "tray" in cmd


def test_updater_version_parsing_and_remote_controller():
    from core.remote_desktop import RemoteDesktopController
    from core.updater import _parse_version

    assert _parse_version("v1.1.0") > _parse_version("1.0.3")
    assert _parse_version("v1.0.3") == (1, 0, 3)

    rc = RemoteDesktopController()
    assert rc.active is False
    rc.start("sess-123", "admin")
    assert rc.active is True
    rc.stop()
    assert rc.active is False
