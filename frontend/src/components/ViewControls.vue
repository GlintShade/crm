<template>
  <div
    v-if="isMobileView"
    class="flex flex-col justify-between gap-2 sm:px-5 px-3 py-4"
  >
    <div class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2 overflow-x-auto">
        <div class="flex gap-2">
          <Filter
            v-model="list"
            :doctype="doctype"
            :default_filters="filters"
            @update="updateFilter"
          />
          <GrupujMenu
            v-if="mozeGrupowac"
            :grupowanie="grupowanie"
            :hideLabel="isMobileView"
          />
        </div>

        <div class="flex gap-2">
          <Button
            :tooltip="__('Refresh')"
            :icon="RefreshIcon"
            :loading="isLoading"
            @click="reload()"
          />
          <SortBy
            v-if="!['kanban', 'mapa'].includes(route.params.viewType)"
            v-model="list"
            :doctype="doctype"
            :hideLabel="isMobileView"
            @update="updateSort"
          />
          <KanbanSettings
            v-if="route.params.viewType === 'kanban'"
            v-model="list"
            :doctype="doctype"
            @update="updateKanbanSettings"
          />
          <ColumnSettings
            v-else-if="!options.hideColumnsButton && route.params.viewType !== 'mapa'"
            v-model="list"
            :doctype="doctype"
            :hideLabel="isMobileView"
            @update="(isDefault) => updateColumns(isDefault)"
          />
        </div>
      </div>
      <div
        v-if="viewUpdated && route.query.view && (!view.public || isManager())"
        class="flex flex-row-reverse items-center gap-2 border-r pr-2"
      >
        <Button :label="__('Cancel')" @click="cancelChanges" />
        <Button :label="__('Save Changes')" @click="saveView" />
      </div>
    </div>
  </div>
  <div
    v-else-if="customizeQuickFilter"
    class="flex items-start justify-between gap-2 p-5"
  >
    <div class="flex flex-1 items-center flex-wrap pl-1 gap-2">
      <FadedScrollableDiv class="flex -ml-1" orientation="horizontal">
        <Draggable
          class="flex w-full gap-2 items-center flex-wrap"
          :list="newQuickFilters"
          group="filters"
          item-key="fieldname"
        >
          <template #item="{ element: filter }">
            <div class="group whitespace-nowrap cursor-grab">
              <Button class="cursor-grab">
                <template #default>
                  <Tooltip :text="filter.fieldname">
                    <span>{{ filter.label }}</span>
                  </Tooltip>
                </template>
                <template #suffix>
                  <span
                    class="lucide-x h-3.5 cursor-pointer group-hover:flex hidden"
                    aria-hidden="true"
                    @click.stop="removeQuickFilter(filter)"
                  />
                </template>
              </Button>
            </div>
          </template>
        </Draggable>
      </FadedScrollableDiv>
      <div>
        <Autocomplete
          value=""
          :options="quickFilterOptions"
          @change="(e) => addQuickFilter(e)"
        >
          <template #target="{ togglePopover }">
            <Button
              class="whitespace-nowrap mr-2"
              variant="ghost"
              :label="__('Add Filter')"
              iconLeft="plus"
              @click="togglePopover()"
            />
          </template>
          <template #item-label="{ option }">
            <Tooltip :text="option.value" :hover-delay="1">
              <div class="flex-1 truncate text-ink-gray-7">
                {{ option.label }}
              </div>
            </Tooltip>
          </template>
        </Autocomplete>
      </div>
    </div>
    <div class="-ml-2 h-[70%] border-l" />
    <div class="flex gap-1">
      <Button
        v-if="maWlasnyUkladPaska.data"
        :label="__('Przywróć domyślny')"
        :loading="resetujWlasnyUkladPaska.loading"
        @click="przywrocDomyslnyPasek"
      />
      <Button
        :label="__('Zapisz')"
        :loading="zapiszWlasnyUkladPaska.loading"
        @click="zapiszWlasnyPasek"
      />
      <Button
        v-if="isManager() || isVolteoAdmin()"
        :label="__('Zapisz jako domyślny dla wszystkich')"
        :loading="updateQuickFiltersGlobalnie.loading"
        @click="zapiszGlobalnyPasek"
      />
      <Button icon="lucide-x" @click="customizeQuickFilter = false" />
    </div>
  </div>
  <div
    v-else
    class="flex items-start justify-between gap-2 px-5 py-4"
    :class="{ 'overflow-x-auto': dwaWierszeAktywne }"
    :style="dwaWierszeAktywne ? gridStyleDwaWiersze : null"
  >
    <div
      class="flex flex-1 flex-wrap items-center -ml-1 min-h-9"
      :style="dwaWierszeAktywne ? { display: 'contents' } : null"
    >
      <div
        v-for="filter in quickFilterList"
        :key="filter.fieldname"
        :class="
          dwaWierszeAktywne
            ? 'min-w-0 overflow-hidden rounded border border-outline-gray-2'
            : 'm-1 min-w-36'
        "
        :style="
          dwaWierszeAktywne && filter.fieldtype == 'Check'
            ? { gridColumn: 'span 2' }
            : null
        "
      >
        <QuickFilterField
          class="w-full"
          :filter="filter"
          :doctype="doctype"
          :activeFilters="list.params?.filters"
          @applyQuickFilter="(f, v) => applyQuickFilter(f, v)"
        />
      </div>
    </div>
    <div v-if="!dwaWierszeAktywne" class="-ml-2 h-7 mt-2 border-l" />
    <div
      :class="
        dwaWierszeAktywne
          ? 'flex items-center gap-2 border-l pl-2'
          : 'flex items-center gap-2 self-start mt-1'
      "
      :style="dwaWierszeAktywne ? przyciskiStyleDwaWiersze : null"
    >
      <div
        v-if="pokazZmianyWidoku"
        class="flex items-center gap-2 border-r pr-2"
      >
        <Button :label="__('Cancel')" @click="cancelChanges" />
        <Button :label="__('Save Changes')" @click="saveView" />
      </div>
      <div class="flex items-center gap-2">
        <Button
          :tooltip="__('Refresh')"
          :icon="RefreshIcon"
          :loading="isLoading"
          @click="reload()"
        />
        <Filter
          v-model="list"
          :doctype="doctype"
          :default_filters="filters"
          @update="updateFilter"
        />
        <GrupujMenu v-if="mozeGrupowac" :grupowanie="grupowanie" />
        <SortBy
          v-if="!['kanban', 'mapa'].includes(route.params.viewType)"
          v-model="list"
          :doctype="doctype"
          @update="updateSort"
        />
        <KanbanSettings
          v-if="route.params.viewType === 'kanban'"
          v-model="list"
          :doctype="doctype"
          @update="updateKanbanSettings"
        />
        <ColumnSettings
          v-else-if="!options.hideColumnsButton && route.params.viewType !== 'mapa'"
          v-model="list"
          :doctype="doctype"
          @update="(isDefault) => updateColumns(isDefault)"
        />
        <!-- VOLTEO (issue #219): kazdy uzytkownik moze teraz edytowac wlasny
        uklad paska szybkich filtrow (poprzednio tylko manager, z "..." menu
        nizej, patrz "Customize Quick Filters" usuniete stamtad). Ta sama
        akcja (showCustomizeQuickFilter), nowe wejscie. -->
        <Button
          :tooltip="__('Edytuj pasek')"
          :icon="QuickFilterIcon"
          @click="showCustomizeQuickFilter()"
        />
        <Dropdown
          v-if="route.params.viewType !== 'kanban' || isManager()"
          placement="right"
          :options="[
            {
              group: __('Options'),
              hideLabel: true,
              items: [
                {
                  label: __('Import'),
                  icon: () => h(ImportIcon, { class: 'h-4 w-4' }),
                  onClick: () =>
                    router.push({
                      name: 'NewDataImport',
                      params: { doctype: doctype },
                    }),
                  condition: () =>
                    !options.hideColumnsButton &&
                    !['kanban', 'mapa'].includes(route.params.viewType),
                },
                {
                  label: __('Export'),
                  icon: () => h(ExportIcon, { class: 'h-4 w-4' }),
                  onClick: () => (showExportDialog = true),
                  condition: () =>
                    !options.hideColumnsButton &&
                    !['kanban', 'mapa'].includes(route.params.viewType),
                },
              ],
            },
          ]"
        >
          <template #default>
            <Button
              :tooltip="__('More Options')"
              icon="lucide-more-horizontal"
            />
          </template>
        </Dropdown>
      </div>
    </div>
  </div>
  <ViewModal
    v-model="showViewModal"
    v-model:view="viewModalObj"
    :doctype="doctype"
    :options="{
      afterCreate: async (v) => {
        await reloadView()
        viewUpdated = false
        router.push({
          name: route.name,
          params: { viewType: v.type || 'list' },
          query: { view: v.name },
        })
      },
      afterUpdate: () => {
        viewUpdated = false
        reloadView()
        list.reload()
      },
    }"
  />
  <Dialog
    v-model:open="showExportDialog"
    :title="__('Export')"
    :actions="[
      {
        label: __('Download'),
        variant: 'solid',
        onClick: () => exportRows(),
      },
    ]"
  >
    <template #default>
      <FormControl
        v-model="export_type"
        variant="outline"
        :label="__('Export Type')"
        type="select"
        :options="[
          {
            label: __('Excel'),
            value: 'Excel',
          },
          {
            label: __('CSV'),
            value: 'CSV',
          },
        ]"
        :placeholder="__('Excel')"
      />
      <div class="mt-3">
        <FormControl
          v-model="export_all"
          type="checkbox"
          :label="__('Export all {0} record(s)', [list.data.total_count])"
        />
      </div>
    </template>
  </Dialog>
