<template>
  <div class="space-y-5">
    <!-- Top Actions -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">诉讼统计</h1>
        <span v-if="stats" class="text-[12px] text-zinc-500 num-tabular">
          当前口径 {{ stats.total || 0 }} 案 · {{ stats.procs || 0 }} 程序
        </span>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          :disabled="!stats"
          class="h-8 px-3.5 rounded-full bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50 inline-flex items-center gap-1.5 cursor-pointer press-detent"
          @click="handleExportPdf"
        >
          <FileText class="w-3.5 h-3.5 text-[#2563EB]" :stroke-width="1.75" />
          <span>打印 / PDF</span>
        </button>
        <button
          type="button"
          :disabled="!stats || exportingPpt"
          class="h-8 px-3.5 rounded-full bg-[#2563EB] text-white text-[12px] font-medium hover:bg-[#1D4ED8] disabled:opacity-50 inline-flex items-center gap-1.5 cursor-pointer press-detent shadow-xs"
          @click="handleExportPpt"
        >
          <Presentation class="w-3.5 h-3.5" :stroke-width="1.75" />
          <span>{{ exportingPpt ? '正在生成...' : '导出 PPT' }}</span>
        </button>
      </div>
    </div>

    <!-- Slice Filters & Topic Tabs -->
    <div class="bg-white rounded-2xl border border-zinc-200/80 p-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <select v-model="filters.year" v-fit-select class="h-8 px-3 rounded-xl bg-zinc-50 border border-zinc-200/80 text-[12px] text-zinc-800" @change="loadStats">
          <option value="">全部年份</option>
          <option v-for="y in metaYears" :key="y" :value="y">{{ y }}年</option>
        </select>
        <select v-model="filters.status" v-fit-select class="h-8 px-3 rounded-xl bg-zinc-50 border border-zinc-200/80 text-[12px] text-zinc-800" @change="loadStats">
          <option value="">全部状态</option>
          <option value="进行中">进行中</option>
          <option value="已结案">已结案</option>
        </select>
        <select v-model="filters.dept" v-fit-select class="h-8 px-3 rounded-xl bg-zinc-50 border border-zinc-200/80 text-[12px] text-zinc-800" @change="loadStats">
          <option value="">全部业务部门</option>
          <option v-for="d in metaDepts" :key="d" :value="d">{{ d }}</option>
        </select>
        <select v-model="filters.type" v-fit-select class="h-8 px-3 rounded-xl bg-zinc-50 border border-zinc-200/80 text-[12px] text-zinc-800" @change="loadStats">
          <option value="">全部案件类型</option>
          <option v-for="t in metaTypes" :key="t" :value="t">{{ t }}</option>
        </select>
        <select v-model="filters.role" v-fit-select class="h-8 px-3 rounded-xl bg-zinc-50 border border-zinc-200/80 text-[12px] text-zinc-800" @change="loadStats">
          <option value="">全部诉讼地位</option>
          <option v-for="r in metaRoles" :key="r" :value="r">{{ r }}</option>
        </select>
        <button
          v-if="hasFilters"
          type="button"
          class="h-8 px-3 rounded-full bg-zinc-100 hover:bg-zinc-200 text-[12px] font-medium text-zinc-700 cursor-pointer"
          @click="resetFilters"
        >
          重置筛选
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-1.5 pt-2 border-t border-zinc-100">
        <button
          v-for="tab in topicTabs"
          :key="tab.key"
          type="button"
          class="px-3.5 py-1.5 rounded-full text-[12px] font-medium transition cursor-pointer"
          :class="activeTopic === tab.key ? 'bg-[#2563EB] text-white shadow-xs' : 'bg-zinc-100 text-zinc-600 hover:text-zinc-900'"
          @click="activeTopic = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>

    <div v-if="loading && !stats" class="bg-white rounded-2xl border border-zinc-200/80 py-20 flex flex-col items-center justify-center gap-2 text-zinc-500">
      <Loader2 class="w-5 h-5 animate-spin text-[#2563EB]" :stroke-width="1.75" />
      <span class="text-[13px]">正在加载统计数据...</span>
    </div>

    <template v-else-if="stats">
      <!-- Summary KPIs -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] num-tabular">
          <div class="flex items-center gap-1.5 text-[12px] text-zinc-500">
            <span class="w-2 h-2 rounded-full bg-[#2563EB]"></span>
            <span>诉求总标的</span>
          </div>
          <div class="text-[22px] font-semibold text-[#18181B] mt-1.5">{{ formatAmount(stats.amounts?.overall?.claim) }}</div>
          <div class="text-[12px] text-[#6E6E73] mt-1">在办 {{ formatAmount(stats.amounts?.active?.claim) }}</div>
        </div>
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] num-tabular">
          <div class="flex items-center gap-1.5 text-[12px] text-zinc-500">
            <span class="w-2 h-2 rounded-full bg-[#10B981]"></span>
            <span>已决判裁额</span>
          </div>
          <div class="text-[22px] font-semibold text-[#18181B] mt-1.5">{{ formatAmount(stats.amounts?.closed?.award) }}</div>
          <div class="text-[12px] text-[#6E6E73] mt-1">平均判诉比 {{ stats.amounts?.avg_ratio != null ? (stats.amounts.avg_ratio * 100).toFixed(1) + '%' : '—' }}</div>
        </div>
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] num-tabular">
          <div class="flex items-center gap-1.5 text-[12px] text-zinc-500">
            <span class="w-2 h-2 rounded-full bg-[#6366F1]"></span>
            <span>审结周期</span>
          </div>
          <div class="text-[22px] font-semibold text-[#18181B] mt-1.5">{{ stats.duration?.median ?? '—' }} 天</div>
          <div class="text-[12px] text-[#6E6E73] mt-1">均值 {{ stats.duration?.avg ?? '—' }} 天 · P90 {{ stats.duration?.p90 ?? '—' }} 天</div>
        </div>
        <div class="bg-white rounded-2xl border border-zinc-200/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] num-tabular">
          <div class="flex items-center gap-1.5 text-[12px] text-zinc-500">
            <span class="w-2 h-2 rounded-full bg-[#F59E0B]"></span>
            <span>在办超 1 年</span>
          </div>
          <div class="text-[22px] font-semibold text-[#18181B] mt-1.5">{{ stats.active_age?.over365 || 0 }} 案</div>
          <div class="text-[12px] text-[#6E6E73] mt-1">在办中位案龄 {{ stats.active_age?.median ?? '—' }} 天</div>
        </div>
      </div>

      <!-- Topic 1: Overview -->
      <SplitRow v-if="activeTopic === 'overview'" storage-key="8001_ana_overview" :default-left="66" :min-left="34" :max-left="75">
        <template #left>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
            <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">年度收结案与结案率</h2>
            <div ref="chartPrimaryEl" class="w-full h-[300px]"></div>
          </div>
        </template>
        <template #right>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
            <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">审理程序构成</h2>
            <div ref="chartSecondaryEl" class="w-full h-[300px]"></div>
          </div>
        </template>
      </SplitRow>

      <!-- Topic 2: Amounts & Outcomes -->
      <div v-else-if="activeTopic === 'amounts'" class="space-y-4">
        <SplitRow storage-key="8001_ana_amounts" :default-left="58" :min-left="34" :max-left="74">
          <template #left>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
              <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">标的额区间分布</h2>
              <div ref="chartPrimaryEl" class="w-full h-[290px]"></div>
            </div>
          </template>
          <template #right>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
              <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">判诉比例分布</h2>
              <div ref="chartSecondaryEl" class="w-full h-[290px]"></div>
            </div>
          </template>
        </SplitRow>

        <div class="bg-white rounded-2xl border border-zinc-200/80 overflow-hidden">
          <div class="px-5 py-3.5 border-b border-zinc-100 flex items-center justify-between">
            <h2 class="text-[14px] font-semibold text-[#18181B]">诉讼地位与结案效果对比</h2>
            <span class="text-[12px] text-[#6E6E73]">点击可按地位钻取案件</span>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr class="bg-zinc-50/80 border-b border-zinc-100 text-zinc-500 font-medium">
                  <th class="py-2.5 pl-5 pr-3 whitespace-nowrap">诉讼地位</th>
                  <th class="py-2.5 px-3 text-right whitespace-nowrap">总案数</th>
                  <th class="py-2.5 px-3 text-right whitespace-nowrap">在办</th>
                  <th class="py-2.5 px-3 text-right whitespace-nowrap">已结</th>
                  <th class="py-2.5 px-3 text-right whitespace-nowrap">诉求标的</th>
                  <th class="py-2.5 px-3 text-right whitespace-nowrap">判裁金额</th>
                  <th class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">减损 / 挽回</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-zinc-100 num-tabular">
                <tr
                  v-for="ro in stats.role_outcomes || []"
                  :key="ro.role"
                  class="hover:bg-blue-50/40 cursor-pointer"
                  @click="$emit('navigate', 'cases', { role: ro.role === '未填写' ? '' : ro.role })"
                >
                  <td class="py-2.5 pl-5 pr-3 font-medium text-[#18181B]">{{ ro.role }}</td>
                  <td class="py-2.5 px-3 text-right">{{ ro.n }}</td>
                  <td class="py-2.5 px-3 text-right">{{ ro.active }}</td>
                  <td class="py-2.5 px-3 text-right">{{ ro.closed }}</td>
                  <td class="py-2.5 px-3 text-right">{{ formatAmount(ro.claim) }}</td>
                  <td class="py-2.5 px-3 text-right">{{ formatAmount(ro.award) }}</td>
                  <td class="py-2.5 pl-3 pr-5 text-right font-medium text-emerald-700">{{ formatAmount(ro.saved) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- Topic 3: Duration & Active Age -->
      <SplitRow v-else-if="activeTopic === 'duration'" storage-key="8001_ana_duration" :default-left="50" :min-left="32" :max-left="68">
        <template #left>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
            <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">已结案件审理周期分档</h2>
            <div ref="chartPrimaryEl" class="w-full h-[300px]"></div>
          </div>
        </template>
        <template #right>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
            <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">在办案件案龄结构</h2>
            <div ref="chartSecondaryEl" class="w-full h-[300px]"></div>
          </div>
        </template>
      </SplitRow>

      <!-- Topic 4: Owner & Dept -->
      <SplitRow v-else-if="activeTopic === 'owners'" storage-key="8001_ana_owners" :default-left="58" :min-left="34" :max-left="74">
        <template #left>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 overflow-hidden">
            <div class="px-5 py-3.5 border-b border-zinc-100">
              <h2 class="text-[14px] font-semibold text-[#18181B]">承办人绩效与负荷</h2>
            </div>
            <div class="overflow-x-auto">
              <table class="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr class="bg-zinc-50/80 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2.5 pl-5 pr-3 whitespace-nowrap">承办人</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">总案数</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">在办</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">结案率</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">中位天</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">超期</th>
                    <th class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">标的额</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100 num-tabular">
                  <tr
                    v-for="ow in stats.owner_metrics || []"
                    :key="ow.k"
                    class="hover:bg-blue-50/40 cursor-pointer"
                    @click="$emit('navigate', 'cases', { owner: ow.k === '未指派' ? '' : ow.k })"
                  >
                    <td class="py-2.5 pl-5 pr-3 font-medium text-[#18181B] whitespace-nowrap">{{ ow.k }}</td>
                    <td class="py-2.5 px-3 text-right">{{ ow.n }}</td>
                    <td class="py-2.5 px-3 text-right">{{ ow.active }}</td>
                    <td class="py-2.5 px-3 text-right">{{ ow.close_rate != null ? Math.round(ow.close_rate * 100) + '%' : '—' }}</td>
                    <td class="py-2.5 px-3 text-right">{{ ow.median_days ?? '—' }}</td>
                    <td class="py-2.5 px-3 text-right" :class="ow.overdue > 0 ? 'text-red-600 font-semibold' : ''">{{ ow.overdue }}</td>
                    <td class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">{{ formatAmount(ow.claim) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>

        <template #right>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 overflow-hidden">
            <div class="px-5 py-3.5 border-b border-zinc-100">
              <h2 class="text-[14px] font-semibold text-[#18181B]">关联业务部门分布</h2>
            </div>
            <div class="overflow-x-auto">
              <table class="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr class="bg-zinc-50/80 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2.5 pl-5 pr-3 whitespace-nowrap">业务部门</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">总案</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">在办</th>
                    <th class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">标的额</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100 num-tabular">
                  <tr v-for="dp in stats.dept_metrics || []" :key="dp.k" class="hover:bg-zinc-50">
                    <td class="py-2.5 pl-5 pr-3 font-medium text-[#18181B] whitespace-nowrap">{{ dp.k }}</td>
                    <td class="py-2.5 px-3 text-right">{{ dp.n }}</td>
                    <td class="py-2.5 px-3 text-right">{{ dp.active }}</td>
                    <td class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">{{ formatAmount(dp.claim) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
      </SplitRow>

      <!-- Topic 5: Type & Courts -->
      <SplitRow v-else-if="activeTopic === 'courts'" storage-key="8001_ana_courts" :default-left="58" :min-left="34" :max-left="74">
        <template #left>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 overflow-hidden">
            <div class="px-5 py-3.5 border-b border-zinc-100">
              <h2 class="text-[14px] font-semibold text-[#18181B]">案件类型指标明细</h2>
            </div>
            <div class="overflow-x-auto">
              <table class="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr class="bg-zinc-50/80 border-b border-zinc-100 text-zinc-500 font-medium">
                    <th class="py-2.5 pl-5 pr-3 whitespace-nowrap">案件类型</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">总案</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">在办</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">判诉比</th>
                    <th class="py-2.5 px-3 text-right whitespace-nowrap">中位天</th>
                    <th class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">标的额</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-zinc-100 num-tabular">
                  <tr
                    v-for="tm in stats.type_metrics || []"
                    :key="tm.k"
                    class="hover:bg-blue-50/40 cursor-pointer"
                    @click="$emit('navigate', 'cases', { case_type: tm.k === '未填写' ? '' : tm.k })"
                  >
                    <td class="py-2.5 pl-5 pr-3 font-medium text-[#18181B] whitespace-nowrap">{{ tm.k }}</td>
                    <td class="py-2.5 px-3 text-right">{{ tm.n }}</td>
                    <td class="py-2.5 px-3 text-right">{{ tm.active }}</td>
                    <td class="py-2.5 px-3 text-right">{{ tm.avg_ratio != null ? (tm.avg_ratio * 100).toFixed(1) + '%' : '—' }}</td>
                    <td class="py-2.5 px-3 text-right">{{ tm.median_days ?? '—' }}</td>
                    <td class="py-2.5 pl-3 pr-5 text-right whitespace-nowrap">{{ formatAmount(tm.claim) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>

        <template #right>
          <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
            <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">高频审理机关 Top 10</h2>
            <div ref="chartPrimaryEl" class="w-full h-[300px]"></div>
          </div>
        </template>
      </SplitRow>

      <!-- Topic 6: Region, Court Level, Type Shift & Data Quality -->
      <div v-else-if="activeTopic === 'quality'" class="space-y-4">
        <SplitRow storage-key="8001_ana_quality_top" :default-left="58" :min-left="34" :max-left="74">
          <template #left>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
              <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">地域管辖分布</h2>
              <div ref="chartPrimaryEl" class="w-full h-[290px]"></div>
            </div>
          </template>
          <template #right>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5">
              <h2 class="text-[14px] font-semibold text-[#18181B] mb-3">审级法院结构</h2>
              <div ref="chartSecondaryEl" class="w-full h-[290px]"></div>
            </div>
          </template>
        </SplitRow>

        <SplitRow storage-key="8001_ana_quality_bottom" :default-left="58" :min-left="34" :max-left="74">
          <template #left>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 overflow-hidden">
              <div class="px-5 py-3.5 border-b border-zinc-100 flex items-center justify-between">
                <h2 class="text-[14px] font-semibold text-[#18181B]">年度案类结构演变</h2>
                <span v-if="stats.type_shift_meta" class="text-[12px] text-[#6E6E73] num-tabular">
                  {{ stats.type_shift_meta.prev_year }} ({{ stats.type_shift_meta.prev_n }}) → {{ stats.type_shift_meta.cur_year }} ({{ stats.type_shift_meta.cur_n }})
                </span>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full text-left border-collapse text-[13px]">
                  <thead>
                    <tr class="bg-zinc-50 border-b border-zinc-100 text-zinc-500 font-medium">
                      <th class="py-2 pl-5 pr-3 whitespace-nowrap">案件类型</th>
                      <th class="py-2 px-3 text-right whitespace-nowrap">上年</th>
                      <th class="py-2 px-3 text-right whitespace-nowrap">当年</th>
                      <th class="py-2 pl-3 pr-5 text-right whitespace-nowrap" title="较上年占比变化">占比增减</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-zinc-100 num-tabular">
                    <tr v-for="ts in stats.type_shift || []" :key="ts.k" class="hover:bg-zinc-50">
                      <td class="py-2 pl-5 pr-3 font-medium text-[#18181B] whitespace-nowrap">{{ ts.k }}</td>
                      <td class="py-2 px-3 text-right">{{ ts.prev }}</td>
                      <td class="py-2 px-3 text-right">{{ ts.cur }}</td>
                      <td class="py-2 pl-3 pr-5 text-right font-medium whitespace-nowrap" title="较上年占比变化" :class="ts.pp > 0 ? 'text-blue-600' : ts.pp < 0 ? 'text-emerald-700' : 'text-[#6E6E73]'">
                        {{ ts.pp > 0 ? `+${ts.pp}%` : `${ts.pp}%` }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>

          <template #right>
            <div class="h-full bg-white rounded-2xl border border-zinc-200/80 p-5 space-y-3">
              <div class="flex items-center justify-between gap-2">
                <h2 class="text-[14px] font-semibold text-[#18181B]">台账漏填与异常核查</h2>
                <span class="text-[12px] text-[#6E6E73] num-tabular whitespace-nowrap" title="同一案件含一审、二审、执行等多个程序">
                  一案多程序 {{ stats.multi_cases || 0 }} 案
                </span>
              </div>
              <div class="grid grid-cols-2 gap-2.5 text-[12px] num-tabular">
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">缺案号</span><strong>{{ stats.gaps?.case_no || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">缺案类</span><strong>{{ stats.gaps?.case_type || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">缺审理机关</span><strong>{{ stats.gaps?.authority || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">在办未指派</span><strong>{{ stats.gaps?.owner || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">缺地域标注</span><strong>{{ stats.gaps?.region || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-zinc-50 border border-zinc-100 flex justify-between"><span class="text-zinc-600">缺法院审级</span><strong>{{ stats.gaps?.court_level || 0 }}</strong></div>
                <div class="p-3 rounded-xl bg-amber-50 border border-amber-200 flex justify-between col-span-2">
                  <span class="text-amber-800">标的或判裁额待核实</span>
                  <strong class="text-amber-900">{{ stats.amount_anomaly?.total || 0 }}</strong>
                </div>
              </div>
            </div>
          </template>
        </SplitRow>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import echarts from '../utils/echarts';
import { FileText, Loader2, Presentation } from 'lucide-vue-next';
import { apiFetch, authState, cacheEpoch, cachedStatsFetch, formatAmount, notify } from '../api/client';
import { exportCasePdfReport, exportCasePptReport } from '../utils/exportCaseReport';
import SplitRow from '../components/SplitRow.vue';

defineEmits(['navigate']);

const CASE_PALETTE = ['#2563EB', '#10B981', '#F59E0B', '#6366F1', '#EC4899', '#06B6D4'];

const loading = ref(true);
const exportingPpt = ref(false);
const stats = ref(null);
const activeTopic = ref('overview');
const filters = reactive({ year: '', status: '', dept: '', type: '', role: '' });

const chartPrimaryEl = ref(null);
const chartSecondaryEl = ref(null);
let chartPrimary = null;
let chartSecondary = null;

const topicTabs = [
  { key: 'overview', label: '案件总览' },
  { key: 'amounts', label: '标的与赔付' },
  { key: 'duration', label: '审限与积案' },
  { key: 'owners', label: '承办与部门' },
  { key: 'courts', label: '类型与法院' },
  { key: 'quality', label: '地域与核查' },
];

const metaYears = computed(() => authState.meta?.years || []);
const metaDepts = computed(() => authState.meta?.depts || []);
const metaTypes = computed(() => authState.meta?.types || []);
const metaRoles = computed(() => authState.meta?.roles || []);
const hasFilters = computed(() => Boolean(filters.year || filters.status || filters.dept || filters.type || filters.role));

function disposeCharts() {
  chartPrimary?.dispose();
  chartSecondary?.dispose();
  chartPrimary = null;
  chartSecondary = null;
}

const tooltipCfg = {
  backgroundColor: '#FFFFFF',
  borderColor: '#E4E4E7',
  borderWidth: 1,
  textStyle: { color: '#18181B', fontSize: 12 },
  extraCssText: 'border-radius: 12px; box-shadow: 0 12px 32px -12px rgba(37,99,235,0.18); padding: 8px 12px;',
};

function renderCharts() {
  disposeCharts();
  const s = stats.value;
  if (!s) return;

  if (activeTopic.value === 'overview') {
    if (chartPrimaryEl.value && chartPrimaryEl.value.clientWidth > 0) {
      chartPrimary = echarts.init(chartPrimaryEl.value);
      const yrs = s.close_rate_years || [];
      chartPrimary.setOption({
        color: ['#93C5FD', '#2563EB', '#10B981'],
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        legend: { top: 0, right: 8, textStyle: { color: '#52525B', fontSize: 11 }, data: ['新收', '已结', '结案率'] },
        grid: { top: 34, right: 44, bottom: 26, left: 40 },
        xAxis: { type: 'category', data: yrs.map((y) => `${y.year}`), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false } },
        yAxis: [
          { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } }, axisLabel: { color: '#71717A', fontSize: 11 } },
          { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%', color: '#71717A', fontSize: 11 }, splitLine: { show: false } },
        ],
        series: [
          { name: '新收', type: 'bar', barMaxWidth: 20, itemStyle: { borderRadius: [5, 5, 0, 0] }, data: yrs.map((y) => y.n) },
          { name: '已结', type: 'bar', barMaxWidth: 20, itemStyle: { borderRadius: [5, 5, 0, 0] }, data: yrs.map((y) => y.closed) },
          { name: '结案率', type: 'line', yAxisIndex: 1, smooth: 0.3, lineStyle: { width: 2.2 }, data: yrs.map((y) => (y.rate != null ? Math.round(y.rate * 100) : null)) },
        ],
      });
    }
    if (chartSecondaryEl.value && chartSecondaryEl.value.clientWidth > 0) {
      chartSecondary = echarts.init(chartSecondaryEl.value);
      const st = (s.by_stage || []).slice(0, 6);
      chartSecondary.setOption({
        color: CASE_PALETTE,
        tooltip: { ...tooltipCfg, trigger: 'item', formatter: '{b}: {c} ({d}%)' },
        legend: { type: 'scroll', bottom: 4, icon: 'circle', itemWidth: 8, itemHeight: 8, pageIconSize: 10, textStyle: { color: '#52525B', fontSize: 11 } },
        series: [{
          type: 'pie',
          radius: ['44%', '66%'],
          center: ['50%', '41%'],
          itemStyle: { borderRadius: 4, borderColor: '#FFFFFF', borderWidth: 2 },
          label: { show: false },
          data: st.map((x) => ({ name: x.k, value: x.n })),
        }],
      });
    }
  } else if (activeTopic.value === 'amounts') {
    if (chartPrimaryEl.value && chartPrimaryEl.value.clientWidth > 0) {
      chartPrimary = echarts.init(chartPrimaryEl.value);
      const ab = s.amount_buckets || [];
      chartPrimary.setOption({
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        grid: { top: 20, right: 20, bottom: 30, left: 40 },
        xAxis: { type: 'category', data: ab.map((b) => b.k), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false } },
        yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } } },
        series: [{
          type: 'bar',
          barMaxWidth: 32,
          itemStyle: {
            borderRadius: [6, 6, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: '#2563EB' },
              { offset: 1, color: '#93C5FD' },
            ]),
          },
          data: ab.map((b) => b.n),
        }],
      });
    }
    if (chartSecondaryEl.value && chartSecondaryEl.value.clientWidth > 0) {
      chartSecondary = echarts.init(chartSecondaryEl.value);
      const rb = s.ratio_buckets || [];
      chartSecondary.setOption({
        color: ['#10B981', '#2563EB', '#6366F1', '#F59E0B', '#EC4899', '#EF4444'],
        tooltip: { ...tooltipCfg, trigger: 'item', formatter: '{b}: {c} ({d}%)' },
        legend: { type: 'scroll', bottom: 4, icon: 'circle', itemWidth: 8, itemHeight: 8, pageIconSize: 10, textStyle: { color: '#52525B', fontSize: 11 } },
        series: [{
          type: 'pie',
          radius: ['44%', '66%'],
          center: ['50%', '41%'],
          itemStyle: { borderRadius: 4, borderColor: '#FFFFFF', borderWidth: 2 },
          label: { show: false },
          data: rb.map((b) => ({ name: b.k, value: b.n })),
        }],
      });
    }
  } else if (activeTopic.value === 'duration') {
    if (chartPrimaryEl.value && chartPrimaryEl.value.clientWidth > 0) {
      chartPrimary = echarts.init(chartPrimaryEl.value);
      const db = s.duration_buckets || [];
      chartPrimary.setOption({
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        grid: { top: 20, right: 20, bottom: 30, left: 40 },
        xAxis: { type: 'category', data: db.map((b) => b.k), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false } },
        yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } } },
        series: [{
          type: 'bar',
          barMaxWidth: 36,
          data: db.map((b, idx) => ({
            value: b.n,
            itemStyle: {
              borderRadius: [6, 6, 0, 0],
              color: idx === db.length - 1 ? '#EF4444' : ['#10B981', '#2563EB', '#F59E0B'][idx % 3],
            },
          })),
        }],
      });
    }
    if (chartSecondaryEl.value && chartSecondaryEl.value.clientWidth > 0) {
      chartSecondary = echarts.init(chartSecondaryEl.value);
      const ab = s.age_buckets || [];
      chartSecondary.setOption({
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        grid: { top: 20, right: 20, bottom: 30, left: 40 },
        xAxis: { type: 'category', data: ab.map((b) => b.k), axisLine: { lineStyle: { color: '#E4E4E7' } }, axisTick: { show: false } },
        yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } } },
        series: [{
          type: 'bar',
          barMaxWidth: 36,
          data: ab.map((b, idx) => ({
            value: b.n,
            itemStyle: {
              borderRadius: [6, 6, 0, 0],
              color: idx === ab.length - 1 ? '#EF4444' : ['#6366F1', '#2563EB', '#F59E0B'][idx % 3],
            },
          })),
        }],
      });
    }
  } else if (activeTopic.value === 'courts') {
    if (chartPrimaryEl.value && chartPrimaryEl.value.clientWidth > 0) {
      chartPrimary = echarts.init(chartPrimaryEl.value);
      const cs = (s.by_court || []).slice(0, 10).reverse();
      chartPrimary.setOption({
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        grid: { top: 10, right: 24, bottom: 20, left: 130 },
        xAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } } },
        yAxis: { type: 'category', data: cs.map((c) => c.k), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: '#52525B', fontSize: 11 } },
        series: [{
          type: 'bar',
          barMaxWidth: 16,
          itemStyle: {
            borderRadius: [0, 5, 5, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
              { offset: 0, color: '#6366F1' },
              { offset: 1, color: '#2563EB' },
            ]),
          },
          data: cs.map((c) => c.n),
        }],
      });
    }
  } else if (activeTopic.value === 'quality') {
    if (chartPrimaryEl.value && chartPrimaryEl.value.clientWidth > 0) {
      chartPrimary = echarts.init(chartPrimaryEl.value);
      const rg = (s.by_region || []).slice(0, 12).reverse();
      chartPrimary.setOption({
        tooltip: { ...tooltipCfg, trigger: 'axis' },
        grid: { top: 10, right: 24, bottom: 20, left: 96 },
        xAxis: { type: 'value', splitLine: { lineStyle: { color: '#F4F4F5', type: 'dashed' } } },
        yAxis: { type: 'category', data: rg.map((r) => r.k), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: '#52525B', fontSize: 11 } },
        series: [{
          type: 'bar',
          barMaxWidth: 16,
          itemStyle: { color: '#2563EB', borderRadius: [0, 5, 5, 0] },
          data: rg.map((r) => r.n),
        }],
      });
    }
    if (chartSecondaryEl.value && chartSecondaryEl.value.clientWidth > 0) {
      chartSecondary = echarts.init(chartSecondaryEl.value);
      const cl = (s.by_court_level || []).slice(0, 8);
      chartSecondary.setOption({
        color: CASE_PALETTE,
        tooltip: { ...tooltipCfg, trigger: 'item', formatter: '{b}: {c} ({d}%)' },
        legend: { type: 'scroll', bottom: 4, icon: 'circle', itemWidth: 8, itemHeight: 8, pageIconSize: 10, textStyle: { color: '#52525B', fontSize: 11 } },
        series: [{
          type: 'pie',
          radius: ['44%', '66%'],
          center: ['50%', '41%'],
          itemStyle: { borderRadius: 4, borderColor: '#FFFFFF', borderWidth: 2 },
          label: { show: false },
          data: cl.map((x) => ({ name: x.k, value: x.n })),
        }],
      });
    }
  }
}

