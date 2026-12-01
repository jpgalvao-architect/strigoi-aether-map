# SPDX-License-Identifier: GPL-3.0-only
"""Deterministic encounter lifetimes and predictions on a monotonic timeline."""
from collections import OrderedDict, deque
from dataclasses import dataclass
from statistics import median

from app.modules.boss_intelligence.catalog import (
    Encounter, Hp, Mechanic, PhaseChange, SignalCondition, Skill, Timer,
)
from app.modules.boss_intelligence.events import MAX_HP, Observation

STALE_MS = 8000
MAX_ACTORS = 256
SEVERITY = {'info': 0, 'warning': 1, 'critical': 2}


@dataclass(frozen=True)
class Cue:
    rule: Mechanic
    at: int
    confidence: str


@dataclass(frozen=True)
class BossView:
    actor: int
    attempt: int
    npc: int
    profile: Encounter | None
    state: str
    hp: int | None
    maximum: int | None
    percent: float | None
    shield: int | None
    phase: str | None
    current: Cue | None
    upcoming: Cue | None
    elapsed_ms: int | None
    ttk_ms: int | None
    deadline_ms: int | None
    ended_at: int | None
    announced_skill: int | None
    partial: bool


class EncounterState:
    def __init__(self, actor, npc, maximum, attempt, profile, at):
        self.actor, self.npc, self.attempt = actor, npc, attempt
        self.profile = profile
        self.state = 'detected'
        self.hp = self.hp_at = self.shield = None
        self.maximum = maximum or None
        self.last_seen = at
        self.started_at = self.engaged_at = self.ended_at = self.deadline = None
        self.phases = {}
        self.phase = None
        self.crossings = {}
        self.signals = {}
        self.skills = OrderedDict()
        self.confirmed = {}
        self.active = self.last_cast = None
        self.cancelled = {}
        self.samples = deque(maxlen=32)
        self.partial = False

    @property
    def percent(self):
        if self.hp is not None and self.maximum:
            return self.hp * 100 / self.maximum
        return None

    def engage(self, at, explicit=False):
        if self.state == 'detected':
            self.state, self.started_at = 'engaged', at
        if explicit and self.engaged_at is None and not self.partial:
            self.engaged_at = at
            self.signals['engaged'] = at

    def finish(self, state, at):
        self.state, self.ended_at = state, at
        self.active = self.last_cast = None
        self.deadline = None
        self.samples.clear()
        if state == 'defeated':
            self.hp, self.hp_at = 0, at
        else:
            self.hp = self.hp_at = None

    def gap(self):
        self.partial = True
        self.hp_at = self.engaged_at = self.deadline = None
        self.active = self.last_cast = None
        self.signals.clear()
        self.skills.clear()
        self.samples.clear()
        self.crossings.clear()
        self.phases.clear()
        self.confirmed.clear()

    def health(self, event):
        hp, at = event.value, event.at
        maximum = event.maximum or self.maximum
        if hp > MAX_HP or (event.maximum and hp > event.maximum):
            return
        if maximum and hp > maximum:
            maximum = None
        previous = self.percent if self.hp_at is not None and maximum == self.maximum else None
        fell = self.hp_at is not None and self.hp is not None and hp < self.hp
        if self.hp_at is None or self.hp is None or hp > self.hp or maximum != self.maximum:
            self.samples.clear()
        self.hp, self.maximum, self.hp_at = hp, maximum, at
        if hp == 0:
            self.finish('defeated', at)
            return
        if fell:
            self.engage(at)
        if self.state != 'invulnerable' and not self.shield:
            if self.samples and at - self.samples[-1][0] < 500:
                if at == self.samples[-1][0]:
                    self.samples[-1] = (at, hp)
            else:
                self.samples.append((at, hp))
        if self.profile is None or self.profile.validation != 'validated' or self.percent is None:
            return
        phases = self.profile.phases
        phase_index = next((i for i, phase in enumerate(phases) if phase.id == self.phase), -1)
        for i, phase in enumerate(phases):
            if i <= phase_index:
                continue
            if phase.below is None or self.percent <= phase.below:
                if phase.id not in self.phases:
                    if previous is not None and (phase.below is None or previous > phase.below):
                        self.phases[phase.id] = at
                    self.phase = phase.id
        for rule in self.profile.mechanics:
            for condition in rule.conditions:
                if isinstance(condition, Hp):
                    if self.percent > condition.below:
                        self.crossings.pop(condition.below, None)
                    elif previous is not None and previous > condition.below:
                        self.crossings[condition.below] = at

    def hp_rate(self, now):
        if (self.hp_at is None or now - self.hp_at > STALE_MS
                or self.state not in ('engaged', 'enraged') or self.shield):
            return None
        samples = [(t, hp) for t, hp in self.samples if t >= now - 15_000]
        if len(samples) < 4 or samples[-1][0] - samples[0][0] < 3000:
            return None
        if now - samples[-1][0] > 2500:
            return None
        rates = [(hp_a - hp_b) / (b - a) for (a, hp_a), (b, hp_b) in zip(samples, samples[1:])]
        rate = median(rates)
        return rate if rate > 0 else None

    def cast(self, event):
        if not 0 < event.value <= 0xFFFFFFFF:
            return
        self.engage(event.at)
        self.last_cast = (event.at, event.value)
        self.skills[event.value] = event.at
        self.skills.move_to_end(event.value)
        if len(self.skills) > 64:
            self.skills.popitem(last=False)
        if self.profile is None:
            return
        rules = (rule for rule in self.profile.mechanics
                 if rule.validation in ('observed', 'validated')
                 and (rule.phase is None or self.phase == rule.phase)
                 and event.value in rule.confirmation_codes())
        for rule in sorted(rules, key=lambda item: -SEVERITY[item.severity]):
            prior = self.confirmed.get(rule.id)
            if prior is not None and (not rule.repeatable or event.at - prior < 1000):
                continue
            self.confirmed[rule.id] = event.at
            self.active = Cue(rule, event.at, 'confirmed')
            break

    def record_signal(self, event):
        self.signals[event.kind] = event.at
        if event.kind == 'shield':
            self.shield = min(event.value, MAX_HP)
        else:
            self.state = 'engaged' if event.kind == 'vulnerable' else event.kind
        self.samples.clear()


