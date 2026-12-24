#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法务案件管理系统 V2 —— 数据库与核心存储模块 (database.py)
包含：
  * SQLite 连接管理与写锁保护
  * 完整建表 Schema（与 V1 100% 兼容：users, sessions, cases, audit_log, tasks, case_notes, app_meta, dict_values）
  * 防篡改审计日志触发器与 SHA-256 哈希链
  * 结构迁移机制（MIGRATIONS）
  * seed.json 初始化导入
  * 在线一致性备份、恢复与定时调度
  * 法院层级/地域推导、台账 xlsx 同步与单实例值守心跳锁
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import sys
sys.dont_write_bytecode = True
import threading
import time
from typing import Any, Dict, Generator, List, Optional, Tuple

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_env_file() -> None:
    """读取同目录 deploy.env（KEY=VALUE），已存在的环境变量优先。"""
    path = os.path.join(BASE, 'deploy.env')
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding='utf-8-sig') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())
    except OSError:
        pass


_load_env_file()

# ---------------------------------------------------------------- 路径与配置
DATA_DIR = os.environ.get('CASE_DATA_DIR') or os.path.join(BASE, 'data')
SEED_PATH = os.path.join(BASE, 'data', 'seed.json')
if not os.path.isfile(SEED_PATH):
    SEED_PATH = os.path.join(DATA_DIR, 'seed.json')
DB_PATH = os.path.join(DATA_DIR, 'cases.db')
WEB_DIR = os.path.join(BASE, 'web_ui') if os.path.isdir(os.path.join(BASE, 'web_ui')) else os.path.join(BASE, 'web')
PORT = int(os.environ.get('CASE_PORT', '8001'))
HOST = os.environ.get('CASE_HOST', '0.0.0.0')
SESSION_HOURS = int(os.environ.get('CASE_SESSION_HOURS', '2160'))

def _is_net_path(p: str) -> bool:
    if p.startswith('\\\\') or p.startswith('//'):
        return True
    if os.name == 'nt' and len(p) >= 2 and p[1] == ':':
        try:
            import ctypes
            return ctypes.windll.kernel32.GetDriveTypeW(p[:2] + '\\') == 4  # DRIVE_REMOTE
        except Exception:  # noqa: BLE001
            return False
    return False


_NET_PATH = _is_net_path(DB_PATH)
JOURNAL = os.environ.get('CASE_JOURNAL') or ('DELETE' if _NET_PATH else 'WAL')
LOG_PATH = os.environ.get('CASE_LOG') or os.path.join(DATA_DIR, 'server.log')

DEFAULT_ADMIN = ('admin', os.environ.get('DEFAULT_ADMIN_PASSWORD', 'ChangeMe@2026'), '系统管理员')
APP_VERSION = os.environ.get('CASE_VERSION', '2.0.0')
APP_STARTED_AT = dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

ROLE_LABEL = {'admin': '管理员', 'editor': '法务', 'viewer': '只读'}

# 允许人工维护的字段词典（与台账已有值合并，共同作为表单候选项）
DICT_DOMAINS: Dict[str, str] = {
    'case_type': '案件类型',
    'cause': '立案案由',
    'stage': '阶段',
    'status': '进度',
    'role': '我方法律地位',
    'dept': '归属部门',
    'handler': '办理方',
    'owner': '承办人',
    'priority': '优先级',
    'court_level': '机关层级',
    'region': '所在地',
}

DICT_DEFAULTS: Dict[str, List[str]] = {
    'case_type': ['合同纠纷', '劳动纠纷', '知产纠纷', '租赁纠纷', '加盟纠纷', '食品安全', '人身安全', '行政复议/诉讼'],
    'cause': [
        '买卖合同纠纷', '房屋租赁合同纠纷', '租赁合同纠纷', '特许经营合同纠纷',
        '劳动合同纠纷', '劳动争议', '侵害商标权纠纷', '知识产权侵权',
        '不正当竞争纠纷', '产品责任纠纷', '服务合同纠纷', '承揽合同纠纷',
        '违反安全保障义务责任纠纷',
    ],
    'stage': ['一审', '二审', '再审', '执行', '仲裁', '诉前调解'],
    'status': ['进行中', '已结案', '已结束'],
    'priority': ['高', '中', '低'],
    'role': ['原告', '被告', '申请人', '被申请人', '申请执行人', '被执行人', '上诉人', '被上诉人', '第三人'],
    'handler': ['总部办理', '委外办理', '律师办理', '法务自办'],
}

# 可编辑字段（用于表单与审计差异）
EDITABLE: List[str] = [
    'legacy_no', 'case_no', 'case_type', 'cause', 'stage', 'status', 'role', 'plaintiff', 'defendant',
    'authority', 'dept', 'handler', 'owner', 'priority', 'claim', 'result',
    'claim_amount', 'award_amount', 'award_ratio', 'hearing_date', 'closed_date',
    'received_date', 'agent', 'preservation', 'remark', 'amount_note', 'hearing_note',
    'court_level', 'region', 'exclude_amount_stats',
]

CASE_COLS: List[str] = [
    'legacy_no', 'received_date', 'case_no', 'case_type', 'cause', 'dept', 'plaintiff', 'defendant',
    'role', 'authority', 'claim', 'result', 'stage', 'claim_amount', 'award_amount', 'award_ratio',
    'amount_note', 'handler', 'hearing_date', 'hearing_note', 'status', 'closed_date', 'agent',
    'preservation', 'remark', 'owner', 'priority', 'year', 'court_level', 'region', 'source', 'exclude_amount_stats',
]

NUMBER_FIELDS = {'claim_amount', 'award_amount', 'award_ratio'}
DATE_FIELDS = {'received_date', 'hearing_date', 'closed_date'}
OPEN_STATUS = '进行中'

_print_lock = threading.Lock()
WRITE_LOCK = threading.RLock()


def now_iso() -> str:
    return dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def log(*args: Any) -> None:
    with _print_lock:
        if sys.stdout is not None:
            try:
                print(*args, flush=True)
            except OSError:
                pass
        if LOG_PATH:
            try:
                os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
                with open(LOG_PATH, 'a', encoding='utf-8') as f:
                    f.write('%s  %s\n' % (now_iso(), ' '.join(str(a) for a in args)))
            except OSError:
                pass


# ---------------------------------------------------------------- SQLite 连接管理（含线程级只读长连接池与实时数据纪元号）
_DATA_DIR_READY = False
_RO_TLS = threading.local()
_RO_POOL_LOCK = threading.Lock()
_RO_CONNS: List[Tuple[str, sqlite3.Connection]] = []
_DATA_EPOCH = 1
_DB_MTIME_CACHE: Tuple[float, float] = (0.0, 0.0)


def bump_data_epoch() -> int:
    global _DATA_EPOCH
    _DATA_EPOCH += 1
    return _DATA_EPOCH


def get_data_epoch() -> int:
    global _DATA_EPOCH, _DB_MTIME_CACHE
    now_t = time.monotonic()
    last_chk, last_mt = _DB_MTIME_CACHE
    if now_t - last_chk > 5.0:
        try:
            mt = os.path.getmtime(DB_PATH)
        except OSError:
            mt = 0.0
        if last_mt and mt != last_mt:
            _DATA_EPOCH += 1
        _DB_MTIME_CACHE = (now_t, mt)
    return _DATA_EPOCH


def close_ro_pool() -> None:
    with _RO_POOL_LOCK:
        items = list(_RO_CONNS)
        _RO_CONNS.clear()
    for _, c in items:
        try:
            c.close()
        except Exception:  # noqa: BLE001
            pass
    if hasattr(_RO_TLS, 'conn'):
        _RO_TLS.conn = None
        _RO_TLS.path = None


