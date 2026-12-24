<template>
  <div class="space-y-5">
    <!-- Top Header Bar -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">工作台</h1>
        <span
          v-if="stats"
          class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200/80 text-[11.5px] font-medium text-emerald-700 num-tabular"
        >
          <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
          有效商标 {{ stats.valid_trademarks || 0 }} / 共 {{ stats.total || 0 }} 件
        </span>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          :disabled="!stats"
          class="h-8 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50 inline-flex items-center gap-1.5 cursor-pointer press-detent"
          @click="printDashboard"
        >
          <Printer class="w-3.5 h-3.5 text-zinc-600" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <button
          type="button"
          class="h-8 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer press-detent"
          @click="triggerExportXlsx()"
        >
          <Download class="w-3.5 h-3.5 text-[#4F46E5]" :stroke-width="1.8" />
          <span>导出台账</span>
        </button>
        <button
          type="button"
          class="h-8 px-3.5 rounded-full bg-[#4F46E5] text-white text-[12px] font-medium hover:bg-[#4338CA] inline-flex items-center gap-1.5 cursor-pointer press-detent shadow-xs"
          @click="$emit('navigate', 'analytics')"
        >
          <BarChart3 class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>统计分析</span>
        </button>
      </div>
    </div>

    <div v-if="loading && !stats" class="bg-white rounded-2xl border border-zinc-200/80 py-20 flex flex-col items-center justify-center gap-2 text-zinc-500">
      <Loader2 class="w-5 h-5 animate-spin text-[#4F46E5]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载工作台...</span>
    </div>

    <template v-else-if="stats">
      <!-- Actionable Focus Strip (本周关注) -->
      <section class="space-y-2.5">
        <div class="flex items-center justify-between">
          <h2 class="text-[13px] font-semibold text-zinc-800 tracking-[-0.01em]">本周关注</h2>
          <button
            type="button"
            class="text-[12px] font-medium text-[#4F46E5] hover:underline cursor-pointer"
            @click="$emit('navigate', 'assets')"
          >
            进入权利台账 →
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
          <button
            v-for="item in focusItems"
            :key="item.key"
            type="button"
            class="group bg-white rounded-2xl border border-zinc-200/80 p-4 text-left hover:border-indigo-300/80 hover:shadow-[0_6px_20px_-10px_rgba(79,70,229,0.16)] transition cursor-pointer press-detent"
            @click="item.action()"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="w-2 h-2 rounded-full shrink-0" :style="{ backgroundColor: item.dot }"></span>
                <span class="text-[13px] font-semibold text-[#18181B]">{{ item.title }}</span>
              </div>
              <span class="w-6 h-6 rounded-full bg-zinc-100 group-hover:bg-[#4F46E5] group-hover:text-white text-zinc-500 flex items-center justify-center transition shrink-0">
                <ChevronRight class="w-3.5 h-3.5" :stroke-width="2" />
              </span>
            </div>
            <div class="mt-2.5 flex items-baseline gap-2 num-tabular">
              <span class="text-[22px] font-semibold tracking-[-0.02em] text-[#18181B]">{{ item.value }}</span>
              <span class="text-[11.5px] font-medium px-2 py-0.5 rounded-full" :class="item.pillClass">{{ item.note }}</span>
            </div>
          </button>
        </div>
      </section>

      <!-- 4 Colorful Micro-Viz KPI Cards -->
      <section class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <!-- 1. Total IP Assets + Indigo Area Sparkline -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-indigo-50 text-[#4F46E5] flex items-center justify-center">
                <Layers class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>资产总量</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-indigo-50 text-[#4F46E5] num-tabular">
              {{ stats.by_owner?.length || 0 }} 主体
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ stats.total || 0 }}</span>
            <span class="text-[12.5px] text-zinc-400">/ {{ Object.keys(stats.by_type || {}).length }} 类资产</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3 overflow-visible">
            <defs>
              <linearGradient id="sparkFillIpIndigo" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#4F46E5" stop-opacity="0.22" />
                <stop offset="100%" stop-color="#4F46E5" stop-opacity="0.01" />
              </linearGradient>
            </defs>
            <path v-if="sparkAreaPath" :d="sparkAreaPath" fill="url(#sparkFillIpIndigo)" />
            <path v-if="sparkLinePath" :d="sparkLinePath" fill="none" stroke="#4F46E5" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <circle v-if="sparkLastPoint" :cx="sparkLastPoint.x" :cy="sparkLastPoint.y" r="3.2" fill="#4F46E5" stroke="#FFFFFF" stroke-width="1.5" />
          </svg>
        </div>

        <!-- 2. Valid Trademarks + Blue Micro Bars -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-blue-50 text-[#2563EB] flex items-center justify-center">
                <ShieldCheck class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>有效注册商标</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-50 text-[#2563EB] num-tabular">
              在审 {{ pendingTmCount }}
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ stats.valid_trademarks || 0 }}</span>
            <span class="text-[12.5px] text-zinc-400">/ {{ tmTotalCount }} 商标</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3">
            <g v-for="(bar, idx) in yearApplyBars" :key="idx">
              <rect
                :x="bar.x"
                :y="bar.y"
                :width="bar.w"
                :height="bar.h"
                rx="3"
                :fill="idx >= yearApplyBars.length - 3 ? '#2563EB' : '#BFDBFE'"
              />
            </g>
          </svg>
        </div>

        <!-- 3. Trademark Grant Rate + Emerald Waffle Dot Matrix (4x15) -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-emerald-50 text-[#10B981] flex items-center justify-center">
                <CheckCircle2 class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>已结商标确权率</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 num-tabular">
              胜诉率 {{ Math.round((stats.procedures?.our_win_rate || 0) * 100) }}%
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ tmGrantPct }}%</span>
            <span class="text-[12.5px] text-zinc-400">/ {{ stats.valid_trademarks || 0 }} 确权</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3">
            <circle
              v-for="dot in waffleDots"
              :key="dot.idx"
              :cx="dot.cx"
              :cy="dot.cy"
              r="3.2"
              :fill="dot.active ? '#10B981' : '#E5E7EB'"
            />
          </svg>
        </div>

        <!-- 4. Cumulative IP Fees + Amber/Indigo Vertical Tick Gauge -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-amber-50 text-[#F59E0B] flex items-center justify-center">
                <Wallet class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>累计知产费用</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 num-tabular">
              到期 {{ (stats.expiring?.d180 || 0) + (stats.expiring?.overdue || 0) }} 件
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[24px] font-semibold tracking-[-0.03em] text-[#18181B]">¥{{ formatMoney(stats.fees_total) }}</span>
            <span class="text-[12px] text-zinc-400 truncate">/ {{ (stats.fees_by_year || []).length }} 年度</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3">
            <g v-for="(slot, idx) in feeSlots" :key="idx">
              <rect :x="slot.x" y="6" :width="slot.w" height="30" rx="2.5" fill="#FEF3C7" opacity="0.65" />
              <rect :x="slot.x" :y="slot.fillY" :width="slot.w" height="slot.fillH" rx="2.5" :fill="slot.highlight ? '#F59E0B' : '#4F46E5'" />
            </g>
          </svg>
        </div>
      </section>

      <!-- Main 2-Col Chart Row -->
      <SplitRow storage-key="ip_dash_main" :default-left="66" :min-left="35" :max-left="75">
        <template #left>
          <!-- Left: Yearly Application & Registration Trend Chart -->
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
            <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div class="flex items-center gap-2.5">
                <h2 class="text-[14.5px] font-semibold text-[#18181B]">{{ trendMode === 'apply' ? '历年申请与注册趋势' : '年度知产费用趋势' }}</h2>
                <span class="text-[11.5px] text-zinc-500 num-tabular">共 {{ stats.total || 0 }} 件</span>
              </div>
              <div class="inline-flex items-center p-0.5 rounded-full bg-zinc-100 border border-zinc-200/70">
                <button
                  type="button"
                  class="px-3 py-1 rounded-full text-[11.5px] font-medium whitespace-nowrap transition cursor-pointer"
                  :class="trendMode === 'apply' ? 'bg-white text-[#4F46E5] shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
                  @click="trendMode = 'apply'"
                >
                  申请与注册
                </button>
                <button
                  type="button"
                  class="px-3 py-1 rounded-full text-[11.5px] font-medium whitespace-nowrap transition cursor-pointer"
                  :class="trendMode === 'fees' ? 'bg-white text-[#4F46E5] shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
                  @click="trendMode = 'fees'"
                >
                  年度费用
                </button>
              </div>
            </div>
            <div ref="trendChartEl" class="w-full h-[270px]"></div>
          </div>
        </template>

        <template #right>
          <!-- Right: Radial Tick Semicircle Gauge + Asset Breakdown -->
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
            <div class="flex items-center justify-between">
              <h2 class="text-[14.5px] font-semibold text-[#18181B]">商标确权率</h2>
              <button
                type="button"
                class="text-[12px] font-medium text-[#4F46E5] hover:underline whitespace-nowrap cursor-pointer"
                @click="$emit('navigate', 'analytics')"
              >
                详情 →
              </button>
            </div>

            <div class="relative flex flex-col items-center justify-center my-2">
              <svg viewBox="0 0 240 132" class="w-full max-w-[235px]">
                <line
                  v-for="tick in radialTicks"
                  :key="tick.idx"
                  :x1="tick.x1"
                  :y1="tick.y1"
                  :x2="tick.x2"
                  :y2="tick.y2"
                  :stroke="tick.color"
                  stroke-width="3"
                  stroke-linecap="round"
                />
              </svg>
              <div class="absolute bottom-2 text-center num-tabular">
                <div class="text-[30px] font-semibold tracking-[-0.03em] text-[#18181B] leading-none">{{ tmGrantPct }}%</div>
                <div class="text-[11.5px] text-zinc-500 mt-1.5">{{ stats.valid_trademarks || 0 }} / {{ settledTmCount }} 已结商标</div>
              </div>
            </div>

            <div class="space-y-2.5 pt-3 border-t border-zinc-100">
              <button
                v-for="tp in typeBreakdown.slice(0, 4)"
                :key="tp.type"
                type="button"
                class="w-full flex items-center justify-between gap-3 text-left group cursor-pointer"
                @click="$emit('navigate', 'assets')"
              >
                <span class="text-[12px] font-medium text-zinc-700 group-hover:text-[#18181B] truncate w-20 shrink-0">{{ tp.label }}</span>
                <div class="flex-1 h-2 rounded-full bg-zinc-100 overflow-hidden">
                  <div class="h-full rounded-full transition-all duration-300" :style="{ width: Math.max(tp.pct, 5) + '%', backgroundColor: tp.color }"></div>
                </div>
                <span class="text-[11.5px] text-zinc-500 num-tabular w-20 text-right shrink-0">{{ tp.count }} 件 · {{ tp.pct }}%</span>
              </button>
            </div>
          </div>
        </template>
      </SplitRow>

      <!-- Bottom 2-Col Deadlines & Owner/Region Lists -->
      <section class="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <!-- Left: Upcoming Deadlines -->
        <div class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">近期期限监控</h2>
            <div class="flex items-center gap-1.5">
              <button
                v-for="tab in dlTabs"
                :key="tab.key"
                type="button"
                class="px-2.5 py-1 rounded-full text-[11.5px] font-medium cursor-pointer num-tabular transition"
                :class="dlFilter === tab.key ? 'bg-[#4F46E5] text-white' : 'bg-zinc-100 text-zinc-600 hover:text-zinc-900'"
                @click="dlFilter = tab.key"
              >
                {{ tab.label }}
              </button>
            </div>
          </div>

          <div v-if="!visibleDeadlines.length" class="py-10 text-center text-[12.5px] text-zinc-400">
            当前筛选条件下暂无预警事项
          </div>

          <div v-else class="divide-y divide-zinc-100">
            <button
              v-for="(item, i) in visibleDeadlines.slice(0, 6)"
              :key="i"
              type="button"
              class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-indigo-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
              @click="item.asset_id && $emit('open-asset', item.asset_id)"
            >
              <div class="min-w-0 flex items-center gap-2.5">
                <span
                  class="w-2 h-2 rounded-full shrink-0"
                  :class="item.days_left < 0 ? 'bg-red-500' : item.days_left <= 30 ? 'bg-amber-500' : 'bg-[#4F46E5]'"
                ></span>
                <div class="min-w-0">
                  <div class="text-[13px] font-medium text-[#18181B] truncate">{{ item.asset_name || item.title || '未命名事项' }}</div>
                  <div class="text-[11.5px] text-zinc-500 truncate num-tabular">
                    {{ deadlineKindLabel(item.kind) }} · 到期 {{ formatDate(item.date || item.due_date) }}
                  </div>
                </div>
              </div>
              <span
                class="shrink-0 px-2.5 py-0.5 rounded-full text-[11px] font-medium num-tabular"
                :class="item.days_left < 0 ? 'bg-red-50 text-red-700' : item.days_left <= 30 ? 'bg-amber-50 text-amber-700' : 'bg-zinc-100 text-zinc-700'"
              >
                {{ item.days_left < 0 ? `逾期 ${Math.abs(item.days_left)} 天` : `剩 ${item.days_left} 天` }}
              </span>
            </button>
          </div>
        </div>

        <!-- Right: Owners & Regions Toggle -->
        <div class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div class="flex items-center justify-between gap-2 mb-3">
            <div class="inline-flex items-center p-0.5 rounded-full bg-zinc-100 border border-zinc-200/70">
              <button
                type="button"
                class="px-3 py-1 rounded-full text-[12px] font-medium transition cursor-pointer"
                :class="rightListTab === 'owners' ? 'bg-white text-[#18181B] shadow-xs' : 'text-zinc-500'"
                @click="rightListTab = 'owners'"
              >
                权利主体 Top 6
              </button>
              <button
                type="button"
                class="px-3 py-1 rounded-full text-[12px] font-medium transition cursor-pointer"
                :class="rightListTab === 'regions' ? 'bg-white text-[#18181B] shadow-xs' : 'text-zinc-500'"
                @click="rightListTab = 'regions'"
              >
                法域分布
              </button>
            </div>
            <button
              type="button"
              class="text-[12px] font-medium text-[#4F46E5] hover:underline cursor-pointer"
              @click="$emit('navigate', 'analytics')"
            >
              交叉矩阵 →
            </button>
          </div>

          <div v-if="rightListTab === 'owners'" class="divide-y divide-zinc-100">
            <button
              v-for="(ow, idx) in (stats.by_owner || []).slice(0, 6)"
              :key="ow.name"
              type="button"
              class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-indigo-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
              @click="$emit('navigate', 'assets')"
            >
              <div class="min-w-0 flex items-center gap-2.5">
                <span class="w-6.5 h-6.5 rounded-full bg-[#4F46E5] text-white text-[11px] font-semibold flex items-center justify-center shrink-0 num-tabular">
                  {{ idx + 1 }}
                </span>
                <span class="text-[13px] font-medium text-[#18181B] truncate">{{ ow.name }}</span>
              </div>
              <span class="shrink-0 px-2.5 py-0.5 rounded-full bg-indigo-50 text-[#4F46E5] text-[11.5px] font-medium num-tabular">
                {{ ow.count }} 件
              </span>
            </button>
          </div>

          <div v-else class="divide-y divide-zinc-100">
            <button
              v-for="(rg, idx) in (stats.tm_by_region || []).slice(0, 6)"
              :key="rg.name"
              type="button"
              class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-indigo-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
              @click="$emit('navigate', 'assets')"
            >
              <div class="min-w-0 flex items-center gap-2.5">
                <span class="w-6.5 h-6.5 rounded-full bg-[#2563EB] text-white text-[11px] font-semibold flex items-center justify-center shrink-0 num-tabular">
                  {{ idx + 1 }}
                </span>
                <span class="text-[13px] font-medium text-[#18181B] truncate">{{ rg.name }}</span>
              </div>
              <span class="shrink-0 px-2.5 py-0.5 rounded-full bg-blue-50 text-[#2563EB] text-[11.5px] font-medium num-tabular">
                {{ rg.count }} 件
              </span>
            </button>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import echarts from '../utils/echarts';
import { BarChart3, CheckCircle2, ChevronRight, Download, Layers, Loader2, Printer, ShieldCheck, Wallet } from 'lucide-vue-next';
import { apiFetch, assetTypeLabel, cacheEpoch, cachedStatsFetch, deadlineKindLabel, formatDate, notify, triggerExportXlsx } from '../api/client';
import { printSectionsA4 } from '../utils/printA4';
import SplitRow from '../components/SplitRow.vue';

const emit = defineEmits(['navigate', 'open-asset']);

const loading = ref(true);
const stats = ref(null);
const bundle = ref(null);
const deadlines = ref([]);
const dlFilter = ref('all');
const trendMode = ref('apply');
const rightListTab = ref('owners');
const trendChartEl = ref(null);
let trendChart = null;

const dlTabs = [
  { key: 'all', label: '全部' },
  { key: 'overdue', label: '已逾期' },
  { key: 'urgent', label: '30天内' },
];

function formatMoney(v) {
  return Number(v || 0).toLocaleString('zh-CN', { maximumFractionDigits: 0 });
}

const tmTotalCount = computed(() => Number(stats.value?.by_type?.trademark || 0));
const pendingTmCount = computed(() => {
  const st = stats.value?.tm_status || {};
  return Object.entries(st).reduce((acc, [k, v]) => (/审|待|异议|受理/.test(k) ? acc + Number(v || 0) : acc), 0);
});
const settledTmCount = computed(() => Math.max(1, tmTotalCount.value - pendingTmCount.value));
const tmGrantRatio = computed(() => {
  const valid = Number(stats.value?.valid_trademarks || 0);
  if (!valid) return 0;
  return Math.min(1, valid / settledTmCount.value);
});
const tmGrantPct = computed(() => Math.round(tmGrantRatio.value * 100));

const visibleDeadlines = computed(() => {
  if (dlFilter.value === 'overdue') return deadlines.value.filter((d) => d.days_left < 0);
  if (dlFilter.value === 'urgent') return deadlines.value.filter((d) => d.days_left >= 0 && d.days_left <= 30);
  return deadlines.value;
});

const focusItems = computed(() => {
  const s = stats.value;
  if (!s) return [];
  const expCount = Number(s.expiring?.d180 || 0) + Number(s.expiring?.overdue || 0);
  const nonuse = Number(s.nonuse_risk || 0);
  const activeProc = Number(s.procedures?.active || 0);
  const unrec = Number(s.licenses?.unrecorded || 0);
  return [
    {
      key: 'expiring',
      title: '180天到期与逾期',
      dot: (s.expiring?.overdue || 0) > 0 ? '#EF4444' : '#F59E0B',
      value: `${expCount} 件`,
      note: s.expiring?.overdue ? `已逾期 ${s.expiring.overdue} 件` : `90天内 ${s.expiring?.d90 || 0} 件`,
      pillClass: s.expiring?.overdue ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-700',
      action: () => emit('navigate', 'deadlines'),
    },
    {
      key: 'nonuse',
      title: '撤三满三年风险',
      dot: nonuse > 0 ? '#EF4444' : '#10B981',
      value: `${nonuse} 件`,
      note: nonuse > 0 ? '待留存使用证据' : '无待举证风险',
      pillClass: nonuse > 0 ? 'bg-red-50 text-red-700' : 'bg-emerald-50 text-emerald-700',
      action: () => emit('navigate', 'analytics'),
    },
    {
      key: 'procedures',
      title: '在途官方程序',
      dot: '#4F46E5',
      value: `${activeProc} 件`,
      note: `累计 ${s.procedures?.total || 0} 程序`,
      pillClass: activeProc > 0 ? 'bg-indigo-50 text-[#4F46E5]' : 'bg-zinc-100 text-zinc-600',
      action: () => emit('navigate', 'procedures'),
    },
    {
      key: 'licenses',
      title: '许可未备案',
      dot: '#2563EB',
      value: `${unrec} 件`,
      note: `共 ${s.licenses?.total || 0} 份许可`,
      pillClass: unrec > 0 ? 'bg-blue-50 text-[#2563EB]' : 'bg-emerald-50 text-emerald-700',
      action: () => emit('navigate', 'licenses'),
    },
  ];
});

const yearlySeries = computed(() => {
  const assets = bundle.value?.assets || [];
  const map = {};
  for (const a of assets) {
    const y = String(a.apply_date || '').slice(0, 4);
    if (/^\d{4}$/.test(y) && Number(y) >= 2010 && Number(y) <= 2030) {
      if (!map[y]) map[y] = { year: y, apply: 0, reg: 0 };
      map[y].apply += 1;
      if (a.reg_date || a.grant_date) map[y].reg += 1;
    }
  }
  return Object.values(map).sort((a, b) => a.year.localeCompare(b.year));
});

const sparkCoords = computed(() => {
  const vals = yearlySeries.value.length
    ? yearlySeries.value.map((r) => r.apply)
    : Object.values(stats.value?.by_type || {});
  if (!vals.length) return [];
  const max = Math.max(...vals, 1);
  const min = Math.min(...vals, 0);
  const span = Math.max(max - min, 1);
  return vals.map((v, idx) => {
    const x = vals.length === 1 ? 90 : 6 + (idx / (vals.length - 1)) * 168;
    const y = 36 - ((v - min) / span) * 28;
    return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)) };
  });
});