</template>
<script setup>
import ListIcon from '@/components/Icons/ListIcon.vue'
import KanbanIcon from '@/components/Icons/KanbanIcon.vue'
import QuickFilterField from '@/components/QuickFilterField.vue'
import RefreshIcon from '@/components/Icons/RefreshIcon.vue'
import EditIcon from '@/components/Icons/EditIcon.vue'
import DuplicateIcon from '@/components/Icons/DuplicateIcon.vue'
import CheckIcon from '@/components/Icons/CheckIcon.vue'
import PinIcon from '@/components/Icons/PinIcon.vue'
import UnpinIcon from '@/components/Icons/UnpinIcon.vue'
import ExportIcon from '@/components/Icons/ExportIcon.vue'
import QuickFilterIcon from '@/components/Icons/QuickFilterIcon.vue'
import ViewModal from '@/components/Modals/ViewModal.vue'
import Autocomplete from '@/components/frappe-ui/Autocomplete.vue'
import SortBy from '@/components/SortBy.vue'
import Filter from '@/components/Filter.vue'
import { KLUCZ_NIEAKTYWNE } from '@/utils/grupyFiltrow'
import GrupujMenu from '@/components/GrupujMenu.vue'
import { useGrupowanieListy } from '@/composables/useGrupowanieListy'
import { serializujStan, typTrasyWidoku } from '@/utils/grupowanieListy'
import FadedScrollableDiv from '@/components/FadedScrollableDiv.vue'
import ColumnSettings from '@/components/ColumnSettings.vue'
import KanbanSettings from '@/components/Kanban/KanbanSettings.vue'
import { getSettings } from '@/stores/settings'
import { globalStore } from '@/stores/global'
import { viewsStore } from '@/stores/views'
import { usersStore } from '@/stores/users'
import { getMeta } from '@/stores/meta'
import { isEmoji } from '@/utils'
import { dzienZFiltraSzybkiegoDaty, spakujFiltrSzybkiDaty } from '@/utils/filtrDaty'
import {
  czyFiltrSzybkiZablokowany,
  czyWielokrotnyFiltrSzybki,
  opcjeDodaniaFiltraSzybkiego,
  rozpakujWartoscFiltraSzybkiego,
  spakujWartoscFiltraSzybkiego,
} from '@/utils/filtrSzybki'
import {
  czyPoleTagow,
  rozpakujZlozonyFiltrTagow,
  spakujZlozonyFiltrTagow,
} from '@/utils/tagiProduktow'
import {
  Tooltip,
  createResource,
  Dropdown,
  toast,
  call,
  FeatherIcon,
  usePageMeta,
  frappeRequest,
} from 'frappe-ui'
import { computed, ref, onMounted, watch, h, markRaw } from 'vue'
import { przytnijZapisanaListe } from '@/utils/przytnijListe'
import { najnowszeWygrywa } from '@/utils/najnowszeZapytanie'
import { useRouter, useRoute } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import { isMobileView } from '@/composables/settings'
import Draggable from 'vuedraggable'
import _ from 'lodash'
import ImportIcon from '~icons/lucide/import'
// VOLTEO (issue #100): ikona widoku Mapa dla Leadów, ten sam import co
// AppSidebar.vue/MobileSidebar.vue miały dla starej pozycji menu "Mapa leadów".
import MapaIcon from '~icons/lucide/map'
import KalendarzIcon from '~icons/lucide/calendar-days'
import { typWidokuDoZapisu } from '@/utils/widokLeady'
import { czyWidokDozwolony } from '@/utils/widokiDozwolone'

const props = defineProps({
  doctype: { type: String, required: true },
  filters: { type: Object, default: () => ({}) },
  options: {
    type: Object,
    default: () => ({
      hideColumnsButton: false,
      defaultViewName: '',
      allowedViews: ['list'],
      // VOLTEO (owner feedback 2026-10-05): true wymusza dwuwierszowy grid
      // dla paska szybkich filtrów zamiast flex-wrap (patrz
      // dwaWierszeAktywne/gridStyleDwaWiersze niżej) -- obecnie tylko Leads.vue.
      filtryDwaWiersze: false,
    }),
  },
})

const { brand } = getSettings()
const { $dialog } = globalStore()
const { reload: reloadView, getDefaultView, getView } = viewsStore()
const { isManager, isVolteoAdmin } = usersStore()

// Headless G5 (klik-test wlasciciela 2026-09-10): handlowiec (Volteo D2D
// Sales) widzial w tym rozwijanym przelaczniku (sekcje Saved/Public/
// Pinned Views) widoki publiczne filtrujace po polu spoza jego permlevel
// (np. custom_cc na CRM Lead) - klik dawal 403 z get_data i pusta tabele
// bez komunikatu. Ten sam wzorzec co ColumnSettings.vue: jedna odpowiedz
// na doctype (cache), uzywana ponizej w `viewsDropdownOptions` (via
// `czyWidokDozwolony`, `utils/widokiDozwolone.js`) do odsiania takich
// widokow z wszystkich trzech sekcji.
const dozwolonePola = createResource({
  url: 'crm.api.doc.pola_dozwolone',
  cache: ['PolaDozwolone', props.doctype],
  params: { doctype: props.doctype },
})

if (!dozwolonePola.data?.length && !dozwolonePola.loading) {
  dozwolonePola.fetch()
}

const list = defineModel({ type: Object, default: () => ({}) })
// These are event counters, not booleans: pages emit them via `loadMore++`
// (see Deals.vue / Notes.vue / CallLogs.vue / Tasks.vue), and the watchers
// below only test truthiness. Declared Boolean, Vue warned on every emit
// ("Expected Boolean, got Number"); Number matches actual usage.
const loadMore = defineModel('loadMore', { type: Number })
const resizeColumn = defineModel('resizeColumn', { type: Number })
const updatedPageCount = defineModel('updatedPageCount', { type: Number })

const route = useRoute()
const router = useRouter()

const defaultParams = ref('')

const viewUpdated = ref(false)
const showViewModal = ref(false)

function getViewType() {
  let viewType = route.params.viewType || 'list'
  let types = {
    list: {
      name: 'list',
      label: __('List'),
      icon: markRaw(ListIcon),
    },
    kanban: {
      name: 'kanban',
      label: __('Kanban'),
      icon: markRaw(KanbanIcon),
    },
    // VOLTEO (issue #100): widok Mapa dla Leadów. `route.params.viewType`
    // pozostaje 'mapa' na trasie -- WYŁĄCZNIE persystencja (CRM View
    // Settings.type) przechodzi przez typWidokuDoZapisu() gdzieś indziej w
    // tym pliku, bo backend nie zna typu 'mapa' (patrz utils/widokLeady.js).
    mapa: {
      name: 'mapa',
      label: __('Mapa'),
      icon: markRaw(MapaIcon),
    },
    // VOLTEO (ops#318): widok Kalendarz w Leadach, tak samo jak Mapa tylko
    // parametr trasy (persystencja przez typWidokuDoZapisu() -> 'list').
    kalendarz: {
      name: 'kalendarz',
      label: __('Kalendarz'),
      icon: markRaw(KalendarzIcon),
    },
  }

  return types[viewType]
}

