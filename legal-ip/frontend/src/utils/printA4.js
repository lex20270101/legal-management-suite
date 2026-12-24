import { assetTypeLabel, authState, deadlineKindLabel, formatDate } from '../api/client';

function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function buildWatermarkHtml(operatorName) {
  const op = esc(operatorName || '内部法务人员');
  const day = new Date().toISOString().slice(0, 10);
  const label = `内部保密文件 · 严禁外传`;
  const sub = `${op} · ${day}`;
  return `<div class="confidential-wm" aria-hidden="true">
    <svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">
      <defs>
        <pattern id="wm-grid" width="320" height="220" patternUnits="userSpaceOnUse">
          <g transform="rotate(-26 160 110)" fill="#111827" fill-opacity="0.085" font-family="Microsoft YaHei, PingFang SC, sans-serif" text-anchor="middle">
            <text x="160" y="96" font-size="15" font-weight="700" letter-spacing="1.5">${label}</text>
            <text x="160" y="120" font-size="11.5" font-weight="500">${sub}</text>
          </g>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#wm-grid)" />
    </svg>
  </div>`;
}

export function buildWatermarkStyle() {
  return `
    .confidential-wm {
      position: fixed;
      inset: 0;
      width: 100vw;
      height: 100vh;
      z-index: 9999;
      pointer-events: none;
      overflow: hidden;
    }
    .confidential-wm svg { display: block; width: 100%; height: 100%; }
  `;
}

export function printHtmlViaIframe(html) {
  const iframe = document.createElement('iframe');
  iframe.setAttribute('aria-hidden', 'true');
  iframe.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;opacity:0;pointer-events:none;';
  document.body.appendChild(iframe);

  const cleanup = () => {
    try {
      if (iframe.parentNode) iframe.parentNode.removeChild(iframe);
    } catch {
      // ignore cleanup error
    }
  };

  try {
    const win = iframe.contentWindow;
    const doc = iframe.contentDocument || win?.document;
    if (!win || !doc) {
      cleanup();
      return;
    }
    doc.open();
    doc.write(html);
    doc.close();

    win.onafterprint = () => setTimeout(cleanup, 120);
    setTimeout(() => {
      try {
        win.focus();
        win.print();
      } catch {
        cleanup();
      }
    }, 320);
    setTimeout(cleanup, 60000);
  } catch {
    cleanup();
  }
}