const sparkLinePath = computed(() => {
  const pts = sparkCoords.value;
  if (!pts.length) return '';
  return pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');
});

const sparkAreaPath = computed(() => {
  const pts = sparkCoords.value;
  if (pts.length < 2) return '';
  return `${sparkLinePath.value} L ${pts[pts.length - 1].x} 40 L ${pts[0].x} 40 Z`;
});

const sparkLastPoint = computed(() => {
  const pts = sparkCoords.value;
  return pts.length ? pts[pts.length - 1] : null;
});

const yearApplyBars = computed(() => {
  const list = yearlySeries.value.slice(-10);
  if (!list.length) return [];
  const max = Math.max(...list.map((r) => r.reg || r.apply || 0), 1);
  const slotW = 176 / list.length;
  const barW = Math.max(7, Math.min(13, slotW - 4));
  return list.map((r, idx) => {
    const h = Math.max(5, Math.round(((r.reg || 0) / max) * 32));
    const x = Number((2 + idx * slotW + (slotW - barW) / 2).toFixed(1));
    const y = 38 - h;
    return { x, y, w: Number(barW.toFixed(1)), h };
  });
});

const waffleDots = computed(() => {
  const totalDots = 60;
  const filled = Math.round(tmGrantRatio.value * totalDots);
  const dots = [];
  let idx = 0;
  for (let col = 0; col < 15; col++) {
    for (let row = 0; row < 4; row++) {
      dots.push({ idx, cx: 6 + col * 12, cy: 6 + row * 10, active: idx < filled });
      idx++;
    }
  }
  return dots;
});