const currentView = computed(() => {
  // VOLTEO (issue #100): typWidokuDoZapisu() tutaj, żeby Mapa znalazła TEN SAM
  // zapisany standardowy widok co Tabela (persystencja zna tylko 'list'), a nie
  // szukała nieistniejącego 'CRM Lead mapa' i cicho traciła etykietę/filtry.
  let _view = getView(
    route.query.view,
    typWidokuDoZapisu(route.params.viewType),
    props.doctype,
  )

  // VOLTEO (issue #100, poprawka po scaleniu): `_view` powyżej to zawsze
  // zapisany widok TYPU 'list' (alias) -- jego własna etykieta/ikona
  // (np. "Lista") nie może wygrać nad "Mapa" dla widoku standardowego,
  // inaczej przycisk bieżącego widoku pokazuje ikonę mapy, ale etykietę
  // "Lista". Dla widoku NIESTANDARDOWEGO (własna nazwa użytkownika)
  // etykieta/ikona zostają jego własne, tak jak dotychczas -- taki widok
  // i tak nigdy nie ma route.params.viewType == 'mapa' w praktyce (patrz
  // standardViews niżej, przycisk "Mapa" zawsze nawiguje bez query.view),
  // ale to sprawdzenie jest tu jawne, nie założone. usePageMeta niżej
  // czyta ten sam `currentView.value.label`, więc poprawka naprawia razem
  // przycisk widoku i tytuł karty przeglądarki ("Leads - Mapa").
  const jestMapaStandardowa =
    ['mapa', 'kalendarz'].includes(route.params.viewType) &&
    (!_view || _view.is_standard)

  return {
    name: _view?.name || getViewType().name,
    label: jestMapaStandardowa
      ? getViewType().label
      : _view?.label || props.options?.defaultViewName || getViewType().label,
    icon: jestMapaStandardowa ? getViewType().icon : _view?.icon || getViewType().icon,
    is_standard: !_view || _view.is_standard,
  }
})

usePageMeta(() => {
  let label = currentView.value.label
  if (currentView.value.is_standard) {
    let routeName = __(route.name)
    label = `${routeName} - ${label}`
  }
  return {
    title: label,
    emoji: isEmoji(currentView.value.icon) ? currentView.value.icon : '',
    icon: brand.favicon,
  }
})

const view = ref({
  name: '',
  label: '',
  type: 'list',
  icon: '',
  filters: {},
  order_by: 'modified desc',
  volteo_grupowanie: '',
  column_field: 'status',
  title_field: '',
  kanban_columns: '',
  kanban_fields: '',
  columns: '',
  rows: '',
  load_default_columns: false,
  pinned: false,
  public: false,
})

const pageLength = computed(() => list.value?.data?.page_length)
const pageLengthCount = computed(() => list.value?.data?.page_length_count)

watch(loadMore, (value) => {
  if (!value) return
  updatePageLength(value, true)
})

watch(resizeColumn, (value) => {
  if (!value) return
  updateColumns()
})

watch(updatedPageCount, (value) => {
  if (!value) return
  updatePageLength(value)
})

// ops#393: kolumna wstrzykiwana przez serwer (nie pole bazy), nigdy do zapisanego widoku.
const bezKolumnyTerenu = (c) =>
  Array.isArray(c) ? c.filter((k) => k?.key !== '_handlowiec_terenu') : c

function getParams() {
  // VOLTEO (issue #100): Mapa i Tabela dzielą jeden standardowy widok --
  // typWidokuDoZapisu('mapa') === 'list' znajduje TEN SAM zapisany widok
  // (CRM View Settings nie zna typu 'mapa') i, jeśli żaden zapisany widok
  // jeszcze nie istnieje, sprowadza fallback 'mapa' do 'list' zanim
  // view_type trafi do view.value.type i dalej do create_or_update_standard_view
  // (Select field, options "list\ngroup_by\nkanban" -- zapis dosłownego
  // "mapa" tam rzuciłby ValidationError po stronie serwera).
  let _view = getView(
    route.query.view,
    typWidokuDoZapisu(route.params.viewType),
    props.doctype,
  )
  const view_name = _view?.name || ''
  const view_type = typTrasyWidoku(_view?.type || typWidokuDoZapisu(route.params.viewType) || 'list')
  const filters = (_view?.filters && JSON.parse(_view.filters)) || {}
  const order_by = _view?.order_by || 'modified desc'
  const group_by_field = _view?.group_by_field || 'owner'
  const columns = _view?.columns || ''
  const rows = _view?.rows || ''
  const column_field = _view?.column_field || 'status'
  const title_field = _view?.title_field || ''
  const kanban_columns = _view?.kanban_columns || ''
  const kanban_fields = _view?.kanban_fields || ''

  view.value = {
    name: view_name,
    label: _view?.label || getViewType().label,
    type: view_type,
    icon: _view?.icon || '',
    filters: filters,
    order_by: order_by,
    group_by_field: group_by_field,
    volteo_grupowanie: _view?.volteo_grupowanie || '',
    column_field: column_field,
    title_field: title_field,
    kanban_columns: kanban_columns,
    kanban_fields: kanban_fields,
    columns: columns,
    rows: rows,
    route_name: _view?.route_name || route.name,
    load_default_columns: _view?.row || true,
    pinned: _view?.pinned || false,
    public: _view?.public || false,
  }

  return {
    doctype: props.doctype,
    filters: filters,
    order_by: order_by,
    default_filters: props.filters,
    view: {
      custom_view_name: view_name,
      view_type: view_type,
      group_by_field: group_by_field,
    },
    column_field: column_field,
    title_field: title_field,
    kanban_columns: kanban_columns,
    kanban_fields: kanban_fields,
    columns: columns,
    rows: rows,
    // pierwsze zadanie po wejsciu: wybrany rozmiar, nie suma po "load more" (ops#389)
    page_length: pageLengthCount.value ?? pageLength.value,
    page_length_count: pageLengthCount.value,
  }
}

// Precedent: DokumentyLista.vue/MapaLeadow.vue's extractErrorMessage() -
// call()/createResource throw an error whose Polish server message lives
// in err.messages[0], not under _server_messages/exception.
function extractErrorMessage(err) {
  try {
    if (err?.messages?.length && err.messages[0]) return err.messages[0]
    if (err && err._server_messages) {
      const msgs = JSON.parse(err._server_messages)
      if (msgs && msgs.length) {
        const first = JSON.parse(msgs[0])
        return first.message || ''
      }
    }
    if (err && err.exception) {
      const parts = String(err.exception).split(': ')
      return parts[parts.length - 1] || ''
    }
    if (err && err.message) return err.message
  } catch (e) {
    /* fall through */
  }
  return ''
}

