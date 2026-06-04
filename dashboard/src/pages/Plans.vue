<template>
  <div class="space-y-4">
    <div class="flex items-start justify-between">
      <div>
        <h1 class="text-xl font-semibold text-ink-gray-9">Plan Cache</h1>
        <p class="text-sm text-ink-gray-6">Pushed from Central; read-only. Lets the cluster render plans without calling Central.</p>
      </div>
      <button
        class="shrink-0 rounded bg-surface-gray-7 px-3 py-1.5 text-sm font-medium text-ink-white hover:bg-surface-gray-6"
        @click="openForm">Subscribe a resource</button>
    </div>

    <!-- Subscribe form: a subscription is born at the cluster, recorded in the event log, pushed to Central. -->
    <form v-if="showForm" class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-4" @submit.prevent="submit">
      <div class="grid grid-cols-2 gap-3">
        <label class="space-y-1">
          <span class="text-xs text-ink-gray-6">Team</span>
          <input v-model="form.team" list="teams" required placeholder="acme-corp"
            class="w-full rounded border border-outline-gray-2 bg-surface-white px-2 py-1.5 text-sm" />
          <datalist id="teams"><option v-for="t in opts.data?.teams || []" :key="t" :value="t" /></datalist>
        </label>
        <label class="space-y-1">
          <span class="text-xs text-ink-gray-6">Plan</span>
          <select v-model="form.plan" required class="w-full rounded border border-outline-gray-2 bg-surface-white px-2 py-1.5 text-sm">
            <option v-for="p in opts.data?.plans || []" :key="p.plan" :value="p.plan">{{ p.title || p.plan }}</option>
          </select>
        </label>
        <label class="space-y-1">
          <span class="text-xs text-ink-gray-6">Cluster</span>
          <select v-model="form.cluster" class="w-full rounded border border-outline-gray-2 bg-surface-white px-2 py-1.5 text-sm">
            <option value="">— any —</option>
            <option v-for="c in opts.data?.clusters || []" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
        <label class="space-y-1">
          <span class="text-xs text-ink-gray-6">Currency</span>
          <select v-model="form.currency" required class="w-full rounded border border-outline-gray-2 bg-surface-white px-2 py-1.5 text-sm">
            <option v-for="c in currencies" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
      </div>
      <div class="flex items-center gap-3">
        <button type="submit" :disabled="sub.loading"
          class="rounded bg-surface-gray-7 px-3 py-1.5 text-sm font-medium text-ink-white hover:bg-surface-gray-6 disabled:opacity-50">
          {{ sub.loading ? 'Subscribing…' : 'Subscribe' }}</button>
        <button type="button" class="text-sm text-ink-gray-6 hover:text-ink-gray-8" @click="showForm = false">Cancel</button>
        <span v-if="sub.error" class="text-sm text-red-600">{{ sub.error.messages?.[0] || 'Failed' }}</span>
      </div>
    </form>

    <p v-if="created" class="rounded bg-surface-green-1 px-3 py-2 text-sm text-ink-green-8">
      Subscribed <b>{{ created.resource_id }}</b> to {{ created.plan }} at {{ money(created.shown_rate, '') }} {{ created.currency }} — recorded in the event log.
    </p>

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
import { reactive, ref, computed, watch } from 'vue';
import { createResource } from 'frappe-ui';
import { money } from '../utils';

const rows = createResource({ url: 'press_billing_agent.dashboard.plan_cache', auto: true });
const opts = createResource({ url: 'press_billing_agent.provisioning.subscribe_options', auto: true });

const showForm = ref(false);
const created = ref(null);
const form = reactive({ team: '', plan: '', cluster: '', currency: '' });

const currencies = computed(() => opts.data?.plans?.find((p) => p.plan === form.plan)?.currencies || []);

function openForm() {
  created.value = null;
  showForm.value = true;
  if (!form.plan && opts.data?.plans?.length) form.plan = opts.data.plans[0].plan;
}

// Keep currency valid for the chosen plan.
watch([currencies, () => form.plan], () => {
  if (!currencies.value.includes(form.currency)) form.currency = currencies.value[0] || '';
});

const sub = createResource({
  url: 'press_billing_agent.provisioning.subscribe',
  onSuccess(data) {
    created.value = data;
    showForm.value = false;
    form.team = '';
    rows.reload();
  },
});

function submit() {
  sub.submit({ team: form.team, plan: form.plan, currency: form.currency, cluster: form.cluster || null });
}
</script>
