#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法务知识产权管理系统 —— 数据库与核心存储模块 (database.py)
基础设施整体沿用「法务案件管理系统 V2」：
  * SQLite 连接管理与全局写锁
  * 账号 / 会话 / PBKDF2 口令
  * 防篡改审计日志触发器与 SHA-256 哈希链
  * 结构迁移机制（MIGRATIONS）、seed.json 初始化导入
  * 在线一致性备份、恢复与定时调度、单实例值守心跳锁
业务层：统一资产表（assets + ext JSON）、法律程序、许可、权属变动、使用证据、海关备案、费用、
权利主体、代理机构、待办、纪要，以及到期期限引擎（续展 / 宽展 / 撤三风险 / 年费 / 届满等）。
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
DB_PATH = os.path.join(DATA_DIR, 'ip.db')
WEB_DIR = os.path.join(BASE, 'web_ui') if os.path.isdir(os.path.join(BASE, 'web_ui')) else os.path.join(BASE, 'web')
UPLOAD_DIR = os.environ.get('CASE_UPLOAD_DIR') or os.path.join(DATA_DIR, 'uploads')
PORT = int(os.environ.get('CASE_PORT', '8002'))
HOST = os.environ.get('CASE_HOST', '0.0.0.0')
SESSION_HOURS = int(os.environ.get('CASE_SESSION_HOURS', '2160'))
UPLOAD_MAX_BYTES = int(os.environ.get('CASE_UPLOAD_MAX_MB', '20')) * 1024 * 1024
COOKIE_NAME = 'ipsid'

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
APP_NAME = '法务知识产权管理系统'
APP_VERSION = os.environ.get('CASE_VERSION', '1.0.0')
APP_STARTED_AT = dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

ROLE_LABEL = {'admin': '管理员', 'editor': '法务', 'viewer': '只读'}

# ---------------------------------------------------------------- 资产字段契约
ASSET_TYPES: Dict[str, str] = {
    'trademark': '商标', 'patent': '专利', 'copyright': '作品著作权', 'software': '软件著作权', 'domain': '域名',
}
ASSET_COMMON: List[str] = [
    'type', 'name', 'reg_no', 'owner', 'applicant', 'region', 'status', 'acquire', 'agency', 'handling',
    'apply_date', 'grant_date', 'expire_date', 'remark', 'image_url',
]
TYPE_EXT: Dict[str, List[str]] = {
    'trademark': ['tm_class', 'tm_class_label', 'goods', 'confirm_date', 'prelim_date', 'reg_date',
                  'three_year_date', 'renew_flag', 'renew_deadline', 'certificate', 'latest', 'fee'],
    'patent': ['patent_type', 'accept_date', 'result', 'register_date', 'annual_fee_due', 'annual_fee_md'],
    'copyright': ['work_category', 'right_type', 'create_date', 'publish_date'],
    'software': ['short_name', 'version_no', 'dev_date', 'publish_date'],
    'domain': ['site_name', 'url', 'icp_no', 'icp_date', 'icp_domain', 'psb_no', 'psb_org', 'psb_date',
               'site_type', 'registrar'],
}
ALL_EXT = sorted({f for v in TYPE_EXT.values() for f in v} | {'legacy_no'})

FIELD_LABEL: Dict[str, str] = {
    'id': 'ID', 'type': '资产类型', 'name': '名称', 'reg_no': '注册号/登记号', 'owner': '权利人', 'applicant': '申请人',
    'region': '注册地区', 'status': '状态', 'acquire': '取得方式', 'agency': '代理机构', 'handling': '办理方式',
    'apply_date': '申请日', 'grant_date': '注册/授权/登记日', 'expire_date': '有效期截止日', 'remark': '备注',
    'image_url': '图样', 'tm_class': '国际分类', 'tm_class_label': '类别名称', 'goods': '商品/服务',
    'confirm_date': '业务邮件确认申请日', 'prelim_date': '初审公告日', 'reg_date': '注册公告日',
    'three_year_date': '注册满三年日', 'renew_flag': '是否续展', 'renew_deadline': '续展截止日（含宽展）',
    'certificate': '证书原件', 'latest': '最新动态', 'fee': '费用', 'patent_type': '专利类型', 'accept_date': '受理日',
    'result': '结果', 'register_date': '登记完成日', 'annual_fee_due': '年费缴纳时间', 'annual_fee_md': '年费月日',
    'work_category': '作品类别', 'right_type': '权利类型', 'create_date': '创作完成日', 'publish_date': '首次发表/发布日',
    'short_name': '软件简称', 'version_no': '版本号', 'dev_date': '开发完成日', 'site_name': '网站名称', 'url': '网址',
    'icp_no': 'ICP 备案号', 'icp_date': 'ICP 审核通过日', 'icp_domain': '备案域名', 'psb_no': '公安备案号',
    'psb_org': '备案公安机关', 'psb_date': '公安备案日', 'site_type': '网站类型', 'registrar': '注册商',
    'days_to_expire': '距到期天数', 'nonuse_risk': '撤三风险', 'license_count': '许可数', 'procedure_count': '程序数',
    'evidence_count': '证据数', 'kind': '类型', 'direction': '方向', 'asset_id': '关联资产ID', 'asset_name': '资产名称',
    'target_name': '对方商标名称', 'target_reg_no': '对方注册号', 'target_class': '对方类别', 'counterparty': '相对方',
    'filed_date': '提交日', 'deadline': '期限', 'deadline_note': '期限说明', 'result_date': '结果日',
    'case_ref': '文号/案号', 'asset_type': '资产类型', 'licensor': '许可方', 'licensee': '被许可方',
    'license_type': '许可类型', 'start_date': '起始日', 'end_date': '截止日', 'territory': '许可地域', 'scope': '许可范围/用途',
    'contract_no': '合同编号', 'recorded': '备案状态', 'record_no': '备案号', 'handled_date': '办理日期', 'state': '状态',
    'from_party': '转出方', 'to_party': '转入方', 'approve_date': '核准日', 'record_no_c': '海关备案号',
    'procedure_id': '关联程序ID', 'category': '费用类别', 'amount': '金额', 'pay_date': '支付日', 'payer': '付款主体',
    'invoice_no': '发票号', 'contact': '联系人', 'phone': '电话', 'title': '标题', 'priority': '优先级',
    'due_date': '到期日', 'note': '说明', 'updated_by': '最后更新人', 'updated_at': '最后更新时间', 'legacy_no': '台账序号',
}

