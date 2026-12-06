<!--
  Mapa leadów D2D (b52, ops#26) - piny geokodowanych leadów na Leaflet/OSM.

  Od issue #100 to NIE osobna strona: jedna pozycja menu "Leady" ma
  przełącznik widoku Tabela/Mapa w ViewControls.vue (route.params.viewType
  == 'mapa' na trasie 'Leads'), a ten komponent renderuje się z Leads.vue
  obok LeadsListView/KanbanView, dzieląc LayoutHeader/ViewBreadcrumbs oraz
  filtry/quick filters/zapisane widoki z Tabelą - stąd BRAK tu własnego
  LayoutHeader, ViewBreadcrumbs, usePageMeta i własnych filtrów po stronie
  klienta (dawne pola "Handlowiec"/"Miasto" usunięte, bo dubluje je teraz
  prawdziwy Filter/QuickFilterField w ViewControls). Prop `list` to WPROST
  ten sam zasób `crm.api.doc.get_data`, który napędza Tabelę (przekazywany
  przez Leads.vue jako `:list="leads"`) - ten komponent czyta z niego
  WYŁĄCZNIE `list.params.filters`/`list.params.default_filters` (bieżące
  filtry), nigdy `list.data` (dane Tabeli), i odpytuje `mapa()` osobno z
  tymi samymi filtrami. Watcher na `list.data` (nie na `.params`) czeka, aż
  Tabela SKOŃCZY odświeżanie z nowymi filtrami, zanim mapa() zostanie
  wywołana z tymi parametrami - bez tego mapa ścigałaby się z Tabelą o to,
  które `.params` są aktualne.

  Dane: `crm.api.volteo_leady.mapa(filters, default_filters)` (frappe.get_list,
  więc scoping ról robi serwer przez crm/permissions/org_hierarchy.py: rep
  dostaje tylko swoje leady, admin/backend wszystkie; serwer też odrzuca
  filtrowanie po polu bez uprawnień, np. custom_cc dla Volteo D2D Sales).
  Endpoint zwraca WYŁĄCZNIE leady z ustawionym geokodem (custom_lat != 0).

  Leaflet ładowany leniwie (wzorzec: Controls/GeolocationControl.vue
  L203-272) - tylko warstwa OSM, `preferCanvas: true` bo ~11 tys. pinów.
  Piny to L.circleMarker (wektor na canvasie), więc - inaczej niż w
  GeolocationControl - nie trzeba łatać ikon markerów przez ?url.

  Kolory pinów: hex są w porządku na canvasie Leafleta (to rysowanie na
  mapie, nie UI motywu) - CLAUDE.md pozwala na to wyraźnie. Reszta interfejsu
  wokół mapy (filtry, stopka, spinner) trzyma się wyłącznie tokenów
  ink-*/surface-*/outline-* jak wszędzie indziej.
-->
<template>
  <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
    <ErrorMessage class="mx-4 mt-3" :message="blad" />

    <!-- Filtry (wyłącznie chipy widoczności statusów, lokalne dla mapy - patrz
         docstring wyżej dlaczego pola Handlowiec/Miasto zniknęły stąd). -->
    <div
      class="flex flex-wrap items-center gap-3 border-b border-outline-gray-2 px-4 py-2"
    >
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          v-for="s in statusyZListy"
          :key="s.status"
          type="button"
          class="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm transition-colors"
          :class="
            !wylaczoneStatusy.has(s.status)
              ? 'border-outline-gray-3 bg-surface-gray-3 text-ink-gray-8'
              : 'border-outline-gray-2 text-ink-gray-5 hover:bg-surface-gray-1'
          "
          @click="toggleStatus(s.status)"
        >
          <span
            class="h-2 w-2 shrink-0 rounded-full"
            :style="{ backgroundColor: kolorStatusu(s.status) }"
          />
          <span>{{ s.status }}</span>
          <span class="text-ink-gray-4">({{ s.liczba }})</span>
        </button>
      </div>

      <Popover placement="bottom-end">
        <template #target="{ togglePopover }">
          <Button
            icon="settings"
            :label="__('Ustawienia mapy')"
            @click="togglePopover"
          />
        </template>
        <template #body>
          <div
            class="my-2 flex w-72 flex-col gap-4 rounded-lg bg-surface-elevation-2 p-3 text-sm shadow-2xl ring-1 ring-black ring-opacity-5 focus:outline-none"
          >
            <div>
              <div class="mb-1.5 font-medium text-ink-gray-8">
                {{ __('Kolor pinezek według') }}
              </div>
              <FormControl
                v-model="trybKolorowania"
                type="select"
                variant="outline"
                class="w-full"
                :options="opcjeKolorowania"
              />
            </div>

            <div>
              <div class="mb-1.5 font-medium text-ink-gray-8">
                {{ __('Wyświetlanie pinezek') }}
              </div>
              <FormControl
                v-model="klastrowanie"
                type="checkbox"
                :label="__('Klastrowanie przy oddaleniu')"
              />
            </div>

            <div>
              <div class="mb-1.5 font-medium text-ink-gray-8">
                {{ __('Pola w dymku pinezki') }}
              </div>
              <div class="flex flex-col gap-1.5">
                <FormControl
                  v-model="ustawieniaDymka.zrodlo"
                  type="checkbox"
                  :label="__('Źródło')"
                />
                <FormControl
                  v-model="ustawieniaDymka.produkty"
                  type="checkbox"
                  :label="__('Obecne produkty')"
                />
                <FormControl
                  v-model="ustawieniaDymka.statusZrodla"
                  type="checkbox"
                  :label="__('Status źródła')"
                />
                <FormControl
                  v-model="ustawieniaDymka.terminSpotkania"
                  type="checkbox"
                  :label="__('Termin spotkania')"
                />
                <FormControl
                  v-model="ustawieniaDymka.handlowiec"
                  type="checkbox"
                  :label="__('Handlowiec')"
                />
              </div>
            </div>
          </div>
        </template>
      </Popover>

      <!-- Legenda kategorii handlowców (ops#393), tylko dla ról z dostępem;
           od uwagi Jana 2026-12-06 w tym samym pasku co chipy statusów. -->
      <div
        v-if="kategorieWidoczne"
        class="flex flex-wrap items-center gap-3 text-sm"
        data-testid="mapa-legenda-kategorii"
      >
        <div v-for="k in KATEGORIE" :key="k" class="flex items-center gap-1.5">
          <span
            class="h-2 w-2 shrink-0 rounded-full border"
            :style="{
              backgroundColor: kolorKategorii(k).wypelnienie,
              borderColor: kolorKategorii(k).obwodka,
            }"
          />
          <span class="text-ink-gray-7">{{ k }}</span>
        </div>
      </div>

      <!-- Zwijanie paska filtrów listy (stan w Leads.vue, uwaga Jana 2026-12-06). -->
      <Button
        class="ml-auto shrink-0"
        variant="ghost"
        :label="filtryZwiniete ? __('Rozwiń filtry') : __('Zwiń filtry')"
        :iconRight="filtryZwiniete ? 'chevron-down' : 'chevron-up'"
        data-testid="mapa-zwin-filtry"
        @click="emit('update:filtryZwiniete', !filtryZwiniete)"
      />
    </div>

    <!-- Legenda kolorowania wg Handlowca/CC (issue #101). Tryb Status ma już
         swoją legendę w chipach filtrów statusu powyżej, więc tutaj się nie
         powtarza. -->
    <div
      v-if="legendaAktywna.length"
      class="flex flex-wrap items-center gap-3 border-b border-outline-gray-2 px-4 py-2 text-sm"
    >
      <div
        v-for="wpis in legendaAktywna"
        :key="wpis.klucz"
        class="flex items-center gap-1.5"
      >
        <span
          class="h-2 w-2 shrink-0 rounded-full"
          :style="{ backgroundColor: wpis.kolor }"
        />
        <span class="text-ink-gray-7">{{ etykietaLegendy(wpis.klucz) }}</span>
        <span class="text-ink-gray-4">({{ wpis.liczba }})</span>
      </div>
    </div>

    <!-- Mapa -->
    <div class="relative isolate min-h-0 flex-1">
      <div
        v-if="initialLoading"
        class="absolute inset-0 z-[1000] flex items-center justify-center bg-surface-elevation-1/70"
      >
        <LoadingIndicator class="size-8" />
      </div>
      <div :id="mapId" class="h-full w-full" />
      <!-- Podpis terenu pod kursorem (ops#408): imiona i nazwiska handlowców. -->
      <div
        v-if="podpisTerenu"
        class="pointer-events-none absolute z-[1000] whitespace-pre rounded border border-outline-gray-2 bg-surface-elevation-2 px-2 py-1 text-sm text-ink-gray-8 shadow-md"
        :style="{ left: podpisTerenu.x + 14 + 'px', top: podpisTerenu.y + 14 + 'px' }"
        data-testid="podpis-terenu"
      >
        {{ podpisTerenu.nazwy.join('\n') }}
      </div>

      <!-- VOLTEO (issue #97, L08): panel "Szybki podglad" po kliknieciu
           pinezki -- LeadSzybkiPodglad.vue pozycjonuje sie sam (absolute
           inset-y-0 right-0 z-[1000], nad kontrolkami Leafleta), zeby
           otwarcie nie zmienialo pozycji/zoomu mapy (brak invalidateSize,
           mapa nie kurczy sie w flexie). Pozycjonowanie NIE jest przekazane
           przez `class` z tego miejsca, bo komponent ma wiecej niz jeden
           korzen (panel + LostReasonModal + KomentarzeLeadaModal) -- Vue
           cicho gubi attrs przekazane do multi-root komponentu. Klucz
           :key="wybranyLead.name" wymusza pelny remount przy zmianie
           zaznaczonego leada, zeby wewnetrzny useDocument() w panelu
           zaladowal wlasciwy dokument zamiast trzymac poprzedni. -->
      <LeadSzybkiPodglad
        v-if="wybranyLead"
        :key="wybranyLead.name"
        :lead="wybranyLead"
        @zamknij="wybranyLead = null"
        @zaktualizowano="patchujLeada"
      />
    </div>

    <!-- Atrybucje (wymóg licencyjny OSM + GeoNames; geokodowanie GUGiK/Nominatim
         dopisane issue #102 - GUGiK jest usługą państwową bez wymogu atrybucji,
         ale Nominatim (OSM) tego wymaga, więc jeden wspólny wiersz dla obu. -->
    <div
      class="border-t border-outline-gray-2 px-4 py-1.5 text-xs text-ink-gray-4"
    >
      {{ __('© OpenStreetMap contributors') }}
      ·
      {{ __('kody pocztowe: GeoNames, CC-BY 4.0') }}
      ·
      {{ __('geokodowanie: GUGiK (UUG), OpenStreetMap Nominatim') }}
    </div>
  </div>
</template>

<script setup>
import LeadSzybkiPodglad from '@/components/LeadSzybkiPodglad.vue'
import { usersStore } from '@/stores/users'
import { statusesStore } from '@/stores/statuses'
import { colorNameFromParsed } from '@/utils/statusColors'
import { widocznyLead } from '@/utils/mapaFiltry'
import { rozbijTagi } from '@/utils/tagiProduktow'
import { ZOOM_CELU, adresBezCelu, odczytajCelMapy } from '@/utils/mapaCel'
import { formatujTermin } from '@/utils/dataPolska'
import { modelPrzyciskuTrasy } from '@/utils/mapaNawigacja'
import {
  KOLOR_BRAK,
  hashString,
  kolorDlaUzytkownika,
  legenda,
  poleObecneWDanych,
  wczytajKlastrowanie,
  wczytajTrybKolorowania,
  wczytajUstawieniaDymka,
  zapiszKlastrowanie,
  zapiszTrybKolorowania,
  zapiszUstawieniaDymka,
} from '@/utils/mapaKolory'
import {
  KOLOR_OBWODKI,
  KOLOR_WYBRANEJ,
  STYL_PINEZKI,
  geometriaPinezki,
  kropkaPinezki,
  sciezkaPinezki,
  stylPinezki,
} from '@/utils/mapaPinezka'
import { useKategoriaFiltr } from '@/composables/useKategoriaFiltr'
import { KATEGORIE, kolorKategorii } from '@/utils/kategorieHandlowcow'
import {
  Button,
  ErrorMessage,
  FormControl,
  LoadingIndicator,
  Popover,
  createResource,
  dayjsLocal,
} from 'frappe-ui'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { dodajPodzialke } from '@/utils/mapaPodzialka'

const props = defineProps({
  // Zasób ViewControls (crm.api.doc.get_data) - patrz docstring pliku. Ten
  // komponent czyta z niego wyłącznie .params.filters/.params.default_filters.
  list: { type: Object, required: true },
  // Pasek filtrów listy nad mapą zwinięty (v-model:filtryZwiniete z Leads.vue).
  filtryZwiniete: { type: Boolean, default: false },
})

// Nie wołany w tej iteracji (chipy statusów to lokalny przełącznik
// widoczności, patrz komentarz przy wylaczoneStatusy niżej) - zdefiniowany,
// żeby nasłuch @ustawFiltr w Leads.vue miał do czego się podpiąć w
// przyszłej iteracji, bez kolejnej zmiany kontraktu tego komponentu.
const emit = defineEmits(['ustawFiltr', 'update:filtryZwiniete'])

// Zwiniecie/rozwiniecie paska zmienia wysokosc kontenera mapy; Leaflet sam tego nie widzi.
watch(
  () => props.filtryZwiniete,
  () => nextTick(() => mapInstance?.invalidateSize()),
)

const mapId = `mapa-leadow-${Math.random().toString(36).slice(2)}`

const route = useRoute()

const { getUser } = usersStore()
const { getLeadStatus } = statusesStore()

// --- Dane z API --------------------------------------------------------------

const stan = reactive({ leady: [] })
const blad = ref('')

// VOLTEO (fix wyscigu, klik-test wlasciciela): createResource() woła RÓWNOCZEŚNIE
// options.onSuccess/onError bazowe ORAZ tempOptions.onSuccess/onError przekazane
// do submit() (frappe-ui resources.js, fetch()) - i robi to w kolejności
// ROZSTRZYGNIĘCIA promise'a, nie wysłania żądania. Gdy przełączenie Lista->Mapa
// z aktywnym filtrem wysyła dwa zbędne zapytania z pustymi filtrami (zanim
// zasób `list` ma jeszcze ustawione `.params`, patrz guard w watchu niżej) i
// dopiero potem trzecie, poprawne, odpowiedzi mogą wrócić w innej kolejności
// niż zapytania poszły - dla dużych zbiorów (np. Administrator, ~10 849 pinów)
// niefiltrowana odpowiedź bywa wolniejsza i nadpisuje `stan.leady` PO tym, jak
// filtrowana już się wyświetliła. Rozwiązanie: każde submit() dostaje własny
// numer w `zadanieSeq`, zamknięty w tempOptions.onSuccess/onError - handler
// stosuje wynik TYLKO gdy jego numer wciąż jest najnowszym wysłanym, więc
// spóźniona odpowiedź starszego zapytania jest po prostu odrzucana. Handlery
// bazowe (options.onSuccess/onError) są celowo puste - cała logika żyje w
// tempOptions per-submit, żeby mieć dostęp do domkniętego numeru sekwencji.
const mapaResource = createResource({
  url: 'crm.api.volteo_leady.mapa',
})

let zadanieSeq = 0

// VOLTEO (Pokaż na mapie): nazwa leada z ?lead=, odczytana raz przy montowaniu.
// Dopóki jest ustawiona, mapa NIE robi fitBounds na całość (nadpisałoby
// centrowanie na leadzie), a po pierwszym skupieniu (albo błędzie) cel jest
// czyszczony, razem z parametrem w URL, żeby odświeżenie strony ani cofnięcie
// nie centrowały mapy drugi raz.
const celMapy = ref(odczytajCelMapy(route.query))
let daneWczytane = false
let fallbackCeluWolany = false

// Fallback dla leada spoza bieżących filtrów widoku: ten sam endpoint co mapa,
// zawężony do jednej nazwy (zachowuje uprawnienia roli i filtr custom_lat != 0).
const celResource = createResource({ url: 'crm.api.volteo_leady.mapa' })

// Parametr czyścimy przez history.replaceState, NIE przez router.replace: App.vue
// ma <router-view :key="$route.fullPath">, więc każda zmiana query montowałaby
// stronę od nowa (nowa mapa, fitBounds na całość, utrata dymka i panelu).
function zakonczCel() {
  celMapy.value = null
  window.history.replaceState(
    window.history.state,
    '',
    adresBezCelu(window.location.href),
  )
}

// VOLTEO (issue #100): odpytanie mapy dopiero PO tym, jak Tabela skończy
// własne odświeżenie z nowymi filtrami (.data, nie .params) - patrz
// docstring pliku po pełne wyjaśnienie wyścigu, którego to unika.
// `immediate: true`, żeby pierwsze wejście na widok Mapa (zanim Tabela w
// ogóle zdąży coś załadować) też odpytało od razu, z filtrami, jakie
// ViewControls ustawiło synchronicznie przy tworzeniu zasobu `list`.
watch(
  () => props.list.data,
  () => {
    // VOLTEO (fix wyscigu): świeżo utworzony/jeszcze nieodpytany zasób `list`
    // ma `list.params` == null (frappe-ui resources.js: `params: null` w
    // stanie początkowym, ustawiane dopiero synchronicznie na starcie
    // pierwszego fetch()/reload()) - w tym oknie zapytanie do mapa() poszłoby
    // z pustymi filters/default_filters, czyli TYM SAMYM źródłem dwóch
    // zbędnych zapytań opisanych wyżej. Pomijamy submit, dopóki `list.params`
    // nie istnieje. To NIGDY nie blokuje prawdziwego pierwszego wejścia na
    // Mapę z już załadowaną Tabelą: skoro `list.data` jest wypełnione, to
    // `list.params` musiało już zostać ustawione synchronicznie PRZED tymi
    // danymi (ten sam fetch() ustawia najpierw .params, potem, po odpowiedzi,
    // .data) - `immediate: true` powyżej nadal odpytuje od razu w tym
    // przypadku, tak jak dotychczas.
    if (!props.list.params) return

    const tenZadanieSeq = ++zadanieSeq
    mapaResource.submit(
      {
        filters: JSON.stringify(props.list.params?.filters || {}),
        default_filters: JSON.stringify(props.list.params?.default_filters || {}),
      },
      {
        onSuccess: (data) => {
          if (tenZadanieSeq !== zadanieSeq) return // spóźniona odpowiedź, nowsze zadanie już w locie
          stan.leady = data || []
          blad.value = ''
          // Po tym przypisaniu watch(leadyPrzefiltrowane) woła rysujMarkery(),
          // które przez skupNaCelu() uruchomi fallback, gdy celu nie ma w danych.
          daneWczytane = true
        },
        onError: (err) => {
          if (tenZadanieSeq !== zadanieSeq) return
          blad.value = extractErrorMessage(err) || __('Nie udało się wczytać leadów z mapy')
        },
      },
    )
  },
  { immediate: true },
)

const initialLoading = computed(() => mapaResource.loading && !mapaResource.data)

// Precedent: DokumentyLista.vue's extractErrorMessage() - call()/createResource
// throw an error whose Polish server message lives in err.messages[0], not
// under _server_messages/exception.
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

// --- Kolory statusów -----------------------------------------------------------

const BRAK_STATUSU = __('(brak)')

// Leaflet rysuje na <canvas> - potrzebuje realnego koloru CSS, nie klasy
// Tailwind. Mapa nazwa->hex odpowiada w przybliżeniu odcieniowi, jaki
// parseColor() (utils/index.js) generuje dla statusów w reszcie CRM (-600,
// poza gray/green -700 i black -> ink-gray-9) - piny są więc spójne
// kolorystycznie z badge'ami/przyciskami statusów gdzie indziej w appce.
const HEX_PO_NAZWIE_KOLORU = {
  black: '#18181b',
  gray: '#374151',
  blue: '#2563eb',
  green: '#15803d',
  red: '#dc2626',
  pink: '#db2777',
  orange: '#ea580c',
  amber: '#d97706',
  yellow: '#ca8a04',
  cyan: '#0891b2',
  teal: '#0d9488',
  violet: '#7c3aed',
  purple: '#9333ea',
}

function kolorStatusu(status) {
  const parsed = getLeadStatus(status)?.color
  const nazwa = colorNameFromParsed(parsed)
  return HEX_PO_NAZWIE_KOLORU[nazwa] || HEX_PO_NAZWIE_KOLORU.gray
}

// --- Ustawienia mapy: kolor pinezek + pola dymku (issue #101) --------------------

// "Kolor pinezek według": Status CC (domyślny, jak dotąd) / Handlowiec
// (lead_owner) / CC (custom_cc). Wybór zapamiętany w localStorage, żeby CC
// nie musiał ustawiać go po każdym wejściu na mapę.
const trybKolorowania = ref(wczytajTrybKolorowania())
watch(trybKolorowania, (tryb) => {
  zapiszTrybKolorowania(tryb)
  rysujMarkery()
})

// "Klastrowanie przy oddaleniu" (issue #101): grupuje pinezki w klastry
// przy niskim zoomie (L.markerClusterGroup zamiast L.featureGroup) - ważne
// przy ~9900 pinezkach dla admina, mniej istotne dla CC/handlowca z
// kilkudziesięcioma. Domyślnie włączone. Przełączenie w locie przebudowuje
// TYLKO warstwę Leafleta (przebudujWarstwe), dane z API zostają w pamięci -
// bez ponownego odpytania serwera.
const klastrowanie = ref(wczytajKlastrowanie())
watch(klastrowanie, (wlaczone) => {
  zapiszKlastrowanie(wlaczone)
  przebudujWarstwe()
})

// `custom_cc` jest na permlevel 2 -- `frappe.get_list` w mapa() wycina go z
// odpowiedzi dla ról bez odczytu (Volteo D2D Sales). Gdy klucza nie ma w
// ogóle w danych, opcja "CC" znika z selecta zamiast pokazywać tryb, który
// zawsze koloruje wszystko na szaro.
const czyCcDostepne = computed(() => poleObecneWDanych(stan.leady, 'custom_cc'))

const opcjeKolorowania = computed(() => {
  const opcje = [
    { label: __('Status CC'), value: 'status' },
    { label: __('Handlowiec'), value: 'handlowiec' },
  ]
  if (czyCcDostepne.value) opcje.push({ label: 'CC', value: 'cc' })
  return opcje
})

// Serwer wycofał opcję spod nóg (rola się zmieniła / dane odświeżone) --
// cofamy do domyślnego trybu zamiast zostawiać "cc" wybrane na zawsze na szaro.
watch(czyCcDostepne, (dostepne) => {
  if (!dostepne && trybKolorowania.value === 'cc') {
    trybKolorowania.value = 'status'
  }
})

function kolorLeada(lead) {
  if (trybKolorowania.value === 'handlowiec') {
    return lead.lead_owner ? kolorDlaUzytkownika(lead.lead_owner) : KOLOR_BRAK
  }
  if (trybKolorowania.value === 'cc') {
    return lead.custom_cc ? kolorDlaUzytkownika(lead.custom_cc) : KOLOR_BRAK
  }
  return kolorStatusu(lead.status)
}

// Legenda nad mapą: tylko dla Handlowiec/CC -- tryb Status ma już swoją
// legendę w chipach filtrów statusu (statusyZListy powyżej), powtarzanie
// jej tutaj byłoby zbędne. Liczona z leadów PO filtrach, żeby liczniki
// odpowiadały temu, co faktycznie widać na mapie.
const legendaAktywna = computed(() => {
  if (trybKolorowania.value === 'status') return []
  return legenda(leadyPrzefiltrowane.value, trybKolorowania.value, {
    brakEtykiety: BRAK_STATUSU,
  })
})

function etykietaLegendy(klucz) {
  if (klucz === BRAK_STATUSU) return BRAK_STATUSU
  return getUser(klucz).full_name || klucz
}

// "Pola w dymku pinezki": cztery pola opcjonalne, zapamiętane w localStorage.
// Tytuł/miasto/status w dymku zostają zawsze widoczne (to nie są pola z tej
// listy w issue, tylko podstawowa tożsamość pinezki).
const ustawieniaDymka = reactive(wczytajUstawieniaDymka())
watch(ustawieniaDymka, (wartosc) => zapiszUstawieniaDymka({ ...wartosc }), { deep: true })

// --- Filtry (chipy widoczności statusów) ----------------------------------------

const statusyZListy = computed(() => {
  const liczniki = new Map()
  for (const lead of stan.leady) {
    const status = lead.status || BRAK_STATUSU
    liczniki.set(status, (liczniki.get(status) || 0) + 1)
  }
  return [...liczniki.entries()]
    .map(([status, liczba]) => ({ status, liczba }))
    .sort((a, b) => b.liczba - a.liczba)
})

// Zbiór statusów WYŁĄCZONYCH przez użytkownika (ops#113), nie AKTYWNYCH.
// Domyślnie pusty -- lead jest widoczny, dopóki jego status nie zostanie
// wyłączony ręcznie kliknięciem chipa. To LOKALNY (nieserwerowy) przełącznik
// widoczności pinezek na tej mapie -- w odróżnieniu od Filter/QuickFilterField
// w ViewControls, który steruje tym, JAKIE leady w ogóle przychodzą z serwera
// (issue #100). Zobacz komentarz w mapaFiltry.js po pełne wyjaśnienie,
// dlaczego poprzednia (odwrotna) semantyka gubiła pinezkę po zmianie statusu
// z panelu "Szybki podgląd".
const wylaczoneStatusy = ref(new Set())

function toggleStatus(status) {
  const next = new Set(wylaczoneStatusy.value)
  if (next.has(status)) {
    next.delete(status)
  } else {
    next.add(status)
  }
  wylaczoneStatusy.value = next
}

const leadyPrzefiltrowane = computed(() => {
  const filtry = { wylaczone: wylaczoneStatusy.value }
  return stan.leady.filter((lead) => widocznyLead(lead, filtry, BRAK_STATUSU))
})

watch(leadyPrzefiltrowane, () => rysujMarkery())

// Kategorie handlowców (ops#393): okręgi terenów, filtr pigułką, legenda.
const { aktywna: aktywnaKategoria, widoczne: kategorieWidoczne, tereny } = useKategoriaFiltr()
// Przygaszone tylko gdy pigułka włączona, pin niesie klucz _kategoria (handlowiec go nie dostaje)
// i żadna z kategorii leada (`_kategorie`, ops#406) nie jest wybrana.
function przygaszonyLead(lead) {
  return (
    aktywnaKategoria.value.length > 0 &&
    '_kategoria' in lead &&
    !(lead._kategorie || []).some((k) => aktywnaKategoria.value.includes(k))
  )
}

// --- Panel "Szybki podgląd" (issue #97, L08) ------------------------------

const wybranyLead = ref(null)

// Powiększenie pinezki wybranego leada (issue z klik-testu b62, pozycja 9):
// styl leży TEŻ tutaj, nie tylko w rysujMarkery(), bo watch(leadyPrzefiltrowane, ...)
// i inne przebudowy warstwy (patrz niżej) wołają rysujMarkery() na każdą
// zmianę danych/trybu/klastrowania -- gdyby styl "wybrany" żył wyłącznie w
// click handlerze, kolejna przebudowa zgubiłaby go bez zmiany wybranyLead.
// Porównanie po `name`, nie po referencji: patchujLeada() podmienia obiekt
// leada w stan.leady na NOWY (immutability), więc stary===nowy byłoby zawsze
// false mimo że to wciąż ten sam lead.
watch(wybranyLead, (nowy, stary) => {
  if (stary) ustawStylWybranego(stary.name, false)
  if (nowy) ustawStylWybranego(nowy.name, true)
})

// Immutable patch (coding-style.md: nowe obiekty, nie mutacja) -- panel
// emituje tylko status i/lub lead_owner (jedyne pola, po ktorych mapa
// przebarwia/filtruje pinezke), wiec merge'ujemy wylacznie te dwa klucze,
// jesli sa obecne w patchu.
function patchujLeada(patch) {
  if (!patch?.name) return
  const idx = stan.leady.findIndex((lead) => lead.name === patch.name)
  if (idx === -1) return

  const zaktualizowany = { ...stan.leady[idx] }
  if (Object.hasOwn(patch, 'status')) zaktualizowany.status = patch.status
  if (Object.hasOwn(patch, 'lead_owner')) {
    zaktualizowany.lead_owner = patch.lead_owner
  }

  stan.leady = [
    ...stan.leady.slice(0, idx),
    zaktualizowany,
    ...stan.leady.slice(idx + 1),
  ]

  if (wybranyLead.value?.name === patch.name) {
    wybranyLead.value = zaktualizowany
  }
}

// --- Mikro-jitter deterministyczny ---------------------------------------------

// Piny z tego samego kodu pocztowego geokodują się na (prawie) identyczne
// współrzędne i inaczej stałyby jeden na drugim. Hash nazwy leada (stabilny
// identyfikator, np. CRM-LEAD-2026-00123) daje deterministyczne przesunięcie:
// ten sam lead zawsze ląduje w tym samym miejscu między przeładowaniami.
// `hashString` (issue #101) przeniesiony do utils/mapaKolory.js, żeby
// kolorowanie wg użytkownika mogło użyć tego samego algorytmu.

// Issue #102: jitter ma sens tylko tam, gdzie wiele leadów faktycznie dzieli
// JEDEN punkt - centroid kodu pocztowego (dokładność "kod"), albo brak
// dokładnego geokodu w ogóle (dokładność "brak", albo pusta/nieustawiona,
// gdy skrypt schematu jeszcze nie poszedł albo lead nie był jeszcze
// przetworzony wsadem). Pin geokodowany po prawdziwym adresie ("adres") albo
// po samej ulicy ("ulica") ma już własną, w praktyce unikalną współrzędną -
// jitter przesunąłby go z prawdziwej lokalizacji bez żadnego powodu.
const JITTER_DEG = 0.005
const DOKLADNOSCI_Z_JITTEREM = new Set(['kod', 'miejscowosc', 'brak', ''])

function potrzebujeJitteru(dokladnosc) {
  return DOKLADNOSCI_Z_JITTEREM.has(dokladnosc || '')
}

function jitterOffset(name, sol) {
  const h = hashString(`${name}:${sol}`)
  // h jest 32-bit signed; % 2000 daje -1999..1999, normalizacja do [-1, 1).
  return ((h % 2000) / 2000) * JITTER_DEG
}

// --- Leaflet ---------------------------------------------------------------------

let L = null
let mapInstance = null
let markerLayer = null
let terenLayer = null
// Narysowane okręgi terenów (do podpisu pod kursorem, ops#408) i pinezki handlowców.
let narysowaneTereny = []
let pinezkiHandlowcow = []
let dopasowanoWidok = false
// Nazwa leada -> { marker, lead }, przebudowywana przy każdym rysujMarkery().
// Pozwala ustawStylWybranego() zmienić styl JEDNEGO markera in-place (klik
// w inną pinezkę, zamknięcie panelu) bez przebudowy całej warstwy.
let markeryPoNazwie = new Map()
// Ciemna obwódka i środek znaku pinezki handlowca (ops#408), czytelna na jasnych kafelkach mapy.
const KOLOR_OBWODKI_HANDLOWCA = '#1f2937'
// Podklasa L.CircleMarker rysująca pinezkę (patrz utworzKlasePinezki niżej) --
// tworzona raz, dopiero gdy `L` jest już dostępne (klasa dziedziczy po
// L.CircleMarker, więc nie da się jej zbudować przed leniwym importem).
let PinezkaLeada = null

// Podklasa L.CircleMarker rysująca teardrop-pinezkę zamiast kółka, wciąż
// wektorowa na wspólnym canvasie (preferCanvas: true) -- z ~10 849 leadami
// dla admina L.marker + divIcon/SVG (osobny element DOM na marker) byłby
// zbyt wolny, patrz komentarz na górze pliku o preferCanvas. _updateBounds
// i _containsPoint są nadpisane, bo domyślna geometria CircleMarker to
// symetryczne kółko wokół kotwicy -- pinezka jest wysoka i wąska, z kotwicą
// w czubku, nie w środku główki.
function utworzKlasePinezki(Lref) {
  return Lref.CircleMarker.extend({
    // Prostokąt pikseli musi objąć całą kroplę ORAZ poświatę wybranej
    // pinezki (promień g.poswiataR WOKÓŁ środka główki, czyli sięgającą
    // 3.8r nad kotwicę) -- liczone tak samo dla KAŻDEJ pinezki, wybranej
    // czy nie, żeby _updateBounds nie zależał od tego, które options są
    // akurat aktualne w chwili wywołania (setStyle zmienia _radius PRZED
    // przeliczeniem bounds, patrz komentarz przy ustawStylWybranego niżej).
    // Bez zapasu na poświatę Canvas.js przy częściowym przerysowaniu
    // (_redrawBounds, patrz _extendRedrawBounds w Canvas.js) obcinał
    // poświatę do prostokąta (płaskie krawędzie zamiast koła) i zostawiał
    // fuksjowe resztki po odznaczeniu, bo obszar poza starym _pxBounds nigdy
    // nie był czyszczony.
    _updateBounds: function () {
      const r = this._radius
      const w = this._clickTolerance()
      const g = geometriaPinezki(r)
      const polSzerokosc = Math.max(r, g.poswiataR) + w
      this._pxBounds = new Lref.Bounds(
        this._point.subtract([polSzerokosc, -g.srodekY + g.poswiataR + w]),
        this._point.add([polSzerokosc, w]),
      )
    },
    // Trafienie kursora/kliknięcia: główka (koło) albo trzon (zwężający się
    // od środka główki do czubka pas) -- przybliżenie kształtu kropli,
    // wystarczające jako tolerancja kliknięcia/hover. Obszar poświaty
    // celowo NIE jest klikalny -- to tylko wizualne wyróżnienie, hit-area
    // zostaje jak dotąd.
    _containsPoint: function (p) {
      const r = this._radius + this._clickTolerance()
      const g = geometriaPinezki(this._radius)
      const srodek = this._point.add([0, g.srodekY])
      if (p.distanceTo(srodek) <= r) return true
      const dy = p.y - srodek.y
      if (dy < 0 || dy > -g.srodekY) return false
      const polSzer = r * (1 - dy / -g.srodekY)
      return Math.abs(p.x - this._point.x) <= Math.max(polSzer, 2)
    },
    // Rysowanie na canvasie: ścieżka kropli (sciezkaPinezki) plus
    // wypełnienie/obwódka przez ten sam _fillStroke co reszta warstw
    // wektorowych Leafleta, plus biała kropka w środku główki na wierzchu.
    // Poświata (halo) tylko dla wybranej pinezki (options.wybrany, ustawiane
    // przez stylPinezki), żeby wyróżniała się nawet na gęsto upakowanej
    // mapie po przeniesieniu wzroku na panel "Szybki podgląd" i z powrotem.
    // Promień poświaty (g.poswiataR) MUSI być tym samym polem, którego
    // używa _updateBounds wyżej -- inaczej odkrywamy dokładnie ten sam błąd
    // przycinania od nowa przy następnej zmianie geometrii.
    _updatePath: function () {
      const renderer = this._renderer
      if (!renderer._drawing || this._empty()) return
      const ctx = renderer._ctx
      const p = this._point
      const r = Math.max(Math.round(this._radius), 1)
      const g = geometriaPinezki(r)

      if (this.options.wybrany) {
        ctx.beginPath()
        ctx.arc(p.x, p.y + g.srodekY, g.poswiataR, 0, Math.PI * 2, false)
        ctx.fillStyle = KOLOR_WYBRANEJ
        ctx.globalAlpha = 0.25
        ctx.fill()
      }

      sciezkaPinezki(ctx, p.x, p.y, r)
      renderer._fillStroke(ctx, this)

      ctx.globalAlpha = 1
      kropkaPinezki(ctx, p.x, p.y, r)
      ctx.fillStyle = KOLOR_OBWODKI
      ctx.fill()

      // Pinezka handlowca (ops#408): większa biała kropka z ciemnym środkiem,
      // inna niż pełna biała kropka pinów leadów.
      if (this.options.handlowiec) {
        ctx.beginPath()
        ctx.arc(p.x, p.y + g.srodekY, g.kropkaR * 1.5, 0, Math.PI * 2, false)
        ctx.fillStyle = KOLOR_OBWODKI
        ctx.fill()
        ctx.beginPath()
        ctx.arc(p.x, p.y + g.srodekY, g.kropkaR * 0.8, 0, Math.PI * 2, false)
        ctx.fillStyle = KOLOR_OBWODKI_HANDLOWCA
        ctx.fill()
      }
    },
  })
}

async function initMap() {
  if (!L) {
    await import('leaflet/dist/leaflet.css')
    // leaflet.markercluster CSS (spiderfy/coverage) - ikona samego klastra
    // jest własna (ikonaKlastra, divIcon na tokenach Tailwind), ale te dwa
    // arkusze niosą pozostałe style pluginu (np. nogi "spiderfy").
    await import('leaflet.markercluster/dist/MarkerCluster.css')
    await import('leaflet.markercluster/dist/MarkerCluster.Default.css')
    const leafletModule = await import('leaflet')
    L = leafletModule.default ?? leafletModule
    // Wzorzec identyczny jak leaflet-draw w Controls/GeolocationControl.vue:
    // plugin dołącza się efektem ubocznym do tego samego singletona L, więc
    // import dopiero PO przypisaniu L.
    await import('leaflet.markercluster')
    PinezkaLeada = utworzKlasePinezki(L)
  }

  mapInstance = L.map(mapId, { preferCanvas: true }).setView([52.0, 19.3], 6)

  // TYLKO warstwa OSM (Stadia wymaga klucza na niedev domenach - nie używać).
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution:
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(mapInstance)
  dodajPodzialke(L, mapInstance)

  // Warstwa terenów dodana PRZED markerami; dodatkowo rysujTereny() robi bringToBack.
  terenLayer = L.featureGroup().addTo(mapInstance)
  markerLayer = utworzWarstweMarkerow().addTo(mapInstance)

  mapInstance.on('mousemove', pokazPodpisTerenu)
  mapInstance.on('mouseout dragstart zoomstart', () => {
    podpisTerenu.value = null
  })
  mapInstance.on('zoomend moveend', () => setTimeout(pinezkiHandlowcowNaWierzch, 0))

  rysujTereny()
  rysujMarkery()
}

// Okręgi terenów i pinezki handlowców (ops#393, #408). Okręgi: Nie umawiać,
// Standard, Priorytet (Priorytet na wierzchu), wszystkie pod pinami leadów
// (bringToBack). Pinezki handlowców są nad pinami leadów (bringToFront).
// Wspólny canvas rysuje warstwy w kolejności dodania.
function rysujTereny() {
  if (!L || !mapInstance || !terenLayer) return
  terenLayer.clearLayers()
  const aktywna = aktywnaKategoria.value
  const kolejnosc = ['Nie umawiać', 'Standard', 'Priorytet']
  const lista = tereny.value
    .filter((t) => t.lat != null && t.lng != null && kolorKategorii(t.kategoria))
    .filter((t) => !aktywna.length || aktywna.includes(t.kategoria))
    .sort((a, b) => kolejnosc.indexOf(a.kategoria) - kolejnosc.indexOf(b.kategoria))
  const okregi = []
  const pinezki = []
  narysowaneTereny = []
  for (const t of lista) {
    const { wypelnienie, obwodka } = kolorKategorii(t.kategoria)
    const srodek = [Number(t.lat), Number(t.lng)]
    okregi.push(
      L.circle(srodek, {
        radius: Number(t.promien_km) * 1000,
        color: obwodka,
        weight: 2,
        opacity: 1,
        fillColor: wypelnienie,
        fillOpacity: 0.45,
        interactive: false,
      }),
    )
    narysowaneTereny.push({
      srodek: L.latLng(srodek),
      promienM: Number(t.promien_km) * 1000,
      nazwa: t.full_name,
      kategoria: t.kategoria,
    })
    // Pinezka handlowca: ten sam kształt co pin leada, ok. 1,8 razy większa, ciemna
    // obwódka, kolor kategorii.
    pinezki.push(
      new PinezkaLeada(srodek, {
        radius: Math.round(STYL_PINEZKI.radius * 1.8),
        color: KOLOR_OBWODKI_HANDLOWCA,
        weight: 3,
        fillColor: wypelnienie,
        fillOpacity: 1,
        handlowiec: true,
      }).bindTooltip(`${t.full_name}, ${t.kategoria}`, {
        direction: 'top',
        offset: L.point(0, geometriaPinezki(Math.round(STYL_PINEZKI.radius * 1.8)).srodekY - 11),
      }),
    )
  }
  okregi.forEach((l) => l.addTo(terenLayer))
  pinezki.forEach((l) => l.addTo(terenLayer))
  for (const l of [...okregi].reverse()) l.bringToBack()
  pinezkiHandlowcow = pinezki
  pinezkiHandlowcowNaWierzch()
}

// Pinezki handlowców nad pinami leadów, także tymi, które markercluster dorysuje
// po zoomie lub przesunięciu (wspólny canvas rysuje w kolejności dodania).
function pinezkiHandlowcowNaWierzch() {
  for (const p of pinezkiHandlowcow) p.bringToFront()
}

// Podpis pod kursorem: pełne nazwy handlowców, w których okręgach leży kursor
// (Priorytet, Standard, Nie umawiać). Liczony z pozycji kursora, bo okręgi są
// `interactive: false` i nie blokują klików w piny.
const podpisTerenu = ref(null)
function pokazPodpisTerenu(e) {
  const trafione = narysowaneTereny
    .filter((t) => mapInstance.distance(e.latlng, t.srodek) <= t.promienM)
    .sort((a, b) => KATEGORIE.indexOf(a.kategoria) - KATEGORIE.indexOf(b.kategoria))
  podpisTerenu.value = trafione.length
    ? { x: e.containerPoint.x, y: e.containerPoint.y, nazwy: trafione.map((t) => t.nazwa) }
    : null
}

watch([tereny, aktywnaKategoria, kategorieWidoczne], () => {
  rysujTereny()
  rysujMarkery()
})

// Warstwa markerów zależna od ustawienia "Klastrowanie przy oddaleniu":
// L.markerClusterGroup gdy włączone, zwykły L.featureGroup jak dotąd gdy
// wyłączone. L.circleMarker (wektor na canvasie) działa w obu - markercluster
// wymaga tylko getLatLng(), którą circleMarker implementuje.
function utworzWarstweMarkerow() {
  if (klastrowanie.value) {
    return L.markerClusterGroup({
      chunkedLoading: true,
      disableClusteringAtZoom: 13,
      spiderfyOnMaxZoom: true,
      showCoverageOnHover: false,
      maxClusterRadius: 60,
      iconCreateFunction: ikonaKlastra,
    })
  }
  return L.featureGroup()
}

// Ikona klastra: divIcon na tokenach semantycznych frappe-ui (dopasowanie do
// ciemnego motywu), nie domyślny zielono-żółty styl pluginu - domyślny
// className pluginu ('marker-cluster*') celowo pominięty, więc
// MarkerCluster.Default.css nie nadpisuje wyglądu.
function ikonaKlastra(cluster) {
  const liczba = cluster.getChildCount()
  const rozmiar =
    liczba < 10 ? 'h-8 w-8 text-xs' : liczba < 100 ? 'h-10 w-10 text-sm' : 'h-12 w-12 text-base'
  return L.divIcon({
    html: `<div class="flex ${rozmiar} items-center justify-center rounded-full border-2 border-outline-gray-3 bg-surface-gray-3 font-semibold text-ink-gray-9 shadow-md">${liczba}</div>`,
    // Nadpisuje domyślny className opcji divIcon ('leaflet-div-icon', tło
    // #fff + obramowanie w leaflet.css) - bez tego wewnętrzny div dostawałby
    // sprzeczne białe tło spod spodu.
    className: 'volteo-mapa-klaster',
    iconSize: L.point(40, 40, true),
  })
}

// Przełączenie klastrowania w locie (watch(klastrowanie, ...) wyżej): usuwa
// starą warstwę z mapy, tworzy nową wg aktualnego ustawienia i rysuje z
// danych już w pamięci (stan.leady) - bez ponownego zapytania do serwera.
// rysujMarkery() zawsze robi clearLayers()+odtwarza WSZYSTKIE markery od
// zera (już tak działało dla zmiany trybu kolorowania), więc nie trzeba
// clusterGroup.refreshClusters() - jest teraz dokładnie jeden marker, na
// którym robimy setStyle in-place: wybrany lead (patrz ustawStylWybranego
// i watch(wybranyLead, ...) wyżej), stylowany od razu wewnątrz
// rysujMarkery() poniżej, żeby przebudowa nie gubiła powiększenia.
function przebudujWarstwe() {
  if (!L || !mapInstance) return
  if (markerLayer) {
    mapInstance.removeLayer(markerLayer)
  }
  markerLayer = utworzWarstweMarkerow().addTo(mapInstance)
  rysujMarkery()
  rysujTereny()
}

function rysujMarkery() {
  if (!L || !mapInstance || !markerLayer) return

  markerLayer.clearLayers()
  markeryPoNazwie.clear()

  for (const lead of leadyPrzefiltrowane.value) {
    const jitter = potrzebujeJitteru(lead.custom_geo_dokladnosc)
    const lat = Number(lead.custom_lat) + (jitter ? jitterOffset(lead.name, 'lat') : 0)
    const lng = Number(lead.custom_lng) + (jitter ? jitterOffset(lead.name, 'lng') : 0)
    if (!isFinite(lat) || !isFinite(lng)) continue

    const kolor = kolorLeada(lead)
    const wybrany = lead.name === wybranyLead.value?.name
    const marker = new PinezkaLeada([lat, lng], stylPinezki(kolor, wybrany, przygaszonyLead(lead)))
    // Dymek nad główką, nie na czubku pinezki -- direction 'top' domyślnie
    // stawia dolną krawędź dymku dokładnie na kotwicy (czubku), a główka
    // pinezki jest NAD kotwicą, więc bez dodatkowego przesunięcia dymek
    // nachodziłby na główkę. Offset odpowiada pełnej wysokości pinezki
    // (geometriaPinezki().wysokosc), patrz komentarz przy geometriaPinezki.
    marker.bindTooltip(() => budujDymek(lead), {
      direction: 'top',
      offset: L.point(0, geometriaPinezki(STYL_PINEZKI.radius).srodekY - STYL_PINEZKI.radius),
      // className: przelacza tlo/obramowanie/strzalke dymku na tokeny
      // motywu, patrz blok <style> na koncu pliku.
      className: 'volteo-mapa-dymek',
      // VOLTEO (Trasa w dymku): dymek musi byc klikalny (link "Trasa").
      interactive: true,
    })
    zatrzymajDymekPodKursorem(marker)
    marker.on('click', () => {
      wybranyLead.value = lead
    })
    marker.addTo(markerLayer)
    markeryPoNazwie.set(lead.name, { marker, lead })
    if (wybrany) marker.bringToFront()
  }

  pinezkiHandlowcowNaWierzch()
  skupNaCelu()
  dopasujWidokDoPinezek()
}

// VOLTEO (Pokaż na mapie): dopasowanie widoku do wszystkich pinezek, wydzielone
// z rysujMarkery(), bo musi się wykonać także po NIEUDANYM celu ?lead= (patrz
// pokazBladCelu): dopóki cel był w toku, fitBounds był pominięty, a po błędzie
// nikt inny nie dopasowałby widoku i mapa zostałaby na domyślnej Europie.
function dopasujWidokDoPinezek() {
  if (!mapInstance || !markerLayer) return
  if (!dopasowanoWidok && !celMapy.value && leadyPrzefiltrowane.value.length) {
    const bounds = markerLayer.getBounds()
    if (bounds.isValid()) {
      mapInstance.fitBounds(bounds, { padding: [20, 20] })
    }
    dopasowanoWidok = true
  }
}

// VOLTEO (Pokaż na mapie): centruje mapę na leadzie z ?lead=, zaznacza go
// (pinezka powiększona, panel "Szybki podgląd") i otwiera dymek. Współrzędne
// bierzemy z MARKERA, nie z surowych custom_lat/lng, bo pinezki o niedokładnym
// geokodzie mają jitter. zoomToShowLayer (markercluster) rozbija klaster, w
// którym lead siedzi, zanim ustawimy widok; bez klastrowania wystarczy setView.
function skupNaCelu() {
  if (!celMapy.value || !mapInstance) return
  const wpis = markeryPoNazwie.get(celMapy.value)
  if (!wpis) {
    if (daneWczytane && !fallbackCeluWolany) pobierzCelFallbackiem()
    return
  }

  wybranyLead.value = wpis.lead
  const ustawWidok = () => {
    mapInstance.setView(wpis.marker.getLatLng(), ZOOM_CELU)
    wpis.marker.openTooltip()
  }
  if (typeof markerLayer.zoomToShowLayer === 'function') {
    markerLayer.zoomToShowLayer(wpis.marker, ustawWidok)
  } else {
    ustawWidok()
  }
  dopasowanoWidok = true
  zakonczCel()
}

function pokazBladCelu(err) {
  blad.value =
    (err && extractErrorMessage(err)) ||
    __('Nie można pokazać leada na mapie: brak współrzędnych albo brak dostępu')
  zakonczCel()
  dopasujWidokDoPinezek()
}

function pobierzCelFallbackiem() {
  fallbackCeluWolany = true
  celResource.submit(
    { filters: JSON.stringify({ name: celMapy.value }), default_filters: '{}' },
    {
      onSuccess: (data) => {
        const wiersz = (data || []).find((lead) => lead.name === celMapy.value)
        if (!wiersz) {
          pokazBladCelu(null)
          return
        }
        if (!stan.leady.some((lead) => lead.name === wiersz.name)) {
          // Przerysowanie przez watch(leadyPrzefiltrowane) -> rysujMarkery()
          // -> skupNaCelu() już z markerem tego leada.
          stan.leady = [...stan.leady, wiersz]
        } else {
          // Jest w danych, ale odfiltrowany lokalnie chipem statusu.
          pokazBladCelu(null)
        }
      },
      onError: (err) => pokazBladCelu(err),
    },
  )
}

// Styl "wybrany" na jednej pinezce, in-place, bez przebudowy warstwy (klik w
// inną pinezkę, zamknięcie panelu przyciskiem X albo Escape -- oba robią
// wybranyLead = null w komponencie nadrzędnym patrz watch(wybranyLead, ...)
// wyżej). Brak wpisu w mapie jest normalny: lead odfiltrowany albo bez
// współrzędnych po prostu nie ma markera.
function ustawStylWybranego(nazwa, wybrany) {
  const wpis = markeryPoNazwie.get(nazwa)
  if (!wpis) return
  wpis.marker.setStyle(stylPinezki(kolorLeada(wpis.lead), wybrany, przygaszonyLead(wpis.lead)))
  if (wybrany) wpis.marker.bringToFront()
}

// VOLTEO (Trasa w dymku): domyslnie Leaflet zamyka dymek na 'mouseout'
// markera (Layer._initTooltipInteractions: mouseout -> closeTooltip), wiec
// przejscie kursorem z pinezki na dymek (interactive: true) zamykalo go,
// zanim dalo sie kliknac link. Zamiast tego zdejmujemy domyslny handler i
// zamykamy z krotkim opoznieniem; wejscie kursora na dymek anuluje
// zamkniecie, a zjazd z dymku zamyka go (tez z opoznieniem, zeby wrocic na
// pinezke). Zamkniecie nie rusza dymku otwartego przez openTooltip() w
// skupNaCelu() poza hoverem: ten sam timer, ale odpala sie tylko po mouseout.
const OPOZNIENIE_ZAMKNIECIA_DYMKU_MS = 250
function zatrzymajDymekPodKursorem(marker) {
  let timer = null
  const anuluj = () => {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }
  const zamknijPozniej = () => {
    anuluj()
    timer = setTimeout(() => {
      timer = null
      marker.closeTooltip()
    }, OPOZNIENIE_ZAMKNIECIA_DYMKU_MS)
  }
  marker.off('mouseout', marker.closeTooltip, marker)
  marker.on('mouseover', anuluj)
  marker.on('mouseout', zamknijPozniej)
  marker.on('remove', anuluj)
  const dymek = marker.getTooltip()
  dymek.on('add', () => {
    // Zdarzenia DOM interaktywnego dymku Leaflet przekazuje jako zdarzenia
    // samej warstwy Tooltip.
    dymek.on('mouseover', anuluj)
    dymek.on('mouseout', zamknijPozniej)
  })
  dymek.on('remove', () => {
    anuluj()
    dymek.off('mouseover', anuluj)
    dymek.off('mouseout', zamknijPozniej)
  })
}

// Dymek pinezki (hover, Leaflet Tooltip), uklad D -- decyzja wlasciciela
// 2026-09-25 (plan "Dymek pinezki na mapie leadow: uklady danych").
// Naglowek: nazwisko leada plus pigulka statusu w kolorze statusu, w
// jednej linii. Pod spodem miasto, potem (gdy termin jest ustawiony)
// ramka z ikona kalendarza i terminem spotkania, a na koncu siatka 2
// kolumn na zrodlo/status zrodla/produkty. Checkboxy z popovera ustawien
// (ustawieniaDymka) tylko chowaja komorki siatki i ramke terminu --
// naglowek i miasto sa zawsze widoczne, to podstawowa tozsamosc pinezki.
// Gdy w siatce zostaje dokladnie jedna komorka, rozciaga sie na obie
// kolumny; gdy zero, siatka w ogole sie nie pojawia. formatujTermin()
// zostaje jak w item #31 (polski skrot dnia/miesiaca, godzina 24h) --
// dayjsLocal() z frappe-ui zamienia surowy Datetime z serwera na lokalna
// strefe, zanim formatujTermin() sparsuje to na polski zapis.
// Budowane przez DOM (nie string HTML) - bezpieczne wobec lead_name z
// dowolna trescia i nie wymaga v-html.
function budujDymek(lead) {
  const container = document.createElement('div')
  container.className = 'flex flex-col gap-1.5'

  const header = document.createElement('div')
  header.className = 'flex items-center gap-2 whitespace-nowrap'

  const title = document.createElement('div')
  title.className = 'min-w-0 flex-1 truncate text-sm font-medium text-ink-gray-9'
  title.textContent = lead.lead_name || lead.name
  header.appendChild(title)

  const pill = document.createElement('span')
  pill.className =
    'inline-flex shrink-0 items-center gap-1.5 rounded-full bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-7'
  const dot = document.createElement('span')
  dot.className = 'h-2 w-2 shrink-0 rounded-full'
  dot.style.backgroundColor = kolorStatusu(lead.status)
  pill.appendChild(dot)
  const statusText = document.createElement('span')
  statusText.textContent = lead.status || BRAK_STATUSU
  pill.appendChild(statusText)
  header.appendChild(pill)

  const przyciskTrasy = budujPrzyciskTrasy(lead)
  if (przyciskTrasy) header.appendChild(przyciskTrasy)

  container.appendChild(header)

  const city = document.createElement('div')
  city.className = 'text-xs text-ink-gray-5'
  city.textContent = lead.custom_install_city || '-'
  container.appendChild(city)

  if (ustawieniaDymka.handlowiec && lead.lead_owner) {
    const rep = document.createElement('div')
    rep.className = 'text-xs text-ink-gray-5'
    rep.textContent = `${__('Handlowiec')}: ${getUser(lead.lead_owner).full_name || lead.lead_owner}`
    container.appendChild(rep)
  }

  if (ustawieniaDymka.terminSpotkania && lead.custom_termin_spotkania) {
    const box = document.createElement('div')
    box.className =
      'flex items-center gap-2 rounded border border-outline-gray-2 px-2 py-1.5 text-sm font-medium text-ink-gray-8'

    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    icon.setAttribute('width', '16')
    icon.setAttribute('height', '16')
    icon.setAttribute('viewBox', '0 0 24 24')
    icon.setAttribute('fill', 'none')
    icon.setAttribute('stroke', 'currentColor')
    icon.setAttribute('stroke-width', '2')
    icon.setAttribute('stroke-linecap', 'round')
    icon.setAttribute('stroke-linejoin', 'round')
    icon.setAttribute('class', 'shrink-0 text-ink-gray-6')

    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    rect.setAttribute('x', '3')
    rect.setAttribute('y', '4')
    rect.setAttribute('width', '18')
    rect.setAttribute('height', '18')
    rect.setAttribute('rx', '2')
    rect.setAttribute('ry', '2')
    icon.appendChild(rect)

    const lineRight = document.createElementNS('http://www.w3.org/2000/svg', 'line')
    lineRight.setAttribute('x1', '16')
    lineRight.setAttribute('y1', '2')
    lineRight.setAttribute('x2', '16')
    lineRight.setAttribute('y2', '6')
    icon.appendChild(lineRight)

    const lineLeft = document.createElementNS('http://www.w3.org/2000/svg', 'line')
    lineLeft.setAttribute('x1', '8')
    lineLeft.setAttribute('y1', '2')
    lineLeft.setAttribute('x2', '8')
    lineLeft.setAttribute('y2', '6')
    icon.appendChild(lineLeft)

    const lineBottom = document.createElementNS('http://www.w3.org/2000/svg', 'line')
    lineBottom.setAttribute('x1', '3')
    lineBottom.setAttribute('y1', '10')
    lineBottom.setAttribute('x2', '21')
    lineBottom.setAttribute('y2', '10')
    icon.appendChild(lineBottom)

    box.appendChild(icon)

    const text = document.createElement('span')
    text.textContent = formatujTermin(
      dayjsLocal(lead.custom_termin_spotkania).format('YYYY-MM-DD HH:mm:ss'),
    )
    box.appendChild(text)

    container.appendChild(box)
  }

  // Kolejnosc komorek siatki (uklad D): zrodlo i status zrodla razem w
  // pierwszym wierszu, oba pola produktow razem w drugim -- inaczej niz
  // w poprzednim ukladzie, gdzie status zrodla siedzial pod produktami.
  // Produkt w procesie dostaje chip akcentowy (bg-surface-gray-4), zeby
  // odroznic sie od zwyklego chipu "Obecne produkty" (bg-surface-gray-3).
  const cells = [
    ustawieniaDymka.zrodlo && [__('Źródło'), lead.custom_import_source, false, false],
    ustawieniaDymka.statusZrodla && [__('Status źródła'), lead.custom_status_zrodla, false, false],
    ustawieniaDymka.produkty && [__('Obecne produkty'), lead.custom_posiadane_produkty, true, false],
    ustawieniaDymka.produkty && [__('Produkt w procesie'), lead.custom_produkt_procesu, true, true],
  ].filter((cell) => cell && cell[1])

  if (cells.length) {
    const grid = document.createElement('div')
    grid.className = 'grid grid-cols-2 gap-x-3 gap-y-2'
    for (const [label, value, tagi, akcent] of cells) {
      const cell = document.createElement('div')
      if (cells.length === 1) cell.className = 'col-span-2'

      const labelEl = document.createElement('div')
      labelEl.className = 'text-[11px] leading-4 text-ink-gray-5'
      labelEl.textContent = label
      cell.appendChild(labelEl)

      const valueEl = document.createElement('div')
      valueEl.className = 'text-xs text-ink-gray-8'
      if (tagi) {
        for (const token of rozbijTagi(value)) {
          const chip = document.createElement('span')
          chip.className = akcent
            ? 'mr-1 inline-block rounded bg-surface-gray-4 px-1 font-medium text-ink-gray-9'
            : 'mr-1 inline-block rounded bg-surface-gray-3 px-1 text-ink-gray-7'
          chip.textContent = token
          valueEl.appendChild(chip)
        }
      } else {
        valueEl.textContent = value
      }
      cell.appendChild(valueEl)
      grid.appendChild(cell)
    }
    container.appendChild(grid)
  }

  return container
}

// VOLTEO (Trasa w dymku): link do trasy Google Maps do prawdziwych
// wspolrzednych leada (nie do pozycji markera z jitterem). Prawdziwy <a
// target=_blank>, wiec dziala tez po tapnieciu na telefonie. Klik nie moze
// dojsc do mapy (disableClickPropagation), a mousedown/dblclick tez nie, zeby
// nie startowac przeciagania mapy spod linku. Budowane przez DOM.
function budujPrzyciskTrasy(lead) {
  const model = modelPrzyciskuTrasy(
    lead,
    __('Lokalizacja przybliżona: środek miejscowości lub kodu pocztowego'),
  )
  if (!model) return null

  const link = document.createElement('a')
  link.href = model.href
  link.target = '_blank'
  link.rel = 'noopener noreferrer'
  link.className =
    'inline-flex shrink-0 items-center gap-1 rounded-full border border-outline-gray-2 bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-7 hover:bg-surface-gray-3 hover:text-ink-gray-9'
  if (model.title) link.title = model.title

  const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  icon.setAttribute('width', '12')
  icon.setAttribute('height', '12')
  icon.setAttribute('viewBox', '0 0 24 24')
  icon.setAttribute('fill', 'none')
  icon.setAttribute('stroke', 'currentColor')
  icon.setAttribute('stroke-width', '2')
  icon.setAttribute('stroke-linecap', 'round')
  icon.setAttribute('stroke-linejoin', 'round')
  icon.setAttribute('class', 'shrink-0')
  // lucide "navigation"
  const polygon = document.createElementNS('http://www.w3.org/2000/svg', 'polygon')
  polygon.setAttribute('points', '3 11 22 2 13 21 11 13 3 11')
  icon.appendChild(polygon)
  link.appendChild(icon)

  const label = document.createElement('span')
  label.textContent = __('Trasa')
  link.appendChild(label)

  L.DomEvent.disableClickPropagation(link)
  // disableClickPropagation tylko oznacza element dla Leaflet; sam DOM-owy click
  // zatrzymujemy tez tutaj (preventDefault NIE, bo link ma sie otworzyc).
  L.DomEvent.on(link, 'click', L.DomEvent.stopPropagation)
  return link
}

function destroyMap() {
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
    markerLayer = null
    terenLayer = null
    narysowaneTereny = []
    pinezkiHandlowcow = []
    podpisTerenu.value = null
  }
}

onMounted(() => initMap())
onBeforeUnmount(() => destroyMap())
</script>
<style>
/* Dymek nad pinezka: leaflet.css daje mu na sztywno biale tlo, a tresc
   (budujDymek) uzywa tokenow frappe-ui, ktore w ciemnym motywie staja sie
   jasne, wiec nazwisko (klasa text-ink-gray-9) bylo bialym tekstem na bialym tle.
   Tlo, obramowanie i strzalka na tych samych tokenach co tresc, wiec dymek
   przelacza sie z motywem. Bez `scoped`: element tworzy Leaflet, nie Vue,
   wiec atrybut data-v by go nie objal.
   Zmienne to gotowe funkcje koloru (oklch(...)), nie trojki RGB - stad
   `var(--token)` wprost, bez owijania w rgb(...) (rgb(var(--token)) jest
   tu nieprawidlowym CSS i cala deklaracja spada). Nazwy zgodne z tym, co
   faktycznie trafia do zbudowanego CSS w tym repo (potwierdzone grepem
   po ../crm/public/frontend/assets/index-*.css): --ink-gray-9 (bez
   przedrostka text-) i --outline-gray-2 istnieja, ale --surface-modal juz
   nie - w tej wersji frappe-ui/Tailwind zaden uzywany komponent go nie
   generuje, wiec zastepuje go --surface-elevation-1 (biale w jasnym,
   oklch(.239 0 0) w ciemnym), ten sam token co tlo panelu w
   KalkulatorTab.vue/KalkulatorCPTab.vue (`background: var(--surface-elevation-1)`)
   i LeadSzybkiPodglad.vue (`bg-surface-elevation-1`).
   Selektor .leaflet-tooltip.volteo-mapa-dymek (dwie klasy), nie sama
   .volteo-mapa-dymek: leaflet.css jest doladowywany dynamicznym importem
   w initMap() (await import('leaflet/dist/leaflet.css')), wiec laduje sie
   do <head> PO stylach tego komponentu, a jego .leaflet-tooltip ma taka
   sama specyficznosc (jedna klasa) jak nasza pojedyncza klasa - przy
   rownej specyficznosci wygrywa regula wstrzyknieta pozniej, czyli
   leaflet.css. Druga klasa w selektorze podbija specyficznosc i wygrywa
   niezaleznie od kolejnosci wstrzykniecia. */
.leaflet-tooltip.volteo-mapa-dymek {
  background-color: var(--surface-elevation-1);
  border-color: var(--outline-gray-2);
  color: var(--ink-gray-9);
  min-width: 260px;
}
/* VOLTEO (Trasa w dymku): interaktywny dymek Leaflet dostaje kursor pointer
   na calej powierzchni; kursor reka ma tylko link. */
.leaflet-tooltip.volteo-mapa-dymek.leaflet-interactive {
  cursor: default;
}
.leaflet-tooltip.volteo-mapa-dymek a {
  cursor: pointer;
}
.leaflet-tooltip.volteo-mapa-dymek.leaflet-tooltip-top::before {
  border-top-color: var(--surface-elevation-1);
}
.leaflet-tooltip.volteo-mapa-dymek.leaflet-tooltip-bottom::before {
  border-bottom-color: var(--surface-elevation-1);
}
.leaflet-tooltip.volteo-mapa-dymek.leaflet-tooltip-left::before {
  border-left-color: var(--surface-elevation-1);
}
.leaflet-tooltip.volteo-mapa-dymek.leaflet-tooltip-right::before {
  border-right-color: var(--surface-elevation-1);
}
</style>
