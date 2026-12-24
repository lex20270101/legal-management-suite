#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法务知识产权管理系统 —— 原始台账一次性转换脚本 (importer.py)

用法：python importer.py [源 xls 路径] [输出 json 路径]
默认：data/知识产权清单.xls  →  data/seed.json
仅此脚本依赖 xlrd（pip install xlrd）；运行期服务只读取 seed.json，不依赖 xlrd。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
sys.dont_write_bytecode = True
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Tuple

BASE = os.path.dirname(os.path.abspath(__file__))


def find_latest_ip_ledger() -> str:
    env_p = os.environ.get('IP_LEDGER_PATH') or os.environ.get('CASE_LEDGER_PATH')
    if env_p and os.path.isfile(env_p):
        return env_p
    parent_dir = os.path.dirname(BASE)
    for d in (os.path.join(parent_dir, '知识产权'), r'./data/ip_ledger', parent_dir):
        if d and os.path.isdir(d):
            cands: List[Tuple[float, str]] = []
            try:
                for fn in os.listdir(d):
                    if fn.startswith('~$'):
                        continue
                    if fn.lower().endswith(('.xls', '.xlsx')):
                        fp = os.path.join(d, fn)
                        if os.path.isfile(fp):
                            cands.append((os.path.getmtime(fp), fp))
            except OSError:
                pass
            if cands:
                cands.sort(key=lambda x: x[0], reverse=True)
                return cands[0][1]
    return os.path.join(BASE, 'data', '知识产权清单.xls')


SRC = find_latest_ip_ledger()
OUT = os.path.join(BASE, 'data', 'seed.json')


def extract_dispimg_map(src_path: str, images_out_dir: str) -> Dict[str, str]:
    """从 WPS/Excel 的 .xls (ETCellImageData OLE 流) 或 .xlsx (xl/cellImages.xml) 提取 DISPIMG 嵌入式图片。
    返回 { 'ID_XXXX...': 'images/dispimg_xxxx.png' } 相对 uploads 目录路径。
    只读读取源文件，绝不修改源文件。
    """
    raw_zip_bytes: Optional[bytes] = None
    with open(src_path, 'rb') as f:
        raw = f.read()
    if raw[:4] == b'PK\x03\x04':
        raw_zip_bytes = raw
    elif raw[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        try:
            from xlrd import compdoc
            cd = compdoc.CompDoc(raw)
            et_stream = cd.get_named_stream('ETCellImageData')
            if et_stream and et_stream[:4] == b'PK\x03\x04':
                raw_zip_bytes = et_stream
        except Exception:  # noqa: BLE001
            raw_zip_bytes = None
    if not raw_zip_bytes:
        return {}

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_zip_bytes))
        if 'xl/cellImages.xml' not in zf.namelist() or 'xl/_rels/cellImages.xml.rels' not in zf.namelist():
            return {}
        rels_root = ET.fromstring(zf.read('xl/_rels/cellImages.xml.rels'))
        rid_to_target = {el.attrib['Id']: el.attrib['Target'] for el in rels_root if 'Id' in el.attrib and 'Target' in el.attrib}
        ci_root = ET.fromstring(zf.read('xl/cellImages.xml'))

        os.makedirs(images_out_dir, exist_ok=True)
        written_targets: Dict[str, str] = {}
        id_to_rel: Dict[str, str] = {}

        for cell_img in ci_root:
            disp_id: Optional[str] = None
            rid: Optional[str] = None
            for elem in cell_img.iter():
                nm = elem.attrib.get('name', '')
                if nm.startswith('ID_'):
                    disp_id = nm
                for k, v in elem.attrib.items():
                    if k.endswith('embed'):
                        rid = v
            if not disp_id or not rid or rid not in rid_to_target:
                continue
            zp = rid_to_target[rid].lstrip('/')
            if not zp.startswith('xl/'):
                zp = 'xl/' + zp
            if zp not in zf.namelist():
                continue
            if zp not in written_targets:
                img_bytes = zf.read(zp)
                ext = os.path.splitext(zp)[1].lower() or '.png'
                if ext == '.jpeg':
                    ext = '.jpg'
                digest = hashlib.sha1(img_bytes).hexdigest()[:12]
                fn = f'dispimg_{digest}{ext}'
                out_fp = os.path.join(images_out_dir, fn)
                if not os.path.isfile(out_fp):
                    with open(out_fp, 'wb') as out_f:
                        out_f.write(img_bytes)
                written_targets[zp] = f'images/{fn}'
            id_to_rel[disp_id] = written_targets[zp]
        return id_to_rel
    except Exception:  # noqa: BLE001
        return {}


