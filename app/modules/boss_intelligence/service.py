# SPDX-License-Identifier: GPL-3.0-only
"""Shared-feed lifecycle and coalesced delivery to Qt widgets."""
from collections import Counter
from time import monotonic_ns

from PySide6.QtCore import QObject, QTimer, Signal

from app.infrastructure.storage import PACKAGE
from app.modules.boss_intelligence.alerts import AlertQueue
from app.modules.boss_intelligence.catalog import Catalog, read_catalog
from app.modules.boss_intelligence.engine import BossEngine
from app.modules.boss_intelligence.events import Observation, observed
from app.modules.boss_intelligence.replay import Recorder


def monotonic_ms():
    return monotonic_ns() // 1_000_000


class BossService(QObject):
    updated = Signal()
    cue = Signal(object)
    BUNDLED = PACKAGE / 'data/boss_catalog.json'
    CONSUMER = 'boss_intelligence'

    def __init__(self, context, feed, *, clock=monotonic_ms, runtime=True):
        super().__init__()
        self.context = context
        self.feed = feed
        self.clock = clock
        self.runtime = runtime
        self.catalog_error = False
        try:
            self.catalog = read_catalog(self.BUNDLED)
        except (OSError, ValueError):
            self.catalog = Catalog(schema_version=1, version='empty', encounters=())
            self.catalog_error = True
        self.engine = BossEngine(self.catalog)
        self.alerts = AlertQueue()
        self.capture = False
        self.status = 'off'
        self.recorder = self.saved = None
        self.view = None
        self.remote = None
        self.fg = not runtime
        self.counts = Counter()
        self.timer = QTimer(self)
        self.timer.setInterval(125)
        self.timer.timeout.connect(self.tick)
        self.feed.message.connect(self.receive)
        self.feed.ended.connect(self.disconnected)
        self.context.changed.connect(self.configure)
        custom = self.context.directory / 'boss-catalog.json'
        if custom.is_file():
            self.load_catalog(custom, notify=False)

    @property
    def prefs(self):
        return self.context.prefs.boss_intelligence

    def configure(self):
        if self.runtime and self.prefs.enabled and self.prefs.capture != self.capture:
            self.set_capture(self.prefs.capture)
        if not self.prefs.enabled:
            if self.capture:
                self.set_capture(False)
            self.timer.stop()
            self.alerts.clear()
            self.recorder = self.saved = self.view = self.remote = None
            self.counts.clear()
        elif self.capture or self.prefs.sync:
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
        if not self.prefs.record:
            self.recorder = self.saved = None
        if not self.prefs.diagnostics:
            self.counts.clear()
        self.tick()

    def set_capture(self, enabled):
        self.capture = enabled
        self.status = 'waiting' if enabled else 'off'
        if enabled:
            if not self.feed.acquire(self.CONSUMER):
                self.capture = False
                self.status = 'unavailable'
        else:
            self.feed.release(self.CONSUMER)
            self.clear_live()

    def set_foreground(self, foreground, mode):
        self.fg = foreground and mode == 'play'
        if not self.fg:
            self.alerts.clear()

    def receive(self, message):
        if not self.capture:
            return
        kind = message.get('type')
        if kind == 'status':
            code = message.get('code')
            self.status = {
                'Capturing': 'reading', 'WaitingForGame': 'waiting', 'Starting': 'waiting',
                'Stopped': 'waiting', 'missing_npcap': 'missing_npcap', 'Error': 'unavailable',
            }.get(code, 'waiting')
            if code == 'Capturing' and self.feed.protocol_ready and not self.feed.boss_telemetry:
                self.status = 'legacy'
            if message.get('reset_zone') or code in ('Error', 'Stopped', 'missing_npcap'):
                self.clear_live()
            return
        if kind == 'feed_quality':
            if message.get('reason') in ('event_gap', 'capture_gap'):
                self.apply(Observation(at=self.clock(), kind='gap'))
            return
        if kind != 'event':
            return
        if message.get('kind') == 'DamageEvent':
            target = message.get('payload', {}).get('TargetId')
            track = self.engine.actors.get(target) if type(target) is int else None
            if not track or track.state != 'detected' or not (track.profile or target == self.engine.selected):
                return
        try:
            event = observed(message, self.clock())
        except (ValueError, TypeError, AttributeError):
            if self.prefs.diagnostics:
                self.counts['rejected'] += 1
            return
        if event is not None:
            self.apply(event)

    def apply(self, event):
        if not self.engine.ingest(event):
            return
        if self.prefs.diagnostics:
            self.counts[event.kind] += 1
        if event.kind in ('gap', 'disconnect', 'zone', 'reset', 'wipe'):
            self.alerts.clear()
        if not self.prefs.record:
            return
        state = self.engine.actors.get(event.actor)
        if self.recorder:
            self.recorder.append(event)
            track = self.engine.actors.get(self.recorder.actor)
            if (track is None or track.attempt != self.recorder.attempt
                    or event.kind == 'select' and event.actor != self.recorder.actor):
                self.finish_recording()
        if (state and (state.profile or self.engine.selected == state.actor)
                and state.ended_at is None and event.kind != 'seen'
                and state.npc and self.recorder is None):
            view = self.engine.view(event.at, predict=self.prefs.prediction)
            if view and view.actor == event.actor:
                self.recorder = Recorder(view, event.at, self.engine.map_id)
                self.recorder.append(event)

    def select(self, actor, profile=None):
        self.apply(Observation(at=self.clock(), kind='select', actor=actor or 0, profile=profile))
        self.tick()

    def load_catalog(self, file, *, notify=True):
        try:
            catalog = read_catalog(self.BUNDLED).merged(read_catalog(file))
        except (ValueError, OSError):
            self.catalog_error = True
            if notify:
                self.updated.emit()
            return False
        self.catalog_error = False
        self.finish_recording()
        self.catalog = catalog
        self.engine = BossEngine(catalog)
        if notify:
            self.tick()
        return True

    def finish_recording(self):
        if self.recorder:
            self.saved, self.recorder = self.recorder.recording(), None

    def recording(self):
        return self.recorder.recording() if self.recorder else self.saved

    def clear_live(self):
        if self.recorder:
            self.recorder.append(Observation(at=self.clock(), kind='disconnect'))
        self.finish_recording()
        self.engine.clear()
        self.view = None
        self.alerts.clear()

    def disconnected(self):
        if self.capture:
            self.status = 'waiting'
            self.clear_live()

    def tick(self):
        now = self.clock()
        self.view = self.engine.view(now, predict=self.prefs.prediction) if self.prefs.enabled else None
        if self.recorder and self.view and self.view.attempt == self.recorder.attempt:
            self.recorder.mark(now, self.view)
            if self.view.ended_at is not None:
                self.finish_recording()
        if self.fg and self.prefs.enabled:
            cue = self.alerts.update(self.view or (self.remote if self.prefs.sync else None), now, self.prefs)
            if cue:
                self.cue.emit(cue)
        self.updated.emit()

    def shutdown(self):
        self.timer.stop()
        self.set_capture(False)
