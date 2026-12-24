import { authState, formatAmount } from '../api/client';
import { buildWatermarkHtml, buildWatermarkStyle, printHtmlViaIframe } from './printA4';

function filterSummary(filters = {}) {
  const parts = [];
  if (filters.year) parts.push(`${filters.year}年`);
  if (filters.status) parts.push(`状态:${filters.status}`);
  if (filters.dept) parts.push(`部门:${filters.dept}`);
  if (filters.type) parts.push(`类型:${filters.type}`);
  if (filters.role) parts.push(`地位:${filters.role}`);
  return parts.length ? parts.join(' · ') : '全量案件';
}

export async function exportCasePptReport(stats, filters = {}, chartImages = {}) {
  if (!stats) return;
  const { default: PptxGenJS } = await import('pptxgenjs');
  const pptx = new PptxGenJS();
  const operatorName = authState.user?.display_name || '内部法务人员';
  pptx.layout = 'LAYOUT_16x9';
  pptx.author = operatorName;
  pptx.company = '示例科技有限公司';
  pptx.subject = '内部保密文件 · 严禁外传';
  pptx.title = '诉讼案件统计分析汇报';

  const INK = '18181B';
  const MUTED = '71717A';
  const BORDER = 'E4E4E7';
  const BG = 'F6F7F8';
  const ACCENT = '2563EB';
  const scope = filterSummary(filters);
  const nowStr = new Date().toLocaleDateString('zh-CN');
  const confidentialFooter = `内部保密文件 · 严禁外传 · 导出人：${operatorName} · ${nowStr}`;

  const addHeader = (slide, title, pageNo) => {
    slide.background = { color: 'FFFFFF' };
    slide.addText(title, { x: 0.55, y: 0.35, w: 9, h: 0.42, fontSize: 20, bold: true, color: INK, fontFace: 'Microsoft YaHei' });
    slide.addText(`${scope}  |  ${nowStr}  |  ${pageNo}/6`, { x: 7.2, y: 0.42, w: 5.5, h: 0.28, align: 'right', fontSize: 10, color: MUTED, fontFace: 'Microsoft YaHei' });
    slide.addShape(pptx.ShapeType.line, { x: 0.55, y: 0.85, w: 12.23, h: 0, line: { color: BORDER, width: 1 } });
    slide.addText(confidentialFooter, { x: 0.55, y: 7.1, w: 12.23, h: 0.25, fontSize: 9, color: MUTED, fontFace: 'Microsoft YaHei' });
  };

  // Slide 1: Cover
  const s1 = pptx.addSlide();
  s1.background = { color: BG };
  s1.addShape(pptx.ShapeType.roundRect, { x: 0.7, y: 0.9, w: 11.9, h: 5.7, fill: { color: 'FFFFFF' }, line: { color: BORDER, width: 1 }, rectRadius: 0.14 });
  s1.addText('诉讼案件统计分析报告', { x: 1.3, y: 2.1, w: 10.7, h: 0.8, fontSize: 32, bold: true, color: INK, fontFace: 'Microsoft YaHei' });
  s1.addText(`统计口径：${scope}    生成日期：${nowStr}    导出人：${operatorName}`, { x: 1.3, y: 3.05, w: 10.7, h: 0.4, fontSize: 14, color: MUTED, fontFace: 'Microsoft YaHei' });
  s1.addText(confidentialFooter, { x: 0.7, y: 6.95, w: 11.9, h: 0.28, align: 'center', fontSize: 9.5, color: MUTED, fontFace: 'Microsoft YaHei' });
  const coverCards = [
    { k: '案件总数', v: `${stats.total || 0} 案` },
    { k: '在办案件', v: `${stats.active_count || 0} 案` },
    { k: '总体结案率', v: `${Math.round((stats.close_rate || 0) * 100)}%` },
    { k: '在办标的额', v: formatAmount(stats.amounts?.active?.claim) },
  ];
  coverCards.forEach((c, idx) => {
    const cx = 1.3 + idx * 2.75;
    s1.addShape(pptx.ShapeType.roundRect, { x: cx, y: 4.1, w: 2.5, h: 1.4, fill: { color: BG }, line: { color: BORDER, width: 1 }, rectRadius: 0.1 });
    s1.addText(c.k, { x: cx + 0.2, y: 4.3, w: 2.1, h: 0.3, fontSize: 11, color: MUTED, fontFace: 'Microsoft YaHei' });
    s1.addText(c.v, { x: cx + 0.2, y: 4.72, w: 2.1, h: 0.5, fontSize: 20, bold: true, color: INK, fontFace: 'Microsoft YaHei' });
  });

  // Slide 2: Overview & Trend
  const s2 = pptx.addSlide();
  addHeader(s2, '一、收结案规模与年度趋势', 2);
  if (chartImages.trend) {
    s2.addImage({ data: chartImages.trend, x: 0.55, y: 1.05, w: 7.5, h: 4.3 });
  }
  const overviewRows = [
    [{ text: '指标', options: { bold: true, fill: { color: BG } } }, { text: '数值', options: { bold: true, fill: { color: BG } } }],
    ['案件总量 / 程序数', `${stats.total || 0} 案 / ${stats.procs || 0} 程序`],
    ['今年新增立案', `${stats.this_year_new || 0} 案`],
    ['总体结案率', `${Math.round((stats.close_rate || 0) * 100)}% (${stats.closed_count || 0} 案)`],
    ['结案中位周期', `${stats.duration?.median ?? '—'} 天 (P90 ${stats.duration?.p90 ?? '—'} 天)`],
    ['14日内开庭 / 超期未结', `${stats.hearing_14d || 0} 场 / ${(stats.overdue || []).length} 案`],
  ];
  s2.addTable(overviewRows, { x: 8.25, y: 1.15, w: 4.5, fontSize: 11, color: INK, border: { color: BORDER, pt: 0.75 }, rowH: 0.52, fontFace: 'Microsoft YaHei' });

  // Slide 3: Claim & Award
  const s3 = pptx.addSlide();
  addHeader(s3, '二、诉讼标的与判裁赔付对比', 3);
  if (chartImages.amount) {
    s3.addImage({ data: chartImages.amount, x: 0.55, y: 1.05, w: 6.2, h: 4.3 });
  }
  const def = stats.outcome?.def || {};
  const off = stats.outcome?.off || {};
  const roleRows = [
    [
      { text: '我方地位维度', options: { bold: true, fill: { color: BG } } },
      { text: '案件数', options: { bold: true, fill: { color: BG } } },
      { text: '诉求标的', options: { bold: true, fill: { color: BG } } },
      { text: '判裁金额', options: { bold: true, fill: { color: BG } } },
    ],
    ['我方应诉（被告/被申请）', `${def.n || 0}`, formatAmount(def.claim), formatAmount(def.award)],
    ['我方主动（原告/申请）', `${off.n || 0}`, formatAmount(off.claim), formatAmount(off.award)],
    ['全量（不含剔除大额）', `${stats.amounts?.overall?.n || 0}`, formatAmount(stats.amounts?.overall?.claim), formatAmount(stats.amounts?.overall?.award)],
    ['其中在办案件', `${stats.amounts?.active?.n || 0}`, formatAmount(stats.amounts?.active?.claim), formatAmount(stats.amounts?.active?.award)],
  ];
  s3.addTable(roleRows, { x: 6.95, y: 1.15, w: 5.8, fontSize: 10.5, color: INK, border: { color: BORDER, pt: 0.75 }, rowH: 0.55, fontFace: 'Microsoft YaHei' });

  // Slide 4: Duration & Backlog
  const s4 = pptx.addSlide();
  addHeader(s4, '三、审理周期与在办案龄分布', 4);
  if (chartImages.duration) {
    s4.addImage({ data: chartImages.duration, x: 0.55, y: 1.1, w: 12.2, h: 4.4 });
  } else {
    s4.addText(`平均周期：${stats.duration?.avg ?? '—'} 天  |  中位周期：${stats.duration?.median ?? '—'} 天  |  超1年在办：${stats.active_age?.over365 || 0} 案`, {
      x: 0.7, y: 1.4, w: 11.5, h: 0.6, fontSize: 14, color: INK, fontFace: 'Microsoft YaHei',
    });
  }

  // Slide 5: Owner & Dept Workload
  const s5 = pptx.addSlide();
  addHeader(s5, '四、承办人及业务部门负荷', 5);
  const owners = (stats.owner_metrics || []).slice(0, 8);
  const oTable = [
    [
      { text: '承办人', options: { bold: true, fill: { color: BG } } },
      { text: '总案数', options: { bold: true, fill: { color: BG } } },
      { text: '在办', options: { bold: true, fill: { color: BG } } },
      { text: '结案率', options: { bold: true, fill: { color: BG } } },
      { text: '超期', options: { bold: true, fill: { color: BG } } },
      { text: '标的规模', options: { bold: true, fill: { color: BG } } },
    ],
    ...owners.map((o) => [
      o.k,
      `${o.n}`,
      `${o.active}`,
      o.close_rate != null ? `${Math.round(o.close_rate * 100)}%` : '—',
      `${o.overdue}`,
      formatAmount(o.claim),
    ]),
  ];
  s5.addTable(oTable, { x: 0.55, y: 1.15, w: 12.2, fontSize: 10.5, color: INK, border: { color: BORDER, pt: 0.75 }, rowH: 0.48, fontFace: 'Microsoft YaHei' });

  // Slide 6: Courts & Risk
  const s6 = pptx.addSlide();
  addHeader(s6, '五、管辖法院分布与近期风险提示', 6);
  const courts = (stats.by_court || []).slice(0, 6);
  const cTable = [
    [{ text: '审理机关/仲裁委', options: { bold: true, fill: { color: BG } } }, { text: '案件数', options: { bold: true, fill: { color: BG } } }],
    ...courts.map((c) => [c.k, `${c.n}`]),
  ];
  s6.addTable(cTable, { x: 0.55, y: 1.15, w: 6.0, fontSize: 10.5, color: INK, border: { color: BORDER, pt: 0.75 }, rowH: 0.48, fontFace: 'Microsoft YaHei' });

  const overList = (stats.overdue || []).slice(0, 6);
  const oListTable = [
    [{ text: '超期未结重点案件', options: { bold: true, fill: { color: BG } } }, { text: '开庭日', options: { bold: true, fill: { color: BG } } }, { text: '承办人', options: { bold: true, fill: { color: BG } } }],
    ...(overList.length ? overList.map((o) => [o.case_no || `序号#${o.id}`, o.hearing_date || '—', o.owner || '未指派']) : [['暂无超期未结案件', '—', '—']]),
  ];
  s6.addTable(oListTable, { x: 6.8, y: 1.15, w: 5.95, fontSize: 10.5, color: INK, border: { color: BORDER, pt: 0.75 }, rowH: 0.48, fontFace: 'Microsoft YaHei' });

  s6.addText(`注：均已自动应用剔除超大额标记（已剔除 ${stats.amounts?.excluded_count || 0} 案）。`, { x: 0.55, y: 6.5, w: 12, h: 0.3, fontSize: 10, color: ACCENT, fontFace: 'Microsoft YaHei' });

  await pptx.writeFile({ fileName: `诉讼案件统计报告_${nowStr.replace(/\//g, '-')}.pptx` });
}