def condition_time(condition, state, now, rate):
    if isinstance(condition, Hp):
        if state.hp_at is None or now - state.hp_at > STALE_MS:
            return None
        if condition.below in state.crossings:
            return state.crossings[condition.below], 'predicted'
        if rate and state.maximum and state.percent > condition.below:
            return now + round((state.hp - state.maximum * condition.below / 100) / rate), 'estimated'
    elif isinstance(condition, Timer):
        anchor = (state.engaged_at if condition.kind == 'after_engage'
                  else state.confirmed.get(condition.mechanic))
        if anchor is not None:
            return anchor + condition.delay_ms, 'predicted'
    else:
        if isinstance(condition, Skill):
            anchor = state.skills.get(condition.code)
        elif isinstance(condition, PhaseChange):
            anchor = state.phases.get(condition.phase)
        else:
            assert isinstance(condition, SignalCondition)
            anchor = state.signals.get(condition.event)
        if anchor is not None:
            return anchor, 'predicted'
    return None


def prediction(state, now, rate):
    if state.profile is None or state.state not in ('engaged', 'enraged'):
        return None
    choices = []
    for rule in state.profile.mechanics:
        if (rule.validation != 'validated' or not rule.conditions
                or (rule.phase is not None and state.phase != rule.phase)):
            continue
        times = [condition_time(condition, state, now, rate) for condition in rule.conditions]
        if None in times:
            continue
        due = max(at for at, _ in times)
        previous = max(state.confirmed.get(rule.id, -1), state.cancelled.get(rule.id, -1))
        if previous >= 0 and (not rule.repeatable or min(at for at, _ in times) <= previous):
            continue
        if now - 1000 <= due <= now + 120_000:
            confidence = 'estimated' if state.partial or any(c == 'estimated' for _, c in times) else 'predicted'
            choices.append(Cue(rule, due, confidence))
    return min(choices, key=lambda cue: (cue.at > now + cue.rule.lead_ms,
                                        -SEVERITY[cue.rule.severity], cue.at), default=None)


