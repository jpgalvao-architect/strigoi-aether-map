# SPDX-License-Identifier: GPL-3.0-only
"""Allowlisted observations normalized from helper messages or offline recordings."""
from typing import Annotated, Literal

from pydantic import Field
from app.modules.boss_intelligence.catalog import Code, ID, Schema

MAX_HP = 10_000_000_000
MAX_TIME = (1 << 53) - 1
Kind = Literal['zone', 'instance', 'seen', 'select', 'hp', 'engaged', 'reset', 'wipe',
               'activity', 'cast', 'cast_cancelled', 'death', 'gap', 'disconnect',
               'shield', 'invulnerable', 'vulnerable', 'enraged', 'deadline']
Value = Annotated[int, Field(ge=0, le=MAX_TIME)]


class Observation(Schema):
    at: Value
    kind: Kind
    actor: Annotated[int, Field(ge=0, le=0xFFFFFFFF)] = 0
    value: Value = 0
    maximum: Annotated[int, Field(ge=0, le=MAX_HP)] = 0
    identified_npc: bool = True
    profile: ID | None = None


def observed(message, at):
    """Only numeric NPC data crosses this boundary. No names or raw bytes."""
    kind = message.get('kind')
    payload = message.get('payload', {})
    if kind in ('ZoneChangedEvent', 'InstanceTimerEvent'):
        if kind == 'ZoneChangedEvent':
            if payload.get('IsTeleport'):
                return None
            return Observation(at=at, kind='zone', value=payload.get('MapId'))
        if payload.get('Kind') == 1:
            return Observation(at=at, kind='instance', actor=payload.get('MapId'),
                               value=payload.get('StartMs'))
        return None
    if kind == 'DamageEvent':
        return Observation(at=at, kind='activity', actor=payload.get('TargetId'))
    if kind not in ('NpcSeenEvent', 'NpcHpEvent', 'BattleStateEvent', 'DeathEvent',
                    'CastEvent', 'BossTimeLimitEvent'):
        return None
    actor = payload.get('ActorId')
    if kind == 'NpcSeenEvent':
        return Observation(at=at, kind='seen', actor=actor, value=payload.get('NpcCode'),
                           maximum=payload.get('MaxHp', 0))
    if kind == 'NpcHpEvent':
        return Observation(at=at, kind='hp', actor=actor, value=payload.get('CurrentHp'),
                           maximum=payload.get('MaxHp', 0), identified_npc=payload.get('IsNpc', False))
    if kind == 'CastEvent':
        return Observation(at=at, kind='cast', actor=actor, value=payload.get('SkillCode'))
    if kind == 'BattleStateEvent':
        active = payload.get('InCombat')
        if type(active) is bool:
            return Observation(at=at, kind='engaged' if active else 'reset', actor=actor)
        return None
    if kind == 'BossTimeLimitEvent':
        start, end = payload.get('TimeMs'), payload.get('EndMs')
        if type(start) is int and type(end) is int and 0 < end - start <= 3_600_000:
            return Observation(at=at, kind='deadline', actor=actor, value=end - start)
        return None
    if payload.get('AlreadyDead') is not True:
        return Observation(at=at, kind='death', actor=actor)
    return None
