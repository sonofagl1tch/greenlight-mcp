# Backup & Recovery System Guide

This guide covers point-in-time state snapshots, backup manifests, privacy practices, and rollback workflows in `greenlight-mcp`.

---

## 1. Overview

Before running bulk chore updates or clearing existing schedules on an Android emulator, `greenlight-mcp` can capture a full visual and structural snapshot of each child's Chores view.

---

## 2. Snapshot Directory Structure

Each backup run creates a UTC-timestamped snapshot directory inside `backups/` (gitignored by default):

```text
backups/
├── LATEST_BACKUP.txt                         # Pointer to most recent snapshot folder
└── snapshot_20260115_120000/
    ├── backup_manifest.json                 # Timestamp, child element counts & artifact list
    ├── chores_baseline.json                 # Optional copied baseline JSON if present
    ├── chores_baseline.csv                  # Optional copied baseline CSV if present
    ├── raw_dumps/                           # Safe UIAutomator XML hierarchy dumps
    │   ├── zee_top.xml
    │   ├── zee_mid.xml
    │   ├── zee_bot.xml
    │   ├── lex_top.xml
    │   ├── lex_mid.xml
    │   └── lex_bot.xml
    └── screenshots/                         # High-resolution confirmation screenshots
        ├── zee_chores_top.png
        ├── zee_chores_middle.png
        ├── zee_chores_bottom.png
        ├── lex_chores_top.png
        ├── lex_chores_middle.png
        └── lex_chores_bottom.png
```

---

## 3. Snapshot Manifest Schema (`backup_manifest.json`)

```json
{
  "metadata": {
    "backup_timestamp": "20260115_120000",
    "created_at": "2026-01-15T12:00:00+00:00",
    "account_owner": "Sample Family",
    "children": [
      {
        "name": "Zee",
        "slug": "zee",
        "screen_elements_count": 42
      },
      {
        "name": "Lex",
        "slug": "lex",
        "screen_elements_count": 38
      }
    ],
    "screenshots": [
      "screenshots/zee_chores_top.png",
      "screenshots/zee_chores_middle.png",
      "screenshots/zee_chores_bottom.png",
      "screenshots/lex_chores_top.png",
      "screenshots/lex_chores_middle.png",
      "screenshots/lex_chores_bottom.png"
    ]
  },
  "screen_texts": {
    "zee": ["Chores", "Earnings", "Clean bedroom"],
    "lex": ["Chores", "Earnings", "Do your homework"]
  }
}
```

---

## 4. Running a Backup

### Via Command Line Interface (CLI)

```bash
# Capture snapshot to ./backups (default)
greenlight-cli backup --output-dir backups/ --serial emulator-5554
```

### Via MCP Tool Call

```json
{
  "name": "backup_greenlight_account",
  "arguments": {
    "output_dir": "backups"
  }
}
```

*(Note: When invoked via MCP, `output_dir` must resolve within `GREENLIGHT_ALLOWED_DIRS` and cannot target hidden dot-directories.)*

---

## 5. Privacy & Version Control Hygiene

1. **Keep Live Snapshots Local**: `backups/` and `private/` are excluded via `.gitignore` because screenshots and raw UI dumps contain real child names, avatars, and balances.
2. **Pre-Commit Scanning**: Run `gitleaks` / `pre-commit` before committing any dataset changes to ensure personal schedules stay inside `private/`.

---

## 6. Rollback Procedure

To revert to a previous chore baseline on your emulator:

```bash
# 1. Clear unintended chores (requires --yes confirmation)
greenlight-cli ui-wipe --max-chores 25 --yes

# 2. Re-populate from your saved JSON or CSV baseline
greenlight-cli ui-populate private/greenlight_v1.json
```
