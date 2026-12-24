<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">争议与维权</h1>
        <span class="text-[12.5px] text-[#8E8E93] num-tabular">{{ total }} 件</span>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer"
          @click="printProcedures"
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
            :class="viewMode === 'board' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="viewMode = 'board'"
          >
            <Columns3 class="w-3.5 h-3.5" :stroke-width="1.8" />
            <span>看板</span>
          </button>
        </div>

        <button
          v-if="editable"
          type="button"
          class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="openModal(null)"
        >
          <Plus class="w-3.5 h-3.5" :stroke-width="1.9" />
          <span>新建程序</span>
        </button>
      </div>
    </div>

    <!-- Summary KPI Strip -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="apple-card p-4">
        <div class="text-[12px] text-[#6E6E73]">累计程序案件</div>
        <div class="text-[24px] font-semibold text-[#111111] mt-1 num-tabular">{{ stats?.procedures?.total ?? total }}</div>
      </div>
      <div class="apple-card p-4">
        <div class="text-[12px] text-[#6E6E73]">在途进行中</div>
        <div class="text-[24px] font-semibold text-[#007AFF] mt-1 num-tabular">{{ stats?.procedures?.active ?? activeRows.length }}</div>
      </div>
      <div class="apple-card p-4">
        <div class="text-[12px] text-[#6E6E73]">已结案程序</div>
        <div class="text-[24px] font-semibold text-[#111111] mt-1 num-tabular">{{ stats?.procedures?.closed ?? closedRows.length }}</div>
      </div>
      <div class="apple-card p-4">
        <div class="text-[12px] text-[#6E6E73]">我方发起胜诉率</div>
        <div class="text-[24px] font-semibold text-[#34C759] mt-1 num-tabular">
          {{ stats?.procedures?.our_win_rate !== undefined ? `${Math.round(stats.procedures.our_win_rate * 100)}%` : '—' }}
        </div>
      </div>
    </div>

    <!-- Filters -->
    <div class="apple-card p-3.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2">
        <select v-model="filters.kind" class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" @change="reload">
          <option value="">全部程序类型</option>
          <option v-for="k in kinds" :key="k" :value="k">{{ k }}</option>
        </select>
        <select v-model="filters.direction" class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" @change="reload">
          <option value="">全部方向</option>
          <option value="我方发起">我方发起</option>
          <option value="对方发起">对方发起</option>
          <option value="官方程序">官方程序</option>
        </select>
        <select v-model="filters.status" class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" @change="reload">
          <option value="">全部状态</option>
          <option value="进行中">进行中</option>
          <option value="已结案">已结案</option>
        </select>
      </div>
      <div class="relative min-w-[240px] flex-1 max-w-[300px]">
        <Search class="w-3.5 h-3.5 text-[#8E8E93] absolute left-3 top-1/2 -translate-y-1/2" :stroke-width="1.8" />
        <input
          v-model="filters.q"
          type="text"
          placeholder="搜索标的商标、相对方、案号..."
          class="w-full h-9 pl-8.5 pr-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px] focus:outline-none focus:bg-white focus:border-[#007AFF]"
        />
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载官方程序案件...</span>
    </div>

    <div v-else-if="!rows.length" class="apple-card py-16 text-center text-[13.5px] text-[#8E8E93]">
      暂无匹配的官方程序记录
    </div>

    <!-- List View -->
    <div v-else-if="viewMode === 'list'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'ip_procedures'" class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">程序类型</th>
              <th class="py-3 px-3 whitespace-nowrap">方向</th>
              <th class="py-3 px-3 whitespace-nowrap">关联/对方标的</th>
              <th class="py-3 px-3 whitespace-nowrap">相对方 / 代理</th>
              <th class="py-3 px-3 whitespace-nowrap">提交日 / 期限</th>
              <th class="py-3 px-3 whitespace-nowrap">状态 / 结果</th>
              <th v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="r in rows" :key="r.id" class="hover:bg-[#F8FAFC] transition">
              <td class="py-3 pl-5 pr-3 font-medium text-[#111111] whitespace-nowrap">{{ r.kind }}</td>
              <td class="py-3 px-3 whitespace-nowrap text-[#6E6E73]">{{ r.direction || '—' }}</td>
              <td class="py-3 px-3 max-w-[240px]">
                <button
                  v-if="r.asset_id"
                  type="button"
                  class="text-left font-medium text-[#007AFF] hover:underline truncate block max-w-full cursor-pointer"
                  @click="$emit('open-asset', r.asset_id)"
                >
                  {{ r.asset_name || r.target_name || `资产 #${r.asset_id}` }}
                </button>
                <div v-else class="font-medium text-[#111111] truncate">{{ r.target_name || '—' }}</div>
                <div v-if="r.target_reg_no || r.case_ref" class="text-[11.5px] text-[#8E8E93] num-tabular truncate">
                  {{ r.case_ref || r.target_reg_no }}
                </div>
              </td>
              <td class="py-3 px-3 max-w-[200px]">
                <div class="truncate text-[#374151]">{{ r.counterparty || '—' }}</div>
                <div class="text-[11.5px] text-[#8E8E93] truncate">{{ r.agency || '' }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap num-tabular">
                <div class="text-[#374151]">{{ formatDate(r.filed_date) }}</div>
                <div v-if="r.deadline" class="text-[11.5px] text-[#FF9500]">限 {{ formatDate(r.deadline) }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap">
                <div class="flex items-center gap-1.5">
                  <span class="px-2.5 py-0.5 rounded-full text-[11.5px] font-medium border" :class="statusPillClass(r.status)">
                    {{ r.status || '进行中' }}
                  </span>
                  <span v-if="r.result && r.result !== '待定'" class="text-[12px] text-[#6E6E73]">{{ r.result }}</span>
                </div>
              </td>
              <td v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline mr-3 cursor-pointer" @click="openModal(r)">编辑</button>
                <button type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(r)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Kanban View -->
    <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <div class="apple-card p-5 space-y-3">
        <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
          <div class="flex items-center gap-2">
            <span class="w-2 h-2 rounded-full bg-[#007AFF]"></span>
            <h2 class="text-[14px] font-semibold text-[#111111]">进行中案件</h2>
          </div>
          <span class="text-[12px] text-[#6E6E73] num-tabular">{{ activeRows.length }} 件</span>
        </div>
        <div class="space-y-2.5 max-h-[600px] overflow-y-auto pr-1">
          <div v-for="r in activeRows" :key="r.id" class="p-3.5 rounded-[14px] bg-[#F9FAFB] border border-[#EFEFF4] space-y-1.5">
            <div class="flex items-center justify-between gap-2">
              <span class="text-[12px] font-medium px-2 py-0.5 rounded-full bg-white border border-[#E5E7EB]">{{ r.kind }}</span>
              <span class="text-[11.5px] text-[#6E6E73] num-tabular">期限 {{ formatDate(r.deadline) }}</span>
            </div>
            <div class="text-[13.5px] font-semibold text-[#111111]">{{ r.asset_name || r.target_name || '未填标的' }}</div>
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73]">
              <span>{{ r.direction || '—' }} · {{ r.counterparty || r.agency || '—' }}</span>
              <button v-if="editable" type="button" class="text-[#007AFF] hover:underline cursor-pointer" @click="openModal(r)">维护</button>
            </div>
          </div>
        </div>
      </div>

      <div class="apple-card p-5 space-y-3">
        <div class="flex items-center justify-between pb-2 border-b border-[#EFEFF4]">
          <div class="flex items-center gap-2">
            <span class="w-2 h-2 rounded-full bg-[#34C759]"></span>
            <h2 class="text-[14px] font-semibold text-[#111111]">已结案记录</h2>
          </div>
          <span class="text-[12px] text-[#6E6E73] num-tabular">{{ closedRows.length }} 件</span>
        </div>
        <div class="space-y-2.5 max-h-[600px] overflow-y-auto pr-1">
          <div v-for="r in closedRows" :key="r.id" class="p-3.5 rounded-[14px] bg-[#F9FAFB] border border-[#EFEFF4] space-y-1.5">
            <div class="flex items-center justify-between gap-2">
              <span class="text-[12px] font-medium px-2 py-0.5 rounded-full bg-white border border-[#E5E7EB]">{{ r.kind }}</span>
              <span class="text-[12px] font-medium text-[#111111]">{{ r.result || '已结案' }}</span>
            </div>
            <div class="text-[13.5px] font-semibold text-[#111111]">{{ r.asset_name || r.target_name || '未填标的' }}</div>
            <div class="flex items-center justify-between text-[12px] text-[#6E6E73] num-tabular">
              <span>结案 {{ formatDate(r.result_date) }} · {{ r.counterparty || '—' }}</span>
              <button v-if="editable" type="button" class="text-[#007AFF] hover:underline cursor-pointer" @click="openModal(r)">查看</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal -->
    <Transition name="drawer-backdrop">
      <div v-if="modalOpen" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="modalOpen = false">
        <div class="w-full max-w-[600px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <h2 class="text-[16px] font-semibold">{{ editTarget ? '编辑官方程序' : '新建官方程序' }}</h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="modalOpen = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <form class="p-6 space-y-4 max-h-[75vh] overflow-y-auto" @submit.prevent="handleSave">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">程序类型 *</label>
                <select v-model="form.kind" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option v-for="k in kinds" :key="k" :value="k">{{ k }}</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">程序方向</label>
                <select v-model="form.direction" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="我方发起">我方发起</option>
                  <option value="对方发起">对方发起</option>
                  <option value="官方程序">官方程序</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">标的/对方商标名称</label>
                <input v-model.trim="form.target_name" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">标的注册号 / 案号</label>
                <input v-model.trim="form.target_reg_no" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">相对方</label>
                <input v-model.trim="form.counterparty" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">代理机构</label>
                <input v-model.trim="form.agency" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">提交日</label>
                <input v-model="form.filed_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">法定期限</label>
                <input v-model="form.deadline" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">当前状态</label>
                <select v-model="form.status" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="进行中">进行中</option>
                  <option value="已结案">已结案</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">审理结果</label>
                <select v-model="form.result" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="待定">待定</option>
                  <option value="成功">成功</option>
                  <option value="部分支持">部分支持</option>
                  <option value="和解">和解</option>
                  <option value="驳回">驳回</option>
                  <option value="撤回">撤回</option>
                </select>
              </div>
            </div>
            <div>
              <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">备注说明</label>
              <textarea v-model.trim="form.remark" rows="2" class="w-full p-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"></textarea>
            </div>
            <div class="flex justify-end gap-2 pt-2">
              <button type="button" class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] text-[13px] cursor-pointer" @click="modalOpen = false">取消</button>
              <button type="submit" :disabled="saving" class="h-9 px-5 rounded-full bg-[#4F46E5] text-white text-[13px] font-medium cursor-pointer">
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { Columns3, List, Loader2, Plus, Printer, Search, X } from 'lucide-vue-next';
import { apiFetch, authState, canEdit, formatDate, notify, statusPillClass } from '../api/client';
import { printTableA4 } from '../utils/printA4';

