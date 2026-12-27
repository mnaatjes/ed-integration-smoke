"""Exobiology discovery regimes and live ed-event-client watcher (ADR 0031)."""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
from collections import deque
from pathlib import Path
from typing import Any

from bayesian_pipeline import (
    BindingRegistry,
    DictLikelihoodAdapter,
    Observation,
    PipelineEngine,
    PipelineSpec,
    RegimeRegistry,
    compile_pipeline,
)
from ed_harness import HarnessEnvelope, IngressPort
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table

from exobio_scout.analytics.calculators.body_count_threshold import _bucket_label
from exobio_scout.analytics.calculators.body_hierarchy import classify_body_hierarchy
from exobio_scout.priors.atmosphere_bio_genus import ATMO_BIO_RATE
from exobio_scout.priors.body_count_threshold import BODY_COUNT_BIO_RATE
from exobio_scout.priors.body_hierarchy_bio import HIERARCHY_BIO_RATE
from exobio_scout.priors.planet_bio_genus import PLANET_BIO_RATE
from exobio_scout.priors.star_bio_prior import EMPIRICAL_STAR_BIO_PRIOR


class PreJumpRegime:
    name = "pre_jump"
    allowed_next: tuple[str, ...] = ("arrived", "honked")

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") in ("FSDTarget", "StartJump")

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        if event.get("StarClass"):
            return [Observation(regime=self.name, field="StarClass", value=event["StarClass"])]
        return []


class ArrivedRegime:
    name = "arrived"
    allowed_next: tuple[str, ...] = ("honked",)

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") in ("FSDJump", "Location")

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        if event.get("StarType"):
            return [Observation(regime=self.name, field="StarType", value=event["StarType"])]
        return []


class HonkedRegime:
    name = "honked"
    allowed_next: tuple[str, ...] = ("fss_body",)

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") == "FSSDiscoveryScan"

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        if event.get("BodyCount") is not None:
            return [Observation(regime=self.name, field="BodyCount", value=event["BodyCount"])]
        return []


class FssBodyRegime:
    name = "fss_body"
    allowed_next: tuple[str, ...] = ("fss_body", "bio_confirmed")

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") == "Scan" and bool(event.get("PlanetClass"))

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        obs: list[Observation] = []
        if event.get("PlanetClass"):
            obs.append(Observation(self.name, "PlanetClass", event["PlanetClass"]))
        if event.get("AtmosphereType"):
            obs.append(Observation(self.name, "AtmosphereType", event["AtmosphereType"]))
        if event.get("BodyName"):
            obs.append(Observation(self.name, "BodyName", event["BodyName"]))
        return obs


class BioConfirmedRegime:
    name = "bio_confirmed"
    allowed_next: tuple[str, ...] = ()

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") in ("FSSBodySignals", "SAASignalsFound")

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        sigs = event.get("Signals") or []
        bio_count = sum(
            int(s.get("Count", 0))
            for s in sigs
            if isinstance(s, dict) and s.get("Type") == "$SAA_SignalType_Biological;"
        )
        return [Observation(self.name, "BioSignals", 1 if bio_count > 0 else 0)]


def build_exobio_pipeline() -> PipelineSpec:
    """Compile the 5-regime exobiology Sequential Bayesian Pipeline."""
    regimes = RegimeRegistry()
    regimes.register(PreJumpRegime())
    regimes.register(ArrivedRegime())
    regimes.register(HonkedRegime())
    regimes.register(FssBodyRegime())
    regimes.register(BioConfirmedRegime())

    bindings = BindingRegistry()
    bindings.bind(
        "pre_jump", "StarClass", DictLikelihoodAdapter("star_bio", EMPIRICAL_STAR_BIO_PRIOR)
    )
    bindings.bind(
        "arrived", "StarType", DictLikelihoodAdapter("star_bio", EMPIRICAL_STAR_BIO_PRIOR)
    )
    bindings.bind(
        "honked",
        "BodyCount",
        DictLikelihoodAdapter("body_count", BODY_COUNT_BIO_RATE),
        normalizer=lambda bc: _bucket_label(int(bc)),
    )
    bindings.bind(
        "fss_body", "PlanetClass", DictLikelihoodAdapter("planet_bio", PLANET_BIO_RATE)
    )
    bindings.bind(
        "fss_body", "AtmosphereType", DictLikelihoodAdapter("atmo_bio", ATMO_BIO_RATE)
    )
    bindings.bind(
        "fss_body",
        "BodyName",
        DictLikelihoodAdapter("hierarchy_bio", HIERARCHY_BIO_RATE),
        normalizer=lambda name: classify_body_hierarchy(str(name)),
    )
    bindings.bind(
        "bio_confirmed", "BioSignals", DictLikelihoodAdapter("bio_confirmed", {1: 1.0, 0: 0.0})
    )

    return compile_pipeline(
        initial_regime="pre_jump",
        regime_registry=regimes,
        binding_registry=bindings,
    )