let stopPrzycinanie
list.value = createResource({
  url: 'crm.api.doc.get_data',
  params: getParams(),
  cache: [props.doctype, route.query.view, route.params.viewType],
  // ops#436: nowy filtr w trakcie wczytywania przerywa stare zapytanie; jego
  // odpowiedz nigdy nie trafia do listy, wiec zawsze wygrywa najnowszy filtr.
  resourceFetcher: najnowszeWygrywa(frappeRequest),
  onSuccess(data) {
    stopPrzycinanie?.()
    // VOLTEO (issue #100): patrz komentarz w getParams() -- sama typWidokuDoZapisu()
    // aliasy, żeby nigdy nie zapisać 'mapa' jako view_type.
    let cv = getView(
      route.query.view,
      typWidokuDoZapisu(route.params.viewType),
      props.doctype,
    )
    let params = list.value.params ? list.value.params : getParams()
    defaultParams.value = {
      doctype: props.doctype,
      filters: params.filters,
      order_by: params.order_by,
      default_filters: props.filters,
      view: {
        custom_view_name: cv?.name || '',
        view_type: typTrasyWidoku(cv?.type || typWidokuDoZapisu(route.params.viewType) || 'list'),
        group_by_field: params?.view?.group_by_field || 'owner',
      },
      column_field: data.column_field,
      title_field: data.title_field,
      kanban_columns: data.kanban_columns,
      kanban_fields: data.kanban_fields,
      columns: bezKolumnyTerenu(data.columns),
      rows: data.rows,
      page_length: params.page_length ?? data.page_length,
      page_length_count: params.page_length_count ?? data.page_length_count,
    }
  },
  onError(err) {
    // Headless G5 (klik-test wlasciciela 2026-09-10): wejscie na widok,
    // ktorego filtry siegaja po pole spoza permlevel biezacego
    // uzytkownika (np. custom_cc na CRM Lead, wpisane wprost w URL jako
    // ?view=<id>, wiec gatowanie w viewsDropdownOptions/WidokiLeadowPasek
    // nie ma szansy zadzialac - element nigdy nie byl klikniety) konczylo
    // sie 403-ka z get_data i CICHA pusta tabela, bez zadnego komunikatu.
    // Minimalna zmiana: pokaz Polski komunikat serwera (err.messages[0] -
    // patrz DokumentyLista.vue's extractErrorMessage(), ten sam wzorzec).
    toast.error(
      extractErrorMessage(err) || __('Nie udało się wczytać listy'),
    )
  },
})

// ops#389: przytnij zapis z pamieci/IndexedDB ZANIM wyrenderuja sie wiersze.
// Swieza odpowiedz przychodzi przy loading=true i echuje zadane page_length, wiec zostaje
// (tez po "load more"); powrot na liste w SPA i zapis z IndexedDB sa przycinane.
stopPrzycinanie = watch(
  () => list.value?.data,
  (d) => {
    if (list.value.loading && d?.page_length === list.value.params?.page_length) return
    const p = przytnijZapisanaListe(d)
    if (p !== d) list.value.setData(p)
  },
  { flush: 'sync', immediate: true },
)

onMounted(() => useDebounceFn(reload, 100)())

const isLoading = computed(() => list.value?.loading)

// ops#413: grupowanie to opcja widoku Lista (Umowy, Leady, Zadania), nie osobny typ
// widoku. Stan (pole, "pokaz puste", zwiniete grupy) zyje w widoku uzytkownika
// (`CRM View Settings.volteo_grupowanie`), tak jak filtry i kolumny.
const widokListy = computed(() => (route.params.viewType || 'list') === 'list')
const mozeGrupowac = computed(() => !!props.options.grupowanie && widokListy.value)
const zapiszStandardowyWidok = useDebounceFn(() => createOrUpdateStandardView(), 600)
const grupowanie = useGrupowanieListy({
  doctype: props.doctype,
  list,
  widokListy: mozeGrupowac,
  widok: () => getView(route.query.view, typWidokuDoZapisu(route.params.viewType), props.doctype),
  poleZPrzekierowania: () => route.query.grupuj || null,
  zapisz(stan, { lekka }) {
    view.value.volteo_grupowanie = serializujStan(stan)
    // zwiniecia nie oznaczaja widoku jako zmienionego (nazwany widok zapisuje je
    // dopiero przy "Zapisz zmiany" innej zmiany); standardowy widok zapisuje sie sam
    if (!lekka) viewUpdated.value = true
    if (route.query.view) return
    if (!defaultParams.value) defaultParams.value = getParams()
    zapiszStandardowyWidok()
  },
})

// ops#436: bez pomijania w trakcie wczytywania: najnowsze parametry wygrywaja
// (resourceFetcher wyzej), te same parametry w toku nie sla drugiego zapytania.
function reload() {
  list.value.params = getParams()
  list.value.reload()
}

const showExportDialog = ref(false)
const export_type = ref('Excel')
const export_all = ref(false)
const selectedRows = ref([])

function updateSelections(selections) {
  selectedRows.value = Array.from(selections)
}

async function exportRows() {
  // "_klient" (kolumna "Klient" listy Zadan) to pseudo-pole liczone po stronie
  // serwera w get_data, nie kolumna bazy: eksport go nie zna (ops#357).
  let fields = JSON.stringify(
    list.value.data.columns.map((f) => f.key).filter((k) => k !== '_klient' && k !== '_dw'),
  )

  // ops#410: rdzen Frappe (export_query) nie zna klucza z wylaczonymi
  // warunkami okna "Filtr"; wylaczone warunki i tak nie filtruja.
  const { [KLUCZ_NIEAKTYWNE]: _nieaktywne, ...filtryEksportu } = {
    ...props.filters,
    ...list.value.params.filters,
  }
  let filters = JSON.stringify(filtryEksportu)

  let order_by = list.value.params.order_by
  let page_length = list.value.params.page_length
  if (export_all.value) {
    page_length = list.value.data.total_count
  }

  let url = `/api/method/frappe.desk.reportview.export_query?file_format_type=${export_type.value}&title=${props.doctype}&doctype=${props.doctype}&fields=${fields}&filters=${encodeURIComponent(filters)}&order_by=${order_by}&page_length=${page_length}&start=0&view=Report&with_comment_count=1`

  // Add selected items parameter if rows are selected
  if (selectedRows.value?.length && !export_all.value) {
    url += `&selected_items=${JSON.stringify(selectedRows.value)}`
  }

  window.location.href = url

  showExportDialog.value = false
  export_all.value = false
  export_type.value = 'Excel'
}

let standardViews = []
let allowedViews = props.options.allowedViews || ['list']

if (allowedViews.includes('list')) {
  standardViews.push({
    name: 'list',
    label: __(props.options?.defaultViewName) || __('List'),
    icon: markRaw(ListIcon),
    onClick() {
      viewUpdated.value = false
      router.push({ name: route.name, params: { viewType: 'list' } })
    },
  })
}
// VOLTEO (issue #100): przełącznik Mapa dla Leadów. Wstawiony TUŻ PO 'list'
// i PRZED 'kanban', żeby dropdown pokazywał Tabela / Mapa / (reszta) -- ta
// kolejność wynika z kolejności bloków if() w tym skrypcie, NIE z kolejności
// wpisów w options.allowedViews (ten drugi to tylko allowlist). Router push
// używa surowego 'mapa' (parametr TRASY), nigdy typWidokuDoZapisu() -- alias
// dotyczy wyłącznie PERSYSTENCJI (patrz getParams()/onSuccess powyżej).
if (allowedViews.includes('mapa')) {
  standardViews.push({
    name: 'mapa',
    label: __(props.options?.defaultViewName) || __('Mapa'),
    icon: markRaw(MapaIcon),
    onClick() {
      viewUpdated.value = false
      router.push({ name: route.name, params: { viewType: 'mapa' } })
    },
  })
}
if (allowedViews.includes('kalendarz')) {
  standardViews.push({
    name: 'kalendarz',
    label: __('Kalendarz'),
    icon: markRaw(KalendarzIcon),
    onClick() {
      viewUpdated.value = false
      router.push({ name: route.name, params: { viewType: 'kalendarz' } })
    },
  })
}
if (allowedViews.includes('kanban')) {
  standardViews.push({
    name: 'kanban',
    label: __(props.options?.defaultViewName) || __('Kanban'),
    icon: markRaw(KanbanIcon),
    onClick() {
      viewUpdated.value = false
      router.push({ name: route.name, params: { viewType: 'kanban' } })
    },
  })
}

function getIcon(icon, type) {
  if (isEmoji(icon)) {
    return h('div', icon)
  } else if (!icon && type === 'kanban') {
    return markRaw(KanbanIcon)
  }
  return icon || markRaw(ListIcon)
}

