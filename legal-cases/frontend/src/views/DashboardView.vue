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
          在办 {{ stats.active_count || 0 }} / 共 {{ stats.total || 0 }} 案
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
          @click="loadStats(true)"
        >
          <RefreshCw class="w-3.5 h-3.5 text-[#2563EB]" :class="{ 'animate-spin': refreshing }" :stroke-width="1.8" />
          <span>刷新</span>
        </button>
        <button
          type="button"
          class="h-8 px-3.5 rounded-full bg-[#2563EB] text-white text-[12px] font-medium hover:bg-[#1D4ED8] inline-flex items-center gap-1.5 cursor-pointer press-detent shadow-xs"
          @click="$emit('navigate', 'analytics')"
        >
          <BarChart3 class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>诉讼统计</span>
        </button>
      </div>
    </div>

    <div v-if="loading && !stats" class="bg-white rounded-2xl border border-zinc-200/80 py-20 flex flex-col items-center justify-center gap-2 text-zinc-500">
      <Loader2 class="w-5 h-5 animate-spin text-[#2563EB]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载工作台...</span>
    </div>

    <template v-else-if="stats">
      <!-- Actionable Focus Strip (本周关注) -->
      <section class="space-y-2.5">
        <div class="flex items-center justify-between">
          <h2 class="text-[13px] font-semibold text-zinc-800 tracking-[-0.01em]">本周关注</h2>
          <button
            type="button"
            class="text-[12px] font-medium text-[#2563EB] hover:underline cursor-pointer"
            @click="$emit('navigate', 'cases', { status: 'active' })"
          >
            查看在办案件 →
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
          <button
            v-for="item in focusItems"
            :key="item.key"
            type="button"
            class="group bg-white rounded-2xl border border-zinc-200/80 p-4 text-left hover:border-blue-300/80 hover:shadow-[0_6px_20px_-10px_rgba(37,99,235,0.16)] transition cursor-pointer press-detent"
            @click="item.action()"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="w-2 h-2 rounded-full shrink-0" :style="{ backgroundColor: item.dot }"></span>
                <span class="text-[13px] font-semibold text-[#18181B]">{{ item.title }}</span>
              </div>
              <span class="w-6 h-6 rounded-full bg-zinc-100 group-hover:bg-[#2563EB] group-hover:text-white text-zinc-500 flex items-center justify-center transition shrink-0">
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
        <!-- 1. Total Cases + Blue Area Sparkline -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-blue-50 text-[#2563EB] flex items-center justify-center">
                <Folder class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>案件总数</span>
            </div>
            <span v-if="stats.yoy" class="text-[11px] font-medium px-2 py-0.5 rounded-full num-tabular" :class="stats.yoy.rate >= 0 ? 'bg-blue-50 text-[#2563EB]' : 'bg-emerald-50 text-emerald-700'">
              同比 {{ stats.yoy.rate >= 0 ? '+' : '' }}{{ (stats.yoy.rate * 100).toFixed(0) }}%
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ stats.total || 0 }}</span>
            <span class="text-[12.5px] text-zinc-400">/ 今年 +{{ stats.this_year_new || 0 }}</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3 overflow-visible">
            <defs>
              <linearGradient id="sparkFillCasesBlue" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#2563EB" stop-opacity="0.22" />
                <stop offset="100%" stop-color="#2563EB" stop-opacity="0.01" />
              </linearGradient>
            </defs>
            <path v-if="sparkAreaPath" :d="sparkAreaPath" fill="url(#sparkFillCasesBlue)" />
            <path v-if="sparkLinePath" :d="sparkLinePath" fill="none" stroke="#2563EB" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <circle v-if="sparkLastPoint" :cx="sparkLastPoint.x" :cy="sparkLastPoint.y" r="3.2" fill="#2563EB" stroke="#FFFFFF" stroke-width="1.5" />
          </svg>
        </div>

        <!-- 2. Active Cases + Indigo Rounded Micro Bars -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-indigo-50 text-[#4F46E5] flex items-center justify-center">
                <Scale class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>在办案件</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-indigo-50 text-[#4F46E5] num-tabular">
              {{ stats.procs || 0 }} 程序
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ stats.active_count || 0 }}</span>
            <span class="text-[12.5px] text-zinc-400">/ {{ stats.total || 0 }} 案</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3">
            <g v-for="(bar, idx) in monthlyBars" :key="idx">
              <rect
                :x="bar.x"
                :y="bar.y"
                :width="bar.w"
                :height="bar.h"
                rx="3"
                :fill="idx >= monthlyBars.length - 3 ? '#4F46E5' : '#C7D2FE'"
              />
            </g>
          </svg>
        </div>

        <!-- 3. Close Rate + Emerald Waffle Dot Matrix (4x15) -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-emerald-50 text-[#10B981] flex items-center justify-center">
                <CheckCircle2 class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>总体结案率</span>
            </div>
            <span class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 num-tabular">
              中位 {{ stats.duration?.median ?? '—' }} 天
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[26px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ closeRatePct }}%</span>
            <span class="text-[12.5px] text-zinc-400">/ {{ stats.closed_count || 0 }} 已结</span>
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

        <!-- 4. Active Claim Amount + Amber/Blue Vertical Tick Gauge -->
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-zinc-700 text-[12.5px] font-medium">
              <span class="w-6.5 h-6.5 rounded-lg bg-amber-50 text-[#F59E0B] flex items-center justify-center">
                <Wallet class="w-3.5 h-3.5" :stroke-width="1.9" />
              </span>
              <span>在办标的额</span>
            </div>
            <span v-if="stats.amounts?.avg_ratio != null" class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 num-tabular">
              判诉比 {{ (stats.amounts.avg_ratio * 100).toFixed(1) }}%
            </span>
          </div>
          <div class="mt-3 flex items-baseline gap-1.5 num-tabular">
            <span class="text-[24px] font-semibold tracking-[-0.03em] text-[#18181B]">{{ formatAmount(stats.amounts?.active?.claim) }}</span>
            <span class="text-[12px] text-zinc-400 truncate">/ 累计 {{ formatAmount(stats.amounts?.overall?.claim) }}</span>
          </div>
          <svg viewBox="0 0 180 42" class="w-full h-11 mt-3">
            <g v-for="(slot, idx) in amountSlots" :key="idx">
              <rect :x="slot.x" y="6" :width="slot.w" height="30" rx="2.5" fill="#FEF3C7" opacity="0.65" />
              <rect :x="slot.x" :y="slot.fillY" :width="slot.w" :height="slot.fillH" rx="2.5" :fill="slot.highlight ? '#F59E0B' : '#2563EB'" />
            </g>
          </svg>
        </div>
      </section>

      <!-- Main 2-Col Chart Row -->
      <SplitRow storage-key="cases_dash_main" :default-left="66" :min-left="35" :max-left="75">
        <template #left>
          <!-- Left: Case Trend Combo Chart -->
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
            <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div class="flex items-center gap-2.5">
                <h2 class="text-[14.5px] font-semibold text-[#18181B]">案件趋势</h2>
                <span class="text-[11.5px] text-zinc-500 num-tabular">累计 {{ stats.total || 0 }} 案</span>
              </div>
              <div class="inline-flex items-center p-0.5 rounded-full bg-zinc-100 border border-zinc-200/70">
                <button
                  type="button"
                  class="px-3 py-1 rounded-full text-[11.5px] font-medium whitespace-nowrap transition cursor-pointer"
                  :class="trendMode === 'years' ? 'bg-white text-[#2563EB] shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
                  @click="trendMode = 'years'"
                >
                  按年
                </button>
                <button
                  type="button"
                  class="px-3 py-1 rounded-full text-[11.5px] font-medium whitespace-nowrap transition cursor-pointer"
                  :class="trendMode === 'monthly' ? 'bg-white text-[#2563EB] shadow-xs' : 'text-zinc-500 hover:text-zinc-800'"
                  @click="trendMode = 'monthly'"
                >
                  近24月
                </button>
              </div>
            </div>
            <div ref="trendChartEl" class="w-full h-[270px]"></div>
          </div>
        </template>

        <template #right>
          <!-- Right: Radial Tick Semicircle Gauge + Top Types -->
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] flex flex-col justify-between">
            <div class="flex items-center justify-between">
              <h2 class="text-[14.5px] font-semibold text-[#18181B]">结案达成</h2>
              <button
                type="button"
                class="text-[12px] font-medium text-[#2563EB] hover:underline whitespace-nowrap cursor-pointer"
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
                <div class="text-[30px] font-semibold tracking-[-0.03em] text-[#18181B] leading-none">{{ closeRatePct }}%</div>
                <div class="text-[11.5px] text-zinc-500 mt-1.5">{{ stats.closed_count || 0 }} / {{ stats.total || 0 }} 案</div>
              </div>
            </div>

            <div class="space-y-2.5 pt-3 border-t border-zinc-100">
              <button
                v-for="tp in topTypes"
                :key="tp.k"
                type="button"
                class="w-full flex items-center justify-between gap-3 text-left group cursor-pointer"
                @click="$emit('navigate', 'cases', { case_type: tp.k === '未填写' ? '' : tp.k })"
              >
                <span class="text-[12px] font-medium text-zinc-700 group-hover:text-[#18181B] truncate w-24 shrink-0">{{ tp.k }}</span>
                <div class="flex-1 h-2 rounded-full bg-zinc-100 overflow-hidden">
                  <div class="h-full rounded-full transition-all duration-300" :style="{ width: tp.pct + '%', backgroundColor: tp.color }"></div>
                </div>
                <span class="text-[11.5px] text-zinc-500 num-tabular w-16 text-right shrink-0">{{ tp.n }} 案</span>
              </button>
            </div>
          </div>
        </template>
      </SplitRow>

      <!-- Bottom 2-Col Action & List Row -->
      <section class="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <!-- Left: Upcoming Hearings -->
        <div class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-[14.5px] font-semibold text-[#18181B]">近期开庭</h2>
            <button
              type="button"
              class="text-[12px] font-medium text-[#2563EB] hover:underline cursor-pointer"
              @click="$emit('navigate', 'calendar')"
            >
              开庭日历 →
            </button>
          </div>

          <div v-if="!(stats.hearings || []).length" class="py-10 text-center text-[12.5px] text-zinc-400">
            近期暂无排期开庭案件
          </div>

          <div v-else class="divide-y divide-zinc-100">
            <button
              v-for="h in (stats.hearings || []).slice(0, 6)"
              :key="h.id"
              type="button"
              class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-blue-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
              @click="$emit('open-case', h.id)"
            >
              <div class="min-w-0">
                <div class="text-[13px] font-medium text-[#18181B] truncate">
                  {{ h.case_no || h.case_type || `序号 #${h.id}` }}
                </div>
                <div class="text-[11.5px] text-zinc-500 truncate">
                  {{ h.plaintiff || '—' }} vs {{ h.defendant || '—' }} · {{ h.authority || '未填审理机关' }}
                </div>
              </div>
              <div class="shrink-0 text-right num-tabular">
                <div class="text-[12px] font-semibold text-[#2563EB]">{{ formatDate(h.hearing_date) }}</div>
                <div class="text-[11px] text-zinc-400">{{ h.owner || '未指派' }}</div>
              </div>
            </button>
          </div>
        </div>

        <!-- Right: Overdue & Owner Workload Toggle -->
        <div class="xl:col-span-6 bg-white rounded-2xl border border-zinc-200/80 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div class="flex items-center justify-between gap-2 mb-3">
            <div class="inline-flex items-center p-0.5 rounded-full bg-zinc-100 border border-zinc-200/70">
              <button
                type="button"
                class="px-3 py-1 rounded-full text-[12px] font-medium transition cursor-pointer num-tabular"
                :class="rightListTab === 'overdue' ? 'bg-white text-[#18181B] shadow-xs' : 'text-zinc-500'"
                @click="rightListTab = 'overdue'"
              >
                超期未结 ({{ (stats.overdue || []).length }})
              </button>
              <button
                type="button"
                class="px-3 py-1 rounded-full text-[12px] font-medium transition cursor-pointer"
                :class="rightListTab === 'owners' ? 'bg-white text-[#18181B] shadow-xs' : 'text-zinc-500'"
                @click="rightListTab = 'owners'"
              >
                承办负荷
              </button>
            </div>
            <button
              type="button"
              class="text-[12px] font-medium text-[#2563EB] hover:underline cursor-pointer"
              @click="$emit('navigate', rightListTab === 'overdue' ? 'cases' : 'analytics')"
            >
              全部 →
            </button>
          </div>

          <template v-if="rightListTab === 'overdue'">
            <div v-if="!(stats.overdue || []).length" class="py-10 text-center text-[12.5px] text-emerald-700">
              当前无超期未更新案件
            </div>
            <div v-else class="divide-y divide-zinc-100">
              <button
                v-for="o in (stats.overdue || []).slice(0, 6)"
                :key="o.id"
                type="button"
                class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-red-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
                @click="$emit('open-case', o.id)"
              >
                <div class="min-w-0">
                  <div class="text-[13px] font-medium text-[#18181B] truncate">{{ o.case_no || `序号 #${o.id}` }} · {{ o.case_type }}</div>
                  <div class="text-[11.5px] text-zinc-500 truncate">{{ o.authority || '未填机关' }} · {{ o.owner || '未指派' }}</div>
                </div>
                <span class="shrink-0 px-2.5 py-0.5 rounded-full bg-red-50 text-red-700 text-[11px] font-medium num-tabular">
                  开庭 {{ formatDate(o.hearing_date) }}
                </span>
              </button>
            </div>
          </template>

          <template v-else>
            <div class="divide-y divide-zinc-100">
              <button
                v-for="ow in (stats.owner_metrics || []).slice(0, 6)"
                :key="ow.k"
                type="button"
                class="w-full py-2.5 flex items-center justify-between gap-3 hover:bg-blue-50/40 px-2 -mx-2 rounded-xl transition text-left cursor-pointer"
                @click="$emit('navigate', 'cases', { owner: ow.k === '未指派' ? '' : ow.k, status: 'active' })"
              >
                <div class="min-w-0 flex items-center gap-2.5">
                  <span class="w-7 h-7 rounded-full bg-[#2563EB] text-white text-[11px] font-semibold flex items-center justify-center shrink-0">
                    {{ (ow.k || '?').slice(0, 1) }}
                  </span>
                  <div class="min-w-0">
                    <div class="text-[13px] font-medium text-[#18181B] truncate">{{ ow.k }}</div>
                    <div class="text-[11.5px] text-zinc-500 num-tabular">总 {{ ow.n }} 案 · 标的 {{ formatAmount(ow.claim) }}</div>
                  </div>
                </div>
                <div class="shrink-0 flex items-center gap-1.5 num-tabular">
                  <span class="px-2 py-0.5 rounded-full bg-blue-50 text-[#2563EB] text-[11px] font-medium">在办 {{ ow.active }}</span>
                  <span v-if="ow.overdue > 0" class="px-2 py-0.5 rounded-full bg-red-50 text-red-700 text-[11px] font-medium">超期 {{ ow.overdue }}</span>
                </div>
              </button>
            </div>
          </template>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import echarts from '../utils/echarts';
import { BarChart3, CheckCircle2, ChevronRight, Folder, Loader2, Printer, RefreshCw, Scale, Wallet } from 'lucide-vue-next';
import { apiFetch, cacheEpoch, cachedStatsFetch, formatAmount, formatDate, notify } from '../api/client';
import { printSectionsA4 } from '../utils/printA4';
import SplitRow from '../components/SplitRow.vue';

const emit = defineEmits(['navigate', 'open-case']);

const loading = ref(true);
const refreshing = ref(false);
const stats = ref(null);
const trendMode = ref('years');
const rightListTab = ref('overdue');
const trendChartEl = ref(null);
let trendChart = null;

const closeRatePct = computed(() => Math.round(((stats.value?.close_rate || 0) * 100)));

const focusItems = computed(() => {
  const s = stats.value;
  if (!s) return [];
  const overLen = (s.overdue || []).length;
  const h14 = s.hearing_14d || 0;
  const over365 = s.active_age?.over365 || 0;
  const unassigned = s.unassigned || 0;
  return [
    {
      key: 'hearing',
      title: '14日内开庭',
      dot: '#2563EB',
      value: `${h14} 场`,
      note: s.hearing_soon ? `7日内 ${s.hearing_soon} 场` : '按排期推进',
      pillClass: h14 > 0 ? 'bg-blue-50 text-[#2563EB]' : 'bg-zinc-100 text-zinc-600',
      action: () => emit('navigate', 'calendar'),
    },
    {
      key: 'overdue',
      title: '庭后超期未结',
      dot: overLen > 0 ? '#EF4444' : '#10B981',
      value: `${overLen} 案`,
      note: overLen > 0 ? '需跟进判决/调解' : '无超期积压',
      pillClass: overLen > 0 ? 'bg-red-50 text-red-700' : 'bg-emerald-50 text-emerald-700',
      action: () => emit('navigate', 'cases', { status: 'active', sort: 'hearing_date' }),
    },
    {
      key: 'age365',
      title: '超1年在办积案',
      dot: over365 > 0 ? '#F59E0B' : '#10B981',
      value: `${over365} 案`,
      note: s.active_age?.median != null ? `在办中位 ${s.active_age.median} 天` : '正常在审',
      pillClass: over365 > 0 ? 'bg-amber-50 text-amber-700' : 'bg-emerald-50 text-emerald-700',
      action: () => emit('navigate', 'cases', { status: 'active', sort: 'received_date' }),
    },
    {
      key: 'unassigned',
      title: '未指派承办',
      dot: '#6366F1',
      value: `${unassigned} 案`,
      note: unassigned > 0 ? '待分配主办人' : '已全部明确责任人',
      pillClass: unassigned > 0 ? 'bg-indigo-50 text-[#4F46E5]' : 'bg-emerald-50 text-emerald-700',
      action: () => emit('navigate', 'cases', { status: 'active' }),
    },
  ];
});

const sparkSeries = computed(() => {
  const ys = stats.value?.years || [];
  if (ys.length >= 2) return ys.map((y) => y.n || 0);
  const ms = stats.value?.monthly || [];
  return ms.slice(-10).map((m) => m.received || 0);
});

const sparkCoords = computed(() => {
  const vals = sparkSeries.value;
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

const monthlyBars = computed(() => {
  const ms = (stats.value?.monthly || []).slice(-12);
  if (!ms.length) return [];
  const max = Math.max(...ms.map((m) => m.received || 0), 1);
  const slotW = 176 / ms.length;
  const barW = Math.max(6, Math.min(11, slotW - 4));
  return ms.map((m, idx) => {
    const h = Math.max(5, Math.round(((m.received || 0) / max) * 32));
    const x = Number((2 + idx * slotW + (slotW - barW) / 2).toFixed(1));
    const y = 38 - h;
    return { x, y, w: Number(barW.toFixed(1)), h };
  });
});

const waffleDots = computed(() => {
  const totalDots = 60;
  const filled = Math.round(((stats.value?.close_rate || 0)) * totalDots);
  const dots = [];
  let idx = 0;
  for (let col = 0; col < 15; col++) {
    for (let row = 0; row < 4; row++) {
      dots.push({
        idx,
        cx: 6 + col * 12,
        cy: 6 + row * 10,
        active: idx < filled,
      });
      idx++;
    }
  }
  return dots;
});

const amountSlots = computed(() => {
  const bks = stats.value?.amount_buckets || [];
  if (!bks.length) return [];
  const max = Math.max(...bks.map((b) => b.n || 0), 1);
  const count = bks.length;
  const step = 176 / count;
  const w = Math.max(8, Math.min(18, step - 5));
  return bks.map((b, idx) => {
    const fillH = Math.max(4, Math.round(((b.n || 0) / max) * 30));
    const x = Number((2 + idx * step + (step - w) / 2).toFixed(1));
    return {
      x,
      w: Number(w.toFixed(1)),
      fillH,
      fillY: 36 - fillH,
      highlight: (b.n || 0) === max && max > 0,
    };
  });
});

const GAUGE_COLORS = ['#2563EB', '#3B82F6', '#0EA5E9', '#14B8A6', '#10B981'];
const radialTicks = computed(() => {
  const count = 45;
  const filledCount = Math.round(((stats.value?.close_rate || 0)) * count);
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

const BAR_COLORS = ['#2563EB', '#6366F1', '#10B981', '#F59E0B'];
const topTypes = computed(() => {
  const list = (stats.value?.by_type || []).slice(0, 4);
  const max = Math.max(...list.map((t) => t.n || 0), 1);
  return list.map((t, idx) => ({
    ...t,
    pct: Math.max(6, Math.round(((t.n || 0) / max) * 100)),
    color: BAR_COLORS[idx % BAR_COLORS.length],
  }));
});

function renderTrendChart() {
  if (!trendChartEl.value || !stats.value) return;
  if (!trendChart || trendChart.isDisposed()) {
    trendChart = echarts.init(trendChartEl.value);
  }

  const isYears = trendMode.value === 'years';
  const rows = isYears ? (stats.value.years || []) : (stats.value.monthly || []);
  const labels = rows.map((r) => (isYears ? `${r.year}` : r.month));
  const seriesA = rows.map((r) => (isYears ? r.n : r.received));
  const seriesB = rows.map((r) => r.closed || 0);

  trendChart.setOption({
    animationDuration: 360,
    grid: { top: 28, right: 16, bottom: 28, left: 38 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#FFFFFF',
      borderColor: '#E4E4E7',
      borderWidth: 1,
      textStyle: { color: '#18181B', fontSize: 12 },
      extraCssText: 'border-radius: 12px; box-shadow: 0 12px 32px -12px rgba(37,99,235,0.18); padding: 10px 12px;',
    },
    legend: {
      top: 0,
      right: 8,
      itemWidth: 10,
      itemHeight: 10,
      textStyle: { color: '#52525B', fontSize: 11.5 },
      data: ['收案数', '结案数'],
    },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#E4E4E7' } },
      axisTick: { show: false },
      axisLabel: { color: '#71717A', fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } },
      axisLabel: { color: '#71717A', fontSize: 11 },
    },
    series: [
      {
        name: '收案数',
        type: 'bar',
        barMaxWidth: 24,
        itemStyle: {
          borderRadius: [6, 6, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#2563EB' },
            { offset: 1, color: '#93C5FD' },
          ]),
        },
        data: seriesA,
      },
      {
        name: '结案数',
        type: 'line',
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { color: '#10B981', width: 2.4 },
        itemStyle: { color: '#10B981', borderColor: '#FFFFFF', borderWidth: 1.5 },
        data: seriesB,
      },
    ],
  });
}

async function applyStatsAndDraw(data) {
  stats.value = data;
  loading.value = false;
  await nextTick();
  requestAnimationFrame(renderTrendChart);
}

async function loadStats(force = false) {
  if (force) refreshing.value = true;
  else loading.value = !stats.value;
  try {
    if (force) {
      const fresh = await apiFetch('/api/stats');
      await applyStatsAndDraw(fresh);
    } else {
      const initial = await cachedStatsFetch(
        'cases:stats',
        () => apiFetch('/api/stats'),
        (fresh) => applyStatsAndDraw(fresh)
      );
      await applyStatsAndDraw(initial);
    }
  } catch (err) {
    loading.value = false;
    notify(err.message || '工作台数据读取失败', 'error');
  } finally {
    refreshing.value = false;
  }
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
    ['在办案件', `${s.active_count || 0} / 共 ${s.total || 0} 案`],
    ['累计结案率', `${closeRatePct.value}%`],
    ['近14天开庭', `${s.hearing_14d || 0} 场`],
    ['超期未更新', `${(s.overdue || []).length} 件`],
    ['超365天未结', `${s.active_age?.over365 || 0} 件`],
    ['未指派承办', `${s.unassigned || 0} 件`],
  ];
  const tables = [];
  if ((s.overdue || []).length) {
    tables.push({
      title: '超期重点关注案件',
      headers: ['案号', '类型', '审理机关', '承办人', '开庭日期'],
      rows: s.overdue.slice(0, 20).map((o) => [o.case_no || `#${o.id}`, o.case_type || '—', o.authority || '—', o.owner || '未指派', formatDate(o.hearing_date)]),
    });
  }
  if ((s.owner_metrics || []).length) {
    tables.push({
      title: '承办人工作负荷分布',
      headers: ['承办人', '总案件数', '在办案件', '超期案件', '涉诉标的'],
      rows: s.owner_metrics.slice(0, 15).map((ow) => [ow.k, `${ow.n} 案`, `${ow.active} 案`, `${ow.overdue || 0} 案`, formatAmount(ow.claim)]),
    });
  }
  printSectionsA4({
    title: '诉讼案件工作台概览',
    subtitle: `在办 ${s.active_count || 0} 案 · 累计 ${s.total || 0} 案`,
    kpis,
    tables,
    landscape: false,
  });
}

onMounted(() => {
  loadStats(false);
  window.addEventListener('resize', onResize);
});

onActivated(() => {
  requestAnimationFrame(() => trendChart?.resize());
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    loadStats(true);
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize);
  trendChart?.dispose();
  trendChart = null;
});
</script>
