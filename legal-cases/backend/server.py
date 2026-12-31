#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Proprietary Software (C) 2026 示例科技有限公司. All Rights Reserved.
"""
诉讼案件管理系统 V2 —— FastAPI 主服务端 (server.py)
默认监听端口：8001（环境变量 CASE_PORT 可配置），挂载 web/ 静态目录。
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import sys
sys.dont_write_bytecode = True
import threading
import time
import urllib.parse
from typing import Tuple, Any, Dict, List, Optional, Sequence

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import database as dbm
import archive_extractor as _archive_ext
from database import (
    APP_STARTED_AT,
    APP_VERSION,
    BACKUP_AT,
    BACKUP_DIR,
    BACKUP_EVERY_HOURS,
    BACKUP_KEEP,
    BACKUP_NAME_RE,
    CASE_COLS,
    DATA_DIR,
    DB_PATH,
    DICT_DEFAULTS,
    DICT_DOMAINS,
    EDITABLE,
    HOST,
    INSTANCE_HOST,
    INSTANCE_PID,
    JOURNAL,
    LOCK_TTL,
    LOG_PATH,
    MIGRATIONS,
    OPEN_STATUS,
    PORT,
    ROLE_LABEL,
    SESSION_HOURS,
    WEB_DIR,
    audit_append,
    backup_scheduler,
    build_info,
    case_flags,
    clean_field,
    clean_username,
    court_level_of,
    db_session,
    derive_ratio,
    gen_password,
    gen_username,
    get_lan_ips,
    get_lan_urls,
    hash_password,
    heartbeat_loop,
    init_db,
    is_amount_anomaly,
    is_stub,
    lan_ip,
    ledger_apply,
    ledger_preview,
    list_backups,
    log,
    meta_get,
    norm_name,
    now_iso,
    our_party,
    read_instance_lock,
    region_of,
    release_instance_lock,
    restore_backup,
    schema_version,
    snapshot,
    valid_username,
    verify_chain,
    verify_password,
    year_of,
)

# ---------------------------------------------------------------- 登录节流 (5次/10分钟)
LOGIN_MAX_FAIL = int(os.environ.get('CASE_LOGIN_MAX_FAIL', '5'))
LOGIN_LOCK_MIN = int(os.environ.get('CASE_LOGIN_LOCK_MIN', '10'))
_login_state: Dict[str, Dict[str, float]] = {}
_login_lock = threading.Lock()


def login_blocked(key: str) -> int:
    """不限制登录重试等待时间，始终返回 0。"""
    return 0


def login_fail(key: str) -> int:
    return 0


def login_ok(key: str) -> None:
    with _login_lock:
        _login_state.pop(key, None)


# ---------------------------------------------------------------- 自定义异常与生命周期
class APIError(Exception):
    def __init__(self, status_code: int, message: str, extra: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.extra = extra or {}


_stop_event = threading.Event()
_bg_started = False
_bg_lock = threading.Lock()


def ensure_initialized(start_daemons: bool = True) -> None:
    global _bg_started
    init_db()
    if start_daemons:
        threading.Thread(target=_prewarm_static_ram, daemon=True, name='web-prewarm').start()
        with _bg_lock:
            if not _bg_started:
                _stop_event.clear()
                threading.Thread(target=backup_scheduler, args=(_stop_event,), daemon=True, name='case-backup').start()
                threading.Thread(target=ledger_sync_scheduler, args=(_stop_event,), daemon=True, name='ledger-sync').start()
                threading.Thread(target=heartbeat_loop, args=(_stop_event,), daemon=True, name='case-heartbeat').start()
                _bg_started = True


def _warmup_v35_caches() -> None:
    try:
        _load_web_ram_cache()
    except Exception:
        pass
    time.sleep(2.5)
    try:
        _get_oa_static_bytes()
    except Exception:
        pass


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_initialized(start_daemons=True)
    threading.Thread(target=_warmup_v35_caches, daemon=True, name='v35-warmup').start()
    yield
    _stop_event.set()
    release_instance_lock()


app = FastAPI(
    title='诉讼案件管理系统',
    version=APP_VERSION,
    docs_url='/api/docs',
    redoc_url=None,
    openapi_url='/api/openapi.json',
    lifespan=lifespan,
)


@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    payload: Dict[str, Any] = {
        'error': exc.message,
        'detail': exc.message,
        'message': exc.message,
    }
    payload.update(exc.extra)
    return JSONResponse(status_code=exc.status_code, content=payload)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    msg = str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={'error': msg, 'detail': msg, 'message': msg},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    msg = '请求参数格式不合法'
    return JSONResponse(
        status_code=422,
        content={'error': msg, 'detail': exc.errors(), 'message': msg},
    )



# ---------------------------------------------------------------- 内网访问硬隔离、静态资源内存直出与高频接口缓存
import gzip as _gzip
import ipaddress as _ipaddress
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=800)

REMEMBER_SESSION_HOURS = int(os.environ.get('CASE_REMEMBER_HOURS', str(24 * 90)))  # 默认 90 天免重登
SHORT_SESSION_HOURS = 12
_INTERNAL_HOST_RE = re.compile(r'^[A-Za-z0-9_-]{1,63}(?:\.(?:local|lan|internal|intranet|corp|home))?$', re.IGNORECASE)


def _is_intranet_ip(ip_raw: Optional[str]) -> bool:
    """严格判定是否为本机回环或内网私有地址，拒绝一切公网 IP（含 CGNAT 100.64/10 公网穿透地址）。"""
    if not ip_raw:
        return False
    s = str(ip_raw).strip()
    if s == 'testclient' and os.environ.get('CASE_ALLOW_TESTCLIENT') == '1':
        return True
    if '%' in s:
        s = s.split('%', 1)[0]
    if s.startswith('[') and s.endswith(']'):
        s = s[1:-1]
    try:
        addr = _ipaddress.ip_address(s)
    except ValueError:
        return False
    if isinstance(addr, _ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if isinstance(addr, _ipaddress.IPv4Address):
        return (
            addr in _ipaddress.IPv4Network('127.0.0.0/8')
            or addr in _ipaddress.IPv4Network('10.0.0.0/8')
            or addr in _ipaddress.IPv4Network('172.16.0.0/12')
            or addr in _ipaddress.IPv4Network('192.168.0.0/16')
            or addr in _ipaddress.IPv4Network('169.254.0.0/16')
        )
    return bool(addr.is_loopback or addr.is_link_local or addr in _ipaddress.IPv6Network('fc00::/7'))


def _extract_host_only(host_hdr: str) -> str:
    h = (host_hdr or '').strip()
    if not h:
        return ''
    if h.startswith('['):
        end = h.find(']')
        return h[1:end] if end != -1 else h
    return h.split(':', 1)[0].strip()


def _is_intranet_host_header(host_hdr: str) -> bool:
    h = _extract_host_only(host_hdr)
    if not h:
        return True
    hl = h.lower()
    if hl == 'localhost' or (hl == 'testserver' and os.environ.get('CASE_ALLOW_TESTCLIENT') == '1'):
        return True
    if _is_intranet_ip(hl):
        return True
    if INSTANCE_HOST and hl == INSTANCE_HOST.lower():
        return True
    return bool(_INTERNAL_HOST_RE.fullmatch(hl))


def _check_intranet_request_allowed(request: Request) -> Optional[str]:
    """返回 None 表示允许内网访问；返回字符串表示拦截原因。"""
    peer = request.client.host if request.client else ''
    if not _is_intranet_ip(peer):
        return '访问已拦截：本系统严格限制仅限公司内网访问，禁止任何外网 IP 连接'

    hdrs = request.headers
    if hdrs.get('cf-ray') or hdrs.get('cf-connecting-ip') or hdrs.get('true-client-ip'):
        return '访问已拦截：检测到公网云代理/内网穿透特征，本系统严禁外网访问'

    for hname in ('x-forwarded-for', 'x-real-ip', 'x-client-ip'):
        raw_v = hdrs.get(hname)
        if raw_v:
            for part in raw_v.split(','):
                cand = part.strip()
                if cand and not _is_intranet_ip(cand):
                    return '访问已拦截：检测到非内网转发来源，本系统严禁外网或公网代理访问'

    fwd = hdrs.get('forwarded')
    if fwd:
        for m in re.finditer(r'for=([^;,\s]+)', fwd, flags=re.IGNORECASE):
            cand = m.group(1).strip().strip('"')
            if cand.startswith('['):
                cand = cand[1:cand.find(']')] if ']' in cand else cand
            elif cand.count(':') == 1 and '.' in cand:
                cand = cand.split(':', 1)[0]
            if cand and not _is_intranet_ip(cand):
                return '访问已拦截：检测到外网 Forwarded 代理链路，本系统严禁外网访问'

    xfh = hdrs.get('x-forwarded-host')
    if xfh and not _is_intranet_host_header(xfh.split(',')[0].strip()):
        return '访问已拦截：禁止通过外部反向代理域名访问本系统'

    if not _is_intranet_host_header(hdrs.get('host', '')):
        return '访问已拦截：禁止通过公网域名或非内网地址访问本系统'

    return None


# 静态文件全内存高速缓存（消除每次从 SMB 共享盘 SMB 网络盘读取静态 JS/CSS 的百毫秒延迟）
_STATIC_RAM_CACHE: Dict[str, Tuple[float, bytes, bytes, str]] = {}
_STATIC_CACHE_LOCK = threading.Lock()
_STATIC_EXT_MIMES = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.mjs': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.json': 'application/json; charset=utf-8',
}


def _load_static_from_ram(url_path: str) -> Optional[Tuple[bytes, bytes, str]]:
    rel = 'index.html' if url_path in ('', '/') else url_path.lstrip('/')
    if '..' in rel or rel.startswith(('api/', 'data/')):
        return None
    ext = os.path.splitext(rel)[1].lower()
    mime = _STATIC_EXT_MIMES.get(ext)
    if not mime:
        return None
    now_t = time.monotonic()
    with _STATIC_CACHE_LOCK:
        hit = _STATIC_RAM_CACHE.get(rel)
        if hit and (now_t - hit[0] < 60.0):
            return hit[1], hit[2], hit[3]
    fp = os.path.join(WEB_DIR, rel.replace('/', os.sep))
    if not os.path.isfile(fp):
        return None
    try:
        with open(fp, 'rb') as f:
            raw = f.read()
    except OSError:
        return None
    gz = _gzip.compress(raw, compresslevel=5) if len(raw) >= 600 else b''
    with _STATIC_CACHE_LOCK:
        _STATIC_RAM_CACHE[rel] = (now_t, raw, gz, mime)
    return raw, gz, mime


def _prewarm_static_ram() -> None:
    try:
        for dirpath, _, filenames in os.walk(WEB_DIR):
            for fn in filenames:
                if os.path.splitext(fn)[1].lower() in _STATIC_EXT_MIMES:
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, WEB_DIR).replace(os.sep, '/')
                    _load_static_from_ram('/' + rel)
    except Exception:  # noqa: BLE001
        pass


# 会话鉴权与高频聚合接口内存缓存（随 _DATA_EPOCH 写操作微秒级自动失效）
_SESSION_MEM: Dict[str, Tuple[float, Dict[str, Any], str]] = {}
_API_READ_MEM: Dict[Tuple[Any, ...], Any] = {}
_MEM_LOCK = threading.Lock()


def invalidate_auth_cache() -> None:
    with _MEM_LOCK:
        _SESSION_MEM.clear()


def cached_api_compute(cache_key: Tuple[Any, ...], builder_fn):
    full_key = (dbm.get_data_epoch(), dt.date.today().isoformat()) + cache_key
    with _MEM_LOCK:
        if full_key in _API_READ_MEM:
            return _API_READ_MEM[full_key]
    val = builder_fn()
    with _MEM_LOCK:
        if len(_API_READ_MEM) > 96:
            _API_READ_MEM.clear()
        _API_READ_MEM[full_key] = val
    return val


@app.middleware('http')
async def security_and_cache_headers(request: Request, call_next):
    block_reason = _check_intranet_request_allowed(request)
    if block_reason:
        return JSONResponse(
            status_code=403,
            content={'error': block_reason, 'detail': block_reason, 'message': block_reason, 'intranet_only': True},
        )

    path = request.url.path
    # 静态资源内存零延迟直出（带预压缩 GZip 与版本化缓存）
    if request.method in ('GET', 'HEAD') and not path.startswith('/api/'):
        static_hit = _load_static_from_ram(path)
        if static_hit is not None:
            raw_bytes, gz_bytes, mime = static_hit
            accept_enc = request.headers.get('accept-encoding', '')
            use_gz = bool(gz_bytes and 'gzip' in accept_enc)
            body_bytes = b'' if request.method == 'HEAD' else (gz_bytes if use_gz else raw_bytes)
            hdrs = {
                'X-Content-Type-Options': 'nosniff',
                'X-Frame-Options': 'DENY',
                'Referrer-Policy': 'same-origin',
                'Cross-Origin-Resource-Policy': 'same-origin',
                'Content-Security-Policy': (
                    "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
                ),
            }
            if use_gz:
                hdrs['Content-Encoding'] = 'gzip'
                hdrs['Vary'] = 'Accept-Encoding'
            if path in ('/', '/index.html') or path.endswith('.html'):
                hdrs['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
                hdrs['Pragma'] = 'no-cache'
            elif request.url.query or '/vendor/' in path:
                hdrs['Cache-Control'] = 'private, max-age=604800, immutable'
            else:
                hdrs['Cache-Control'] = 'private, max-age=300'
            return Response(content=body_bytes, media_type=mime, headers=hdrs)

    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    response.headers.setdefault('Cross-Origin-Resource-Policy', 'same-origin')
    response.headers.setdefault(
        'Content-Security-Policy',
        "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    )
    return response


# ---------------------------------------------------------------- 请求辅助与会话鉴权
def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else '127.0.0.1'
    xff = request.headers.get('x-forwarded-for')
    if xff:
        cand = xff.split(',')[0].strip()
        if _is_intranet_ip(cand):
            return cand
    return peer


async def read_body(request: Request) -> Dict[str, Any]:
    try:
        raw = await request.body()
        if not raw:
            return {}
        data = json.loads(raw.decode('utf-8'))
        return data if isinstance(data, dict) else {}
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise APIError(400, '请求 JSON 格式错误') from exc


AUG2026_CUTOFF = '2026-08-01'
AUG2026_CLOSED_SQL = (
    "c.status IN ('已结案','已结束') AND ("
    "(c.closed_date IS NOT NULL AND c.closed_date != '' AND c.closed_date >= '2026-08-01') "
    "OR ((c.closed_date IS NULL OR c.closed_date = '') AND c.received_date IS NOT NULL AND c.received_date >= '2026-08-01') "
    "OR (c.received_date IS NOT NULL AND c.received_date >= '2026-08-01'))"
)


def is_owner_assigner(u: Optional[Dict[str, Any]]) -> bool:
    """判定是否具备指定或改派他人承担案件及审批移交的权限（管理员权限）。"""
    if not u:
        return False
    return (u.get('role') or '').strip() == 'admin'


def get_owner_policy(conn: sqlite3.Connection) -> Dict[str, Any]:
    """计算系统启动后 30 日历史承办人认领窗口及待审批移交数量。"""
    today = dt.date.today()
    start_str = (meta_get(conn, 'owner_claim_start_date', '') or '').strip()
    if not start_str:
        start_str = today.isoformat()
    try:
        start_dt = dt.date.fromisoformat(start_str[:10])
    except ValueError:
        start_dt = today
        start_str = today.isoformat()
    try:
        claim_days = max(1, min(365, int(meta_get(conn, 'owner_claim_days', '30') or 30)))
    except (TypeError, ValueError):
        claim_days = 30
    deadline_dt = start_dt + dt.timedelta(days=claim_days)
    days_left = (deadline_dt - today).days
    in_window = today <= deadline_dt
    unowned_total = conn.execute(
        "SELECT COUNT(*) c FROM cases WHERE owner IS NULL OR TRIM(owner)=''"
    ).fetchone()['c']
    unowned_active = conn.execute(
        "SELECT COUNT(*) c FROM cases WHERE status='进行中' AND (owner IS NULL OR TRIM(owner)='')"
    ).fetchone()['c']
    try:
        pending_transfers = conn.execute(
            "SELECT COUNT(*) c FROM case_owner_transfers WHERE status='pending'"
        ).fetchone()['c']
    except sqlite3.OperationalError:
        pending_transfers = 0
    return {
        'start_date': start_dt.isoformat(),
        'claim_days': claim_days,
        'deadline_date': deadline_dt.isoformat(),
        'days_left': max(0, days_left),
        'in_claim_window': in_window,
        'unowned_total': int(unowned_total or 0),
        'unowned_active': int(unowned_active or 0),
        'pending_transfer_count': int(pending_transfers or 0),
    }


def _check_member_owner_change(
    conn: sqlite3.Connection,
    u: Dict[str, Any],
    cur_owner: str,
    new_owner: str,
    case_id: int,
) -> None:
    """校验普通成员修改承办人的合法性：
    1) 30 日认领期内：允许将无承办人历史案件认领为本人；
    2) 超 30 日后：无承办人历史案件无需再确认，普通成员不可补录；
    3) 已有承办人：不可直接改派或清空，必须走管理员审批移交流程。
    """
    if new_owner == cur_owner:
        return
    if is_owner_assigner(u):
        return
    me = (u.get('display_name') or '').strip()
    policy = get_owner_policy(conn)
    if not cur_owner:
        if not policy['in_claim_window']:
            raise APIError(
                403,
                f"已超过系统启动 {policy['claim_days']} 日认领期（截止 {policy['deadline_date']}），"
                f"历史未认领案件无需再确认承办人；如有特殊需要请联系管理员指定",
            )
        if new_owner != me:
            raise APIError(403, '认领期内成员仅可认领案件为本人承办；指定他人承办请联系管理员')
        return
    raise APIError(
        403,
        f"案件 #{case_id} 当前承办人为「{cur_owner}」，移交他人承办须点击「申请移交承办」提交管理员审批",
    )


def case_owner_tier(r: Any) -> str:
    """区分案件承办人管理层级：active | aug2026_closed | historical_closed"""
    st = (r['status'] or '').strip() if r else ''
    if st not in ('已结案', '已结束'):
        return 'active'
    cd = (r['closed_date'] or '').strip()
    rd = (r['received_date'] or '').strip()
    if (cd and cd >= AUG2026_CUTOFF) or (not cd and rd and rd >= AUG2026_CUTOFF) or (rd and rd >= AUG2026_CUTOFF):
        return 'aug2026_closed'
    return 'historical_closed'


def user_payload(u: Dict[str, Any]) -> Dict[str, Any]:
    role = u['role']
    return {
        'id': u['id'],
        'username': u['username'],
        'display_name': u['display_name'],
        'role': role,
        'role_label': ROLE_LABEL.get(role, role),
        'can_edit': role in ('admin', 'editor'),
        'can_admin': role == 'admin',
        'can_assign_owner': is_owner_assigner(u),
        'must_change_pwd': int(u.get('must_change_pwd') or 0) == 1,
    }


def get_current_user_optional(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get('case_v2_sid') or request.cookies.get('sid')
    if not token:
        return None
    th = hashlib.sha256(token.encode('utf-8')).hexdigest()
    now_t = time.monotonic()
    cur_iso = now_iso()
    with _MEM_LOCK:
        hit = _SESSION_MEM.get(th)
        if hit and (now_t - hit[0] < 45.0) and hit[2] > cur_iso:
            return dict(hit[1])
    with db_session() as conn:
        r = conn.execute(
            'SELECT u.*, s.expires_at AS _sess_exp FROM sessions s JOIN users u ON u.id=s.user_id '
            'WHERE s.token_hash=? AND s.expires_at > ? AND u.active=1',
            (th, cur_iso),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        sess_exp = d.pop('_sess_exp', '')
        with _MEM_LOCK:
            _SESSION_MEM[th] = (now_t, dict(d), sess_exp)
        return d


def require_user(request: Request, roles: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    u = get_current_user_optional(request)
    if not u:
        raise APIError(401, '登录状态已失效，请重新登录')
    if roles and u['role'] not in roles:
        raise APIError(403, '当前账号无此操作权限')
    return u


# ---------------------------------------------------------------- 案件查询与校验公共函数
LIST_COLS = (
    'c.id,c.legacy_no,c.case_no,c.case_type,c.cause,c.stage,c.status,c.role,'
    'c.plaintiff,c.defendant,c.authority,c.claim,c.result,c.claim_amount,c.award_amount,c.award_ratio,'
    'c.handler,c.dept,c.owner,c.priority,c.hearing_date,c.received_date,c.closed_date,'
    'c.agent,c.preservation,c.remark,c.year,c.court_level,c.region,c.source,'
    'c.version,c.created_at,c.updated_at,c.created_by,c.updated_by,c.amount_note,c.hearing_note,c.exclude_amount_stats,'
    '(SELECT COUNT(*) FROM cases g WHERE c.legacy_no IS NOT NULL AND g.legacy_no=c.legacy_no) AS group_size'
)

SORTS = {
    'received_date': 'c.received_date',
    'hearing_date': 'c.hearing_date',
    'closed_date': 'c.closed_date',
    'claim_amount': 'c.claim_amount',
    'award_amount': 'c.award_amount',
    'case_no': 'c.case_no',
    'legacy_no': 'c.legacy_no',
    'priority': 'c.priority',
    'updated_at': 'c.updated_at',
    'id': 'c.id',
}


def row_to_list_item(r: Any, today: dt.date) -> Dict[str, Any]:
    d = dict(r)
    d['flags'] = case_flags(r, today)
    d['owner_tier'] = case_owner_tier(r)
    return d


def build_case_filters(q: Dict[str, Any]) -> tuple[str, List[Any]]:
    where: List[str] = []
    args: List[Any] = []

    def g(*keys: str) -> Optional[str]:
        for k in keys:
            v = q.get(k)
            if v is not None and str(v).strip() != '':
                return str(v).strip()
        return None

    kw = g('search', 'q', 'keyword')
    if kw:
        like = f'%{kw}%'
        where.append(
            '(c.case_no LIKE ? OR c.plaintiff LIKE ? OR c.defendant LIKE ? OR c.cause LIKE ? '
            'OR c.authority LIKE ? OR c.claim LIKE ? OR c.result LIKE ? OR c.remark LIKE ? '
            'OR c.owner LIKE ? OR c.dept LIKE ? OR CAST(c.legacy_no AS TEXT) LIKE ?)'
        )
        args.extend([like] * 11)

    case_type = g('type', 'case_type')
    if case_type:
        where.append('c.case_type = ?')
        args.append(case_type)

    status = g('status')
    if status:
        if status == 'active':
            where.append("c.status = '进行中'")
        elif status == 'closed':
            where.append("c.status IN ('已结案','已结束')")
        else:
            where.append('c.status = ?')
            args.append(status)

    court_lv = g('court_level', 'level')
    if court_lv:
        where.append('c.court_level = ?')
        args.append(court_lv)

    for key, col in (
        ('stage', 'c.stage'),
        ('handler', 'c.handler'),
        ('dept', 'c.dept'),
        ('role', 'c.role'),
        ('owner', 'c.owner'),
        ('priority', 'c.priority'),
        ('region', 'c.region'),
    ):
        v = g(key)
        if v:
            where.append(f'{col} = ?')
            args.append(v)

    y = g('year')
    if y and y.lstrip('-').isdigit():
        where.append('c.year = ?')
        args.append(int(y))

    ln = g('legacy_no')
    if ln and ln.lstrip('-').isdigit():
        where.append('c.legacy_no = ?')
        args.append(int(ln))

    court = g('court', 'authority')
    if court:
        where.append('c.authority LIKE ?')
        args.append(f'%{court}%')

    flag = g('flag')
    today_str = dt.date.today().isoformat()
    if flag == 'active':
        where.append("c.status = '进行中'")
    elif flag == 'closed':
        where.append("c.status IN ('已结案','已结束')")
    elif flag == 'hearing_soon':
        where.append("c.status='进行中' AND c.hearing_date BETWEEN ? AND date(?, '+7 day')")
        args.extend([today_str, today_str])
    elif flag == 'hearing_14d':
        where.append("c.status='进行中' AND c.hearing_date BETWEEN ? AND date(?, '+14 day')")
        args.extend([today_str, today_str])
    elif flag == 'hearing_past':
        where.append("c.status='进行中' AND c.hearing_date IS NOT NULL AND c.hearing_date != '' AND c.hearing_date < ?")
        args.append(today_str)
    elif flag == 'no_hearing':
        where.append("c.status='进行中' AND (c.hearing_date IS NULL OR c.hearing_date='')")
    elif flag == 'unassigned':
        where.append("c.status='进行中' AND (c.owner IS NULL OR TRIM(c.owner)='')")
    elif flag == 'unowned_all':
        where.append("(c.owner IS NULL OR TRIM(c.owner)='')")
    elif flag == 'aug2026_closed':
        where.append(f"({AUG2026_CLOSED_SQL})")
    elif flag == 'aug2026_closed_unowned':
        where.append(f"({AUG2026_CLOSED_SQL}) AND (c.owner IS NULL OR c.owner='')")
    elif flag == 'hist_closed':
        where.append(f"c.status IN ('已结案','已结束') AND NOT ({AUG2026_CLOSED_SQL})")
    elif flag == 'hist_closed_unowned':
        where.append(f"c.status IN ('已结案','已结束') AND NOT ({AUG2026_CLOSED_SQL}) AND (c.owner IS NULL OR c.owner='')")
    elif flag == 'incomplete':
        where.append("(c.case_no IS NULL OR c.case_no='' OR c.case_type IS NULL OR c.case_type='' OR c.authority IS NULL OR c.authority='')")
    elif flag == 'stub':
        where.append(
            "((c.case_no IS NULL OR c.case_no='') AND (c.case_type IS NULL OR c.case_type='') "
            "AND (c.plaintiff IS NULL OR c.plaintiff='') AND (c.defendant IS NULL OR c.defendant=''))"
        )
    elif flag == 'multi':
        where.append(
            'c.legacy_no IN (SELECT legacy_no FROM cases WHERE legacy_no IS NOT NULL '
            'GROUP BY legacy_no HAVING COUNT(*) > 1)'
        )
    elif flag == 'amount_anomaly':
        where.append(
            "COALESCE(c.exclude_amount_stats, 0) = 0 AND c.status IN ('已结案','已结束') AND ("
            "(COALESCE(c.claim_amount,0) > 0 AND COALESCE(c.award_amount,0) = 0) OR "
            "(COALESCE(c.award_amount,0) > 0 AND COALESCE(c.claim_amount,0) = 0))"
        )
    elif flag == 'non_company_claim':
        where.append("COALESCE(c.exclude_amount_stats, 0) = 1")

    missing = g('missing')
    missing_col = {
        'region': 'c.region',
        'court_level': 'c.court_level',
        'level': 'c.court_level',
        'owner': 'c.owner',
        'type': 'c.case_type',
        'case_type': 'c.case_type',
        'case_no': 'c.case_no',
        'status': 'c.status',
        'received_date': 'c.received_date',
        'authority': 'c.authority',
        'hearing_date': 'c.hearing_date',
        'dept': 'c.dept',
    }.get(missing or '')
    if missing_col:
        where.append(f"({missing_col} IS NULL OR {missing_col} = '' OR {missing_col} = '待核实' OR {missing_col} = '未填写')")
    elif missing == 'claim_amount':
        where.append('(c.claim_amount IS NULL AND (c.amount_note IS NULL OR c.amount_note = ""))')

    dt_from = g('from', 'start_date')
    if dt_from:
        where.append('c.received_date >= ?')
        args.append(dt_from)
    dt_to = g('to', 'end_date')
    if dt_to:
        where.append('c.received_date <= ?')
        args.append(dt_to)

    for key, op in (('claim_min', '>='), ('claim_max', '<=')):
        v = g(key)
        if v is not None:
            try:
                fv = float(v)
                where.append(f'c.claim_amount {op} ?')
                args.append(fv)
                if key == 'claim_min' and fv > 0 and flag != 'non_company_claim':
                    where.append('COALESCE(c.exclude_amount_stats, 0) = 0')
            except ValueError:
                pass

    clause = (' WHERE ' + ' AND '.join(where)) if where else ''
    return clause, args


def validate_owner_in_users(conn: sqlite3.Connection, owner: Optional[str]) -> str:
    """规范化承办人姓名：若匹配系统成员账号/姓名则归一为 display_name，同时支持手动填写任意承办人姓名。"""
    if not owner:
        return ''
    owner_clean = re.sub(r'\s+', ' ', str(owner)).strip()
    if not owner_clean:
        return ''
    if len(owner_clean) > 48:
        raise ValueError('承办人姓名长度不超过 48 个字符')
    r = conn.execute(
        "SELECT display_name FROM users WHERE active=1 "
        "AND (display_name=? OR username=?)",
        (owner_clean, owner_clean),
    ).fetchone()
    if r:
        return r['display_name']
    return owner_clean


def collect_case_input(
    conn: sqlite3.Connection,
    body: Dict[str, Any],
    existing: Optional[sqlite3.Row] = None,
) -> tuple[Dict[str, Any], List[str]]:
    data: Dict[str, Any] = {}
    errors: List[str] = []

    for f in EDITABLE:
        if f not in body:
            if existing is not None:
                continue
            data[f] = None
            continue
        data[f] = clean_field(body.get(f), f)

    if existing is None:
        if not data.get('case_type'):
            errors.append('案件类型为必填项')
        if not (data.get('plaintiff') or data.get('defendant')):
            errors.append('原告/申请人 与 被告/被申请人 至少填写一方')

    if 'owner' in data:
        owner_raw = (data.get('owner') or '').strip()
        unchanged = existing is not None and (existing['owner'] or '').strip() == owner_raw
        if owner_raw and not unchanged:
            try:
                data['owner'] = validate_owner_in_users(conn, owner_raw)
            except ValueError as exc:
                errors.append(str(exc))
        elif not owner_raw:
            data['owner'] = None

    if data.get('claim_amount') is not None and data['claim_amount'] < 0:
        errors.append('请求金额不能为负数')
    if data.get('award_amount') is not None and data['award_amount'] < 0:
        errors.append('判裁决金额不能为负数')

    return data, errors


def query_related_for_case(conn: sqlite3.Connection, r: sqlite3.Row) -> Dict[str, Any]:
    cid = r['id']
    today = dt.date.today()
    same_group: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []

    if r['legacy_no'] is not None:
        all_group_rows = conn.execute(
            f"SELECT {LIST_COLS} FROM cases c WHERE c.legacy_no=? "
            "ORDER BY COALESCE(c.received_date, ''), c.id ASC",
            (r['legacy_no'],),
        ).fetchall()
        for row in all_group_rows:
            item = row_to_list_item(row, today)
            procedures.append(item)
            if row['id'] != cid:
                same_group.append(item)
    else:
        self_row = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (cid,)).fetchone()
        if self_row:
            procedures.append(row_to_list_item(self_row, today))

    our, other = our_party(r)
    our_n, other_n = norm_name(our), norm_name(other)
    related_rows: List[Dict[str, Any]] = []
    same_our = 0
    if our_n:
        for cand in conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id != ?', (cid,)):
            if r['legacy_no'] is not None and cand['legacy_no'] == r['legacy_no']:
                continue
            c_our, c_other = our_party(cand)
            c_our_n, c_other_n = norm_name(c_our), norm_name(c_other)
            if not c_our_n or c_our_n != our_n:
                continue
            same_our += 1
            if other_n and c_other_n and (other_n in c_other_n or c_other_n in other_n):
                item = row_to_list_item(cand, today)
                item['match_on'] = '同一我方主体与相对方'
                related_rows.append(item)

    related_rows.sort(key=lambda x: (x.get('received_date') or ''), reverse=True)
    return {
        'rows': related_rows[:10],
        'same_group': same_group,
        'procedures': procedures,
        'legacy_no': r['legacy_no'],
        'our_party': our,
        'counterparty': other,
        'same_our_count': same_our,
    }


def query_history_for_case(conn: sqlite3.Connection, cid: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        'SELECT id,ts,actor_name,action,entity,entity_id,summary,diff FROM audit_log '
        'WHERE case_id=? ORDER BY id DESC LIMIT 200',
        (cid,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d['diff'] = json.loads(r['diff']) if r['diff'] else None
        except json.JSONDecodeError:
            d['diff'] = None
        out.append(d)
    return out


def query_tasks_for_case(conn: sqlite3.Connection, cid: int) -> List[Dict[str, Any]]:
    today_str = dt.date.today().isoformat()
    rows = conn.execute(
        'SELECT t.*, c.case_no, c.case_type, c.plaintiff, c.defendant, c.status AS case_status '
        'FROM tasks t LEFT JOIN cases c ON c.id=t.case_id WHERE t.case_id=? '
        'ORDER BY (t.status="已完成") ASC, (t.due_date IS NULL) ASC, t.due_date ASC, t.id DESC',
        (cid,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d['overdue'] = bool(r['due_date'] and r['status'] == '待办' and r['due_date'] < today_str)
        d['today'] = bool(r['due_date'] and r['due_date'] == today_str)
        out.append(d)
    return out


def query_notes_for_case(conn: sqlite3.Connection, cid: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        'SELECT * FROM case_notes WHERE case_id=? ORDER BY id DESC LIMIT 200',
        (cid,),
    ).fetchall()
    return [dict(r) for r in rows]


# ================================================================ 0a. 公盘案卷浏览与智能提取 API
@app.get('/api/archive/browse')
def api_archive_browse(
    request: Request,
    rel: str = Query(''),
    q: str = Query(''),
    raw_path: str = Query(''),
) -> Dict[str, Any]:
    require_user(request, roles=('admin', 'editor'))
    try:
        return _archive_ext.browse_archive(rel=rel, q=q, raw_path=raw_path)
    except ValueError as exc:
        raise APIError(400, str(exc))


@app.post('/api/archive/extract')
async def api_archive_extract(request: Request) -> Dict[str, Any]:
    require_user(request, roles=('admin', 'editor'))
    body = await read_body(request)
    rel = str(body.get('rel') or '').strip()
    raw_path = str(body.get('raw_path') or '').strip()
    try:
        return _archive_ext.extract_case_from_folder(rel=rel, raw_path=raw_path)
    except ValueError as exc:
        raise APIError(400, str(exc))


# ================================================================ 1. 认证与会话 API
@app.get('/api/health')
def api_health() -> Dict[str, Any]:
    return {'ok': True, 'time': now_iso(), 'version': APP_VERSION, 'ui_ver': '20261224_v35', 'port': PORT}


@app.post('/api/login')
async def api_login(request: Request) -> JSONResponse:
    body = await read_body(request)
    username = (body.get('username') or '').strip()
    password = str(body.get('password') or '')
    remember = body.get('remember', True) is not False
    ttl_hours = REMEMBER_SESSION_HOURS if remember else SHORT_SESSION_HOURS
    ip = client_ip(request)
    rate_key = f'{username.lower()}|{ip}'

    wait_min = login_blocked(rate_key)
    if wait_min:
        raise APIError(
            429,
            f'连续登录失败次数过多，请 {wait_min} 分钟后再试',
            {'retry_after_minutes': wait_min, 'locked': True},
        )

    with db_session(write=True) as conn:
        r = conn.execute(
            'SELECT * FROM users WHERE username=? OR display_name=? ORDER BY (username=?) DESC LIMIT 1',
            (username, username, username),
        ).fetchone()
        if not r or not r['active']:
            audit_append(
                conn,
                {'id': None, 'display_name': username or '未知'},
                'login_failed', 'user', username, None,
                '账号不存在或已停用', None, ip,
            )
            conn.commit()
            raise APIError(401, '账号或口令不正确')

        if not verify_password(password, r['password_hash'], r['salt']):
            audit_append(
                conn,
                {'id': r['id'], 'display_name': r['display_name']},
                'login_failed', 'user', r['username'], None,
                '口令错误', None, ip,
            )
            conn.commit()
            raise APIError(401, '账号或口令不正确')

        login_ok(rate_key)
        token = secrets.token_urlsafe(32)
        th = hashlib.sha256(token.encode('utf-8')).hexdigest()
        ts = now_iso()
        exp = (dt.datetime.now() + dt.timedelta(hours=ttl_hours)).strftime('%Y-%m-%d %H:%M:%S')
        conn.execute(
            'INSERT INTO sessions (token_hash,user_id,created_at,expires_at) VALUES (?,?,?,?)',
            (th, r['id'], ts, exp),
        )
        conn.execute('UPDATE users SET last_login_at=? WHERE id=?', (ts, r['id']))
        audit_append(
            conn,
            {'id': r['id'], 'display_name': r['display_name']},
            'login', 'user', r['username'], None,
            '登录成功', None, ip,
        )
        u_dict = dict(r)
        u_dict['last_login_at'] = ts

    payload = user_payload(u_dict)
    resp = JSONResponse(content={'ok': True, 'authenticated': True, 'user': payload, 'remember': remember})
    cookie_kwargs: Dict[str, Any] = {
        'key': 'case_v2_sid',
        'value': token,
        'path': '/',
        'httponly': True,
        'samesite': 'lax',
    }
    if remember:
        cookie_kwargs['max_age'] = ttl_hours * 3600
    resp.set_cookie(**cookie_kwargs)
    return resp


@app.post('/api/logout')
def api_logout(request: Request) -> JSONResponse:
    invalidate_auth_cache()
    u = get_current_user_optional(request)
    token = request.cookies.get('case_v2_sid') or request.cookies.get('sid')
    ip = client_ip(request)
    with db_session(write=True) as conn:
        if token:
            conn.execute(
                'DELETE FROM sessions WHERE token_hash=?',
                (hashlib.sha256(token.encode('utf-8')).hexdigest(),),
            )
        if u:
            audit_append(conn, u, 'logout', 'user', u['username'], None, '退出登录', None, ip)

    resp = JSONResponse(content={'ok': True})
    resp.delete_cookie(key='case_v2_sid', path='/')
    resp.delete_cookie(key='sid', path='/')
    return resp


@app.get('/api/me')
def api_me(request: Request) -> Response:
    u = get_current_user_optional(request)
    if not u:
        return JSONResponse(content={'authenticated': False, 'user': None})
    body_data = {'authenticated': True, 'user': user_payload(u)}
    resp = JSONResponse(content=body_data)
    # 长效记住登录会话自动滑动续期（距过期不足 85 天且原本 >24 小时则自动顺延至 90 天）
    token = request.cookies.get('case_v2_sid') or request.cookies.get('sid')
    if token:
        th = hashlib.sha256(token.encode('utf-8')).hexdigest()
        try:
            with db_session() as conn:
                sr = conn.execute('SELECT created_at, expires_at FROM sessions WHERE token_hash=?', (th,)).fetchone()
            if sr:
                c_dt = dt.datetime.strptime(sr['created_at'][:19], '%Y-%m-%d %H:%M:%S')
                e_dt = dt.datetime.strptime(sr['expires_at'][:19], '%Y-%m-%d %H:%M:%S')
                now_dt = dt.datetime.now()
                if (e_dt - c_dt).total_seconds() > 86400 and (e_dt - now_dt).days < 85:
                    new_exp = (now_dt + dt.timedelta(hours=REMEMBER_SESSION_HOURS)).strftime('%Y-%m-%d %H:%M:%S')
                    with db_session(write=True) as wconn:
                        wconn.execute('UPDATE sessions SET expires_at=? WHERE token_hash=?', (new_exp, th))
                    invalidate_auth_cache()
                    resp.set_cookie(
                        key='case_v2_sid',
                        value=token,
                        max_age=REMEMBER_SESSION_HOURS * 3600,
                        path='/',
                        httponly=True,
                        samesite='lax',
                    )
        except Exception:  # noqa: BLE001
            pass
    return resp


async def _handle_change_password(request: Request) -> Dict[str, Any]:
    u = require_user(request)
    body = await read_body(request)
    old_pw = str(body.get('old') or body.get('old_password') or body.get('current_password') or '')
    new_pw = str(body.get('new') or body.get('new_password') or body.get('password') or '')

    if len(new_pw) < 8:
        raise APIError(422, '新口令至少需要 8 位字符')
    if old_pw and new_pw == old_pw:
        raise APIError(422, '新口令不能与原口令相同')

    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM users WHERE id=?', (u['id'],)).fetchone()
        if not r:
            raise APIError(404, '当前账号不存在')
        if not verify_password(old_pw, r['password_hash'], r['salt']):
            raise APIError(422, '原口令不正确')
        ph, salt = hash_password(new_pw)
        conn.execute(
            'UPDATE users SET password_hash=?, salt=?, must_change_pwd=0 WHERE id=?',
            (ph, salt, u['id']),
        )
        cur_sid = request.cookies.get('sid') or ''
        keep_hash = hashlib.sha256(cur_sid.encode('utf-8')).hexdigest()
        conn.execute('DELETE FROM sessions WHERE user_id=? AND token_hash != ?', (u['id'], keep_hash))
        audit_append(conn, u, 'user_password', 'user', u['username'], None, '本人修改登录口令', None, ip)
        updated = dict(conn.execute('SELECT * FROM users WHERE id=?', (u['id'],)).fetchone())

    invalidate_auth_cache()
    return {'ok': True, 'user': user_payload(updated)}


@app.post('/api/password')
async def api_password(request: Request) -> Dict[str, Any]:
    return await _handle_change_password(request)


@app.post('/api/me/password')
async def api_me_password(request: Request) -> Dict[str, Any]:
    return await _handle_change_password(request)


# ================================================================ 2. 案件 CRUD 与批量操作 API
@app.get('/api/cases')
def api_list_cases(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    with db_session() as conn:
        clause, args = build_case_filters(q)
        total = conn.execute(f'SELECT COUNT(*) c FROM cases c{clause}', args).fetchone()['c']
        case_total = conn.execute(
            f"SELECT COUNT(DISTINCT CASE WHEN c.legacy_no IS NOT NULL THEN 'L'||c.legacy_no ELSE 'I'||c.id END) c "
            f"FROM cases c{clause}",
            args,
        ).fetchone()['c']

        sort_key = q.get('sort') or 'received_date'
        sort_col = SORTS.get(sort_key, 'c.received_date')
        order = 'ASC' if (q.get('order') or 'desc').lower() == 'asc' else 'DESC'
        try:
            size = min(max(int(q.get('size') or 30), 1), 1000)
        except ValueError:
            size = 30
        try:
            page = max(int(q.get('page') or 1), 1)
        except ValueError:
            page = 1

        # 空值置后；按标的/判裁金额排序时自动将「非涉司诉求·不计统计」置底，确保高额案件真实准确
        excl_prefix = 'COALESCE(c.exclude_amount_stats, 0) ASC, ' if sort_key in ('claim_amount', 'award_amount') else ''
        order_sql = f'{excl_prefix}({sort_col} IS NULL OR {sort_col} = "") ASC, {sort_col} {order}, c.id DESC'
        rows = conn.execute(
            f'SELECT {LIST_COLS} FROM cases c{clause} ORDER BY {order_sql} LIMIT ? OFFSET ?',
            args + [size, (page - 1) * size],
        ).fetchall()
        today = dt.date.today()
        return {
            'total': total,
            'case_total': case_total,
            'page': page,
            'size': size,
            'rows': [row_to_list_item(r, today) for r in rows],
        }


def _next_legacy_no(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(CAST(legacy_no AS INTEGER)), 0) AS mx FROM cases "
        "WHERE legacy_no IS NOT NULL AND TRIM(CAST(legacy_no AS TEXT)) != '' "
        "AND NOT ((case_no IS NULL OR case_no='') AND (case_type IS NULL OR case_type='') "
        "AND (plaintiff IS NULL OR plaintiff='') AND (defendant IS NULL OR defendant=''))"
    ).fetchone()
    return int(row['mx'] or 0) + 1


def _persist_custom_case_dicts(conn: sqlite3.Connection, actor_name: str, data: Dict[str, Any]) -> None:
    ts = now_iso()
    member_names = {
        r[0] for r in conn.execute("SELECT display_name FROM users WHERE active=1").fetchall()
    }
    for dom in ('case_type', 'cause', 'owner'):
        val = (data.get(dom) or '').strip()
        if not val or len(val) > 64:
            continue
        if val in DICT_DEFAULTS.get(dom, []):
            continue
        if dom == 'owner' and val in member_names:
            continue
        exists = conn.execute('SELECT 1 FROM dict_values WHERE domain=? AND value=?', (dom, val)).fetchone()
        if not exists:
            conn.execute(
                'INSERT INTO dict_values (domain,value,created_at,created_by) VALUES (?,?,?,?)',
                (dom, val, ts, actor_name),
            )


@app.get('/api/cases/next-legacy-no')
def api_next_legacy_no(request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        nxt = _next_legacy_no(conn)
        return {'ok': True, 'next_legacy_no': nxt, 'max_legacy_no': max(0, nxt - 1)}


@app.post('/api/cases', status_code=201)
async def api_create_case(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        data, errors = collect_case_input(conn, body, existing=None)
        if errors:
            raise APIError(422, '；'.join(errors), {'fields': errors})

        # 承办人规则：谁新建案件，谁就是承办人；仅保留管理员指定其他人承担的口子
        if is_owner_assigner(u):
            data['owner'] = (data.get('owner') or '').strip() or u['display_name']
        else:
            data['owner'] = u['display_name']

        cid = conn.execute('SELECT COALESCE(MAX(id),0)+1 n FROM cases').fetchone()['n']
        if data.get('legacy_no') is None:
            data['legacy_no'] = _next_legacy_no(conn)
        _persist_custom_case_dicts(conn, u['display_name'], data)
        data['status'] = data.get('status') or OPEN_STATUS
        data['stage'] = data.get('stage') or '一审'
        data['year'] = year_of(data.get('case_no'), data.get('received_date'))
        if data.get('award_ratio') is None:
            data['award_ratio'] = derive_ratio(data.get('claim_amount'), data.get('award_amount'))
        data['court_level'] = data.get('court_level') or court_level_of(data.get('authority'))
        data['region'] = data.get('region') or region_of(data.get('authority'))

        ts = now_iso()
        cols = EDITABLE + ['year', 'version', 'created_at', 'updated_at', 'created_by', 'updated_by', 'source']
        vals = [data.get(f) for f in EDITABLE] + [
            data['year'], 1, ts, ts, u['display_name'], u['display_name'], '手工录入',
        ]
        conn.execute(
            f'INSERT INTO cases (id,{",".join(cols)}) VALUES (?,{",".join("?" * len(cols))})',
            [cid] + vals,
        )
        audit_append(
            conn, u, 'create', 'case', cid, cid,
            f"新建案件：{data.get('case_no') or '（无案号）'} · {data.get('case_type') or ''}",
            {'after': {k: data.get(k) for k in EDITABLE if data.get(k) is not None}},
            ip,
        )
        created = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (cid,)).fetchone()
        case_obj = row_to_list_item(created, dt.date.today())

    return {'ok': True, 'id': cid, 'case': case_obj}


async def _handle_batch_cases(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ids = body.get('ids') or []
    patch = body.get('patch')
    if not isinstance(patch, dict):
        patch = {k: body[k] for k in ('owner', 'priority', 'status', 'stage', 'dept', 'handler') if k in body}

    allowed_fields = ('owner', 'priority', 'status', 'stage', 'dept', 'handler')
    updates = {k: clean_field(v, k) for k, v in patch.items() if k in allowed_fields}

    if not ids or not updates:
        raise APIError(422, '请选择案件与要批量修改的字段（如承办人或优先级）')
    if len(ids) > 300:
        raise APIError(422, '单次批量操作不超过 300 条')

    ip = client_ip(request)
    with db_session(write=True) as conn:
        if 'owner' in updates:
            if updates['owner']:
                try:
                    updates['owner'] = validate_owner_in_users(conn, str(updates['owner']))
                except ValueError as exc:
                    raise APIError(422, str(exc)) from exc
            else:
                updates['owner'] = None

        changed = 0
        ts = now_iso()
        assigner = is_owner_assigner(u)
        for raw_id in ids:
            try:
                cid = int(raw_id)
            except (TypeError, ValueError):
                continue
            cur = conn.execute('SELECT * FROM cases WHERE id=?', (cid,)).fetchone()
            if not cur:
                continue
            if 'owner' in updates and not assigner:
                cur_owner = (cur['owner'] or '').strip()
                new_owner = (updates.get('owner') or '').strip()
                _check_member_owner_change(conn, u, cur_owner, new_owner, cid)
            diff = {k: {'from': cur[k], 'to': v} for k, v in updates.items() if cur[k] != v}
            if not diff:
                continue
            sets = ', '.join(f'{k}=?' for k in diff)
            conn.execute(
                f'UPDATE cases SET {sets}, version=version+1, updated_at=?, updated_by=? WHERE id=?',
                [v['to'] for v in diff.values()] + [ts, u['display_name'], cid],
            )
            audit_append(
                conn, u, 'bulk_update', 'case', cid, cid,
                f"批量修改：{'、'.join(diff.keys())}",
                diff, ip,
            )
            changed += 1
        if changed and updates.get('owner'):
            _persist_custom_case_dicts(conn, u['display_name'], {'owner': updates['owner']})

    return {'ok': True, 'changed': changed}


@app.post('/api/cases/batch')
async def api_cases_batch(request: Request) -> Dict[str, Any]:
    return await _handle_batch_cases(request)


@app.post('/api/cases/bulk')
async def api_cases_bulk(request: Request) -> Dict[str, Any]:
    return await _handle_batch_cases(request)


@app.get('/api/cases/{case_id}')
def api_case_detail(case_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        r = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not r:
            raise APIError(404, '案件不存在')
        d = dict(r)
        d['flags'] = case_flags(r, dt.date.today())
        d['owner_tier'] = case_owner_tier(r)
        rel = query_related_for_case(conn, r)
        d['group_size'] = len(rel['procedures'])
        tasks = query_tasks_for_case(conn, case_id)
        notes = query_notes_for_case(conn, case_id)
        history = query_history_for_case(conn, case_id)

        out = dict(d)
        out.update({
            'case': d,
            'related': rel['rows'],
            'same_group': rel['same_group'],
            'procedures': rel['procedures'],
            'our_party': rel['our_party'],
            'counterparty': rel['counterparty'],
            'same_our_count': rel['same_our_count'],
            'tasks': tasks,
            'notes': notes,
            'history': history,
        })
        return out


@app.get('/api/cases/{case_id}/related')
def api_case_related(case_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        r = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not r:
            raise APIError(404, '案件不存在')
        return query_related_for_case(conn, r)


@app.get('/api/cases/{case_id}/history')
def api_case_history(case_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        if not conn.execute('SELECT 1 FROM cases WHERE id=?', (case_id,)).fetchone():
            raise APIError(404, '案件不存在')
        return {'rows': query_history_for_case(conn, case_id)}


@app.put('/api/cases/{case_id}')
async def api_update_case(case_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        cur = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not cur:
            raise APIError(404, '案件不存在')

        client_version = body.get('version')
        if client_version is not None:
            try:
                cv = int(client_version)
            except (TypeError, ValueError):
                cv = -1
            if cv != cur['version']:
                raise APIError(
                    409,
                    f"该案件已被 {cur['updated_by'] or '他人'} 于 {cur['updated_at']} 修改，请刷新后再编辑",
                    {'current': dict(cur), 'conflict': True, 'server_version': cur['version']},
                )

        data, errors = collect_case_input(conn, body, existing=cur)
        if errors:
            raise APIError(422, '；'.join(errors), {'fields': errors})

        merged = {k: (data[k] if k in data else cur[k]) for k in EDITABLE}
        cur_owner = (cur['owner'] or '').strip()
        new_owner = (merged.get('owner') or '').strip()
        if new_owner != cur_owner and not is_owner_assigner(u):
            _check_member_owner_change(conn, u, cur_owner, new_owner, case_id)

        merged['year'] = year_of(merged.get('case_no'), merged.get('received_date'))

        authority_changed = 'authority' in data and data.get('authority') != cur['authority']
        if authority_changed:
            if not body.get('court_level') or body.get('court_level') == cur['court_level']:
                merged['court_level'] = court_level_of(merged.get('authority'))
            if not body.get('region') or body.get('region') == cur['region']:
                merged['region'] = region_of(merged.get('authority'))
        else:
            merged['court_level'] = merged.get('court_level') or court_level_of(merged.get('authority'))
            merged['region'] = merged.get('region') or region_of(merged.get('authority'))

        if 'claim_amount' in data or 'award_amount' in data:
            if 'award_ratio' not in body or body.get('award_ratio') in (None, ''):
                merged['award_ratio'] = derive_ratio(merged.get('claim_amount'), merged.get('award_amount'))

        diff: Dict[str, Any] = {}
        for f in EDITABLE + ['year']:
            old, new = cur[f], merged.get(f)
            if isinstance(old, float) or isinstance(new, float):
                if old is None and new is None:
                    continue
                if old is not None and new is not None and abs(float(old) - float(new)) < 1e-6:
                    continue
            if old != new:
                diff[f] = {'from': old, 'to': new}

        if not diff:
            fresh = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (case_id,)).fetchone()
            return {
                'ok': True,
                'id': case_id,
                'unchanged': True,
                'version': cur['version'],
                'case': row_to_list_item(fresh, dt.date.today()),
            }

        ts = now_iso()
        all_cols = EDITABLE + ['year']
        sets = ', '.join(f'{f}=?' for f in all_cols)
        res = conn.execute(
            f'UPDATE cases SET {sets}, version=version+1, updated_at=?, updated_by=? '
            f'WHERE id=? AND version=?',
            [merged.get(f) for f in all_cols] + [ts, u['display_name'], case_id, cur['version']],
        )
        if res.rowcount == 0:
            raise APIError(409, '并发写入冲突，请刷新后重试', {'conflict': True})

        _persist_custom_case_dicts(conn, u['display_name'], merged)
        summary = '、'.join(list(diff.keys())[:4]) + ('…' if len(diff) > 4 else '')
        audit_append(
            conn, u, 'update', 'case', case_id, case_id,
            f'修改 {len(diff)} 个字段（{summary}）',
            diff, ip,
        )
        fresh = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (case_id,)).fetchone()
        case_obj = row_to_list_item(fresh, dt.date.today())

    return {
        'ok': True,
        'id': case_id,
        'version': cur['version'] + 1,
        'changed': list(diff.keys()),
        'case': case_obj,
    }




@app.get('/api/owner-policy')
def api_get_owner_policy(request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session(write=False) as conn:
        return {'ok': True, 'policy': get_owner_policy(conn)}


@app.put('/api/system/owner-policy')
async def api_update_owner_policy(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    start_date = str(body.get('start_date') or '').strip()
    claim_days = body.get('claim_days')
    if start_date:
        try:
            dt.date.fromisoformat(start_date[:10])
        except ValueError:
            raise APIError(422, '系统启用日期格式无效，应为 YYYY-MM-DD')
    if claim_days is not None:
        try:
            days_int = int(claim_days)
            if days_int < 1 or days_int > 365:
                raise ValueError()
        except (TypeError, ValueError):
            raise APIError(422, '认领期天数须为 1 至 365 之间的整数')
    else:
        days_int = None

    ip = client_ip(request)
    with db_session(write=True) as conn:
        if start_date:
            meta_set(conn, 'owner_claim_start_date', start_date[:10])
        if days_int is not None:
            meta_set(conn, 'owner_claim_days', str(days_int))
        pol = get_owner_policy(conn)
        audit_append(
            conn, u, 'update', 'system', 'owner_policy', None,
            f"更新承办人认领窗口：启用日 {pol['start_date']}，认领期 {pol['claim_days']} 天（截止 {pol['deadline_date']}）",
            pol, ip,
        )
    return {'ok': True, 'policy': pol}


@app.post('/api/cases/{case_id}/claim')
def api_claim_case_owner(case_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    me = (u.get('display_name') or '').strip()
    if not me:
        raise APIError(422, '当前登录账号未设置姓名，无法认领')

    with db_session(write=True) as conn:
        cur = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not cur:
            raise APIError(404, '案件不存在')
        cur_owner = (cur['owner'] or '').strip()
        if cur_owner:
            raise APIError(409, f'该案件已有承办人（{cur_owner}），无法重复认领')
        pol = get_owner_policy(conn)
        if not pol['in_claim_window'] and not is_owner_assigner(u):
            raise APIError(
                403,
                f"已超过系统启动 {pol['claim_days']} 日认领期（截止 {pol['deadline_date']}），历史未认领案件无需再确认承办人",
            )
        ts = now_iso()
        conn.execute(
            'UPDATE cases SET owner=?, version=version+1, updated_at=?, updated_by=? WHERE id=?',
            (me, ts, me, case_id),
        )
        conn.execute(
            'INSERT INTO case_notes (case_id, note_type, content, created_by, created_at) VALUES (?,?,?,?,?)',
            (case_id, '系统记录', f'{me} 自主认领为本案承办人', me, ts),
        )
        _persist_custom_case_dicts(conn, me, {'owner': me})
        audit_append(
            conn, u, 'claim_owner', 'case', case_id, case_id,
            f'成员自主认领承办人：{me}',
            {'owner': {'from': None, 'to': me}}, ip,
        )
        fresh = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (case_id,)).fetchone()
        case_obj = row_to_list_item(fresh, dt.date.today())
    return {'ok': True, 'case': case_obj}


@app.post('/api/cases/{case_id}/transfer-request')
async def api_request_owner_transfer(case_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    to_owner = str(body.get('to_owner') or '').strip()
    reason = str(body.get('reason') or '').strip()
    if not to_owner:
        raise APIError(422, '请选择移交目标承办人')
    if len(reason) > 500:
        raise APIError(422, '移交说明不超过 500 字')
    ip = client_ip(request)
    me = (u.get('display_name') or '').strip()

    with db_session(write=True) as conn:
        cur = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not cur:
            raise APIError(404, '案件不存在')
        cur_owner = (cur['owner'] or '').strip()
        if not cur_owner:
            raise APIError(422, '该案件当前尚无承办人，无需走移交审批')
        if to_owner == cur_owner:
            raise APIError(422, '目标承办人与当前承办人相同')
        # 校验目标承办人存在于系统成员
        try:
            to_owner = validate_owner_in_users(conn, to_owner)
        except ValueError as exc:
            raise APIError(422, str(exc)) from exc
        # 普通成员仅可对本人承办案件发起移交
        if not is_owner_assigner(u) and cur_owner != me:
            raise APIError(403, f'该案件当前由「{cur_owner}」承办，仅当前承办人可发起移交申请（或由管理员直接改派）')
        exists = conn.execute(
            "SELECT id, to_owner FROM case_owner_transfers WHERE case_id=? AND status='pending' LIMIT 1",
            (case_id,),
        ).fetchone()
        if exists:
            raise APIError(409, f"该案件已有待审批移交申请（移交至 {exists['to_owner']}），请勿重复提交")

        ts = now_iso()
        cur_res = conn.execute(
            'INSERT INTO case_owner_transfers '
            '(case_id, case_no, from_owner, to_owner, reason, status, requested_by, requested_uid, requested_at) '
            'VALUES (?,?,?,?,?,?,?,?,?)',
            (case_id, cur['case_no'] or f'#{case_id}', cur_owner, to_owner, reason or '工作调整移交承办', 'pending', me, u['id'], ts),
        )
        req_id = cur_res.lastrowid
        audit_append(
            conn, u, 'transfer_request', 'case', case_id, case_id,
            f'发起承办移交申请：{cur_owner} → {to_owner}（待管理员审批）',
            {'request_id': req_id, 'from_owner': cur_owner, 'to_owner': to_owner, 'reason': reason}, ip,
        )
        row = conn.execute('SELECT * FROM case_owner_transfers WHERE id=?', (req_id,)).fetchone()
    return {'ok': True, 'transfer': dict(row)}


@app.get('/api/owner-transfers')
def api_list_owner_transfers(request: Request) -> Dict[str, Any]:
    u = require_user(request)
    status = (request.query_params.get('status') or 'pending').strip()
    me = (u.get('display_name') or '').strip()
    is_admin = is_owner_assigner(u)

    where = []
    args: List[Any] = []
    if status and status != 'all':
        where.append('t.status = ?')
        args.append(status)
    if not is_admin:
        where.append('(t.requested_by = ? OR t.from_owner = ? OR t.to_owner = ?)')
        args.extend([me, me, me])
    wsql = ('WHERE ' + ' AND '.join(where)) if where else ''

    with db_session(write=False) as conn:
        rows = conn.execute(
            f'SELECT t.*, c.case_type, c.plaintiff, c.defendant, c.status AS case_status, c.owner AS current_owner '
            f'FROM case_owner_transfers t LEFT JOIN cases c ON c.id = t.case_id '
            f"{wsql} ORDER BY CASE WHEN t.status='pending' THEN 0 ELSE 1 END, t.requested_at DESC LIMIT 200",
            args,
        ).fetchall()
        pending_count = conn.execute(
            "SELECT COUNT(*) c FROM case_owner_transfers WHERE status='pending'"
            + ("" if is_admin else " AND (requested_by=? OR from_owner=? OR to_owner=?)"),
            [] if is_admin else [me, me, me],
        ).fetchone()['c']
    return {
        'ok': True,
        'items': [dict(r) for r in rows],
        'pending_count': int(pending_count or 0),
        'is_admin': is_admin,
    }


@app.post('/api/owner-transfers/{req_id}/review')
async def api_review_owner_transfer(req_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    action = str(body.get('action') or '').strip().lower()
    note = str(body.get('review_note') or '').strip()
    if action not in ('approve', 'reject'):
        raise APIError(422, '审批动作必须为 approve 或 reject')
    ip = client_ip(request)
    reviewer = (u.get('display_name') or '').strip()

    with db_session(write=True) as conn:
        req = conn.execute('SELECT * FROM case_owner_transfers WHERE id=?', (req_id,)).fetchone()
        if not req:
            raise APIError(404, '移交申请记录不存在')
        if req['status'] != 'pending':
            raise APIError(409, f"该移交申请已处理（当前状态：{req['status']}）")

        ts = now_iso()
        new_status = 'approved' if action == 'approve' else 'rejected'
        conn.execute(
            'UPDATE case_owner_transfers SET status=?, reviewed_by=?, reviewed_uid=?, reviewed_at=?, review_note=? WHERE id=?',
            (new_status, reviewer, u['id'], ts, note, req_id),
        )
        cid = int(req['case_id'])
        if action == 'approve':
            cur = conn.execute('SELECT * FROM cases WHERE id=?', (cid,)).fetchone()
            if not cur:
                raise APIError(404, '对应案件已不存在')
            old_owner = cur['owner']
            to_owner = req['to_owner']
            conn.execute(
                'UPDATE cases SET owner=?, version=version+1, updated_at=?, updated_by=? WHERE id=?',
                (to_owner, ts, reviewer, cid),
            )
            conn.execute(
                'INSERT INTO case_notes (case_id, note_type, content, created_by, created_at) VALUES (?,?,?,?,?)',
                (
                    cid, '系统记录',
                    f"承办人移交已获审批通过：{old_owner or '无'} → {to_owner}（申请人：{req['requested_by']}；审批人：{reviewer}"
                    + (f"；意见：{note}" if note else '') + '）',
                    reviewer, ts,
                ),
            )
            _persist_custom_case_dicts(conn, reviewer, {'owner': to_owner})
            audit_append(
                conn, u, 'transfer_approve', 'case', cid, cid,
                f"同意承办移交：{old_owner or '无'} → {to_owner}",
                {'request_id': req_id, 'owner': {'from': old_owner, 'to': to_owner}, 'review_note': note}, ip,
            )
        else:
            audit_append(
                conn, u, 'transfer_reject', 'case', cid, cid,
                f"驳回承办移交申请（{req['from_owner']} → {req['to_owner']}）",
                {'request_id': req_id, 'review_note': note}, ip,
            )
        fresh = conn.execute('SELECT * FROM case_owner_transfers WHERE id=?', (req_id,)).fetchone()
    return {'ok': True, 'transfer': dict(fresh)}


@app.post('/api/owner-transfers/{req_id}/cancel')
def api_cancel_owner_transfer(req_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    me = (u.get('display_name') or '').strip()
    with db_session(write=True) as conn:
        req = conn.execute('SELECT * FROM case_owner_transfers WHERE id=?', (req_id,)).fetchone()
        if not req:
            raise APIError(404, '移交申请记录不存在')
        if req['status'] != 'pending':
            raise APIError(409, '仅待审批的移交申请可撤回')
        if not is_owner_assigner(u) and req['requested_by'] != me:
            raise APIError(403, '仅申请人本人或管理员可撤回该移交申请')
        ts = now_iso()
        conn.execute(
            "UPDATE case_owner_transfers SET status='cancelled', reviewed_by=?, reviewed_at=?, review_note='申请人撤回' WHERE id=?",
            (me, ts, req_id),
        )
        audit_append(
            conn, u, 'transfer_cancel', 'case', int(req['case_id']), int(req['case_id']),
            f"撤回承办移交申请（{req['from_owner']} → {req['to_owner']}）",
            {'request_id': req_id}, ip,
        )
    return {'ok': True}


@app.delete('/api/cases/{case_id}')
def api_delete_case(case_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        cur = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not cur:
            raise APIError(404, '案件不存在')
        conn.execute('DELETE FROM cases WHERE id=?', (case_id,))
        audit_append(
            conn, u, 'delete', 'case', case_id, case_id,
            f"删除案件：{cur['case_no'] or '（无案号）'} · {cur['plaintiff'] or ''} / {cur['defendant'] or ''}",
            {'before': {k: cur[k] for k in EDITABLE}},
            ip,
        )
    return {'ok': True, 'id': case_id}


@app.post('/api/cases/{case_id}/next', status_code=201)
async def api_next_stage(case_id: int, request: Request) -> Dict[str, Any]:
    """基于既有案件新增后续程序（二审/再审/执行等），自动继承同案序号与当事人等共性字段。"""
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        src = conn.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not src:
            raise APIError(404, '原案件不存在')

        legacy_no = src['legacy_no']
        if legacy_no is None:
            legacy_no = _next_legacy_no(conn)
            conn.execute('UPDATE cases SET legacy_no=? WHERE id=?', (legacy_no, case_id))

        inherit_fields = [
            'case_type', 'cause', 'role', 'plaintiff', 'defendant', 'dept',
            'handler', 'owner', 'priority', 'claim', 'claim_amount', 'agent',
            'preservation', 'amount_note', 'remark', 'exclude_amount_stats',
        ]
        data: Dict[str, Any] = {k: src[k] for k in inherit_fields}
        data['legacy_no'] = legacy_no

        override_fields = (
            'legacy_no', 'case_type', 'cause',
            'stage', 'case_no', 'authority', 'received_date', 'hearing_date', 'hearing_note',
            'closed_date', 'status', 'role', 'claim', 'claim_amount', 'award_amount',
            'result', 'amount_note', 'owner', 'handler', 'priority', 'agent', 'preservation', 'remark', 'exclude_amount_stats',
        )
        for k in override_fields:
            if k in body:
                data[k] = clean_field(body.get(k), k)

        data['stage'] = data.get('stage') or '二审'
        data['status'] = data.get('status') or OPEN_STATUS
        data['authority'] = data.get('authority') if 'authority' in body else src['authority']
        data['received_date'] = data.get('received_date') or dt.date.today().isoformat()

        errors: List[str] = []
        if not data.get('case_type'):
            errors.append('案件类型为必填项')
        default_next_owner = (src['owner'] or '').strip() or u['display_name']
        if is_owner_assigner(u):
            owner_val = (data.get('owner') or '').strip()
            if owner_val:
                try:
                    data['owner'] = validate_owner_in_users(conn, owner_val)
                except ValueError as exc:
                    errors.append(str(exc))
            else:
                data['owner'] = default_next_owner
        else:
            data['owner'] = default_next_owner
        if errors:
            raise APIError(422, '；'.join(errors), {'fields': errors})

        data['year'] = year_of(data.get('case_no'), data.get('received_date'))
        data['award_ratio'] = derive_ratio(data.get('claim_amount'), data.get('award_amount'))
        data['court_level'] = court_level_of(data.get('authority'))
        data['region'] = region_of(data.get('authority'))

        _persist_custom_case_dicts(conn, u['display_name'], data)
        new_id = conn.execute('SELECT COALESCE(MAX(id),0)+1 n FROM cases').fetchone()['n']
        ts = now_iso()
        cols = EDITABLE + ['year', 'version', 'created_at', 'updated_at', 'created_by', 'updated_by', 'source']
        vals = [data.get(f) for f in EDITABLE] + [
            data['year'], 1, ts, ts, u['display_name'], u['display_name'], '后续程序',
        ]
        conn.execute(
            f'INSERT INTO cases (id,{",".join(cols)}) VALUES (?,{",".join("?" * len(cols))})',
            [new_id] + vals,
        )
        audit_append(
            conn, u, 'create', 'case', new_id, new_id,
            f"由案件 #{case_id} 新增「{data.get('stage') or '后续'}」程序（同案序号 {legacy_no}）",
            {'from_case': case_id, 'legacy_no': legacy_no, 'stage': data.get('stage')},
            ip,
        )
        created = conn.execute(f'SELECT {LIST_COLS} FROM cases c WHERE c.id=?', (new_id,)).fetchone()
        case_obj = row_to_list_item(created, dt.date.today())

    return {'ok': True, 'id': new_id, 'legacy_no': legacy_no, 'case': case_obj}


# ================================================================ 3. 办案跟进纪要 (case_notes) API
@app.get('/api/cases/{case_id}/notes')
def api_list_notes(case_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        return {'rows': query_notes_for_case(conn, case_id)}


@app.post('/api/cases/{case_id}/notes', status_code=201)
async def api_add_note(case_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    content = (body.get('content') or '').strip()
    if not content:
        raise APIError(422, '请填写纪要内容')
    kind = clean_field(body.get('kind'), 'kind') or '进展'
    ip = client_ip(request)

    with db_session(write=True) as conn:
        if not conn.execute('SELECT 1 FROM cases WHERE id=?', (case_id,)).fetchone():
            raise APIError(404, '关联案件不存在')
        ts = now_iso()
        cur = conn.execute(
            'INSERT INTO case_notes (case_id,ts,author,kind,content) VALUES (?,?,?,?,?)',
            (case_id, ts, u['display_name'], kind, content[:4000]),
        )
        nid = cur.lastrowid
        audit_append(
            conn, u, 'note_add', 'note', nid, case_id,
            f'添加办案纪要（{kind}）：{content[:40]}',
            None, ip,
        )
        note_row = dict(conn.execute('SELECT * FROM case_notes WHERE id=?', (nid,)).fetchone())

    return {'ok': True, 'id': nid, 'note': note_row}


def _delete_note_by_id(note_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM case_notes WHERE id=?', (note_id,)).fetchone()
        if not r:
            raise APIError(404, '办案纪要不存在')
        if u['role'] != 'admin' and r['author'] != u['display_name']:
            raise APIError(403, '仅记录人本人或管理员可删除该纪要')
        conn.execute('DELETE FROM case_notes WHERE id=?', (note_id,))
        audit_append(
            conn, u, 'note_delete', 'note', note_id, r['case_id'],
            f"删除办案纪要：{r['content'][:40]}",
            {'before': dict(r)}, ip,
        )
    return {'ok': True, 'id': note_id}


@app.delete('/api/notes/{note_id}')
def api_delete_note(note_id: int, request: Request) -> Dict[str, Any]:
    return _delete_note_by_id(note_id, request)


@app.delete('/api/cases/{case_id}/notes/{note_id}')
def api_delete_case_note(case_id: int, note_id: int, request: Request) -> Dict[str, Any]:
    return _delete_note_by_id(note_id, request)


# ================================================================ 4. 待办中心 (tasks) 与个人工作台 API
@app.get('/api/tasks')
def api_list_tasks(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    with db_session() as conn:
        where: List[str] = []
        args: List[Any] = []
        status = (q.get('status') or 'all').strip()
        if status in ('open', '待办'):
            where.append("t.status = '待办'")
        elif status in ('done', '已完成'):
            where.append("t.status = '已完成'")

        if q.get('owner'):
            where.append('t.owner = ?')
            args.append(q['owner'].strip())
        if q.get('priority'):
            where.append('t.priority = ?')
            args.append(q['priority'].strip())
        if q.get('case_id') and str(q['case_id']).isdigit():
            where.append('t.case_id = ?')
            args.append(int(q['case_id']))
        kw = (q.get('q') or q.get('search') or '').strip()
        if kw:
            like = f'%{kw}%'
            where.append('(t.title LIKE ? OR t.note LIKE ? OR c.case_no LIKE ? OR c.plaintiff LIKE ? OR c.defendant LIKE ?)')
            args.extend([like] * 5)

        clause = (' WHERE ' + ' AND '.join(where)) if where else ''
        rows = conn.execute(
            'SELECT t.*, c.case_no, c.case_type, c.cause, c.plaintiff, c.defendant, c.status AS case_status '
            'FROM tasks t LEFT JOIN cases c ON c.id=t.case_id' + clause +
            " ORDER BY (t.status = '已完成') ASC, (t.due_date IS NULL OR t.due_date = '') ASC, t.due_date ASC, t.id DESC LIMIT 500",
            args,
        ).fetchall()

        today_str = dt.date.today().isoformat()
        out = []
        for r in rows:
            d = dict(r)
            d['priority'] = d.get('priority') or '中'
            d['overdue'] = bool(r['due_date'] and r['status'] == '待办' and r['due_date'] < today_str)
            d['today'] = bool(r['due_date'] and r['due_date'] == today_str)
            out.append(d)

        open_n = conn.execute("SELECT COUNT(*) c FROM tasks WHERE status='待办'").fetchone()['c']
        done_n = conn.execute("SELECT COUNT(*) c FROM tasks WHERE status='已完成'").fetchone()['c']
        overdue_n = conn.execute(
            "SELECT COUNT(*) c FROM tasks WHERE status='待办' AND due_date IS NOT NULL AND due_date != '' AND due_date < ?",
            (today_str,),
        ).fetchone()['c']
        today_n = conn.execute(
            "SELECT COUNT(*) c FROM tasks WHERE status='待办' AND due_date = ?",
            (today_str,),
        ).fetchone()['c']

        return {
            'rows': out,
            'open': open_n,
            'done': done_n,
            'overdue': overdue_n,
            'today': today_n,
        }


@app.post('/api/tasks', status_code=201)
async def api_create_task(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    title = (body.get('title') or '').strip()
    if not title:
        raise APIError(422, '请填写待办事项标题')

    raw_cid = body.get('case_id')
    cid = int(raw_cid) if raw_cid not in (None, '', 0, '0') and str(raw_cid).isdigit() else None
    priority = clean_field(body.get('priority'), 'priority') or '中'
    kind = clean_field(body.get('kind'), 'kind')
    due_date = clean_field(body.get('due_date'), 'due_date')
    owner = (body.get('owner') or u['display_name']).strip()
    note = clean_field(body.get('note'), 'note')
    ip = client_ip(request)

    with db_session(write=True) as conn:
        if cid and not conn.execute('SELECT 1 FROM cases WHERE id=?', (cid,)).fetchone():
            raise APIError(422, '关联案件不存在')
        ts = now_iso()
        cur = conn.execute(
            'INSERT INTO tasks (case_id,title,kind,priority,due_date,owner,status,note,created_at,created_by) '
            'VALUES (?,?,?,?,?,?,?,?,?,?)',
            (cid, title, kind, priority, due_date, owner, '待办', note, ts, u['display_name']),
        )
        tid = cur.lastrowid
        audit_append(
            conn, u, 'task_create', 'task', tid, cid,
            f'新增待办：{title}',
            {'due_date': due_date, 'owner': owner, 'priority': priority, 'case_id': cid},
            ip,
        )
        task_row = dict(conn.execute('SELECT * FROM tasks WHERE id=?', (tid,)).fetchone())

    return {'ok': True, 'id': tid, 'task': task_row}


@app.put('/api/tasks/{task_id}')
async def api_update_task(task_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not r:
            raise APIError(404, '待办事项不存在')

        fields: Dict[str, Any] = {}
        for k in ('title', 'due_date', 'owner', 'status', 'note', 'kind', 'priority', 'case_id'):
            if k not in body:
                continue
            val = body.get(k)
            if k == 'case_id':
                cid = int(val) if val not in (None, '', 0, '0') and str(val).isdigit() else None
                if cid and not conn.execute('SELECT 1 FROM cases WHERE id=?', (cid,)).fetchone():
                    raise APIError(422, '关联案件不存在')
                fields[k] = cid
            elif k == 'status':
                if val in (True, 'done', '已完成'):
                    fields[k] = '已完成'
                elif val in (False, 'open', '待办'):
                    fields[k] = '待办'
                else:
                    fields[k] = clean_field(val, k) or '待办'
            else:
                fields[k] = clean_field(val, k)

        if 'done' in body and 'status' not in fields:
            fields['status'] = '已完成' if body['done'] else '待办'

        if 'title' in fields and not fields['title']:
            raise APIError(422, '待办标题不能为空')

        if not fields:
            return {'ok': True, 'unchanged': True}

        diff = {k: {'from': r[k], 'to': v} for k, v in fields.items() if r[k] != v}
        if not diff:
            return {'ok': True, 'unchanged': True}

        if fields.get('status') == '已完成':
            fields['done_at'] = now_iso()
            fields['done_by'] = u['display_name']
        elif fields.get('status') == '待办':
            fields['done_at'] = None
            fields['done_by'] = None

        sets = ', '.join(f'{k}=?' for k in fields)
        conn.execute(f'UPDATE tasks SET {sets} WHERE id=?', list(fields.values()) + [task_id])
        action = 'task_done' if fields.get('status') == '已完成' else 'task_update'
        audit_append(
            conn, u, action, 'task', task_id, fields.get('case_id', r['case_id']),
            f"{'完成' if action == 'task_done' else '修改'}待办：{fields.get('title') or r['title']}",
            diff, ip,
        )
        updated = dict(conn.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone())

    return {'ok': True, 'id': task_id, 'task': updated}


@app.delete('/api/tasks/{task_id}')
def api_delete_task(task_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not r:
            raise APIError(404, '待办事项不存在')
        conn.execute('DELETE FROM tasks WHERE id=?', (task_id,))
        audit_append(
            conn, u, 'task_delete', 'task', task_id, r['case_id'],
            f"删除待办：{r['title']}",
            {'before': dict(r)}, ip,
        )
    return {'ok': True, 'id': task_id}


@app.get('/api/my-work')
def api_my_work(request: Request) -> Dict[str, Any]:
    u = require_user(request)
    today = dt.date.today().isoformat()
    week = (dt.date.today() + dt.timedelta(days=7)).isoformat()
    two_weeks = (dt.date.today() + dt.timedelta(days=14)).isoformat()
    mine = u['display_name']

    with db_session() as conn:
        def one(sql: str, args: tuple = ()) -> int:
            return conn.execute(sql, args).fetchone()[0] or 0

        return {
            'tasks_open': one("SELECT COUNT(*) FROM tasks WHERE status='待办'"),
            'tasks_overdue': one(
                "SELECT COUNT(*) FROM tasks WHERE status='待办' AND due_date IS NOT NULL AND due_date != '' AND due_date < ?",
                (today,),
            ),
            'tasks_today': one("SELECT COUNT(*) FROM tasks WHERE status='待办' AND due_date = ?", (today,)),
            'tasks_mine': one("SELECT COUNT(*) FROM tasks WHERE status='待办' AND owner = ?", (mine,)),
            'my_cases': one("SELECT COUNT(*) FROM cases WHERE owner = ? AND status='进行中'", (mine,)),
            'my_hearing_week': one(
                'SELECT COUNT(*) FROM cases WHERE owner=? AND status=? AND hearing_date BETWEEN ? AND ?',
                (mine, OPEN_STATUS, today, week),
            ),
            'my_overdue': one(
                "SELECT COUNT(*) FROM cases WHERE owner=? AND status=? AND hearing_date IS NOT NULL AND hearing_date != '' AND hearing_date < ?",
                (mine, OPEN_STATUS, today),
            ),
            'my_case_list': [
                dict(r) for r in conn.execute(
                    'SELECT id,case_no,case_type,plaintiff,defendant,stage,hearing_date,priority,version FROM cases '
                    "WHERE owner=? AND status=? ORDER BY (hearing_date IS NULL OR hearing_date='') ASC, hearing_date ASC LIMIT 8",
                    (mine, OPEN_STATUS),
                )
            ],
            'hearing_week': one(
                "SELECT COUNT(*) FROM cases WHERE status='进行中' AND hearing_date BETWEEN ? AND ?",
                (today, week),
            ),
            'hearing_14d': one(
                "SELECT COUNT(*) FROM cases WHERE status='进行中' AND hearing_date BETWEEN ? AND ?",
                (today, two_weeks),
            ),
        }


# ================================================================ 5. 数据分析统计与开庭日历 API
@app.get('/api/stats')
def api_stats(request: Request) -> Dict[str, Any]:
    """统计以「案件」为单位（同序号多程序归并），同时输出程序级、月度趋势、诉讼地位胜败结构与负荷风险指标。"""
    require_user(request)
    q = dict(request.query_params)
    q_sig = tuple(sorted((k, str(v)) for k, v in q.items() if v not in (None, '')))
    return cached_api_compute(('stats', q_sig), lambda: _compute_case_stats_inner(q))


def _compute_case_stats_inner(q: Dict[str, Any]) -> Dict[str, Any]:

    with db_session() as conn:
        today = dt.date.today()
        rows = [
            dict(r) for r in conn.execute(
                'SELECT id,legacy_no,case_no,case_type,cause,stage,status,role,authority,court_level,region,'
                'dept,handler,owner,priority,claim_amount,award_amount,award_ratio,received_date,'
                'hearing_date,closed_date,year,plaintiff,defendant,result,exclude_amount_stats FROM cases'
            )
        ]

        # 多维联动过滤
        year_f = (q.get('year') or '').strip()
        if year_f:
            rows = [r for r in rows if str(r['year']) == year_f]
        status_f = (q.get('status') or '').strip()
        if status_f == 'active':
            rows = [r for r in rows if r['status'] == OPEN_STATUS]
        elif status_f == 'closed':
            rows = [r for r in rows if r['status'] in ('已结案', '已结束')]
        elif status_f:
            rows = [r for r in rows if r['status'] == status_f]

        dept_f = (q.get('dept') or '').strip()
        if dept_f:
            rows = [r for r in rows if (r['dept'] or '未填写') == dept_f]
        type_f = (q.get('type') or q.get('case_type') or '').strip()
        if type_f:
            rows = [r for r in rows if (r['case_type'] or '未填写') == type_f]
        role_f = (q.get('role') or '').strip()
        if role_f:
            rows = [r for r in rows if (r['role'] or '未填写') == role_f]
        owner_f = (q.get('owner') or '').strip()
        if owner_f:
            rows = [r for r in rows if (r['owner'] or '未指派') == owner_f]

        procs = len(rows)

        def parse_date(d: Optional[str]) -> Optional[dt.date]:
            try:
                return dt.date.fromisoformat(d[:10]) if d else None
            except ValueError:
                return None

        # 按序号归并为案件（序号 = 案件，行 = 程序）
        buckets: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            key = f"L{r['legacy_no']}" if r['legacy_no'] else f"I{r['id']}"
            buckets.setdefault(key, []).append(r)

        cases: List[Dict[str, Any]] = []
        for rs in buckets.values():
            rs.sort(key=lambda x: x['id'])
            last = rs[-1]

            def pick(col: str) -> Any:
                for x in reversed(rs):
                    if x[col] not in (None, ''):
                        return x[col]
                return None

            yrs = [x['year'] for x in rs if x['year']]
            excl_amt = any(bool(x.get('exclude_amount_stats')) for x in rs)
            raw_claim = pick('claim_amount')
            raw_award = pick('award_amount')
            raw_ratio = pick('award_ratio')
            cases.append({
                'id': last['id'],
                'legacy_no': last['legacy_no'],
                'case_no': pick('case_no'),
                'case_type': pick('case_type'),
                'stage': last['stage'],
                'status': last['status'],
                'role': pick('role'),
                'authority': pick('authority'),
                'court_level': pick('court_level'),
                'region': pick('region'),
                'dept': pick('dept'),
                'handler': pick('handler'),
                'owner': pick('owner'),
                'priority': pick('priority'),
                'result': pick('result'),
                'exclude_amount_stats': 1 if excl_amt else 0,
                'raw_claim_amount': raw_claim,
                'claim_amount': None if excl_amt else raw_claim,
                'award_amount': None if excl_amt else raw_award,
                'award_ratio': None if excl_amt else raw_ratio,
                'received_date': next((x['received_date'] for x in rs if x['received_date']), None),
                'closed_date': next((x['closed_date'] for x in reversed(rs) if x['closed_date']), None),
                'hearing_date': next((x['hearing_date'] for x in reversed(rs) if x['hearing_date']), None),
                'year': min(yrs) if yrs else None,
                'stages': len(rs),
            })

        total = len(cases)

        def group(key: str, limit: int = 30, source: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
            cnt: Dict[str, int] = {}
            for r in (source if source is not None else cases):
                k = r[key] or '未填写'
                cnt[k] = cnt.get(k, 0) + 1
            return [{'k': k, 'n': v} for k, v in sorted(cnt.items(), key=lambda x: -x[1])[:limit]]

        def agg(subset: List[Dict[str, Any]]) -> Dict[str, Any]:
            return {
                'claim': round(sum(r['claim_amount'] or 0 for r in subset), 2),
                'award': round(sum(r['award_amount'] or 0 for r in subset), 2),
                'n': len(subset),
            }

        closed = [c for c in cases if c['status'] in ('已结案', '已结束')]
        active = [c for c in cases if c['status'] == OPEN_STATUS]

        durations: List[int] = []
        for c in closed:
            a, b = parse_date(c['received_date']), parse_date(c['closed_date'])
            if a and b and b >= a:
                durations.append((b - a).days)
        durations.sort()

        def median(xs: List[int]) -> Optional[float]:
            if not xs:
                return None
            n = len(xs)
            return xs[n // 2] if n % 2 else round((xs[n // 2 - 1] + xs[n // 2]) / 2, 1)

        active_ages: List[int] = []
        for c in active:
            a = parse_date(c['received_date'])
            if a:
                active_ages.append((today - a).days)

        # 年度趋势
        years: Dict[int, Dict[str, Any]] = {}
        for c in cases:
            y = c['year']
            if not y:
                continue
            d = years.setdefault(y, {'year': y, 'n': 0, 'claim': 0.0, 'award': 0.0, 'closed': 0, 'active': 0})
            d['n'] += 1
            d['claim'] += c['claim_amount'] or 0
            d['award'] += c['award_amount'] or 0
            if c['status'] in ('已结案', '已结束'):
                d['closed'] += 1
            elif c['status'] == OPEN_STATUS:
                d['active'] += 1
        year_list = [
            {
                'year': y,
                'n': years[y]['n'],
                'active': years[y]['active'],
                'closed': years[y]['closed'],
                'claim': round(years[y]['claim'], 2),
                'award': round(years[y]['award'], 2),
                'close_rate': round(years[y]['closed'] / years[y]['n'], 4) if years[y]['n'] else 0,
            }
            for y in sorted(years)
        ]

        # 月度收结案趋势
        monthly_map: Dict[str, Dict[str, Any]] = {}
        for c in cases:
            rd = c['received_date']
            if rd and len(rd) >= 7:
                ym = rd[:7]
                m = monthly_map.setdefault(ym, {'month': ym, 'received': 0, 'closed': 0, 'claim': 0.0, 'award': 0.0})
                m['received'] += 1
                m['claim'] += c['claim_amount'] or 0
            cd = c['closed_date']
            if cd and len(cd) >= 7 and c['status'] in ('已结案', '已结束'):
                ym = cd[:7]
                m = monthly_map.setdefault(ym, {'month': ym, 'received': 0, 'closed': 0, 'claim': 0.0, 'award': 0.0})
                m['closed'] += 1
                m['award'] += c['award_amount'] or 0
        monthly_list = [
            {
                'month': k,
                'received': v['received'],
                'closed': v['closed'],
                'claim': round(v['claim'], 2),
                'award': round(v['award'], 2),
            }
            for k, v in sorted(monthly_map.items())
        ][-24:]

        ratios = [
            c['award_ratio'] for c in closed
            if c['claim_amount'] and c['claim_amount'] > 0 and c['award_ratio'] is not None
        ]
        avg_ratio = round(sum(ratios) / len(ratios), 4) if ratios else None

        buckets5 = [
            {'k': '0%', 'n': 0}, {'k': '1–25%', 'n': 0}, {'k': '26–50%', 'n': 0},
            {'k': '51–75%', 'n': 0}, {'k': '76–99%', 'n': 0}, {'k': '100%', 'n': 0},
        ]
        for v in ratios:
            if v <= 0:
                buckets5[0]['n'] += 1
            elif v <= 0.25:
                buckets5[1]['n'] += 1
            elif v <= 0.5:
                buckets5[2]['n'] += 1
            elif v <= 0.75:
                buckets5[3]['n'] += 1
            elif v < 1:
                buckets5[4]['n'] += 1
            else:
                buckets5[5]['n'] += 1

        type_rows: Dict[str, Dict[str, Any]] = {}
        for c in cases:
            k = c['case_type'] or '未填写'
            d = type_rows.setdefault(
                k, {'k': k, 'n': 0, 'claim': 0.0, 'award': 0.0, 'active': 0, 'closed': 0, 'ratios': [], 'durs': []}
            )
            d['n'] += 1
            d['claim'] += c['claim_amount'] or 0
            d['award'] += c['award_amount'] or 0
            if c['status'] == OPEN_STATUS:
                d['active'] += 1
            if c['status'] in ('已结案', '已结束'):
                d['closed'] += 1
                if c['claim_amount'] and c['claim_amount'] > 0 and c['award_ratio'] is not None:
                    d['ratios'].append(c['award_ratio'])
                a, b = parse_date(c['received_date']), parse_date(c['closed_date'])
                if a and b and b >= a:
                    d['durs'].append((b - a).days)
        type_metrics = [
            {
                'k': d['k'],
                'n': d['n'],
                'active': d['active'],
                'closed': d['closed'],
                'claim': round(d['claim'], 2),
                'award': round(d['award'], 2),
                'avg_ratio': round(sum(d['ratios']) / len(d['ratios']), 4) if d['ratios'] else None,
                'median_days': median(sorted(d['durs'])),
            }
            for d in sorted(type_rows.values(), key=lambda x: -x['n'])
        ]

        amt_buckets = [
            {'k': '未载明', 'n': 0}, {'k': '≤1 万', 'n': 0}, {'k': '1–10 万', 'n': 0},
            {'k': '10–50 万', 'n': 0}, {'k': '50–100 万', 'n': 0}, {'k': '>100 万', 'n': 0},
        ]
        for c in cases:
            if c.get('exclude_amount_stats'):
                continue
            v = c['claim_amount']
            if v is None:
                amt_buckets[0]['n'] += 1
            elif v <= 10000:
                amt_buckets[1]['n'] += 1
            elif v <= 100000:
                amt_buckets[2]['n'] += 1
            elif v <= 500000:
                amt_buckets[3]['n'] += 1
            elif v <= 1000000:
                amt_buckets[4]['n'] += 1
            else:
                amt_buckets[5]['n'] += 1

        age_buckets = [
            {'k': '≤90 天', 'n': 0}, {'k': '91–180 天', 'n': 0},
            {'k': '181–365 天', 'n': 0}, {'k': '>365 天', 'n': 0},
        ]
        for a in active_ages:
            if a <= 90:
                age_buckets[0]['n'] += 1
            elif a <= 180:
                age_buckets[1]['n'] += 1
            elif a <= 365:
                age_buckets[2]['n'] += 1
            else:
                age_buckets[3]['n'] += 1

        top_types = [t['k'] for t in type_metrics[:4] if t['k'] != '未填写']
        matrix = []
        for y in [x['year'] for x in year_list]:
            line: Dict[str, Any] = {'year': y, 'parts': []}
            for t in top_types:
                line['parts'].append({'k': t, 'n': sum(1 for c in cases if c['year'] == y and (c['case_type'] or '未填写') == t)})
            line['parts'].append({'k': '其他', 'n': sum(1 for c in cases if c['year'] == y and (c['case_type'] or '未填写') not in top_types)})
            matrix.append(line)

        external = sum(1 for c in cases if (c['handler'] or '') in ('委外办理', '律师办理'))
        handler_share = round(external / total, 4) if total else None

        # 诉讼地位与结果分类分析
        def side(c: Dict[str, Any]) -> str:
            r = c['role'] or ''
            if any(k in r for k in ('被告', '被申请人', '被执行人', '被上诉人')):
                return 'def'
            if any(k in r for k in ('原告', '申请人', '申请执行人', '上诉人')):
                return 'off'
            return 'other'

        def classify_result(c: Dict[str, Any]) -> str:
            if c['status'] == OPEN_STATUS:
                return '进行中'
            res_txt = str(c.get('result') or '')
            if any(k in res_txt for k in ('调解', '和解')):
                return '调解/和解'
            if '撤诉' in res_txt or '撤回' in res_txt:
                return '撤诉/撤回'
            s = side(c)
            ratio = c.get('award_ratio')
            if s == 'off':
                if any(k in res_txt for k in ('胜诉', '支持')) or (ratio is not None and ratio >= 0.5):
                    return '胜诉/支持'
                if '驳回' in res_txt or (ratio is not None and ratio == 0):
                    return '驳回/败诉'
            elif s == 'def':
                if '驳回' in res_txt or (ratio is not None and ratio <= 0.3):
                    return '胜诉/减损'
                if ratio is not None and ratio >= 0.8:
                    return '败诉/赔付'
            return '已结其他'

        role_outcomes_map: Dict[str, Dict[str, Any]] = {}
        for c in cases:
            rk = c['role'] or '未填写'
            ro = role_outcomes_map.setdefault(rk, {
                'role': rk, 'side': side(c), 'n': 0, 'active': 0, 'closed': 0,
                'claim': 0.0, 'award': 0.0, 'outcomes': {},
            })
            ro['n'] += 1
            ro['claim'] += c['claim_amount'] or 0
            ro['award'] += c['award_amount'] or 0
            if c['status'] == OPEN_STATUS:
                ro['active'] += 1
            elif c['status'] in ('已结案', '已结束'):
                ro['closed'] += 1
            cat = classify_result(c)
            ro['outcomes'][cat] = ro['outcomes'].get(cat, 0) + 1
        role_outcomes = [
            {
                **v,
                'claim': round(v['claim'], 2),
                'award': round(v['award'], 2),
                'saved': round(max((v['claim'] - v['award']) if v['side'] == 'def' else v['award'], 0), 2),
            }
            for v in sorted(role_outcomes_map.values(), key=lambda x: -x['n'])
        ]

        def money_block(subset: List[Dict[str, Any]]) -> Dict[str, Any]:
            claim = sum(c['claim_amount'] for c in subset if c['claim_amount'] is not None)
            award = sum(c['award_amount'] for c in subset if c['award_amount'] is not None)
            both = [c for c in subset if c['claim_amount'] is not None and c['award_amount'] is not None]
            b_claim = sum(c['claim_amount'] for c in both)
            b_award = sum(c['award_amount'] for c in both)
            return {
                'n': len(subset),
                'claim': round(claim, 2),
                'award': round(award, 2),
                'gap': round(b_claim - b_award, 2),
                'both_n': len(both),
                'both_claim': round(b_claim, 2),
                'both_award': round(b_award, 2),
                'ratio': round(b_award / b_claim, 4) if b_claim else None,
            }

        defensive = [c for c in cases if side(c) == 'def']
        offensive = [c for c in cases if side(c) == 'off']
        outcome = {
            'def': money_block(defensive),
            'off': money_block(offensive),
            'other_n': total - len(defensive) - len(offensive),
            'full': sum(1 for v in ratios if v >= 0.999),
            'zero': sum(1 for v in ratios if v <= 0),
            'half_plus': sum(1 for v in ratios if v >= 0.5),
            'ratio_n': len(ratios),
        }
        workload = {
            'procs': procs,
            'hearings': sum(1 for r in rows if r['hearing_date']),
            'departments': len({c['dept'] for c in cases if c['dept']}),
            'handlers': len({c['handler'] for c in cases if c['handler']}),
            'owners': len({c['owner'] for c in cases if c['owner']}),
        }

        overdue = [c for c in active if parse_date(c['hearing_date']) and parse_date(c['hearing_date']) < today]
        overdue_by_type: Dict[str, int] = {}
        for c in overdue:
            k = c['case_type'] or '未填写'
            overdue_by_type[k] = overdue_by_type.get(k, 0) + 1

        yoy = None
        if len(year_list) >= 2:
            last_y, prev_y = year_list[-1], year_list[-2]
            if prev_y['n']:
                yoy = {
                    'year': last_y['year'], 'prev': prev_y['year'],
                    'cur_n': last_y['n'], 'prev_n': prev_y['n'],
                    'rate': round((last_y['n'] - prev_y['n']) / prev_y['n'], 4),
                }

        gaps = {
            'case_no': sum(1 for c in cases if not c['case_no']),
            'case_type': sum(1 for c in cases if not c['case_type']),
            'authority': sum(1 for c in cases if not c['authority']),
            'status': sum(1 for c in cases if not c['status']),
            'received_date': sum(1 for c in cases if not c['received_date']),
            'owner': sum(1 for c in active if not c['owner']),
            'region': sum(1 for c in cases if (c['region'] or '') in ('', '未填写', '待核实')),
            'court_level': sum(1 for c in cases if (c['court_level'] or '') in ('', '未填写', '待核实')),
        }
        unassigned = sum(1 for c in active if not c['owner'])
        aug2026_closed_cases = [c for c in closed if case_owner_tier(c) == 'aug2026_closed']
        aug2026_closed_unowned = sum(1 for c in aug2026_closed_cases if not c['owner'])
        hist_closed_unowned = sum(1 for c in closed if case_owner_tier(c) == 'historical_closed' and not c['owner'])
        incomplete = sum(1 for c in cases if not c['case_no'] or not c['case_type'] or not c['authority'])
        amt_bad = {
            'zero_award': sum(1 for c in closed if (c['claim_amount'] or 0) > 0 and not (c['award_amount'] or 0)),
            'no_claim': sum(1 for c in closed if (c['award_amount'] or 0) > 0 and not (c['claim_amount'] or 0)),
        }
        amt_bad['total'] = amt_bad['zero_award'] + amt_bad['no_claim']
        stub_count = sum(1 for c in cases if not any([c['case_no'], c['case_type']]))

        multi_groups = conn.execute(
            'SELECT COUNT(*) c FROM (SELECT legacy_no FROM cases WHERE legacy_no IS NOT NULL '
            'GROUP BY legacy_no HAVING COUNT(*) > 1)'
        ).fetchone()['c']
        multi_cases = sum(1 for c in cases if c['stages'] > 1)

        hearings = [
            dict(r) for r in conn.execute(
                'SELECT id,case_no,case_type,stage,status,plaintiff,defendant,authority,hearing_date,owner,role,priority '
                'FROM cases WHERE status = ? AND hearing_date IS NOT NULL AND hearing_date >= ? '
                'ORDER BY hearing_date ASC LIMIT 16',
                (OPEN_STATUS, today.isoformat()),
            )
        ]
        overdue_list = [
            {
                'id': c['id'], 'case_no': c['case_no'], 'case_type': c['case_type'],
                'authority': c['authority'], 'hearing_date': c['hearing_date'], 'owner': c['owner'],
            }
            for c in overdue
        ]
        recent_changes = [
            dict(r) for r in conn.execute(
                "SELECT id,ts,actor_name,action,entity,case_id,summary FROM audit_log "
                "ORDER BY id DESC LIMIT 12"
            )
        ]

        close_rate_years = [
            {
                'year': y['year'], 'n': y['n'], 'closed': y['closed'],
                'rate': round(y['closed'] / y['n'], 4) if y['n'] else None,
            }
            for y in year_list
        ]

        duration_buckets = [
            {'k': '≤90 天', 'n': 0}, {'k': '91–180 天', 'n': 0},
            {'k': '181–365 天', 'n': 0}, {'k': '>365 天', 'n': 0},
        ]
        for d in durations:
            if d <= 90:
                duration_buckets[0]['n'] += 1
            elif d <= 180:
                duration_buckets[1]['n'] += 1
            elif d <= 365:
                duration_buckets[2]['n'] += 1
            else:
                duration_buckets[3]['n'] += 1

        overdue_ids = {c['id'] for c in overdue}

        def load_metrics(key_fn, empty_label: str = '未填写', limit: int = 16) -> List[Dict[str, Any]]:
            rows_by_key: Dict[str, Dict[str, Any]] = {}
            for c in cases:
                k = key_fn(c) or empty_label
                d = rows_by_key.setdefault(
                    k, {'k': k, 'n': 0, 'active': 0, 'closed': 0, 'durs': [], 'claim': 0.0, 'award': 0.0, 'overdue': 0}
                )
                d['n'] += 1
                d['claim'] += c['claim_amount'] or 0
                d['award'] += c['award_amount'] or 0
                if c['status'] == OPEN_STATUS:
                    d['active'] += 1
                if c['status'] in ('已结案', '已结束'):
                    d['closed'] += 1
                    a, b = parse_date(c['received_date']), parse_date(c['closed_date'])
                    if a and b and b >= a:
                        d['durs'].append((b - a).days)
                if c['id'] in overdue_ids:
                    d['overdue'] += 1
            out = [
                {
                    'k': d['k'],
                    'n': d['n'],
                    'active': d['active'],
                    'closed': d['closed'],
                    'claim': round(d['claim'], 2),
                    'award': round(d['award'], 2),
                    'overdue': d['overdue'],
                    'median_days': median(sorted(d['durs'])),
                    'close_rate': round(d['closed'] / d['n'], 4) if d['n'] else None,
                }
                for d in rows_by_key.values()
            ]
            out.sort(key=lambda x: (-x['active'], -x['n']))
            return out[:limit]

        owner_metrics = load_metrics(lambda c: c['owner'], '未指派', 20)
        dept_metrics = load_metrics(lambda c: c['dept'], '未填写', 20)

        type_shift, type_shift_meta = [], None
        if len(year_list) >= 2:
            cur_y, prev_y = year_list[-1]['year'], year_list[-2]['year']
            cnt: Dict[tuple, int] = {}
            for c in cases:
                key = (c['year'], c['case_type'] or '未填写')
                cnt[key] = cnt.get(key, 0) + 1
            cur_n, prev_n = year_list[-1]['n'], year_list[-2]['n']
            for k in sorted({c['case_type'] or '未填写' for c in cases}, key=lambda x: -cnt.get((cur_y, x), 0)):
                cur_c = cnt.get((cur_y, k), 0)
                prev_c = cnt.get((prev_y, k), 0)
                cs = cur_c / cur_n if cur_n else 0
                ps = prev_c / prev_n if prev_n else 0
                type_shift.append({
                    'k': k, 'cur': cur_c, 'prev': prev_c,
                    'cur_share': round(cs, 4), 'prev_share': round(ps, 4),
                    'pp': round((cs - ps) * 100, 1),
                })
            type_shift = [t for t in type_shift if t['cur'] or t['prev']][:10]
            type_shift_meta = {'cur_year': cur_y, 'prev_year': prev_y, 'cur_n': cur_n, 'prev_n': prev_n}

        cur_year_num = today.year
        this_year_new = sum(1 for c in cases if c['year'] == cur_year_num)
        hearing_soon_7d = sum(
            1 for c in active if parse_date(c['hearing_date']) and 0 <= (parse_date(c['hearing_date']) - today).days <= 7
        )
        hearing_soon_14d = sum(
            1 for c in active if parse_date(c['hearing_date']) and 0 <= (parse_date(c['hearing_date']) - today).days <= 14
        )

        return {
            'total': total,
            'procs': procs,
            'active_count': len(active),
            'closed_count': len(closed),
            'close_rate': round(len(closed) / total, 4) if total else 0,
            'this_year_new': this_year_new,
            'multi_cases': multi_cases,
            'filtered': {'year': year_f or None, 'status': status_f or None, 'dept': dept_f or None, 'type': type_f or None, 'role': role_f or None},
            'by_status': group('status'),
            'by_type': group('case_type'),
            'by_stage': group('stage', source=rows),
            'by_handler': group('handler'),
            'by_dept': group('dept', 20),
            'by_role': group('role', 16),
            'by_court': group('authority', 12),
            'by_owner': group('owner', 20),
            'by_priority': group('priority', 6),
            'by_court_level': group('court_level', 10),
            'by_region': group('region', 20),
            'years': year_list,
            'monthly': monthly_list,
            'closed_years': {str(r['year']): r['closed'] for r in year_list},
            'matrix': matrix,
            'type_metrics': type_metrics,
            'role_outcomes': role_outcomes,
            'excluded_amount_count': sum(1 for c in cases if c.get('exclude_amount_stats')),
            'amounts': {
                'overall': agg([c for c in cases if not c.get('exclude_amount_stats')]),
                'closed': agg([c for c in closed if not c.get('exclude_amount_stats')]),
                'active': agg([c for c in active if not c.get('exclude_amount_stats')]),
                'avg_ratio': avg_ratio,
                'ratio_n': len(ratios),
                'excluded_count': sum(1 for c in cases if c.get('exclude_amount_stats')),
            },
            'ratio_buckets': buckets5,
            'amount_buckets': amt_buckets,
            'age_buckets': age_buckets,
            'duration': {
                'n': len(durations),
                'avg': round(sum(durations) / len(durations), 1) if durations else None,
                'median': median(durations),
                'p90': durations[int(len(durations) * 0.9)] if durations else None,
            },
            'active_age': {
                'n': len(active_ages),
                'avg': round(sum(active_ages) / len(active_ages), 1) if active_ages else None,
                'median': median(sorted(active_ages)),
                'over365': sum(1 for a in active_ages if a > 365),
            },
            'close_rate_years': close_rate_years,
            'duration_buckets': duration_buckets,
            'owner_metrics': owner_metrics,
            'dept_metrics': dept_metrics,
            'type_shift': type_shift,
            'type_shift_meta': type_shift_meta,
            'handler_share': handler_share,
            'outcome': outcome,
            'workload': workload,
            'overdue_by_type': [{'k': k, 'n': v} for k, v in sorted(overdue_by_type.items(), key=lambda x: -x[1])],
            'yoy': yoy,
            'hearings': hearings,
            'overdue': overdue_list,
            'hearing_soon': hearing_soon_7d,
            'hearing_14d': hearing_soon_14d,
            'upcoming_14d_hearings': hearing_soon_14d,
            'unassigned': unassigned,
            'owner_policy': get_owner_policy(conn),
            'aug2026_closed_total': len(aug2026_closed_cases),
            'aug2026_closed_unowned': aug2026_closed_unowned,
            'hist_closed_unowned': hist_closed_unowned,
            'amount_anomaly': amt_bad,
            'gaps': gaps,
            'incomplete': incomplete,
            'stubs': stub_count,
            'multi_groups': multi_groups,
            'recent_changes': recent_changes,
            'today': today.isoformat(),
        }


def _query_calendar(q: Dict[str, Any]) -> Dict[str, Any]:
    today = dt.date.today()
    month = (q.get('month') or today.strftime('%Y-%m')).strip()
    start_q = (q.get('start') or q.get('from') or '').strip()
    end_q = (q.get('end') or q.get('to') or '').strip()

    if start_q and end_q:
        where_sql = 'hearing_date >= ? AND hearing_date <= ?'
        where_args: tuple = (start_q, end_q)
        task_where = 't.due_date >= ? AND t.due_date <= ?'
        task_args: tuple = (start_q, end_q)
    else:
        if not re.match(r'^\d{4}-\d{2}$', month):
            raise APIError(400, '月份格式应为 YYYY-MM')
        where_sql = 'hearing_date LIKE ?'
        where_args = (month + '%',)
        task_where = 't.due_date LIKE ?'
        task_args = (month + '%',)

    with db_session() as conn:
        rows = [
            dict(r) for r in conn.execute(
                'SELECT id,legacy_no,case_no,case_type,cause,stage,status,role,plaintiff,defendant,'
                'authority,hearing_date,hearing_note,owner,handler,priority,claim_amount,version '
                f'FROM cases WHERE {where_sql} ORDER BY hearing_date ASC, id ASC',
                where_args,
            )
        ]
        by_day: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            by_day.setdefault(r['hearing_date'], []).append(r)

        tasks = [
            dict(r) for r in conn.execute(
                'SELECT t.*, c.case_no, c.case_type, c.plaintiff, c.defendant '
                f'FROM tasks t LEFT JOIN cases c ON c.id=t.case_id WHERE {task_where} '
                'ORDER BY t.due_date ASC, t.id DESC',
                task_args,
            )
        ]
        tasks_by_day: Dict[str, List[Dict[str, Any]]] = {}
        for t in tasks:
            if t.get('due_date'):
                tasks_by_day.setdefault(t['due_date'], []).append(t)

        d30 = (today + dt.timedelta(days=30)).isoformat()
        upcoming_30d = [
            dict(r) for r in conn.execute(
                'SELECT id,legacy_no,case_no,case_type,cause,stage,status,role,plaintiff,defendant,'
                'authority,hearing_date,hearing_note,owner,handler,priority,claim_amount,version '
                'FROM cases WHERE hearing_date BETWEEN ? AND ? ORDER BY hearing_date ASC, id ASC',
                (today.isoformat(), d30),
            )
        ]

        active_cnt = sum(1 for r in rows if r['status'] == OPEN_STATUS)
        return {
            'month': month,
            'today': today.isoformat(),
            'days': by_day,
            'hearings': rows,
            'tasks': tasks,
            'tasks_by_day': tasks_by_day,
            'upcoming_30d': upcoming_30d,
            'count': len(rows),
            'active': active_cnt,
        }


@app.get('/api/calendar')
def api_calendar(request: Request) -> Dict[str, Any]:
    require_user(request)
    return _query_calendar(dict(request.query_params))


@app.get('/api/docket')
def api_docket(request: Request) -> Dict[str, Any]:
    require_user(request)
    return _query_calendar(dict(request.query_params))


# ================================================================ 6. 用户管理 API（仅管理员）
@app.get('/api/users')
def api_list_users(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    with db_session() as conn:
        rows = conn.execute(
            'SELECT id,username,display_name,role,active,created_at,last_login_at,must_change_pwd '
            'FROM users ORDER BY id ASC'
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d['role_label'] = ROLE_LABEL.get(r['role'], r['role'])
            d['must_change_pwd'] = int(r['must_change_pwd'] or 0) == 1
            out.append(d)
        return {'rows': out, 'role_label': ROLE_LABEL}


@app.post('/api/users', status_code=201)
async def api_create_user(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    name = (body.get('display_name') or body.get('name') or body.get('username') or '').strip()
    role = (body.get('role') or 'editor').strip()
    pw = str(body.get('password') or '').strip()

    if not name:
        raise APIError(422, '请填写成员姓名')
    username = clean_username(body.get('username') or '') or clean_username(name)
    if not valid_username(username):
        raise APIError(422, '登录账号需为 2–32 位中文、字母、数字或 _ . -')
    if role not in ROLE_LABEL:
        raise APIError(422, '角色不合法（可选：admin / editor / viewer）')
    if pw and len(pw) < 8:
        raise APIError(422, '初始口令至少 8 位')

    generated = not pw
    if generated:
        pw = gen_password()
    ph, salt = hash_password(pw)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        if conn.execute('SELECT 1 FROM users WHERE username=?', (username,)).fetchone():
            raise APIError(422, f'登录账号「{username}」已被占用，请调整账号名')
        ts = now_iso()
        cur = conn.execute(
            'INSERT INTO users (username,display_name,password_hash,salt,role,active,created_at,must_change_pwd) '
            'VALUES (?,?,?,?,?,1,?,1)',
            (username, name, ph, salt, role, ts),
        )
        uid = cur.lastrowid
        audit_append(
            conn, u, 'user_create', 'user', username, None,
            f'新增成员 {name}（账号：{username}，角色：{ROLE_LABEL[role]}）',
            {'role': role, 'display_name': name},
            ip,
        )

    return {
        'ok': True,
        'id': uid,
        'username': username,
        'display_name': name,
        'role': role,
        'role_label': ROLE_LABEL[role],
        'password': pw,
        'generated': generated,
    }


@app.post('/api/users/batch', status_code=201)
async def api_batch_users(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    raw_names = body.get('names') or []
    if isinstance(raw_names, str):
        raw_names = re.split(r'[\r\n,，;；、]+', raw_names)
    names = [str(x).strip() for x in raw_names if str(x).strip()]
    role = (body.get('role') or 'editor').strip()

    if not names:
        raise APIError(422, '请填写至少一位成员姓名')
    if len(names) > 60:
        raise APIError(422, '单次批量开户最多支持 60 个账号')
    if role not in ROLE_LABEL:
        raise APIError(422, '角色不合法')

    ip = client_ip(request)
    with db_session(write=True) as conn:
        created, skipped = [], []
        ts = now_iso()
        for name in names:
            if conn.execute('SELECT 1 FROM users WHERE display_name=?', (name,)).fetchone():
                skipped.append({'display_name': name, 'reason': '同名成员已存在'})
                continue
            acc = gen_username(conn, name)
            if not valid_username(acc):
                skipped.append({'display_name': name, 'reason': '姓名格式不合法（至少 2 个字符）'})
                continue
            pw = gen_password()
            ph, salt = hash_password(pw)
            cur = conn.execute(
                'INSERT INTO users (username,display_name,password_hash,salt,role,active,created_at,must_change_pwd) '
                'VALUES (?,?,?,?,?,1,?,1)',
                (acc, name, ph, salt, role, ts),
            )
            created.append({
                'id': cur.lastrowid,
                'display_name': name,
                'username': acc,
                'password': pw,
                'role': role,
                'role_label': ROLE_LABEL[role],
            })
        if created:
            audit_append(
                conn, u, 'user_create', 'user', 'batch', None,
                f"批量开户 {len(created)} 个：{'、'.join(c['display_name'] for c in created)}",
                {'count': len(created), 'role': role, 'accounts': [c['username'] for c in created]},
                ip,
            )

    return {'ok': True, 'created': created, 'skipped': skipped}


@app.put('/api/users/{user_id}')
async def api_update_user(user_id: int, request: Request) -> Dict[str, Any]:
    invalidate_auth_cache()
    u = require_user(request, ['admin'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
        if not r:
            raise APIError(404, '成员不存在')

        role = str(body.get('role', r['role'])).strip()
        active_raw = body.get('active', r['active'])
        active = 1 if active_raw in (1, True, '1', 'true') else 0
        name = str(body.get('display_name') or r['display_name']).strip()

        if role not in ROLE_LABEL:
            raise APIError(422, '角色不合法')
        if not name:
            raise APIError(422, '成员姓名不能为空')
        if r['id'] == u['id'] and (role != 'admin' or not active):
            raise APIError(422, '不能停用或降级当前正在登录的管理员账号')

        # 支持通过 PUT /api/users/{id} 重置密码
        reset_flag = bool(body.get('reset_password'))
        new_pw = str(body.get('password') or '').strip()
        generated_pw: Optional[str] = None
        if reset_flag or new_pw:
            if new_pw and len(new_pw) < 8:
                raise APIError(422, '重置口令至少 8 位')
            generated_pw = new_pw or gen_password()
            ph, salt = hash_password(generated_pw)
            conn.execute(
                'UPDATE users SET password_hash=?, salt=?, must_change_pwd=1 WHERE id=?',
                (ph, salt, user_id),
            )
            conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
            audit_append(
                conn, u, 'user_password', 'user', r['username'], None,
                f"重置成员 {name} 的登录口令", None, ip,
            )

        diff: Dict[str, Any] = {}
        for k, old_v, new_v in (
            ('role', r['role'], role),
            ('active', int(r['active']), active),
            ('display_name', r['display_name'], name),
        ):
            if old_v != new_v:
                diff[k] = {'from': old_v, 'to': new_v}

        if diff:
            conn.execute(
                'UPDATE users SET role=?, active=?, display_name=? WHERE id=?',
                (role, active, name, user_id),
            )
            if r['display_name'] != name:
                # 同步案件和待办中的原姓名? 保守起见保留历史或仅更新用户表（与原系统一致）
                pass
            if not active:
                conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
            audit_append(
                conn, u, 'user_update', 'user', r['username'], None,
                f'修改成员 {name}', diff, ip,
            )

        if not diff and not generated_pw:
            return {'ok': True, 'unchanged': True}

        resp: Dict[str, Any] = {'ok': True, 'id': user_id}
        if generated_pw:
            resp['password'] = generated_pw
            resp['generated'] = not bool(new_pw)
        return resp


async def _handle_reset_user_password(user_id: int, request: Request) -> Dict[str, Any]:
    invalidate_auth_cache()
    u = require_user(request, ['admin'])
    body = await read_body(request)
    pw = str(body.get('password') or '').strip()
    if pw and len(pw) < 8:
        raise APIError(422, '口令至少 8 位')
    generated = not pw
    if generated:
        pw = gen_password()

    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
        if not r:
            raise APIError(404, '成员不存在')
        ph, salt = hash_password(pw)
        conn.execute(
            'UPDATE users SET password_hash=?, salt=?, must_change_pwd=1 WHERE id=?',
            (ph, salt, user_id),
        )
        conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
        audit_append(
            conn, u, 'user_password', 'user', r['username'], None,
            f"重置成员 {r['display_name']} 的登录口令", None, ip,
        )
    return {'ok': True, 'id': user_id, 'username': r['username'], 'display_name': r['display_name'], 'password': pw, 'generated': generated}


@app.post('/api/users/{user_id}/password')
async def api_reset_user_password(user_id: int, request: Request) -> Dict[str, Any]:
    return await _handle_reset_user_password(user_id, request)


@app.post('/api/users/{user_id}/reset-password')
async def api_reset_user_password_alias(user_id: int, request: Request) -> Dict[str, Any]:
    return await _handle_reset_user_password(user_id, request)


# ================================================================ 7. 元信息、词典、备份、审计、诊断与导出 API
def _build_domain_dict(conn: sqlite3.Connection, domain: str) -> Dict[str, Any]:
    if domain not in DICT_DOMAINS:
        raise APIError(404, f'未知词典分类：{domain}')
    col_map = {
        'case_type': 'case_type', 'cause': 'cause', 'stage': 'stage', 'status': 'status', 'role': 'role',
        'dept': 'dept', 'handler': 'handler', 'owner': 'owner', 'priority': 'priority',
        'court_level': 'court_level', 'region': 'region',
    }
    col = col_map[domain]
    db_vals = [
        r[0] for r in conn.execute(
            f'SELECT DISTINCT {col} FROM cases WHERE {col} IS NOT NULL AND {col} != "" ORDER BY {col}'
        )
    ]
    if domain == 'owner':
        member_names = [
            r[0] for r in conn.execute(
                "SELECT display_name FROM users WHERE active=1 AND role IN ('admin','editor') ORDER BY display_name"
            )
        ]
        db_vals = member_names + db_vals

    custom_rows = conn.execute(
        'SELECT value, created_at, created_by FROM dict_values WHERE domain=? ORDER BY value',
        (domain,),
    ).fetchall()
    custom_vals = [r['value'] for r in custom_rows]

    seen = set()
    merged: List[str] = []
    for v in list(DICT_DEFAULTS.get(domain, [])) + custom_vals + db_vals:
        if v and v not in seen:
            seen.add(v)
            merged.append(v)

    return {
        'domain': domain,
        'label': DICT_DOMAINS[domain],
        'values': merged,
        'custom': custom_vals,
        'custom_rows': [dict(r) for r in custom_rows],
        'builtin': db_vals,
    }


@app.get('/api/dict')
def api_dict_all(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('dict_all',), _compute_case_dict_all_inner)


def _compute_case_dict_all_inner() -> Dict[str, Any]:
    with db_session() as conn:
        values = {}
        custom = {}
        for dom in DICT_DOMAINS:
            info = _build_domain_dict(conn, dom)
            values[dom] = info['values']
            custom[dom] = info['custom']
        return {'domains': DICT_DOMAINS, 'values': values, 'custom': custom}


@app.get('/api/dict/{domain}')
def api_dict_get(domain: str, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        return _build_domain_dict(conn, domain)


@app.post('/api/dict/{domain}', status_code=201)
async def api_dict_add(domain: str, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    if domain not in DICT_DOMAINS:
        raise APIError(404, f'未知词典分类：{domain}')
    body = await read_body(request)
    raw_vals = body.get('values')
    if isinstance(raw_vals, list):
        vals = [str(x).strip() for x in raw_vals if str(x).strip()]
    else:
        single = str(body.get('value') or '').strip()
        vals = [single] if single else []

    if not vals:
        raise APIError(422, '请填写要添加的候选词条')

    ip = client_ip(request)
    with db_session(write=True) as conn:
        ts = now_iso()
        added = []
        for val in vals[:50]:
            if len(val) > 64:
                raise APIError(422, '单个词条长度不超过 64 个字符')
            exists = conn.execute(
                'SELECT 1 FROM dict_values WHERE domain=? AND value=?', (domain, val)
            ).fetchone()
            if not exists:
                conn.execute(
                    'INSERT INTO dict_values (domain,value,created_at,created_by) VALUES (?,?,?,?)',
                    (domain, val, ts, u['display_name']),
                )
                added.append(val)
        if added:
            audit_append(
                conn, u, 'dict_add', 'dict', f'{domain}:{added[0]}', None,
                f"新增「{DICT_DOMAINS[domain]}」词典项：{'、'.join(added)}",
                {'domain': domain, 'added': added}, ip,
            )
        info = _build_domain_dict(conn, domain)
        info['ok'] = True
        info['added'] = added
        return info


async def _handle_dict_delete(domain: str, value: Optional[str], request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    if domain not in DICT_DOMAINS:
        raise APIError(404, f'未知词典分类：{domain}')
    target = (value or request.query_params.get('value') or '').strip()
    if not target:
        body = await read_body(request)
        target = str(body.get('value') or '').strip()
    if not target:
        raise APIError(422, '请指定要删除的词条名称')

    ip = client_ip(request)
    with db_session(write=True) as conn:
        cur = conn.execute('DELETE FROM dict_values WHERE domain=? AND value=?', (domain, target))
        if cur.rowcount == 0:
            raise APIError(422, f'词条「{target}」来自现有案件记录或内置默认项，无法直接移除')
        audit_append(
            conn, u, 'dict_delete', 'dict', f'{domain}:{target}', None,
            f"移除「{DICT_DOMAINS[domain]}」人工词典项：{target}",
            {'domain': domain, 'value': target}, ip,
        )
        info = _build_domain_dict(conn, domain)
        info['ok'] = True
        info['deleted'] = True
        return info


@app.delete('/api/dict/{domain}')
async def api_dict_delete(domain: str, request: Request) -> Dict[str, Any]:
    return await _handle_dict_delete(domain, None, request)


@app.delete('/api/dict/{domain}/{value:path}')
async def api_dict_delete_path(domain: str, value: str, request: Request) -> Dict[str, Any]:
    return await _handle_dict_delete(domain, urllib.parse.unquote(value), request)


@app.get('/api/meta')
def api_meta(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('meta',), _compute_case_meta_inner)


def _compute_case_meta_inner() -> Dict[str, Any]:
    with db_session() as conn:
        years = [
            r[0] for r in conn.execute('SELECT DISTINCT year FROM cases WHERE year IS NOT NULL ORDER BY year DESC')
        ]
        dict_rows = conn.execute('SELECT domain,value FROM dict_values ORDER BY value').fetchall()
        dict_map: Dict[str, List[str]] = {}
        for r in dict_rows:
            dict_map.setdefault(r['domain'], []).append(r['value'])

        domain_merged = {dom: _build_domain_dict(conn, dom)['values'] for dom in DICT_DOMAINS}
        members = [
            {
                'id': r['id'],
                'name': r['display_name'],
                'display_name': r['display_name'],
                'role': r['role'],
                'role_label': ROLE_LABEL.get(r['role'], r['role']),
                'username': r['username'],
            }
            for r in conn.execute(
                "SELECT id,username,display_name,role FROM users WHERE active=1 "
                "AND role IN ('admin','editor') ORDER BY display_name"
            )
        ]

        ip_addr = lan_ip()
        urls = get_lan_urls(PORT)
        lock_info = read_instance_lock(conn)

        nxt_lno = _next_legacy_no(conn)
        aug_total = conn.execute(f'SELECT COUNT(*) c FROM cases c WHERE {AUG2026_CLOSED_SQL}').fetchone()['c']
        aug_unowned = conn.execute(
            f"SELECT COUNT(*) c FROM cases c WHERE ({AUG2026_CLOSED_SQL}) AND (c.owner IS NULL OR c.owner='')"
        ).fetchone()['c']
        hist_unowned = conn.execute(
            f"SELECT COUNT(*) c FROM cases c WHERE c.status IN ('已结案','已结束') AND NOT ({AUG2026_CLOSED_SQL}) AND (c.owner IS NULL OR c.owner='')"
        ).fetchone()['c']
        owner_policy = get_owner_policy(conn)
        return {
            'owner_policy': owner_policy,
            'aug2026_closed_total': aug_total,
            'aug2026_closed_unowned': aug_unowned,
            'hist_closed_unowned': hist_unowned,
            'types': domain_merged['case_type'],
            'causes': domain_merged.get('cause', []),
            'next_legacy_no': nxt_lno,
            'max_legacy_no': max(0, nxt_lno - 1),
            'stages': domain_merged['stage'],
            'statuses': domain_merged['status'],
            'handlers': domain_merged['handler'],
            'depts': domain_merged['dept'],
            'roles': domain_merged['role'],
            'priorities': domain_merged['priority'],
            'levels': domain_merged['court_level'],
            'regions': domain_merged['region'],
            'owners': domain_merged['owner'],
            'years': years,
            'dict': dict_map,
            'dicts': domain_merged,
            'dict_domains': DICT_DOMAINS,
            'members': members,
            'version': APP_VERSION,
            'schema': schema_version(conn),
            'booted_at': meta_get(conn, 'booted_at') or APP_STARTED_AT,
            'build': build_info(),
            'editable': EDITABLE,
            'role_label': ROLE_LABEL,
            'lan_ip': ip_addr,
            'lan_ips': get_lan_ips(),
            'port': PORT,
            'host': INSTANCE_HOST,
            'lan_urls': urls,
            'primary_url': f'http://{ip_addr}:{PORT}',
            'instance_lock': lock_info,
            'features': {
                'editable_fields': True,
                'dict_manage': True,
                'diagnostics': True,
                'kanban': True,
                'migrations': [{'id': m[0], 'desc': m[1]} for m in MIGRATIONS],
            },
            'total': conn.execute(
                "SELECT COUNT(*) c FROM (SELECT DISTINCT CASE WHEN legacy_no IS NOT NULL AND legacy_no != '' "
                "THEN 'L'||legacy_no ELSE 'I'||id END k FROM cases)"
            ).fetchone()['c'],
            'procs': conn.execute('SELECT COUNT(*) c FROM cases').fetchone()['c'],
            'stubs': conn.execute(
                "SELECT COUNT(*) c FROM cases WHERE (case_no IS NULL OR case_no='') "
                "AND (case_type IS NULL OR case_type='') AND (plaintiff IS NULL OR plaintiff='') "
                "AND (defendant IS NULL OR defendant='')"
            ).fetchone()['c'],
            'multi_groups': conn.execute(
                'SELECT COUNT(*) c FROM (SELECT legacy_no FROM cases WHERE legacy_no IS NOT NULL '
                'GROUP BY legacy_no HAVING COUNT(*) > 1)'
            ).fetchone()['c'],
        }


@app.get('/api/backups')
def api_list_backups(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    _rows = list_backups()
    return {
        'total_size': sum(r['size'] for r in _rows), 'earliest': (_rows[-1]['ts'] if _rows else ''),
        'policy': dbm.backup_policy_lines(),
        'rows': list_backups(),
        'dir': BACKUP_DIR,
        'auto_at': BACKUP_AT,
        'every_hours': BACKUP_EVERY_HOURS,
        'keep': BACKUP_KEEP,
        'today': dt.date.today().isoformat(),
    }


@app.post('/api/backups', status_code=201)
def api_create_backup(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    name = snapshot('manual')
    ip = client_ip(request)
    with db_session(write=True) as conn:
        audit_append(conn, u, 'backup', 'system', name, None, f'手动生成数据库快照 {name}', None, ip)
    return {'ok': True, 'name': name, 'rows': list_backups()}


@app.post('/api/backups/restore')
async def api_restore_backup(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    name = (body.get('name') or body.get('filename') or '').strip()
    try:
        safety = restore_backup(name, u, client_ip(request))
    except ValueError as exc:
        raise APIError(400, str(exc)) from exc
    return {'ok': True, 'restored': name, 'safety': safety, 'rows': list_backups()}


@app.get('/api/backups/file')
def api_download_backup_file(request: Request, name: str = Query('')) -> FileResponse:
    require_user(request, ['admin'])
    clean_name = name.strip()
    if not BACKUP_NAME_RE.match(clean_name):
        raise APIError(400, '备份文件名非法')
    fp = os.path.join(BACKUP_DIR, clean_name)
    if not os.path.isfile(fp):
        raise APIError(404, '备份文件不存在')
    return FileResponse(fp, media_type='application/octet-stream', filename=clean_name)

# ==================== 桌面客户端（纯 EXE）与公司 OA 移植交接套件 ====================
_DESKTOP_EXE_NAME = '诉讼案件管理系统.exe'
_DESKTOP_ASCII_NAME = 'LegalCaseSystem.exe'
_OA_BUNDLE_PREFIX = '诉讼案件管理系统_OA移植迁移交接包'
_OA_ASCII_PREFIX = 'LegalCaseSystem_OA_Migration'


@app.get('/api/system/desktop-client')
def api_download_desktop_client(request: Request) -> FileResponse:
    from urllib.parse import quote as _url_quote
    require_user(request)
    fp = os.path.join(DATA_DIR, 'downloads', _DESKTOP_EXE_NAME)
    if not os.path.isfile(fp):
        raise APIError(404, '桌面客户端文件尚未部署，请联系管理员')
    encoded = _url_quote(_DESKTOP_EXE_NAME)
    return FileResponse(
        fp,
        media_type='application/octet-stream',
        headers={'Content-Disposition': f'attachment; filename="{_DESKTOP_ASCII_NAME}"; filename*=UTF-8\'\'{encoded}'},
    )


@app.get('/api/system/oa-migration-doc')
def api_download_oa_migration_doc(request: Request) -> FileResponse:
    from urllib.parse import quote as _url_quote
    require_user(request, ['admin'])
    doc_name = '服务迁移与公司OA移植技术规范.md'
    fp = os.path.join(DATA_DIR, 'downloads', doc_name)
    if not os.path.isfile(fp):
        raise APIError(404, 'OA 移植技术规范文件不存在')
    encoded = _url_quote(doc_name)
    return FileResponse(
        fp,
        media_type='text/markdown; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="OA_Migration_Guide.md"; filename*=UTF-8\'\'{encoded}'},
    )


def _build_oa_static_zip(app_root: str, db_abs: str, db_base: str) -> bytes:
    import zipfile as _zipfile
    skip_dirs = {'__pycache__', '.git', 'backups', 'logs', '.venv', 'venv', 'downloads'}
    skip_exts = {'.pyc', '.pyo', '.tmp', '.log'}
    stored_exts = {'.woff2', '.woff', '.png', '.jpg', '.jpeg', '.webp', '.zip', '.gz', '.exe', '.br'}
    guard_zip_path = os.path.join(DATA_DIR, '_sys_guard.zip')
    packed_from_guard = set()

    buf = io.BytesIO()
    with _zipfile.ZipFile(buf, 'w', _zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        if os.path.isfile(guard_zip_path):
            try:
                with _zipfile.ZipFile(guard_zip_path, 'r') as gzf:
                    for info in gzf.infolist():
                        rel_p = info.filename.replace('\\', '/')
                        if rel_p.endswith('/') or rel_p.startswith('data/'):
                            continue
                        ext = os.path.splitext(rel_p)[1].lower()
                        comp = _zipfile.ZIP_STORED if ext in stored_exts else _zipfile.ZIP_DEFLATED
                        zf.writestr(rel_p, gzf.read(info.filename), compress_type=comp)
                        packed_from_guard.add(rel_p)
            except Exception:
                packed_from_guard.clear()

        for cur_root, dirs, files in os.walk(app_root):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            rel_dir = os.path.relpath(cur_root, app_root)
            if packed_from_guard and (rel_dir == 'web' or rel_dir.startswith('web' + os.sep)):
                dirs[:] = []
                continue
            for fn in files:
                fpath = os.path.join(cur_root, fn)
                ext = os.path.splitext(fn)[1].lower()
                if ext in skip_exts:
                    continue
                if os.path.abspath(fpath) == db_abs or fn.startswith(db_base + '-') or fn.startswith('_sys_guard'):
                    continue
                arc = fn if rel_dir == '.' else os.path.join(rel_dir, fn)
                arc_posix = arc.replace('\\', '/')
                if arc_posix in packed_from_guard:
                    continue
                try:
                    comp = _zipfile.ZIP_STORED if ext in stored_exts else _zipfile.ZIP_DEFLATED
                    zf.write(fpath, arc, compress_type=comp)
                except OSError:
                    pass

        dl_dir = os.path.join(DATA_DIR, 'downloads')
        for extra in ('服务迁移与公司OA移植技术规范.md', 'desktop_endpoints.template.json', 'frontend_source.zip'):
            efp = os.path.join(dl_dir, extra)
            if os.path.isfile(efp):
                ext = os.path.splitext(extra)[1].lower()
                zf.write(
                    efp,
                    os.path.join('OA移植文档', extra),
                    compress_type=_zipfile.ZIP_STORED if ext in stored_exts else _zipfile.ZIP_DEFLATED,
                )
    return buf.getvalue()


def _get_oa_static_bytes() -> bytes:
    app_root = os.path.dirname(os.path.abspath(__file__))
    db_abs = os.path.abspath(DB_PATH)
    db_base = os.path.basename(db_abs)
    dl_dir = os.path.join(DATA_DIR, 'downloads')
    up_dir = os.path.join(DATA_DIR, 'uploads', 'images')

    def _safe_mtime(fp: str) -> float:
        try:
            return os.path.getmtime(fp)
        except OSError:
            return 0.0

    sig = (
        _safe_mtime(os.path.abspath(__file__)),
        _safe_mtime(os.path.join(DATA_DIR, '_sys_guard.zip')),
        _safe_mtime(os.path.join(dl_dir, 'frontend_source.zip')),
        _safe_mtime(os.path.join(dl_dir, '服务迁移与公司OA移植技术规范.md')),
        _safe_mtime(os.path.join(dl_dir, 'desktop_endpoints.template.json')),
        _safe_mtime(up_dir),
    )

    with _OA_STATIC_LOCK:
        if _OA_STATIC_CACHE.get('sig') != sig or not _OA_STATIC_CACHE.get('data'):
            _OA_STATIC_CACHE['data'] = _build_oa_static_zip(app_root, db_abs, db_base)
            _OA_STATIC_CACHE['sig'] = sig
        return _OA_STATIC_CACHE['data']


@app.get('/api/system/oa-migration-bundle')
def api_download_oa_migration_bundle(request: Request) -> Response:
    import tempfile
    import zipfile as _zipfile
    from urllib.parse import quote as _url_quote

    u = require_user(request, ['admin'])
    ip = client_ip(request)
    db_abs = os.path.abspath(DB_PATH)
    db_base = os.path.basename(db_abs)
    base_zip_bytes = _get_oa_static_bytes()

    buf = io.BytesIO(base_zip_bytes)
    buf.seek(0, io.SEEK_END)
    with tempfile.TemporaryDirectory(prefix='oa_mig_') as tmpdir:
        hot_db = os.path.join(tmpdir, db_base)
        d_conn = sqlite3.connect(hot_db)
        try:
            with db_session(write=False) as s_conn:
                s_conn.backup(d_conn)
        finally:
            d_conn.close()
        with _zipfile.ZipFile(buf, 'a', _zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
            zf.write(hot_db, os.path.join('data', db_base))

    _audit_export_async(u, 'backup', 'system', 'oa_migration_bundle', None, '导出 OA 移植实时热备迁移交接包', None, ip)

    stamp = time.strftime('%Y%m%d_%H%M%S')
    fname = f'{_OA_BUNDLE_PREFIX}_{stamp}.zip'
    ascii_fname = f'{_OA_ASCII_PREFIX}_{stamp}.zip'
    encoded = _url_quote(fname)
    return Response(
        content=buf.getvalue(),
        media_type='application/zip',
        headers={'Content-Disposition': f'attachment; filename="{ascii_fname}"; filename*=UTF-8\'\'{encoded}'},
    )

@app.get('/api/backup')
def api_export_full_json_backup(request: Request) -> Response:
    u = require_user(request, ['admin'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        data = {
            'exported_at': now_iso(),
            'exported_by': u['display_name'],
            'operator_ip': ip,
            'confidentiality': '内部保密文件 · 严禁外传',
            'copyright': '© 2026 示例科技有限公司 · 专有软件与数据资产',
            'version': APP_VERSION,
            'cases': [dict(r) for r in conn.execute('SELECT * FROM cases ORDER BY id')],
            'tasks': [dict(r) for r in conn.execute('SELECT * FROM tasks ORDER BY id')],
            'case_notes': [dict(r) for r in conn.execute('SELECT * FROM case_notes ORDER BY id')],
            'dict_values': [dict(r) for r in conn.execute('SELECT * FROM dict_values ORDER BY domain, value')],
            'users': [
                dict(r) for r in conn.execute(
                    'SELECT id,username,display_name,role,active,created_at,last_login_at FROM users ORDER BY id'
                )
            ],
            'audit_log': [dict(r) for r in conn.execute('SELECT * FROM audit_log ORDER BY id')],
        }
        audit_append(
            conn, u, 'backup', 'system', 'full_json', None,
            f"导出 JSON 全量备份（案件 {len(data['cases'])} 条，审计 {len(data['audit_log'])} 条）",
            None, ip,
        )
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    raw = json.dumps(data, ensure_ascii=False, default=str).encode('utf-8')
    return Response(
        content=raw,
        media_type='application/json; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="case_backup_{stamp}.json"'},
    )


@app.get('/api/audit')
def api_audit_list(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin', 'editor'])
    q = dict(request.query_params)
    with db_session() as conn:
        where: List[str] = []
        args: List[Any] = []
        if q.get('actor'):
            where.append('actor_name = ?')
            args.append(q['actor'].strip())
        if q.get('action'):
            where.append('action = ?')
            args.append(q['action'].strip())
        if q.get('entity'):
            where.append('entity = ?')
            args.append(q['entity'].strip())
        if q.get('action_in'):
            acts = [a.strip() for a in q['action_in'].split(',') if a.strip()]
            if acts:
                where.append(f"action IN ({','.join('?' * len(acts))})")
                args.extend(acts)
        if q.get('case_id') and str(q['case_id']).isdigit():
            where.append('case_id = ?')
            args.append(int(q['case_id']))
        if q.get('from'):
            where.append('ts >= ?')
            args.append(q['from'].strip() + ' 00:00:00')
        if q.get('to'):
            where.append('ts <= ?')
            args.append(q['to'].strip() + ' 23:59:59')
        kw = (q.get('q') or q.get('search') or '').strip()
        if kw:
            like = f'%{kw}%'
            where.append('(summary LIKE ? OR actor_name LIKE ? OR diff LIKE ? OR entity_id LIKE ?)')
            args.extend([like, like, like, like])

        clause = (' WHERE ' + ' AND '.join(where)) if where else ''
        try:
            size = min(max(int(q.get('size') or 40), 1), 200)
        except ValueError:
            size = 40
        try:
            page = max(int(q.get('page') or 1), 1)
        except ValueError:
            page = 1

        total = conn.execute(f'SELECT COUNT(*) c FROM audit_log{clause}', args).fetchone()['c']
        rows = conn.execute(
            f'SELECT id,ts,actor_id,actor_name,actor_ip,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
            f'FROM audit_log{clause} ORDER BY id DESC LIMIT ? OFFSET ?',
            args + [size, (page - 1) * size],
        ).fetchall()

        out = []
        for r in rows:
            d = dict(r)
            try:
                d['diff'] = json.loads(r['diff']) if r['diff'] else None
            except json.JSONDecodeError:
                d['diff'] = None
            out.append(d)

        actions = [r[0] for r in conn.execute('SELECT DISTINCT action FROM audit_log ORDER BY action')]
        entities = [r[0] for r in conn.execute('SELECT DISTINCT entity FROM audit_log ORDER BY entity')]
        actors = [
            r[0] for r in conn.execute(
                'SELECT DISTINCT actor_name FROM audit_log WHERE actor_name IS NOT NULL ORDER BY actor_name'
            )
        ]
        chain = verify_chain(conn)
        return {
            'total': total,
            'page': page,
            'size': size,
            'rows': out,
            'actions': actions,
            'entities': entities,
            'actors': actors,
            'chain': chain,
        }


@app.get('/api/audit/verify')
def api_audit_verify(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    with db_session() as conn:
        return verify_chain(conn)


@app.get('/api/diagnostics')
def api_diagnostics(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    with db_session() as conn:
        tables: Dict[str, Optional[int]] = {}
        for tbl in ('cases', 'users', 'sessions', 'audit_log', 'tasks', 'case_notes', 'dict_values', 'app_meta'):
            try:
                tables[tbl] = conn.execute(f'SELECT COUNT(*) c FROM {tbl}').fetchone()['c']
            except sqlite3.OperationalError:
                tables[tbl] = None

        integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        chain = verify_chain(conn)
        orphans = {
            'tasks': conn.execute(
                'SELECT COUNT(*) c FROM tasks t WHERE t.case_id IS NOT NULL '
                'AND NOT EXISTS (SELECT 1 FROM cases c WHERE c.id=t.case_id)'
            ).fetchone()['c'],
            'notes': conn.execute(
                'SELECT COUNT(*) c FROM case_notes n WHERE NOT EXISTS '
                '(SELECT 1 FROM cases c WHERE c.id=n.case_id)'
            ).fetchone()['c'],
        }
        gaps = {
            'case_type': conn.execute("SELECT COUNT(*) c FROM cases WHERE case_type IS NULL OR case_type=''").fetchone()['c'],
            'received_date': conn.execute("SELECT COUNT(*) c FROM cases WHERE received_date IS NULL OR received_date=''").fetchone()['c'],
            'status': conn.execute("SELECT COUNT(*) c FROM cases WHERE status IS NULL OR status=''").fetchone()['c'],
        }

        backups = list_backups()
        last_backup = backups[0]['name'] if backups else None

        log_tail: List[str] = []
        if LOG_PATH and os.path.isfile(LOG_PATH):
            try:
                with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
                    log_tail = [ln.rstrip('\n') for ln in f.readlines()[-60:]]
            except OSError:
                pass

        db_version = meta_get(conn, 'app_version')
        lock_info = read_instance_lock(conn)
        checks = [
            {'name': 'SQLite 数据库完整性', 'ok': integrity == 'ok', 'detail': integrity},
            {
                'name': 'SHA-256 审计哈希链',
                'ok': bool(chain.get('ok')),
                'detail': f"{chain.get('total')} 条记录" + ('' if chain.get('ok') else f"，异常 ID #{chain.get('broken_id')}"),
            },
            {
                'name': '防篡改触发器就绪',
                'ok': conn.execute(
                    "SELECT COUNT(*) c FROM sqlite_master WHERE type='trigger' AND name IN ('audit_log_no_update','audit_log_no_delete')"
                ).fetchone()['c'] == 2,
                'detail': 'audit_log_no_update / audit_log_no_delete',
            },
            {
                'name': '无孤儿关联记录',
                'ok': orphans['tasks'] == 0 and orphans['notes'] == 0,
                'detail': f"待办 {orphans['tasks']} / 纪要 {orphans['notes']}",
            },
            {
                'name': '版本与结构迁移一致',
                'ok': db_version == APP_VERSION,
                'detail': f'程序 v{APP_VERSION} · schema v{schema_version(conn)}（共 {len(MIGRATIONS)} 项迁移）',
            },
        ]

        ip_addr = lan_ip()
        return {
            'ok': all(c['ok'] for c in checks),
            'generated_at': now_iso(),
            'version': APP_VERSION,
            'db_version': db_version,
            'schema': schema_version(conn),
            'booted_at': meta_get(conn, 'booted_at') or APP_STARTED_AT,
            'python': sys.version.split()[0],
            'platform': sys.platform,
            'db_path': DB_PATH,
            'db_size': os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0,
            'data_dir': DATA_DIR,
            'journal': JOURNAL,
            'last_backup': last_backup,
            'backup_count': len(backups),
            'chain': chain,
            'lan_ip': ip_addr,
            'port': PORT,
            'host': INSTANCE_HOST,
            'lan_urls': get_lan_urls(PORT),
            'primary_url': f'http://{ip_addr}:{PORT}',
            'instance_lock': lock_info,
            'build': build_info(),
            'migrations': [{'id': m[0], 'desc': m[1]} for m in MIGRATIONS],
            'tables': tables,
            'gaps': gaps,
            'orphans': orphans,
            'checks': checks,
            'editable_fields': EDITABLE,
            'dict_domains': DICT_DOMAINS,
            'log_tail': log_tail,
        }



def _xlsx_visual_len(text: str) -> float:
    w = 0.0
    for ch in text:
        o = ord(ch)
        if o > 127:
            w += 2.06
        elif ch in 'WM@%':
            w += 1.35
        else:
            w += 1.04
    return w


def _clean_xlsx_str(val: Any) -> str:
    s = str(val).replace('\r\n', '\n').replace('\r', '\n')
    s = re.sub(r'\n{3,}', '\n\n', s).strip()
    # 剔除 openpyxl 不允许的控制字符
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', s)
    return s


def _build_styled_xlsx_bytes(
    sheet_title: str,
    headers: List[str],
    rows: List[List[Any]],
    money_headers: Optional[set] = None,
    pct_headers: Optional[set] = None,
    center_headers: Optional[set] = None,
    text_headers: Optional[set] = None,
) -> bytes:
    """生成开箱即用、免手工调整格式的商务精排版 Excel (.xlsx) 二进制字节流。"""
    import math
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    money_headers = money_headers or set()
    pct_headers = pct_headers or set()
    center_headers = center_headers or set()
    text_headers = text_headers or set()

    wb = Workbook()
    ws = wb.active
    clean_title = re.sub(r'[\\/*?:\[\]]', '', str(sheet_title or '台账导出')).strip()[:31] or '台账导出'
    ws.title = clean_title

    total_cols = max([len(headers)] + [len(r) for r in rows] + [1])
    padded_headers = list(headers) + [''] * (total_cols - len(headers))

    # 样式预设（与公盘台账同款华文仿宋商务精排版）
    header_fill = PatternFill('solid', fgColor='DDE7F3')
    zebra_fill = PatternFill('solid', fgColor='F7FAFC')
    white_fill = PatternFill('solid', fgColor='FFFFFF')
    sec_fill = PatternFill('solid', fgColor='EFF6FF')

    header_font = Font(name='华文仿宋', color='1F2D3D', bold=True, size=10.5)
    body_font = Font(name='华文仿宋', color='1F1F1F', bold=False, size=10)
    bold_font = Font(name='华文仿宋', color='1F2D3D', bold=True, size=10)
    num_font = Font(name='华文仿宋', color='1F1F1F', bold=False, size=10)

    thin_side = Side(border_style='thin', color='CFD8E3')
    head_side = Side(border_style='thin', color='8FA8C8')
    head_bottom = Side(border_style='medium', color='1F4E79')
    body_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    head_border = Border(left=head_side, right=head_side, top=head_side, bottom=head_bottom)

    align_head = Alignment(horizontal='center', vertical='center', wrap_text=True)
    align_center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    align_right = Alignment(horizontal='right', vertical='center', wrap_text=False)
    align_left = Alignment(horizontal='left', vertical='center', wrap_text=True)

    # 自动识别列类型（兼容通用自定义表导出）
    col_modes: List[str] = []
    col_max_limits: List[float] = []
    col_min_limits: List[float] = []
    for idx in range(total_cols):
        h_name = str(padded_headers[idx] or '').strip()
        if h_name in money_headers or any(k in h_name for k in ('金额', '标的', '官费', '代理费', '许可费', '转让费', '费用')):
            col_modes.append('money')
            col_min_limits.append(15.0)
            col_max_limits.append(24.0)
        elif h_name in pct_headers or h_name in ('裁决比',):
            col_modes.append('pct')
            col_min_limits.append(11.0)
            col_max_limits.append(15.0)
        elif h_name in text_headers or any(k in h_name for k in ('注册号', '申请号', '案号', '发票号', '备案号', '初始口令', '登录账号')):
            col_modes.append('text')
            col_min_limits.append(16.0)
            col_max_limits.append(32.0)
        elif (
            h_name in center_headers
            or h_name in ('序号', 'ID', '阶段', '进度', '状态', '优先级', '承办人', '机关层级', '我方法律地位', '案件类型', '紧急度', '类别', '有效状态', '权利类型', '方向', '角色')
            or h_name.endswith(('日期', '日', '时间', '年度', '天数'))
        ):
            col_modes.append('center')
            col_min_limits.append(13.5 if ('日期' in h_name or h_name.endswith('日') or '时间' in h_name) else 10.5)
            col_max_limits.append(22.0)
        elif any(k in h_name for k in ('请求', '结果', '备注', '说明', '保全', '事项', '商品/服务', '访问地址')):
            col_modes.append('long')
            col_min_limits.append(20.0)
            col_max_limits.append(46.0)
        elif any(k in h_name for k in ('原告', '被告', '当事人', '申请人', '权利人', '主体', '受理机关', '代理', '案由', '名称')):
            col_modes.append('medium')
            col_min_limits.append(16.0)
            col_max_limits.append(36.0)
        else:
            col_modes.append('normal')
            col_min_limits.append(11.0)
            col_max_limits.append(34.0)

    # 1. 写入表头（第 1 行）
    ws.append(padded_headers)
    ws.row_dimensions[1].height = 26
    col_widths: List[float] = []
    for c_idx in range(1, total_cols + 1):
        cell = ws.cell(row=1, column=c_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_head
        cell.border = head_border
        h_str = str(padded_headers[c_idx - 1] or '')
        # 预留 4.6 字符给 Excel 自动筛选下拉箭头，防止遮挡表头末字
        init_w = max(_xlsx_visual_len(h_str) + 4.6, col_min_limits[c_idx - 1])
        col_widths.append(min(init_w, col_max_limits[c_idx - 1]))

    # 2. 写入数据行并采集列宽
    prepared_rows: List[tuple[str, List[str]]] = []  # (row_kind, display_strings_per_col)
    iso_ts_re = re.compile(r'^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$')

    for r_offset, raw_row in enumerate(rows):
        excel_row_idx = r_offset + 2
        if not raw_row or all(v is None or str(v).strip() == '' for v in raw_row):
            ws.append([''] * total_cols)
            ws.row_dimensions[excel_row_idx].height = 12
            prepared_rows.append(('spacer', [''] * total_cols))
            continue

        non_empty = [v for v in raw_row if v is not None and str(v).strip() != '']
        is_section_banner = len(non_empty) == 1 and str(non_empty[0]).strip().startswith('【')

        row_vals: List[Any] = []
        disp_strs: List[str] = []
        for c_i in range(total_cols):
            v = raw_row[c_i] if c_i < len(raw_row) else ''
            mode = col_modes[c_i]
            if v is True:
                v = '是'
            elif v is False:
                v = '否'
            elif v is None:
                v = ''

            if mode == 'money' and v != '' and not is_section_banner:
                try:
                    num_v = float(v)
                    row_vals.append(round(num_v, 2))
                    d_str = f'{num_v:,.2f}'
                    disp_strs.append(d_str)
                    col_widths[c_i] = min(max(col_widths[c_i], _xlsx_visual_len(d_str) + 3.2), col_max_limits[c_i])
                    continue
                except (ValueError, TypeError):
                    pass

            if mode == 'pct' and v != '' and not is_section_banner:
                try:
                    num_p = float(v)
                    row_vals.append(num_p)
                    d_str = f'{num_p * 100:.1f}%'
                    disp_strs.append(d_str)
                    col_widths[c_i] = min(max(col_widths[c_i], _xlsx_visual_len(d_str) + 2.8), col_max_limits[c_i])
                    continue
                except (ValueError, TypeError):
                    pass

            if isinstance(v, (int, float)) and mode not in ('text',) and not is_section_banner:
                row_vals.append(v)
                d_str = str(v)
                disp_strs.append(d_str)
                col_widths[c_i] = min(max(col_widths[c_i], _xlsx_visual_len(d_str) + 2.6), col_max_limits[c_i])
                continue

            s_val = _clean_xlsx_str(v) if v != '' else ''
            if s_val:
                m_ts = iso_ts_re.match(s_val)
                if m_ts:
                    s_val = f'{m_ts.group(1)} {m_ts.group(2)}'
            row_vals.append(s_val)
            disp_strs.append(s_val)
            if s_val and not is_section_banner:
                longest_line = max((_xlsx_visual_len(ln) for ln in s_val.split('\n')), default=0.0)
                col_widths[c_i] = min(max(col_widths[c_i], longest_line + 2.8), col_max_limits[c_i])

        ws.append(row_vals)
        row_fill = sec_fill if is_section_banner else (zebra_fill if r_offset % 2 == 1 else white_fill)

        for c_i in range(total_cols):
            cell = ws.cell(row=excel_row_idx, column=c_i + 1)
            mode = col_modes[c_i]
            cell.fill = row_fill
            cell.border = body_border
            if is_section_banner:
                cell.font = bold_font
                cell.alignment = align_left
                continue
            if mode == 'money' and isinstance(cell.value, (int, float)):
                cell.font = num_font
                cell.number_format = '#,##0.00'
                cell.alignment = align_right
            elif mode == 'pct' and isinstance(cell.value, (int, float)):
                cell.font = num_font
                cell.number_format = '0.0%'
                cell.alignment = align_right
            elif mode == 'text':
                cell.font = body_font
                cell.number_format = '@'
                cell.alignment = align_left
            elif mode == 'center':
                cell.font = body_font
                cell.alignment = align_center
            else:
                cell.font = body_font
                cell.alignment = align_left

        prepared_rows.append(('banner' if is_section_banner else 'data', disp_strs))

    # 3. 确定最终列宽后，回算每行最佳行高（舒适留白 + 多行封顶防爆屏）
    for c_i in range(total_cols):
        col_letter = get_column_letter(c_i + 1)
        ws.column_dimensions[col_letter].width = round(max(col_widths[c_i], col_min_limits[c_i]), 1)

    ws.sheet_format.defaultRowHeight = 22
    for r_offset, (r_kind, _disp_strs) in enumerate(prepared_rows):
        if r_kind == 'spacer':
            continue
        excel_row_idx = r_offset + 2
        ws.row_dimensions[excel_row_idx].height = 24 if r_kind == 'banner' else 22

    # 4. 冻结首行 + 自动筛选器 + 打印横向一页宽适配
    ws.freeze_panes = 'A2'
    last_col_letter = get_column_letter(total_cols)
    last_row_num = max(len(rows) + 1, 1)
    ws.auto_filter.ref = f'A1:{last_col_letter}{last_row_num}'
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A3 if total_cols > 12 else ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = '1:1'
    ws.print_options.horizontalCentered = True
    ws.oddFooter.center.text = '机密文件 · 严禁外传'
    ws.oddFooter.right.text = '第 &P 页 / 共 &N 页'

    _maybe_stamp_wb(wb)
    buf_bin = io.BytesIO()
    wb.save(buf_bin)
    return buf_bin.getvalue()



# ==================== v19 公盘台账同版式导出引擎（列名/列序/字体/公式/图样与原台账一致 + 精排版） ====================
_LG_FONT = '华文仿宋'


def _lg_date(v: Any) -> Any:
    if v in (None, ''):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', s)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return s


def _lg_code(v: Any) -> Any:
    """纯数字编号（如商标注册号）按数值写入并设为整数格式，既无文本三角标也不转为科学计数法。"""
    if v in (None, ''):
        return None
    s = str(v).strip()
    if re.fullmatch(r'[1-9]\d{0,14}', s):
        return int(s)
    return s


def _lg_status_style(v: Any, font_cls: Any, fill_cls: Any) -> Tuple[Any, Any]:
    if not isinstance(v, str) or not v.strip():
        return None, None
    s = v.strip()
    if '复审中' in s or any(k in s for k in ('进行中', '申请中', '审查', '待审', '初审', '办理中')):
        return font_cls(name=_LG_FONT, size=10, color='9A3412'), fill_cls('solid', fgColor='FFF7ED')
    if any(k in s for k in ('已注册', '已登记', '已授权', '已备案', '有效', '通过', '成功')):
        return font_cls(name=_LG_FONT, size=10, color='166534'), fill_cls('solid', fgColor='F0FDF4')
    if any(k in s for k in ('驳回', '无效', '注销', '失效', '终止', '撤回', '未获权')):
        return font_cls(name=_LG_FONT, size=10, color='991B1B'), fill_cls('solid', fgColor='FEF2F2')
    if any(k in s for k in ('已结案', '已结束')):
        return font_cls(name=_LG_FONT, size=10, color='475569'), None
    return None, None


def _ledger_book_bytes(sheets: List[Dict[str, Any]]) -> bytes:
    """sheets: [{title, headers, kinds, widths, rows, zoom, freeze, row_height, images:{行序: 文件}, image_col}]
    kinds: seq / date / code / money / pct / status / center / text"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties

    wb = Workbook()
    wb.remove(wb.active)
    hfont = Font(name=_LG_FONT, size=10.5, bold=True, color='1F2D3D')
    bfont = Font(name=_LG_FONT, size=10, color='1F1F1F')
    hfill = PatternFill('solid', fgColor='DDE7F3')
    zfill = PatternFill('solid', fgColor='F7FAFC')
    hs = Side(style='thin', color='8FA8C8')
    hbot = Side(style='medium', color='1F4E79')
    bs = Side(style='thin', color='CFD8E3')
    hb = Border(left=hs, right=hs, top=hs, bottom=hbot)
    bb = Border(left=bs, right=bs, top=bs, bottom=bs)
    a_head = Alignment(horizontal='center', vertical='center', wrap_text=True)
    aligns = {
        'seq': Alignment(horizontal='center', vertical='center'),
        'date': Alignment(horizontal='center', vertical='center', wrap_text=True),
        'status': Alignment(horizontal='center', vertical='center', wrap_text=True),
        'center': Alignment(horizontal='center', vertical='center', wrap_text=True),
        'money': Alignment(horizontal='right', vertical='center'),
        'pct': Alignment(horizontal='right', vertical='center'),
        'code': Alignment(horizontal='left', vertical='center', wrap_text=True),
        'text': Alignment(horizontal='left', vertical='center', wrap_text=True),
    }
    kind_min = {'seq': 6.8, 'date': 13.2, 'pct': 11.2, 'money': 14.5}
    img_cache: Dict[Tuple[str, int, int], Tuple[bytes, int, int]] = {}

    for sp in sheets:
        ws = wb.create_sheet(re.sub(r'[\\/*?:\[\]]', '', str(sp['title']))[:31] or 'Sheet')
        heads, kinds = sp['headers'], sp['kinds']
        n = len(heads)
        widths = [max(float(sp['widths'][j]), _xlsx_visual_len(heads[j]) + 4.4, kind_min.get(kinds[j], 0.0)) for j in range(n)]
        row_ht = float(sp.get('row_height') or 22.0)

        # 1. 预处理行数据并按真实数值/编号动态撑宽（彻底杜绝 ### 截断）
        norm_rows: List[List[Any]] = []
        for i, row in enumerate(sp['rows']):
            r = i + 2
            n_row: List[Any] = []
            for j in range(n):
                v = row[j] if j < len(row) else None
                k = kinds[j]
                if callable(v):
                    v = v(r)
                if isinstance(v, bool):
                    v = '是' if v else '否'
                if isinstance(v, str):
                    v = _clean_xlsx_str(v) or None
                if k == 'date':
                    v = _lg_date(v)
                elif k == 'money' and v is not None:
                    if isinstance(v, (int, float)):
                        need = _xlsx_visual_len(f'{float(v):,.2f}') + 2.8
                        widths[j] = min(max(widths[j], need), 24.0)
                    elif isinstance(v, str):
                        need = max((_xlsx_visual_len(ln) for ln in v.split('\n')), default=0.0) + 2.4
                        widths[j] = min(max(widths[j], need), 24.0)
                elif k == 'code' and v is not None:
                    need = max((_xlsx_visual_len(ln) for ln in str(v).split('\n')), default=0.0) + 2.4
                    widths[j] = min(max(widths[j], need), 32.0)
                n_row.append(v)
            norm_rows.append(n_row)

        # 2. 写入表头并固化最终列宽
        ws.append(list(heads))
        for j in range(n):
            c = ws.cell(1, j + 1)
            c.font, c.fill, c.border, c.alignment = hfont, hfill, hb, a_head
            widths[j] = round(widths[j], 1)
            ws.column_dimensions[get_column_letter(j + 1)].width = widths[j]
        ws.row_dimensions[1].height = 26.0
        ws.sheet_format.defaultRowHeight = row_ht

        # 3. 写入数据行、状态色标、行高与图片
        images = sp.get('images') or {}
        img_col = sp.get('image_col')
        last_r = 1
        for i, n_row in enumerate(norm_rows):
            r = i + 2
            last_r = r
            for j in range(n):
                v = n_row[j]
                k = kinds[j]
                c = ws.cell(r, j + 1)
                if v is not None:
                    c.value = v
                    if isinstance(v, str) and v.startswith('=') and k != 'pct':
                        c.data_type = 's'
                c.font, c.border, c.alignment = bfont, bb, aligns.get(k, aligns['text'])
                if i % 2 == 1:
                    c.fill = zfill
                if k == 'status':
                    sf, sfill = _lg_status_style(v, Font, PatternFill)
                    if sf:
                        c.font = sf
                    if sfill:
                        c.fill = sfill
                if isinstance(v, dt.date):
                    c.number_format = 'yyyy-mm-dd'
                elif k == 'money' and isinstance(v, (int, float)):
                    c.number_format = '#,##0.00'
                elif k == 'pct':
                    c.number_format = '0.00%'
                elif k == 'seq' and isinstance(v, int):
                    c.number_format = '0'
                elif k == 'code':
                    if isinstance(v, int):
                        c.number_format = '0'
                    elif isinstance(v, str):
                        c.number_format = '@'
            ws.row_dimensions[r].height = row_ht
            if i in images and img_col is not None:
                try:
                    _lg_put_image(ws, images[i], img_col, r, widths[img_col], row_ht, img_cache)
                except Exception:  # noqa: BLE001
                    pass

        ws.sheet_view.showGridLines = True
        ws.sheet_view.zoomScale = int(sp.get('zoom') or 100)
        ws.freeze_panes = sp.get('freeze') or 'C2'
        last_col = get_column_letter(n)
        ws.auto_filter.ref = f'A1:{last_col}{last_r}'
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.paperSize = ws.PAPERSIZE_A3 if n > 12 else ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = '1:1'
        ws.print_options.horizontalCentered = True
        ws.page_margins.left = ws.page_margins.right = 0.4
        ws.page_margins.top = ws.page_margins.bottom = 0.6
        ws.oddFooter.center.text = '机密文件 · 严禁外传'
        ws.oddFooter.right.text = '第 &P 页 / 共 &N 页'

    if not wb.worksheets:
        wb.create_sheet('台账')
    _maybe_stamp_wb(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _lg_put_image(
    ws: Any, fp: str, col0: int, r: int, width_chars: float, height_pt: float,
    cache: Dict[Tuple[str, int, int], Tuple[bytes, int, int]],
) -> None:
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    from PIL import Image as PILImage

    col_px = int(width_chars * 7 + 5)
    row_px = int(height_pt * 96 / 72)
    box_w, box_h = max(col_px - 10, 8), max(row_px - 6, 8)
    ck = (fp, box_w, box_h)
    if ck not in cache:
        im = PILImage.open(fp)
        im.load()
        if im.mode not in ('RGB', 'RGBA'):
            im = im.convert('RGBA')
        scale = min(box_w / im.width, box_h / im.height, 1.0)
        w, h = max(1, int(im.width * scale)), max(1, int(im.height * scale))
        im = im.resize((w, h), PILImage.Resampling.LANCZOS)
        bio = io.BytesIO()
        im.save(bio, format='PNG', optimize=True)
        cache[ck] = (bio.getvalue(), w, h)
    raw, w, h = cache[ck]
    xi = XLImage(io.BytesIO(raw))
    xi.width, xi.height = w, h
    emu = 9525
    marker = AnchorMarker(col=col0, colOff=max((col_px - w) // 2, 0) * emu, row=r - 1, rowOff=max((row_px - h) // 2, 0) * emu)
    xi.anchor = OneCellAnchor(_from=marker, ext=XDRPositiveSize2D(w * emu, h * emu))
    ws.add_image(xi)


# 公盘《案件台账》列序：(表头, 字段, 类型, 精排基宽)
_CASE_LEDGER_SPEC = [
    ('序号', 'legacy_no', 'seq', 6.8), ('收案日期', 'received_date', 'date', 13.2), ('案号', 'case_no', 'code', 27.3),
    ('案件类型', 'case_type', 'center', 11.5), ('立案案由', 'cause', 'text', 15.4), ('归属部门', 'dept', 'center', 12.3),
    ('原告/申请人', 'plaintiff', 'text', 28.5), ('被告/被申请人', 'defendant', 'text', 44.0),
    ('我方法律地位', 'role', 'center', 17.0), ('受理机关', 'authority', 'text', 26.4), ('请求', 'claim', 'text', 62.0),
    ('结果', 'result', 'text', 26.3), ('阶段', 'stage', 'center', 11.5), ('请求金额', 'claim_amount', 'money', 14.5),
    ('判裁决金额', 'award_amount', 'money', 15.5), ('裁决比', 'award_ratio', 'pct', 11.2), ('办理方', 'handler', 'center', 10.5),
    ('开庭日期', 'hearing_date', 'date', 13.2), ('进度', 'status', 'status', 9.5), ('结束/结案日期', 'closed_date', 'date', 14.9),
    ('代理', 'agent', 'text', 18.7), ('保全情况', 'preservation', 'text', 17.1), ('备注', 'remark', 'text', 34.3),
]
_CASE_EXTRA_SPEC = [
    ('序号', 'legacy_no', 'seq', 6.8), ('案号', 'case_no', 'code', 27.3), ('承办人', 'owner', 'center', 10.5),
    ('优先级', 'priority', 'center', 9.0), ('机关层级', 'court_level', 'center', 10.5), ('所在地', 'region', 'center', 12.0),
    ('金额说明', 'amount_note', 'text', 30.0), ('开庭说明', 'hearing_note', 'text', 26.0),
    ('最后更新人', 'updated_by', 'center', 12.0), ('最后更新时间', 'updated_at', 'center', 17.5),
]


def _cases_ledger_xlsx(rows: List[Any], keep_order: bool = False) -> bytes:
    recs = [dict(r) for r in rows]
    if not keep_order:
        recs.sort(key=lambda d: (d.get('legacy_no') is None, d.get('legacy_no') or 0, d.get('id') or 0))
    main_rows: List[List[Any]] = []
    extra_rows: List[List[Any]] = []
    for d in recs:
        ca, aa, ar = d.get('claim_amount'), d.get('award_amount'), d.get('award_ratio')
        note = str(d.get('amount_note') or '').strip()
        c_txt = a_txt = None
        if note and not note.startswith('[非涉司') and '非对公司诉求' not in note:
            if ca is None and aa is None and ' / ' in note:
                c_txt, a_txt = note.split(' / ', 1)
            elif ca is None:
                c_txt = note
            elif aa is None:
                a_txt = note
        out = []
        for _h, k, _kind, _w in _CASE_LEDGER_SPEC:
            if k == 'claim_amount':
                out.append(ca if ca is not None else c_txt)
            elif k == 'award_amount':
                out.append(aa if aa is not None else a_txt)
            elif k == 'award_ratio':
                if isinstance(ca, (int, float)) and isinstance(aa, (int, float)):
                    out.append(lambda r: f'=IFERROR(O{r}/N{r},0)')
                elif isinstance(ar, (int, float)) and not (aa is None and float(ar) == 0.0):
                    out.append(float(ar))
                else:
                    out.append(None)
            elif k == 'hearing_date':
                out.append(d.get('hearing_date') or d.get('hearing_note'))
            else:
                out.append(d.get(k))
        main_rows.append(out)
        ex = []
        for _h, k, _kind, _w in _CASE_EXTRA_SPEC:
            v = d.get(k)
            if k == 'amount_note' and d.get('exclude_amount_stats') and '非涉司' not in str(v or ''):
                v = ('[非涉司诉求·不计统计] ' + str(v or '')).strip()
            elif k == 'updated_at' and v:
                v = str(v).replace('T', ' ')[:16]
            ex.append(v)
        extra_rows.append(ex)

    def spec(title, sp, rows_, zoom, freeze):
        return {'title': title, 'headers': [x[0] for x in sp], 'kinds': [x[2] for x in sp],
                'widths': [x[3] for x in sp], 'rows': rows_, 'zoom': zoom, 'freeze': freeze, 'row_height': 22.0}

    return _ledger_book_bytes([
        spec('案件台账', _CASE_LEDGER_SPEC, main_rows, 105, 'D2'),
        spec('系统补充信息', _CASE_EXTRA_SPEC, extra_rows, 100, 'C2'),
    ])



import contextlib
import contextvars
import threading

_EXPORT_STAMP_CTX: contextvars.ContextVar[Optional[Tuple[Any, str, str]]] = contextvars.ContextVar('export_stamp_ctx', default=None)
_OA_STATIC_CACHE: Dict[str, Any] = {'sig': None, 'data': b''}
_OA_STATIC_LOCK = threading.Lock()


@contextlib.contextmanager
def _export_stamp_ctx(user: Optional[Dict[str, Any]], ip: str, sys_name: str):
    token = _EXPORT_STAMP_CTX.set((user, ip, sys_name))
    try:
        yield
    finally:
        _EXPORT_STAMP_CTX.reset(token)


def _stamp_wb_confidential(wb: Any, user: Optional[Dict[str, Any]], ip: str, sys_name: str) -> None:
    """在内存存盘前零拷贝注入 Excel 保密属性、打印页眉页脚与「保密与版权声明」工作表。"""
    try:
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    except Exception:
        return

    op_name = (user or {}).get('display_name') or '内部法务人员'
    op_user = (user or {}).get('username') or ''
    ts_str = dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    day_str = ts_str[:10]

    wb.properties.creator = op_name
    wb.properties.lastModifiedBy = op_name
    wb.properties.title = f'{sys_name} - 内部保密文件 严禁外传'
    wb.properties.subject = f'{sys_name}（内部保密台账）'
    wb.properties.description = f'导出人：{op_name}({op_user}) | 导出时间：{ts_str} | 来源IP：{ip} | 未经授权严禁外传'

    for ws in wb.worksheets:
        try:
            ws.oddHeader.center.text = f'内部保密文件 · 严禁外传 · {sys_name}'
            ws.oddHeader.center.size = 9
            ws.oddFooter.right.text = f'导出人：{op_name} · {day_str} · 第 &P / &N 页'
            ws.oddFooter.right.size = 9
        except Exception:
            pass

    if '保密与版权声明' in wb.sheetnames:
        del wb['保密与版权声明']
    sw = wb.create_sheet('保密与版权声明')
    sw.views.sheetView[0].showGridLines = False
    sw.column_dimensions['A'].width = 22
    sw.column_dimensions['B'].width = 68

    rows_meta = [
        ('密级与流转要求', '内部保密文件 · 严禁未经授权复制、转发或带出集团内网'),
        ('所属系统', f'{sys_name}（示例科技有限公司）'),
        ('导出操作人', f'{op_name}（账号：{op_user or "—"}）'),
        ('导出时间', ts_str),
        ('来源 IP', ip or '—'),
        ('软件著作权声明', '© 2026 示例科技有限公司 · 专有软件与数据资产 · 未经授权禁止逆向、转售或外部使用'),
    ]
    thin = Side(style='thin', color='E4E4E7')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    sw.cell(row=1, column=1, value='保密与软件版权溯源声明').font = Font(name='Microsoft YaHei', size=13, bold=True, color='18181B')
    sw.row_dimensions[1].height = 28
    for idx, (k, v) in enumerate(rows_meta, start=2):
        sw.row_dimensions[idx].height = 24
        c1 = sw.cell(row=idx, column=1, value=k)
        c2 = sw.cell(row=idx, column=2, value=v)
        c1.font = Font(name='Microsoft YaHei', size=10, bold=True, color='3F3F46')
        c1.fill = PatternFill('solid', fgColor='F4F4F5')
        c2.font = Font(name='Microsoft YaHei', size=10, color='18181B')
        c1.alignment = Alignment(vertical='center', horizontal='left')
        c2.alignment = Alignment(vertical='center', horizontal='left', wrap_text=True)
        c1.border = border
        c2.border = border


def _maybe_stamp_wb(wb: Any) -> None:
    ctx = _EXPORT_STAMP_CTX.get(None)
    if ctx:
        _stamp_wb_confidential(wb, ctx[0], ctx[1], ctx[2])


_XLSX_EXPORT_CACHE: Dict[Any, bytes] = {}
_XLSX_CACHE_LOCK = threading.Lock()


def _xlsx_cache_get(key: Any) -> Optional[bytes]:
    with _XLSX_CACHE_LOCK:
        return _XLSX_EXPORT_CACHE.get(key)


def _xlsx_cache_put(key: Any, val: bytes) -> None:
    with _XLSX_CACHE_LOCK:
        if len(_XLSX_EXPORT_CACHE) >= 16:
            _XLSX_EXPORT_CACHE.pop(next(iter(_XLSX_EXPORT_CACHE)), None)
        _XLSX_EXPORT_CACHE[key] = val


def _audit_export_async(u: Optional[Dict[str, Any]], *args: Any) -> None:
    """导出只读响应不再阻塞等待 SMB SQLite 写锁，后台线程异步写入审计链。"""
    u_copy = dict(u) if u else None

    def _job() -> None:
        try:
            with db_session(write=True) as conn:
                audit_append(conn, u_copy, *args)
        except Exception:
            pass

    threading.Thread(target=_job, daemon=True, name='async-export-audit').start()


def _export_cases_response(request: Request, force_fmt: Optional[str] = None) -> Response:
    u = require_user(request)
    q = dict(request.query_params)
    fmt = (force_fmt or q.get('format') or 'xlsx').lower()
    ip = client_ip(request)

    headers = [
        '序号', '收案日期', '案号', '案件类型', '立案案由', '归属部门', '原告/申请人',
        '被告/被申请人', '我方法律地位', '受理机关', '机关层级', '所在地', '请求', '结果',
        '阶段', '请求金额', '判裁决金额', '裁决比', '金额说明', '办理方', '开庭日期', '开庭说明',
        '进度', '结束/结案日期', '代理', '保全情况', '备注', '承办人', '优先级',
        '最后更新人', '最后更新时间',
    ]
    keys = [
        'legacy_no', 'received_date', 'case_no', 'case_type', 'cause', 'dept', 'plaintiff',
        'defendant', 'role', 'authority', 'court_level', 'region', 'claim', 'result',
        'stage', 'claim_amount', 'award_amount', 'award_ratio', 'amount_note', 'handler',
        'hearing_date', 'hearing_note', 'status', 'closed_date', 'agent', 'preservation',
        'remark', 'owner', 'priority', 'updated_by', 'updated_at',
    ]

    sort_key = q.get('sort') or 'received_date'
    sort_col = SORTS.get(sort_key, 'c.received_date')
    order_dir = 'ASC' if (q.get('order') or 'desc').lower() == 'asc' else 'DESC'
    excl_prefix = 'COALESCE(c.exclude_amount_stats, 0) ASC, ' if sort_key in ('claim_amount', 'award_amount') else ''
    order_sql = f'{excl_prefix}({sort_col} IS NULL OR {sort_col} = "") ASC, {sort_col} {order_dir}, c.id DESC'

    with db_session(write=False) as conn:
        clause, args = build_case_filters(q)
        rows = conn.execute(
            f'SELECT c.* FROM cases c{clause} ORDER BY {order_sql}',
            args,
        ).fetchall()
    _audit_export_async(
        u, 'export', 'case', 'filtered', None,
        f'导出案件台账 {len(rows)} 条（{fmt.upper()}）',
        {'count': len(rows), 'format': fmt, 'filter': {k: v for k, v in q.items() if k != 'format'}},
        ip,
    )

    export_rows: List[List[Any]] = []
    for r in rows:
        item_row: List[Any] = []
        excl = bool(r['exclude_amount_stats']) if 'exclude_amount_stats' in r.keys() else False
        for k in keys:
            val = r[k]
            if k == 'award_ratio':
                if val is None or (r['award_amount'] is None and float(val or 0) == 0.0):
                    val = ''
            elif k == 'amount_note' and excl:
                note_s = (str(val).strip() if val else '')
                if '非涉司' not in note_s:
                    val = ('[非涉司诉求·不计统计] ' + note_s).strip()
            item_row.append(val if val is not None else '')
        export_rows.append(item_row)

    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    if fmt == 'xlsx':
        ck = (dbm.get_data_epoch(), 'cases', tuple(sorted(q.items())), u.get('username') or '', dt.date.today().isoformat())
        xlsx_bytes = _xlsx_cache_get(ck)
        if xlsx_bytes is None:
            with _export_stamp_ctx(u, ip, '诉讼案件管理系统'):
                xlsx_bytes = _cases_ledger_xlsx(rows, keep_order=(sort_key in ('claim_amount', 'award_amount')))
            _xlsx_cache_put(ck, xlsx_bytes)
        return Response(
            content=xlsx_bytes,
            media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f'attachment; filename="cases_{stamp}.xlsx"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for er in export_rows:
        writer.writerow(er)
    writer.writerow([])
    writer.writerow([f'# 内部保密文件 严禁外传 | 导出人：{u["display_name"]}({u["username"]}) | 时间：{dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | IP：{ip}'])
    csv_bytes = ('\ufeff' + buf.getvalue()).encode('utf-8')
    return Response(
        content=csv_bytes,
        media_type='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="cases_{stamp}.csv"'},
    )


@app.get('/api/export/xlsx')
def api_export_xlsx(request: Request) -> Response:
    return _export_cases_response(request, force_fmt='xlsx')


@app.post('/api/export/table-xlsx')
async def api_export_table_xlsx(request: Request) -> Response:
    tu = require_user(request)
    body = await read_body(request)
    headers = [str(x) for x in (body.get('headers') or [])]
    rows = body.get('rows') or []
    sheet = str(body.get('sheet') or '导出清单')
    with _export_stamp_ctx(tu, client_ip(request), '诉讼案件管理系统'):
        xlsx_bytes = _build_styled_xlsx_bytes(sheet_title=sheet, headers=headers, rows=rows)
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    return Response(
        content=xlsx_bytes,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="export_{stamp}.xlsx"'},
    )


@app.get('/api/export/csv')
def api_export_csv(request: Request) -> Response:
    return _export_cases_response(request, force_fmt='csv')


@app.get('/api/export')
def api_export(request: Request) -> Response:
    return _export_cases_response(request)


@app.get('/api/import/preview')
def api_import_preview(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    try:
        return ledger_preview()
    except ValueError as exc:
        raise APIError(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise APIError(500, f'读取台账失败：{exc!r}') from exc


@app.post('/api/import/apply')
def api_import_apply(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    run, res = run_ledger_sync(u, client_ip(request), 'manual')
    if run['status'] == 'error':
        raise APIError(400, run['message'] or '同步失败')
    return {'ok': True, 'safety': run.get('safety'), 'new': run['new'], 'changed': run['changed'],
            'unchanged': run['unchanged'], 'missing': (res or {}).get('missing', 0), 'run': run}



# ==================== v18 台账每日定时同步 / 手动同步 / 撤销同步 / 回滚影响预览 ====================
LEDGER_SYSTEM_ACTOR = {'id': None, 'username': 'system', 'display_name': '系统定时同步', 'role': 'admin'}
_LEDGER_SYNC_LOCK = threading.Lock()
_IMPACT_SKIP_ACTIONS = ('login', 'login_failed', 'logout', 'export', 'backup', 'reveal_secret')
_MAIN_TABLE = 'cases'
_MAIN_UNIT = '条案件程序记录'


def _file_sha256(fp: str) -> str:
    h = hashlib.sha256()
    with open(fp, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _ledger_file() -> str:
    return dbm._resolve_latest_case_ledger()


def _ledger_engine_apply(actor: Dict[str, Any], ip: Optional[str]) -> Dict[str, Any]:
    pv, safety = ledger_apply(actor, ip)
    return {'new': pv['new'], 'changed': pv['changed'], 'unchanged': pv['unchanged'],
            'missing': pv.get('missing', 0), 'safety': safety, 'ledger': pv.get('ledger')}


def run_ledger_sync(actor: Dict[str, Any], ip: Optional[str], trigger: str) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    with _LEDGER_SYNC_LOCK:
        run: Dict[str, Any] = {
            'id': dt.datetime.now().strftime('%Y%m%d%H%M%S%f'), 'ts': now_iso(), 'trigger': trigger,
            'actor': actor.get('display_name') or '', 'status': '', 'new': 0, 'changed': 0, 'unchanged': 0,
            'safety': None, 'ledger': '', 'sha': '', 'message': '',
        }
        res: Optional[Dict[str, Any]] = None
        try:
            fp = _ledger_file()
            run['ledger'] = os.path.basename(fp or '')
            if not fp or not os.path.isfile(fp):
                raise ValueError(f'未找到台账文件：{fp}')
            run['sha'] = _file_sha256(fp)[:16]
            if trigger == 'auto' and run['sha'] == dbm.ledger_sync_state().get('skip_sha'):
                run['status'] = 'skipped'
                run['message'] = '台账未更新，上次撤销的同步不再自动执行'
            else:
                res = _ledger_engine_apply(actor, ip)
                run['new'] = int(res.get('new') or 0)
                run['changed'] = int(res.get('changed') or 0)
                run['unchanged'] = int(res.get('unchanged') or 0)
                run['safety'] = res.get('safety')
                run['status'] = 'ok' if res.get('safety') else 'nochange'
        except Exception as exc:  # noqa: BLE001
            run['status'] = 'error'
            run['message'] = (getattr(exc, 'detail', None) or getattr(exc, 'message', None) or str(exc))[:300]
        dbm.ledger_sync_record(run)
        return run, res


def _ledger_next_run(st: Dict[str, Any]) -> str:
    cfg = st['config']
    if not cfg.get('enabled'):
        return ''
    now = dt.datetime.now()
    hh, mm = [int(x) for x in cfg['at'].split(':')]
    today = now.strftime('%Y-%m-%d')
    done_today = any(r.get('trigger') == 'auto' and str(r.get('ts', '')).startswith(today) for r in st['runs'])
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if done_today:
        target = target + dt.timedelta(days=1)
    elif now >= target:
        return '即将执行'
    return target.strftime('%m-%d %H:%M')


def ledger_sync_scheduler(stop_event: Optional[threading.Event] = None) -> None:
    if stop_event and stop_event.wait(90):
        return
    while not (stop_event and stop_event.is_set()):
        try:
            st = dbm.ledger_sync_state()
            cfg = st['config']
            if cfg.get('enabled'):
                now = dt.datetime.now()
                hh, mm = [int(x) for x in cfg['at'].split(':')]
                today = now.strftime('%Y-%m-%d')
                done = any(r.get('trigger') == 'auto' and str(r.get('ts', '')).startswith(today) for r in st['runs'])
                if (now.hour, now.minute) >= (hh, mm) and not done:
                    run, _ = run_ledger_sync(LEDGER_SYSTEM_ACTOR, None, 'auto')
                    log(f"[台账同步] 定时同步：{run['status']} 新增 {run['new']} / 更新 {run['changed']} {run['message']}")
        except Exception as exc:  # noqa: BLE001
            log(f'[台账同步] 调度异常：{exc!r}')
        if stop_event:
            if stop_event.wait(120):
                break
        else:
            time.sleep(120)


@app.get('/api/ledger-sync')
def api_ledger_sync_state(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    st = dbm.ledger_sync_state()
    fp, mtime = '', ''
    try:
        fp = _ledger_file() or ''
        if fp and os.path.isfile(fp):
            mtime = dt.datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M')
    except Exception:  # noqa: BLE001
        pass
    return {
        'config': st['config'], 'runs': st['runs'][:30], 'skip_sha': st.get('skip_sha') or '',
        'next_run': _ledger_next_run(st), 'ledger': fp, 'ledger_name': os.path.basename(fp), 'ledger_mtime': mtime,
    }


@app.put('/api/ledger-sync/config')
async def api_ledger_sync_config(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    try:
        cfg = dbm.ledger_sync_set_config(bool(body.get('enabled')), str(body.get('at') or ''))
    except ValueError as exc:
        raise APIError(400, str(exc)) from exc
    with db_session(write=True) as conn:
        audit_append(conn, u, 'update', 'system', 'ledger_sync', None,
                     f"台账定时同步设置：{'开启' if cfg['enabled'] else '关闭'}，每天 {cfg['at']}", cfg, client_ip(request))
    return {'ok': True, 'config': cfg}


@app.post('/api/ledger-sync/run')
def api_ledger_sync_run(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    run, _ = run_ledger_sync(u, client_ip(request), 'manual')
    if run['status'] == 'error':
        raise APIError(400, run['message'] or '同步失败')
    return {'ok': True, 'run': run}


@app.post('/api/ledger-sync/undo')
async def api_ledger_sync_undo(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    rid = str(body.get('run_id') or '')
    run = dbm.ledger_sync_find(rid)
    if not run or run.get('status') != 'ok' or not run.get('safety'):
        raise APIError(400, '该同步记录不可撤销')
    if run.get('reverted'):
        raise APIError(400, '该次同步已撤销')
    try:
        safety = restore_backup(run['safety'], u, client_ip(request))
    except ValueError as exc:
        raise APIError(400, str(exc)) from exc
    dbm.ledger_sync_mark_reverted(rid, u.get('display_name') or '', safety)
    return {'ok': True, 'safety': safety, 'restored': run['safety']}


@app.get('/api/backups/impact')
def api_backup_impact(request: Request, name: str = Query('')) -> Dict[str, Any]:
    require_user(request, ['admin'])
    clean = (name or '').strip()
    if not BACKUP_NAME_RE.match(clean):
        raise APIError(400, '备份文件名非法')
    fp = os.path.join(BACKUP_DIR, clean)
    if not os.path.isfile(fp):
        raise APIError(404, '备份文件不存在')
    m = re.search(r'-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-', clean)
    ts = '%s-%s-%s %s:%s:%s' % m.groups() if m else ''
    snap_count = None
    try:
        sc = sqlite3.connect(fp)
        try:
            snap_count = sc.execute(f'SELECT COUNT(*) FROM {_MAIN_TABLE}').fetchone()[0]
        finally:
            sc.close()
    except Exception:  # noqa: BLE001
        snap_count = None
    ph = ','.join('?' * len(_IMPACT_SKIP_ACTIONS))
    with db_session() as conn:
        cur_count = conn.execute(f'SELECT COUNT(*) c FROM {_MAIN_TABLE}').fetchone()['c']
        n = conn.execute(f'SELECT COUNT(*) c FROM audit_log WHERE ts > ? AND action NOT IN ({ph})',
                         (ts, *_IMPACT_SKIP_ACTIONS)).fetchone()['c']
        ops = [dict(r) for r in conn.execute(
            f'SELECT ts, actor_name, action, summary FROM audit_log WHERE ts > ? AND action NOT IN ({ph}) ORDER BY id DESC LIMIT 12',
            (ts, *_IMPACT_SKIP_ACTIONS))]
    return {'name': clean, 'ts': ts, 'snapshot_count': snap_count, 'current_count': cur_count,
            'unit_label': _MAIN_UNIT, 'ops_count': n, 'ops': ops}


# 拦截未匹配的 /api/* 路径，避免被下方 StaticFiles 吞为 404 HTML
@app.api_route('/api/{rest_of_path:path}', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def api_not_found(rest_of_path: str) -> JSONResponse:
    raise APIError(404, f'接口不存在：/api/{rest_of_path}')


# ================================================================ 8. 静态资源挂载（必须在所有 /api/* 之后）
import mimetypes
import webbrowser

# 强制修正 Windows 注册表可能将 .js 映射为 text/plain 导致浏览器拒绝加载 ES Module 的问题
mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('application/javascript', '.mjs')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('image/svg+xml', '.svg')

os.makedirs(WEB_DIR, exist_ok=True)


import gzip as _gzip
import hashlib as _hashlib

_WEB_RAM_CACHE: Dict[str, Tuple[bytes, Optional[bytes], str, str, str]] = {}
_WEB_RAM_LOCK = threading.Lock()
_WEB_LOAD_LOCK = threading.Lock()
_WEB_GZ_EXTS = {'.html', '.js', '.mjs', '.css', '.svg', '.json', '.txt', '.xml'}


def _pack_web_entry(rel: str, raw: bytes) -> Tuple[bytes, Optional[bytes], str, str, str]:
    ext = os.path.splitext(rel)[1].lower()
    mt, _ = mimetypes.guess_type(rel)
    if not mt:
        if ext == '.woff2':
            mt = 'font/woff2'
        elif ext == '.woff':
            mt = 'font/woff'
        else:
            mt = 'application/octet-stream'
    if mt.startswith('text/') or mt in ('application/javascript', 'application/json', 'image/svg+xml'):
        mt = f'{mt}; charset=utf-8'
    gz = _gzip.compress(raw, compresslevel=6) if (ext in _WEB_GZ_EXTS and len(raw) >= 512) else None
    etag = f'"{_hashlib.md5(raw).hexdigest()[:16]}"'
    if rel.startswith('assets/'):
        cc = 'public, max-age=31536000, immutable'
    elif rel == 'index.html':
        cc = 'no-cache, must-revalidate'
    else:
        cc = 'public, max-age=86400'
    return (raw, gz, mt, etag, cc)


def _load_web_ram_cache() -> None:
    if not _WEB_LOAD_LOCK.acquire(blocking=False):
        return
    try:
        fresh: Dict[str, Tuple[bytes, Optional[bytes], str, str, str]] = {}
        guard_zip_path = os.path.join(DATA_DIR, '_sys_guard.zip')
        if os.path.isfile(guard_zip_path):
            try:
                import zipfile as _zipfile
                with _zipfile.ZipFile(guard_zip_path, 'r') as gzf:
                    for info in gzf.infolist():
                        rel_p = info.filename.replace('\\', '/')
                        if rel_p.endswith('/') or not rel_p.startswith('web/'):
                            continue
                        rel = rel_p[4:]
                        if not rel:
                            continue
                        fresh[rel] = _pack_web_entry(rel, gzf.read(info.filename))
            except Exception:
                fresh.clear()
        if not fresh and os.path.isdir(WEB_DIR):
            for cur_root, _, files in os.walk(WEB_DIR):
                for fn in files:
                    fp = os.path.join(cur_root, fn)
                    rel = os.path.relpath(fp, WEB_DIR).replace('\\', '/')
                    try:
                        with open(fp, 'rb') as f:
                            raw = f.read()
                    except OSError:
                        continue
                    fresh[rel] = _pack_web_entry(rel, raw)
        if fresh:
            with _WEB_RAM_LOCK:
                _WEB_RAM_CACHE.clear()
                _WEB_RAM_CACHE.update(fresh)
    finally:
        _WEB_LOAD_LOCK.release()


def _serve_web_ram(rel: str, request: Request) -> Optional[Response]:
    with _WEB_RAM_LOCK:
        item = _WEB_RAM_CACHE.get(rel)
    if item is None:
        return None
    raw, gz, mt, etag, cc = item
    inm = request.headers.get('if-none-match', '')
    if etag and inm == etag:
        return Response(status_code=304, headers={'ETag': etag, 'Cache-Control': cc})
    ae = request.headers.get('accept-encoding', '')
    if gz is not None and 'gzip' in ae:
        return Response(
            content=gz,
            media_type=mt,
            headers={'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding', 'ETag': etag, 'Cache-Control': cc},
        )
    return Response(content=raw, media_type=mt, headers={'ETag': etag, 'Cache-Control': cc})


@app.get('/', include_in_schema=False)
def serve_index(request: Request) -> Response:
    resp = _serve_web_ram('index.html', request)
    if resp is not None:
        return resp
    index_fp = os.path.join(WEB_DIR, 'index.html')
    if os.path.isfile(index_fp):
        return FileResponse(index_fp, media_type='text/html; charset=utf-8', headers={'Cache-Control': 'no-cache, must-revalidate'})
    return Response('诉讼案件管理系统 前端资源尚未就绪', media_type='text/plain; charset=utf-8')


@app.get('/assets/{asset_path:path}', include_in_schema=False)
def serve_web_asset(asset_path: str, request: Request) -> Response:
    rel = f'assets/{asset_path}'.lstrip('/')
    resp = _serve_web_ram(rel, request)
    if resp is not None:
        return resp
    fp = os.path.join(WEB_DIR, 'assets', asset_path)
    if os.path.isfile(fp):
        return FileResponse(fp, headers={'Cache-Control': 'public, max-age=31536000, immutable'})
    raise HTTPException(status_code=404, detail='Not found')


@app.get('/brand-icon.png', include_in_schema=False)
def serve_brand_icon(request: Request) -> Response:
    resp = _serve_web_ram('brand-icon.png', request)
    if resp is not None:
        return resp
    fp = os.path.join(WEB_DIR, 'brand-icon.png')
    if os.path.isfile(fp):
        return FileResponse(fp, headers={'Cache-Control': 'public, max-age=86400'})
    raise HTTPException(status_code=404, detail='Not found')


app.mount('/', StaticFiles(directory=WEB_DIR, html=True), name='web')


# ================================================================ 启动入口
def _ensure_headless_streams() -> None:
    """当通过 pythonw.exe 无窗口后台启动时，sys.stdout/stderr 为 None，需重定向以防 uvicorn 报错。"""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')  # noqa: SIM115
    if sys.stderr is None:
        try:
            os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
            sys.stderr = open(LOG_PATH, 'a', encoding='utf-8', buffering=1)  # noqa: SIM115
        except OSError:
            sys.stderr = open(os.devnull, 'w', encoding='utf-8')  # noqa: SIM115


def main() -> int:
    _ensure_headless_streams()
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:  # noqa: BLE001
        pass

    ensure_initialized(start_daemons=False)
    ok, holder = dbm.acquire_instance_lock()
    if not ok:
        url = f"http://{holder.get('ip') or holder.get('host')}:{holder.get('port', PORT)}"
        print('=' * 64)
        print(f"  已有团队成员正在值守运行服务：{holder.get('host')}（IP {holder.get('ip')}）")
        print(f'  正在为你打开团队访问地址：{url}')
        print('  本机无需重复启动第二个服务实例。')
        print('=' * 64)
        if not os.environ.get('CASE_NO_BROWSER'):
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                pass
        return 42

    urls = get_lan_urls(PORT)
    log('=' * 64)
    log(f'  诉讼案件管理系统 V2 (FastAPI) 已启动 · v{APP_VERSION}')
    log(f'  本机访问：http://127.0.0.1:{PORT}')
    for u_str in urls:
        log(f'  团队局域网访问：{u_str}')
    log(f'  值守心跳锁：{INSTANCE_HOST} (PID {INSTANCE_PID})，失联 {LOCK_TTL} 秒后允许同事自动接管')
    log(f'  数据库路径：{DB_PATH} (journal={JOURNAL})')
    log(f'  自动备份：{BACKUP_DIR}（每日 {BACKUP_AT} + 每 {BACKUP_EVERY_HOURS:g} 小时，保留 {BACKUP_KEEP} 份）')
    if not os.environ.get('CASE_NO_BROWSER'):
        def _delayed_open() -> None:
            time.sleep(1.2)
            try:
                webbrowser.open(f'http://127.0.0.1:{PORT}')
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=_delayed_open, daemon=True).start()
    log('  停止服务：按 Ctrl + C 或运行 停止.bat')
    log('=' * 64)

    try:
        uvicorn.run(
            app,
            host=HOST,
            port=PORT,
            log_level='warning',
            access_log=False,
        )
    finally:
        release_instance_lock()
        log('服务已停止，值守锁已释放')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
