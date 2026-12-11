<template>
  <ListView
    :class="[$attrs.class, 'lista-leadow', klasyZamrozenia]"
    :style="zmienneZamrozenia"
    :columns="columns"
    :rows="rows"
    :options="listOptions"
    row-key="name"
    @update:selections="(selections) => emit('selectionsChanged', selections)"
  >
    <ListRows
      :rows="rows"
      doctype="CRM Lead"
      :rowClass="klasaWierszaLeada"
      wirtualne
    >
      <template #naglowek>
        <div ref="naglowekEl" class="naglowek-leadow sticky top-0 z-[3] bg-surface-base pb-2">
          <ListHeader
            class="!mb-0"
            @columnWidthUpdated="emit('columnWidthUpdated')"
          >
            <ListHeaderItem
              v-for="column in columns"
              :key="column.key"
              :item="naglowekWyrownany(column)"
              @columnWidthUpdated="onColumnWidthUpdated"
            >
              <Button
                v-if="column.key == '_liked_by'"
                variant="ghosted"
                class="!h-4"
                :class="isLikeFilterApplied ? 'fill-red-500' : 'fill-white'"
                @click="() => emit('applyLikeFilter')"
              >
                <HeartIcon class="h-4 w-4" />
              </Button>
              <div
                v-else-if="column.label === 'Komentarze'"
                class="flex items-center text-ink-gray-5"
                :title="__('Notatki')"
              >
                <CommentIcon class="h-4 w-4" />
              </div>
              <div
                v-else-if="column.key === 'custom_czas_do_kontaktu'"
                class="flex items-center text-ink-gray-5"
                :title="__('Czas do pierwszego kontaktu')"
              >
                <FeatherIcon name="clock" class="h-4 w-4" />
              </div>
              <div
                v-else-if="column.key === 'custom_proby_kontaktu'"
                class="flex items-center text-ink-gray-5"
                :title="__('Próby kontaktu')"
              >
                <FeatherIcon name="phone-outgoing" class="h-4 w-4" />
              </div>
            </ListHeaderItem>
          </ListHeader>
        </div>
      </template>
      <template #default="{ column, item, row }">
        <ListRowItem :item="item" :align="column.align" class="overflow-hidden">
          <template #prefix>
            <div
              v-if="column.key === '_assign'"
              class="flex items-center truncate"
            >
              <MultipleAvatar :avatars="item" size="sm" />
            </div>
            <!-- VOLTEO (issue #99): "status" jest teraz zawsze edytowana
                 inline (patrz galaz KOLUMNY_INLINE w #default nizej), wiec ta
                 galaz musi wygrac PRZED starym prefixem-indykatorem ponizej,
                 ktory teraz obsluguje juz tylko kolumny spoza KOLUMNY_INLINE. -->
            <div
              v-else-if="KOLUMNY_INLINE.has(column.key)"
              :class="{ hidden: KOLUMNY_WYSRODKOWANE.has(column.key) }"
            />
            <div v-else-if="column.key === 'status'">
              <IndicatorIcon :class="item.color" />
            </div>
            <div v-else-if="column.key === 'lead_name'">
              <Avatar
                v-if="item.label"
                class="flex items-center"
                :image="item.image"
                :label="item.image_label"
                size="sm"
              />
            </div>
            <!-- b83: lead_owner jest w KOLUMNY_INLINE, awatar handlowca
                 rysuje teraz LeadInlineCell.vue (prefix Linku albo widok
                 tylko do odczytu dla D2D), stad brak osobnej galezi tutaj. -->
            <div v-else-if="column.key === 'custom_cc'">
              <Avatar
                v-if="item.full_name"
                class="flex items-center"
                :image="item.user_image"
                :label="item.full_name"
                size="sm"
              />
            </div>
            <div v-else-if="column.key === 'mobile_no' && item">
              <PhoneIcon class="h-4 w-4" />
            </div>
          </template>
          <template #default="{ label }">
            <div v-if="column.label === 'Szczegóły'" class="flex items-center">
              <Button
                variant="outline"
                size="sm"
                class="w-fit"
                @click.stop.prevent="() => goToLead(row)"
              >
                {{ __('Szczegóły') }}
              </Button>
            </div>
            <div
              v-else-if="column.label === 'Komentarze'"
              class="flex cursor-pointer items-center gap-1 text-ink-gray-6"
              @click.stop.prevent="() => openComments(row)"
            >
              <CommentIcon class="h-4 w-4" />
              <span v-if="item">{{ item }}</span>
            </div>
            <LeadInlineCell
              v-else-if="KOLUMNY_INLINE.has(column.key)"
              :row="row"
              :column="column"
              :item="item"
              @saved="(patch) => onInlineSaved(row, patch)"
            />
            <div
              v-else-if="
                [
                  'modified',
                  'creation',
                  'first_response_time',
                  'first_responded_on',
                  'response_by',
                ].includes(column.key)
              "
              class="truncate text-base"
            >
              <Tooltip :text="item.label">
                <div>{{ item.timeAgo }}</div>
              </Tooltip>
            </div>
            <div v-else-if="column.key === '_liked_by'">
              <Button
                v-if="column.key == '_liked_by'"
                variant="ghosted"
                :class="isLiked(item) ? 'fill-red-500' : 'fill-white'"
                @click.stop.prevent="
                  () =>
                    emit('likeDoc', {
                      name: row.name,
                      liked: isLiked(item),
                    })
                "
              >
                <HeartIcon class="h-4 w-4" />
              </Button>
            </div>
            <div
              v-else-if="column.key === 'sla_status'"
              class="truncate text-base"
            >
              <Badge
                v-if="item.value"
                :variant="'subtle'"
                :theme="item.color"
                size="md"
                :label="item.value"
              />
            </div>
            <div
              v-else-if="column.key === 'custom_zasady_dotacji'"
              class="truncate text-base"
            >
              <Badge
                v-if="item.label"
                variant="subtle"
                :theme="item.color"
                size="md"
                :label="item.label"
              />
            </div>
            <div
              v-else-if="
                column.key === 'custom_posiadane_produkty' ||
                column.key === 'custom_produkt_procesu'
              "
              class="flex flex-wrap items-center gap-1 overflow-hidden py-1"
            >
              <Badge
                v-for="token in item"
                :key="token"
                variant="subtle"
                :theme="column.key === 'custom_posiadane_produkty' ? 'blue' : 'orange'"
                size="sm"
                :label="token"
              />
            </div>
            <div
              v-else-if="column.key === 'custom_uwagi_import'"
              class="flex cursor-pointer items-center truncate text-base"
              @click.stop.prevent="() => openUwagi(row)"
            >
              <span v-if="item" class="truncate">{{ pierwszaLiniaUwag(item) }}</span>
            </div>
            <div v-else-if="column.type === 'Check'">
              <FormControl
                type="checkbox"
                :modelValue="item"
                :disabled="true"
                class="text-ink-gray-9"
              />
            </div>
            <RatingInput
              v-else-if="column.type === 'Rating'"
              :value="item"
              class="!opacity-100 flex-nowrap overflow-auto"
              :disabled="true"
              :max="column.options || 5"
            />
            <div v-else-if="column.key === 'mobile_no' && label" class="truncate text-base">
              <TelefonLink :numer="getLabel(label, column)" />
            </div>
            <div v-else-if="label" class="truncate text-base">
              {{ getLabel(label, column) }}
            </div>
          </template>
        </ListRowItem>
      </template>
    </ListRows>
    <ListSelectBanner v-if="canSelectRows">
      <template #actions="{ selections, unselectAll }">
        <Dropdown
          :options="listBulkActionsRef.bulkActions(selections, unselectAll)"
        >
          <Button icon="lucide-more-horizontal" variant="ghost" />
        </Dropdown>
      </template>
    </ListSelectBanner>
  </ListView>
  <ListFooterVolteo
    v-if="pageLengthCount"
    v-model="pageLengthCount"
    v-model:zamroz="zamrozenie"
    pokazZamrozenie
    class="border-t sm:px-5 px-3 py-2"
    :options="{
      rowCount: options.rowCount,
      totalCount: options.totalCount,
      grupy: options.grupy,
    }"
    @loadMore="emit('loadMore')"
  />
  <ListBulkActions
    v-if="canSelectRows"
    ref="listBulkActionsRef"
    v-model="list"
    doctype="CRM Lead"
    :options="{
      hideAssign: true,
    }"
  />
  <KomentarzeLeadaModal
    v-model="showComments"
    :docname="commentsDocname"
    doctype="CRM Lead"
    @commentAdded="onCommentAdded"
  />
  <Dialog v-model:open="uwagiPopup.open" :options="{ title: __('Uwagi'), size: 'lg' }">
    <template #body-content>
      <p class="mb-3 truncate text-p-base text-ink-gray-5">
        {{ uwagiPopup.lead }}
      </p>
      <div class="flex flex-col gap-2">
        <p
          v-for="(linia, idx) in uwagiPopupLinie"
          :key="idx"
          class="whitespace-pre-line text-base text-ink-gray-8"
        >
          {{ linia }}
        </p>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import HeartIcon from '@/components/Icons/HeartIcon.vue'
