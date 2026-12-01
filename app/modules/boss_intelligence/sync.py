# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in boss snapshots on the existing room, isolated from siege revisions."""
import json
from time import time_ns
from typing import Annotated, Literal

from PySide6.QtCore import QObject, QTimer
from pydantic import Field, model_validator

from app.modules.boss_intelligence.catalog import Code, ID, Schema
from app.modules.boss_intelligence.engine import BossView, Cue
from app.modules.boss_intelligence.events import MAX_HP

TTL_MS = 8000
MAX_BYTES = 2048
Hp = Annotated[int, Field(ge=0, le=MAX_HP)]


class WireCue(Schema):
    id: ID
    confidence: Literal['confirmed', 'predicted', 'estimated']
    in_ms: Annotated[int, Field(ge=-60_000, le=120_000)]

    @classmethod
    def of(cls, cue, at):
        return cls(id=cue.rule.id, confidence=cue.confidence, in_ms=cue.at - at) if cue else None


class WireBoss(Schema):
    attempt: Code
    npc: Code
    boss: ID | None
    phase: ID | None
    status: Literal['detected', 'engaged', 'invulnerable', 'enraged', 'defeated', 'reset', 'wipe']
    hp: Hp | None
    maximum: Annotated[int, Field(gt=0, le=MAX_HP)] | None
    shield: Hp | None
    current: WireCue | None
    next: WireCue | None
    elapsed_ms: Annotated[int, Field(ge=0, le=14_400_000)] | None
    deadline_ms: Annotated[int, Field(ge=0, le=3_600_000)] | None
    partial: bool

    @model_validator(mode='after')
    def consistent(self):
        if self.hp is not None and self.maximum and self.hp > self.maximum:
            raise ValueError('Invalid synchronized HP')
        if self.current and (self.current.confidence != 'confirmed' or self.current.in_ms > 0):
            raise ValueError('Invalid current mechanic')
        if self.next and (self.next.confidence == 'confirmed' or self.next.in_ms < -1000):
            raise ValueError('Invalid predicted mechanic')
        return self

    @classmethod
    def of(cls, view, now):
        if view is None or not view.npc or view.ended_at is not None:
            return None
        return cls(attempt=view.attempt, npc=view.npc, boss=view.profile.id if view.profile else None,
                   phase=view.phase, status=view.state, hp=view.hp, maximum=view.maximum,
                   shield=view.shield, current=WireCue.of(view.current, now),
                   next=WireCue.of(view.upcoming, now), elapsed_ms=view.elapsed_ms,
                   deadline_ms=max(0, view.deadline_ms - now) if view.deadline_ms else None,
                   partial=view.partial)

    def view(self, catalog, published, now):
        profile = catalog.entry(self.boss)
        rules = {rule.id: rule for rule in profile.mechanics} if profile else {}

        def resolve(value):
            if value is None or value.id not in rules:
                return None
            rule = rules[value.id]
            at = published + value.in_ms
            if now - at > (rule.active_ms if value.confidence == 'confirmed' else 1000):
                return None
            return Cue(rule, at, value.confidence)

        age = now - published
        return BossView(
            actor=0, attempt=-self.attempt, npc=self.npc, profile=profile,
            state=self.status, hp=self.hp, maximum=self.maximum,
            percent=self.hp * 100 / self.maximum if self.hp is not None and self.maximum else None,
            shield=self.shield, phase=self.phase, current=resolve(self.current), upcoming=resolve(self.next),
            elapsed_ms=self.elapsed_ms + age if self.elapsed_ms is not None else None, ttk_ms=None,
            deadline_ms=published + self.deadline_ms if self.deadline_ms is not None else None,
            ended_at=None, announced_skill=None, partial=self.partial,
        )


class BossNotice(Schema):
    type: Literal['boss']
    schema_version: Literal[1] = Field(alias='schema')
    version: Annotated[int, Field(ge=0, le=(1 << 53) - 1)]
    age_ms: Annotated[int, Field(ge=0, le=TTL_MS)]
    sent_ms: Annotated[int, Field(ge=0, le=(1 << 53) - 1)]
    state: WireBoss | None


