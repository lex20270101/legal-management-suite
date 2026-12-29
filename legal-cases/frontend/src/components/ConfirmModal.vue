<template>
  <Transition name="drawer-backdrop">
    <div
      v-if="confirmState.open"
      class="fixed inset-0 z-[70] bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4"
      @click.self="resolveConfirm(false)"
    >
      <Transition name="modal-spring" appear>
        <div class="w-full max-w-[430px] bg-white border border-[#E5E7EB] rounded-[20px] shadow-2xl overflow-hidden">
          <div class="p-6 space-y-4">
            <div class="flex items-start gap-3">
              <div
                class="w-9 h-9 rounded-full flex items-center justify-center shrink-0"
                :class="confirmState.danger ? 'bg-[#FEF3F2] text-[#B42318]' : 'bg-[#EFF6FF] text-[#2563EB]'"
              >
                <AlertTriangle class="w-4.5 h-4.5" :stroke-width="1.75" />
              </div>
              <div class="min-w-0 flex-1">
                <h3 class="text-[16px] font-semibold text-[#111111]">{{ confirmState.title }}</h3>
                <p class="text-[13px] text-[#4B5563] mt-1.5 leading-relaxed whitespace-pre-line">{{ confirmState.message }}</p>
              </div>
            </div>

            <div v-if="confirmState.requireWord" class="p-3 rounded-[10px] bg-[#FEF3F2] border border-[#FECDCA] space-y-2">
              <div class="text-[12px] text-[#991B1B]">
                为防止误操作覆盖当前数据，请输入「<strong class="select-all">{{ confirmState.requireWord }}</strong>」后确认：
              </div>
              <input
                v-model.trim="confirmState.inputWord"
                type="text"
                :placeholder="`请输入 ${confirmState.requireWord}`"
                class="w-full h-9 px-3 rounded-[10px] bg-white border border-[#FCA5A5] text-[13px] focus:outline-none focus:border-[#DC2626]"
                @keyup.enter="canConfirm && resolveConfirm(true)"
              />
            </div>

            <div class="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                class="h-9 px-4 rounded-full bg-white border border-[#E5E7EB] hover:bg-[#F9FAFB] text-[13px] font-medium text-[#374151] cursor-pointer"
                @click="resolveConfirm(false)"
              >
                {{ confirmState.cancelText }}
              </button>
              <button
                type="button"
                :disabled="!canConfirm"
                class="h-9 px-5 rounded-full text-white text-[13px] font-medium disabled:opacity-45 cursor-pointer"
                :class="confirmState.danger ? 'bg-[#DC2626] hover:bg-[#B91C1C]' : 'bg-[#2563EB] hover:bg-[#1D4ED8]'"
                @click="resolveConfirm(true)"
              >
                {{ confirmState.confirmText }}
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed } from 'vue';
import { AlertTriangle } from 'lucide-vue-next';
import { confirmState, resolveConfirm } from '../utils/confirm';

const canConfirm = computed(() => !confirmState.requireWord || confirmState.inputWord === confirmState.requireWord);
</script>