import IndicatorIcon from '@/components/Icons/IndicatorIcon.vue'
import CommentIcon from '@/components/Icons/CommentIcon.vue'
import KomentarzeLeadaModal from '@/components/Modals/KomentarzeLeadaModal.vue'
import LeadInlineCell from '@/components/ListViews/LeadInlineCell.vue'
import PhoneIcon from '@/components/Icons/PhoneIcon.vue'
import TelefonLink from '@/components/TelefonLink.vue'
import RatingInput from '@/components/Controls/RatingInput.vue'
import MultipleAvatar from '@/components/MultipleAvatar.vue'
import ListBulkActions from '@/components/ListBulkActions.vue'
import ListRows from '@/components/ListViews/ListRows.vue'
import ListFooterVolteo from '@/components/ListFooterVolteo.vue'
import {
  KOLUMNY_INLINE,
  nowaListaZPodmienionymPolem,
  ograniczSzerokoscKolumny,
} from '@/utils/leadyInline'
import { formatujGgMm } from '@/utils/czasKontaktu'
import { isTranslatable, formatDuration } from '@/utils'
import {
  Avatar,
  Dialog,
  FeatherIcon,
  ListView,
  ListHeader,
  ListHeaderItem,
  ListSelectBanner,
  ListRowItem,
  Dropdown,
  Tooltip,
} from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import { usersStore } from '@/stores/users'
import { ref, computed, watch, nextTick } from 'vue'
import { useStorage, useResizeObserver } from '@vueuse/core'
import { isMobileView } from '@/composables/settings'
import {
  przesunieciaKolumn,
  zmiennePrzesuniec,
  ileZamrozic,
} from '@/utils/zamrozKolumny'
import { klasaWierszaLeada } from '@/utils/kategorieHandlowcow'

