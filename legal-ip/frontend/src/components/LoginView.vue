<template>
  <div class="min-h-screen bg-[#F6F7F8] flex items-center justify-center p-6">
    <div class="w-full max-w-[400px] apple-card p-8 shadow-[0_24px_60px_-24px_rgba(17,17,17,0.12)]">
      <div class="flex flex-col items-center text-center mb-7">
        <img
          src="/brand-icon.png"
          alt="知识产权管理系统"
          class="w-16 h-16 rounded-[18px] shadow-[0_10px_28px_-8px_rgba(0,122,255,0.35)] mb-4 select-none"
        />
        <h1 class="text-[20px] font-semibold tracking-[-0.02em] text-[#18181B]">
          知识产权管理系统
        </h1>
      </div>

      <form class="space-y-4" @submit.prevent="handleSubmit">
        <div>
          <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">账号或姓名</label>
          <input
            v-model.trim="username"
            type="text"
            autocomplete="username"
            placeholder="请输入账号或姓名"
            class="w-full h-11 px-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[14px] text-[#111111] placeholder:text-[#9CA3AF] focus:outline-none focus:bg-white focus:border-[#007AFF] focus:ring-4 focus:ring-[#007AFF]/10 transition"
            required
          />
        </div>

        <div>
          <label class="block text-[12px] font-medium text-[#6E6E73] mb-1.5">登录口令</label>
          <input
            v-model="password"
            type="password"
            autocomplete="current-password"
            placeholder="请输入登录口令"
            class="w-full h-11 px-3.5 rounded-[12px] bg-[#F9FAFB] border border-[#E5E7EB] text-[14px] text-[#111111] placeholder:text-[#9CA3AF] focus:outline-none focus:bg-white focus:border-[#007AFF] focus:ring-4 focus:ring-[#007AFF]/10 transition"
            required
          />
        </div>

        <label class="flex items-center gap-2 text-[12.5px] text-[#6E6E73] select-none cursor-pointer">
          <input
            v-model="remember"
            type="checkbox"
            class="w-4 h-4 rounded border-[#D1D5DB] text-[#111111] focus:ring-0"
          />
          记住本机登录状态
        </label>

        <div
          v-if="errorMsg"
          class="text-[12.5px] text-[#B42318] bg-[#FEF3F2] border border-[#FECDCA] rounded-[12px] px-3.5 py-2.5"
        >
          {{ errorMsg }}
        </div>

        <button
          type="submit"
          :disabled="submitting"
          class="w-full h-11 rounded-full bg-[#4F46E5] hover:bg-[#4338CA] disabled:opacity-60 text-white text-[14px] font-medium press-detent cursor-pointer flex items-center justify-center gap-2"
        >
          <Loader2 v-if="submitting" class="w-4 h-4 animate-spin" :stroke-width="1.8" />
          <span>{{ submitting ? '正在验证...' : '登录系统' }}</span>
        </button>
      </form>
      <div class="mt-6 pt-4 border-t border-[#F2F2F7] text-center text-[11px] text-[#9CA3AF]">
        © 2026 示例科技有限公司 · 内部专有系统 · 严禁外传
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import { Loader2 } from 'lucide-vue-next';
import { login, notify } from '../api/client';

const emit = defineEmits(['logged-in']);
const username = ref('');
const password = ref('');
const remember = ref(true);
const submitting = ref(false);
const errorMsg = ref('');

async function handleSubmit() {
  if (!username.value || !password.value) return;
  submitting.value = true;
  errorMsg.value = '';
  try {
    await login(username.value, password.value, remember.value);
    notify('登录成功', 'success');
    emit('logged-in');
  } catch (err) {
    errorMsg.value = err.message || '登录失败，请检查账号或口令';
  } finally {
    submitting.value = false;
  }
}
</script>