function printProcedures() {
  printTableA4({
    title: '知识产权争议与官方程序台账',
    subtitle: `在途 ${stats.value?.procedures?.active ?? activeRows.value.length} 件 · 已结案 ${stats.value?.procedures?.closed ?? closedRows.value.length} 件 · 共 ${rows.value.length} 件`,
    headers: ['#', '程序类型', '方向', '标的 / 商标名称', '注册号 / 案号', '对方当事人', '提交日', '法定期限', '状态', '审理结果'],
    rows: rows.value.map((r, i) => [
      i + 1,
      r.kind || '—',
      r.direction || '—',
      r.asset_name || r.target_name || '—',
      r.target_reg_no || r.case_no || '—',
      r.counterparty || '—',
      formatDate(r.filed_date || r.filing_date),
      formatDate(r.deadline),
      r.status || '进行中',
      r.result || '待定',
    ]),
    landscape: true,
  });
}

defineEmits(['open-asset']);

const editable = computed(() => canEdit());
const kinds = computed(() => authState.meta?.enums?.procedure_kind || ['驳回复审', '异议', '撤三', '无效宣告', '不予注册复审', '行政诉讼', '民事诉讼', '平台投诉', '其他']);

const viewMode = ref('list');
const loading = ref(true);
const rows = ref([]);
const total = ref(0);
const stats = ref(null);

