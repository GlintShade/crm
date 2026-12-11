<template>
  <div
    v-if="showGroupedRows"
    ref="grupyEl"
    class="mx-3 h-full overflow-y-auto sm:mx-5"
    :class="{ 'mt-2': !$slots.naglowek }"
  >
    <div v-if="wirtualne" :style="szkielet" :class="{ 'w-max min-w-full': $slots.naglowek }">
      <slot name="naglowek" />
      <div class="szkielet szkielet-gora" :style="grupy.odstepy.gora" />
      <div
        v-for="{ v, e, r } in grupy.widoczne"
        :key="e.key"
        :ref="grupy.mierz"
        :data-index="v.index"
        :class="[e.klasa, e.typ === 'wiersz' && !r ? 'szkielet' : '', e.typ === 'naglowek' ? 'grupa-naglowek' : '']"
        :style="e.typ === 'wiersz' && !r ? ZASTEPCZY : null"
      >
        <GrupaNaglowek
          v-if="e.typ === 'naglowek'"
          :group="e.grupa"
          :doctype="doctype"
        />
        <WierszListy
          v-else-if="e.typ === 'wiersz' && r"
          :row="r"
          :klasa="rowClass(r)"
          :sloty="sloty"
        />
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
      <div class="szkielet" :style="grupy.odstepy.dol" />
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
    <div v-if="wirtualne" :style="szkielet" :class="{ 'w-max min-w-full': $slots.naglowek }">
      <slot name="naglowek" />
      <div class="szkielet szkielet-gora" :style="plaska.odstepy.gora" />
      <div
        v-for="{ v, e, r } in plaska.widoczne"
        :key="e.key"
        :ref="plaska.mierz"
        :data-index="v.index"
        :class="r ? null : 'szkielet'"
        :style="r ? null : ZASTEPCZY"
      >
        <WierszListy
          v-if="r"
          :row="r"
          :klasa="rowClass(r)"
          :sloty="sloty"
        />
      </div>
      <div class="szkielet" :style="plaska.odstepy.dol" />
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
import {
  elementyListy,
  WYSOKOSCI,
  ilePorcja,
  doDorysowania,
  oddajSterowanie,
  tloSzkieletu,
} from '@/utils/listaWirtualna'
import {
  ref,
  computed,
  inject,
  reactive,
  watch,
  onBeforeUnmount,
  onMounted,
  h,
  nextTick,
  renderSlot,
  shallowRef,
  useSlots,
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
// ops#463: slot `naglowek` (tylko lista leadow) rysuje naglowek wewnatrz kontenera
// przewijania, w jednym bloku w-max z wierszami. Wtedy ten kontener przewija w obu
// osiach i komorki moga byc position: sticky (zamrozenie kolumn w LeadsListView).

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

// ops#436: wiersz wirtualnej listy jako osobny komponent. Przerysowuje sie tylko
// przy zmianie wlasnych propsow, wiec dorysowanie porcji albo przewiniecie nie
// przerysowuje juz narysowanych wierszy (zwykly slot w v-for robil to zawsze).
// Slot listy (LeadsListView) jest stabilny, jego zaleznosci sledzi reaktywnosc.
const sloty = useSlots()
const WierszListy = {
  props: { row: Object, klasa: String, sloty: Object },
  setup: (p) => () =>
    h(ListRow, { row: p.row, class: p.klasa }, {
      default: (s) => [renderSlot(p.sloty, 'default', { ...s, row: p.row })],
    }),
}
const ZASTEPCZY = { height: `${WYSOKOSCI.wiersz}px` }

// Szkielet wierszy w pustych miejscach (odstepy i ZASTEPCZY): samo tlo CSS z
// kolumn listy, liczone tylko przy zmianie kolumn; przewijanie maluje je bez Vue.
const list = inject('list', null)
const tloKolumn = computed(() =>
  props.wirtualne && list
    ? tloSzkieletu(list.value.columns, list.value.options.selectable)
    : '',
)
const szkielet = computed(() => ({ '--szkielet-tlo': tloKolumn.value }))

// ops#436: nowe dane listy rysuja sie porcjami (budzet ok. 30 ms), miedzy
// porcjami przegladarka obsluguje klikniecia. `przyjete` (klucz -> wiersz) to
// wiersze, ktore wolno juz narysowac; null = zwykly tryb (przewijanie bez porcji).
// Wiersz jeszcze nie przyjety pokazuje poprzednie dane albo pusty odstep.
const przyjete = shallowRef(null)
// wiersze z ostatniego rysowania (klucz -> dane); od nich startuje wypelnianie
let narysowane = new Map()
let wypelnianie = 0

function wierszDo(e) {
  if (e.typ !== 'wiersz') return null
  return przyjete.value ? (przyjete.value.get(e.key) ?? null) : e.row
}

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
  const widoczne = computed(() => {
    const lista = v.value
      .getVirtualItems()
      .map((wv) => ({ v: wv, e: elementy.value[wv.index] }))
      .filter((x) => x.e)
      .map((x) => ({ ...x, r: wierszDo(x.e) }))
    if (aktywny()) {
      narysowane = new Map(lista.filter((x) => x.r).map((x) => [x.e.key, x.r]))
    }
    return lista
  })
  // Wiersze zostaja w zwyklym przeplywie (szerokosc w-max i siatka jak naglowek),
  // a niewidoczne zastepuje odstep (element ze szkieletem) u gory i u dolu.
  const odstepy = computed(() => {
    const w = widoczne.value
    const gora = w.length ? w[0].v.start : 0
    const dol = v.value.getTotalSize() - (w.length ? w[w.length - 1].v.end : 0)
    return {
      gora: { height: `${gora}px` },
      dol: { height: `${Math.max(dol, 0)}px` },
    }
  })
  const mierz = (el) => el && v.value.measureElement(el)
  const przesuniecie = () => v.value.scrollOffset ?? 0
  return reactive({ widoczne, odstepy, mierz, przesuniecie })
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

const aktywnyWirtualizator = () => (showGroupedRows.value ? grupy : plaska)

if (props.wirtualne) {
  // pre: przed renderem nowych danych, zeby nie narysowac ich w calosci naraz.
  // Narysowane wiersze zostaja ze starymi danymi, reszta czeka na porcje.
  watch(
    elementy,
    () => {
      const moj = ++wypelnianie
      przyjete.value = new Map(narysowane)
      dorysuj(moj)
    },
    { immediate: true },
  )
}

async function dorysuj(moj) {
  // zadanie z nowymi danymi (parsowanie, naglowek) konczy sie bez nowych wierszy;
  // pierwsza porcja zaraz po nim, przed innymi zadaniami (scheduler.yield)
  await oddajSterowanie()
  // koszt wiersza mierzony od nowa: przerysowanie jest kilka razy tansze od montazu
  let msNaWiersz = 10
  for (let proby = 0; moj === wypelnianie; ) {
    const w = aktywnyWirtualizator()
    if (!w.widoczne.length && elementy.value.length && proby++ < 20) {
      // wirtualizator nie zna jeszcze rozmiaru okna (pierwsze zamontowanie)
      await oddajSterowanie()
      continue
    }
    const brak = doDorysowania(w.widoczne, w.przesuniecie(), przyjete.value)
    if (!brak.length) {
      przyjete.value = null
      return
    }
    const porcja = brak.slice(0, ilePorcja(msNaWiersz))
    const t0 = performance.now()
    const nowe = new Map(przyjete.value)
    porcja.forEach((e) => nowe.set(e.key, e.row))
    przyjete.value = nowe
    await nextTick()
    msNaWiersz = (performance.now() - t0) / porcja.length
    await oddajSterowanie()
  }
}

const handleScroll = () => {
  if (scrollContainer.value) {
    scrollPosition.value = scrollContainer.value.$el.scrollTop
  }
}

onBeforeUnmount(() => {
  wypelnianie++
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

<style scoped>
/* Szkielet wierszy: tlo z tloSzkieletu (utils/listaWirtualna.js). Bez pulsowania:
   dolny odstep jest prawie zawsze na stronie, wiec animacja chodzilaby bez przerwy. */
.szkielet {
  background: var(--szkielet-tlo);
}
/* gorny odstep: wzor od dolu, zeby wiersze szkieletu stykaly sie z pierwszym narysowanym */
.szkielet-gora {
  background-position-y: bottom;
}
</style>