def db(readonly_fast: bool = False) -> sqlite3.Connection:
    """创建并配置单个 SQLite 连接；readonly_fast=True 时跳过重复目录创建与 journal_mode 写锁。"""
    global _DATA_DIR_READY
    if not _DATA_DIR_READY:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        _DATA_DIR_READY = True
    conn = sqlite3.connect(DB_PATH, timeout=25, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not readonly_fast:
        conn.execute(f'PRAGMA journal_mode={JOURNAL}')
        conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=25000')
    conn.execute('PRAGMA cache_size=-16000')
    conn.execute('PRAGMA temp_store=MEMORY')
    return conn


def _get_thread_ro_conn() -> sqlite3.Connection:
    c = getattr(_RO_TLS, 'conn', None)
    p = getattr(_RO_TLS, 'path', None)
    if c is not None and p == DB_PATH:
        try:
            c.execute('SELECT 1')
            return c
        except sqlite3.Error:
            try:
                c.close()
            except Exception:  # noqa: BLE001
                pass
    c = db(readonly_fast=True)
    _RO_TLS.conn = c
    _RO_TLS.path = DB_PATH
    with _RO_POOL_LOCK:
        _RO_CONNS.append((DB_PATH, c))
    return c


@contextlib.contextmanager
def db_session(write: bool = False) -> Generator[sqlite3.Connection, None, None]:
    """上下文管理连接；write=True 持有全局写锁并更新数据纪元号；只读请求复用线程级热缓存连接。"""
    if write:
        with WRITE_LOCK:
            conn = db(readonly_fast=False)
            try:
                yield conn
                conn.commit()
                bump_data_epoch()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
    else:
        conn = _get_thread_ro_conn()
        yield conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI Depends 依赖注入连接生成器。"""
    conn = db()
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------- 建表 Schema
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT UNIQUE NOT NULL,
    display_name    TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    salt            TEXT NOT NULL,
    role            TEXT NOT NULL DEFAULT 'editor',
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    last_login_at   TEXT,
    must_change_pwd INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    id            INTEGER PRIMARY KEY,
    legacy_no     INTEGER,
    received_date TEXT,
    case_no       TEXT,
    case_type     TEXT,
    cause         TEXT,
    dept          TEXT,
    plaintiff     TEXT,
    defendant     TEXT,
    role          TEXT,
    authority     TEXT,
    claim         TEXT,
    result        TEXT,
    stage         TEXT,
    claim_amount  REAL,
    award_amount  REAL,
    award_ratio   REAL,
    amount_note   TEXT,
    handler       TEXT,
    hearing_date  TEXT,
    hearing_note  TEXT,
    status        TEXT,
    closed_date   TEXT,
    agent         TEXT,
    preservation  TEXT,
    remark        TEXT,
    owner         TEXT,
    priority      TEXT,
    year          INTEGER,
    court_level   TEXT,
    region        TEXT,
    source        TEXT,
    version       INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT,
    updated_at    TEXT,
    created_by    TEXT,
    updated_by    TEXT,
    exclude_amount_stats INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    actor_id    INTEGER,
    actor_name  TEXT,
    actor_ip    TEXT,
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_id   TEXT,
    case_id     INTEGER,
    summary     TEXT,
    diff        TEXT,
    prev_hash   TEXT NOT NULL,
    hash        TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, '审计日志为追加式记录，禁止修改');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, '审计日志为追加式记录，禁止删除');
END;

CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    INTEGER,
    title      TEXT NOT NULL,
    kind       TEXT,
    priority   TEXT DEFAULT '中',
    due_date   TEXT,
    owner      TEXT,
    status     TEXT NOT NULL DEFAULT '待办',
    note       TEXT,
    created_at TEXT NOT NULL,
    created_by TEXT,
    done_at    TEXT,
    done_by    TEXT
);

CREATE TABLE IF NOT EXISTS case_notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    INTEGER NOT NULL,
    ts         TEXT NOT NULL,
    author     TEXT,
    kind       TEXT,
    content    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_case ON tasks(case_id);
CREATE INDEX IF NOT EXISTS idx_notes_case ON case_notes(case_id);
CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);
CREATE INDEX IF NOT EXISTS idx_cases_type ON cases(case_type);
CREATE INDEX IF NOT EXISTS idx_cases_hearing ON cases(hearing_date);
CREATE INDEX IF NOT EXISTS idx_cases_legacy ON cases(legacy_no);
CREATE INDEX IF NOT EXISTS idx_cases_year ON cases(year);
CREATE INDEX IF NOT EXISTS idx_cases_dept ON cases(dept);
CREATE INDEX IF NOT EXISTS idx_cases_owner ON cases(owner);
CREATE INDEX IF NOT EXISTS idx_audit_case ON audit_log(case_id);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS app_meta (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dict_values (
    domain     TEXT NOT NULL,
    value      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT,
    PRIMARY KEY (domain, value)
);
"""


# ---------------------------------------------------------------- 口令与账号工具
PW_ALPHABET = 'ACDEFGHJKLMNPQRTUVWXY34679acdefghjkmnpqrtuvwxy'
USERNAME_BAD = re.compile(r'[^\u4e00-\u9fa5A-Za-z0-9_.-]')


def hash_password(password: str, salt_hex: Optional[str] = None) -> Tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 180000)
    return dk.hex(), salt.hex()


def verify_password(password: str, password_hash: str, salt_hex: str) -> bool:
    calc, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(calc, password_hash)


def gen_password(n: int = 10) -> str:
    return ''.join(secrets.choice(PW_ALPHABET) for _ in range(n))


def clean_username(s: Optional[str]) -> str:
    """账号允许中文姓名，剔除空格与不可用符号。"""
    return USERNAME_BAD.sub('', (s or '').replace(' ', '')).strip()


def valid_username(s: str) -> bool:
    return 2 <= len(s) <= 32 and bool(re.fullmatch(r'[\u4e00-\u9fa5A-Za-z0-9_.-]+', s))


def gen_username(conn: sqlite3.Connection, base: str) -> str:
    """以中文姓名作为登录账号；重名时追加序号。"""
    used = {r[0] for r in conn.execute('SELECT username FROM users')}
    base_clean = clean_username(base)[:28] or 'fawu'
    if base_clean not in used:
        return base_clean
    i = 2
    while True:
        cand = f'{base_clean}{i}'
        if cand not in used:
            return cand
        i += 1


# ---------------------------------------------------------------- 审计哈希链与元信息
def audit_append(
    conn: sqlite3.Connection,
    actor: Optional[Dict[str, Any]],
    action: str,
    entity: str,
    entity_id: Any = None,
    case_id: Optional[int] = None,
    summary: Optional[str] = None,
    diff: Any = None,
    ip: Optional[str] = None,
) -> str:
    """追加一条 SHA-256 哈希链审计记录（调用时建议在 WRITE_LOCK 内）。"""
    with WRITE_LOCK:
        row = conn.execute('SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1').fetchone()
        prev = row['hash'] if row else '0' * 64
        ts = now_iso()
        diff_txt = json.dumps(diff, ensure_ascii=False, sort_keys=True, default=str) if diff is not None else ''
        actor_id = actor.get('id') if actor else None
        actor_name = (actor.get('display_name') if actor else None) or '系统'
        payload = '|'.join([
            prev,
            ts,
            str(actor_id) if actor_id is not None else '',
            actor_name,
            action,
            entity,
            str(entity_id if entity_id is not None else ''),
            str(case_id if case_id is not None else ''),
            summary or '',
            diff_txt,
        ])
        h = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        conn.execute(
            'INSERT INTO audit_log (ts,actor_id,actor_name,actor_ip,action,entity,entity_id,'
            'case_id,summary,diff,prev_hash,hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                ts,
                actor_id,
                actor_name,
                ip,
                action,
                entity,
                str(entity_id) if entity_id is not None else None,
                case_id,
                summary,
                diff_txt or None,
                prev,
                h,
            ),
        )
        return h


def verify_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    """逐条重算并验证审计日志 SHA-256 哈希链完整性。"""
    rows = conn.execute(
        'SELECT id,ts,actor_id,actor_name,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
        'FROM audit_log ORDER BY id ASC'
    ).fetchall()
    prev = '0' * 64
    for r in rows:
        payload = '|'.join([
            prev,
            r['ts'],
            str(r['actor_id']) if r['actor_id'] is not None else '',
            r['actor_name'] or '',
            r['action'],
            r['entity'],
            str(r['entity_id'] or ''),
            str(r['case_id'] or ''),
            r['summary'] or '',
            r['diff'] or '',
        ])
        expect = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        if r['prev_hash'] != prev or r['hash'] != expect:
            return {'ok': False, 'total': len(rows), 'broken_id': r['id'], 'head_hash': prev}
        prev = r['hash']
    return {'ok': True, 'total': len(rows), 'broken_id': None, 'head_hash': prev}


