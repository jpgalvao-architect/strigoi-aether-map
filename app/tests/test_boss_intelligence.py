# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication
from pydantic import ValidationError

from app.core.i18n import set_language, tr
from app.core.models import BossIntelligenceSettings, Preferences
from app.modules.boss_intelligence.alerts import AlertQueue
from app.modules.boss_intelligence.catalog import Catalog, read_catalog
from app.modules.boss_intelligence.engine import BossEngine
from app.modules.boss_intelligence.events import Observation, observed
from app.modules.boss_intelligence.replay import Replay, load_recording
from app.modules.boss_intelligence.service import BossService
from app.modules.boss_intelligence.sync import BossNotice, WireBoss
from app.services.game_feed import GameFeedService
from app.ui.boss_controls import BossControls
from app.ui.boss_overlay import BossOverlay

DATA = Path(__file__).resolve().parents[1] / 'data'


@pytest.fixture
def demo():
    return Replay(load_recording(DATA / 'boss_demo_replay.json'), read_catalog(DATA / 'boss_demo_catalog.json'))


def put(engine, at, kind, actor=1, value=0, **extra):
    return engine.ingest(Observation(at=at, kind=kind, actor=actor, value=value, **extra))


def test_deterministic_replay_predictions_and_rewind(demo):
    assert demo.recording.synthetic
    assert demo.seek(9000)
    first = demo.engine.view(9000)
    assert first.phase == 'second'
    assert first.upcoming.confidence == 'predicted'
    assert first.upcoming.at == 10_000
    assert first.percent == 63
    assert first.ttk_ms > 0
    demo.seek(10_500)
    mid = demo.engine.view(10_500)
    assert mid.current.rule.id == 'training-pulse'
    assert mid.current.confidence == 'confirmed'
    assert mid.upcoming.rule.id == 'training-wave'
    assert mid.upcoming.confidence == 'estimated'
    demo.seek(19_900)
    assert demo.engine.view(19_900).state == 'defeated'
    assert demo.engine.view(19_900).hp == 0
    assert demo.compare() == (('training-pulse', 0), ('training-wave', -100))
    demo.seek(9000)
    assert demo.engine.view(9000) == first


def test_partial_hp_isolated_by_actor_map_and_lifetime(demo):
    engine = demo.engine
    put(engine, 1, 'hp', value=890, maximum=1000, identified_npc=False)
    assert not engine.actors
    put(engine, 2, 'hp', value=800)
    put(engine, 3, 'seen', value=45, maximum=1000)
    put(engine, 4, 'select')
    assert engine.view(4).hp == 800
    assert not put(engine, 3, 'hp', value=600)
    assert put(engine, 5, 'hp', value=650)
    assert not put(engine, 5, 'hp', value=650)
    put(engine, 6, 'hp', value=900)
    assert engine.view(6).percent == 90
    put(engine, 7, 'gap', actor=0)
    assert engine.view(7).hp is None
    assert engine.view(7).partial
    put(engine, 8, 'hp', value=550)
    assert engine.view(8).percent == 55
    put(engine, 9, 'seen', value=46, maximum=1000)
    assert engine.view(9) is None
    put(engine, 10, 'select')
    assert engine.view(10).hp is None
    put(engine, 11, 'zone', actor=0, value=85)
    assert engine.view(11) is None


def test_late_join_mitigates_false_timers(demo):
    engine = demo.engine
    put(engine, 1, 'zone', actor=0, value=9990)
    put(engine, 2, 'seen', value=999001, maximum=1000)
    put(engine, 3, 'hp', value=510)
    put(engine, 4, 'activity')
    view = engine.view(4)
    assert view.phase == 'second'
    assert view.upcoming is None
    put(engine, 5, 'shield', value=100)
    put(engine, 6, 'invulnerable')
    assert engine.view(6).shield == 100
    assert engine.view(6).state == 'invulnerable'
    assert engine.view(6).ttk_ms is None
    put(engine, 7, 'wipe')
    assert engine.view(7).state == 'wipe'
    old_attempt = view.attempt
    put(engine, 8, 'engaged')
    assert engine.view(8).attempt != old_attempt
    assert engine.view(8).upcoming.at == 9508
    put(engine, 9, 'disconnect', actor=0)
    assert engine.view(9) is None


def test_cast_cancel_and_expiration_invalidate_display(demo):
    demo.seek(10_000)
    engine = demo.engine
    assert engine.view(10_000).current.rule.id == 'training-pulse'
    put(engine, 10_100, 'cast_cancelled', value=99001)
    assert engine.view(10_100).current is None
    assert engine.view(10_100).upcoming is None
    put(engine, 10_200, 'cast', value=123)
    assert engine.view(10_200).announced_skill == 123
    assert engine.view(12_701).announced_skill is None
    assert engine.view(19_000).percent is None


def test_documented_ludra_and_catalog_validation(demo):
    catalog = read_catalog(DATA / 'boss_catalog.json')
    ludra = catalog.entry('eternal-ludra')
    assert ludra.validation == 'documented'
    assert not ludra.npc_codes
    engine = BossEngine(catalog)
    put(engine, 5, 'seen', value=12345, maximum=1000)
    put(engine, 6, 'select', profile=ludra.id)
    put(engine, 7, 'engaged')
    put(engine, 8, 'hp', value=500)
    assert engine.view(8).profile == ludra
    assert engine.view(8).upcoming is None
    raw = demo.catalog.model_dump(mode='json', by_alias=True)
    raw['schema_version'] = 2
    with pytest.raises(ValidationError):
        Catalog.model_validate_json(json.dumps(raw))
    raw['schema_version'] = 1
    raw['encounters'][0]['mechanics'][0]['script'] = 'arbitrary'
    with pytest.raises(ValidationError):
        Catalog.model_validate_json(json.dumps(raw))


