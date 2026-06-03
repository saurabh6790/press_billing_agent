<template>
  <div class="space-y-4">
    <h1 class="text-xl font-semibold text-ink-gray-9">Entitlements</h1>
    <p class="text-sm text-ink-gray-6">Central-issued tokens, verified offline. The enforcement decision drives running resources — an expired token keeps running.</p>
    <table class="w-full text-sm">
      <thead><tr class="border-b border-outline-gray-2 text-left text-ink-gray-5"><th class="py-2 pr-4 font-normal">Team</th><th class="py-2 pr-4 font-normal">Enforcement</th><th class="py-2 pr-4 font-normal">Suspend</th><th class="py-2 pr-4 font-normal">Terminate</th><th class="py-2 font-normal">Expires</th></tr></thead>
      <tbody>
        <tr v-for="(t,i) in rows.data || []" :key="i" class="border-b border-outline-gray-1">
          <td class="py-2 pr-4 font-medium text-ink-gray-8">{{ t.team }}</td>
          <td class="py-2 pr-4"><Badge variant="subtle" :theme="enforceTheme(t.enforcement)" :label="t.enforcement" /></td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ t.suspend ? 'yes' : '—' }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ t.terminate ? 'yes' : '—' }}</td>
          <td class="py-2 text-ink-gray-6">{{ (t.expires_at||'').slice(0,16) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { Badge, createResource } from 'frappe-ui';
import { enforceTheme } from '../utils';
const rows = createResource({ url: 'press_billing_agent.dashboard.entitlements', auto: true });
</script>
