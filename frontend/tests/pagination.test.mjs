import assert from 'node:assert/strict'
import test from 'node:test'
import { ref } from 'vue'
import { usePagination } from '../src/pagination.ts'

for (const [list, size, count] of [['projects', 10, 24], ['roles', 6, 50], ['dialogues', 5, 11]]) {
  test('UI-003 — ' + list + ' can reach the last row and stay valid after filtering', () => {
    const items = ref(Array.from({ length: count }, (_, i) => i + 1))
    const { page, pages, visible } = usePagination(items, size)
    assert.deepEqual(visible.value, items.value.slice(0, size))
    page.value = pages.value
    assert.equal(visible.value.at(-1), count)
    assert.ok(visible.value.length <= size)
    items.value = [3, 4]
    assert.equal(page.value, 1)
    assert.deepEqual(visible.value, [3, 4])
    items.value = []
    assert.equal(page.value, 1)
    assert.deepEqual(visible.value, [])
  })
}
