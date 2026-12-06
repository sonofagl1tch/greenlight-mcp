# Android Jetpack Compose UI Automation Guide

This guide explains how `greenlight_mcp.ui_automator` drives the official **Greenlight Android App** inside an Android Virtual Device (AVD) using shell-free ADB commands and `defusedxml`-backed UIAutomator inspection.

---

## 1. Overview & Security Design

- **Zero Token Extraction**: Uses your normal authenticated session inside the official Play Store app on your local emulator.
- **Shell-Free Execution**: All ADB commands execute via `subprocess.run([adb, ...], shell=False, timeout=30)` with strict coordinate integer casting, serial validation, and printable-ASCII text escaping.
- **Safe XML Hierarchy Parsing**: Screen dumps use `defusedxml.ElementTree` and clean up randomized `/data/local/tmp/gl_ui_*.xml` temporary files inside `finally` blocks.

---

## 2. Reference Display Geometry (1280x2856 @ 560dpi)

Default coordinates in `DeviceGeometry` (`src/greenlight_mcp/ui_automator.py`) are calibrated for a **Pixel 10 Pro** AVD (1280x2856 @ 560dpi):

| Screen Element | Coordinates `(X, Y)` | Purpose |
| :--- | :--- | :--- |
| **Chores Bottom Nav Tab** | `(640, 2740)` | Navigates to the Chores view. |
| **Child 1 Tab (`Zee`)** | `(140, 285)` | Selects first child profile tab. |
| **Child 2 Tab (`Lex`)** | `(360, 285)` | Selects second child profile tab. |
| **Child 3 Tab (`Vladito`)** | `(580, 285)` | Selects third child profile tab. |
| **`+ Add chore` Button** | Dynamic XML / `(982, 1620)` | Opens Chore Creation & Template view. |
| **`+ Create a new chore`** | Dynamic XML / `(640, 410)` | Opens blank custom chore form. |

### Weekly Day Coordinates (`Y = 1735`)

| Day | Sun | Mon | Tue | Wed | Thu | Fri | Sat |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **X** | `130` | `255` | `380` | `500` | `625` | `745` | `870` |

### Required Pre-Flight Setup for Your Household

Before running `greenlight-cli ui-populate` or `greenlight-cli backup` against your own family account:

1. **Match Your Children's Names & Tab Order**:
   - For CLI runs (`greenlight-cli ui-populate`), update `DEFAULT_CHILD_TABS` in `src/greenlight_mcp/ui_automator.py` so each `ChildTabConfig` matches the exact display order and first names shown across the top of your Greenlight **Chores** tab.
   - If you use a screen resolution other than `1280x2856` (`560dpi`), run `adb -s emulator-5554 shell uiautomator dump /data/local/tmp/ui.xml && adb -s emulator-5554 shell cat /data/local/tmp/ui.xml` while viewing the Chores screen to inspect `[x1,y1][x2,y2]` bounds for your device.
2. **Keep Greenlight Open & Pin `--serial`**:
   - Unlock the emulator, open the official Greenlight app to the **Chores** tab, and pass `--serial emulator-5554` (verified via `adb devices`) whenever another USB-debugged Android phone or tablet is plugged into your computer.
3. **Customizing `DeviceGeometry` in Python**:

```python
from greenlight_mcp.ui_automator import ChildTabConfig, DeviceGeometry, GreenlightUIAutomator

geometry = DeviceGeometry(
    children=[
        ChildTabConfig(name="Zee", tab_x=140, tab_y=285, avatar_x=140, avatar_y=570),
        ChildTabConfig(name="Lex", tab_x=360, tab_y=285, avatar_x=360, avatar_y=570),
    ]
)
automator = GreenlightUIAutomator(geometry=geometry, dry_run=True)
```

---

## 3. Chore Creation Flow (`ui-populate`)

```mermaid
flowchart TD
    A["Tap '+ Add chore'"] --> B["Tap '+ Create a new chore'"]
    B --> C{"Assignee Scope"}
    C -->|"Single Child"| D["Select Target Child Tab"]
    C -->|"All Children"| E["Toggle Additional Child Avatars"]
    D & E --> F["Enter Sanitized Title & Description"]
    F --> G["Toggle 'Repeats' Switch (1115, 1410)"]
    G --> H{"Frequency"}
    H -->|"Daily"| I["Tap Daily (270, 1550)"]
    H -->|"Weekly"| J["Tap Weekly (500, 1550) & Day Pills"]
    I & J --> K["Swipe Down to Payment Section"]
    K --> L{"Chore Type"}
    L -->|"Allowance"| M["Keep Default Allowance Option"]
    L -->|"Pay Per Chore"| N["Set Dollar Amount & 100% Spend Anywhere"]
    M & N --> O{"Photo Proof?"}
    O -->|"Yes"| P["Toggle Photo Checkbox"]
    O -->|"No"| Q["Keep Default"]
    P & Q --> R["Tap 'Save chore' (640, 2650)"]
```

### Spend Anywhere 100% Allocation Steps
For `pay_per_chore` items, Greenlight splits rewards across Spend, Savings, and Giving by default. `GreenlightUIAutomator` automatically:
1. Opens the **Amount & Allocation** sheet (`(830, 2033)`) and enters `amount`.
2. Removes the default Savings and Giving split rows (`(1200, 1115)` twice).
3. Sets **Spend Anywhere** to `100%` (`(1000, 915)`) and taps **Save** (`(1050, 240)`).

---

## 4. Clean Wipe Flow (`ui-wipe`)

```mermaid
sequenceDiagram
    autonumber
    participant CLI as GreenlightUIAutomator
    participant App as Greenlight Compose UI
    participant Modal as Compose BottomSheet / Dialog

    CLI->>App: Long-press top chore card (550, 2260 for 1200ms)
    App->>Modal: Opens Action BottomSheet
    CLI->>Modal: Taps "Edit Chore"
    opt Recurring Chore
        Modal->>Modal: Prompts "Edit all occurrences"
        CLI->>Modal: Taps "Edit all occurrences"
    end
    opt Multi-Child Chore
        Modal->>Modal: Prompts "Edit chore for all participants"
        CLI->>Modal: Taps "Edit chore for all participants"
    end
    CLI->>App: Swipes down to bottom of Edit screen
    CLI->>App: Taps "Delete chore"
    App->>Modal: Confirmation dialog
    CLI->>Modal: Taps "Delete"
```

---

## 5. CLI Usage

```bash
# Dry-run preview (validates file and logs planned UI steps without ADB)
greenlight-cli --dry-run ui-populate data/greenlight_v1.json

# Populate chores onto a running Android emulator
greenlight-cli ui-populate data/greenlight_v1.json --serial emulator-5554

# Wipe active chores (requires --yes confirmation flag)
greenlight-cli ui-wipe --max-chores 20 --serial emulator-5554 --yes
```
