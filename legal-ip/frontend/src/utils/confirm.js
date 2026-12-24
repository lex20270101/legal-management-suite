import { reactive } from 'vue';

export const confirmState = reactive({
  open: false,
  title: '',
  message: '',
  confirmText: '确认',
  cancelText: '取消',
  danger: false,
  requireWord: '',
  inputWord: '',
  _resolve: null,
});

export function askConfirm(options = {}) {
  return new Promise((resolve) => {
    if (confirmState.open && confirmState._resolve) {
      confirmState._resolve(false);
    }
    confirmState.title = options.title || '请确认操作';
    confirmState.message = options.message || '';
    confirmState.confirmText = options.confirmText || '确认';
    confirmState.cancelText = options.cancelText || '取消';
    confirmState.danger = Boolean(options.danger);
    confirmState.requireWord = options.requireWord || '';
    confirmState.inputWord = '';
    confirmState._resolve = resolve;
    confirmState.open = true;
  });
}

export function resolveConfirm(result) {
  const fn = confirmState._resolve;
  confirmState.open = false;
  confirmState._resolve = null;
  confirmState.inputWord = '';
  if (fn) fn(Boolean(result));
}