// Kolumny CC z ikona w naglowku i kontrolka wypelniajaca komorke: naglowek
// jest wysrodkowany, a komorka zajmuje cala szerokosc (bez odstepu prefiksu).
const KOLUMNY_WYSRODKOWANE = new Set([
  'custom_czas_do_kontaktu',
  'custom_proby_kontaktu',
])
function naglowekWyrownany(column) {
  return KOLUMNY_WYSRODKOWANE.has(column.key)
    ? { ...column, align: 'center' }
    : column
}
import { useRoute, useRouter } from 'vue-router'

const props = defineProps({
  rows: { type: Array, required: true },
  columns: { type: Array, required: true },
  options: {
    type: Object,
    default: () => ({
      selectable: true,
      showTooltip: true,
      resizeColumn: false,
      totalCount: 0,
      rowCount: 0,
    }),
  },
})
const emit = defineEmits([
  'loadMore',
  'updatePageCount',
  'columnWidthUpdated',
  'applyFilter',
  'applyLikeFilter',
  'likeDoc',
  'selectionsChanged',
  'inlineSaved',
])

const route = useRoute()
const router = useRouter()

const pageLengthCount = defineModel({ type: Number })
const list = defineModel('list', { type: Object })

// Reczna zmiana szerokosci kolumny przeciagnieciem krawedzi naglowka
// (prosba wlasciciela 2026-10-31, jak na liscie Umow: runda 4 klik-testu,
// 2026 09 29, patrz DealsListView.vue). frappe-ui's ListHeaderItem emituje
// {key, width, save}; stary wzorzec `emit('columnWidthUpdated', column)`
// gubil ten payload, wiec nic sie nie zmienialo. Kolumne szukamy PO KLUCZU w
// `list.value.data.columns` (prawdziwa reaktywna tablica zasobu, nie w
// propie `columns` ani w kopii z naglowekWyrownany) i mutujemy `.width`;
// payload podajemy dalej niezmieniony, a Leads.vue zapisuje widok dopiero
// przy `save`.
function onColumnWidthUpdated(payload) {
  // Minimum per kolumna (patrz ograniczSzerokoscKolumny): przycinamy zarowno
  // szerokosc kolumny, jak i payload, zeby zapisana szerokosc byla ta sama.
  let wyslij = payload
  if (payload?.width) {
    const px = parseFloat(payload.width)
    if (Number.isFinite(px)) {
      wyslij = {
        ...payload,
        width: `${ograniczSzerokoscKolumny(payload.key, px)}px`,
      }
    }
  }
  const col = list.value?.data?.columns?.find((c) => c.key === wyslij?.key)
  if (col && wyslij?.width) {
    col.width = wyslij.width
  }
  emit('columnWidthUpdated', wyslij)
}

