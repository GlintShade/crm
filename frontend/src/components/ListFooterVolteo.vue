<template>
  <ListFooter v-model="pageLengthCount" :options="options">
    <template v-if="pokazZamrozenie" #left>
      <div class="flex items-center gap-3">
        <TabButtons
          v-model="pageLengthCount"
          :buttons="(options.pageLengthOptions || [20, 50, 100]).map((o) => ({ label: o, value: o }))"
        />
        <label
          class="flex cursor-pointer items-center gap-1.5 text-base text-ink-gray-7"
          :title="__('Pierwsze 3 kolumny zostają na miejscu przy przewijaniu w bok')"
        >
          <Switch v-model="zamroz" size="sm" />
          <span class="whitespace-nowrap">{{ __('Zamroź kolumny') }}</span>
        </label>
      </div>
    </template>
    <template #right>
      <div v-if="options.grupy" class="flex items-center gap-1 text-base text-ink-gray-5">
        {{ __('na grupę') }} &middot;
        {{ __('razem {0}, grup {1}', [options.grupy.razem, options.grupy.liczbaGrup]) }}
      </div>
      <div v-else class="flex items-center">
        <Button v-if="showLoadMore" :label="__('Load More')" @click="emit('loadMore')" />
        <div v-if="showLoadMore" class="mx-3 h-[80%] border-l" />
        <div class="flex items-center gap-1 text-base text-ink-gray-5">
          <div>{{ options.rowCount || '0' }}</div>
          <div>z</div>
          <div>{{ options.totalCount || '0' }}</div>
        </div>
      </div>
    </template>
  </ListFooter>
</template>
<script setup>
// Cienki wrapper na frappe-ui ListFooter, tłumaczący slot "right" na polski.
// ListFooter (frontend/node_modules/frappe-ui/src/components/ListView/ListFooter.vue)
// osadza gołe literały "Load More" / "of" bez __(), więc katalog pl.po nie może
// ich przechwycić. Slot "left" (TabButtons z page-length) zostaje domyślny z
// frappe-ui, chyba że lista poda `pokazZamrozenie` (ops#463, tylko leady): wtedy
// slot "left" to te same przyciski 20 / 50 / 100 plus przełącznik "Zamroź kolumny".
import { Button, ListFooter, Switch, TabButtons } from 'frappe-ui'
import { computed } from 'vue'

const props = defineProps({
  modelValue: {
    type: Number,
    default: 20,
  },
  options: {
    type: Object,
    default: () => ({
      rowCount: 0,
      totalCount: 0,
      pageLengthOptions: [20, 50, 100],
    }),
  },
  pokazZamrozenie: { type: Boolean, default: false },
})

const zamroz = defineModel('zamroz', { type: Boolean, default: false })

const emit = defineEmits(['update:modelValue', 'loadMore'])

const pageLengthCount = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

// Odtworzone 1:1 z oryginału ListFooter.vue (showLoadMore computed).
const showLoadMore = computed(() => {
  return (
    props.options.rowCount &&
    props.options.totalCount &&
    props.options.rowCount < props.options.totalCount
  )
})
</script>
