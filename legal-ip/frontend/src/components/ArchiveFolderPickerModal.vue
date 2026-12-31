<template>
  <Transition name="drawer-backdrop">
    <div
      v-if="open"
      class="fixed inset-0 z-[60] bg-black/30 backdrop-blur-[4px] flex items-center justify-center p-4"
      @click.self="$emit('close')"
    >
      <Transition name="modal-spring" appear>
        <div class="w-full max-w-[760px] max-h-[84vh] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl flex flex-col overflow-hidden">
          <!-- Header -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-[#EFEFF4] shrink-0">
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="w-8 h-8 rounded-[10px] bg-indigo-50 text-[#4F46E5] flex items-center justify-center shrink-0">
                <FolderSearch class="w-4 h-4" :stroke-width="1.75" />
              </span>
              <div class="min-w-0">
                <h3 class="text-[16px] font-semibold text-[#18181B]">选择公盘知识产权文件夹</h3>
                <p class="text-[12px] text-[#6E6E73] truncate">仅只读扫描所选目录内注册证、专利/版权证书与官方通知并预填表单</p>
              </div>
            </div>
            <button
              type="button"
              class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center text-[#6E6E73] hover:text-[#18181B] cursor-pointer shrink-0"
              @click="$emit('close')"
            >
              <X class="w-4 h-4" :stroke-width="1.75" />
            </button>
          </div>

          <!-- Path Locate & Filter Bar -->
          <div class="px-6 py-3 bg-[#FAFAFB] border-b border-[#EFEFF4] space-y-2.5 shrink-0">
            <div class="flex flex-wrap items-center gap-2">
              <div class="relative flex-1 min-w-[240px]">
                <input
                  v-model.trim="rawInput"
                  type="text"
                  placeholder="可直接粘贴公盘路径（如 \\fileserver\legal-archive\ip\...）回车定位"
                  class="w-full h-8 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[12px] text-[#18181B] num-tabular"
                  @keydown.enter.prevent="locateRawPath"
                />
              </div>
              <button
                type="button"
                class="h-8 px-3.5 rounded-full bg-white border border-[#E5E7EB] hover:bg-zinc-50 text-[12px] font-medium text-[#18181B] cursor-pointer shrink-0"
                @click="locateRawPath"
              >
                定位路径
              </button>
              <div class="relative w-48 sm:w-56">
                <Search class="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2" :stroke-width="1.75" />
                <input
                  v-model.trim="keyword"
                  type="text"
                  placeholder="筛选当前目录..."
                  class="w-full h-8 pl-8 pr-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[12px] text-[#18181B]"
                  @keydown.enter.prevent="loadDir(currentRel)"
                />
              </div>
            </div>

            <!-- Breadcrumbs -->
            <div class="flex items-center flex-wrap gap-1 text-[12px]">
              <button
                v-for="(bc, idx) in breadcrumbs"
                :key="bc.rel"
                type="button"
                class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md transition cursor-pointer"
                :class="idx === breadcrumbs.length - 1 ? 'bg-indigo-50 text-[#4F46E5] font-medium' : 'text-[#6E6E73] hover:bg-zinc-200/60 hover:text-[#18181B]'"
                @click="keyword = ''; loadDir(bc.rel)"
              >
                <Folder v-if="idx === 0" class="w-3.5 h-3.5 shrink-0" :stroke-width="1.75" />
                <span>{{ bc.name }}</span>
              </button>
            </div>
          </div>

          <!-- Folder & File List -->
          <div class="flex-1 overflow-y-auto px-6 py-4 space-y-4">
            <div v-if="loading" class="py-16 flex flex-col items-center justify-center gap-2 text-[#6E6E73]">
              <Loader2 class="w-5 h-5 animate-spin text-[#4F46E5]" :stroke-width="1.75" />
              <span class="text-[13px]">正在读取公盘目录...</span>
            </div>

            <div v-else-if="errorMsg" class="p-4 rounded-[10px] bg-[#FEF3F2] border border-[#FECDCA] text-[13px] text-[#B42318]">
              {{ errorMsg }}
            </div>

            <template v-else>
              <!-- Subfolders -->
              <div class="space-y-1.5">
                <div class="flex items-center justify-between text-[11px] font-medium text-[#6E6E73] px-1">
                  <span>子文件夹（{{ folders.length }}）</span>
                  <span v-if="currentRel">点击进入下级，或直接识别整个文件夹</span>
                </div>
                <div v-if="folders.length" class="divide-y divide-[#F2F2F7] border border-[#EFEFF4] rounded-2xl overflow-hidden bg-white">
                  <div
                    v-for="f in folders"
                    :key="f.rel"
                    class="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-indigo-50/40 transition group"
                  >
                    <button
                      type="button"
                      class="flex items-center gap-2.5 min-w-0 flex-1 text-left cursor-pointer"
                      @click="keyword = ''; loadDir(f.rel)"
                    >
                      <Folder class="w-4 h-4 text-[#4F46E5] shrink-0" :stroke-width="1.75" />
                      <span class="text-[13px] font-medium text-[#18181B] group-hover:text-[#4F46E5] truncate">{{ f.name }}</span>
                      <ChevronRight class="w-3.5 h-3.5 text-[#6E6E73] opacity-50 shrink-0" :stroke-width="1.75" />
                    </button>
                    <button
                      type="button"
                      :disabled="extracting"
                      class="h-8 px-3 rounded-full bg-indigo-50 hover:bg-indigo-100 text-[#4F46E5] text-[12px] font-medium whitespace-nowrap cursor-pointer shrink-0 disabled:opacity-50"
                      @click="extractFolder(f.rel)"
                    >
                      识别此文件夹
                    </button>
                  </div>
                </div>
                <div v-else class="py-5 text-center rounded-2xl border border-dashed border-[#E5E7EB] text-[12px] text-[#6E6E73]">
                  当前目录下无子文件夹
                </div>
              </div>

              <!-- Document Preview in Current Dir -->
              <div v-if="files.length" class="space-y-1.5">
                <div class="text-[11px] font-medium text-[#6E6E73] px-1">
                  当前目录文件（{{ files.length }} · 支持 PDF / DOCX / TXT）
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div
                    v-for="fl in files"
                    :key="fl.name"
                    class="px-3 py-2 rounded-[10px] bg-[#F9FAFB] border border-[#EFEFF4] flex items-center justify-between gap-2 text-[12px]"
                  >
                    <div class="flex items-center gap-2 min-w-0">
                      <FileText class="w-3.5 h-3.5 shrink-0" :class="fl.supported ? 'text-[#4F46E5]' : 'text-[#6E6E73]'" :stroke-width="1.75" />
                      <span class="truncate text-[#18181B]" :title="fl.name">{{ fl.name }}</span>
                    </div>
                    <span class="text-[11px] text-[#6E6E73] shrink-0 num-tabular">{{ formatKb(fl.size) }}</span>
                  </div>
                </div>
              </div>
            </template>
          </div>

          <!-- Footer -->
          <div class="px-6 py-3.5 bg-[#FAFAFB] border-t border-[#EFEFF4] flex flex-wrap items-center justify-between gap-3 shrink-0">
            <div class="text-[12px] text-[#6E6E73] truncate max-w-[430px] num-tabular" :title="fullPath">
              当前路径：{{ fullPath || '知识产权根目录' }}
            </div>
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="h-8 px-4 rounded-full bg-white border border-[#E5E7EB] text-[12px] font-medium text-[#18181B] cursor-pointer"
                @click="$emit('close')"
              >
                取消
              </button>
              <button
                type="button"
                :disabled="!currentRel || extracting"
                class="h-8 px-4 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] disabled:opacity-50 text-white text-[12px] font-medium inline-flex items-center gap-1.5 cursor-pointer"
                @click="extractFolder(currentRel)"
              >
                <Loader2 v-if="extracting" class="w-3.5 h-3.5 animate-spin" :stroke-width="1.75" />
                <span>{{ extracting ? '正在识别资料...' : '识别当前文件夹并填表' }}</span>
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { ref, watch } from 'vue';
import { ChevronRight, FileText, Folder, FolderSearch, Loader2, Search, X } from 'lucide-vue-next';
import { apiFetch, notify } from '../api/client';

const props = defineProps({
  open: Boolean,
});
const emit = defineEmits(['close', 'extracted']);

const loading = ref(false);
const extracting = ref(false);
const errorMsg = ref('');
const currentRel = ref('');
const fullPath = ref('');
const rawInput = ref('');
const keyword = ref('');
const breadcrumbs = ref([{ name: '知识产权', rel: '' }]);
const folders = ref([]);
const files = ref([]);

function formatKb(bytes) {
  const b = Number(bytes || 0);
  if (b < 1024) return `${b} B`;
  if (b < 1048576) return `${(b / 1024).toFixed(0)} KB`;
  return `${(b / 1048576).toFixed(1)} MB`;
}

async function loadDir(rel = '', rawPath = '') {
  loading.value = true;
  errorMsg.value = '';
  try {
    const res = await apiFetch('/api/archive/browse', {
      params: {
        rel: rawPath ? '' : rel,
        q: keyword.value,
        raw_path: rawPath,
      },
    });
    currentRel.value = res.rel || '';
    fullPath.value = res.full_path || '';
    breadcrumbs.value = res.breadcrumbs || [{ name: '知识产权', rel: '' }];
    folders.value = res.folders || [];
    files.value = res.files || [];
  } catch (err) {
    errorMsg.value = err.message || '读取公盘目录失败';
  } finally {
    loading.value = false;
  }
}

function locateRawPath() {
  if (!rawInput.value) {
    loadDir('');
    return;
  }
  keyword.value = '';
  loadDir('', rawInput.value);
}

async function extractFolder(rel) {
  if (!rel) return;
  extracting.value = true;
  errorMsg.value = '';
  try {
    const res = await apiFetch('/api/archive/extract', {
      method: 'POST',
      body: { rel },
    });
    emit('extracted', res);
    emit('close');
  } catch (err) {
    const msg = err.message || '识别文件夹资料失败';
    errorMsg.value = msg;
    notify(msg, 'error');
  } finally {
    extracting.value = false;
  }
}

watch(
  () => props.open,
  (val) => {
    if (val) {
      errorMsg.value = '';
      keyword.value = '';
      loadDir(currentRel.value);
    }
  }
);
</script>