function getLabel(label, column) {
  if (column.key === 'custom_czas_do_kontaktu') return formatujGgMm(label)
  if (column.type === 'Duration') return formatDuration(label)
  if (column.options && isTranslatable(column.options)) return __(label)
  return label
}

// VOLTEO (zgloszenie wlasciciela 2026-09-10): lista leadow nie ma juz
// nawigacji ani filtrowania po kliknieciu w wiersz/komorke. ListView nie
// dostaje juz "getRowRoute" w opcjach (patrz szablon), wiec caly wiersz
// przestal byc linkiem, a klikniecie w dowolna komorke poza dozwolonymi
// wyjatkami (checkbox, "Szczegoly", "Komentarze", pola edytowane
// inline) nic juz nie robi. Jedyne miejsce, ktore nadal otwiera leada, to
// przycisk "Szczegoly" (patrz goToLead nizej), wiec ta funkcja zostaje
// jedynym zrodlem trasy leada.
function leadRoute(row) {
  return {
    name: 'Lead',
    params: { leadId: row.name },
    query: { view: route.query.view, viewType: route.params.viewType },
  }
}

function goToLead(row) {
  router.push(leadRoute(row))
}

// VOLTEO (ops#94): pseudo-kolumna "Komentarze" -- jedna zamontowana
// instancja modala na cala liste (nie jedna na wiersz), docname przelaczany
// przy kolejnym kliknieciu. Klik ma `@click.stop.prevent` (patrz szablon),
// wiec nie nawiguje do leada, w przeciwienstwie do reszty wiersza.
const showComments = ref(false)
const commentsDocname = ref('')

function openComments(row) {
  commentsDocname.value = row.name
  showComments.value = true
}

// Po dodaniu komentarza przeladowuje cala liste (ten sam mechanizm co
// `ListBulkActions` uzywa po akcjach masowych) -- `_comment_count` jest
// liczony po stronie backendu (patrz `crm/api/doc.py`, komentarz
// "VOLTEO (ops#94)" przy `get_data`), wiec przeladowanie jest jedynym
// pewnym sposobem, zeby licznik w wierszu odzwierciedlal realny stan.
function onCommentAdded() {
  list.value?.reload?.()
}