async function applyDataAndRender(data) {
  stats.value = data;
  loading.value = false;
  await nextTick();
  requestAnimationFrame(renderCharts);
}

async function loadStats() {
  loading.value = !stats.value;
  try {
    const cacheKey = `cases:stats:${JSON.stringify(filters)}`;
    const initial = await cachedStatsFetch(
      cacheKey,
      () => apiFetch('/api/stats', { params: { ...filters } }),
      (fresh) => applyDataAndRender(fresh)
    );
    await applyDataAndRender(initial);
  } catch (err) {
    loading.value = false;
    notify(err.message || '统计加载失败', 'error');
  }
}

function resetFilters() {
  filters.year = '';
  filters.status = '';
  filters.dept = '';
  filters.type = '';
  filters.role = '';
  loadStats();
}

function captureCharts() {
  const imgs = {};
  if (chartPrimary && !chartPrimary.isDisposed()) {
    const uri = chartPrimary.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#FFFFFF' });
    if (activeTopic.value === 'overview') imgs.trend = uri;
    else if (activeTopic.value === 'amounts') imgs.amount = uri;
    else if (activeTopic.value === 'duration') imgs.duration = uri;
  }
  return imgs;
}

function handleExportPdf() {
  exportCasePdfReport(stats.value, filters, captureCharts());
}

async function handleExportPpt() {
  exportingPpt.value = true;
  try {
    await exportCasePptReport(stats.value, filters, captureCharts());
    notify('PPT 报告已导出', 'success');
  } catch (err) {
    notify(err.message || '导出 PPT 失败', 'error');
  } finally {
    exportingPpt.value = false;
  }
}

watch(activeTopic, async () => {
  await nextTick();
  requestAnimationFrame(renderCharts);
});

function onResize() {
  chartPrimary?.resize();
  chartSecondary?.resize();
}

let seenEpoch = cacheEpoch.value;

onMounted(() => {
  loadStats();
  window.addEventListener('resize', onResize);
});

onActivated(() => {
  requestAnimationFrame(onResize);
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    loadStats();
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize);
  disposeCharts();
});
</script>
