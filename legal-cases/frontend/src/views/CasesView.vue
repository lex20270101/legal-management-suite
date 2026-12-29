<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">案件管理</h1>
        <span class="text-[13px] text-[#6E6E73] num-tabular">{{ caseTotal }} 案 · {{ total }} 程序</span>
      </div>

      <div class="flex items-center gap-2">
        <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
          <button type="button" class="px-3.5 py-1 rounded-full text-[13px] font-medium cursor-pointer" :class="viewMode === 'list' ? 'bg-[#2563EB] text-white' : 'text-[#6E6E73]'" @click="viewMode = 'list'">列表</button>
          <button type="button" class="px-3.5 py-1 rounded-full text-[13px] font-medium cursor-pointer" :class="viewMode === 'board' ? 'bg-[#2563EB] text-white' : 'text-[#6E6E73]'" @click="viewMode = 'board'">看板</button>
          <button type="button" class="px-3.5 py-1 rounded-full text-[13px] font-medium cursor-pointer" :class="viewMode === 'high' ? 'bg-[#2563EB] text-white' : 'text-[#6E6E73]'" @click="setHighValueMode">高额案件</button>
        </div>

        <button type="button" class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[13px] font-medium inline-flex items-center gap-1.5 cursor-pointer" @click="printCasesListA4(displayRows, `共 ${onlyIssue ? displayRows.length : total} 程序`)">
          <Printer class="w-3.5 h-3.5 text-[#6E6E73]" :stroke-width="1.75" />
          <span>打印</span>
        </button>

        <button type="button" class="h-8 px-4 rounded-full bg-white border border-[#E5E7EB] text-[13px] font-medium inline-flex items-center gap-1.5 cursor-pointer" @click="triggerExportXlsx(buildParams())">
          <Download class="w-3.5 h-3.5 text-[#6E6E73]" :stroke-width="1.75" />
          <span>导出 Excel</span>
        </button>

        <button v-if="editable" type="button" class="h-8 px-4 rounded-full bg-[#2563EB] text-white text-[13px] font-medium inline-flex items-center gap-1.5 cursor-pointer" @click="$emit('create-case')">
          <Plus class="w-3.5 h-3.5" :stroke-width="1.75" />
          <span>新建案件</span>
        </button>
      </div>
    </div>

    <!-- Multi-Dimension Filter Bar -->
    <div class="apple-card p-4 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            v-for="st in statusTabs"
            :key="st.key"
            type="button"
            class="px-3 py-1.5 rounded-full text-[12px] font-medium cursor-pointer"
            :class="filters.status === st.key ? 'bg-[#2563EB] text-white' : 'bg-[#F5F5F7] text-[#6E6E73]'"
            @click="filters.status = st.key; reload(1)"
          >
            {{ st.label }}
          </button>
          <button
            type="button"
            class="px-3 py-1.5 rounded-full text-[12px] font-medium border cursor-pointer inline-flex items-center gap-1 num-tabular"
            :class="onlyIssue ? 'bg-[#FFFAEB] border-[#F59E0B] text-[#B45309]' : 'bg-[#F5F5F7] border-transparent text-[#6E6E73]'"
            @click="onlyIssue = !onlyIssue"
          >
            <AlertTriangle class="w-3.5 h-3.5" :stroke-width="1.75" />
            <span>异常/漏填 ({{ issueCount }})</span>
          </button>
        </div>
        <div class="relative min-w-[240px] flex-1 max-w-[320px]">
          <Search class="w-3.5 h-3.5 text-[#6E6E73] absolute left-3 top-1/2 -translate-y-1/2" :stroke-width="1.75" />
          <input v-model="filters.q" type="text" placeholder="搜索案号、当事人、案由、承办人..." class="w-full h-8 pl-8.5 pr-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-[#F2F2F7]">
        <select v-model="filters.case_type" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部案件类型</option>
          <option v-for="t in metaTypes" :key="t" :value="t">{{ t }}</option>
        </select>
        <select v-model="filters.stage" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部审理程序</option>
          <option v-for="s in metaStages" :key="s" :value="s">{{ s }}</option>
        </select>
        <select v-model="filters.role" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部诉讼地位</option>
          <option v-for="r in metaRoles" :key="r" :value="r">{{ r }}</option>
        </select>
        <select v-model="filters.owner" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部承办人</option>
          <option v-for="o in metaOwners" :key="o" :value="o">{{ o }}</option>
        </select>
        <select v-model="filters.year" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="">全部年份</option>
          <option v-for="y in metaYears" :key="y" :value="y">{{ y }}年</option>
        </select>
        <select v-model="filters.sort" v-fit-select class="h-8 px-2.5 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" @change="reload(1)">
          <option value="received_date">按收案日降序</option>
          <option value="hearing_date">按开庭日</option>
          <option value="claim_amount">按标的额降序</option>
          <option value="award_amount">按判裁额降序</option>
        </select>
        <button v-if="hasExtra" type="button" class="h-8 px-3 rounded-full bg-[#F5F5F7] text-[12px] cursor-pointer" @click="resetFilters">重置</button>
      </div>
    </div>

    <!-- Bulk Selection Bar -->
    <div v-if="editable && selectedIds.length" class="bg-blue-50/90 border border-blue-200 rounded-2xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
      <span class="text-[13px] font-medium text-blue-900 num-tabular">已勾选 {{ selectedIds.length }} 件案件</span>
      <div class="flex flex-wrap items-center gap-2">
        <select v-model="bulkStatus" class="h-8 px-2.5 rounded-lg bg-white border border-blue-200 text-[12px]">
          <option value="">批量改状态...</option>
          <option value="进行中">进行中</option>
          <option value="已结案">已结案</option>
        </select>
        <select v-model="bulkOwner" class="h-8 px-2.5 rounded-lg bg-white border border-blue-200 text-[12px]">
          <option value="">批量改承办人...</option>
          <option v-for="o in metaOwners" :key="o" :value="o">{{ o }}</option>
        </select>
        <button type="button" :disabled="!bulkStatus && !bulkOwner" class="h-8 px-3.5 rounded-full bg-[#2563EB] disabled:opacity-50 text-white text-[12px] font-medium cursor-pointer" @click="applyBulkUpdate">
          应用修改
        </button>
        <button type="button" class="h-8 px-3 rounded-full bg-white border border-blue-200 text-[12px] text-zinc-600 cursor-pointer" @click="selectedIds = []">
          取消
        </button>
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#2563EB]" :stroke-width="1.75" />
      <span class="text-[13px]">正在加载案件台账...</span>
    </div>

    <!-- List View -->
    <div v-else-if="viewMode === 'list'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'8001_cases_v2'" class="w-full table-fixed min-w-[960px] text-left border-collapse">
          <colgroup data-default-cols>
            <col v-if="editable" data-default-w="38px" style="width: 38px" />
            <col data-default-w="21%" style="width: 21%" />
            <col data-default-w="10%" style="width: 10%" />
            <col data-default-w="21%" style="width: 21%" />
            <col data-default-w="14%" style="width: 14%" />
            <col data-default-w="11%" style="width: 11%" />
            <col data-default-w="7%" style="width: 7%" />
            <col data-default-w="7%" style="width: 7%" />
            <col data-default-w="9%" style="width: 9%" />
          </colgroup>
          <thead>
            <tr class="bg-[#FAFAFB] border-b border-zinc-200/80 text-[11px] font-medium tracking-[0.02em] text-[#6E6E73]">
              <th v-if="editable" class="py-3 pl-4 pr-1 whitespace-nowrap">
                <input type="checkbox" :checked="allSelected" class="w-3.5 h-3.5 rounded cursor-pointer" @change="toggleSelectAll" />
              </th>
              <th class="py-3 pl-4 pr-3 whitespace-nowrap">案号 / 案由</th>
              <th class="py-3 px-3 whitespace-nowrap">类型 / 程序</th>
              <th class="py-3 px-3 whitespace-nowrap">当事人（原告 vs 被告）</th>
              <th class="py-3 px-3 whitespace-nowrap">审理机关 / 部门</th>
              <th class="py-3 px-3 text-right whitespace-nowrap">诉求标的 / 判裁</th>
              <th class="py-3 px-3 whitespace-nowrap">承办人</th>
              <th class="py-3 px-3 whitespace-nowrap">状态</th>
              <th class="py-3 pl-3 pr-5 text-right whitespace-nowrap">收案 / 开庭</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="c in displayRows" :key="c.id" class="hover:bg-blue-50/40 transition cursor-pointer group" @click="$emit('open-case', c.id)">
              <td v-if="editable" class="py-3 pl-4 pr-1" @click.stop>
                <input v-model="selectedIds" type="checkbox" :value="c.id" class="w-3.5 h-3.5 rounded cursor-pointer" />
              </td>
              <td class="py-3 pl-4 pr-3">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="font-semibold text-[#18181B] group-hover:text-[#2563EB] transition truncate num-tabular" :title="c.case_no || `序号 #${c.legacy_no || c.id}`">{{ c.case_no || `序号 #${c.legacy_no || c.id}` }}</span>
                  <span
                    v-if="caseIssueMap[c.id]"
                    :title="caseIssueMap[c.id].tooltip"
                    class="inline-flex items-center shrink-0 cursor-help"
                    :class="caseIssueMap[c.id].hasAnomaly ? 'text-[#D97706]' : 'text-[#6E6E73]'"
                  >
                    <AlertTriangle class="w-3.5 h-3.5" :stroke-width="1.75" />
                  </span>
                </div>
                <div class="text-[12px] text-[#6E6E73] truncate mt-0.5" :title="c.cause || ''">{{ c.cause || '—' }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap">
                <div class="text-[#18181B] truncate">{{ c.case_type || '—' }}</div>
                <div class="text-[11px] text-[#6E6E73] truncate mt-0.5">{{ c.stage || '' }} {{ c.role ? `· ${c.role}` : '' }}</div>
              </td>
              <td class="py-3 px-3">
                <div class="truncate text-[#18181B]" :title="c.plaintiff || ''">{{ c.plaintiff || '—' }}</div>
                <div class="truncate text-[12px] text-[#6E6E73] mt-0.5" :title="c.defendant || ''">{{ c.defendant || '—' }}</div>
              </td>
              <td class="py-3 px-3">
                <div class="truncate text-[#374151]" :title="c.authority || ''">{{ c.authority || '—' }}</div>
                <div class="truncate text-[11px] text-[#6E6E73] mt-0.5" :title="c.dept || ''">{{ c.dept || '' }}</div>
              </td>
              <td class="py-3 px-3 text-right whitespace-nowrap num-tabular">
                <div class="font-semibold text-[#18181B] truncate">{{ formatAmount(c.claim_amount) }}</div>
                <div v-if="c.award_amount" class="text-[11px] text-[#067647] truncate mt-0.5">判 {{ formatAmount(c.award_amount) }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap text-[#374151] truncate">{{ c.owner || c.handler || '—' }}</td>
              <td class="py-3 px-3 whitespace-nowrap">
                <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border" :class="statusPillClass(c.status)">{{ c.status || '进行中' }}</span>
              </td>
              <td class="py-3 pl-3 pr-5 text-right whitespace-nowrap num-tabular">
                <div class="text-[#6E6E73] truncate">{{ formatDate(c.received_date) }}</div>
                <div v-if="c.hearing_date" class="text-[11px] text-[#2563EB] truncate mt-0.5">庭 {{ formatDate(c.hearing_date) }}</div>
              </td>
            </tr>
            <tr v-if="!displayRows.length"><td :colspan="editable ? 9 : 8" class="py-12 text-center text-[#6E6E73]">暂无匹配案件</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Kanban View -->
    <div v-else-if="viewMode === 'board'" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
      <div v-for="col in boardColumns" :key="col.stage" class="apple-card p-4 space-y-3">
        <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
          <span class="text-[14px] font-semibold text-[#111111]">{{ col.stage }}</span>
          <span class="text-[12px] text-[#6E6E73] num-tabular">{{ col.items.length }}</span>
        </div>
        <div class="space-y-2 max-h-[560px] overflow-y-auto">
          <button
            v-for="c in col.items"
            :key="c.id"
            type="button"
            class="w-full p-3 rounded-2xl bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] text-left cursor-pointer"
            @click="$emit('open-case', c.id)"
          >
            <div class="text-[13px] font-semibold text-[#111111] truncate num-tabular">{{ c.case_no || `序号 #${c.legacy_no}` }}</div>
            <div class="text-[12px] text-[#6E6E73] truncate mt-0.5">{{ c.plaintiff }} vs {{ c.defendant }}</div>
            <div class="flex items-center justify-between text-[11px] text-[#6E6E73] mt-2 num-tabular">
              <span>{{ formatAmount(c.claim_amount) }}</span>
              <span>{{ c.owner || '未认领' }}</span>
            </div>
          </button>
        </div>
      </div>
    </div>

    <!-- High Value Cases View -->
    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <button
        v-for="c in rows"
        :key="c.id"
        type="button"
        class="apple-card apple-card-hover p-5 text-left flex flex-col justify-between cursor-pointer"
        @click="$emit('open-case', c.id)"
      >
        <div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-[12px] font-medium px-2.5 py-0.5 rounded-full bg-[#F5F5F7] text-[#111111]">{{ c.case_type }} · {{ c.stage }}</span>
            <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border" :class="statusPillClass(c.status)">{{ c.status }}</span>
          </div>
          <div class="text-[22px] font-semibold text-[#111111] mt-3 num-tabular">{{ formatAmount(c.claim_amount) }}</div>
          <div class="text-[14px] font-medium text-[#111111] mt-1 truncate">{{ c.cause || c.case_no }}</div>
          <div class="text-[12px] text-[#6E6E73] mt-1 truncate">{{ c.plaintiff }} vs {{ c.defendant }}</div>
        </div>
        <div class="mt-4 pt-3 border-t border-[#F2F2F7] flex items-center justify-between text-[12px] text-[#6E6E73] num-tabular">
          <span>{{ c.authority || '—' }}</span>
          <span>{{ c.owner || c.handler || '—' }}</span>
        </div>
      </button>
    </div>

    <div v-if="totalPages > 1" class="flex items-center justify-between text-[13px] text-[#6E6E73]">
      <span class="num-tabular">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
      <div class="flex gap-2">
        <button type="button" :disabled="page <= 1" class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] disabled:opacity-40 cursor-pointer" @click="reload(page - 1)">上一页</button>
        <button type="button" :disabled="page >= totalPages" class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] disabled:opacity-40 cursor-pointer" @click="reload(page + 1)">下一页</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { AlertTriangle, Download, Loader2, Plus, Printer, Search } from 'lucide-vue-next';
import { apiFetch, authState, canEdit, formatAmount, formatDate, notify, statusPillClass, triggerExportXlsx } from '../api/client';
import { printCasesListA4 } from '../utils/printA4';
import { auditCaseRecord, formatCaseAuditTooltip } from '../utils/caseValidation';
import { askConfirm } from '../utils/confirm';

defineEmits(['open-case', 'create-case']);

const editable = computed(() => canEdit());
const onlyIssue = ref(false);
const selectedIds = ref([]);
const bulkStatus = ref('');
const bulkOwner = ref('');
const viewMode = ref('list');
const loading = ref(true);
const rows = ref([]);
const total = ref(0);
const caseTotal = ref(0);
const page = ref(1);
const size = 40;

const filters = reactive({
  status: '',
  case_type: '',
  stage: '',
  role: '',
  owner: '',
  year: '',
  sort: 'received_date',
  q: '',
});

const statusTabs = [
  { key: '', label: '全部' },
  { key: 'active', label: '进行中' },
  { key: 'closed', label: '已结案' },
];

const metaTypes = computed(() => authState.meta?.types || []);
const metaStages = computed(() => authState.meta?.stages || []);
const metaRoles = computed(() => authState.meta?.roles || []);
const metaOwners = computed(() => authState.meta?.owners || []);
const metaYears = computed(() => authState.meta?.years || []);
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)));
const hasExtra = computed(() => Boolean(filters.case_type || filters.stage || filters.role || filters.owner || filters.year || filters.q || onlyIssue.value));
const caseIssueMap = computed(() => {
  const m = {};
  for (const r of rows.value) {
    const a = auditCaseRecord(r);
    if (a.anomalies.length || a.missing.length) {
      m[r.id] = {
        hasAnomaly: a.anomalies.length > 0,
        tooltip: formatCaseAuditTooltip(a),
      };
    }
  }
  return m;
});
const issueCount = computed(() => Object.keys(caseIssueMap.value).length);
const displayRows = computed(() => (onlyIssue.value ? rows.value.filter((r) => Boolean(caseIssueMap.value[r.id])) : rows.value));
const allSelected = computed(() => displayRows.value.length > 0 && displayRows.value.every((r) => selectedIds.value.includes(r.id)));

