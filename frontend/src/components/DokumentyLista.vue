<!--
  Biblioteka dokumentów (Dokumenty OZE / Dokumenty Czyste Powietrze) — jeden
  komponent obsługuje oba tryby (VOLTEO: kilka spójnych plików zamiast wielu
  drobnych, patrz CLAUDE.md).

  OZE: lista uniwersalnych dokumentów w zwijanych kategoriach, z opcjonalnymi
  zwijanymi folderami w kategorii (ops#438); domyślnie wszystko zwinięte.
  Czyste Powietrze: rep wybiera swoje województwa (zapisywane po stronie
  serwera), wybrane renderują się jako kafelki-foldery; kliknięcie kafelka
  otwiera listę plików tego województwa.

  Uprawnienia: serwer zwraca `czy_admin` w odpowiedzi listy — bramkujemy
  wyłącznie na tej wartości, czytanej wprost z jawnie zadeklarowanego stanu
  (nigdy przez hasOwnProperty na obiekcie reactive — pułapka udokumentowana
  w CLAUDE.md, przez którą panel administratora CP nie renderował się od
  początku istnienia funkcji).
-->
<template>
  <div class="flex flex-1 flex-col overflow-y-auto p-5">
    <div class="mx-auto flex w-full max-w-4xl flex-col gap-4">
      <ErrorMessage class="mx-2" :message="listError" />

      <div v-if="initialLoading" class="py-10 text-center text-sm text-ink-gray-5">
        {{ __('Wczytywanie…') }}
      </div>

      <template v-else>
        <!-- Czyste Powietrze: wybór województw + kafelki folderów -->
        <template v-if="linia === 'Czyste Powietrze' && !selectedFolder">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="text-lg-semibold text-ink-gray-8">
              {{ __('Dokumenty Czyste Powietrze') }}
            </div>
            <div class="flex flex-col items-end gap-1.5">
              <div class="text-sm text-ink-gray-6">{{ __('Wybierz swoje województwa') }}</div>
              <div ref="wojDropdownRoot" class="relative">
                <Button
                  id="dokumenty-woj-toggle-btn"
                  variant="outline"
                  :label="__('Wybrane województwa ({0})', [selectedWojewodztwa.length])"
                  icon-left="map-pin"
                  @click="showWojDropdown = !showWojDropdown"
                />
                <div
                  v-if="showWojDropdown"
                  class="absolute right-0 z-20 mt-1 w-64 rounded-lg border border-outline-gray-2 bg-surface-elevation-2 shadow-lg"
                >
                  <ul class="max-h-72 overflow-y-auto p-1.5">
                    <li
                      v-for="woj in stan.wojewodztwaOpcje"
                      :key="woj"
                      class="flex cursor-pointer items-center gap-2 rounded p-1.5 hover:bg-surface-gray-1"
                      @click="toggleWojewodztwo(woj)"
                    >
                      <CheckIcon
                        class="size-4 shrink-0"
                        :class="selectedWojewodztwa.includes(woj) ? 'opacity-100' : 'opacity-0'"
                      />
                      <span class="capitalize truncate text-sm text-ink-gray-8">{{ woj }}</span>
                    </li>
                  </ul>
                </div>
              </div>
            </div>
          </div>

          <div
            v-if="!selectedWojewodztwa.length"
            class="py-10 text-center text-sm text-ink-gray-5"
          >
            {{ __('Wybierz województwa, aby zobaczyć katalogi dokumentów') }}
          </div>
          <div v-else class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <button
              v-for="woj in wybraneWojewodztwaUporzadkowane"
              :key="woj"
              type="button"
              class="flex flex-col items-start gap-2 rounded-lg border border-outline-gray-2 p-4 text-left transition-colors hover:bg-surface-gray-1"
              @click="openFolder(woj)"
            >
              <FeatherIcon name="folder" class="h-6 w-6 text-ink-gray-6" />
              <div class="w-full capitalize truncate text-sm-medium text-ink-gray-8">{{ woj }}</div>
              <div class="text-p-sm text-ink-gray-5">
                {{
                  folderDocCount(woj)
                    ? __('{0} dok.', [folderDocCount(woj)])
                    : __('Brak dokumentów')
                }}
              </div>
              <Badge
                v-if="stan.foldery[woj]?.ostatnia_aktualizacja"
                :theme="folderIsNew(woj) ? 'blue' : 'gray'"
                variant="subtle"
                size="sm"
                :label="ostatniaAktualizacjaLabel(stan.foldery[woj].ostatnia_aktualizacja)"
              />
            </button>
          </div>
        </template>

        <!-- Lista plików: korzeń OZE, albo wnętrze folderu CP -->
        <template v-else>
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <Button
                v-if="linia === 'Czyste Powietrze'"
                variant="ghost"
                icon-left="arrow-left"
                :label="__('Wróć')"
                @click="backToFolders"
              />
              <div
                class="text-lg-semibold text-ink-gray-8"
                :class="{ capitalize: linia === 'Czyste Powietrze' }"
              >
                {{ linia === 'Czyste Powietrze' ? selectedFolder : __('Dokumenty OZE') }}
              </div>
            </div>
            <div class="flex items-center gap-2">
              <Button
                :label="__('Pobierz komplet (ZIP)')"
                icon-left="download"
                :disabled="!visibleDocsWithFile.length"
                @click="handleDownloadZip"
              />
              <Button
                v-if="stan.czyAdmin && linia === 'OZE'"
                :label="__('Nowa kategoria')"
                icon-left="folder-plus"
                @click="otworzDialogSekcji('kategoria')"
              />
              <Button
                v-if="stan.czyAdmin"
                :label="__('Dodaj dokument')"
                variant="solid"
                icon-left="plus"
                @click="openAddDialog"
              />
            </div>
          </div>

          <div v-if="!wierszeListy.length" class="py-10 text-center text-sm text-ink-gray-5">
            {{ __('Brak dokumentów.') }}
          </div>
          <div v-else class="flex flex-col gap-2">
            <!-- OZE (ops#438): zwijane kategorie i foldery, spłaszczone w
                 wierszeBiblioteki; CP: same wiersze dokumentów, bez nagłówków. -->
            <template v-for="wiersz in wierszeListy" :key="`${wiersz.typ}:${wiersz.klucz}`">
              <div
                v-if="wiersz.typ !== 'dokument'"
                class="flex items-center gap-1"
                :class="wiersz.typ === 'kategoria' ? 'mt-2' : 'pl-4'"
              >
                <button
                  type="button"
                  class="flex min-w-0 flex-1 items-center gap-2 rounded px-1 py-1 text-left transition-colors hover:bg-surface-gray-1"
                  :aria-expanded="wiersz.rozwinieta"
                  @click="przelaczSekcje(wiersz.klucz)"
                >
                  <FeatherIcon
                    :name="wiersz.rozwinieta ? 'chevron-down' : 'chevron-right'"
                    class="h-4 w-4 shrink-0 text-ink-gray-5"
                  />
                  <FeatherIcon
                    v-if="wiersz.typ === 'folder'"
                    name="folder"
                    class="h-4 w-4 shrink-0 text-ink-gray-6"
                  />
                  <span
                    class="truncate"
                    :class="wiersz.typ === 'kategoria' ? 'text-base-semibold text-ink-gray-7' : 'text-sm-medium text-ink-gray-7'"
                  >
                    {{ wiersz.nazwa || __('Pozostałe') }}
                  </span>
                  <span class="text-sm text-ink-gray-5">({{ wiersz.liczba }})</span>
                  <span
                    v-if="wiersz.nowosc"
                    class="h-2 w-2 shrink-0 rounded-full bg-surface-blue-6"
                    :title="__('Nowe dokumenty')"
                  />
                </button>
                <!-- Menu poza przyciskiem zwijania: klik w menu nie zwija sekcji. -->
                <Dropdown
                  v-if="stan.czyAdmin && wiersz.sekcja"
                  :options="menuSekcji(wiersz)"
                  placement="right"
                >
                  <Button size="sm" variant="ghost" icon="more-horizontal" :aria-label="__('Działania')" />
                </Dropdown>
              </div>
              <div
                v-else
                class="flex items-center gap-3 rounded-lg border border-outline-gray-2 p-3 transition-colors"
                :class="[
                  wiersz.doc.plik ? 'cursor-pointer hover:bg-surface-gray-1' : 'cursor-not-allowed opacity-70',
                  { 'ml-6': wiersz.wFolderze },
                ]"
                @click="wiersz.doc.plik && openDocument(wiersz.doc)"
              >
                <FeatherIcon name="file-text" class="h-5 w-5 shrink-0 text-ink-gray-6" />
                <div class="flex min-w-0 flex-1 flex-col gap-0.5">
                  <div class="truncate text-sm-medium text-ink-gray-8">{{ wiersz.doc.tytul }}</div>
                  <div class="flex items-center gap-2">
                    <Badge
                      v-if="wiersz.doc.zaktualizowano"
                      :theme="wiersz.doc.nowosc ? 'blue' : 'gray'"
                      variant="subtle"
                      size="sm"
                      :label="ostatniaAktualizacjaLabel(wiersz.doc.zaktualizowano)"
                    />
                    <span v-else class="text-p-sm text-ink-gray-4">-</span>
                    <Badge
                      v-if="!wiersz.doc.plik"
                      theme="gray"
                      variant="subtle"
                      size="sm"
                      :label="__('Brak pliku')"
                    />
                  </div>
                </div>
                <div class="flex shrink-0 items-center gap-1" @click.stop>
                  <Button
                    v-if="wiersz.doc.plik"
                    variant="ghost"
                    :label="__('Pobierz')"
                    icon-left="download"
                    @click="downloadDocument(wiersz.doc)"
                  />
                  <template v-if="stan.czyAdmin">
                    <Button
                      v-if="linia === 'OZE'"
                      variant="ghost"
                      :label="__('Edytuj')"
                      @click="otworzEdycje(wiersz.doc)"
                    />
                    <FileUploader
                      :upload-args="{ private: true }"
                      :file-types="['.pdf']"
                      @success="(file) => onReplaceUploaded(wiersz.doc, file)"
                    >
                      <template #default="{ openFileSelector, uploading }">
                        <Button
                          variant="ghost"
                          :label="__('Zamień')"
                          :loading="uploading || (replaceDocument.loading && replacingName === wiersz.doc.name)"
                          @click="openFileSelector"
                        />
                      </template>
                    </FileUploader>
                    <Button
                      variant="ghost"
                      theme="red"
                      :label="__('Usuń')"
                      @click="openDeleteDialog(wiersz.doc)"
                    />
                  </template>
                </div>
              </div>
            </template>
          </div>
        </template>
      </template>
    </div>

    <!-- Dodaj dokument -->
    <Dialog v-model:open="showAddDialog" :title="__('Dodaj dokument')" size="md" @close="closeAddDialog">
      <template #default>
        <div class="flex flex-col gap-4">
          <FormControl
            v-model="addForm.tytul"
            type="text"
            :label="__('Tytuł')"
            :disabled="addDocument.loading"
          />
          <FormControl
            v-if="linia === 'OZE'"
            :model-value="addForm.kategoria"
            type="select"
            :label="__('Kategoria')"
            :options="kategoriaOpcje"
            :disabled="addDocument.loading"
            @update:model-value="
              (v) => {
                addForm.kategoria = v
                addForm.folder = ''
              }
            "
          />
          <FormControl
            v-if="linia === 'OZE' && folderyKategorii(stan.sekcje, addForm.kategoria).length"
            v-model="addForm.folder"
            type="select"
            :label="__('Folder (opcjonalnie)')"
            :options="folderOpcje(addForm.kategoria)"
            :disabled="addDocument.loading"
          />
          <FileUploader
            :upload-args="{ private: true }"
            :file-types="['.pdf']"
            @success="(file) => (addForm.plik_url = file.file_url)"
          >
            <template #default="{ openFileSelector, uploading }">
              <Button
                :label="addForm.plik_url ? __('Plik dodany') : __('Załącz plik PDF')"
                :icon-left="addForm.plik_url ? 'check' : 'paperclip'"
                :loading="uploading"
                @click="openFileSelector"
              />
            </template>
          </FileUploader>
          <ErrorMessage :message="addError" />
        </div>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button :label="__('Anuluj')" variant="outline" @click="closeAddDialog" />
          <Button
            :label="__('Zapisz')"
            variant="solid"
            :loading="addDocument.loading"
            :disabled="!addForm.tytul.trim() || !addForm.plik_url"
            @click="submitAddDocument"
          />
        </div>
      </template>
    </Dialog>

    <!-- Usuń dokument -->
    <Dialog v-model:open="showDeleteDialog" :title="__('Usuń dokument')" size="md" @close="closeDeleteDialog">
      <template #default>
        <div class="flex flex-col gap-4">
          <p class="text-p-base text-ink-gray-7">
            {{
              __('Dokument {0} zostanie trwale usunięty z katalogu.', [
                deleteTarget?.tytul || '',
              ])
            }}
          </p>
          <ErrorMessage :message="deleteError" />
        </div>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button :label="__('Anuluj')" variant="outline" @click="closeDeleteDialog" />
          <Button
            :label="__('Usuń')"
            variant="solid"
            theme="red"
            :loading="deleteDocument.loading"
            @click="confirmDelete"
          />
        </div>
      </template>
    </Dialog>

    <!-- Edytuj dokument OZE (ops#438): tytuł, kategoria, folder -->
    <Dialog v-model:open="edycja.open" :title="__('Edytuj dokument')" size="md">
      <template #default>
        <div class="flex flex-col gap-4">
          <FormControl v-model="edycja.tytul" type="text" :label="__('Tytuł')" :disabled="edycja.zapis" />
          <FormControl
            :model-value="edycja.kategoria"
            type="select"
            :label="__('Kategoria')"
            :options="kategoriaOpcje"
            :disabled="edycja.zapis"
            @update:model-value="
              (v) => {
                edycja.kategoria = v
                edycja.folder = ''
              }
            "
          />
          <FormControl
            v-if="folderyKategorii(stan.sekcje, edycja.kategoria).length"
            v-model="edycja.folder"
            type="select"
            :label="__('Folder (opcjonalnie)')"
            :options="folderOpcje(edycja.kategoria)"
            :disabled="edycja.zapis"
          />
          <ErrorMessage :message="edycja.blad" />
        </div>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button :label="__('Anuluj')" variant="outline" @click="edycja.open = false" />
          <Button
            :label="__('Zapisz')"
            variant="solid"
            :loading="edycja.zapis"
            :disabled="!edycja.tytul.trim()"
            @click="zapiszEdycje"
          />
        </div>
      </template>
    </Dialog>

    <!-- Nowa kategoria / nowy folder / zmiana nazwy (ops#438) -->
    <Dialog v-model:open="dialogSekcji.open" :title="tytulDialoguSekcji" size="sm">
      <template #default>
        <div class="flex flex-col gap-4">
          <FormControl
            v-model="dialogSekcji.nazwa"
            type="text"
            :label="__('Nazwa')"
            :disabled="dialogSekcji.zapis"
            @keydown.enter="zapiszSekcje"
          />
          <ErrorMessage :message="dialogSekcji.blad" />
        </div>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button :label="__('Anuluj')" variant="outline" @click="dialogSekcji.open = false" />
          <Button
            :label="__('Zapisz')"
            variant="solid"
            :loading="dialogSekcji.zapis"
            :disabled="!dialogSekcji.nazwa.trim()"
            @click="zapiszSekcje"
          />
        </div>
      </template>
    </Dialog>

    <!-- Usuń kategorię / folder (ops#438) -->
    <Dialog
      v-model:open="usuwanieSekcji.open"
      :title="usuwanieSekcji.wiersz?.typ === 'folder' ? __('Usuń folder') : __('Usuń kategorię')"
      size="sm"
    >
      <template #default>
        <div class="flex flex-col gap-4">
          <p class="text-p-base text-ink-gray-7">
            {{
              usuwanieSekcji.wiersz?.typ === 'folder'
                ? __('Folder {0} zostanie usunięty.', [usuwanieSekcji.wiersz?.nazwa || ''])
                : __('Kategoria {0} zostanie usunięta.', [usuwanieSekcji.wiersz?.nazwa || ''])
            }}
          </p>
          <ErrorMessage :message="usuwanieSekcji.blad" />
        </div>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button :label="__('Anuluj')" variant="outline" @click="usuwanieSekcji.open = false" />
          <Button
            :label="__('Usuń')"
            variant="solid"
            theme="red"
            :loading="usuwanieSekcji.zapis"
            @click="potwierdzUsuniecieSekcji"
          />
        </div>
      </template>
    </Dialog>
  </div>
</template>

<script setup>
import CheckIcon from '@/components/Icons/CheckIcon.vue'
import {
  bladNazwySekcji,
  folderyKategorii,
  kluczSekcji,
  wierszeBiblioteki,
} from '@/utils/dokumentyKategorie'
import { onClickOutside } from '@vueuse/core'
import {
  Badge,
  Button,
  Dialog,
  Dropdown,
  ErrorMessage,
  FeatherIcon,
  FileUploader,
  FormControl,
  call,
  createResource,
  dayjs,
  toast,
} from 'frappe-ui'
import { computed, reactive, ref, watch } from 'vue'

const props = defineProps({
  linia: { type: String, required: true },
})

// --- Lista + stan lokalny ----------------------------------------------------
// Kształt deklarowany z góry i zawsze zastępowany nowym obiektem/tablicą przy
// aktualizacji — nigdy mutowany w miejscu (patrz coding-style.md), i nigdy
// bramkowany przez hasOwnProperty (patrz komentarz na górze pliku).
const stan = reactive({
  dokumenty: [],
  foldery: {},
  wojewodztwaUzytkownika: [],
  wojewodztwaOpcje: [],
  czyAdmin: false,
  // Drzewo kategorii i folderów OZE (ops#438): [{ name, nazwa, foldery: [{ name, nazwa }] }].
  sekcje: [],
})
const listError = ref('')

const listResource = createResource({
  url: 'crm.api.dokumenty.dokumenty_lista',
  params: { linia: props.linia },
  auto: true,
  onSuccess: (data) => {
    stan.dokumenty = data.dokumenty || []
    stan.foldery = data.foldery || {}
    stan.wojewodztwaUzytkownika = data.wojewodztwa_uzytkownika || []
    stan.wojewodztwaOpcje = data.wojewodztwa_opcje || []
    stan.czyAdmin = Boolean(data.czy_admin)
    stan.sekcje = data.sekcje || []
    listError.value = ''
  },
  onError: (err) => {
    listError.value = extractErrorMessage(err) || __('Nie udało się wczytać dokumentów')
  },
})

const initialLoading = computed(() => listResource.loading && !listResource.data)

function formatDate(value) {
  if (!value) return ''
  return dayjs(value).format('DD.MM.YYYY')
}

function ostatniaAktualizacjaLabel(value) {
  return __('Ostatnia aktualizacja: {0}', [formatDate(value)])
}

function markSeen(rodzaj, klucze) {
  if (!klucze.length) return
  call('crm.api.dokumenty.oznacz_odczyty', {
    rodzaj,
    klucze: JSON.stringify(klucze),
  }).catch(() => {
    // Best-effort: the UI already grayed the note locally. A failed write
    // here only means the note may reappear as "new" after a reload — not
    // worth surfacing as an error to the rep.
  })
}

// --- Tryb Czyste Powietrze: wybór województw + kafelki -----------------------

const selectedFolder = ref(null)
const selectedWojewodztwa = ref([])
const showWojDropdown = ref(false)
const wojDropdownRoot = ref(null)

onClickOutside(
  wojDropdownRoot,
  () => {
    showWojDropdown.value = false
  },
  { ignore: ['#dokumenty-woj-toggle-btn'] },
)

// Seed local selection from the server value whenever it (re)loads. Toggling
// updates selectedWojewodztwa directly without touching stan.wojewodztwaUzytkownika,
// so this watcher never fights the optimistic local update.
watch(
  () => stan.wojewodztwaUzytkownika,
  (val) => {
    selectedWojewodztwa.value = [...val]
  },
  { immediate: true },
)

function toggleWojewodztwo(woj) {
  const has = selectedWojewodztwa.value.includes(woj)
  selectedWojewodztwa.value = has
    ? selectedWojewodztwa.value.filter((w) => w !== woj)
    : [...selectedWojewodztwa.value, woj]

  call('crm.api.dokumenty.zapisz_wojewodztwa', {
    wojewodztwa: JSON.stringify(selectedWojewodztwa.value),
  }).catch(() => {
    toast.error(__('Nie udało się zapisać wyboru województw'))
  })
}

const wybraneWojewodztwaUporzadkowane = computed(() =>
  stan.wojewodztwaOpcje.filter((woj) => selectedWojewodztwa.value.includes(woj)),
)

function folderDocCount(woj) {
  return stan.dokumenty.filter((d) => d.wojewodztwo === woj).length
}

function folderIsNew(woj) {
  return Boolean(stan.foldery[woj]?.folder_nowosc)
}

function openFolder(woj) {
  markSeen('folder', [woj])
  if (stan.foldery[woj]) {
    stan.foldery = { ...stan.foldery, [woj]: { ...stan.foldery[woj], folder_nowosc: false } }
  }
  selectedFolder.value = woj
}

function backToFolders() {
  selectedFolder.value = null
}

// --- Lista plików (OZE root, albo wnętrze folderu CP) -------------------------

const visibleDocs = computed(() => {
  if (props.linia === 'Czyste Powietrze') {
    if (!selectedFolder.value) return []
    return stan.dokumenty.filter((d) => d.wojewodztwo === selectedFolder.value)
  }
  return stan.dokumenty
})

const visibleDocsWithFile = computed(() => visibleDocs.value.filter((d) => d.plik))

// Stan rozwinięcia sekcji OZE (ops#438). Zapamiętujemy zbiór ROZWINIĘTYCH,
// więc nowa kategoria albo folder startuje zwinięta. Każdy dostęp do
// localStorage w try/catch: bez pamięci przeglądarki strona działa dalej,
// tylko bez zapamiętania.
const kluczPamieci = `volteo-dokumenty-rozwiniete:${props.linia}`

function wczytajRozwiniete() {
  try {
    const wartosc = JSON.parse(localStorage.getItem(kluczPamieci) || '[]')
    return Array.isArray(wartosc) ? wartosc.filter((k) => typeof k === 'string') : []
  } catch (e) {
    return []
  }
}

const rozwiniete = ref(new Set(wczytajRozwiniete()))

function ustawRozwiniecie(klucz, rozwinieta) {
  const nowe = new Set(rozwiniete.value)
  if (rozwinieta) nowe.add(klucz)
  else nowe.delete(klucz)
  rozwiniete.value = nowe
  try {
    localStorage.setItem(kluczPamieci, JSON.stringify([...nowe]))
  } catch (e) {
    // Brak pamięci przeglądarki (tryb prywatny, limit): stan żyje do przeładowania.
  }
}

function przelaczSekcje(klucz) {
  ustawRozwiniecie(klucz, !rozwiniete.value.has(klucz))
}

// OZE: nagłówki kategorii i folderów + dokumenty rozwiniętych sekcji
// (`wierszeBiblioteki`, czysta funkcja z utils/dokumentyKategorie.js).
// CP nie ma kategorii: same dokumenty, jak płaska lista sprzed tej zmiany.
const wierszeListy = computed(() => {
  if (props.linia === 'OZE') {
    return wierszeBiblioteki(visibleDocs.value, stan.sekcje, rozwiniete.value, stan.czyAdmin)
  }
  return visibleDocs.value.map((doc) => ({ typ: 'dokument', klucz: doc.name, doc, wFolderze: false }))
})

const currentWojewodztwo = computed(() =>
  props.linia === 'Czyste Powietrze' ? selectedFolder.value || '' : '',
)

function openDocument(doc) {
  if (!doc.plik) return
  markSeen('dokument', [doc.name])
  setDocSeenLocally(doc.name)
  // Private file served by Frappe under the caller's existing session
  // cookie — a plain relative-URL open is enough, same-origin (precedent:
  // deal/UmowaTab.vue's generatePdf()).
  window.open(doc.plik, '_blank')
}

function downloadDocument(doc) {
  if (!doc.plik) return
  markSeen('dokument', [doc.name])
  setDocSeenLocally(doc.name)
  const a = document.createElement('a')
  a.href = doc.plik
  // Name the saved file after the actual filename (with extension), not
  // the human title — `doc.tytul` alone would save an extension-less file
  // on most browsers.
  a.download = decodeURIComponent(doc.plik.split('/').pop() || '')
  document.body.appendChild(a)
  a.click()
  a.remove()
}

function setDocSeenLocally(name) {
  stan.dokumenty = stan.dokumenty.map((d) => (d.name === name ? { ...d, nowosc: false } : d))
}

function handleDownloadZip() {
  const params = new URLSearchParams({ linia: props.linia })
  if (currentWojewodztwo.value) params.set('wojewodztwo', currentWojewodztwo.value)
  window.open(`/api/method/crm.api.dokumenty.pobierz_zip?${params.toString()}`)

  const keys = visibleDocs.value.filter((d) => d.plik).map((d) => d.name)
  if (!keys.length) return
  markSeen('dokument', keys)
  stan.dokumenty = stan.dokumenty.map((d) => (keys.includes(d.name) ? { ...d, nowosc: false } : d))
}

// --- Admin: Dodaj dokument -----------------------------------------------

const showAddDialog = ref(false)
const addForm = reactive({ tytul: '', plik_url: '', kategoria: '', folder: '' })
const addError = ref('')

// Pierwsza opcja to zawsze "Bez kategorii" (wartość '') -- kategoria nie
// jest wymagana, więc dropdown musi mieć sensowny wybrany domyślnie wpis.
const kategoriaOpcje = computed(() => [
  { label: __('Bez kategorii'), value: '' },
  ...stan.sekcje.map((kat) => ({ label: kat.nazwa, value: kat.nazwa })),
])

function folderOpcje(kategoria) {
  return [
    { label: __('Bez folderu'), value: '' },
    ...folderyKategorii(stan.sekcje, kategoria).map((folder) => ({ label: folder, value: folder })),
  ]
}

function openAddDialog() {
  addForm.tytul = ''
  addForm.plik_url = ''
  addForm.kategoria = ''
  addForm.folder = ''
  addError.value = ''
  showAddDialog.value = true
}

function closeAddDialog() {
  showAddDialog.value = false
  addForm.tytul = ''
  addForm.plik_url = ''
  addForm.kategoria = ''
  addForm.folder = ''
  addError.value = ''
}

const addDocument = createResource({
  url: 'crm.api.dokumenty.dodaj_dokument',
  onSuccess: () => {
    toast.success(__('Dokument dodany'))
    closeAddDialog()
    listResource.reload()
  },
  onError: (err) => {
    addError.value = extractErrorMessage(err) || __('Nie udało się dodać dokumentu')
  },
})

function submitAddDocument() {
  addError.value = ''
  if (!addForm.tytul.trim()) {
    addError.value = __('Podaj tytuł dokumentu')
    return
  }
  if (!addForm.plik_url) {
    addError.value = __('Załącz plik PDF')
    return
  }
  addDocument.submit({
    tytul: addForm.tytul.trim(),
    linia: props.linia,
    plik_url: addForm.plik_url,
    wojewodztwo: currentWojewodztwo.value,
    kategoria: props.linia === 'OZE' ? addForm.kategoria : '',
    folder: props.linia === 'OZE' ? addForm.folder : '',
  })
}

// --- Admin: Zamień plik -----------------------------------------------

const replacingName = ref('')

const replaceDocument = createResource({
  url: 'crm.api.dokumenty.zamien_plik',
  onSuccess: () => {
    toast.success(__('Plik podmieniony'))
    replacingName.value = ''
    listResource.reload()
  },
  onError: (err) => {
    replacingName.value = ''
    toast.error(extractErrorMessage(err) || __('Nie udało się podmienić pliku'))
  },
})

function onReplaceUploaded(doc, file) {
  replacingName.value = doc.name
  replaceDocument.submit({ dokument: doc.name, plik_url: file.file_url })
}

// --- Admin: Usuń dokument -----------------------------------------------

const showDeleteDialog = ref(false)
const deleteTarget = ref(null)
const deleteError = ref('')

const deleteDocument = createResource({
  url: 'crm.api.dokumenty.usun_dokument',
  onSuccess: () => {
    toast.success(__('Dokument usunięty'))
    closeDeleteDialog()
    listResource.reload()
  },
  onError: (err) => {
    deleteError.value = extractErrorMessage(err) || __('Nie udało się usunąć dokumentu')
  },
})

function openDeleteDialog(doc) {
  deleteTarget.value = doc
  deleteError.value = ''
  showDeleteDialog.value = true
}

function closeDeleteDialog() {
  showDeleteDialog.value = false
  deleteTarget.value = null
  deleteError.value = ''
}

function confirmDelete() {
  if (!deleteTarget.value) return
  deleteError.value = ''
  deleteDocument.submit({ dokument: deleteTarget.value.name })
}

// --- Admin: Edytuj dokument OZE (ops#438) -----------------------------------

const edycja = reactive({ open: false, dokument: '', tytul: '', kategoria: '', folder: '', blad: '', zapis: false })

function otworzEdycje(doc) {
  // Kategoria albo folder spoza drzewa (dokument z "Pozostałe") startuje jako
  // pusty wybór: serwer i tak odrzuciłby nieznaną wartość.
  const kategoria = stan.sekcje.some((k) => k.nazwa === doc.kategoria) ? doc.kategoria : ''
  const folder = folderyKategorii(stan.sekcje, kategoria).includes(doc.folder) ? doc.folder : ''
  Object.assign(edycja, {
    open: true,
    dokument: doc.name,
    tytul: doc.tytul || '',
    kategoria,
    folder,
    blad: '',
    zapis: false,
  })
}

async function zapiszEdycje() {
  edycja.blad = ''
  edycja.zapis = true
  try {
    await call('crm.api.dokumenty.edytuj_dokument', {
      dokument: edycja.dokument,
      tytul: edycja.tytul.trim(),
      kategoria: edycja.kategoria,
      folder: edycja.folder,
    })
    edycja.open = false
    toast.success(__('Dokument zapisany'))
    listResource.reload()
  } catch (err) {
    edycja.blad = extractErrorMessage(err) || __('Nie udało się zapisać dokumentu')
  } finally {
    edycja.zapis = false
  }
}

// --- Admin: kategorie i foldery (ops#438) --------------------------------------

// tryb: 'kategoria' (nowa kategoria), 'folder' (nowy folder w wiersz.nazwa),
// 'nazwa' (zmiana nazwy sekcji wiersz).
const dialogSekcji = reactive({ open: false, tryb: '', wiersz: null, nazwa: '', blad: '', zapis: false })

const tytulDialoguSekcji = computed(() => {
  if (dialogSekcji.tryb === 'kategoria') return __('Nowa kategoria')
  if (dialogSekcji.tryb === 'folder') return __('Nowy folder w kategorii {0}', [dialogSekcji.wiersz?.nazwa || ''])
  return __('Zmień nazwę')
})

function otworzDialogSekcji(tryb, wiersz = null) {
  Object.assign(dialogSekcji, {
    open: true,
    tryb,
    wiersz,
    nazwa: tryb === 'nazwa' ? wiersz.nazwa : '',
    blad: '',
    zapis: false,
  })
}

// Nazwy sąsiednich sekcji, wśród których nowa nazwa musi być unikalna.
function rodzenstwoDialogu() {
  const { tryb, wiersz } = dialogSekcji
  const kategorie = stan.sekcje.map((k) => k.nazwa)
  if (tryb === 'kategoria') return kategorie
  if (tryb === 'folder') return folderyKategorii(stan.sekcje, wiersz.nazwa)
  const sasiedzi = wiersz.typ === 'kategoria' ? kategorie : folderyKategorii(stan.sekcje, wiersz.kategoria)
  return sasiedzi.filter((n) => n !== wiersz.nazwa)
}

const BLEDY_NAZWY = {
  pusta: () => __('Podaj nazwę.'),
  ukosnik: () => __('Nazwa nie może zawierać znaku /.'),
  'za-dluga': () => __('Nazwa może mieć najwyżej 140 znaków.'),
  zajeta: () => __('Taka nazwa już istnieje w tym miejscu.'),
}

async function zapiszSekcje() {
  if (dialogSekcji.zapis) return
  const kodBledu = bladNazwySekcji(dialogSekcji.nazwa, rodzenstwoDialogu())
  if (kodBledu) {
    dialogSekcji.blad = BLEDY_NAZWY[kodBledu]()
    return
  }
  const { tryb, wiersz } = dialogSekcji
  const nazwa = dialogSekcji.nazwa.trim()
  dialogSekcji.blad = ''
  dialogSekcji.zapis = true
  try {
    if (tryb === 'nazwa') {
      await call('crm.api.dokumenty.zmien_nazwe_sekcji', { sekcja: wiersz.sekcja, nazwa })
      // Rozwinięta sekcja zostaje rozwinięta pod nową nazwą (klucz idzie po nazwie).
      if (wiersz.rozwinieta) {
        ustawRozwiniecie(wiersz.typ === 'kategoria' ? kluczSekcji(nazwa) : kluczSekcji(wiersz.kategoria, nazwa), true)
      }
    } else {
      await call('crm.api.dokumenty.dodaj_sekcje', {
        nazwa,
        kategoria: tryb === 'folder' ? wiersz.nazwa : '',
      })
      // Nowy folder ma być od razu widoczny: rozwiń jego kategorię.
      if (tryb === 'folder') ustawRozwiniecie(kluczSekcji(wiersz.nazwa), true)
    }
    dialogSekcji.open = false
    listResource.reload()
  } catch (err) {
    dialogSekcji.blad = extractErrorMessage(err) || __('Nie udało się zapisać')
  } finally {
    dialogSekcji.zapis = false
  }
}

function przesunSekcje(wiersz, kierunek) {
  call('crm.api.dokumenty.przesun_sekcje', { sekcja: wiersz.sekcja, kierunek })
    .then(() => listResource.reload())
    .catch((err) => toast.error(extractErrorMessage(err) || __('Nie udało się przesunąć')))
}

const usuwanieSekcji = reactive({ open: false, wiersz: null, blad: '', zapis: false })

function otworzUsuniecieSekcji(wiersz) {
  Object.assign(usuwanieSekcji, { open: true, wiersz, blad: '', zapis: false })
}

async function potwierdzUsuniecieSekcji() {
  usuwanieSekcji.blad = ''
  usuwanieSekcji.zapis = true
  try {
    await call('crm.api.dokumenty.usun_sekcje', { sekcja: usuwanieSekcji.wiersz.sekcja })
    usuwanieSekcji.open = false
    listResource.reload()
  } catch (err) {
    usuwanieSekcji.blad = extractErrorMessage(err) || __('Nie udało się usunąć')
  } finally {
    usuwanieSekcji.zapis = false
  }
}

function menuSekcji(wiersz) {
  return [
    { label: __('Zmień nazwę'), icon: 'edit-2', onClick: () => otworzDialogSekcji('nazwa', wiersz) },
    ...(wiersz.typ === 'kategoria'
      ? [{ label: __('Dodaj folder'), icon: 'folder-plus', onClick: () => otworzDialogSekcji('folder', wiersz) }]
      : []),
    { label: __('W górę'), icon: 'arrow-up', disabled: wiersz.pierwsza, onClick: () => przesunSekcje(wiersz, 'gora') },
    { label: __('W dół'), icon: 'arrow-down', disabled: wiersz.ostatnia, onClick: () => przesunSekcje(wiersz, 'dol') },
    { label: __('Usuń'), icon: 'trash-2', theme: 'red', onClick: () => otworzUsuniecieSekcji(wiersz) },
  ]
}

// --- Helpers -----------------------------------------------------------------------
// Precedent: deal/UmowaTab.vue's extractErrorMessage().
// Copied verbatim from the extractErrorMessage() pattern used across the
// deal tabs (useAutenti.js, KredytTab.vue, UmowaTab.vue, ...) — but that
// pattern was blind to the actual shape of errors thrown by frappe-ui's
// call() (see frontend/node_modules/frappe-ui/src/utils/frappeRequest.js
// ~L82-124): call() consumes _server_messages itself and re-throws an
// error whose `message` is just "{url} {exc_type}" and whose `messages` is
// the already-parsed array of server message strings (the Polish text
// lives there, not under `_server_messages`/`exception`). Without the
// `err.messages` branch below, the name-mismatch ValidationError always
// fell through to the raw "{url} {exc_type}" fallback instead of the
// server's Polish message. The old `_server_messages`/`exception` branches
// are kept as a fallback for any caller that isn't call().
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
    if (err && err.messages && err.messages.length) return err.messages[0]
    if (err && err.message) return err.message
  } catch (e) {
    /* fall through */
  }
  return ''
}
</script>
