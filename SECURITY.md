# Security Policy

## Supported Versions

Security updates are applied to the latest `0.1.x` release line on the `main` branch:

| Version | Supported |
| :--- | :--- |
| `0.1.x` (`main`) | ✅ Supported |
| `< 0.1.0` | ❌ Unsupported |

---

## Reporting a Vulnerability

**Please do NOT report security vulnerabilities through public GitHub Issues, Discussions, or Pull Requests.**

Instead, please report suspected vulnerabilities privately via **GitHub Private Vulnerability Reporting**:

- **Submit a Private Advisory**: [https://github.com/sonofagl1tch/greenlight-mcp/security/advisories/new](https://github.com/sonofagl1tch/greenlight-mcp/security/advisories/new)

### What to Include
To help triage and reproduce your report quickly, please include:
1. Affected component(s) and file path(s) (e.g., `src/greenlight_mcp/parser.py`, `server.py`, `ui_automator.py`).
2. Step-by-step proof of concept (PoC) or minimal reproduction test case.
3. Security impact assessment (e.g., SSRF, path traversal, prompt-injection escalation, command injection, credential exposure).
4. Optional suggested remediation.

### Response Targets
As an open-source community project, we aim for the following best-effort targets:
- **Initial acknowledgment**: Within **72 hours**
- **Triage & severity assessment**: Within **7 days**
- **Coordinated fix & advisory publication**: Within **30 days** (or sooner for Critical/High issues)

---

## Scope & Safe Harbor

### In Scope
- Vulnerabilities in `greenlight-mcp` source code, CLI (`greenlight-cli`), MCP server (`greenlight-mcp`), parser, or UI automation modules.
- Accidental secret, credential, or PII exposure in repository commits or build workflows.
- Supply-chain weaknesses in repository GitHub Actions workflows or dependency definitions.

### Out of Scope (Third-Party Services)
- `greenlight-mcp` is an independent, unofficial project and is **not affiliated with Greenlight Financial Technology, Inc.**
- **Never test against third-party production infrastructure.** Any vulnerability discovered in Greenlight's own mobile applications, APIs, or infrastructure must be reported directly to Greenlight through their official security channels rather than this repository.

Good-faith security research conducted exclusively against local installations and synthetic test fixtures of `greenlight-mcp` in accordance with this policy is welcomed and appreciated.