const feeSlots = computed(() => {
  const fRows = (stats.value?.fees_by_year || []).filter((x) => x.year && x.year !== '未填年份').slice(-8);
  if (!fRows.length) return [];
  const max = Math.max(...fRows.map((r) => r.amount || 0), 1);
  const step = 176 / fRows.length;
  const w = Math.max(8, Math.min(18, step - 5));
  return fRows.map((r, idx) => {
    const fillH = Math.max(4, Math.round(((r.amount || 0) / max) * 30));
    const x = Number((2 + idx * step + (step - w) / 2).toFixed(1));
    return {
      x,
      w: Number(w.toFixed(1)),
      fillH,
      fillY: 36 - fillH,
      highlight: (r.amount || 0) === max && max > 0,
    };
  });
});

const GAUGE_COLORS = ['#4F46E5', '#2563EB', '#0EA5E9', '#14B8A6', '#10B981'];
const radialTicks = computed(() => {
  const count = 45;
  const filledCount = Math.round(tmGrantRatio.value * count);
  const cx = 120;
  const cy = 114;
  const rInner = 74;
  const rOuter = 98;
  const arr = [];
  for (let i = 0; i < count; i++) {
    const angle = Math.PI + (i / (count - 1)) * Math.PI;
    const filled = i < filledCount;
    const colorIdx = Math.min(GAUGE_COLORS.length - 1, Math.floor((i / count) * GAUGE_COLORS.length));
    arr.push({
      idx: i,
      x1: Number((cx + Math.cos(angle) * rInner).toFixed(2)),
      y1: Number((cy + Math.sin(angle) * rInner).toFixed(2)),
      x2: Number((cx + Math.cos(angle) * rOuter).toFixed(2)),
      y2: Number((cy + Math.sin(angle) * rOuter).toFixed(2)),
      color: filled ? GAUGE_COLORS[colorIdx] : '#E5E7EB',
    });
  }
  return arr;
});

