from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any

from .ui_automator import DEFAULT_CHILD_TABS, AdbSession, ChildTabConfig, find_adb

logger = logging.getLogger("greenlight_mcp.backup")

__all__ = ["GreenlightBackupRunner", "find_adb"]


class GreenlightBackupRunner:
    """Perform state backup and visual snapshotting of Greenlight from an Android emulator."""

    def __init__(
        self,
        output_base_dir: str | Path = "backups",
        *,
        adb_path: str | None = None,
        device_serial: str | None = None,
        children: list[ChildTabConfig] | None = None,
    ):
        self.session = AdbSession(adb_path=adb_path, device_serial=device_serial)
        self.adb = self.session.adb
        self.base_dir = Path(output_base_dir).expanduser().resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.children: list[ChildTabConfig] = (
            list(children) if children is not None else list(DEFAULT_CHILD_TABS[:2])
        )

    def _extract_screen_elements(self, raw_dump_path: Path | None = None) -> list[dict[str, Any]]:
        root = self.session.dump_ui_xml(save_raw_path=raw_dump_path)
        if root is None:
            return []
        elements: list[dict[str, Any]] = []
        for elem in root.iter():
            text = elem.attrib.get("text", "").strip()
            desc = elem.attrib.get("content-desc", "").strip()
            bounds = elem.attrib.get("bounds", "")
            if text or desc:
                elements.append({"text": text, "desc": desc, "bounds": bounds})
        return elements

    def perform_full_backup(self) -> Path:
        timestamp_str = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")
        backup_dir = self.base_dir / f"snapshot_{timestamp_str}"
        raw_dumps_dir = backup_dir / "raw_dumps"
        screenshots_dir = backup_dir / "screenshots"

        backup_dir.mkdir(parents=True, exist_ok=True)
        raw_dumps_dir.mkdir(parents=True, exist_ok=True)
        screenshots_dir.mkdir(parents=True, exist_ok=True)

        logger.info("Starting Greenlight state backup to %s", backup_dir)

        # Navigate to Chores tab (bottom bar)
        self.session.tap(640, 2680, delay=2.0)

        children_manifest: list[dict[str, Any]] = []
        screenshots_manifest: list[str] = []
        screen_texts_by_child: dict[str, list[str]] = {}

        for child in self.children:
            slug = child.slug
            logger.info("Capturing state & chores for profile '%s'...", child.name)

            # Reset scroll to top before switching child tab
            for _ in range(4):
                self.session.swipe(600, 700, 600, 2100, duration_ms=400, delay=0.6)

            self.session.tap(child.tab_x, child.tab_y, delay=1.5)

            top_png = f"{slug}_chores_top.png"
            mid_png = f"{slug}_chores_middle.png"
            bot_png = f"{slug}_chores_bottom.png"

            self.session.take_screenshot(screenshots_dir / top_png)
            top_elems = self._extract_screen_elements(raw_dumps_dir / f"{slug}_top.xml")

            self.session.swipe(600, 2100, 600, 700, duration_ms=400, delay=1.5)
            self.session.take_screenshot(screenshots_dir / mid_png)
            mid_elems = self._extract_screen_elements(raw_dumps_dir / f"{slug}_mid.xml")

            self.session.swipe(600, 2100, 600, 700, duration_ms=400, delay=1.5)
            self.session.take_screenshot(screenshots_dir / bot_png)
            bot_elems = self._extract_screen_elements(raw_dumps_dir / f"{slug}_bot.xml")

            combined = top_elems + mid_elems + bot_elems
            deduped_texts = list(dict.fromkeys(e["text"] for e in combined if e["text"]))
            screen_texts_by_child[slug] = deduped_texts

            children_manifest.append(
                {
                    "name": child.name,
                    "slug": slug,
                    "screen_elements_count": len(combined),
                }
            )
            screenshots_manifest.extend(
                [
                    f"screenshots/{top_png}",
                    f"screenshots/{mid_png}",
                    f"screenshots/{bot_png}",
                ]
            )

        metadata = {
            "backup_timestamp": timestamp_str,
            "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
            "account_owner": "Sample Family",
            "children": children_manifest,
            "screenshots": screenshots_manifest,
        }

        backup_json = {
            "metadata": metadata,
            "screen_texts": screen_texts_by_child,
        }

        (backup_dir / "backup_manifest.json").write_text(
            json.dumps(backup_json, indent=2),
            encoding="utf-8",
        )

        baseline_csv_src = self.base_dir / "greenlight_baseline.csv"
        baseline_json_src = self.base_dir / "greenlight_baseline.json"
        if baseline_csv_src.exists():
            (backup_dir / "chores_baseline.csv").write_text(
                baseline_csv_src.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        if baseline_json_src.exists():
            (backup_dir / "chores_baseline.json").write_text(
                baseline_json_src.read_text(encoding="utf-8"),
                encoding="utf-8",
            )

        latest_file = self.base_dir / "LATEST_BACKUP.txt"
        latest_file.write_text(f"snapshot_{timestamp_str}\n", encoding="utf-8")

        logger.info("Backup completed at %s", backup_dir)
        return backup_dir


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    runner = GreenlightBackupRunner()
    backup_dir = runner.perform_full_backup()
    print(f"Backup completed: {backup_dir}")


if __name__ == "__main__":
    main()
