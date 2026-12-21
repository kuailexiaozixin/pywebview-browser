# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.2.x   | yes       |
| < 0.2   | no        |

## Reporting a vulnerability

Please do **not** open a public issue for security problems.
Use GitHub **Security → Advisories → Report a vulnerability** (private disclosure).
Include reproduction steps, affected version and impact. We aim to reply within 72 hours.

## Security model (summary)

- The browser injects its UI (toolbar, panels, context menu) into every page and exposes
  a single `js_api` bridge (`window.pywebview.api`) so the UI works on arbitrary sites.
  This mirrors the dsurf/SimpleBrowser architecture but means **page scripts can call
  the same api methods**; therefore risky methods are constrained:
  - `open_in_folder(path)` only opens folders inside the data directory, the system
    Downloads directory, or recorded download locations;
  - `remove_extension(id)` / `set_extension_enabled(id, enabled)` validate ids and stay
    inside `data/extensions/`;
  - `_`-prefixed methods (`evaluate_js`, `run_js`, internal helpers) are not exposed;
  - `javascript:`, `data:` and `vbscript:` URL schemes are rejected by the resolver.
- Extensions are loaded from unpacked local folders under `data/extensions/` only
  (no remote/store installation).
- User scripts (`data/user_scripts/*.js`) run with page privileges — only add scripts
  you trust.
- Do not expose remote debugging (`PWB_CDP_PORT`) beyond loopback; it is for local
  automation only.
