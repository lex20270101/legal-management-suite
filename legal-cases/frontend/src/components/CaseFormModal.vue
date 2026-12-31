<template>
  <div>
  <Transition name="drawer-backdrop">
    <div v-if="open" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="$emit('close')">
      <Transition name="modal-spring" appear>
        <div class="w-full max-w-[760px] max-h-[88vh] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl flex flex-col overflow-hidden">
          <div class="flex items-center justify-between px-6 py-4 border-b border-[#EFEFF4] shrink-0">
            <h2 class="text-[16px] font-semibold text-[#111111]">
              {{ mode === 'next' ? '新增后续程序' : isEdit ? '编辑案件档案' : '新建案件' }}
            </h2>
            <button type="button" class="w-8 h-8 rounded-full hover:bg-[#F5F5F7] flex items-center justify-center cursor-pointer" @click="$emit('close')">
              <X class="w-4 h-4" :stroke-width="1.75" />
            </button>
          </div>

          <form class="flex-1 overflow-y-auto px-6 py-5 space-y-4" @submit.prevent="handleSave">
            <!-- 公盘资料自动填表（新建与编辑均可调用，仅只读解析） -->
            <div v-if="mode !== 'next'" class="p-4 rounded-2xl bg-[#F9FAFB] border border-[#E5E7EB] space-y-3">
              <div class="flex items-center justify-between gap-2 flex-wrap">
                <div class="flex items-center gap-2 text-[13px] font-semibold text-[#18181B]">
                  <FolderSearch class="w-4 h-4 text-[#2563EB] shrink-0" :stroke-width="1.75" />
                  <span>从公盘案件文件夹自动填表</span>
                </div>
                <span class="text-[11px] text-[#6E6E73]">仅本地只读扫描 PDF / DOCX / TXT 并支持逐项核对</span>
              </div>

              <div class="flex items-center gap-2 flex-wrap sm:flex-nowrap">
                <input
                  v-model.trim="directArchivePath"
                  type="text"
                  placeholder="可粘贴公盘案件文件夹路径（如 \\fileserver\legal-archive\cases\...）或点击右侧选择"
                  class="flex-1 min-w-0 h-9 px-3 rounded-[10px] bg-white border border-[#E5E7EB] text-[12px] text-[#18181B] focus:outline-none focus:border-[#2563EB]"
                  @keydown.enter.prevent="extractDirectPath"
                />
                <button
                  type="button"
                  class="h-9 px-3.5 rounded-full bg-white border border-[#E5E7EB] text-[12px] font-medium text-[#18181B] hover:bg-[#F5F5F7] shrink-0 cursor-pointer inline-flex items-center gap-1.5"
                  @click="pickerOpen = true"
                >
                  <FolderSearch class="w-3.5 h-3.5 text-[#2563EB]" :stroke-width="1.75" />
                  <span>选择公盘文件夹</span>
                </button>
                <button
                  v-if="directArchivePath"
                  type="button"
                  :disabled="extractingDirect"
                  class="h-9 px-4 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-50 text-white text-[12px] font-medium shrink-0 cursor-pointer inline-flex items-center gap-1.5"
                  @click="extractDirectPath"
                >
                  <Loader2 v-if="extractingDirect" class="w-3.5 h-3.5 animate-spin" :stroke-width="1.75" />
                  <span>{{ extractingDirect ? '识别中...' : '读取并填表' }}</span>
                </button>
              </div>

              <div
                v-if="extractMeta"
                class="rounded-[10px] px-3 py-2.5 border flex flex-wrap items-center justify-between gap-2 text-[12px]"
                :class="extractReviewed ? 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]' : 'bg-[#EFF6FF] border-[#BFDBFE] text-[#1E40AF]'"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <CheckCircle2 v-if="extractReviewed" class="w-4 h-4 shrink-0 text-[#15803D]" :stroke-width="1.75" />
                  <span>
                    已扫描 {{ extractMeta.scannedCount }} 份文件（{{ extractMeta.elapsedMs }}ms），自动预填 {{ extractMeta.matchedCount }} 项；
                    <strong class="font-semibold">{{ extractReviewed ? '已完成人工核对' : '请核对下方蓝色高亮字段' }}</strong>
                  </span>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                  <button
                    v-if="!extractReviewed"
                    type="button"
                    class="h-7 px-3 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[11px] font-medium cursor-pointer"
                    @click="markAllReviewed"
                  >
                    确认全部已核对
                  </button>
                  <button
                    type="button"
                    class="h-7 px-3 rounded-full bg-white border border-[#E5E7EB] hover:bg-[#F5F5F7] text-[#18181B] text-[11px] font-medium cursor-pointer inline-flex items-center gap-1"
                    @click="undoExtract"
                  >
                    <RotateCcw class="w-3 h-3" :stroke-width="1.75" />
                    <span>撤销填充</span>
                  </button>
                </div>
              </div>

              <div
                v-if="extractMeta?.ocrNeededFiles?.length"
                class="rounded-[10px] px-3 py-2 bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] flex items-start gap-2"
              >
                <AlertTriangle class="w-4 h-4 text-[#B45309] shrink-0 mt-0.5" :stroke-width="1.75" />
                <div>
                  <span class="font-semibold">扫描件提示：</span>
                  以下文件为纯图片扫描件（暂未提取文字），对应要素请对照原件核对补全：{{ extractMeta.ocrNeededFiles.slice(0, 4).join('；') }}{{ extractMeta.ocrNeededFiles.length > 4 ? ` 等 ${extractMeta.ocrNeededFiles.length} 份` : '' }}
                </div>
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">案件类型 *</label>
                <select v-model="form.case_type" required class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('case_type')" :title="autoFilledTitle('case_type')">
                  <option v-for="t in metaTypes" :key="t" :value="t">{{ t }}</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">审理程序</label>
                <select v-model="form.stage" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('stage')" :title="autoFilledTitle('stage')">
                  <option v-for="s in metaStages" :key="s" :value="s">{{ s }}</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">案件状态</label>
                <select v-model="form.status" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('status')" :title="autoFilledTitle('status')">
                  <option v-for="st in metaStatuses" :key="st" :value="st">{{ st }}</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">案号</label>
                <input v-model.trim="form.case_no" type="text" placeholder="(2026)沪0115民初..." class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular" :class="autoFilledClass('case_no')" :title="autoFilledTitle('case_no')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">案由</label>
                <input v-model.trim="form.cause" list="case-causes-dl" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('cause')" :title="autoFilledTitle('cause')" />
                <datalist id="case-causes-dl"><option v-for="c in metaCauses" :key="c" :value="c" /></datalist>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">诉讼地位</label>
                <select v-model="form.role" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('role')" :title="autoFilledTitle('role')">
                  <option value="">未填写</option>
                  <option v-for="r in metaRoles" :key="r" :value="r">{{ r }}</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">原告 / 申请人</label>
                <input v-model.trim="form.plaintiff" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('plaintiff')" :title="autoFilledTitle('plaintiff')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">被告 / 被申请人</label>
                <input v-model.trim="form.defendant" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('defendant')" :title="autoFilledTitle('defendant')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">审理机关</label>
                <input v-model.trim="form.authority" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('authority')" :title="autoFilledTitle('authority')" />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">涉案部门</label>
                <input v-model.trim="form.dept" list="case-depts-dl" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('dept')" :title="autoFilledTitle('dept')" />
                <datalist id="case-depts-dl"><option v-for="d in metaDepts" :key="d" :value="d" /></datalist>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">承办人</label>
                <select v-model="form.owner" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('owner')" :title="autoFilledTitle('owner')">
                  <option value="">默认</option>
                  <option v-for="m in metaMembers" :key="m.display_name" :value="m.display_name">{{ m.display_name }}</option>
                </select>
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">优先级</label>
                <select v-model="form.priority" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('priority')" :title="autoFilledTitle('priority')">
                  <option value="高">高</option>
                  <option value="中">中</option>
                  <option value="低">低</option>
                </select>
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">诉求标的额 (元)</label>
                <input v-model="form.claim_amount" type="number" step="0.01" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular" :class="autoFilledClass('claim_amount')" :title="autoFilledTitle('claim_amount')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">判裁金额 (元)</label>
                <input v-model="form.award_amount" type="number" step="0.01" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular" :class="autoFilledClass('award_amount')" :title="autoFilledTitle('award_amount')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">外聘律所 / 代理</label>
                <input v-model.trim="form.agent" type="text" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('agent')" :title="autoFilledTitle('agent')" />
              </div>

              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">收案日期</label>
                <input v-model="form.received_date" type="date" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('received_date')" :title="autoFilledTitle('received_date')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">开庭日期</label>
                <input v-model="form.hearing_date" type="date" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('hearing_date')" :title="autoFilledTitle('hearing_date')" />
              </div>
              <div>
                <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">结案日期</label>
                <input v-model="form.closed_date" type="date" class="w-full h-10 px-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]" :class="autoFilledClass('closed_date')" :title="autoFilledTitle('closed_date')" />
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="text-[12px] font-medium text-[#6E6E73]">诉讼请求</label>
                  <button type="button" class="text-[11px] text-[#2563EB] hover:underline whitespace-nowrap cursor-pointer" @click="formatField('claim')">整理编号</button>
                </div>
                <textarea
                  ref="claimInputEl"
                  v-model="form.claim"
                  rows="3"
                  placeholder="支持 1. / 2. 自动续编，失焦自动规范格式"
                  class="w-full p-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
                  :class="autoFilledClass('claim')"
                  :title="autoFilledTitle('claim')"
                  @blur="formatField('claim')"
                  @keydown.enter="onNumberedEnter('claim', $event)"
                ></textarea>
              </div>
              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="text-[12px] font-medium text-[#6E6E73]">裁判结果</label>
                  <button type="button" class="text-[11px] text-[#2563EB] hover:underline whitespace-nowrap cursor-pointer" @click="formatField('result')">整理编号</button>
                </div>
                <textarea
                  ref="resultInputEl"
                  v-model="form.result"
                  rows="3"
                  placeholder="支持 1. / 2. 自动续编，失焦自动规范格式"
                  class="w-full p-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
                  :class="autoFilledClass('result')"
                  :title="autoFilledTitle('result')"
                  @blur="formatField('result')"
                  @keydown.enter="onNumberedEnter('result', $event)"
                ></textarea>
              </div>
            </div>

            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="text-[12px] font-medium text-[#6E6E73]">案情备注</label>
                <button type="button" class="text-[11px] text-[#2563EB] hover:underline whitespace-nowrap cursor-pointer" @click="formatField('remark')">整理编号</button>
              </div>
              <textarea
                ref="remarkInputEl"
                v-model="form.remark"
                rows="2"
                placeholder="支持 1. / 2. 自动续编，失焦自动规范格式"
                class="w-full p-3 rounded-[10px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
                :class="autoFilledClass('remark')"
                :title="autoFilledTitle('remark')"
                @blur="formatField('remark')"
                @keydown.enter="onNumberedEnter('remark', $event)"
              ></textarea>
            </div>

            <div v-if="audit.anomalies.length || audit.missing.length" class="p-3.5 rounded-[10px] bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#92400E] space-y-2">
              <div v-if="audit.anomalies.length" class="space-y-1.5">
                <div class="font-semibold text-[#B45309]">台账核查提示（疑似填错）：</div>
                <div v-for="(item, idx) in audit.anomalies" :key="idx" class="flex flex-wrap items-center justify-between gap-2">
                  <span>· {{ item.msg }}</span>
                  <button
                    v-if="item.fix"
                    type="button"
                    class="px-2.5 py-0.5 rounded-full bg-white border border-[#F59E0B] text-[#B45309] hover:bg-[#FEF3C7] text-[12px] font-medium cursor-pointer shrink-0"
                    @click="applyFix(item.fix)"
                  >
                    {{ item.fix.label }}
                  </button>
                </div>
              </div>
              <div v-if="audit.missing.length">
                <span class="font-semibold text-[#B45309]">建议补全漏填项：</span>{{ audit.missing.join('、') }}
              </div>
            </div>

            <div v-if="errorMsg" class="p-3 rounded-[10px] bg-[#FEF3F2] border border-[#FECDCA] text-[13px] text-[#B42318]">
              {{ errorMsg }}
            </div>

            <div class="flex justify-end gap-2 pt-2">
              <button type="button" class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] text-[13px] cursor-pointer" @click="$emit('close')">取消</button>
              <button type="submit" :disabled="saving" class="h-9 px-5 rounded-full bg-[#2563EB] text-white text-[13px] font-medium cursor-pointer">
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </Transition>
    </div>
  </Transition>
  <ArchiveFolderPickerModal
    :open="pickerOpen"
    @close="pickerOpen = false"
    @extracted="applyExtracted"
  />
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue';
import { AlertTriangle, CheckCircle2, FolderSearch, Loader2, RotateCcw, X } from 'lucide-vue-next';
import { apiFetch, authState, notify } from '../api/client';
import { auditCaseRecord, normalizeNumberedText } from '../utils/caseValidation';
import ArchiveFolderPickerModal from './ArchiveFolderPickerModal.vue';

