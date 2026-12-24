<template>
  <Transition name="drawer-backdrop">
    <div
      v-if="open"
      class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[6px] flex items-start justify-center pt-[12vh] px-4"
      @click.self="$emit('close')"
    >
      <Transition name="modal-spring" appear>
        <div
          class="w-full max-w-[580px] bg-white/95 backdrop-blur-xl border border-[#E5E7EB] rounded-[20px] shadow-[0_28px_80px_-20px_rgba(17,17,17,0.28)] overflow-hidden"
          role="dialog"
          aria-modal="true"
          aria-label="全局检索"
        >
          <div class="flex items-center gap-3 px-4 h-14 border-b border-[#EFEFF4]">
            <Search class="w-[18px] h-[18px] text-[#6E6E73] shrink-0" :stroke-width="1.7" />
            <input
              ref="inputRef"
              v-model="query"
              type="text"
              placeholder="搜索商标名称、注册号、主体，或输入模块名跳转..."
              class="flex-1 bg-transparent text-[14.5px] text-[#111111] placeholder:text-[#9CA3AF] focus:outline-none"
              @keydown="onKeydown"
            />
            <button
              v-if="query"
              type="button"
              class="px-2 py-0.5 text-[11px] font-medium text-[#6E6E73] hover:text-[#111111] bg-[#F5F5F7] hover:bg-[#E5E7EB]/70 rounded-md transition cursor-pointer"
              @click="clearQuery"
            >
              清空
            </button>
            <kbd class="px-2 py-0.5 text-[11px] font-medium text-[#8E8E93] bg-[#F5F5F7] border border-[#E5E7EB] rounded-md">
              ESC
            </kbd>
          </div>

          <div ref="listRef" class="max-h-[380px] overflow-y-auto p-2.5 space-y-3">
            <div v-if="loading" class="py-8 flex items-center justify-center gap-2 text-[13px] text-[#6E6E73]">
              <Loader2 class="w-4 h-4 animate-spin" :stroke-width="1.7" />
              <span>正在检索资产库...</span>
            </div>

            <template v-else>
              <div v-if="results.length">
                <div class="px-2.5 pb-1.5 text-[11px] font-medium text-[#8E8E93] tracking-wide">
                  匹配资产
                </div>
                <button
                  v-for="(item, idx) in results"
                  :key="item.id"
                  :data-cmdk-idx="idx"
                  type="button"
                  class="w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-[12px] text-left transition cursor-pointer"
                  :class="activeIndex === idx ? 'bg-[#EFEFF4] ring-1 ring-[#D1D5DB]' : 'hover:bg-[#F5F5F7]'"
                  @mouseenter="activeIndex = idx"
                  @click="pickAsset(item)"
                >
                  <div class="flex items-center gap-3 min-w-0">
                    <div class="w-8 h-8 rounded-[8px] bg-[#F5F5F7] border border-[#E5E7EB] overflow-hidden shrink-0 flex items-center justify-center">
                      <img
                        v-if="item.image_url"
                        :src="item.image_url"
                        alt=""
                        class="w-full h-full object-contain bg-white"
                      />
                      <Stamp v-else class="w-4 h-4 text-[#8E8E93]" :stroke-width="1.6" />
                    </div>
                    <div class="min-w-0">
                      <div class="text-[13.5px] font-medium text-[#111111] truncate">
                        {{ item.name || '未命名资产' }}
                      </div>
                      <div class="text-[12px] text-[#6E6E73] truncate num-tabular">
                        {{ assetTypeLabel(item.type) }}
                        <span v-if="item.tm_class">· 第 {{ item.tm_class }} 类</span>
                        <span v-if="item.reg_no">· {{ item.reg_no }}</span>
                      </div>
                    </div>
                  </div>
                  <span
                    class="shrink-0 text-[11px] font-medium px-2 py-0.5 rounded-full border"
                    :class="statusPillClass(item.status)"
                  >
                    {{ item.status || '未知' }}
                  </span>
                </button>
              </div>

              <div v-else-if="query.trim() && !filteredNavs.length" class="py-8 text-center text-[13px] text-[#6E6E73]">
                未找到匹配的资产或模块，请尝试缩短关键词
              </div>

              <div v-if="!query.trim() && recentAssets.length">
                <div class="flex items-center justify-between px-2.5 pb-1.5">
                  <span class="text-[11px] font-medium text-[#8E8E93] tracking-wide">最近访问</span>
                  <button
                    type="button"
                    class="text-[11px] text-[#8E8E93] hover:text-[#111111] cursor-pointer"
                    @click="clearRecent"
                  >
                    清除记录
                  </button>
                </div>
                <button
                  v-for="(item, idx) in recentAssets"
                  :key="`recent-${item.id}`"
                  :data-cmdk-idx="idx"
                  type="button"
                  class="w-full flex items-center justify-between gap-3 px-3 py-2 rounded-[12px] text-left transition cursor-pointer"
                  :class="activeIndex === idx ? 'bg-[#EFEFF4] ring-1 ring-[#D1D5DB]' : 'hover:bg-[#F5F5F7]'"
                  @mouseenter="activeIndex = idx"
                  @click="pickAsset(item)"
                >
                  <div class="flex items-center gap-2.5 min-w-0">
                    <Clock class="w-3.5 h-3.5 text-[#8E8E93] shrink-0" :stroke-width="1.7" />
                    <div class="min-w-0">
                      <div class="text-[13px] font-medium text-[#111111] truncate">
                        {{ item.name }}
                      </div>
                      <div class="text-[11.5px] text-[#6E6E73] truncate num-tabular">
                        {{ item.subtitle }}
                      </div>
                    </div>
                  </div>
                  <span
                    v-if="item.status"
                    class="shrink-0 text-[11px] font-medium px-2 py-0.5 rounded-full border"
                    :class="statusPillClass(item.status)"
                  >
                    {{ item.status }}
                  </span>
                </button>
              </div>

              <div v-if="filteredNavs.length">
                <div class="px-2.5 pb-1.5 text-[11px] font-medium text-[#8E8E93] tracking-wide">
                  快捷视图
                </div>
                <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <button
                    v-for="(nav, nIdx) in filteredNavs"
                    :key="nav.key"
                    :data-cmdk-idx="navBaseIndex + nIdx"
                    type="button"
                    class="flex items-center gap-2 px-3 py-2.5 rounded-[12px] text-[13px] font-medium text-[#111111] transition cursor-pointer press-detent"
                    :class="activeIndex === navBaseIndex + nIdx ? 'bg-[#E5E7EB]/90 ring-1 ring-[#D1D5DB]' : 'bg-[#F9FAFB] hover:bg-[#EFEFF4]'"
                    @mouseenter="activeIndex = navBaseIndex + nIdx"
                    @click="pickNav(nav.key)"
                  >
                    <component :is="nav.icon" class="w-4 h-4 text-[#6E6E73] shrink-0" :stroke-width="1.7" />
                    <span class="truncate">{{ nav.label }}</span>
                  </button>
                </div>
              </div>
            </template>
          </div>

          <div class="flex items-center justify-between px-4 py-2 bg-[#F9FAFB] border-t border-[#EFEFF4] text-[11px] text-[#8E8E93]">
            <div class="flex items-center gap-3">
              <span><kbd class="px-1.5 py-0.5 bg-white border border-[#E5E7EB] rounded text-[10px]">↑</kbd> <kbd class="px-1.5 py-0.5 bg-white border border-[#E5E7EB] rounded text-[10px]">↓</kbd> 选择</span>
              <span><kbd class="px-1.5 py-0.5 bg-white border border-[#E5E7EB] rounded text-[10px]">↵</kbd> 打开</span>
              <span><kbd class="px-1.5 py-0.5 bg-white border border-[#E5E7EB] rounded text-[10px]">ESC</kbd> 关闭</span>
            </div>
            <span class="num-tabular">{{ totalItems }} 项可操作</span>
          </div>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import {
  ArrowLeftRight,
  BarChart3,
  Bell,
  Clock,
  KeyRound,
  LayoutGrid,
  Loader2,
  Scale,
  Search,
  ShieldCheck,
  Stamp,
  Wallet,
} from 'lucide-vue-next';
import { apiFetch, assetTypeLabel, statusPillClass } from '../api/client';

