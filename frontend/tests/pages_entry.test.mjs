import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const html = readFileSync(new URL('../../ops/pages/index.html', import.meta.url), 'utf8')
const manualLink = html.match(/<a id="entry" href="([^"]+)"/)[1]
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1]
const product = 'https://123.56.205.2/'

test('REL-006 — manual navigation points directly to the HTTPS product', () => {
  assert.equal(manualLink, product)
})

test('REL-007 — replace preserves only supported project and run fragments on the fixed origin', () => {
  for (const [hash, kept] of [
    ['', ''], ['#/projects/p_1', '#/projects/p_1'],
    ['#/projects/p_1/runs/r-2', '#/projects/p_1/runs/r-2'],
    ['#//another.example', ''], ['#https://another.example', ''],
    ['#/projects/p?next=https://another.example', ''],
  ]) {
    const anchor = { href: manualLink }
    let replaced
    vm.runInNewContext(script, {
      URL, document: { getElementById: () => anchor },
      location: { hash, replace: url => { replaced = url } },
    })
    assert.equal(replaced, product + kept)
    assert.equal(anchor.href, replaced)
  }
})
