import assert from 'node:assert/strict'
import test from 'node:test'
import { fromFragment, home, shareFragment, validTarget } from '../src/routeTarget.ts'
import { authorizationMessage } from '../src/authorizationMessage.ts'

test('UI-006 / REL-007 — share links round-trip only project and run identifiers', () => {
  for (const [projectId, runId, stage] of [['p_1', '', 'evidence'], ['p_1', 'r-2', 'run']]) {
    const target = { projectId, runId, stage }
    const hash = shareFragment(projectId, runId)
    assert.equal(hash, runId ? '#/projects/p_1/runs/r-2' : '#/projects/p_1')
    assert.deepEqual(fromFragment(hash), target)
    assert.ok(validTarget(target))
  }
  for (const malformed of ['', '#/', '#//another.invalid', '#/projects/', '#/projects/p/runs/',
    '#/projects/p%2F1', '#/projects/p?next=other', '#/projects/p/runs/r#extra']) {
    assert.equal(fromFragment(malformed), null)
  }
})
test('UI-005 — restored navigation entries need valid identifiers and a supported stage', () => {
  assert.ok(validTarget(home))
  for (const value of [null, {}, { ...home, runId: 'outside' }, { ...home, stage: 'run' },
    { ...home, projectId: 'p/two' }, { ...home, projectId: 'p', runId: 'r?x' },
    { ...home, projectId: 'p', stage: 'arbitrary' }]) assert.equal(validTarget(value), false)
})
test('ACC-012 — only the current window and origin can complete the current authorization', () => {
  const popup = {}, origin = 'https://api.example', state = 'current', code = 'A'.repeat(43)
  const data = { type: 'echosim:authorized', code, state }
  const event = { origin, source: popup, data }
  const read = value => authorizationMessage(value, popup, origin, state)
  assert.deepEqual(read(event), { type: 'authorized', code })
  for (const changed of [
    { ...event, source: {} }, { ...event, origin: origin + '.other' },
    { ...event, data: { ...data, state: 'previous' } },
    { ...event, data: { ...data, code: '' } }, { ...event, data: { type: 'unknown', state } },
    { ...event, data: null },
  ]) assert.equal(read(changed), null)
  assert.deepEqual(read({ ...event, data: { type: 'echosim:ready' } }), { type: 'ready' })
  assert.deepEqual(read({ ...event, data: { type: 'echosim:cancel', state } }), { type: 'cancel' })
})
