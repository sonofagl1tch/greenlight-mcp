from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import subprocess  # nosec B404
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as SafeET

from .models import ChoreItem, ChoreType

logger = logging.getLogger("greenlight_mcp.ui_automator")

SAFE_SERIAL_REGEX = re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")
SAFE_REMOTE_NAME_REGEX = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
BOUNDS_REGEX = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")

# Characters safe to pass to Android's `input text` command once escaped
_ADB_SHELL_ESCAPE_CHARS = frozenset(
    {
        "&",
        "(",
        ")",
        ";",
        "<",
        ">",
        "|",
        "*",
        "?",
        "[",
        "]",
        "$",
        "`",
        '"',
        "'",
        "\\",
        "+",
        "#",
        "~",
        "!",
        "{",
        "}",
        ":",
        "/",
    }
)

DAY_X_COORDINATES: dict[str, int] = {
    "sunday": 130,
    "monday": 255,
    "tuesday": 380,
    "wednesday": 500,
    "thursday": 625,
    "friday": 745,
    "saturday": 870,
}


@dataclass(frozen=True)
class ChildTabConfig:
    """Screen coordinates for a child profile tab and avatar on a 1280x2856 reference display."""

    name: str
    tab_x: int
    tab_y: int = 285
    avatar_x: int = 140
    avatar_y: int = 570

    @property
    def slug(self) -> str:
        cleaned = re.sub(r"[^a-z0-9]+", "_", self.name.strip().lower()).strip("_")
        return cleaned or "child"


DEFAULT_CHILD_TABS: tuple[ChildTabConfig, ...] = (
    ChildTabConfig(name="Zee", tab_x=140, tab_y=285, avatar_x=140, avatar_y=570),
    ChildTabConfig(name="Lex", tab_x=360, tab_y=285, avatar_x=360, avatar_y=570),
    ChildTabConfig(name="Vladito", tab_x=580, tab_y=285, avatar_x=580, avatar_y=570),
)


@dataclass
class DeviceGeometry:
    """Touch geometry defaults tuned for 1280x2856 @ 560dpi Android Virtual Devices."""

    chores_nav_tab: tuple[int, int] = (640, 2740)
    add_chore_fallback: tuple[int, int] = (982, 1620)
    create_new_chore_fallback: tuple[int, int] = (640, 410)
    title_field: tuple[int, int] = (400, 920)
    description_field: tuple[int, int] = (400, 1200)
    repeats_toggle: tuple[int, int] = (1115, 1410)
    daily_button: tuple[int, int] = (270, 1550)
    weekly_button: tuple[int, int] = (500, 1550)
    weekly_day_y: int = 1735
    pay_per_chore_radio: tuple[int, int] = (870, 2110)
    amount_card: tuple[int, int] = (830, 2033)
    amount_input: tuple[int, int] = (640, 480)
    delete_bucket_icon: tuple[int, int] = (1200, 1115)
    spend_percent_input: tuple[int, int] = (1000, 915)
    save_amount_button: tuple[int, int] = (1050, 240)
    allowance_photo_checkbox: tuple[int, int] = (130, 2410)
    ppc_photo_checkbox: tuple[int, int] = (130, 2210)
    save_chore_button: tuple[int, int] = (640, 2650)
    top_chore_card: tuple[int, int] = (550, 2260)
    edit_chore_fallback: tuple[int, int] = (640, 2660)
    delete_chore_fallback: tuple[int, int] = (640, 2460)
    confirm_delete_fallback: tuple[int, int] = (960, 1701)
    children: list[ChildTabConfig] = field(default_factory=lambda: list(DEFAULT_CHILD_TABS))