class BossRoomLink(QObject):
    def __init__(self, service, live, parent=None):
        super().__init__(parent)
        self.service, self.live = service, live
        self.room = None
        self.socket = None
        self.reconnect_at = 0
        self.live_at = 0
        self.last_push = -8000
        self.pending = self.published = False
        self.version = -1
        self.snapshot = None
        self.ping = QTimer(self)
        self.ping.setInterval(15_000)
        self.ping.timeout.connect(self.keepalive)
        self.service.updated.connect(self.update)
        self.live.changed.connect(self.update)

    def update(self):
        prefs = self.service.prefs
        invite = self.live.invite
        mode = self.live.mode
        room = (self.live.generation, mode, invite) if invite and prefs.enabled and prefs.sync else None
        if room != self.room:
            self.reset()
            self.room = room
        if room is None:
            return
        now = self.service.clock()
        if mode == 'host' and self.live.publisher:
            self.publish(now)
        elif mode == 'player':
            if self.socket is None and now >= self.reconnect_at:
                self.watch(invite)
            self.service.remote = (
                self.snapshot.view(self.service.catalog, self.live_at, now)
                if self.snapshot and now - self.live_at < TTL_MS else None)

    def publish(self, now):
        if self.pending or now - self.last_push < 2200:
            return
        try:
            snapshot = WireBoss.of(self.service.view, now)
        except ValueError:
            return
        if snapshot is None and not self.published:
            return
        self.pending = True
        self.last_push = now
        body = json.dumps({'schema': 1, 'state': snapshot.model_dump() if snapshot else None},
                          separators=(',', ':')).encode('ascii')
        room = self.room

        def completed(reply):
            if self.room != room:
                return
            self.pending = False
            if reply.status == 200:
                self.published = snapshot is not None
            elif reply.status in (401, 403, 404, 405, 410):
                self.last_push = self.service.clock() + 12_000

        self.live.room_request(completed, suffix='/boss', method='PUT', body=body)

    def watch(self, invite):
        socket = self.socket = self.live.new_socket()
        socket.setMaxAllowedIncomingFrameSize(MAX_BYTES)
        socket.setMaxAllowedIncomingMessageSize(MAX_BYTES)
        socket.textMessageReceived.connect(lambda text: self.notice(text) if self.socket is socket else None)
        socket.disconnected.connect(lambda: self.lost() if self.socket is socket else None)
        socket.errorOccurred.connect(lambda _: self.lost() if self.socket is socket else None)
        self.live.open_socket(socket, invite.endpoint, f'/v1/sessions/{invite.session}/boss-watch', invite.reader)
        self.ping.start()

    def notice(self, text):
        if len(text) > MAX_BYTES:
            self.lost()
            return
        if text in ('{"type":"revoked"}', '{"type":"closed"}'):
            self.lost()
            return
        try:
            message = BossNotice.model_validate_json(text)
        except ValueError:
            self.lost()
            return
        if message.version <= self.version:
            return
        self.version = message.version
        transit = time_ns() // 1_000_000 - message.sent_ms
        transit = transit if 0 <= transit <= 1000 else 0
        self.live_at = self.service.clock() - message.age_ms - transit
        self.snapshot = message.state

    def keepalive(self):
        if self.socket:
            self.socket.ping()

    def lost(self):
        self.drop()
        self.snapshot = self.service.remote = None
        self.version = -1
        self.reconnect_at = self.service.clock() + 5000

    def drop(self):
        self.ping.stop()
        socket, self.socket = self.socket, None
        if socket:
            socket.abort()
            socket.deleteLater()

    def reset(self):
        self.drop()
        self.room = None
        self.version = -1
        self.reconnect_at = 0
        self.snapshot = self.service.remote = None
        self.pending = self.published = False
        self.last_push = -8000
