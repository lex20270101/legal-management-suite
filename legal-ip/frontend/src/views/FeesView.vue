<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">费用台账</h1>
      </div>
      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer"
          @click="printFeesTab"
        >
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
          <button
            v-for="t in tabs"
            :key="t.key"
            type="button"
            class="px-3.5 py-1 rounded-full text-[12.5px] font-medium transition cursor-pointer"
            :class="tab === t.key ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="tab = t.key"
          >
            {{ t.label }}
          </button>
        </div>

        <button
          v-if="editable"
          type="button"
          class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="openModal(null)"
        >
          <Plus class="w-3.5 h-3.5" :stroke-width="1.9" />
          <span>新建{{ tabLabel }}</span>
        </button>
      </div>
    </div>

    <div v-if="tab === 'fees'" class="apple-card p-4 flex flex-wrap items-center justify-between gap-3">
      <div class="text-[13px] text-[#6E6E73] num-tabular">
        累计费用：<strong class="text-[18px] text-[#111111] ml-1">¥{{ Number(feesTotal).toLocaleString('zh-CN', { maximumFractionDigits: 2 }) }}</strong>
      </div>
      <span class="text-[12px] text-[#8E8E93] num-tabular">共 {{ fees.length }} 笔记录</span>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载数据...</span>
    </div>

    <!-- Fees -->
    <div v-else-if="tab === 'fees'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'ip_fees'" class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">费用类别</th>
              <th class="py-3 px-3 whitespace-nowrap">关联资产</th>
              <th class="py-3 px-3 whitespace-nowrap">金额 (元)</th>
              <th class="py-3 px-3 whitespace-nowrap">付款主体 / 代理机构</th>
              <th class="py-3 px-3 whitespace-nowrap">支付日期</th>
              <th v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="f in fees" :key="f.id" class="hover:bg-[#F8FAFC] transition">
              <td class="py-3 pl-5 pr-3 font-medium text-[#111111]">{{ f.category || '其他' }}</td>
              <td class="py-3 px-3 max-w-[220px]">
                <button
                  v-if="f.asset_id"
                  type="button"
                  class="text-[#007AFF] hover:underline truncate block max-w-full cursor-pointer"
                  @click="$emit('open-asset', f.asset_id)"
                >
                  {{ f.asset_name || `资产 #${f.asset_id}` }}
                </button>
                <span v-else class="text-[#8E8E93]">{{ f.remark || '—' }}</span>
              </td>
              <td class="py-3 px-3 font-semibold text-[#111111] num-tabular">¥{{ Number(f.amount || 0).toLocaleString('zh-CN') }}</td>
              <td class="py-3 px-3 text-[#4B5563]">{{ f.payer || '—' }} {{ f.agency ? `· ${f.agency}` : '' }}</td>
              <td class="py-3 px-3 text-[#6E6E73] num-tabular">{{ formatDate(f.pay_date) }}</td>
              <td v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline mr-3 cursor-pointer" @click="openModal(f)">编辑</button>
                <button type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(f, 'fees')">删除</button>
              </td>
            </tr>
            <tr v-if="!fees.length"><td colspan="6" class="py-12 text-center text-[#8E8E93]">暂无费用记录</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Agencies -->
    <div v-else-if="tab === 'agencies'" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <div v-for="ag in agencies" :key="ag.id" class="apple-card p-5 space-y-2">
        <div class="flex items-start justify-between gap-2">
          <div class="text-[15px] font-semibold text-[#111111]">{{ ag.name }}</div>
          <div v-if="editable" class="flex gap-2 shrink-0 text-[12px]">
            <button type="button" class="text-[#007AFF] hover:underline cursor-pointer" @click="openModal(ag)">编辑</button>
            <button type="button" class="text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(ag, 'agencies')">删除</button>
          </div>
        </div>
        <div class="text-[12.5px] text-[#6E6E73] num-tabular">
          联系人：{{ ag.contact || '—' }} · 电话：{{ ag.phone || '—' }}
        </div>
        <div v-if="ag.remark" class="text-[12px] text-[#8E8E93]">{{ ag.remark }}</div>
      </div>
    </div>

    <!-- Entities -->
    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <div v-for="en in entities" :key="en.id" class="apple-card p-5 space-y-2">
        <div class="flex items-start justify-between gap-2">
          <div class="text-[15px] font-semibold text-[#111111]">{{ en.name }}</div>
          <div v-if="editable" class="flex gap-2 shrink-0 text-[12px]">
            <button type="button" class="text-[#007AFF] hover:underline cursor-pointer" @click="openModal(en)">编辑</button>
            <button type="button" class="text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(en, 'entities')">删除</button>
          </div>
        </div>
        <div class="text-[12.5px] text-[#6E6E73]">
          简称：{{ en.short_name || '—' }} · 法域：{{ en.region || '中国大陆' }}
        </div>
        <div v-if="en.remark" class="text-[12px] text-[#8E8E93]">{{ en.remark }}</div>
      </div>
    </div>

    <!-- Modal -->
    <Transition name="drawer-backdrop">
      <div v-if="modalOpen" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="modalOpen = false">
        <div class="w-full max-w-[520px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <h2 class="text-[16px] font-semibold">{{ editTarget ? '编辑' : '新建' }}{{ tabLabel }}</h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="modalOpen = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <form class="p-6 space-y-4" @submit.prevent="handleSave">
            <div v-if="tab === 'fees'" class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">费用类别</label>
                <select v-model="feeForm.category" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="官费">官费</option>
                  <option value="代理费">代理费</option>
                  <option value="续展费">续展费</option>
                  <option value="年费">年费</option>
                  <option value="维权费">维权费</option>
                  <option value="其他">其他</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">金额 (元) *</label>
                <input v-model.number="feeForm.amount" type="number" step="0.01" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">支付日期</label>
                <input v-model="feeForm.pay_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">付款主体</label>
                <input v-model.trim="feeForm.payer" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div class="col-span-2">
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">备注</label>
                <input v-model.trim="feeForm.remark" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
            </div>

            <div v-else-if="tab === 'agencies'" class="space-y-3">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">机构名称 *</label>
                <input v-model.trim="agForm.name" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div class="grid grid-cols-2 gap-3">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">联系人</label>
                  <input v-model.trim="agForm.contact" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">联系电话</label>
                  <input v-model.trim="agForm.phone" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                </div>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">备注</label>
                <input v-model.trim="agForm.remark" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
            </div>

            <div v-else class="space-y-3">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">主体名称 *</label>
                <input v-model.trim="enForm.name" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div class="grid grid-cols-2 gap-3">
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">简称</label>
                  <input v-model.trim="enForm.short_name" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                </div>
                <div>
                  <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">地区</label>
                  <input v-model.trim="enForm.region" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
                </div>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">备注</label>
                <input v-model.trim="enForm.remark" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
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
import { computed, onMounted, reactive, ref } from 'vue';
import { Loader2, Plus, Printer, X } from 'lucide-vue-next';
import { apiFetch, canEdit, formatDate, notify } from '../api/client';
import { printTableA4 } from '../utils/printA4';

