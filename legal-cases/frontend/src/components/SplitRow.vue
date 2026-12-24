<template>
  <div ref="containerEl" class="flex flex-col xl:flex-row xl:items-stretch gap-4 xl:gap-0">
    <div class="w-full min-w-0 xl:shrink-0" :style="isXl ? { width: `${leftPct}%` } : {}">
      <slot name="left" />
    </div>

    <div
      class="hidden xl:flex w-4 shrink-0 cursor-col-resize items-center justify-center group select-none"
      title="左右拖动调整宽度（双击恢复默认）"
      @mousedown.prevent="startDrag"
      @dblclick.prevent="resetPct"
    >
      <span
        class="w-1 h-9 rounded-full transition-colors"
        :class="dragging ? 'bg-[#2563EB] w-1.5' : 'bg-zinc-300/90 group-hover:bg-[#2563EB]'"
      ></span>
    </div>

    <div class="w-full flex-1 min-w-0">
      <slot name="right" />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue';

const props = defineProps({
  storageKey: { type: String, required: true },
  defaultLeft: { type: Number, default: 62 },
  minLeft: { type: Number, default: 28 },
  maxLeft: { type: Number, default: 74 },
});

const containerEl = ref(null);
const dragging = ref(false);
const isXl = ref(typeof window !== 'undefined' ? window.innerWidth >= 1280 : true);

function loadSaved() {
  try {
    const raw = localStorage.getItem(`split:${props.storageKey}`);
    const v = Number(raw);
    if (v >= props.minLeft && v <= props.maxLeft) return v;
  } catch {
    // ignore
  }
  return props.defaultLeft;
}

const leftPct = ref(loadSaved());
let resizeRaf = 0;

function notifyChartsResize() {
  if (resizeRaf) return;
  resizeRaf = requestAnimationFrame(() => {
    resizeRaf = 0;
    window.dispatchEvent(new Event('resize'));
  });
}

function onWinResize() {
  isXl.value = window.innerWidth >= 1280;
}

function resetPct() {
  leftPct.value = props.defaultLeft;
  try {
    localStorage.removeItem(`split:${props.storageKey}`);
  } catch {
    // ignore
  }
  notifyChartsResize();
}

function startDrag(e) {
  if (!containerEl.value) return;
  const rect = containerEl.value.getBoundingClientRect();
  if (rect.width <= 0) return;

  dragging.value = true;
  const prevCursor = document.body.style.cursor;
  const prevSelect = document.body.style.userSelect;
  document.body.style.cursor = 'col-resize';
  document.body.style.userSelect = 'none';

  const onMove = (ev) => {
    const rawPct = ((ev.clientX - rect.left) / rect.width) * 100;
    leftPct.value = Math.min(props.maxLeft, Math.max(props.minLeft, Number(rawPct.toFixed(2))));
    notifyChartsResize();
  };

  const onUp = () => {
    dragging.value = false;
    document.body.style.cursor = prevCursor;
    document.body.style.userSelect = prevSelect;
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    try {
      localStorage.setItem(`split:${props.storageKey}`, String(leftPct.value));
    } catch {
      // ignore
    }
    notifyChartsResize();
  };

  document.addEventListener('mousemove', onMove);
  document.addEventListener('mouseup', onUp);
}

onMounted(() => window.addEventListener('resize', onWinResize));
onBeforeUnmount(() => {
  window.removeEventListener('resize', onWinResize);
  if (resizeRaf) cancelAnimationFrame(resizeRaf);
});
</script>
