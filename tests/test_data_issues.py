"""Data Issues grid: the five scenarios from the assessment README.

Every test starts from index.html via the ``dashboard`` / ``issues_grid``
fixtures and runs in its own browser context.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from pages import DataQualityApp

EXPECTED_ISSUE_COUNT = 10


def test_navigate_to_data_issues_grid_shows_10_cards(dashboard: DataQualityApp):
    dashboard.go_to_data_issues()

    expect(dashboard.breadcrumb_current).to_have_text("Data Issues")
    expect(dashboard.issue_cards).to_have_count(EXPECTED_ISSUE_COUNT)


def test_every_card_original_row_has_an_sfid(issues_grid: DataQualityApp):
    cards = issues_grid.all_cards()
    assert len(cards) == EXPECTED_ISSUE_COUNT

    original_rows = [card.row_data("original") for card in cards]

    missing = [i for i, row in enumerate(original_rows, start=1) if not row.sfid]
    assert not missing, f"Cards with an empty sfid in the Original row: {missing}"

    # The sfid shown in the row should be the record the card is bound to.
    for card, row in zip(cards, original_rows):
        expect(card.root).to_have_attribute("data-record-id", row.sfid)

    sfids = [row.sfid for row in original_rows]
    assert len(set(sfids)) == len(sfids), f"Duplicate sfids on the grid: {sfids}"


def test_selecting_original_value_updates_final_row(issues_grid: DataQualityApp):
    card = issues_grid.card(7)
    original_value = card.issue_value("original")
    suggested_value = card.issue_value("suggested")

    # Precondition: the card starts on the suggested value, so the change is observable.
    assert original_value != suggested_value
    expect(card.final_issue_cell).to_have_text(suggested_value)

    card.select_value("original")

    expect(card.radio("original")).to_be_checked()
    expect(card.radio("suggested")).not_to_be_checked()
    # The final cell shows "Saving..." for 0.5–1 s before settling; expect() waits it out.
    expect(card.final_issue_cell).to_have_text(original_value)
    assert original_value == "778.555.6677"


def test_editing_final_row_value_persists(issues_grid: DataQualityApp):
    sfid = "00Qak00000RHtuzEAD"
    new_value = "123 Test Street"
    card = issues_grid.card_by_sfid(sfid)
    original_before = card.row_data("original")

    card.edit_final_issue_value(new_value)

    expect(card.inline_editor).to_have_count(0)
    expect(card.final_issue_cell).to_have_text(new_value)
    assert card.row_data("final")["Street"] == new_value
    # Editing Final must not touch the source rows.
    assert card.row_data("original") == original_before


def test_checkbox_selection_counter(issues_grid: DataQualityApp):
    counter = issues_grid.selection_counter
    expect(counter).to_be_hidden()

    for position in (1, 3, 5):
        issues_grid.card(position).checkbox.check()
    expect(counter).to_be_visible()
    expect(counter).to_have_text("3 issue(s) selected")

    issues_grid.select_all.check()
    expect(counter).to_have_text(f"{EXPECTED_ISSUE_COUNT} issue(s) selected")
    for card in issues_grid.all_cards():
        expect(card.checkbox).to_be_checked()

    issues_grid.select_all.uncheck()
    expect(counter).to_be_hidden()
    for card in issues_grid.all_cards():
        expect(card.checkbox).not_to_be_checked()


# --- Beyond the brief: known defects, kept as executable documentation --------


@pytest.mark.xfail(
    strict=True,
    reason="BUG-01: a second radio change during the 'Saving...' state captures the "
    "spinner as the cell's previous HTML; the final cell ends on the wrong value or "
    "stays on 'Saving...'.",
)
def test_rapid_radio_toggle_settles_on_last_choice(issues_grid: DataQualityApp):
    card = issues_grid.card(7)
    suggested_value = card.issue_value("suggested")

    # The user changes their mind before the first save completes. Two separate
    # Playwright clicks can land more than the 0.5–1 s save window apart on a slow
    # machine, so both changes are fired in one tick to reproduce the race every time.
    card.root.evaluate(
        """card => {
            card.querySelector('input[type=radio][value=original]').click();
            card.querySelector('input[type=radio][value=suggested]').click();
        }"""
    )
    expect(card.radio("suggested")).to_be_checked()

    expect(card.final_issue_cell).to_have_text(suggested_value, timeout=3_000)


@pytest.mark.xfail(
    strict=True,
    reason="BUG-02: leaving the grid and returning re-renders it from the mock data, "
    "discarding edits made to the final row.",
)
def test_final_row_edit_survives_navigation(issues_grid: DataQualityApp):
    sfid = "00Qak00000RHtuzEAD"
    card = issues_grid.card_by_sfid(sfid)
    card.edit_final_issue_value("123 Test Street")
    expect(card.final_issue_cell).to_have_text("123 Test Street")

    issues_grid.app.get_by_role("link", name="Home").click()
    issues_grid.go_to_data_issues()

    expect(issues_grid.card_by_sfid(sfid).final_issue_cell).to_have_text(
        "123 Test Street", timeout=3_000
    )