DATE_SUFFIXES = ('_date', 'deadline')
DATE_EXTRA = {'deadline', 'renew_deadline', 'period_start', 'period_end', 'due_date'}
NUMBER_FIELDS = {'fee', 'amount'}
INT_FIELDS = {'tm_class', 'target_class', 'asset_id', 'procedure_id', 'legacy_no'}

ENUMS: Dict[str, List[str]] = {
    'procedure_kind': ['撤三', '无效宣告', '异议', '驳回复审', '不予注册复审', '行政诉讼', '民事诉讼', '平台投诉',
                       '律师函', '行政查处', '海关扣货', '其他'],
    'direction': ['我方发起', '对方发起', '官方程序'],
    'procedure_status': ['进行中', '已结案'],
    'procedure_result': ['成功', '驳回', '部分支持', '和解', '撤回', '待定'],
    'license_type': ['独占', '排他', '普通', '分许可'],
    'recorded': ['未备案', '备案中', '已备案', '无需备案'],
    'transfer_kind': ['转让', '受让', '变更', '质押', '解押'],
    'ev_type': ['销售合同', '发票', '广告宣传', '门店照片', '电商页面', '其他'],
    'fee_category': ['官费', '代理费', '续展费', '年费', '维权费', '其他'],
    'task_status': ['待办', '已完成'],
    'priority': ['高', '中', '低'],
}

# 词典：domain → 中文标签（候选项 = 默认 + 人工维护 + 现有数据）
DICT_DOMAINS: Dict[str, str] = {
    'asset_type': '权利类型', 'asset_status': '法律状态', 'region': '法域/地区', 'acquire': '取得方式', 'handling': '办理方式',
    'agency': '代理机构', 'owner': '权利人', 'procedure_kind': '程序类型', 'procedure_result': '审理结果',
    'license_type': '许可方式', 'recorded': '许可备案状态', 'transfer_kind': '权属变更类型',
    'transfer_status': '办理进度', 'ev_type': '证据形式', 'fee_category': '费用类别',
    'customs_status': '海关备案状态', 'priority': '优先级', 'task_kind': '待办类别',
}
DICT_DEFAULTS: Dict[str, List[str]] = {
    'asset_type': ['商标', '专利', '作品著作权', '软件著作权', '域名'],
    'asset_status': ['已注册', '注册申请中', '初审公告', '驳回复审中', '驳回不复审', '已登记', '已受让', '已失效', '已转让'],
    'region': ['中国大陆', '中国香港', '中国澳门', '中国台湾'],
    'acquire': ['原始取得', '转让取得', '继受取得'],
    'handling': ['机构代办', '法务自办', '业务自办'],
    'procedure_kind': ENUMS['procedure_kind'],
    'procedure_result': ENUMS['procedure_result'],
    'license_type': ENUMS['license_type'],
    'recorded': ENUMS['recorded'],
    'transfer_kind': ENUMS['transfer_kind'],
    'transfer_status': ['办理中', '已完成', '已驳回'],
    'ev_type': ENUMS['ev_type'],
    'fee_category': ENUMS['fee_category'],
    'customs_status': ['有效', '即将到期', '已失效', '续展中'],
    'priority': ENUMS['priority'],
    'task_kind': ['续展', '年费', '撤三答辩', '证据收集', '许可备案', '维权', '其他'],
}
# 词典项从哪里取现有数据：(SQL 片段)
DICT_SOURCES: Dict[str, List[str]] = {
    'asset_status': ["SELECT DISTINCT status FROM assets"],
    'region': ["SELECT DISTINCT region FROM assets"],
    'acquire': ["SELECT DISTINCT acquire FROM assets"],
    'handling': ["SELECT DISTINCT handling FROM assets"],
    'agency': ["SELECT name FROM agencies", "SELECT DISTINCT agency FROM assets"],
    'owner': ["SELECT name FROM entities", "SELECT DISTINCT owner FROM assets"],
    'procedure_kind': ["SELECT DISTINCT kind FROM procedures"],
    'transfer_status': ["SELECT DISTINCT status FROM transfers"],
    'customs_status': ["SELECT DISTINCT status FROM customs"],
    'task_kind': ["SELECT DISTINCT kind FROM tasks"],
}


def get_effective_asset_types(conn: Optional[sqlite3.Connection] = None) -> Dict[str, str]:
    """动态归并内置权利类型与字段词典/存量台账中扩展的第 6+ 类权利客体（如商业秘密、植物新品种等）。"""
    merged: Dict[str, str] = dict(ASSET_TYPES)
    builtin_labels = set(ASSET_TYPES.values())
    if conn is None:
        return merged
    try:
        for r in conn.execute("SELECT value FROM dict_values WHERE domain='asset_type' ORDER BY id"):
            val = (r[0] or '').strip()
            if val and val not in merged and val not in builtin_labels:
                merged[val] = val
        for r in conn.execute("SELECT DISTINCT type FROM assets WHERE type IS NOT NULL AND TRIM(type) != ''"):
            tp = (r[0] or '').strip()
            if tp and tp not in merged:
                merged[tp] = ASSET_TYPES.get(tp, tp)
    except sqlite3.Error:
        pass
    return merged

DEFAULT_SETTINGS: Dict[str, Any] = {
    'renew_window_months': 12, 'grace_months': 6, 'nonuse_years': 3,
    'design_term_new': 15, 'design_term_old': 10, 'design_cutoff': '2021-06-01',
    'invention_term': 20, 'utility_term': 10,
    'alert_days': [30, 90, 180],
}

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