const TYPE_COLORS = ['#4F46E5', '#2563EB', '#10B981', '#F59E0B', '#EC4899', '#06B6D4'];
const typeBreakdown = computed(() => {
  const byType = stats.value?.by_type || {};
  const total = stats.value?.total || 1;
  return Object.entries(byType)
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([type, count], idx) => ({
      type,
      label: assetTypeLabel(type),
      count,
      pct: Math.round((count / total) * 100),
      color: TYPE_COLORS[idx % TYPE_COLORS.length],
    }));
});

function renderTrendChart() {
  if (!trendChartEl.value || !trendChartEl.value.clientWidth || !stats.value) return;
  if (!trendChart || trendChart.isDisposed()) {
    trendChart = echarts.init(trendChartEl.value);
  }

  if (trendMode.value === 'fees') {
    const fRows = (stats.value.fees_by_year || []).filter((x) => x.year && x.year !== '未填年份');
    trendChart.setOption({
      animationDuration: 340,
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#FFFFFF',
        borderColor: '#E4E4E7',
        borderWidth: 1,
        textStyle: { color: '#18181B', fontSize: 12 },
        valueFormatter: (v) => `¥${Number(v || 0).toLocaleString('zh-CN')}`,
      },
      legend: { show: false },
      grid: { top: 24, right: 16, bottom: 28, left: 52 },
      xAxis: { type: 'category', data: fRows.map((r) => r.year), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false }, axisLabel: { color: '#71717A', fontSize: 11 } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } }, axisLabel: { color: '#71717A', fontSize: 11 } },
      series: [{
        name: '年度费用',
        type: 'bar',
        barMaxWidth: 26,
        itemStyle: {
          borderRadius: [6, 6, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#F59E0B' },
            { offset: 1, color: '#FDE68A' },
          ]),
        },
        data: fRows.map((r) => r.amount),
      }],
    }, true);
    return;
  }

  const rows = yearlySeries.value;
  trendChart.setOption({
    animationDuration: 340,
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#FFFFFF',
      borderColor: '#E4E4E7',
      borderWidth: 1,
      textStyle: { color: '#18181B', fontSize: 12 },
      extraCssText: 'border-radius: 12px; box-shadow: 0 12px 32px -12px rgba(79,70,229,0.18); padding: 10px 12px;',
    },
    legend: { top: 0, right: 8, itemWidth: 10, itemHeight: 10, textStyle: { color: '#52525B', fontSize: 11.5 }, data: ['年度申请', '核准注册'] },
    grid: { top: 28, right: 16, bottom: 28, left: 38 },
    xAxis: { type: 'category', data: rows.map((r) => r.year), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false }, axisLabel: { color: '#71717A', fontSize: 11 } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } }, axisLabel: { color: '#71717A', fontSize: 11 } },
    series: [
      {
        name: '年度申请',
        type: 'bar',
        barMaxWidth: 24,
        itemStyle: {
          borderRadius: [6, 6, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#4F46E5' },
            { offset: 1, color: '#C7D2FE' },
          ]),
        },
        data: rows.map((r) => r.apply),
      },
      {
        name: '核准注册',
        type: 'line',
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { color: '#10B981', width: 2.4 },
        itemStyle: { color: '#10B981', borderColor: '#FFFFFF', borderWidth: 1.5 },
        data: rows.map((r) => r.reg),
      },
    ],
  }, true);
}

