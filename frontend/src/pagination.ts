import { computed, ref, watch, type Ref } from 'vue'

export function usePagination<T>(items: Readonly<Ref<T[]>>, size: number) {
  const page = ref(1)
  const pages = computed(() => Math.max(1, Math.ceil(items.value.length / size)))
  const visible = computed(() => items.value.slice((page.value - 1) * size, page.value * size))
  watch(pages, count => { page.value = Math.min(page.value, count) }, { flush: 'sync' })
  return { page, pages, visible }
}
