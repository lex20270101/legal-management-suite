<template>
  <Transition name="drawer-backdrop">
    <div v-if="caseId" class="fixed inset-0 z-40 bg-black/20 backdrop-blur-[4px] flex justify-end p-3" @click.self="$emit('close')">
      <Transition name="drawer-slide" appear>
        <aside class="w-full max-w-[680px] h-full bg-white border border-[#E5E7EB] rounded-[22px] shadow-2xl flex flex-col overflow-hidden">
          <!-- Header -->
          <div class="flex items-center justify-between gap-3 px-6 py-4 border-b border-[#EFEFF4] shrink-0">
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="w-2 h-2 rounded-full bg-[#007AFF] shrink-0"></span>
              <h2 class="text-[16px] font-semibold text-[#111111] truncate">
                {{ detail?.case_no || `序号 #${detail?.legacy_no || caseId}` }} · {{ detail?.cause || detail?.case_type || '案件详情' }}
              </h2>
            </div>

            <div class="flex items-center gap-1.5 shrink-0">
              <button v-if="detail" type="button" class="h-8 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] inline-flex items-center gap-1 cursor-pointer" @click="printCaseDossierA4(detail)">
                <Printer class="w-3.5 h-3.5" :stroke-width="1.7" />
                <span>打印</span>
              </button>
              <template v-if="editable && detail">
                <button type="button" class="h-8 px-3 rounded-full bg-[#EFF6FF] text-[12px] font-medium text-[#1D4ED8] cursor-pointer" @click="$emit('next-stage', detail)">
                  + 续审程序
                </button>
                <button type="button" class="h-8 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] inline-flex items-center gap-1 cursor-pointer" @click="$emit('edit', detail)">
                  <Pencil class="w-3.5 h-3.5" :stroke-width="1.7" />
                  <span>编辑</span>
                </button>
                <button type="button" class="h-8 px-3 rounded-full bg-[#FEF3F2] text-[12px] font-medium text-[#B42318] inline-flex items-center gap-1 cursor-pointer" @click="handleDelete">
                  <Trash2 class="w-3.5 h-3.5" :stroke-width="1.7" />
                  <span>删除</span>
                </button>
              </template>
              <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="$emit('close')">
                <X class="w-4 h-4" :stroke-width="1.8" />
              </button>
            </div>
          </div>

          <!-- Tabs -->
          <div v-if="detail" class="px-6 pt-3 pb-2 border-b border-[#F2F2F7] flex items-center gap-1.5 overflow-x-auto shrink-0">
            <button
              v-for="tab in tabs"
              :key="tab.key"
              type="button"
              class="px-3 py-1.5 rounded-full text-[12px] font-medium whitespace-nowrap cursor-pointer num-tabular"
              :class="activeTab === tab.key ? 'bg-[#2563EB] text-white' : 'bg-[#F5F5F7] text-[#6E6E73] hover:text-[#111111]'"
              @click="activeTab = tab.key"
            >
              {{ tab.label }}
              <span v-if="tab.count !== undefined" class="ml-1 opacity-75">{{ tab.count }}</span>
            </button>
          </div>

          <!-- Body -->
          <div class="flex-1 overflow-y-auto px-6 py-5 space-y-5">
            <div v-if="loading" class="py-16 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
              <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
              <span class="text-[13px]">正在加载案件卷宗...</span>
            </div>

            <template v-else-if="detail">
              <!-- Tab 1: Basic -->
              <template v-if="activeTab === 'basic'">
                <div class="p-4 rounded-[16px] bg-[#F9FAFB] border border-[#EFEFF4] space-y-2.5">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="px-2.5 py-0.5 rounded-full bg-white border border-[#E5E7EB] text-[11.5px] font-medium">{{ detail.case_type }}</span>
                    <span v-if="detail.stage" class="px-2.5 py-0.5 rounded-full bg-white border border-[#E5E7EB] text-[11.5px]">{{ detail.stage }}</span>
                    <span class="px-2.5 py-0.5 rounded-full text-[11.5px] font-medium border" :class="statusPillClass(detail.status)">{{ detail.status || '进行中' }}</span>
                    <span v-if="detail.role" class="px-2.5 py-0.5 rounded-full bg-[#EFF6FF] text-[#1D4ED8] text-[11.5px]">我方：{{ detail.role }}</span>
                    <span v-if="detail.legacy_no" class="px-2.5 py-0.5 rounded-full bg-[#F5F5F7] text-[#6E6E73] text-[11.5px] num-tabular">序号 #{{ detail.legacy_no }}</span>
                  </div>
                  <div class="text-[13.5px] text-[#111111] font-medium">
                    {{ detail.plaintiff || '—' }} <span class="text-[#8E8E93] font-normal mx-1">vs</span> {{ detail.defendant || '—' }}
                  </div>
                </div>

                <div v-if="detailAudit.anomalies.length || detailAudit.missing.length" class="p-3.5 rounded-[14px] bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] space-y-1">
                  <div v-for="(item, idx) in detailAudit.anomalies" :key="idx" class="font-medium text-[#B45309]">· {{ item.msg }}</div>
                  <div v-if="detailAudit.missing.length">
                    <span class="font-semibold text-[#B45309]">漏填项：</span>{{ detailAudit.missing.join('、') }}
                  </div>
                </div>

                <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <div v-for="f in metaFields" :key="f.label" class="p-3 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4]">
                    <div class="text-[11px] text-[#8E8E93]">{{ f.label }}</div>
                    <div class="text-[13px] font-medium text-[#111111] mt-1 num-tabular break-all">{{ f.value }}</div>
                  </div>
                </div>

                <div v-if="detail.claim" class="space-y-1.5">
                  <div class="text-[12px] font-semibold text-[#8E8E93]">诉讼请求</div>
                  <div class="p-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] text-[13px] text-[#374151] whitespace-pre-wrap">{{ detail.claim }}</div>
                </div>

                <div v-if="detail.result" class="space-y-1.5">
                  <div class="text-[12px] font-semibold text-[#8E8E93]">裁判结果</div>
                  <div class="p-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] text-[13px] text-[#374151] whitespace-pre-wrap">{{ detail.result }}</div>
                </div>

                <div v-if="detail.remark" class="space-y-1.5">
                  <div class="text-[12px] font-semibold text-[#8E8E93]">备注</div>
                  <div class="p-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] text-[13px] text-[#374151] whitespace-pre-wrap">{{ detail.remark }}</div>
                </div>
              </template>

              <!-- Tab 2: Related Procedures -->
              <template v-else-if="activeTab === 'procedures'">
                <div class="space-y-2.5">
                  <button
                    v-for="p in detail.procedures || []"
                    :key="p.id"
                    type="button"
                    class="w-full p-3.5 rounded-[14px] bg-[#F9FAFB] hover:bg-[#F2F2F7] border border-[#EFEFF4] flex items-center justify-between text-left cursor-pointer"
                    @click="loadDetail(p.id)"
                  >
                    <div class="min-w-0">
                      <div class="text-[13.5px] font-semibold text-[#111111] truncate">{{ p.stage || '程序' }} · {{ p.case_no || `序号#${p.legacy_no}` }}</div>
                      <div class="text-[11.5px] text-[#6E6E73] num-tabular mt-0.5">{{ p.authority || '—' }} · 开庭 {{ formatDate(p.hearing_date) }}</div>
                    </div>
                    <span class="px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0" :class="statusPillClass(p.status)">{{ p.status || '进行中' }}</span>
                  </button>
                  <div v-if="!detail.procedures?.length" class="py-10 text-center text-[13px] text-[#8E8E93]">暂无关联审级程序</div>
                </div>
              </template>

              <!-- Tab 3: Tasks -->
              <template v-else-if="activeTab === 'tasks'">
                <form v-if="editable" class="flex items-center gap-2" @submit.prevent="addTask">
                  <input v-model.trim="taskTitle" type="text" placeholder="添加新办案待办..." class="flex-1 h-9.5 px-3.5 rounded-full bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                  <input v-model="taskDue" type="date" class="h-9.5 px-2.5 rounded-full bg-[#F9FAFB] border border-[#E5E7EB] text-[12px]" />
                  <button type="submit" :disabled="!taskTitle" class="h-9.5 px-4 rounded-full bg-[#2563EB] text-white text-[12.5px] font-medium cursor-pointer">新增</button>
                </form>
                <div class="space-y-2">
                  <div v-for="t in detail.tasks || []" :key="t.id" class="p-3 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-2">
                    <div class="min-w-0">
                      <div class="text-[13px] font-medium text-[#111111]" :class="t.status === '已完成' ? 'line-through opacity-60' : ''">{{ t.title }}</div>
                      <div class="text-[11.5px] text-[#8E8E93] num-tabular">{{ t.owner || '—' }} · 截止 {{ formatDate(t.due_date) }}</div>
                    </div>
                    <button v-if="editable" type="button" class="text-[12px] text-[#007AFF] hover:underline cursor-pointer" @click="toggleTask(t)">
                      {{ t.status === '已完成' ? '重开' : '完成' }}
                    </button>
                  </div>
                  <div v-if="!detail.tasks?.length" class="py-10 text-center text-[13px] text-[#8E8E93]">暂无待办事项</div>
                </div>
              </template>

              <!-- Tab 4: Notes -->
              <template v-else-if="activeTab === 'notes'">
                <form v-if="editable" class="flex items-center gap-2" @submit.prevent="addNote">
                  <input v-model.trim="noteText" type="text" placeholder="添加办案进展与纪要..." class="flex-1 h-9.5 px-3.5 rounded-full bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                  <button type="submit" :disabled="!noteText" class="h-9.5 px-4 rounded-full bg-[#2563EB] text-white text-[12.5px] font-medium cursor-pointer">记录</button>
                </form>
                <div class="space-y-2">
                  <div v-for="n in detail.notes || []" :key="n.id" class="p-3 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-start justify-between gap-3">
                    <div>
                      <div class="text-[13px] text-[#111111] whitespace-pre-wrap">{{ n.content }}</div>
                      <div class="text-[11.5px] text-[#8E8E93] mt-1 num-tabular">{{ n.author }} · {{ n.ts }}</div>
                    </div>
                    <button v-if="editable" type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="deleteNote(n.id)">删除</button>
                  </div>
                  <div v-if="!detail.notes?.length" class="py-10 text-center text-[13px] text-[#8E8E93]">暂无办案纪要</div>
                </div>
              </template>

              <!-- Tab 5: History -->
              <template v-else>
                <div class="space-y-2">
                  <div v-for="h in detail.history || []" :key="h.id" class="p-3 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4]">
                    <div class="text-[13px] text-[#111111]">{{ h.summary }}</div>
                    <div class="text-[11.5px] text-[#8E8E93] mt-1 num-tabular">{{ h.actor_name }} · {{ h.ts }}</div>
                  </div>
                  <div v-if="!detail.history?.length" class="py-10 text-center text-[13px] text-[#8E8E93]">暂无审计日志</div>
                </div>
              </template>
            </template>
          </div>
        </aside>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { Loader2, Pencil, Printer, Trash2, X } from 'lucide-vue-next';
import { apiFetch, canEdit, formatAmount, formatDate, notify, statusPillClass } from '../api/client';
import { printCaseDossierA4 } from '../utils/printA4';
import { auditCaseRecord } from '../utils/caseValidation';
import { askConfirm } from '../utils/confirm';

const props = defineProps({ caseId: [Number, String, null] });
const emit = defineEmits(['close', 'edit', 'next-stage', 'changed']);

const loading = ref(false);
const detail = ref(null);
const activeTab = ref('basic');
const taskTitle = ref('');
const taskDue = ref('');
const noteText = ref('');
const editable = computed(() => canEdit());
const detailAudit = computed(() => (detail.value ? auditCaseRecord(detail.value) : { missing: [], anomalies: [] }));

const tabs = computed(() => {
  const d = detail.value;
  if (!d) return [];
  return [
    { key: 'basic', label: '基础档案' },
    { key: 'procedures', label: '关联程序', count: d.procedures?.length || 0 },
    { key: 'tasks', label: '办案待办', count: d.tasks?.length || 0 },
    { key: 'notes', label: '跟进纪要', count: d.notes?.length || 0 },
    { key: 'history', label: '审计日志', count: d.history?.length || 0 },
  ];
});

const metaFields = computed(() => {
  const c = detail.value;
  if (!c) return [];
  return [
    { label: '审理机关', value: c.authority || '—' },
    { label: '法院层级 / 地区', value: [c.court_level, c.region].filter(Boolean).join(' · ') || '—' },
    { label: '涉案部门', value: c.dept || '—' },
    { label: '承办人 / 负责', value: c.owner || c.handler || '—' },
    { label: '诉求标的额', value: formatAmount(c.claim_amount) },
    { label: '判裁金额 / 比例', value: `${formatAmount(c.award_amount)}${c.award_ratio !== null && c.award_ratio !== undefined ? ` (${Math.round(c.award_ratio * 100)}%)` : ''}` },
    { label: '收案日期', value: formatDate(c.received_date) },
    { label: '开庭日期', value: formatDate(c.hearing_date) },
    { label: '结案日期', value: formatDate(c.closed_date) },
    { label: '外聘律所', value: c.agent || '—' },
    { label: '财产保全', value: c.preservation || '—' },
    { label: '最后更新', value: [c.updated_by, formatDate(c.updated_at)].filter((x) => x && x !== '—').join(' · ') || '—' },
  ];
});

async function loadDetail(id) {
  if (!id) {
    detail.value = null;
    return;
  }
  loading.value = true;
  try {
    detail.value = await apiFetch(`/api/cases/${id}`);
  } finally {
    loading.value = false;
  }
}

watch(() => props.caseId, (id) => {
  activeTab.value = 'basic';
  loadDetail(id);
}, { immediate: true });

defineExpose({ reload: () => loadDetail(props.caseId) });

async function handleDelete() {
  if (!detail.value) return;
  const ok = await askConfirm({
    title: '删除案件档案',
    message: `确认删除案件「${detail.value.case_no || detail.value.id}」？删除后关联程序记录可能受影响。`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  try {
    await apiFetch(`/api/cases/${detail.value.id}`, { method: 'DELETE' });
    notify('案件已删除', 'success');
    emit('changed');
    emit('close');
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

async function addTask() {
  if (!taskTitle.value || !detail.value) return;
  try {
    await apiFetch('/api/tasks', { method: 'POST', body: { case_id: detail.value.id, title: taskTitle.value, due_date: taskDue.value || null } });
    taskTitle.value = '';
    taskDue.value = '';
    notify('已新增待办', 'success');
    await loadDetail(detail.value.id);
  } catch (err) {
    notify(err.message || '创建失败', 'error');
  }
}

async function toggleTask(t) {
  try {
    await apiFetch(`/api/tasks/${t.id}`, { method: 'PUT', body: { status: t.status === '已完成' ? '待办' : '已完成' } });
    await loadDetail(detail.value.id);
  } catch (err) {
    notify(err.message || '更新失败', 'error');
  }
}

async function addNote() {
  if (!noteText.value || !detail.value) return;
  try {
    await apiFetch(`/api/cases/${detail.value.id}/notes`, { method: 'POST', body: { content: noteText.value } });
    noteText.value = '';
    notify('已添加纪要', 'success');
    await loadDetail(detail.value.id);
  } catch (err) {
    notify(err.message || '添加失败', 'error');
  }
}

async function deleteNote(nid) {
  try {
    await apiFetch(`/api/notes/${nid}`, { method: 'DELETE' });
    await loadDetail(detail.value.id);
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}
</script>
