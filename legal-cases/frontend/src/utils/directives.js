// 全局表格列宽拖拽、下拉框宽度自适应与文本溢出悬停提示

function applySavedWidths(table, key) {
  let saved = null;
  try {
    const raw = localStorage.getItem(`colw:${key}`);
    if (raw) saved = JSON.parse(raw);
  } catch {
    saved = null;
  }
  const ths = Array.from(table.querySelectorAll('thead th'));
  if (!ths.length) return;
  let colgroup = table.querySelector(':scope > colgroup');
  if (colgroup && colgroup.hasAttribute('data-default-cols')) {
    Array.from(colgroup.children).forEach((col) => {
      if (!col.dataset.defaultW && col.style.width) {
        col.dataset.defaultW = col.style.width;
      }
    });
  }
  if (!Array.isArray(saved) || saved.length !== ths.length) return;
  if (!colgroup) {
    colgroup = document.createElement('colgroup');
    ths.forEach(() => colgroup.appendChild(document.createElement('col')));
    table.insertBefore(colgroup, table.firstChild);
  }
  const cols = Array.from(colgroup.children);
  table.style.tableLayout = 'fixed';
  table.style.width = '100%';
  let sum = 0;
  cols.forEach((col, i) => {
    const isCheckbox = i === 0 && Boolean(ths[0]?.querySelector('input[type="checkbox"]'));
    const w = Math.max(isCheckbox ? 36 : 68, Number(saved[i]) || 90);
    col.style.width = `${w}px`;
    sum += w;
  });
  table.style.minWidth = `${sum}px`;
}

function setupResizeHandles(table, key) {
  const ths = Array.from(table.querySelectorAll('thead th'));
  if (!ths.length) return;

  table.classList.add('col-resizable-table');
  applySavedWidths(table, key);

  ths.forEach((th, idx) => {
    // 跳过首列纯复选框列
    if (idx === 0 && th.querySelector('input[type="checkbox"]')) return;
    if (th.querySelector(':scope > .col-resize-handle')) return;

    if (getComputedStyle(th).position === 'static') {
      th.style.position = 'relative';
    }

    const handle = document.createElement('span');
    handle.className = 'col-resize-handle';
    handle.title = '拖拽调整列宽（双击恢复默认）';
    th.appendChild(handle);

    handle.addEventListener('click', (e) => e.stopPropagation());

    handle.addEventListener('dblclick', (e) => {
      e.preventDefault();
      e.stopPropagation();
      try {
        localStorage.removeItem(`colw:${key}`);
      } catch {
        // ignore
      }
      const cg = table.querySelector(':scope > colgroup');
      if (cg && cg.hasAttribute('data-default-cols')) {
        Array.from(cg.children).forEach((col) => {
          col.style.width = col.dataset.defaultW || '';
        });
        table.style.tableLayout = 'fixed';
        table.style.width = '100%';
        table.style.minWidth = '';
      } else {
        table.style.tableLayout = '';
        table.style.minWidth = '';
        table.style.width = '';
        if (cg) cg.remove();
      }
    });

    handle.addEventListener('mousedown', (e) => {
      e.preventDefault();
      e.stopPropagation();

      const currentThs = Array.from(table.querySelectorAll('thead th'));
      let colgroup = table.querySelector(':scope > colgroup');
      if (!colgroup || colgroup.children.length !== currentThs.length) {
        if (colgroup) colgroup.remove();
        colgroup = document.createElement('colgroup');
        const initialWidths = currentThs.map((cell) => Math.max(40, Math.round(cell.getBoundingClientRect().width)));
        initialWidths.forEach((w) => {
          const col = document.createElement('col');
          col.style.width = `${w}px`;
          colgroup.appendChild(col);
        });
        table.insertBefore(colgroup, table.firstChild);
        table.style.tableLayout = 'fixed';
      } else {
        table.style.tableLayout = 'fixed';
        Array.from(colgroup.children).forEach((col, i) => {
          if (currentThs[i]) {
            if (!col.dataset.defaultW && col.style.width) {
              col.dataset.defaultW = col.style.width;
            }
            const rectW = Math.round(currentThs[i].getBoundingClientRect().width);
            if (!col.style.width || col.style.width.endsWith('%')) {
              const isCheckbox = i === 0 && Boolean(currentThs[0]?.querySelector('input[type="checkbox"]'));
              col.style.width = `${Math.max(isCheckbox ? 36 : 68, rectW)}px`;
            }
          }
        });
      }

      const cols = Array.from(colgroup.children);
      const targetCol = cols[idx];
      if (!targetCol) return;

      const startX = e.clientX;
      const startWidth = parseFloat(targetCol.style.width) || currentThs[idx].getBoundingClientRect().width || 100;
      const prevSelect = document.body.style.userSelect;
      const prevCursor = document.body.style.cursor;
      document.body.style.userSelect = 'none';
      document.body.style.cursor = 'col-resize';
      handle.classList.add('is-resizing');

      const onMove = (ev) => {
        const delta = ev.clientX - startX;
        const nextWidth = Math.max(68, Math.round(startWidth + delta));
        targetCol.style.width = `${nextWidth}px`;
        const totalW = cols.reduce((acc, c) => acc + (parseFloat(c.style.width) || 80), 0);
        table.style.width = '100%';
        table.style.minWidth = `${totalW}px`;
      };

      const onUp = () => {
        document.removeEventListener('mousemove', onMove);
        document.removeEventListener('mouseup', onUp);
        document.body.style.userSelect = prevSelect;
        document.body.style.cursor = prevCursor;
        handle.classList.remove('is-resizing');
        try {
          const widths = cols.map((c) => Math.max(36, Math.round(parseFloat(c.style.width) || 80)));
          localStorage.setItem(`colw:${key}`, JSON.stringify(widths));
        } catch {
          // ignore
        }
      };

      document.addEventListener('mousemove', onMove);
      document.addEventListener('mouseup', onUp);
    });
  });
}