# ---------------------------------------------------------------- 建表 Schema
_STD = """
    version    INTEGER NOT NULL DEFAULT 1,
    created_at TEXT, updated_at TEXT, created_by TEXT, updated_by TEXT
"""

SCHEMA = f"""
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

CREATE TABLE IF NOT EXISTS assets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    name        TEXT,
    reg_no      TEXT,
    owner       TEXT,
    applicant   TEXT,
    region      TEXT,
    status      TEXT,
    acquire     TEXT,
    agency      TEXT,
    handling    TEXT,
    apply_date  TEXT,
    grant_date  TEXT,
    expire_date TEXT,
    remark      TEXT,
    image_url   TEXT,
    image_file  TEXT,
    ext         TEXT NOT NULL DEFAULT '{{}}',
    {_STD}
);

CREATE TABLE IF NOT EXISTS procedures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT, direction TEXT, asset_id INTEGER, target_name TEXT, target_reg_no TEXT, target_class INTEGER,
    counterparty TEXT, applicant TEXT, agency TEXT, filed_date TEXT, deadline TEXT, deadline_note TEXT,
    status TEXT, result TEXT, result_date TEXT, case_ref TEXT, fee REAL, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER, asset_type TEXT, asset_name TEXT, reg_no TEXT, tm_class INTEGER, licensor TEXT,
    licensee TEXT, license_type TEXT, start_date TEXT, end_date TEXT, territory TEXT, scope TEXT, fee REAL,
    contract_no TEXT, recorded TEXT, record_no TEXT, agency TEXT, handled_date TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER, kind TEXT, from_party TEXT, to_party TEXT, apply_date TEXT, approve_date TEXT,
    status TEXT, agency TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS evidences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL, ev_type TEXT, period_start TEXT, period_end TEXT, description TEXT,
    file_name TEXT, file_url TEXT, file_path TEXT, file_size INTEGER,
    created_by TEXT, created_at TEXT
);

CREATE TABLE IF NOT EXISTS customs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER, record_no TEXT, start_date TEXT, end_date TEXT, status TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS fees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER, procedure_id INTEGER, category TEXT, amount REAL, pay_date TEXT, payer TEXT,
    agency TEXT, invoice_no TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, short_name TEXT, region TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS agencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, contact TEXT, phone TEXT, remark TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id   INTEGER,
    title      TEXT NOT NULL,
    kind       TEXT,
    priority   TEXT DEFAULT '中',
    due_date   TEXT,
    owner      TEXT,
    status     TEXT NOT NULL DEFAULT '待办',
    note       TEXT,
    done_at    TEXT,
    done_by    TEXT,
    {_STD}
);

CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id   INTEGER NOT NULL,
    ts         TEXT NOT NULL,
    author     TEXT,
    kind       TEXT,
    content    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(type);
CREATE INDEX IF NOT EXISTS idx_assets_owner ON assets(owner);
CREATE INDEX IF NOT EXISTS idx_assets_regno ON assets(reg_no);
CREATE INDEX IF NOT EXISTS idx_proc_asset ON procedures(asset_id);
CREATE INDEX IF NOT EXISTS idx_lic_asset ON licenses(asset_id);
CREATE INDEX IF NOT EXISTS idx_tr_asset ON transfers(asset_id);
CREATE INDEX IF NOT EXISTS idx_ev_asset ON evidences(asset_id);
CREATE INDEX IF NOT EXISTS idx_cus_asset ON customs(asset_id);
CREATE INDEX IF NOT EXISTS idx_fee_asset ON fees(asset_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_asset ON tasks(asset_id);
CREATE INDEX IF NOT EXISTS idx_notes_asset ON notes(asset_id);
CREATE INDEX IF NOT EXISTS idx_audit_case ON audit_log(case_id);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
"""

