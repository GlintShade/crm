<!--
  VOLTEO (issue #99, K3): edycja inline czterech kolumn listy leadow (Status
  CC, Status handlowy, Kolejny kontakt, Termin spotkania), bez otwierania
  leada. LeadsListView.vue renderuje ten komponent dla kolumn z
  utils/leadyInline.js::KOLUMNY_INLINE, PRZED generyczna galazia etykiety.

  Wrapper ma `@click.stop.prevent @dblclick.stop` (poprawka po klik-tescie
  wlasciciela, issue #99 follow-up): caly wiersz to `<router-link>`
  (frappe-ui ListRow.vue), ktore renderuje sie jako prawdziwy `<a href>`.
  Samo `.stop` NIE WYSTARCZA: stopPropagation() blokuje wylacznie to, zeby
  zdarzenie dotarlo do WLASNEGO listenera RouterLink na tym `<a>` (ten,
  ktory normalnie wywoluje preventDefault() i robi SPA router.push), ale
  natywna akcja domyslna przegladarki dla klikniecia w `<a href>`
  (pelna nawigacja) i tak sie wykonuje, bo o niej decyduje WYLACZNIE flaga
  `event.defaultPrevented` w momencie zakonczenia dispatchu, niezaleznie od
  tego, czy event zdazyl dotrzec do listenera na samym `<a>`. Bez `.prevent`
  klik w komorke Kolejny kontakt / Termin spotkania powodowal wiec PELNE
  przeladowanie strony na widok leada zamiast otwarcia pickera (potwierdzone
  Playwright: elementFromPoint trafial poprawnie w input, ale bubble-fazowy
  listener na document nigdy nie zobaczyl zdarzenia 'click', bo
  stopPropagation przerwal bubblowanie wczesniej -- mimo to nawigacja i tak
  zaszla, bo nic nie wywolalo preventDefault). `.prevent` na tym wrapperze
  (przodku kontrolek) jest bezpieczny mimo ze kontrolki sa NIZEJ w drzewie:
  wlasne handlery inputu/przycisku/selecta (target zdarzenia) i tak
  odpalaja sie PRZED naszym, bo listener na targecie zawsze biegnie przed
  listenerami na przodkach w fazie bubble -- `.prevent` na przodku tylko
  dopisuje defaultPrevented=true PO fakcie, co i tak wystarczy, zeby
  zablokowac natywna nawigacje `<a>`. Ten sam wzorzec `.stop.prevent` juz
  dziala w tym pliku obok (galezie "Szczegoly" i "Komentarze" w
  LeadsListView.vue). frappe-ui `Dropdown` (status) renderuje liste opcji w
  portalu (reka-ui) poza drzewem wiersza, wiec klik w sama opcje i tak nie
  dociera do wrappera ponizej -- `.stop.prevent` tutaj dotyczy tylko
  klikniecia OTWIERAJACEGO dropdown/picker/select.

  Zapis idzie zawsze przez `frappe.client.set_value` (serwer robi
  doc.save -> validate), NIGDY optymistycznie: pickery/select sa bound do
  `wartosc` (computed z props.item, wiec zmienia sie dopiero po odswiezeniu
  listy przez rodzica), wiec przy bledzie po prostu nic sie nie zmienia w
  komorce -- to jest caly "rewert": bez sukcesu widget nigdy nie pokazuje
  nowej wartosci.

  Status typu Lost ("Odrzucony") wymaga powodu: kopia wzorca z
  LeadSzybkiPodglad.vue (triggerStatusChange / LostReasonModal) --
  `useDocument('CRM Lead', name)`, `await document.get.promise`, ustawienie
  `document.doc.status`, otwarcie wspolnego LostReasonModal. Modal zapisuje
  caly dokument sam (status + lost_reason + lost_notes) przez
  `document.save.submit()` -- ten komponent tylko obserwuje zamkniecie
  modala i porownuje `document.doc.status` z aktualna wartoscia komorki: gdy
  sie rozjezdzaja, modal faktycznie zapisal (inaczej doc.status zostal
  cofniety przez LostReasonModal.cancel() do originalDoc.status, czyli
  wartosci sprzed edycji, rownej biezacej komorce -- brak emitu).

  b83 (prosba wlasciciela): siedem kolejnych kolumn, ten sam wzorzec zapisu.
  - lead_owner ("Przypisany handlowiec"): Link do User z tym samym zakresem
    co panel boczny (znacznik volteo_scope_handlowcy -> crm.api.volteo_leady.
    handlowcy, userScope -> crm.api.volteo_uzytkownicy.widoczni_uzytkownicy).
    Zapis NIE idzie przez set_value: lead_owner ma permlevel 1 i tylko
    System Manager ma tam write. Idzie przez crm.api.volteo_leady.
    przekaz_handlowcowi (ten sam co przycisk "Przekaz handlowcowi"), ktore
    waliduje handlowca, robi doc.save(ignore_permissions=True), wiec
    CRMLead.validate/on_update (ToDo, DocShare, mail o przydziale, odebranie
    widocznosci poprzedniemu handlowcowi) odpalaja sie jak zawsze, i zostawia
    slad cc_przekazanie. Edytowac moga Administrator i BYPASS_ROLES, CC tylko
    na leadzie z wlasnym custom_cc (utils/leadyInline.js::
    mozePrzypisywacHandlowca); reszta widzi sama nazwe. Bez opcji czyszczenia,
    bo API nie obsluguje pustej wartosci.
  - custom_voivodeship: select 16 wojewodztw.
  - pola tekstowe (KOLUMNY_TEKSTOWE_INLINE): klik w komorke otwiera pole,
    Enter albo opuszczenie pola zatwierdza, Escape anuluje. Kod pocztowy
    przechodzi walidacje NN-NNN przed zapisem. Powiat ma podpowiedzi z
    crm.api.volteo_leady.powiaty_filtra dla wojewodztwa z tego wiersza
    (datalist), ale przyjmuje dowolny tekst.
  - "Rewert" przy bledzie: kontrolki natywne (select, input) trzymaja wlasny
    stan DOM, wiec po bledzie podbijamy `wersjaKontrolki` (klucz), co
    przerysowuje kontrolke z wartoscia sprzed edycji.

  b84 (ops#329): custom_install_city (Miejscowosc) w edycji dostaje ten sam
  widget co panel leada -- MiejscowoscInput.vue (lista miejscowosci dla kodu
  z tego wiersza + zawsze "Recznie" na koncu, placeholder "Wybierz", nic nie
  wybiera sie samo). WYDAJNOSC LISTY: komponent (a wiec i lookup kodu w
  data/kodPocztowy.js) montuje sie dopiero pod `v-if="edytujeTekst"`, czyli
  tak samo pozno jak zwykle pole tekstowe innych kolumn adresu -- lookup NIE
  rusza przy renderze/przewijaniu listy, tylko przy kliknieciu w komorke.
  Dopoki trwa edycja, szkic trzyma biezaca wartosc (jak dla reszty pol
  tekstowych); samo wybranie miejscowosci albo zatwierdzenie recznego wpisu
  idzie przez ten sam `zatwierdzTekst`, ktory i tak juz obslugiwal blur z
  TextInput (tu wywolywany wprost z @change, bo MiejscowoscInput emituje
  gotowa wartosc, nie zdarzenie DOM).

  Po udanym zapisie custom_install_postal_code (poprawny format NN-NNN) ten
  sam wiersz dostaje jeszcze jeden cichy zapis: wojewodztwo, powiat i (gdy
  CRM Lead ma to pole) gmina z lookupu kodu -- ta sama logika czysta co w
  panelu (`polaAdresuZKoduWiersza` w utils/leadyInline.js, zbudowana na
  `latkaAdresuZKodu` z utils/kodPocztowy.js), ten sam wspoldzielony cache
  lookupu (data/kodPocztowy.js::pobierzDaneKodu), wiec panel i lista nie
  odpytuja dwa razy tego samego kodu. Miejscowosc NIGDY nie jest ustawiana
  automatycznie. Blad lookupu albo tego zapisu jest cichy (bez toasta) --
  sam kod pocztowy juz dostal swoj "Zapisano" przez zwykly `zapiszWartosc`.

  Zadanie K (prosba wlasciciela, follow-up b84): sama komorka Miejscowosc W
  SPOCZYNKU (przed kliknieciem) tez ma wygladac jak kolumny-wybory z tego
  pliku, nie jak pusta komorka tekstowa -- ale TYLKO gdy wiersz ma poprawny
  kod pocztowy (NN-NNN), bo wtedy klik faktycznie otworzy liste miejscowosci
  z MiejscowoscInput (patrz wyzej). Czysta decyzja `wygladKomorkiMiejscowosci`
  (utils/leadyInline.js) patrzy wylacznie na FORMAT kodu w wierszu -- zero
  lookupu przy renderze/przewijaniu listy, dokladnie jak dotad. Bez
  poprawnego kodu komorka zostaje zwyklym polem tekstowym jak dzis.

  Zadanie N (klik-test wlasciciela, ops#329): "pigulka" z Zadania K byla
  TYLKO wygladem -- pierwszy klik dopiero ustawial `edytujeTekst`, co
  montowalo prawdziwy MiejscowoscInput/select; otwarcie listy wymagalo wiec
  DRUGIEGO klikniecia (ten sam mechanizm co "dropdown po dropdownie" z
  klik-testu). Naprawa: komorka Miejscowosc PREFETCHUJE liste miejscowosci
  dla kodu tego wiersza na `mouseenter`/`focusin` (prefetchMiejscowosci
  nizej) -- `pobierzDaneKodu` ma wlasna pamiec per kod (data/kodPocztowy.js),
  wiec to jedno zapytanie na kod niezaleznie od tego, ile razy mysz wjedzie w
  komorke, i ten sam cache, z ktorego korzysta juz MiejscowoscInput w panelu.
  Gdy lista jest JUZ znana (`pokazMiejscowoscSelect`, czyta
  `listaMiejscowosciZnanaDlaKodu` -- czysty odczyt cache, bez triggerowania
  nowego zapytania), komorka W SPOCZYNKU renderuje MiejscowoscInput WPROST
  (dokladnie jak custom_voivodeship/custom_status_handlowy ponizej -- bez
  osobnego stanu "spoczynek" vs "edycja" dla tej kolumny), wiec pierwszy klik
  trafia od razu w prawdziwy select i go otwiera. Atrapa "pigulki" z
  Zadania K zostaje jako wyglad WYLACZNIE, dopoki lista sie nie wczyta (zwykle
  mysz zdazy najechac przed kliknieciem) -- klikniecie w nia w tym stanie
  spada do starej sciezki (`rozpocznijEdycjeTekstu` -> `edytujeTekst` ->
  MiejscowoscInput, ktory sam doczeka na lookup), bo to jedyny rozsadny
  fallback bez blokowania UI. Ten sam `zatwierdzTekst` obsluguje obie
  sciezki: strazniczka `wartoscWpisana === undefined` pozwala wywolac go
  WPROST z trybu "zawsze select" (MiejscowoscInput zawsze emituje gotowa
  wartosc, nigdy undefined) bez wymogu uprzedniego `edytujeTekst`.
-->
<template>
  <div
    class="flex items-center"
    :class="{ 'w-full min-w-0': wypelnijKomorke }"
    @click.stop.prevent
    @dblclick.stop
    @mouseenter="prefetchMiejscowosci"
    @focusin="prefetchMiejscowosci"
  >
    <Button
      v-if="column.key === 'status' && !mozeZmieniacStatusCC(undefined, row)"
      data-testid="status-cc-readonly"
      variant="ghost"
      size="sm"
      class="pointer-events-none !h-7 max-w-full justify-start truncate"
      :label="wartosc ? statusLabel(wartosc) : ''"
    >
      <template #prefix>
        <IndicatorIcon v-if="wartosc" :class="getLeadStatus(wartosc)?.color" />
      </template>
    </Button>

    <Dropdown
      v-else-if="column.key === 'status'"
      :options="opcjeStatusu"
      placement="bottom-start"
    >
      <template #default="{ open }">
        <Button
          variant="ghost"
          size="sm"
          class="!h-7 max-w-full justify-start truncate"
          :label="wartosc ? statusLabel(wartosc) : ''"
          :iconRight="open ? 'chevron-up' : 'chevron-down'"
          :disabled="zapisywanie"
        >
          <template #prefix>
            <IndicatorIcon v-if="wartosc" :class="getLeadStatus(wartosc)?.color" />
          </template>
        </Button>
      </template>
    </Dropdown>

    <Dropdown
      v-else-if="column.key === 'custom_status_handlowy'"
      :options="opcjeStatusuHandlowego"
      placement="bottom-start"
    >
      <template #default="{ open }">
        <Button
          data-testid="status-handlowy"
          variant="ghost"
          size="sm"
          class="!h-7 max-w-full justify-start truncate"
          :label="wartosc || __('Wybierz opcję')"
          :iconRight="open ? 'chevron-up' : 'chevron-down'"
          :disabled="zapisywanie"
        >
          <template #prefix>
            <IndicatorIcon v-if="wartosc" :class="klasaKolka(wartosc)" />
          </template>
        </Button>
      </template>
    </Dropdown>

    <CzasGgMmInput
      v-else-if="column.key === 'custom_czas_do_kontaktu'"
      class="w-full [&_input]:text-center"
      :value="wartosc"
      :disabled="zapisywanie"
      @change="(v) => zapiszWartosc(column.key, v)"
    />

    <FormControl
      v-else-if="column.key === 'custom_proby_kontaktu'"
      type="select"
      size="sm"
      variant="outline"
      class="w-full"
      :options="opcjeProbKontaktu"
      :modelValue="wartosc"
      :disabled="zapisywanie"
      @update:modelValue="(v) => zapiszWartosc(column.key, v)"
    />

    <DatePicker
      v-else-if="column.key === 'custom_kolejny_kontakt'"
      :key="`kontakt-${wersjaKontrolki}`"
      :value="wartosc"
      :format="formatDaty"
      variant="outline"
      input-class="border-none text-sm text-ink-gray-8"
      :disabled="zapisywanie"
      :placeholder="__('Wybierz datę')"
      @change="zmienDateKontaktu"
    />

    <DateTimePickerSiatka
      v-else-if="column.key === 'custom_termin_spotkania'"
      :value="wartosc"
      :format="formatDatyCzasu"
      variant="outline"
      input-class="border-none text-sm text-ink-gray-8"
      :disabled="zapisywanie"
      :placeholder="__('Wybierz datę i godzinę')"
      @change="(v) => zapiszWartosc(column.key, v)"
    />

    <div
      v-else-if="column.key === 'lead_owner' && !mozeEdytowacHandlowca"
      data-testid="handlowiec-readonly"
      class="flex min-w-0 items-center gap-1.5 truncate text-base"
    >
      <Avatar
        v-if="wartosc"
        :image="item?.user_image"
        :label="item?.full_name || wartosc"
        size="sm"
      />
      <span v-if="wartosc" class="truncate">{{ item?.full_name || wartosc }}</span>
    </div>

    <Link
      v-else-if="column.key === 'lead_owner'"
      :key="`handlowiec-${wersjaKontrolki}`"
      class="w-full"
      doctype="User"
      variant="outline"
      :value="wartosc"
      :filters="filtryHandlowca"
      :userScope="true"
      :hideMe="true"
      :hideClear="true"
      :lazyOptions="true"
      :disabled="zapisywanie"
      :placeholder="__('Wybierz handlowca')"
      @change="zapiszHandlowca"
    >
      <template v-if="wartosc" #prefix>
        <UserAvatar class="mr-1.5" :user="wartosc" size="sm" />
      </template>
      <template #item-prefix="{ option }">
        <UserAvatar class="mr-1.5" :user="option.value" size="sm" />
      </template>
    </Link>

    <FormControl
      v-else-if="column.key === 'custom_voivodeship'"
      :key="`wojewodztwo-${wersjaKontrolki}`"
      type="select"
      size="sm"
      variant="outline"
      class="w-full"
      :options="opcjeWojewodztw"
      :modelValue="wartosc"
      :disabled="zapisywanie"
      @update:modelValue="(v) => zapiszJesliZmiana(column.key, v)"
    />

    <template v-else-if="KOLUMNY_TEKSTOWE_INLINE.has(column.key)">
      <MiejscowoscInput
        v-if="!edytujeTekst && pokazMiejscowoscSelect"
        :key="`miejscowosc-spoczynek-${wersjaKontrolki}`"
        class="w-full"
        :value="wyswietlanyTekst"
        :kod="row.custom_install_postal_code"
        :placeholder="placeholderTekstu"
        :disabled="zapisywanie"
        @change="zatwierdzTekst"
      />
      <MiejscowoscInput
        v-else-if="edytujeTekst && column.key === 'custom_install_city'"
        :key="`miejscowosc-${wersjaKontrolki}`"
        class="w-full"
        :value="szkic"
        :kod="row.custom_install_postal_code"
        :placeholder="placeholderTekstu"
        :disabled="zapisywanie"
        @change="zatwierdzTekst"
      />
      <TextInput
        v-else-if="edytujeTekst"
        ref="poleTekstoweRef"
        :key="`tekst-${wersjaKontrolki}`"
        size="sm"
        variant="outline"
        class="w-full"
        :value="szkic"
        :placeholder="placeholderTekstu"
        :list="column.key === 'custom_powiat' ? idListyPowiatow : undefined"
        :maxlength="column.key === 'custom_install_postal_code' ? 8 : undefined"
        @input="(e) => (szkic = e.target.value)"
        @keydown="onKeydownTekstu"
        @blur="() => zatwierdzTekst()"
      />
      <datalist
        v-if="edytujeTekst && column.key === 'custom_powiat'"
        :id="idListyPowiatow"
      >
        <option v-for="p in podpowiedziPowiatow" :key="p" :value="p" />
      </datalist>
      <div
        v-if="!edytujeTekst && !pokazMiejscowoscSelect && pokazWyborMiejscowosci"
        data-testid="miejscowosc-wybor-spoczynek"
        class="relative flex min-h-7 w-full min-w-0 cursor-pointer items-center gap-2 truncate rounded border border-outline-gray-2 bg-surface-base px-2 text-base hover:border-outline-gray-3"
        :class="{ 'opacity-60': zapisywanie }"
        @click="rozpocznijEdycjeTekstu"
      >
        <span
          class="truncate"
          :class="{ 'text-ink-gray-4': !wyswietlanyTekst }"
        >{{ wyswietlanyTekst || __('Wybierz opcję') }}</span>
        <span
          class="lucide-chevron-down ml-auto size-4 shrink-0 text-ink-gray-4"
          aria-hidden="true"
        />
      </div>
      <div
        v-else-if="!edytujeTekst && !pokazMiejscowoscSelect"
        data-testid="komorka-tekst"
        class="flex h-7 w-full min-w-0 cursor-text items-center truncate rounded px-1 text-base hover:bg-surface-gray-2"
        :class="{ 'opacity-60': zapisywanie }"
        :title="wyswietlanyTekst || __('Kliknij, aby edytować')"
        @click="rozpocznijEdycjeTekstu"
      >
        <span class="truncate">{{ wyswietlanyTekst }}</span>
      </div>
    </template>
  </div>

  <LostReasonModal
    v-if="showLostReason && dokumentOdrzucenia"
    v-model="showLostReason"
    doctype="CRM Lead"
    :document="dokumentOdrzucenia"
  />
  <KolejnyKontaktModal
    v-if="oknoDaty"
    v-model="pokazOknoDaty"
    :wariant="oknoDaty.wariant"
    :status="oknoDaty.status"
    @zapisz="(d) => zamknijOknoDaty(d)"
    @anuluj="zamknijOknoDaty(null)"
  />
</template>

<script>
// Wspolny dla wszystkich instancji komorki (patrz pobierzPodpowiedziPowiatow).
const cachePowiatow = new Map()
</script>

<script setup>
import IndicatorIcon from '@/components/Icons/IndicatorIcon.vue'
import LostReasonModal from '@/components/Modals/LostReasonModal.vue'
import KolejnyKontaktModal from '@/components/Modals/KolejnyKontaktModal.vue'
import { useDocument } from '@/data/document'
import { getMeta } from '@/stores/meta'
import { statusesStore } from '@/stores/statuses'
import { usersStore } from '@/stores/users'
import {
  KOLUMNY_TEKSTOWE_INLINE,
  WOJEWODZTWA,
  czyWartoscSieZmienila,
  emailUzytkownikaZKomorki,
  mozePrzypisywacHandlowca,
  polaAdresuZKoduWiersza,
  surowaWartoscKomorki,
  czyStatusWymagaDaty,
  wartoscTekstuDoZapisu,
  wygladKomorkiMiejscowosci,
  wymagaOknaDaty,
} from '@/utils/leadyInline'
import { POLE_GMINY, czyKodPocztowy } from '@/utils/kodPocztowy'
import {
  listaMiejscowosciZnanaDlaKodu,
  pobierzDaneKodu,
} from '@/data/kodPocztowy'
import { parseLinkFilters } from '@/utils/fieldTransforms'
import { isTranslatable, getFormat, parseColor } from '@/utils'
import {
  kolorStatusuHandlowego,
  wartosciStatusuHandlowego,
} from '@/utils/statusHandlowy'
import {
  Avatar,
  Button,
  DatePicker,
  Dropdown,
  FormControl,
  TextInput,
  call,
  toast,
} from 'frappe-ui'
import CzasGgMmInput from '@/components/Controls/CzasGgMmInput.vue'
import DateTimePickerSiatka from '@/components/Controls/DateTimePickerSiatka.vue'
import Link from '@/components/Controls/Link.vue'
import MiejscowoscInput from '@/components/Controls/MiejscowoscInput.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { computed, h, nextTick, ref, watch } from 'vue'

const props = defineProps({
  row: { type: Object, required: true },
  column: { type: Object, required: true },
  item: { type: [String, Number, Object], default: '' },
})

const emit = defineEmits(['saved'])

const { getLeadStatus, statusOptions } = statusesStore()
const { mozeZmieniacStatusCC, users, getUser } = usersStore()
const meta = getMeta('CRM Lead')

function statusLabel(status) {
  return isTranslatable('CRM Lead Status') ? __(status) : status
}

// Format jawnie liczony przez getFormat('', '', ..., ..., false) (piaty
// argument withDate=false zwraca sam wzorzec, nie sformatowana date) --
// dokladnie ten sam wzorzec co SidePanelLayout.vue. Bez tego DatePicker
// pokazuje surowa wartosc bez formatowania, a DateTimePicker doklada
// sekundy: window.sysdefaults.time_format (System Settings.time_format,
// teraz "HH:mm") jest czytany dopiero wewnatrz getFormat, wiec pomijajac
// ten prop traci sie kontrole nad formatem systemowym.
const formatDaty = computed(() => getFormat('', '', true, false, false))
const formatDatyCzasu = computed(() => getFormat('', '', true, true, false))

const wartosc = computed(() => surowaWartoscKomorki(props.column, props.item))

// ops#461: kolejnosc z Custom Field, kolko w kolorze po wartosci.
function klasaKolka(w) {
  return parseColor(kolorStatusuHandlowego(w))
}

const opcjeStatusuHandlowego = computed(() => {
  const pole = meta
    .getFields()
    .find((f) => f.fieldname === 'custom_status_handlowy')
  const opcje = wartosciStatusuHandlowego(pole?.options).map((w) => ({
    label: w,
    value: w,
    icon: () => h(IndicatorIcon, { class: klasaKolka(w) }),
    onClick: () => w !== wartosc.value && zmienStatusHandlowy(w),
  }))
  if (wartosc.value)
    opcje.push({
      label: __('Wyczyść'),
      icon: 'lucide-x',
      onClick: () => zapiszWartosc(props.column.key, ''),
    })
  return opcje
})

const opcjeProbKontaktu = computed(() => {
  const pole = meta.getFields().find((f) => f.fieldname === 'custom_proby_kontaktu')
  const opcje = pole?.options || []
  const lista = typeof opcje === 'string' ? opcje.split('\n') : opcje
  // Bez pustego wyboru: puste pole to "0" (patrz probyKontaktuDoWyswietlenia).
  return lista.filter((o) => (typeof o === 'object' ? o?.value !== '' : Boolean(o)))
})

const wypelnijKomorke = computed(
  () =>
    props.column.key === 'custom_czas_do_kontaktu' ||
    props.column.key === 'custom_proby_kontaktu' ||
    props.column.key === 'lead_owner' ||
    props.column.key === 'custom_voivodeship' ||
    KOLUMNY_TEKSTOWE_INLINE.has(props.column.key),
)

const zapisywanie = ref(false)

// b83: podbijane po bledzie zapisu, zeby kontrolki z wlasnym stanem DOM
// (select, input, Link) przerysowaly sie z wartoscia sprzed edycji.
const wersjaKontrolki = ref(0)

// `wyslij` (opcjonalne) podmienia samo wywolanie serwera, reszta (blokada,
// emit, toast, rewert po bledzie) jest wspolna. Domyslnie set_value.
async function zapiszWartosc(fieldname, wartoscDoZapisu, wyslij = null) {
  if (zapisywanie.value) return false
  zapisywanie.value = true
  try {
    if (wyslij) {
      await wyslij()
      emit('saved', { fieldname, value: wartoscDoZapisu ?? '' })
      toast.success(__('Zapisano'))
      return true
    }
    // Pulapka Frappe: frappe/client.py::set_value robi `if not value`, wiec
    // 0 lub '' wyslane pozycyjnie zamieniaja sie w {pole: ""}, co dla pola
    // Duration/liczbowego daje DataError 1366. Dict w `fieldname` omija te galaz.
    await call('frappe.client.set_value', {
      doctype: 'CRM Lead',
      name: props.row.name,
      fieldname: { [fieldname]: wartoscDoZapisu ?? '' },
    })
    emit('saved', { fieldname, value: wartoscDoZapisu ?? '' })
    toast.success(__('Zapisano'))
    return true
  } catch (err) {
    toast.error(err.messages?.[0] || __('Nie udało się zapisać'))
    wersjaKontrolki.value += 1
    return false
  } finally {
    zapisywanie.value = false
  }
}

function zapiszJesliZmiana(fieldname, nowa) {
  if (!czyWartoscSieZmienila(wartosc.value, nowa)) return
  return zapiszWartosc(fieldname, nowa)
}

// --- b83: Przypisany handlowiec (lead_owner) ---

// custom_cc bierzemy z wiersza listy (parseRows: obiekt uzytkownika). Gdy
// widok nie ma kolumny "Przypisany CC", CC widzi komorke tylko do odczytu;
// admin i bypass nie potrzebuja tej wartosci.
const mozeEdytowacHandlowca = computed(() => {
  const ja = getUser()
  return mozePrzypisywacHandlowca({
    uzytkownik: ja.name,
    role: ja.roles,
    ccLeada: emailUzytkownikaZKomorki(props.row.custom_cc),
    wszystkieLeady: Boolean(ja.custom_cc_wszystkie_leady),
  })
})

// Te same filtry co SidePanelLayout.vue::parsedField dla Linku do User:
// lista crmUsers + ignore_user_type + link_filters pola z meta (Property
// Setter z ops/crm-leady-call-center.py niesie tam volteo_scope_handlowcy).
// Znacznik dokladamy tez jawnie, zeby lista na liscie nie rozjechala sie z
// panelem, gdyby meta przyszla bez link_filters. Link.vue sam usuwa
// znacznik przed wyslaniem do search_link i po cichu spada do bazowych
// filtrow, gdy wolajacy nie ma prawa do crm.api.volteo_leady.handlowcy.
const filtryHandlowca = computed(() => {
  const pole = meta.getFields().find((f) => f.fieldname === 'lead_owner')
  return {
    name: ['in', users.data?.crmUsers?.map((u) => u.name) || []],
    ignore_user_type: 1,
    volteo_scope_handlowcy: true,
    ...(parseLinkFilters(pole?.link_filters) || {}),
  }
})

function zapiszHandlowca(v) {
  const handlowiec = v || ''
  if (!handlowiec || !czyWartoscSieZmienila(wartosc.value, handlowiec)) return
  zapiszWartosc('lead_owner', handlowiec, () =>
    call('crm.api.volteo_leady.przekaz_handlowcowi', {
      lead: props.row.name,
      handlowiec,
    }),
  )
}

// --- b83: Wojewodztwo ---

const opcjeWojewodztw = computed(() => {
  const pole = meta.getFields().find((f) => f.fieldname === 'custom_voivodeship')
  const surowe = pole?.options
  const lista = (typeof surowe === 'string' ? surowe.split('\n') : surowe || [])
    .map((o) => (typeof o === 'object' ? o?.value : o))
    .filter(Boolean)
  const wartosci = lista.length ? lista : WOJEWODZTWA
  return [
    { label: '', value: '' },
    ...wartosci.map((w) => ({ label: w, value: w })),
  ]
})

// --- b83: pola tekstowe adresu ---

const edytujeTekst = ref(false)
const szkic = ref('')
// Wartosc w trakcie zapisu: komorka pokazuje ja od razu, a po bledzie
// wraca do `wartosc` (props.item), czyli do stanu sprzed edycji.
const zapisywanyTekst = ref(null)
const poleTekstoweRef = ref(null)

const wyswietlanyTekst = computed(() =>
  zapisywanyTekst.value !== null ? zapisywanyTekst.value : wartosc.value,
)

const placeholderTekstu = computed(() =>
  props.column.key === 'custom_install_postal_code' ? 'NN-NNN' : '',
)

// Zadanie K: komorka Miejscowosc (custom_install_city) w spoczynku, gdy
// wiersz ma poprawny kod pocztowy, ma wygladac jak inne kolumny-wybory z
// tego pliku (szara "pigulka" z placeholderem "Wybierz opcję" i chevronem --
// patrz czysta `wygladKomorkiMiejscowosci`). Decyzja patrzy tylko na FORMAT
// kodu w tym wierszu: sam lookup listy miejscowosci (MiejscowoscInput) nadal
// rusza dopiero po kliknieciu/prefetchu, ten computed niczego nie odpytuje.
// Widoczna tylko dopoki `pokazMiejscowoscSelect` ponizej jest false (patrz
// `v-if` w template) -- gdy lista jest juz znana, pigulka ustepuje miejsca
// prawdziwemu selectowi, zeby pierwszy klik od razu go otwieral.
const pokazWyborMiejscowosci = computed(
  () =>
    props.column.key === 'custom_install_city' &&
    wygladKomorkiMiejscowosci(wartosc.value, props.row.custom_install_postal_code) ===
      'wybor',
)

// Zadanie N (ops#329): lista miejscowosci dla kodu tego wiersza jest JUZ
// znana (prefetchMiejscowosci nizej, odpalany na mouseenter/focusin komorki)
// -- czysty odczyt reaktywnego cache w data/kodPocztowy.js, BEZ triggerowania
// nowego zapytania. Gdy true, komorka Miejscowosc w spoczynku renderuje
// MiejscowoscInput WPROST (patrz template), zamiast atrapy "pigulki", zeby
// pierwszy klik trafial od razu w prawdziwy select.
const pokazMiejscowoscSelect = computed(
  () =>
    props.column.key === 'custom_install_city' &&
    listaMiejscowosciZnanaDlaKodu(props.row.custom_install_postal_code),
)

// Zadanie N: odpalany na `mouseenter`/`focusin` calej komorki (patrz
// wrapper w template) -- rozgrzewa wspolny cache listy miejscowosci dla
// kodu TEGO wiersza, zanim uzytkownik zdazy kliknac. `pobierzDaneKodu` sam
// pamieta wynik per kod (data/kodPocztowy.js), wiec powtorne najechanie na
// te sama komorke (albo na inna komorke z tym samym kodem) nie odpytuje
// serwera ponownie. Tylko dla kolumny custom_install_city -- inne kolumny
// nie maja z tego pozytku, a nie chcemy odpytywac kodu przy kazdym
// najechaniu na dowolna komorke wiersza.
function prefetchMiejscowosci() {
  if (props.column.key !== 'custom_install_city') return
  const kod = props.row.custom_install_postal_code
  if (!czyKodPocztowy(kod)) return
  pobierzDaneKodu(kod)
}

async function rozpocznijEdycjeTekstu() {
  if (zapisywanie.value) return
  szkic.value = wartosc.value ?? ''
  edytujeTekst.value = true
  if (props.column.key === 'custom_powiat') pobierzPodpowiedziPowiatow()
  await nextTick()
  const el = poleTekstoweRef.value?.el
  el?.focus()
  el?.select?.()
}

// `wartoscWpisana` (opcjonalny): MiejscowoscInput emituje @change z gotowa
// wartoscia string (wybor z listy albo zatwierdzony reczny wpis), wiec
// wolamy ta funkcje wprost z jej wartoscia; TextInput i Enter/blur nie
// podaja argumentu, wiec spada do `szkic.value` jak dotad. Zadanie N: gdy
// `pokazMiejscowoscSelect` jest true, komorka Miejscowosc woła ta funkcje
// BEZ uprzedniego `edytujeTekst` (nie ma tam osobnego stanu "edycja", tak
// jak custom_voivodeship nie ma) -- strazniczka nizej wiec sprawdza
// `edytujeTekst` tylko dla wywolan BEZ wartosci (blur/Enter z TextInput);
// wywolanie z gotowa wartoscia (nawet pustym stringiem z "Recznie") zawsze
// przechodzi dalej.
async function zatwierdzTekst(wartoscWpisana) {
  if (wartoscWpisana === undefined && !edytujeTekst.value) return
  edytujeTekst.value = false
  const surowa = wartoscWpisana === undefined ? szkic.value : wartoscWpisana
  const wynik = wartoscTekstuDoZapisu(props.column.key, surowa)
  if (!wynik.ok) {
    toast.error(__(wynik.blad))
    return
  }
  if (!czyWartoscSieZmienila(wartosc.value, wynik.wartosc)) return
  zapisywanyTekst.value = wynik.wartosc
  try {
    const zapisano = await zapiszWartosc(props.column.key, wynik.wartosc)
    if (zapisano && props.column.key === 'custom_install_postal_code') {
      await uzupelnijAdresPoKodzie(wynik.wartosc)
    }
  } finally {
    zapisywanyTekst.value = null
  }
}

// b84 (ops#329): po zapisanym kodzie pocztowym dociaga wojewodztwo, powiat i
// (gdy CRM Lead ma to pole) gmine -- ta sama logika i ten sam wspoldzielony
// cache lookupu co panel leada (data/kodPocztowy.js). Miejscowosc nigdy nie
// jest ustawiana. Zapis jednym set_value ze slownikiem pol; po sukcesie
// kazde pole leci do rodzica przez 'saved' (ten sam kontrakt co reszta
// komorek), zeby wiersz na liscie odswiezyl sie bez przeladowania. Caly blad
// (lookup albo zapis) jest cichy -- sam kod juz dostal swoj toast sukcesu.
async function uzupelnijAdresPoKodzie(kod) {
  try {
    const wynik = await pobierzDaneKodu(kod)
    const maPoleGminy = meta.getFields().some((f) => f.fieldname === POLE_GMINY)
    const latka = polaAdresuZKoduWiersza(props.row, wynik, maPoleGminy)
    const wpisy = Object.entries(latka)
    if (!wpisy.length) return
    await call('frappe.client.set_value', {
      doctype: 'CRM Lead',
      name: props.row.name,
      fieldname: latka,
    })
    for (const [fieldname, value] of wpisy) {
      emit('saved', { fieldname, value })
    }
  } catch {
    // cichy (ops#329): blad lookupu albo zapisu adresu nie przerywa niczego
  }
}

function anulujTekst() {
  edytujeTekst.value = false
  szkic.value = wartosc.value ?? ''
}

function onKeydownTekstu(e) {
  if (e.key === 'Enter') {
    e.preventDefault()
    zatwierdzTekst()
  } else if (e.key === 'Escape') {
    e.preventDefault()
    anulujTekst()
  }
}

// Podpowiedzi powiatu: powiaty_filtra zwraca powiaty leadow widocznych
// wolajacemu, zawezone do wojewodztwa z tego wiersza (puste wojewodztwo =
// wszystkie widoczne). Cache na poziomie modulu, wspolny dla wszystkich
// komorek, jedno zapytanie na wojewodztwo. Blad = brak podpowiedzi, pole
// dalej przyjmuje dowolny tekst.
const idListyPowiatow = computed(() => `powiaty-${props.row.name}`)
const podpowiedziPowiatow = ref([])

async function pobierzPodpowiedziPowiatow() {
  const wojewodztwo = String(props.row.custom_voivodeship || '')
  if (!cachePowiatow.has(wojewodztwo)) {
    cachePowiatow.set(
      wojewodztwo,
      call('crm.api.volteo_leady.powiaty_filtra', {
        wojewodztwa: wojewodztwo || null,
      }).catch(() => {
        cachePowiatow.delete(wojewodztwo)
        return []
      }),
    )
  }
  const lista = await cachePowiatow.get(wojewodztwo)
  podpowiedziPowiatow.value = Array.isArray(lista) ? lista : []
}

// --- Status: "Odrzucony" wymaga powodu (kopia wzorca LeadSzybkiPodglad.vue) ---

const showLostReason = ref(false)
const dokumentOdrzucenia = ref(null)

const opcjeStatusu = computed(() =>
  statusOptions('lead', [], triggerStatusChange),
)

async function triggerStatusChange(nowyStatus) {
  if (nowyStatus === wartosc.value || zapisywanie.value) return

  if (getLeadStatus(nowyStatus)?.type === 'Lost') {
    const { document } = useDocument('CRM Lead', props.row.name)
    await document.get.promise
    document.doc.status = nowyStatus
    dokumentOdrzucenia.value = document
    showLostReason.value = true
    return
  }

  zapiszWartosc('status', nowyStatus)
}

// LostReasonModal zapisuje caly dokument sam (poza tym komponentem), wiec
// nowa wartosc statusu trafia do listy dopiero tutaj, po zamknieciu modala.
watch(showLostReason, (otwarty, byloOtwarte) => {
  if (!byloOtwarte || otwarty) return
  const doc = dokumentOdrzucenia.value?.doc
  dokumentOdrzucenia.value = null
  if (!doc) return
  if (doc.status && doc.status !== wartosc.value) {
    emit('saved', { fieldname: 'status', value: doc.status })
  }
})

// --- ops#462: Decyzja i Odlozone wymagaja daty kolejnego kontaktu ---

const oknoDaty = ref(null)
const pokazOknoDaty = ref(false)

// Wiersz listy ma tylko pola z kolumn widoku; brakujace czytamy z serwera.
// Data w wierszu to obiekt parseRows {value, label, ...}, nie napis.
async function poleLeada(pole) {
  const w = props.row?.[pole]
  if (w && typeof w === 'object') return w.value ?? ''
  if (w !== undefined) return w
  try {
    const r = await call('frappe.client.get_value', {
      doctype: 'CRM Lead',
      filters: { name: props.row.name },
      fieldname: pole,
    })
    return r?.[pole] ?? ''
  } catch {
    return ''
  }
}

function pytajODate(wariant, status) {
  return new Promise((resolve) => {
    oknoDaty.value = { wariant, status, resolve }
    pokazOknoDaty.value = true
  })
}

function zamknijOknoDaty(data) {
  const okno = oknoDaty.value
  oknoDaty.value = null
  pokazOknoDaty.value = false
  okno?.resolve(data)
}

async function zmienStatusHandlowy(nowy) {
  if (zapisywanie.value) return
  if (
    czyStatusWymagaDaty(nowy) &&
    wymagaOknaDaty({ status: nowy, data: await poleLeada('custom_kolejny_kontakt') })
  ) {
    const data = await pytajODate('status', nowy)
    if (!data) return
    const pola = { custom_status_handlowy: nowy, custom_kolejny_kontakt: data }
    const ok = await zapiszWartosc('custom_status_handlowy', nowy, () =>
      call('frappe.client.set_value', {
        doctype: 'CRM Lead',
        name: props.row.name,
        fieldname: pola,
      }),
    )
    if (ok) emit('saved', { fieldname: 'custom_kolejny_kontakt', value: data })
    return
  }
  zapiszWartosc('custom_status_handlowy', nowy)
}

async function zmienDateKontaktu(nowa) {
  if (!String(nowa ?? '').trim()) {
    const status = await poleLeada('custom_status_handlowy')
    if (wymagaOknaDaty({ status, data: nowa })) {
      wersjaKontrolki.value += 1 // kontrolka wraca do starej daty
      const data = await pytajODate('usuniecie', status)
      if (data) zapiszWartosc('custom_kolejny_kontakt', data)
      return
    }
  }
  zapiszWartosc('custom_kolejny_kontakt', nowa)
}
</script>
