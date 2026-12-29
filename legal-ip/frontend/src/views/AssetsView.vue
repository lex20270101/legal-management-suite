<template>
  <div class="space-y-5">
    <!-- Top Header & Segmented View Switcher -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">权利台账</h1>
        <span class="text-[13px] text-[#6E6E73] num-tabular">{{ total }} 件</span>
      </div>

      <div class="flex items-center gap-2">
        <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[13px] font-medium inline-flex items-center gap-1.5 transition cursor-pointer"
            :class="viewMode === 'list' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="viewMode = 'list'"
          >
            <List class="w-3.5 h-3.5" :stroke-width="1.75" />
            <span>列表</span>
          </button>
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[13px] font-medium inline-flex items-center gap-1.5 transition cursor-pointer"
            :class="viewMode === 'card' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="viewMode = 'card'"
          >
            <LayoutGrid class="w-3.5 h-3.5" :stroke-width="1.75" />
            <span>卡片</span>
          </button>
        </div>

        <button
          type="button"
          class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] hover:border-[#D1D5DB] text-[13px] font-medium text-[#111111] inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="printAssetsListA4(displayRows, `共 ${onlyIssue ? displayRows.length : total} 件`)"
        >
          <Printer class="w-3.5 h-3.5 text-[#6E6E73]" :stroke-width="1.75" />
          <span>打印</span>
        </button>

        <button
          type="button"
          class="h-8 px-4 rounded-full bg-white border border-[#E5E7EB] hover:border-[#D1D5DB] text-[13px] font-medium text-[#111111] inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="handleExport"
        >
          <Download class="w-3.5 h-3.5 text-[#6E6E73]" :stroke-width="1.75" />
          <span>导出 Excel</span>
        </button>

        <button
          v-if="editable"
          type="button"
          class="h-8 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[13px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="$emit('create-asset')"
        >
          <Plus class="w-3.5 h-3.5" :stroke-width="1.75" />
          <span>新建资产</span>
        </button>
      </div>
    </div>

    <!-- Multi-Dimension Filter Toolbar -->
    <div class="apple-card p-4 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <!-- Lifecycle Pool Pills -->
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            v-for="tab in lifecycleTabs"
            :key="tab.key"
            type="button"
            class="px-3 py-1.5 rounded-full text-[13px] font-medium transition cursor-pointer press-detent num-tabular"
            :class="filters.lifecycle === tab.key ? 'bg-[#4F46E5] text-white' : 'bg-[#F5F5F7] text-[#6E6E73] hover:text-[#111111]'"
            @click="filters.lifecycle = tab.key; reload(1)"
          >
            {{ tab.label }}
            <span class="ml-1 opacity-75">{{ lifecycleCounts[tab.key] ?? 0 }}</span>
          </button>
        </div>

        <!-- Risk Quick Toggles + Sort + Search -->
        <div class="flex flex-wrap items-center gap-2">
          <button
            type="button"
            class="h-8 px-3 rounded-full text-[12px] font-medium border transition cursor-pointer"
            :class="filters.nonuse_risk ? 'bg-[#FEF3F2] border-[#FECDCA] text-[#B42318]' : 'bg-[#F9FAFB] border-[#E5E7EB] text-[#6E6E73]'"
            @click="filters.nonuse_risk = !filters.nonuse_risk; reload(1)"
          >
            仅看撤三风险
          </button>
          <button
            type="button"
            class="h-8 px-3 rounded-full text-[12px] font-medium border transition cursor-pointer"
            :class="filters.expiring ? 'bg-[#FFFAEB] border-[#FEDF89] text-[#B54708]' : 'bg-[#F9FAFB] border-[#E5E7EB] text-[#6E6E73]'"
            @click="filters.expiring = filters.expiring ? '' : '180'; reload(1)"
          >
            180天内到期
          </button>
          <button
            type="button"
            class="h-8 px-3 rounded-full text-[12px] font-medium border transition cursor-pointer inline-flex items-center gap-1 num-tabular"
            :class="onlyIssue ? 'bg-[#FFFAEB] border-[#F59E0B] text-[#B45309]' : 'bg-[#F9FAFB] border-[#E5E7EB] text-[#6E6E73]'"
            @click="onlyIssue = !onlyIssue"
          >
            <AlertTriangle class="w-3.5 h-3.5" :stroke-width="1.75" />
            <span>异常/漏填 ({{ issueCount }})</span>
          </button>
          <div class="relative min-w-[230px]">
            <Search class="w-3.5 h-3.5 text-[#6E6E73] absolute left-3 top-1/2 -translate-y-1/2" :stroke-width="1.75" />
            <input
              v-model="filters.q"
              type="text"
              placeholder="检索名称、注册号、商品、备注..."
              class="w-full h-8 pl-8.5 pr-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] focus:outline-none focus:bg-white focus:border-[#4F46E5]"
            />
          </div>
        </div>
      </div>

      <!-- Second Filter Row: Type, Status, Owner, Region, Agency, Sort -->
      <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-[#F2F2F7]">
        <select v-model="filters.type" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="all">全部类别</option>
          <option v-for="(label, key) in assetTypes" :key="key" :value="key">{{ label }} ({{ byType[key] ?? 0 }})</option>
        </select>

        <select v-model="filters.status" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部法律状态</option>
          <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
        </select>

        <select v-model="filters.owner" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部权利主体</option>
          <option v-for="o in owners" :key="o" :value="o">{{ o }}</option>
        </select>

        <select v-model="filters.region" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部法域地区</option>
          <option v-for="r in regions" :key="r" :value="r">{{ r }}</option>
        </select>

        <select v-model="filters.agency" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部代理机构</option>
          <option v-for="ag in agencies" :key="ag" :value="ag">{{ ag }}</option>
        </select>

        <select v-model="filters.sort" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="id">默认排序</option>
          <option value="expire_date">按到期日升序</option>
          <option value="apply_date">按申请日降序</option>
        </select>

        <button
          v-if="hasExtraFilter"
          type="button"
          class="h-8 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] text-[#111111] cursor-pointer"
          @click="resetFilters"
        >
          重置筛选
        </button>
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#4F46E5]" :stroke-width="1.75" />
      <span class="text-[13px]">正在加载知识产权资产...</span>
    </div>

    <div v-else-if="!displayRows.length" class="apple-card py-20 text-center">
      <p class="text-[14px] font-medium text-[#111111]">未找到匹配的知识产权资产</p>
      <p class="text-[13px] text-[#6E6E73] mt-1">尝试放宽筛选条件或重置筛选</p>
    </div>

    <!-- High-Density Adaptive List View -->
    <div v-else-if="viewMode === 'list'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'8002_assets_v2'" class="w-full table-fixed min-w-[920px] text-left border-collapse">
          <colgroup data-default-cols>
            <col data-default-w="26%" style="width: 26%" />
            <col data-default-w="13%" style="width: 13%" />
            <col data-default-w="16%" style="width: 16%" />
            <col data-default-w="12%" style="width: 12%" />
            <col data-default-w="9%" style="width: 9%" />
            <col data-default-w="13%" style="width: 13%" />
            <col data-default-w="11%" style="width: 11%" />
          </colgroup>
          <thead>
            <tr class="bg-[#FAFAFB] border-b border-zinc-200/80 text-[11px] font-medium tracking-[0.02em] text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">图样 / 资产名称 / 核心信息</th>
              <th class="py-3 px-3 whitespace-nowrap">注册 / 申请号</th>
              <th class="py-3 px-3 whitespace-nowrap">权利人 / 法域</th>
              <th class="py-3 px-3 whitespace-nowrap">
                {{ filters.type === 'patent' ? '专利类型 / 年费' : filters.type === 'software' ? '简称 / 版本' : filters.type === 'domain' ? 'ICP / 注册商' : '代理机构' }}
              </th>
              <th class="py-3 px-3 whitespace-nowrap">状态</th>
              <th class="py-3 px-3 whitespace-nowrap">申请日 / 到期倒计时</th>
              <th class="py-3 pl-3 pr-5 whitespace-nowrap text-right">风险与关联</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr
              v-for="row in displayRows"
              :key="row.id"
              class="hover:bg-indigo-50/40 transition cursor-pointer group"
              @click="$emit('open-asset', row.id)"
            >
              <td class="py-3 pl-5 pr-3">
                <div class="flex items-center gap-3 w-full min-w-0">
                  <div class="w-10 h-10 rounded-[10px] bg-white border border-[#E5E7EB] flex items-center justify-center overflow-hidden shrink-0">
                    <img v-if="row.image_url" :src="row.image_url" alt="" loading="lazy" class="w-full h-full object-contain p-0.5" />
                    <Stamp v-else class="w-4 h-4 text-[#C7C7CC]" :stroke-width="1.75" />
                  </div>
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center gap-1.5 min-w-0">
                      <span class="font-semibold text-[#18181B] group-hover:text-[#4F46E5] transition truncate" :title="row.name || '未命名'">
                        {{ row.name || '未命名' }}
                      </span>
                      <span
                        v-if="assetIssueMap[row.id]"
                        :title="assetIssueMap[row.id].tooltip"
                        class="inline-flex items-center shrink-0 cursor-help"
                        :class="assetIssueMap[row.id].hasAnomaly ? 'text-[#D97706]' : 'text-[#6E6E73]'"
                      >
                        <AlertTriangle class="w-3.5 h-3.5" :stroke-width="1.75" />
                      </span>
                    </div>
                    <div class="text-[12px] text-[#6E6E73] num-tabular truncate mt-0.5" :title="[assetTypeLabel(row.type), row.tm_class ? `第${row.tm_class}类 ${row.tm_class_label || ''}` : '', row.goods].filter(Boolean).join(' · ')">
                      {{ assetTypeLabel(row.type) }}
                      <span v-if="row.tm_class">· 第{{ row.tm_class }}类 {{ row.tm_class_label || '' }}</span>
                      <span v-if="row.goods"> · {{ row.goods }}</span>
                    </div>
                  </div>
                </div>
              </td>

              <td class="py-3 px-3 whitespace-nowrap num-tabular">
                <div class="text-[#18181B] font-medium truncate" :title="row.reg_no || ''">{{ row.reg_no || '—' }}</div>
                <div v-if="row.certificate" class="text-[11px] text-[#6E6E73] truncate mt-0.5" :title="`证书 ${row.certificate}`">证书 {{ row.certificate }}</div>
              </td>

              <td class="py-3 px-3">
                <div class="truncate text-[#18181B]" :title="row.owner || row.applicant || ''">{{ row.owner || row.applicant || '—' }}</div>
                <div class="text-[11px] text-[#6E6E73] truncate mt-0.5">{{ row.region || '中国大陆' }}</div>
              </td>

              <td class="py-3 px-3 text-[#374151]">
                <template v-if="filters.type === 'patent'">
                  <div class="truncate">{{ row.patent_type || '—' }}</div>
                  <div class="text-[11px] text-[#6E6E73] truncate num-tabular">年费 {{ row.annual_fee_md || row.annual_fee_due || '—' }}</div>
                </template>
                <template v-else-if="filters.type === 'software'">
                  <div class="truncate">{{ row.short_name || '—' }}</div>
                  <div class="text-[11px] text-[#6E6E73] truncate num-tabular">{{ row.version_no || '—' }}</div>
                </template>
                <template v-else-if="filters.type === 'domain'">
                  <div class="truncate num-tabular">{{ row.icp_no || '—' }}</div>
                  <div class="text-[11px] text-[#6E6E73] truncate">{{ row.registrar || '—' }}</div>
                </template>
                <template v-else>
                  <div class="truncate" :title="row.agency || ''">{{ row.agency || '—' }}</div>
                  <div class="text-[11px] text-[#6E6E73] truncate">{{ row.handling || '' }}</div>
                </template>
              </td>

              <td class="py-3 px-3 whitespace-nowrap">
                <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border" :class="statusPillClass(row.status)">
                  {{ row.status || '未标注' }}
                </span>
              </td>

              <td class="py-3 px-3 whitespace-nowrap num-tabular">
                <div class="text-[#6E6E73] truncate">申 {{ formatDate(row.apply_date) }}</div>
                <div class="mt-0.5 truncate" :class="expireClass(row.days_to_expire)">
                  {{ formatDate(row.expire_date) }}
                  <span v-if="row.days_to_expire !== null && row.days_to_expire !== undefined && row.days_to_expire <= 180">
                    ({{ row.days_to_expire < 0 ? `逾期${Math.abs(row.days_to_expire)}天` : `${row.days_to_expire}天` }})
                  </span>
                </div>
              </td>

              <td class="py-3 pl-3 pr-5 whitespace-nowrap text-right">
                <div class="inline-flex flex-wrap items-center justify-end gap-1 num-tabular">
                  <span v-if="row.nonuse_risk" class="px-2 py-0.5 rounded-full bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA] text-[11px] font-medium">撤三风险</span>
                  <span v-if="row.procedure_count" class="px-2 py-0.5 rounded-full bg-[#EFF6FF] text-[#1D4ED8] text-[11px]">程序 {{ row.procedure_count }}</span>
                  <span v-if="row.license_count" class="px-2 py-0.5 rounded-full bg-[#ECFDF3] text-[#067647] text-[11px]">许可 {{ row.license_count }}</span>
                  <span v-if="row.evidence_count" class="px-2 py-0.5 rounded-full bg-[#F5F5F7] text-[#374151] text-[11px]">证据 {{ row.evidence_count }}</span>
                  <span v-if="!row.nonuse_risk && !row.procedure_count && !row.license_count && !row.evidence_count" class="text-[#C7C7CC]">—</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Card View -->
    <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
      <div
        v-for="row in displayRows"
        :key="row.id"
        class="apple-card apple-card-hover p-4 flex flex-col justify-between cursor-pointer"
        @click="$emit('open-asset', row.id)"
      >
        <div class="flex items-start gap-3">
          <div class="w-14 h-14 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] flex items-center justify-center overflow-hidden shrink-0">
            <img v-if="row.image_url" :src="row.image_url" alt="" loading="lazy" class="w-full h-full object-contain p-1 bg-white" />
            <Stamp v-else class="w-6 h-6 text-[#C7C7CC]" :stroke-width="1.75" />
          </div>
          <div class="min-w-0 flex-1">
            <div class="text-[14px] font-semibold text-[#111111] truncate">{{ row.name || '未命名' }}</div>
            <div class="text-[12px] text-[#6E6E73] mt-0.5 num-tabular truncate">
              {{ assetTypeLabel(row.type) }}
              <span v-if="row.tm_class">· 第 {{ row.tm_class }} 类</span>
            </div>
            <div class="mt-2 flex flex-wrap gap-1">
              <span class="px-2 py-0.5 rounded-full text-[11px] font-medium border" :class="statusPillClass(row.status)">
                {{ row.status || '未标注' }}
              </span>
              <span v-if="row.nonuse_risk" class="px-2 py-0.5 rounded-full bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA] text-[11px]">撤三风险</span>
            </div>
          </div>
        </div>
        <div class="mt-3 pt-3 border-t border-[#F2F2F7] space-y-1 text-[12px] text-[#6E6E73] num-tabular">
          <div class="flex justify-between">
            <span class="truncate max-w-[140px]">{{ row.owner || '—' }}</span>
            <span>{{ row.reg_no || '无号' }}</span>
          </div>
          <div class="flex justify-between">
            <span>到期 {{ formatDate(row.expire_date) }}</span>
            <span>程序{{ row.procedure_count || 0 }} · 证据{{ row.evidence_count || 0 }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Pagination -->
    <div v-if="totalPages > 1" class="flex items-center justify-between text-[13px] text-[#6E6E73] pt-1">
      <span class="num-tabular">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
      <div class="flex items-center gap-2">
        <button type="button" :disabled="page <= 1" class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] disabled:opacity-40 text-[#111111] press-detent cursor-pointer" @click="reload(page - 1)">上一页</button>
        <button type="button" :disabled="page >= totalPages" class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] disabled:opacity-40 text-[#111111] press-detent cursor-pointer" @click="reload(page + 1)">下一页</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { AlertTriangle, Download, LayoutGrid, List, Loader2, Plus, Printer, Search, Stamp } from 'lucide-vue-next';
import { apiFetch, assetTypeLabel, authState, canEdit, formatDate, statusPillClass, triggerExportXlsx } from '../api/client';
import { printAssetsListA4 } from '../utils/printA4';
import { auditAssetRecord, formatAssetAuditTooltip } from '../utils/assetValidation';

defineEmits(['open-asset', 'create-asset']);

const editable = computed(() => canEdit());
const onlyIssue = ref(false);
const viewMode = ref('list');
const loading = ref(true);
const rows = ref([]);
const total = ref(0);
const page = ref(1);
const size = 40;
const byType = ref({});
const lifecycleCounts = ref({ all: 0, valid: 0, pending: 0, archived: 0 });

const filters = reactive({
  type: 'all',
  lifecycle: 'all',
  status: '',
  owner: '',
  region: '',
  agency: '',
  nonuse_risk: false,
  expiring: '',
  sort: 'id',
  q: '',
});

const lifecycleTabs = [
  { key: 'all', label: '全部资产' },
  { key: 'valid', label: '有效在册' },
  { key: 'pending', label: '申请在途' },
  { key: 'archived', label: '已归档/失效' },
];

const assetTypes = computed(() => authState.meta?.asset_types || { trademark: '商标', patent: '专利', copyright: '著作权', software: '软著', domain: '域名' });
const statuses = computed(() => authState.meta?.statuses || []);
const owners = computed(() => authState.meta?.owners || []);
const regions = computed(() => authState.meta?.regions || []);
const agencies = computed(() => (authState.meta?.agencies || []).map((a) => a.name));
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)));
const hasExtraFilter = computed(() => Boolean(filters.status || filters.owner || filters.region || filters.agency || filters.nonuse_risk || filters.expiring || filters.q.trim() || filters.sort !== 'id' || onlyIssue.value));
const assetIssueMap = computed(() => {
  const m = {};
  for (const r of rows.value) {
    const a = auditAssetRecord(r);
    if (a.anomalies.length || a.missing.length) {
      m[r.id] = {
        hasAnomaly: a.anomalies.length > 0,
        tooltip: formatAssetAuditTooltip(a),
      };
    }
  }
  return m;
});
const issueCount = computed(() => Object.keys(assetIssueMap.value).length);
const displayRows = computed(() => (onlyIssue.value ? rows.value.filter((r) => Boolean(assetIssueMap.value[r.id])) : rows.value));

