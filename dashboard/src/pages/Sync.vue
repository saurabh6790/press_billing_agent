<template>
  <div class="space-y-4">
    <h1 class="text-xl font-semibold text-ink-gray-9">Sync Log</h1>
    <table class="w-full text-sm">
      <thead><tr class="border-b border-outline-gray-2 text-left text-ink-gray-5"><th class="py-2 pr-4 font-normal">When</th><th class="py-2 pr-4 font-normal">Direction</th><th class="py-2 pr-4 font-normal">Status</th><th class="py-2 pr-4 text-right font-normal">Events</th><th class="py-2 font-normal">Error</th></tr></thead>
      <tbody>
        <tr v-for="(s,i) in rows.data || []" :key="i" class="border-b border-outline-gray-1">
          <td class="py-2 pr-4 text-ink-gray-7">{{ (s.synced_at||'').slice(0,16) }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ s.direction }}</td>
          <td class="py-2 pr-4"><Badge variant="subtle" :theme="s.status==='success'?'green':'red'" :label="s.status" /></td>
          <td class="py-2 pr-4 text-right text-ink-gray-8">{{ s.event_count }}</td>
          <td class="py-2 text-ink-red-4">{{ s.error || '' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { Badge, createResource } from 'frappe-ui';
const rows = createResource({ url: 'press_billing_agent.dashboard.sync_log', auto: true });
</script>
