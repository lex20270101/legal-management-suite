<template>
  <Transition name="drawer-backdrop">
    <div v-if="open" class="fixed inset-0 z-50 bg-black/25 backdrop-blur-[4px] flex items-center justify-center p-4" @click.self="$emit('close')">
      <div class="w-full max-w-[400px] bg-white border border-zinc-200 rounded-2xl shadow-2xl overflow-hidden">
        <div class="flex items-center justify-between px-5 py-4 border-b border-zinc-100">
          <h2 class="text-[15px] font-semibold text-[#18181B]">修改个人登录口令</h2>
          <button type="button" class="w-7 h-7 rounded-full hover:bg-zinc-100 flex items-center justify-center cursor-pointer" @click="$emit('close')">
            <X class="w-4 h-4 text-zinc-500" :stroke-width="1.8" />
          </button>
        </div>
        <form class="p-5 space-y-3.5" @submit.prevent="submit">
          <div>
            <label class="block text-[12px] font-medium text-zinc-600 mb-1">原登录口令</label>
            <input v-model="oldPw" type="password" required class="w-full h-10 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[13px]" />
          </div>
          <div>
            <label class="block text-[12px] font-medium text-zinc-600 mb-1">新登录口令（至少 8 位）</label>
            <input v-model="newPw" type="password" required minlength="8" class="w-full h-10 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[13px]" />
          </div>
          <div>
            <label class="block text-[12px] font-medium text-zinc-600 mb-1">确认新口令</label>
            <input v-model="confirmPw" type="password" required minlength="8" class="w-full h-10 px-3 rounded-xl bg-zinc-50 border border-zinc-200 text-[13px]" />
          </div>
          <div v-if="err" class="text-[12px] text-red-700 bg-red-50 border border-red-200 rounded-xl px-3 py-2">{{ err }}</div>
          <div class="flex justify-end gap-2 pt-2">
            <button type="button" class="h-9 px-4 rounded-full bg-zinc-100 text-[12.5px] font-medium text-zinc-700 cursor-pointer" @click="$emit('close')">取消</button>
            <button type="submit" :disabled="saving" class="h-9 px-5 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[12.5px] font-medium cursor-pointer">
              {{ saving ? '保存中...' : '确认修改' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { ref, watch } from 'vue';
import { X } from 'lucide-vue-next';
import { apiFetch, notify } from '../api/client';

const props = defineProps({ open: Boolean });
const emit = defineEmits(['close']);

const oldPw = ref('');
const newPw = ref('');
const confirmPw = ref('');
const saving = ref(false);
const err = ref('');

watch(() => props.open, (v) => {
  if (v) {
    oldPw.value = '';
    newPw.value = '';
    confirmPw.value = '';
    err.value = '';
  }
});

async function submit() {
  err.value = '';
  if (newPw.value.length < 8) {
    err.value = '新口令至少需要 8 位字符';
    return;
  }
  if (newPw.value !== confirmPw.value) {
    err.value = '两次输入的新口令不一致';
    return;
  }
  saving.value = true;
  try {
    await apiFetch('/api/me/password', {
      method: 'POST',
      body: { old: oldPw.value, new: newPw.value },
    });
    notify('登录口令已更新', 'success');
    emit('close');
  } catch (e) {
    err.value = e.message || '修改口令失败';
  } finally {
    saving.value = false;
  }
}
</script>
