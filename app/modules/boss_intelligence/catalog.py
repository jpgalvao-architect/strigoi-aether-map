# SPDX-License-Identifier: GPL-3.0-only
"""Versioned, data-only encounter catalog. Guide notes never drive alerts."""
from itertools import chain
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ID = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_-]{0,63}$')]
Label = Annotated[str, StringConstraints(min_length=1, max_length=160, pattern=r'^[^<>\x00-\x1f]+$')]
Code = Annotated[int, Field(gt=0, le=0xFFFFFFFF)]
Delay = Annotated[int, Field(ge=0, le=3_600_000)]
Percent = Annotated[float, Field(gt=0, lt=100, allow_inf_nan=False)]
Severity = Literal['info', 'warning', 'critical']
Validation = Literal['unverified', 'documented', 'observed', 'validated']


class Schema(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)


class Text(Schema):
    pt_BR: Label
    en_US: Label
    es_419: Label = Field(alias='es-419')

    def for_language(self, code):
        return self.es_419 if code == 'es-419' else getattr(self, code, self.pt_BR)


class Phase(Schema):
    id: ID
    name: Text
    below: Percent | None = None


class Hp(Schema):
    kind: Literal['hp_threshold']
    below: Percent


class Timer(Schema):
    kind: Literal['after_engage', 'after_mechanic']
    delay_ms: Delay
    mechanic: ID | None = None

    @model_validator(mode='after')
    def anchor(self):
        if (self.kind == 'after_mechanic') != (self.mechanic is not None):
            raise ValueError('A mechanic anchor is required only for after_mechanic')
        return self


class Skill(Schema):
    kind: Literal['skill']
    code: Code


class PhaseChange(Schema):
    kind: Literal['phase']
    phase: ID


class SignalCondition(Schema):
    kind: Literal['event']
    event: Literal['engaged', 'shield', 'invulnerable', 'vulnerable', 'enraged']


Condition = Hp | Timer | Skill | PhaseChange | SignalCondition


class Mechanic(Schema):
    id: ID
    name: Text
    instructions: Text | None = None
    role: Literal['all', 'tank', 'healer', 'damage'] = 'all'
    severity: Severity = 'warning'
    validation: Validation = 'unverified'
    evidence: tuple[Label, ...] = Field(default=(), max_length=8)
    conditions: tuple[Condition, ...] = Field(default=(), max_length=4)
    confirm_skills: tuple[Code, ...] = Field(default=(), max_length=16)
    phase: ID | None = None
    repeatable: bool = False
    lead_ms: Annotated[int, Field(ge=0, le=60_000)] = 5000
    active_ms: Annotated[int, Field(ge=250, le=60_000)] = 2500

    @model_validator(mode='after')
    def check_evidence(self):
        if self.validation in ('observed', 'validated') and not self.evidence:
            raise ValueError('Observed or validated mechanics require evidence')
        return self

    def confirmation_codes(self):
        if self.confirm_skills:
            return self.confirm_skills
        if len(self.conditions) == 1 and isinstance(self.conditions[0], Skill):
            return (self.conditions[0].code,)
        return ()


class Encounter(Schema):
    id: ID
    name: Text
    instance: Label
    difficulty: Label | None = None
    game_versions: tuple[Label, ...] = Field(default=(), max_length=8)
    validation: Validation
    evidence: tuple[Label, ...] = Field(default=(), max_length=12)
    npc_codes: tuple[Code, ...] = Field(default=(), max_length=24)
    map_ids: tuple[Code, ...] = Field(default=(), max_length=24)
    level: Annotated[int, Field(ge=1, le=200)] | None = None
    phases: tuple[Phase, ...] = Field(default=(), max_length=12)
    mechanics: tuple[Mechanic, ...] = Field(default=(), max_length=48)

    @model_validator(mode='after')
    def references(self):
        phases = {phase.id for phase in self.phases}
        mechanics = {mechanic.id for mechanic in self.mechanics}
        if len(phases) != len(self.phases) or len(mechanics) != len(self.mechanics):
            raise ValueError('Duplicate phase or mechanic id')
        if self.npc_codes and (self.validation not in ('observed', 'validated') or not self.evidence):
            raise ValueError('An automatic NPC binding requires observed evidence')
        thresholds = [phase.below for phase in self.phases[1:]]
        if self.phases and (self.phases[0].below is not None or None in thresholds
                            or any(a <= b for a, b in zip(thresholds, thresholds[1:]))):
            raise ValueError('Phase thresholds must descend after the initial phase')
        for mechanic in self.mechanics:
            if mechanic.phase is not None and mechanic.phase not in phases:
                raise ValueError('Unknown mechanic phase')
            for condition in mechanic.conditions:
                if isinstance(condition, PhaseChange) and condition.phase not in phases:
                    raise ValueError('Unknown phase condition')
                if isinstance(condition, Timer) and condition.mechanic is not None:
                    if condition.mechanic not in mechanics - {mechanic.id}:
                        raise ValueError('Invalid mechanic timer anchor')
        return self


class Catalog(Schema):
    schema_version: Literal[1]
    version: Label
    encounters: tuple[Encounter, ...] = Field(max_length=128)

    @model_validator(mode='after')
    def unique(self):
        if len({entry.id for entry in self.encounters}) != len(self.encounters):
            raise ValueError('Duplicate encounter id')
        return self

    def match(self, npc_code, map_id):
        matches = [entry for entry in self.encounters if npc_code in entry.npc_codes
                   and (not entry.map_ids or map_id in entry.map_ids)]
        return matches[0] if len(matches) == 1 else None

    def entry(self, encounter_id):
        return next((entry for entry in self.encounters if entry.id == encounter_id), None)

    def merged(self, custom):
        overrides = {entry.id for entry in custom.encounters}
        return Catalog(schema_version=1, version=custom.version, encounters=tuple(chain(
            (entry for entry in self.encounters if entry.id not in overrides), custom.encounters)))


def read_catalog(path: Path):
    with path.open('rb') as source:
        content = source.read(256 * 1024 + 1)
    if len(content) > 256 * 1024:
        raise ValueError('Catalog exceeds 256 KiB')
    return Catalog.model_validate_json(content)