const viewsDropdownOptions = computed(() => {
  let _views = [
    {
      group: __('Standard Views'),
      hideLabel: true,
      items: standardViews,
    },
  ]

  if (list.value?.data?.views) {
    list.value.data.views.forEach((view) => {
      view.label = __(view.label)
      view.type = view.type || 'list'
      view.icon = getIcon(view.icon, view.type)
      view.filters =
        typeof view.filters == 'string'
          ? JSON.parse(view.filters)
          : view.filters
      view.onClick = () => {
        viewUpdated.value = false
        router.push({
          name: route.name,
          params: { viewType: typTrasyWidoku(view.type) },
          query: { view: view.name },
        })
      }
    })
    let widoczneWidoki = list.value.data.views.filter((v) =>
      czyWidokDozwolony(v, dozwolonePola.data),
    )
    let publicViews = widoczneWidoki.filter((v) => v.public)
    let savedViews = widoczneWidoki.filter(
      (v) => !v.pinned && !v.public && !v.is_standard,
    )
    let pinnedViews = widoczneWidoki.filter((v) => v.pinned)

    if (savedViews.length) {
      _views.push({
        group: __('Saved Views'),
        items: savedViews,
      })
    }
    if (publicViews.length) {
      _views.push({
        group: __('Public Views'),
        items: publicViews,
      })
    }
    if (pinnedViews.length) {
      _views.push({
        group: __('Pinned Views'),
        items: pinnedViews,
      })
    }
  }

  _views.push({
    group: __('Actions'),
    hideLabel: true,
    items: [
      {
        label: __('Create View'),
        icon: 'plus',
        onClick: () => createView(),
      },
    ],
  })

  return _views
})

const { getFields } = getMeta(props.doctype)

const customizeQuickFilter = ref(false)

function showCustomizeQuickFilter() {
  customizeQuickFilter.value = true
  setupNewQuickFilters(quickFilters.data)
  maWlasnyUkladPaska.reload()
}

const newQuickFilters = ref([])

function addQuickFilter(f) {
  if (!newQuickFilters.value.some((filter) => filter.fieldname === f.value)) {
    newQuickFilters.value.push({
      label: f.label,
      fieldname: f.value,
      fieldtype: f.fieldtype,
    })
  }
}

function removeQuickFilter(f) {
  newQuickFilters.value = newQuickFilters.value.filter(
    (filter) => filter.fieldname !== f.fieldname,
  )
}

// VOLTEO (issue #219): każdy użytkownik ma teraz WŁASNY układ paska, obok
// globalnego (dla wszystkich) edytowalnego tylko przez managera/admina --
// dwa osobne zapisy (`zapiszWlasnyUkladPaska`/`updateQuickFiltersGlobalnie`),
// jeden odczyt wspólny (`quickFilters` niżej, który sam rozstrzyga, który
// układ wygrywa, patrz `crm.api.doc.get_quick_filters`). Po każdym
// zapisie/resecie odświeżamy `quickFilters` BEZ cache (serwer mógł teraz
// zwrócić inny układ) i `maWlasnyUkladPaska` (steruje przyciskiem "Przywróć
// domyślny").

// Czy biezacy uzytkownik ma zapisany wlasny uklad (niezaleznie od tego, czy
// jest aktualnie skuteczny -- patrz docstring `crm.api.doc.ma_wlasne_filtry_szybkie`)
// -- steruje widocznoscia przycisku "Przywroc domyslny" w edycji.
const maWlasnyUkladPaska = createResource({
  url: 'crm.api.doc.ma_wlasne_filtry_szybkie',
  cache: ['MaWlasneFiltrySzybkie', props.doctype],
  params: { doctype: props.doctype },
})

if (!maWlasnyUkladPaska.data && !maWlasnyUkladPaska.loading) {
  maWlasnyUkladPaska.fetch()
}

const zapiszWlasnyUkladPaska = createResource({
  url: 'crm.api.doc.zapisz_filtry_szybkie_uzytkownika',
  onSuccess() {
    customizeQuickFilter.value = false
    quickFilters.update({ params: { doctype: props.doctype, cached: false } })
    quickFilters.reload()
    maWlasnyUkladPaska.reload()
    toast.success(__('Pasek szybkich filtrów zapisany'))
  },
  onError(err) {
    toast.error(
      extractErrorMessage(err) || __('Nie udało się zapisać paska szybkich filtrów'),
    )
  },
})

function zapiszWlasnyPasek() {
  let pola = newQuickFilters.value?.map((filter) => filter.fieldname) || []

  zapiszWlasnyUkladPaska.update({
    params: { doctype: props.doctype, pola: JSON.stringify(pola) },
  })
  zapiszWlasnyUkladPaska.fetch()
}

const resetujWlasnyUkladPaska = createResource({
  url: 'crm.api.doc.resetuj_filtry_szybkie_uzytkownika',
  onSuccess() {
    customizeQuickFilter.value = false
    quickFilters.update({ params: { doctype: props.doctype, cached: false } })
    quickFilters.reload()
    maWlasnyUkladPaska.reload()
    toast.success(__('Przywrócono domyślny pasek szybkich filtrów'))
  },
  onError(err) {
    toast.error(
      extractErrorMessage(err) ||
        __('Nie udało się przywrócić domyślnego paska szybkich filtrów'),
    )
  },
})

function przywrocDomyslnyPasek() {
  resetujWlasnyUkladPaska.update({ params: { doctype: props.doctype } })
  resetujWlasnyUkladPaska.fetch()
}

// Zapis GLOBALNEGO (dla wszystkich) ukladu -- dotychczasowe
// `update_quick_filters`, teraz z bramka roli po stronie serwera
// (Sales Manager/Volteo Core Admin/System Manager) i bez parametru
// `old_filters` (serwer czyta teraz autorytatywny poprzedni globalny uklad
// sam, zamiast ufac temu, co ten edytujacy akurat mial w swoim
// przefiltrowanym widoku -- patrz docstring `crm.api.doc.update_quick_filters`).
const updateQuickFiltersGlobalnie = createResource({
  url: 'crm.api.doc.update_quick_filters',
  onSuccess() {
    customizeQuickFilter.value = false
    quickFilters.update({ params: { doctype: props.doctype, cached: false } })
    quickFilters.reload()
    maWlasnyUkladPaska.reload()
    toast.success(__('Domyślny pasek szybkich filtrów zapisany dla wszystkich'))
  },
  onError(err) {
    toast.error(
      extractErrorMessage(err) ||
        __('Nie udało się zapisać domyślnego paska szybkich filtrów'),
    )
  },
})

function zapiszGlobalnyPasek() {
  let pola = newQuickFilters.value?.map((filter) => filter.fieldname) || []

  updateQuickFiltersGlobalnie.update({
    params: {
      quick_filters: JSON.stringify(pola),
      doctype: props.doctype,
    },
  })
  updateQuickFiltersGlobalnie.fetch()
}

const quickFilterOptions = computed(() => {
  let fields = getFields()
  if (!fields) return []

  let existingQuickFilters = newQuickFilters.value.map((f) => f.fieldname)
  let options = opcjeDodaniaFiltraSzybkiego(
    fields,
    dozwolonePola.data,
    existingQuickFilters,
  )
  // `opcjeDodaniaFiltraSzybkiego` jest frappe-free (nie woła __()), więc
  // etykiety opcji listy "dodaj filtr szybki" tłumaczymy tutaj; `value` bez zmian.
  options = options.map((o) => ({
    ...o,
    label: o.label ? __(o.label) : o.label,
  }))

  // Pseudo-pole "name" -- `opcjeDodaniaFiltraSzybkiego` jest frappe-free
  // (nie woła __()), więc etykieta tłumaczona zostaje tutaj. Sprawdzenie
  // idzie po `value` (kształt opcji Autocomplete), nie po nieistniejącym
  // `fieldname` -- przed tą zmianą sprawdzenie `f.fieldname` było zawsze
  // `undefined`, więc "Name" pojawiał się ZAWSZE, nawet gdy był już na
  // pasku (issue #219).
  if (
    !options.some((f) => f.value === 'name') &&
    !existingQuickFilters.includes('name')
  ) {
    options.push({
      label: __('Name'),
      value: 'name',
      fieldtype: 'Data',
    })
  }

  // Pseudo-pole "_klient" (kolumna "Klient" listy Zadań, ops#357) nie jest
  // DocFieldem, więc nie pojawia się w `getFields()`; serwer rozwija filtr po
  // nim na `name in [...]` (patrz `_rozwin_filtr_klienta` w crm/api/doc.py).
  if (
    props.doctype === 'CRM Task' &&
    !existingQuickFilters.includes('_klient')
  ) {
    options.push({
      label: __('Klient'),
      value: '_klient',
      fieldtype: 'Data',
    })
  }

  return options
})