const props = defineProps({
  open: Boolean,
  caseItem: { type: Object, default: null },
  mode: { type: String, default: 'edit' }, // create | edit | next
});
const emit = defineEmits(['close', 'saved']);

const saving = ref(false);
const errorMsg = ref('');
const claimInputEl = ref(null);
const resultInputEl = ref(null);
const remarkInputEl = ref(null);
const pickerOpen = ref(false);
const directArchivePath = ref('');
const extractingDirect = ref(false);
const extractMeta = ref(null);
const extractReviewed = ref(false);
const preExtractSnapshot = ref(null);
const autoFilledFields = reactive({});

function autoFilledClass(field) {
  if (autoFilledFields[field] && !extractReviewed.value) {
    return '!bg-blue-50/35 !border-[#2563EB] ring-1 ring-blue-200';
  }
  return '';
}

function autoFilledTitle(field) {
  return autoFilledFields[field] ? `自动识别来源：${autoFilledFields[field]}` : undefined;
}

const metaTypes = computed(() => authState.meta?.types || ['民事诉讼', '仲裁', '行政诉讼', '诉前保全', '刑事']);
const metaStages = computed(() => authState.meta?.stages || ['一审', '二审', '再审', '执行', '仲裁', '调解']);
const metaStatuses = computed(() => authState.meta?.statuses || ['进行中', '已结案']);
const metaCauses = computed(() => authState.meta?.causes || []);
const metaRoles = computed(() => authState.meta?.roles || ['原告', '被告', '第三人', '申请人', '被申请人']);
const metaDepts = computed(() => authState.meta?.depts || []);
const metaMembers = computed(() => authState.meta?.members || []);
const isEdit = computed(() => props.mode === 'edit' && Boolean(props.caseItem?.id));