function openPrintWindow(title, bodyHtml, landscape = false) {
  const nowStr = new Date().toLocaleString('zh-CN');
  const opName = authState.user?.display_name || '内部法务人员';
  const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>${esc(title)}</title>
  <style>
    @page { size: A4 ${landscape ? 'landscape' : 'portrait'}; margin: 0; }
    * { box-sizing: border-box; }
    body { font-family: "Microsoft YaHei", "PingFang SC", sans-serif; color: #111111; margin: 0; padding: 13mm 14mm; font-size: 11px; line-height: 1.5; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .head { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1.5px solid #111111; padding-bottom: 6px; margin-bottom: 12px; }
    .head h1 { font-size: 17px; margin: 0; font-weight: 700; }
    .meta { font-size: 10.5px; color: #52525B; }
    table { width: 100%; border-collapse: collapse; font-size: 10.5px; }
    th, td { border: 1px solid #D4D4D8; padding: 5px 7px; text-align: left; vertical-align: middle; }
    th { background: #F4F4F5; font-weight: 600; white-space: nowrap; }
    .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
    .thumb { width: 34px; height: 34px; object-fit: contain; border: 1px solid #E4E4E7; border-radius: 4px; background: #FFF; }
    .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px; }
    .cell { border: 1px solid #D4D4D8; padding: 6px 8px; border-radius: 4px; }
    .cell .lbl { font-size: 10px; color: #71717A; }
    .cell .val { font-size: 11.5px; font-weight: 600; margin-top: 2px; word-break: break-all; }
    .sec { margin-top: 12px; }
    .sec h2 { font-size: 12.5px; border-left: 3px solid #111111; padding-left: 6px; margin: 0 0 6px; }
    .box { border: 1px solid #D4D4D8; padding: 8px 10px; border-radius: 4px; white-space: pre-wrap; background: #FAFAFA; }
    .foot { margin-top: 14px; font-size: 10px; color: #71717A; text-align: right; }
    ${buildWatermarkStyle()}
  </style>
</head>
<body>
  ${buildWatermarkHtml(opName)}
  ${bodyHtml}
  <div class="foot">内部保密文件 · 严禁外传 · 打印人：${esc(opName)} · ${esc(nowStr)} · 知识产权管理系统</div>
</body>
</html>`;
  printHtmlViaIframe(html);
}

export function printAssetsListA4(rows = [], filterLabel = '当前权利台账') {
  const trs = rows.map((r, idx) => `
    <tr>
      <td class="num">${idx + 1}</td>
      <td>${r.image_url ? `<img class="thumb" src="${esc(r.image_url)}" />` : '—'}</td>
      <td><strong>${esc(r.name || '未命名')}</strong><br/><span style="color:#52525B">${esc(assetTypeLabel(r.type))}${r.tm_class ? ` · 第${r.tm_class}类` : ''}</span></td>
      <td class="num">${esc(r.reg_no || '—')}</td>
      <td>${esc(r.owner || r.applicant || '—')}<br/><span style="color:#52525B">${esc(r.region || '中国大陆')}</span></td>
      <td>${esc(r.agency || r.patent_type || '—')}</td>
      <td>${esc(r.status || '—')}</td>
      <td class="num">申:${esc(formatDate(r.apply_date))}<br/>止:${esc(formatDate(r.expire_date))}</td>
    </tr>
  `).join('');

  openPrintWindow(
    '知识产权权利台账',
    `<div class="head"><h1>知识产权权利台账</h1><div class="meta">${esc(filterLabel)} · 共 ${rows.length} 件</div></div>
     <table>
       <thead><tr><th>#</th><th>图样</th><th>名称 / 类别</th><th>注册/申请号</th><th>权利人 / 法域</th><th>代理/类型</th><th>状态</th><th>申请 / 有效截止</th></tr></thead>
       <tbody>${trs}</tbody>
     </table>`,
    true
  );
}

export function printAssetDossierA4(detail) {
  const a = detail?.asset;
  if (!a) return;
  const fields = [
    ['权利类型', assetTypeLabel(a.type)],
    ['法律状态', a.status || '—'],
    ['注册 / 申请号', a.reg_no || '—'],
    ['类别', a.tm_class ? `第 ${a.tm_class} 类 ${a.tm_class_label || ''}` : '—'],
    ['权利人', a.owner || a.applicant || '—'],
    ['法域地区', a.region || '中国大陆'],
    ['申请日期', formatDate(a.apply_date)],
    ['核准 / 授权日', formatDate(a.reg_date || a.grant_date)],
    ['有效截止日', formatDate(a.expire_date)],
    ['代理机构', a.agency || '—'],
    ['证书编号', a.certificate || '—'],
    ['撒三满三年风险', a.nonuse_risk ? '是' : '否'],
  ];
  const cells = fields.map(([k, v]) => `<div class="cell"><div class="lbl">${esc(k)}</div><div class="val">${esc(v)}</div></div>`).join('');
  const procs = (detail.procedures || []).map((p) => `<tr><td>${esc(p.kind)}</td><td>${esc(p.status)}</td><td>${esc(p.result || '—')}</td><td class="num">${esc(formatDate(p.filing_date))}</td></tr>`).join('');
  const notes = (detail.notes || []).map((n) => `<tr><td>${esc(n.author || '—')}</td><td>${esc(n.content)}</td><td class="num">${esc(formatDate(n.created_at))}</td></tr>`).join('');
  const dls = (detail.deadlines || []).map((d) => `<tr><td>${esc(deadlineKindLabel(d.kind))}</td><td class="num">${esc(formatDate(d.date))}</td><td class="num">${d.days_left} 天</td></tr>`).join('');

  openPrintWindow(
    `知识产权档案 - ${a.name || a.id}`,
    `<div class="head"><h1>知识产权档案：${esc(a.name || a.id)}</h1><div class="meta">${esc(a.reg_no || '无注册号')} · ${esc(a.owner || '—')}</div></div>
     ${a.image_url ? `<div style="margin-bottom:10px;"><img src="${esc(a.image_url)}" style="max-height:74px;border:1px solid #D4D4D8;padding:4px;border-radius:6px;" /></div>` : ''}
     <div class="grid">${cells}</div>
     ${(a.goods || a.goods_services) ? `<div class="sec"><h2>核准商品 / 服务项</h2><div class="box">${esc(a.goods || a.goods_services)}</div></div>` : ''}
     ${dls ? `<div class="sec"><h2>关联期限节点</h2><table><thead><tr><th>官期类别</th><th class="num">到期日</th><th class="num">剩余</th></tr></thead><tbody>${dls}</tbody></table></div>` : ''}
     ${procs ? `<div class="sec"><h2>官方程序记录</h2><table><thead><tr><th>程序类型</th><th>状态</th><th>结果</th><th class="num">提交日</th></tr></thead><tbody>${procs}</tbody></table></div>` : ''}
     ${notes ? `<div class="sec"><h2>备注纪要</h2><table><thead><tr><th>记录人</th><th>内容</th><th class="num">时间</th></tr></thead><tbody>${notes}</tbody></table></div>` : ''}`,
    false
  );
}

export function printTableA4({ title = '清单打印', subtitle = '', headers = [], rows = [], landscape = true, footerNote = '' } = {}) {
  const ths = headers.map((h) => `<th>${esc(h)}</th>`).join('');
  const trs = rows.length
    ? rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c ?? '—')}</td>`).join('')}</tr>`).join('')
    : `<tr><td colspan="${Math.max(1, headers.length)}" style="text-align:center;color:#71717A;padding:16px;">暂无记录</td></tr>`;
  const noteHtml = footerNote ? `<div class="sec"><div class="box">${esc(footerNote)}</div></div>` : '';
  openPrintWindow(
    title,
    `<div class="head"><h1>${esc(title)}</h1><div class="meta">${esc(subtitle || `共 ${rows.length} 条记录`)}</div></div>
     <table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>${noteHtml}`,
    landscape
  );
}

export function printSectionsA4({ title = '报告打印', subtitle = '', kpis = [], sections = [], tables = [], landscape = false } = {}) {
  const kpiHtml = kpis.length
    ? `<div class="grid">${kpis.map(([k, v]) => `<div class="cell"><div class="lbl">${esc(k)}</div><div class="val">${esc(v ?? '—')}</div></div>`).join('')}</div>`
    : '';
  const secHtml = sections
    .map((s) => `<div class="sec"><h2>${esc(s.title)}</h2><div class="box">${esc(s.content || '—')}</div></div>`)
    .join('');
  const tblHtml = tables
    .map((t) => {
      const ths = (t.headers || []).map((h) => `<th>${esc(h)}</th>`).join('');
      const trs = (t.rows || []).length
        ? t.rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c ?? '—')}</td>`).join('')}</tr>`).join('')
        : `<tr><td colspan="${Math.max(1, (t.headers || []).length)}" style="text-align:center;color:#71717A;padding:10px;">暂无数据</td></tr>`;
      return `<div class="sec"><h2>${esc(t.title || '明细')}</h2><table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`;
    })
    .join('');
  openPrintWindow(
    title,
    `<div class="head"><h1>${esc(title)}</h1><div class="meta">${esc(subtitle)}</div></div>${kpiHtml}${secHtml}${tblHtml}`,
    landscape
  );
}
