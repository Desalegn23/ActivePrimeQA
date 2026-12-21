# GenericCRM Data Issues: Playwright (Python) test suite

Automated UI tests for the mock data quality app from the ActivePrime QA assessment.
Built with **Playwright sync API + pytest**. The application files in `app/` are an
unmodified copy of the provided app, included so the suite and CI run without manual setup.

## Quick start

Requirements: Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium

pytest
```

You don't need to start a server first. The session fixture in `tests/conftest.py` decides
where the app comes from:

1. If `BASE_URL` is set, it uses that server, after checking it actually serves the app.
2. If `http://localhost:8080` already serves the app (for example the
   `python -m http.server 8080` from the assessment README), it reuses it.
3. Otherwise it serves `app/` on port 8080 for the session.
4. If 8080 is taken by an unrelated service, it serves the app on a free port and prints a
   warning. It never runs the tests against whatever else happens to be on 8080.

Useful variants:

```bash
pytest -k selection_counter            # run a single test; every test is independent
pytest --headed --slowmo 300           # watch it run
pytest --browser firefox --browser webkit
BASE_URL=http://host:port pytest       # run against another deployment
```

On failure, a screenshot and a Playwright trace are saved to `test-results/`
(`playwright show-trace test-results/<test>/trace.zip`).

## Layout

```
app/                       unmodified application under test
pages/data_quality_app.py  page objects: DataQualityApp (shell + navigation), IssueCard
tests/conftest.py          static server, `dashboard` and `issues_grid` fixtures
tests/test_data_issues.py  the 5 required tests + 2 known-defect tests
.gitlab-ci.yml             GitLab CI pipeline (JUnit report + failure artifacts)
.github/workflows/         same pipeline for GitHub Actions
```

## The required tests

| # | Test | What it checks |
|---|------|----------------|
| 1 | `test_navigate_to_data_issues_grid_shows_10_cards` | Navigation, breadcrumb, exactly 10 cards |
| 2 | `test_every_card_original_row_has_an_sfid` | Extracts each Original row as `{column: value}`; sfid is non-empty, matches the card's `data-record-id`, and is unique |
| 3 | `test_selecting_original_value_updates_final_row` | Card 7: choosing the Original radio moves the Final value from `(778) 555-6677` to `778.555.6677` |
| 4 | `test_editing_final_row_value_persists` | Card `00Qak00000RHtuzEAD`: clear, type `123 Test Street`, Enter; Final shows it and the Original row is untouched |
| 5 | `test_checkbox_selection_counter` | Cards 1, 3, 5 give 3 selected; Select all gives 10 (each box checked); Deselect all hides the counter |

## How the suite handles the app's traps

The app is built to make naive tests flaky. Each trap has one owner in the page object:

| Trap | Handling |
|------|----------|
| App nested two iframes deep (`index.html` → `vf-container.html` → `app.html`), like a Visualforce page | One chained `FrameLocator`; tests never touch frames |
| Welcome modal appears about 800 ms after load and blocks all clicks | Wait for the dialog by role, click **Got it**, assert it is hidden |
| Loading overlay over the container for about 1.5 s | Wait for `#spinnerOverlay` to get its `hidden` class |
| Grid renders after a **random 0.5–5 s**, the same as Playwright's default 5 s timeout | Explicit 15 s budget for the grid load only; everything else uses the default |
| `data-testid="issue_grid"` is set on only every 3rd card (4 of 10) | Not used. Cards are found by role (`list "Data issue records"` → `listitem`) and by `data-record-id` |
| "Saving..." placeholder for 0.5–1 s after a radio change or inline edit | Web-first `expect(...).to_have_text()` assertions that wait. There are no `sleep`s anywhere |
| Issue column header also contains tooltip text | Column names are read from the header's first `<span>` only |
| Empty values are shown as `—` | Normalised to `""` when extracting row data |

Stability check: the full suite was run repeatedly in a loop with no failures (see *Results* below).

## Defects found while testing

Two of these are encoded as `xfail(strict=True)` tests, so the suite reports them and will
flag when they are fixed.

| ID | Severity | Defect |
|----|----------|--------|
| BUG-01 | High | **Race condition on rapid radio changes.** Choosing Original, then Suggested, before the first save completes makes the second handler capture the "Saving..." placeholder as the cell's previous HTML. Depending on which save finishes first, the Final cell either shows the earlier choice or stays on "Saving..." indefinitely, with a `TypeError` in the console. *(xfail test. Both changes fire in one tick so the race reproduces every time.)* |
| BUG-02 | High | **Edits are lost on navigation.** Home → Review & Fix Issues re-renders the grid from the mock data, discarding Final-row edits and radio choices without warning. *(xfail test)* |
| BUG-03 | Medium | **Invalid Salesforce IDs.** 8 of 10 sfids are 17 characters long; Salesforce IDs are always 15 or 18 characters. Only `00Qak00000RHtuzEAD` and `00Qak00000TK92mEAD` are valid. |
| BUG-04 | Medium | **Key prefix does not match the object.** `003ak00000ABcdEFG`, `003ak00000QR123ST` and `003ak00000IJ345KL` use the `003` (Contact) prefix but are labelled **Lead** (`00Q`). |
| BUG-05 | Medium | A Final value cannot be cleared: an empty edit is saved as the literal `—` placeholder, which can't be told apart from "no data". |
| BUG-06 | Low | Pressing **Escape** in the inline editor doesn't cancel. It resets the text, then still runs a full save cycle ("Saving..." spinner). |
| BUG-07 | Low | **Select all** is not kept in sync: it stays unchecked after every card is ticked individually, and there's no indeterminate state for a partial selection. |
| BUG-08 | Low | The issue-column header tooltip always says *"This field has a formatting issue"*, including on Missing Data and Invalid Format cards. |
| BUG-09 | Low | Long Street values (cards 1 and 4) are cut off with no ellipsis or tooltip, so the full value can't be read before choosing it. |
| BUG-10 | Low | The welcome modal says *"47 issues found across 3 objects"*, but the grid lists 10 issues, all on Lead. |
| BUG-11 | Trivial | The card header template has a stray `</div>`, which produces invalid markup. |

## Results

Local run (Windows 11, Python 3.12, Playwright 1.66, Chromium, headless):

```
tests/test_data_issues.py::test_navigate_to_data_issues_grid_shows_10_cards[chromium] PASSED
tests/test_data_issues.py::test_every_card_original_row_has_an_sfid[chromium] PASSED
tests/test_data_issues.py::test_selecting_original_value_updates_final_row[chromium] PASSED
tests/test_data_issues.py::test_editing_final_row_value_persists[chromium] PASSED
tests/test_data_issues.py::test_checkbox_selection_counter[chromium] PASSED
tests/test_data_issues.py::test_rapid_radio_toggle_settles_on_last_choice[chromium] XFAIL
tests/test_data_issues.py::test_final_row_edit_survives_navigation[chromium] XFAIL
```

Stability: 5 consecutive full runs gave `5 passed, 2 xfailed` every time, with no retries.
Each test also passes when run on its own.

Most of the runtime is the app's own built-in delays (welcome modal, overlay, random grid
load of up to 5 s), not the tests. Each test opens a fresh browser context, so the suite
can be parallelised with `pytest-xdist` if needed.