const quickFilterList = computed(() => {
  let filters = quickFilters.data || []

  filters.forEach((filter) => {
    // Issue #127: pola z checkboxową listą wielokrotnego wyboru (Select i
    // Link poza User, patrz czyWielokrotnyFiltrSzybki) dostają
    // domyślną wartość [] zamiast '', i odtwarzają zaznaczenia z kształtu
    // ["in", [...]]: kształt, który przed tą zmianą ten kod w ogóle nie
    // rozpoznawał (wpadał w gałąź "nierozpoznana tablica" niżej i chip
    // wracał pusty mimo zapisanego filtra).
    const jestWielokrotny = czyWielokrotnyFiltrSzybki(props.doctype, filter)
    filter['value'] = filter.fieldtype == 'Check' ? false : jestWielokrotny ? [] : ''
    if (list.value.params?.filters[filter.fieldname]) {
      let value = list.value.params.filters[filter.fieldname]
      if (jestWielokrotny) {
        filter['value'] = rozpakujWartoscFiltraSzybkiego(value)
        return
      }
      if (Array.isArray(value)) {
        // ops#268: pole daty z filtrem ["w dniu", D] pokazuje D w kontrolce.
        const dzien = ['Date', 'Datetime'].includes(filter.fieldtype)
          ? dzienZFiltraSzybkiegoDaty(value)
          : null
        if (dzien !== null) {
          filter['value'] = dzien
          return
        }
        if (
          (['Check', 'Select', 'Link', 'Date', 'Datetime'].includes(
            filter.fieldtype,
          ) &&
            value[0]?.toLowerCase() == 'like') ||
          value[0]?.toLowerCase() != 'like'
        )
          return
        filter['value'] = value[1]?.replace(/%/g, '')
      } else if (typeof value == 'boolean') {
        filter['value'] = value
      } else {
        filter['value'] = value?.replace(/%/g, '')
      }
    }
  })

  return filters
})

// VOLTEO (owner feedback 2026-10-05, po pierwszej poprawce zawijania paska
// na Leadach): flex-wrap dawał 3-4 nierówne wiersze przy 14 filtrach, bo
// liczba wierszy zależała od szerokości okna. Właściciel chce ZAWSZE
// dokładnie dwa wiersze -- rozwiązanie to grid o K kolumnach (zależnych
// wyłącznie od LICZBY filtrów, nie od szerokości), z grupą przycisków
// (Odśwież/Filtr/sortuj/kolumny/Edytuj pasek/więcej, plus Cancel/Zapisz
// zmiany widoku gdy widoczne) jako jednym elementem gridu przypiętym do
// wiersza 1, ostatnich S kolumn. Włączone WYŁĄCZNIE przez
// `options.filtryDwaWiersze` (patrz Leads.vue) -- inne listy (Szanse,
// Klienci...) mają mało filtrów i zostają przy flex-wrap z poprzedniej
// poprawki, jeden wiersz.
const dwaWierszeAktywne = computed(() => Boolean(props.options?.filtryDwaWiersze))

// Ten sam warunek co widoczność bloku Cancel/Zapisz zmiany w szablonie
// (`v-if` na "Cancel"/"Save Changes" niżej) -- wydzielony do computed, żeby
// policzyć S (ile kolumn od prawej zajmuje grupa przycisków w trybie
// gridu) tym samym jednym źródłem prawdy, którego używa też szablon.
const pokazZmianyWidoku = computed(() =>
  Boolean(viewUpdated.value && route.query.view && (!view.value.public || isManager())),
)

// S: liczba kolumn od prawej zarezerwowana w wierszu 1 dla grupy
// przycisków -- 6, gdy widoczny jest dodatkowy blok Cancel/Zapisz zmiany,
// inaczej 2. Zmierzone headless (grid-leads-dirty-view, 2026-10-05): sama
// grupa ikon (Odśwież/Filtr/sortuj/kolumny/Edytuj pasek/więcej) potrzebuje
// ok. 278px przy K=8 (S=2 starcza z zapasem), ale po dodaniu Anuluj/Zapisz
// zmiany cała grupa rośnie do ok. 526px -- S=3 (próba pierwsza, zgodnie z
// pierwotną sugestią) dawało tylko ok. 372-401px przy K=9, więc grupa
// przycisków fizycznie nachodziła na sąsiednią komórkę filtra (widoczne na
// zrzucie jako ucięty przycisk "zmiany" zachodzący na "Województwo"). S=6
// (z K rosnącym do 10) daje ok. 688px dostępnej szerokości, z wyraźnym
// zapasem.
// ops#391: S=3 (nie 2) i kolumny nie węższe niż 6.75rem, żeby grupa
// przycisków (ok. 278 do 334px) nigdy nie zachodziła na komórkę filtra;
// gdy okno jest węższe od K kolumn, pasek przewija się poziomo.
// ops#413: przycisk "Grupuj: <pole>" to ok. 2 dodatkowe komorki (do ok. 215px).
const przyciskiSpanDwaWiersze = computed(
  () => (pokazZmianyWidoku.value ? 6 : 3) + (mozeGrupowac.value ? 2 : 0),
)

// K: liczba kolumn gridu, dobrana tak, żeby n filtrów ZAWSZE zmieściło się
// w pozostałych komórkach dwóch wierszy: (K - S) wolnych w wierszu 1 +
// K w wierszu 2 (pusty, bo grupa przycisków zajmuje tylko wiersz 1) musi
// pomieścić n, czyli 2K - S >= n -> K >= ceil((n + S) / 2). Math.max(S, ...)
// to zabezpieczenie na wypadek n == 0 (np. `quickFilters` jeszcze się
// ładuje): grupa przycisków sama potrzebuje co najmniej S kolumn.
const liczbaKolumnDwaWiersze = computed(() => {
  // ops#439: pole Check zajmuje 2 komorki (span 2 w szablonie), inaczej etykieta "Wymaga uwagi" sie ucina.
  const n = quickFilterList.value.reduce(
    (suma, f) => suma + (f.fieldtype == 'Check' ? 2 : 1),
    0,
  )
  const s = przyciskiSpanDwaWiersze.value
  return Math.max(s, Math.ceil((n + s) / 2))
})

const gridStyleDwaWiersze = computed(() => ({
  display: 'grid',
  gridTemplateColumns: `repeat(${liczbaKolumnDwaWiersze.value}, minmax(6.75rem, 1fr))`,
  gridAutoFlow: 'row dense',
}))

const przyciskiStyleDwaWiersze = computed(() => ({
  gridRow: '1',
  gridColumn: `span ${przyciskiSpanDwaWiersze.value} / -1`,
  justifySelf: 'end',
}))

const quickFilters = createResource({
  url: 'crm.api.doc.get_quick_filters',
  params: { doctype: props.doctype },
  cache: ['Quick Filters', props.doctype],
  onSuccess(filters) {
    setupNewQuickFilters(filters)
  },
})

if (!quickFilters.data) quickFilters.fetch()

function setupNewQuickFilters(filters) {
  newQuickFilters.value = filters.map((f) => ({
    label: f.label,
    fieldname: f.fieldname,
    fieldtype: f.fieldtype,
  }))
}

