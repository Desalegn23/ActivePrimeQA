"""Page objects for the GenericCRM data quality mock app.

The app is rendered two iframes deep, mimicking a Salesforce Visualforce page:

    index.html  (#outerFrame)  ->  vf-container.html  (#appFrame)  ->  app.html

All app interactions go through ``self.app``, a chained FrameLocator, so tests
never deal with frames directly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from playwright.sync_api import FrameLocator, Locator, Page, expect

# The grid renders after a random 0.5–5 s delay, which sits right on top of
# Playwright's default 5 s expect timeout. Give it explicit headroom.
GRID_LOAD_TIMEOUT_MS = 15_000

EMPTY_CELL = "—"  # the app renders empty values as an em dash


@dataclass(frozen=True)
class RowData:
    """One row (Original / Suggested / Final) of an issue card, keyed by column."""

    values: dict[str, str]

    @property
    def sfid(self) -> str:
        return self.values.get("sfid", "")

    def __getitem__(self, column: str) -> str:
        return self.values[column]


class IssueCard:
    """A single data-issue card on the Data Issues grid."""

    def __init__(self, root: Locator) -> None:
        self.root = root
        self.checkbox = root.locator("input.issue-checkbox")
        self.final_issue_cell = root.locator('tr[data-row-type="final"] .cell-editable')
        self.inline_editor = root.locator("input.inline-edit-input")

    def _row(self, row_type: str) -> Locator:
        return self.root.locator(f'tr[data-row-type="{row_type}"]')

    def radio(self, row_type: str) -> Locator:
        """The radio button in the issue column of the given row ('original' / 'suggested')."""
        return self._row(row_type).locator('input[type="radio"]')

    def issue_value(self, row_type: str) -> str:
        """Text shown in the issue column of the given row."""
        cell = self._row(row_type).locator("td.cell-issue")
        return _normalise(cell.inner_text())

    def columns(self) -> list[str]:
        # Most headers wrap the name in a <span>; the issue column adds a tooltip span
        # we must not pick up, and the trailing "sfid" header is bare text.
        headers = self.root.locator("thead th").evaluate_all(
            """ths => ths.map(th =>
                (th.querySelector(':scope > span:not(.tooltip-trigger)') || th).textContent.trim())"""
        )
        return headers[1:]  # the first header sits above the row labels and is empty

    def row_data(self, row_type: str) -> RowData:
        cells = self._row(row_type).locator(":scope > td").all_inner_texts()
        values = [_normalise(text) for text in cells[1:]]  # cells[0] is the row label
        columns = self.columns()
        assert len(columns) == len(values), (
            f"Header/row mismatch in {row_type} row: {columns} vs {values}"
        )
        return RowData(dict(zip(columns, values)))

    def select_value(self, row_type: str) -> None:
        self.radio(row_type).check()

    def edit_final_issue_value(self, new_value: str) -> None:
        """Open the inline editor, clear it, type the new value and confirm with Enter."""
        self.final_issue_cell.click()
        expect(self.inline_editor).to_be_focused()
        self.inline_editor.clear()
        self.inline_editor.press_sequentially(new_value)
        self.inline_editor.press("Enter")


class DataQualityApp:
    """Entry point: the outer GenericCRM shell plus the nested application."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")

        # Outer shell (index.html)
        self.welcome_modal = page.get_by_role("dialog", name="Welcome to GenericCRM")
        self.container = page.frame_locator("#outerFrame")
        self.container_spinner = self.container.locator("#spinnerOverlay")

        # Application (app.html)
        self.app: FrameLocator = self.container.frame_locator("#appFrame")
        self.breadcrumb_current = self.app.locator("#breadcrumb-current")
        self.review_and_fix_button = self.app.get_by_role("button", name="Review & Fix Issues")
        self.grid_loading = self.app.get_by_text("Loading issues...")
        self.issue_cards = self.app.get_by_role("list", name="Data issue records").get_by_role(
            "listitem"
        )
        self.select_all = self.app.get_by_role("checkbox", name="Select all issues")
        self.selection_counter = self.app.locator("#confirmBar")

    # ---- navigation -------------------------------------------------------

    def open(self) -> "DataQualityApp":
        self.page.goto(f"{self.base_url}/index.html")
        self._dismiss_welcome_modal()
        self._wait_for_container_ready()
        return self

    def go_to_data_issues(self) -> "DataQualityApp":
        self.review_and_fix_button.click()
        expect(self.breadcrumb_current).to_have_text("Data Issues")
        self.wait_for_grid()
        return self

    def wait_for_grid(self) -> None:
        expect(self.grid_loading).to_be_hidden(timeout=GRID_LOAD_TIMEOUT_MS)
        expect(self.issue_cards.first).to_be_visible(timeout=GRID_LOAD_TIMEOUT_MS)

    # ---- grid access ------------------------------------------------------

    def card(self, position: int) -> IssueCard:
        """1-based position on the grid, matching how the spec describes cards."""
        return IssueCard(self.issue_cards.nth(position - 1))

    def card_by_sfid(self, sfid: str) -> IssueCard:
        return IssueCard(self.app.locator(f'[data-record-id="{sfid}"]'))

    def all_cards(self) -> list[IssueCard]:
        return [IssueCard(card) for card in self.issue_cards.all()]

    # ---- internals --------------------------------------------------------

    def _dismiss_welcome_modal(self) -> None:
        # The modal is injected ~800 ms after load and covers the whole page,
        # intercepting every click. Wait for it explicitly, then close it.
        expect(self.welcome_modal).to_be_visible()
        self.welcome_modal.get_by_role("button", name="Got it").click()
        expect(self.welcome_modal).to_be_hidden()

    def _wait_for_container_ready(self) -> None:
        # vf-container.html shows a spinner overlay for ~1.5 s over the app.
        expect(self.container_spinner).to_have_class(re.compile(r"\bhidden\b"))


def _normalise(text: str) -> str:
    text = " ".join(text.split())
    return "" if text == EMPTY_CELL else text