export const colResize = {
  mounted(el, binding) {
    const key = String(binding.value || 'default');
    el.__colResizeKey = key;
    requestAnimationFrame(() => setupResizeHandles(el, key));
    const thead = el.querySelector('thead');
    if (thead && typeof MutationObserver !== 'undefined') {
      const obs = new MutationObserver(() => setupResizeHandles(el, key));
      obs.observe(thead, { childList: true, subtree: true });
      el.__colResizeObs = obs;
    }
  },
  updated(el, binding) {
    const key = String(binding.value || el.__colResizeKey || 'default');
    requestAnimationFrame(() => setupResizeHandles(el, key));
  },
  unmounted(el) {
    if (el.__colResizeObs) {
      el.__colResizeObs.disconnect();
      delete el.__colResizeObs;
    }
  },
};

let measureSpan = null;
function getMeasureSpan() {
  if (!measureSpan && typeof document !== 'undefined') {
    const s = document.createElement('span');
    s.style.cssText = 'position:fixed;left:-9999px;top:-9999px;visibility:hidden;white-space:pre;pointer-events:none;';
    document.body.appendChild(s);
    measureSpan = s;
  }
  return measureSpan;
}

function updateSelectWidth(el) {
  if (!el || el.tagName !== 'SELECT') return;
  el.classList.add('fit-select');
  if (el.classList.contains('w-full') || el.hasAttribute('data-no-fit')) {
    el.style.width = '';
    return;
  }
  const opt = el.options[el.selectedIndex];
  const text = (opt ? opt.text : el.value || '').trim();
  const cs = getComputedStyle(el);
  const span = getMeasureSpan();
  let textW = text.length * 13;
  if (span) {
    span.style.fontFamily = cs.fontFamily;
    span.style.fontSize = cs.fontSize;
    span.style.fontWeight = cs.fontWeight;
    span.style.letterSpacing = cs.letterSpacing;
    span.style.fontVariantNumeric = cs.fontVariantNumeric;
    span.textContent = text;
    const w = span.getBoundingClientRect().width;
    if (w > 0) textW = w;
  }
  const target = Math.min(340, Math.max(64, Math.ceil(textW) + 46));
  el.style.width = `${target}px`;
}