const form = reactive({
  case_type: '民事诉讼',
  stage: '一审',
  status: '进行中',
  case_no: '',
  cause: '',
  role: '',
  plaintiff: '',
  defendant: '',
  authority: '',
  dept: '',
  owner: '',
  priority: '中',
  claim_amount: '',
  award_amount: '',
  agent: '',
  received_date: '',
  hearing_date: '',
  closed_date: '',
  claim: '',
  result: '',
  remark: '',
});

const audit = computed(() => auditCaseRecord(form));

function formatField(key) {
  if (form[key]) form[key] = normalizeNumberedText(form[key]);
}

function applyFix(fix) {
  if (fix && fix.field in form) {
    form[fix.field] = fix.value;
  }
}

function onNumberedEnter(fieldKey, e) {
  const el = e.target;
  if (!el || typeof el.selectionStart !== 'number') return;
  const pos = el.selectionStart;
  const text = String(form[fieldKey] || '');
  const lineStart = text.lastIndexOf('\n', pos - 1) + 1;
  const lineBeforeCursor = text.slice(lineStart, pos);
  const m = lineBeforeCursor.match(/^\s*(\d+)\s*[\.．、\)\）]\s*(.+)$/);
  if (!m) return;
  e.preventDefault();
  const nextPrefix = `\n${Number(m[1]) + 1}. `;
  form[fieldKey] = text.slice(0, pos) + nextPrefix + text.slice(el.selectionEnd);
  const nextPos = pos + nextPrefix.length;
  const refMap = { claim: claimInputEl, result: resultInputEl, remark: remarkInputEl };
  nextTick(() => {
    const targetEl = refMap[fieldKey]?.value;
    if (targetEl) {
      targetEl.selectionStart = nextPos;
      targetEl.selectionEnd = nextPos;
    }
  });
}

