<template>
  <!-- ops#462: status handlowy Decyzja albo Odlozone wymaga daty kolejnego
       kontaktu. Okno tylko pyta o date i emituje `zapisz` z data albo
       `anuluj`; zapis robi wolajacy (LeadInlineCell.vue, SidePanelLayout.vue). -->
  <Dialog
    v-model:open="show"
    :title="usuniecie ? __('Ta data jest potrzebna') : __('Kiedy kolejny kontakt?')"
    :icon="{ name: 'lucide-info', theme: 'blue' }"
    @close="anuluj"
  >
    <template #default>
      <p class="-mt-2 mb-3 text-p-base text-ink-gray-7">
        {{ wyjasnienie }}
      </p>
      <ol
        class="mb-4 list-decimal space-y-1 rounded bg-surface-gray-2 py-2.5 pl-8 pr-3 text-p-sm text-ink-gray-7"
      >
        <li v-for="krok in kroki" :key="krok">{{ krok }}</li>
      </ol>
      <div class="mb-2 text-sm text-ink-gray-5">
        {{ __('Kolejny kontakt') }}
        <span class="text-ink-red-5">*</span>
      </div>
      <DatePicker
        v-model="data"
        :format="formatDaty"
        :min="dzis"
        variant="outline"
        :placeholder="__('Wybierz datę')"
        @update:modelValue="blad = ''"
      />
    </template>
    <template #actions>
      <div class="flex items-center justify-between gap-2">
        <div><ErrorMessage :message="blad" /></div>
        <div class="flex gap-2">
          <Button :label="__('Anuluj')" @click="anuluj" />
          <Button variant="solid" :label="__('Zapisz datę')" @click="zapisz" />
        </div>
      </div>
    </template>
  </Dialog>
</template>
<script setup>
import { getFormat } from '@/utils'
import { dataLokalnaISO } from '@/utils/leadyInline'
import { Dialog, DatePicker, ErrorMessage } from 'frappe-ui'
import { computed, ref } from 'vue'

const props = defineProps({
  // 'status': wybrano Decyzja albo Odlozone na leadzie bez daty;
  // 'usuniecie': proba skasowania daty przy takim statusie.
  wariant: { type: String, default: 'status' },
  status: { type: String, default: '' },
})
const emit = defineEmits(['zapisz', 'anuluj'])
const show = defineModel({ type: Boolean, default: false })

const usuniecie = computed(() => props.wariant === 'usuniecie')
const dzis = dataLokalnaISO()
const data = ref(dataLokalnaISO(new Date(), 1))
const blad = ref('')
const formatDaty = getFormat('', '', true, false, false)

const wyjasnienie = computed(() => {
  const zasada = __('To nie jest błąd CRM, tylko zasada pracy z leadem.')
  return usuniecie.value
    ? `${__('Przy statusie {0} lead musi mieć datę kolejnego kontaktu, więc nie da się jej usunąć.', [props.status])} ${zasada}`
    : `${__('Przy statusie {0} lead musi mieć datę kolejnego kontaktu, żeby każdy otwarty lead miał zaplanowany następny krok.', [props.status])} ${zasada}`
})

const kroki = computed(() =>
  usuniecie.value
    ? [
        __('Wybierz nową datę kolejnego kontaktu i kliknij „Zapisz datę”.'),
        __('Jeśli klient nie czeka już na kontakt, kliknij „Anuluj”, najpierw zmień status handlowy (na przykład na Odmowa), a potem możesz usunąć datę.'),
      ]
    : [
        __('Wybierz dzień, w którym zadzwonisz albo pojedziesz do klienta.'),
        __('Kliknij „Zapisz datę”. Status i data zapiszą się razem.'),
        __('Jeśli klient nie czeka już na kontakt, kliknij „Anuluj” i wybierz inny status, na przykład Odmowa.'),
      ],
)

let zamknieteZapisem = false

function zapisz() {
  if (!data.value) {
    blad.value = __('Najpierw wybierz datę w polu powyżej.')
    return
  }
  if (data.value < dzis) {
    blad.value = __('Wybierz dzisiejszą albo późniejszą datę.')
    return
  }
  zamknieteZapisem = true
  show.value = false
  emit('zapisz', data.value)
}

// @close odpala sie tez po zamknieciu z `zapisz`; emitujemy `anuluj` raz.
function anuluj() {
  if (zamknieteZapisem) return
  zamknieteZapisem = true
  show.value = false
  emit('anuluj')
}
</script>
