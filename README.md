# Greenlight MCP Server & Automation Suite (`greenlight-mcp`)

> **Disclaimer**: `greenlight-mcp` is an independent, unofficial, community-developed open-source project. It is **not** created by, affiliated with, endorsed by, or sponsored by Greenlight Financial Technology, Inc. "Greenlight" is a registered trademark of Greenlight Financial Technology, Inc., and is referenced here solely for descriptive interoperability purposes.

An MCP (Model Context Protocol) server, command-line toolkit, and native Android UI automation engine for administering **Greenlight** family chores, allowances, and daily routines in bulk from structured **CSV** or **JSON** files.

---

## Key Features

- **Dual-Path Execution Model**:
  - **Native Android UI Automation Engine (Recommended)**: Automated Jetpack Compose UI orchestration via ADB (`greenlight-cli ui-populate` / `ui-wipe`). Requires zero API tokens and works directly with the official Play Store Android app in an emulator.
  - **Mock / Dry-Run & Optional Session Client**: Offline schema and assignment validation (active automatically whenever `GREENLIGHT_AUTH_TOKEN` is unset or `GREENLIGHT_DRY_RUN=true`, or via `--dry-run` on CLI) plus an `MCPServer` stdio interface.
- **Canonical Dataset Support (`greenlight_v1`)**: Structured schema supporting daily/weekly routines, allowance-linked chores, pay-per-chore rewards, 100% Spend Anywhere bucket allocation, and photo proof verification.
- **Point-in-Time Backup & Snapshot System**: Captures account state (`greenlight-cli backup`) including manifests, UIAutomator XML trees, and visual confirmation screenshots.
- **Hardened Security Defaults**:
  - Strict directory sandboxing (`GREENLIGHT_ALLOWED_DIRS`), hidden dotfile blocking, and `1 MiB` batch file limits.
  - Per-chore monetary safety cap (`GREENLIGHT_MAX_CHORE_AMOUNT`, default `$100.00`) and MCP `ToolAnnotations` (`readOnlyHint` / `destructiveHint`) for human-in-the-loop confirmation.
  - HTTPS-only host allowlisting, `defusedxml` parsing, and shell-free (`shell=False`) ADB execution.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Data_Layer ["Data Layer"]
        A1["data/greenlight_v1.json"]
        A2["data/greenlight_v1.csv"]
        A3["Custom CSV / JSON Spreadsheets"]
    end

    subgraph Processing_Layer ["Hardened Processing Layer"]
        B1["greenlight_mcp.parser & models\nStrict Schema, Sandbox & Payout Cap"]
        B2["greenlight_mcp.backup\nSnapshot & Safe XML Parser"]
    end

    subgraph Interface_Layer ["Interface Layer"]
        C1["greenlight-cli\nCommand Line Interface"]
        C2["MCP Server (stdio)\nToolAnnotations & Prompt-Tag Filtering"]
    end

    subgraph Execution_Engines ["Execution Engines"]
        D1["Native Android UI Automator\nShell-Free ADB + Compose Driver"]
        D2["GreenlightClient\nMock / Dry-Run & HTTPS Client"]
    end

    subgraph Target_System ["Target Environment"]
        E1["Greenlight Android App\nAndroid Studio Emulator (AVD)"]
        E2["Greenlight HTTPS Gateway\napi.greenlight.me"]
    end

    A1 & A2 & A3 --> B1
    B1 --> C1 & C2
    B2 --> C1 & C2
    C1 --> D1
    C1 & C2 --> D2
    D1 --> E1
    D2 --> E2
    E1 -.->|"UI XML & Screenshots"| B2
```

---

## Quick Start

### 1. Installation

Clone the repository and install in an isolated virtual environment using `uv` (recommended) or `pip`:

```bash
git clone https://github.com/sonofagl1tch/greenlight-mcp.git
cd greenlight-mcp

# Using uv with hash-verified lockfile (recommended)
uv sync --locked --extra dev
source .venv/bin/activate
```

Or using standard Python `venv`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Validate & Preview Datasets (Safe Dry-Run Mode)

```bash
# Validate sample CSV & synthetic v1 JSON datasets
greenlight-cli validate examples/chores_sample.csv
greenlight-cli validate data/greenlight_v1.json

# Run dry-run import preview (no live changes)
greenlight-cli --dry-run import data/greenlight_v1.json

# Preview ADB UI automation actions without touching an emulator
greenlight-cli --dry-run ui-populate data/greenlight_v1.json
```

### 3. Backup & Populate via Android Studio Emulator

> [!IMPORTANT]
> **Before Live Usage (First-Time Household Setup)**
> 1. **Customize Child Tabs & Screen Geometry**: Out of the box, `DEFAULT_CHILD_TABS` (`Zee`, `Lex`, `Vladito`) and touch coordinates in `src/greenlight_mcp/ui_automator.py` are calibrated for a **Pixel 10 Pro AVD (`1280x2856` @ `560dpi`)**. Update `DEFAULT_CHILD_TABS` / `DeviceGeometry` to match your own children's names, profile tab order, and screen resolution before running live UI commands (see the [UI Automation Guide](docs/ui_automation_guide.md)).
> 2. **Pin Your Emulator Serial (`--serial`)**: If a personal USB-debugged Android phone is connected alongside your emulator, always pass `--serial emulator-5554` (see `adb devices`) and make sure the official Greenlight app is open on the **Chores** tab in the foreground.

```bash
# 1. Capture a point-in-time snapshot before making changes
greenlight-cli backup --output-dir backups/ --serial emulator-5554

# 2. Optional: Clear existing active chores on the emulator (requires --yes)
greenlight-cli ui-wipe --max-chores 20 --serial emulator-5554 --yes

# 3. Batch-populate chores from your JSON or CSV dataset
greenlight-cli ui-populate data/greenlight_v1.json --serial emulator-5554
```

Generated snapshot structure:

```text
backups/
├── LATEST_BACKUP.txt
└── snapshot_20260115_120000/
    ├── backup_manifest.json          # Timestamp, child element counts & screenshot index
    ├── raw_dumps/                    # Safe UIAutomator XML hierarchy dumps
    │   ├── zee_top.xml
    │   └── lex_top.xml
    └── screenshots/                  # Confirmation screenshots
        ├── zee_chores_top.png
        └── lex_chores_top.png
```

> **Privacy Tip**: Keep your personal household datasets inside the gitignored `private/` directory (e.g., `private/my_family_chores.json`) and live snapshots inside `backups/` so family names and schedules are never committed to version control.

---

## Chore Dataset Schema (`greenlight_v1`)

The synthetic sample dataset in [`data/greenlight_v1.json`](data/greenlight_v1.json) illustrates how family metadata, daily routines, allowance chores, and pay-per-chore items are structured:

```json
{
  "version": "1.0.0",
  "generated_at": "2026-01-15T12:00:00Z",
  "account_owner": "Sample Family (Ryan & Madrea)",
  "family": {
    "parents": ["Ryan", "Madrea"],
    "children": [
      {
        "name": "Zee",
        "weekly_allowance_target": 15.00,
        "shower_days": ["sunday", "tuesday", "thursday"],
        "bus_am": "7:30 AM (Bus 01)",
        "bus_pm": "3:30 PM (Bus 01)",
        "extracurriculars": ["Soccer", "Scouts"]
      },
      {
        "name": "Lex",
        "weekly_allowance_target": 10.00,
        "shower_days": ["monday", "wednesday", "friday"],
        "bus_am": "8:30 AM (Bus 02)",
        "bus_pm": "4:00 PM (Bus 02)",
        "extracurriculars": ["Sports", "Scouts"]
      }
    ]
  },
  "chores": [
    {
      "title": "Clean bedroom",
      "description": "Clothes in hamper + items in boxes/drawers/baskets + bed made",
      "amount": 0.00,
      "frequency": "daily",
      "child_name": "Lex",
      "type": "allowance"
    },
    {
      "title": "Clean Bathroom",
      "description": "Scrub toilet + wipe sink + clean mirror + scrub tub/shower",
      "amount": 3.00,
      "frequency": "weekly",
      "days": ["saturday"],
      "child_name": "All",
      "type": "pay_per_chore",
      "requires_photo": true
    }
  ]
}
```

### Supported CSV Columns

| Column | Required | Description | Accepted Aliases | Examples |
| :--- | :--- | :--- | :--- | :--- |
| `title` | **Yes** | Chore title (`1–200` chars) | `chore`, `task`, `name` | `Clean Bathroom` |
| `description` | No | Instructions / notes (`<= 1000` chars) | `desc`, `notes`, `details` | `Scrub sink and toilet` |
| `amount` | No | Dollar reward (`$0.00`–`$100.00` cap) | `reward`, `payout`, `price` | `3.00`, `$1.50` |
| `frequency` | No | Recurrence cadence | `freq`, `recurrence`, `repeat` | `daily`, `weekly`, `once` |
| `type` | No | Earnings classification | `chore_type`, `payment_type`, `category` | `allowance`, `pay_per_chore`, `routine` |
| `days` | No | Recurrence weekdays | `day`, `weekdays`, `schedule_days` | `Saturday`, `Mon\|Wed\|Fri` |
| `due_date` | No | ISO date for one-time chores | `due`, `date`, `deadline` | `2026-09-06` |
| `child_name` | No | Assigned child profile | `child`, `kid`, `assignee` | `Zee`, `Lex`, `Vladito`, `All` |
| `requires_photo` | No | Require photo proof | `photo`, `photo_required` | `true`, `false` |

---

## MCP Server Configuration

Connect `greenlight-mcp` to MCP-compatible AI assistants (Claude Desktop, Google Antigravity, Cursor):

```json
{
  "mcpServers": {
    "greenlight": {
      "command": "/path/to/greenlight-mcp/.venv/bin/greenlight-mcp",
      "env": {
        "GREENLIGHT_DRY_RUN": "true",
        "GREENLIGHT_ALLOWED_DIRS": "/path/to/your/chore-files"
      }
    }
  }
}
```

### MCP Tools Reference

| Tool Name | Mode | Parameters | Description |
| :--- | :--- | :--- | :--- |
| `validate_chores_file` | Read-Only | `file_path` | Validates syntax, schema, payout bounds, and child resolution without modifying state. |
| `list_children` | Read-Only | *None* | Lists child profiles, IDs, and card balances. |
| `list_chores` | Read-Only | `child_name_or_id` | Lists chores, optionally filtered by child. |
| `create_chore` | Write | `title`, `description`, `amount`, `frequency`, `chore_type`, `days`, `due_date`, `child_name_or_id`, `requires_photo` | Creates a single validated chore. |
| `import_chores_from_file` | Write | `file_path`, `default_child_name_or_id` | Parses a sandboxed `.csv` or `.json` file and batch-creates chores. |
| `import_chores_from_text` | Write | `content`, `format`, `default_child_name_or_id` | Batch-imports chores from raw CSV or JSON text. |
| `backup_greenlight_account` | Write | `output_dir` | Captures an Android emulator backup snapshot inside an allowed directory. |
| `complete_chore` | Destructive | `chore_id` | Marks a chore completed/approved (annotated with `destructiveHint=True`). |
| `delete_chore` | Destructive | `chore_id` | Deletes a chore by validated ID (annotated with `destructiveHint=True`). |

---

## Documentation

1. **[Documentation Index](docs/README.md)**
2. **[Architecture & Security Model](docs/architecture_and_security.md)**: Dual-engine design, STRIDE threat model, and defense-in-depth controls.
3. **[UI Automation & Jetpack Compose Guide](docs/ui_automation_guide.md)**: Android Studio AVD setup, display geometry, household tab calibration, and `ui-populate` / `ui-wipe` workflows.
4. **[Backup & Recovery Guide](docs/backup_and_recovery_guide.md)**: Point-in-time snapshots, manifests, and privacy/sanitization practices.
5. **[Connection Methods Comparison](docs/connection_methods.md)**: Comparing Native UI Automation, Mock/Dry-Run Mode, and Direct HTTPS Sessions.
6. **[Session & Environment Configuration Guide](docs/token_extraction_guide.md)**: Configuring environment variables, safety caps, and directory sandboxes.

---

## Operational Security & Known Limitations

Before running `greenlight-mcp` in live environments, review the following operational considerations:

1. **Scope `GREENLIGHT_ALLOWED_DIRS` in Desktop MCP Clients**: Desktop AI applications (such as Claude Desktop, Antigravity, or Cursor) often spawn `stdio` MCP servers with a working directory of `$HOME` or `/`. Always set `GREENLIGHT_ALLOWED_DIRS` explicitly to a dedicated chore-files folder rather than relying on the working-directory fallback.
2. **Isolate Target Android Devices (`--serial`) & Child Tabs**:
   - If a personal Android phone with USB debugging is plugged in alongside an emulator, always pass `--serial <emulator-id>` (e.g., `--serial emulator-5554`) and verify the official Greenlight app is open on the **Chores** screen before running `backup`, `ui-populate`, or `ui-wipe`.
   - Note that `backup` / `backup_greenlight_account` captures live ADB screen state even when `GREENLIGHT_DRY_RUN=true`; restrict `backups/` permissions (`chmod 700 backups`) on shared multi-user machines.
   - Default UI coordinates and `DEFAULT_CHILD_TABS` (`Zee`, `Lex`, `Vladito`) are calibrated for a `1280x2856` (`560dpi`) reference AVD. Customize `ChildTabConfig` / `DeviceGeometry` (see [UI Automation Guide](docs/ui_automation_guide.md)) to match your household's profiles before running `ui-populate`, and use exact child names or IDs when siblings share a name prefix.
3. **Keep Human-in-the-Loop Confirmation Enabled**: Keep `GREENLIGHT_DRY_RUN=true` during planning and validation. When enabling live writes, keep tool-call confirmation prompts active in your MCP host, especially on shared family accounts where chore titles or notes from child profiles or third-party CSVs enter LLM context alongside `create_chore`, `complete_chore`, and `delete_chore`.
4. **Unofficial Integration & Account Risk (`AS-IS`)**: Greenlight does not currently issue chore-scoped OAuth or personal access tokens. Any manually configured `GREENLIGHT_AUTH_TOKEN` carries full parent-account privileges, and automated API or UI actions may violate Greenlight's Terms of Service or trigger anti-fraud rate limits or account locks. Prefer offline dry-run validation or local Play Store emulator workflows, and use this software strictly at your own risk.
5. **Hash-Verified Dependency Installs**: For deterministic, hash-checked installs matching CI, run `uv sync --locked` against `uv.lock` instead of floating `pip install` ranges.

---

## Security & Vulnerability Reporting

Please review [SECURITY.md](SECURITY.md) to report security issues privately via [GitHub Security Advisories](https://github.com/sonofagl1tch/greenlight-mcp/security/advisories/new).

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for details.