watch(() => [props.open, props.caseItem, props.mode], () => {
  if (!props.open) return;
  errorMsg.value = '';
  pickerOpen.value = false;
  directArchivePath.value = '';
  extractMeta.value = null;
  extractReviewed.value = false;
  preExtractSnapshot.value = null;
  for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
  const c = props.caseItem;
  if (props.mode === 'next' && c) {
    form.case_type = c.case_type || '民事诉讼';
    form.stage = '二审';
    form.status = '进行中';
    form.case_no = '';
    form.cause = c.cause || '';
    form.role = c.role || '';
    form.plaintiff = c.plaintiff || '';
    form.defendant = c.defendant || '';
    form.authority = c.authority || '';
    form.dept = c.dept || '';
    form.owner = c.owner || '';
    form.priority = c.priority || '中';
    form.claim_amount = c.claim_amount ?? '';
    form.award_amount = '';
    form.agent = c.agent || '';
    form.received_date = new Date().toISOString().slice(0, 10);
    form.hearing_date = '';
    form.closed_date = '';
    form.claim = c.claim || '';
    form.result = '';
    form.remark = c.remark || '';
  } else {
    form.case_type = c?.case_type || metaTypes.value[0] || '民事诉讼';
    form.stage = c?.stage || '一审';
    form.status = c?.status || '进行中';
    form.case_no = c?.case_no || '';
    form.cause = c?.cause || '';
    form.role = c?.role || '';
    form.plaintiff = c?.plaintiff || '';
    form.defendant = c?.defendant || '';
    form.authority = c?.authority || '';
    form.dept = c?.dept || '';
    form.owner = c?.owner || '';
    form.priority = c?.priority || '中';
    form.claim_amount = c?.claim_amount ?? '';
    form.award_amount = c?.award_amount ?? '';
    form.agent = c?.agent || '';
    form.received_date = (c?.received_date || '').slice(0, 10);
    form.hearing_date = (c?.hearing_date || '').slice(0, 10);
    form.closed_date = (c?.closed_date || '').slice(0, 10);
    form.claim = c?.claim || '';
    form.result = c?.result || '';
    form.remark = c?.remark || '';
  }
}, { immediate: true });

