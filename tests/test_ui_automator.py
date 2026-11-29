from pathlib import Path
from unittest.mock import MagicMock

import pytest

from greenlight_mcp.backup import GreenlightBackupRunner
from greenlight_mcp.models import ChoreFrequency, ChoreItem, ChoreType
from greenlight_mcp.ui_automator import AdbSession, ChildTabConfig, DeviceGeometry, GreenlightUIAutomator


def _make_fake_adb(tmp_path: Path) -> Path:
    adb = tmp_path / "adb"
    adb.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    adb.chmod(0o755)
    return adb


def test_adb_session_never_uses_shell_true(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    adb = _make_fake_adb(tmp_path)
    calls: list[tuple[list[str], bool]] = []

    def fake_subprocess_run(cmd, *, shell=False, **kwargs):
        calls.append((cmd, shell))
        res = MagicMock()
        res.returncode = 0
        res.stdout = (
            '<?xml version="1.0"?><hierarchy><node text="Chores" bounds="[10,20][110,120]"/></hierarchy>'
        )
        res.stderr = ""
        return res

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    session = AdbSession(adb_path=str(adb), device_serial="emulator-5554")
    session.tap(100, 200, delay=0)
    root = session.dump_ui_xml()

    assert root is not None
    assert all(is_shell is False for _, is_shell in calls)
    # Verify device temp XML cleanup executed in finally block
    assert any("rm" in cmd and "-f" in cmd for cmd, _ in calls)


def test_ui_automator_populate_and_wipe_flows(tmp_path: Path):
    adb = _make_fake_adb(tmp_path)
    session = MagicMock(spec=AdbSession)
    session.adb = str(adb)
    session.dump_ui_xml.return_value = None

    geom = DeviceGeometry(
        children=[
            ChildTabConfig(name="Zee", tab_x=140, tab_y=285, avatar_x=140, avatar_y=570),
            ChildTabConfig(name="Lex", tab_x=360, tab_y=285, avatar_x=360, avatar_y=570),
        ]
    )
    automator = GreenlightUIAutomator(session=session, geometry=geom, dry_run=False)
    chore = ChoreItem(
        title="Clean Bathroom",
        description="Wipe sink",
        amount=3.00,
        frequency=ChoreFrequency.WEEKLY,
        chore_type=ChoreType.PAY_PER_CHORE,
        days=["saturday"],
        child_name="All",
        requires_photo=True,
    )
    summary = automator.populate_chore(chore)
    assert summary["mode"] == "adb_live"
    assert session.tap.called
    assert session.input_text.called

    with pytest.raises(ValueError):
        automator.wipe_chores(max_iterations=0)


def test_backup_runner_creates_parameterized_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    adb = _make_fake_adb(tmp_path)

    def fake_subprocess_run(cmd, *, shell=False, **kwargs):
        # If pulling screenshot, create placeholder local file at destination argument
        if "pull" in cmd:
            Path(cmd[-1]).write_bytes(b"PNG_PLACEHOLDER")
        res = MagicMock()
        res.returncode = 0
        res.stdout = '<?xml version="1.0"?><hierarchy><node text="Chores" content-desc="" bounds="[0,0][50,50]"/></hierarchy>'
        res.stderr = ""
        return res

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)

    out_dir = tmp_path / "backups"
    runner = GreenlightBackupRunner(
        output_base_dir=out_dir,
        adb_path=str(adb),
        children=[ChildTabConfig(name="Zee", tab_x=140)],
    )
    # Speed up sleep calls during test
    monkeypatch.setattr("time.sleep", lambda _s: None)

    snap_dir = runner.perform_full_backup()
    assert (snap_dir / "backup_manifest.json").is_file()
    assert (snap_dir / "screenshots" / "zee_chores_top.png").is_file()
    assert (snap_dir / "raw_dumps" / "zee_top.xml").is_file()
    assert (out_dir / "LATEST_BACKUP.txt").is_file()
