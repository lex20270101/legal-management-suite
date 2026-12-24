<template>
  <div class="space-y-5">
    <!-- Top Header + Export Actions -->
    <div class="flex flex-wrap items-end justify-between gap-4 print:hidden">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">统计分析</h1>
        <span class="text-[12.5px] text-[#8E8E93] num-tabular">{{ filteredAssets.length }} / {{ rawAssets.length }} 件</span>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          :disabled="loading || exportingPdf"
          class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] hover:border-[#D1D5DB] disabled:opacity-50 text-[12.5px] font-medium text-[#111111] inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="handleExportPdf"
        >
          <Loader2 v-if="exportingPdf" class="w-3.5 h-3.5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
          <FileText v-else class="w-3.5 h-3.5 text-[#6E6E73]" :stroke-width="1.8" />
          <span>{{ exportingPdf ? '排版中...' : '导出 PDF 报告' }}</span>
        </button>

        <button
          type="button"
          :disabled="loading || exportingPpt"
          class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] disabled:opacity-50 text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="handleExportPpt"
        >
          <Loader2 v-if="exportingPpt" class="w-3.5 h-3.5 animate-spin" :stroke-width="1.8" />
          <Presentation v-else class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>{{ exportingPpt ? '生成中...' : '导出 PPT 汇报' }}</span>
        </button>
      </div>
    </div>

    <!-- Global Slicer Bar -->
    <div class="apple-card p-3 flex flex-wrap items-center justify-between gap-3 print:hidden">
      <div class="flex flex-wrap items-center gap-2">
        <select v-model="slicer.type" v-fit-select class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]">
          <option value="">全部权利类型</option>
          <option v-for="(lbl, k) in assetTypes" :key="k" :value="k">{{ lbl }}</option>
        </select>
        <select v-model="slicer.owner" v-fit-select class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]">
          <option value="">全部权利主体</option>
          <option v-for="o in uniqueOwners" :key="o" :value="o">{{ o }}</option>
        </select>
        <select v-model="slicer.region" v-fit-select class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]">
          <option value="">全部法域地区</option>
          <option v-for="r in uniqueRegions" :key="r" :value="r">{{ r }}</option>
        </select>
        <select v-model="slicer.bucket" v-fit-select class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]">
          <option value="">全部确权状态</option>
          <option value="granted">仅有效确权</option>
          <option value="pending">仅在审 / 复审中</option>
          <option value="rejected">仅驳回 / 失效</option>
        </select>
        <button
          v-if="hasSlicer"
          type="button"
          class="h-9 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] cursor-pointer"
          @click="resetSlicer"
        >
          重置切片
        </button>
      </div>

      <!-- 6 Analytical Topic Tabs -->
      <div class="inline-flex flex-wrap items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB] gap-0.5">
        <button
          v-for="t in topicTabs"
          :key="t.key"
          type="button"
          class="px-3 py-1 rounded-full text-[12px] font-medium transition cursor-pointer"
          :class="activeTopic === t.key ? 'bg-[#4F46E5] text-white shadow-xs' : 'text-[#6E6E73] hover:text-[#111111]'"
          @click="switchTopic(t.key)"
        >
          {{ t.label }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="apple-card py-24 flex flex-col items-center justify-center gap-2.5 text-[#6E6E73] print:hidden">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在构建全量多维分析模型...</span>
    </div>

    <!-- Topic Views -->
    <template v-else>
      <!-- TOPIC 1: Overview Insights -->
      <div v-show="activeTopic === 'overview'" class="space-y-5 print:hidden">
        <!-- 4 Executive Insight Cards -->
        <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <button
            type="button"
            class="apple-card apple-card-hover p-5 text-left cursor-pointer"
            @click="openDrill('已结商标明细', filteredTms.filter((a) => classifyStatus(a) !== 'pending'))"
          >
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73]">
              <span>已结商标确权率</span>
              <span class="w-1.5 h-1.5 rounded-full bg-[#34C759]"></span>
            </div>
            <div class="text-[28px] font-semibold text-[#111111] mt-2 num-tabular">{{ tmGrantRate }}%</div>
            <div class="text-[12px] text-[#6E6E73] mt-1 num-tabular">
              已确权 {{ tmGrantedCount }} · 在审 {{ tmPendingCount }} · 驳回 {{ tmRejectedCount }}
            </div>
          </button>

          <button
            type="button"
            class="apple-card apple-card-hover p-5 text-left cursor-pointer"
            @click="openDrill('1年内到期需续展资产', exp365Assets)"
          >
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73]">
              <span>1 年内到期与续展官费</span>
              <span class="w-1.5 h-1.5 rounded-full bg-[#FF9500]"></span>
            </div>
            <div class="text-[28px] font-semibold text-[#111111] mt-2 num-tabular">{{ exp365Assets.length }} 件</div>
            <div class="text-[12px] text-[#B54708] mt-1 num-tabular">
              预估官费 ¥{{ formatAmount(exp365FeeEst) }}（450元/件）
            </div>
          </button>

          <button
            type="button"
            class="apple-card apple-card-hover p-5 text-left cursor-pointer"
            @click="openDrill('撤三高危与临满三年资产', nonuseHighRiskAssets.concat(soonThreeYrAssets))"
          >
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73]">
              <span>撤三高危与临期商标</span>
              <span class="w-1.5 h-1.5 rounded-full bg-[#FF3B30]"></span>
            </div>
            <div class="text-[28px] font-semibold text-[#B42318] mt-2 num-tabular">{{ nonuseHighRiskAssets.length }} 件</div>
            <div class="text-[12px] text-[#6E6E73] mt-1 num-tabular">
              已满 3 年待固证 · 近 1 年将满三年 {{ soonThreeYrAssets.length }} 件
            </div>
          </button>

          <button
            type="button"
            class="apple-card apple-card-hover p-5 text-left cursor-pointer"
            @click="switchTopic('entity')"
          >
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73]">
              <span>主体与法域覆盖度</span>
              <span class="w-1.5 h-1.5 rounded-full bg-[#007AFF]"></span>
            </div>
            <div class="text-[28px] font-semibold text-[#111111] mt-2 num-tabular">{{ entityCrossTable.length }} 家</div>
            <div class="text-[12px] text-[#6E6E73] mt-1 num-tabular">
              覆盖 {{ regionBreakdown.length }} 个法域 · 境外 {{ overseasCount }} 件
            </div>
          </button>
        </div>

        <!-- ECharts Row 1 -->
        <SplitRow storage-key="ip_ana_row1" :default-left="64" :min-left="34" :max-left="75">
          <template #left>
            <div class="h-full apple-card p-6">
              <h2 class="text-[15px] font-semibold text-[#111111] mb-3">历年申请与注册趋势</h2>
              <div ref="trendEl" class="w-full h-[280px]"></div>
            </div>
          </template>
          <template #right>
            <div class="h-full apple-card p-6">
              <h2 class="text-[15px] font-semibold text-[#111111] mb-3">法律状态分布</h2>
              <div ref="statusEl" class="w-full h-[280px]"></div>
            </div>
          </template>
        </SplitRow>

        <!-- Row 2: Owner Concentration Top 10 + Core Brand Depth Top 10 -->
        <SplitRow storage-key="ip_ana_row2" :default-left="50" :min-left="32" :max-left="68">
          <template #left>
            <div class="h-full apple-card p-6">
              <div class="flex items-center justify-between mb-3">
                <h2 class="text-[15px] font-semibold text-[#111111]">权利主体集中度 Top 10</h2>
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline whitespace-nowrap cursor-pointer" @click="switchTopic('entity')">全部主体</button>
              </div>
              <div class="space-y-3">
                <button
                  v-for="row in ownerStackedTop10"
                  :key="row.name"
                  type="button"
                  class="w-full text-left group cursor-pointer"
                  @click="openDrill(`主体资产：${row.name}`, row.rows)"
                >
                  <div class="flex items-center justify-between text-[12.5px] mb-1">
                    <span class="font-medium text-[#111111] group-hover:text-[#007AFF] truncate max-w-[65%]">{{ row.name }}</span>
                    <span class="text-[#6E6E73] num-tabular whitespace-nowrap">
                      {{ row.total }} 件（确权 {{ row.granted }} / 在审 {{ row.pending }} / 驳回 {{ row.rejected }}）
                    </span>
                  </div>
                  <div class="h-2.5 rounded-full bg-[#F2F2F7] overflow-hidden flex">
                    <div class="h-full bg-[#34C759]" :style="{ width: `${(row.granted / maxOwnerTotal) * 100}%` }"></div>
                    <div class="h-full bg-[#007AFF]" :style="{ width: `${(row.pending / maxOwnerTotal) * 100}%` }"></div>
                    <div class="h-full bg-[#FF3B30]" :style="{ width: `${(row.rejected / maxOwnerTotal) * 100}%` }"></div>
                  </div>
                </button>
              </div>
            </div>
          </template>

          <template #right>
            <div class="h-full apple-card p-6">
              <div class="flex items-center justify-between mb-3">
                <h2 class="text-[15px] font-semibold text-[#111111]">核心品牌保护深度 Top 10</h2>
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline whitespace-nowrap cursor-pointer" @click="switchTopic('trademark')">查看 45 类分布</button>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full text-left border-collapse text-[12.5px]">
                  <thead>
                    <tr class="border-b border-[#EFEFF4] text-[#8E8E93]">
                      <th class="py-2 pr-2 whitespace-nowrap">核心品牌</th>
                      <th class="py-2 px-2 text-right whitespace-nowrap">件数</th>
                      <th class="py-2 px-2 text-right whitespace-nowrap">已注册</th>
                      <th class="py-2 px-2 text-right whitespace-nowrap">确权率</th>
                      <th class="py-2 px-2 text-right whitespace-nowrap">覆盖类数</th>
                      <th class="py-2 pl-2 text-right whitespace-nowrap">撤三风险</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-[#F2F2F7]">
                    <tr
                      v-for="b in brandRanking.slice(0, 10)"
                      :key="b.brand"
                      class="hover:bg-[#F9FAFB] cursor-pointer"
                      @click="openDrill(`品牌家族：${b.brand}`, b.rows)"
                    >
                      <td class="py-2 pr-2 font-medium text-[#111111] truncate max-w-[140px]">{{ b.brand }}</td>
                      <td class="py-2 px-2 text-right num-tabular">{{ b.total }}</td>
                      <td class="py-2 px-2 text-right num-tabular text-[#067647]">{{ b.reg }}</td>
                      <td class="py-2 px-2 text-right num-tabular">{{ b.grantRate }}%</td>
                      <td class="py-2 px-2 text-right num-tabular">{{ b.regClasses }} / {{ b.allClasses }}</td>
                      <td class="py-2 pl-2 text-right num-tabular" :class="b.nonuse ? 'text-[#B42318] font-medium' : 'text-[#8E8E93]'">{{ b.nonuse }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </SplitRow>
      </div>

      <!-- TOPIC 2: Trademark 45 Nice Class Matrix & Brand Ranking -->
      <div v-show="activeTopic === 'trademark'" class="space-y-5 print:hidden">
        <div class="apple-card p-6 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex items-baseline gap-3">
              <h2 class="text-[15px] font-semibold text-[#111111]">商标 1–45 类覆盖矩阵</h2>
              <span class="text-[12px] text-[#8E8E93] num-tabular">
                确权 {{ nice45Summary.granted }} 类 · 在审 {{ nice45Summary.pending }} 类 · 全驳 {{ nice45Summary.rejected }} 类
              </span>
            </div>
            <div class="flex items-center gap-3 text-[11.5px] text-[#6E6E73]">
              <span class="inline-flex items-center gap-1"><i class="w-2.5 h-2.5 rounded-sm bg-[#ECFDF3] border border-[#ABEFC6]"></i>已确权</span>
              <span class="inline-flex items-center gap-1"><i class="w-2.5 h-2.5 rounded-sm bg-[#EFF6FF] border border-[#BFDBFE]"></i>在审</span>
              <span class="inline-flex items-center gap-1"><i class="w-2.5 h-2.5 rounded-sm bg-[#FEF3F2] border border-[#FECDCA]"></i>全驳回</span>
              <span class="inline-flex items-center gap-1"><i class="w-2.5 h-2.5 rounded-sm bg-[#F9FAFB] border border-[#E5E7EB]"></i>未申请</span>
            </div>
          </div>

          <div class="grid grid-cols-3 sm:grid-cols-5 md:grid-cols-9 gap-2">
            <button
              v-for="c in nice45Matrix"
              :key="c.cls"
              type="button"
              class="p-2.5 rounded-[12px] border text-left transition cursor-pointer press-detent"
              :class="c.state === 'granted' ? 'bg-[#ECFDF3] border-[#ABEFC6]' : c.state === 'pending' ? 'bg-[#EFF6FF] border-[#BFDBFE]' : c.state === 'rejected' ? 'bg-[#FEF3F2] border-[#FECDCA]' : 'bg-[#F9FAFB] border-[#EFEFF4] opacity-70'"
              @click="c.total && openDrill(`第 ${c.cls} 类 ${c.label}`, c.rows)"
            >
              <div class="flex items-center justify-between text-[11.5px] font-semibold num-tabular">
                <span class="text-[#111111]">{{ c.cls }}类</span>
                <span class="text-[#6E6E73]">{{ c.total }}</span>
              </div>
              <div class="text-[11px] text-[#4B5563] truncate mt-0.5">{{ c.label }}</div>
            </button>
          </div>
        </div>

        <div class="apple-card p-6 space-y-4">
          <div class="flex items-center justify-between">
            <h2 class="text-[15px] font-semibold text-[#111111]">核心品牌保护榜</h2>
            <div ref="classEl" class="hidden"></div>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] text-[#6E6E73]">
                  <th class="py-2.5 pl-4 pr-3">核心品牌</th>
                  <th class="py-2.5 px-3 text-right">总件数</th>
                  <th class="py-2.5 px-3 text-right">已注册</th>
                  <th class="py-2.5 px-3 text-right">在审/复审</th>
                  <th class="py-2.5 px-3 text-right">已驳回</th>
                  <th class="py-2.5 px-3 text-right">已结确权率</th>
                  <th class="py-2.5 px-3 text-right">已注册/涉足类数</th>
                  <th class="py-2.5 pl-3 pr-4 text-right">撤三风险</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[#F2F2F7]">
                <tr v-for="b in brandRanking" :key="b.brand" class="hover:bg-[#F8FAFC] cursor-pointer" @click="openDrill(`品牌家族：${b.brand}`, b.rows)">
                  <td class="py-2.5 pl-4 pr-3 font-medium text-[#111111]">{{ b.brand }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular font-medium">{{ b.total }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#067647]">{{ b.reg }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#1D4ED8]">{{ b.pend }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#B42318]">{{ b.rej }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular">{{ b.grantRate }}%</td>
                  <td class="py-2.5 px-3 text-right num-tabular">{{ b.regClasses }} / {{ b.allClasses }}</td>
                  <td class="py-2.5 pl-3 pr-4 text-right num-tabular" :class="b.nonuse ? 'text-[#B42318] font-medium' : 'text-[#8E8E93]'">{{ b.nonuse }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TOPIC 3: Entity Cross Matrix & Jurisdictions -->
      <div v-show="activeTopic === 'entity'" class="space-y-5 print:hidden">
        <div class="apple-card p-6 space-y-4">
          <h2 class="text-[15px] font-semibold text-[#111111]">集团权利主体 × 全类资产交叉矩阵（{{ entityCrossTable.length }} 家主体）</h2>
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-[12.5px]">
              <thead>
                <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[#6E6E73]">
                  <th class="py-2.5 pl-4 pr-3">权利主体</th>
                  <th class="py-2.5 px-2 text-right">有效商标</th>
                  <th class="py-2.5 px-2 text-right">在审商标</th>
                  <th class="py-2.5 px-2 text-right">驳回商标</th>
                  <th class="py-2.5 px-2 text-right">专利</th>
                  <th class="py-2.5 px-2 text-right">作品版权</th>
                  <th class="py-2.5 px-2 text-right">软著</th>
                  <th class="py-2.5 px-2 text-right">域名</th>
                  <th class="py-2.5 px-2 text-right">有效小计</th>
                  <th class="py-2.5 px-2 text-right">总计</th>
                  <th class="py-2.5 pl-2 pr-4 text-right">占比</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[#F2F2F7]">
                <tr v-for="e in entityCrossTable" :key="e.name" class="hover:bg-[#F8FAFC] cursor-pointer" @click="openDrill(`权利主体：${e.name}`, e.rows)">
                  <td class="py-2.5 pl-4 pr-3 font-medium text-[#111111]">{{ e.name }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular text-[#067647]">{{ e.tmReg }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular text-[#1D4ED8]">{{ e.tmPend }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular text-[#B42318]">{{ e.tmRej }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular">{{ e.patent }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular">{{ e.copyright }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular">{{ e.software }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular">{{ e.domain }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular font-medium">{{ e.validSub }}</td>
                  <td class="py-2.5 px-2 text-right num-tabular font-semibold">{{ e.total }}</td>
                  <td class="py-2.5 pl-2 pr-4 text-right num-tabular text-[#6E6E73]">{{ e.share }}%</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="apple-card p-6 space-y-4">
          <h2 class="text-[15px] font-semibold text-[#111111]">境内外法域 / 地区资产分布</h2>
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] text-[#6E6E73]">
                  <th class="py-2.5 pl-4 pr-3">法域 / 地区</th>
                  <th class="py-2.5 px-3 text-right">总件数</th>
                  <th class="py-2.5 px-3 text-right">有效确权</th>
                  <th class="py-2.5 px-3 text-right">在审/复审</th>
                  <th class="py-2.5 px-3 text-right">驳回/失效</th>
                  <th class="py-2.5 pl-3 pr-4">代表性品牌</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[#F2F2F7]">
                <tr v-for="rg in regionBreakdown" :key="rg.region" class="hover:bg-[#F8FAFC] cursor-pointer" @click="openDrill(`法域：${rg.region}`, rg.rows)">
                  <td class="py-2.5 pl-4 pr-3 font-medium text-[#111111]">{{ rg.region }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular font-semibold">{{ rg.total }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#067647]">{{ rg.granted }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#1D4ED8]">{{ rg.pending }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#B42318]">{{ rg.rejected }}</td>
                  <td class="py-2.5 pl-3 pr-4 text-[#6E6E73] truncate max-w-[260px]">{{ rg.topBrands }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TOPIC 4: Agency Scorecard -->
      <div v-show="activeTopic === 'agency'" class="space-y-5 print:hidden">
        <div class="apple-card p-6">
          <h2 class="text-[15px] font-semibold text-[#111111] mb-3">合作代理机构代理量与驳回率双轴对比</h2>
          <div ref="agencyEl" class="w-full h-[300px]"></div>
        </div>
        <div class="apple-card p-6 space-y-4">
          <h2 class="text-[15px] font-semibold text-[#111111]">代理机构效能评分表（共 {{ agencyScorecard.length }} 家）</h2>
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] text-[#6E6E73]">
                  <th class="py-2.5 pl-4 pr-3">代理机构</th>
                  <th class="py-2.5 px-3 text-right">代理总量</th>
                  <th class="py-2.5 px-3 text-right">已确权</th>
                  <th class="py-2.5 px-3 text-right">审理/初审中</th>
                  <th class="py-2.5 px-3 text-right">驳回复审中</th>
                  <th class="py-2.5 px-3 text-right">驳回不复审</th>
                  <th class="py-2.5 px-3 text-right">已结确权率</th>
                  <th class="py-2.5 pl-3 pr-4 text-right">总驳回率</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[#F2F2F7]">
                <tr v-for="ag in agencyScorecard" :key="ag.agency" class="hover:bg-[#F8FAFC] cursor-pointer" @click="openDrill(`代理机构：${ag.agency}`, ag.rows)">
                  <td class="py-2.5 pl-4 pr-3 font-medium text-[#111111]">{{ ag.agency }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular font-semibold">{{ ag.total }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#067647]">{{ ag.granted }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#1D4ED8]">{{ ag.pending }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#B54708]">{{ ag.review }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular text-[#B42318]">{{ ag.rejected }}</td>
                  <td class="py-2.5 px-3 text-right num-tabular">{{ ag.grantRate }}%</td>
                  <td class="py-2.5 pl-3 pr-4 text-right num-tabular" :class="ag.rejectRate >= 25 ? 'text-[#B42318] font-medium' : 'text-[#6E6E73]'">{{ ag.rejectRate }}%</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TOPIC 5: Procedures, Licenses & Fees -->
      <div v-show="activeTopic === 'ops'" class="space-y-5 print:hidden">
        <div class="grid grid-cols-1 xl:grid-cols-12 gap-5">
          <div class="xl:col-span-6 apple-card p-6 space-y-4">
            <h2 class="text-[15px] font-semibold text-[#111111]">官方程序与维权胜诉统计</h2>
            <div class="overflow-x-auto">
              <table class="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] text-[#6E6E73]">
                    <th class="py-2.5 pl-3 pr-2">程序类型</th>
                    <th class="py-2.5 px-2 text-right">总件数</th>
                    <th class="py-2.5 px-2 text-right">我方发起</th>
                    <th class="py-2.5 px-2 text-right">对方发起</th>
                    <th class="py-2.5 px-2 text-right">进行中</th>
                    <th class="py-2.5 pl-2 pr-3 text-right">已结胜诉</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-[#F2F2F7]">
                  <tr v-for="p in procSummary" :key="p.kind">
                    <td class="py-2.5 pl-3 pr-2 font-medium text-[#111111]">{{ p.kind }}</td>
                    <td class="py-2.5 px-2 text-right num-tabular">{{ p.total }}</td>
                    <td class="py-2.5 px-2 text-right num-tabular">{{ p.our }}</td>
                    <td class="py-2.5 px-2 text-right num-tabular">{{ p.opp }}</td>
                    <td class="py-2.5 px-2 text-right num-tabular text-[#007AFF]">{{ p.active }}</td>
                    <td class="py-2.5 pl-2 pr-3 text-right num-tabular text-[#067647]">{{ p.won }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="xl:col-span-6 apple-card p-6">
            <h2 class="text-[15px] font-semibold text-[#111111] mb-3">历年知识产权费用支出走势</h2>
            <div ref="feeEl" class="w-full h-[290px]"></div>
          </div>
        </div>
      </div>

      <!-- TOPIC 6: Risk & Nonuse Audit -->
      <div v-show="activeTopic === 'risk'" class="space-y-5 print:hidden">
        <div class="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <!-- Panel 1: Expired / Grace -->
          <div class="apple-card p-5 space-y-3">
            <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
              <h2 class="text-[14px] font-semibold text-[#B42318]">已届满 / 宽展期核查</h2>
              <span class="text-[12px] text-[#B42318] num-tabular font-medium">{{ expiredAssets.length }} 件</span>
            </div>
            <div class="space-y-2 max-h-[420px] overflow-y-auto">
              <button
                v-for="a in expiredAssets"
                :key="a.id"
                type="button"
                class="w-full p-3 rounded-[12px] bg-[#FEF3F2] border border-[#FECDCA] text-left cursor-pointer"
                @click="$emit('open-asset', a.id)"
              >
                <div class="text-[13px] font-semibold text-[#111111] truncate">{{ a.name }}</div>
                <div class="text-[11.5px] text-[#B42318] num-tabular mt-0.5">
                  {{ a.reg_no || '无号' }} · 到期 {{ formatDate(a.expire_date) }}（已逾期 {{ Math.abs(a.days_to_expire) }} 天）
                </div>
              </button>
              <div v-if="!expiredAssets.length" class="py-10 text-center text-[12.5px] text-[#8E8E93]">暂无已届满资产</div>
            </div>
          </div>

          <!-- Panel 2: Expiring within 365 days -->
          <div class="apple-card p-5 space-y-3">
            <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
              <h2 class="text-[14px] font-semibold text-[#B54708]">365 天内到期续展清单</h2>
              <span class="text-[12px] text-[#B54708] num-tabular font-medium">{{ exp365Assets.length }} 件</span>
            </div>
            <div class="space-y-2 max-h-[420px] overflow-y-auto">
              <button
                v-for="a in exp365Assets"
                :key="a.id"
                type="button"
                class="w-full p-3 rounded-[12px] bg-[#FFFAEB] border border-[#FEDF89] text-left cursor-pointer"
                @click="$emit('open-asset', a.id)"
              >
                <div class="text-[13px] font-semibold text-[#111111] truncate">{{ a.name }}</div>
                <div class="text-[11.5px] text-[#B54708] num-tabular mt-0.5">
                  {{ a.tm_class ? `${a.tm_class}类 · ` : '' }}到期 {{ formatDate(a.expire_date) }}（剩 {{ a.days_to_expire }} 天）
                </div>
              </button>
              <div v-if="!exp365Assets.length" class="py-10 text-center text-[12.5px] text-[#8E8E93]">1 年内暂无到期续展资产</div>
            </div>
          </div>

          <!-- Panel 3: Nonuse Risk -->
          <div class="apple-card p-5 space-y-3">
            <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
              <h2 class="text-[14px] font-semibold text-[#111111]">撤三高危（已满3年待固证）</h2>
              <span class="text-[12px] text-[#B42318] num-tabular font-medium">{{ nonuseHighRiskAssets.length }} 件</span>
            </div>
            <div class="space-y-2 max-h-[420px] overflow-y-auto">
              <button
                v-for="a in nonuseHighRiskAssets"
                :key="a.id"
                type="button"
                class="w-full p-3 rounded-[12px] bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] text-left cursor-pointer"
                @click="$emit('open-asset', a.id)"
              >
                <div class="text-[13px] font-semibold text-[#111111] truncate">{{ a.name }}</div>
                <div class="text-[11.5px] text-[#6E6E73] num-tabular mt-0.5">
                  第 {{ a.tm_class || '—' }} 类 · 满三年 {{ formatDate(a.three_year_date) }} · 证据 {{ a.evidence_count || 0 }} 份
                </div>
              </button>
              <div v-if="!nonuseHighRiskAssets.length" class="py-10 text-center text-[12.5px] text-[#8E8E93]">暂无撤三高危资产</div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- Built-in Drill-down Drawer -->
    <Transition name="drawer-backdrop">
      <div v-if="drill.open" class="fixed inset-0 z-40 bg-black/20 backdrop-blur-[4px] flex justify-end p-3 print:hidden" @click.self="drill.open = false">
        <aside class="w-full max-w-[540px] h-full bg-white border border-[#E5E7EB] rounded-[22px] shadow-2xl flex flex-col overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <div>
              <h3 class="text-[15px] font-semibold text-[#111111]">{{ drill.title }}</h3>
              <p class="text-[12px] text-[#8E8E93] num-tabular">共 {{ drill.rows.length }} 条资产 · 点击任意条目打开完整档案</p>
            </div>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="drill.open = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <div class="flex-1 overflow-y-auto p-4 space-y-2">
            <button
              v-for="item in drill.rows"
              :key="item.id"
              type="button"
              class="w-full p-3.5 rounded-[14px] bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] flex items-center justify-between gap-3 text-left cursor-pointer"
              @click="drill.open = false; $emit('open-asset', item.id)"
            >
              <div class="min-w-0">
                <div class="text-[13.5px] font-medium text-[#111111] truncate">{{ item.name || '未命名' }}</div>
                <div class="text-[11.5px] text-[#6E6E73] num-tabular truncate mt-0.5">
                  {{ assetTypeLabel(item.type) }} {{ item.tm_class ? `· 第${item.tm_class}类` : '' }} · {{ item.reg_no || '无号' }} · {{ item.owner || '—' }}
                </div>
              </div>
              <span class="shrink-0 px-2.5 py-0.5 rounded-full text-[11px] font-medium border" :class="statusPillClass(item.status)">
                {{ item.status || '未知' }}
              </span>
            </button>
          </div>
        </aside>
      </div>
    </Transition>

    <!-- Hidden containers kept for ECharts PPT/PDF image capture compatibility -->
    <div class="hidden">
      <div ref="ownerChartEl" class="w-[560px] h-[300px]"></div>
      <div ref="classChartEl" class="w-[560px] h-[300px]"></div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import echarts from '../utils/echarts';
import { FileText, Loader2, Presentation, X } from 'lucide-vue-next';
import { apiFetch, assetTypeLabel, authState, cacheEpoch, cachedStatsFetch, deadlineKindLabel, formatDate, notify, statusPillClass } from '../api/client';
import { buildExecutiveInsights, exportAnalyticsPptx } from '../utils/exportAnalyticsReport';
import { buildWatermarkHtml, buildWatermarkStyle, printHtmlViaIframe } from '../utils/printA4';
import SplitRow from '../components/SplitRow.vue';

defineEmits(['open-asset']);

const loading = ref(true);
const exportingPpt = ref(false);
const exportingPdf = ref(false);
const stats = ref(null);
const bundle = ref(null);
const deadlines = ref([]);
const activeTopic = ref('overview');

const slicer = reactive({ type: '', owner: '', region: '', bucket: '' });
const drill = reactive({ open: false, title: '', rows: [] });

const topicTabs = [
  { key: 'overview', label: '总览洞察' },
  { key: 'trademark', label: '45类与品牌' },
  { key: 'entity', label: '主体与法域' },
  { key: 'agency', label: '代理机构' },
  { key: 'ops', label: '程序与费用' },
  { key: 'risk', label: '风险与撤三' },
];

const trendEl = ref(null);
const statusEl = ref(null);
const agencyEl = ref(null);
const feeEl = ref(null);
const ownerChartEl = ref(null);
const classChartEl = ref(null);

const chartMap = { trend: null, status: null, owner: null, niceClass: null, agency: null, fees: null };
const printImages = reactive({ trend: '', status: '', owner: '', niceClass: '', agency: '', fees: '' });
let resizeObs = null;

const FONT_FAMILY = "'Inter', 'Noto Sans SC', -apple-system, sans-serif";
const APPLE_COLORS = ['#4F46E5', '#2563EB', '#10B981', '#F59E0B', '#EC4899', '#06B6D4', '#8B5CF6'];

const assetTypes = computed(() => authState.meta?.asset_types || { trademark: '商标', patent: '专利', copyright: '作品著作权', software: '软件著作权', domain: '域名' });
const niceClasses = computed(() => authState.meta?.nice_classes || {});
const rawAssets = computed(() => bundle.value?.assets || []);
const todayCn = computed(() => {
  const d = new Date();
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`;
});

function classifyStatus(a) {
  const st = String(a?.status || '');
  if (/驳回不复审|已驳回|无效|注销|撤销|过期|终止|已失效|未备案/.test(st)) return 'rejected';
  if (/驳回复审|申请中|初审|待审|异议中|实质审查|受理/.test(st)) return 'pending';
  return 'granted';
}

const uniqueOwners = computed(() => [...new Set(rawAssets.value.map((a) => a.owner || a.applicant || '未填写'))].sort());
const uniqueRegions = computed(() => [...new Set(rawAssets.value.map((a) => a.region || '中国大陆'))].sort());
const hasSlicer = computed(() => Boolean(slicer.type || slicer.owner || slicer.region || slicer.bucket));

function resetSlicer() {
  slicer.type = '';
  slicer.owner = '';
  slicer.region = '';
  slicer.bucket = '';
}

const filteredAssets = computed(() =>
  rawAssets.value.filter((a) => {
    if (slicer.type && a.type !== slicer.type) return false;
    if (slicer.owner && (a.owner || a.applicant || '未填写') !== slicer.owner) return false;
    if (slicer.region && (a.region || '中国大陆') !== slicer.region) return false;
    if (slicer.bucket && classifyStatus(a) !== slicer.bucket) return false;
    return true;
  })
);

const filteredTms = computed(() => filteredAssets.value.filter((a) => a.type === 'trademark'));
const tmGrantedCount = computed(() => filteredTms.value.filter((a) => classifyStatus(a) === 'granted').length);
const tmPendingCount = computed(() => filteredTms.value.filter((a) => classifyStatus(a) === 'pending').length);
const tmRejectedCount = computed(() => filteredTms.value.filter((a) => classifyStatus(a) === 'rejected').length);
const tmGrantRate = computed(() => {
  const closed = tmGrantedCount.value + tmRejectedCount.value;
  return closed ? Math.round((tmGrantedCount.value / closed) * 100) : 0;
});

const exp365Assets = computed(() =>
  filteredAssets.value.filter((a) => a.days_to_expire != null && a.days_to_expire >= 0 && a.days_to_expire <= 365).sort((x, y) => x.days_to_expire - y.days_to_expire)
);
const exp365FeeEst = computed(() => exp365Assets.value.filter((a) => a.type === 'trademark').length * 450);
const expiredAssets = computed(() =>
  filteredAssets.value.filter((a) => a.days_to_expire != null && a.days_to_expire < 0).sort((x, y) => x.days_to_expire - y.days_to_expire)
);
const nonuseHighRiskAssets = computed(() => filteredTms.value.filter((a) => a.nonuse_risk));
const soonThreeYrAssets = computed(() => {
  const todayStr = new Date().toISOString().slice(0, 10);
  const nextYr = new Date(Date.now() + 365 * 86400000).toISOString().slice(0, 10);
  return filteredTms.value.filter((a) => !a.nonuse_risk && a.three_year_date && a.three_year_date >= todayStr && a.three_year_date <= nextYr);
});

const overseasCount = computed(() => filteredAssets.value.filter((a) => a.region && !/中国大陆|内地/.test(a.region)).length);

// Owner stacked top 10
const ownerStackedTop10 = computed(() => {
  const map = new Map();
  for (const a of filteredAssets.value) {
    const ow = a.owner || a.applicant || '未填写';
    if (!map.has(ow)) map.set(ow, { name: ow, total: 0, granted: 0, pending: 0, rejected: 0, rows: [] });
    const rec = map.get(ow);
    rec.total += 1;
    rec[classifyStatus(a)] += 1;
    rec.rows.push(a);
  }
  return [...map.values()].sort((a, b) => b.total - a.total).slice(0, 10);
});
const maxOwnerTotal = computed(() => Math.max(1, ownerStackedTop10.value[0]?.total || 1));

// Brand ranking
const brandRanking = computed(() => {
  const map = new Map();
  for (const a of filteredTms.value) {
    const b = (a.name || '未命名').trim();
    if (!map.has(b)) map.set(b, { brand: b, total: 0, reg: 0, pend: 0, rej: 0, nonuse: 0, allCls: new Set(), regCls: new Set(), rows: [] });
    const r = map.get(b);
    r.total += 1;
    r.rows.push(a);
    const st = classifyStatus(a);
    if (st === 'granted') {
      r.reg += 1;
      if (a.tm_class) r.regCls.add(a.tm_class);
    } else if (st === 'pending') r.pend += 1;
    else r.rej += 1;
    if (a.tm_class) r.allCls.add(a.tm_class);
    if (a.nonuse_risk) r.nonuse += 1;
  }
  return [...map.values()]
    .map((r) => ({
      ...r,
      allClasses: r.allCls.size,
      regClasses: r.regCls.size,
      grantRate: r.reg + r.rej ? Math.round((r.reg / (r.reg + r.rej)) * 100) : 0,
    }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 25);
});

// 1-45 Nice Class Matrix
const nice45Matrix = computed(() => {
  const buckets = new Map();
  for (let i = 1; i <= 45; i++) {
    buckets.set(i, { cls: i, label: niceClasses.value[i] || `第${i}类`, total: 0, granted: 0, pending: 0, rejected: 0, rows: [] });
  }
  for (const a of filteredTms.value) {
    const c = Number(a.tm_class);
    if (c >= 1 && c <= 45) {
      const b = buckets.get(c);
      b.total += 1;
      b[classifyStatus(a)] += 1;
      b.rows.push(a);
    }
  }
  return [...buckets.values()].map((b) => ({
    ...b,
    state: b.granted > 0 ? 'granted' : b.pending > 0 ? 'pending' : b.rejected > 0 ? 'rejected' : 'empty',
  }));
});
const nice45Summary = computed(() => {
  const res = { granted: 0, pending: 0, rejected: 0, empty: 0 };
  nice45Matrix.value.forEach((c) => { res[c.state] += 1; });
  return res;
});

// Entity Cross Matrix
const entityCrossTable = computed(() => {
  const map = new Map();
  const totAll = filteredAssets.value.length || 1;
  for (const a of filteredAssets.value) {
    const ow = a.owner || a.applicant || '未填写';
    if (!map.has(ow)) {
      map.set(ow, { name: ow, tmReg: 0, tmPend: 0, tmRej: 0, patent: 0, copyright: 0, software: 0, domain: 0, validSub: 0, total: 0, rows: [] });
    }
    const r = map.get(ow);
    r.total += 1;
    r.rows.push(a);
    const st = classifyStatus(a);
    if (a.type === 'trademark') {
      if (st === 'granted') { r.tmReg += 1; r.validSub += 1; }
      else if (st === 'pending') r.tmPend += 1;
      else r.tmRej += 1;
    } else {
      if (a.type in r) r[a.type] += 1;
      if (st === 'granted') r.validSub += 1;
    }
  }
  return [...map.values()]
    .map((r) => ({ ...r, share: Math.round((r.total / totAll) * 1000) / 10 }))
    .sort((a, b) => b.total - a.total);
});

// Region breakdown
const regionBreakdown = computed(() => {
  const map = new Map();
  for (const a of filteredAssets.value) {
    const rg = a.region || '中国大陆';
    if (!map.has(rg)) map.set(rg, { region: rg, total: 0, granted: 0, pending: 0, rejected: 0, brands: new Map(), rows: [] });
    const r = map.get(rg);
    r.total += 1;
    r[classifyStatus(a)] += 1;
    r.rows.push(a);
    if (a.name) r.brands.set(a.name, (r.brands.get(a.name) || 0) + 1);
  }
  return [...map.values()]
    .map((r) => ({
      ...r,
      topBrands: [...r.brands.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map((x) => x[0]).join('、') || '—',
    }))
    .sort((a, b) => b.total - a.total);
});

// Agency scorecard
const agencyScorecard = computed(() => {
  const map = new Map();
  for (const a of filteredAssets.value) {
    const ag = (a.agency || '').trim() || '未填写/自办';
    if (!map.has(ag)) map.set(ag, { agency: ag, total: 0, granted: 0, pending: 0, review: 0, rejected: 0, rows: [] });
    const r = map.get(ag);
    r.total += 1;
    r.rows.push(a);
    const stStr = String(a.status || '');
    const cls = classifyStatus(a);
    if (/驳回复审/.test(stStr)) r.review += 1;
    else if (cls === 'granted') r.granted += 1;
    else if (cls === 'pending') r.pending += 1;
    else r.rejected += 1;
  }
  return [...map.values()]
    .map((r) => {
      const closed = r.granted + r.rejected;
      return {
        ...r,
        grantRate: closed ? Math.round((r.granted / closed) * 100) : 0,
        rejectRate: r.total ? Math.round(((r.review + r.rejected) / r.total) * 100) : 0,
      };
    })
    .sort((a, b) => b.total - a.total);
});

// Procedures summary
const procSummary = computed(() => {
  const map = new Map();
  for (const p of bundle.value?.procedures || []) {
    const k = p.kind || '其他';
    if (!map.has(k)) map.set(k, { kind: k, total: 0, our: 0, opp: 0, active: 0, won: 0 });
    const r = map.get(k);
    r.total += 1;
    if (p.direction === '我方发起') r.our += 1;
    else if (p.direction === '对方发起') r.opp += 1;
    if (p.status !== '已结案') r.active += 1;
    else if (['成功', '部分支持', '和解'].includes(p.result)) r.won += 1;
  }
  return [...map.values()].sort((a, b) => b.total - a.total);
});

const insights = computed(() => buildExecutiveInsights(stats.value, deadlines.value));

function openDrill(title, rows) {
  drill.title = title;
  drill.rows = rows || [];
  drill.open = true;
}

function formatAmount(v) {
  return Number(v || 0).toLocaleString('zh-CN', { maximumFractionDigits: 0 });
}

function initOrGetChart(key, el) {
  if (!el) return null;
  if (chartMap[key] && !chartMap[key].isDisposed()) return chartMap[key];
  const inst = echarts.init(el, null, { renderer: 'canvas', devicePixelRatio: Math.max(window.devicePixelRatio || 1, 2) });
  chartMap[key] = inst;
  return inst;
}

function renderAllCharts() {
  const s = stats.value;
  const assets = filteredAssets.value;

  const cTrend = initOrGetChart('trend', trendEl.value);
  if (cTrend) {
    const byYear = {};
    for (const a of assets) {
      const y = String(a.apply_date || '').slice(0, 4);
      if (/^\d{4}$/.test(y) && Number(y) >= 2010 && Number(y) <= 2030) {
        if (!byYear[y]) byYear[y] = { apply: 0, reg: 0 };
        byYear[y].apply += 1;
        if (a.reg_date || a.grant_date) byYear[y].reg += 1;
      }
    }
    const years = Object.keys(byYear).sort();
    cTrend.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      tooltip: { trigger: 'axis', backgroundColor: 'rgba(29,29,31,0.92)', borderWidth: 0, textStyle: { color: '#FFFFFF', fontSize: 12 } },
      legend: { top: 0, right: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#6E6E73', fontSize: 12 } },
      grid: { left: 38, right: 16, top: 34, bottom: 26 },
      xAxis: { type: 'category', data: years, axisLine: { lineStyle: { color: '#E5E7EB' } }, axisLabel: { color: '#6E6E73', fontSize: 11.5 } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F2F2F7', type: 'dashed' } }, axisLabel: { color: '#8E8E93', fontSize: 11.5 } },
      series: [
        {
          name: '年度申请量',
          type: 'line',
          smooth: 0.35,
          symbolSize: 6,
          data: years.map((y) => byYear[y].apply),
          itemStyle: { color: '#007AFF' },
          lineStyle: { width: 2.5, color: '#007AFF' },
          areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(0,122,255,0.22)' }, { offset: 1, color: 'rgba(0,122,255,0.01)' }]) },
        },
        {
          name: '已核准注册',
          type: 'line',
          smooth: 0.35,
          symbolSize: 6,
          data: years.map((y) => byYear[y].reg),
          itemStyle: { color: '#34C759' },
          lineStyle: { width: 2, color: '#34C759' },
        },
      ],
    });
  }

  const cStatus = initOrGetChart('status', statusEl.value);
  if (cStatus) {
    const stMap = {};
    assets.forEach((a) => {
      const k = a.status || '未填写';
      stMap[k] = (stMap[k] || 0) + 1;
    });
    const entries = Object.entries(stMap).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name, value]) => ({ name, value }));
    cStatus.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      color: APPLE_COLORS,
      tooltip: { trigger: 'item', backgroundColor: 'rgba(29,29,31,0.92)', borderWidth: 0, textStyle: { color: '#FFFFFF', fontSize: 12 }, formatter: '{b}: {c} 件 ({d}%)' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#6E6E73', fontSize: 11 } },
      series: [{ type: 'pie', radius: ['50%', '74%'], center: ['50%', '42%'], itemStyle: { borderRadius: 6, borderColor: '#FFFFFF', borderWidth: 2 }, label: { show: false }, data: entries }],
    });
  }

  const cAgency = initOrGetChart('agency', agencyEl.value);
  if (cAgency) {
    const topAg = agencyScorecard.value.filter((a) => a.agency !== '未填写/自办').slice(0, 8);
    cAgency.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      tooltip: { trigger: 'axis', backgroundColor: 'rgba(29,29,31,0.92)', borderWidth: 0, textStyle: { color: '#FFFFFF', fontSize: 12 } },
      legend: { top: 0, right: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#6E6E73', fontSize: 11.5 } },
      grid: { left: 36, right: 44, top: 36, bottom: 40 },
      xAxis: {
        type: 'category',
        data: topAg.map((a) => (a.agency.length > 6 ? `${a.agency.slice(0, 6)}…` : a.agency)),
        axisLine: { lineStyle: { color: '#E5E7EB' } },
        axisLabel: { color: '#6E6E73', fontSize: 11, rotate: 15 },
      },
      yAxis: [
        { type: 'value', name: '件数', splitLine: { lineStyle: { color: '#F2F2F7', type: 'dashed' } }, axisLabel: { color: '#8E8E93', fontSize: 11 } },
        { type: 'value', name: '驳回率%', splitLine: { show: false }, axisLabel: { color: '#8E8E93', fontSize: 11, formatter: '{value}%' } },
      ],
      series: [
        { name: '代理件量', type: 'bar', barWidth: 18, data: topAg.map((a) => a.total), itemStyle: { color: '#111111', borderRadius: [6, 6, 0, 0] } },
        { name: '驳回率%', type: 'line', yAxisIndex: 1, smooth: 0.3, symbolSize: 6, data: topAg.map((a) => a.rejectRate), itemStyle: { color: '#FF9500' }, lineStyle: { width: 2, color: '#FF9500' } },
      ],
    });
  }

  const cFee = initOrGetChart('fees', feeEl.value);
  if (cFee) {
    const fRows = (s?.fees_by_year || []).filter((x) => x.year && x.year !== '未填年份');
    cFee.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      tooltip: { trigger: 'axis', backgroundColor: 'rgba(29,29,31,0.92)', borderWidth: 0, textStyle: { color: '#FFFFFF', fontSize: 12 }, valueFormatter: (v) => `¥${Number(v).toLocaleString('zh-CN')}` },
      grid: { left: 52, right: 16, top: 20, bottom: 28 },
      xAxis: { type: 'category', data: fRows.map((r) => r.year), axisLine: { lineStyle: { color: '#E5E7EB' } }, axisLabel: { color: '#6E6E73', fontSize: 11.5 } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F2F2F7', type: 'dashed' } }, axisLabel: { color: '#8E8E93', fontSize: 11 } },
      series: [
        {
          name: '年度费用',
          type: 'bar',
          barWidth: 24,
          data: fRows.map((r) => r.amount),
          itemStyle: { borderRadius: [7, 7, 0, 0], color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#32ADE6' }, { offset: 1, color: '#93C5FD' }]) },
          label: { show: true, position: 'top', color: '#6E6E73', fontSize: 11, formatter: (p) => `¥${Math.round(p.value / 1000)}k` },
        },
      ],
    });
  }

  // Hidden helper charts for PPT/PDF export
  const cOwner = initOrGetChart('owner', ownerChartEl.value);
  if (cOwner) {
    const topOwners = (s?.by_owner || []).slice(0, 8).reverse();
    cOwner.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      grid: { left: 12, right: 36, top: 10, bottom: 16, containLabel: true },
      xAxis: { type: 'value', splitLine: { lineStyle: { color: '#F2F2F7', type: 'dashed' } } },
      yAxis: { type: 'category', data: topOwners.map((o) => (o.name.length > 14 ? `${o.name.slice(0, 14)}…` : o.name)) },
      series: [{ type: 'bar', barWidth: 14, data: topOwners.map((o) => o.count), itemStyle: { color: '#111111', borderRadius: [0, 7, 7, 0] }, label: { show: true, position: 'right' } }],
    });
  }

  const cCls = initOrGetChart('niceClass', classChartEl.value);
  if (cCls) {
    const topCls = (s?.tm_by_class || []).slice(0, 10);
    cCls.setOption({
      textStyle: { fontFamily: FONT_FAMILY },
      grid: { left: 32, right: 16, top: 18, bottom: 32 },
      xAxis: { type: 'category', data: topCls.map((c) => `${c.tm_class}类`) },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#F2F2F7', type: 'dashed' } } },
      series: [{ type: 'bar', barWidth: 20, data: topCls.map((c) => c.count), itemStyle: { borderRadius: [7, 7, 0, 0], color: '#007AFF' }, label: { show: true, position: 'top' } }],
    });
  }
}

async function switchTopic(key) {
  activeTopic.value = key;
  await nextTick();
  renderAllCharts();
  Object.values(chartMap).forEach((c) => c && !c.isDisposed() && c.resize());
}

function captureChartImages() {
  renderAllCharts();
  const out = {};
  Object.entries(chartMap).forEach(([key, inst]) => {
    if (inst && !inst.isDisposed()) {
      out[key] = inst.getDataURL({ type: 'png', pixelRatio: 3, backgroundColor: '#FFFFFF' });
    }
  });
  return out;
}

async function handleExportPpt() {
  if (!stats.value || exportingPpt.value) return;
  exportingPpt.value = true;
  try {
    const fname = await exportAnalyticsPptx({ stats: stats.value, deadlines: deadlines.value, chartImages: captureChartImages() });
    notify(`已生成并下载 ${fname}`, 'success');
  } catch (err) {
    notify(err?.message || 'PPT 生成失败', 'error');
  } finally {
    exportingPpt.value = false;
  }
}

function escHtml(v) {
  return String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

async function handleExportPdf() {
  if (!stats.value || exportingPdf.value) return;
  exportingPdf.value = true;
  try {
    const imgs = captureChartImages();
    const opName = authState.user?.display_name || '内部法务人员';
    const insHtml = insights.value.map((ins) => `
      <div class="card">
        <div class="card-t">${escHtml(ins.title)}</div>
        <div class="card-b">${escHtml(ins.body)}</div>
      </div>
    `).join('');
    const dlRows = (deadlines.value || []).slice(0, 15).map((d, idx) => {
      const days = Number(d.days_left ?? 0);
      const cls = days < 0 ? 'red' : days <= 30 ? 'amb' : '';
      const txt = days < 0 ? `已逾期 ${Math.abs(days)} 天` : `剩余 ${days} 天`;
      return `<tr>
        <td class="c">${idx + 1}</td>
        <td><strong>${escHtml(d.asset_name || d.title || '未命名事项')}</strong></td>
        <td>${escHtml(deadlineKindLabel(d.kind))}</td>
        <td class="c num">${escHtml(formatDate(d.date || d.due_date))}</td>
        <td class="r num ${cls}">${txt}</td>
      </tr>`;
    }).join('');

    const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>知识产权数据分析报告</title>
  <style>
    @page { size: A4 landscape; margin: 0; }
    * { box-sizing: border-box; }
    body { font-family: "Microsoft YaHei", "PingFang SC", sans-serif; color: #111111; margin: 0; font-size: 11px; line-height: 1.5; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .page { padding: 12mm 14mm; break-after: page; page-break-after: always; }
    .page:last-child { break-after: auto; page-break-after: auto; }
    .head { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1.5px solid #111111; padding-bottom: 6px; margin-bottom: 12px; }
    .head h1 { font-size: 17px; margin: 0; font-weight: 700; }
    .meta { font-size: 10.5px; color: #52525B; }
    .grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 12px; }
    .grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 12px; }
    .grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .grid84 { display: grid; grid-template-columns: 2fr 1fr; gap: 12px; }
    .kpi, .card, .chart-box { border: 1px solid #E4E4E7; border-radius: 10px; padding: 10px 12px; background: #FFFFFF; }
    .kpi { background: #FAFAFA; }
    .kpi .k { font-size: 10.5px; color: #71717A; }
    .kpi .v { font-size: 20px; font-weight: 700; margin-top: 3px; font-variant-numeric: tabular-nums; }
    .card-t { font-size: 11.5px; font-weight: 700; margin-bottom: 4px; }
    .card-b { font-size: 10.5px; color: #3F3F46; }
    .chart-box h3 { font-size: 12px; margin: 0 0 6px; }
    .chart-box img { width: 100%; height: 220px; object-fit: contain; }
    .chart-box.tall img { height: 390px; }
    table { width: 100%; border-collapse: collapse; font-size: 11px; }
    th, td { border-bottom: 1px solid #E4E4E7; padding: 6px 8px; text-align: left; }
    th { background: #4F46E5; color: #FFFFFF; font-weight: 600; }
    .c { text-align: center; } .r { text-align: right; } .num { font-variant-numeric: tabular-nums; }
    .red { color: #B42318; font-weight: 600; } .amb { color: #B54708; font-weight: 600; }
    ${buildWatermarkStyle()}
  </style>
</head>
<body>
  ${buildWatermarkHtml(opName)}
  <section class="page">
    <div class="head">
      <h1>知识产权资产与风控数据分析报告</h1>
      <div class="meta">基准日：${escHtml(todayCn)} · 导出人：${escHtml(opName)} · 内部保密文件 严禁外传 · 第 1/4 页</div>
    </div>
    <div class="grid4">
      <div class="kpi"><div class="k">纳管知识产权总量</div><div class="v">${stats.value?.total ?? 0}</div></div>
      <div class="kpi"><div class="k">已结商标确权率</div><div class="v" style="color:#067647">${tmGrantRate.value}%</div></div>
      <div class="kpi"><div class="k">撤三高危资产</div><div class="v" style="color:#B42318">${nonuseHighRiskAssets.value.length}</div></div>
      <div class="kpi"><div class="k">累计官费与代理费</div><div class="v">¥${escHtml(formatAmount(stats.value?.fees_total))}</div></div>
    </div>
    <div class="grid3">${insHtml}</div>
    <div class="grid84">
      <div class="chart-box"><h3>历年申请与注册趋势</h3>${imgs.trend ? `<img src="${imgs.trend}" />` : ''}</div>
      <div class="chart-box"><h3>商标状态分布</h3>${imgs.status ? `<img src="${imgs.status}" />` : ''}</div>
    </div>
  </section>
  <section class="page">
    <div class="head"><h1>权利主体集中度与核心品类覆盖</h1><div class="meta">导出人：${escHtml(opName)} · 第 2/4 页</div></div>
    <div class="grid2">
      <div class="chart-box tall"><h3>权利主体集中度 Top 10</h3>${imgs.owner ? `<img src="${imgs.owner}" />` : ''}</div>
      <div class="chart-box tall"><h3>商标核心尼斯分类 Top 10</h3>${imgs.niceClass ? `<img src="${imgs.niceClass}" />` : ''}</div>
    </div>
  </section>
  <section class="page">
    <div class="head"><h1>代理机构效能与年度费用投入</h1><div class="meta">导出人：${escHtml(opName)} · 第 3/4 页</div></div>
    <div class="grid2">
      <div class="chart-box tall"><h3>代理机构代理量与驳回率对比</h3>${imgs.agency ? `<img src="${imgs.agency}" />` : ''}</div>
      <div class="chart-box tall"><h3>历年知识产权费用走势</h3>${imgs.fees ? `<img src="${imgs.fees}" />` : ''}</div>
    </div>
  </section>
  <section class="page">
    <div class="head"><h1>近期官期与风险预警清单（未来 180 天）</h1><div class="meta">导出人：${escHtml(opName)} · 第 4/4 页</div></div>
    <table>
      <thead><tr><th class="c" style="width:54px">序号</th><th>资产 / 事项名称</th><th style="width:140px">官期类型</th><th class="c" style="width:110px">到期日</th><th class="r" style="width:110px">紧急度</th></tr></thead>
      <tbody>${dlRows || '<tr><td colspan="5" class="c">未来 180 天内暂无预警事项</td></tr>'}</tbody>
    </table>
  </section>
</body>
</html>`;
    printHtmlViaIframe(html);
  } catch (err) {
    notify(err?.message || 'PDF 报告生成失败', 'error');
  } finally {
    exportingPdf.value = false;
  }
}

watch(filteredAssets, () => {
  if (!loading.value) nextTick(renderAllCharts);
});

let seenEpoch = cacheEpoch.value;

async function reloadAnalyticsData() {
  const [s, b, d] = await Promise.all([
    apiFetch('/api/stats'),
    apiFetch('/api/analytics-bundle'),
    apiFetch('/api/deadlines', { params: { days: 180 } }),
  ]);
  stats.value = s;
  bundle.value = b;
  deadlines.value = d?.rows || [];
  await nextTick();
  requestAnimationFrame(renderAllCharts);
}

onMounted(async () => {
  loading.value = true;
  try {
    const [s, b, d] = await Promise.all([
      cachedStatsFetch('ip:stats', () => apiFetch('/api/stats')),
      cachedStatsFetch('ip:bundle', () => apiFetch('/api/analytics-bundle')),
      cachedStatsFetch('ip:deadlines180', () => apiFetch('/api/deadlines', { params: { days: 180 } })),
    ]);
    stats.value = s;
    bundle.value = b;
    deadlines.value = d?.rows || [];
  } finally {
    loading.value = false;
  }
  await nextTick();
  requestAnimationFrame(renderAllCharts);

  resizeObs = new ResizeObserver(() => {
    Object.values(chartMap).forEach((c) => c && !c.isDisposed() && c.resize());
  });
  [trendEl.value, statusEl.value, agencyEl.value, feeEl.value].forEach((el) => el && resizeObs.observe(el));
});

onActivated(() => {
  requestAnimationFrame(() => Object.values(chartMap).forEach((c) => c && !c.isDisposed() && c.resize()));
  if (seenEpoch !== cacheEpoch.value) {
    seenEpoch = cacheEpoch.value;
    reloadAnalyticsData().catch(() => {});
  }
});

onBeforeUnmount(() => {
  resizeObs?.disconnect();
  Object.keys(chartMap).forEach((k) => {
    if (chartMap[k] && !chartMap[k].isDisposed()) chartMap[k].dispose();
    chartMap[k] = null;
  });
});
</script>