_REGIME_ORDER = ("pre_jump", "arrived", "honked", "fss_body", "bio_confirmed")


def _render_live_view(
    engine: PipelineEngine,
    captured: deque[tuple[str, str, str, str]],
    *,
    body_count: int | None = None,
    scanned_count: int = 0,
    bio_bodies: int = 0,
    total_bio_signals: int = 0,
) -> Group:
    state = engine.state
    by_regime: dict[str, list[str]] = {}
    post_by_regime: dict[str, float] = {}
    for rec in state.evidence_log:
        by_regime.setdefault(rec.regime, []).append(f"{rec.field}={rec.value}")
        post_by_regime[rec.regime] = rec.posterior_after

    if body_count and body_count > 0:
        pct = min(100.0, (scanned_count / body_count) * 100.0)
        scan_caption = (
            f"bodies scanned {scanned_count}/{body_count} ({pct:.0f}%) | "
            f"bio signals: {total_bio_signals} ({bio_bodies} bodies)"
        )
    else:
        scan_caption = (
            f"bodies scanned {scanned_count}/- | "
            f"bio signals: {total_bio_signals} ({bio_bodies} bodies)"
        )

    pipe = Table(
        box=None,
        show_header=True,
        header_style="dim",
        caption=scan_caption,
        caption_style="dim",
        pad_edge=False,
        padding=(0, 4, 0, 0),
    )
    pipe.add_column("Regime", style="bold cyan", no_wrap=True)
    pipe.add_column("State", no_wrap=True)
    pipe.add_column("Evidence", style="white")
    pipe.add_column("P(Bio)", no_wrap=True)

    active_idx = _REGIME_ORDER.index(state.regime) if state.regime in _REGIME_ORDER else 0
    for idx, rname in enumerate(_REGIME_ORDER):
        if rname in by_regime:
            st_str = (
                "[bold green]active[/bold green]"
                if idx == active_idx
                else "[green]done[/green]"
            )
            ev_str = ", ".join(by_regime[rname])
            p_val = post_by_regime[rname]
            p_col = "bold green" if p_val >= 0.25 else "yellow"
            p_str = f"[{p_col}]{p_val:.2%}[/{p_col}]"
        elif idx == active_idx:
            st_str = "[bold yellow]active[/bold yellow]"
            ev_str = "[dim]waiting...[/dim]"
            p_str = f"[yellow]{state.posterior:.2%}[/yellow]"
        else:
            st_str = "[dim]pending[/dim]"
            ev_str = "[dim]-[/dim]"
            p_str = "[dim]-[/dim]"
        pipe.add_row(rname, st_str, ev_str, p_str)

    ev_table = Table(
        box=None,
        show_header=True,
        header_style="dim",
        pad_edge=False,
        padding=(0, 4, 0, 0),
    )
    ev_table.add_column("Time", style="dim", no_wrap=True)
    ev_table.add_column("Event", style="bold white", no_wrap=True)
    ev_table.add_column("Prior", style="magenta", no_wrap=True)
    ev_table.add_column("Details", style="cyan")
    for ts, ev_name, prior_name, details in captured:
        ev_table.add_row(ts, ev_name, prior_name, details)

    return Group(pipe, "", ev_table)


def _extract_payload(ev: Any) -> dict[str, Any]:
    """Normalize an envelope payload or domain event into a dict."""
    raw = ev.payload if isinstance(ev, HarnessEnvelope) else ev
    if isinstance(raw, dict):
        return raw
    if dataclasses.is_dataclass(raw) and not isinstance(raw, type):
        return dataclasses.asdict(raw)
    inner = getattr(raw, "payload", None)
    return inner if isinstance(inner, dict) else {}