const RECENT_KEY = 'cmdk_recent_assets_v1';
const MAX_RECENT = 5;

const props = defineProps({ open: Boolean });
const emit = defineEmits(['close', 'navigate', 'open-asset']);

const inputRef = ref(null);
const listRef = ref(null);
const query = ref('');
const loading = ref(false);
const results = ref([]);
const recentAssets = ref([]);
const activeIndex = ref(0);
let timer = null;

const quickNavs = [
  { key: 'dashboard', label: '工作台', keywords: 'dashboard gzt home', icon: LayoutGrid },
  { key: 'assets', label: '权利台账', keywords: 'assets qltz trademark tm', icon: ShieldCheck },
  { key: 'procedures', label: '争议与维权', keywords: 'procedures zy wq', icon: Scale },
  { key: 'licenses', label: '许可与权属', keywords: 'licenses xk qs', icon: ArrowLeftRight },
  { key: 'deadlines', label: '期限监控', keywords: 'deadlines qxjk alert', icon: Bell },
  { key: 'analytics', label: '统计分析', keywords: 'analytics tjfx chart', icon: BarChart3 },
  { key: 'fees', label: '费用台账', keywords: 'fees fytz cost', icon: Wallet },
  { key: 'accounts', label: '外部平台账号', keywords: 'accounts wbzh key', icon: KeyRound },
];

