# Architecture

## Goal

One framework, many systems under test. Adding a website or an app must not change framework
code: it is a new folder `projects/<name>/` with YAML and Gherkin, plus page objects only where
generic steps cannot express the logic.

## Layers

```
Gherkin (.feature)            business language, tags = requirement, risk, suite, platform
   │
step definitions              bddkit/steps/generic.py (shared) + projects/<name>/steps (own)
   │  talk only to App: app.ui, app.data, app.on(PageObject)
   ▼
App                           one per scenario: driver + test data + project + settings
   │
UiDriver                      bddkit/drivers/base.py: one contract
   ├── WebDriver              Playwright: desktop browsers, device emulation, touch
   └── MobileDriver           Appium: UiAutomator2 (Android), XCUITest (iOS)
```

pytest plugins (`bddkit/plugins/`) connect this to pytest: choosing the project, loading its
steps, tag rules, the `app` fixture, failure evidence, reporting. Pure logic (`project`, `locators`,
`rules`, `traceability`, `flaky`, `evidence`, `waiting`, `plan`, `matrix`, `issues`) has no pytest or browser
in it and is unit-tested offline.

## Scenario life cycle

1. `pytest_configure`: `.env` → `project.yaml` (+ `--env`) → local server for `serve:` → settings
   → markers from requirements and known defects → the project's `steps/` registered as plugins.
2. Collection: `tests/test_scenarios.py` binds the project's features. Tag rules are checked
   (broken rules stop the run), platform tags deselect what does not belong, `@defect-*` becomes
   a strict xfail, scenario name and tags travel with each report (also under xdist).
3. Each scenario: a fresh browser context (pytest-playwright) or a fresh Appium session, the
   network allow-list, a fresh `TestData`. Each Gherkin step is a group in the Playwright trace.
4. A failed step saves screenshot, page source (secrets masked) and a JSON record; Playwright adds
   the trace. A failed test reruns once; a pass on the rerun is FLAKY.
5. Session end (controller): traceability.md/json, run.json, manifest.json; JUnit XML by pytest.

## Decisions

| # | Decision | Why |
|---|---|---|
| 1 | pytest-bdd + Playwright (web) and Appium (native) behind one `UiDriver` | one set of steps and one report for web, mobile web and apps; pytest gives xdist, reruns, JUnit, fixtures |
| 2 | Elements found by user-visible name, `locators.yaml` only for exceptions | most scenarios need no selectors at all; names in Gherkin stay business language; when a name is ambiguous the error says so |
| 3 | One project = one folder, chosen with `--project` | a new website never touches framework code; CI runs projects in parallel jobs |
| 4 | Requirement registry + strict tag rules (from ATEST03-unit5-mock) | traceability and risk-based selection are enforced, not hoped for |
| 5 | Known defects as strict xfail | a fixed bug turns the run red, so the register stays true |
| 6 | Flaky = failed then passed on a rerun, reported separately | a rerun never hides instability |
| 7 | Secrets only from the environment (`env:` in YAML, `.env`, one CI secret) and masked everywhere | nothing secret in Git, logs or evidence |
| 8 | No fixed sleeps: auto-waiting assertions, polling with a deadline, `eventually()` for mobile | fast when the system is fast, patient when it is slow, and the failure shows the last value |
| 9 | Network allow-list per project | third-party scripts (ads, trackers) are the main source of slowness and flakiness on public sites |
| 10 | Docker image pinned by digest; CI matrix project × target; merged quality matrix | the same browsers everywhere; one table answers "is it releasable?" |
| 11 | One GitHub issue per failing scenario, found again by a hidden fingerprint (project + feature + scenario), updated instead of duplicated, closed when it passes on every target it failed on | failures reach the backlog without anyone copying logs, and without a pile of duplicates |

## Inherited from ATEST03-unit5-mock

| ATEST03-unit5-mock (Swag Labs) | Here (generic) |
|---|---|
| `requirements.toml`, tag rules, `--fail-on-uncovered` | the same, per project |
| `findings.toml` → strict xfail | `known_defects:` in project.yaml + `@defect-ID` |
| `@page_action`, page objects with locators at the bottom | `bddkit.pages.WebPage` / `MobileScreen`, `bddkit.page_actions` |
| `eventually()` | the same; also the waiting engine of the mobile driver |
| `@phone` tag, `--device` | the same, plus native Android/iOS through Appium |
| flaky tracking, evidence with masking, SHA-256 manifest | the same |
| network allow-list, console errors, dialogs | the same, the allow-list configured per project |
| Docker image, compose, CI persona × browser matrix, quality matrix | project × target matrix, Android emulator job |
| persona (Swag Labs users) | `environments:` + `data:` per project (personas are data of one site) |