function applyQuickFilter(filter, value) {
  let filters = { ...list.value.params.filters }
  let field = filter.fieldname
  if (Array.isArray(value)) {
    // Issue #127: QuickFilterCheckList emituje zawsze tablicę (może być
    // pusta). Serializacja: 0 -> klucz usunięty, 1 -> dotychczasowy
    // skalarny kształt, N -> ["in", [...]], ten sam format co operator
    // "jest jednym z" w rozwijanym Filter.vue (issue #103).
    //
    // Issue ops#173: gdy istniejąca wartość filtra TAGÓW jest kształtem,
    // którego pasek szybki nie umie bezpiecznie przepisać "od zera" (złożony
    // "zawiera i nie zawiera" albo "not in" -- patrz
    // czyFiltrSzybkiZablokowany), nowe zaznaczenia z checkboxów scalają
    // się w stronę "ma", "nie_ma" przeżywa edycję z paska bez zmian.
    //
    // Owner remark #37 (2026-09-28): to scalanie jest wyłącznie dla pól
    // TAGÓW (czyPoleTagow) -- teraz, gdy Etap na CRM Deal też dostaje
    // wielokrotny wybór, `spakujZlozonyFiltrTagow` wołany dla NIE-tagowego
    // pola wyemitowałby operator OPERATOR_TAGOW ("volteo_tagi"), którego
    // backend nie rozwija dla pól spoza `crm.volteo_lista_szans.POLA_TAGOW_LEAD`
    // -- dla każdego innego pola (w tym Etapu) istniejąca wartość
    // ["not in", ...] jest po prostu nadpisywana zaznaczeniami z checkboxów.
    const staraWartosc = filters[field]
    const packed =
      czyPoleTagow(filter) && czyFiltrSzybkiZablokowany(staraWartosc)
        ? spakujZlozonyFiltrTagow({ ...rozpakujZlozonyFiltrTagow(staraWartosc), ma: value })
        : spakujWartoscFiltraSzybkiego(value)
    if (packed === undefined) {
      delete filters[field]
    } else {
      filters[field] = packed
    }
    filter['value'] = value
  } else if (value) {
    if (['Date', 'Datetime'].includes(filter.fieldtype)) {
      // ops#268: sama data, caly dzien -- "w dniu" (serwer zamienia na
      // between [D, D]), takze dla Datetime, gdzie rownosc wymagala godziny.
      const dzienFiltra = spakujFiltrSzybkiDaty(value)
      if (dzienFiltra === undefined) delete filters[field]
      else filters[field] = dzienFiltra
    } else if (['Check', 'Select', 'Link'].includes(filter.fieldtype)) {
      filters[field] = value
    } else {
      filters[field] = ['LIKE', `%${value}%`]
    }
    filter['value'] = value
  } else {
    delete filters[field]
    filter['value'] = ''
  }
  updateFilter(filters)
}

function updateFilter(filters) {
  viewUpdated.value = true
  if (!defaultParams.value) {
    defaultParams.value = getParams()
  }
  list.value.params = defaultParams.value
  list.value.params.filters = filters
  view.value.filters = filters
  list.value.reload()

  if (!route.query.view) {
    createOrUpdateStandardView()
  }
}

function updateSort(order_by) {
  viewUpdated.value = true
  if (!defaultParams.value) {
    defaultParams.value = getParams()
  }
  list.value.params = defaultParams.value
  list.value.params.order_by = order_by
  view.value.order_by = order_by
  list.value.reload()

  if (!route.query.view) {
    createOrUpdateStandardView()
  }
}

function updateColumns(obj) {
  if (!obj) {
    obj = {
      columns: bezKolumnyTerenu(list.value.data.columns),
      rows: list.value.data.rows,
      isDefault: false,
    }
  }

  if (!defaultParams.value) {
    defaultParams.value = getParams()
  }
  defaultParams.value.columns = view.value.columns = obj.isDefault
    ? ''
    : bezKolumnyTerenu(obj.columns)
  defaultParams.value.rows = view.value.rows = obj.isDefault ? '' : obj.rows
  view.value.load_default_columns = obj.isDefault

  if (obj.reset) {
    defaultParams.value.columns = getParams().columns
    defaultParams.value.rows = getParams().rows
  }

  if (obj.reload) {
    list.value.params = defaultParams.value
    list.value.reload()
  }
  viewUpdated.value = true

  if (!route.query.view) {
    createOrUpdateStandardView()
  }
}

function updateKanbanSettings(data) {
  if (data.item && data.to) {
    call('frappe.client.set_value', {
      doctype: props.doctype,
      name: data.item,
      fieldname: view.value.column_field,
      value: data.to,
    }).catch((err) => {
      // Kanban sluzy tez szansom i leadom, stad komunikat ogolny.
      toast.error(err?.messages?.[0] || __('Nie udało się zapisać zmiany.'))
      list.value.reload()
    })
    return
  }

  if (data.fetchNewColumns) {
    fetchAndUpdateKanbanColumns(view.value)
    return
  }

  viewUpdated.value = true

  if (!defaultParams.value) {
    defaultParams.value = getParams()
  }
  list.value.params = defaultParams.value
  if (data.kanban_columns) {
    list.value.params.kanban_columns = data.kanban_columns
    view.value.kanban_columns = data.kanban_columns
  }
  if (data.kanban_fields) {
    list.value.params.kanban_fields = data.kanban_fields
    view.value.kanban_fields = data.kanban_fields
  }
  if (data.column_field && data.column_field != view.value.column_field) {
    list.value.params.column_field = data.column_field
    view.value.column_field = data.column_field
    list.value.params.kanban_columns = ''
    view.value.kanban_columns = ''
  }
  if (data.title_field && data.title_field != view.value.title_field) {
    list.value.params.title_field = data.title_field
    view.value.title_field = data.title_field
  }

  list.value.reload()

  if (!route.query.view) {
    createOrUpdateStandardView()
  }
}

function loadMoreKanban(columnName) {
  let columns = list.value.data.kanban_columns || '[]'

  if (typeof columns === 'string') {
    columns = JSON.parse(columns)
  }

  let column = columns.find((c) => c.name == columnName)

  if (!column.page_length) {
    column.page_length = 40
  } else {
    column.page_length += 20
  }
  list.value.params.kanban_columns = columns
  view.value.kanban_columns = columns
  list.value.reload()
}

function createOrUpdateStandardView() {
  if (route.query.view) return
  view.value.doctype = props.doctype
  call(
    'crm.fcrm.doctype.crm_view_settings.crm_view_settings.create_or_update_standard_view',
    {
      view: view.value,
    },
  ).then(() => {
    reloadView()
    view.value = {
      label: view.value.label,
      type: view.value.type || 'list',
      icon: view.value.icon,
      name: view.value.name,
      filters: defaultParams.value.filters,
      order_by: defaultParams.value.order_by,
      group_by_field: defaultParams.value.view?.group_by_field,
      volteo_grupowanie: view.value.volteo_grupowanie,
      column_field: defaultParams.value.column_field,
      title_field: defaultParams.value.title_field,
      kanban_columns: defaultParams.value.kanban_columns,
      kanban_fields: defaultParams.value.kanban_fields,
      columns: defaultParams.value.columns,
      rows: defaultParams.value.rows,
      route_name: route.name,
      load_default_columns: view.value.load_default_columns,
    }
    viewUpdated.value = false
  })
}

function updatePageLength(value, loadMore = false) {
  if (list.value.loading) return
  if (!defaultParams.value) {
    defaultParams.value = getParams()
  }
  list.value.params = defaultParams.value
  if (loadMore) {
    list.value.params.page_length += list.value.params.page_length_count
  } else {
    if (
      value == list.value.params.page_length &&
      value == list.value.params.page_length_count
    )
      return
    list.value.params.page_length = value
    list.value.params.page_length_count = value
  }
  list.value.reload()
}

// View Actions
const viewActions = (view, close) => {
  let isStandard = typeof view.name === 'string'
  let _view = getView(view.name)

  if (isStandard) {
    _view = getView(null, view.name, props.doctype)
  }

  if (!_view) {
    _view = {
      label: view.label,
      type: view.name,
      dt: props.doctype,
    }
  }

  let actions = [
    {
      group: __('Actions'),
      hideLabel: true,
      items: [
        {
          label: __('Duplicate'),
          icon: () => h(DuplicateIcon, { class: 'h-4 w-4' }),
          onClick: () => duplicateView(_view, close),
        },
      ],
    },
  ]

  if (isStandard && !isDefaultView(_view)) {
    actions[0].items.unshift({
      label: __('Set As Default'),
      icon: () => h(CheckIcon, { class: 'h-4 w-4' }),
      onClick: () => setAsDefault(_view),
    })
  }

  if (!isStandard && (!_view.public || isManager())) {
    actions[0].items.push({
      label: __('Edit'),
      icon: () => h(EditIcon, { class: 'h-4 w-4' }),
      onClick: () => editView(_view, close),
    })

    if (!_view.public) {
      actions[0].items.push({
        label: _view.pinned ? __('Unpin View') : __('Pin View'),
        icon: () => h(_view.pinned ? UnpinIcon : PinIcon, { class: 'h-4 w-4' }),
        onClick: () => pinView(_view),
      })
    }

    if (isManager()) {
      actions[0].items.push({
        label: _view.public ? __('Make Private') : __('Make Public'),
        icon: () =>
          h(FeatherIcon, {
            name: _view.public ? 'lock' : 'unlock',
            class: 'h-4 w-4',
          }),
        onClick: () => publicView(_view),
      })
    }

    actions.push({
      group: __('Delete View'),
      hideLabel: true,
      items: [
        {
          label: __('Delete'),
          icon: 'trash-2',
          onClick: () =>
            $dialog({
              title: __('Delete View'),
              message: __('Are you sure you want to delete "{0}" view?', [
                _view.label,
              ]),
              variant: 'danger',
              actions: [
                {
                  label: __('Delete'),
                  variant: 'solid',
                  theme: 'red',
                  onClick: (close) => deleteView(_view, close),
                },
              ],
            }),
        },
      ],
    })
  }
  return actions
}