watch(trendMode, () => renderTrendChart());

function onResize() {
  trendChart?.resize();
}

let seenEpoch = cacheEpoch.value;

function printDashboard() {
  const s = stats.value;
  if (!s) return;
  const kpis = [
    ['纳管知识产权总量', `${s.total || 0} 件`],
    ['有效注册商标', `${s.valid_trademarks || 0} 件（确权率 ${tmGrantPct.value}%）`],
    ['180天到期官期', `${deadlines.value.length} 项`],
    ['撤三满三年高危', `${s.nonuse_risk || 0} 件`],
    ['累计官费/代理费', `¥${formatMoney(s.fees_total || bundle.value?.fees_total || 0)}`],
  ];
  const tables = [];
  if (deadlines.value.length) {
    tables.push({
      title: '近期官期预警明细（180天内）',
      headers: ['紧急度', '资产 / 事项名称', '官期类别', '到期日', '剩余天数'],
      rows: deadlines.value.slice(0, 20).map((d) => [
        d.days_left < 0 ? '已逾期' : d.days_left <= 30 ? '紧急' : '近期',
        d.asset_name || d.title || '—',
        deadlineKindLabel(d.kind),
        formatDate(d.date || d.due_date),
        d.days_left < 0 ? `逾期 ${Math.abs(d.days_left)} 天` : `剩 ${d.days_left} 天`,
      ]),
    });
  }
  const owners = bundle.value?.owners || s.top_owners || [];
  if (owners.length) {
    tables.push({
      title: '主要权利人资产分布',
      headers: ['权利主体', '数量'],
      rows: owners.slice(0, 12).map((o) => [o.k || o.name || '—', `${o.n ?? o.count ?? 0} 件`]),
    });
  }
  printSectionsA4({
    title: '知识产权工作台概览',
    subtitle: `有效商标 ${s.valid_trademarks || 0} 件 · 总资产 ${s.total || 0} 件`,
    kpis,
    tables,
    landscape: false,
  });
}

