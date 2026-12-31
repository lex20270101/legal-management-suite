#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Proprietary Software (C) 2026 示例科技有限公司. All Rights Reserved.
"""
知识产权管理系统 —— FastAPI 主服务端 (server.py)
默认监听端口：8002（环境变量 CASE_PORT 可配置，与 8770 旧系统、8001 案件系统 V2 完全隔离）。
会话 Cookie：ipsid（避免与同浏览器下 8001 的 sid 串号）。
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
sys.dont_write_bytecode = True
import threading
import time
import urllib.parse
import webbrowser
from typing import Any, Dict, List, Optional, Sequence, Tuple

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import database as dbm
import archive_extractor as _archive_ext
from database import (
    ALL_EXT,
    APP_NAME,
    APP_STARTED_AT,
    APP_VERSION,
    ASSET_COMMON,
    ASSET_TYPES,
    get_effective_asset_types,
    BACKUP_AT,
    BACKUP_DIR,
    BACKUP_EVERY_HOURS,
    BACKUP_KEEP,
    BACKUP_NAME_RE,
    COOKIE_NAME,
    DATA_DIR,
    DB_PATH,
    DEFAULT_SETTINGS,
    DICT_DEFAULTS,
    DICT_DOMAINS,
    DICT_SOURCES,
    ENUMS,
    FIELD_LABEL,
    HOST,
    INSTANCE_HOST,
    INSTANCE_PID,
    JOURNAL,
    LOCK_TTL,
    LOG_PATH,
    MIGRATIONS,
    PORT,
    RESOURCES,
    ROLE_LABEL,
    SESSION_HOURS,
    TYPE_EXT,
    UPLOAD_DIR,
    UPLOAD_MAX_BYTES,
    WEB_DIR,
    asset_from_row,
    audit_append,
    backup_scheduler,
    build_info,
    clean_username,
    clean_value,
    compute_deadlines,
    db_session,
    enrich_asset,
    gen_password,
    gen_username,
    get_lan_ips,
    get_lan_urls,
    hash_password,
    heartbeat_loop,
    init_db,
    insert_asset,
    lan_ip,
    license_state,
    list_backups,
    load_all_assets,
    load_settings,
    log,
    meta_get,
    meta_set,
    norm_date,
    now_iso,
    read_instance_lock,
    release_instance_lock,
    restore_backup,
    safe_filename,
    schema_version,
    snapshot,
    split_asset,
    upload_path,
    valid_username,
    verify_chain,
    verify_password,
)

NICE_CLASSES: Dict[int, str] = {
    1: '化学原料', 2: '颜料油漆', 3: '日化用品', 4: '燃料油脂', 5: '医药',
    6: '金属材料', 7: '机械设备', 8: '手工器械', 9: '科学仪器', 10: '医疗器械',
    11: '灯具空调', 12: '运输工具', 13: '军火烟火', 14: '珠宝钟表', 15: '乐器',
    16: '办公用品', 17: '橡胶制品', 18: '皮革皮具', 19: '建筑材料', 20: '家具',
    21: '厨房洁具', 22: '绳网袋篷', 23: '纱线丝', 24: '布料床单', 25: '服装鞋帽',
    26: '钮扣拉链', 27: '地毯席垫', 28: '健身器材', 29: '食品', 30: '方便食品',
    31: '饲料种籽', 32: '啤酒饮料', 33: '酒', 34: '烟草烟具', 35: '广告销售',
    36: '金融物管', 37: '建筑修理', 38: '通讯服务', 39: '运输贮藏', 40: '材料加工',
    41: '教育娱乐', 42: '设计研究', 43: '餐饮住宿', 44: '医疗园艺', 45: '社会法律',
}

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp'}
EVIDENCE_BAD_EXTS = {'.exe', '.bat', '.cmd', '.vbs', '.ps1', '.com', '.scr', '.msi', '.dll'}

# ---------------------------------------------------------------- 登录节流 (5次/10分钟)
LOGIN_MAX_FAIL = int(os.environ.get('CASE_LOGIN_MAX_FAIL', '5'))
LOGIN_LOCK_MIN = int(os.environ.get('CASE_LOGIN_LOCK_MIN', '10'))
_login_state: Dict[str, Dict[str, float]] = {}
_login_lock = threading.Lock()


def login_blocked(key: str) -> int:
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
                threading.Thread(target=backup_scheduler, args=(_stop_event,), daemon=True, name='ip-backup').start()
                threading.Thread(target=ledger_sync_scheduler, args=(_stop_event,), daemon=True, name='ledger-sync').start()
                threading.Thread(target=heartbeat_loop, args=(_stop_event,), daemon=True, name='ip-heartbeat').start()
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
    try:
        with db_session(write=False) as _wc:
            _wi = [dict(r) for r in _wc.execute('SELECT * FROM assets ORDER BY id').fetchall()]
            _ip_ledger_xlsx(_wc, _wi, full=True)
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
    title=APP_NAME,
    version=APP_VERSION,
    docs_url='/api/docs',
    redoc_url=None,
    openapi_url='/api/openapi.json',
    lifespan=lifespan,
)


@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    payload: Dict[str, Any] = {'error': exc.message, 'detail': exc.message, 'message': exc.message}
    payload.update(exc.extra)
    return JSONResponse(status_code=exc.status_code, content=payload)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    msg = str(exc.detail)
    return JSONResponse(status_code=exc.status_code, content={'error': msg, 'detail': msg, 'message': msg})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    msg = '请求参数格式不合法'
    return JSONResponse(status_code=422, content={'error': msg, 'detail': exc.errors(), 'message': msg})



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


async def read_upload_bytes(up: UploadFile) -> bytes:
    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await up.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > UPLOAD_MAX_BYTES:
            raise APIError(413, f'上传文件大小超过上限（最大 {UPLOAD_MAX_BYTES // (1024 * 1024)} MB）')
        chunks.append(chunk)
    data = b''.join(chunks)
    if not data:
        raise APIError(422, '上传文件内容为空')
    return data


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
        'must_change_pwd': int(u.get('must_change_pwd') or 0) == 1,
    }


def get_current_user_optional(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get(COOKIE_NAME)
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


def _page_params(q: Dict[str, Any], default_size: int = 50, max_size: int = 2000) -> Tuple[int, int]:
    try:
        page = max(int(q.get('page') or 1), 1)
    except (TypeError, ValueError):
        page = 1
    try:
        size = min(max(int(q.get('size') or default_size), 1), max_size)
    except (TypeError, ValueError):
        size = default_size
    return page, size


# ================================================================ 1. 认证与会话 API
@app.get('/api/health')
def api_health() -> Dict[str, Any]:
    return {'ok': True, 'time': now_iso(), 'version': APP_VERSION, 'ui_ver': '20261224_v35', 'port': PORT, 'app': APP_NAME}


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
                conn, {'id': None, 'display_name': username or '未知'},
                'login_failed', 'user', username, None, '账号不存在或已停用', None, ip,
            )
            conn.commit()
            raise APIError(401, '账号或口令不正确')

        if not verify_password(password, r['password_hash'], r['salt']):
            audit_append(
                conn, {'id': r['id'], 'display_name': r['display_name']},
                'login_failed', 'user', r['username'], None, '口令错误', None, ip,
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
            conn, {'id': r['id'], 'display_name': r['display_name']},
            'login', 'user', r['username'], None, '登录成功', None, ip,
        )
        u_dict = dict(r)
        u_dict['last_login_at'] = ts

    payload = user_payload(u_dict)
    resp = JSONResponse(content={'ok': True, 'authenticated': True, 'user': payload, 'remember': remember})
    cookie_kwargs: Dict[str, Any] = {
        'key': COOKIE_NAME,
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
    token = request.cookies.get(COOKIE_NAME)
    ip = client_ip(request)
    with db_session(write=True) as conn:
        if token:
            conn.execute('DELETE FROM sessions WHERE token_hash=?',
                         (hashlib.sha256(token.encode('utf-8')).hexdigest(),))
        if u:
            audit_append(conn, u, 'logout', 'user', u['username'], None, '退出登录', None, ip)
    resp = JSONResponse(content={'ok': True})
    resp.delete_cookie(key=COOKIE_NAME, path='/')
    return resp


@app.get('/api/me')
def api_me(request: Request) -> Response:
    u = get_current_user_optional(request)
    if not u:
        return JSONResponse(content={'authenticated': False, 'user': None})
    body_data = {'authenticated': True, 'user': user_payload(u)}
    resp = JSONResponse(content=body_data)
    # 长效记住登录会话自动滑动续期（距过期不足 85 天且原本 >24 小时则自动顺延至 90 天）
    token = request.cookies.get(COOKIE_NAME)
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
                        key=COOKIE_NAME,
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
        conn.execute('UPDATE users SET password_hash=?, salt=?, must_change_pwd=0 WHERE id=?', (ph, salt, u['id']))
        cur_sid = request.cookies.get(COOKIE_NAME) or ''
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


# ================================================================ 2. 统一资产库 (assets) API
ASSET_SEARCH_FIELDS = (
    'name', 'reg_no', 'owner', 'applicant', 'agency', 'remark', 'goods',
    'short_name', 'site_name', 'url', 'icp_no', 'psb_no', 'latest', 'tm_class_label',
)
ASSET_SORT_KEYS = {
    'id', 'name', 'reg_no', 'owner', 'region', 'status', 'tm_class', 'apply_date',
    'grant_date', 'reg_date', 'expire_date', 'days_to_expire', 'updated_at', 'created_at',
    'fee', 'legacy_no', 'three_year_date', 'renew_deadline',
}



def _asset_lifecycle_pool(status: Optional[str]) -> str:
    st = str(status or '').strip()
    if re.search(r'已注册|已登记|已备案|已受让|有效|已核准|授权', st):
        return 'valid'
    if re.search(r'驳回不复审|不复审|已驳回|已失效|已撤回|已注销|已终止|已转让|未备案|失效|撤回|放弃', st):
        return 'archived'
    if re.search(r'申请|初审|复审|审查|受理|异议|公告|待', st):
        return 'pending'
    return 'archived'


def filter_and_sort_assets(assets: List[Dict[str, Any]], q: Dict[str, Any]) -> List[Dict[str, Any]]:
    def g(*keys: str) -> Optional[str]:
        for k in keys:
            v = q.get(k)
            if v is not None and str(v).strip() != '':
                return str(v).strip()
        return None

    res = assets
    atype = g('type', 'asset_type')
    if atype and atype != 'all':
        res = [a for a in res if a.get('type') == atype]

    lc = g('lifecycle')
    if lc and lc in ('valid', 'pending', 'archived'):
        res = [a for a in res if _asset_lifecycle_pool(a.get('status')) == lc]

    kw = g('q', 'search', 'keyword')
    if kw:
        kw_l = kw.lower()
        res = [
            a for a in res
            if any(kw_l in str(a.get(f) or '').lower() for f in ASSET_SEARCH_FIELDS)
        ]

    for param, key in (
        ('status', 'status'), ('owner', 'owner'), ('applicant', 'applicant'),
        ('region', 'region'), ('acquire', 'acquire'), ('handling', 'handling'),
        ('certificate', 'certificate'), ('work_category', 'work_category'),
        ('patent_type', 'patent_type'),
    ):
        v = g(param)
        if v:
            if v in ('未填写', '__empty__'):
                res = [a for a in res if not a.get(key)]
            else:
                res = [a for a in res if (a.get(key) or '') == v]

    ag = g('agency')
    if ag:
        if ag in ('未填写', '无', '__none__', '__empty__'):
            res = [a for a in res if not a.get('agency')]
        else:
            res = [a for a in res if (a.get('agency') or '') == ag]

    cls = g('tm_class', 'class')
    if cls:
        m = re.match(r'^(\d+)', cls)
        if m:
            cls_i = int(m.group(1))
            res = [a for a in res if a.get('tm_class') == cls_i]

    exp_s = g('expiring')
    if exp_s:
        if exp_s == 'overdue':
            res = [a for a in res if a.get('days_to_expire') is not None and a['days_to_expire'] < 0]
        elif exp_s.lstrip('-').isdigit():
            days_n = int(exp_s)
            if days_n < 0:
                res = [a for a in res if a.get('days_to_expire') is not None and a['days_to_expire'] < 0]
            else:
                res = [a for a in res if a.get('days_to_expire') is not None and 0 <= a['days_to_expire'] <= days_n]

    risk = g('risk')
    if risk == 'nonuse' or g('nonuse_risk') in ('1', 'true', 'yes'):
        res = [a for a in res if a.get('nonuse_risk')]

    sort_k = g('sort', 'sort_by') or 'id'
    if sort_k not in ASSET_SORT_KEYS:
        sort_k = 'id'
    desc = (g('order', 'dir') or ('asc' if sort_k in ('id', 'days_to_expire', 'expire_date', 'tm_class') else 'desc')).lower() == 'desc'

    non_null = [a for a in res if a.get(sort_k) is not None and a.get(sort_k) != '']
    is_null = [a for a in res if a.get(sort_k) is None or a.get(sort_k) == '']
    non_null.sort(key=lambda a: (a.get(sort_k), a['id']), reverse=desc)
    return non_null + is_null


def _clean_asset_payload(
    body: Dict[str, Any],
    existing: Optional[Dict[str, Any]] = None,
    conn: Optional[sqlite3.Connection] = None,
) -> Dict[str, Any]:
    errors: List[str] = []
    eff_types = get_effective_asset_types(conn)
    raw_type = str(body.get('type') or (existing or {}).get('type') or '').strip()
    label_to_key = {v: k for k, v in eff_types.items()}
    atype = label_to_key.get(raw_type, raw_type)
    if atype not in eff_types:
        raise APIError(422, f"权利类型不合法（可选：{'/'.join(eff_types.values())}）")

    allowed = set(ASSET_COMMON) | set(TYPE_EXT.get(atype, [])) | {'legacy_no'}
    out: Dict[str, Any] = dict(existing) if existing else {f: None for f in allowed}
    out['type'] = atype

    for f in allowed:
        if f in ('type', 'image_url') and f not in body:
            continue
        if f in body:
            out[f] = clean_value(f, body.get(f), errors)

    if not out.get('name'):
        errors.append('资产名称为必填项')

    if atype == 'trademark':
        if out.get('tm_class') is not None and not (1 <= int(out['tm_class']) <= 45):
            errors.append('国际分类须在 1–45 类之间')
        if out.get('tm_class') and not out.get('tm_class_label'):
            out['tm_class_label'] = NICE_CLASSES.get(int(out['tm_class']))
        if out.get('reg_date') and not out.get('grant_date'):
            out['grant_date'] = out['reg_date']
        elif out.get('grant_date') and not out.get('reg_date'):
            out['reg_date'] = out['grant_date']
    elif atype == 'patent':
        if out.get('annual_fee_due') and not out.get('annual_fee_md'):
            mm = re.search(r'(\d{1,2})\s*[/月.-]\s*(\d{1,2})', str(out['annual_fee_due']))
            if mm:
                out['annual_fee_md'] = '%02d-%02d' % (int(mm.group(1)), int(mm.group(2)))
        if out.get('annual_fee_md') and not re.fullmatch(r'\d{2}-\d{2}', str(out['annual_fee_md'])):
            mm = re.match(r'^(\d{1,2})[-/.](\d{1,2})$', str(out['annual_fee_md']))
            if mm:
                out['annual_fee_md'] = '%02d-%02d' % (int(mm.group(1)), int(mm.group(2)))
            else:
                errors.append('年费月日格式应为 MM-DD（如 01-29）')

    if errors:
        raise APIError(422, '；'.join(errors), {'fields': errors})
    return {k: out.get(k) for k in allowed}


def _get_single_enriched_asset(conn: sqlite3.Connection, asset_id: int) -> Dict[str, Any]:
    items = load_all_assets(conn, dt.date.today(), ' WHERE id=?', (asset_id,))
    if not items:
        raise APIError(404, '资产记录不存在')
    return items[0]


@app.get('/api/assets')
def api_list_assets(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    page, size = _page_params(q, default_size=50, max_size=2000)
    with db_session() as conn:
        eff_types = get_effective_asset_types(conn)
        all_assets = load_all_assets(conn)
        by_type: Dict[str, int] = {k: 0 for k in eff_types}
        for a in all_assets:
            by_type[a['type']] = by_type.get(a['type'], 0) + 1
        atype_q = (q.get('type') or q.get('asset_type') or '').strip()
        scoped_for_lc = [a for a in all_assets if (not atype_q or atype_q == 'all' or a.get('type') == atype_q)]
        lc_counts = {'all': len(scoped_for_lc), 'valid': 0, 'pending': 0, 'archived': 0}
        for a in scoped_for_lc:
            lc_counts[_asset_lifecycle_pool(a.get('status'))] += 1
        filtered = filter_and_sort_assets(all_assets, q)
        total = len(filtered)
        rows = filtered[(page - 1) * size: page * size]
        return {'total': total, 'page': page, 'size': size, 'rows': rows, 'by_type': by_type, 'lifecycle_counts': lc_counts}


@app.get('/api/assets/check-duplicate')
def api_check_duplicate_asset(request: Request) -> Dict[str, Any]:
    require_user(request)
    name = (request.query_params.get('name') or '').strip()
    atype = (request.query_params.get('type') or '').strip()
    tm_cls = (request.query_params.get('tm_class') or '').strip()
    if len(name) < 2:
        return {'count': 0, 'items': []}
    name_l = name.lower()
    with db_session() as conn:
        all_assets = load_all_assets(conn)
    hits = []
    for a in all_assets:
        if atype and a.get('type') != atype:
            continue
        if _asset_lifecycle_pool(a.get('status')) != 'archived':
            continue
        aname = str(a.get('name') or '').strip().lower()
        if not aname or (name_l != aname and name_l not in aname):
            continue
        if atype == 'trademark' and tm_cls and str(a.get('tm_class') or '') != tm_cls:
            continue
        hits.append({
            'id': a.get('id'),
            'name': a.get('name'),
            'reg_no': a.get('reg_no') or '',
            'status': a.get('status') or '',
            'tm_class': a.get('tm_class'),
            'apply_date': a.get('apply_date') or '',
        })
    return {'count': len(hits), 'items': hits[:5]}


@app.post('/api/assets', status_code=201)
async def api_create_asset(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)
    with db_session(write=True) as conn:
        eff_types = get_effective_asset_types(conn)
        data = _clean_asset_payload(body, conn=conn)
        aid = insert_asset(conn, data, u['display_name'])
        audit_append(
            conn, u, 'asset_create', 'asset', aid, aid,
            f"新增{eff_types.get(data['type'], data['type'])}：{data.get('name')}（{data.get('reg_no') or '无编号'}）",
            {'after': {k: v for k, v in data.items() if v is not None}}, ip,
        )
        asset = _get_single_enriched_asset(conn, aid)
    return {'ok': True, 'id': aid, 'asset': asset, 'row': asset}


def _enrich_resource_row(
    res: str, r: Any, asset_map: Dict[int, Dict[str, Any]], today: dt.date
) -> Dict[str, Any]:
    d = dict(r)
    aid = d.get('asset_id')
    if aid and aid in asset_map:
        a = asset_map[aid]
        d.setdefault('asset_name', a.get('name'))
        d.setdefault('asset_type', a.get('type'))
        d['asset_reg_no'] = a.get('reg_no')
        d['asset_tm_class'] = a.get('tm_class')
        d['asset_image_url'] = a.get('image_url')
    if res == 'licenses':
        d['state'] = license_state(d, today)
    elif res == 'tasks':
        today_s = today.isoformat()
        d['priority'] = d.get('priority') or '中'
        d['overdue'] = bool(d.get('due_date') and d.get('status') == '待办' and d['due_date'] < today_s)
        d['today'] = bool(d.get('due_date') and d['due_date'] == today_s)
    return d


def _asset_brief_map(conn: sqlite3.Connection) -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for r in conn.execute('SELECT id, type, name, reg_no, image_url, ext FROM assets'):
        d = dict(r)
        try:
            ext = json.loads(d.pop('ext') or '{}')
        except (TypeError, json.JSONDecodeError):
            ext = {}
        d['tm_class'] = ext.get('tm_class')
        out[d['id']] = d
    return out


@app.get('/api/assets/{asset_id}')
def api_asset_detail(asset_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    today = dt.date.today()
    with db_session() as conn:
        asset = _get_single_enriched_asset(conn, asset_id)
        amap = {asset_id: asset}
        procedures = [
            _enrich_resource_row('procedures', r, amap, today)
            for r in conn.execute('SELECT * FROM procedures WHERE asset_id=? ORDER BY id DESC', (asset_id,))
        ]
        licenses = [
            _enrich_resource_row('licenses', r, amap, today)
            for r in conn.execute('SELECT * FROM licenses WHERE asset_id=? ORDER BY end_date DESC, id DESC', (asset_id,))
        ]
        transfers = [
            _enrich_resource_row('transfers', r, amap, today)
            for r in conn.execute(
                'SELECT * FROM transfers WHERE asset_id=? ORDER BY COALESCE(approve_date, apply_date) ASC, id ASC',
                (asset_id,),
            )
        ]
        evidences = []
        for r in conn.execute(
            'SELECT * FROM evidences WHERE asset_id=? '
            'ORDER BY COALESCE(period_end, period_start, created_at) DESC, id DESC',
            (asset_id,),
        ):
            ev = dict(r)
            ev.pop('file_path', None)
            evidences.append(ev)
        customs = [
            _enrich_resource_row('customs', r, amap, today)
            for r in conn.execute('SELECT * FROM customs WHERE asset_id=? ORDER BY id DESC', (asset_id,))
        ]
        fees = [
            _enrich_resource_row('fees', r, amap, today)
            for r in conn.execute('SELECT * FROM fees WHERE asset_id=? ORDER BY pay_date DESC, id DESC', (asset_id,))
        ]
        notes = [
            dict(r) for r in conn.execute('SELECT * FROM notes WHERE asset_id=? ORDER BY id DESC LIMIT 200', (asset_id,))
        ]
        tasks = [
            _enrich_resource_row('tasks', r, amap, today)
            for r in conn.execute(
                "SELECT * FROM tasks WHERE asset_id=? "
                "ORDER BY (status='已完成') ASC, (due_date IS NULL OR due_date='') ASC, due_date ASC, id DESC",
                (asset_id,),
            )
        ]
        history = []
        for r in conn.execute(
            'SELECT id,ts,actor_name,action,entity,entity_id,case_id,summary,diff '
            'FROM audit_log WHERE case_id=? ORDER BY id DESC LIMIT 200',
            (asset_id,),
        ):
            hd = dict(r)
            hd['asset_id'] = hd['case_id']
            try:
                hd['diff'] = json.loads(r['diff']) if r['diff'] else None
            except json.JSONDecodeError:
                hd['diff'] = None
            history.append(hd)

        return {
            'asset': asset,
            'procedures': procedures,
            'licenses': licenses,
            'transfers': transfers,
            'evidences': evidences,
            'customs': customs,
            'fees': fees,
            'notes': notes,
            'tasks': tasks,
            'history': history,
            'deadlines': compute_deadlines(conn, days=3650, asset_id=asset_id),
        }


@app.put('/api/assets/{asset_id}')
async def api_update_asset(asset_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)
    with db_session(write=True) as conn:
        raw_row = conn.execute('SELECT * FROM assets WHERE id=?', (asset_id,)).fetchone()
        if not raw_row:
            raise APIError(404, '资产记录不存在')
        cur_flat = asset_from_row(raw_row)

        if body.get('version') is not None:
            try:
                cv = int(body['version'])
            except (TypeError, ValueError):
                cv = -1
            if cv != raw_row['version']:
                current_enriched = _get_single_enriched_asset(conn, asset_id)
                raise APIError(
                    409,
                    f"该资产已被 {raw_row['updated_by'] or '他人'} 于 {raw_row['updated_at']} 修改，请刷新后再编辑",
                    {'conflict': True, 'current': current_enriched, 'server_version': raw_row['version']},
                )

        eff_types = get_effective_asset_types(conn)
        merged = _clean_asset_payload(body, existing=cur_flat, conn=conn)
        diff: Dict[str, Any] = {}
        for k, new_v in merged.items():
            old_v = cur_flat.get(k)
            if old_v != new_v and not (old_v in (None, '') and new_v in (None, '')):
                diff[k] = {'from': old_v, 'to': new_v}

        if not diff:
            asset = _get_single_enriched_asset(conn, asset_id)
            return {'ok': True, 'id': asset_id, 'unchanged': True, 'version': raw_row['version'], 'asset': asset}

        common, ext = split_asset(merged)
        new_ver = raw_row['version'] + 1
        ts = now_iso()
        sets = ', '.join(f'{k}=?' for k in common) + ', ext=?, version=?, updated_at=?, updated_by=?'
        vals = list(common.values()) + [json.dumps(ext, ensure_ascii=False), new_ver, ts, u['display_name'], asset_id]
        conn.execute(f'UPDATE assets SET {sets} WHERE id=?', vals)
        audit_append(
            conn, u, 'asset_update', 'asset', asset_id, asset_id,
            f"修改{eff_types.get(merged['type'], merged['type'])}：{merged.get('name')}（变更 {len(diff)} 项）",
            diff, ip,
        )
        asset = _get_single_enriched_asset(conn, asset_id)
    return {'ok': True, 'id': asset_id, 'version': new_ver, 'asset': asset, 'row': asset}


@app.delete('/api/assets/{asset_id}')
def api_delete_asset(asset_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        raw_row = conn.execute('SELECT * FROM assets WHERE id=?', (asset_id,)).fetchone()
        if not raw_row:
            raise APIError(404, '资产记录不存在')
        before = asset_from_row(raw_row)
        img_fp = raw_row['image_file']
        ev_files = [r['file_path'] for r in conn.execute('SELECT file_path FROM evidences WHERE asset_id=?', (asset_id,)) if r['file_path']]
        conn.execute('DELETE FROM notes WHERE asset_id=?', (asset_id,))
        conn.execute('DELETE FROM evidences WHERE asset_id=?', (asset_id,))
        conn.execute('DELETE FROM transfers WHERE asset_id=?', (asset_id,))
        conn.execute('DELETE FROM customs WHERE asset_id=?', (asset_id,))
        for tbl in ('procedures', 'licenses', 'fees', 'tasks'):
            conn.execute(f'UPDATE {tbl} SET asset_id=NULL WHERE asset_id=?', (asset_id,))
        conn.execute('DELETE FROM assets WHERE id=?', (asset_id,))
        audit_append(
            conn, u, 'asset_delete', 'asset', asset_id, asset_id,
            f"删除{ASSET_TYPES.get(before.get('type') or '', '资产')}：{before.get('name')}（{before.get('reg_no') or ''}）",
            {'before': before}, ip,
        )
    for rel in ev_files:
        fp = os.path.join(UPLOAD_DIR, rel)
        if os.path.isfile(fp):
            try:
                os.remove(fp)
            except OSError:
                pass
    if img_fp:
        with db_session() as conn2:
            still_used = conn2.execute('SELECT COUNT(*) c FROM assets WHERE image_file=?', (img_fp,)).fetchone()['c']
        if not still_used:
            fp = os.path.join(UPLOAD_DIR, img_fp)
            if os.path.isfile(fp):
                try:
                    os.remove(fp)
                except OSError:
                    pass
    return {'ok': True, 'id': asset_id}


@app.post('/api/assets/{asset_id}/image')
async def api_upload_asset_image(asset_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    form = await request.form()
    up = form.get('file') or form.get('image')
    if not up or not hasattr(up, 'read'):
        raise APIError(422, '请选择要上传的图样文件（字段名 file）')
    clean_n = safe_filename(getattr(up, 'filename', None), 'image.png')
    ext = os.path.splitext(clean_n)[1].lower()
    if ext not in IMAGE_EXTS:
        raise APIError(422, f"仅支持图片格式：{' / '.join(sorted(IMAGE_EXTS))}")
    data = await read_upload_bytes(up)  # type: ignore[arg-type]

    stamp = dt.datetime.now().strftime('%Y%m%d%H%M%S')
    stored = f'asset_{asset_id}_{stamp}_{secrets.token_hex(3)}{ext}'
    rel_path = os.path.join('images', stored)
    full_path = upload_path('images', stored)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        r = conn.execute('SELECT id, name, image_file FROM assets WHERE id=?', (asset_id,)).fetchone()
        if not r:
            raise APIError(404, '资产记录不存在')
        old_rel = r['image_file']
        with open(full_path, 'wb') as f:
            f.write(data)
        img_url = f'/api/assets/{asset_id}/image?t={int(time.time())}'
        conn.execute(
            'UPDATE assets SET image_file=?, image_url=?, updated_at=?, updated_by=? WHERE id=?',
            (rel_path, img_url, now_iso(), u['display_name'], asset_id),
        )
        audit_append(
            conn, u, 'asset_image', 'asset', asset_id, asset_id,
            f"上传图样：{r['name']}（{clean_n}，{len(data) // 1024 or 1} KB）",
            {'file': clean_n, 'size': len(data)}, ip,
        )
        asset = _get_single_enriched_asset(conn, asset_id)

    if old_rel and old_rel != rel_path:
        with db_session() as conn2:
            still_used = conn2.execute('SELECT COUNT(*) c FROM assets WHERE image_file=?', (old_rel,)).fetchone()['c']
        if not still_used:
            old_fp = os.path.join(UPLOAD_DIR, old_rel)
            if os.path.isfile(old_fp):
                try:
                    os.remove(old_fp)
                except OSError:
                    pass
    return {'ok': True, 'id': asset_id, 'image_url': img_url, 'asset': asset}


@app.get('/api/assets/{asset_id}/image')
def api_get_asset_image(asset_id: int, request: Request) -> FileResponse:
    require_user(request)
    with db_session() as conn:
        r = conn.execute('SELECT image_file FROM assets WHERE id=?', (asset_id,)).fetchone()
        if not r or not r['image_file']:
            raise APIError(404, '该资产尚未上传图样')
        fp = os.path.join(UPLOAD_DIR, r['image_file'])
    if not os.path.isfile(fp):
        raise APIError(404, '图样文件不存在')
    media = mimetypes.guess_type(fp)[0] or 'image/png'
    return FileResponse(fp, media_type=media)


# ================================================================ 3. 使用证据 (evidences) 与纪要 (notes) API
@app.get('/api/evidences')
def api_list_evidences(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    page, size = _page_params(q, default_size=100, max_size=2000)
    with db_session() as conn:
        amap = _asset_brief_map(conn)
        where: List[str] = []
        args: List[Any] = []
        if q.get('asset_id') and str(q['asset_id']).isdigit():
            where.append('asset_id = ?')
            args.append(int(q['asset_id']))
        if q.get('ev_type'):
            where.append('ev_type = ?')
            args.append(q['ev_type'].strip())
        kw = (q.get('q') or q.get('search') or '').strip()
        if kw:
            like = f'%{kw}%'
            where.append('(description LIKE ? OR file_name LIKE ? OR ev_type LIKE ?)')
            args.extend([like, like, like])
        clause = (' WHERE ' + ' AND '.join(where)) if where else ''
        total = conn.execute(f'SELECT COUNT(*) c FROM evidences{clause}', args).fetchone()['c']
        rows = []
        for r in conn.execute(
            f'SELECT * FROM evidences{clause} '
            'ORDER BY COALESCE(period_end, period_start, created_at) DESC, id DESC LIMIT ? OFFSET ?',
            args + [size, (page - 1) * size],
        ):
            d = dict(r)
            d.pop('file_path', None)
            a = amap.get(d['asset_id'])
            if a:
                d['asset_name'] = a.get('name')
                d['asset_type'] = a.get('type')
                d['asset_reg_no'] = a.get('reg_no')
                d['asset_tm_class'] = a.get('tm_class')
            rows.append(d)
        return {'total': total, 'page': page, 'size': size, 'rows': rows}


@app.post('/api/evidences', status_code=201)
async def api_create_evidence(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ct = (request.headers.get('content-type') or '').lower()
    up: Optional[Any] = None
    if 'multipart/form-data' in ct:
        form = await request.form()
        raw_aid = form.get('asset_id')
        ev_type = str(form.get('ev_type') or '其他').strip()
        p_start_raw = form.get('period_start')
        p_end_raw = form.get('period_end')
        desc = str(form.get('description') or '').strip() or None
        up = form.get('file')
    else:
        body = await read_body(request)
        raw_aid = body.get('asset_id')
        ev_type = str(body.get('ev_type') or '其他').strip()
        p_start_raw = body.get('period_start')
        p_end_raw = body.get('period_end')
        desc = str(body.get('description') or '').strip() or None

    if not raw_aid or not str(raw_aid).isdigit():
        raise APIError(422, '请选择关联的商标或资产（asset_id）')
    asset_id = int(str(raw_aid))
    try:
        p_start = norm_date(p_start_raw)
        p_end = norm_date(p_end_raw)
    except ValueError as exc:
        raise APIError(422, f'证据期间日期格式不合法：{exc}') from exc
    if p_start and p_end and p_end < p_start:
        raise APIError(422, '证据截止日期不能早于起始日期')

    file_name: Optional[str] = None
    rel_path: Optional[str] = None
    file_size: Optional[int] = None
    data: Optional[bytes] = None
    if up is not None and hasattr(up, 'read') and getattr(up, 'filename', ''):
        file_name = safe_filename(getattr(up, 'filename', None), 'evidence.pdf')
        ext = os.path.splitext(file_name)[1].lower()
        if ext in EVIDENCE_BAD_EXTS:
            raise APIError(422, '禁止上传可执行脚本或程序文件')
        data = await read_upload_bytes(up)
        file_size = len(data)
        stamp = dt.datetime.now().strftime('%Y%m%d%H%M%S')
        stored = f'ev_{asset_id}_{stamp}_{secrets.token_hex(3)}_{file_name}'
        rel_path = os.path.join('evidences', stored)

    ip = client_ip(request)
    with db_session(write=True) as conn:
        ar = conn.execute('SELECT id, name FROM assets WHERE id=?', (asset_id,)).fetchone()
        if not ar:
            raise APIError(404, '关联资产不存在')
        if data is not None and rel_path:
            full_fp = upload_path('evidences', os.path.basename(rel_path))
            with open(full_fp, 'wb') as f:
                f.write(data)
        ts = now_iso()
        cur = conn.execute(
            'INSERT INTO evidences (asset_id,ev_type,period_start,period_end,description,'
            'file_name,file_url,file_path,file_size,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
            (asset_id, ev_type, p_start, p_end, desc, file_name, None, rel_path, file_size, u['display_name'], ts),
        )
        ev_id = cur.lastrowid
        file_url = f'/api/evidences/{ev_id}/file' if rel_path else None
        if file_url:
            conn.execute('UPDATE evidences SET file_url=? WHERE id=?', (file_url, ev_id))
        audit_append(
            conn, u, 'evidence_add', 'evidence', ev_id, asset_id,
            f"归档使用证据：{ar['name']} · {ev_type}（{file_name or '无附件'}）",
            {'asset_id': asset_id, 'ev_type': ev_type, 'period_start': p_start, 'period_end': p_end, 'file_name': file_name},
            ip,
        )
        row = dict(conn.execute('SELECT * FROM evidences WHERE id=?', (ev_id,)).fetchone())
        row.pop('file_path', None)
    return {'ok': True, 'id': ev_id, 'evidence': row, 'row': row}


@app.get('/api/evidences/{ev_id}/file')
def api_get_evidence_file(ev_id: int, request: Request) -> FileResponse:
    require_user(request)
    with db_session() as conn:
        r = conn.execute('SELECT file_name, file_path FROM evidences WHERE id=?', (ev_id,)).fetchone()
        if not r or not r['file_path']:
            raise APIError(404, '该证据记录无附件文件')
        fp = os.path.join(UPLOAD_DIR, r['file_path'])
        fname = r['file_name'] or os.path.basename(fp)
    if not os.path.isfile(fp):
        raise APIError(404, '证据附件文件不存在')
    media = mimetypes.guess_type(fname)[0] or 'application/octet-stream'
    return FileResponse(fp, media_type=media, filename=fname)


@app.delete('/api/evidences/{ev_id}')
def api_delete_evidence(ev_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM evidences WHERE id=?', (ev_id,)).fetchone()
        if not r:
            raise APIError(404, '使用证据不存在')
        before = dict(r)
        rel = before.pop('file_path', None)
        conn.execute('DELETE FROM evidences WHERE id=?', (ev_id,))
        audit_append(
            conn, u, 'evidence_delete', 'evidence', ev_id, r['asset_id'],
            f"删除使用证据：{r['ev_type'] or ''} · {r['file_name'] or r['description'] or ''}",
            {'before': before}, ip,
        )
    if rel:
        fp = os.path.join(UPLOAD_DIR, rel)
        if os.path.isfile(fp):
            try:
                os.remove(fp)
            except OSError:
                pass
    return {'ok': True, 'id': ev_id}


@app.get('/api/assets/{asset_id}/notes')
def api_list_notes(asset_id: int, request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        rows = [dict(r) for r in conn.execute('SELECT * FROM notes WHERE asset_id=? ORDER BY id DESC LIMIT 200', (asset_id,))]
        return {'rows': rows}


@app.post('/api/assets/{asset_id}/notes', status_code=201)
async def api_add_note(asset_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    content = (body.get('content') or '').strip()
    if not content:
        raise APIError(422, '请填写纪要内容')
    kind = (body.get('kind') or '').strip() or '进展'
    ip = client_ip(request)
    with db_session(write=True) as conn:
        if not conn.execute('SELECT 1 FROM assets WHERE id=?', (asset_id,)).fetchone():
            raise APIError(404, '关联资产不存在')
        ts = now_iso()
        cur = conn.execute(
            'INSERT INTO notes (asset_id,ts,author,kind,content) VALUES (?,?,?,?,?)',
            (asset_id, ts, u['display_name'], kind, content[:4000]),
        )
        nid = cur.lastrowid
        audit_append(conn, u, 'note_add', 'note', nid, asset_id, f'添加跟进纪要（{kind}）：{content[:40]}', None, ip)
        note_row = dict(conn.execute('SELECT * FROM notes WHERE id=?', (nid,)).fetchone())
    return {'ok': True, 'id': nid, 'note': note_row, 'row': note_row}


def _delete_note_by_id(note_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute('SELECT * FROM notes WHERE id=?', (note_id,)).fetchone()
        if not r:
            raise APIError(404, '纪要记录不存在')
        if u['role'] != 'admin' and r['author'] != u['display_name']:
            raise APIError(403, '仅记录人本人或管理员可删除该纪要')
        conn.execute('DELETE FROM notes WHERE id=?', (note_id,))
        audit_append(conn, u, 'note_delete', 'note', note_id, r['asset_id'],
                     f"删除跟进纪要：{r['content'][:40]}", {'before': dict(r)}, ip)
    return {'ok': True, 'id': note_id}


@app.delete('/api/notes/{note_id}')
def api_delete_note(note_id: int, request: Request) -> Dict[str, Any]:
    return _delete_note_by_id(note_id, request)


@app.delete('/api/assets/{asset_id}/notes/{note_id}')
def api_delete_asset_note(asset_id: int, note_id: int, request: Request) -> Dict[str, Any]:
    return _delete_note_by_id(note_id, request)


# ================================================================ 4. 到期引擎、统计分析与期限设置 API
@app.get('/api/deadlines')
def api_deadlines(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    q_sig = tuple(sorted((k, str(v)) for k, v in q.items() if v not in (None, '')))
    return cached_api_compute(('deadlines', q_sig), lambda: _compute_ip_deadlines_inner(q))


def _compute_ip_deadlines_inner(q: Dict[str, Any]) -> Dict[str, Any]:
    try:
        days = min(max(int(q.get('days') or 180), 1), 3650)
    except ValueError:
        days = 180
    kind_raw = (q.get('kind') or '').strip()
    kinds = [k.strip() for k in kind_raw.split(',') if k.strip() and k.strip() != 'all'] if kind_raw else None
    level_f = (q.get('level') or '').strip()
    aid = int(q['asset_id']) if q.get('asset_id') and str(q['asset_id']).isdigit() else None

    with db_session() as conn:
        rows = compute_deadlines(conn, days=days, kinds=kinds, asset_id=aid)
        if level_f and level_f != 'all':
            rows = [r for r in rows if r['level'] == level_f]
        summary = {'overdue': 0, 'urgent': 0, 'soon': 0, 'later': 0, 'by_kind': {}}
        for r in rows:
            summary[r['level']] = summary.get(r['level'], 0) + 1
            summary['by_kind'][r['kind']] = summary['by_kind'].get(r['kind'], 0) + 1
        return {'rows': rows, 'total': len(rows), 'days': days, 'summary': summary}


@app.get('/api/stats')
def api_stats(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('stats',), _compute_ip_stats_inner)


def _compute_ip_stats_inner() -> Dict[str, Any]:
    today = dt.date.today()
    with db_session() as conn:
        assets = load_all_assets(conn, today)
        by_type: Dict[str, int] = {k: 0 for k in get_effective_asset_types(conn)}
        for a in assets:
            by_type[a['type']] = by_type.get(a['type'], 0) + 1

        tms = [a for a in assets if a['type'] == 'trademark']
        tm_status: Dict[str, int] = {}
        cls_cnt: Dict[int, Dict[str, Any]] = {}
        owner_cnt: Dict[str, int] = {}
        region_cnt: Dict[str, int] = {}
        for t in tms:
            st_k = t.get('status') or '未填写'
            tm_status[st_k] = tm_status.get(st_k, 0) + 1
            if t.get('tm_class'):
                c = int(t['tm_class'])
                lbl = t.get('tm_class_label') or NICE_CLASSES.get(c, '')
                rec = cls_cnt.setdefault(c, {'tm_class': c, 'label': lbl, 'name': f'{c}类 {lbl}'.strip(), 'count': 0})
                rec['count'] += 1
            ow = t.get('owner') or t.get('applicant') or '未填写'
            owner_cnt[ow] = owner_cnt.get(ow, 0) + 1
            rg = t.get('region') or '未填写'
            region_cnt[rg] = region_cnt.get(rg, 0) + 1

        tm_by_class = sorted(cls_cnt.values(), key=lambda x: (-x['count'], x['tm_class']))
        tm_by_owner = [{'name': k, 'count': v} for k, v in sorted(owner_cnt.items(), key=lambda x: -x[1])]
        tm_by_region = [{'name': k, 'count': v} for k, v in sorted(region_cnt.items(), key=lambda x: -x[1])]

        all_owner_cnt: Dict[str, int] = {}
        for a in assets:
            ow = a.get('owner') or a.get('applicant') or '未填写'
            all_owner_cnt[ow] = all_owner_cnt.get(ow, 0) + 1
        by_owner = [{'name': k, 'count': v} for k, v in sorted(all_owner_cnt.items(), key=lambda x: -x[1])]

        ag_map: Dict[str, Dict[str, int]] = {}
        for a in assets:
            ag = a.get('agency')
            if not ag:
                continue
            b = ag_map.setdefault(ag, {'count': 0, 'rejected': 0})
            b['count'] += 1
            if (a.get('status') or '').startswith('驳回'):
                b['rejected'] += 1
        by_agency = [
            {
                'name': name,
                'count': d['count'],
                'rejected': d['rejected'],
                'reject_rate': round(d['rejected'] / d['count'], 4) if d['count'] else 0.0,
            }
            for name, d in sorted(ag_map.items(), key=lambda x: (-x[1]['count'], x[0]))
        ]

        expiring = {
            'd30': sum(1 for a in assets if a.get('days_to_expire') is not None and 0 <= a['days_to_expire'] <= 30),
            'd90': sum(1 for a in assets if a.get('days_to_expire') is not None and 0 <= a['days_to_expire'] <= 90),
            'd180': sum(1 for a in assets if a.get('days_to_expire') is not None and 0 <= a['days_to_expire'] <= 180),
            'overdue': sum(1 for a in assets if a.get('days_to_expire') is not None and a['days_to_expire'] < 0),
        }
        nonuse_risk = sum(1 for t in tms if t.get('nonuse_risk'))

        proc_rows = [dict(r) for r in conn.execute('SELECT kind, result, direction, status FROM procedures')]
        p_kind: Dict[str, int] = {}
        p_res: Dict[str, int] = {}
        p_dir: Dict[str, int] = {}
        our_closed, our_won = 0, 0
        for p in proc_rows:
            k = p.get('kind') or '其他'
            r = p.get('result') or '待定'
            d = p.get('direction') or '未填写'
            p_kind[k] = p_kind.get(k, 0) + 1
            p_res[r] = p_res.get(r, 0) + 1
            p_dir[d] = p_dir.get(d, 0) + 1
            if d == '我方发起' and p.get('status') == '已结案':
                our_closed += 1
                if r in ('成功', '部分支持', '和解'):
                    our_won += 1

        lic_rows = [dict(r) for r in conn.execute('SELECT asset_type, start_date, end_date, recorded FROM licenses')]
        lic_states = {'生效中': 0, '即将到期': 0, '已到期': 0, '未生效': 0}
        unrecorded = 0
        for lr in lic_rows:
            st_s = license_state(lr, today)
            lic_states[st_s] = lic_states.get(st_s, 0) + 1
            if (lr.get('asset_type') or 'trademark') == 'trademark' and (lr.get('recorded') or '未备案') == '未备案':
                unrecorded += 1

        fee_rows = [dict(r) for r in conn.execute('SELECT category, amount, pay_date FROM fees')]
        yr_map: Dict[str, Dict[str, Any]] = {}
        for fr in fee_rows:
            amt = float(fr.get('amount') or 0)
            yr = (fr.get('pay_date') or '')[:4]
            yr = yr if (len(yr) == 4 and yr.isdigit()) else '未填年份'
            cat = fr.get('category') or '其他'
            yd = yr_map.setdefault(yr, {'year': yr, 'amount': 0.0, 'count': 0, 'by_category': {}})
            yd['amount'] = round(yd['amount'] + amt, 2)
            yd['count'] += 1
            yd['by_category'][cat] = round(yd['by_category'].get(cat, 0.0) + amt, 2)
        fees_by_year = sorted(yr_map.values(), key=lambda x: x['year'])

        return {
            'total': len(assets),
            'valid_trademarks': tm_status.get('已注册', 0),
            'by_type': by_type,
            'tm_status': tm_status,
            'tm_by_class': tm_by_class,
            'tm_by_owner': tm_by_owner,
            'by_owner': by_owner,
            'tm_by_region': tm_by_region,
            'by_agency': by_agency,
            'expiring': expiring,
            'nonuse_risk': nonuse_risk,
            'procedures': {
                'total': len(proc_rows),
                'active': sum(1 for p in proc_rows if p.get('status') != '已结案'),
                'closed': sum(1 for p in proc_rows if p.get('status') == '已结案'),
                'our_win_rate': round(our_won / our_closed, 4) if our_closed else 0.0,
                'by_kind': p_kind,
                'by_result': p_res,
                'by_direction': p_dir,
            },
            'licenses': {
                'total': len(lic_rows),
                'active': lic_states['生效中'],
                'expiring': lic_states['即将到期'],
                'expired': lic_states['已到期'],
                'upcoming': lic_states['未生效'],
                'unrecorded': unrecorded,
            },
            'fees_by_year': fees_by_year,
            'fees_total': round(sum(float(x.get('amount') or 0) for x in fee_rows), 2),
        }


@app.get('/api/analytics-bundle')
def api_analytics_bundle(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('analytics_bundle',), _compute_ip_bundle_inner)


def _compute_ip_bundle_inner() -> Dict[str, Any]:
    today = dt.date.today()
    with db_session() as conn:
        assets = load_all_assets(conn, today)
        amap = {a['id']: a for a in assets}
        procedures = [
            _enrich_resource_row('procedures', r, amap, today)
            for r in conn.execute('SELECT * FROM procedures ORDER BY id DESC')
        ]
        licenses = [
            _enrich_resource_row('licenses', r, amap, today)
            for r in conn.execute('SELECT * FROM licenses ORDER BY id DESC')
        ]
        transfers = [
            _enrich_resource_row('transfers', r, amap, today)
            for r in conn.execute('SELECT * FROM transfers ORDER BY COALESCE(approve_date, apply_date) DESC, id DESC')
        ]
        evidences = [
            dict(r) for r in conn.execute(
                'SELECT id, asset_id, ev_type, period_start, period_end, description, file_name, created_at FROM evidences'
            )
        ]
        customs = [
            _enrich_resource_row('customs', r, amap, today)
            for r in conn.execute('SELECT * FROM customs ORDER BY id DESC')
        ]
        fees = [
            _enrich_resource_row('fees', r, amap, today)
            for r in conn.execute('SELECT * FROM fees ORDER BY pay_date DESC, id DESC')
        ]
        settings = load_settings(conn)
        return {
            'today': today.isoformat(),
            'assets': assets,
            'procedures': procedures,
            'licenses': licenses,
            'transfers': transfers,
            'evidences': evidences,
            'customs': customs,
            'fees': fees,
            'settings': settings,
        }


@app.get('/api/settings')
def api_get_settings(request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        return load_settings(conn)


@app.put('/api/settings')
async def api_update_settings(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    body = await read_body(request)
    src = body.get('settings') if isinstance(body.get('settings'), dict) else body
    ip = client_ip(request)
    with db_session(write=True) as conn:
        cur = load_settings(conn)
        updated = dict(cur)
        for k in ('renew_window_months', 'grace_months', 'nonuse_years', 'design_term_new',
                  'design_term_old', 'invention_term', 'utility_term'):
            if k in src and src[k] is not None and str(src[k]).strip() != '':
                try:
                    v = int(float(str(src[k]).strip()))
                except ValueError as exc:
                    raise APIError(422, f'参数 {k} 须为正整数') from exc
                if v < 1 or v > 120:
                    raise APIError(422, f'参数 {k} 超出合理范围（1–120）')
                updated[k] = v
        if 'design_cutoff' in src and src['design_cutoff']:
            try:
                updated['design_cutoff'] = norm_date(src['design_cutoff']) or DEFAULT_SETTINGS['design_cutoff']
            except ValueError as exc:
                raise APIError(422, '外观设计新旧法分界日格式应为 YYYY-MM-DD') from exc
        if 'alert_days' in src and src['alert_days'] is not None:
            raw_ad = src['alert_days']
            if isinstance(raw_ad, str):
                raw_ad = [x.strip() for x in re.split(r'[,，\s]+', raw_ad) if x.strip()]
            if isinstance(raw_ad, list):
                try:
                    ad = sorted({max(1, int(x)) for x in raw_ad})
                except ValueError as exc:
                    raise APIError(422, '预警天数列表须为正整数') from exc
                if ad:
                    updated['alert_days'] = ad

        diff = {k: {'from': cur.get(k), 'to': updated.get(k)} for k in updated if cur.get(k) != updated.get(k)}
        if diff:
            meta_set(conn, 'settings', json.dumps(updated, ensure_ascii=False))
            audit_append(conn, u, 'settings_update', 'settings', 'deadlines', None,
                         f'更新期限引擎参数（{len(diff)} 项）', diff, ip)
    return {**updated, 'ok': True, 'settings': updated}


# ================================================================ 5. 用户管理 API（仅管理员）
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
            {'role': role, 'display_name': name}, ip,
        )
    return {
        'ok': True, 'id': uid, 'username': username, 'display_name': name,
        'role': role, 'role_label': ROLE_LABEL[role], 'password': pw, 'generated': generated,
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
                'id': cur.lastrowid, 'display_name': name, 'username': acc,
                'password': pw, 'role': role, 'role_label': ROLE_LABEL[role],
            })
        if created:
            audit_append(
                conn, u, 'user_create', 'user', 'batch', None,
                f"批量开户 {len(created)} 个：{'、'.join(c['display_name'] for c in created)}",
                {'count': len(created), 'role': role, 'accounts': [c['username'] for c in created]}, ip,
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

        reset_flag = bool(body.get('reset_password'))
        new_pw = str(body.get('password') or '').strip()
        generated_pw: Optional[str] = None
        if reset_flag or new_pw:
            if new_pw and len(new_pw) < 8:
                raise APIError(422, '重置口令至少 8 位')
            generated_pw = new_pw or gen_password()
            ph, salt = hash_password(generated_pw)
            conn.execute('UPDATE users SET password_hash=?, salt=?, must_change_pwd=1 WHERE id=?', (ph, salt, user_id))
            conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
            audit_append(conn, u, 'user_password', 'user', r['username'], None, f'重置成员 {name} 的登录口令', None, ip)

        diff: Dict[str, Any] = {}
        for k, old_v, new_v in (('role', r['role'], role), ('active', int(r['active']), active), ('display_name', r['display_name'], name)):
            if old_v != new_v:
                diff[k] = {'from': old_v, 'to': new_v}
        if diff:
            conn.execute('UPDATE users SET role=?, active=?, display_name=? WHERE id=?', (role, active, name, user_id))
            if not active:
                conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
            audit_append(conn, u, 'user_update', 'user', r['username'], None, f'修改成员 {name}', diff, ip)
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
        conn.execute('UPDATE users SET password_hash=?, salt=?, must_change_pwd=1 WHERE id=?', (ph, salt, user_id))
        conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
        audit_append(conn, u, 'user_password', 'user', r['username'], None,
                     f"重置成员 {r['display_name']} 的登录口令", None, ip)
    return {
        'ok': True, 'id': user_id, 'username': r['username'],
        'display_name': r['display_name'], 'password': pw, 'generated': generated,
    }


@app.post('/api/users/{user_id}/password')
async def api_reset_user_password(user_id: int, request: Request) -> Dict[str, Any]:
    return await _handle_reset_user_password(user_id, request)


@app.post('/api/users/{user_id}/reset-password')
async def api_reset_user_password_alias(user_id: int, request: Request) -> Dict[str, Any]:
    return await _handle_reset_user_password(user_id, request)


# ================================================================ 6. 词典、元信息、备份、审计、诊断与 CSV 导出 API
def _build_domain_dict(conn: sqlite3.Connection, domain: str) -> Dict[str, Any]:
    if domain not in DICT_DOMAINS:
        raise APIError(404, f'未知词典分类：{domain}')
    db_vals: List[str] = []
    for sql in DICT_SOURCES.get(domain, []):
        for r in conn.execute(sql):
            if r[0]:
                db_vals.append(str(r[0]))
    custom_rows = conn.execute(
        'SELECT value, created_at, created_by FROM dict_values WHERE domain=? ORDER BY value', (domain,)
    ).fetchall()
    custom_vals = [r['value'] for r in custom_rows]
    seen = set()
    merged: List[str] = []
    for v in list(DICT_DEFAULTS.get(domain, [])) + custom_vals + db_vals:
        if v and v not in seen:
            seen.add(v)
            merged.append(v)
    return {
        'domain': domain, 'label': DICT_DOMAINS[domain], 'values': merged,
        'custom': custom_vals, 'custom_rows': [dict(r) for r in custom_rows],
        'builtin': list(dict.fromkeys(db_vals)),
    }


@app.get('/api/dict')
def api_dict_all(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('dict_all',), _compute_ip_dict_all_inner)


def _compute_ip_dict_all_inner() -> Dict[str, Any]:
    with db_session() as conn:
        values, custom = {}, {}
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
            if not conn.execute('SELECT 1 FROM dict_values WHERE domain=? AND value=?', (domain, val)).fetchone():
                conn.execute('INSERT INTO dict_values (domain,value,created_at,created_by) VALUES (?,?,?,?)',
                             (domain, val, ts, u['display_name']))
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
        if domain == 'asset_type':
            used_cnt = conn.execute('SELECT COUNT(*) FROM assets WHERE type=?', (target,)).fetchone()[0]
            if used_cnt > 0:
                raise APIError(422, f'权利类型「{target}」下已有 {used_cnt} 件存量记录，请先迁移或清理后再移除')
        cur = conn.execute('DELETE FROM dict_values WHERE domain=? AND value=?', (domain, target))
        if cur.rowcount == 0:
            raise APIError(422, f'词条「{target}」来自现有业务数据或内置默认项，无法直接移除')
        audit_append(
            conn, u, 'dict_delete', 'dict', f'{domain}:{target}', None,
            f'移除「{DICT_DOMAINS[domain]}」人工词典项：{target}',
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




# ---------------------------------------------------------------- 外部知识产权平台账号加密与管理 API
def _get_ext_acct_key(conn: sqlite3.Connection) -> bytes:
    sec = (meta_get(conn, 'ext_acct_secret', '') or '').strip()
    if not sec:
        sec = secrets.token_hex(32)
        meta_set(conn, 'ext_acct_secret', sec)
    return hashlib.sha256(sec.encode('utf-8')).digest()


def _encrypt_secret(conn: sqlite3.Connection, plaintext: str) -> str:
    if not plaintext:
        return ''
    import base64
    key = _get_ext_acct_key(conn)
    nonce = secrets.token_bytes(16)
    raw = plaintext.encode('utf-8')
    stream = bytearray()
    counter = 0
    while len(stream) < len(raw):
        stream.extend(hashlib.sha256(key + nonce + counter.to_bytes(4, 'big')).digest())
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(raw, stream[:len(raw)]))
    mac = hashlib.sha256(key + nonce + cipher).digest()[:16]
    return 'v1:' + base64.urlsafe_b64encode(nonce + mac + cipher).decode('ascii')


def _decrypt_secret(conn: sqlite3.Connection, token: str) -> str:
    if not token:
        return ''
    if not token.startswith('v1:'):
        return token
    import base64
    try:
        blob = base64.urlsafe_b64decode(token[3:].encode('ascii'))
        if len(blob) < 32:
            return ''
        nonce, mac, cipher = blob[:16], blob[16:32], blob[32:]
        key = _get_ext_acct_key(conn)
        expect = hashlib.sha256(key + nonce + cipher).digest()[:16]
        if not secrets.compare_digest(mac, expect):
            return ''
        stream = bytearray()
        counter = 0
        while len(stream) < len(cipher):
            stream.extend(hashlib.sha256(key + nonce + counter.to_bytes(4, 'big')).digest())
            counter += 1
        return bytes(a ^ b for a, b in zip(cipher, stream[:len(cipher)])).decode('utf-8')
    except Exception:
        return ''


def _serialize_ext_account(row: Any, today: dt.date) -> Dict[str, Any]:
    d = dict(row)
    has_pwd = bool((d.pop('password_enc', None) or '').strip())
    has_pin = bool((d.pop('ukey_pin_enc', None) or '').strip())
    d['has_password'] = has_pwd
    d['has_ukey_pin'] = has_pin
    exp = (d.get('cert_expire_date') or '').strip()
    days_left = None
    cert_alert = ''
    if exp:
        try:
            exp_dt = dt.date.fromisoformat(exp[:10])
            days_left = (exp_dt - today).days
            if days_left < 0:
                cert_alert = 'expired'
            elif days_left <= 30:
                cert_alert = 'soon'
        except ValueError:
            pass
    d['cert_days_left'] = days_left
    d['cert_alert'] = cert_alert
    return d


@app.get('/api/external-accounts')
def api_list_external_accounts(request: Request) -> Dict[str, Any]:
    require_user(request)
    entity_name = (request.query_params.get('entity_name') or '').strip()
    platform_type = (request.query_params.get('platform_type') or '').strip()
    status = (request.query_params.get('status') or '').strip()
    q = (request.query_params.get('q') or '').strip()

    where = []
    args: List[Any] = []
    if entity_name:
        where.append('entity_name = ?')
        args.append(entity_name)
    if platform_type:
        where.append('platform_type = ?')
        args.append(platform_type)
    if status:
        where.append('status = ?')
        args.append(status)
    if q:
        like = f'%{q}%'
        where.append(
            '(entity_name LIKE ? OR platform_name LIKE ? OR platform_type LIKE ? '
            'OR account_name LIKE ? OR custodian LIKE ? OR bind_phone LIKE ? OR remark LIKE ?)'
        )
        args.extend([like] * 7)
    wsql = ('WHERE ' + ' AND '.join(where)) if where else ''
    today = dt.date.today()

    with db_session(write=False) as conn:
        rows = conn.execute(
            f"SELECT * FROM external_accounts {wsql} ORDER BY CASE WHEN status='正常' THEN 0 WHEN status='待换证' THEN 1 ELSE 2 END, entity_name ASC, platform_type ASC, id DESC",
            args,
        ).fetchall()
        items = [_serialize_ext_account(r, today) for r in rows]
        all_rows = conn.execute('SELECT entity_name, platform_type, status, cert_expire_date FROM external_accounts').fetchall()
        by_entity: Dict[str, int] = {}
        by_platform: Dict[str, int] = {}
        cert_warn = 0
        for r in all_rows:
            en = r['entity_name'] or '未指定主体'
            pt = r['platform_type'] or '其他平台'
            by_entity[en] = by_entity.get(en, 0) + 1
            by_platform[pt] = by_platform.get(pt, 0) + 1
            exp = (r['cert_expire_date'] or '').strip()
            if exp:
                try:
                    if (dt.date.fromisoformat(exp[:10]) - today).days <= 30:
                        cert_warn += 1
                except ValueError:
                    pass
    return {
        'ok': True,
        'items': items,
        'total': len(items),
        'summary': {
            'total': len(all_rows),
            'entity_count': len(by_entity),
            'cert_warn': cert_warn,
            'by_entity': [{'name': k, 'count': v} for k, v in sorted(by_entity.items(), key=lambda x: (-x[1], x[0]))],
            'by_platform': [{'name': k, 'count': v} for k, v in sorted(by_platform.items(), key=lambda x: (-x[1], x[0]))],
        },
    }


@app.post('/api/external-accounts')
async def api_create_external_account(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    entity_name = str(body.get('entity_name') or '').strip()
    platform_type = str(body.get('platform_type') or '').strip()
    platform_name = str(body.get('platform_name') or '').strip()
    account_name = str(body.get('account_name') or '').strip()
    if not entity_name:
        raise APIError(422, '请选择或填写所属公司主体')
    if not platform_type:
        raise APIError(422, '请选择平台类别（如商标局、专利局、著作权登记等）')
    if not platform_name:
        platform_name = platform_type
    if not account_name:
        raise APIError(422, '请填写登录账号/用户名')

    entity_id = body.get('entity_id')
    try:
        entity_id = int(entity_id) if entity_id not in (None, '') else None
    except (TypeError, ValueError):
        entity_id = None

    login_url = str(body.get('login_url') or '').strip()
    password_plain = str(body.get('password') or '').strip()
    ukey_info = str(body.get('ukey_info') or '').strip()
    ukey_pin_plain = str(body.get('ukey_pin') or '').strip()
    bind_phone = str(body.get('bind_phone') or '').strip()
    bind_email = str(body.get('bind_email') or '').strip()
    custodian = str(body.get('custodian') or '').strip() or u['display_name']
    status = str(body.get('status') or '正常').strip() or '正常'
    cert_expire_date = str(body.get('cert_expire_date') or '').strip()
    remark = str(body.get('remark') or '').strip()

    ts = now_iso()
    with db_session(write=True) as conn:
        if entity_id is None:
            ent = conn.execute('SELECT id FROM entities WHERE name=? LIMIT 1', (entity_name,)).fetchone()
            if ent:
                entity_id = int(ent['id'])
        pwd_enc = _encrypt_secret(conn, password_plain) if password_plain else ''
        pin_enc = _encrypt_secret(conn, ukey_pin_plain) if ukey_pin_plain else ''
        cur = conn.execute(
            'INSERT INTO external_accounts '
            '(entity_id, entity_name, platform_type, platform_name, login_url, account_name, '
            'password_enc, ukey_info, ukey_pin_enc, bind_phone, bind_email, custodian, status, '
            'cert_expire_date, remark, created_at, updated_at, created_by, updated_by) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                entity_id, entity_name, platform_type, platform_name, login_url, account_name,
                pwd_enc, ukey_info, pin_enc, bind_phone, bind_email, custodian, status,
                cert_expire_date, remark, ts, ts, u['display_name'], u['display_name'],
            ),
        )
        aid = cur.lastrowid
        audit_append(
            conn, u, 'create', 'external_account', aid, None,
            f'新增外部平台账号：{entity_name} · {platform_type}（{account_name}）',
            {'entity_name': entity_name, 'platform_type': platform_type, 'platform_name': platform_name, 'account_name': account_name},
            ip,
        )
        row = conn.execute('SELECT * FROM external_accounts WHERE id=?', (aid,)).fetchone()
    return {'ok': True, 'item': _serialize_ext_account(row, dt.date.today())}


@app.put('/api/external-accounts/{acct_id}')
async def api_update_external_account(acct_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)

    with db_session(write=True) as conn:
        cur = conn.execute('SELECT * FROM external_accounts WHERE id=?', (acct_id,)).fetchone()
        if not cur:
            raise APIError(404, '外部平台账号记录不存在')
        entity_name = str(body.get('entity_name') if 'entity_name' in body else cur['entity_name']).strip()
        platform_type = str(body.get('platform_type') if 'platform_type' in body else cur['platform_type']).strip()
        platform_name = str(body.get('platform_name') if 'platform_name' in body else cur['platform_name']).strip() or platform_type
        account_name = str(body.get('account_name') if 'account_name' in body else cur['account_name']).strip()
        if not entity_name or not platform_type or not account_name:
            raise APIError(422, '公司主体、平台类别与登录账号不能为空')

        entity_id = body.get('entity_id', cur['entity_id'])
        try:
            entity_id = int(entity_id) if entity_id not in (None, '') else None
        except (TypeError, ValueError):
            entity_id = None
        if entity_id is None:
            ent = conn.execute('SELECT id FROM entities WHERE name=? LIMIT 1', (entity_name,)).fetchone()
            if ent:
                entity_id = int(ent['id'])

        pwd_enc = cur['password_enc']
        if 'password' in body and str(body.get('password') or '').strip():
            pwd_enc = _encrypt_secret(conn, str(body.get('password')).strip())
        elif body.get('clear_password') is True:
            pwd_enc = ''

        pin_enc = cur['ukey_pin_enc']
        if 'ukey_pin' in body and str(body.get('ukey_pin') or '').strip():
            pin_enc = _encrypt_secret(conn, str(body.get('ukey_pin')).strip())
        elif body.get('clear_ukey_pin') is True:
            pin_enc = ''

        ts = now_iso()
        conn.execute(
            'UPDATE external_accounts SET entity_id=?, entity_name=?, platform_type=?, platform_name=?, '
            'login_url=?, account_name=?, password_enc=?, ukey_info=?, ukey_pin_enc=?, bind_phone=?, '
            'bind_email=?, custodian=?, status=?, cert_expire_date=?, remark=?, updated_at=?, updated_by=? '
            'WHERE id=?',
            (
                entity_id,
                entity_name,
                platform_type,
                platform_name,
                str(body.get('login_url') if 'login_url' in body else (cur['login_url'] or '')).strip(),
                account_name,
                pwd_enc,
                str(body.get('ukey_info') if 'ukey_info' in body else (cur['ukey_info'] or '')).strip(),
                pin_enc,
                str(body.get('bind_phone') if 'bind_phone' in body else (cur['bind_phone'] or '')).strip(),
                str(body.get('bind_email') if 'bind_email' in body else (cur['bind_email'] or '')).strip(),
                str(body.get('custodian') if 'custodian' in body else (cur['custodian'] or '')).strip(),
                str(body.get('status') if 'status' in body else (cur['status'] or '正常')).strip() or '正常',
                str(body.get('cert_expire_date') if 'cert_expire_date' in body else (cur['cert_expire_date'] or '')).strip(),
                str(body.get('remark') if 'remark' in body else (cur['remark'] or '')).strip(),
                ts,
                u['display_name'],
                acct_id,
            ),
        )
        audit_append(
            conn, u, 'update', 'external_account', acct_id, None,
            f'更新外部平台账号：{entity_name} · {platform_type}（{account_name}）',
            {'entity_name': entity_name, 'platform_type': platform_type, 'account_name': account_name},
            ip,
        )
        row = conn.execute('SELECT * FROM external_accounts WHERE id=?', (acct_id,)).fetchone()
    return {'ok': True, 'item': _serialize_ext_account(row, dt.date.today())}


@app.post('/api/external-accounts/{acct_id}/reveal')
def api_reveal_external_account(acct_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        row = conn.execute('SELECT * FROM external_accounts WHERE id=?', (acct_id,)).fetchone()
        if not row:
            raise APIError(404, '外部平台账号记录不存在')
        pwd = _decrypt_secret(conn, row['password_enc'] or '')
        pin = _decrypt_secret(conn, row['ukey_pin_enc'] or '')
        audit_append(
            conn, u, 'reveal_secret', 'external_account', acct_id, None,
            f"查看外部平台账号凭据：{row['entity_name']} · {row['platform_type']}（{row['account_name']}）",
            {'entity_name': row['entity_name'], 'platform_type': row['platform_type']},
            ip,
        )
    return {'ok': True, 'password': pwd, 'ukey_pin': pin}


@app.delete('/api/external-accounts/{acct_id}')
def api_delete_external_account(acct_id: int, request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        row = conn.execute('SELECT * FROM external_accounts WHERE id=?', (acct_id,)).fetchone()
        if not row:
            raise APIError(404, '外部平台账号记录不存在')
        conn.execute('DELETE FROM external_accounts WHERE id=?', (acct_id,))
        audit_append(
            conn, u, 'delete', 'external_account', acct_id, None,
            f"删除外部平台账号：{row['entity_name']} · {row['platform_type']}（{row['account_name']}）",
            {'entity_name': row['entity_name'], 'platform_type': row['platform_type'], 'account_name': row['account_name']},
            ip,
        )
    return {'ok': True}


@app.get('/api/meta')
def api_meta(request: Request) -> Dict[str, Any]:
    require_user(request)
    return cached_api_compute(('meta',), _compute_ip_meta_inner)


def _compute_ip_meta_inner() -> Dict[str, Any]:
    with db_session() as conn:
        dict_rows = conn.execute('SELECT domain,value FROM dict_values ORDER BY value').fetchall()
        dict_map: Dict[str, List[str]] = {}
        for r in dict_rows:
            dict_map.setdefault(r['domain'], []).append(r['value'])
        domain_merged = {dom: _build_domain_dict(conn, dom)['values'] for dom in DICT_DOMAINS}
        members = [
            {
                'id': r['id'], 'name': r['display_name'], 'display_name': r['display_name'],
                'role': r['role'], 'role_label': ROLE_LABEL.get(r['role'], r['role']), 'username': r['username'],
            }
            for r in conn.execute(
                "SELECT id,username,display_name,role FROM users WHERE active=1 "
                "AND role IN ('admin','editor') ORDER BY display_name"
            )
        ]
        entities = [dict(r) for r in conn.execute('SELECT id,name,short_name,region,remark FROM entities ORDER BY id')]
        agencies = [dict(r) for r in conn.execute('SELECT id,name,contact,phone,remark FROM agencies ORDER BY id')]
        eff_types = get_effective_asset_types(conn)
        counts: Dict[str, int] = {k: 0 for k in eff_types}
        for r in conn.execute('SELECT type, COUNT(*) n FROM assets GROUP BY type'):
            counts[r['type']] = r['n']
        total_assets = sum(counts.values())
        ip_addr = lan_ip()
        return {
            'app': APP_NAME,
            'asset_types': eff_types,
            'tm_classes': [{'id': k, 'label': v, 'name': f'{k}类 {v}'} for k, v in NICE_CLASSES.items()],
            'nice_classes': NICE_CLASSES,
            'entities': entities,
            'agencies': agencies,
            'statuses': domain_merged['asset_status'],
            'regions': domain_merged['region'],
            'acquires': domain_merged['acquire'],
            'handlings': domain_merged['handling'],
            'owners': domain_merged['owner'],
            'priorities': domain_merged['priority'],
            'dict': dict_map,
            'dicts': domain_merged,
            'dict_domains': DICT_DOMAINS,
            'enums': ENUMS,
            'settings': load_settings(conn),
            'members': members,
            'version': APP_VERSION,
            'schema': schema_version(conn),
            'booted_at': meta_get(conn, 'booted_at') or APP_STARTED_AT,
            'build': build_info(),
            'role_label': ROLE_LABEL,
            'lan_ip': ip_addr,
            'lan_ips': get_lan_ips(),
            'port': PORT,
            'host': INSTANCE_HOST,
            'lan_urls': get_lan_urls(PORT),
            'primary_url': f'http://{ip_addr}:{PORT}',
            'instance_lock': read_instance_lock(conn),
            'features': {
                'dict_manage': True, 'diagnostics': True, 'settings': True,
                'migrations': [{'id': m[0], 'desc': m[1]} for m in MIGRATIONS],
            },
            'total': total_assets,
            'counts': {
                **counts,
                'assets': total_assets,
                'procedures': conn.execute('SELECT COUNT(*) c FROM procedures').fetchone()['c'],
                'licenses': conn.execute('SELECT COUNT(*) c FROM licenses').fetchone()['c'],
                'transfers': conn.execute('SELECT COUNT(*) c FROM transfers').fetchone()['c'],
                'evidences': conn.execute('SELECT COUNT(*) c FROM evidences').fetchone()['c'],
                'customs': conn.execute('SELECT COUNT(*) c FROM customs').fetchone()['c'],
                'fees': conn.execute('SELECT COUNT(*) c FROM fees').fetchone()['c'],
            },
        }


@app.get('/api/backups')
def api_list_backups(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    _rows = list_backups()
    return {
        'total_size': sum(r['size'] for r in _rows), 'earliest': (_rows[-1]['ts'] if _rows else ''),
        'policy': dbm.backup_policy_lines(),
        'rows': list_backups(), 'dir': BACKUP_DIR, 'auto_at': BACKUP_AT,
        'every_hours': BACKUP_EVERY_HOURS, 'keep': BACKUP_KEEP, 'today': dt.date.today().isoformat(),
    }


@app.post('/api/backups', status_code=201)
def api_create_backup(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    name = snapshot('manual')
    with db_session(write=True) as conn:
        audit_append(conn, u, 'backup', 'system', name, None, f'手动生成数据库快照 {name}', None, client_ip(request))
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
_DESKTOP_EXE_NAME = '知识产权管理系统.exe'
_DESKTOP_ASCII_NAME = 'LegalIPSystem.exe'
_OA_BUNDLE_PREFIX = '知识产权管理系统_OA移植迁移交接包'
_OA_ASCII_PREFIX = 'LegalIPSystem_OA_Migration'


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
        data: Dict[str, Any] = {
            'exported_at': now_iso(),
            'exported_by': u['display_name'],
            'operator_ip': ip,
            'confidentiality': '内部保密文件 · 严禁外传',
            'copyright': '© 2026 示例科技有限公司 · 专有软件与数据资产',
            'version': APP_VERSION,
            'settings': load_settings(conn),
            'assets': [asset_from_row(r) for r in conn.execute('SELECT * FROM assets ORDER BY id')],
        }
        for tbl in ('procedures', 'licenses', 'transfers', 'evidences', 'customs', 'fees',
                    'entities', 'agencies', 'tasks', 'notes', 'audit_log'):
            data[tbl] = [dict(r) for r in conn.execute(f'SELECT * FROM {tbl} ORDER BY id')]
        data['dict_values'] = [dict(r) for r in conn.execute('SELECT * FROM dict_values ORDER BY domain, value')]
        data['users'] = [
            dict(r) for r in conn.execute(
                'SELECT id,username,display_name,role,active,created_at,last_login_at FROM users ORDER BY id'
            )
        ]
        audit_append(
            conn, u, 'backup', 'system', 'full_json', None,
            f"导出 JSON 全量备份（资产 {len(data['assets'])} 件，审计 {len(data['audit_log'])} 条）",
            None, ip,
        )
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    raw = json.dumps(data, ensure_ascii=False, default=str).encode('utf-8')
    return Response(
        content=raw, media_type='application/json; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="ip_backup_{stamp}.json"'},
    )


@app.get('/api/audit')
def api_audit_list(request: Request) -> Dict[str, Any]:
    require_user(request)
    q = dict(request.query_params)
    page, size = _page_params(q, default_size=40, max_size=200)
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
        aid = q.get('asset_id') or q.get('case_id')
        if aid and str(aid).isdigit():
            where.append('case_id = ?')
            args.append(int(str(aid)))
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
        total = conn.execute(f'SELECT COUNT(*) c FROM audit_log{clause}', args).fetchone()['c']
        rows = conn.execute(
            f'SELECT id,ts,actor_id,actor_name,actor_ip,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
            f'FROM audit_log{clause} ORDER BY id DESC LIMIT ? OFFSET ?',
            args + [size, (page - 1) * size],
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d['asset_id'] = d['case_id']
            try:
                d['diff'] = json.loads(r['diff']) if r['diff'] else None
            except json.JSONDecodeError:
                d['diff'] = None
            out.append(d)
        actions = [r[0] for r in conn.execute('SELECT DISTINCT action FROM audit_log ORDER BY action')]
        entities = [r[0] for r in conn.execute('SELECT DISTINCT entity FROM audit_log ORDER BY entity')]
        actors = [r[0] for r in conn.execute('SELECT DISTINCT actor_name FROM audit_log WHERE actor_name IS NOT NULL ORDER BY actor_name')]
        return {
            'total': total, 'page': page, 'size': size, 'rows': out,
            'actions': actions, 'entities': entities, 'actors': actors, 'chain': verify_chain(conn),
        }


@app.get('/api/audit/verify')
def api_audit_verify(request: Request) -> Dict[str, Any]:
    require_user(request)
    with db_session() as conn:
        return verify_chain(conn)


@app.get('/api/diagnostics')
def api_diagnostics(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    with db_session() as conn:
        tables: Dict[str, Optional[int]] = {}
        for tbl in ('assets', 'procedures', 'licenses', 'transfers', 'evidences', 'customs', 'fees',
                    'entities', 'agencies', 'tasks', 'notes', 'users', 'sessions', 'audit_log', 'dict_values', 'app_meta'):
            try:
                tables[tbl] = conn.execute(f'SELECT COUNT(*) c FROM {tbl}').fetchone()['c']
            except sqlite3.OperationalError:
                tables[tbl] = None

        integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        chain = verify_chain(conn)
        orphans: Dict[str, int] = {}
        for tbl in ('procedures', 'licenses', 'transfers', 'evidences', 'customs', 'fees', 'tasks', 'notes'):
            orphans[tbl] = conn.execute(
                f'SELECT COUNT(*) c FROM {tbl} x WHERE x.asset_id IS NOT NULL '
                'AND NOT EXISTS (SELECT 1 FROM assets a WHERE a.id=x.asset_id)'
            ).fetchone()['c']
        gaps = {
            'reg_no': conn.execute("SELECT COUNT(*) c FROM assets WHERE type != 'domain' AND (reg_no IS NULL OR reg_no='')").fetchone()['c'],
            'owner': conn.execute("SELECT COUNT(*) c FROM assets WHERE owner IS NULL OR owner=''").fetchone()['c'],
            'status': conn.execute("SELECT COUNT(*) c FROM assets WHERE status IS NULL OR status=''").fetchone()['c'],
        }
        backups = list_backups()
        log_tail: List[str] = []
        if LOG_PATH and os.path.isfile(LOG_PATH):
            try:
                with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
                    log_tail = [ln.rstrip('\n') for ln in f.readlines()[-60:]]
            except OSError:
                pass
        db_version = meta_get(conn, 'app_version')
        orphan_sum = sum(orphans.values())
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
            {'name': '无孤儿关联记录', 'ok': orphan_sum == 0, 'detail': f'共检查 8 张子表，孤儿记录 {orphan_sum} 条'},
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
            'upload_dir': UPLOAD_DIR,
            'journal': JOURNAL,
            'last_backup': backups[0]['name'] if backups else None,
            'backup_count': len(backups),
            'chain': chain,
            'lan_ip': ip_addr,
            'port': PORT,
            'host': INSTANCE_HOST,
            'lan_urls': get_lan_urls(PORT),
            'primary_url': f'http://{ip_addr}:{PORT}',
            'instance_lock': read_instance_lock(conn),
            'build': build_info(),
            'migrations': [{'id': m[0], 'desc': m[1]} for m in MIGRATIONS],
            'tables': tables,
            'gaps': gaps,
            'orphans': orphans,
            'checks': checks,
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


# ---------------------------------------------------------------- Excel / CSV 导出
def _tabular_export_response(
    headers: List[str],
    rows: List[List[Any]],
    filename_prefix: str,
    fmt: str = 'xlsx',
    sheet_title: str = '知识产权台账',
    user: Optional[Dict[str, Any]] = None,
    ip: str = '',
) -> Response:
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    if fmt == 'xlsx':
        with _export_stamp_ctx(user, ip, '知识产权管理系统'):
            xlsx_bytes = _build_styled_xlsx_bytes(sheet_title=sheet_title, headers=headers, rows=rows)
        return Response(
            content=xlsx_bytes,
            media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f'attachment; filename="{filename_prefix}_{stamp}.xlsx"'},
        )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for r in rows:
        writer.writerow(['是' if v is True else ('否' if v is False else ('' if v is None else v)) for v in r])
    op_lbl = f"{(user or {}).get('display_name') or '内部法务'}({(user or {}).get('username') or ''})"
    writer.writerow([])
    writer.writerow([f'# 内部保密文件 严禁外传 | 导出人：{op_lbl} | 时间：{dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | IP：{ip}'])
    csv_bytes = ('\ufeff' + buf.getvalue()).encode('utf-8')
    return Response(
        content=csv_bytes, media_type='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{filename_prefix}_{stamp}.csv"'},
    )


def _query_resource_rows(conn: sqlite3.Connection, res: str, q: Dict[str, Any]) -> List[Dict[str, Any]]:
    spec = RESOURCES[res]
    today = dt.date.today()
    amap = _asset_brief_map(conn)
    where: List[str] = []
    args: List[Any] = []

    for f in spec['fields']:
        v = q.get(f)
        if v is None or str(v).strip() in ('', 'all'):
            continue
        vs = str(v).strip()
        if f in ('asset_id', 'procedure_id', 'tm_class', 'target_class'):
            if vs.isdigit():
                where.append(f'{f} = ?')
                args.append(int(vs))
        elif res == 'tasks' and f == 'status':
            if vs in ('open', '待办'):
                where.append("status = '待办'")
            elif vs in ('done', '已完成'):
                where.append("status = '已完成'")
            else:
                where.append('status = ?')
                args.append(vs)
        else:
            where.append(f'{f} = ?')
            args.append(vs)

    if res == 'fees' and q.get('year') and str(q['year']).strip().isdigit():
        where.append('substr(pay_date, 1, 4) = ?')
        args.append(str(q['year']).strip())

    kw = (q.get('q') or q.get('search') or q.get('keyword') or '').strip()
    if kw and spec['search']:
        like = f'%{kw}%'
        where.append('(' + ' OR '.join(f'{c} LIKE ?' for c in spec['search']) + ')')
        args.extend([like] * len(spec['search']))

    clause = (' WHERE ' + ' AND '.join(where)) if where else ''
    raw_rows = conn.execute(f"SELECT * FROM {res}{clause} ORDER BY {spec['order']}", args).fetchall()
    out = [_enrich_resource_row(res, r, amap, today) for r in raw_rows]
    if res == 'licenses' and q.get('state') and q['state'].strip() not in ('', 'all'):
        out = [x for x in out if x.get('state') == q['state'].strip()]
    return out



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


_GLOBAL_LG_IMG_CACHE: Dict[Tuple[str, float, int, int], Tuple[bytes, int, int]] = {}
_GLOBAL_LG_IMG_LOCK = threading.Lock()


def _warmup_ip_images() -> None:
    try:
        from PIL import Image as PILImage
    except Exception:
        return
    up_dir = os.path.join(UPLOAD_DIR, 'images')
    if not os.path.isdir(up_dir):
        return
    col_px = int(14 * 7 + 5)
    row_px = int(30.0 * 96 / 72)
    box_w, box_h = max(col_px - 10, 8), max(row_px - 6, 8)
    for fn in os.listdir(up_dir):
        fp = os.path.join(up_dir, fn)
        if not os.path.isfile(fp):
            continue
        try:
            ck = (fp, 0.0, box_w, box_h)
            with _GLOBAL_LG_IMG_LOCK:
                if ck in _GLOBAL_LG_IMG_CACHE:
                    continue
            im = PILImage.open(fp)
            im.load()
            if im.mode not in ('RGB', 'RGBA'):
                im = im.convert('RGBA')
            scale = min(box_w / im.width, box_h / im.height, 1.0)
            w, h = max(1, int(im.width * scale)), max(1, int(im.height * scale))
            im = im.resize((w, h), PILImage.Resampling.LANCZOS)
            bio = io.BytesIO()
            im.save(bio, format='PNG', compress_level=1)
            with _GLOBAL_LG_IMG_LOCK:
                _GLOBAL_LG_IMG_CACHE[ck] = (bio.getvalue(), w, h)
        except Exception:
            pass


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
    ck = (fp, 0.0, box_w, box_h)
    with _GLOBAL_LG_IMG_LOCK:
        hit = _GLOBAL_LG_IMG_CACHE.get(ck)
    if hit is None:
        im = PILImage.open(fp)
        im.load()
        if im.mode not in ('RGB', 'RGBA'):
            im = im.convert('RGBA')
        scale = min(box_w / im.width, box_h / im.height, 1.0)
        w, h = max(1, int(im.width * scale)), max(1, int(im.height * scale))
        im = im.resize((w, h), PILImage.Resampling.LANCZOS)
        bio = io.BytesIO()
        im.save(bio, format='PNG', compress_level=1)
        hit = (bio.getvalue(), w, h)
        with _GLOBAL_LG_IMG_LOCK:
            _GLOBAL_LG_IMG_CACHE[ck] = hit
    raw, w, h = hit
    xi = XLImage(io.BytesIO(raw))
    xi.width, xi.height = w, h
    emu = 9525
    marker = AnchorMarker(col=col0, colOff=max((col_px - w) // 2, 0) * emu, row=r - 1, rowOff=max((row_px - h) // 2, 0) * emu)
    xi.anchor = OneCellAnchor(_from=marker, ext=XDRPositiveSize2D(w * emu, h * emu))
    ws.add_image(xi)
def _ipl_cls(a: Dict[str, Any]) -> Any:
    c, lb = a.get('tm_class'), (a.get('tm_class_label') or '').strip()
    if c in (None, ''):
        return lb or None
    return f'{c}类 {lb}'.strip()


def _ipl_strip_unpub(remark: Any) -> Any:
    parts = [p for p in re.split(r'[；;]', str(remark or '')) if p.strip() and not re.fullmatch(r'\s*(首次发表日期|创作完成日期)：未发表\s*', p)]
    return '；'.join(p.strip() for p in parts) or None


def _ipl_unpub(a: Dict[str, Any], label: str, key: str) -> Any:
    if a.get(key):
        return a.get(key)
    return '未发表' if f'{label}：未发表' in str(a.get('remark') or '') else None


def _ipl_ymd(s: Any) -> str:
    d = _lg_date(s)
    return f'{d.year}/{d.month}/{d.day}' if isinstance(d, dt.date) else str(s or '')


def _ipl_term(x: Dict[str, Any]) -> Any:
    if x.get('start_date') or x.get('end_date'):
        return f"{_ipl_ymd(x.get('start_date'))}-{_ipl_ymd(x.get('end_date'))}".strip('-')
    m = re.search(r'台账许可期限：([^；;\n]+)', str(x.get('remark') or ''))
    return m.group(1).strip() if m else None


_G = lambda k: (lambda a: a.get(k))
_IP_LEDGER_SHEETS = {
    'trademark': ('商标', 95, 'C2', [
        ('序号', None, 'seq', 6.8), ('商标名称', _G('name'), 'text', 25.2), ('国际分类', _ipl_cls, 'center', 13.4),
        ('商品/服务', _G('goods'), 'text', 36.7), ('注册国', _G('region'), 'center', 9.2), ('申请状态', _G('status'), 'status', 11.5),
        ('商标图像', '__IMG__', 'center', 14.9), ('申请号/注册号', lambda a: _lg_code(a.get('reg_no')), 'code', 15.3),
        ('业务邮件确认申请日', _G('confirm_date'), 'date', 13.2), ('提交申请日期', _G('apply_date'), 'date', 13.2),
        ('初审公告日', _G('prelim_date'), 'date', 14.1), ('注册公告日', lambda a: a.get('reg_date') or a.get('grant_date'), 'date', 13.2),
        ('注册满三年到期日', _G('three_year_date'), 'date', 14.8), ('有效期截止日', _G('expire_date'), 'date', 13.6),
        ('是否续展', _G('renew_flag'), 'center', 10.2), ('续展截至日', _G('renew_deadline'), 'date', 13.2),
        ('申请人', _G('applicant'), 'text', 23.3), ('商标权利人', _G('owner'), 'text', 24.9), ('取得方式', _G('acquire'), 'center', 10.3),
        ('代理机构', _G('agency'), 'text', 22.6), ('证书原件', _G('certificate'), 'center', 12.0), ('最新动态', _G('latest'), 'text', 48.3),
        ('办理方式', _G('handling'), 'center', 9.8), ('代办费用', _G('fee'), 'money', 16.7), ('备注', _G('remark'), 'text', 22.1),
    ]),
    'copyright_art': ('美术作品', 100, 'C2', [
        ('序号', None, 'seq', 6.8), ('作品名称', _G('name'), 'text', 38.2), ('作品类别', _G('work_category'), 'center', 10.0),
        ('创作完成日期', lambda a: _ipl_unpub(a, '创作完成日期', 'create_date'), 'date', 15.4),
        ('首次发表日期', lambda a: _ipl_unpub(a, '首次发表日期', 'publish_date'), 'date', 14.8),
        ('登记号', _G('reg_no'), 'code', 25.8), ('提交日期', _G('apply_date'), 'date', 13.2), ('登记日期', _G('grant_date'), 'date', 13.2),
        ('著作权人', _G('owner'), 'text', 24.0), ('代理机构', _G('agency'), 'text', 22.0), ('状态', _G('status'), 'status', 10.0),
        ('取得方式', _G('acquire'), 'center', 14.0), ('其他', lambda a: _ipl_strip_unpub(a.get('remark')), 'text', 22.0),
    ]),
    'copyright_music': ('音乐作品', 100, 'C2', [
        ('序号', None, 'seq', 6.8), ('作品名称', _G('name'), 'text', 32.6), ('作品类别', _G('work_category'), 'center', 10.0),
        ('权利类型', _G('right_type'), 'center', 10.0), ('登记号', _G('reg_no'), 'code', 22.3), ('制作完成日期', _G('create_date'), 'date', 15.0),
        ('提交知产局日期', _G('apply_date'), 'date', 16.0), ('证书发放日期', _G('grant_date'), 'date', 15.0),
        ('著作权人', _G('owner'), 'text', 24.0), ('申请机构', _G('agency'), 'text', 26.5), ('取得方式', _G('acquire'), 'center', 12.0),
        ('备注', _G('remark'), 'text', 18.0),
    ]),
    'software': ('软著', 100, 'C2', [
        ('序号', None, 'seq', 6.8), ('软件全称', _G('name'), 'text', 42.0), ('软件简称', _G('short_name'), 'text', 17.3),
        ('版本号', _G('version_no'), 'center', 9.5), ('登记号', _G('reg_no'), 'code', 17.5), ('开发完成日期', _G('dev_date'), 'date', 14.0),
        ('首次发布日期', _G('publish_date'), 'date', 14.0), ('登记日期', _G('grant_date'), 'date', 14.0),
        ('权利取得方式', _G('acquire'), 'center', 15.3), ('著作权人', _G('owner'), 'text', 27.0),
    ]),
    'patent': ('专利', 100, 'C2', [
        ('序号', None, 'seq', 6.8), ('专利名称', _G('name'), 'text', 22.0), ('专利类型', _G('patent_type'), 'center', 14.0),
        ('专利号/申请号', _G('reg_no'), 'code', 21.3), ('提交日期', _G('apply_date'), 'date', 13.2), ('受理日期', _G('accept_date'), 'date', 13.2),
        ('状态', _G('status'), 'status', 12.0), ('取得方式', _G('acquire'), 'center', 12.0), ('权利人', _G('owner'), 'text', 24.0),
        ('代理机构', lambda a: a.get('agency') or (a.get('handling') if a.get('handling') == '法务自办' else None), 'text', 24.0),
        ('申请结果', _G('result'), 'status', 10.5), ('授权时间', _G('grant_date'), 'date', 13.2),
        ('登记完成时间', _G('register_date'), 'date', 14.0), ('年费应缴纳时间', _G('annual_fee_due'), 'center', 16.0),
        ('备注', _G('remark'), 'text', 22.0),
    ]),
    'domain': ('域名', 100, 'C2', [
        ('序号', None, 'seq', 6.8), ('网站名称', _G('site_name'), 'text', 14.0), ('网址', _G('url'), 'text', 22.0),
        ('域名', _G('name'), 'text', 18.0), ('网站备案/许可证号', _G('icp_no'), 'code', 22.8),
        ('审核通过日期', lambda a: a.get('icp_date') or a.get('grant_date'), 'date', 16.2), ('备案域名', _G('icp_domain'), 'text', 16.0),
        ('公安备案号', _G('psb_no'), 'code', 31.5), ('备案地公安机关', _G('psb_org'), 'text', 16.1), ('备案日期', _G('psb_date'), 'date', 13.2),
        ('网站类型', _G('site_type'), 'center', 12.0), ('域名所有人', _G('owner'), 'text', 24.0),
    ]),
}
_IP_GENERIC_COLS = [
    ('序号', None, 'seq', 6.8), ('名称', _G('name'), 'text', 28.0), ('注册号/登记号', _G('reg_no'), 'code', 20.0),
    ('权利人', _G('owner'), 'text', 26.0), ('申请人', _G('applicant'), 'text', 22.0), ('状态', _G('status'), 'status', 10.5),
    ('取得方式', _G('acquire'), 'center', 10.5), ('代理机构', _G('agency'), 'text', 22.0), ('申请日', _G('apply_date'), 'date', 13.2),
    ('注册/授权/登记日', _G('grant_date'), 'date', 14.5), ('有效期截止日', _G('expire_date'), 'date', 13.5), ('备注', _G('remark'), 'text', 26.0),
]
_IP_REVOKE_COLS = [
    ('序号', None, 'seq', 6.8), ('商标名称', _G('target_name'), 'text', 18.0), ('申请/注册号', lambda x: _lg_code(x.get('target_reg_no')), 'code', 16.2),
    ('国际分类', _G('target_class'), 'center', 10.0), ('专用权人', _G('counterparty'), 'text', 24.0), ('申请日期', _G('filed_date'), 'date', 13.2),
    ('申请人', _G('applicant'), 'text', 24.0), ('申请结果', _G('result'), 'status', 10.5),
]
_IP_LICENSE_COLS = [
    ('序号', None, 'seq', 6.8), ('商标名称', _G('asset_name'), 'text', 16.0), ('申请/注册号', lambda x: _lg_code(x.get('reg_no')), 'code', 14.0),
    ('国际分类', _G('tm_class'), 'center', 10.0), ('许可方', _G('licensor'), 'text', 25.0), ('被许可方', _G('licensee'), 'text', 26.0),
    ('许可期限', _ipl_term, 'center', 21.0), ('许可区域', _G('territory'), 'center', 12.1), ('许可用途', _G('scope'), 'text', 14.3),
    ('代理机构', _G('agency'), 'text', 24.0), ('办理日期', _G('handled_date'), 'date', 13.2),
]


def _ipl_sheet(title: str, zoom: int, freeze: str, cols: List[Any], items: List[Dict[str, Any]], img_map: Optional[Dict[int, str]] = None) -> Dict[str, Any]:
    rows, images, img_col = [], {}, None
    for j, c in enumerate(cols):
        if c[1] == '__IMG__':
            img_col = j
    for i, a in enumerate(items):
        row = []
        for _h, getter, _k, _w in cols:
            if getter is None:
                row.append(i + 1)
            elif getter == '__IMG__':
                row.append(None)
                fp = (img_map or {}).get(a.get('id'))
                if fp:
                    images[i] = fp
            else:
                v = getter(a)
                row.append(None if v in ('', None) else v)
        rows.append(row)
    return {'title': title, 'headers': [c[0] for c in cols], 'kinds': [c[2] for c in cols], 'widths': [c[3] for c in cols],
            'rows': rows, 'zoom': zoom, 'freeze': freeze, 'images': images, 'image_col': img_col, 'row_height': 30.0 if img_col is not None else 22.0}


def _ip_ledger_xlsx(conn: sqlite3.Connection, items: List[Dict[str, Any]], full: bool) -> bytes:
    def okey(a):
        ln = a.get('legacy_no')
        try:
            ln = int(ln) if ln not in (None, '') else None
        except (TypeError, ValueError):
            ln = None
        return (ln is None, ln or 0, int(a.get('id') or 0))

    img_map: Dict[int, str] = {}
    for r in conn.execute("SELECT id, image_file FROM assets WHERE image_file IS NOT NULL AND image_file != ''"):
        fp = os.path.join(UPLOAD_DIR, r['image_file'])
        if os.path.isfile(fp):
            img_map[r['id']] = fp
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for a in sorted(items, key=okey):
        t = a.get('type') or ''
        if t == 'copyright':
            t = 'copyright_music' if ('音乐' in str(a.get('work_category') or '') or '录音' in str(a.get('work_category') or '')) else 'copyright_art'
        groups.setdefault(t, []).append(a)
    sheets: List[Dict[str, Any]] = []
    order = ['trademark', '__revoke__', '__license__', 'copyright_art', 'copyright_music', 'software', 'patent', 'domain']
    for key in order:
        if key == '__revoke__':
            if full:
                procs = [dict(r) for r in conn.execute("SELECT * FROM procedures WHERE kind='撤三' AND COALESCE(direction,'我方发起')='我方发起' ORDER BY id")]
                sheets.append(_ipl_sheet('商标撤三', 100, 'C2', _IP_REVOKE_COLS, procs))
            continue
        if key == '__license__':
            if full:
                lics = [dict(r) for r in conn.execute("SELECT * FROM licenses WHERE COALESCE(asset_type,'trademark') IN ('trademark','') ORDER BY id")]
                sheets.append(_ipl_sheet('商标许可', 100, 'C2', _IP_LICENSE_COLS, lics))
            continue
        lst = groups.get(key, [])
        if lst or full:
            title, zoom, freeze, cols = _IP_LEDGER_SHEETS[key]
            sheets.append(_ipl_sheet(title, zoom, freeze, cols, lst, img_map if key == 'trademark' else None))
    labels = get_effective_asset_types(conn)
    for t, lst in groups.items():
        if t in _IP_LEDGER_SHEETS:
            continue
        sheets.append(_ipl_sheet(str(labels.get(t, t) or '其他权利'), 100, 'C2', _IP_GENERIC_COLS, lst))
    if full:
        others = [dict(r) for r in conn.execute("SELECT * FROM licenses WHERE COALESCE(asset_type,'trademark') NOT IN ('trademark','') ORDER BY id")]
        if others:
            sheets.append(_ipl_sheet('其他许可', 100, 'C2', _IP_LICENSE_COLS, others))
    return _ledger_book_bytes(sheets)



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


def _export_impl(request: Request, force_fmt: Optional[str] = None) -> Response:
    u = require_user(request)
    q = dict(request.query_params)
    fmt = (force_fmt or q.get('format') or 'xlsx').strip().lower()
    res = (q.get('res') or 'assets').strip().lower()
    ip = client_ip(request)

    with db_session(write=False) as conn:
        if res == 'assets':
            items = filter_and_sort_assets(load_all_assets(conn), q)
            atype = (q.get('type') or '').strip()
            ext_cols = TYPE_EXT.get(atype, []) if atype in TYPE_EXT else []
            keys = ['id', 'type', 'name', 'reg_no'] + ext_cols + [
                k for k in ('owner', 'applicant', 'region', 'status', 'acquire', 'agency', 'handling',
                            'apply_date', 'grant_date', 'expire_date', 'days_to_expire', 'nonuse_risk', 'remark')
                if k not in ext_cols
            ]
            eff_types = get_effective_asset_types(conn)
            headers = [FIELD_LABEL.get(k, k) for k in keys]
            rows = [[eff_types.get(it.get(k), it.get(k)) if k == 'type' else it.get(k) for k in keys] for it in items]
            t_label = eff_types.get(atype, atype) if atype else '全部权利'
            _audit_export_async(u, 'export', 'asset', atype or 'all', None,
                                f'导出资产台账 {len(rows)} 条（{fmt.upper()}）', {'count': len(rows), 'type': atype, 'format': fmt}, ip)
            if fmt == 'xlsx':
                ck = (dbm.get_data_epoch(), 'assets', tuple(sorted(q.items())), u.get('username') or '', dt.date.today().isoformat())
                data = _xlsx_cache_get(ck)
                if data is None:
                    filt = {k: v for k, v in q.items() if k not in ('res', 'format', 'sort', 'order', 'page', 'size') and str(v or '').strip() not in ('', 'all')}
                    with _export_stamp_ctx(u, ip, '知识产权管理系统'):
                        data = _ip_ledger_xlsx(conn, items, full=not filt)
                    _xlsx_cache_put(ck, data)
                stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
                return Response(content=data, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                headers={'Content-Disposition': f"attachment; filename=\"ip_ledger_{atype or 'all'}_{stamp}.xlsx\""})
            return _tabular_export_response(headers, rows, f"ip_assets_{atype or 'all'}", fmt=fmt, sheet_title=f'知识产权_{t_label}', user=u, ip=ip)

        if res == 'deadlines':
            d_rows = compute_deadlines(conn, days=int(q.get('days') or 180))
            keys = ['kind', 'level', 'date', 'days_left', 'title', 'asset_type', 'asset_id', 'note']
            labels = ['节点类型', '紧急度', '到期日', '剩余天数', '事项', '资产类型', '资产ID', '说明']
            _audit_export_async(u, 'export', 'deadlines', fmt, None, f'导出到期提醒 {len(d_rows)} 条（{fmt.upper()}）', None, ip)
            return _tabular_export_response(labels, [[r.get(k) for k in keys] for r in d_rows], 'ip_deadlines', fmt=fmt, sheet_title='期限监控清单', user=u, ip=ip)

        if res in RESOURCES:
            items = _query_resource_rows(conn, res, q)
            keys = ['id'] + RESOURCES[res]['fields'] + (['state'] if res == 'licenses' else [])
            if 'asset_id' in RESOURCES[res]['fields'] and 'asset_name' not in keys:
                keys.insert(keys.index('asset_id') + 1, 'asset_name')
            headers = [FIELD_LABEL.get(k, k) for k in keys]
            r_label = RESOURCES[res]['label']
            _audit_export_async(u, 'export', res, fmt, None,
                                f"导出{r_label} {len(items)} 条（{fmt.upper()}）", {'count': len(items), 'format': fmt}, ip)
            if res == 'licenses' and fmt == 'xlsx':
                ck = (dbm.get_data_epoch(), 'licenses', tuple(sorted(q.items())), u.get('username') or '', dt.date.today().isoformat())
                data = _xlsx_cache_get(ck)
                if data is None:
                    with _export_stamp_ctx(u, ip, '知识产权管理系统'):
                        data = _ledger_book_bytes([_ipl_sheet('商标许可', 100, 'C2', _IP_LICENSE_COLS, items)])
                    _xlsx_cache_put(ck, data)
                stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
                return Response(content=data, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                headers={'Content-Disposition': f'attachment; filename="ip_licenses_{stamp}.xlsx"'})
            return _tabular_export_response(headers, [[it.get(k) for k in keys] for it in items], f'ip_{res}', fmt=fmt, sheet_title=r_label, user=u, ip=ip)

        raise APIError(400, f'不支持导出的资源类型：{res}')


@app.get('/api/export/xlsx')
def api_export_xlsx(request: Request) -> Response:
    return _export_impl(request, force_fmt='xlsx')


@app.post('/api/export/table-xlsx')
async def api_export_table_xlsx(request: Request) -> Response:
    tu = require_user(request)
    body = await read_body(request)
    headers = [str(x) for x in (body.get('headers') or [])]
    rows = body.get('rows') or []
    sheet = str(body.get('sheet') or '导出清单')
    with _export_stamp_ctx(tu, client_ip(request), '知识产权管理系统'):
        xlsx_bytes = _build_styled_xlsx_bytes(sheet_title=sheet, headers=headers, rows=rows)
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M')
    return Response(
        content=xlsx_bytes,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="ip_export_{stamp}.xlsx"'},
    )


@app.get('/api/export/csv')
def api_export_csv(request: Request) -> Response:
    return _export_impl(request, force_fmt='csv')


@app.get('/api/export')
def api_export(request: Request) -> Response:
    return _export_impl(request)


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


# ================================================================ 6a. 公盘知产档案浏览与智能提取 API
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
        return _archive_ext.extract_asset_from_folder(rel=rel, raw_path=raw_path)
    except ValueError as exc:
        raise APIError(400, str(exc))


# ================================================================ 7. 通用子资源 CRUD API
# res ∈ procedures, licenses, transfers, customs, fees, entities, agencies, tasks
def _check_res(res: str) -> Dict[str, Any]:
    if res not in RESOURCES:
        raise APIError(404, f'接口不存在：/api/{res}')
    return RESOURCES[res]


def _collect_res_payload(
    conn: sqlite3.Connection, res: str, body: Dict[str, Any], existing: Optional[sqlite3.Row] = None
) -> Dict[str, Any]:
    spec = RESOURCES[res]
    errors: List[str] = []
    out: Dict[str, Any] = {f: existing[f] for f in spec['fields']} if existing else {f: None for f in spec['fields']}
    if not existing:
        for k, dv in spec.get('defaults', {}).items():
            out[k] = dv

    if res == 'tasks' and 'case_id' in body and 'asset_id' not in body:
        body = {**body, 'asset_id': body.get('case_id')}

    for f in spec['fields']:
        if f not in body:
            continue
        raw_v = body.get(f)
        if res == 'tasks' and f == 'status':
            if raw_v in (True, 'done', '已完成'):
                out[f] = '已完成'
                continue
            if raw_v in (False, 'open', '待办'):
                out[f] = '待办'
                continue
        out[f] = clean_value(f, raw_v, errors)

    if res == 'tasks' and 'done' in body and 'status' not in body:
        out['status'] = '已完成' if body['done'] else '待办'

    if existing is None:
        for k, dv in spec.get('defaults', {}).items():
            if out.get(k) is None:
                out[k] = dv

    for req_f, req_label in spec.get('required', {}).items():
        if out.get(req_f) in (None, ''):
            errors.append(f'{req_label}为必填项')

    if out.get('asset_id'):
        ar = conn.execute('SELECT id, type, name, reg_no, ext FROM assets WHERE id=?', (out['asset_id'],)).fetchone()
        if not ar:
            errors.append(f"关联资产 #{out['asset_id']} 不存在")
        elif res == 'licenses':
            out['asset_type'] = out.get('asset_type') or ar['type']
            out['asset_name'] = out.get('asset_name') or ar['name']
            out['reg_no'] = out.get('reg_no') or ar['reg_no']
            if out.get('tm_class') is None and ar['type'] == 'trademark':
                try:
                    out['tm_class'] = json.loads(ar['ext'] or '{}').get('tm_class')
                except json.JSONDecodeError:
                    pass

    if res == 'fees' and out.get('procedure_id'):
        if not conn.execute('SELECT 1 FROM procedures WHERE id=?', (out['procedure_id'],)).fetchone():
            errors.append(f"关联程序 #{out['procedure_id']} 不存在")

    uniq = spec.get('unique')
    if uniq and out.get(uniq):
        dup = conn.execute(
            f'SELECT id FROM {res} WHERE {uniq}=?' + (' AND id != ?' if existing else ''),
            (out[uniq], existing['id']) if existing else (out[uniq],),
        ).fetchone()
        if dup:
            errors.append(f"{spec['label']}「{out[uniq]}」已存在")

    if errors:
        raise APIError(422, '；'.join(errors), {'fields': errors})
    return out


@app.get('/api/{res}')
def api_res_list(res: str, request: Request) -> Dict[str, Any]:
    _check_res(res)
    require_user(request)
    q = dict(request.query_params)
    if res == 'tasks' and 'case_id' in q and 'asset_id' not in q:
        q['asset_id'] = q['case_id']
    default_sz = 500 if res in ('entities', 'agencies', 'tasks') else 50
    page, size = _page_params(q, default_size=default_sz, max_size=2000)
    with db_session() as conn:
        all_rows = _query_resource_rows(conn, res, q)
        total = len(all_rows)
        rows = all_rows[(page - 1) * size: page * size]
        payload: Dict[str, Any] = {'total': total, 'page': page, 'size': size, 'rows': rows}
        if res == 'tasks':
            today_s = dt.date.today().isoformat()
            payload['open'] = conn.execute("SELECT COUNT(*) c FROM tasks WHERE status='待办'").fetchone()['c']
            payload['done'] = conn.execute("SELECT COUNT(*) c FROM tasks WHERE status='已完成'").fetchone()['c']
            payload['overdue'] = conn.execute(
                "SELECT COUNT(*) c FROM tasks WHERE status='待办' AND due_date IS NOT NULL AND due_date != '' AND due_date < ?",
                (today_s,),
            ).fetchone()['c']
            payload['today'] = conn.execute(
                "SELECT COUNT(*) c FROM tasks WHERE status='待办' AND due_date = ?", (today_s,)
            ).fetchone()['c']
        return payload


@app.get('/api/{res}/{item_id}')
def api_res_get(res: str, item_id: int, request: Request) -> Dict[str, Any]:
    spec = _check_res(res)
    require_user(request)
    with db_session() as conn:
        r = conn.execute(f'SELECT * FROM {res} WHERE id=?', (item_id,)).fetchone()
        if not r:
            raise APIError(404, f"{spec['label']}不存在")
        row = _enrich_resource_row(res, r, _asset_brief_map(conn), dt.date.today())
        return {'row': row, 'item': row}


@app.post('/api/{res}', status_code=201)
async def api_res_create(res: str, request: Request) -> Dict[str, Any]:
    spec = _check_res(res)
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)
    with db_session(write=True) as conn:
        data = _collect_res_payload(conn, res, body)
        if res == 'tasks' and not data.get('owner'):
            data['owner'] = u['display_name']
        ts = now_iso()
        cols = list(data.keys()) + ['version', 'created_at', 'updated_at', 'created_by', 'updated_by']
        vals = list(data.values()) + [1, ts, ts, u['display_name'], u['display_name']]
        cur = conn.execute(f"INSERT INTO {res} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        rid = cur.lastrowid
        aid = data.get('asset_id') if 'asset_id' in data else None
        audit_append(
            conn, u, f'{res[:-1]}_create', res[:-1] if res.endswith('s') else res, rid, aid,
            f"新增{spec['label']}：{spec['title'](data)}",
            {'after': {k: v for k, v in data.items() if v is not None}}, ip,
        )
        raw = conn.execute(f'SELECT * FROM {res} WHERE id=?', (rid,)).fetchone()
        row = _enrich_resource_row(res, raw, _asset_brief_map(conn), dt.date.today())
    resp: Dict[str, Any] = {'ok': True, 'id': rid, 'row': row, 'item': row}
    if res == 'tasks':
        resp['task'] = row
    return resp


@app.put('/api/{res}/{item_id}')
async def api_res_update(res: str, item_id: int, request: Request) -> Dict[str, Any]:
    spec = _check_res(res)
    u = require_user(request, ['admin', 'editor'])
    body = await read_body(request)
    ip = client_ip(request)
    with db_session(write=True) as conn:
        cur_row = conn.execute(f'SELECT * FROM {res} WHERE id=?', (item_id,)).fetchone()
        if not cur_row:
            raise APIError(404, f"{spec['label']}不存在")
        if body.get('version') is not None:
            try:
                cv = int(body['version'])
            except (TypeError, ValueError):
                cv = -1
            if cv != cur_row['version']:
                cur_enriched = _enrich_resource_row(res, cur_row, _asset_brief_map(conn), dt.date.today())
                raise APIError(
                    409,
                    f"该{spec['label']}已被 {cur_row['updated_by'] or '他人'} 于 {cur_row['updated_at']} 修改，请刷新后再试",
                    {'conflict': True, 'current': cur_enriched, 'server_version': cur_row['version']},
                )

        merged = _collect_res_payload(conn, res, body, existing=cur_row)
        diff = {
            k: {'from': cur_row[k], 'to': v}
            for k, v in merged.items()
            if cur_row[k] != v and not (cur_row[k] in (None, '') and v in (None, ''))
        }
        if not diff:
            row = _enrich_resource_row(res, cur_row, _asset_brief_map(conn), dt.date.today())
            return {'ok': True, 'id': item_id, 'unchanged': True, 'version': cur_row['version'], 'row': row}

        extra_cols: Dict[str, Any] = {}
        if res == 'tasks' and 'status' in diff:
            if merged['status'] == '已完成':
                extra_cols['done_at'] = now_iso()
                extra_cols['done_by'] = u['display_name']
            else:
                extra_cols['done_at'] = None
                extra_cols['done_by'] = None

        new_ver = cur_row['version'] + 1
        ts = now_iso()
        all_updates = {**merged, **extra_cols, 'version': new_ver, 'updated_at': ts, 'updated_by': u['display_name']}
        sets = ', '.join(f'{k}=?' for k in all_updates)
        conn.execute(f'UPDATE {res} SET {sets} WHERE id=?', list(all_updates.values()) + [item_id])
        aid = merged.get('asset_id') if 'asset_id' in merged else None
        audit_append(
            conn, u, f'{res[:-1]}_update', res[:-1] if res.endswith('s') else res, item_id, aid,
            f"修改{spec['label']}：{spec['title'](merged)}", diff, ip,
        )
        raw = conn.execute(f'SELECT * FROM {res} WHERE id=?', (item_id,)).fetchone()
        row = _enrich_resource_row(res, raw, _asset_brief_map(conn), dt.date.today())
    resp: Dict[str, Any] = {'ok': True, 'id': item_id, 'version': new_ver, 'row': row, 'item': row}
    if res == 'tasks':
        resp['task'] = row
    return resp


@app.delete('/api/{res}/{item_id}')
def api_res_delete(res: str, item_id: int, request: Request) -> Dict[str, Any]:
    spec = _check_res(res)
    u = require_user(request, ['admin', 'editor'])
    ip = client_ip(request)
    with db_session(write=True) as conn:
        r = conn.execute(f'SELECT * FROM {res} WHERE id=?', (item_id,)).fetchone()
        if not r:
            raise APIError(404, f"{spec['label']}不存在")
        before = dict(r)
        aid = before.get('asset_id')
        conn.execute(f'DELETE FROM {res} WHERE id=?', (item_id,))
        audit_append(
            conn, u, f'{res[:-1]}_delete', res[:-1] if res.endswith('s') else res, item_id, aid,
            f"删除{spec['label']}：{spec['title'](before)}", {'before': before}, ip,
        )
    return {'ok': True, 'id': item_id}




def _ip_asset_match_key(a: Dict[str, Any]) -> Tuple[str, str, str, str]:
    t = str(a.get('type') or '').strip()
    reg = re.sub(r'\s+', '', str(a.get('reg_no') or '')).upper()
    nm = re.sub(r'\s+', '', str(a.get('name') or '')).upper()
    cls = str(a.get('tm_class') or '').strip()
    if reg:
        return (t, 'REG', reg, cls)
    return (t, 'NAME', nm, cls)


_IP_SYNC_FIELDS = ('status', 'owner', 'agency', 'apply_date', 'grant_date', 'expire_date', 'image_url', 'remark')


def _ip_keyed(rows: List[Dict[str, Any]], sort_by_id: bool = False) -> List[Tuple[Dict[str, Any], Tuple[Any, ...]]]:
    """同名同类未注册商标等匹配键重复时，按出现顺序（库内按 id）逐一配对，避免多行台账反复覆盖同一条记录。"""
    seq = sorted(rows, key=lambda x: int(x.get('id') or 0)) if sort_by_id else list(rows)
    cnt: Dict[Any, int] = {}
    out = []
    for x in seq:
        k = _ip_asset_match_key(x)
        n = cnt.get(k, 0)
        cnt[k] = n + 1
        out.append((x, tuple(k) + (n,)))
    return out


def _ip_ex_map(existing: List[Dict[str, Any]]) -> Dict[Any, Dict[str, Any]]:
    return {k: x for x, k in _ip_keyed(existing, True)}


def _ip_has_changes(parsed: Dict[str, Any], ex_map: Dict[Any, Any]) -> bool:
    for item, mk in _ip_keyed(parsed.get('assets', [])):
        cur = ex_map.get(mk)
        if not cur:
            return True
        for k in _IP_SYNC_FIELDS:
            nv = item.get(k)
            if nv not in (None, '') and str(cur.get(k) or '').strip() != str(nv).strip():
                return True
    return False



def _ip_ledger_preview_core() -> Dict[str, Any]:
    import importer
    ledger_fp = importer.find_latest_ip_ledger()
    if not os.path.isfile(ledger_fp):
        raise APIError(400, f'未找到知识产权 Excel 清单：{ledger_fp}')
    try:
        parsed = importer.convert(ledger_fp, DATA_DIR)
    except Exception as exc:  # noqa: BLE001
        raise APIError(500, f'解析知识产权 Excel 清单失败：{exc!r}') from exc
    with db_session() as conn:
        existing = [asset_from_row(r) for r in conn.execute('SELECT * FROM assets')]
    ex_map = _ip_ex_map(existing)
    new_cnt, upd_cnt, same_cnt = 0, 0, 0
    for item, mk in _ip_keyed(parsed.get('assets', [])):
        cur = ex_map.get(mk)
        if not cur:
            new_cnt += 1
        else:
            changed = any(
                item.get(k) not in (None, '') and str(cur.get(k) or '').strip() != str(item.get(k) or '').strip()
                for k in _IP_SYNC_FIELDS
            )
            if changed:
                upd_cnt += 1
            else:
                same_cnt += 1
    return {
        'ledger': ledger_fp,
        'total_ledger': len(parsed.get('assets', [])),
        'total_db': len(existing),
        'new': new_cnt,
        'changed': upd_cnt,
        'unchanged': same_cnt,
    }


def _ip_ledger_apply_core(u: Dict[str, Any], ip: Optional[str] = None) -> Dict[str, Any]:
    import importer
    ledger_fp = importer.find_latest_ip_ledger()
    if not os.path.isfile(ledger_fp):
        raise APIError(400, f'未找到知识产权 Excel 清单：{ledger_fp}')
    try:
        parsed = importer.convert(ledger_fp, DATA_DIR)
    except Exception as exc:  # noqa: BLE001
        raise APIError(500, f'解析知识产权 Excel 清单失败：{exc!r}') from exc

    with db_session() as _c0:
        _ex0 = _ip_ex_map([asset_from_row(r) for r in _c0.execute('SELECT * FROM assets')])
    if not _ip_has_changes(parsed, _ex0):
        return {'ok': True, 'safety': None, 'new': 0, 'changed': 0, 'unchanged': len(parsed.get('assets', [])), 'ledger': ledger_fp}
    safety = snapshot('pre-import')
    new_cnt, upd_cnt, same_cnt = 0, 0, 0
    with db_session(write=True) as conn:
        existing = [asset_from_row(r) for r in conn.execute('SELECT * FROM assets')]
        ex_map = _ip_ex_map(existing)
        now = now_iso()
        for item, mk in _ip_keyed(parsed.get('assets', [])):
            cur = ex_map.get(mk)
            if not cur:
                clean_item = dict(item)
                clean_item.pop('id', None)
                insert_asset(conn, clean_item, u['display_name'])
                new_cnt += 1
            else:
                merged = dict(cur)
                diff = {}
                for k in _IP_SYNC_FIELDS:
                    nv = item.get(k)
                    if nv not in (None, '') and str(cur.get(k) or '').strip() != str(nv).strip():
                        diff[k] = {'from': cur.get(k), 'to': nv}
                        merged[k] = nv
                if diff:
                    common, ext = split_asset(merged)
                    sets = ', '.join(f'{c}=?' for c in common) + ', ext=?, version=version+1, updated_at=?, updated_by=?'
                    vals = list(common.values()) + [json.dumps(ext, ensure_ascii=False), now, u['display_name'], cur['id']]
                    conn.execute(f'UPDATE assets SET {sets} WHERE id=?', vals)
                    upd_cnt += 1
                else:
                    same_cnt += 1
        # 同步新增主体与代理机构名录
        cur_ents = {r['name'] for r in conn.execute('SELECT name FROM entities')}
        for e in parsed.get('entities', []):
            if e.get('name') and e['name'] not in cur_ents:
                conn.execute(
                    'INSERT INTO entities (name,short_name,region,remark,version,created_at,updated_at,created_by,updated_by) VALUES (?,?,?,?,1,?,?,?,?)',
                    (e['name'], e.get('short_name'), e.get('region'), e.get('remark'), now, now, u['display_name'], u['display_name']),
                )
                cur_ents.add(e['name'])
        cur_ags = {r['name'] for r in conn.execute('SELECT name FROM agencies')}
        for g in parsed.get('agencies', []):
            if g.get('name') and g['name'] not in cur_ags:
                conn.execute(
                    'INSERT INTO agencies (name,contact,phone,remark,version,created_at,updated_at,created_by,updated_by) VALUES (?,?,?,?,1,?,?,?,?)',
                    (g['name'], g.get('contact'), g.get('phone'), g.get('remark'), now, now, u['display_name'], u['display_name']),
                )
                cur_ags.add(g['name'])
        audit_append(
            conn, u, 'sync', 'ledger', os.path.basename(ledger_fp), None,
            f'从 Excel 清单增量同步：新增 {new_cnt} 件、更新 {upd_cnt} 件、一致 {same_cnt} 件（保护快照 {safety}）',
            {'new': new_cnt, 'changed': upd_cnt, 'unchanged': same_cnt, 'safety': safety}, ip,
        )
    return {'ok': True, 'safety': safety, 'new': new_cnt, 'changed': upd_cnt, 'unchanged': same_cnt}



# ==================== v18 台账每日定时同步 / 手动同步 / 撤销同步 / 回滚影响预览 ====================
LEDGER_SYSTEM_ACTOR = {'id': None, 'username': 'system', 'display_name': '系统定时同步', 'role': 'admin'}
_LEDGER_SYNC_LOCK = threading.Lock()
_IMPACT_SKIP_ACTIONS = ('login', 'login_failed', 'logout', 'export', 'backup', 'reveal_secret')
_MAIN_TABLE = 'assets'
_MAIN_UNIT = '件知识产权记录'


def _file_sha256(fp: str) -> str:
    h = hashlib.sha256()
    with open(fp, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _ledger_file() -> str:
    import importer
    return importer.find_latest_ip_ledger()


def _ledger_engine_apply(actor: Dict[str, Any], ip: Optional[str]) -> Dict[str, Any]:
    return _ip_ledger_apply_core(actor, ip)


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


@app.get('/api/import/preview')
def api_ip_import_preview(request: Request) -> Dict[str, Any]:
    require_user(request, ['admin'])
    return _ip_ledger_preview_core()


@app.post('/api/import/apply')
def api_ip_import_apply(request: Request) -> Dict[str, Any]:
    u = require_user(request, ['admin'])
    run, res = run_ledger_sync(u, client_ip(request), 'manual')
    if run['status'] == 'error':
        raise APIError(400, run['message'] or '同步失败')
    return {'ok': True, 'safety': run.get('safety'), 'new': run['new'], 'changed': run['changed'],
            'unchanged': run['unchanged'], 'run': run}

# 拦截未匹配的 /api/* 路径，避免被下方 StaticFiles 吞为 404 HTML
@app.api_route('/api/{rest_of_path:path}', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
def api_not_found(rest_of_path: str) -> JSONResponse:
    raise APIError(404, f'接口不存在：/api/{rest_of_path}')


# ================================================================ 8. 静态资源挂载（必须在所有 /api/* 之后）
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
    return Response('知识产权管理系统 前端资源尚未就绪', media_type='text/plain; charset=utf-8')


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
    log(f'  {APP_NAME} (FastAPI) 已启动 · v{APP_VERSION}')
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
        uvicorn.run(app, host=HOST, port=PORT, log_level='warning', access_log=False)
    finally:
        release_instance_lock()
        log('服务已停止，值守锁已释放')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