function isDefaultView(v) {
  let defaultView = getDefaultView()

  if (!defaultView || !v.name) return false

  return defaultView.name == v.name
}

const viewModalObj = ref({})

function createView() {
  view.value.name = ''
  view.value.label = ''
  view.value.icon = ''
  viewModalObj.value = view.value
  viewModalObj.value.mode = 'create'
  showViewModal.value = true
}

function setAsDefault(v) {
  call('crm.fcrm.doctype.crm_view_settings.crm_view_settings.set_as_default', {
    name: v.name,
    type: v.type,
    doctype: v.dt,
  }).then(() => {
    reloadView()
    list.value.reload()
  })
}

function duplicateView(v, close) {
  v.label = v.label + __(' (New)')
  viewModalObj.value = v
  viewModalObj.value.mode = 'duplicate'
  showViewModal.value = true
  close()
}

function editView(v, close) {
  viewModalObj.value = v
  viewModalObj.value.mode = 'edit'
  showViewModal.value = true
  close()
}

function publicView(v) {
  call('crm.fcrm.doctype.crm_view_settings.crm_view_settings.public', {
    name: v.name,
    value: !v.public,
  }).then(() => {
    v.public = !v.public
    reloadView()
    list.value.reload()
  })
}

function pinView(v) {
  call('crm.fcrm.doctype.crm_view_settings.crm_view_settings.pin', {
    name: v.name,
    value: !v.pinned,
  }).then(() => {
    v.pinned = !v.pinned
    reloadView()
    list.value.reload()
  })
}

function deleteView(v, close) {
  call('crm.fcrm.doctype.crm_view_settings.crm_view_settings.delete', {
    name: v.name,
  }).then(() => {
    router.push({ name: route.name, params: { viewType: 'list' } })
    reloadView()
    list.value.reload()
  })
  close()
}

function fetchAndUpdateKanbanColumns(v) {
  call(
    'crm.fcrm.doctype.crm_view_settings.crm_view_settings.fetch_and_update_kanban_columns',
    {
      name: v.name,
    },
  ).then((columns) => {
    list.value.params.kanban_columns = columns
    view.value.kanban_columns = columns
    list.value.reload()
  })
}

function cancelChanges() {
  reload()
  grupowanie.przywroc()
  viewUpdated.value = false
}

function saveView() {
  view.value = {
    label: view.value.label,
    type: view.value.type || 'list',
    icon: view.value.icon,
    name: view.value.name,
    filters: defaultParams.value.filters,
    order_by: defaultParams.value.order_by,
    group_by_field: defaultParams.value.view.group_by_field,
    volteo_grupowanie: view.value.volteo_grupowanie,
    column_field: defaultParams.value.column_field,
    title_field: defaultParams.value.title_field,
    kanban_columns: defaultParams.value.kanban_columns,
    kanban_fields: defaultParams.value.kanban_fields,
    columns: defaultParams.value.columns,
    rows: defaultParams.value.rows,
    route_name: route.name,
    load_default_columns: view.value.load_default_columns,
  }
  viewModalObj.value = view.value
  viewModalObj.value.mode = 'edit'
  showViewModal.value = true
}

function applyFilter({ event, idx, column, item, firstColumn }) {
  let restrictedFieldtypes = ['Datetime', 'Time']
  if (restrictedFieldtypes.includes(column.type) || idx === 0) return
  if (idx === 1 && firstColumn.key == '_liked_by') return

  event.stopPropagation()
  event.preventDefault()

  let filters = { ...list.value.params.filters }

  let value = item.name ?? item.label ?? item

  if (value !== null && value !== undefined && value !== '') {
    filters[column.key] = value
  } else {
    delete filters[column.key]
  }

  if (column.key == '_assign') {
    if (item.length > 1) {
      let target = event.target.closest('.user-avatar')
      if (target) {
        let name = target.getAttribute('data-name')
        filters['_assign'] = ['LIKE', `%${name}%`]
      }
    } else {
      filters['_assign'] = ['LIKE', `%${item[0].name}%`]
    }
  }
  updateFilter(filters)
}

function applyLikeFilter() {
  let filters = { ...list.value.params.filters }
  if (!filters._liked_by) {
    filters['_liked_by'] = ['LIKE', '%@me%']
  } else {
    delete filters['_liked_by']
  }
  updateFilter(filters)
}

function likeDoc({ name, liked }) {
  createResource({
    url: 'frappe.desk.like.toggle_like',
    params: { doctype: props.doctype, name: name, add: liked ? 'No' : 'Yes' },
    auto: true,
    onSuccess: () => reload(),
  })
}

defineExpose({
  grupowanie,
  applyFilter,
  applyLikeFilter,
  likeDoc,
  updateKanbanSettings,
  fetchAndUpdateKanbanColumns,
  loadMoreKanban,
  viewActions,
  viewsDropdownOptions,
  currentView,
  updateSelections,
  // Headless G6 (klik-test wlasciciela 2026-09-11): wystawione dla
  // WidokiLeadowPasek.vue's wyczyscWidok() - "x" na chipie zapisanego
  // widoku musi wyczyscic filtry TA SAMA sciezka co "x" przy przycisku
  // "Filtr" (Filter.vue's clearfilter() -> apply() -> @update ->
  // updateFilter tutaj), bo sam router.push bez ?view NIE wystarcza: gdy
  // route.query.view jest puste, getParams() spada na widok standardowy
  // uzytkownika, ktory create_or_update_standard_view auto-zapisuje przy
  // KAZDEJ zmianie filtrow bez aktywnego ?view - jesli te filtry byly
  // ustawione PRZED zapisaniem nazwanego widoku, standardowy widok niesie
  // TE SAME filtry i "czyszczenie" samej trasy po prostu wraca do nich.
  //
  // `getParams` musi byc wywolana PRZED `updateFilter` po stronie
  // wolajacego (nie jest to zrobione tutaj automatycznie) - inaczej
  // `view.value` zostaje jeszcze przy tozsamosci WLASNIE OPUSZCZONEGO
  // nazwanego widoku (np. etykieta "Test x"), a `updateFilter`
  // persystuje `view.value` WPROST na widok standardowy przez
  // `createOrUpdateStandardView()`: bez odswiezenia `view.value` ten
  // zapis NADPISUJE etykiete standardowego widoku uzytkownika NA
  // etykiete nazwanego widoku, z ktorego wlasnie wyszedl (zaobserwowane
  // w Version log podczas testow tego fixa - `label: Lista -> Test x`).
  // `getParams()` jest czysta/synchroniczna (ustawia `view.value` jako
  // efekt uboczny, zero sieci), wiec bezpiecznie wywolac ja bez await
  // tuz przed `updateFilter`.
  getParams,
  updateFilter,
})

// Watchers
// VOLTEO (issue #100): typWidokuDoZapisu() tutaj też -- inaczej przełączenie
// Tabela<->Mapa dla TEGO SAMEGO zapisanego widoku wyglądałoby jak zmiana
// widoku (getView zwracałby raz obiekt, raz null) i wywoływałoby zbędny
// dodatkowy reload() ponad ten, który już robi watcher route/viewType niżej.
watch(
  () =>
    getView(
      route.query.view,
      typWidokuDoZapisu(route.params.viewType),
      props.doctype,
    ),
  (value, old_value) => {
    if (_.isEqual(value, old_value)) return
    reload()
  },
  { deep: true },
)

watch([() => route, () => route.params.viewType], (value, old_value) => {
  if (value[0] === old_value[0] && value[1] === value[0]) return
  reload()
})
</script>
