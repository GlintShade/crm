<template>
  <div
    v-if="showGroupedRows"
    ref="grupyEl"
    class="mx-3 mt-2 h-full overflow-y-auto sm:mx-5"
  >
    <div v-if="wirtualne" :style="grupy.odstepy">
      <div
        v-for="{ v, e } in grupy.widoczne"
        :key="e.key"
        :ref="grupy.mierz"
        :data-index="v.index"
        :class="e.klasa"
      >
        <GrupaNaglowek
          v-if="e.typ === 'naglowek'"
          :group="e.grupa"
          :doctype="doctype"
        />
        <ListRow
          v-else-if="e.typ === 'wiersz'"
          v-slot="{ idx, column, item }"
          :row="e.row"
          :class="rowClass(e.row)"
        >
          <slot v-bind="{ idx, column, item, row: e.row }" />
        </ListRow>
        <div
          v-else-if="e.typ === 'ladowanie'"
          class="px-2 py-3 text-base text-ink-gray-5"
        >
          {{ __('Ładowanie...') }}
        </div>
        <div
          v-else-if="e.typ === 'wiecej'"
          class="flex items-center gap-2 border-t px-2 pt-2 text-base"
        >
          <Button
            variant="ghost"
            :label="__('Pokaż kolejne')"
            :loading="e.grupa.loading"
            @click="e.grupa.onMore()"
          />
          <span class="text-ink-gray-5">
            {{ __('pokazano {0} z {1}', [e.grupa.loaded, e.grupa.count]) }}
          </span>
        </div>
      </div>
    </div>
    <template v-else>
      <div v-for="group in reactivieRows" :key="group.group">
        <GrupaNaglowek :group="group" :doctype="doctype" />
        <ListGroupRows :group="group">
          <ListRow
            v-for="row in group.rows"
            :key="row.name"
            v-slot="{ idx, column, item }"
            :row="row"
            :class="rowClass(row)"
          >
            <slot v-bind="{ idx, column, item, row }" />
          </ListRow>
          <div
            v-if="group.loading && !group.rows.length"
            class="px-2 py-3 text-base text-ink-gray-5"
          >
            {{ __('Ładowanie...') }}
          </div>
          <div
            v-if="group.hasMore"
            class="flex items-center gap-2 border-t px-2 pt-2 text-base"
          >
            <Button
              variant="ghost"
              :label="__('Pokaż kolejne')"
              :loading="group.loading"
              @click="group.onMore()"
            />
            <span class="text-ink-gray-5">
              {{ __('pokazano {0} z {1}', [group.loaded, group.count]) }}
            </span>
          </div>
        </ListGroupRows>
      </div>
    </template>
  </div>
  <ListRows
    v-else
    ref="scrollContainer"
    class="mx-3 sm:mx-5"
    @scroll="handleScroll"
  >
    <div v-if="wirtualne" :style="plaska.odstepy">
      <div
        v-for="{ v, e } in plaska.widoczne"
        :key="e.key"
        :ref="plaska.mierz"
        :data-index="v.index"
      >
        <ListRow
          v-slot="{ idx, column, item }"
          :row="e.row"
          :class="rowClass(e.row)"
        >
          <slot v-bind="{ idx, column, item, row: e.row }" />
        </ListRow>
      </div>
    </div>
    <template v-else>
      <ListRow
        v-for="row in reactivieRows"
        :key="row.name"
        v-slot="{ idx, column, item }"
        :row="row"
        :class="rowClass(row)"
      >
        <slot v-bind="{ idx, column, item, row }" />
      </ListRow>
    </template>
  </ListRows>
</template>

<script setup>
import { useStorage } from '@vueuse/core'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { Button, ListRows, ListRow, ListGroupRows } from 'frappe-ui'
import GrupaNaglowek from '@/components/ListViews/GrupaNaglowek.vue'
import { elementyListy, WYSOKOSCI } from '@/utils/listaWirtualna'
import {
  ref,
  computed,
  reactive,
  watch,
  onBeforeUnmount,
  onMounted,
} from 'vue'

const props = defineProps({
  rows: { type: Array, required: true },
  doctype: { type: String, default: 'CRM Lead' },
  // Opcjonalna klasa CSS wiersza (np. podswietlenie zadan po terminie na
  // liscie Zadan, ops#357). Domyslnie brak: pozostale listy sie nie zmieniaja.
  rowClass: { type: Function, default: () => '' },
  // ops#433: rysuj tylko widoczne wiersze (plus zapas). Stala na czas zycia
  // komponentu; bez niej lista ma dokladnie stary znacznik (Szanse, Zadania...).
  wirtualne: { type: Boolean, default: false },
})

const reactivieRows = ref(props.rows)

watch(
  () => props.rows,
  (val) => (reactivieRows.value = val),
)

let showGroupedRows = computed(() => {
  return props.rows.every(
    (row) => row.group && row.rows && Array.isArray(row.rows),
  )
})

const scrollPosition = useStorage(`scrollPosition${props.doctype}`, 0)
const scrollContainer = ref(null)
const grupyEl = ref(null)

// ops#433: jedna lista elementow dla aktywnego trybu, osobny wirtualizator na
// kazdy kontener przewijania (plaski i grup), zeby nie przenosic pozycji miedzy nimi.
const elementy = computed(() =>
  props.wirtualne
    ? elementyListy(reactivieRows.value, showGroupedRows.value)
    : [],
)

function wirtualizator(aktywny, element, poczatek) {
  const v = useVirtualizer(
    computed(() => ({
      count: aktywny() ? elementy.value.length : 0,
      getScrollElement: element,
      estimateSize: (i) =>
        WYSOKOSCI[elementy.value[i]?.typ] ?? WYSOKOSCI.wiersz,
      getItemKey: (i) => elementy.value[i]?.key ?? i,
      // Pierwszy zakres od razu na zapamietanej pozycji, bez mrugniecia od gory.
      initialOffset: poczatek,
      overscan: 8,
    })),
  )
  const widoczne = computed(() =>
    v.value
      .getVirtualItems()
      .map((wv) => ({ v: wv, e: elementy.value[wv.index] }))
      .filter((x) => x.e),
  )
  // Wiersze zostaja w zwyklym przeplywie (szerokosc w-max i siatka jak naglowek),
  // a niewidoczne zastepuje odstep u gory i u dolu.
  const odstepy = computed(() => {
    const w = widoczne.value
    const gora = w.length ? w[0].v.start : 0
    const dol = v.value.getTotalSize() - (w.length ? w[w.length - 1].v.end : 0)
    return { paddingTop: `${gora}px`, paddingBottom: `${Math.max(dol, 0)}px` }
  })
  const mierz = (el) => el && v.value.measureElement(el)
  return reactive({ widoczne, odstepy, mierz })
}

const plaska = props.wirtualne
  ? wirtualizator(
      () => !showGroupedRows.value,
      () => scrollContainer.value?.$el ?? null,
      scrollPosition.value,
    )
  : null
const grupy = props.wirtualne
  ? wirtualizator(
      () => showGroupedRows.value,
      () => grupyEl.value,
      0,
    )
  : null

const handleScroll = () => {
  if (scrollContainer.value) {
    scrollPosition.value = scrollContainer.value.$el.scrollTop
  }
}

onBeforeUnmount(() => {
  if (scrollContainer.value) {
    scrollContainer.value.$el.removeEventListener('scroll', handleScroll)
  }
})

onMounted(() => {
  if (scrollContainer.value) {
    scrollContainer.value.$el.addEventListener('scroll', handleScroll)
    scrollContainer.value.$el.scrollTop = scrollPosition.value
  }
})
</script>
