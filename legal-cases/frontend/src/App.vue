<template>
  <div v-if="authState.loading" class="min-h-screen bg-[#F6F7F8] flex items-center justify-center">
    <Loader2 class="w-6 h-6 animate-spin text-[#2563EB]" :stroke-width="1.75" />
  </div>

  <LoginView v-else-if="!authState.authenticated" @logged-in="bootstrapSession" />

  <div v-else class="min-h-screen bg-[#F6F7F8] flex text-[#18181B]">
    <!-- Sidebar (Elevated White Card + Judicial Blue Accent) -->
    <aside
      class="shrink-0 bg-[#F6F7F8] border-r border-zinc-200/80 flex flex-col transition-all duration-200 select-none sticky top-0 h-screen z-20"
      :class="sidebarCollapsed ? 'w-[72px]' : 'w-[224px]'"
    >
      <div class="h-14 px-4 flex items-center justify-between gap-2 shrink-0">
        <div class="flex items-center gap-2.5 min-w-0">
          <img src="/brand-icon.png" alt="诉讼案件管理" class="w-8 h-8 rounded-[10px] shrink-0 shadow-[0_4px_12px_-4px_rgba(37,99,235,0.4)]" />
          <span v-if="!sidebarCollapsed" class="text-[14px] font-semibold tracking-[-0.02em] text-[#18181B] truncate">
            诉讼案件管理
          </span>
        </div>
        <button
          type="button"
          class="w-7 h-7 rounded-lg hover:bg-zinc-200/60 flex items-center justify-center text-zinc-500 cursor-pointer shrink-0"
          @click="sidebarCollapsed = !sidebarCollapsed"
        >
          <PanelLeftClose v-if="!sidebarCollapsed" class="w-4 h-4" :stroke-width="1.75" />
          <PanelLeftOpen v-else class="w-4 h-4" :stroke-width="1.75" />
        </button>
      </div>

      <nav class="flex-1 overflow-y-auto px-3 py-2 space-y-5">
        <div v-for="group in navGroups" :key="group.title" class="space-y-1">
          <div v-if="!sidebarCollapsed" class="px-2.5 pb-1 text-[11px] font-medium text-[#6E6E73]">
            {{ group.title }}
          </div>
          <button
            v-for="item in group.items"
            :key="item.key"
            type="button"
            :title="sidebarCollapsed ? item.label : ''"
            class="relative w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-[13px] transition cursor-pointer"
            :class="[
              sidebarCollapsed ? 'justify-center px-0' : '',
              activeTab === item.key
                ? 'bg-white text-[#18181B] font-medium border border-zinc-200/80 shadow-[0_1px_3px_rgba(37,99,235,0.08)]'
                : 'text-zinc-600 hover:bg-zinc-200/50 hover:text-[#18181B] border border-transparent',
            ]"
            @click="switchTab(item.key)"
          >
            <span
              v-if="activeTab === item.key"
              class="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-[#2563EB]"
            ></span>
            <component
              :is="item.icon"
              class="w-4 h-4 shrink-0"
              :class="activeTab === item.key ? 'text-[#2563EB]' : 'text-zinc-500'"
              :stroke-width="1.75"
            />
            <span v-if="!sidebarCollapsed" class="truncate flex-1 text-left">{{ item.label }}</span>
          </button>
        </div>
      </nav>

      <!-- Current User -->
      <div class="p-3 border-t border-zinc-200/70">
        <div
          class="flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl bg-white/85 border border-zinc-200/70"
          :class="sidebarCollapsed ? 'justify-center px-0' : ''"
        >
          <div class="flex items-center gap-2.5 min-w-0">
            <span class="w-7 h-7 rounded-full bg-[#2563EB] text-white text-[12px] font-semibold flex items-center justify-center shrink-0">
              {{ (authState.user?.display_name || authState.user?.username || 'U').slice(0, 1) }}
            </span>
            <div v-if="!sidebarCollapsed" class="min-w-0">
              <div class="text-[13px] font-medium text-[#18181B] truncate">{{ authState.user?.display_name || authState.user?.username }}</div>
              <div class="text-[11px] text-[#6E6E73] truncate">{{ roleLabel }}</div>
            </div>
          </div>
          <div v-if="!sidebarCollapsed" class="flex items-center gap-0.5 shrink-0">
            <button
              type="button"
              title="修改登录口令"
              class="w-7 h-7 rounded-lg hover:bg-zinc-100 flex items-center justify-center text-zinc-500 hover:text-[#2563EB] transition cursor-pointer"
              @click="pwdOpen = true"
            >
              <KeyRound class="w-3.5 h-3.5" :stroke-width="1.75" />
            </button>
            <button
              type="button"
              title="退出登录"
              class="w-7 h-7 rounded-lg hover:bg-zinc-100 flex items-center justify-center text-zinc-500 hover:text-red-600 transition cursor-pointer"
              @click="logout"
            >
              <LogOut class="w-3.5 h-3.5" :stroke-width="1.75" />
            </button>
          </div>
        </div>
      </div>
    </aside>

    <!-- Main Content -->
    <div class="flex-1 min-w-0 flex flex-col">
      <!-- Top Bar (Compact Search + Sync Indicator) -->
      <header class="h-12 px-6 bg-[#F6F7F8]/90 backdrop-blur-md border-b border-zinc-200/70 flex items-center justify-between gap-4 sticky top-0 z-20">
        <button
          type="button"
          class="h-8 w-64 sm:w-80 px-3 rounded-full bg-white border border-zinc-200/90 text-[12px] text-[#6E6E73] hover:border-blue-300 flex items-center justify-between gap-2 cursor-pointer transition"
          @click="cmdOpen = true"
        >
          <span class="flex items-center gap-2 min-w-0">
            <Search class="w-3.5 h-3.5 text-zinc-500 shrink-0" :stroke-width="1.75" />
            <span class="truncate">搜索案件、案号、当事人...</span>
          </span>
          <kbd class="px-1.5 py-0.5 text-[10px] font-medium bg-zinc-100 border border-zinc-200 rounded text-[#6E6E73] shrink-0">Ctrl K</kbd>
        </button>

        <span class="hidden md:inline-flex items-center gap-1.5 px-2.5 h-7 rounded-full bg-white border border-zinc-200/80 text-[11px] font-medium text-zinc-600">
          <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
          在线
        </span>
      </header>

      <main class="flex-1 p-5 lg:p-6 max-w-[1440px] w-full mx-auto">
        <KeepAlive :max="10">
          <DashboardView
            v-if="activeTab === 'dashboard'"
            key="dashboard"
            @navigate="handleNavigate"
            @open-case="openCase"
          />
          <CasesView
            v-else-if="activeTab === 'cases'"
            ref="casesViewRef"
            key="cases"
            @open-case="openCase"
            @create-case="openCreateModal"
          />
          <TasksView
            v-else-if="activeTab === 'tasks'"
            key="tasks"
            @open-case="openCase"
          />
          <CalendarView
            v-else-if="activeTab === 'calendar'"
            key="calendar"
            @open-case="openCase"
          />
          <AnalyticsView
            v-else-if="activeTab === 'analytics'"
            key="analytics"
            @navigate="handleNavigate"
          />
          <ToolsView v-else-if="activeTab === 'tools'" key="tools" />
          <AdminView v-else-if="activeTab === 'admin'" key="admin" />
        </KeepAlive>
      </main>
    </div>

    <!-- Overlays -->
    <CommandPalette
      :open="cmdOpen"
      @close="cmdOpen = false"
      @navigate="switchTab"
      @open-case="openCase"
    />

    <CaseDetailDrawer
      :case-id="drawerCaseId"
      @close="drawerCaseId = null"
      @edit="openEditModal"
      @next-stage="openNextModal"
      @changed="refreshCasesView"
    />

    <CaseFormModal
      :open="formModal.open"
      :case-item="formModal.caseItem"
      :mode="formModal.mode"
      @close="formModal.open = false"
      @saved="handleFormSaved"
    />

    <ChangePasswordModal :open="pwdOpen" @close="pwdOpen = false" />

    <!-- Toasts -->
    <ConfirmModal />
    <div class="fixed bottom-5 right-5 z-50 space-y-2 pointer-events-none">
      <div
        v-for="t in toastList"
        :key="t.id"
        class="pointer-events-auto px-4 py-2.5 rounded-full shadow-lg border text-[13px] font-medium flex items-center gap-2 bg-white"
        :class="t.type === 'error' ? 'border-red-200 text-red-700' : 'border-zinc-200 text-[#18181B]'"
      >
        <span class="w-1.5 h-1.5 rounded-full" :class="t.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'"></span>
        <span>{{ t.message }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import {
  BarChart3,
  Calendar,
  CheckSquare,
  Folder,
  KeyRound,
  LayoutGrid,
  Loader2,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Wrench,
} from 'lucide-vue-next';
import { authState, bootstrapSession, logout, toastList } from './api/client';
import LoginView from './components/LoginView.vue';
import CommandPalette from './components/CommandPalette.vue';
import CaseDetailDrawer from './components/CaseDetailDrawer.vue';
import CaseFormModal from './components/CaseFormModal.vue';
import ChangePasswordModal from './components/ChangePasswordModal.vue';
import ConfirmModal from './components/ConfirmModal.vue';
import DashboardView from './views/DashboardView.vue';

const CasesView = defineAsyncComponent(() => import('./views/CasesView.vue'));
const TasksView = defineAsyncComponent(() => import('./views/TasksView.vue'));
const CalendarView = defineAsyncComponent(() => import('./views/CalendarView.vue'));
const AnalyticsView = defineAsyncComponent(() => import('./views/AnalyticsView.vue'));
const ToolsView = defineAsyncComponent(() => import('./views/ToolsView.vue'));
const AdminView = defineAsyncComponent(() => import('./views/AdminView.vue'));

const activeTab = ref('dashboard');
const sidebarCollapsed = ref(false);
const cmdOpen = ref(false);
const pwdOpen = ref(false);
const drawerCaseId = ref(null);
const casesViewRef = ref(null);

const formModal = reactive({ open: false, caseItem: null, mode: 'create' });

const navGroups = [
  {
    title: '核心',
    items: [
      { key: 'dashboard', label: '工作台', icon: LayoutGrid },
      { key: 'cases', label: '案件管理', icon: Folder },
      { key: 'tasks', label: '办案待办', icon: CheckSquare },
      { key: 'calendar', label: '开庭日历', icon: Calendar },
      { key: 'analytics', label: '诉讼统计', icon: BarChart3 },
    ],
  },
  {
    title: '专项',
    items: [
      { key: 'tools', label: '办案工具', icon: Wrench },
      { key: 'admin', label: '系统管理', icon: Settings },
    ],
  },
];

const roleLabel = computed(() => {
  const r = authState.user?.role;
  if (r === 'admin') return '管理员';
  if (r === 'editor') return '经办人';
  return '只读成员';
});

function switchTab(key) {
  activeTab.value = key;
}

async function handleNavigate(key, filterPatch) {
  activeTab.value = key;
  if (key === 'cases' && filterPatch) {
    await nextTick();
    setTimeout(() => casesViewRef.value?.applyFilter(filterPatch), 60);
  }
}

function openCase(id) {
  if (id) drawerCaseId.value = id;
}

function openCreateModal() {
  formModal.mode = 'create';
  formModal.caseItem = null;
  formModal.open = true;
}

function openEditModal(item) {
  formModal.mode = 'edit';
  formModal.caseItem = item;
  formModal.open = true;
}

function openNextModal(item) {
  formModal.mode = 'next';
  formModal.caseItem = item;
  formModal.open = true;
}

function refreshCasesView() {
  casesViewRef.value?.reload();
}

function handleFormSaved() {
  refreshCasesView();
  if (drawerCaseId.value) {
    const cur = drawerCaseId.value;
    drawerCaseId.value = null;
    nextTick(() => {
      drawerCaseId.value = cur;
    });
  }
}

function onKeyDown(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    cmdOpen.value = !cmdOpen.value;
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
