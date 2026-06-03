<template>
  <div class="space-y-4">
    <h1 class="text-xl font-semibold text-ink-gray-9">Plan Cache</h1>
    <p class="text-sm text-ink-gray-6">Pushed from Central; read-only. Lets the cluster render plans without calling Central.</p>
    <table class="w-full text-sm">
      <thead><tr class="border-b border-outline-gray-2 text-left text-ink-gray-5"><th class="py-2 pr-4 font-normal">Plan</th><th class="py-2 pr-4 font-normal">Title</th><th class="py-2 pr-4 font-normal">Cycle</th><th class="py-2 font-normal">Pushed</th></tr></thead>
      <tbody>
        <tr v-for="(p,i) in rows.data || []" :key="i" class="border-b border-outline-gray-1">
          <td class="py-2 pr-4 font-medium text-ink-gray-8">{{ p.name }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ p.title }}</td>
          <td class="py-2 pr-4 text-ink-gray-7">{{ p.billing_cycle }}</td>
          <td class="py-2 text-ink-gray-6">{{ (p.pushed_at||'').slice(0,16) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { createResource } from 'frappe-ui';
const rows = createResource({ url: 'press_billing_agent.dashboard.plan_cache', auto: true });
</script>
