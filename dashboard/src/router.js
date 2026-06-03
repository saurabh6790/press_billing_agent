import { createRouter, createWebHistory } from 'vue-router';
const routes = [
  { path: '/', redirect: '/cluster' },
  { path: '/cluster', name: 'Overview', component: () => import('@/pages/Overview.vue') },
  { path: '/cluster/events', name: 'Events', component: () => import('@/pages/Events.vue') },
  { path: '/cluster/usage', name: 'Usage', component: () => import('@/pages/Usage.vue') },
  { path: '/cluster/plans', name: 'Plans', component: () => import('@/pages/Plans.vue') },
  { path: '/cluster/entitlements', name: 'Entitlements', component: () => import('@/pages/Entitlements.vue') },
  { path: '/cluster/sync', name: 'Sync', component: () => import('@/pages/Sync.vue') },
];
export default createRouter({ history: createWebHistory('/cluster'), routes });