def parse_dispimg_id(v: Any) -> Optional[str]:
    if not isinstance(v, str):
        return None
    m = re.search(r'DISPIMG\(\s*"(ID_[0-9A-Za-z_]+)"', v)
    return m.group(1) if m else None

NULLISH = {'', '/', '／', '-', '—', '－', '无', 'None', 'none', 'null', 'N/A'}
DATEMODE = 0


# ---------------------------------------------------------------- 基础清洗
def txt(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, float):
        v = str(int(v)) if v.is_integer() else repr(v)
    s = str(v).replace('\u3000', ' ').strip()
    if s in NULLISH or s.upper().startswith('=DISPIMG') or 'DISPIMG(' in s.upper():
        return None
    return s


def code(v: Any) -> Optional[str]:
    """注册号 / 登记号：去掉 Excel 数值化带来的 .0 尾巴。"""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    s = txt(v)
    if s and re.fullmatch(r'\d+\.0', s):
        s = s[:-2]
    return s


def num(v: Any) -> Optional[float]:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = txt(v)
    if not s:
        return None
    try:
        return float(s.replace(',', '').replace('，', '').replace('元', ''))
    except ValueError:
        return None


def date(v: Any) -> Optional[str]:
    """Excel 序列号 / 文本日期 → ISO；'/' '-' 空值 '未发表' → None。"""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if v <= 0:
            return None
        import xlrd  # 仅转换期依赖
        return xlrd.xldate_as_datetime(float(v), DATEMODE).date().isoformat()
    s = txt(v)
    if not s or s == '未发表':
        return None
    m = re.match(r'^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})', s)
    if m:
        y, mo, d = (int(x) for x in m.groups())
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return None
    return None


def handling_of(v: Any) -> Optional[str]:
    s = txt(v)
    if not s:
        return None
    if s in ('自办', '法务自办'):
        return '法务自办'
    return s


