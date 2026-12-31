# -*- coding: utf-8 -*-
"""知识产权管理系统 · 公盘知产目录只读浏览与档案智能提取（零外网依赖）"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

try:
    import pymupdf as fitz
except Exception:
    try:
        import fitz  # type: ignore
    except Exception:
        fitz = None  # type: ignore

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None  # type: ignore

try:
    import docx as _python_docx
except Exception:
    _python_docx = None  # type: ignore

DEFAULT_IP_ARCHIVE_ROOT = ""
IGNORED_ENTRIES = {
    "thumbs.db",
    "desktop.ini",
    "$recycle.bin",
    "system volume information",
    "6.平台登录信息",
    "已停用",
}
SUPPORTED_EXTS = {".pdf", ".docx", ".txt", ".md"}

_REGION_KWS = [
    ("中国香港", ("香港", "HK", "Hong Kong")),
    ("中国台湾", ("台湾", "Taiwan")),
    ("中国澳门", ("澳门", "Macau")),
    ("美国", ("美国", "USPTO", "US")),
    ("欧盟", ("欧盟", "EUIPO", "EU")),
    ("日本", ("日本", "JPO", "JP")),
    ("韩国", ("韩国", "KIPO", "KR")),
    ("新加坡", ("新加坡", "IPOS", "SG")),
    ("马德里国际", ("马德里", "WIPO")),
]


def get_archive_root() -> str:
    env = (os.environ.get("IP_ARCHIVE_ROOT") or "").strip()
    return env if env else DEFAULT_IP_ARCHIVE_ROOT


def _norm_unc(p: str) -> str:
    return os.path.normpath(os.path.abspath(p))


def _is_within_root(target: str, root: str) -> bool:
    t = os.path.normcase(_norm_unc(target))
    r = os.path.normcase(_norm_unc(root))
    if t == r:
        return True
    if not r.endswith(os.sep):
        r += os.sep
    return t.startswith(r)


def resolve_archive_dir(rel: str = "", raw_path: str = "") -> Tuple[str, str, str]:
    root = get_archive_root()
    if not root:
        raise ValueError("未配置知识产权档案根目录（IP_ARCHIVE_ROOT）")
    if not os.path.isdir(root):
        raise ValueError(f"公盘根目录不可访问：{root}")

    clean_rel = (rel or "").strip().strip("\\/")
    rp = (raw_path or "").strip().strip('"').strip("'")
    if rp:
        rp_norm = _norm_unc(rp)
        root_norm = _norm_unc(root)
        if _is_within_root(rp_norm, root_norm):
            sub = os.path.relpath(rp_norm, root_norm)
            clean_rel = "" if sub == "." else sub
        elif not os.path.isabs(rp) and not rp.startswith("\\\\"):
            clean_rel = rp.strip("\\/")
        else:
            raise ValueError("所选路径不在允许的知识产权公盘目录内")

    if ".." in Path(clean_rel).parts:
        raise ValueError("非法路径片段")

    target = _norm_unc(os.path.join(root, clean_rel)) if clean_rel else _norm_unc(root)
    if not _is_within_root(target, root):
        raise ValueError("路径越界，已拦截")
    if not os.path.isdir(target):
        raise ValueError("目标文件夹不存在或不可访问")
    final_rel = "" if os.path.normcase(target) == os.path.normcase(_norm_unc(root)) else os.path.relpath(target, _norm_unc(root))
    return _norm_unc(root), final_rel.replace("\\", "/"), target


def browse_archive(rel: str = "", q: str = "", raw_path: str = "") -> Dict[str, Any]:
    root, clean_rel, target = resolve_archive_dir(rel=rel, raw_path=raw_path)
    kw = (q or "").strip().lower()
    folders: List[Dict[str, Any]] = []
    files: List[Dict[str, Any]] = []
    try:
        entries = list(os.scandir(target))
    except OSError as exc:
        raise ValueError(f"读取目录失败：{exc}")

    for entry in entries:
        name = entry.name
        low = name.lower()
        if low in IGNORED_ENTRIES or name.startswith((".", "~$")):
            continue
        if kw and kw not in low:
            continue
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            continue
        entry_rel = f"{clean_rel}/{name}" if clean_rel else name
        if is_dir:
            folders.append({"name": name, "rel": entry_rel})
        else:
            ext = os.path.splitext(low)[1]
            try:
                sz = entry.stat(follow_symlinks=False).st_size
            except OSError:
                sz = 0
            files.append({
                "name": name,
                "ext": ext,
                "size": sz,
                "supported": ext in SUPPORTED_EXTS,
            })

    folders.sort(key=lambda x: x["name"])
    files.sort(key=lambda x: (0 if x["supported"] else 1, x["name"]))
    breadcrumbs = [{"name": "知识产权", "rel": ""}]
    acc = []
    for part in [p for p in clean_rel.split("/") if p]:
        acc.append(part)
        breadcrumbs.append({"name": part, "rel": "/".join(acc)})

    return {
        "root": root,
        "rel": clean_rel,
        "full_path": target,
        "breadcrumbs": breadcrumbs,
        "folders": folders[:200],
        "files": files[:80],
    }


def _file_priority(rel_name: str) -> int:
    n = rel_name.lower()
    if any(k in n for k in ("注册证", "专利证书", "登记证书", "软著", "授权")):
        return 0
    if any(k in n for k in ("核准", "初审", "公告", "登记手续")):
        return 1
    if any(k in n for k in ("受理", "受通", "申请")):
        return 2
    if any(k in n for k in ("驳回", "复审", "异议", "撤三", "无效")):
        return 3
    return 4


def _read_pdf_text(fp: str, max_pages: int = 5) -> Tuple[str, int]:
    if fitz is not None:
        doc = fitz.open(fp)
        try:
            n_pages = len(doc)
            chunks = [doc[i].get_text("text") for i in range(min(max_pages, n_pages))]
            return "\n".join(chunks), n_pages
        finally:
            doc.close()
    if PdfReader is not None:
        reader = PdfReader(fp)
        n_pages = len(reader.pages)
        chunks = [(reader.pages[i].extract_text() or "") for i in range(min(max_pages, n_pages))]
        return "\n".join(chunks), n_pages
    return "", 0


def _read_docx_text(fp: str) -> str:
    if _python_docx is None:
        return ""
    d = _python_docx.Document(fp)
    parts = [p.text for p in d.paragraphs if p.text and p.text.strip()]
    for tb in d.tables[:4]:
        for row in tb.rows[:20]:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts[:140])


def _norm_date(raw: str) -> str:
    m = re.search(r"(19\d{2}|20\d{2})[年./\-](\d{1,2})[月./\-](\d{1,2})", raw)
    if not m:
        return ""
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def extract_asset_from_folder(rel: str = "", raw_path: str = "") -> Dict[str, Any]:
    t0 = time.perf_counter()
    root, clean_rel, target = resolve_archive_dir(rel=rel, raw_path=raw_path)
    if not clean_rel:
        raise ValueError("请选择具体的知识产权资产文件夹，勿直接识别根目录")

    candidates: List[Tuple[int, str, str]] = []
    for dp, dns, fns in os.walk(target):
        depth = os.path.relpath(dp, target).count(os.sep) if dp != target else 0
        dns[:] = [d for d in sorted(dns) if d.lower() not in IGNORED_ENTRIES and not d.startswith(".")]
        if depth >= 2:
            dns[:] = []
        for fn in sorted(fns):
            low = fn.lower()
            if low in IGNORED_ENTRIES or fn.startswith((".", "~$")):
                continue
            ext = os.path.splitext(low)[1]
            if ext not in SUPPORTED_EXTS:
                continue
            fp = os.path.join(dp, fn)
            rel_fn = os.path.relpath(fp, target).replace("\\", "/")
            candidates.append((_file_priority(rel_fn), rel_fn, fp))

    candidates.sort(key=lambda x: (x[0], x[1]))
    candidates = candidates[:12]

    docs: List[Tuple[str, str]] = []
    scanned_files: List[str] = []
    ocr_needed_files: List[str] = []

    for _, rel_fn, fp in candidates:
        if time.perf_counter() - t0 > 18.0:
            break
        ext = os.path.splitext(fp.lower())[1]
        text = ""
        try:
            if ext == ".pdf":
                text, pages = _read_pdf_text(fp, max_pages=5)
                scanned_files.append(rel_fn)
                if pages > 0 and len(re.sub(r"\s+", "", text)) < 25:
                    ocr_needed_files.append(rel_fn)
            elif ext == ".docx":
                text = _read_docx_text(fp)
                scanned_files.append(rel_fn)
            elif ext in (".txt", ".md"):
                text = open(fp, encoding="utf-8", errors="replace").read(12000)
                scanned_files.append(rel_fn)
        except Exception:
            continue
        if text.strip():
            docs.append((rel_fn, text))

    fields: Dict[str, Any] = {}
    sources: Dict[str, str] = {}

    def set_field(k: str, v: Any, src: str, overwrite: bool = False) -> None:
        if v is None or v == "":
            return
        if not overwrite and k in fields and fields[k] not in ("", None):
            return
        fields[k] = v
        sources[k] = src

    folder_name = os.path.basename(target)

    # 1. 目录推断权利类型与初步状态
    if "2.专利" in clean_rel or "专利" in folder_name:
        set_field("type", "patent", f"目录路径：{clean_rel}")
    elif "3.作品" in clean_rel or "著作权" in clean_rel:
        set_field("type", "copyright", f"目录路径：{clean_rel}")
    elif "4.软件" in clean_rel or "软著" in clean_rel:
        set_field("type", "software", f"目录路径：{clean_rel}")
    elif "5.域名" in clean_rel or "域名" in folder_name:
        set_field("type", "domain", f"目录路径：{clean_rel}")
    else:
        set_field("type", "trademark", f"目录路径：{clean_rel}")

    if "【已授权】" in folder_name:
        set_field("status", "已授权", f"文件夹：{folder_name}")
    elif "【已登记】" in folder_name:
        set_field("status", "已登记", f"文件夹：{folder_name}")
    elif "【已转让】" in folder_name:
        set_field("acquire", "转让取得", f"文件夹：{folder_name}")

    # 2. 结构化文件名解析（常见：SQxxx.公司.注册号.类别.新申请注册证日期.pdf / 公司_注册号_名称_(第X类)_商标注册证.pdf）
    for _, rel_fn, _ in candidates:
        base = os.path.basename(rel_fn)
        m_sq = re.match(r"^SQ\d+\.([^.]+)\.([A-Za-z0-9]{6,16})\.(\d{1,2})\.(?:新申请)?注册证(\d{4}-\d{2}-\d{2})?", base)
        if m_sq:
            set_field("owner", m_sq.group(1), rel_fn)
            set_field("reg_no", m_sq.group(2), rel_fn)
            cls_num = int(m_sq.group(3))
            if 1 <= cls_num <= 45:
                set_field("tm_class", cls_num, rel_fn)
            set_field("status", "已注册", rel_fn)
            if m_sq.group(4):
                set_field("grant_date", m_sq.group(4), rel_fn)

        m_us = re.match(r"^([^_]+有限公司[^_]*)_(\d{6,12})_([^_]+)_\(第(\d{1,2})类\)_商标注册证", base)
        if m_us:
            set_field("owner", m_us.group(1), rel_fn)
            set_field("reg_no", m_us.group(2), rel_fn)
            set_field("name", m_us.group(3), rel_fn)
            cls_num = int(m_us.group(4))
            if 1 <= cls_num <= 45:
                set_field("tm_class", cls_num, rel_fn)
            set_field("status", "已注册", rel_fn)

    # 3. 逐文档正文提取
    for rel_fn, raw_text in docs:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        joined = "\n".join(lines)

        # 3a. 商标类证书 / 公告 / 受通 / 驳回
        is_patent_doc = "专利" in joined[:400] and ("专利号" in joined or "外观设计专利证书" in joined or "实用新型专利证书" in joined or "发明专利证书" in joined or "审查意见通知书" in rel_fn)
        is_copyright_doc = "作品登记证书" in joined or "国作登字" in joined
        is_software_doc = "计算机软件著作权登记证书" in joined or "软著登字" in joined
        if not is_patent_doc and not is_copyright_doc and not is_software_doc and ("商标注册" in joined or "核定使用商品" in joined or ("第 " in joined and " 类：" in joined)):
            set_field("type", "trademark", rel_fn, overwrite=True)
            if "商标注册证" in rel_fn or "核定使用商品" in joined or "有 效 期 至" in joined or "有效期至" in joined:
                set_field("status", "已注册", rel_fn, overwrite=True)
            elif "初审" in rel_fn or "初步审定公告" in joined:
                set_field("status", "初审公告", rel_fn)
            elif "受理通知" in rel_fn or "受理通知书" in joined:
                set_field("status", "注册申请中", rel_fn)
            elif "驳回" in rel_fn:
                set_field("status", "驳回复审中" if "复审" in rel_fn else "已失效", rel_fn)

            # 注册号：兼容标签行前后出现
            m_tm_reg = re.search(r"(?:商标注册号|注册号|申请号)[^\S\r\n]*[：:]?[^\S\r\n]*([A-Za-z0-9]{6,15})", joined)
            if m_tm_reg:
                set_field("reg_no", m_tm_reg.group(1), rel_fn, overwrite=True)
            elif lines and re.fullmatch(r"\d{7,10}", lines[0]):
                set_field("reg_no", lines[0], rel_fn, overwrite=True)

            # 国际分类
            m_cls = re.search(r"(?:国际分类[^\S\r\n]*[：:]?[^\S\r\n]*|第\s*)(\d{1,2})(?:\s*类)?", joined)
            if m_cls:
                c = int(m_cls.group(1))
                if 1 <= c <= 45:
                    set_field("tm_class", c, rel_fn)

            # 权利人（注册人）
            m_own = re.search(r"(?:注\s*册\s*人|申\s*请\s*人)[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_own and "地址" not in m_own.group(1):
                cand_o = m_own.group(1).strip()
                if len(cand_o) >= 3 and "局" not in cand_o[:2]:
                    set_field("owner", cand_o, rel_fn)
            for idx, ln in enumerate(lines):
                if re.search(r"^(?:上海|北京|深圳|杭州|广州|浙江|江苏|广东|香港)[^\n]{3,32}(?:公司|企业|中心|工作室)$", ln):
                    set_field("owner", ln, rel_fn)
                    break

            # 日期（商标证里常出现2个日期：注册日/初审日 与 有效期至）
            all_dates = sorted(set(_norm_date(m.group(0)) for m in re.finditer(r"(?:19|20)\d{2}年\d{1,2}月\d{1,2}日", joined)))
            all_dates = [d for d in all_dates if d]
            if all_dates:
                if int(all_dates[-1][:4]) >= 2028:
                    set_field("expire_date", all_dates[-1], rel_fn, overwrite=True)
                    if len(all_dates) >= 2:
                        set_field("grant_date", all_dates[0], rel_fn, overwrite=True)
                else:
                    set_field("grant_date", all_dates[-1], rel_fn)

            # 核定商品/服务项目（支持多行连续提取至（截止），优先保留高顺位证书）
            gds_lines = []
            for ln in lines:
                if any(lbl in ln for lbl in ("发 证 机 关", "局          长", "有 效 期 至", "注 册 日 期", "核定使用商品", "国际分类", "第 ")) or re.fullmatch(r"\d{4}年\d{1,2}月\d{1,2}日", ln):
                    if gds_lines:
                        break
                    continue
                if any(noise in ln for noise in ("失信", "诚实信用", "承诺")):
                    gds_lines = []
                    continue
                if "；" in ln or "（截止）" in ln or "(截止)" in ln:
                    gds_lines.append(ln)
                    if "截止" in ln:
                        break
            if gds_lines:
                set_field("goods", "".join(gds_lines).strip(), rel_fn)

        # 3b. 专利证书
        if is_patent_doc:
            set_field("type", "patent", rel_fn, overwrite=True)
            if "专利证书" in joined or "专利证书" in rel_fn:
                set_field("status", "已授权", rel_fn, overwrite=True)
            if "外观设计" in joined:
                set_field("patent_type", "外观设计", rel_fn)
            elif "实用新型" in joined:
                set_field("patent_type", "实用新型", rel_fn)
            elif "发明专利" in joined:
                set_field("patent_type", "发明专利", rel_fn)

            m_pname = re.search(r"(?:外观设计名称|发明名称|实用新型名称)[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_pname:
                set_field("name", m_pname.group(1).strip(), rel_fn, overwrite=True)
            m_pown = re.search(r"专\s*利\s*权\s*人[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_pown:
                set_field("owner", m_pown.group(1).strip(), rel_fn, overwrite=True)
            m_papp = re.search(r"申请日时申请人[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_papp:
                set_field("applicant", m_papp.group(1).strip(), rel_fn)
            m_pno = re.search(r"专\s*利\s*号[^\S\r\n]*[：:][^\S\r\n]*([A-Z]{0,2}\s*20\d{2}\s*[123]\s*\d{6,8}\.?[0-9Xx]?)", re.sub(r"\n+", " ", joined))
            if m_pno:
                set_field("reg_no", re.sub(r"\s+", "", m_pno.group(1)), rel_fn, overwrite=True)
            m_cert = re.search(r"证书号第\s*(\d+)\s*号", joined)
            if m_cert:
                set_field("certificate", f"第{m_cert.group(1)}号", rel_fn)
            m_ap = re.search(r"专利申请日[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_ap:
                dt = _norm_date(m_ap.group(1))
                if dt:
                    set_field("apply_date", dt, rel_fn, overwrite=True)
            m_gr = re.search(r"授权公告日[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_gr:
                dt = _norm_date(m_gr.group(1))
                if dt:
                    set_field("grant_date", dt, rel_fn, overwrite=True)

        # 3c. 作品登记证书
        if is_copyright_doc:
            set_field("type", "copyright", rel_fn, overwrite=True)
            set_field("status", "已登记", rel_fn, overwrite=True)
            m_crno = re.search(r"(国作登字-[A-Za-z0-9\-]+)", joined)
            if m_crno:
                set_field("reg_no", m_crno.group(1), rel_fn, overwrite=True)
            m_crn = re.search(r"作品名称[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_crn and "：" not in m_crn.group(1):
                set_field("name", m_crn.group(1).strip(), rel_fn, overwrite=True)
            else:
                for idx, ln in enumerate(lines):
                    if re.fullmatch(r"国作登字-[A-Za-z0-9\-]+", ln) and idx + 1 < len(lines):
                        cand_nm = lines[idx + 1]
                        if cand_nm and "有限公司" not in cand_nm and "：" not in cand_nm:
                            set_field("name", cand_nm, rel_fn, overwrite=True)
                        break
            for ln in lines:
                if "有限公司" in ln and "由" not in ln and "以上" not in ln:
                    set_field("owner", ln, rel_fn)
                    break
            m_crd = re.search(r"登记日期[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_crd:
                dt = _norm_date(m_crd.group(1))
                if dt:
                    set_field("grant_date", dt, rel_fn)

        # 3d. 计算机软件著作权证书
        if is_software_doc:
            set_field("type", "software", rel_fn, overwrite=True)
            set_field("status", "已登记", rel_fn, overwrite=True)
            m_sr = re.search(r"(20\d{2}SR\d+|软著登字第\d+号)", joined)
            if m_sr:
                set_field("reg_no", m_sr.group(1), rel_fn, overwrite=True)
            m_sn = re.search(r"软件名称[^\S\r\n]*[：:][^\S\r\n]*([^\n]+)", joined)
            if m_sn:
                nm = m_sn.group(1).strip()
                m_ver = re.search(r"\b(V\d+(?:\.\d+)*)\b", nm, re.I)
                if m_ver:
                    set_field("version_no", m_ver.group(1).upper(), rel_fn)
                set_field("name", nm, rel_fn, overwrite=True)

    # 4. 名称与法域兜底
    if "name" not in fields:
        clean_fn = re.sub(r"【[^】]*】", "", folder_name)
        clean_fn = re.sub(r"(?:新?商标注册|外观设计专利|实用新型专利|发明专利|[-_]\s*招牌|[-_]\s*门头)$", "", clean_fn).strip("-_ ")
        if clean_fn:
            set_field("name", clean_fn, f"文件夹名称：{folder_name}")

    ctx_all = clean_rel + " " + " ".join(r for _, r, _ in candidates)
    for region_label, kws in _REGION_KWS:
        if any(k.lower() in ctx_all.lower() for k in kws):
            set_field("region", region_label, f"路径关键词：{region_label}")
            break
    if "region" not in fields:
        set_field("region", "中国大陆", "默认法域")

    if "owner" in fields and "applicant" not in fields:
        set_field("applicant", fields["owner"], "同权利主体")

    return {
        "root": root,
        "rel": clean_rel,
        "folder_path": target,
        "fields": fields,
        "sources": sources,
        "scanned_files": scanned_files,
        "ocr_needed_files": ocr_needed_files,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }
