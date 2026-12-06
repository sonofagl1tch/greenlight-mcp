# Architecture & Security Model

## 1. System Overview

`greenlight-mcp` is an unofficial, local-first administration toolkit designed to help parents validate, back up, and batch-manage household chores and routines without spending hours manually tapping through forms.

Because household financial apps manage real debit balances and minor children's schedules, `greenlight-mcp` is built around **defense-in-depth security controls** and **strict local privacy boundaries**.

```mermaid
flowchart TB
    subgraph Clients ["Operator & AI Interfaces"]
        A1["AI Assistant Host\n(Claude / Antigravity / Cursor)"]
        A2["Terminal Operator\n(greenlight-cli)"]
    end

    subgraph Core ["greenlight-mcp Hardened Boundary"]
        B1["MCP Server (stdio)\nToolAnnotations & Output Filtering"]
        B2["Schema & Sandbox Parser\n1 MiB Limit, Extension & Path Guards"]
        B3["UI Automator & Backup\ndefusedxml + Shell-Free ADB"]
        B4["HTTPS / Mock Client\nHost Allowlist & Payout Cap"]
    end

    subgraph Targets ["Execution Targets"]
        C1["Android Virtual Device (AVD)\nOfficial Greenlight App"]
        C2["Greenlight HTTPS API\napi.greenlight.me"]
    end

    A1 -->|"JSON-RPC (stdio)"| B1
    A2 --> B2 & B3 & B4
    B1 --> B2 & B3 & B4
    B3 -->|"adb shell input / uiautomator"| C1
    B4 -->|"TLS 1.3 (verify=True, no redirects)"| C2
```

---

## 2. STRIDE Threat Model & Security Controls

| STRIDE Category | Threat Scenario | Implemented Control |
| :--- | :--- | :--- |
| **Spoofing / Credential Leak** | Malicious `GREENLIGHT_BASE_URL` or untrusted CWD `.env` exfiltrates a bearer token to an external server or over HTTP. | 1. `validate_base_url()` enforces `https://` and restricts hosts strictly to `api.greenlight.me` and `api.greenlightcard.com`.<br/>2. `httpx.AsyncClient` enforces `verify=True` and `follow_redirects=False`.<br/>3. `server.py` never auto-loads `.env` from arbitrary working directories (requires explicit `GREENLIGHT_ENV_FILE`). |
| **Information Disclosure** | Indirect prompt injection tricks an AI client into passing `~/.ssh/id_rsa` or `~/.env` to `validate_chores_file`, reading raw lines back in error messages. | 1. `validate_safe_file_path()` blocks all hidden dotfiles/directories (`.env`, `.ssh`, `.aws`, `.git`).<br/>2. MCP file tools enforce `GREENLIGHT_ALLOWED_DIRS` containment and `{.csv, .json}` extensions.<br/>3. Parser errors strip raw row/item data completely. |
| **Tampering (URL & Shell)** | Crafted `chore_id` (`../../v1/...`) traverses REST paths, or crafted chore descriptions inject shell metacharacters into ADB. | 1. `validate_safe_identifier()` enforces `^[A-Za-z0-9_-]{1,64}$` on all IDs.<br/>2. `AdbSession` runs `subprocess.run(..., shell=False)` with discrete argument vectors, timeouts, and strict printable-ASCII escaping. |
| **Denial of Service** | Multi-gigabyte file input or recursive XML entity bomb (`Billion Laughs`) from emulator UI dump exhausts memory. | 1. `MAX_FILE_BYTES = 1 MiB` and `MAX_CHORES_PER_BATCH = 500`.<br/>2. All XML parsing uses `defusedxml.ElementTree`. |
| **Excessive Agency (Financial)** | Hallucinated `$5,000.00` chore reward or unprompted `delete_chore` / `complete_chore` call modifies live family accounts. | 1. Finite monetary validation with `GREENLIGHT_MAX_CHORE_AMOUNT` cap (`$100.00` default).<br/>2. MCP `ToolAnnotations` mark `complete_chore` and `delete_chore` with `destructiveHint=True`.<br/>3. CLI `ui-wipe` refuses execution unless `--yes` or `--dry-run` is passed. |
| **Log & Stream Exposure** | Session tokens leak into stack traces/logs, or library `print()` calls corrupt MCP `stdio` JSON-RPC frames. | 1. `GreenlightClient.__repr__` masks `auth_token` and `sanitize_upstream_error()` redacts JWTs/Bearer strings.<br/>2. All server and backup logs write strictly to `sys.stderr`. |

---

## 3. Data Privacy & Repository Hygiene

1. **Synthetic Repository Fixtures Only**: All sample datasets (`data/greenlight_v1.*`, `examples/*`) and unit test fixtures use synthetic personas (`Zee`, `Lex`, `Vladito`, `Ryan`, `Madrea`) with rounded placeholder schedules and balances.
2. **Gitignored Private Storage**: Real household schedules belong in `private/` and emulator snapshots in `backups/`, both excluded via `.gitignore` and guarded by `.gitleaks.toml` pre-commit rules. On multi-user systems, restrict directory permissions (`chmod 700 private backups`).
3. **Device Temp Cleanup**: Screenshots and UIAutomator XML dumps use randomized `/data/local/tmp/gl_*` filenames inside `try / finally` blocks so temporary files are removed from the emulator immediately after transfer.

---

## 4. Operational Considerations & Residual Risks

To preserve out-of-the-box usability for local CLI and emulator workflows, the following residual behaviors are intentionally left configurable rather than hard-blocked. Operators should apply these practices in production use:

- **Explicit Directory Allowlisting for GUI MCP Hosts**: When `GREENLIGHT_ALLOWED_DIRS` is unset, file tools default to `Path.cwd()`. Because GUI MCP hosts may launch child processes from `$HOME` or `/`, always set `GREENLIGHT_ALLOWED_DIRS` to a dedicated folder containing only chore CSV/JSON files.
- **ADB Device Selection & Foreground State**: `AdbSession` permits both virtual (`emulator-*`) and physical USB-debugged Android devices. Always pass `--serial <device-id>` when multiple devices are connected, confirm the Greenlight app is in the foreground before running UI commands, and customize `ChildTabConfig` for your household's child tabs. Note that `backup_greenlight_account` reads live ADB UI state regardless of `GREENLIGHT_DRY_RUN`.
- **Human Confirmation on Live Financial Actions**: While individual chores default to a `$100.00` cap (`GREENLIGHT_MAX_CHORE_AMOUNT`) and `complete_chore` / `delete_chore` advertise `destructiveHint=True`, operators running with `GREENLIGHT_DRY_RUN=false` should require human confirmation in their MCP client to guard against prompt injection from untrusted CSVs or shared child-account text fields. Use exact child names or IDs if siblings share overlapping name prefixes.
- **Unofficial Session Scope & Terms of Service**: Extracted mobile `Bearer` tokens (`GREENLIGHT_AUTH_TOKEN`) are unscoped parent credentials, and automated client/UI traffic is unofficial and may trigger upstream rate-limiting or Terms-of-Service enforcement. Prefer dry-run mode or local Play Store emulator workflows (`uv sync --locked` recommended for hash-pinned environments).