function toggleSelectAll(e) {
  if (e.target.checked) selectedIds.value = displayRows.value.map((r) => r.id);
  else selectedIds.value = [];
}

async function applyBulkUpdate() {
  const patch = {};
  if (bulkStatus.value) patch.status = bulkStatus.value;
  if (bulkOwner.value) patch.owner = bulkOwner.value;
  if (!selectedIds.value.length || !Object.keys(patch).length) return;
  if (selectedIds.value.length >= 2) {
    const desc = [
      bulkStatus.value ? `状态 -> ${bulkStatus.value}` : '',
      bulkOwner.value ? `承办人 -> ${bulkOwner.value}` : '',
    ].filter(Boolean).join('；');
    const ok = await askConfirm({
      title: `批量修改 ${selectedIds.value.length} 件案件`,
      message: `即将对选中的 ${selectedIds.value.length} 条记录统一应用以下修改：${desc}`,
      confirmText: '确认修改',
    });
    if (!ok) return;
  }
  try {
    const res = await apiFetch('/api/cases/batch', { method: 'POST', body: { ids: selectedIds.value, patch } });
    notify(`已批量更新 ${res?.changed ?? selectedIds.value.length} 条记录`, 'success');
    selectedIds.value = [];
    bulkStatus.value = '';
    bulkOwner.value = '';
    reload(page.value);
  } catch (err) {
    notify(err.message || '批量操作失败', 'error');
  }
}