export function exportCasePdfReport(stats, filters = {}, chartImages = {}) {
  if (!stats) return;
  const scope = filterSummary(filters);
  const nowStr = new Date().toLocaleDateString('zh-CN');
  const owners = (stats.owner_metrics || []).slice(0, 12);
  const types = (stats.type_metrics || []).slice(0, 10);

  const imgBlock = (src, title) =>
    src ? `<div class="chart-box"><h3>${title}</h3><img src="${src}" /></div>` : '';

  const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>诉讼案件统计报告</title>
  <style>
    @page { size: A4; margin: 0; }
    * { box-sizing: border-box; }
    body { font-family: "Microsoft YaHei", "PingFang SC", sans-serif; color: #18181B; margin: 0; padding: 14mm 15mm; font-size: 12px; line-height: 1.5; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    h1 { font-size: 20px; margin: 0 0 4px; }
    .meta { color: #71717A; font-size: 11px; margin-bottom: 14px; border-bottom: 1px solid #E4E4E7; padding-bottom: 8px; }
    .grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }
    .kpi { border: 1px solid #E4E4E7; border-radius: 10px; padding: 10px 12px; background: #FAFAFA; }
    .kpi .k { font-size: 11px; color: #71717A; }
    .kpi .v { font-size: 18px; font-weight: 700; margin-top: 4px; }
    .chart-box { margin-bottom: 14px; border: 1px solid #E4E4E7; border-radius: 10px; padding: 10px; page-break-inside: avoid; }
    .chart-box h3 { margin: 0 0 8px; font-size: 13px; }
    .chart-box img { width: 100%; max-height: 240px; object-fit: contain; }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; margin-bottom: 16px; font-size: 11px; page-break-inside: avoid; }
    th, td { border-bottom: 1px solid #E4E4E7; padding: 6px 8px; text-align: left; }
    th { background: #F4F4F5; font-weight: 600; }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    ${buildWatermarkStyle()}
  </style>
</head>
<body>
  ${buildWatermarkHtml(authState.user?.display_name)}
  <h1>诉讼案件统计报告</h1>
  <div class="meta">统计口径：${scope} · 导出人：${authState.user?.display_name || '内部法务人员'} · 生成时间：${nowStr} · 内部保密文件 严禁外传</div>

  <div class="grid4">
    <div class="kpi"><div class="k">案件总量</div><div class="v">${stats.total || 0} 案</div></div>
    <div class="kpi"><div class="k">在办案件</div><div class="v">${stats.active_count || 0} 案</div></div>
    <div class="kpi"><div class="k">总体结案率</div><div class="v">${Math.round((stats.close_rate || 0) * 100)}%</div></div>
    <div class="kpi"><div class="k">在办标的额</div><div class="v">${formatAmount(stats.amounts?.active?.claim)}</div></div>
  </div>

  ${imgBlock(chartImages.trend, '收结案趋势')}
  ${imgBlock(chartImages.amount, '诉讼标的与赔付分析')}
  ${imgBlock(chartImages.duration, '审理周期与积案结构')}

  <h3>案件类型明细</h3>
  <table>
    <thead><tr><th>案件类型</th><th class="num">总数</th><th class="num">在办</th><th class="num">已结</th><th class="num">诉求标的</th><th class="num">判裁金额</th><th class="num">中位周期</th></tr></thead>
    <tbody>
      ${types.map((t) => `<tr><td>${t.k}</td><td class="num">${t.n}</td><td class="num">${t.active}</td><td class="num">${t.closed}</td><td class="num">${formatAmount(t.claim)}</td><td class="num">${formatAmount(t.award)}</td><td class="num">${t.median_days ?? '—'} 天</td></tr>`).join('')}
    </tbody>
  </table>

  <h3>承办人工作负荷</h3>
  <table>
    <thead><tr><th>承办人</th><th class="num">总案数</th><th class="num">在办</th><th class="num">结案率</th><th class="num">超期</th><th class="num">诉求标的</th></tr></thead>
    <tbody>
      ${owners.map((o) => `<tr><td>${o.k}</td><td class="num">${o.n}</td><td class="num">${o.active}</td><td class="num">${o.close_rate != null ? Math.round(o.close_rate * 100) + '%' : '—'}</td><td class="num">${o.overdue}</td><td class="num">${formatAmount(o.claim)}</td></tr>`).join('')}
    </tbody>
  </table>
</body>
</html>`;

  printHtmlViaIframe(html);
}
