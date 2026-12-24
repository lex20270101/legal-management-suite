<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-baseline gap-2.5">
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">办案待办</h1>
        <span class="text-[12.5px] text-[#8E8E93] num-tabular">待办 {{ openCount }} · 逾期 {{ overdueCount }}</span>
      </div>
      <div class="flex items-center gap-2">
        <button type="button" class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer" @click="printTasks">
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <button v-if="editable" type="button" class="h-9 px-4 rounded-full bg-[#2563EB] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 cursor-pointer" @click="modalOpen = true">
          <Plus class="w-3.5 h-3.5" :stroke-width="1.9" />
          <span>新建待办</span>
        </button>
      </div>
    </div>

    <div class="apple-card p-3.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap gap-1.5">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          class="px-3 py-1.5 rounded-full text-[12px] font-medium cursor-pointer"
          :class="filterStatus === tab.key ? 'bg-[#2563EB] text-white' : 'bg-[#F5F5F7] text-[#6E6E73]'"
          @click="filterStatus = tab.key; reload()"
        >
          {{ tab.label }}
        </button>
      </div>
      <input v-model="kw" type="text" placeholder="搜索待办、案号、负责人..." class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px] min-w-[220px]" />
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载待办事项...</span>
    </div>

    <div v-else class="apple-card overflow-hidden">
      <div class="divide-y divide-[#F2F2F7]">
        <div v-for="t in rows" :key="t.id" class="px-5 py-3.5 flex items-center justify-between gap-4 hover:bg-[#F8FAFC] transition">
          <div class="flex items-start gap-3 min-w-0">
            <input
              v-if="editable"
              type="checkbox"
              :checked="t.status === '已完成'"
              class="w-4 h-4 mt-1 rounded border-[#D1D5DB] cursor-pointer"
              @change="toggleDone(t)"
            />
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span class="text-[13.5px] font-medium text-[#111111]" :class="t.status === '已完成' ? 'line-through opacity-50' : ''">{{ t.title }}</span>
                <span v-if="t.overdue && t.status !== '已完成'" class="px-2 py-0.5 rounded-full bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA] text-[11px]">已逾期</span>
              </div>
              <div class="text-[12px] text-[#6E6E73] mt-0.5 num-tabular flex flex-wrap gap-2">
                <button v-if="t.case_id" type="button" class="text-[#007AFF] hover:underline cursor-pointer" @click="$emit('open-case', t.case_id)">
                  {{ t.case_no || `案件 #${t.case_id}` }}
                </button>
                <span>{{ t.owner || '—' }}</span>
                <span v-if="t.due_date">截止 {{ formatDate(t.due_date) }}</span>
              </div>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span class="px-2.5 py-0.5 rounded-full text-[11px] border" :class="statusPillClass(t.priority)">{{ t.priority || '中' }}</span>
            <button v-if="editable" type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="delTask(t)">删除</button>
          </div>
        </div>
        <div v-if="!rows.length" class="py-14 text-center text-[13px] text-[#8E8E93]">暂无待办事项</div>
      </div>
    </div>

    <!-- Modal -->
    <Transition name="drawer-backdrop">
      <div v-if="modalOpen" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="modalOpen = false">
        <div class="w-full max-w-[460px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <h2 class="text-[16px] font-semibold">新建待办</h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="modalOpen = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <form class="p-6 space-y-4" @submit.prevent="createTask">
            <div>
              <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">待办内容 *</label>
              <input v-model.trim="form.title" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">截止日期</label>
                <input v-model="form.due_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">优先级</label>
                <select v-model="form.priority" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="高">高</option>
                  <option value="中">中</option>
                  <option value="低">低</option>
                </select>
              </div>
            </div>
            <div class="flex justify-end gap-2 pt-2">
              <button type="button" class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] text-[13px] cursor-pointer" @click="modalOpen = false">取消</button>
              <button type="submit" class="h-9 px-5 rounded-full bg-[#2563EB] text-white text-[13px] font-medium cursor-pointer">保存</button>
            </div>
          </form>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, onActivated, onMounted, reactive, ref, watch } from 'vue';
import { Loader2, Plus, Printer, X } from 'lucide-vue-next';
import { apiFetch, cacheEpoch, canEdit, formatDate, notify, statusPillClass } from '../api/client';
import { printTableA4 } from '../utils/printA4';

defineEmits(['open-case']);

const editable = computed(() => canEdit());
const loading = ref(true);
const rows = ref([]);
const openCount = ref(0);
const overdueCount = ref(0);
const filterStatus = ref('open');
const kw = ref('');
const modalOpen = ref(false);
const form = reactive({ title: '', due_date: '', priority: '中' });

const tabs = [
  { key: 'open', label: '待办中' },
  { key: 'overdue', label: '已逾期' },
  { key: 'done', label: '已完成' },
  { key: 'all', label: '全部' },
];

async function toggleDone(t) {
  try {
    await apiFetch(`/api/tasks/${t.id}`, { method: 'PUT', body: { status: t.status === '已完成' ? '待办' : '已完成' } });
    await reload();
  } catch (err) {
    notify(err.message || '操作失败', 'error');
  }
}

async function createTask() {
  try {
    await apiFetch('/api/tasks', { method: 'POST', body: { ...form, due_date: form.due_date || null } });
    form.title = '';
    form.due_date = '';
    modalOpen.value = false;
    notify('已创建待办', 'success');
    await reload();
  } catch (err) {
    notify(err.message || '创建失败', 'error');
  }
}

async function delTask(t) {
  if (!window.confirm(`确认删除「${t.title}」？`)) return;
  try {
    await apiFetch(`/api/tasks/${t.id}`, { method: 'DELETE' });
    await reload();
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

let timer = null;
watch(kw, () => { clearTimeout(timer); timer = setTimeout(reload, 220); });

async function reload() {
  loading.value = true;
  try {
    const res = await apiFetch('/api/tasks', { params: { status: filterStatus.value === 'all' ? '' : filterStatus.value, q: kw.value.trim(), size: 200 } });
    rows.value = res?.rows || [];
    openCount.value = res?.open || 0;
    overdueCount.value = res?.overdue || 0;
  } finally {
    loading.value = false;
  }
}

let seenEpoch = cacheEpoch.value;

function printTasks() {
  const lbl = tabs.find((t) => t.key === filterStatus.value)?.label || '全部';
  printTableA4({
    title: '办案待办事项清单',
    subtitle: `筛选：${lbl} · 待办 ${openCount.value} 项 · 逾期 ${overdueCount.value} 项`,
    headers: ['#', '待办事项', '关联案号', '负责人', '优先级', '截止日期', '状态'],
    rows: rows.value.map((t, i) => [
      i + 1,
      t.title,
      t.case_no || (t.case_id ? `案件 #${t.case_id}` : '—'),
      t.owner || '—',
      t.priority || '中',
      formatDate(t.due_date),
      t.overdue && t.status !== '已完成' ? '已逾期' : (t.status || '待办'),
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