const filters = reactive({ kind: '', direction: '', status: '', q: '' });

const activeRows = computed(() => rows.value.filter((r) => r.status !== '已结案'));
const closedRows = computed(() => rows.value.filter((r) => r.status === '已结案'));

const modalOpen = ref(false);
const saving = ref(false);
const editTarget = ref(null);
const form = reactive({
  kind: '驳回复审',
  direction: '我方发起',
  target_name: '',
  target_reg_no: '',
  counterparty: '',
  agency: '',
  filed_date: '',
  deadline: '',
  status: '进行中',
  result: '待定',
  remark: '',
});

function openModal(item) {
  editTarget.value = item;
  form.kind = item?.kind || '驳回复审';
  form.direction = item?.direction || '我方发起';
  form.target_name = item?.target_name || '';
  form.target_reg_no = item?.target_reg_no || '';
  form.counterparty = item?.counterparty || '';
  form.agency = item?.agency || '';
  form.filed_date = (item?.filed_date || '').slice(0, 10);
  form.deadline = (item?.deadline || '').slice(0, 10);
  form.status = item?.status || '进行中';
  form.result = item?.result || '待定';
  form.remark = item?.remark || '';
  modalOpen.value = true;
}

async function handleSave() {
  saving.value = true;
  try {
    const body = { ...form };
    if (editTarget.value) {
      if (editTarget.value.version) body.version = editTarget.value.version;
      await apiFetch(`/api/procedures/${editTarget.value.id}`, { method: 'PUT', body });
      notify('程序记录已更新', 'success');
    } else {
      await apiFetch('/api/procedures', { method: 'POST', body });
      notify('已新建官方程序', 'success');
    }
    modalOpen.value = false;
    await reload();
  } catch (err) {
    notify(err.message || '保存失败', 'error');
  } finally {
    saving.value = false;
  }
}

async function handleDelete(item) {
  if (!window.confirm(`确认删除「${item.kind} · ${item.target_name || ''}」？`)) return;
  try {
    await apiFetch(`/api/procedures/${item.id}`, { method: 'DELETE' });
    notify('已删除', 'success');
    await reload();
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

let timer = null;
watch(() => filters.q, () => {
  clearTimeout(timer);
  timer = setTimeout(reload, 220);
});

async function reload() {
  loading.value = true;
  try {
    const [res, s] = await Promise.all([
      apiFetch('/api/procedures', { params: { ...filters, page: 1, size: 200 } }),
      apiFetch('/api/stats'),
    ]);
    rows.value = res?.rows || [];
    total.value = res?.total || rows.value.length;
    stats.value = s;
  } finally {
    loading.value = false;
  }
}

onMounted(reload);
</script>