def meta_get(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    try:
        r = conn.execute('SELECT value FROM app_meta WHERE key=?', (key,)).fetchone()
    except sqlite3.OperationalError:
        return default
    return r['value'] if r else default


def meta_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        'INSERT INTO app_meta (key,value,updated_at) VALUES (?,?,?) '
        'ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at',
        (key, str(value), now_iso()),
    )


# ---------------------------------------------------------------- 派生字段与业务工具
CITY_REGION: Dict[str, str] = {
    '上海': '上海市', '北京': '北京市', '天津': '天津市', '重庆': '重庆市',
    '石家庄': '河北省', '唐山': '河北省', '保定': '河北省', '廊坊': '河北省', '河北': '河北省',
    '太原': '山西省', '山西': '山西省',
    '呼和浩特': '内蒙古自治区', '包头': '内蒙古自治区', '内蒙古': '内蒙古自治区',
    '沈阳': '辽宁省', '大连': '辽宁省', '辽宁': '辽宁省',
    '长春': '吉林省', '吉林': '吉林省',
    '哈尔滨': '黑龙江省', '黑龙江': '黑龙江省',
    '南京': '江苏省', '无锡': '江苏省', '徐州': '江苏省', '昆山': '江苏省', '苏州': '江苏省',
    '常州': '江苏省', '南通': '江苏省', '扬州': '江苏省', '江苏': '江苏省',
    '杭州': '浙江省', '宁波': '浙江省', '温州': '浙江省', '海宁': '浙江省', '嘉兴': '浙江省',
    '绍兴': '浙江省', '金华': '浙江省', '义乌': '浙江省', '浙江': '浙江省',
    '合肥': '安徽省', '芜湖': '安徽省', '利辛': '安徽省', '亳州': '安徽省', '安徽': '安徽省',
    '福州': '福建省', '厦门': '福建省', '泉州': '福建省', '福建': '福建省',
    '南昌': '江西省', '赣州': '江西省', '江西': '江西省',
    '济南': '山东省', '青岛': '山东省', '烟台': '山东省', '潍坊': '山东省', '山东': '山东省',
    '郑州': '河南省', '洛阳': '河南省', '河南': '河南省',
    '武汉': '湖北省', '宜昌': '湖北省', '襄阳': '湖北省', '湖北': '湖北省',
    '长沙': '湖南省', '株洲': '湖南省', '湖南': '湖南省',
    '广州': '广东省', '深圳': '广东省', '佛山': '广东省', '珠海': '广东省', '东莞': '广东省',
    '中山': '广东省', '惠州': '广东省', '汕头': '广东省', '广东': '广东省',
    '南宁': '广西壮族自治区', '桂林': '广西壮族自治区', '广西': '广西壮族自治区',
    '海口': '海南省', '三亚': '海南省', '海南': '海南省',
    '成都': '四川省', '自贡': '四川省', '绵阳': '四川省', '四川': '四川省',
    '贵阳': '贵州省', '贵州': '贵州省',
    '昆明': '云南省', '云南': '云南省',
    '拉萨': '西藏自治区', '西藏': '西藏自治区',
    '西安': '陕西省', '陕西': '陕西省',
    '兰州': '甘肃省', '甘肃': '甘肃省',
    '西宁': '青海省', '青海': '青海省',
    '银川': '宁夏回族自治区', '宁夏': '宁夏回族自治区',
    '乌鲁木齐': '新疆维吾尔自治区', '新疆': '新疆维吾尔自治区',
    '香港': '中国香港', '澳门': '中国澳门', '台北': '中国台湾',
}


def region_of(authority: Optional[str]) -> Optional[str]:
    """按受理机关名称中的城市/省级关键字推导地域；无法判定时返回 None。"""
    if not authority:
        return None
    for key in ('香港特别行政区', '澳门特别行政区', '台湾'):
        if key in authority:
            return {'香港特别行政区': '中国香港', '澳门特别行政区': '中国澳门', '台湾': '中国台湾'}[key]
    for city, region in CITY_REGION.items():
        if city in authority:
            return region
    return None


def court_level_of(authority: Optional[str]) -> Optional[str]:
    """按中国法院组织体系推导机关层级：基层/中级/高级/最高/专门法院/仲裁机构。"""
    if not authority:
        return None
    a = authority
    if '仲裁' in a:
        return '仲裁机构'
    if '最高人民法院' in a:
        return '最高人民法院'
    if '高级人民法院' in a:
        return '高级人民法院'
    if '中级人民法院' in a:
        return '中级人民法院'
    if any(k in a for k in ('知识产权法院', '互联网法院', '金融法院', '海事法院', '铁路运输法院')):
        return '专门法院'
    if any(k in a for k in ('裁判法院', '区域法院', '高等法院', '终审法院')):
        return '中国香港法院'
    if '人民法院' in a:
        return '基层人民法院'
    return '待核实'


def to_float(v: Any) -> Optional[float]:
    if v is None or v == '':
        return None
    try:
        return float(str(v).replace(',', '').replace('，', '').strip())
    except (TypeError, ValueError):
        return None


def clean_field(v: Any, field: str) -> Any:
    if isinstance(v, str):
        v = v.strip()
        if v == '':
            return None
    if field in NUMBER_FIELDS:
        return to_float(v)
    if field in DATE_FIELDS or field == 'due_date':
        if not v:
            return None
        m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})', str(v))
        if m:
            return '%04d-%02d-%02d' % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return None
    if field == 'exclude_amount_stats':
        return 1 if v in (1, '1', True, 'true', 'True', 'yes', 'on') else 0
    if field == 'legacy_no' and v is not None:
        try:
            return int(float(str(v).strip()))
        except (TypeError, ValueError):
            return None
    return v


def year_of(case_no: Optional[str], received: Optional[str]) -> Optional[int]:
    if received and len(str(received)) >= 4 and str(received)[:4].isdigit():
        return int(str(received)[:4])
    if case_no:
        m = re.search(r'[（(](\d{4})[）)]', str(case_no))
        if m:
            return int(m.group(1))
    return None


def derive_ratio(claim: Optional[float], award: Optional[float]) -> Optional[float]:
    if claim and award is not None and claim > 0:
        return round(award / claim, 4)
    return None


def our_party(row: Any) -> Tuple[Optional[str], Optional[str]]:
    """判定我方当事人与相对方。"""
    role = row['role'] or ''
    if '（原告）' in role or '(原告)' in role:
        return row['plaintiff'], row['defendant']
    if '（被告）' in role or '(被告)' in role:
        return row['defendant'], row['plaintiff']
    if any(k in role for k in ('被告', '被申请人', '被执行人', '被上诉人')):
        return row['defendant'], row['plaintiff']
    if any(k in role for k in ('原告', '申请人', '申请执行人', '上诉人')):
        return row['plaintiff'], row['defendant']
    return row['defendant'], row['plaintiff']


def norm_name(v: Optional[str]) -> str:
    if not v:
        return ''
    s = re.sub(r'[\s　]', '', str(v))
    s = s.split('/第三人')[0].split('第三人：')[0]
    return s


def is_stub(row: Any) -> bool:
    return not any(row[k] for k in ('case_no', 'case_type', 'plaintiff', 'defendant', 'authority'))


def is_amount_anomaly(row: Any) -> bool:
    """已结案件金额异常检测：请求>0但判裁为0/空，或判裁>0但请求为0/空（剔除非涉司诉求特别标记案件）。"""
    try:
        if row['exclude_amount_stats']:
            return False
    except (KeyError, IndexError, TypeError):
        pass
    if row['status'] not in ('已结案', '已结束'):
        return False
    claim = row['claim_amount'] or 0
    award = row['award_amount'] or 0
    return (claim > 0 and award == 0) or (award > 0 and claim == 0)


def case_flags(row: Any, today: dt.date) -> List[Dict[str, str]]:
    """根据真实字段计算提示标记（始终返回列表）。"""
    flags: List[Dict[str, str]] = []
    if is_stub(row):
        return [{'k': 'stub', 't': '信息待更新'}]
    try:
        if row['exclude_amount_stats']:
            flags.append({'k': 'non_company_claim', 't': '非涉司诉求·不计统计'})
    except (KeyError, IndexError, TypeError):
        pass
    status = row['status']
    if status == OPEN_STATUS:
        hd = row['hearing_date']
        if hd:
            try:
                d = dt.date.fromisoformat(hd)
                delta = (d - today).days
                if 0 <= delta <= 7:
                    flags.append({'k': 'hearing_soon', 't': f'{delta} 天后开庭' if delta > 0 else '今日开庭'})
                elif delta < 0:
                    flags.append({'k': 'hearing_past', 't': f'开庭日已过 {abs(delta)} 天'})
            except ValueError:
                pass
        else:
            flags.append({'k': 'no_hearing', 't': '未登记开庭日'})
        miss = []
        if not row['case_no']:
            miss.append('案号')
        if not row['case_type']:
            miss.append('案件类型')
        if not row['authority']:
            miss.append('受理机关')
        if not row['claim_amount'] and not row['amount_note']:
            miss.append('请求金额')
        if miss:
            flags.append({'k': 'incomplete', 't': '缺' + '、'.join(miss)})
    elif is_amount_anomaly(row):
        flags.append({'k': 'amount_anomaly', 't': '金额异常'})
    return flags