class BossEngine:
    def __init__(self, catalog):
        self.catalog = catalog
        self.actors = OrderedDict()
        self.map_id = self.instance = self.selected = None
        self.serial = 0
        self.last_at = -1
        self.same_tick = set()

    def clear(self):
        self.actors.clear()
        self.selected = None
        self.map_id = self.instance = None

    def candidates(self):
        return tuple((actor, state.npc) for actor, state in reversed(self.actors.items())
                     if state.npc and state.ended_at is None)

    def _register(self, actor, npc, maximum, at):
        self.serial += 1
        state = EncounterState(actor, npc, maximum, self.serial, self.catalog.match(npc, self.map_id), at)
        self.actors[actor] = state
        self.actors.move_to_end(actor)
        if len(self.actors) > MAX_ACTORS:
            evict = next(key for key in self.actors if key != self.selected)
            del self.actors[evict]
        return state

    def ingest(self, event: Observation):
        if event.at < self.last_at:
            return False
        if event.at > self.last_at:
            self.last_at = event.at
            self.same_tick.clear()
        if event in self.same_tick or len(self.same_tick) >= 512:
            return False
        self.same_tick.add(event)
        kind, actor, at = event.kind, event.actor, event.at
        if kind in ('zone', 'disconnect'):
            if kind == 'disconnect' or event.value != self.map_id:
                self.clear()
                self.map_id = event.value or None
            return True
        if kind == 'instance':
            if actor != self.map_id or self.instance not in (None, event.value):
                self.clear()
            self.map_id, self.instance = actor, event.value
            return True
        if kind == 'gap':
            for state in self.actors.values():
                state.gap()
            return True
        if not actor and kind != 'select':
            return False
        state = self.actors.get(actor)
        if kind == 'seen':
            if not 0 < event.value <= 0xFFFFFFFF:
                return False
            if state is None or state.npc != event.value or state.ended_at is not None:
                if state and state.npc and state.npc != event.value and self.selected == actor:
                    self.selected = None
                buffered = state if state and not state.npc and state.ended_at is None else None
                state = self._register(actor, event.value, event.maximum, at)
                if buffered and buffered.hp_at is not None and at - buffered.hp_at <= STALE_MS:
                    state.health(Observation(at=buffered.hp_at, kind='hp', actor=actor,
                                             value=buffered.hp, maximum=state.maximum or buffered.maximum or 0))
            elif event.maximum and (state.hp is None or state.hp <= event.maximum):
                state.maximum = event.maximum
            return True
        if kind == 'select':
            if actor and (state is None or not state.npc):
                return False
            self.selected = actor or None
            if state:
                entry = self.catalog.entry(event.profile)
                if entry and not entry.npc_codes and entry.validation in ('unverified', 'documented'):
                    state.profile = entry
            return True
        if state is None:
            if kind != 'hp' or not event.identified_npc or event.value > MAX_HP:
                return False
            state = self._register(actor, 0, event.maximum, at)
        elif state.ended_at is not None:
            if kind != 'engaged' or state.state == 'defeated':
                return False
            profile = state.profile
            state = self._register(actor, state.npc, state.maximum, at)
            if self.selected == actor and profile and not profile.npc_codes:
                state.profile = profile
        self.actors.move_to_end(actor)
        state.last_seen = at
        if kind == 'hp' and (state.npc or event.identified_npc):
            state.health(event)
        elif kind in ('engaged', 'activity'):
            state.engage(at, explicit=kind == 'engaged')
        elif kind == 'cast':
            state.cast(event)
        elif kind == 'cast_cancelled' and state.last_cast and state.last_cast[1] == event.value:
            state.last_cast = None
            for rule in state.profile.mechanics if state.profile else ():
                if event.value in rule.confirmation_codes():
                    state.cancelled[rule.id] = at
                    state.confirmed.pop(rule.id, None)
            state.skills.pop(event.value, None)
            state.active = None
        elif kind in ('death', 'reset', 'wipe'):
            state.finish('defeated' if kind == 'death' else kind, at)
        elif kind in ('shield', 'invulnerable', 'vulnerable', 'enraged'):
            state.record_signal(event)
        elif kind == 'deadline' and 0 < event.value <= 3_600_000:
            state.deadline = at + event.value
        else:
            return False
        return True

    def view(self, now, *, predict=True):
        state = self.actors.get(self.selected)
        if state is None:
            identified = [track for track in self.actors.values() if track.profile is not None]
            active = [track for track in identified if track.ended_at is None and track.state != 'detected']
            candidates = active or [track for track in identified if track.ended_at is None] or identified
            state = candidates[0] if len(candidates) == 1 else None
        if state is None:
            return None
        fresh = state.hp_at is not None and now - state.hp_at <= STALE_MS
        rate = state.hp_rate(now)
        current = state.active
        if current and now - current.at > current.rule.active_ms:
            current = None
        elapsed = ((state.ended_at if state.ended_at is not None else now) - state.started_at
                   if state.started_at is not None else None)
        last_cast = state.last_cast if state.last_cast and now - state.last_cast[0] <= 2500 else None
        return BossView(
            state.actor, state.attempt, state.npc, state.profile, state.state,
            state.hp if fresh else None, state.maximum, state.percent if fresh else None,
            state.shield, state.phase, current, prediction(state, now, rate) if predict else None,
            elapsed, round(state.hp / rate) if rate and fresh and state.hp else None,
            state.deadline, state.ended_at, last_cast[1] if last_cast else None, state.partial,
        )
