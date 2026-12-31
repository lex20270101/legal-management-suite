# -*- coding: utf-8 -*-
"""诉讼案件管理系统 · 公盘案件目录只读浏览与案卷智能提取（零外网依赖）"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except Exception:  # pragma: no cover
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

DEFAULT_CASES_ARCHIVE_ROOT = ""
IGNORED_ENTRIES = {
    "thumbs.db",
    "desktop.ini",
    "$recycle.bin",
    "system volume information",
    "案件管理系统",
    "已废止",
}
SUPPORTED_EXTS = {".pdf", ".docx", ".txt", ".md"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

_CN_NUM = {"〇": "0", "○": "0", "零": "0", "一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9"}
_OUR_COMPANY_RE = re.compile(os.environ.get("OUR_COMPANY_REGEX") or r"(示例企业科技有限公司)")


def get_archive_root() -> str:
    env = (os.environ.get("CASES_ARCHIVE_ROOT") or "").strip()
    return env if env else DEFAULT_CASES_ARCHIVE_ROOT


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
    """校验并返回 (root, clean_rel, full_dir)。严禁越界访问白名单根目录之外。"""
    root = get_archive_root()
    if not root:
        raise ValueError("未配置案件档案根目录（CASES_ARCHIVE_ROOT）")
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
            raise ValueError("所选路径不在允许的案件档案公盘目录内")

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
    breadcrumbs = [{"name": "案件档案", "rel": ""}]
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
    if any(k in n for k in ("判决", "裁决", "调解", "裁定")):
        return 0
    if any(k in n for k in ("起诉状", "仲裁申请", "反诉", "答辩状", "变更诉讼请求")):
        return 1
    if any(k in n for k in ("传票", "应诉", "受理", "举证", "开庭", "立案")):
        return 2
    if any(k in n for k in ("和解", "协议", "律师函", "代理", "委托")):
        return 3
    return 4


def _read_pdf_text(fp: str, max_pages: int = 8) -> Tuple[str, int]:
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
    for tb in d.tables[:6]:
        for row in tb.rows[:25]:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts[:180])


def _norm_cn_date(raw: str) -> str:
    s = raw.strip()
    m_num = re.search(r"(20\d{2})[年./\-](\d{1,2})[月./\-](\d{1,2})", s)
    if m_num:
        return f"{int(m_num.group(1)):04d}-{int(m_num.group(2)):02d}-{int(m_num.group(3)):02d}"
    m_cn = re.search(r"([〇○零一二三四五六七八九]{4})年([一二三四五六七八九十]{1,3})月([〇一二三四五六七八九十]{1,3})日", s)
    if m_cn:
        yr = "".join(_CN_NUM.get(c, c) for c in m_cn.group(1))
        mo = _cn_small_int(m_cn.group(2))
        dy = _cn_small_int(m_cn.group(3))
        if 1 <= mo <= 12 and 1 <= dy <= 31:
            return f"{yr}-{mo:02d}-{dy:02d}"
    return ""


def _cn_small_int(s: str) -> int:
    if not s:
        return 0
    if s == "十":
        return 10
    if s.startswith("十"):
        return 10 + int(_CN_NUM.get(s[1:], "0"))
    if "十" in s:
        a, b = s.split("十", 1)
        return int(_CN_NUM.get(a, "0")) * 10 + int(_CN_NUM.get(b, "0") if b else "0")
    return int("".join(_CN_NUM.get(c, c) for c in s) or "0")


def _norm_case_no(raw: str) -> str:
    s = re.sub(r"\s+", "", raw)
    s = s.replace("(", "（").replace(")", "）")
    return s


def _clean_party(raw: str) -> str:
    s = re.sub(r"\s+", " ", raw).strip(" ：:，,。.;；")
    s = re.split(r"[，,。；;（(]?(?:住所地|住址|地址|法定代表人|负责人|统一社会信用代码|身份证|男|女|汉族|委托|下称|以下)", s)[0]
    return s.strip(" ：:，,。.;；")[:80]


def _parse_amount(num_str: str, unit: str = "") -> Optional[float]:
    try:
        val = float(num_str.replace(",", "").replace(" ", ""))
    except ValueError:
        return None
    if unit and "万" in unit:
        val *= 10000.0
    if val <= 0 or val > 5_000_000_000:
        return None
    return round(val, 2)


def extract_case_from_folder(rel: str = "", raw_path: str = "") -> Dict[str, Any]:
    t0 = time.perf_counter()
    root, clean_rel, target = resolve_archive_dir(rel=rel, raw_path=raw_path)
    if not clean_rel:
        raise ValueError("请选择具体的案件文件夹，勿直接识别档案根目录")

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
    candidates = candidates[:14]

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
                text, pages = _read_pdf_text(fp, max_pages=8)
                scanned_files.append(rel_fn)
                if pages > 0 and len(re.sub(r"\s+", "", text)) < 25:
                    ocr_needed_files.append(rel_fn)
            elif ext == ".docx":
                text = _read_docx_text(fp)
                scanned_files.append(rel_fn)
            elif ext in (".txt", ".md"):
                text = open(fp, encoding="utf-8", errors="replace").read(16000)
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
    path_ctx = f"{clean_rel}/" + " ".join(rel_fn for _, rel_fn, _ in candidates)

    # 1. 目录上下文推断类型、我方地位、状态
    if "劳动仲裁" in clean_rel:
        set_field("case_type", "仲裁", f"目录路径：{clean_rel}")
        set_field("stage", "仲裁", f"目录路径：{clean_rel}")
        set_field("role", "被申请人", f"目录路径：{clean_rel}")
    elif "追责案件" in clean_rel:
        set_field("case_type", "民事诉讼", f"目录路径：{clean_rel}")
        set_field("role", "原告", f"目录路径：{clean_rel}")
    elif "被诉案件" in clean_rel:
        set_field("case_type", "民事诉讼", f"目录路径：{clean_rel}")
        set_field("role", "被告", f"目录路径：{clean_rel}")

    if "已结案" in folder_name or "已结" in folder_name:
        set_field("status", "已结案", f"文件夹名称：{folder_name}")

    # 从目录/文件名先兜底案号与案由
    case_no_re = re.compile(r"[（(]\s*(20\d{2})\s*[）)]\s*([^\s()（）\n]{1,8}\s*[民行刑执仲赔保调初终再申复核监异协破清特字第]{1,8}\s*\d+\s*号(?:之[一二三四五六七八九十]+)?)")
    m_fn_no = case_no_re.search(folder_name + " " + " ".join(r for _, r, _ in candidates))
    if m_fn_no:
        set_field("case_no", _norm_case_no(m_fn_no.group(0)), f"文件名/目录：{folder_name}")

    # 2. 逐文档正文提取（按优先级高 -> 低，先到优先；案号/当事方/判决书结果可覆盖兜底）
    for rel_fn, raw_text in docs:
        compact = re.sub(r"[ \t\u3000]+", " ", raw_text)
        flat = re.sub(r"\s+", "", raw_text)

        # 文书类型 -> case_type / stage / status
        if "行政裁定书" in flat or "行政判决书" in flat or "行政起诉状" in flat:
            set_field("case_type", "行政诉讼", rel_fn, overwrite=True)
        elif "劳动" in flat[:300] and ("仲裁裁决书" in flat or "仲裁申请书" in flat or "仲裁委" in flat):
            set_field("case_type", "仲裁", rel_fn, overwrite=True)
            set_field("stage", "仲裁", rel_fn, overwrite=True)

        if any(k in rel_fn or k in flat[:260] for k in ("再审裁定", "再审决定", "再审申请")):
            set_field("stage", "再审", rel_fn, overwrite=True)
        elif "二审" in rel_fn or "终" in (fields.get("case_no") or ""):
            set_field("stage", "二审", rel_fn, overwrite=True)
        elif "执行" in rel_fn or "执" in (fields.get("case_no") or ""):
            set_field("stage", "执行", rel_fn, overwrite=True)
        elif any(k in rel_fn or k in flat[:260] for k in ("民事判决书", "民事裁定书", "起诉状", "传票")):
            set_field("stage", "一审", rel_fn)

        if any(k in rel_fn or k in flat[:300] for k in ("判决书", "裁定书", "调解书", "仲裁裁决书", "和解协议")):
            set_field("status", "已结案", rel_fn)

        # 案号（仅主文书覆盖，避免证据材料里的其他关联判决覆盖本案案号）
        m_no = case_no_re.search(compact[:1200])
        if m_no:
            overwrite_no = "证据" not in rel_fn
            set_field("case_no", _norm_case_no(m_no.group(0)), rel_fn, overwrite=overwrite_no)

        # 审理机关
        m_auth = re.search(r"([^\s，。；：\n（）()]{2,22}(?:高级人民法院|中级人民法院|人民法院|知识产权法院|劳动人事争议仲裁委员会|劳动人事争议仲裁院|仲裁委员会))", compact[:900])
        if m_auth:
            cand_auth = m_auth.group(1)
            if not any(bad in cand_auth for bad in ("提交", "向", "或者", "以及", "规定", "申请")):
                set_field("authority", cand_auth, rel_fn, overwrite=("证据" not in rel_fn))

        # 原告 / 申请人 & 被告 / 被申请人
        m_p = re.search(r"(?:原告|申请人|上诉人|起诉人)(?:[（(][^）)\n]{1,12}[）)])?[：:\s]+([^\n]+)", compact[:1800])
        if m_p:
            p_val = _clean_party(m_p.group(1))
            if p_val and len(p_val) >= 2:
                set_field("plaintiff", p_val, rel_fn, overwrite=("证据" not in rel_fn and "原告" in m_p.group(0)))
        m_d = re.search(r"(?:被告|被申请人|被上诉人)(?:[（(][^）)\n]{1,12}[）)])?[：:\s]+([^\n]+)", compact[:2200])
        if m_d:
            d_val = _clean_party(m_d.group(1))
            if d_val and len(d_val) >= 2:
                set_field("defendant", d_val, rel_fn, overwrite=("证据" not in rel_fn and "被告" in m_d.group(0)))

        # 案由
        m_cause = re.search(r"(?:案由[：:\s]+([^\n。；，]+)|一案，?系([^\n，。；]{2,24}纠纷)|诉[^\n，。；]{2,30}([^\n，。；]{2,20}纠纷)一案)", compact[:2500])
        if m_cause:
            c_val = next((g for g in m_cause.groups() if g), "").strip(" ：:，。；")
            if c_val and len(c_val) <= 30:
                set_field("cause", c_val, rel_fn)

        # 外聘律所
        m_law = re.search(r"委托(?:诉讼)?代理人[：:\s]+[^\n，。；]{1,12}[，,\s]+([^\n，。；]{2,28}?律师事务所(?:[^\n，。；]{0,12}?分所)?)", compact[:2600])
        if m_law:
            set_field("agent", m_law.group(1).strip(), rel_fn)

        # 诉求金额（仅从非制度类的诉讼文书提取）
        if "claim_amount" not in fields and _file_priority(rel_fn) <= 3:
            for m_amt in re.finditer(r"(?:诉讼请求|请求判令|请求|赔偿|支付|金额|标的)[^。\n]{0,40}?(?:人民币)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*(万元|元)", compact):
                amt = _parse_amount(m_amt.group(1), m_amt.group(2))
                if amt:
                    set_field("claim_amount", amt, rel_fn)
                    break

        # 判裁金额
        if "award_amount" not in fields and any(k in compact for k in ("判决如下", "裁决如下", "裁定如下", "协议如下")):
            pos = max(compact.find("判决如下"), compact.find("裁决如下"), compact.find("裁定如下"), compact.find("协议如下"))
            tail = compact[pos:pos + 1200]
            m_aw = re.search(r"(?:赔偿|支付|给付|承担|赔偿原告|支付申请人)[^。\n]{0,36}?(?:人民币)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*(万元|元)", tail)
            if m_aw:
                aw = _parse_amount(m_aw.group(1), m_aw.group(2))
                if aw:
                    set_field("award_amount", aw, rel_fn)

        # 日期提取：开庭 / 结案 / 收案
        m_hear = re.search(r"(?:开庭时间|开庭日期|定于)\s*[：:为]?\s*([^\n，。；]{6,22})", compact)
        if m_hear:
            dt = _norm_cn_date(m_hear.group(1))
            if dt:
                set_field("hearing_date", dt, rel_fn)

        if any(k in rel_fn or k in compact[:300] for k in ("判决书", "裁定书", "调解书", "仲裁裁决书")):
            # 文末落款日期常为裁判/结案日期
            dates = [_norm_cn_date(m.group(0)) for m in re.finditer(r"(?:20\d{2}[年./\-]\d{1,2}[月./\-]\d{1,2}日?|[〇○零一二三四五六七八九]{4}年[一二三四五六七八九十]{1,3}月[〇一二三四五六七八九十]{1,3}日)", compact[-700:])]
            dates = [d for d in dates if d]
            if dates:
                set_field("closed_date", dates[-1], rel_fn)

        if any(k in rel_fn or k in compact[:300] for k in ("受理", "应诉", "立案", "传票", "举证")):
            dates = [_norm_cn_date(m.group(0)) for m in re.finditer(r"(?:20\d{2}[年./\-]\d{1,2}[月./\-]\d{1,2}日?|[〇○零一二三四五六七八九]{4}年[一二三四五六七八九十]{1,3}月[〇一二三四五六七八九十]{1,3}日)", compact[:1500])]
            dates = [d for d in dates if d]
            if dates:
                set_field("received_date", dates[0], rel_fn)

        # 诉讼请求正文节选
        m_cl = re.search(r"(?:诉讼请求|仲裁请求)[：:\s]*\n([\s\S]{10,700}?)(?:\n\s*(?:事实与理由|事实和理由|此致|被申请人|被告)|$)", raw_text)
        if m_cl:
            set_field("claim", re.sub(r"\n{2,}", "\n", m_cl.group(1).strip())[:600], rel_fn)

        # 裁判结果节选
        m_rs = re.search(r"(?:判决如下|裁定如下|裁决如下)[：:\s]*\n([\s\S]{10,700}?)(?:\n\s*(?:如果未按|如不服|本裁定|附[：:]|审判长|审判员|仲裁员)|$)", raw_text)
        if m_rs:
            res_txt = re.sub(r"^\s*-\s*\d+\s*-\s*$", "", m_rs.group(1), flags=re.M)
            res_txt = re.sub(r"\n{2,}", "\n", res_txt).strip()
            if res_txt:
                set_field("result", res_txt[:600], rel_fn)

    # 根据原被告文本自动修正我方诉讼地位
    p_str = fields.get("plaintiff") or ""
    d_str = fields.get("defendant") or ""
    if _OUR_COMPANY_RE.search(p_str) and not _OUR_COMPANY_RE.search(d_str):
        set_field("role", "申请人" if fields.get("case_type") == "仲裁" else "原告", "当事方匹配", overwrite=True)
    elif _OUR_COMPANY_RE.search(d_str) and not _OUR_COMPANY_RE.search(p_str):
        set_field("role", "被申请人" if fields.get("case_type") == "仲裁" else "被告", "当事方匹配", overwrite=True)

    # 若文件夹名带人名且未识别出原被告，兜底劳动仲裁/涉案对象
    if "劳动仲裁" in clean_rel and "plaintiff" not in fields:
        person = re.sub(r"【[^】]*】", "", folder_name).strip()
        if 2 <= len(person) <= 6:
            set_field("plaintiff", person, f"文件夹名称：{folder_name}")
            set_field("cause", "劳动争议", f"目录路径：{clean_rel}")

    if "status" not in fields:
        set_field("status", "进行中", "默认状态")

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