async function reloadDashboard() {
  const [s, d, b] = await Promise.all([
    apiFetch('/api/stats'),
    apiFetch('/api/deadlines', { params: { days: 180 } }),
    apiFetch('/api/analytics-bundle'),
  ]);
  stats.value = s;
  deadlines.value = d?.rows || [];
  bundle.value = b;
  await nextTick();
  requestAnimationFrame(renderTrendChart);
}

onMounted(async () => {
  loading.value = !stats.value;
  try {
    const [s, d, b] = await Promise.all([
      cachedStatsFetch('ip:stats', () => apiFetch('/api/stats'), (fresh) => {
        stats.value = fresh;
        nextTick(() => requestAnimationFrame(renderTrendChart));
      }),
      cachedStatsFetch('ip:deadlines180', () => apiFetch('/api/deadlines', { params: { days: 180 } }), (fresh) => {
        deadlines.value = fresh?.rows || [];
      }),
      cachedStatsFetch('ip:bundle', () => apiFetch('/api/analytics-bundle'), (fresh) => {
        bundle.value = fresh;
        nextTick(() => requestAnimationFrame(renderTrendChart));
      }),
    ]);
    stats.value = s;
    deadlines.value = d?.rows || [];
    bundle.value = b;
    loading.value = false;
    await nextTick();
    requestAnimationFrame(renderTrendChart);
  } catch (err) {
    loading.value = false;
    notify(err.message || '工作台加载失败', 'error');
  }
  window.addEventListener('resize', onResize);
});

onActivated(() => {
  requestAnimationFrame(() => trendChart?.resize());
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    reloadDashboard().catch(() => {});
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize);
  trendChart?.dispose();
  trendChart = null;
});
</script>