// VOLTEO (issue #152): kolumna "Uwagi" (custom_uwagi_import) pokazuje w
// wierszu tylko pierwsza linie (przed pierwszym " | ", tak samo sklejane
// jak w crm.volteo_leady_import._linia_uwag), klik otwiera popup z pelna
// trescia -- jeden Dialog na cala liste (ten sam wzorzec co showComments/
// commentsDocname powyzej), bez wywolania API: tresc jest juz w wierszu.
const uwagiPopup = ref({ open: false, tekst: '', lead: '' })

function pierwszaLiniaUwag(tekst) {
  return tekst?.split(' | ')[0]?.trim() || ''
}

function openUwagi(row) {
  uwagiPopup.value = {
    open: true,
    tekst: row.custom_uwagi_import || '',
    lead: row.lead_name?.label || row.name,
  }
}

const uwagiPopupLinie = computed(() =>
  uwagiPopup.value.tekst
    .split(' | ')
    .map((linia) => linia.trim())
    .filter(Boolean),
)

// VOLTEO (issue #99): LeadInlineCell.vue zapisuje przez set_value samo i
// emituje tylko surowa pare {fieldname, value} po udanym zapisie. Podmiana
// idzie na SUROWYCH danych listy (list.data.data), nie na juz sparsowanych
// `rows` -- Leads.vue::rows to computed zalezny od list.data.data, wiec po
// tej podmianie parseRows sam przeliczy kolor statusu / etykiete daty, bez
// duplikowania tej logiki tutaj. Podmiana jest niemutowalna: nowa tablica z
// jednym nowym obiektem wiersza (patrz nowaListaZPodmienionymPolem).
function onInlineSaved(row, { fieldname, value }) {
  // ops#413: przy grupowaniu wiersz zyje w danych grupy, nie w list.data.data
  emit('inlineSaved', row.name)
  if (!list.value?.data?.data) return
  list.value.data.data = nowaListaZPodmienionymPolem(
    list.value.data.data,
    row.name,
    fieldname,
    value,
  )
}

// Bulk actions (selection checkboxes + the select banner): od 2026-09-10
// backoffice (rola Volteo Backend) nie miał akcji masowych na liście leadów
// (jak handlowiec); od 2026-11-25 (ops#426) ma checkboxy, ale jego menu
// zbiorcze zawiera TYLKO "Przypisz do CC" (egzekwuje to ListBulkActions.vue).
// Handlowiec (Volteo D2D Sales) nadal bez checkboxów; admini i CC bez zmian.
const { isVolteoAdmin, isCallCenter, isBackend } = usersStore()
const canSelectRows = computed(
  () => isVolteoAdmin() || isCallCenter() || isBackend(),
)

const isLikeFilterApplied = computed(() => {
  return list.value.params?.filters?._liked_by ? true : false
})

const { user } = sessionStore()

function isLiked(item) {
  if (item) {
    let likedByMe = JSON.parse(item)
    return likedByMe.includes(user)
  }
}

watch(pageLengthCount, (val, old_value) => {
  if (val === old_value) return
  emit('updatePageCount', val)
})

const listBulkActionsRef = ref(null)

defineExpose({
  customListActions: computed(
    () => listBulkActionsRef.value?.customListActions,
  ),
})

function selectionText(n) {
  return n === 1
    ? __('Zaznaczono 1 wiersz')
    : __('Zaznaczono {0} wierszy', [n])
}