# ---------------------------------------------------------------- 通用资源定义（procedures / licenses / ...）
RESOURCES: Dict[str, Dict[str, Any]] = {
    'procedures': {
        'label': '法律程序',
        'fields': ['kind', 'direction', 'asset_id', 'target_name', 'target_reg_no', 'target_class', 'counterparty',
                   'applicant', 'agency', 'filed_date', 'deadline', 'deadline_note', 'status', 'result',
                   'result_date', 'case_ref', 'fee', 'remark'],
        'required': {'kind': '程序类型'},
        'defaults': {'status': '进行中'},
        'enums': {'kind': 'procedure_kind', 'direction': 'direction', 'status': 'procedure_status',
                  'result': 'procedure_result'},
        'search': ['target_name', 'target_reg_no', 'counterparty', 'applicant', 'agency', 'case_ref', 'remark'],
        'order': '(deadline IS NULL) ASC, deadline ASC, id DESC',
        'title': lambda r: f"{r.get('kind') or '程序'}：{r.get('target_name') or r.get('counterparty') or ''}",
    },
    'licenses': {
        'label': '许可',
        'fields': ['asset_id', 'asset_type', 'asset_name', 'reg_no', 'tm_class', 'licensor', 'licensee',
                   'license_type', 'start_date', 'end_date', 'territory', 'scope', 'fee', 'contract_no',
                   'recorded', 'record_no', 'agency', 'handled_date', 'remark'],
        'required': {'licensee': '被许可方'},
        'defaults': {'recorded': '未备案'},
        'enums': {'license_type': 'license_type', 'recorded': 'recorded'},
        'search': ['asset_name', 'reg_no', 'licensor', 'licensee', 'contract_no', 'record_no', 'scope', 'remark'],
        'order': '(end_date IS NULL) ASC, end_date ASC, id DESC',
        'title': lambda r: f"许可：{r.get('asset_name') or ''} → {r.get('licensee') or ''}",
    },
    'transfers': {
        'label': '权属变动',
        'fields': ['asset_id', 'kind', 'from_party', 'to_party', 'apply_date', 'approve_date', 'status', 'agency',
                   'remark'],
        'required': {'asset_id': '关联资产', 'kind': '变动类型'},
        'defaults': {'status': '办理中'},
        'enums': {'kind': 'transfer_kind'},
        'search': ['from_party', 'to_party', 'agency', 'remark'],
        'order': 'COALESCE(approve_date, apply_date) DESC, id DESC',
        'title': lambda r: f"{r.get('kind') or '变动'}：{r.get('from_party') or ''} → {r.get('to_party') or ''}",
    },
    'customs': {
        'label': '海关备案',
        'fields': ['asset_id', 'record_no', 'start_date', 'end_date', 'status', 'remark'],
        'required': {'asset_id': '关联资产'},
        'defaults': {'status': '有效'},
        'enums': {},
        'search': ['record_no', 'remark'],
        'order': '(end_date IS NULL) ASC, end_date ASC, id DESC',
        'title': lambda r: f"海关备案 {r.get('record_no') or ''}",
    },
    'fees': {
        'label': '费用',
        'fields': ['asset_id', 'procedure_id', 'category', 'amount', 'pay_date', 'payer', 'agency', 'invoice_no',
                   'remark'],
        'required': {'amount': '金额'},
        'defaults': {},
        'enums': {'category': 'fee_category'},
        'search': ['payer', 'agency', 'invoice_no', 'remark', 'category'],
        'order': 'pay_date DESC, id DESC',
        'title': lambda r: f"{r.get('category') or '费用'} {r.get('amount') or ''}",
    },
    'entities': {
        'label': '权利主体',
        'fields': ['name', 'short_name', 'region', 'remark'],
        'required': {'name': '主体名称'},
        'unique': 'name',
        'defaults': {},
        'enums': {},
        'search': ['name', 'short_name', 'region', 'remark'],
        'order': 'id ASC',
        'title': lambda r: f"权利主体 {r.get('name') or ''}",
    },
    'agencies': {
        'label': '代理机构',
        'fields': ['name', 'contact', 'phone', 'remark'],
        'required': {'name': '机构名称'},
        'unique': 'name',
        'defaults': {},
        'enums': {},
        'search': ['name', 'contact', 'phone', 'remark'],
        'order': 'id ASC',
        'title': lambda r: f"代理机构 {r.get('name') or ''}",
    },
    'tasks': {
        'label': '待办',
        'fields': ['asset_id', 'title', 'kind', 'priority', 'due_date', 'owner', 'status', 'note'],
        'required': {'title': '待办标题'},
        'defaults': {'status': '待办', 'priority': '中'},
        'enums': {'status': 'task_status', 'priority': 'priority'},
        'search': ['title', 'note', 'owner', 'kind'],
        'order': "(status = '已完成') ASC, (due_date IS NULL OR due_date = '') ASC, due_date ASC, id DESC",
        'title': lambda r: f"待办：{r.get('title') or ''}",
    },
}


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
    return USERNAME_BAD.sub('', (s or '').replace(' ', '')).strip()


def valid_username(s: str) -> bool:
    return 2 <= len(s) <= 32 and bool(re.fullmatch(r'[\u4e00-\u9fa5A-Za-z0-9_.-]+', s))


def gen_username(conn: sqlite3.Connection, base: str) -> str:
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
    """追加一条 SHA-256 哈希链审计记录（case_id 列在本系统中存放关联资产 ID）。"""
    with WRITE_LOCK:
        row = conn.execute('SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1').fetchone()
        prev = row['hash'] if row else '0' * 64
        ts = now_iso()
        diff_txt = json.dumps(diff, ensure_ascii=False, sort_keys=True, default=str) if diff is not None else ''
        actor_id = actor.get('id') if actor else None
        actor_name = (actor.get('display_name') if actor else None) or '系统'
        payload = '|'.join([
            prev, ts, str(actor_id) if actor_id is not None else '', actor_name, action, entity,
            str(entity_id if entity_id is not None else ''), str(case_id if case_id is not None else ''),
            summary or '', diff_txt,
        ])
        h = hashlib.sha256(payload.encode('utf-8')).hexdigest()
        conn.execute(
            'INSERT INTO audit_log (ts,actor_id,actor_name,actor_ip,action,entity,entity_id,'
            'case_id,summary,diff,prev_hash,hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
            (ts, actor_id, actor_name, ip, action, entity,
             str(entity_id) if entity_id is not None else None, case_id, summary, diff_txt or None, prev, h),
        )
        return h


def _chain_payload(prev: str, r: Any) -> str:
    return '|'.join([
        prev, r['ts'], str(r['actor_id']) if r['actor_id'] is not None else '', r['actor_name'] or '',
        r['action'], r['entity'], str(r['entity_id'] or ''), str(r['case_id'] or ''), r['summary'] or '',
        r['diff'] or '',
    ])


def verify_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = conn.execute(
        'SELECT id,ts,actor_id,actor_name,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
        'FROM audit_log ORDER BY id ASC'
    ).fetchall()
    prev = '0' * 64
    for r in rows:
        expect = hashlib.sha256(_chain_payload(prev, r).encode('utf-8')).hexdigest()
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


# ---------------------------------------------------------------- 字段清洗
def is_date_field(f: str) -> bool:
    return f in DATE_EXTRA or f.endswith('_date')


def norm_date(v: Any) -> Optional[str]:
    """宽松解析为 ISO 日期；空值返回 None；无法解析抛 ValueError。"""
    if v is None:
        return None
    s = str(v).strip()
    if s in ('', '/', '-', '—'):
        return None
    m = re.match(r'^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})', s)
    if not m:
        raise ValueError(s)
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()


def clean_value(field: str, v: Any, errors: List[str]) -> Any:
    if isinstance(v, str):
        v = v.strip()
        if v == '':
            return None
    if v is None:
        return None
    label = FIELD_LABEL.get(field, field)
    if is_date_field(field):
        try:
            return norm_date(v)
        except ValueError:
            errors.append(f'{label} 日期格式不正确（应为 YYYY-MM-DD）')
            return None
    if field in NUMBER_FIELDS:
        try:
            return float(str(v).replace(',', '').replace('，', '').replace('元', ''))
        except ValueError:
            errors.append(f'{label} 须为数字')
            return None
    if field in INT_FIELDS:
        try:
            return int(float(str(v).strip()))
        except ValueError:
            errors.append(f'{label} 须为整数')
            return None
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return '是' if v else '否'
    return str(v)[:8000] if not isinstance(v, (int, float)) else v