def find_adb(explicit_path: str | None = None) -> str:
    """Locate a verified absolute path to the Android SDK `adb` executable."""
    candidates: list[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env_adb = os.getenv("ADB_PATH", "").strip()
    if env_adb:
        candidates.append(env_adb)

    for sdk_env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        sdk_dir = os.getenv(sdk_env, "").strip()
        if sdk_dir:
            candidates.append(str(Path(sdk_dir) / "platform-tools" / "adb"))

    candidates.extend(
        [
            str(Path.home() / "Library" / "Android" / "sdk" / "platform-tools" / "adb"),
            str(Path.home() / "Android" / "Sdk" / "platform-tools" / "adb"),
            "/opt/homebrew/bin/adb",
            "/usr/local/bin/adb",
        ]
    )

    which_adb = shutil.which("adb")
    if which_adb:
        candidates.append(which_adb)

    for candidate in candidates:
        resolved = Path(candidate).expanduser().resolve()
        if resolved.is_file() and os.access(resolved, os.X_OK):
            return str(resolved)

    raise FileNotFoundError(
        "Could not locate 'adb' executable. Install Android SDK platform-tools or set ADB_PATH."
    )


def sanitize_adb_text(text: str) -> str:
    """Sanitize and escape text for `adb shell input text` without allowing command injection."""
    # Strip control characters (newlines, carriage returns, nulls, tabs)
    printable = "".join(ch for ch in text if 32 <= ord(ch) <= 126)
    escaped: list[str] = []
    for ch in printable:
        if ch == " ":
            escaped.append("%s")
        elif ch in _ADB_SHELL_ESCAPE_CHARS:
            escaped.append(f"\\{ch}")
        else:
            escaped.append(ch)
    return "".join(escaped)


class AdbSession:
    """Shell-free, timeout-bounded wrapper around Android Debug Bridge (`adb`)."""

    def __init__(
        self,
        adb_path: str | None = None,
        device_serial: str | None = None,
        timeout_seconds: float = 30.0,
    ):
        self.adb = find_adb(adb_path)
        if device_serial is not None:
            cleaned_serial = device_serial.strip()
            if not SAFE_SERIAL_REGEX.fullmatch(cleaned_serial):
                raise ValueError(f"Invalid ADB device serial: '{device_serial}'")
            self.device_serial: str | None = cleaned_serial
        else:
            self.device_serial = None
        self.timeout_seconds = timeout_seconds

    def run(self, *args: str, check: bool = True) -> str:
        """Execute `adb` directly with `shell=False` and discrete argument vectors."""
        cmd: list[str] = [self.adb]
        if self.device_serial:
            cmd.extend(["-s", self.device_serial])
        cmd.extend(str(a) for a in args)

        res = subprocess.run(  # noqa: S603  # nosec B603
            cmd,
            shell=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        if check and res.returncode != 0:
            stderr = res.stderr.strip()[:200]
            raise RuntimeError(f"ADB command failed (exit {res.returncode}): {stderr}")
        return res.stdout

    def tap(self, x: int, y: int, delay: float = 1.0) -> None:
        self.run("shell", "input", "tap", str(int(x)), str(int(y)))
        if delay > 0:
            time.sleep(delay)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300, delay: float = 1.0) -> None:
        self.run(
            "shell",
            "input",
            "swipe",
            str(int(x1)),
            str(int(y1)),
            str(int(x2)),
            str(int(y2)),
            str(int(duration_ms)),
        )
        if delay > 0:
            time.sleep(delay)

    def long_press(self, x: int, y: int, duration_ms: int = 1200, delay: float = 1.5) -> None:
        self.swipe(x, y, x, y, duration_ms=duration_ms, delay=delay)

    def keyevent(self, keycode: str | int, delay: float = 0.5) -> None:
        code_str = str(keycode).strip()
        if not re.fullmatch(r"[A-Z0-9_]{1,32}", code_str):
            raise ValueError(f"Invalid keycode: {keycode}")
        self.run("shell", "input", "keyevent", code_str)
        if delay > 0:
            time.sleep(delay)

    def input_text(self, text: str, delay: float = 0.5) -> None:
        escaped = sanitize_adb_text(text)
        if not escaped:
            return
        self.run("shell", "input", "text", escaped)
        if delay > 0:
            time.sleep(delay)

    def _remote_tmp_path(self, prefix: str, suffix: str) -> str:
        token = secrets.token_hex(6)
        filename = f"{prefix}_{token}{suffix}"
        if not SAFE_REMOTE_NAME_REGEX.fullmatch(filename):
            raise ValueError("Invalid temporary filename generated.")
        return f"/data/local/tmp/{filename}"

    def take_screenshot(self, local_target: Path) -> Path:
        remote_tmp = self._remote_tmp_path("gl_screen", ".png")
        try:
            self.run("shell", "screencap", "-p", remote_tmp)
            local_target.parent.mkdir(parents=True, exist_ok=True)
            self.run("pull", remote_tmp, str(local_target))
        finally:
            self.run("shell", "rm", "-f", remote_tmp, check=False)
        return local_target

    def dump_ui_xml(self, save_raw_path: Path | None = None) -> Any | None:
        """Dump UIAutomator hierarchy on device, parse via defusedxml, and clean up device temp file."""
        remote_tmp = self._remote_tmp_path("gl_ui", ".xml")
        try:
            self.run("shell", "uiautomator", "dump", remote_tmp)
            xml_content = self.run("shell", "cat", remote_tmp)
        finally:
            self.run("shell", "rm", "-f", remote_tmp, check=False)

        if save_raw_path is not None:
            save_raw_path.parent.mkdir(parents=True, exist_ok=True)
            save_raw_path.write_text(xml_content, encoding="utf-8")

        xml_start = xml_content.find("<?xml")
        if xml_start != -1:
            xml_content = xml_content[xml_start:]

        if not xml_content.strip():
            return None

        try:
            return SafeET.fromstring(xml_content)
        except Exception as exc:
            logger.warning("Failed to parse UIAutomator XML safely: %s", exc)
            return None


def find_node_by_text(root: Any | None, text: str, *, exact: bool = False) -> Any | None:
    if root is None:
        return None
    target = text.lower()
    for node in root.iter():
        val = (node.attrib.get("text", "") or node.attrib.get("content-desc", "")).strip()
        if not val:
            continue
        if exact and val == text:
            return node
        if not exact and target in val.lower():
            return node
    return None


def get_node_center(node: Any | None) -> tuple[int, int] | None:
    if node is None:
        return None
    bounds = node.attrib.get("bounds", "")
    match = BOUNDS_REGEX.match(bounds)
    if match:
        x1, y1, x2, y2 = (int(g) for g in match.groups())
        return (x1 + x2) // 2, (y1 + y2) // 2
    return None


class GreenlightUIAutomator:
    """Jetpack Compose UI automation driver for populating and wiping Greenlight chores via ADB."""

    def __init__(
        self,
        session: AdbSession | None = None,
        geometry: DeviceGeometry | None = None,
        dry_run: bool = False,
    ):
        self.dry_run = dry_run
        self.geometry = geometry or DeviceGeometry()
        self.session = None if dry_run and session is None else (session or AdbSession())

    def _resolve_child_tab(self, child_name: str | None) -> ChildTabConfig:
        children = self.geometry.children or list(DEFAULT_CHILD_TABS)
        if not child_name or child_name.strip().lower() in ("all", "both", "everyone", "any"):
            return children[-1] if len(children) > 1 else children[0]
        target = child_name.strip().lower()
        for child in children:
            if child.name.lower() == target or child.name.lower().startswith(target):
                return child
        return children[0]

    def _tap_node_or_fallback(
        self,
        root: Any | None,
        label: str,
        fallback: tuple[int, int],
        delay: float = 1.5,
        *,
        exact: bool = False,
    ) -> None:
        if self.session is None:
            raise RuntimeError("ADB session is not initialized.")
        node = find_node_by_text(root, label, exact=exact)
        center = get_node_center(node)
        if center:
            logger.info("Tapping UI node '%s' at %s", label, center)
            self.session.tap(center[0], center[1], delay=delay)
        else:
            logger.info("Node '%s' not found; tapping fallback %s", label, fallback)
            self.session.tap(fallback[0], fallback[1], delay=delay)

    def return_to_chores_home(self) -> None:
        if self.dry_run or self.session is None:
            return
        for _ in range(3):
            root = self.session.dump_ui_xml()
            if (
                find_node_by_text(root, "Chores") is not None
                and find_node_by_text(root, "Earnings") is not None
            ):
                return
            self.session.keyevent("4", delay=1.0)
        cx, cy = self.geometry.chores_nav_tab
        self.session.tap(cx, cy, delay=1.5)

    def populate_chore(self, chore: ChoreItem) -> dict[str, Any]:
        """Populate a single validated ChoreItem via the Greenlight mobile UI."""
        child_label = chore.child_name or "All"
        summary = {
            "title": chore.title,
            "child_name": child_label,
            "frequency": chore.frequency.value,
            "chore_type": chore.chore_type.value,
            "amount": chore.amount,
            "days": chore.days,
            "requires_photo": chore.requires_photo,
            "mode": "dry_run" if self.dry_run else "adb_live",
        }
        if self.dry_run or self.session is None:
            logger.info("[DRY RUN] Would populate chore via UI: %s", summary)
            return summary

        self.return_to_chores_home()
        primary_tab = self._resolve_child_tab(chore.child_name)
        self.session.tap(primary_tab.tab_x, primary_tab.tab_y, delay=1.2)

        root = self.session.dump_ui_xml()
        self._tap_node_or_fallback(root, "Add chore", self.geometry.add_chore_fallback, delay=2.0)

        root = self.session.dump_ui_xml()
        self._tap_node_or_fallback(
            root, "Create a new chore", self.geometry.create_new_chore_fallback, delay=2.0
        )

        if child_label.strip().lower() in ("all", "both", "everyone", "any"):
            for child_cfg in self.geometry.children:
                if child_cfg.name != primary_tab.name:
                    self.session.tap(child_cfg.avatar_x, child_cfg.avatar_y, delay=0.6)

        tx, ty = self.geometry.title_field
        self.session.tap(tx, ty, delay=0.8)
        self.session.input_text(chore.title, delay=0.5)

        if chore.description:
            dx, dy = self.geometry.description_field
            self.session.tap(dx, dy, delay=0.8)
            self.session.input_text(chore.description, delay=0.5)

        rx, ry = self.geometry.repeats_toggle
        self.session.tap(rx, ry, delay=1.0)

        if chore.frequency.value == "daily":
            bx, by = self.geometry.daily_button
            self.session.tap(bx, by, delay=0.6)
        elif chore.frequency.value == "weekly":
            wx, wy = self.geometry.weekly_button
            self.session.tap(wx, wy, delay=0.8)
            for day in chore.days:
                day_x = DAY_X_COORDINATES.get(day.lower())
                if day_x is not None:
                    self.session.tap(day_x, self.geometry.weekly_day_y, delay=0.5)

        self.session.swipe(640, 2200, 640, 1000, duration_ms=300, delay=1.2)

        if chore.chore_type == ChoreType.PAY_PER_CHORE:
            px, py = self.geometry.pay_per_chore_radio
            self.session.tap(px, py, delay=1.0)
            ax, ay = self.geometry.amount_card
            self.session.tap(ax, ay, delay=2.0)

            ix, iy = self.geometry.amount_input
            self.session.tap(ix, iy, delay=1.0)
            self.session.input_text(f"{chore.amount:.2f}", delay=0.8)

            # Remove default Savings & Giving split buckets and set Spend Anywhere to 100%
            del_x, del_y = self.geometry.delete_bucket_icon
            self.session.tap(del_x, del_y, delay=0.5)
            self.session.tap(del_x, del_y, delay=0.5)

            sx, sy = self.geometry.spend_percent_input
            self.session.tap(sx, sy, delay=0.5)
            self.session.keyevent("KEYCODE_DEL", delay=0.2)
            self.session.keyevent("KEYCODE_DEL", delay=0.2)
            self.session.input_text("100", delay=0.6)

            sav_x, sav_y = self.geometry.save_amount_button
            self.session.tap(sav_x, sav_y, delay=2.0)

            if chore.requires_photo:
                ph_x, ph_y = self.geometry.ppc_photo_checkbox
                self.session.tap(ph_x, ph_y, delay=0.6)
        else:
            if chore.requires_photo:
                ph_x, ph_y = self.geometry.allowance_photo_checkbox
                self.session.tap(ph_x, ph_y, delay=0.6)

        sc_x, sc_y = self.geometry.save_chore_button
        self.session.tap(sc_x, sc_y, delay=3.0)
        return summary

    def populate_batch(self, chores: list[ChoreItem]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for idx, chore in enumerate(chores, start=1):
            logger.info("Populating chore %d/%d: %s", idx, len(chores), chore.title)
            results.append(self.populate_chore(chore))
        self.return_to_chores_home()
        return results

    def delete_top_chore_once(self) -> bool:
        """Delete a single top chore card via long-press, handling recurrence and participant modals."""
        if self.dry_run or self.session is None:
            logger.info("[DRY RUN] Would execute single chore deletion cycle.")
            return False

        cx, cy = self.geometry.chores_nav_tab
        self.session.tap(cx, cy, delay=1.0)

        root = self.session.dump_ui_xml()
        if (
            find_node_by_text(root, "No chores") is not None
            and find_node_by_text(root, "Edit Chore") is None
        ):
            logger.info("No chores detected on current view.")
            return False

        card_x, card_y = self.geometry.top_chore_card
        self.session.long_press(card_x, card_y, duration_ms=1200, delay=2.0)

        root = self.session.dump_ui_xml()
        self._tap_node_or_fallback(root, "Edit Chore", self.geometry.edit_chore_fallback, delay=2.0)

        root = self.session.dump_ui_xml()
        occ_node = find_node_by_text(root, "Edit all occurrences")
        occ_center = get_node_center(occ_node)
        if occ_center:
            self.session.tap(occ_center[0], occ_center[1], delay=2.0)
            root = self.session.dump_ui_xml()
            part_node = find_node_by_text(root, "Edit chore for all participants") or find_node_by_text(
                root, "Edit chore for"
            )
            part_center = get_node_center(part_node)
            if part_center:
                self.session.tap(part_center[0], part_center[1], delay=2.0)

        self.session.swipe(640, 2200, 640, 600, duration_ms=300, delay=1.5)

        root = self.session.dump_ui_xml()
        self._tap_node_or_fallback(root, "Delete chore", self.geometry.delete_chore_fallback, delay=2.0)

        root = self.session.dump_ui_xml()
        self._tap_node_or_fallback(
            root,
            "Delete",
            self.geometry.confirm_delete_fallback,
            delay=2.5,
            exact=True,
        )
        return True

    def wipe_chores(self, max_iterations: int = 20) -> int:
        """Delete up to `max_iterations` chores on the active screen."""
        if max_iterations < 1 or max_iterations > 200:
            raise ValueError("max_iterations must be between 1 and 200.")
        if self.dry_run:
            logger.info("[DRY RUN] Would wipe up to %d chores.", max_iterations)
            return 0

        deleted = 0
        for _ in range(max_iterations):
            if not self.delete_top_chore_once():
                break
            deleted += 1
        return deleted
