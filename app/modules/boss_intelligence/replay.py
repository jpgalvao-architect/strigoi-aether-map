# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, anonymous recordings of the normalized encounter timeline."""
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator
from app.modules.boss_intelligence.catalog import ID, Schema
from app.modules.boss_intelligence.engine import BossEngine
from app.modules.boss_intelligence.events import Observation

MAX_EVENTS = 12_000
MAX_DURATION = 4 * 60 * 60 * 1000
MAX_BYTES = 2 * 1024 * 1024


class Marker(Schema):
    at: Annotated[int, Field(ge=0, le=MAX_DURATION)]
    kind: Literal['phase', 'confirmed', 'estimated', 'predicted', 'cancelled', 'defeated', 'reset', 'wipe']
    id: ID | None = None
    due: Annotated[int, Field(ge=0, le=MAX_DURATION + 120_000)] | None = None


class Recording(Schema):
    schema_version: Literal[1] = 1
    synthetic: bool
    events: tuple[Observation, ...] = Field(max_length=MAX_EVENTS)
    markers: tuple[Marker, ...] = Field(default=(), max_length=1024)
    truncated: bool = False

    @model_validator(mode='after')
    def relative_time(self):
        for records in (self.events, self.markers):
            previous = -1
            for record in records:
                if not previous <= record.at <= MAX_DURATION:
                    raise ValueError('Invalid recording timeline')
                previous = record.at
        return self


def load_recording(path: Path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Recording exceeds 2 MiB')
    return Recording.model_validate_json(data)


class Recorder:
    def __init__(self, view, at, map_id):
        self.origin = at
        self.actor = view.actor
        self.attempt = view.attempt
        self.events = []
        self.markers = []
        self.truncated = False
        self.last_cue = self.last_phase = self.last_state = None
        if map_id:
            self.append(Observation(at=at, kind='zone', value=map_id))
        if view.npc:
            self.append(Observation(at=at, kind='seen', actor=view.actor, value=view.npc,
                                    maximum=view.maximum or 0))
        self.append(Observation(at=at, kind='select', actor=view.actor,
                                profile=view.profile.id if view.profile else None))
        if view.hp is not None:
            self.append(Observation(at=at, kind='hp', actor=view.actor, value=view.hp,
                                    maximum=view.maximum or 0))

    def append(self, event):
        if event.kind == 'instance':
            return  # The live timer carries an epoch, absent from the export.
        if event.actor not in (0, self.actor):
            return
        at = event.at - self.origin
        if len(self.events) >= MAX_EVENTS or at > MAX_DURATION:
            self.truncated = True
            return
        if at < 0 or (self.events and at < self.events[-1].at):
            return
        normalized = event.model_copy(update={'at': at, 'actor': int(bool(event.actor))})
        if not self.events or self.events[-1] != normalized:
            self.events.append(normalized)

    def mark(self, at, view):
        at = at - self.origin
        if not 0 <= at <= MAX_DURATION or len(self.markers) >= 1020:
            return
        cue = view.current or view.upcoming
        key = (cue.rule.id, cue.confidence) if cue else None
        if self.last_cue != key:
            if cue:
                self.markers.append(Marker(at=at, kind=cue.confidence, id=cue.rule.id,
                                           due=max(0, cue.at - self.origin)))
            elif self.last_cue and self.last_cue[1] != 'confirmed':
                self.markers.append(Marker(at=at, kind='cancelled', id=self.last_cue[0]))
            self.last_cue = key
        if view.phase and view.phase != self.last_phase:
            self.markers.append(Marker(at=at, kind='phase', id=view.phase))
        if view.state in ('defeated', 'reset', 'wipe') and view.state != self.last_state:
            self.markers.append(Marker(at=at, kind=view.state))
        self.last_phase, self.last_state = view.phase, view.state

    def recording(self):
        return Recording(synthetic=False, events=tuple(self.events), markers=tuple(self.markers),
                         truncated=self.truncated)


class Replay:
    def __init__(self, recording, catalog):
        self.engine = BossEngine(catalog)
        self.catalog = catalog
        self.recording = recording
        self.index = self.position = 0
        self.duration = max((events[-1].at for events in (recording.events, recording.markers)
                             if events), default=0)

    def seek(self, position, *, budget=512):
        position = min(max(0, position), self.duration)
        if position < self.position:
            self.engine = BossEngine(self.catalog)
            self.index = self.position = 0
        events = self.recording.events
        end = min(len(events), self.index + budget)
        while self.index < end and events[self.index].at <= position:
            event = events[self.index]
            self.engine.ingest(event)
            self.position = event.at
            self.index += 1
        if self.index == len(events) or events[self.index].at > position:
            self.position = position
            return True
        return False

    def compare(self):
        """Pair each prediction in scope with its next recorded confirmation."""
        results = []
        pending = {}
        for item in self.recording.markers:
            if item.kind in ('estimated', 'predicted'):
                pending[item.id] = item
            elif item.kind == 'confirmed' and item.id in pending:
                prediction = pending.pop(item.id)
                results.append((item.id, item.at - (prediction.due or prediction.at)))
            elif item.kind == 'cancelled':
                pending.pop(item.id, None)
        return tuple(results)
