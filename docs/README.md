# Greenlight MCP Documentation Index

This directory contains architectural specifications, security threat models, and operational guides for `greenlight-mcp`.

---

## Guides & References

1. **[Architecture & Security Model](architecture_and_security.md)**
   - Dual-engine system architecture (Native Android UI Automation Engine + MCP/CLI Client).
   - STRIDE threat model and defense-in-depth security controls (SSRF prevention, path sandboxing, safe XML parsing, shell-free ADB execution, and payout caps).

2. **[UI Automation & Jetpack Compose Guide](ui_automation_guide.md)**
   - Driving the official Greenlight Android app inside an Android Studio Virtual Device (AVD) via `greenlight-cli ui-populate` and `greenlight-cli ui-wipe`.
   - Display coordinate mapping (1280x2856 @ 560dpi), `ModalBottomSheet` handling, recurrence/participant modals, and 100% Spend Anywhere bucket configuration.

3. **[Backup & Recovery Guide](backup_and_recovery_guide.md)**
   - Point-in-time emulator state backups (`greenlight-cli backup`).
   - Manifest structure, UIAutomator XML dumps, confirmation screenshots, and family PII hygiene.

4. **[Connection Methods Comparison](connection_methods.md)**
   - Tradeoffs across **Native Android UI Automation** (recommended for live accounts), **Mock / Dry-Run Mode** (offline validation & planning), and **Direct Session Mode**.

5. **[Session & Environment Configuration Guide](token_extraction_guide.md)**
   - Environment variable reference (`GREENLIGHT_DRY_RUN`, `GREENLIGHT_MAX_CHORE_AMOUNT`, `GREENLIGHT_ALLOWED_DIRS`, `ADB_PATH`, `GREENLIGHT_AUTH_TOKEN`) and operational security practices.
