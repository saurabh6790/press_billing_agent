<template>
  <div class="flex h-screen overflow-hidden bg-surface-white text-ink-gray-9">
    <aside class="flex w-60 shrink-0 flex-col border-r border-outline-gray-2 bg-surface-gray-1">
      <div class="flex items-center gap-2 p-3">
        <div class="flex size-7 items-center justify-center rounded bg-surface-gray-5 text-xs font-bold text-ink-white">SA</div>
        <div class="leading-tight"><p class="text-sm font-semibold text-ink-gray-9">Subscription Agent</p><p class="text-xs text-ink-gray-5">cluster ops</p></div>
      </div>
      <nav class="flex flex-1 flex-col gap-0.5 px-3">
        <router-link v-for="it in nav" :key="it.to" :to="it.to"
          class="flex items-center gap-2.5 rounded py-1.5 px-2.5 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
          exact-active-class="!bg-surface-white !text-ink-gray-9 shadow-sm">
          <component :is="it.icon" class="size-4 text-ink-gray-6" /><span>{{ it.label }}</span>
        </router-link>
      </nav>
    </aside>
    <main class="flex-1 overflow-auto"><div class="mx-auto max-w-5xl px-8 py-8"><router-view /></div></main>
  </div>
</template>
<script setup>
import LucideLayoutDashboard from '~icons/lucide/layout-dashboard';
import LucideList from '~icons/lucide/list';
import LucideGauge from '~icons/lucide/gauge';
import LucidePackage from '~icons/lucide/package';
import LucideShieldCheck from '~icons/lucide/shield-check';
import LucideRefreshCw from '~icons/lucide/refresh-cw';
const nav = [
  { label: 'Overview', to: '/cluster', icon: LucideLayoutDashboard },
  { label: 'Event Log', to: '/cluster/events', icon: LucideList },
  { label: 'Usage Meters', to: '/cluster/usage', icon: LucideGauge },
  { label: 'Plan Cache', to: '/cluster/plans', icon: LucidePackage },
  { label: 'Entitlements', to: '/cluster/entitlements', icon: LucideShieldCheck },
  { label: 'Sync Log', to: '/cluster/sync', icon: LucideRefreshCw },
];
</script>
