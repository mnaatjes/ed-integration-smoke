"""Textual interactive tabbed dashboard for last-known ed-event-client properties."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from typing import Any

from rich.console import RenderableType
from rich.json import JSON
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.timer import Timer
from textual.widgets import DataTable, Footer, Header, Input, Static, TabbedContent, TabPane

from event_board.groups import CONCEPT_GROUPS
from event_board.ingress import EnvelopeIngress
from event_board.state import PropertyRecord, PropertyStore

RATE_PRESETS: tuple[float, ...] = (1.0, 2.0, 4.0, 8.0, 0.0)
_MAX_GAP_SECONDS = 2.0
_TAB_IDS: tuple[str, ...] = tuple(g.tab_id for g in CONCEPT_GROUPS)
_TAB_ID_TO_GROUP: dict[str, str] = {g.tab_id: g.key for g in CONCEPT_GROUPS}


def _format_age(age_s: float) -> str:
    if age_s < 60:
        return f"{int(age_s)}s ago"
    if age_s < 3600:
        return f"{int(age_s // 60)}m ago"
    return f"{int(age_s // 3600)}h ago"


def _format_rate_label(rate: float, delay_ms: float | None, *, is_replay: bool) -> str:
    if not is_replay:
        return "LIVE"
    if delay_ms is not None and delay_ms > 0:
        return f"{delay_ms:g}ms/pkt"
    if rate <= 0:
        return "MAX"
    if rate == 1.0:
        return "1x (realtime)"
    return f"{rate:g}x"


def _styled_time(rec: PropertyRecord, now_ns: int) -> Text:
    age_s = rec.age_seconds(now_ns)
    label = f"{rec.formatted_time()} ({_format_age(age_s)})"
    if age_s <= 5.0:
        return Text(label, style="bold green")
    if age_s >= 60.0:
        return Text(label, style="dim")
    return Text(label)


def _styled_value(rec: PropertyRecord, now_ns: int) -> Text:
    if rec.age_seconds(now_ns) <= 5.0:
        return Text(rec.value, style="bold green")
    return Text(rec.value)


def _render_detail_value(rec: PropertyRecord) -> RenderableType:
    """Pretty-print dicts, lists, or JSON strings; include canonical key metadata when present."""
    candidate: Any = rec.raw_value if rec.raw_value is not None else rec.value
    if isinstance(candidate, str):
        stripped = candidate.strip()
        if stripped.startswith(("{", "[")):
            try:
                candidate = json.loads(stripped)
            except json.JSONDecodeError:
                pass
    if isinstance(candidate, (dict, list)):
        return JSON.from_data(candidate, indent=2)

    if rec.canonical_key is not None or rec.localised_value is not None:
        text = Text()
        text.append("Display Value: ", style="bold white")
        text.append(rec.value, style="light_green")
        if rec.canonical_key is not None:
            text.append("\nCanonical Key: ", style="bold white")
            text.append(rec.canonical_key, style="yellow")
        text.append("\n*_Localised:   ", style="bold white")
        if rec.localised_value is not None:
            text.append(rec.localised_value, style="light_green")
        else:
            text.append("(none — resolved via ed-models catalog)", style="dim")
        return text

    return Text(str(candidate), style="light_green")


def _render_detail_header(rec: PropertyRecord) -> Text:
    header = Text()
    header.append(f"{rec.model_event}.{rec.prop_name}", style="bold cyan")
    header.append(" | ", style="dim")
    header.append("Group: ", style="bold white")
    header.append(rec.group, style="grey70")
    if rec.canonical_key is not None:
        header.append(" | ", style="dim")
        header.append("[CANONICAL]", style="yellow")
    header.append(" | ", style="dim")
    header.append("Updated: ", style="bold white")
    header.append(rec.formatted_time(), style="light_green")
    header.append(" | ", style="dim")
    header.append("Updates: ", style="bold white")
    header.append(str(rec.update_count), style="grey70")
    header.append("  [Esc to close]", style="dim")
    return header


class EventBoardApp(App[None]):
    """Interactive tabbed TUI displaying last-known properties from HarnessEnvelope streams."""

    TITLE = "ed-integration-smoke :: Event Property Board"
    CSS = """
    #session-bar {
        height: 2;
        padding: 0 1;
        background: $surface;
        color: $text;
        border-bottom: solid $primary-darken-2;
    }
    #filter-input {
        dock: top;
        display: none;
        margin: 0 1;
    }
    #filter-input.visible {
        display: block;
    }
    TabbedContent {
        height: 1fr;
    }
    DataTable {
        height: 1fr;
    }
    #detail-drawer {
        display: none;
        height: 36%;
        min-height: 8;
        border-top: solid $accent;
        background: $surface;
        padding: 0 1;
    }
    #detail-drawer.visible {
        display: block;
    }
    #detail-header {
        height: 1;
        border-bottom: solid $primary-darken-2;
    }
    #detail-scroll {
        height: 1fr;
        padding-top: 1;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("p", "toggle_pause", "Pause/Resume"),
        Binding("r", "cycle_rate", "Rate"),
        Binding("slash", "toggle_filter", "Filter"),
        Binding("escape", "close_drawer", "Close Drawer", show=False),
        Binding("left", "prev_tab", "Prev Tab", show=False, priority=True),
        Binding("right", "next_tab", "Next Tab", show=False, priority=True),
        Binding("1", "select_tab('tab-all')", "All", show=False),
        Binding("2", "select_tab('tab-location')", "Location", show=False),
        Binding("3", "select_tab('tab-ship')", "Ship", show=False),
        Binding("4", "select_tab('tab-commander')", "Commander", show=False),
        Binding("5", "select_tab('tab-station')", "Station", show=False),
        Binding("6", "select_tab('tab-combat')", "Combat", show=False),
        Binding("7", "select_tab('tab-other')", "Other", show=False),
    ]

    def __init__(
        self,
        ingress: EnvelopeIngress,
        *,
        source_mode: str,
        source_detail: str,
        total_packets: int | None = None,
        replay_rate: float = 1.0,
        replay_delay_ms: float | None = None,
        no_color: bool = False,
    ) -> None:
        super().__init__(ansi_color=not no_color)
        self._ingress = ingress
        self._source_mode = source_mode
        self._source_detail = source_detail
        self._total_packets = total_packets
        self._replay_rate = replay_rate
        self._replay_delay_ms = replay_delay_ms
        self._store = PropertyStore()
        self._known_rows: dict[str, set[str]] = {g.key: set() for g in CONCEPT_GROUPS}
        self._row_to_key: dict[str, tuple[str, str]] = {}
        self._rendered_cells: dict[tuple[str, str], tuple[str, str]] = {}
        self._last_tab_counts: dict[str, int] = {}
        self._last_session_count: int = -1
        self._inspected_key: tuple[str, str] | None = None
        self._paused = False
        self._closing = False
        self._filter_query = ""
        self._stream_state = "[INFO] Connecting"
        self._stream_task: asyncio.Task[None] | None = None
        self._session_timer: Timer | None = None
        self._table_timer: Timer | None = None

    @property
    def _is_replay(self) -> bool:
        return self._source_mode == "REPLAY"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(self._render_session_text(), id="session-bar")
        yield Input(placeholder="Filter property, model/event, or value...", id="filter-input")
        with TabbedContent(id="group-tabs"):
            for group in CONCEPT_GROUPS:
                with TabPane(f"{group.label} (0)", id=group.tab_id):
                    yield DataTable(id=f"table-{group.key}", zebra_stripes=True)
        with Vertical(id="detail-drawer"):
            yield Static("", id="detail-header")
            with VerticalScroll(id="detail-scroll"):
                yield Static("", id="detail-body")
        yield Footer()

    def on_mount(self) -> None:
        for group in CONCEPT_GROUPS:
            table = self.query_one(f"#table-{group.key}", DataTable)
            table.cursor_type = "row"
            table.add_column("Property", key="prop")
            table.add_column("Last Updated", key="updated")
            table.add_column("Model / Event", key="model")
            table.add_column("Value", key="value")
        self.query_one("#table-all", DataTable).focus()
        self._session_timer = self.set_interval(0.25, self._refresh_session_bar)
        self._table_timer = self.set_interval(1.0, self._refresh_tables)
        self._stream_task = asyncio.create_task(self._consume_stream())

    async def on_unmount(self) -> None:
        self._closing = True
        if self._session_timer is not None:
            self._session_timer.stop()
        if self._table_timer is not None:
            self._table_timer.stop()
        if self._stream_task is not None and not self._stream_task.done():
            self._stream_task.cancel()
            try:
                await self._stream_task
            except asyncio.CancelledError:
                pass
        await self._ingress.close()

    def _active_group_key(self) -> str:
        tabs = self.query_one("#group-tabs", TabbedContent)
        return _TAB_ID_TO_GROUP.get(tabs.active, "all")

    def _focus_active_table(self) -> None:
        if self._closing:
            return
        try:
            group_key = self._active_group_key()
            self.query_one(f"#table-{group_key}", DataTable).focus()
        except NoMatches:
            return

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        pane_id = event.pane.id if event.pane is not None else None
        if pane_id and pane_id in _TAB_ID_TO_GROUP:
            group_key = _TAB_ID_TO_GROUP[pane_id]
            self._refresh_tab(group_key, now_ns=time.time_ns())
            if not isinstance(self.focused, Input):
                self.query_one(f"#table-{group_key}", DataTable).focus()

    def _update_drawer(self, pair: tuple[str, str]) -> None:
        if self._closing:
            return
        rec = self._store.get_record(*pair)
        if rec is None:
            return
        self._inspected_key = pair
        try:
            self.query_one("#detail-header", Static).update(_render_detail_header(rec))
            self.query_one("#detail-body", Static).update(_render_detail_value(rec))
        except NoMatches:
            return

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        pair = self._row_to_key.get(str(event.row_key.value))
        if pair is None:
            return
        drawer = self.query_one("#detail-drawer", Vertical)
        if drawer.has_class("visible") and self._inspected_key == pair:
            drawer.remove_class("visible")
            self._inspected_key = None
            return
        self._update_drawer(pair)
        drawer.add_class("visible")

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        drawer = self.query_one("#detail-drawer", Vertical)
        if not drawer.has_class("visible") or event.row_key is None:
            return
        pair = self._row_to_key.get(str(event.row_key.value))
        if pair is not None:
            self._update_drawer(pair)

    async def _pace_replay(self, prev_ts_ns: int | None, current_ts_ns: int) -> None:
        if not self._is_replay:
            return
        if self._replay_delay_ms is not None and self._replay_delay_ms > 0:
            remaining = self._replay_delay_ms / 1000.0
        elif self._replay_rate > 0 and prev_ts_ns is not None and current_ts_ns > prev_ts_ns:
            delta_s = (current_ts_ns - prev_ts_ns) / 1_000_000_000
            remaining = min(_MAX_GAP_SECONDS, delta_s) / self._replay_rate
        else:
            return

        while remaining > 0:
            while self._paused:
                await asyncio.sleep(0.1)
            if self._replay_delay_ms is None and self._replay_rate <= 0:
                return
            step = min(0.05, remaining)
            await asyncio.sleep(step)
            remaining -= step

    async def _consume_stream(self) -> None:
        self._stream_state = "[OK] Streaming"
        prev_ts_ns: int | None = None
        cancelled = False
        try:
            async for envelope in self._ingress.stream():
                while self._paused:
                    await asyncio.sleep(0.1)
                await self._pace_replay(prev_ts_ns, int(envelope.timestamp_ns))
                prev_ts_ns = int(envelope.timestamp_ns)
                self._store.ingest(envelope)
            self._stream_state = "[OK] Completed"
        except asyncio.CancelledError:
            cancelled = True
            raise
        except Exception as exc:  # noqa: BLE001
            self._stream_state = f"[ERR] {exc}"
        finally:
            if not cancelled and not self._closing:
                if self._session_timer is not None and self._is_replay:
                    self._session_timer.stop()
                self._refresh_session_bar(force=True)
                self._refresh_tables()

    def _render_session_text(self) -> Text:
        rate_label = _format_rate_label(
            self._replay_rate, self._replay_delay_ms, is_replay=self._is_replay
        )
        state_badge = "[WARN] PAUSED" if self._paused else self._stream_state

        if self._total_packets is not None and self._total_packets > 0:
            pct = min(100, int((self._store.envelope_count / self._total_packets) * 100))
            packets_str = f"{self._store.envelope_count}/{self._total_packets} ({pct}%)"
        elif self._total_packets == 0:
            packets_str = "0/0 (0%)"
        else:
            packets_str = str(self._store.envelope_count)

        last_ts = "-"
        if self._store.last_update_ns > 0:
            last_ts = datetime.fromtimestamp(
                self._store.last_update_ns / 1_000_000_000, tz=UTC
            ).strftime("%H:%M:%S")

        prop_count = self._store.group_counts().get("all", 0)
        filter_str = f" | Filter: {self._filter_query!r}" if self._filter_query else ""

        text = Text()
        text.append("Mode: ", style="bold white")
        text.append(f"{self._source_mode}", style="bold cyan")
        text.append(f" ({self._source_detail}) | ", style="dim")
        text.append("State: ", style="bold white")
        if self._paused:
            state_style = "yellow"
        elif "[ERR]" in state_badge:
            state_style = "bold red"
        else:
            state_style = "bold green"
        text.append(state_badge, style=state_style)
        text.append(" | ", style="dim")
        text.append("Rate: ", style="bold white")
        text.append(rate_label, style="cyan")
        text.append("\n")
        text.append("Packets: ", style="bold white")
        text.append(packets_str, style="bold cyan")
        text.append(" | ", style="dim")
        text.append("Properties: ", style="bold white")
        text.append(str(prop_count), style="cyan")
        text.append(" | ", style="dim")
        text.append("Last Event: ", style="bold white")
        text.append(f"{self._store.last_event_name} ({last_ts})")
        if filter_str:
            text.append(filter_str, style="yellow")
        return text

    def _refresh_session_bar(self, *, force: bool = False) -> None:
        if self._closing:
            return
        if not force and self._store.envelope_count == self._last_session_count:
            return
        self._last_session_count = self._store.envelope_count
        try:
            self.query_one("#session-bar", Static).update(self._render_session_text())
        except NoMatches:
            return

    def _refresh_tab(self, group_key: str, *, now_ns: int, rebuild: bool = False) -> None:
        try:
            table = self.query_one(f"#table-{group_key}", DataTable)
        except NoMatches:
            return
        known = self._known_rows[group_key]
        if rebuild:
            table.clear()
            known.clear()
            self._rendered_cells = {
                k: v for k, v in self._rendered_cells.items() if k[0] != group_key
            }

        records = self._store.records_for_group(group_key, query=self._filter_query)
        records.sort(key=lambda r: (r.model_event, r.prop_name))
        for rec in records:
            row_key = f"{rec.model_event}.{rec.prop_name}"
            self._row_to_key[row_key] = (rec.model_event, rec.prop_name)
            time_text = _styled_time(rec, now_ns)
            time_plain = time_text.plain
            cell_key = (group_key, row_key)
            if row_key in known:
                prev_time, prev_val = self._rendered_cells.get(cell_key, ("", ""))
                if time_plain != prev_time:
                    table.update_cell(row_key, "updated", time_text, update_width=False)
                if rec.value != prev_val:
                    table.update_cell(
                        row_key,
                        "value",
                        _styled_value(rec, now_ns),
                        update_width=len(rec.value) > len(prev_val),
                    )
                self._rendered_cells[cell_key] = (time_plain, rec.value)
            else:
                table.add_row(
                    rec.prop_name,
                    time_text,
                    rec.model_event,
                    _styled_value(rec, now_ns),
                    key=row_key,
                )
                known.add(row_key)
                self._rendered_cells[cell_key] = (time_plain, rec.value)

    def _refresh_tables(self, *, rebuild: bool = False) -> None:
        if self._closing:
            return
        now_ns = time.time_ns()
        self._refresh_session_bar()
        try:
            tabs = self.query_one("#group-tabs", TabbedContent)
        except NoMatches:
            return

        counts = self._store.group_counts()
        for group in CONCEPT_GROUPS:
            count = counts.get(group.key, 0)
            if self._last_tab_counts.get(group.key) != count:
                tabs.get_tab(group.tab_id).label = f"{group.label} ({count})"
                self._last_tab_counts[group.key] = count

        if rebuild:
            for group in CONCEPT_GROUPS:
                self._refresh_tab(group.key, now_ns=now_ns, rebuild=True)
        else:
            self._refresh_tab(self._active_group_key(), now_ns=now_ns, rebuild=False)

        try:
            drawer = self.query_one("#detail-drawer", Vertical)
        except NoMatches:
            return
        if drawer.has_class("visible") and self._inspected_key is not None:
            self._update_drawer(self._inspected_key)

    def action_toggle_pause(self) -> None:
        self._paused = not self._paused
        self._refresh_session_bar(force=True)

    def action_cycle_rate(self) -> None:
        if not self._is_replay:
            return
        self._replay_delay_ms = None
        if self._replay_rate in RATE_PRESETS:
            idx = RATE_PRESETS.index(self._replay_rate)
            self._replay_rate = RATE_PRESETS[(idx + 1) % len(RATE_PRESETS)]
        else:
            self._replay_rate = RATE_PRESETS[0]
        self._refresh_session_bar(force=True)

    def action_toggle_filter(self) -> None:
        inp = self.query_one("#filter-input", Input)
        if inp.has_class("visible"):
            inp.remove_class("visible")
            self._filter_query = ""
            inp.value = ""
            self._refresh_tables(rebuild=True)
            self._focus_active_table()
        else:
            inp.add_class("visible")
            inp.focus()

    def action_close_drawer(self) -> None:
        drawer = self.query_one("#detail-drawer", Vertical)
        if drawer.has_class("visible"):
            drawer.remove_class("visible")
            self._inspected_key = None

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "filter-input":
            self._filter_query = event.value
            self._refresh_tables(rebuild=True)

    def action_select_tab(self, tab_id: str) -> None:
        tabs = self.query_one("#group-tabs", TabbedContent)
        tabs.active = tab_id

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in ("prev_tab", "next_tab") and isinstance(self.focused, Input):
            return False
        return True

    def action_prev_tab(self) -> None:
        tabs = self.query_one("#group-tabs", TabbedContent)
        idx = _TAB_IDS.index(tabs.active) if tabs.active in _TAB_IDS else 0
        tabs.active = _TAB_IDS[(idx - 1) % len(_TAB_IDS)]

    def action_next_tab(self) -> None:
        tabs = self.query_one("#group-tabs", TabbedContent)
        idx = _TAB_IDS.index(tabs.active) if tabs.active in _TAB_IDS else 0
        tabs.active = _TAB_IDS[(idx + 1) % len(_TAB_IDS)]
