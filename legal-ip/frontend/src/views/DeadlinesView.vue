<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">期限监控</h1>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer"
          @click="printDeadlines"
        >
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12.5px] font-medium inline-flex items-center gap-1.5 transition cursor-pointer"
            :class="viewMode === 'list' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="viewMode = 'list'"
          >
            <List class="w-3.5 h-3.5" :stroke-width="1.8" />
            <span>列表</span>
          </button>
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12.5px] font-medium inline-flex items-center gap-1.5 transition cursor-pointer"
            :class="viewMode === 'timeline' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="viewMode = 'timeline'"
          >
            <CalendarClock class="w-3.5 h-3.5" :stroke-width="1.8" />
            <span>时间轴</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Filter Controls -->
    <div class="apple-card p-3.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          v-for="lv in levelTabs"
          :key="lv.key"
          type="button"
          class="px-3 py-1.5 rounded-full text-[12.5px] font-medium transition cursor-pointer num-tabular"
          :class="level === lv.key ? 'bg-[#4F46E5] text-white' : 'bg-[#F5F5F7] text-[#6E6E73] hover:text-[#111111]'"
          @click="level = lv.key; reload()"
        >
          {{ lv.label }}
        </button>
      </div>

      <div class="flex items-center gap-2">
        <span class="text-[12px] text-[#6E6E73]">预警窗口</span>
        <select v-model.number="days" class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px] num-tabular" @change="reload">
          <option :value="30">30 天</option>
          <option :value="90">90 天</option>
          <option :value="180">180 天</option>
          <option :value="365">365 天</option>
        </select>
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在扫描全部官期预警...</span>
    </div>

    <div v-else-if="!rows.length" class="apple-card py-16 text-center text-[13.5px] text-[#8E8E93]">
      当前窗口内暂无待处理官期事项
    </div>

    <!-- List View -->
    <div v-else-if="viewMode === 'list'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3">紧急程度</th>
              <th class="py-3 px-3">资产 / 事项名称</th>
              <th class="py-3 px-3">官期类别</th>
              <th class="py-3 px-3">到期日</th>
              <th class="py-3 pl-3 pr-5 text-right">剩余天数</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr
              v-for="(r, idx) in rows"
              :key="idx"
              class="hover:bg-[#F8FAFC] transition cursor-pointer"
              @click="r.asset_id && $emit('open-asset', r.asset_id)"
            >
              <td class="py-3 pl-5 pr-3 whitespace-nowrap">
                <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] font-medium border" :class="badgeClass(r.days_left)">
                  {{ r.days_left < 0 ? '已逾期' : r.days_left <= 30 ? '紧急' : r.days_left <= 90 ? '近期' : '观察' }}
                </span>
              </td>
              <td class="py-3 px-3 font-medium text-[#111111] max-w-[320px] truncate">{{ r.asset_name || r.title || '未命名' }}</td>
              <td class="py-3 px-3 whitespace-nowrap text-[#4B5563]">{{ deadlineKindLabel(r.kind) }}</td>
              <td class="py-3 px-3 whitespace-nowrap text-[#4B5563] num-tabular">{{ formatDate(r.date || r.due_date) }}</td>
              <td class="py-3 pl-3 pr-5 whitespace-nowrap text-right font-medium num-tabular" :class="r.days_left < 0 ? 'text-[#B42318]' : r.days_left <= 30 ? 'text-[#B54708]' : 'text-[#374151]'">
                {{ r.days_left < 0 ? `逾期 ${Math.abs(r.days_left)} 天` : `剩 ${r.days_left} 天` }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Monthly Timeline View -->
    <div v-else class="space-y-4">
      <div v-for="grp in groupedTimeline" :key="grp.month" class="apple-card p-5 space-y-3">
        <div class="flex items-center justify-between">
          <div class="text-[14px] font-semibold text-[#111111] num-tabular">{{ grp.month }}</div>
          <span class="text-[12px] text-[#6E6E73] num-tabular">{{ grp.items.length }} 项</span>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          <button
            v-for="(item, idx) in grp.items"
            :key="idx"
            type="button"
            class="p-3.5 rounded-[14px] bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] text-left transition cursor-pointer"
            @click="item.asset_id && $emit('open-asset', item.asset_id)"
          >
            <div class="flex items-center justify-between gap-2 text-[11.5px] num-tabular">
              <span class="text-[#6E6E73]">{{ deadlineKindLabel(item.kind) }}</span>
              <span class="font-medium" :class="item.days_left < 0 ? 'text-[#B42318]' : item.days_left <= 30 ? 'text-[#B54708]' : 'text-[#007AFF]'">
                {{ item.days_left < 0 ? `逾期 ${Math.abs(item.days_left)} 天` : `剩 ${item.days_left} 天` }}
              </span>
            </div>
            <div class="text-[13.5px] font-semibold text-[#111111] truncate mt-1">{{ item.asset_name || item.title }}</div>
            <div class="text-[11.5px] text-[#8E8E93] mt-1 num-tabular">截止 {{ formatDate(item.date || item.due_date) }}</div>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from 'vue';
import { CalendarClock, List, Loader2, Printer } from 'lucide-vue-next';
import { apiFetch, cacheEpoch, deadlineKindLabel, formatDate } from '../api/client';
import { printTableA4 } from '../utils/printA4';

defineEmits(['open-asset']);

const viewMode = ref('list');
const days = ref(180);
const level = ref('all');
const loading = ref(true);
const rows = ref([]);

const levelTabs = [
  { key: 'all', label: '全部预警' },
  { key: 'overdue', label: '已逾期' },
  { key: 'urgent', label: '30 天内紧急' },
  { key: 'soon', label: '90 天内近期' },
];

const groupedTimeline = computed(() => {
  const map = new Map();
  for (const r of rows.value) {
    const m = (r.date || r.due_date || '').slice(0, 7) || '未知月份';
    if (!map.has(m)) map.set(m, []);
    map.get(m).push(r);
  }
  return Array.from(map.entries()).map(([month, items]) => ({ month, items }));
});

function badgeClass(d) {
  if (d < 0) return 'bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]';
  if (d <= 30) return 'bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]';
  if (d <= 90) return 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]';
  return 'bg-[#F3F4F6] text-[#4B5563] border-[#E5E7EB]';
}

async function reload() {
  loading.value = true;
  try {
    const res = await apiFetch('/api/deadlines', { params: { days: days.value, level: level.value } });
    rows.value = res?.rows || [];
  } finally {
    loading.value = false;
  }
}

let seenEpoch = cacheEpoch.value;

function printDeadlines() {
  const lbl = levelTabs.find((x) => x.key === level.value)?.label || '全部预警';
  printTableA4({
    title: `知识产权官期监控预警清单（${days.value} 天窗口）`,
    subtitle: `筛选：${lbl} · 共 ${rows.value.length} 项`,
    headers: ['#', '紧急程度', '资产 / 事项名称', '官期类别', '到期日', '剩余天数'],
    rows: rows.value.map((r, idx) => [
      idx + 1,
      r.days_left < 0 ? '已逾期' : r.days_left <= 30 ? '紧急' : r.days_left <= 90 ? '近期' : '观察',
      r.asset_name || r.title || '未命名',
      deadlineKindLabel(r.kind),
      formatDate(r.date || r.due_date),
      r.days_left < 0 ? `逾期 ${Math.abs(r.days_left)} 天` : `剩 ${r.days_left} 天`,
    ]),
    landscape: true,
  });
}

onMounted(reload);
onActivated(() => {
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    reload();
  }
});
</script>