const boardColumns = computed(() => {
  const stages = ['一审', '二审', '再审', '执行'];
  return stages.map((st) => ({
    stage: st,
    items: rows.value.filter((r) => (r.stage || '一审').includes(st)),
  }));
});

function setHighValueMode() {
  viewMode.value = 'high';
  filters.sort = 'claim_amount';
  reload(1);
}

function resetFilters() {
  onlyIssue.value = false;
  filters.status = '';
  filters.case_type = '';
  filters.stage = '';
  filters.role = '';
  filters.owner = '';
  filters.year = '';
  filters.sort = 'received_date';
  filters.q = '';
  reload(1);
}

function buildParams() {
  return {
    status: filters.status,
    type: filters.case_type,
    stage: filters.stage,
    role: filters.role,
    owner: filters.owner,
    year: filters.year,
    sort: filters.sort,
    order: filters.sort === 'hearing_date' ? 'asc' : 'desc',
    q: filters.q.trim(),
  };
}

let timer = null;
watch(() => filters.q, () => {
  clearTimeout(timer);
  timer = setTimeout(() => reload(1), 220);
});

async function reload(targetPage = 1) {
  page.value = targetPage;
  loading.value = true;
  try {
    const res = await apiFetch('/api/cases', { params: { ...buildParams(), page: page.value, size } });
    rows.value = res?.rows || [];
    total.value = res?.total || 0;
    caseTotal.value = res?.case_total || total.value;
  } finally {
    loading.value = false;
  }
}

function applyFilter(patch = {}) {
  Object.assign(filters, {
    status: '',
    case_type: '',
    stage: '',
    role: '',
    owner: '',
    year: '',
    sort: 'received_date',
    q: '',
  }, patch || {});
  if (patch && patch.highValue) {
    viewMode.value = 'high';
    filters.sort = 'claim_amount';
  }
  reload(1);
}

onMounted(() => reload(1));
defineExpose({ reload: () => reload(page.value), applyFilter });
</script>