def test_alert_priority_role_filter_and_deduplication(demo):
    prefs = BossIntelligenceSettings(enabled=True)
    alerts = AlertQueue()
    demo.seek(9000)
    first = demo.engine.view(9000)
    assert alerts.update(first, 9000, prefs).rule.id == 'training-pulse'
    assert alerts.update(first, 9250, prefs) is None
    demo.seek(10_600)
    current = demo.engine.view(10_600)
    assert alerts.update(current, 10_600, prefs).confidence == 'confirmed'
    prefs.severities = {'info'}
    assert alerts.update(current, 12_200, prefs) is None
    assert alerts.visible is None


def test_optional_sync_schema_strict_and_preserves_confidence(demo):
    demo.seek(10_000)
    snapshot = WireBoss.of(demo.engine.view(10_000), 10_000)
    notice = BossNotice.model_validate_json(json.dumps({
        'type': 'boss', 'schema': 1, 'version': 100, 'age_ms': 300,
        'sent_ms': 400, 'state': snapshot.model_dump(),
    }))
    assert notice.state.view(demo.catalog, 40_000, 40_300).current.confidence == 'confirmed'
    assert notice.state.view(demo.catalog, 40_000, 42_501).current is None
    raw = snapshot.model_dump()
    raw['player_name'] = 'ignored'
    with pytest.raises(ValidationError):
        WireBoss.model_validate(raw)


def test_old_preferences_preserve_existing_settings():
    original = {'schema_version': 1, 'combat': {'auto_capture': False},
                'ui_language': 'es-419', 'sonar_enabled': True}
    first = Preferences.model_validate(original)
    second = Preferences.model_validate_json(first.model_dump_json())
    assert first == second
    assert not first.boss_intelligence.enabled and not first.boss_intelligence.capture
    assert not first.combat.auto_capture and first.sonar_enabled
    assert first.ui_language == 'es-419'
    assert Preferences.model_validate({**original, 'boss_intelligence': {'scale': 'invalid'}}) == first


class Context(QObject):
    changed = Signal()

    def __init__(self, directory):
        super().__init__()
        self.directory = directory
        self.prefs = Preferences()

    def save(self):
        self.changed.emit()


class LocalFeed(GameFeedService):
    def ensure_running(self):
        self.message.emit({'type': 'status', 'code': 'missing_npcap'})


def test_shared_feed_overlay_recording_replay_and_disable(tmp_path):
    app = QApplication.instance() or QApplication([])
    context = Context(tmp_path)
    feed = LocalFeed()
    feed.acquire('combat')
    now = [10_000]
    service = BossService(context, feed, clock=lambda: now[0])
    overlay = BossOverlay(service)
    controls = BossControls(service, overlay)
    prefs = service.prefs
    assert not prefs.enabled
    prefs.enabled = prefs.capture = prefs.record = True
    context.save()
    assert service.status == 'missing_npcap'
    assert feed.consumers == {'combat', 'boss_intelligence'}
    assert feed.accept({'type': 'hello', 'protocol': 1, 'saValidated': False, 'bossTelemetry': 1})

    def send(index, kind, fields):
        now[0] += 1000
        assert feed.accept({'type': 'event', 'session': 'fixture', 'sequence': index,
                            'time_ms': now[0], 'kind': kind, 'payload': fields})

    send(1, 'NpcSeenEvent', {'ActorId': 650, 'NpcCode': 44, 'MaxHp': 3_000_000_000, 'Name': 'excluded'})
    service.select(650, 'eternal-ludra')
    send(2, 'NpcHpEvent', {'ActorId': 650, 'CurrentHp': 2_350_000_000, 'MaxHp': 0, 'IsNpc': True})
    send(3, 'CastEvent', {'ActorId': 650, 'TargetId': 991, 'SkillCode': 242})
    service.tick()
    assert service.view.hp == 2_350_000_000
    assert overlay.isVisible() and overlay.card.bar.value() == 783
    assert overlay.card.next.text() == tr('Próxima mecânica desconhecida')
    data = service.recording().model_dump_json()
    assert 'excluded' not in data and '650' not in data and '991' not in data
    assert all(event.actor in (0, 1) for event in service.recording().events)
    controls.lab.demo()
    controls.lab.seek(10_000)
    assert controls.lab.card.bar.value() == 590
    assert service.view.hp == 2_350_000_000
    prefs.enabled = False
    context.save()
    assert feed.consumers == {'combat'}
    assert not overlay.isVisible() and service.recording() is None
    set_language('en_US')
    assert tr('Inteligência de chefes') == 'Boss intelligence'
    set_language('es-419')
    assert tr('Inteligência de chefes') == 'Inteligencia de jefes'
    set_language('pt_BR')
    service.shutdown()
    feed.shutdown()
    controls.close()
    overlay.close()
    app.processEvents()


def test_invalid_health_payload_cannot_coerce_values():
    with pytest.raises(ValidationError):
        observed({'kind': 'NpcHpEvent', 'payload': {'ActorId': 1, 'CurrentHp': True}}, 1)