def region_of_party(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    for key, reg in (('上海', '上海市'), ('北京', '北京市'), ('杭州', '浙江省'), ('浙江', '浙江省'),
                     ('江苏', '江苏省'), ('安徽', '安徽省'), ('大冶', '湖北省'), ('重庆', '重庆市'),
                     ('山东', '山东省'), ('郑州', '河南省'), ('湖南', '湖南省'), ('武汉', '湖北省'),
                     ('焦作', '河南省')):
        if key in name:
            return reg
    return None


def append_remark(base: Optional[str], extra: str) -> str:
    return f'{base}；{extra}' if base else extra


# ---------------------------------------------------------------- 读取工作表
def rows_of(wb: Any, name: str) -> List[Dict[str, Any]]:
    sh = wb.sheet_by_name(name)
    hdr = [str(h).strip() for h in sh.row_values(0)]
    out = []
    for i in range(1, sh.nrows):
        vals = sh.row_values(i)
        if all((str(x).strip() == '') for x in vals):
            continue
        out.append({hdr[j]: vals[j] for j in range(len(hdr))})
    return out


def convert(src: str, out_data_dir: Optional[str] = None) -> Dict[str, Any]:
    import xlrd
    global DATEMODE
    wb = xlrd.open_workbook(src)
    DATEMODE = wb.datemode

    target_data_dir = out_data_dir or os.path.join(BASE, 'data')
    images_dir = os.path.join(target_data_dir, 'uploads', 'images')
    dispimg_map = extract_dispimg_map(src, images_dir)

    assets: List[Dict[str, Any]] = []
    transfers: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []
    licenses: List[Dict[str, Any]] = []
    fees: List[Dict[str, Any]] = []

    def add_asset(a: Dict[str, Any]) -> Dict[str, Any]:
        a['id'] = len(assets) + 1
        assets.append(a)
        return a

    # ---------------- 1. 商标
    for r in rows_of(wb, '商标'):
        cls_raw = txt(r.get('国际分类')) or ''
        m = re.match(r'^\s*(\d+)\s*类?\s*(.*)$', cls_raw)
        tm_class = int(m.group(1)) if m else None
        tm_label = (m.group(2).strip() or None) if m else (cls_raw or None)
        agency = txt(r.get('代理机构'))
        handling = handling_of(r.get('办理方式'))
        applicant = txt(r.get('申请人'))
        holder = txt(r.get('商标权利人'))
        latest = txt(r.get('最新动态'))
        disp_id = parse_dispimg_id(r.get('商标图像'))
        img_rel = dispimg_map.get(disp_id) if disp_id else None
        next_id = len(assets) + 1
        a = add_asset({
            'type': 'trademark',
            'name': txt(r.get('商标名称')),
            'reg_no': code(r.get('申请号/注册号')),
            'owner': holder or applicant,
            'applicant': applicant,
            'region': txt(r.get('注册国')),
            'status': txt(r.get('申请状态')),
            'acquire': txt(r.get('取得方式')),
            'agency': agency,
            'handling': handling,
            'apply_date': date(r.get('提交申请日期')),
            'grant_date': date(r.get('注册公告日')),
            'expire_date': date(r.get('有效期截止日')),
            'remark': txt(r.get('备注')),
            'image_file': img_rel,
            'image_url': f'/api/assets/{next_id}/image' if img_rel else None,
            'tm_class': tm_class,
            'tm_class_label': tm_label,
            'goods': txt(r.get('商品/服务')),
            'confirm_date': date(r.get('业务邮件确认申请日')),
            'prelim_date': date(r.get('初审公告日')),
            'reg_date': date(r.get('注册公告日')),
            'three_year_date': date(r.get('注册满三年到期日')),
            'renew_flag': txt(r.get('是否续展')),
            'renew_deadline': date(r.get('续展截至日')),
            'certificate': txt(r.get('证书原件')),
            'latest': latest,
            'fee': num(r.get('代办费用')),
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })
        if a['fee']:
            fees.append({
                'asset_id': a['id'], 'procedure_id': None, 'category': '代理费', 'amount': a['fee'],
                'pay_date': a['apply_date'] or a['confirm_date'], 'payer': applicant or holder,
                'agency': agency, 'invoice_no': None, 'remark': f"台账商标代办费用（{a['name'] or ''}）",
            })
        # 最新动态 → 权属变动
        if latest:
            mt = re.search(r'(?:(\d{4}/\d{1,2}/\d{1,2})\s*)?已转让(?:至|给)\s*(.+)$', latest)
            if mt:
                transfers.append({
                    'asset_id': a['id'], 'kind': '转让', 'from_party': applicant,
                    'to_party': mt.group(2).strip(), 'apply_date': None,
                    'approve_date': date(mt.group(1)) if mt.group(1) else None,
                    'status': '已完成', 'agency': None, 'remark': f'台账最新动态：{latest}',
                })
            elif '已受让' in latest:
                transfers.append({
                    'asset_id': a['id'], 'kind': '受让', 'from_party': None,
                    'to_party': holder or applicant, 'apply_date': None, 'approve_date': None,
                    'status': '已完成', 'agency': None, 'remark': f'台账最新动态：{latest}',
                })
            elif '变更' in latest:
                mc = re.match(r'^(\d{4}/\d{1,2}/\d{1,2})', latest)
                transfers.append({
                    'asset_id': a['id'], 'kind': '变更', 'from_party': holder or applicant,
                    'to_party': holder or applicant, 'apply_date': None,
                    'approve_date': date(mc.group(1)) if mc else None,
                    'status': '已完成', 'agency': None, 'remark': latest,
                })

    tm_index: Dict[Tuple[str, Optional[int]], int] = {}
    tm_by_no: Dict[str, int] = {}
    for a in assets:
        if a['type'] == 'trademark':
            tm_index.setdefault((a['name'] or '', a['tm_class']), a['id'])
            if a['reg_no']:
                tm_by_no.setdefault(a['reg_no'], a['id'])

    # ---------------- 2. 商标撤三 → procedures
    for r in rows_of(wb, '商标撤三'):
        name = txt(r.get('商标名称'))
        cls_v = r.get('国际分类')
        cls = int(cls_v) if isinstance(cls_v, float) else (int(re.match(r'\d+', str(cls_v)).group(0)) if re.match(r'\d+', str(cls_v or '')) else None)
        res = txt(r.get('申请结果'))
        procedures.append({
            'kind': '撤三', 'direction': '我方发起',
            'asset_id': tm_index.get((name or '', cls)),
            'target_name': name, 'target_reg_no': code(r.get('申请/注册号')), 'target_class': cls,
            'counterparty': txt(r.get('专用权人')), 'applicant': txt(r.get('申请人')),
            'agency': None, 'filed_date': date(r.get('申请日期')), 'deadline': None, 'deadline_note': None,
            'status': '已结案', 'result': res if res in ('成功', '驳回', '部分支持', '和解', '撤回', '待定') else ('驳回' if res and '驳回' in res else res),
            'result_date': None, 'case_ref': None, 'fee': None,
            'remark': '台账「商标撤三」导入：对他人在先商标提出连续三年不使用撤销申请',
        })

    # ---------------- 3. 商标许可 → licenses
    for r in rows_of(wb, '商标许可'):
        name = txt(r.get('商标名称'))
        reg_no = code(r.get('申请/注册号'))
        cls_v = r.get('国际分类')
        cls = int(cls_v) if isinstance(cls_v, float) else None
        term = txt(r.get('许可期限')) or ''
        parts = re.split(r'\s*[-~至—]\s*(?=\d{4})', term)
        start = date(parts[0]) if parts and parts[0] else None
        end = date(parts[1]) if len(parts) > 1 else None
        asset_id = tm_by_no.get(reg_no or '') or tm_index.get((name or '', cls))
        licenses.append({
            'asset_id': asset_id, 'asset_type': 'trademark', 'asset_name': name, 'reg_no': reg_no,
            'tm_class': cls, 'licensor': txt(r.get('许可方')), 'licensee': txt(r.get('被许可方')),
            'license_type': None, 'start_date': start, 'end_date': end,
            'territory': txt(r.get('许可区域')), 'scope': txt(r.get('许可用途')), 'fee': None,
            'contract_no': None, 'recorded': '未备案', 'record_no': None,
            'agency': txt(r.get('代理机构')), 'handled_date': date(r.get('办理日期')),
            'remark': f'台账许可期限：{term}' if term else None,
        })

    # ---------------- 4. 美术作品 / 音乐作品 → copyright
    for r in rows_of(wb, '美术作品'):
        remark = txt(r.get('其他'))
        if txt(r.get('首次发表日期')) == '未发表':
            remark = append_remark(remark, '首次发表日期：未发表')
        if txt(r.get('创作完成日期')) == '未发表':
            remark = append_remark(remark, '创作完成日期：未发表')
        add_asset({
            'type': 'copyright', 'name': txt(r.get('作品名称')), 'reg_no': code(r.get('登记号')),
            'owner': txt(r.get('著作权人')), 'applicant': None, 'region': '中国大陆',
            'status': txt(r.get('状态')) or ('已登记' if code(r.get('登记号')) else '申请中'),
            'acquire': txt(r.get('取得方式')), 'agency': txt(r.get('代理机构')), 'handling': None,
            'apply_date': date(r.get('提交日期')), 'grant_date': date(r.get('登记日期')), 'expire_date': None,
            'remark': remark, 'image_url': None,
            'work_category': txt(r.get('作品类别')) or '美术', 'right_type': '著作权',
            'create_date': date(r.get('创作完成日期')), 'publish_date': date(r.get('首次发表日期')),
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })
    for r in rows_of(wb, '音乐作品'):
        add_asset({
            'type': 'copyright', 'name': txt(r.get('作品名称')), 'reg_no': code(r.get('登记号')),
            'owner': txt(r.get('著作权人')), 'applicant': None, 'region': '中国大陆',
            'status': '已登记' if code(r.get('登记号')) else '申请中',
            'acquire': txt(r.get('取得方式')), 'agency': txt(r.get('申请机构')), 'handling': None,
            'apply_date': date(r.get('提交知产局日期')), 'grant_date': date(r.get('证书发放日期')), 'expire_date': None,
            'remark': txt(r.get('备注')), 'image_url': None,
            'work_category': txt(r.get('作品类别')) or '音乐', 'right_type': txt(r.get('权利类型')) or '著作权',
            'create_date': date(r.get('制作完成日期')), 'publish_date': None,
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })

    # ---------------- 5. 软著 → software
    for r in rows_of(wb, '软著'):
        add_asset({
            'type': 'software', 'name': txt(r.get('软件全称')), 'reg_no': code(r.get('登记号')),
            'owner': txt(r.get('著作权人')), 'applicant': None, 'region': '中国大陆',
            'status': '已登记' if code(r.get('登记号')) else '申请中',
            'acquire': txt(r.get('权利取得方式')), 'agency': None, 'handling': None,
            'apply_date': None, 'grant_date': date(r.get('登记日期')), 'expire_date': None,
            'remark': None, 'image_url': None,
            'short_name': txt(r.get('软件简称')), 'version_no': txt(r.get('版本号')),
            'dev_date': date(r.get('开发完成日期')), 'publish_date': date(r.get('首次发布日期')),
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })

    # ---------------- 6. 专利 → patent
    for r in rows_of(wb, '专利'):
        agency = txt(r.get('代理机构'))
        handling = '机构代办' if agency else None
        if agency in ('法务自办', '自办'):
            agency, handling = None, '法务自办'
        due = txt(r.get('年费应缴纳时间'))
        md = None
        if due:
            mm = re.search(r'(\d{1,2})\s*[/月.-]\s*(\d{1,2})', due)
            if mm:
                md = '%02d-%02d' % (int(mm.group(1)), int(mm.group(2)))
        a = add_asset({
            'type': 'patent', 'name': txt(r.get('专利名称')), 'reg_no': code(r.get('专利号/申请号')),
            'owner': txt(r.get('权利人')), 'applicant': None, 'region': '中国大陆',
            'status': txt(r.get('状态')), 'acquire': txt(r.get('取得方式')), 'agency': agency,
            'handling': handling, 'apply_date': date(r.get('提交日期')), 'grant_date': date(r.get('授权时间')),
            'expire_date': None, 'remark': txt(r.get('备注')), 'image_url': None,
            'patent_type': txt(r.get('专利类型')), 'accept_date': date(r.get('受理日期')),
            'result': txt(r.get('申请结果')), 'register_date': date(r.get('登记完成时间')),
            'annual_fee_due': due, 'annual_fee_md': md,
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })
        if a['status'] == '已受让' or a['acquire'] == '转让取得':
            transfers.append({
                'asset_id': a['id'], 'kind': '受让', 'from_party': None, 'to_party': a['owner'],
                'apply_date': a['apply_date'], 'approve_date': a['register_date'], 'status': '已完成',
                'agency': None, 'remark': '台账专利状态：' + (a['status'] or a['acquire'] or ''),
            })

    # ---------------- 7. 域名 → domain
    for r in rows_of(wb, '域名'):
        icp = txt(r.get('网站备案/许可证号'))
        add_asset({
            'type': 'domain', 'name': txt(r.get('域名')), 'reg_no': None,
            'owner': txt(r.get('域名所有人')), 'applicant': None, 'region': '中国大陆',
            'status': '已备案' if icp else '未备案', 'acquire': None, 'agency': None, 'handling': None,
            'apply_date': None, 'grant_date': date(r.get('审核通过日期')), 'expire_date': None,
            'remark': None, 'image_url': None,
            'site_name': txt(r.get('网站名称')), 'url': txt(r.get('网址')), 'icp_no': icp,
            'icp_date': date(r.get('审核通过日期')), 'icp_domain': txt(r.get('备案域名')),
            'psb_no': txt(r.get('公安备案号')), 'psb_org': txt(r.get('备案地公安机关')),
            'psb_date': date(r.get('备案日期')), 'site_type': txt(r.get('网站类型')), 'registrar': None,
            'legacy_no': int(r['序号']) if isinstance(r.get('序号'), float) else None,
        })

    # ---------------- 8. 权利主体 & 代理机构
    names: List[str] = []
    for a in assets:
        for k in ('applicant', 'owner'):
            if a.get(k):
                names.append(a[k])
    for t in transfers:
        for k in ('from_party', 'to_party'):
            if t.get(k):
                names.append(t[k])
    entities = []
    for n in dict.fromkeys(names):
        entities.append({'id': len(entities) + 1, 'name': n, 'short_name': None,
                         'region': region_of_party(n), 'remark': None})

    ag_names: List[str] = []
    for coll in (assets, licenses, procedures):
        for x in coll:
            if x.get('agency') and x['agency'] not in ('法务自办', '自办', '业务自办'):
                ag_names.append(x['agency'])
    agencies = [{'id': i + 1, 'name': n, 'contact': None, 'phone': None, 'remark': None}
                for i, n in enumerate(dict.fromkeys(ag_names))]

    for i, x in enumerate(procedures, 1):
        x['id'] = i
    for i, x in enumerate(licenses, 1):
        x['id'] = i
    for i, x in enumerate(transfers, 1):
        x['id'] = i
    for i, x in enumerate(fees, 1):
        x['id'] = i

    with open(src, 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    counts = {}
    for a in assets:
        counts[a['type']] = counts.get(a['type'], 0) + 1
    return {
        'meta': {
            'source': os.path.basename(src), 'sha256': sha,
            'generated_at': dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'counts': {
                'assets': len(assets), **counts, 'procedures': len(procedures), 'licenses': len(licenses),
                'transfers': len(transfers), 'fees': len(fees),
                'entities': len(entities), 'agencies': len(agencies),
            },
        },
        'assets': assets, 'procedures': procedures, 'licenses': licenses, 'transfers': transfers,
        'fees': fees, 'entities': entities, 'agencies': agencies,
    }


def main(argv: List[str]) -> int:
    src = argv[1] if len(argv) > 1 else SRC
    out = argv[2] if len(argv) > 2 else OUT
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:  # noqa: BLE001
        pass
    if not os.path.isfile(src):
        print(f'[错误] 未找到源台账：{src}')
        return 1
    data = convert(src, os.path.dirname(out))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    img_cnt = sum(1 for a in data['assets'] if a.get('image_url'))
    print(f'[完成] 已生成 {out}（成功提取并关联嵌入式商标图样 {img_cnt} 件）')
    for k, v in data['meta']['counts'].items():
        print(f'  {k:<12}{v}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
