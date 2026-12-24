<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">外部平台账号</h1>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12.5px] font-medium text-[#374151] hover:bg-zinc-50 inline-flex items-center gap-1.5 cursor-pointer"
          @click="printAccounts"
        >
          <Printer class="w-3.5 h-3.5" :stroke-width="1.8" />
          <span>打印</span>
        </button>
        <button
          v-if="editable"
          type="button"
          class="h-9 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 press-detent cursor-pointer"
          @click="openModal(null)"
        >
          <Plus class="w-3.5 h-3.5" :stroke-width="1.9" />
          <span>新建平台账号</span>
        </button>
      </div>
    </div>

    <!-- Filters -->
    <div class="apple-card p-3.5 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2 text-[12.5px] text-[#6E6E73] num-tabular">
        <span>共 {{ summary.total || items.length }} 个账号 · {{ summary.entity_count || 0 }} 家主体</span>
        <span v-if="summary.cert_warn" class="px-2.5 py-0.5 rounded-full bg-[#FFFAEB] text-[#B54708] border border-[#FEDF89]">
          {{ summary.cert_warn }} 项证书将到期
        </span>
      </div>
      <div class="flex items-center gap-2.5">
        <select v-model="entityFilter" class="h-9 px-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" @change="reload">
          <option value="">全部公司主体</option>
          <option v-for="e in summary.by_entity || []" :key="e.name" :value="e.name">{{ e.name }} ({{ e.count }})</option>
        </select>
        <div class="relative min-w-[220px]">
          <Search class="w-3.5 h-3.5 text-[#8E8E93] absolute left-3 top-1/2 -translate-y-1/2" :stroke-width="1.8" />
          <input v-model="kw" type="text" placeholder="搜索平台、账号、保管人..." class="w-full h-9 pl-8.5 pr-3 rounded-[11px] bg-[#F9FAFB] border border-[#E5E7EB] text-[12.5px]" />
        </div>
      </div>
    </div>

    <div v-if="loading" class="apple-card py-20 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
      <Loader2 class="w-5 h-5 animate-spin text-[#007AFF]" :stroke-width="1.8" />
      <span class="text-[13px]">正在加载账号台账...</span>
    </div>

    <div v-else-if="!items.length" class="apple-card py-16 text-center text-[13.5px] text-[#8E8E93]">
      暂无外部平台账号记录
    </div>

    <div v-else class="apple-card overflow-hidden">
      <div class="overflow-x-auto">
        <table v-col-resize="'ip_accounts'" class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[12px] font-medium text-[#6E6E73]">
              <th class="py-3 pl-5 pr-3 whitespace-nowrap">公司主体</th>
              <th class="py-3 px-3 whitespace-nowrap">平台名称</th>
              <th class="py-3 px-3 whitespace-nowrap">登录账号 / 手机</th>
              <th class="py-3 px-3 whitespace-nowrap">加密凭据</th>
              <th class="py-3 px-3 whitespace-nowrap">保管人 / 证书到期</th>
              <th v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#F2F2F7] text-[13px]">
            <tr v-for="a in items" :key="a.id" class="hover:bg-[#F8FAFC] transition">
              <td class="py-3 pl-5 pr-3 font-medium text-[#111111] max-w-[180px] truncate">{{ a.entity_name }}</td>
              <td class="py-3 px-3">
                <div class="text-[#111111]">{{ a.platform_name || a.platform_type }}</div>
                <a v-if="a.login_url" :href="a.login_url" target="_blank" rel="noreferrer" class="text-[11.5px] text-[#007AFF] hover:underline">访问入口</a>
              </td>
              <td class="py-3 px-3 num-tabular">
                <div class="font-medium text-[#111111]">{{ a.account_name }}</div>
                <div v-if="a.bind_phone" class="text-[11.5px] text-[#8E8E93]">{{ a.bind_phone }}</div>
              </td>
              <td class="py-3 px-3 whitespace-nowrap">
                <div v-if="revealed[a.id]" class="text-[12px] num-tabular space-y-0.5 whitespace-normal">
                  <div>口令：<strong class="text-[#111111]">{{ revealed[a.id].password || '无' }}</strong></div>
                  <div v-if="revealed[a.id].ukey_pin">PIN：<strong>{{ revealed[a.id].ukey_pin }}</strong></div>
                </div>
                <button
                  v-else-if="editable && (a.has_password || a.has_ukey_pin)"
                  type="button"
                  class="h-7 px-3 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] inline-flex items-center gap-1 whitespace-nowrap shrink-0 cursor-pointer"
                  @click="revealSecret(a.id)"
                >
                  <Eye class="w-3.5 h-3.5 shrink-0" :stroke-width="1.7" />
                  <span>解密查看</span>
                </button>
                <span v-else class="text-[12px] text-[#8E8E93]">—</span>
              </td>
              <td class="py-3 px-3 whitespace-nowrap num-tabular">
                <div class="text-[#374151]">{{ a.custodian || '—' }}</div>
                <div v-if="a.cert_expire_date" class="text-[11.5px]" :class="a.cert_alert ? 'text-[#B42318] font-medium' : 'text-[#8E8E93]'">
                  到期 {{ formatDate(a.cert_expire_date) }}
                </div>
              </td>
              <td v-if="editable" class="py-3 pl-3 pr-5 text-right whitespace-nowrap">
                <button type="button" class="text-[12px] text-[#007AFF] hover:underline mr-3 cursor-pointer" @click="openModal(a)">编辑</button>
                <button v-if="adminOnly" type="button" class="text-[12px] text-[#B42318] hover:underline cursor-pointer" @click="handleDelete(a)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal -->
    <Transition name="drawer-backdrop">
      <div v-if="modalOpen" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="modalOpen = false">
        <div class="w-full max-w-[580px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-[#EFEFF4] flex items-center justify-between">
            <h2 class="text-[16px] font-semibold">{{ editTarget ? '编辑平台账号' : '新建平台账号' }}</h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="modalOpen = false">
              <X class="w-4 h-4" :stroke-width="1.8" />
            </button>
          </div>
          <form class="p-6 space-y-4 max-h-[75vh] overflow-y-auto" @submit.prevent="handleSave">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">所属主体 *</label>
                <input v-model.trim="form.entity_name" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">平台类别 *</label>
                <input v-model.trim="form.platform_type" type="text" required placeholder="商标局 / 专利局 / 版权中心" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">平台名称</label>
                <input v-model.trim="form.platform_name" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">登录账号 *</label>
                <input v-model.trim="form.account_name" type="text" required class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">{{ editTarget ? '重置登录密码（留空不改）' : '登录密码' }}</label>
                <input v-model="form.password" type="password" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">绑定手机</label>
                <input v-model.trim="form.bind_phone" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">保管人</label>
                <input v-model.trim="form.custodian" type="text" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">证书到期日</label>
                <input v-model="form.cert_expire_date" type="date" class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" />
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
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { Eye, Loader2, Plus, Printer, Search, X } from 'lucide-vue-next';
import { apiFetch, canEdit, formatDate, isAdmin, notify } from '../api/client';
import { printTableA4 } from '../utils/printA4';

function printAccounts() {
  printTableA4({
    title: '外部知识产权平台账号台账（凭据已脱敏）',
    subtitle: `共 ${items.value.length} 个账号 · 密码及 PIN 码出于安全合规不予打印输出`,
    headers: ['#', '公司主体', '平台类别/名称', '登录账号', '绑定手机', '保管人', '证书到期', '登录凭据状态'],
    rows: items.value.map((a, i) => [
      i + 1,
      a.entity_name || '—',
      a.platform_name || a.platform_type || '—',
      a.account_name || '—',
      a.bind_phone || '—',
      a.custodian || '—',
      formatDate(a.cert_expire_date),
      (a.has_password || a.has_ukey_pin) ? '已加密受控（打印已脱敏）' : '未录入',
    ]),
    landscape: true,
    footerNote: '安全提示：外部平台口令与 UKey PIN 码受 Fernet 加密保护，纸质/PDF 导出台账已自动脱敏处理。',
  });
}

const editable = computed(() => canEdit());
const adminOnly = computed(() => isAdmin());

const loading = ref(true);
const items = ref([]);
const summary = ref({});
const entityFilter = ref('');
const kw = ref('');
const revealed = reactive({});

const modalOpen = ref(false);
const saving = ref(false);
const editTarget = ref(null);
const form = reactive({
  entity_name: '',
  platform_type: '商标局',
  platform_name: '',
  account_name: '',
  password: '',
  bind_phone: '',
  custodian: '',
  cert_expire_date: '',
});

function openModal(item) {
  editTarget.value = item;
  form.entity_name = item?.entity_name || '';
  form.platform_type = item?.platform_type || '商标局';
  form.platform_name = item?.platform_name || '';
  form.account_name = item?.account_name || '';
  form.password = '';
  form.bind_phone = item?.bind_phone || '';
  form.custodian = item?.custodian || '';
  form.cert_expire_date = (item?.cert_expire_date || '').slice(0, 10);
  modalOpen.value = true;
}

async function revealSecret(id) {
  try {
    const res = await apiFetch(`/api/external-accounts/${id}/reveal`, { method: 'POST' });
    revealed[id] = res;
  } catch (err) {
    notify(err.message || '解密失败', 'error');
  }
}

async function handleSave() {
  saving.value = true;
  try {
    const body = { ...form };
    if (editTarget.value) {
      await apiFetch(`/api/external-accounts/${editTarget.value.id}`, { method: 'PUT', body });
      notify('平台账号已更新', 'success');
    } else {
      await apiFetch('/api/external-accounts', { method: 'POST', body });
      notify('已新建平台账号', 'success');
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
  if (!window.confirm(`确认删除账号「${item.entity_name} · ${item.account_name}」？`)) return;
  try {
    await apiFetch(`/api/external-accounts/${item.id}`, { method: 'DELETE' });
    notify('已删除', 'success');
    await reload();
  } catch (err) {
    notify(err.message || '删除失败', 'error');
  }
}

let timer = null;
watch(kw, () => {
  clearTimeout(timer);
  timer = setTimeout(reload, 220);
});

async function reload() {
  loading.value = true;
  try {
    const res = await apiFetch('/api/external-accounts', { params: { entity_name: entityFilter.value, q: kw.value.trim() } });
    items.value = res?.items || [];
    summary.value = res?.summary || {};
  } finally {
    loading.value = false;
  }
}

onMounted(reload);
</script>
