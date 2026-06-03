<template>
  <div class="space-y-4">
    <h1 class="text-xl font-semibold text-ink-gray-9">Event Log</h1>
    <p class="text-sm text-ink-gray-6">Immutable, append-only — what actually ran. Central locks the shown rate.</p>
    <table class="w-full text-sm">
      <thead><tr class="border-b border-outline-gray-2 text-left text-ink-gray-5">
        <th class="py-2 pr-4 font-normal">Resource</th><th class="py-2 pr-4 font-normal">Plan</th><th class="py-2 pr-4 font-normal">Event</th>
        <th class="py-2 pr-4 font-normal">From</th><th class="py-2 pr-4 font-normal">To</th>
        <th class="py-2 pr-4 text-right font-normal">Shown rate</th><th class="py-2 font-normal">Synced</th>
      </tr></thead>
      <tbody>
        <tr v-for="(e,i) in rows.data || []" :key="i" class="border-b border-outline-gray-1">
          <td class="py-2 pr-4 font-medium text-ink-gray-8">{{ e.resource_id }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ e.plan }}</td>
          <td class="py-2 pr-4"><Badge variant="subtle" :theme="{subscribed:'green',changed:'blue',cancelled:'red'}[e.event_type]" :label="e.event_type" /></td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ (e.effective_from||'').slice(0,10) }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ e.effective_to ? e.effective_to.slice(0,10) : '— active' }}</td>
          <td class="py-2 pr-4 text-right text-ink-gray-8">{{ money(e.shown_rate) }}</td>
          <td class="py-2"><Badge variant="subtle" :theme="e.synced_to_central ? 'green' : 'gray'" :label="e.synced_to_central ? 'synced' : 'pending'" /></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { Badge, createResource } from 'frappe-ui';
import { money } from '../utils';
const rows = createResource({ url: 'press_billing_agent.dashboard.event_log', auto: true });
</script>
