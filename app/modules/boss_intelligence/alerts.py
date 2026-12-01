# SPDX-License-Identifier: GPL-3.0-only
"""Prioritized, bounded alerts. Only one audio cue can be taken at a time."""
from dataclasses import dataclass
from app.modules.boss_intelligence.engine import Cue, SEVERITY


@dataclass(frozen=True)
class Alert:
    key: tuple
    cue: Cue
    until: int


class AlertQueue:
    def __init__(self):
        self.pending = {}
        self.seen = {}
        self.last_audio = -1500
        self.visible = None
        self.scope = None

    def clear(self):
        self.pending.clear()
        self.seen.clear()
        self.visible = None
        self.scope = None

    def update(self, view, now, prefs):
        scope = view.attempt if view and view.ended_at is None else None
        if self.scope != scope:
            self.clear()
            self.scope = scope
        valid = set()
        if scope is not None and view.profile and view.profile.id not in prefs.muted_bosses:
            for cue in (view.current, view.upcoming):
                if not cue or not self.allowed(cue, now, prefs):
                    continue
                key = (cue.rule.id, cue.at if cue.confidence == 'confirmed' else None)
                valid.add(key)
                if key not in self.seen:
                    self.pending[key] = Alert(key, cue, now + min(cue.rule.active_ms, 2500))
                self.seen[key] = now
        self.seen = {key: stamp for key, stamp in self.seen.items() if now - stamp <= 3000}
        self.pending = {key: alert for key, alert in self.pending.items()
                        if key in valid and alert.until >= now}
        if self.visible and (self.visible.key not in valid or self.visible.until < now):
            self.visible = None
        if not self.pending or now - self.last_audio < 1500:
            return None
        best = max(self.pending.values(), key=lambda item: (SEVERITY[item.cue.rule.severity],
                                                           item.cue.confidence == 'confirmed',
                                                           -item.cue.at))
        self.pending.pop(best.key)
        self.visible = best
        self.last_audio = now
        return best.cue

    @staticmethod
    def allowed(cue, now, prefs):
        rule = cue.rule
        return (rule.severity in prefs.severities and rule.id not in prefs.muted_mechanics
                and (prefs.role == 'all' or rule.role in ('all', prefs.role))
                and (not prefs.suppress_estimates or cue.confidence != 'estimated')
                and (cue.confidence == 'confirmed' or
                     cue.at <= now + min(rule.lead_ms, prefs.lead_seconds * 1000)))