# ---------------------------------------------------------------- 数据迁移机制 (MIGRATIONS)
def _audit_triggers_off(conn: sqlite3.Connection) -> None:
    conn.execute('DROP TRIGGER IF EXISTS audit_log_no_update')


def _audit_triggers_on(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, '审计日志为追加式记录，禁止修改');
END""")


def _m_users_flag(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute('PRAGMA table_info(users)')}
    if 'must_change_pwd' not in cols:
        conn.execute('ALTER TABLE users ADD COLUMN must_change_pwd INTEGER NOT NULL DEFAULT 0')


def _m_case_indexes(conn: sqlite3.Connection) -> None:
    conn.executescript(
        'CREATE INDEX IF NOT EXISTS idx_cases_legacy ON cases(legacy_no);'
        'CREATE INDEX IF NOT EXISTS idx_cases_year ON cases(year);'
        'CREATE INDEX IF NOT EXISTS idx_cases_dept ON cases(dept);'
    )


def _m_audit_chain_repair(conn: sqlite3.Connection) -> None:
    rows = [dict(r) for r in conn.execute(
        'SELECT id,ts,actor_id,actor_name,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
        'FROM audit_log ORDER BY id ASC'
    )]
    if not rows:
        return
    prev = '0' * 64
    repaired = []
    for r in rows:
        payload = '|'.join([
            prev, r['ts'], str(r['actor_id']) if r['actor_id'] is not None else '',
            r['actor_name'] or '', r['action'], r['entity'],
            str(r['entity_id'] or ''), str(r['case_id'] or ''),
            r['summary'] or '', r['diff'] or '',
        ])
        expect = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        if r['prev_hash'] != prev or r['hash'] != expect:
            conn.execute('UPDATE audit_log SET prev_hash=?, hash=? WHERE id=?', (prev, expect, r['id']))
            repaired.append(r['id'])
            r['hash'] = expect
        prev = r['hash']
    if repaired:
        log('[迁移] 审计链重算完成：%d 条（#%s…）' % (len(repaired), repaired[0]))
        audit_append(
            conn, None, 'repair', 'audit', 'chain', None,
            '修复审计哈希序列化不一致（空 actor_id），重算 %d 条记录' % len(repaired),
            {'ids': repaired},
        )


def _m_v2_schema_enhancements(conn: sqlite3.Connection) -> None:
    task_cols = {r[1] for r in conn.execute('PRAGMA table_info(tasks)')}
    if 'priority' not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN priority TEXT DEFAULT '中'")
    conn.executescript(
        'CREATE INDEX IF NOT EXISTS idx_cases_owner ON cases(owner);'
        'CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);'
    )


def _m_exclude_amount_stats(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute('PRAGMA table_info(cases)')}
    if 'exclude_amount_stats' not in cols:
        conn.execute('ALTER TABLE cases ADD COLUMN exclude_amount_stats INTEGER NOT NULL DEFAULT 0')
    conn.execute(
        "UPDATE cases SET exclude_amount_stats = 1, "
        "amount_note = CASE WHEN amount_note IS NULL OR amount_note = '' "
        "THEN '股东股权冻结协助执行，非对公司诉求标的（不计入诉讼额统计）' ELSE amount_note END "
        "WHERE id = 159 OR case_no LIKE '%鲁0116执保1807号%'"
    )


def _m_owner_claim_and_transfers(conn: sqlite3.Connection) -> None:
    """承办人 30 日认领期基准配置与承办移交审批表。"""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS case_owner_transfers (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id        INTEGER NOT NULL,
            case_no        TEXT,
            from_owner     TEXT,
            to_owner       TEXT NOT NULL,
            reason         TEXT,
            status         TEXT NOT NULL DEFAULT 'pending',
            requested_by   TEXT NOT NULL,
            requested_uid  INTEGER,
            requested_at   TEXT NOT NULL,
            reviewed_by    TEXT,
            reviewed_uid   INTEGER,
            reviewed_at    TEXT,
            review_note    TEXT
        )
    """)
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_owner_transfers_status ON case_owner_transfers(status, requested_at DESC)'
    )
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_owner_transfers_case ON case_owner_transfers(case_id, status)'
    )
    if not meta_get(conn, 'owner_claim_start_date', ''):
        meta_set(conn, 'owner_claim_start_date', dt.date.today().isoformat())
    if not meta_get(conn, 'owner_claim_days', ''):
        meta_set(conn, 'owner_claim_days', '30')


MIGRATIONS = [
    (1, '账号表增加首次登录改密标记', _m_users_flag),
    (2, '案件常用字段索引', _m_case_indexes),
    (3, '审计链哈希序列化修复', _m_audit_chain_repair),
    (4, 'V2 待办优先级字段与扩展索引', _m_v2_schema_enhancements),
    (5, '非涉司诉求标的特别标记与统计剔除', _m_exclude_amount_stats),
    (6, '承办人30日认领期与管理员审批移交表', _m_owner_claim_and_transfers),
]


