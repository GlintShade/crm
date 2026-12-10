<!--
  VOLTEO (issue #96, dwupoziomowy przydzial CC->handlowiec): samodzielny
  przycisk "Przekaz handlowcowi" z wlasnym Dialogiem w srodku, bez
  zaleznosci od trasy ani od zadnego rodzica poza `docname` -- ten sam
  komponent ma posluzyc panelowi na mapie leadow (issue L08/#97), gdzie nie
  ma dostepu do kontekstu strony leada. Wzorzec self-contained "przycisk +
  wlasny popover/dialog" jak `AssignTo.vue`, nie modal sterowany z zewnatrz
  jak pliki w `components/Modals/`.

  Lista handlowcow idzie z `crm.api.volteo_leady.handlowcy` (dostepna dla CC
  i adminow -- inaczej niz `widoczni_uzytkownicy`, ktora daloby CC spoza
  hierarchii pusta liste), zapis przez `crm.api.volteo_leady.
  przekaz_handlowcowi`; "Odepnij handlowca" (ops#427, tylko gdy lead ma
  handlowca) wola `odepnij_handlowca` z tym samym sprawdzeniem uprawnien na
  serwerze. Widocznosc SAMEGO przycisku w miejscu uzycia
  (Lead.vue: isCallCenter() || isVolteoAdmin() || isBackend(), ops#457) jest tylko kosmetyczna (UX)
  -- serwer egzekwuje uprawnienia niezaleznie (admin/BYPASS_ROLES, CC
  ustawiony jako custom_cc na TYM leadzie albo CC z flaga "Wszystkie leady",
  ops#425; przycisk jest widoczny dla kazdego CC, wiec flaga nie zmienia tu UI).
  ops#457 (decyzja wlasciciela 2026-12-10): backoffice i admin widza "Przypisz do",
  CC dalej "Przekaz handlowcowi"; ten sam serwer i to samo okno.
-->
<template>
  <Button
    :label="etykietaPrzycisku"
    icon-left="lucide-user-check"
    @click="otworz"
  />
  <Dialog v-model:open="show" :title="tytulOkna" size="sm">
    <template #default>
      <div class="flex flex-col gap-4">
        <FormControl
          type="select"
          :label="__('Handlowiec')"
          v-model="wybranyHandlowiec"
          :options="opcjeHandlowcow"
          :disabled="handlowcyResource.loading"
          :placeholder="__('Wybierz opcję')"
        />
        <div
          v-if="potwierdzOdpiecie"
          class="text-p-sm text-ink-gray-7"
          data-testid="odepnij-potwierdzenie"
        >
          {{ __('Odpiąć handlowca od tego leada? Lead zostanie bez handlowca.') }}
        </div>
        <ErrorMessage :message="blad" />
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button
          v-if="props.wlasciciel"
          class="mr-auto"
          theme="red"
          data-testid="odepnij-handlowca"
          :label="potwierdzOdpiecie ? __('Tak, odepnij') : __('Odepnij handlowca')"
          :loading="wysylanie && potwierdzOdpiecie"
          :disabled="wysylanie"
          @click="odepnij"
        />
        <Button :label="__('Anuluj')" @click="anuluj" />
        <Button
          variant="solid"
          :label="przypisuje ? __('Przypisz') : __('Przekaż')"
          :loading="wysylanie"
          :disabled="!wybranyHandlowiec || wysylanie || wybranyHandlowiec === props.wlasciciel"
          @click="przekaz"
        />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { call, createResource, toast } from 'frappe-ui'
import { computed, ref } from 'vue'
import { usersStore } from '@/stores/users'

const props = defineProps({
  docname: { type: String, required: true },
  // Aktualny handlowiec leada (lead_owner); pusty = lead bez handlowca.
  wlasciciel: { type: String, default: '' },
})

const { getUser, isVolteoAdmin, isBackend } = usersStore()

const przypisuje = computed(() => isVolteoAdmin() || isBackend())

const etykietaPrzycisku = computed(() => {
  if (!props.wlasciciel) return przypisuje.value ? __('Przypisz do') : __('Przekaż handlowcowi')
  const u = getUser(props.wlasciciel)
  return __('Handlowiec: {0}', [u?.full_name || props.wlasciciel])
})

const tytulOkna = computed(() => {
  if (props.wlasciciel) return __('Zmień handlowca')
  return przypisuje.value ? __('Przypisz do handlowca') : __('Przekaż handlowcowi')
})

const emit = defineEmits(['przekazano'])

const show = ref(false)
const wybranyHandlowiec = ref('')
const wysylanie = ref(false)
const blad = ref('')
const potwierdzOdpiecie = ref(false)

const handlowcyResource = createResource({
  url: 'crm.api.volteo_leady.handlowcy',
  auto: false,
})

const opcjeHandlowcow = computed(() => {
  const lista = (handlowcyResource.data || []).map((h) => ({
    label: h.full_name || h.user,
    value: h.user,
  }))
  return [{ label: '', value: '' }, ...lista]
})

function otworz() {
  blad.value = ''
  potwierdzOdpiecie.value = false
  wybranyHandlowiec.value = props.wlasciciel || ''
  show.value = true
  if (!handlowcyResource.data) {
    handlowcyResource.fetch()
  }
}

async function przekaz() {
  if (!wybranyHandlowiec.value || wysylanie.value) return
  wysylanie.value = true
  blad.value = ''
  try {
    await call('crm.api.volteo_leady.przekaz_handlowcowi', {
      lead: props.docname,
      handlowiec: wybranyHandlowiec.value,
    })
    toast.success(przypisuje.value ? __('Lead przypisany handlowcowi.') : __('Lead przekazany handlowcowi.'))
    show.value = false
    emit('przekazano', {
      docname: props.docname,
      handlowiec: wybranyHandlowiec.value,
    })
  } catch (err) {
    blad.value = err.messages?.[0] || __('Nie udało się przekazać leada handlowcowi.')
  } finally {
    wysylanie.value = false
  }
}

function anuluj() {
  potwierdzOdpiecie.value = false
  show.value = false
}

async function odepnij() {
  if (wysylanie.value) return
  if (!potwierdzOdpiecie.value) {
    potwierdzOdpiecie.value = true
    return
  }
  wysylanie.value = true
  blad.value = ''
  try {
    await call('crm.api.volteo_leady.odepnij_handlowca', { lead: props.docname })
    toast.success(__('Handlowiec odpięty od leada.'))
    show.value = false
    emit('przekazano', { docname: props.docname, handlowiec: '' })
  } catch (err) {
    blad.value = err.messages?.[0] || __('Nie udało się odpiąć handlowca.')
  } finally {
    wysylanie.value = false
  }
}
</script>
