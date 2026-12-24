<template>
  <!-- Loading Splash -->
  <div v-if="authState.loading" class="min-h-screen bg-[#F6F7F8] flex items-center justify-center">
    <div class="flex flex-col items-center gap-3">
      <img src="/brand-icon.png" alt="" class="w-12 h-12 rounded-[14px] shadow-sm" />
      <div class="flex items-center gap-2 text-[13px] text-zinc-500">
        <Loader2 class="w-4 h-4 animate-spin text-[#4F46E5]" :stroke-width="1.8" />
        <span>正在连接知识产权服务...</span>
      </div>
    </div>
  </div>

  <!-- Login View -->
  <LoginView v-else-if="!authState.authenticated" @logged-in="activeTab = 'dashboard'" />

  <!-- Main Workspace Shell (Elevated White Card + Indigo Accent) -->
  <div v-else class="min-h-screen flex bg-[#F6F7F8] text-[#18181B]">
    <aside
      class="shrink-0 bg-[#F6F7F8] border-r border-zinc-200/80 flex flex-col justify-between transition-[width] duration-200 ease-out sticky top-0 h-screen z-20 select-none"
      :class="collapsed ? 'w-[72px]' : 'w-[224px]'"
    >
      <div class="flex flex-col min-h-0 flex-1">
        <!-- Brand Header -->
        <div class="h-14 px-4 flex items-center justify-between gap-2 shrink-0">
          <div class="flex items-center gap-2.5 min-w-0">
            <img
              src="/brand-icon.png"
              alt="知识产权管理"
              class="w-8 h-8 rounded-[10px] shadow-[0_4px_12px_-4px_rgba(79,70,229,0.4)] shrink-0"
            />
            <span v-if="!collapsed" class="text-[14.5px] font-semibold tracking-[-0.02em] text-[#18181B] truncate">
              知识产权管理
            </span>
          </div>
          <button
            type="button"
            class="w-7 h-7 rounded-lg hover:bg-zinc-200/60 flex items-center justify-center text-zinc-500 cursor-pointer shrink-0"
            @click="collapsed = !collapsed"
          >
            <PanelLeftClose v-if="!collapsed" class="w-4 h-4" :stroke-width="1.7" />
            <PanelLeftOpen v-else class="w-4 h-4" :stroke-width="1.7" />
          </button>
        </div>

        <!-- Nav Groups -->
        <nav class="flex-1 overflow-y-auto px-3 py-2 space-y-5">
          <div v-for="group in navGroups" :key="group.title" class="space-y-1">
            <div v-if="!collapsed" class="px-2.5 pb-1 text-[11px] font-medium text-zinc-400">
              {{ group.title }}
            </div>
            <button
              v-for="item in group.items"
              :key="item.key"
              type="button"
              :title="collapsed ? item.label : ''"
              class="relative w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-[13px] transition cursor-pointer"
              :class="[
                collapsed ? 'justify-center px-0' : '',
                activeTab === item.key
                  ? 'bg-white text-[#18181B] font-medium border border-zinc-200/80 shadow-[0_1px_3px_rgba(79,70,229,0.08)]'
                  : 'text-zinc-600 hover:bg-zinc-200/50 hover:text-[#18181B] border border-transparent',
              ]"
              @click="activeTab = item.key"
            >
              <span
                v-if="activeTab === item.key"
                class="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-[#4F46E5]"
              ></span>
              <component
                :is="item.icon"
                class="w-4 h-4 shrink-0"
                :class="activeTab === item.key ? 'text-[#4F46E5]' : 'text-zinc-500'"
                :stroke-width="1.8"
              />
              <span v-if="!collapsed" class="truncate flex-1 text-left">{{ item.label }}</span>
            </button>
          </div>
        </nav>
      </div>

      <!-- User Footer -->
      <div class="p-3 border-t border-zinc-200/70">
        <div
          class="flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl bg-white/85 border border-zinc-200/70"
          :class="collapsed ? 'justify-center px-0' : ''"
        >
          <div class="flex items-center gap-2.5 min-w-0">
            <div class="w-7 h-7 rounded-full bg-[#4F46E5] text-white text-[11.5px] font-semibold flex items-center justify-center shrink-0">
              {{ (authState.user?.display_name || '法').slice(0, 1) }}
            </div>
            <div v-if="!collapsed" class="min-w-0">
              <div class="text-[12.5px] font-medium text-[#18181B] truncate">
                {{ authState.user?.display_name || authState.user?.username }}
              </div>
              <div class="text-[10.5px] text-zinc-400 truncate">
                {{ authState.user?.role_label || authState.user?.role || '成员' }}
              </div>
            </div>
          </div>
          <div v-if="!collapsed" class="flex items-center gap-0.5 shrink-0">
            <button
              type="button"
              title="修改登录口令"
              class="w-7 h-7 rounded-lg hover:bg-zinc-100 flex items-center justify-center text-zinc-400 hover:text-[#4F46E5] transition cursor-pointer"
              @click="pwdOpen = true"
            >
              <KeyRound class="w-3.5 h-3.5" :stroke-width="1.8" />
            </button>
            <button
              type="button"
              title="退出登录"
              class="w-7 h-7 rounded-lg hover:bg-zinc-100 flex items-center justify-center text-zinc-400 hover:text-red-600 transition cursor-pointer"
              @click="handleLogout"
            >
              <LogOut class="w-3.5 h-3.5" :stroke-width="1.8" />
            </button>
          </div>
        </div>
      </div>
    </aside>

    <!-- Main Column -->
    <div class="flex-1 min-w-0 flex flex-col">
      <!-- Sticky Topbar -->
      <header class="h-14 px-6 bg-[#F6F7F8]/90 backdrop-blur-md border-b border-zinc-200/70 sticky top-0 z-10 flex items-center justify-between gap-4">
        <div class="text-[14px] font-semibold text-[#18181B] truncate">{{ currentNavLabel }}</div>

        <div class="flex items-center gap-2.5">
          <button
            type="button"
            class="h-8.5 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] text-zinc-500 hover:border-indigo-300 flex items-center gap-2 cursor-pointer"
            @click="cmdOpen = true"
          >
            <Search class="w-3.5 h-3.5 text-zinc-400" :stroke-width="1.8" />
            <span class="hidden sm:inline">搜索商标、注册号或跳转...</span>
            <kbd class="px-1.5 py-0.5 text-[10px] font-medium bg-zinc-100 border border-zinc-200 rounded text-zinc-500">
              Ctrl K
            </kbd>
          </button>

          <span class="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white border border-zinc-200/80 text-[11px] font-medium text-zinc-600">
            <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
            在线
          </span>
        </div>
      </header>

      <!-- Page Stage -->
      <main class="flex-1 p-5 lg:p-6 max-w-[1440px] w-full mx-auto">
        <KeepAlive :max="10">
          <DashboardView
            v-if="activeTab === 'dashboard'"
            key="dashboard"
            @navigate="activeTab = $event"
            @open-asset="openAssetId = $event"
          />
          <AssetsView
            v-else-if="activeTab === 'assets'"
            ref="assetsViewRef"
            key="assets"
            @open-asset="openAssetId = $event"
            @create-asset="openAssetForm(null)"
          />
          <AnalyticsView
            v-else-if="activeTab === 'analytics'"
            key="analytics"
            @open-asset="openAssetId = $event"
          />
          <ProceduresView
            v-else-if="activeTab === 'procedures'"
            key="procedures"
            @open-asset="openAssetId = $event"
          />
          <LicensesView
            v-else-if="activeTab === 'licenses'"
            key="licenses"
            @open-asset="openAssetId = $event"
          />
          <DeadlinesView
            v-else-if="activeTab === 'deadlines'"
            key="deadlines"
            @open-asset="openAssetId = $event"
          />
          <AccountsView v-else-if="activeTab === 'accounts'" key="accounts" />
          <FeesView
            v-else-if="activeTab === 'fees'"
            key="fees"
            @open-asset="openAssetId = $event"
          />
          <AdminView v-else key="admin" />
        </KeepAlive>
      </main>
    </div>

    <!-- Command Palette, Asset Drawer & Create/Edit Modal -->
    <CommandPalette
      :open="cmdOpen"
      @close="cmdOpen = false"
      @navigate="activeTab = $event"
      @open-asset="openAssetId = $event"
    />
    <AssetDetailDrawer
      ref="drawerRef"
      :asset-id="openAssetId"
      @close="openAssetId = null"
      @edit="openAssetForm($event)"
      @changed="onAssetsChanged"
    />
    <AssetFormModal
      :open="assetFormOpen"
      :asset="editingAsset"
      @close="assetFormOpen = false"
      @saved="onAssetFormSaved"
    />
    <ChangePasswordModal :open="pwdOpen" @close="pwdOpen = false" />
    <ConfirmModal />

    <!-- Toast Stack -->
    <div class="fixed bottom-5 right-5 z-50 space-y-2 pointer-events-none">
      <div
        v-for="t in toastList"
        :key="t.id"
        class="pointer-events-auto px-4 py-2.5 rounded-full shadow-lg border text-[12.5px] font-medium flex items-center gap-2 bg-white"
        :class="t.type === 'error' ? 'border-red-200 text-red-700' : 'border-zinc-200 text-[#18181B]'"
      >
        <span class="w-1.5 h-1.5 rounded-full" :class="t.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'"></span>
        <span>{{ t.message }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue';
import {
  ArrowLeftRight,
  BarChart3,
  Bell,
  KeyRound,
  LayoutGrid,
  Loader2,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Search,
  Settings,
  ShieldCheck,
  Wallet,
} from 'lucide-vue-next';
import { authState, bootstrapSession, logout, notify, toastList } from './api/client';
import LoginView from './components/LoginView.vue';
import CommandPalette from './components/CommandPalette.vue';
import AssetDetailDrawer from './components/AssetDetailDrawer.vue';
import AssetFormModal from './components/AssetFormModal.vue';
import ChangePasswordModal from './components/ChangePasswordModal.vue';
import ConfirmModal from './components/ConfirmModal.vue';
import DashboardView from './views/DashboardView.vue';

const AssetsView = defineAsyncComponent(() => import('./views/AssetsView.vue'));
const AnalyticsView = defineAsyncComponent(() => import('./views/AnalyticsView.vue'));
const ProceduresView = defineAsyncComponent(() => import('./views/ProceduresView.vue'));
const LicensesView = defineAsyncComponent(() => import('./views/LicensesView.vue'));
const DeadlinesView = defineAsyncComponent(() => import('./views/DeadlinesView.vue'));
const AccountsView = defineAsyncComponent(() => import('./views/AccountsView.vue'));
const FeesView = defineAsyncComponent(() => import('./views/FeesView.vue'));
const AdminView = defineAsyncComponent(() => import('./views/AdminView.vue'));

const activeTab = ref('dashboard');
const collapsed = ref(false);
const cmdOpen = ref(false);
const pwdOpen = ref(false);
const openAssetId = ref(null);
const assetFormOpen = ref(false);
const editingAsset = ref(null);
const assetsViewRef = ref(null);
const drawerRef = ref(null);

const navGroups = [
  {
    title: '核心台账',
    items: [
      { key: 'dashboard', label: '工作台', icon: LayoutGrid },
      { key: 'assets', label: '权利台账', icon: ShieldCheck },
      { key: 'procedures', label: '争议与维权', icon: Scale },
      { key: 'licenses', label: '许可与权属', icon: ArrowLeftRight },
    ],
  },
  {
    title: '风控与分析',
    items: [
      { key: 'deadlines', label: '期限监控', icon: Bell },
      { key: 'analytics', label: '统计分析', icon: BarChart3 },
    ],
  },
  {
    title: '运营与系统',
    items: [
      { key: 'fees', label: '费用台账', icon: Wallet },
      { key: 'accounts', label: '外部平台账号', icon: KeyRound },
      { key: 'admin', label: '系统管理', icon: Settings },
    ],
  },
];

const currentNavLabel = computed(() => {
  for (const g of navGroups) {
    const hit = g.items.find((i) => i.key === activeTab.value);
    if (hit) return hit.label;
  }
  return '工作台';
});

function openAssetForm(asset) {
  editingAsset.value = asset || null;
  assetFormOpen.value = true;
}

function onAssetsChanged() {
  assetsViewRef.value?.reload?.();
}

function onAssetFormSaved(saved) {
  assetsViewRef.value?.reload?.();
  if (openAssetId.value && saved?.id === openAssetId.value) {
    drawerRef.value?.reload?.();
  }
}

async function handleLogout() {
  await logout();
  notify('已安全退出登录', 'success');
}

function onKeyDown(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    cmdOpen.value = !cmdOpen.value;
  } else if (e.key === 'Escape' && openAssetId.value) {
    openAssetId.value = null;
  }
}

onMounted(() => {
  bootstrapSession();
  window.addEventListener('keydown', onKeyDown);
});

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown);
});
</script>
