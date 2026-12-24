<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">办案工具</h1>
      <div class="inline-flex items-center p-1 rounded-full bg-[#ECEEF2] border border-[#E5E7EB]">
        <button
          v-for="t in toolTabs"
          :key="t.key"
          type="button"
          class="px-4 py-1.5 rounded-full text-[12.5px] font-medium whitespace-nowrap transition cursor-pointer"
          :class="activeTool === t.key ? 'bg-[#2563EB] text-white shadow-xs' : 'text-[#6E6E73] hover:text-[#111111]'"
          @click="activeTool = t.key"
        >
          {{ t.label }}
        </button>
      </div>
    </div>

    <!-- Tool 1: Comprehensive Court Fee Calculator -->
    <div v-if="activeTool === 'fee'" class="grid grid-cols-1 xl:grid-cols-12 gap-5">
      <div class="xl:col-span-5 apple-card p-6 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-[15px] font-semibold text-[#111111] whitespace-nowrap">诉讼费用测算</h2>
          <div class="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              :disabled="!feeHistory.length"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] disabled:opacity-40 text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="undoFee"
            >
              <Undo2 class="w-3 h-3" :stroke-width="1.9" />
              <span>撤回</span>
            </button>
            <button
              type="button"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="resetFee"
            >
              <RotateCcw class="w-3 h-3" :stroke-width="1.9" />
              <span>复原</span>
            </button>
          </div>
        </div>

        <div class="space-y-3">
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">费用与案件类别</label>
            <select
              :value="feeType"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
              @change="onFeeTypeChange($event.target.value)"
            >
              <option v-for="opt in feeTypeOptions" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
            </select>
          </div>

          <div v-if="needsAmount">
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">{{ amountLabel }}</label>
            <input
              :value="feeAmount"
              type="number"
              min="0"
              step="100"
              placeholder="请输入金额（元）"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular"
              @focus="pushFeeSnapshot"
              @input="feeAmount = $event.target.value === '' ? '' : Number($event.target.value)"
            />
            <div class="flex flex-wrap gap-1.5 mt-2">
              <button
                v-for="preset in [10000, 100000, 500000, 1000000, 5000000]"
                :key="preset"
                type="button"
                class="px-2.5 py-0.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[11.5px] text-[#374151] num-tabular whitespace-nowrap cursor-pointer"
                @click="setFeeAmountPreset(preset)"
              >
                {{ preset >= 10000 ? `${preset / 10000}万` : preset }}
              </button>
            </div>
          </div>

          <div v-if="feeType === 'non_property'" class="flex flex-wrap items-center gap-3">
            <label class="inline-flex items-center gap-1.5 text-[12.5px] text-[#374151] cursor-pointer whitespace-nowrap">
              <input v-model="nonPropKind" type="radio" value="general" @change="pushFeeSnapshot" />
              其他非财产（50–100元）
            </label>
            <label class="inline-flex items-center gap-1.5 text-[12.5px] text-[#374151] cursor-pointer whitespace-nowrap">
              <input v-model="nonPropKind" type="radio" value="personality" @change="pushFeeSnapshot" />
              人格权案件（100–500元+超额）
            </label>
          </div>

          <div v-if="feeType === 'admin_jurisdiction'" class="flex flex-wrap items-center gap-3">
            <label class="inline-flex items-center gap-1.5 text-[12.5px] text-[#374151] cursor-pointer whitespace-nowrap">
              <input v-model="adminKind" type="radio" value="ip_admin" @change="pushFeeSnapshot" />
              商标/专利/海事行政（100元）
            </label>
            <label class="inline-flex items-center gap-1.5 text-[12.5px] text-[#374151] cursor-pointer whitespace-nowrap">
              <input v-model="adminKind" type="radio" value="other_admin" @change="pushFeeSnapshot" />
              其他行政 / 管辖权异议（50元起）
            </label>
          </div>

          <label v-if="supportsHalf" class="flex items-center gap-2 text-[12.5px] text-[#374151] cursor-pointer pt-1">
            <input
              :checked="feeHalf"
              type="checkbox"
              class="w-4 h-4 rounded"
              @change="pushFeeSnapshot(); feeHalf = $event.target.checked"
            />
            适用简易程序 / 调解结案 / 撤诉减半收取（50%）
          </label>
        </div>

        <div class="p-4 rounded-[14px] bg-[#F5F5F7] space-y-2 num-tabular">
          <div class="flex items-center justify-between gap-2">
            <span class="text-[12px] text-[#6E6E73]">{{ feeResult.title }}</span>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                :disabled="!feeReady"
                class="px-2.5 py-1 rounded-full bg-white border border-[#E5E7EB] hover:border-[#2563EB] disabled:opacity-45 text-[11.5px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="printFeeReport"
              >
                打印结果单
              </button>
              <button
                type="button"
                :disabled="!feeReady"
                class="px-2.5 py-1 rounded-full bg-white border border-[#E5E7EB] hover:border-[#2563EB] disabled:opacity-45 text-[11.5px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="copyFeeReport"
              >
                复制测算结果
              </button>
            </div>
          </div>
          <div class="text-[26px] font-semibold text-[#111111]">
            ¥{{ fmtYuan(feeResult.total) }}
            <span v-if="feeResult.rangeText" class="text-[13px] font-normal text-[#6E6E73] ml-1.5">（{{ feeResult.rangeText }}）</span>
          </div>
          <div v-if="feeType === 'property' && hasFeeNum" class="grid grid-cols-2 gap-2 pt-2 border-t border-[#E5E7EB] text-[12px] text-[#4B5563]">
            <div>参考财产保全费：<strong class="text-[#111111]">¥{{ fmtYuan(calcPreservation(feeAmount)) }}</strong></div>
            <div>参考强制执行费：<strong class="text-[#111111]">¥{{ fmtYuan(calcExecution(feeAmount)) }}</strong></div>
          </div>
        </div>
      </div>

      <div class="xl:col-span-7 apple-card p-6 space-y-4">
        <div class="flex items-center justify-between">
          <h2 class="text-[15px] font-semibold text-[#111111]">分段计费明细与法规依据</h2>
          <span class="text-[12px] text-[#2563EB] font-medium num-tabular whitespace-nowrap">合计 ¥{{ fmtYuan(feeResult.total) }}</span>
        </div>

        <div v-if="feeResult.steps.length" class="overflow-x-auto border border-[#EFEFF4] rounded-[12px]">
          <table class="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr class="bg-[#F9FAFB] border-b border-[#EFEFF4] text-[#6E6E73] font-medium">
                <th class="py-2.5 pl-3 pr-2 whitespace-nowrap">分段区间</th>
                <th class="py-2.5 px-2 whitespace-nowrap text-right">计费基数</th>
                <th class="py-2.5 px-2 whitespace-nowrap">费率/标准</th>
                <th class="py-2.5 px-2 whitespace-nowrap">算式</th>
                <th class="py-2.5 pl-2 pr-3 whitespace-nowrap text-right">分档金额</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-[#F2F2F7] num-tabular">
              <tr v-for="(s, idx) in feeResult.steps" :key="idx" class="hover:bg-[#F8FAFC]">
                <td class="py-2 pl-3 pr-2 font-medium text-[#111111] whitespace-nowrap">{{ s.range }}</td>
                <td class="py-2 px-2 text-right text-[#4B5563] whitespace-nowrap">{{ s.base != null ? `¥${fmtYuan(s.base)}` : '—' }}</td>
                <td class="py-2 px-2 text-[#4B5563] whitespace-nowrap">{{ s.rateText }}</td>
                <td class="py-2 px-2 text-[#6E6E73] whitespace-nowrap">{{ s.formula }}</td>
                <td class="py-2 pl-2 pr-3 text-right font-semibold text-[#111111] whitespace-nowrap">¥{{ fmtYuan(s.fee) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="py-12 text-center border border-dashed border-[#E5E7EB] rounded-[12px] text-[13px] text-[#8E8E93]">
          请输入金额后自动显示分档计费明细
        </div>

        <div class="p-3.5 rounded-[12px] bg-[#EFF6FF] border border-[#BFDBFE] text-[12.5px] text-[#1E3A8A] leading-relaxed">
          {{ feeResult.note }}
        </div>
      </div>
    </div>

    <!-- Tool 2: Interest Calculator -->
    <div v-else-if="activeTool === 'interest'" class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="lg:col-span-6 apple-card p-6 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="text-[15px] font-semibold text-[#111111] whitespace-nowrap">逾期与迟延利息</h2>
          <div class="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              :disabled="!intHistory.length"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] disabled:opacity-40 text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="undoInt"
            >
              <Undo2 class="w-3 h-3" :stroke-width="1.9" />
              <span>撤回</span>
            </button>
            <button
              type="button"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="resetInt"
            >
              <RotateCcw class="w-3 h-3" :stroke-width="1.9" />
              <span>复原</span>
            </button>
          </div>
        </div>

        <div class="inline-flex flex-wrap items-center p-0.5 rounded-full bg-[#F5F5F7] border border-[#E5E7EB]">
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12px] font-medium whitespace-nowrap cursor-pointer"
            :class="intMode === 'lpr' ? 'bg-[#2563EB] text-white' : 'text-[#6E6E73]'"
            @click="pushIntSnapshot(); intMode = 'lpr'"
          >
            一般逾期 / LPR
          </button>
          <button
            type="button"
            class="px-3.5 py-1 rounded-full text-[12px] font-medium whitespace-nowrap cursor-pointer"
            :class="intMode === 'delay' ? 'bg-[#2563EB] text-white' : 'text-[#6E6E73]'"
            @click="pushIntSnapshot(); intMode = 'delay'"
          >
            迟延履行（日万分之1.75）
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">未清偿本金 (元)</label>
            <input
              :value="intPrincipal"
              type="number"
              min="0"
              placeholder="请输入本金金额"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular"
              @focus="pushIntSnapshot"
              @input="intPrincipal = $event.target.value === '' ? '' : Number($event.target.value)"
            />
          </div>
          <div v-if="intMode === 'lpr'">
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">年化利率 (%)</label>
            <input
              :value="intRate"
              type="number"
              step="0.05"
              min="0"
              placeholder="如 3.1"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] num-tabular"
              @focus="pushIntSnapshot"
              @input="intRate = $event.target.value === '' ? '' : Number($event.target.value)"
            />
          </div>
          <div v-else>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">法定日利率</label>
            <input value="0.0175%（日万分之一点七五）" disabled class="w-full h-10 px-3 rounded-[12px] bg-[#F3F4F6] border border-[#E5E7EB] text-[13px] text-[#6E6E73]" />
          </div>
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">起算日期</label>
            <input
              :value="intStart"
              type="date"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
              @focus="pushIntSnapshot"
              @change="intStart = $event.target.value"
            />
          </div>
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">截至日期</label>
            <input
              :value="intEnd"
              type="date"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
              @focus="pushIntSnapshot"
              @change="intEnd = $event.target.value"
            />
          </div>
        </div>
      </div>

      <div class="lg:col-span-6 apple-card p-6 flex flex-col justify-between gap-4">
        <div class="space-y-3">
          <div class="flex items-center justify-between gap-2">
            <h2 class="text-[15px] font-semibold text-[#111111]">测算结果</h2>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                :disabled="!(Number(intPrincipal) > 0 && intDays > 0)"
                class="px-3 py-1 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] disabled:opacity-45 text-[12px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="printInterestReport"
              >
                打印结果单
              </button>
              <button
                type="button"
                :disabled="!(Number(intPrincipal) > 0 && intDays > 0)"
                class="px-3 py-1 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] disabled:opacity-45 text-[12px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="copyInterestReport"
              >
                复制结果
              </button>
            </div>
          </div>
          <div class="p-4 rounded-[14px] bg-[#F5F5F7] space-y-1.5 num-tabular">
            <div class="text-[12px] text-[#6E6E73]">
              计息天数：{{ intDays }} 天（{{ intMode === 'lpr' ? '按 365 天制' : '按日万分之 1.75 单利' }}）
            </div>
            <div class="text-[28px] font-semibold text-[#111111]">¥{{ fmtYuan(interestAmt) }}</div>
            <div class="text-[12.5px] text-[#4B5563]">
              本息合计：<strong class="text-[#111111]">¥{{ fmtYuan(Number(intPrincipal || 0) + interestAmt) }}</strong>
            </div>
          </div>
        </div>
        <div class="p-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#EFEFF4] text-[12px] text-[#6E6E73] leading-relaxed">
          {{
            intMode === 'delay'
              ? '依据《民事诉讼法》第 264 条及法释〔2014〕8 号：加倍部分债务利息 = 尚未清偿的生效法律文书确定的金钱债务 × 日万分之一点七五 × 迟延履行期间。'
              : '一般逾期付款利息或 LPR 利率加倍赔付参照同期全国银行间同业拆借中心公布的 LPR 利率并结合生效文书具体倍数调整年化利率。'
          }}
        </div>
      </div>
    </div>

    <!-- Tool 3: Statutory Deadline Calculator -->
    <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="lg:col-span-6 apple-card p-6 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-[15px] font-semibold text-[#111111] whitespace-nowrap">法定期限与保全续封推算</h2>
          <div class="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              :disabled="!dlHistory.length"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] disabled:opacity-40 text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="undoDl"
            >
              <Undo2 class="w-3 h-3" :stroke-width="1.9" />
              <span>撤回</span>
            </button>
            <button
              type="button"
              class="h-7 px-2.5 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[11.5px] font-medium text-[#374151] inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
              @click="resetDl"
            >
              <RotateCcw class="w-3 h-3" :stroke-width="1.9" />
              <span>复原</span>
            </button>
          </div>
        </div>
        <div class="space-y-3.5">
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">文书送达 / 查封冻结起算日</label>
            <input
              :value="dlStart"
              type="date"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
              @focus="pushDlSnapshot"
              @change="dlStart = $event.target.value"
            />
          </div>
          <div>
            <label class="block text-[12px] font-medium text-[#6E6E73] mb-1">法定期限场景（共 {{ periodPresets.length }} 类）</label>
            <select
              :value="dlPresetId"
              class="w-full h-10 px-3 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[13px]"
              @change="pushDlSnapshot(); dlPresetId = $event.target.value"
            >
              <option v-for="p in periodPresets" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </div>
          <div class="flex flex-wrap gap-1.5 pt-1">
            <button
              v-for="q in periodPresets.slice(0, 6)"
              :key="q.id"
              type="button"
              class="px-2.5 py-1 rounded-full text-[11.5px] whitespace-nowrap cursor-pointer transition"
              :class="dlPresetId === q.id ? 'bg-[#2563EB] text-white' : 'bg-[#F5F5F7] text-[#374151] hover:bg-[#ECEEF2]'"
              @click="pushDlSnapshot(); dlPresetId = q.id"
            >
              {{ q.short }}
            </button>
          </div>
        </div>
      </div>

      <div class="lg:col-span-6 apple-card p-6 flex flex-col justify-between gap-4">
        <div class="space-y-3">
          <div class="flex items-center justify-between gap-2">
            <h2 class="text-[15px] font-semibold text-[#111111]">推算结果</h2>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                class="px-3 py-1 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="printDeadlineReport"
              >
                打印结果单
              </button>
              <button
                type="button"
                class="px-3 py-1 rounded-full bg-[#F5F5F7] hover:bg-[#ECEEF2] text-[12px] font-medium text-[#111111] whitespace-nowrap cursor-pointer"
                @click="copyDeadlineReport"
              >
                复制结果
              </button>
            </div>
          </div>
          <div class="p-5 rounded-[14px] bg-[#F5F5F7] space-y-2 num-tabular">
            <div class="text-[12px] text-[#6E6E73]">期间届满参考日（期满最后一日为法定节假日时顺延至休假后第一工作日）</div>
            <div class="text-[30px] font-semibold text-[#2563EB]">{{ dlResult.endISO }}</div>
            <div v-if="dlResult.warnISO" class="pt-2 border-t border-[#E5E7EB] text-[13px] text-[#B54708] font-medium">
              续行保全预警日（届满前 15 日）：{{ dlResult.warnISO }}
            </div>
          </div>
        </div>

        <div class="p-3.5 rounded-[12px] bg-[#EFF6FF] border border-[#BFDBFE] text-[12.5px] text-[#1E3A8A] leading-relaxed">
          {{ dlResult.basis }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import { RotateCcw, Undo2 } from 'lucide-vue-next';
import { notify } from '../api/client';
import { printSectionsA4 } from '../utils/printA4';

const activeTool = ref('fee');
const toolTabs = [
  { key: 'fee', label: '诉讼费用测算' },
  { key: 'interest', label: '逾期 / 迟延利息' },
  { key: 'deadline', label: '法定期限推算' },
];

// Tool 1 state + history
const feeType = ref('property');
const feeAmount = ref('');
const feeHalf = ref(false);
const nonPropKind = ref('general');
const adminKind = ref('other_admin');
const feeHistory = ref([]);

function pushFeeSnapshot() {
  const snap = {
    feeType: feeType.value,
    feeAmount: feeAmount.value,
    feeHalf: feeHalf.value,
    nonPropKind: nonPropKind.value,
    adminKind: adminKind.value,
  };
  const prev = feeHistory.value[feeHistory.value.length - 1];
  if (prev && JSON.stringify(prev) === JSON.stringify(snap)) return;
  feeHistory.value.push(snap);
  if (feeHistory.value.length > 30) feeHistory.value.shift();
}

function undoFee() {
  const prev = feeHistory.value.pop();
  if (!prev) return;
  feeType.value = prev.feeType;
  feeAmount.value = prev.feeAmount;
  feeHalf.value = prev.feeHalf;
  nonPropKind.value = prev.nonPropKind;
  adminKind.value = prev.adminKind;
}

function resetFee() {
  pushFeeSnapshot();
  feeType.value = 'property';
  feeAmount.value = '';
  feeHalf.value = false;
  nonPropKind.value = 'general';
  adminKind.value = 'other_admin';
}

function onFeeTypeChange(val) {
  pushFeeSnapshot();
  feeType.value = val;
}

function setFeeAmountPreset(val) {
  pushFeeSnapshot();
  feeAmount.value = val;
}

const feeTypeOptions = [
  { key: 'property', label: '财产案件受理费（一审 / 民事商事）' },
  { key: 'counterclaim', label: '反诉案件受理费（按标准减半）' },
  { key: 'appeal', label: '二审上诉受理费（按上诉请求金额）' },
  { key: 'preservation', label: '财产保全申请费（最高 5,000 元封顶）' },
  { key: 'execution', label: '申请强制执行费（分段超额累进）' },
  { key: 'payment_order', label: '支付令申请费（财产标准 1/3）' },
  { key: 'labor', label: '劳动争议案件受理费（固定 10 元）' },
  { key: 'ip', label: '知识产权民事案件受理费' },
  { key: 'non_property', label: '非财产 / 人格权侵害案件' },
  { key: 'admin_jurisdiction', label: '行政案件 / 管辖权异议' },
];

const needsAmount = computed(() =>
  ['property', 'counterclaim', 'appeal', 'preservation', 'execution', 'payment_order', 'ip'].includes(feeType.value) ||
  (feeType.value === 'non_property' && nonPropKind.value === 'personality')
);

const supportsHalf = computed(() => ['property', 'appeal'].includes(feeType.value));
const hasFeeNum = computed(() => feeAmount.value !== '' && feeAmount.value !== null && !Number.isNaN(Number(feeAmount.value)) && Number(feeAmount.value) > 0);
const feeReady = computed(() => !needsAmount.value || hasFeeNum.value);

const amountLabel = computed(() => {
  if (feeType.value === 'execution') return '申请执行金额 / 价额 (元)';
  if (feeType.value === 'preservation') return '申请财产保全金额 (元)';
  if (feeType.value === 'appeal') return '上诉请求争议金额 (元)';
  if (feeType.value === 'ip') return '有争议金额填金额，无争议金额填 0 (元)';
  if (feeType.value === 'non_property') return '损害赔偿请求金额 (元)';
  return '诉讼标的额 / 争议金额 (元)';
});

function fmtYuan(n) {
  return Number(n || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function calcPropertyBrackets(amount) {
  const x = Math.max(0, Number(amount || 0));
  const tiers = [
    { limit: 10000, label: '1 万元以下', rate: 0, fixed: 50, rateText: '固定 50 元' },
    { limit: 100000, label: '1万–10万元', rate: 0.025, rateText: '2.5%' },
    { limit: 200000, label: '10万–20万元', rate: 0.02, rateText: '2.0%' },
    { limit: 500000, label: '20万–50万元', rate: 0.015, rateText: '1.5%' },
    { limit: 1000000, label: '50万–100万元', rate: 0.01, rateText: '1.0%' },
    { limit: 2000000, label: '100万–200万元', rate: 0.009, rateText: '0.9%' },
    { limit: 5000000, label: '200万–500万元', rate: 0.008, rateText: '0.8%' },
    { limit: 10000000, label: '500万–1000万元', rate: 0.007, rateText: '0.7%' },
    { limit: 20000000, label: '1000万–2000万元', rate: 0.006, rateText: '0.6%' },
    { limit: Infinity, label: '超过 2000 万元', rate: 0.005, rateText: '0.5%' },
  ];

  const steps = [];
  let prev = 0;
  let total = 0;
  for (const t of tiers) {
    if (x <= prev && prev > 0) break;
    if (t.fixed !== undefined) {
      const base = Math.min(x, t.limit);
      steps.push({ range: t.label, base, rateText: t.rateText, formula: '≤1万元固定 50 元', fee: 50 });
      total += 50;
      if (x <= t.limit) break;
      prev = t.limit;
      continue;
    }
    const seg = Math.min(x, t.limit) - prev;
    if (seg > 0) {
      const fee = seg * t.rate;
      steps.push({
        range: t.label,
        base: seg,
        rateText: t.rateText,
        formula: `${fmtYuan(seg)} × ${t.rateText}`,
        fee,
      });
      total += fee;
    }
    if (x <= t.limit) break;
    prev = t.limit;
  }
  return { total, steps };
}

function calcPreservation(amount) {
  const x = Math.max(0, Number(amount || 0));
  if (x <= 1000) return 30;
  if (x <= 100000) return 30 + (x - 1000) * 0.01;
  return Math.min(5000, 1020 + (x - 100000) * 0.005);
}

function calcExecution(amount) {
  const x = Math.max(0, Number(amount || 0));
  if (x <= 0) return 50;
  if (x <= 10000) return 50;
  if (x <= 500000) return 50 + (x - 10000) * 0.015;
  if (x <= 5000000) return 50 + 490000 * 0.015 + (x - 500000) * 0.01;
  if (x <= 10000000) return 50 + 490000 * 0.015 + 4500000 * 0.01 + (x - 5000000) * 0.005;
  return 50 + 490000 * 0.015 + 4500000 * 0.01 + 5000000 * 0.005 + (x - 10000000) * 0.001;
}

const feeResult = computed(() => {
  const rawInput = feeAmount.value;
  const emptyInput = rawInput === '' || rawInput === null || rawInput === undefined;
  const amt = Math.max(0, Number(rawInput || 0));
  const half = supportsHalf.value && feeHalf.value;

  if (feeType.value === 'property' || feeType.value === 'appeal') {
    const isAppeal = feeType.value === 'appeal';
    if (emptyInput) {
      return {
        title: isAppeal ? '二审上诉受理费' : '财产案件受理费',
        total: 0,
        steps: [],
        note: isAppeal
          ? '依据《诉讼费用交纳办法》第 17 条：对财产案件提起上诉的，按照不服一审判决部分的上诉请求数额交纳案件受理费。'
          : '依据《诉讼费用交纳办法》第 13 条第(一)项财产案件十档超额累进费率计收。',
      };
    }
    const raw = calcPropertyBrackets(amt);
    const steps = half
      ? raw.steps.map((s) => ({ ...s, fee: s.fee * 0.5, formula: `(${s.formula}) × 50%` }))
      : raw.steps;
    const total = half ? raw.total * 0.5 : raw.total;
    return {
      title: isAppeal ? '二审上诉受理费' : '财产案件受理费',
      total,
      steps,
      note: half
        ? '已按《诉讼费用交纳办法》第 15、16 条适用简易程序、调解结案或撤诉减半（50%）计收。'
        : isAppeal
          ? '依据《诉讼费用交纳办法》第 17 条：对财产案件提起上诉的，按照不服一审判决部分的上诉请求数额交纳案件受理费。'
          : '依据《诉讼费用交纳办法》第 13 条第(一)项财产案件十档超额累进费率全额计算。',
    };
  }

  if (feeType.value === 'counterclaim') {
    if (emptyInput) {
      return {
        title: '反诉案件受理费（依法减半）',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 18 条：被告提起反诉、有独立请求权的第三人提出与本案有关的诉讼请求，人民法院决定合并审理的，分别减半交纳案件受理费。',
      };
    }
    const raw = calcPropertyBrackets(amt);
    const steps = raw.steps.map((s) => ({ ...s, fee: s.fee * 0.5, formula: `(${s.formula}) × 50%` }));
    return {
      title: '反诉案件受理费（依法减半）',
      total: raw.total * 0.5,
      steps,
      note: '依据《诉讼费用交纳办法》第 18 条：被告提起反诉、有独立请求权的第三人提出与本案有关的诉讼请求，人民法院决定合并审理的，分别减半交纳案件受理费。',
    };
  }

  if (feeType.value === 'payment_order') {
    if (emptyInput) {
      return {
        title: '支付令申请费（财产标准 1/3）',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 14 条第(三)项：依法申请支付令的，比照财产案件受理费标准的 1/3 交纳。',
      };
    }
    const raw = calcPropertyBrackets(amt);
    const steps = raw.steps.map((s) => ({ ...s, fee: s.fee / 3, formula: `(${s.formula}) ÷ 3` }));
    return {
      title: '支付令申请费（财产标准 1/3）',
      total: raw.total / 3,
      steps,
      note: '依据《诉讼费用交纳办法》第 14 条第(三)项：依法申请支付令的，比照财产案件受理费标准的 1/3 交纳。',
    };
  }

  if (feeType.value === 'preservation') {
    if (emptyInput) {
      return {
        title: '财产保全申请费（封顶 5,000 元）',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 14 条第(二)项分段计算（单案最高 5,000 元封顶）。',
      };
    }
    const steps = [];
    if (amt <= 1000) {
      steps.push({ range: '1,000 元以下', base: amt, rateText: '固定 30 元', formula: '固定 30.00 元', fee: 30 });
    } else {
      steps.push({ range: '1,000 元以下部分', base: 1000, rateText: '固定 30 元', formula: '30.00 元', fee: 30 });
      const seg2 = Math.min(amt, 100000) - 1000;
      if (seg2 > 0) steps.push({ range: '1千–10万元部分', base: seg2, rateText: '1.0%', formula: `${fmtYuan(seg2)} × 1%`, fee: seg2 * 0.01 });
      if (amt > 100000) {
        const seg3 = amt - 100000;
        steps.push({ range: '超过 10 万元部分', base: seg3, rateText: '0.5%', formula: `${fmtYuan(seg3)} × 0.5%`, fee: seg3 * 0.005 });
      }
    }
    const rawSum = steps.reduce((a, b) => a + b.fee, 0);
    const capped = Math.min(5000, rawSum);
    return {
      title: '财产保全申请费（封顶 5,000 元）',
      total: capped,
      steps,
      note: rawSum > 5000
        ? `分段合计 ¥${fmtYuan(rawSum)}，依据《诉讼费用交纳办法》第 14 条第(二)项最高不超过 5,000 元，已按 5,000.00 元封顶。`
        : '依据《诉讼费用交纳办法》第 14 条第(二)项分段计算（单案最高 5,000 元封顶）。',
    };
  }

  if (feeType.value === 'execution') {
    if (emptyInput) {
      return {
        title: '申请强制执行费',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 14 条第(一)项：无执行金额每件 50–500 元；有执行金额按分段超额累进计算（输 0 按无执行金额测算）。',
      };
    }
    if (amt === 0) {
      return {
        title: '申请执行费（无执行金额）',
        total: 50,
        rangeText: '50–500 元',
        steps: [{ range: '没有执行金额或者价额', base: 0, rateText: '50–500 元/件', formula: '按最低标准 50.00 元测算', fee: 50 }],
        note: '依据《诉讼费用交纳办法》第 14 条第(一)项：没有执行金额或者价额的，每件交纳 50 元至 500 元。',
      };
    }
    const execTiers = [
      { limit: 10000, label: '1 万元以下', rate: 0, fixed: 50, rateText: '固定 50 元' },
      { limit: 500000, label: '1万–50万元', rate: 0.015, rateText: '1.5%' },
      { limit: 5000000, label: '50万–500万元', rate: 0.01, rateText: '1.0%' },
      { limit: 10000000, label: '500万–1000万元', rate: 0.005, rateText: '0.5%' },
      { limit: Infinity, label: '超过 1000 万元', rate: 0.001, rateText: '0.1%' },
    ];
    const steps = [];
    let prev = 0;
    for (const t of execTiers) {
      if (t.fixed !== undefined) {
        steps.push({ range: t.label, base: Math.min(amt, t.limit), rateText: t.rateText, formula: '固定 50.00 元', fee: 50 });
        if (amt <= t.limit) break;
        prev = t.limit;
        continue;
      }
      const seg = Math.min(amt, t.limit) - prev;
      if (seg > 0) {
        steps.push({ range: t.label, base: seg, rateText: t.rateText, formula: `${fmtYuan(seg)} × ${t.rateText}`, fee: seg * t.rate });
      }
      if (amt <= t.limit) break;
      prev = t.limit;
    }
    return {
      title: '申请强制执行费',
      total: calcExecution(amt),
      steps,
      note: '依据《诉讼费用交纳办法》第 14 条第(一)项及第 20 条：申请执行费由被执行人负担，法院立案时一般不预收，执行到位后扣缴。',
    };
  }

  if (feeType.value === 'labor') {
    return {
      title: '劳动争议案件受理费',
      total: 10,
      steps: [{ range: '劳动争议一审/二审', base: null, rateText: '每件 10 元', formula: '按件计收 10.00 元', fee: 10 }],
      note: '依据《诉讼费用交纳办法》第 13 条第(四)项：劳动争议案件每件交纳 10 元（前置劳动仲裁阶段不收费）。',
    };
  }

  if (feeType.value === 'ip') {
    if (emptyInput) {
      return {
        title: '知识产权民事案件受理费',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 13 条第(三)项：无争议金额每件 500–1,000 元（输入 0 测算）；有争议金额按财产案件标准交纳。',
      };
    }
    if (amt === 0) {
      return {
        title: '知识产权民事案件（无争议金额）',
        total: 500,
        rangeText: '500–1,000 元',
        steps: [{ range: '没有争议金额或者价额', base: 0, rateText: '500–1,000 元/件', formula: '按最低标准 500.00 元测算', fee: 500 }],
        note: '依据《诉讼费用交纳办法》第 13 条第(三)项：知识产权民事案件，没有争议金额或者价额的，每件交纳 500 元至 1,000 元；有争议金额时请直接输入金额自动按财产标准计算。',
      };
    }
    const raw = calcPropertyBrackets(amt);
    return {
      title: '知识产权民事案件（有争议金额）',
      total: raw.total,
      steps: raw.steps,
      note: '依据《诉讼费用交纳办法》第 13 条第(三)项：知识产权民事案件有争议金额或者价额的，按照财产案件的标准交纳。',
    };
  }

  if (feeType.value === 'non_property') {
    if (nonPropKind.value === 'general') {
      return {
        title: '其他非财产案件受理费',
        total: 50,
        rangeText: '50–100 元',
        steps: [{ range: '其他非财产案件（除离婚/人格权外）', base: null, rateText: '50–100 元/件', formula: '按 50.00 元测算', fee: 50 }],
        note: '依据《诉讼费用交纳办法》第 13 条第(二)项第 3 目：其他非财产案件每件交纳 50 元至 100 元。',
      };
    }
    if (emptyInput) {
      return {
        title: '侵害人格权案件受理费',
        total: 0,
        steps: [],
        note: '依据《诉讼费用交纳办法》第 13 条第(二)项第 2 目：每件交纳 100–500 元；涉赔超 5 万至 10 万部分按 1%、超 10 万部分按 0.5% 交纳。',
      };
    }
    const steps = [{ range: '基础受理费（含 5 万元以下）', base: Math.min(amt, 50000), rateText: '100–500 元/件', formula: '按 100.00 元测算', fee: 100 }];
    let total = 100;
    if (amt > 50000) {
      const seg1 = Math.min(amt, 100000) - 50000;
      if (seg1 > 0) {
        steps.push({ range: '5万–10万元部分', base: seg1, rateText: '1.0%', formula: `${fmtYuan(seg1)} × 1%`, fee: seg1 * 0.01 });
        total += seg1 * 0.01;
      }
    }
    if (amt > 100000) {
      const seg2 = amt - 100000;
      steps.push({ range: '超过 10 万元部分', base: seg2, rateText: '0.5%', formula: `${fmtYuan(seg2)} × 0.5%`, fee: seg2 * 0.005 });
      total += seg2 * 0.005;
    }
    return {
      title: '侵害人格权案件受理费',
      total,
      steps,
      note: '依据《诉讼费用交纳办法》第 13 条第(二)项第 2 目：侵害姓名权、名称权、肖像权、名誉权、荣誉权等人格权案件，每件交纳 100–500 元；涉及损害赔偿超过 5 万至 10 万部分按 1%、超过 10 万部分按 0.5% 交纳。',
    };
  }

  const isIpAdmin = adminKind.value === 'ip_admin';
  return {
    title: isIpAdmin ? '商标 / 专利 / 海事行政案件' : '其他行政案件 / 管辖权异议',
    total: isIpAdmin ? 100 : 50,
    rangeText: isIpAdmin ? '' : '50–100 元',
    steps: [
      {
        range: isIpAdmin ? '商标、专利、海事行政案件' : '其他行政案件 / 管辖权异议不成立',
        base: null,
        rateText: isIpAdmin ? '每件 100 元' : '50–100 元/件',
        formula: isIpAdmin ? '固定 100.00 元' : '按 50.00 元测算',
        fee: isIpAdmin ? 100 : 50,
      },
    ],
    note: '依据《诉讼费用交纳办法》第 13 条第(五)(六)项：商标、专利、海事行政案件每件交纳 100 元；其他行政案件每件 50 元；当事人提出案件管辖权异议且异议不成立的，每件交纳 50 元至 100 元。',
  };
});

async function copyFeeReport() {
  const lines = [
    `【诉讼费用测算结果】`,
    `费用类别：${feeResult.value.title}`,
    ...(needsAmount.value ? [`测算基数：¥${fmtYuan(feeAmount.value)}`] : []),
    `估算费用：¥${fmtYuan(feeResult.value.total)}${feeResult.value.rangeText ? `（${feeResult.value.rangeText}）` : ''}`,
    `依据说明：${feeResult.value.note}`,
  ];
  try {
    await navigator.clipboard.writeText(lines.join('\n'));
    notify('测算结果已复制', 'success');
  } catch {
    notify('复制失败，请检查剪贴板权限', 'error');
  }
}

// Tool 2: Interest + history
const todayStr = new Date().toISOString().slice(0, 10);
const intMode = ref('lpr');
const intPrincipal = ref('');
const intRate = ref(3.1);
const intStart = ref('');
const intEnd = ref(todayStr);
const intHistory = ref([]);

function pushIntSnapshot() {
  const snap = {
    intMode: intMode.value,
    intPrincipal: intPrincipal.value,
    intRate: intRate.value,
    intStart: intStart.value,
    intEnd: intEnd.value,
  };
  const prev = intHistory.value[intHistory.value.length - 1];
  if (prev && JSON.stringify(prev) === JSON.stringify(snap)) return;
  intHistory.value.push(snap);
  if (intHistory.value.length > 30) intHistory.value.shift();
}

function undoInt() {
  const prev = intHistory.value.pop();
  if (!prev) return;
  intMode.value = prev.intMode;
  intPrincipal.value = prev.intPrincipal;
  intRate.value = prev.intRate;
  intStart.value = prev.intStart;
  intEnd.value = prev.intEnd;
}

function resetInt() {
  pushIntSnapshot();
  intMode.value = 'lpr';
  intPrincipal.value = '';
  intRate.value = 3.1;
  intStart.value = '';
  intEnd.value = todayStr;
}

const intDays = computed(() => {
  if (!intStart.value || !intEnd.value) return 0;
  const a = new Date(intStart.value);
  const b = new Date(intEnd.value);
  if (Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) return 0;
  return Math.max(0, Math.round((b - a) / 86400000));
});

const interestAmt = computed(() => {
  const p = Math.max(0, Number(intPrincipal.value || 0));
  if (p <= 0 || intDays.value <= 0) return 0;
  if (intMode.value === 'delay') {
    return p * 0.000175 * intDays.value;
  }
  return p * (Math.max(0, Number(intRate.value || 0)) / 100) * (intDays.value / 365);
});

async function copyInterestReport() {
  const lines = [
    intMode.value === 'delay' ? '【执行迟延履行利息测算】' : '【一般逾期利息 / LPR 测算】',
    `本金：¥${fmtYuan(intPrincipal.value)} · 计息区间：${intStart.value} 至 ${intEnd.value}（${intDays.value} 天）`,
    `利息金额：¥${fmtYuan(interestAmt.value)}`,
    `本息合计：¥${fmtYuan(Number(intPrincipal.value || 0) + interestAmt.value)}`,
  ];
  try {
    await navigator.clipboard.writeText(lines.join('\n'));
    notify('利息测算结果已复制', 'success');
  } catch {
    notify('复制失败', 'error');
  }
}

// Tool 3: Deadlines + history
const periodPresets = [
  { id: 'appeal_judgment', short: '一审判决上诉 15日', name: '上诉期 · 民事/行政一审判决（15日）', mode: 'days', val: 15, basis: '《民事诉讼法》第171条、《行政诉讼法》第85条：自判决书送达之日起十五日内提起上诉。' },
  { id: 'appeal_ruling', short: '一审裁定上诉 10日', name: '上诉期 · 民事/行政一审裁定（10日）', mode: 'days', val: 10, basis: '《民事诉讼法》第171条：自裁定书送达之日起十日内提起上诉。' },
  { id: 'arb_reply', short: '劳动仲裁答辩 10日', name: '劳动仲裁答辩期（10日）', mode: 'days', val: 10, basis: '《劳动争议调解仲裁法》第30条：被申请人收到仲裁申请书副本后十日内提交答辩书。' },
  { id: 'proof_30', short: '举证/公告 30日', name: '举证 / 公告送达期限（30日）', mode: 'days', val: 30, basis: '《民事诉讼法》及相关司法解释：公告送达期为三十日；举证期限一般参照法院通知书载明期限。' },
  { id: 'pres_prelit', short: '诉前保全起诉 30日', name: '诉前财产保全起诉期（30日）', mode: 'days', val: 30, basis: '《民事诉讼法》第104条：申请人在人民法院采取保全措施后三十日内不依法提起诉讼或申请仲裁的，法院应当解除保全。' },
  { id: 'execution', short: '申请强制执行 2年', name: '申请强制执行期间（2年）', mode: 'months', val: 24, basis: '《民事诉讼法》第250条：申请执行的期间为二年，自法律文书规定履行期间的最后一日起计算。' },
  { id: 'retrial_6m', short: '再审申请 6个月', name: '申请再审期间（6个月）', mode: 'months', val: 6, basis: '《民事诉讼法》第212条：当事人申请再审，应当在判决、裁定发生法律效力后六个月内提出。' },
  { id: 'pres_bank', short: '银行冻结 1年', name: '保全冻结 · 银行存款/账户（1年）', mode: 'months', val: 12, isPreservation: true, basis: '《民诉法解释》第487条：人民法院冻结被执行人的银行存款的期限不得超过一年。续行冻结需在届满前申请。' },
  { id: 'pres_movable', short: '动产查封 2年', name: '保全查封 · 动产查封扣押（2年）', mode: 'months', val: 24, isPreservation: true, basis: '《民诉法解释》第487条：查封、扣押动产的期限不得超过二年。' },
  { id: 'pres_realty', short: '不动产/股权 3年', name: '保全查封 · 不动产/股权冻结（3年）', mode: 'months', val: 36, isPreservation: true, basis: '《民诉法解释》第487条：查封不动产、冻结其他财产权的期限不得超过三年。' },
];

const dlStart = ref(todayStr);
const dlPresetId = ref('appeal_judgment');
const dlHistory = ref([]);

function pushDlSnapshot() {
  const snap = { dlStart: dlStart.value, dlPresetId: dlPresetId.value };
  const prev = dlHistory.value[dlHistory.value.length - 1];
  if (prev && JSON.stringify(prev) === JSON.stringify(snap)) return;
  dlHistory.value.push(snap);
  if (dlHistory.value.length > 30) dlHistory.value.shift();
}

function undoDl() {
  const prev = dlHistory.value.pop();
  if (!prev) return;
  dlStart.value = prev.dlStart;
  dlPresetId.value = prev.dlPresetId;
}

function resetDl() {
  pushDlSnapshot();
  dlStart.value = todayStr;
  dlPresetId.value = 'appeal_judgment';
}

function toISO(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function printFeeReport() {
  const kpis = [
    ['费用类别', feeResult.value.title],
    ['测算基数', needsAmount.value ? `¥${fmtYuan(feeAmount.value)}` : '按件计费'],
    ['预估费用', `¥${fmtYuan(feeResult.value.total)}${feeResult.value.rangeText ? `（${feeResult.value.rangeText}）` : ''}`],
  ];
  if (feeType.value === 'property' && hasFeeNum.value) {
    kpis.push(['参考保全费', `¥${fmtYuan(calcPreservation(feeAmount.value))}`]);
    kpis.push(['参考执行费', `¥${fmtYuan(calcExecution(feeAmount.value))}`]);
  }
  printSectionsA4({
    title: '诉讼费用测算结果单',
    subtitle: feeResult.value.title,
    kpis,
    sections: [{ title: '计算依据说明', content: feeResult.value.note }],
    tables: feeResult.value.steps.length
      ? [{
          title: '分段计费明细',
          headers: ['区间档位', '基数', '费率 / 标准', '算式', '金额 (元)'],
          rows: feeResult.value.steps.map((s) => [s.range, s.base != null ? `¥${fmtYuan(s.base)}` : '—', s.rateText, s.formula, `¥${fmtYuan(s.fee)}`]),
        }]
      : [],
    landscape: false,
  });
}

function printInterestReport() {
  const p = Number(intPrincipal.value || 0);
  printSectionsA4({
    title: intMode.value === 'delay' ? '执行迟延履行利息测算结果单' : '逾期利息 / LPR 测算结果单',
    subtitle: `计息区间：${intStart.value} 至 ${intEnd.value}`,
    kpis: [
      ['计息本金', `¥${fmtYuan(p)}`],
      ['计息方式', intMode.value === 'delay' ? '日万分之 1.75 单利' : `年化 ${intRate.value}% / 365天`],
      ['计息天数', `${intDays.value} 天`],
      ['利息金额', `¥${fmtYuan(interestAmt.value)}`],
      ['本息合计', `¥${fmtYuan(p + interestAmt.value)}`],
    ],
    sections: [{
      title: '法理与计算说明',
      content: intMode.value === 'delay'
        ? '依据《民事诉讼法》第 264 条及法释〔2014〕8 号：加倍部分债务利息 = 尚未清偿金钱债务 × 日万分之一点七五 × 迟延履行期间。'
        : `依据生效文书确定利率或同期 LPR：本金 ¥${fmtYuan(p)} × ${intRate.value}% × (${intDays.value} / 365) = ¥${fmtYuan(interestAmt.value)}。`,
    }],
    landscape: false,
  });
}

async function copyDeadlineReport() {
  const preset = periodPresets.find((p) => p.id === dlPresetId.value) || periodPresets[0];
  const lines = [
    `【法定期限推算结果】`,
    `期限事项：${preset.name}`,
    `起算日期：${dlStart.value}`,
    `届满参考日：${dlResult.value.endISO}`,
    ...(dlResult.value.warnISO ? [`续行保全预警日（前15日）：${dlResult.value.warnISO}`] : []),
    `法律依据：${dlResult.value.basis}`,
  ];
  try {
    await navigator.clipboard.writeText(lines.join('\n'));
    notify('期限推算结果已复制', 'success');
  } catch {
    notify('复制失败', 'error');
  }
}

function printDeadlineReport() {
  const preset = periodPresets.find((p) => p.id === dlPresetId.value) || periodPresets[0];
  const kpis = [
    ['期限事项', preset.name],
    ['送达 / 起算日', dlStart.value],
    ['期间届满参考日', dlResult.value.endISO],
  ];
  if (dlResult.value.warnISO) kpis.push(['续封预警日（前15日）', dlResult.value.warnISO]);
  printSectionsA4({
    title: '法定期限与保全续封推算结果单',
    subtitle: preset.name,
    kpis,
    sections: [{ title: '法定依据与顺延提示', content: `${dlResult.value.basis}（期满最后一日为法定节假日时顺延至休假后第一工作日。）` }],
    landscape: false,
  });
}

const dlResult = computed(() => {
  const preset = periodPresets.find((p) => p.id === dlPresetId.value) || periodPresets[0];
  const base = new Date(`${dlStart.value}T00:00:00`);
  if (Number.isNaN(base.getTime())) {
    return { endISO: '—', warnISO: '', basis: preset.basis };
  }
  const end = new Date(base.getTime());
  if (preset.mode === 'months') {
    end.setMonth(end.getMonth() + preset.val);
  } else {
    end.setDate(end.getDate() + preset.val);
  }
  let warnISO = '';
  if (preset.isPreservation) {
    const warn = new Date(end.getTime());
    warn.setDate(warn.getDate() - 15);
    warnISO = toISO(warn);
  }
  return { endISO: toISO(end), warnISO, basis: preset.basis };
});
</script>