function printFeesTab() {
  if (tab.value === 'fees') {
    printTableA4({
      title: '知识产权费用明细台账',
      subtitle: `累计费用：¥${Number(feesTotal.value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 2 })} · 共 ${fees.value.length} 笔`,
      headers: ['#', '费用类别', '关联资产 / 摘要', '金额 (元)', '付款主体', '代理机构', '支付日期'],
      rows: fees.value.map((f, i) => [
        i + 1,
        f.category || '其他',
        f.asset_name || f.remark || '—',
        `¥${Number(f.amount || 0).toLocaleString('zh-CN')}`,
        f.payer || '—',
        f.agency || '—',
        formatDate(f.pay_date),
      ]),
      landscape: true,
    });
  } else if (tab.value === 'agencies') {
    printTableA4({
      title: '合作代理机构名录',
      subtitle: `共 ${agencies.value.length} 家`,
      headers: ['#', '机构名称', '联系人', '联系电话', '备注'],
      rows: agencies.value.map((ag, i) => [i + 1, ag.name, ag.contact || '—', ag.phone || '—', ag.remark || '—']),
      landscape: false,
    });
  } else {
    printTableA4({
      title: '集团知识产权权利主体清单',
      subtitle: `共 ${entities.value.length} 家主体`,
      headers: ['#', '主体名称', '简称', '所属法域', '备注'],
      rows: entities.value.map((en, i) => [i + 1, en.name, en.short_name || '—', en.region || '中国大陆', en.remark || '—']),
      landscape: false,
    });
  }
}