function applyExtracted(res) {
  if (!res || typeof res !== 'object') return;
  errorMsg.value = '';
  preExtractSnapshot.value = { ...form };
  for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
  extractReviewed.value = false;

  const f = res.fields || {};
  const sources = res.sources || {};
  const strKeys = ['case_type', 'stage', 'status', 'case_no', 'cause', 'role', 'plaintiff', 'defendant', 'authority', 'dept', 'owner', 'priority', 'agent', 'received_date', 'hearing_date', 'closed_date', 'claim', 'result', 'remark'];
  let filledCnt = 0;
  for (const k of strKeys) {
    if (f[k] !== undefined && f[k] !== null && String(f[k]).trim() !== '') {
      form[k] = String(f[k]).trim();
      autoFilledFields[k] = sources[k] || '公盘文档识别';
      filledCnt += 1;
    }
  }
  for (const numKey of ['claim_amount', 'award_amount']) {
    if (f[numKey] !== undefined && f[numKey] !== null && f[numKey] !== '') {
      form[numKey] = f[numKey];
      autoFilledFields[numKey] = sources[numKey] || '公盘文档识别';
      filledCnt += 1;
    }
  }
  if (res.folder_path) directArchivePath.value = res.folder_path;
  extractMeta.value = {
    folderPath: res.folder_path || res.rel || '',
    scannedCount: (res.scanned_files || []).length,
    matchedCount: filledCnt,
    elapsedMs: res.elapsed_ms || 0,
    ocrNeededFiles: res.ocr_needed_files || [],
  };
  notify(`已自动预填 ${filledCnt} 项字段，请核对高亮内容`, 'success');
}

async function extractDirectPath() {
  if (!directArchivePath.value) {
    pickerOpen.value = true;
    return;
  }
  extractingDirect.value = true;
  errorMsg.value = '';
  try {
    const res = await apiFetch('/api/archive/extract', {
      method: 'POST',
      body: { raw_path: directArchivePath.value },
    });
    applyExtracted(res);
  } catch (err) {
    errorMsg.value = err.message || '读取公盘路径失败';
  } finally {
    extractingDirect.value = false;
  }
}

function undoExtract() {
  if (preExtractSnapshot.value) {
    Object.assign(form, preExtractSnapshot.value);
  }
  for (const k of Object.keys(autoFilledFields)) delete autoFilledFields[k];
  preExtractSnapshot.value = null;
  extractMeta.value = null;
  extractReviewed.value = false;
  notify('已撤销自动预填内容', 'info');
}

function markAllReviewed() {
  extractReviewed.value = true;
  notify('已确认全部预填字段核对无误', 'success');
}

async function handleSave() {
  saving.value = true;
  errorMsg.value = '';
  try {
    formatField('claim');
    formatField('result');
    formatField('remark');
    const body = {
      ...form,
      claim_amount: form.claim_amount === '' ? null : Number(form.claim_amount),
      award_amount: form.award_amount === '' ? null : Number(form.award_amount),
      received_date: form.received_date || null,
      hearing_date: form.hearing_date || null,
      closed_date: form.closed_date || null,
    };
    let saved;
    if (props.mode === 'next' && props.caseItem?.id) {
      saved = await apiFetch(`/api/cases/${props.caseItem.id}/next`, { method: 'POST', body });
      notify('已新增后续程序', 'success');
    } else if (isEdit.value) {
      if (props.caseItem.version) body.version = props.caseItem.version;
      saved = await apiFetch(`/api/cases/${props.caseItem.id}`, { method: 'PUT', body });
      notify('案件已更新', 'success');
    } else {
      saved = await apiFetch('/api/cases', { method: 'POST', body });
      notify('已新建案件', 'success');
    }
    emit('saved', saved?.case || saved);
    emit('close');
  } catch (err) {
    errorMsg.value = err.message || '保存失败';
  } finally {
    saving.value = false;
  }
}
</script>
