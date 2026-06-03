<template>
  <div class="space-y-4">
    <h1 class="text-xl font-semibold text-ink-gray-9">Usage Meters</h1>
    <p class="text-sm text-ink-gray-6">Edge-aggregated rollups — counter (sum) / gauge (GB-days). Central never sees raw samples.</p>
    <table class="w-full text-sm">
      <thead><tr class="border-b border-outline-gray-2 text-left text-ink-gray-5">
        <th class="py-2 pr-4 font-normal">Resource</th><th class="py-2 pr-4 font-normal">Type</th><th class="py-2 pr-4 font-normal">Meter</th>
        <th class="py-2 pr-4 text-right font-normal">Quantity</th><th class="py-2 pr-4 font-normal">Status</th><th class="py-2 font-normal">Synced</th>
      </tr></thead>
      <tbody>
        <tr v-for="(u,i) in rows.data || []" :key="i" class="border-b border-outline-gray-1">
          <td class="py-2 pr-4 font-medium text-ink-gray-8">{{ u.resource_id }}</td>
          <td class="py-2 pr-4 text-ink-gray-7 capitalize">{{ u.resource_type }}</td>
          <td class="py-2 pr-4"><Badge variant="subtle" :theme="u.meter_type==='counter'?'blue':'purple'" :label="u.meter_type" /></td>
          <td class="py-2 pr-4 text-right text-ink-gray-8">{{ u.quantity }} {{ u.unit }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ u.status }}</td>
          <td class="py-2"><Badge variant="subtle" :theme="u.synced_to_central ? 'green' : 'gray'" :label="u.synced_to_central ? 'synced' : 'pending'" /></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { Badge, createResource } from 'frappe-ui';
const rows = createResource({ url: 'press_billing_agent.dashboard.usage_meters', auto: true });
</script>
