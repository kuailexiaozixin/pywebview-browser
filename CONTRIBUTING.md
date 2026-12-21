# Contributing

Thanks for your interest in improving PyWebView Browser!

## Development setup

Requirements: Windows 10/11 x64, Python 3.10+ (tested on 3.13), Microsoft Edge WebView2 Runtime.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install pywebview pytest pyinstaller
python main.py            # run the browser (dev mode)
python -m pytest          # unit tests (pure logic, no GUI required)
python tools/e2e.py       # CDP end-to-end checks + screenshots (needs GUI session + Node >= 22)
```

## Architecture rules

- Layered, low coupling: `url / store / tabs / extensions` are pure logic and must stay
  free of GUI/webview imports; `app.py` is the only module importing `webview`;
  `controller.py` is the single `js_api` surface.
- Keep `pytest` green and add tests for every new pure function / controller behavior
  (TDD: write the failing test first).
- Prefer **native Edge WebView2 APIs** before writing custom code
  (`GoBack/GoForward`, `ZoomFactor`, `PrintToPdfAsync`, `ClearBrowsingDataAsync`, ...).
- `CoreWebView2` may only be touched on the UI thread
  (`window.native.Invoke(Func[Type](fn))`); never call `run_js` from event handlers.
- Mark heavy objects passed through `js_api` with `_serializable = False`
  (`Controller.window` setter does this for the window and tabs).
- Code style: 120 chars/line, comments only for non-obvious *why*, docstrings for modules.

## Commit & PR

- Commits follow [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `docs:`, `test:`, `perf:`, `refactor:`), e.g. `fix: prevent bridge recursion`.
- One logical change per PR; update `CHANGELOG.md` under `Unreleased` and docs/screenshots
  (`python tools/e2e.py` regenerates `docs/images/`).
- PR must pass CI (`.github/workflows/ci.yml`: pytest + PyInstaller build).
- Report security issues privately via GitHub Security Advisories — see `SECURITY.md`.

## Reporting bugs

Use the issue templates and include: Windows version, WebView2 Runtime version,
`data/data.json` (redact personal URLs), console output and steps to reproduce.