// ops#463: zamrozenie pierwszych 3 kolumn (na telefonie 1) i kolumny checkboxa.
// Przelacznik w stopce, stan w przegladarce, domyslnie wlaczony (decyzja Jana).
// Offsety `left` mierzone z siatki naglowka, wiec pasuja do kazdego wiersza,
// takze po zmianie szerokosci albo zestawu kolumn.
const zamrozenie = useStorage('volteo_leady_zamroz_kolumny', true)
const naglowekEl = ref(null)
const przesuniecia = ref([])
const ileKolumn = computed(() =>
  ileZamrozic(isMobileView.value, canSelectRows.value),
)
function zmierzKolumny() {
  const siatka = naglowekEl.value?.querySelector('.grid')
  if (!siatka) return
  const s = getComputedStyle(siatka)
  przesuniecia.value = przesunieciaKolumn(
    s.gridTemplateColumns,
    s.columnGap,
    s.paddingLeft,
    ileKolumn.value,
  )
}
useResizeObserver(naglowekEl, zmierzKolumny)
watch(
  () => [props.columns, ileKolumn.value, zamrozenie.value],
  () => nextTick(zmierzKolumny),
  { deep: true },
)
const klasyZamrozenia = computed(() =>
  zamrozenie.value && przesuniecia.value.length
    ? ['zamrozone', `zamroz-${przesuniecia.value.length}`]
    : [],
)
const zmienneZamrozenia = computed(() => zmiennePrzesuniec(przesuniecia.value))

const listOptions = computed(() => ({
  selectable: canSelectRows.value,
  showTooltip: props.options.showTooltip,
  resizeColumn: props.options.resizeColumn,
  selectionText,
}))
</script>

<style scoped>
/* ops#393: pasek kategorii handlowca (inset, wiec siatka sie nie przesuwa) */
:deep(.kat-priorytet) {
  box-shadow: inset 4px 0 0 #e2ab12;
}
:deep(.kat-standard) {
  box-shadow: inset 4px 0 0 #ffffff, inset 5px 0 0 #3b4252;
}
:deep(.kat-nie-umawiac) {
  box-shadow: inset 4px 0 0 #6f7783;
  opacity: 0.6;
}
/* ops#439: lead "Wymaga uwagi" ma tlo bg-surface-red-2 (klasaWierszaLeada); najechanie i
   zaznaczenie dostaja wlasne reguly jak wiersz zadania po terminie (TasksListView.vue). */
:deep(.lead-wymaga-uwagi:hover) {
  background-color: var(--surface-red-3);
}
:deep(.lead-wymaga-uwagi.bg-surface-gray-2) {
  background-color: var(--surface-gray-2);
}
:deep(.lead-wymaga-uwagi.bg-surface-gray-2:hover) {
  background-color: var(--surface-gray-3);
}
/* ops#463: naglowek jest wewnatrz kontenera przewijania (slot `naglowek` w ListRows),
   wiec lista ma szerokosc ekranu, a w bok przewija sam kontener wierszy. */
:deep(.lista-leadow) {
  width: 100%;
}
.naglowek-leadow :deep(.grid) {
  --zt: var(--surface-gray-2);
}
/* Tlo przypietej komorki = tlo wiersza w danym stanie (te same tokeny co wiersz). */
:deep(.zamrozone [data-index] > *) {
  --zt: var(--surface-base);
}
:deep(.zamrozone [data-index] > :hover) {
  --zt: var(--surface-sidebar);
}
:deep(.zamrozone [data-index] > .lead-wymaga-uwagi) {
  --zt: var(--surface-red-2);
}
:deep(.zamrozone [data-index] > .lead-wymaga-uwagi:hover) {
  --zt: var(--surface-red-3);
}
:deep(.zamrozone [data-index] > .bg-surface-gray-2) {
  --zt: var(--surface-gray-2);
}
:deep(.zamrozone [data-index] > .bg-surface-gray-2:hover) {
  --zt: var(--surface-gray-3);
}
:deep(.zamrozone .kat-priorytet) {
  --zp1: #e2ab12;
}
:deep(.zamrozone .kat-standard) {
  --zp1: #ffffff;
  --zp2: #3b4252;
}
:deep(.zamrozone .kat-nie-umawiac) {
  --zp1: #6f7783;
}
/* Kolor stanu (--zt) lezy na nieprzezroczystym --surface-base: w ciemnym motywie
   --surface-sidebar (najechanie) jest przezroczysty. Cien w lewo zakrywa odstep
   siatki (1rem) przed komorka, zeby przewijana tresc nie przeswitywala miedzy
   przypietymi kolumnami. */