def schema_version(conn: sqlite3.Connection) -> int:
    v = meta_get(conn, 'schema_version', '0')
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def apply_migrations(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    cur_v = schema_version(conn)
    applied = []
    for vid, desc, fn in MIGRATIONS:
        if vid <= cur_v:
            continue
        _audit_triggers_off(conn)
        try:
            fn(conn)
        finally:
            _audit_triggers_on(conn)
        meta_set(conn, 'schema_version', vid)
        meta_set(conn, f'migration_{vid}', desc)
        conn.commit()
        applied.append({'id': vid, 'desc': desc})
        log(f'[迁移] schema v{vid} 已应用：{desc}')
    return applied


# ---------------------------------------------------------------- 初始化与 Seed 导入
def init_db() -> None:
    """建表、执行迁移、确保内置管理员账号就绪并导入初始 seed.json 数据。"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with db_session(write=True) as conn:
        conn.executescript(SCHEMA)
        conn.commit()

        apply_migrations(conn)
        meta_set(conn, 'app_version', APP_VERSION)
        meta_set(conn, 'booted_at', APP_STARTED_AT)

        # 检查或初始化管理员账号
        u0, p0, n0 = DEFAULT_ADMIN
        if conn.execute('SELECT COUNT(*) c FROM users').fetchone()['c'] == 0:
            ph, salt = hash_password(p0)
            conn.execute(
                'INSERT INTO users (username,display_name,password_hash,salt,role,active,created_at,must_change_pwd) '
                'VALUES (?,?,?,?,?,?,?,1)',
                (u0, n0, ph, salt, 'admin', 1, now_iso()),
            )
            log(f'[初始化] 已创建默认管理员账号：{u0} / {p0}（首次登录须修改口令）')
        else:
            r = conn.execute('SELECT * FROM users WHERE username=?', (u0,)).fetchone()
            if r and not r['must_change_pwd']:
                if verify_password(p0, r['password_hash'], r['salt']):
                    conn.execute('UPDATE users SET must_change_pwd=1 WHERE id=?', (r['id'],))
                    log('[安全] 管理员仍在使用初始口令，已标记为下次登录须改密')

        # 清理已过期会话
        conn.execute('DELETE FROM sessions WHERE expires_at <= ?', (now_iso(),))

        # 导入 seed.json
        if conn.execute('SELECT COUNT(*) c FROM cases').fetchone()['c'] == 0 and os.path.isfile(SEED_PATH):
            with open(SEED_PATH, 'rb') as bf:
                raw_bytes = bf.read()
            seed_hash = hashlib.sha256(raw_bytes).hexdigest()
            seed = json.loads(raw_bytes.decode('utf-8'))
            cols = [
                'id', 'legacy_no', 'received_date', 'case_no', 'case_type', 'cause', 'dept',
                'plaintiff', 'defendant', 'role', 'authority', 'claim', 'result', 'stage',
                'claim_amount', 'award_amount', 'award_ratio', 'amount_note', 'handler',
                'hearing_date', 'hearing_note', 'status', 'closed_date', 'agent',
                'preservation', 'remark', 'owner', 'priority', 'year', 'court_level', 'region',
                'source', 'version', 'created_at', 'updated_at', 'created_by', 'updated_by',
            ]
            ts = now_iso()
            for idx, c in enumerate(seed, start=1):
                row = dict(c)
                row['id'] = row.get('id') or idx
                row['court_level'] = row.get('court_level') or court_level_of(c.get('authority'))
                row['region'] = row.get('region') or region_of(c.get('authority'))
                row['year'] = row.get('year') or year_of(c.get('case_no'), c.get('received_date'))
                vals = [row.get(k) for k in cols[:-5]] + [1, ts, ts, '系统导入', '系统导入']
                conn.execute(
                    f"INSERT INTO cases ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    vals,
                )
            audit_append(
                conn, None, 'import', 'ledger', 'seed', None,
                f'初始化导入台账 {len(seed)} 条记录（来源：seed.json，校验值 {seed_hash[:16]}…）',
                {'count': len(seed), 'sha256': seed_hash},
            )
            log(f'[初始化] 已导入案件 {len(seed)} 条')


# ---------------------------------------------------------------- 备份与恢复
BACKUP_DIR = os.environ.get('CASE_BACKUP_DIR') or os.path.join(DATA_DIR, 'backups')
BACKUP_KEEP = int(os.environ.get('CASE_BACKUP_KEEP', '120'))
BACKUP_AT = os.environ.get('CASE_BACKUP_AT', '23:30')
BACKUP_EVERY_HOURS = float(os.environ.get('CASE_BACKUP_EVERY_HOURS', '4'))
_RESTORE_LOCK = threading.Lock()
BACKUP_NAME_RE = re.compile(r'^cases-\d{8}-\d{6}-(auto|manual|pre-restore|pre-import)\.db$')

# ---------------------------------------------------------------- v18 备份去重与分层保留
_FP_SKIP_TABLES = {'sessions', 'audit_log'}
_FP_SKIP_COLS = {'last_login_at'}
_BK_STATE_FILE = os.path.join(BACKUP_DIR, '_backup_state.json')
_BK_STATE_LOCK = threading.Lock()
BACKUP_KEEP_ALL_DAYS = 7
BACKUP_PROTECT_DAYS = 180
BACKUP_PROTECT_MIN = 30


def data_fingerprint() -> str:
    """业务数据指纹：排除会话、审计、心跳与登录时间等易变内容，用于判断“数据是否有改动”。"""
    h = hashlib.sha256()
    con = sqlite3.connect(DB_PATH, timeout=20)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for t in tables:
            if t in _FP_SKIP_TABLES:
                continue
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")') if r[1] not in _FP_SKIP_COLS]
            if not cols:
                continue
            q = 'SELECT ' + ','.join(f'"{c}"' for c in cols) + f' FROM "{t}"'
            if t == 'app_meta':
                q += " WHERE key NOT IN ('booted_at','instance_lock')"
            h.update(t.encode('utf-8'))
            try:
                rows = con.execute(q + ' ORDER BY rowid')
            except sqlite3.OperationalError:
                rows = con.execute(q)
            for row in rows:
                h.update(repr(row).encode('utf-8', 'replace'))
    finally:
        con.close()
    return h.hexdigest()


def _bk_state_load() -> Dict[str, Any]:
    try:
        with open(_BK_STATE_FILE, 'r', encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _bk_state_update(**kw: Any) -> None:
    with _BK_STATE_LOCK:
        d = _bk_state_load()
        d.update(kw)
        os.makedirs(BACKUP_DIR, exist_ok=True)
        tmp = _BK_STATE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _BK_STATE_FILE)


def backup_policy_lines() -> List[str]:
    return [
        f'每 {BACKUP_EVERY_HOURS:g} 小时及每天 {BACKUP_AT} 检查，数据有改动才备份',
        '近 7 天全部保留 · 30 天内每天 1 份 · 半年内每周 1 份 · 两年内每月 1 份',
        '同步前、回滚前及手动备份保留 180 天',
    ]



def snapshot(kind: str = 'auto') -> str:
    """使用 SQLite 在线备份接口生成一致性快照（含 WAL 内容），返回文件名。"""
    if kind not in ('auto', 'manual', 'pre-restore', 'pre-import'):
        kind = 'manual'
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    name = f'cases-{stamp}-{kind}.db'
    path = os.path.join(BACKUP_DIR, name)
    if os.path.exists(path):
        time.sleep(1.05)
        stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        name = f'cases-{stamp}-{kind}.db'
        path = os.path.join(BACKUP_DIR, name)

    try:
        _fp_now = data_fingerprint()
    except Exception:  # noqa: BLE001
        _fp_now = ''
    src = sqlite3.connect(DB_PATH, timeout=20)
    try:
        dst = sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    if _fp_now:
        _bk_state_update(last_fp=_fp_now)
    prune_backups()
    return name


def list_backups() -> List[Dict[str, Any]]:
    if not os.path.isdir(BACKUP_DIR):
        return []
    kind_labels = {
        'auto': '定时自动备份',
        'manual': '手动即时备份',
        'pre-restore': '回滚前保护快照',
        'pre-import': '同步前保护快照',
    }
    rows = []
    for fn in os.listdir(BACKUP_DIR):
        if not BACKUP_NAME_RE.match(fn):
            continue
        fp = os.path.join(BACKUP_DIR, fn)
        try:
            st = os.stat(fp)
        except OSError:
            continue
        m = re.match(r'^cases-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-(auto|manual|pre-restore|pre-import)\.db$', fn)
        ts = '%s-%s-%s %s:%s:%s' % m.groups()[:6] if m else ''
        kind = m.group(7) if m else 'auto'
        rows.append({
            'name': fn,
            'size': st.st_size,
            'ts': ts,
            'kind': kind,
            'kind_label': kind_labels.get(kind, kind),
            'date': '%s-%s-%s' % m.groups()[:3] if m else '',
        })
    rows.sort(key=lambda r: r['name'], reverse=True)
    return rows


def prune_backups() -> None:
    """分层保留：近 7 天全留；30 天内每天留最新 1 份；180 天内每周 1 份；730 天内每月 1 份；
    同步前/回滚前/手动备份保留 180 天且至少保留最近 30 份。"""
    rows = list_backups()
    now = dt.datetime.now()
    keep = set()
    seen = set()
    prot_idx = 0
    for r in rows:  # 新 -> 旧
        try:
            t = dt.datetime.strptime(r['ts'], '%Y-%m-%d %H:%M:%S')
        except (ValueError, TypeError, KeyError):
            keep.add(r['name'])
            continue
        age = (now - t).days
        if r['kind'] != 'auto':
            if prot_idx < BACKUP_PROTECT_MIN or age < BACKUP_PROTECT_DAYS:
                keep.add(r['name'])
            prot_idx += 1
            continue
        if age < BACKUP_KEEP_ALL_DAYS:
            keep.add(r['name'])
            continue
        if age < 30:
            key = ('d', t.date())
        elif age < 180:
            key = ('w',) + tuple(t.isocalendar()[:2])
        elif age < 730:
            key = ('m', t.year, t.month)
        else:
            continue
        if key not in seen:
            seen.add(key)
            keep.add(r['name'])
    for r in rows:
        if r['name'] not in keep:
            try:
                os.remove(os.path.join(BACKUP_DIR, r['name']))
            except OSError:
                pass


def restore_backup(name: str, actor: Dict[str, Any], ip: Optional[str] = None) -> str:
    """回滚到指定备份；回滚前先将当前库另存为 pre-restore 保护快照。"""
    if not BACKUP_NAME_RE.match(name or ''):
        raise ValueError('备份文件名非法')
    src_path = os.path.join(BACKUP_DIR, name)
    if not os.path.isfile(src_path):
        raise ValueError('备份文件不存在')
    safety = snapshot('pre-restore')
    with WRITE_LOCK, _RESTORE_LOCK:
        close_ro_pool()
        for suffix in ('-wal', '-shm'):
            fp = DB_PATH + suffix
            if os.path.exists(fp):
                try:
                    os.remove(fp)
                except OSError:
                    pass
        shutil.copy2(src_path, DB_PATH)
        conn = db()
        try:
            apply_migrations(conn)
            n = conn.execute('SELECT COUNT(*) c FROM cases').fetchone()['c']
            audit_append(
                conn, actor, 'restore', 'system', name, None,
                f'从备份 {name} 回滚数据库，快照内案件 {n} 条；回滚前数据已另存为 {safety}',
                {'restored_from': name, 'safety_snapshot': safety, 'cases_count': n},
                ip,
            )
            conn.commit()
        finally:
            conn.close()
        bump_data_epoch()
    return safety


def backup_scheduler(stop_event: Optional[threading.Event] = None) -> None:
    """后台备份调度：每 N 小时及每日固定时刻检查一次，业务数据有改动才生成快照（避免重复堆积）。"""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    while not (stop_event and stop_event.is_set()):
        try:
            now = dt.datetime.now()
            st = _bk_state_load()
            last_check = None
            try:
                last_check = dt.datetime.strptime(st.get('last_check') or '', '%Y-%m-%d %H:%M:%S')
            except ValueError:
                last_check = None
            due_interval = BACKUP_EVERY_HOURS > 0 and (
                last_check is None or (now - last_check).total_seconds() >= BACKUP_EVERY_HOURS * 3600)
            hh, mm = [int(x) for x in BACKUP_AT.split(':')]
            today = now.strftime('%Y%m%d')
            due_daily = (now.hour, now.minute) >= (hh, mm) and st.get('daily_done') != today
            if due_interval or due_daily:
                fp = data_fingerprint()
                has_auto = any(r['kind'] == 'auto' for r in list_backups())
                if fp != st.get('last_fp') or not has_auto:
                    name = snapshot('auto')
                    log(f'[备份] 数据有改动，已自动备份：{name}')
                upd = {'last_check': now.strftime('%Y-%m-%d %H:%M:%S')}
                if due_daily:
                    upd['daily_done'] = today
                _bk_state_update(**upd)
        except Exception as exc:  # noqa: BLE001
            log(f'[备份] 调度异常：{exc!r}')

        if stop_event:
            if stop_event.wait(300):
                break
        else:
            time.sleep(300)


# ---------------------------------------------------------------- v18 台账定时同步状态（独立文件，回滚数据库不影响）
LEDGER_SYNC_FILE = os.path.join(DATA_DIR, 'ledger_autosync.json')
LEDGER_SYNC_DEFAULT_AT = '12:30'
_LEDGER_SYNC_IO_LOCK = threading.Lock()


def _ls_load() -> Dict[str, Any]:
    try:
        with open(LEDGER_SYNC_FILE, 'r', encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except Exception:  # noqa: BLE001
        d = {}
    cfg = d.get('config') if isinstance(d.get('config'), dict) else {}
    cfg.setdefault('enabled', True)
    cfg.setdefault('at', LEDGER_SYNC_DEFAULT_AT)
    d['config'] = cfg
    if not isinstance(d.get('runs'), list):
        d['runs'] = []
    d.setdefault('skip_sha', '')
    return d


def _ls_save(d: Dict[str, Any]) -> None:
    tmp = LEDGER_SYNC_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LEDGER_SYNC_FILE)


def ledger_sync_state() -> Dict[str, Any]:
    with _LEDGER_SYNC_IO_LOCK:
        return _ls_load()


def ledger_sync_set_config(enabled: bool, at: str) -> Dict[str, Any]:
    at = (at or '').strip()
    if not re.match(r'^([01]\d|2[0-3]):[0-5]\d$', at):
        raise ValueError('同步时间格式应为 HH:MM')
    with _LEDGER_SYNC_IO_LOCK:
        d = _ls_load()
        d['config'] = {'enabled': bool(enabled), 'at': at}
        _ls_save(d)
        return d['config']


def ledger_sync_record(run: Dict[str, Any]) -> None:
    with _LEDGER_SYNC_IO_LOCK:
        d = _ls_load()
        d['runs'].insert(0, run)
        d['runs'] = d['runs'][:120]
        if run.get('status') == 'ok':
            d['skip_sha'] = ''
        _ls_save(d)


def ledger_sync_find(run_id: str) -> Optional[Dict[str, Any]]:
    for r in ledger_sync_state()['runs']:
        if str(r.get('id')) == str(run_id):
            return r
    return None


def ledger_sync_mark_reverted(run_id: str, by: str, safety: str) -> None:
    with _LEDGER_SYNC_IO_LOCK:
        d = _ls_load()
        for r in d['runs']:
            if str(r.get('id')) == str(run_id):
                r['reverted'] = True
                r['reverted_at'] = now_iso()
                r['reverted_by'] = by
                r['revert_safety'] = safety
                d['skip_sha'] = r.get('sha') or ''
        _ls_save(d)


# ---------------------------------------------------------------- 局域网地址与实例心跳锁
INSTANCE_HOST = socket.gethostname()
INSTANCE_PID = os.getpid()
LOCK_TTL = 150
HEARTBEAT_SEC = 60


_LAN_IPS_MEM: Tuple[float, List[str]] = (0.0, [])


def get_lan_ips() -> List[str]:
    """返回本机可用的局域网 IPv4 列表（内存缓存 180 秒，避免每次请求阻塞于 Windows NetBIOS 解析）。"""
    global _LAN_IPS_MEM
    now_t = time.monotonic()
    if _LAN_IPS_MEM[1] and (now_t - _LAN_IPS_MEM[0] < 180.0):
        return list(_LAN_IPS_MEM[1])
    res = _probe_lan_ips_raw()
    _LAN_IPS_MEM = (now_t, res)
    return list(res)


def _probe_lan_ips_raw() -> List[str]:
    ips: List[str] = []
    try:
        ips = [
            ip for ip in socket.gethostbyname_ex(socket.gethostname())[2]
            if not ip.startswith('127.')
        ]
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        probe_ip = s.getsockname()[0]
        s.close()
        if probe_ip and not probe_ip.startswith('127.') and probe_ip not in ips:
            ips.append(probe_ip)
    except OSError:
        pass

    def rank(ip: str) -> int:
        if ip.startswith('10.'):
            return 0
        if ip.startswith('192.168.'):
            return 1
        try:
            if ip.startswith('172.') and 16 <= int(ip.split('.')[1]) <= 31:
                return 1
        except (ValueError, IndexError):
            pass
        if ip.startswith('198.18.') or ip.startswith('169.254.'):
            return 4
        return 2

    return sorted(dict.fromkeys(ips), key=rank)


def lan_ip() -> str:
    ips = get_lan_ips()
    return ips[0] if ips else '127.0.0.1'


def get_lan_urls(port: int = PORT) -> List[str]:
    urls = [f'http://{ip}:{port}' for ip in get_lan_ips() if not (ip.startswith('169.254.') or ip.startswith('198.18.') or ip.startswith('198.19.'))]
    if INSTANCE_HOST:
        host_url = f'http://{INSTANCE_HOST}:{port}'
        if host_url not in urls:
            urls.append(host_url)
    if not urls:
        urls.append(f'http://127.0.0.1:{port}')
    return urls


def lock_payload() -> Dict[str, Any]:
    return {
        'host': INSTANCE_HOST,
        'pid': INSTANCE_PID,
        'ip': lan_ip(),
        'port': PORT,
        'ts': dt.datetime.now().isoformat(timespec='seconds'),
        'version': APP_VERSION,
    }


def read_instance_lock(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    raw = meta_get(conn, 'instance_lock')
    if not raw:
        return None
    try:
        cur = json.loads(raw)
        dt.datetime.fromisoformat(cur.get('ts', ''))
        return cur
    except (ValueError, TypeError, AttributeError):
        return None


def write_instance_lock(conn: sqlite3.Connection) -> Dict[str, Any]:
    payload = lock_payload()
    meta_set(conn, 'instance_lock', json.dumps(payload, ensure_ascii=False))
    conn.commit()
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(os.path.join(DATA_DIR, 'current_host.txt'), 'w', encoding='utf-8') as f:
            f.write(f"http://{payload['ip']}:{payload['port']}\n")
    except OSError:
        pass
    return payload


def _port_open(ip_addr: Optional[str], port_num: Optional[int]) -> bool:
    try:
        with socket.create_connection((ip_addr or '127.0.0.1', int(port_num or PORT)), timeout=1.2):
            return True
    except OSError:
        return False


def acquire_instance_lock() -> Tuple[bool, Dict[str, Any]]:
    """局域网接力值守锁：返回 (True, payload) 获得值守权，或 (False, holder) 已有其他实例在运行。"""
    with db_session(write=True) as conn:
        cur = read_instance_lock(conn)
        if cur and cur.get('pid') != INSTANCE_PID:
            try:
                age = (dt.datetime.now() - dt.datetime.fromisoformat(cur['ts'])).total_seconds()
            except (KeyError, ValueError):
                age = LOCK_TTL + 1
            if age < LOCK_TTL:
                probe_host = '127.0.0.1' if cur.get('host') == INSTANCE_HOST else (cur.get('ip') or cur.get('host'))
                if _port_open(probe_host, cur.get('port')):
                    return False, cur
        payload = write_instance_lock(conn)
    return True, payload


def refresh_heartbeat() -> Optional[Dict[str, Any]]:
    try:
        with db_session(write=True) as conn:
            return write_instance_lock(conn)
    except Exception as exc:  # noqa: BLE001
        log(f'[心跳] 刷新失败：{exc!r}')
        return None


def verify_and_heal_system_files() -> None:
    """校验系统代码与前端文件 SHA-256 指纹；若遭非授权修改或删除，自动从 _sys_guard.zip 还原并重锁只读。"""
    guard_json = os.path.join(DATA_DIR, '_sys_guard.json')
    guard_zip = os.path.join(DATA_DIR, '_sys_guard.zip')
    if not (os.path.isfile(guard_json) and os.path.isfile(guard_zip)):
        return
    try:
        import subprocess
        import zipfile
        manifest = json.loads(open(guard_json, encoding='utf-8').read())
        bad = []
        for rel, expected_sha in manifest.items():
            fp = os.path.join(BASE, rel.replace('/', os.sep))
            if not os.path.isfile(fp):
                bad.append(rel)
                continue
            h = hashlib.sha256(open(fp, 'rb').read()).hexdigest()
            if h != expected_sha:
                bad.append(rel)
        if bad:
            with zipfile.ZipFile(guard_zip, 'r') as zf:
                for rel in bad:
                    if rel in zf.namelist():
                        fp = os.path.join(BASE, rel.replace('/', os.sep))
                        os.makedirs(os.path.dirname(fp), exist_ok=True)
                        if os.path.exists(fp):
                            subprocess.run(['attrib', '-R', '-H', fp], capture_output=True)
                        with open(fp, 'wb') as out_f:
                            out_f.write(zf.read(rel))
                        subprocess.run(['attrib', '+R', fp], capture_output=True)
                        log(f'[防篡改守护] 检测到非授权改动，已自动还原系统文件：{rel}')
    except Exception:  # noqa: BLE001
        pass


def heartbeat_loop(stop_event: Optional[threading.Event] = None) -> None:
    refresh_heartbeat()
    verify_and_heal_system_files()
    while not (stop_event and stop_event.is_set()):
        if stop_event:
            if stop_event.wait(HEARTBEAT_SEC):
                break
        else:
            time.sleep(HEARTBEAT_SEC)
        refresh_heartbeat()
        verify_and_heal_system_files()


def release_instance_lock() -> None:
    try:
        with db_session(write=True) as conn:
            cur = read_instance_lock(conn)
            if cur and cur.get('pid') == INSTANCE_PID and cur.get('host') == INSTANCE_HOST:
                meta_set(conn, 'instance_lock', '')
                try:
                    os.remove(os.path.join(DATA_DIR, 'current_host.txt'))
                except OSError:
                    pass
    except Exception:  # noqa: BLE001
        pass


_BUILD_INFO_MEM: Tuple[float, Dict[str, Optional[str]]] = (0.0, {})


def build_info() -> Dict[str, Optional[str]]:
    """返回关键后端与前端文件的最后修改时间（缓存 120 秒，避免频繁 SMB stat）。"""
    global _BUILD_INFO_MEM
    now_t = time.monotonic()
    if _BUILD_INFO_MEM[1] and (now_t - _BUILD_INFO_MEM[0] < 120.0):
        return dict(_BUILD_INFO_MEM[1])
    out: Dict[str, Optional[str]] = {}
    rels = (
        'server.py', 'database.py',
        'web/index.html', 'web/styles.css', 'web/api.js', 'web/app.js',
        'web/modules/tasks-calendar.js', 'web/modules/analytics-tools.js', 'web/modules/system-admin.js',
    )
    for rel in rels:
        fp = os.path.join(BASE, rel.replace('/', os.sep))
        try:
            out[rel] = dt.datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M:%S')
        except OSError:
            out[rel] = None
    _BUILD_INFO_MEM = (now_t, dict(out))
    return out


# ---------------------------------------------------------------- 台账同步（自动定位父目录根目录最新 xlsx 台账）
def _resolve_latest_case_ledger() -> str:
    env_p = os.environ.get('CASE_LEDGER_PATH')
    if env_p and os.path.isfile(env_p):
        return env_p
    parent_dir = os.path.dirname(BASE)
    search_dirs = [
        os.path.join(parent_dir, '案件档案'),
        r'./data',
        parent_dir,
    ]
    for d in search_dirs:
        if d and os.path.isdir(d):
            candidates: List[Tuple[float, str]] = []
            try:
                for fn in os.listdir(d):
                    if fn.startswith('~$'):
                        continue
                    if fn.lower().endswith('.xlsx'):
                        fp = os.path.join(d, fn)
                        if os.path.isfile(fp):
                            candidates.append((os.path.getmtime(fp), fp))
            except OSError:
                pass
            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                return candidates[0][1]
    return env_p or r'./data/cases_ledger.example.xlsx'


LEDGER_PATH = _resolve_latest_case_ledger()
_NULLISH = {'', '/', '／', '无', 'None', 'none', '-', '—', '暂未产生案号', '无案号'}
_LEDGER_COLS = {
    '序号': 'legacy_no', '收案日期': 'received_date', '案号': 'case_no', '案件类型': 'case_type',
    '立案案由': 'cause', '归属部门': 'dept', '原告/申请人': 'plaintiff', '被告/被申请人': 'defendant',
    '我方法律地位': 'role', '受理机关': 'authority', '请求': 'claim', '结果': 'result', '阶段': 'stage',
    '请求金额': 'claim_amount', '判裁决金额': 'award_amount', '裁决比': 'award_ratio',
    '办理方': 'handler', '开庭日期': 'hearing_date', '进度': 'status', '结束/结案日期': 'closed_date',
    '代理': 'agent', '保全情况': 'preservation', '备注': 'remark',
}
SYNC_FIELDS = list(_LEDGER_COLS.values()) + ['amount_note', 'hearing_note', 'year', 'court_level', 'region']


def _norm_key(s: Any) -> str:
    return re.sub(r'\s+', '', str(s or '')).upper()


def read_ledger_xlsx(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValueError('台账为空')
    header_at, header = None, None
    for i, r in enumerate(rows[:10]):
        if r and any(str(c).strip() == '序号' for c in r if c is not None):
            header_at, header = i, [str(c).strip() if c is not None else '' for c in r]
            break
    if header is None or header_at is None:
        raise ValueError('未在前 10 行找到表头（需包含「序号」列）')
    idx = {_LEDGER_COLS[h]: j for j, h in enumerate(header) if h in _LEDGER_COLS}
    missing_cols = [c for c in ('legacy_no', 'case_no') if c not in idx]
    if missing_cols:
        raise ValueError('台账缺少必需列：%s' % '、'.join(missing_cols))

    def _txt(v: Any) -> Optional[str]:
        if v is None:
            return None
        s = re.sub(r'[ \t]+', ' ', str(v).replace('\u3000', ' ').strip())
        return None if s in _NULLISH else s

    def _num(v: Any) -> Tuple[Optional[float], Optional[str]]:
        if v is None:
            return None, None
        if isinstance(v, (int, float)):
            return float(v), None
        s = str(v).strip().replace(',', '').replace('，', '')
        if s in _NULLISH:
            return None, None
        m = re.fullmatch(r'(-?\d+(?:\.\d+)?)\s*元?', s)
        return (float(m.group(1)), None) if m else (None, s)

    def _dt(v: Any) -> Optional[str]:
        if v is None:
            return None
        s = str(v).strip()
        if s in _NULLISH:
            return None
        m = re.match(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})', s)
        if m:
            y, mo, d = [int(x) for x in m.groups()]
            if 1990 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31:
                return f'{y:04d}-{mo:02d}-{d:02d}'
        return None

    out = []
    for r in rows[header_at + 1:]:
        if r is None or all(c is None or str(c).strip() == '' for c in r):
            continue

        def g(f: str) -> Any:
            j = idx.get(f)
            return r[j] if j is not None and j < len(r) else None

        rec: Dict[str, Any] = {
            f: _txt(g(f)) for f in (
                'case_no', 'case_type', 'cause', 'dept', 'plaintiff', 'defendant', 'role',
                'authority', 'claim', 'result', 'stage', 'handler', 'status', 'agent', 'preservation', 'remark',
            )
        }
        ln = g('legacy_no')
        try:
            rec['legacy_no'] = int(float(str(ln).strip())) if ln not in (None, '') else None
        except (TypeError, ValueError):
            rec['legacy_no'] = None
        rec['received_date'] = _dt(g('received_date'))
        rec['closed_date'] = _dt(g('closed_date'))
        hd_raw = g('hearing_date')
        rec['hearing_date'] = _dt(hd_raw)
        rec['hearing_note'] = _txt(hd_raw) if rec['hearing_date'] is None else None
        c_amt, c_note = _num(g('claim_amount'))
        a_amt, a_note = _num(g('award_amount'))
        rec['claim_amount'] = c_amt
        rec['award_amount'] = a_amt
        rec['amount_note'] = ' / '.join([x for x in (c_note, a_note) if x]) or None
        ratio = to_float(g('award_ratio'))
        if ratio is None:
            ratio = derive_ratio(c_amt, a_amt)
        rec['award_ratio'] = ratio
        rec['year'] = year_of(rec['case_no'], rec['received_date'])
        rec['court_level'] = court_level_of(rec['authority'])
        rec['region'] = region_of(rec['authority'])
        if not any(rec.get(k) for k in ('case_no', 'case_type', 'cause', 'plaintiff', 'defendant', 'authority', 'received_date')):
            continue
        out.append(rec)

    with open(path, 'rb') as bf:
        sha = hashlib.sha256(bf.read()).hexdigest()
    return out, {'rows': len(out), 'sheet': wb.sheetnames[0], 'sha256': sha}


def _same_val(a: Any, b: Any) -> bool:
    if a in (None, '') and b in (None, ''):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.005
    return str(a if a is not None else '').strip() == str(b if b is not None else '').strip()


def ledger_preview(path: Optional[str] = None) -> Dict[str, Any]:
    target = path or _resolve_latest_case_ledger()
    if not os.path.isfile(target):
        raise ValueError(f'未找到台账文件：{target}')
    recs, meta = read_ledger_xlsx(target)
    with db_session() as conn:
        cases = [dict(r) for r in conn.execute('SELECT * FROM cases')]

    levels = [
        lambda c: (c['legacy_no'], _norm_key(c['stage']), _norm_key(c['case_no']), _norm_key(c['plaintiff']), _norm_key(c['defendant'])),
        lambda c: (c['legacy_no'], _norm_key(c['case_no']), _norm_key(c['plaintiff']), _norm_key(c['defendant'])),
        lambda c: (c['legacy_no'], _norm_key(c['stage']), _norm_key(c['case_no'])),
        lambda c: (c['legacy_no'], _norm_key(c['stage']), _norm_key(c['plaintiff']), _norm_key(c['defendant'])),
        lambda c: (_norm_key(c['case_no']), _norm_key(c['plaintiff']), _norm_key(c['defendant'])),
        lambda c: ('S', _norm_key(c['stage']), _norm_key(c['plaintiff']), _norm_key(c['defendant'])),
        lambda c: (c['legacy_no'],),
        lambda c: (_norm_key(c['case_no']),),
    ]
    indexed = []
    for lv in levels:
        d: Dict[Any, List[Dict[str, Any]]] = {}
        for c in cases:
            key = lv(c)
            if any(x in (None, '') for x in key):
                continue
            d.setdefault(key, []).append(c)
        indexed.append((lv, d))

    used = set()
    updates, inserts, unchanged = [], [], 0
    for rec in recs:
        cand = None
        for lv, d in indexed:
            key = lv(rec)
            if any(x in (None, '') for x in key):
                continue
            lst = [c for c in d.get(key, []) if c['id'] not in used]
            if len(lst) == 1:
                cand = lst[0]
                break
        if cand is None:
            inserts.append(rec)
            continue
        used.add(cand['id'])
        diff = {}
        for f in SYNC_FIELDS:
            if f not in rec or rec.get(f) in (None, ''):
                continue
            if not _same_val(cand.get(f), rec.get(f)):
                diff[f] = {'from': cand.get(f), 'to': rec.get(f)}
        if diff:
            updates.append({
                'id': cand['id'], 'legacy_no': cand['legacy_no'],
                'case_no': cand.get('case_no') or rec.get('case_no'),
                'case_type': cand.get('case_type') or rec.get('case_type'),
                'plaintiff': cand.get('plaintiff') or rec.get('plaintiff'),
                'defendant': cand.get('defendant') or rec.get('defendant'),
                'diff': diff,
            })
        else:
            unchanged += 1

    untouched = [c for c in cases if c['id'] not in used]
    return {
        'ledger': target, 'meta': meta,
        'total_ledger': len(recs), 'total_db': len(cases),
        'new': len(inserts), 'changed': len(updates), 'unchanged': unchanged,
        'missing': len(untouched), 'updates': updates,
        'inserts': [{k: v for k, v in r.items() if k in SYNC_FIELDS} for r in inserts],
        'missing_rows': [
            {'id': c['id'], 'legacy_no': c['legacy_no'], 'case_no': c['case_no'],
             'case_type': c['case_type'], 'status': c['status']}
            for c in untouched[:50]
        ],
    }


def ledger_apply(actor: Dict[str, Any], ip: Optional[str] = None, path: Optional[str] = None) -> Tuple[Dict[str, Any], Optional[str]]:
    pv = ledger_preview(path)
    if not pv['new'] and not pv['changed']:
        return pv, None
    safety = snapshot('pre-import')
    with db_session(write=True) as conn:
        now = now_iso()
        for it in pv['updates']:
            sets = ', '.join(f'{f}=?' for f in it['diff'])
            conn.execute(
                f'UPDATE cases SET {sets}, version=version+1, updated_at=?, updated_by=? WHERE id=?',
                [it['diff'][f]['to'] for f in it['diff']] + [now, actor['display_name'], it['id']],
            )
            audit_append(
                conn, actor, 'sync_update', 'case', it['id'], it['id'],
                f"按台账更新：{it['case_no'] or ('序号 ' + str(it['legacy_no']))}",
                it['diff'], ip,
            )
        for rec in pv['inserts']:
            cid = conn.execute('SELECT COALESCE(MAX(id),0)+1 n FROM cases').fetchone()['n']
            row = dict(rec)
            row['court_level'] = row.get('court_level') or court_level_of(row.get('authority'))
            row['region'] = row.get('region') or region_of(row.get('authority'))
            row['exclude_amount_stats'] = int(row.get('exclude_amount_stats') or 0)
            row.setdefault('source', '案件台账.xlsx')
            vals = [row.get(c) for c in CASE_COLS]
            conn.execute(
                f'INSERT INTO cases (id,{",".join(CASE_COLS)},version,created_at,updated_at,created_by,updated_by) '
                f'VALUES (?{",?" * len(CASE_COLS)},1,?,?,?,?)',
                [cid] + vals + [now, now, actor['display_name'], actor['display_name']],
            )
            audit_append(
                conn, actor, 'sync_create', 'case', cid, cid,
                f"按台账新增：{rec.get('case_no') or ('序号 ' + str(rec.get('legacy_no')))}",
                None, ip,
            )
        audit_append(
            conn, actor, 'sync', 'ledger', pv['meta']['sha256'][:16], None,
            f"台账同步：新增 {pv['new']} 条、更新 {pv['changed']} 条、未变 {pv['unchanged']} 条；快照 {safety}",
            {'new': pv['new'], 'changed': pv['changed'], 'unchanged': pv['unchanged'],
             'missing': pv['missing'], 'sha256': pv['meta']['sha256']},
            ip,
        )
    return pv, safety