async def run_bayesian_watch(
    ingress: IngressPort[Any],
    *,
    console: Console | None = None,
) -> PipelineEngine:
    """Consume an ed-harness IngressPort stream and update Exobio Bayesian Pipeline."""
    spec = build_exobio_pipeline()
    engine = PipelineEngine(spec, initial_prior=0.05)
    body_count_ref: list[int | None] = [None]
    seeded_count_ref: list[int] = [0]
    scanned_ids: set[int] = set()
    bio_by_body: dict[int, int] = {}
    captured: deque[tuple[str, str, str, str]] = deque(maxlen=8)
    out_console = console or Console()

    with Live(
        _render_live_view(engine, captured), console=out_console, refresh_per_second=4
    ) as live:
        try:
            async for envelope in ingress.stream():
                payload = _extract_payload(envelope)
                if not payload:
                    continue
                if payload.get("event") == "FSDJump":
                    engine = PipelineEngine(spec, initial_prior=0.05)
                    body_count_ref[0] = None
                    seeded_count_ref[0] = 0
                    scanned_ids.clear()
                    bio_by_body.clear()
                if payload.get("event") == "FSSDiscoveryScan" and payload.get("BodyCount") is not None:
                    bc = int(payload["BodyCount"])
                    body_count_ref[0] = bc
                    prog = float(payload.get("Progress") or 0.0)
                    seeded_count_ref[0] = max(seeded_count_ref[0], round(prog * bc))
                if payload.get("event") == "FSSAllBodiesFound" and payload.get("Count") is not None:
                    cnt = int(payload["Count"])
                    body_count_ref[0] = cnt
                    seeded_count_ref[0] = cnt
                if payload.get("event") == "Scan" and payload.get("BodyID") is not None:
                    scanned_ids.add(int(payload["BodyID"]))
                if payload.get("event") in ("FSSBodySignals", "SAASignalsFound"):
                    bid = payload.get("BodyID")
                    sigs = payload.get("Signals") or []
                    b_cnt = sum(
                        int(s.get("Count", 0))
                        for s in sigs
                        if isinstance(s, dict) and s.get("Type") == "$SAA_SignalType_Biological;"
                    )
                    if bid is not None and b_cnt > 0:
                        bio_by_body[int(bid)] = b_cnt

                ev_name = str(payload.get("event") or envelope.topic or "event")
                ts = str(payload.get("timestamp") or "")[11:19]
                details = ", ".join(
                    f"{k}={payload[k]}"
                    for k in (
                        "StarClass",
                        "StarType",
                        "BodyCount",
                        "PlanetClass",
                        "AtmosphereType",
                        "BodyName",
                    )
                    if k in payload
                )
                before_n = len(engine.state.evidence_log)
                engine.process_event(payload)
                new_recs = engine.state.evidence_log[before_n:]
                priors_used = ", ".join(
                    spec.bindings[(r.regime, r.field)].source.name
                    for r in new_recs
                    if (r.regime, r.field) in spec.bindings
                )
                captured.append((ts or "-", ev_name, priors_used or "-", details or "-"))
                live.update(
                    _render_live_view(
                        engine,
                        captured,
                        body_count=body_count_ref[0],
                        scanned_count=max(len(scanned_ids), seeded_count_ref[0]),
                        bio_bodies=len(bio_by_body),
                        total_bio_signals=sum(bio_by_body.values()),
                    )
                )
        finally:
            await ingress.close()

    return engine


def _build_live_ingress(
    *,
    base_url: str,
    endpoint: str,
    api_key: str | None,
) -> IngressPort[Any]:
    """Construct an EdEventClientIngressAdapter for live SSE watching."""
    from ed_event_client import StreamConfig, create_event_client
    from ed_harness.adapters.driving.event_client_ingress import EdEventClientIngressAdapter
    from ed_models.core.domain.events import JournalEvent

    config = StreamConfig(base_url=base_url, endpoint=endpoint, api_key=api_key)

    async def _stream_factory() -> Any:
        client = create_event_client(config)
        queue: asyncio.Queue[Any] = asyncio.Queue()

        async def _on_event(ev: Any) -> None:
            await queue.put(ev)

        client.subscribe(JournalEvent, _on_event)
        async with client:
            while True:
                yield await queue.get()

    return EdEventClientIngressAdapter(_stream_factory)


async def run_live_bayesian_watch(
    *,
    base_url: str = "http://michael-desktop:8080",
    endpoint: str = "/api/v1/stream",
    api_key: str | None = None,
) -> None:
    """Subscribe via EdEventClientIngressAdapter and update Exobio Bayesian Pipeline live."""
    ingress = _build_live_ingress(base_url=base_url, endpoint=endpoint, api_key=api_key)
    await run_bayesian_watch(ingress)


def main() -> int:
    from ed_harness.adapters.driving.jsonl_replay_ingress import JsonlReplayIngressAdapter

    parser = argparse.ArgumentParser(
        prog="exobio_bayesian_watch",
        description="Sequential Bayesian Pipeline watcher via ed-harness IngressPort.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Stream live events (default)")
    mode.add_argument("--replay", type=Path, default=None, help="Replay JSONL corpus file")
    parser.add_argument("--base-url", default="http://michael-desktop:8080")
    parser.add_argument("--endpoint", default="/api/v1/stream")
    parser.add_argument("--api-key", default=None)
    args = parser.parse_args()

    ingress: IngressPort[Any]
    if args.replay is not None:
        ingress = JsonlReplayIngressAdapter(args.replay)
    else:
        ingress = _build_live_ingress(
            base_url=args.base_url,
            endpoint=args.endpoint,
            api_key=args.api_key,
        )

    try:
        asyncio.run(run_bayesian_watch(ingress))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
