<!--
  VOLTEO (ops#457): zbiorcze "Przypisz do" na liscie leadow ustawia handlowca
  (`lead_owner`) ta sama droga serwera co przycisk "Przypisz do" na stronie
  leada. Zapis przez `crm.api.volteo_leady.przekaz_handlowcowi_zbiorczo` (admin
  i backoffice, serwer odmawia niezaleznie, bez SMS). Po akcji okno pokazuje
  podsumowanie: ile przypisano i ktore leady pominieto wraz z powodem.
-->
<template>
  <Dialog v-model:open="show" :title="__('Przypisz do handlowca')" size="sm">
    <template #default>
      <div v-if="!podsumowanie" class="flex flex-col gap-4">
        <FormControl
          type="select"
          :label="__('Handlowiec')"
          v-model="wybrany"
          :options="opcje"
          :disabled="handlowcyResource.loading"
          :placeholder="__('Wybierz opcję')"
        />
        <p class="text-sm text-ink-gray-5">
          {{ __('Handlowiec zostanie przypisany do {0} zaznaczonych leadów.', [liczba]) }}
        </p>
        <ErrorMessage :message="blad" />
      </div>
      <div v-else class="flex flex-col gap-3" data-testid="handlowiec-zbiorczo-podsumowanie">
        <p class="text-sm text-ink-gray-9">
          {{ __('Przypisano leadów: {0}', [podsumowanie.przypisano]) }}
        </p>
        <div v-if="podsumowanie.pominieto.length" class="flex flex-col gap-1">
          <p class="text-sm text-ink-gray-7">
            {{ __('Pominięto: {0}', [podsumowanie.pominieto.length]) }}
          </p>
          <ul class="max-h-48 overflow-y-auto text-sm text-ink-gray-6">
            <li v-for="p in podsumowanie.pominieto" :key="p.lead">
              <span class="font-medium text-ink-gray-8">{{ p.lead }}</span>: {{ p.powod }}
            </li>
          </ul>
        </div>
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button v-if="podsumowanie" variant="solid" :label="__('Zamknij')" @click="zamknij" />
        <template v-else>
          <Button :label="__('Anuluj')" @click="show = false" />
          <Button
            variant="solid"
            :label="__('Zapisz')"
            :loading="wysylanie"
            :disabled="!wybrany || !liczba || wysylanie"
            @click="zapisz"
          />
        </template>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { Button, Dialog, ErrorMessage, FormControl, call, createResource } from 'frappe-ui'
import { computed, ref, watch } from 'vue'

const props = defineProps({
  selections: { type: Set, default: () => new Set() },
})
const emit = defineEmits(['reload'])
const show = defineModel({ type: Boolean, default: false })

const wybrany = ref('')
const wysylanie = ref(false)
const blad = ref('')
const podsumowanie = ref(null)

const liczba = computed(() => props.selections.size)

const handlowcyResource = createResource({
  url: 'crm.api.volteo_leady.handlowcy',
  auto: false,
})

const opcje = computed(() => [
  { label: '', value: '' },
  ...(handlowcyResource.data || []).map((h) => ({
    label: h.full_name || h.user,
    value: h.user,
  })),
])

watch(
  show,
  (otwarte) => {
    if (!otwarte) return
    wybrany.value = ''
    blad.value = ''
    podsumowanie.value = null
    if (!handlowcyResource.data) handlowcyResource.fetch()
  },
  { immediate: true },
)

async function zapisz() {
  if (!wybrany.value || wysylanie.value) return
  wysylanie.value = true
  blad.value = ''
  try {
    podsumowanie.value = await call('crm.api.volteo_leady.przekaz_handlowcowi_zbiorczo', {
      leady: Array.from(props.selections),
      handlowiec: wybrany.value,
    })
    emit('reload')
  } catch (err) {
    blad.value = err.messages?.[0] || __('Nie udało się przypisać leadów.')
  } finally {
    wysylanie.value = false
  }
}

function zamknij() {
  show.value = false
}
</script>
