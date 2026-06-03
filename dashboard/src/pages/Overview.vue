<template>
  <div class="space-y-8">
    <h1 class="text-xl font-semibold text-ink-gray-9">Cluster Overview</h1>
    <div class="grid grid-cols-2 gap-px overflow-hidden rounded-lg bg-outline-gray-2 sm:grid-cols-4">
      <div v-for="s in stats" :key="s.label" class="bg-surface-white p-5">
        <p class="text-sm text-ink-gray-6">{{ s.label }}</p>
        <p class="mt-1 text-2xl font-semibold" :class="s.cls || 'text-ink-gray-9'">{{ s.value }}</p>
        <p v-if="s.sub" class="mt-1 text-xs text-ink-gray-5">{{ s.sub }}</p>
      </div>
    </div>
    <p class="text-sm text-ink-gray-5">Last sync to Central: {{ d.data?.last_sync || '—' }}</p>
  </div>
</template>
<script setup>
import { computed } from 'vue';
import { createResource } from 'frappe-ui';
const d = createResource({ url: 'press_billing_agent.dashboard.summary', auto: true });
const stats = computed(() => [
  { label: 'Resources', value: d.data?.resources ?? 0 },
  { label: 'Event log', value: d.data?.events ?? 0, sub: `${d.data?.unsynced_events ?? 0} unsynced` },
  { label: 'Usage meters', value: d.data?.meters ?? 0, sub: `${d.data?.unsynced_meters ?? 0} unsynced` },
  { label: 'Entitlement tokens', value: d.data?.tokens ?? 0 },
]);
</script>