defineEmits(['open-asset']);

const editable = computed(() => canEdit());
const tab = ref('fees');
const tabs = [
  { key: 'fees', label: '费用台账' },
  { key: 'agencies', label: '代理机构' },
  { key: 'entities', label: '权利人' },
];
const tabLabel = computed(() => tabs.find((t) => t.key === tab.value)?.label || '记录');

const loading = ref(true);
const fees = ref([]);
const agencies = ref([]);
const entities = ref([]);

const feesTotal = computed(() => fees.value.reduce((s, x) => s + Number(x.amount || 0), 0));

const modalOpen = ref(false);
const saving = ref(false);
const editTarget = ref(null);
const feeForm = reactive({ category: '官费', amount: '', pay_date: '', payer: '', remark: '' });
const agForm = reactive({ name: '', contact: '', phone: '', remark: '' });
const enForm = reactive({ name: '', short_name: '', region: '中国大陆', remark: '' });

function openModal(item) {
  editTarget.value = item;
  if (tab.value === 'fees') {
    feeForm.category = item?.category || '官费';
    feeForm.amount = item?.amount ?? '';
    feeForm.pay_date = (item?.pay_date || '').slice(0, 10);
    feeForm.payer = item?.payer || '';
    feeForm.remark = item?.remark || '';
  } else if (tab.value === 'agencies') {
    agForm.name = item?.name || '';
    agForm.contact = item?.contact || '';
    agForm.phone = item?.phone || '';
    agForm.remark = item?.remark || '';
  } else {
    enForm.name = item?.name || '';
    enForm.short_name = item?.short_name || '';
    enForm.region = item?.region || '中国大陆';
    enForm.remark = item?.remark || '';
  }
  modalOpen.value = true;
}

async function handleSave() {
  saving.value = true;
  const resName = tab.value;
  try {
    const body = resName === 'fees' ? { ...feeForm } : resName === 'agencies' ? { ...agForm } : { ...enForm };
    if (editTarget.value) {
      if (editTarget.value.version) body.version = editTarget.value.version;
      await apiFetch(`/api/${resName}/${editTarget.value.id}`, { method: 'PUT', body });
      notify('已保存更改', 'success');
    } else {
      await apiFetch(`/api/${resName}`, { method: 'POST', body });
      notify('已新建记录', 'success');
    }
    modalOpen.value = false;
    await reload();
  } catch (err) {
    notify(err.message || '保存失败', 'error');
  } finally {
    saving.value = false;
  }
}

async function handleDelete(item, resName) {
  if (!window.confirm('确认删除这条记录？')) return;
  try {
    await apiFetch(`/api/${resName}/${item.id}`, { method: 'DELETE' });
    notify('已删除', 'success');
    await reload();
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

async function reload() {
  loading.value = true;
  try {
    const [f, a, e] = await Promise.all([
      apiFetch('/api/fees', { params: { page: 1, size: 500 } }),
      apiFetch('/api/agencies', { params: { page: 1, size: 500 } }),
      apiFetch('/api/entities', { params: { page: 1, size: 500 } }),
    ]);
    fees.value = f?.rows || [];
    agencies.value = a?.rows || [];
    entities.value = e?.rows || [];
  } finally {
    loading.value = false;
  }
}

onMounted(reload);
</script>
