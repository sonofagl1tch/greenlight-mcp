# Connection Methods Comparison

This guide compares the supported execution modes in `greenlight-mcp` so you can choose the right workflow for your setup.

---

## Summary Matrix

| Mode | Setup Effort | Speed | Credentials Needed | Stability | Best Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Native Android UI Automation (`ui-populate` / `ui-wipe`)** | Low (Android Studio AVD) | ~10–15s per chore | **None** (log in once inside official app) | Very High | **Recommended** for batch-updating live family chores & routines |
| **2. Mock / Dry-Run Mode (`--dry-run`)** | Zero | Instant (<50ms) | **None** | 100% Offline | Spreadsheet validation, planning schedules with AI assistants, CI testing |
| **3. Direct HTTPS Session (`GREENLIGHT_AUTH_TOKEN`)** | Advanced | <500ms per chore | Active `Bearer` session token | Subject to session expiry & upstream API changes | Authorized interoperability testing & headless experiments |

---

## Mode 1: Native Android UI Automation (Recommended for Live Accounts)

### How It Works
Run the official Greenlight Android app from Google Play inside a standard Android Studio Virtual Device (AVD) on your desktop. `greenlight-mcp` uses `adb` input events and `uiautomator` XML hierarchy inspection (`src/greenlight_mcp/ui_automator.py`) to navigate the Jetpack Compose UI and create or clear chores automatically.

```mermaid
flowchart LR
    A["CSV / JSON Dataset"] --> B["greenlight-cli ui-populate"]
    B -->|"Shell-Free ADB Input"| C["Greenlight App in Android Studio AVD"]
    C -->|"UIAutomator XML Bounds"| B
```

### Advantages
- **Zero Token Extraction**: No proxy setup, no certificate modifications, and no credential handling outside the official app.
- **Full UI Parity**: Supports recurring weekday selection, multi-child assignments, 100% Spend Anywhere bucket allocation, and photo-proof toggles.
- **Persistent Login**: Sign in normally inside the Play Store app on your local emulator.

See the **[UI Automation & Jetpack Compose Guide](ui_automation_guide.md)** for full setup and coordinate customization.

---

## Mode 2: Mock / Dry-Run Mode (Default Safety Mode)

### How It Works
When `GREENLIGHT_DRY_RUN=true` (or when `GREENLIGHT_AUTH_TOKEN` is unset), `GreenlightClient` operates against an in-memory synthetic family (`Zee`, `Lex`, `Vladito`).

### Advantages
- **100% Safe Experimentation**: Validate CSV/JSON syntax, catch weekday or date typos, check payout caps, and preview AI-generated chore plans with zero risk to a live account.

---

## Mode 3: Direct HTTPS Session Client

`GreenlightClient` also implements an `httpx` async client interface that attaches an `Authorization: Bearer <token>` header to `https://api.greenlight.me` when `GREENLIGHT_AUTH_TOKEN` is configured and `GREENLIGHT_DRY_RUN=false`.

> **Important**: Greenlight does not currently publish an official public developer API or personal access token portal. Upstream endpoints may change at any time, and users are responsible for complying with Greenlight's Terms of Service. For reliable day-to-day household administration, **Mode 1 (Native Android UI Automation)** is recommended.
