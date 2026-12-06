<template>
  <div
    v-if="stos.length && !visible"
    class="pointer-events-none absolute z-30 flex w-[320px] flex-col gap-2"
    :style="{ left: 'calc(100% + 8px)', top: top + 'px' }"
  >
    <div
      v-for="o in widoczne(stos)"
      :key="o.lead"
      class="pointer-events-auto flex flex-col gap-1.5 rounded-lg border border-outline-gray-2 border-l-[3px] bg-surface-base p-3 text-base text-ink-gray-8 shadow-lg"
    >
      <div class="flex items-center gap-1.5 whitespace-nowrap">
        <NotificationsIcon class="size-4" />
        <span class="font-medium text-ink-gray-9">
          {{ __('Nowy lead z Facebooka') }}
        </span>
        <div class="flex-1" />
        <span class="text-sm text-ink-gray-5">{{ o.kiedy.toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' }) }}</span>
        <button
          class="text-ink-gray-5 hover:text-ink-gray-8"
          :aria-label="__('Zamknij')"
          @click="zamknij(o.lead)"
        >
          <LucideX class="size-4" />
        </button>
      </div>
      <div class="text-lg font-semibold text-ink-gray-9">{{ o.imie }}</div>
      <div v-if="o.telefon" class="flex items-center gap-1.5">
        <LucidePhone class="size-3.5 text-ink-gray-5" />
        {{ o.telefon }}
      </div>
      <div class="flex flex-wrap gap-1">
        <Badge
          v-for="p in o.produkty"
          :key="p"
          variant="subtle"
          theme="blue"
          size="sm"
          :label="p"
        />
        <Badge
          v-if="zasadyDotacjiBadge(o.zasady)"
          variant="subtle"
          :theme="zasadyDotacjiBadge(o.zasady).kolor"
          size="md"
          :label="zasadyDotacjiBadge(o.zasady).etykieta"
        />
        <Badge
          v-for="t in rozbijTagi(o.produkt_reklamy)"
          :key="'r-' + t"
          variant="subtle"
          theme="orange"
          size="sm"
          :label="t"
        />
        <Badge v-if="o.region" :label="o.region" variant="subtle">
          <template #prefix><LucideMapPin class="size-3" /></template>
        </Badge>
      </div>
      <div>
        <Button
          :label="__('Otwórz lead')"
          variant="solid"
          @click="otworz(o.lead)"
        />
      </div>
    </div>
    <button
      v-if="ukryte(stos)"
      class="pointer-events-auto rounded-lg border border-outline-gray-2 bg-surface-base px-3 py-1.5 text-left text-sm text-ink-gray-6 shadow-lg hover:bg-surface-gray-2"
      @click="toggle()"
    >
      {{ __('i jeszcze {0} w Powiadomieniach', [ukryte(stos)]) }}
    </button>
  </div>
</template>
<script setup>
import NotificationsIcon from '@/components/Icons/NotificationsIcon.vue'
import LucideX from '~icons/lucide/x'
import LucidePhone from '~icons/lucide/phone'
import LucideMapPin from '~icons/lucide/map-pin'
import { Badge, Button } from 'frappe-ui'
import { globalStore } from '@/stores/global'
import { notificationsStore, visible } from '@/stores/notifications'
import { rozbijTagi } from '@/utils/tagiProduktow'
import { zasadyDotacjiBadge } from '@/utils/zasadyDotacji'
import { dodaj, usun, widoczne, ukryte } from '@/utils/nowyLead'
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'

const { $socket } = globalStore()
const { mark_as_read, toggle } = notificationsStore()
const router = useRouter()

const stos = ref([])
const top = ref(0)
let audio = null

function ustawGore() {
  // Gora okienka = gora wiersza "Powiadomienia" (takze przy zwinietym pasku).
  const btn = document.getElementById('notifications-btn')
  const rodzic = btn?.closest('.relative.flex.h-full')
  if (btn && rodzic) {
    top.value = btn.getBoundingClientRect().top - rodzic.getBoundingClientRect().top
  }
}

function sygnal() {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)()
    if (audio.state === 'suspended') audio.resume().catch(() => {})
    ;[880, 1320].forEach((hz, i) => {
      const osc = audio.createOscillator()
      const gain = audio.createGain()
      const t = audio.currentTime + i * 0.15
      osc.frequency.value = hz
      gain.gain.setValueAtTime(0.15, t)
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.14)
      osc.connect(gain).connect(audio.destination)
      osc.start(t)
      osc.stop(t + 0.15)
    })
  } catch (e) {
    // przegladarka moze blokowac dzwiek przed pierwszym klikiem
  }
}

function onNowyLead(okienko) {
  ustawGore()
  stos.value = dodaj(stos.value, { ...okienko, kiedy: new Date() })
  sygnal()
}

function zamknij(lead) {
  stos.value = usun(stos.value, lead)
}

function otworz(lead) {
  mark_as_read.params = { doc: lead }
  mark_as_read.reload()
  zamknij(lead)
  router.push({ name: 'Lead', params: { leadId: lead } })
}

onMounted(() => $socket.on('volteo_nowy_lead', onNowyLead))
onBeforeUnmount(() => $socket.off('volteo_nowy_lead', onNowyLead))
</script>
