import { authState, formatAmount, formatDate } from '../api/client';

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
    }, 280);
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
    th, td { border: 1px solid #D4D4D8; padding: 5px 7px; text-align: left; vertical-align: top; }
    th { background: #F4F4F5; font-weight: 600; white-space: nowrap; }
    .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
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
  <div class="foot">内部保密文件 · 严禁外传 · 打印人：${esc(opName)} · ${esc(nowStr)} · 诉讼案件管理系统</div>
</body>
</html>`;
  printHtmlViaIframe(html);
}

export function printCasesListA4(rows = [], filterLabel = '当前台账') {
  const trs = rows.map((c, idx) => `
    <tr>
      <td class="num">${idx + 1}</td>
      <td>${esc(c.case_no || `#${c.legacy_no || c.id}`)}<br/><span style="color:#52525B">${esc(c.cause || '—')}</span></td>
      <td>${esc(c.case_type || '—')}<br/><span style="color:#52525B">${esc(c.stage || '—')}</span></td>
      <td>${esc(c.plaintiff || '—')} vs ${esc(c.defendant || '—')}</td>
      <td>${esc(c.authority || '—')}<br/><span style="color:#52525B">${esc(c.dept || '')}</span></td>
      <td class="num">${esc(formatAmount(c.claim_amount))}<br/>判:${esc(formatAmount(c.award_amount))}</td>
      <td>${esc(c.owner || '未指派')}</td>
      <td>${esc(c.status || '进行中')}</td>
      <td class="num">收:${esc(formatDate(c.received_date))}<br/>庭:${esc(formatDate(c.hearing_date))}</td>
    </tr>
  `).join('');

  openPrintWindow(
    '诉讼案件台账',
    `<div class="head"><h1>诉讼案件台账</h1><div class="meta">${esc(filterLabel)} · 共 ${rows.length} 条</div></div>
     <table>
       <thead><tr><th>#</th><th>案号 / 案由</th><th>类型 / 程序</th><th>当事人</th><th>审理机关 / 部门</th><th>标的 / 判裁</th><th>承办人</th><th>状态</th><th>收案 / 开庭</th></tr></thead>
       <tbody>${trs}</tbody>
     </table>`,
    true
  );
}

export function printCaseDossierA4(detail) {
  if (!detail) return;
  const fields = [
    ['案件类型', detail.case_type || '—'],
    ['审理程序', detail.stage || '—'],
    ['案件状态', detail.status || '进行中'],
    ['案号', detail.case_no || '—'],
    ['案由', detail.cause || '—'],
    ['我方地位', detail.role || '—'],
    ['审理机关', detail.authority || '—'],
    ['所属部门', detail.dept || '—'],
    ['承办人', detail.owner || '未指派'],
    ['诉求标的', formatAmount(detail.claim_amount, 'yuan')],
    ['判裁金额', formatAmount(detail.award_amount, 'yuan')],
    ['收案 / 开庭 / 结案', `${formatDate(detail.received_date)} / ${formatDate(detail.hearing_date)} / ${formatDate(detail.closed_date)}`],
  ];
  const cells = fields.map(([k, v]) => `<div class="cell"><div class="lbl">${esc(k)}</div><div class="val">${esc(v)}</div></div>`).join('');
  const tasks = (detail.tasks || []).map((t) => `<tr><td>${esc(t.title)}</td><td>${esc(t.status)}</td><td class="num">${esc(formatDate(t.due_date))}</td></tr>`).join('');
  const notes = (detail.notes || []).map((n) => `<tr><td>${esc(n.author || '—')}</td><td>${esc(n.content)}</td><td class="num">${esc(formatDate(n.created_at))}</td></tr>`).join('');

  openPrintWindow(
    `案件卷宗 - ${detail.case_no || detail.id}`,
    `<div class="head"><h1>案件卷宗档案：${esc(detail.case_no || `序号 #${detail.legacy_no || detail.id}`)}</h1><div class="meta">${esc(detail.plaintiff || '—')} vs ${esc(detail.defendant || '—')}</div></div>
     <div class="grid">${cells}</div>
     ${detail.claim ? `<div class="sec"><h2>诉讼请求</h2><div class="box">${esc(detail.claim)}</div></div>` : ''}
     ${detail.result ? `<div class="sec"><h2>裁判结果</h2><div class="box">${esc(detail.result)}</div></div>` : ''}
     ${detail.remark ? `<div class="sec"><h2>备注说明</h2><div class="box">${esc(detail.remark)}</div></div>` : ''}
     ${tasks ? `<div class="sec"><h2>办案待办</h2><table><thead><tr><th>事项</th><th>状态</th><th class="num">截止日</th></tr></thead><tbody>${tasks}</tbody></table></div>` : ''}
     ${notes ? `<div class="sec"><h2>进展纪要</h2><table><thead><tr><th>记录人</th><th>内容</th><th class="num">时间</th></tr></thead><tbody>${notes}</tbody></table></div>` : ''}`,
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
