<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">开庭日历</h1>
        <span class="text-[12.5px] text-[#8E8E93] num-tabular">本月开庭 {{ data?.count || 0 }} 场</span>
      </div>
      <div class="flex items-center gap-2">
        <button type="button" class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer" @click="printCalendar">
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <button type="button" class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] cursor-pointer" @click="shiftMonth(-1)">上月</button>
        <input v-model="month" type="month" class="h-9 px-3 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] num-tabular" @change="reload" />
        <button type="button" class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] cursor-pointer" @click="shiftMonth(1)">下月</button>
      </div>
    </div>

    <div class="grid grid-cols-1 xl:grid-cols-12 gap-5">
      <!-- Calendar Grid -->
      <div class="xl:col-span-8 apple-card p-5">
        <div class="grid grid-cols-7 gap-2 text-center text-[12px] font-medium text-[#8E8E93] pb-2">
          <div>一</div><div>二</div><div>三</div><div>四</div><div>五</div><div>六</div><div>日</div>
        </div>
        <div class="grid grid-cols-7 gap-2">
          <div
            v-for="(cell, idx) in cells"
            :key="idx"
            class="min-h-[86px] p-2 rounded-[12px] border text-left"
            :class="cell.iso === todayIso ? 'bg-[#EFF6FF] border-[#BFDBFE]' : cell.inMonth ? 'bg-[#F9FAFB] border-[#EFEFF4]' : 'bg-transparent border-transparent opacity-40'"
          >
            <div class="text-[11.5px] font-medium text-[#6E6E73] num-tabular">{{ cell.day }}</div>
            <div class="mt-1 space-y-1">
              <button
                v-for="h in cell.hearings.slice(0, 3)"
                :key="h.id"
                type="button"
                :title="hearingTooltip(h)"
                class="w-full px-1.5 py-0.5 rounded bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[10.5px] truncate block text-left cursor-pointer"
                @click="$emit('open-case', h.id)"
              >
                {{ calendarPillText(h) }}
              </button>
              <div
                v-if="cell.hearings.length > 3"
                :title="cell.hearings.slice(3).map((x) => calendarPillText(x)).join(' / ')"
                class="text-[10px] text-[#007AFF] num-tabular"
              >
                +{{ cell.hearings.length - 3 }} 场
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Upcoming 30d Hearings -->
      <div class="xl:col-span-4 apple-card p-5 space-y-3">
        <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
          <h2 class="text-[15px] font-semibold text-[#111111]">未来 30 天开庭</h2>
          <span class="text-[12px] text-[#8E8E93] num-tabular">{{ (data?.upcoming_30d || []).length }} 场</span>
        </div>
        <div class="space-y-2 max-h-[540px] overflow-y-auto">
          <button
            v-for="h in data?.upcoming_30d || []"
            :key="h.id"
            type="button"
            class="w-full p-3 rounded-[12px] bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] text-left cursor-pointer"
            @click="$emit('open-case', h.id)"
          >
            <div class="flex items-center justify-between text-[11.5px] num-tabular">
              <span class="font-medium text-[#007AFF]">{{ formatDate(h.hearing_date) }}</span>
              <span class="text-[#8E8E93]">{{ h.owner || '—' }}</span>
            </div>
            <div class="text-[13px] font-medium text-[#111111] truncate mt-0.5">{{ h.case_no || h.cause }}</div>
            <div class="text-[11.5px] text-[#6E6E73] truncate">{{ h.authority || '—' }}</div>
          </button>
          <div v-if="!(data?.upcoming_30d || []).length" class="py-10 text-center text-[13px] text-[#8E8E93]">未来 30 天暂无开庭</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from 'vue';
import { Printer } from 'lucide-vue-next';
import { apiFetch, cacheEpoch, formatDate } from '../api/client';
import { printTableA4 } from '../utils/printA4';

defineEmits(['open-case']);

const now = new Date();
const month = ref(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`);
const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
const data = ref(null);

const OUR_ENTITY_RE = /示例主体|示例品牌|关联主体/;

function shortPartyName(raw) {
  const parts = String(raw || '')
    .split(/[、，,;/]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const peer = parts.find((p) => !OUR_ENTITY_RE.test(p)) || parts[0] || '';
  return peer.replace(/(股份有限公司|有限责任公司|有限公司|公司|分公司|门店|店)$/g, '').trim() || peer;
}

function calendarPillText(h) {
  const p = shortPartyName(h.plaintiff);
  const d = shortPartyName(h.defendant);
  const opponent = (h.plaintiff && !OUR_ENTITY_RE.test(h.plaintiff)) ? p : (h.defendant && !OUR_ENTITY_RE.test(h.defendant) ? d : (p || d));
  if (opponent) return h.cause ? `${opponent}·${h.cause}` : opponent;
  if (h.cause) return h.cause;
  if (h.case_no) return String(h.case_no).replace(/^[(（]\d{4}[)）]/, '').trim() || h.case_no;
  return '开庭';
}

function hearingTooltip(h) {
  return [
    h.case_no ? `案号：${h.case_no}` : '',
    (h.plaintiff || h.defendant) ? `当事人：${h.plaintiff || '—'} vs ${h.defendant || '—'}` : '',
    h.cause ? `案由：${h.cause}` : '',
    h.authority ? `审理机关：${h.authority}` : '',
    h.owner ? `承办人：${h.owner}` : '',
    h.hearing_date ? `开庭日：${formatDate(h.hearing_date)}` : '',
  ].filter(Boolean).join('\n');
}

function shiftMonth(delta) {
  const [y, m] = month.value.split('-').map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  month.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
  reload();
}

const cells = computed(() => {
  const [y, m] = month.value.split('-').map(Number);
  const first = new Date(y, m - 1, 1);
  const offset = (first.getDay() + 6) % 7;
  const start = new Date(y, m - 1, 1 - offset);
  const daysMap = data.value?.days || {};
  const out = [];
  for (let i = 0; i < 42; i++) {
    const cur = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const iso = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, '0')}-${String(cur.getDate()).padStart(2, '0')}`;
    out.push({
      day: cur.getDate(),
      iso,
      inMonth: cur.getMonth() === m - 1,
      hearings: daysMap[iso] || [],
    });
  }
  return out;
});

let seenEpoch = cacheEpoch.value;

function printCalendar() {
  const daysMap = data.value?.days || {};
  const list = [];
  Object.keys(daysMap).sort().forEach((iso) => {
    (daysMap[iso] || []).forEach((h) => list.push({ ...h, _iso: iso }));
  });
  const rows = (list.length ? list : (data.value?.upcoming_30d || [])).map((h, idx) => [
    idx + 1,
    formatDate(h.hearing_date || h._iso),
    h.case_no || '—',
    h.cause || '—',
    `${h.plaintiff || '—'} vs ${h.defendant || '—'}`,
    h.authority || '—',
    h.owner || '未指派',
  ]);
  printTableA4({
    title: `开庭与节点排期表（${month.value}）`,
    subtitle: `本月排期 ${data.value?.count || 0} 场 · 未来30天 ${(data.value?.upcoming_30d || []).length} 场`,
    headers: ['#', '开庭日期', '案号', '案由', '当事人', '审理机关', '承办人'],
    rows,
    landscape: true,
  });
}

async function reload() {
  data.value = await apiFetch('/api/calendar', { params: { month: month.value } });
}

onMounted(reload);
onActivated(() => {
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    reload();
  }
});
</script>