# ---------------------------------------------------------------- 资产行打包 / 展开
def asset_from_row(r: Any) -> Dict[str, Any]:
    d = dict(r)
    try:
        ext = json.loads(d.pop('ext') or '{}')
    except (TypeError, json.JSONDecodeError):
        ext = {}
    d.pop('image_file', None)
    for k, v in ext.items():
        if k not in d:
            d[k] = v
    for f in TYPE_EXT.get(d.get('type') or '', []):
        d.setdefault(f, None)
    return d


def split_asset(data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    common = {k: data.get(k) for k in ASSET_COMMON if k in data}
    ext = {k: v for k, v in data.items() if k in ALL_EXT}
    return common, ext


# ---------------------------------------------------------------- 期限推导工具
def to_date(s: Any) -> Optional[dt.date]:
    if not s:
        return None
    if isinstance(s, dt.date):
        return s
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    import calendar
    last = calendar.monthrange(y, m)[1]
    return dt.date(y, m, min(d.day, last))


def load_settings(conn: sqlite3.Connection) -> Dict[str, Any]:
    out = dict(DEFAULT_SETTINGS)
    raw = meta_get(conn, 'settings')
    if raw:
        try:
            out.update(json.loads(raw))
        except (TypeError, json.JSONDecodeError):
            pass
    return out


def level_of(days_left: int) -> str:
    if days_left < 0:
        return 'overdue'
    if days_left <= 30:
        return 'urgent'
    if days_left <= 90:
        return 'soon'
    return 'later'


def patent_term_years(a: Dict[str, Any], st: Dict[str, Any]) -> Optional[int]:
    pt = a.get('patent_type') or ''
    if '外观' in pt:
        cutoff = to_date(st.get('design_cutoff')) or dt.date(2021, 6, 1)
        ad = to_date(a.get('apply_date'))
        if not ad:
            return None
        return int(st.get('design_term_new', 15)) if ad >= cutoff else int(st.get('design_term_old', 10))
    if '实用' in pt:
        return int(st.get('utility_term', 10))
    if '发明' in pt:
        return int(st.get('invention_term', 20))
    return None


def tm_registered(a: Dict[str, Any]) -> bool:
    return (a.get('status') or '') == '已注册'


def enrich_asset(a: Dict[str, Any], st: Dict[str, Any], today: dt.date,
                 ev_periods: Optional[List[Tuple[Optional[str], Optional[str]]]] = None,
                 counts: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """补充推导字段（台账值优先）与只读派生字段。"""
    t = a.get('type')
    eff_expire: Optional[dt.date] = None
    a['derived'] = []
    if t == 'trademark':
        reg = to_date(a.get('reg_date') or a.get('grant_date'))
        if reg and not a.get('three_year_date'):
            a['three_year_date'] = add_months(reg, 12 * int(st.get('nonuse_years', 3))).isoformat()
            a['derived'].append('three_year_date')
        if reg and not a.get('expire_date') and tm_registered(a):
            a['expire_date'] = (add_months(reg, 120) - dt.timedelta(days=1)).isoformat()
            a['derived'].append('expire_date')
        exp = to_date(a.get('expire_date'))
        if exp and not a.get('renew_deadline'):
            a['renew_deadline'] = add_months(exp, int(st.get('grace_months', 6))).isoformat()
            a['derived'].append('renew_deadline')
        a['renew_open_date'] = (
            add_months(exp, -int(st.get('renew_window_months', 12))).isoformat() if exp else None
        )
        eff_expire = exp
    elif t == 'patent':
        term = patent_term_years(a, st)
        ad = to_date(a.get('apply_date'))
        pexp = (add_months(ad, 12 * term) - dt.timedelta(days=1)) if (term and ad) else None
        a['patent_expire'] = pexp.isoformat() if pexp else None
        if pexp and not a.get('expire_date'):
            a['expire_date'] = pexp.isoformat()
            a['derived'].append('expire_date')
        eff_expire = to_date(a.get('expire_date'))
        a['annual_fee_next'] = None
        md = a.get('annual_fee_md')
        if md and re.fullmatch(r'\d{2}-\d{2}', str(md)):
            mo, dd = int(md[:2]), int(md[3:])
            nxt = None
            for y in (today.year, today.year + 1):
                try:
                    cand = dt.date(y, mo, dd)
                except ValueError:
                    cand = dt.date(y, mo, 28)
                if cand >= today:
                    nxt = cand
                    break
            if nxt and (not eff_expire or nxt <= eff_expire):
                a['annual_fee_next'] = nxt.isoformat()
    else:
        eff_expire = to_date(a.get('expire_date'))

    a['days_to_expire'] = (eff_expire - today).days if eff_expire else None

    risk = False
    if t == 'trademark' and tm_registered(a):
        ty = to_date(a.get('three_year_date'))
        if ty and today >= ty:
            win_start = add_months(today, -12 * int(st.get('nonuse_years', 3)))
            covered = False
            for ps, pe in (ev_periods or []):
                s = to_date(ps)
                e = to_date(pe) or s
                if (e and e >= win_start) and (not s or s <= today):
                    covered = True
                    break
            risk = not covered
    a['nonuse_risk'] = risk
    c = counts or {}
    a['license_count'] = c.get('license', 0)
    a['procedure_count'] = c.get('procedure', 0)
    a['evidence_count'] = c.get('evidence', 0)
    return a


def load_all_assets(conn: sqlite3.Connection, today: Optional[dt.date] = None,
                    where: str = '', args: Tuple = ()) -> List[Dict[str, Any]]:
    today = today or dt.date.today()
    st = load_settings(conn)
    ev: Dict[int, List[Tuple[Optional[str], Optional[str]]]] = {}
    for r in conn.execute('SELECT asset_id, period_start, period_end, created_at FROM evidences'):
        ev.setdefault(r['asset_id'], []).append((r['period_start'] or (r['created_at'] or '')[:10] or None,
                                                 r['period_end']))
    cnt: Dict[int, Dict[str, int]] = {}
    for key, tbl in (('license', 'licenses'), ('procedure', 'procedures'), ('evidence', 'evidences')):
        for r in conn.execute(f'SELECT asset_id, COUNT(*) n FROM {tbl} WHERE asset_id IS NOT NULL GROUP BY asset_id'):
            cnt.setdefault(r['asset_id'], {})[key] = r['n']
    out = []
    for r in conn.execute('SELECT * FROM assets' + where + ' ORDER BY id', args):
        a = asset_from_row(r)
        out.append(enrich_asset(a, st, today, ev.get(a['id']), cnt.get(a['id'])))
    return out


def tm_label(a: Dict[str, Any]) -> str:
    bits = []
    if a.get('tm_class'):
        bits.append(f"第{a['tm_class']}类")
    if a.get('reg_no'):
        bits.append(str(a['reg_no']))
    return f"{a.get('name') or ''}（{' '.join(bits)}）" if bits else (a.get('name') or '')


def compute_deadlines(conn: sqlite3.Connection, days: int = 180, kinds: Optional[List[str]] = None,
                      today: Optional[dt.date] = None, overdue_days: int = 365,
                      asset_id: Optional[int] = None) -> List[Dict[str, Any]]:
    today = today or dt.date.today()
    st = load_settings(conn)
    win = int(st.get('renew_window_months', 12))
    rows: List[Dict[str, Any]] = []

    def push(kind: str, date: Optional[dt.date], title: str, asset: Optional[Dict[str, Any]],
             ref_type: str, ref_id: Any, note: str = '', include_past: bool = True) -> None:
        if not date:
            return
        dl = (date - today).days
        if dl > days or dl < -overdue_days or (dl < 0 and not include_past):
            return
        rows.append({
            'kind': kind, 'date': date.isoformat(), 'days_left': dl, 'level': level_of(dl), 'title': title,
            'asset_id': asset['id'] if asset else None, 'asset_type': asset.get('type') if asset else None,
            'asset_name': asset.get('name') if asset else None,
            'ref_type': ref_type, 'ref_id': ref_id, 'note': note,
        })

    assets = load_all_assets(conn, today, ' WHERE id=?' if asset_id else '', (asset_id,) if asset_id else ())
    amap = {a['id']: a for a in assets}
    for a in assets:
        t = a['type']
        if t == 'trademark' and tm_registered(a):
            exp = to_date(a.get('expire_date'))
            rd = to_date(a.get('renew_deadline'))
            rf_hint = f'；业务续展意向：{a["renew_flag"]}' if a.get('renew_flag') else ''
            if exp:
                open_at = add_months(exp, -win)
                if today <= exp:
                    if today >= open_at or (exp - today).days <= days:
                        note = '续展窗口已开启' if today >= open_at else f'{open_at.isoformat()} 起进入续展窗口'
                        push('renewal', exp, f'商标续展：{tm_label(a)}', a, 'asset', a['id'],
                             f'有效期届满 {exp.isoformat()}；{note}；宽展期至 {rd.isoformat() if rd else "—"}{rf_hint}')
                elif rd:
                    note = '宽展期内，可加缴延迟费办理续展' if today <= rd else '宽展期已届满，请核实续展进度或商标状态'
                    push('grace', rd, f'商标宽展期：{tm_label(a)}', a, 'asset', a['id'],
                         f'有效期已于 {exp.isoformat()} 届满；{note}{rf_hint}')
            ty = to_date(a.get('three_year_date'))
            if ty and ty >= today:
                push('three_year', ty, f'注册满三年：{tm_label(a)}', a, 'asset', a['id'],
                     '届满后可被他人以连续三年不使用为由申请撤销，请提前收集使用证据', include_past=False)
        elif t == 'patent':
            nf = to_date(a.get('annual_fee_next'))
            if nf:
                push('annual_fee', nf, f'专利年费：{a.get("name")}（{a.get("reg_no") or ""}）', a, 'asset', a['id'],
                     f'年费缴纳时间：{a.get("annual_fee_due") or a.get("annual_fee_md")}')
            pe = to_date(a.get('patent_expire') or a.get('expire_date'))
            if pe:
                push('patent_expire', pe, f'专利届满：{a.get("name")}（{a.get("reg_no") or ""}）', a, 'asset', a['id'],
                     f'{a.get("patent_type") or "专利"}保护期届满')
        elif t == 'domain':
            de = to_date(a.get('expire_date'))
            if de:
                push('domain', de, f'域名到期：{a.get("name")}', a, 'asset', a['id'],
                     f'注册商：{a.get("registrar") or "—"}')

    aw = ' AND asset_id=?' if asset_id else ''
    ag: Tuple = (asset_id,) if asset_id else ()
    for r in conn.execute('SELECT * FROM licenses WHERE end_date IS NOT NULL' + aw, ag):
        a = amap.get(r['asset_id']) if r['asset_id'] else None
        push('license', to_date(r['end_date']), f"许可到期：{r['asset_name'] or ''} → {r['licensee'] or ''}",
             a or {'id': r['asset_id'], 'type': r['asset_type'], 'name': r['asset_name']} if r['asset_id'] else None,
             'license', r['id'], f"备案状态：{r['recorded'] or '—'}")
    for r in conn.execute("SELECT * FROM procedures WHERE deadline IS NOT NULL AND COALESCE(status,'') != '已结案'" + aw, ag):
        a = amap.get(r['asset_id']) if r['asset_id'] else None
        push('procedure', to_date(r['deadline']),
             f"{r['kind'] or '程序'}期限：{r['target_name'] or r['counterparty'] or ''}", a, 'procedure', r['id'],
             r['deadline_note'] or '')
    for r in conn.execute('SELECT * FROM customs WHERE end_date IS NOT NULL' + aw, ag):
        a = amap.get(r['asset_id']) if r['asset_id'] else None
        push('customs', to_date(r['end_date']), f"海关备案到期：{(a or {}).get('name') or ''} {r['record_no'] or ''}",
             a, 'customs', r['id'], r['status'] or '')
    for r in conn.execute("SELECT * FROM tasks WHERE status='待办' AND due_date IS NOT NULL AND due_date != ''" + aw, ag):
        a = amap.get(r['asset_id']) if r['asset_id'] else None
        if r['asset_id'] and not a:
            ar = conn.execute('SELECT id,type,name FROM assets WHERE id=?', (r['asset_id'],)).fetchone()
            a = dict(ar) if ar else None
        push('task', to_date(r['due_date']), f"待办：{r['title']}", a, 'task', r['id'],
             f"{r['owner'] or ''} · 优先级{r['priority'] or '中'}")

    if kinds:
        rows = [x for x in rows if x['kind'] in kinds]
    rows.sort(key=lambda x: (x['date'], x['kind']))
    return rows


def license_state(r: Dict[str, Any], today: dt.date) -> str:
    s, e = to_date(r.get('start_date')), to_date(r.get('end_date'))
    if s and s > today:
        return '未生效'
    if e and e < today:
        return '已到期'
    if e and (e - today).days <= 90:
        return '即将到期'
    return '生效中'


# ---------------------------------------------------------------- 数据迁移机制 (MIGRATIONS)
def _audit_triggers_off(conn: sqlite3.Connection) -> None:
    conn.execute('DROP TRIGGER IF EXISTS audit_log_no_update')


def _audit_triggers_on(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, '审计日志为追加式记录，禁止修改');
END""")


def _m_initial(conn: sqlite3.Connection) -> None:
    """v1：初始结构由 SCHEMA 建立，此处仅确保 users.must_change_pwd 存在。"""
    cols = {r[1] for r in conn.execute('PRAGMA table_info(users)')}
    if 'must_change_pwd' not in cols:
        conn.execute('ALTER TABLE users ADD COLUMN must_change_pwd INTEGER NOT NULL DEFAULT 0')


def _m_audit_chain_repair(conn: sqlite3.Connection) -> None:
    rows = [dict(r) for r in conn.execute(
        'SELECT id,ts,actor_id,actor_name,action,entity,entity_id,case_id,summary,diff,prev_hash,hash '
        'FROM audit_log ORDER BY id ASC'
    )]
    prev = '0' * 64
    repaired = []
    for r in rows:
        expect = hashlib.sha256(_chain_payload(prev, r).encode('utf-8')).hexdigest()
        if r['prev_hash'] != prev or r['hash'] != expect:
            conn.execute('UPDATE audit_log SET prev_hash=?, hash=? WHERE id=?', (prev, expect, r['id']))
            repaired.append(r['id'])
            r['hash'] = expect
        prev = r['hash']
    if repaired:
        audit_append(conn, None, 'repair', 'audit', 'chain', None,
                     '修复审计哈希序列化不一致，重算 %d 条记录' % len(repaired), {'ids': repaired})


def _m_external_accounts(conn: sqlite3.Connection) -> None:
    """新增外部知识产权官方平台账号台账表（按公司主体分类，密码加密落库）。"""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS external_accounts (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id        INTEGER,
            entity_name      TEXT NOT NULL,
            platform_type    TEXT NOT NULL,
            platform_name    TEXT NOT NULL,
            login_url        TEXT,
            account_name     TEXT NOT NULL,
            password_enc     TEXT,
            ukey_info        TEXT,
            ukey_pin_enc     TEXT,
            bind_phone       TEXT,
            bind_email       TEXT,
            custodian        TEXT,
            status           TEXT NOT NULL DEFAULT '正常',
            cert_expire_date TEXT,
            remark           TEXT,
            created_at       TEXT,
            updated_at       TEXT,
            created_by       TEXT,
            updated_by       TEXT
        )
    """)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_ext_accounts_entity ON external_accounts(entity_name, platform_type)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_ext_accounts_status ON external_accounts(status, cert_expire_date)')
    if not meta_get(conn, 'ext_acct_secret', ''):
        meta_set(conn, 'ext_acct_secret', secrets.token_hex(32))


MIGRATIONS = [
    (1, '知识产权管理系统初始结构', _m_initial),
    (2, '审计链哈希序列化校验', _m_audit_chain_repair),
    (3, '外部知识产权平台账号管理表', _m_external_accounts),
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
def insert_asset(conn: sqlite3.Connection, data: Dict[str, Any], actor_name: str,
                 asset_id: Optional[int] = None) -> int:
    common, ext = split_asset(data)
    ts = now_iso()
    cols = list(common.keys()) + ['ext', 'version', 'created_at', 'updated_at', 'created_by', 'updated_by']
    vals = list(common.values()) + [json.dumps(ext, ensure_ascii=False), 1, ts, ts, actor_name, actor_name]
    if data.get('image_file'):
        cols.append('image_file')
        vals.append(data['image_file'])
    if asset_id:
        cols.insert(0, 'id')
        vals.insert(0, asset_id)
    cur = conn.execute(f"INSERT INTO assets ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    return int(asset_id or cur.lastrowid)


def _seed_rows(conn: sqlite3.Connection, table: str, rows: List[Dict[str, Any]], fields: List[str]) -> int:
    ts = now_iso()
    n = 0
    for r in rows:
        cols = ['id'] + fields + ['version', 'created_at', 'updated_at', 'created_by', 'updated_by']
        vals = [r.get('id')] + [r.get(f) for f in fields] + [1, ts, ts, '系统导入', '系统导入']
        conn.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        n += 1
    return n


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with db_session(write=True) as conn:
        conn.executescript(SCHEMA)
        conn.commit()
        apply_migrations(conn)
        meta_set(conn, 'app_version', APP_VERSION)
        meta_set(conn, 'booted_at', APP_STARTED_AT)
        if not meta_get(conn, 'settings'):
            meta_set(conn, 'settings', json.dumps(DEFAULT_SETTINGS, ensure_ascii=False))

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
            if r and not r['must_change_pwd'] and verify_password(p0, r['password_hash'], r['salt']):
                conn.execute('UPDATE users SET must_change_pwd=1 WHERE id=?', (r['id'],))
                log('[安全] 管理员仍在使用初始口令，已标记为下次登录须改密')

        conn.execute('DELETE FROM sessions WHERE expires_at <= ?', (now_iso(),))

        if conn.execute('SELECT COUNT(*) c FROM assets').fetchone()['c'] == 0 and os.path.isfile(SEED_PATH):
            with open(SEED_PATH, 'rb') as bf:
                raw_bytes = bf.read()
            seed_hash = hashlib.sha256(raw_bytes).hexdigest()
            seed = json.loads(raw_bytes.decode('utf-8'))
            for a in seed.get('assets', []):
                insert_asset(conn, a, '系统导入', a.get('id'))
            counts = {'assets': len(seed.get('assets', []))}
            for res in ('procedures', 'licenses', 'transfers', 'entities', 'agencies', 'customs', 'fees'):
                if seed.get(res):
                    counts[res] = _seed_rows(conn, res, seed[res], RESOURCES[res]['fields'])
            meta_set(conn, 'seed_sha256', seed_hash)
            audit_append(
                conn, None, 'import', 'ledger', 'seed', None,
                f"初始化导入知识产权台账：资产 {counts['assets']} 件、程序 {counts.get('procedures', 0)} 件、"
                f"许可 {counts.get('licenses', 0)} 件、权属变动 {counts.get('transfers', 0)} 条"
                f"（来源：seed.json，校验值 {seed_hash[:16]}…）",
                {'counts': counts, 'sha256': seed_hash},
            )
            log(f'[初始化] 已导入种子数据：{counts}')


# ---------------------------------------------------------------- 上传文件工具
_BAD_FN = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def safe_filename(name: Optional[str], fallback: str = 'file') -> str:
    base = os.path.basename((name or '').replace('\\', '/'))
    base = _BAD_FN.sub('_', base).strip(' .')
    base = re.sub(r'\s+', ' ', base)
    if not base:
        base = fallback
    if len(base) > 120:
        root, ext = os.path.splitext(base)
        base = root[:120 - len(ext)] + ext
    return base


def upload_path(sub: str, filename: str) -> str:
    d = os.path.join(UPLOAD_DIR, sub)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, filename)


# ---------------------------------------------------------------- 备份与恢复
BACKUP_DIR = os.environ.get('CASE_BACKUP_DIR') or os.path.join(DATA_DIR, 'backups')
BACKUP_KEEP = int(os.environ.get('CASE_BACKUP_KEEP', '120'))
BACKUP_AT = os.environ.get('CASE_BACKUP_AT', '23:30')
BACKUP_EVERY_HOURS = float(os.environ.get('CASE_BACKUP_EVERY_HOURS', '4'))
_RESTORE_LOCK = threading.Lock()
BACKUP_PREFIX = 'ip'
BACKUP_NAME_RE = re.compile(r'^ip-\d{8}-\d{6}-(auto|manual|pre-restore|pre-import)\.db$')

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
    if kind not in ('auto', 'manual', 'pre-restore', 'pre-import'):
        kind = 'manual'
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    name = f'{BACKUP_PREFIX}-{stamp}-{kind}.db'
    path = os.path.join(BACKUP_DIR, name)
    if os.path.exists(path):
        time.sleep(1.05)
        stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        name = f'{BACKUP_PREFIX}-{stamp}-{kind}.db'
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
    kind_labels = {'auto': '定时自动备份', 'manual': '手动即时备份', 'pre-restore': '回滚前保护快照',
                   'pre-import': '同步前保护快照'}
    rows = []
    for fn in os.listdir(BACKUP_DIR):
        if not BACKUP_NAME_RE.match(fn):
            continue
        fp = os.path.join(BACKUP_DIR, fn)
        try:
            st = os.stat(fp)
        except OSError:
            continue
        m = re.match(r'^ip-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-(auto|manual|pre-restore|pre-import)\.db$', fn)
        ts = '%s-%s-%s %s:%s:%s' % m.groups()[:6] if m else ''
        kind = m.group(7) if m else 'auto'
        rows.append({'name': fn, 'size': st.st_size, 'ts': ts, 'kind': kind,
                     'kind_label': kind_labels.get(kind, kind), 'date': '%s-%s-%s' % m.groups()[:3] if m else ''})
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
            conn.executescript(SCHEMA)
            apply_migrations(conn)
            n = conn.execute('SELECT COUNT(*) c FROM assets').fetchone()['c']
            audit_append(
                conn, actor, 'restore', 'system', name, None,
                f'从备份 {name} 回滚数据库，快照内资产 {n} 件；回滚前数据已另存为 {safety}',
                {'restored_from': name, 'safety_snapshot': safety, 'assets_count': n}, ip,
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
        ips = [ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith('127.')]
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
    return {'host': INSTANCE_HOST, 'pid': INSTANCE_PID, 'ip': lan_ip(), 'port': PORT,
            'ts': dt.datetime.now().isoformat(timespec='seconds'), 'version': APP_VERSION}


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
    rels = ['server.py', 'database.py', 'web/index.html', 'web/styles.css', 'web/api.js', 'web/app.js']
    mod_dir = os.path.join(WEB_DIR, 'modules')
    if os.path.isdir(mod_dir):
        rels += ['web/modules/' + f for f in sorted(os.listdir(mod_dir)) if f.endswith('.js')]
    for rel in rels:
        fp = os.path.join(BASE, rel.replace('/', os.sep))
        try:
            out[rel] = dt.datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M:%S')
        except OSError:
            out[rel] = None
    _BUILD_INFO_MEM = (now_t, dict(out))
    return out
