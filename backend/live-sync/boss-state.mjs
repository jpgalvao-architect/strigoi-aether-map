// SPDX-License-Identifier: GPL-3.0-only
export const BOSS_TTL = 8000;
export const BOSS_PUBLISH_MS = 1500;
export const MAX_BOSS_BYTES = 2048;

const states = ['detected', 'engaged', 'invulnerable', 'enraged', 'defeated', 'reset', 'wipe'];
const id = value => typeof value === 'string' && /^[a-z][a-z0-9_-]{0,63}$/.test(value);
const number = (value, min, max) => Number.isSafeInteger(value) && value >= min && value <= max;
const optional = (value, validate) => value === null || validate(value);
const object = (value, keys) => value !== null && typeof value === 'object' && !Array.isArray(value)
  && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));

function cue(value, options, min, max) {
  return optional(value, data => object(data, ['id', 'confidence', 'in_ms']) && id(data.id)
    && options.includes(data.confidence) && number(data.in_ms, min, max));
}

export function validBoss(value) {
  if (!object(value, ['schema', 'state']) || value.schema !== 1) return false;
  return optional(value.state, state => object(state, [
    'attempt', 'npc', 'boss', 'phase', 'status', 'hp', 'maximum', 'shield', 'current',
    'next', 'elapsed_ms', 'deadline_ms', 'partial',
  ]) && number(state.attempt, 1, 0xffffffff) && number(state.npc, 1, 0xffffffff)
    && optional(state.boss, id) && optional(state.phase, id) && states.includes(state.status)
    && optional(state.hp, n => number(n, 0, 10_000_000_000))
    && optional(state.maximum, n => number(n, 1, 10_000_000_000))
    && (state.hp === null || state.maximum === null || state.hp <= state.maximum)
    && optional(state.shield, n => number(n, 0, 10_000_000_000))
    && cue(state.current, ['confirmed'], -60_000, 0)
    && cue(state.next, ['predicted', 'estimated'], -1000, 120_000)
    && optional(state.elapsed_ms, n => number(n, 0, 14_400_000))
    && optional(state.deadline_ms, n => number(n, 0, 3_600_000))
    && typeof state.partial === 'boolean');
}

export function bossNotice(state, published, now = Date.now()) {
  const age = Math.max(0, now - published);
  return { type: 'boss', schema: 1, version: published,
    age_ms: Math.min(BOSS_TTL, age), sent_ms: now,
    state: age >= BOSS_TTL ? null : state };
}