function resetFilters() {
  onlyIssue.value = false;
  filters.type = 'all';
  filters.lifecycle = 'all';
  filters.status = '';
  filters.owner = '';
  filters.region = '';
  filters.agency = '';
  filters.nonuse_risk = false;
  filters.expiring = '';
  filters.sort = 'id';
  filters.q = '';
  reload(1);
}

let searchTimer = null;
watch(() => filters.q, () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => reload(1), 220);
});

function expireClass(days) {
  if (days === null || days === undefined) return 'text-[#6E6E73]';
  if (days < 0) return 'text-[#FF3B30] font-medium';
  if (days <= 90) return 'text-[#FF9500] font-medium';
  return 'text-[#6E6E73]';
}

function buildParams() {
  return {
    type: filters.type === 'all' ? '' : filters.type,
    lifecycle: filters.lifecycle === 'all' ? '' : filters.lifecycle,
    status: filters.status,
    owner: filters.owner,
    region: filters.region,
    agency: filters.agency,
    nonuse_risk: filters.nonuse_risk ? '1' : '',
    expiring: filters.expiring,
    sort: filters.sort === 'id' ? '' : filters.sort,
    q: filters.q.trim(),
  };
}

function handleExport() {
  triggerExportXlsx(buildParams());
}

async function reload(targetPage = 1) {
  page.value = targetPage;
  loading.value = true;
  try {
    const data = await apiFetch('/api/assets', { params: { ...buildParams(), page: page.value, size } });
    rows.value = data?.rows || [];
    total.value = data?.total || 0;
    byType.value = data?.by_type || {};
    lifecycleCounts.value = data?.lifecycle_counts || lifecycleCounts.value;
  } finally {
    loading.value = false;
  }
}

onMounted(() => reload(1));
defineExpose({ reload: () => reload(page.value) });
</script>
