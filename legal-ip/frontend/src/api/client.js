import { reactive, ref } from 'vue';

export const authState = reactive({
  loading: true,
  authenticated: false,
  user: null,
  meta: null,
});

export const toastList = reactive([]);
export const cacheEpoch = ref(0);
const _statsCache = new Map();
const _getCache = new Map();
const _inflight = new Map();

export async function cachedStatsFetch(key, fetcher, onRefresh) {
  const hit = _statsCache.get(key);
  if (hit) {
    Promise.resolve()
      .then(fetcher)
      .then((fresh) => {
        if (fresh) {
          _statsCache.set(key, fresh);
          if (onRefresh) onRefresh(fresh);
        }
      })
      .catch(() => {});
    return hit;
  }
  const fresh = await fetcher();
  if (fresh) _statsCache.set(key, fresh);
  return fresh;
}

export function clearStatsCache() {
  _statsCache.clear();
  _getCache.clear();
  cacheEpoch.value += 1;
}

export const clearAllCache = clearStatsCache;

function cloneVal(val) {
  if (val == null || typeof val !== 'object') return val;
  try {
    return structuredClone(val);
  } catch {
    return val;
  }
}

let _toastSeq = 1;

export function notify(message, type = 'success', duration = 2600) {
  const id = _toastSeq++;
  toastList.push({ id, message, type });
  if (duration > 0) {
    setTimeout(() => {
      const idx = toastList.findIndex((t) => t.id === id);
      if (idx !== -1) toastList.splice(idx, 1);
    }, duration);
  }
}

export async function apiFetch(path, options = {}) {
  const { method = 'GET', body, params, noCache = false, cacheTtl = 20000 } = options;
  let url = path;
  if (params) {
    const usp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') usp.set(k, String(v));
    });
    const qs = usp.toString();
    if (qs) url += (url.includes('?') ? '&' : '?') + qs;
  }

  const upper = String(method || 'GET').toUpperCase();
  const skipPrefix = ['/api/me', '/api/health', '/api/diagnostics', '/api/backups', '/api/auth'];
  const cacheable = upper === 'GET' && !noCache && !skipPrefix.some((p) => url.startsWith(p));

  if (cacheable) {
    const hit = _getCache.get(url);
    if (hit && Date.now() - hit.ts < cacheTtl) {
      return cloneVal(hit.data);
    }
    if (_inflight.has(url)) {
      return cloneVal(await _inflight.get(url));
    }
  }

  const headers = { Accept: 'application/json' };
  const init = {
    method: upper,
    credentials: 'include',
    headers,
  };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }

  const runFetch = async () => {
    const res = await fetch(url, init);
    if (res.status === 401) {
      authState.authenticated = false;
      authState.user = null;
      const err = new Error('未登录或登录已过期');
      err.status = 401;
      throw err;
    }
    const data = await res.text().then((text) => {
      try {
        return text ? JSON.parse(text) : null;
      } catch {
        return { raw: text };
      }
    });
    if (!res.ok) {
      const msg = (data && (data.error || data.detail || data.message)) || `请求失败 (${res.status})`;
      const err = new Error(msg);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    if (cacheable) {
      _getCache.set(url, { ts: Date.now(), data });
    } else if (upper !== 'GET' && !['/api/login', '/api/logout'].includes(path)) {
      clearStatsCache();
    }
    return data;
  };

  if (cacheable) {
    const p = runFetch().finally(() => _inflight.delete(url));
    _inflight.set(url, p);
    return cloneVal(await p);
  }
  return runFetch();
}

export async function apiUpload(path, formData) {
  const res = await fetch(path, {
    method: 'POST',
    credentials: 'include',
    body: formData,
  });
  if (res.status === 401) {
    authState.authenticated = false;
    authState.user = null;
    const err = new Error('未登录或登录已过期');
    err.status = 401;
    throw err;
  }
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    const msg = (data && (data.error || data.detail || data.message)) || `上传失败 (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  clearStatsCache();
  return data;
}

export function canEdit() {
  return ['admin', 'editor'].includes(authState.user?.role);
}

export function isAdmin() {
  return authState.user?.role === 'admin';
}

export function prefetchCoreData() {
  if (!authState.authenticated) return;
  setTimeout(() => {
    Promise.allSettled([
      apiFetch('/api/stats'),
      apiFetch('/api/analytics-bundle'),
      apiFetch('/api/assets', { params: { page: 1, size: 25 } }),
      apiFetch('/api/deadlines', { params: { days: 180 } }),
      apiFetch('/api/dict'),
    ]);
  }, 60);
}

export async function bootstrapSession() {
  authState.loading = true;
  try {
    const me = await apiFetch('/api/me');
    if (me && me.authenticated && me.user) {
      authState.authenticated = true;
      authState.user = me.user;
      authState.meta = await apiFetch('/api/meta');
      prefetchCoreData();
    } else {
      authState.authenticated = false;
      authState.user = null;
    }
  } catch {
    authState.authenticated = false;
    authState.user = null;
  } finally {
    authState.loading = false;
  }
}

export async function login(username, password, remember = true) {
  const res = await apiFetch('/api/login', {
    method: 'POST',
    body: { username, password, remember },
  });
  authState.authenticated = true;
  authState.user = res.user;
  authState.meta = await apiFetch('/api/meta');
  prefetchCoreData();
  return res;
}

export async function logout() {
  try {
    await apiFetch('/api/logout', { method: 'POST' });
  } catch {
    // ignore
  }
  authState.authenticated = false;
  authState.user = null;
  authState.meta = null;
}

export function triggerExportXlsx(params = {}) {
  const usp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') usp.set(k, String(v));
  });
  const qs = usp.toString();
  const url = '/api/export/xlsx' + (qs ? `?${qs}` : '');
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
  notify('已触发 Excel 台账导出', 'success');
}

export function formatDate(val, fallback = '—') {
  if (!val) return fallback;
  return String(val).slice(0, 10);
}

export function statusPillClass(status) {
  const s = String(status || '');
  if (/已注册|有效|生效|授权|已备案/.test(s)) {
    return 'bg-[#ECFDF3] text-[#067647] border-[#ABEFC6]';
  }
  if (/申请|审|公告|待|续展中/.test(s)) {
    return 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]';
  }
  if (/驳回|异议|撤三|无效|逾期|风险/.test(s)) {
    return 'bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]';
  }
  if (/即将|预警/.test(s)) {
    return 'bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]';
  }
  return 'bg-[#F3F4F6] text-[#4B5563] border-[#E5E7EB]';
}

export const ASSET_TYPE_LABELS = {
  trademark: '商标',
  patent: '专利',
  copyright: '著作权',
  domain: '域名',
  software: '软著',
  other: '其他',
};

export function assetTypeLabel(type) {
  const metaTypes = authState.meta?.asset_types;
  if (metaTypes && metaTypes[type]) return metaTypes[type];
  return ASSET_TYPE_LABELS[type] || type || '未分类';
}

export const DEADLINE_KIND_LABELS = {
  renewal: '商标续展',
  grace: '续展宽展',
  nonuse: '撤三满三年',
  annual_fee: '专利年费',
  procedure: '程序期限',
  license: '许可到期',
  customs: '海关备案到期',
  task: '待办到期',
  domain: '域名到期',
  expire: '权利到期',
};

export function deadlineKindLabel(kind) {
  if (!kind) return '官期提醒';
  return DEADLINE_KIND_LABELS[kind] || kind;
}