let autoFitInstalled = false;
export function installAutoFitSelects() {
  if (autoFitInstalled || typeof document === 'undefined') return;
  autoFitInstalled = true;

  let raf = 0;
  const syncAll = () => {
    raf = 0;
    document.querySelectorAll('select').forEach((sel) => updateSelectWidth(sel));
  };
  const scheduleSync = () => {
    if (!raf) raf = requestAnimationFrame(syncAll);
  };

  document.addEventListener(
    'change',
    (e) => {
      if (e.target && e.target.tagName === 'SELECT') updateSelectWidth(e.target);
    },
    true
  );

  const startObserver = () => {
    scheduleSync();
    if (typeof MutationObserver !== 'undefined' && document.body) {
      const obs = new MutationObserver(() => scheduleSync());
      obs.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', startObserver, { once: true });
  } else {
    startObserver();
  }
}

export const fitSelect = {
  mounted(el) {
    const handler = () => updateSelectWidth(el);
    el.__fitSelectHandler = handler;
    el.addEventListener('change', handler);
    requestAnimationFrame(handler);
    if (typeof MutationObserver !== 'undefined') {
      const obs = new MutationObserver(() => requestAnimationFrame(handler));
      obs.observe(el, { childList: true, subtree: true, characterData: true });
      el.__fitSelectObs = obs;
    }
  },
  updated(el) {
    requestAnimationFrame(() => updateSelectWidth(el));
  },
  unmounted(el) {
    if (el.__fitSelectHandler) {
      el.removeEventListener('change', el.__fitSelectHandler);
      delete el.__fitSelectHandler;
    }
    if (el.__fitSelectObs) {
      el.__fitSelectObs.disconnect();
      delete el.__fitSelectObs;
    }
  },
};

let tooltipInstalled = false;
// 原生轻量浮动定位引擎（借鉴 floating-ui 的 offset + flip + shift 视口防遮挡算法，零外部依赖）
export function installOverflowTooltip() {
  if (tooltipInstalled || typeof document === 'undefined') return;
  tooltipInstalled = true;

  let tipEl = null;
  let showTimer = null;
  let activeTarget = null;
  const GAP = 8;
  const PAD = 8;

  const ensureTipEl = () => {
    if (!tipEl) {
      tipEl = document.createElement('div');
      tipEl.className = 'floating-smart-tooltip';
      tipEl.setAttribute('role', 'tooltip');
      tipEl.style.display = 'none';
      document.body.appendChild(tipEl);
    }
    return tipEl;
  };

  const hideTip = () => {
    clearTimeout(showTimer);
    showTimer = null;
    activeTarget = null;
    if (tipEl) {
      tipEl.style.display = 'none';
      tipEl.removeAttribute('data-placement');
    }
  };

  const positionTip = (target, text) => {
    const el = ensureTipEl();
    el.textContent = text;
    el.style.visibility = 'hidden';
    el.style.display = 'block';
    el.style.left = '0px';
    el.style.top = '0px';

    const refRect = target.getBoundingClientRect();
    const tipRect = el.getBoundingClientRect();
    const vw = window.innerWidth || document.documentElement.clientWidth;
    const vh = window.innerHeight || document.documentElement.clientHeight;

    // 1. flip：默认上方，顶部空间不足时自动翻转至下方
    let placement = 'top';
    let top = refRect.top - tipRect.height - GAP;
    if (top < PAD && vh - refRect.bottom >= tipRect.height + GAP + PAD) {
      placement = 'bottom';
      top = refRect.bottom + GAP;
    } else if (top < PAD) {
      top = Math.min(Math.max(PAD, vh - tipRect.height - PAD), Math.max(PAD, refRect.bottom + GAP));
      placement = top >= refRect.bottom ? 'bottom' : 'top';
    }

    // 2. shift：水平居中并对左右视口边缘做严格钳制
    let left = refRect.left + (refRect.width - tipRect.width) / 2;
    const maxLeft = Math.max(PAD, vw - tipRect.width - PAD);
    left = Math.min(Math.max(PAD, left), maxLeft);

    el.setAttribute('data-placement', placement);
    el.style.left = `${Math.round(left)}px`;
    el.style.top = `${Math.round(top)}px`;
    el.style.visibility = 'visible';
  };

  const resolveTipText = (target) => {
    const custom = target.getAttribute('data-smart-tip');
    if (custom) return custom.trim();
    if (target.scrollWidth > target.clientWidth + 1) {
      const text = (target.textContent || '').trim();
      if (text && text.length <= 500) return text;
    }
    return '';
  };

  document.addEventListener(
    'mouseover',
    (e) => {
      const target = e.target?.closest?.('[data-smart-tip], td, th, button, span, div, p, a');
      if (!target) {
        hideTip();
        return;
      }
      if (target === activeTarget) return;
      if (target.getAttribute('title')) {
        hideTip();
        return;
      }
      const text = resolveTipText(target);
      if (!text) {
        hideTip();
        return;
      }
      clearTimeout(showTimer);
      activeTarget = target;
      showTimer = setTimeout(() => {
        if (activeTarget === target && document.contains(target)) {
          positionTip(target, text);
        }
      }, 160);
    },
    true
  );

  document.addEventListener('mouseout', (e) => {
    if (!activeTarget) return;
    const rel = e.relatedTarget;
    if (rel && activeTarget.contains(rel)) return;
    hideTip();
  }, true);

  document.addEventListener('mousedown', hideTip, true);
  window.addEventListener('scroll', hideTip, true);
  window.addEventListener('resize', hideTip, { passive: true });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') hideTip();
  }, true);
}
