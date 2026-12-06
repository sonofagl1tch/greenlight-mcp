# Session & Environment Configuration Guide

This guide covers all environment variables, security guardrails, and runtime configuration options supported by `greenlight-mcp` and `greenlight-cli`.

---

## 1. Environment File Setup

Create a local `.env` file from the provided template (`.env` is gitignored by default):

```bash
cp .env.example .env
chmod 600 .env
```

> **Security Note on `.env` Loading**: To defend against untrusted working-directory hijacking, the `greenlight-mcp` stdio server does **not** blindly load `.env` files from arbitrary directories. Pass environment variables explicitly in your MCP client config (`"env": { ... }`) or specify an explicit file path via `GREENLIGHT_ENV_FILE=/secure/path/to/.env`.

---

## 2. Configuration Variables Reference

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GREENLIGHT_DRY_RUN` | `true` (recommended) | Forces mock/dry-run mode even if a token is set. Set to `false` only when intentionally executing live API calls. |
| `GREENLIGHT_MAX_CHORE_AMOUNT` | `100.00` | Maximum dollar reward allowed on any single chore item. Protects against accidental typos or AI hallucinations (e.g., `$500.00` instead of `$5.00`). |
| `GREENLIGHT_ALLOWED_DIRS` | Current working directory | OS-path-separated (`:` on macOS/Linux) allowlist of directories that MCP file tools (`validate_chores_file`, `import_chores_from_file`, `backup_greenlight_account`) are permitted to access. |
| `ADB_PATH` | Auto-detected | Optional explicit path to the Android SDK `adb` binary (otherwise discovered via `ANDROID_HOME`, `ANDROID_SDK_ROOT`, standard SDK paths, or `PATH`). |
| `GREENLIGHT_AUTH_TOKEN` | *(empty)* | Optional `Bearer` session token for `GreenlightClient`. If omitted, `GreenlightClient` runs in offline mock mode. |
| `GREENLIGHT_FAMILY_ID` | *(empty)* | Optional alphanumeric family identifier (`^[A-Za-z0-9_-]{1,64}$`). |
| `GREENLIGHT_BASE_URL` | `https://api.greenlight.me` | Target API origin. Strictly validated: must use `https://` and match `api.greenlight.me` or `api.greenlightcard.com`. |
| `GREENLIGHT_ENV_FILE` | *(empty)* | Optional explicit path to a `.env` file for `greenlight-mcp` to load at startup. |

---

## 3. Recommended Setup by Workflow

### Workflow A: Android Studio Emulator + Official Play Store App (Recommended)
1. Install **Android Studio** and open **Virtual Device Manager**.
2. Create a Pixel Virtual Device (e.g., **Pixel 10 Pro**, 1280x2856 @ 560dpi) with **Google Play** services enabled. Always install the official Greenlight app directly from the Google Play Store (never from third-party APK websites).
3. Sign into your Greenlight parent account inside the emulator.
4. Run backups and batch chore updates directly via CLI:
   ```bash
   greenlight-cli backup --output-dir backups/
   greenlight-cli ui-populate private/my_family_chores.json
   ```

### Workflow B: AI Assistant Chore Planning + Safe Validation
1. Configure your MCP client with `GREENLIGHT_DRY_RUN=true` and `GREENLIGHT_ALLOWED_DIRS` scoped solely to your chore spreadsheets folder.
2. Ask your AI assistant to draft, review, deduplicate, and validate seasonal or school-year chore schedules into JSON/CSV files.
3. Review the generated file and apply it via `greenlight-cli ui-populate`.

---

## 4. Credential & Privacy Hygiene

- **Never commit `.env`, `private/`, or `backups/`**: Pre-commit hooks (`.pre-commit-config.yaml` and `.gitleaks.toml`) scan staged changes for tokens, emails, and private path markers.
- **File permissions**: Restrict `.env` and `private/` permissions (`chmod 600` / `chmod 700`) on shared workstations.
- **No Official Public API Yet**: Because Greenlight does not currently issue scoped personal access tokens for parents, avoid sharing session tokens with third-party cloud services; keep all automation strictly local on your own machine.
