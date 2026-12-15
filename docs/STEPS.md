# Generic steps

Every project can use these steps with no code. `"X"` is an element **name** (found through
`locators.yaml`, or the way a user finds it) or a raw selector (`#id`, `css=...`, `//xpath`,
`accessibility id=...`). Every quoted value may contain `{placeholders}`.
`Given` / `When` / `Then` / `And` can be used where they read naturally.

## How a name is found

| Platform | Order tried (first visible match wins; exact before "contains") |
|---|---|
| web, to click | locators.yaml → button / link / tab / menu item / checkbox / radio name → exact text → title → alt text → data-testid / data-test / id / name |
| web, to fill or select | locators.yaml → label → placeholder → textbox / combobox / spinbutton name → id / name |
| Android | locators.yaml → accessibility id → `@text` / `@content-desc` |
| iOS | locators.yaml → accessibility id → `@name` / `@label` / `@value` |

Several matches: the first visible one (a warning names the count). Choose another with
`the 2nd "..."`, or add the name to `locators.yaml`. Not found: the error lists what was tried.

## Navigation

| Step | Example | Platforms |
|---|---|---|
| `I open the home page` | `Given I open the home page` | web, mobile (no-op: the app starts there) |
| `I open "X"` / `I am on the "X" page` / `I go to "X"` | `Given I am on the "login" page` (name from `pages:`), `"/cart"`, `"https://..."` | web; mobile: deep link or `package/.Activity` |
| `I go back` | | web, mobile |
| `I reload the page` | | web |

## Actions

| Step | Example |
|---|---|
| `I click "X"` (also `press`, `choose`) | `When I click "Sign in"` |
| `I click the 2nd "X"` | `When I click the 3rd "Add to cart"` |
| `I tap "X"` / `I tap the 2nd "X"` | touch on phones; a click elsewhere |
| `I fill "X" with "V"` / `I enter "X" with "V"` | `When I fill "Email" with "{valid email}"` |
| `I type "V" into "X"` | `When I type "jacket" into "Search"` |
| `I fill in the form:` + table | rows `\| field \| value \|`; a `<select>` gets the option |
| `I clear "X"` | |
| `I select "Option" from "X"` | by visible label, else by value (web) |
| `I check "X"` / `I uncheck "X"` | |
| `I press the "Enter" key` | web: any Playwright key; mobile: `Back`, `Enter` |
| `I hover over "X"` | web |
| `I scroll to "X"` | web, mobile |
| `I remember the text of "X" as "name"` | then `{name}` in later steps |
| `I take a screenshot "name"` | saved in `reports/screenshots/` |

## Checks (all wait until they hold or the UI timeout ends)

| Step | Example |
|---|---|
| `I should see "text"` / `I should not see "text"` | `Then I should see "Thank you for your purchase today!"` |
| `I wait until I see "text"` | for slow content, as a `When` |
| `"X" should be visible` / `hidden` / `enabled` / `disabled` | `Then "Send" should be disabled` |
| `"X" should contain "text"` / `"X" should show "text"` | `Then "Cart badge" should show "Cart (2)"` |
| `"X" should have the value "V"` | form fields |
| `there should be N "X"` | `Then there should be 5 "Flight row"` (X needs a selector in locators.yaml) |
| `the URL should contain "text"` | web |
| `the title should be "T"` / `the title should contain "T"` | web |
| `the page should fit the screen without sideways scrolling` | web, with `@phone` or `--device` |

## Placeholders

| Placeholder | Value |
|---|---|
| `{any data key}` | `data:` in project.yaml (case-insensitive); `env:NAME` reads a secret from the environment |
| `{random email}`, `{random name}`, `{random number}` | generated once per scenario, the same value on reuse |
| `{timestamp}`, `{today}` | Unix time, ISO date (UTC) |
| `{remembered name}` | from `I remember the text of ... as "remembered name"` |
| `{{` `}}` | literal braces |

An unknown placeholder is an error (a typo must not be typed into the page).

## Writing your own steps

Put them in `projects/<name>/steps/*.py`; they are loaded automatically. A step receives `app`:

```python
from pytest_bdd import then
from bddkit.app import App
from pages.flights import PurchasePage  # projects/<name>/pages/ is importable


@then("the total cost is the price plus the fees")
def total_is_sum(app: App) -> None:
    summary = app.on(PurchasePage).summary()  # app.on() waits until the page is loaded
    assert summary.total == summary.price + summary.fees
```

`app.ui` (the driver), `app.v("{placeholder}")`, `app.data.remember(...)`, `app.page` (Playwright,
web) and `app.driver` (Appium, mobile) are available. Steps never sleep.