:deep(.zamroz-1 .grid.items-center.gap-4 > :nth-child(-n + 1)),
:deep(.zamroz-2 .grid.items-center.gap-4 > :nth-child(-n + 2)),
:deep(.zamroz-3 .grid.items-center.gap-4 > :nth-child(-n + 3)),
:deep(.zamroz-4 .grid.items-center.gap-4 > :nth-child(-n + 4)) {
  position: sticky;
  z-index: 1;
  background-color: var(--surface-base);
  background-image: linear-gradient(var(--zt, transparent), var(--zt, transparent));
  box-shadow:
    -1rem 0 0 0 var(--zt, transparent),
    -1rem 0 0 0 var(--surface-base);
}
/* Siatka wiersza ma items-center, wiec komorka jest tak wysoka jak jej tresc, a wyzsze
   pola przewijanych kolumn (h-7) wystawalyby nad i pod nia. Przypieta komorka wiersza
   zajmuje cala wysokosc wiersza, tresc zostaje wysrodkowana. */
:deep(.zamroz-1 [data-index] .grid.items-center.gap-4 > :nth-child(-n + 1)),
:deep(.zamroz-2 [data-index] .grid.items-center.gap-4 > :nth-child(-n + 2)),
:deep(.zamroz-3 [data-index] .grid.items-center.gap-4 > :nth-child(-n + 3)),
:deep(.zamroz-4 [data-index] .grid.items-center.gap-4 > :nth-child(-n + 4)) {
  align-self: stretch;
  display: grid;
  align-items: center;
}
/* Pierwsza komorka niesie pasek kategorii (4px, Standard z linia 1px) na lewej
   krawedzi wiersza, 0.5rem przed nia (px-2), bo pasek wiersza przewija sie w bok. */
:deep(.zamrozone .grid.items-center.gap-4 > :nth-child(1)) {
  left: var(--zl1);
  box-shadow:
    calc(5px - 0.5rem) 0 0 0 var(--zt, transparent),
    calc(5px - 0.5rem) 0 0 0 var(--surface-base),
    calc(4px - 0.5rem) 0 0 0 var(--zp2, var(--zt, transparent)),
    calc(4px - 0.5rem) 0 0 0 var(--surface-base),
    -0.5rem 0 0 0 var(--zp1, var(--zt, transparent)),
    -0.5rem 0 0 0 var(--surface-base),
    -1rem 0 0 0 var(--zt, transparent),
    -1rem 0 0 0 var(--surface-base);
}
:deep(.zamrozone .grid.items-center.gap-4 > :nth-child(2)) {
  left: var(--zl2);
}
:deep(.zamrozone .grid.items-center.gap-4 > :nth-child(3)) {
  left: var(--zl3);
}
:deep(.zamrozone .grid.items-center.gap-4 > :nth-child(4)) {
  left: var(--zl4);
}
/* Linia za ostatnia przypieta kolumna oddziela ja od kolumn, ktore wjezdzaja pod spod. */
:deep(.zamroz-1 .grid.items-center.gap-4 > :nth-child(1)),
:deep(.zamroz-2 .grid.items-center.gap-4 > :nth-child(2)),
:deep(.zamroz-3 .grid.items-center.gap-4 > :nth-child(3)),
:deep(.zamroz-4 .grid.items-center.gap-4 > :nth-child(4)) {
  border-right: 1px solid var(--outline-gray-2);
}
/* Naglowek grupy ("Grupuj wg") zostaje przy lewej krawedzi. */
:deep(.zamrozone .grupa-naglowek > :first-child) {
  position: sticky;
  left: 0;
  width: max-content;
}
</style>