const filteredNavs = computed(() => {
  const kw = query.value.trim().toLowerCase();
  if (!kw) return quickNavs;
  return quickNavs.filter((n) => n.label.toLowerCase().includes(kw) || n.keywords.includes(kw));
});

const navBaseIndex = computed(() => {
  if (query.value.trim()) return results.value.length;
  return recentAssets.value.length;
});

const totalItems = computed(() => {
  const primary = query.value.trim() ? results.value.length : recentAssets.value.length;
  return primary + filteredNavs.value.length;
});

function loadRecent() {
  try {
    const raw = localStorage.getItem(RECENT_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    recentAssets.value = Array.isArray(parsed) ? parsed.slice(0, MAX_RECENT) : [];
  } catch {
    recentAssets.value = [];
  }
}

function saveRecent(item) {
  const parts = [assetTypeLabel(item.type)];
  if (item.tm_class) parts.push(`第 ${item.tm_class} 类`);
  if (item.reg_no) parts.push(item.reg_no);
  const entry = {
    id: item.id,
    name: item.name || '未命名资产',
    subtitle: item.subtitle || parts.join(' · '),
    status: item.status || '',
  };
  const next = [entry, ...recentAssets.value.filter((x) => x.id !== entry.id)].slice(0, MAX_RECENT);
  recentAssets.value = next;
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    // ignore storage quota
  }
}

function clearRecent() {
  recentAssets.value = [];
  try {
    localStorage.removeItem(RECENT_KEY);
  } catch {
    // ignore
  }
  activeIndex.value = 0;
}

function clearQuery() {
  query.value = '';
  results.value = [];
  activeIndex.value = 0;
  inputRef.value?.focus();
}

function scrollActiveIntoView() {
  nextTick(() => {
    const el = listRef.value?.querySelector(`[data-cmdk-idx="${activeIndex.value}"]`);
    el?.scrollIntoView({ block: 'nearest' });
  });
}

function pickAsset(item) {
  saveRecent(item);
  emit('open-asset', item.id);
  emit('close');
}

function pickNav(key) {
  emit('navigate', key);
  emit('close');
}

function executeActive() {
  const total = totalItems.value;
  if (!total) return;
  const idx = Math.min(Math.max(activeIndex.value, 0), total - 1);
  const base = navBaseIndex.value;
  if (idx < base) {
    const target = query.value.trim() ? results.value[idx] : recentAssets.value[idx];
    if (target) pickAsset(target);
  } else {
    const nav = filteredNavs.value[idx - base];
    if (nav) pickNav(nav.key);
  }
}

function onKeydown(e) {
  if (e.key === 'Escape') {
    e.preventDefault();
    emit('close');
    return;
  }
  const total = totalItems.value;
  if (!total) return;
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    activeIndex.value = (activeIndex.value + 1) % total;
    scrollActiveIntoView();
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    activeIndex.value = (activeIndex.value - 1 + total) % total;
    scrollActiveIntoView();
  } else if (e.key === 'Enter') {
    e.preventDefault();
    executeActive();
  }
}

watch(
  () => props.open,
  async (val) => {
    if (val) {
      query.value = '';
      results.value = [];
      activeIndex.value = 0;
      loadRecent();
      await nextTick();
      inputRef.value?.focus();
    }
  }
);

watch(totalItems, (total) => {
  if (total === 0) {
    activeIndex.value = 0;
  } else if (activeIndex.value >= total) {
    activeIndex.value = 0;
  }
});

watch(query, (val) => {
  clearTimeout(timer);
  activeIndex.value = 0;
  const kw = val.trim();
  if (!kw) {
    results.value = [];
    loading.value = false;
    return;
  }
  loading.value = true;
  timer = setTimeout(async () => {
    try {
      const data = await apiFetch('/api/assets', { params: { q: kw, page: 1, size: 8 } });
      results.value = data?.rows || [];
    } catch {
      results.value = [];
    } finally {
      loading.value = false;
      activeIndex.value = 0;
    }
  }, 180);
});
</script>
