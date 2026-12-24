<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">许可与权属</h1>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer"
          @click="printCurrentTab"
        >
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12.5px] font-medium transition cursor-pointer"
            :class="tab === 'licenses' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="tab = 'licenses'"
          >
            许可备案 ({{ licenses.length }})
          </button>
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12.5px] font-medium transition cursor-pointer"
            :class="tab === 'transfers' ? 'bg-[#4F46E5] text-white' : 'text-[#6E6E73] hover:text-[#111111]'"
            @click="tab = 'transfers'"
          >
            权属变动 ({{ transfers.length }})
          </button>
        </div>

        <button
          v-if="editable"
          type="button"
          class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="openModal(null)"
        >
          <Plus class="w-3.5 h-3.5" :stroke-width="1.9" />
          <span>{{ tab === 'licenses' ? '新建许可' : '新建变动' }}</span>
        </button>
      </div>
    </div>

    <div class="apple-card p-3.5 flex items-center justify-between gap-3">
      <div class="text-[12.5px] text-[#6E6E73] num-tabular">
        <span v-if="tab === 'licenses'">
          其中未备案：<strong class="text-[#B42318]">{{ licenses.filter((x) => (x.recorded || '未备案') === '未备案').length }}</strong> 件
        </span>
        <span v-else>
          办理中：<strong class="text-[#007AFF]">{{ transfers.filter((x) => x.status === '办理中').length }}</strong> 件
        </span>
      </div>
      <div class="relative min-w-[240px] max-w-[300px] flex-1">
        <Search class="w-3.5 h-3.5 text-[#8E8E93] absolute left-3 top-1/2 -translate-y-1/2" :stroke-width="1.8" />
        <input v-model="kw" type="text" placeholder="筛选资产、许可方/被许可方、文号..." class="w-full h-9 pl-8.5 pr-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" />
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载记录...</span>
    </div>

    <!-- Licenses Table -->
    <div v-else-if="tab === 'licenses'" class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'ip_licenses'" class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">许可资产</th>
              <th class="py-3 px-3 whitespace-nowrap">许可方 → 被许可方</th>
              <th class="py-3 px-3 whitespace-nowrap">类型</th>
              <th class="py-3 px-3 whitespace-nowrap">许可期限</th>
              <th class="py-3 px-3 whitespace-nowrap">备案状态</th>
              <th v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="l in filteredLicenses" :key="l.id" class="hover:bg-[#F8FAFC] transition">
              <td class="py-3 pl-5 pr-3 max-w-[220px]">
                <button
                  v-if="l.asset_id"
                  type="button"
                  class="font-medium text-[#007AFF] hover:underline truncate block max-w-full cursor-pointer"
                  @click="$emit('open-asset', l.asset_id)"
                >
                  {{ l.asset_name || `资产 #${l.asset_id}` }}
                </button>
                <span v-else class="font-medium text-[#111111]">{{ l.asset_name || '—' }}</span>
                <div v-if="l.reg_no" class="text-[11.5px] text-[#8E8E93] num-tabular">{{ l.reg_no }}</div>
              </td>
              <td class="py-3 px-3">
                <div class="text-[#111111]">{{ l.licensor || '—' }} → {{ l.licensee }}</div>
                <div v-if="l.contract_no" class="text-[11.5px] text-[#8E8E93] num-tabular">合同 {{ l.contract_no }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap text-[#374151]">{{ l.license_type || '普通' }}</td>
              <td class="py-3 px-3 whitespace-nowrap num-tabular text-[#6E6E73]">
                {{ formatDate(l.start_date) }} ~ {{ formatDate(l.end_date) }}
              </td>
              <td class="py-3 px-3 whitespace-nowrap">
                <span class="px-2.5 py-0.5 rounded-full text-[11.5px] font-medium border" :class="statusPillClass(l.recorded || '未备案')">
                  {{ l.recorded || '未备案' }}
                </span>
              </td>
              <td v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline mr-3 cursor-pointer" @click="openModal(l)">编辑</button>
                <button type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(l, 'licenses')">删除</button>
              </td>
            </tr>
            <tr v-if="!filteredLicenses.length"><td colspan="6" class="py-12 text-center text-[#8E8E93]">暂无许可记录</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Transfers Table -->
    <div v-else class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'ip_transfers'" class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">关联资产</th>
              <th class="py-3 px-3 whitespace-nowrap">变动类型</th>
              <th class="py-3 px-3 whitespace-nowrap">转出方 → 转入方</th>
              <th class="py-3 px-3 whitespace-nowrap">申请 / 核准日</th>
              <th class="py-3 px-3 whitespace-nowrap">状态</th>
              <th v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="t in filteredTransfers" :key="t.id" class="hover:bg-[#F8FAFC] transition">
              <td class="py-3 pl-5 pr-3 max-w-[220px]">
                <button
                  v-if="t.asset_id"
                  type="button"
                  class="font-medium text-[#007AFF] hover:underline truncate block max-w-full cursor-pointer"
                  @click="$emit('open-asset', t.asset_id)"
                >
                  {{ t.asset_name || `资产 #${t.asset_id}` }}
                </button>
                <span v-else>{{ t.asset_name || '—' }}</span>
              </td>
              <td class="py-3 px-3 whitespace-nowrap font-medium text-[#111111]">{{ t.kind }}</td>
              <td class="py-3 px-3">{{ t.from_party || '—' }} → {{ t.to_party || '—' }}</td>
              <td class="py-3 px-3 whitespace-nowrap num-tabular text-[#6E6E73]">
                {{ formatDate(t.apply_date) }} / {{ formatDate(t.approve_date) }}
              </td>
              <td class="py-3 px-3 whitespace-nowrap">
                <span class="px-2.5 py-0.5 rounded-full text-[11.5px] font-medium border" :class="statusPillClass(t.status)">
                  {{ t.status || '办理中' }}
                </span>
              </td>
              <td v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline mr-3 cursor-pointer" @click="openModal(t)">编辑</button>
                <button type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(t, 'transfers')">删除</button>
              </td>
            </tr>
            <tr v-if="!filteredTransfers.length"><td colspan="6" class="py-12 text-center text-[#8E8E93]">暂无权属变动记录</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Form Modal -->
    <Transition name="drawer-backdrop">
      <div v-if="modalOpen" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="modalOpen = false">
        <div class="w-full max-w-[560px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <h2 class="text-[16px] font-semibold">
              {{ editTarget ? '编辑' : '新建' }}{{ tab === 'licenses' ? '商标许可' : '权属变动' }}
            </h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="modalOpen = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <form class="p-6 space-y-4" @submit.prevent="handleSave">
            <div v-if="tab === 'licenses'" class="grid grid-cols-2 gap-4">
              <div class="col-span-2">
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">许可资产名称 *</label>
                <input v-model.trim="licForm.asset_name" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">许可方</label>
                <input v-model.trim="licForm.licensor" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">被许可方 *</label>
                <input v-model.trim="licForm.licensee" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">许可类型</label>
                <select v-model="licForm.license_type" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="普通">普通</option>
                  <option value="排他">排他</option>
                  <option value="独占">独占</option>
                  <option value="分许可">分许可</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">备案状态</label>
                <select v-model="licForm.recorded" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="未备案">未备案</option>
                  <option value="备案中">备案中</option>
                  <option value="已备案">已备案</option>
                  <option value="无需备案">无需备案</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">起始日</label>
                <input v-model="licForm.start_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">截止日</label>
                <input v-model="licForm.end_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
            </div>

            <div v-else class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">关联资产 ID *</label>
                <input v-model.number="trForm.asset_id" type="number" required placeholder="输入资产ID" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">变动类型 *</label>
                <select v-model="trForm.kind" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]">
                  <option value="转让">转让</option>
                  <option value="受让">受让</option>
                  <option value="变更">变更</option>
                  <option value="质押">质押</option>
                  <option value="解押">解押</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">转出方</label>
                <input v-model.trim="trForm.from_party" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">转入方</label>
                <input v-model.trim="trForm.to_party" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">申请日期</label>
                <input v-model="trForm.apply_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">核准日期</label>
                <input v-model="trForm.approve_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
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
import { Loader2, Plus, Printer, Search, X } from 'lucide-vue-next';
import { apiFetch, canEdit, formatDate, notify, statusPillClass } from '../api/client';
import { printTableA4 } from '../utils/printA4';

function printCurrentTab() {
  if (tab.value === 'licenses') {
    printTableA4({
      title: '商标与知识产权许可备案台账',
      subtitle: `共 ${filteredLicenses.value.length} 项记录`,
      headers: ['#', '关联资产', '许可方', '被许可方', '许可类型', '备案状态', '起始日', '截止日'],
      rows: filteredLicenses.value.map((x, i) => [
        i + 1,
        x.asset_name || x.reg_no || '—',
        x.licensor || '—',
        x.licensee || '—',
        x.license_type || '普通',
        x.recorded || '未备案',
        formatDate(x.start_date),
        formatDate(x.end_date),
      ]),
      landscape: true,
    });
  } else {
    printTableA4({
      title: '知识产权权属变动台账',
      subtitle: `共 ${filteredTransfers.value.length} 项记录`,
      headers: ['#', '关联资产', '变动类型', '转出方', '转入方', '申请日', '核准日', '办理状态'],
      rows: filteredTransfers.value.map((x, i) => [
        i + 1,
        x.asset_name || (x.asset_id ? `资产 #${x.asset_id}` : '—'),
        x.kind || '转让',
        x.from_party || '—',
        x.to_party || '—',
        formatDate(x.apply_date),
        formatDate(x.approve_date),
        x.status || '办理中',
      ]),
      landscape: true,
    });
  }
}

defineEmits(['open-asset']);

const editable = computed(() => canEdit());
const tab = ref('licenses');
const loading = ref(true);
const licenses = ref([]);
const transfers = ref([]);
const kw = ref('');

const modalOpen = ref(false);
const saving = ref(false);
const editTarget = ref(null);
const licForm = reactive({ asset_name: '', licensor: '', licensee: '', license_type: '普通', recorded: '未备案', start_date: '', end_date: '' });
const trForm = reactive({ asset_id: '', kind: '转让', from_party: '', to_party: '', apply_date: '', approve_date: '', status: '办理中' });

const filteredLicenses = computed(() => {
  const q = kw.value.trim().toLowerCase();
  if (!q) return licenses.value;
  return licenses.value.filter((x) => `${x.asset_name} ${x.licensor} ${x.licensee} ${x.contract_no} ${x.reg_no}`.toLowerCase().includes(q));
});

const filteredTransfers = computed(() => {
  const q = kw.value.trim().toLowerCase();
  if (!q) return transfers.value;
  return transfers.value.filter((x) => `${x.asset_name} ${x.from_party} ${x.to_party} ${x.kind}`.toLowerCase().includes(q));
});

function openModal(item) {
  editTarget.value = item;
  if (tab.value === 'licenses') {
    licForm.asset_name = item?.asset_name || '';
    licForm.licensor = item?.licensor || '';
    licForm.licensee = item?.licensee || '';
    licForm.license_type = item?.license_type || '普通';
    licForm.recorded = item?.recorded || '未备案';
    licForm.start_date = (item?.start_date || '').slice(0, 10);
    licForm.end_date = (item?.end_date || '').slice(0, 10);
  } else {
    trForm.asset_id = item?.asset_id || '';
    trForm.kind = item?.kind || '转让';
    trForm.from_party = item?.from_party || '';
    trForm.to_party = item?.to_party || '';
    trForm.apply_date = (item?.apply_date || '').slice(0, 10);
    trForm.approve_date = (item?.approve_date || '').slice(0, 10);
    trForm.status = item?.status || '办理中';
  }
  modalOpen.value = true;
}

async function handleSave() {
  saving.value = true;
  const resName = tab.value;
  try {
    const body = resName === 'licenses' ? { ...licForm } : { ...trForm };
    if (editTarget.value) {
      if (editTarget.value.version) body.version = editTarget.value.version;
      await apiFetch(`/api/${resName}/${editTarget.value.id}`, { method: 'PUT', body });
      notify('已保存更改', 'success');
    } else {
      await apiFetch(`/api/${resName}`, { method: 'POST', body });
      notify('已新增记录', 'success');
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
    const [l, t] = await Promise.all([
      apiFetch('/api/licenses', { params: { page: 1, size: 200 } }),
      apiFetch('/api/transfers', { params: { page: 1, size: 200 } }),
    ]);
    licenses.value = l?.rows || [];
    transfers.value = t?.rows || [];
  } finally {
    loading.value = false;
  }
}

onMounted(reload);
</script>
