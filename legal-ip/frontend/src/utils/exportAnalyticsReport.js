import { authState, deadlineKindLabel, formatDate } from '../api/client';

const FONT_CN = 'Microsoft YaHei';

function formatMoney(v) {
  return Number(v || 0).toLocaleString('zh-CN', { maximumFractionDigits: 0 });
}

function todayStamp() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return {
    ymd: `${y}${m}${day}`,
    cn: `${y} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`,
  };
}

export function buildExecutiveInsights(stats, deadlines = []) {
  const total = Number(stats?.total || 0);
  const validTm = Number(stats?.valid_trademarks || 0);
  const tmPct = total ? Math.round((validTm / total) * 100) : 0;
  const exp180 = Number(stats?.expiring?.d180 || 0);
  const overdue = Number(stats?.expiring?.overdue || 0);
  const topOwner = stats?.by_owner?.[0];
  const topOwnerPct = total && topOwner ? Math.round((topOwner.count / total) * 100) : 0;
  const nonuse = Number(stats?.nonuse_risk || 0);
  const unrecorded = Number(stats?.licenses?.unrecorded || 0);
  const activeProc = Number(stats?.procedures?.active || 0);

  return [
    {
      title: '核心确权结构',
      body: `集团当前纳管知识产权共 ${total} 件，其中有效注册商标 ${validTm} 件（占总资产 ${tmPct}%），在途官方程序 ${activeProc} 件。`,
    },
    {
      title: '主体集中度',
      body: topOwner
        ? `第一权利主体「${topOwner.name}」持有 ${topOwner.count} 件（占比 ${topOwnerPct}%），建议结合集团架构持续核对跨主体授权与使用规范。`
        : '各权利主体分布均衡，建议定期核对商标使用主体与注册主体一致性。',
    },
    {
      title: '近期合规风险',
      body: `180 天内到期官期 ${exp180} 件${overdue ? `（含已逾期 ${overdue} 件）` : ''}；注册满 3 年撤三潜在风险 ${nonuse} 件，商标许可待备案 ${unrecorded} 件。`,
    },
  ];
}

async function fetchBrandIconDataUrl() {
  try {
    const res = await fetch('/brand-icon.png');
    if (!res.ok) return null;
    const blob = await res.blob();
    return await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(typeof reader.result === 'string' ? reader.result : null);
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

function addSlideHeader(slide, pptx, pageNum, totalPages, title, subtitle, footerText) {
  slide.background = { color: 'FFFFFF' };
  slide.addShape(pptx.ShapeType.ellipse, {
    x: 0.65,
    y: 0.44,
    w: 0.1,
    h: 0.1,
    fill: { color: '007AFF' },
    line: { color: '007AFF', width: 0 },
  });
  slide.addText(`0${pageNum}`, {
    x: 0.82,
    y: 0.34,
    w: 0.6,
    h: 0.3,
    fontFace: FONT_CN,
    fontSize: 10,
    bold: true,
    color: '8E8E93',
  });
  slide.addText(title, {
    x: 0.65,
    y: 0.64,
    w: 9.5,
    h: 0.48,
    fontFace: FONT_CN,
    fontSize: 22,
    bold: true,
    color: '111111',
  });
  if (subtitle) {
    slide.addText(subtitle, {
      x: 0.65,
      y: 1.1,
      w: 10.5,
      h: 0.3,
      fontFace: FONT_CN,
      fontSize: 11,
      color: '6E6E73',
    });
  }
  slide.addShape(pptx.ShapeType.line, {
    x: 0.65,
    y: 1.46,
    w: 12.03,
    h: 0,
    line: { color: 'E5E7EB', width: 0.75 },
  });
  slide.addText(footerText || '内部保密文件 · 严禁外传', {
    x: 0.65,
    y: 7.06,
    w: 9.6,
    h: 0.28,
    fontFace: FONT_CN,
    fontSize: 9,
    color: '8E8E93',
  });
  slide.addText(`${pageNum} / ${totalPages}`, {
    x: 11.4,
    y: 7.06,
    w: 1.28,
    h: 0.28,
    align: 'right',
    fontFace: FONT_CN,
    fontSize: 9,
    color: '8E8E93',
  });
}

export async function exportAnalyticsPptx({ stats, deadlines = [], chartImages = {} }) {
  const { default: PptxGenJS } = await import('pptxgenjs');
  const pptx = new PptxGenJS();
  const operatorName = authState.user?.display_name || '内部法务人员';
  pptx.layout = 'LAYOUT_WIDE';
  pptx.author = operatorName;
  pptx.company = '示例科技有限公司';
  pptx.title = '知识产权资产与风控数据分析报告';
  pptx.subject = '内部保密文件 · 严禁外传';

  const TOTAL_PAGES = 6;
  const stamp = todayStamp();
  const footerText = `内部保密文件 · 严禁外传 · 导出人：${operatorName} · ${stamp.cn}`;
  const iconData = await fetchBrandIconDataUrl();
  const insights = buildExecutiveInsights(stats, deadlines);
  const total = Number(stats?.total || 0);
  const validTm = Number(stats?.valid_trademarks || 0);
  const tmPct = total ? Math.round((validTm / total) * 100) : 0;
  const expTotal = Number(stats?.expiring?.d180 || 0) + Number(stats?.expiring?.overdue || 0);
  const feesTotal = formatMoney(stats?.fees_total);

  // Slide 1: Cover
  const s1 = pptx.addSlide();
  s1.background = { color: 'FFFFFF' };
  s1.addShape(pptx.ShapeType.rect, {
    x: 0,
    y: 0,
    w: 0.14,
    h: 7.5,
    fill: { color: '111111' },
    line: { color: '111111', width: 0 },
  });

  if (iconData) {
    s1.addImage({ data: iconData, x: 0.9, y: 1.05, w: 0.72, h: 0.72 });
  }
  s1.addText('示例集团集团法务部', {
    x: iconData ? 1.78 : 0.9,
    y: 1.22,
    w: 5.5,
    h: 0.4,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '6E6E73',
  });

  s1.addText('知识产权资产与风控\n数据分析报告', {
    x: 0.9,
    y: 2.15,
    w: 10.5,
    h: 1.65,
    fontFace: FONT_CN,
    fontSize: 36,
    bold: true,
    color: '111111',
    lineSpacingMultiple: 1.2,
  });

  s1.addText(`统计基准日：${stamp.cn}  ·  导出人：${operatorName}  ·  内部保密文件 严禁外传`, {
    x: 0.9,
    y: 4.05,
    w: 10.0,
    h: 0.38,
    fontFace: FONT_CN,
    fontSize: 12.5,
    color: '6E6E73',
  });

  s1.addShape(pptx.ShapeType.roundRect, {
    x: 0.9,
    y: 5.05,
    w: 11.53,
    h: 1.45,
    rectRadius: 0.14,
    fill: { color: 'F5F5F7' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s1.addText('核心概览', {
    x: 1.2,
    y: 5.24,
    w: 2.0,
    h: 0.3,
    fontFace: FONT_CN,
    fontSize: 11,
    bold: true,
    color: '007AFF',
  });
  s1.addText(
    `当前纳管知识产权共 ${total} 件，其中有效注册商标 ${validTm} 件（占比 ${tmPct}%）；未来 180 天内到期及逾期预警共 ${expTotal} 件；在途官方程序 ${stats?.procedures?.active ?? 0} 件，累计官费及代理费 ¥${feesTotal}。`,
    {
      x: 1.2,
      y: 5.58,
      w: 10.9,
      h: 0.72,
      fontFace: FONT_CN,
      fontSize: 13.5,
      color: '1D1D1F',
      lineSpacingMultiple: 1.35,
    }
  );

  // Slide 2: Executive KPIs + Management Insights
  const s2 = pptx.addSlide();
  addSlideHeader(s2, pptx, 2, TOTAL_PAGES, '执行摘要与核心指标', '实时汇总集团知识产权资产规模、确权效率与关键风控状态', footerText);

  const kpis = [
    { idx: '01', label: '纳管知识产权总量', val: `${total}`, sub: `${Object.keys(stats?.by_type || {}).length} 类资产覆盖`, dot: '111111' },
    { idx: '02', label: '有效注册商标', val: `${validTm}`, sub: `占总量 ${tmPct}%`, dot: '007AFF' },
    { idx: '03', label: '180 天内到期预警', val: `${expTotal}`, sub: stats?.expiring?.overdue ? `含逾期 ${stats.expiring.overdue} 件` : '当前暂无逾期', dot: 'FF9500' },
    { idx: '04', label: '在途程序 / 累计费用', val: `${stats?.procedures?.active ?? 0} 件`, sub: `累计费用 ¥${feesTotal}`, dot: '34C759' },
  ];

  kpis.forEach((k, idx) => {
    const x = 0.65 + idx * 3.08;
    s2.addShape(pptx.ShapeType.roundRect, {
      x,
      y: 1.75,
      w: 2.86,
      h: 1.95,
      rectRadius: 0.14,
      fill: { color: 'F9FAFB' },
      line: { color: 'E5E7EB', width: 0.75 },
    });
    s2.addShape(pptx.ShapeType.ellipse, {
      x: x + 0.22,
      y: 2.02,
      w: 0.09,
      h: 0.09,
      fill: { color: k.dot },
      line: { color: k.dot, width: 0 },
    });
    s2.addText(k.idx, {
      x: x + 0.36,
      y: 1.92,
      w: 0.6,
      h: 0.28,
      fontFace: FONT_CN,
      fontSize: 9.5,
      bold: true,
      color: '8E8E93',
    });
    s2.addText(k.val, {
      x: x + 0.22,
      y: 2.34,
      w: 2.42,
      h: 0.6,
      fontFace: FONT_CN,
      fontSize: 28,
      bold: true,
      color: '111111',
    });
    s2.addText(k.label, {
      x: x + 0.22,
      y: 3.02,
      w: 2.42,
      h: 0.28,
      fontFace: FONT_CN,
      fontSize: 11.5,
      bold: true,
      color: '374151',
    });
    s2.addText(k.sub, {
      x: x + 0.22,
      y: 3.3,
      w: 2.42,
      h: 0.26,
      fontFace: FONT_CN,
      fontSize: 10,
      color: '8E8E93',
    });
  });

  s2.addText('法务管理洞察', {
    x: 0.65,
    y: 4.02,
    w: 4.0,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 14,
    bold: true,
    color: '111111',
  });

  insights.forEach((ins, idx) => {
    const x = 0.65 + idx * 4.1;
    s2.addShape(pptx.ShapeType.roundRect, {
      x,
      y: 4.46,
      w: 3.84,
      h: 2.22,
      rectRadius: 0.14,
      fill: { color: 'FFFFFF' },
      line: { color: 'E5E7EB', width: 0.75 },
    });
    s2.addText(ins.title, {
      x: x + 0.24,
      y: 4.68,
      w: 3.36,
      h: 0.32,
      fontFace: FONT_CN,
      fontSize: 13,
      bold: true,
      color: '111111',
    });
    s2.addText(ins.body, {
      x: x + 0.24,
      y: 5.08,
      w: 3.36,
      h: 1.42,
      fontFace: FONT_CN,
      fontSize: 11.5,
      color: '4B5563',
      lineSpacingMultiple: 1.38,
      valign: 'top',
    });
  });

  // Slide 3: Yearly Trend + Trademark Status
  const s3 = pptx.addSlide();
  addSlideHeader(s3, pptx, 3, TOTAL_PAGES, '历年布局节奏与商标状态结构', '左：历年申请量与核准注册趋势 · 右：商标全生命周期状态占比', footerText);

  s3.addShape(pptx.ShapeType.roundRect, {
    x: 0.65,
    y: 1.72,
    w: 7.65,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s3.addText('历年申请与注册趋势', {
    x: 0.9,
    y: 1.9,
    w: 4.0,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.trend) {
    s3.addImage({ data: chartImages.trend, x: 0.85, y: 2.32, w: 7.25, h: 4.2 });
  }

  s3.addShape(pptx.ShapeType.roundRect, {
    x: 8.55,
    y: 1.72,
    w: 4.13,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s3.addText('商标状态分布', {
    x: 8.8,
    y: 1.9,
    w: 3.5,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.status) {
    s3.addImage({ data: chartImages.status, x: 8.75, y: 2.32, w: 3.73, h: 4.2 });
  }

  // Slide 4: Owner Concentration + Core Nice Classes
  const s4 = pptx.addSlide();
  addSlideHeader(s4, pptx, 4, TOTAL_PAGES, '权利主体集中度与核心品类覆盖', '左：集团持股/权利主体资产 Top 10 · 右：商标核心尼斯分类 Top 10', footerText);

  s4.addShape(pptx.ShapeType.roundRect, {
    x: 0.65,
    y: 1.72,
    w: 5.9,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s4.addText('权利主体资产集中度 Top 8', {
    x: 0.9,
    y: 1.9,
    w: 4.8,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.owner) {
    s4.addImage({ data: chartImages.owner, x: 0.85, y: 2.32, w: 5.5, h: 4.2 });
  }

  s4.addShape(pptx.ShapeType.roundRect, {
    x: 6.78,
    y: 1.72,
    w: 5.9,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s4.addText('商标核心尼斯分类 Top 10', {
    x: 7.03,
    y: 1.9,
    w: 4.8,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.niceClass) {
    s4.addImage({ data: chartImages.niceClass, x: 6.98, y: 2.32, w: 5.5, h: 4.2 });
  }

  // Slide 5: Agency Rejection Performance + Yearly Fee Spend
  const s5 = pptx.addSlide();
  addSlideHeader(s5, pptx, 5, TOTAL_PAGES, '代理机构效能评估与年度费用投入', '左：主要代理机构件量与驳回率对比 · 右：历年知识产权官费及代理费用走势', footerText);

  s5.addShape(pptx.ShapeType.roundRect, {
    x: 0.65,
    y: 1.72,
    w: 5.9,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s5.addText('代理机构代理量与驳回率对比', {
    x: 0.9,
    y: 1.9,
    w: 4.8,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.agency) {
    s5.addImage({ data: chartImages.agency, x: 0.85, y: 2.32, w: 5.5, h: 4.2 });
  }

  s5.addShape(pptx.ShapeType.roundRect, {
    x: 6.78,
    y: 1.72,
    w: 5.9,
    h: 5.0,
    rectRadius: 0.14,
    fill: { color: 'FFFFFF' },
    line: { color: 'E5E7EB', width: 0.75 },
  });
  s5.addText('历年知识产权费用支出走势', {
    x: 7.03,
    y: 1.9,
    w: 4.8,
    h: 0.34,
    fontFace: FONT_CN,
    fontSize: 13,
    bold: true,
    color: '111111',
  });
  if (chartImages.fees) {
    s5.addImage({ data: chartImages.fees, x: 6.98, y: 2.32, w: 5.5, h: 4.2 });
  }

  // Slide 6: Urgent Deadlines Table + Compliance Focus
  const s6 = pptx.addSlide();
  addSlideHeader(s6, pptx, 6, TOTAL_PAGES, '近期官期与风险预警清单', '未来 180 天内优先级最高的 10 项官期/续展事项（表格可直接在 PPT 中编辑）', footerText);

  const pills = [
    { label: '已逾期事项', val: `${stats?.expiring?.overdue ?? 0} 件`, color: 'B42318', bg: 'FEF3F2' },
    { label: '90 天内到期', val: `${stats?.expiring?.d90 ?? 0} 件`, color: 'B54708', bg: 'FFFAEB' },
    { label: '撤三潜在风险', val: `${stats?.nonuse_risk ?? 0} 件`, color: '111111', bg: 'F5F5F7' },
    { label: '许可未备案', val: `${stats?.licenses?.unrecorded ?? 0} 件`, color: '1D4ED8', bg: 'EFF6FF' },
  ];
  pills.forEach((p, idx) => {
    const x = 0.65 + idx * 3.08;
    s6.addShape(pptx.ShapeType.roundRect, {
      x,
      y: 1.66,
      w: 2.86,
      h: 0.62,
      rectRadius: 0.12,
      fill: { color: p.bg },
      line: { color: 'E5E7EB', width: 0.5 },
    });
    s6.addText(p.label, {
      x: x + 0.18,
      y: 1.81,
      w: 1.45,
      h: 0.32,
      fontFace: FONT_CN,
      fontSize: 10.5,
      color: '4B5563',
    });
    s6.addText(p.val, {
      x: x + 1.55,
      y: 1.79,
      w: 1.15,
      h: 0.34,
      align: 'right',
      fontFace: FONT_CN,
      fontSize: 13,
      bold: true,
      color: p.color,
    });
  });

  const topDeadlines = (deadlines || []).slice(0, 10);
  if (topDeadlines.length) {
    const tableRows = [
      [
        { text: '序号', options: { bold: true, fill: { color: '111111' }, color: 'FFFFFF', align: 'center' } },
        { text: '资产 / 事项名称', options: { bold: true, fill: { color: '111111' }, color: 'FFFFFF' } },
        { text: '官期类型', options: { bold: true, fill: { color: '111111' }, color: 'FFFFFF' } },
        { text: '到期日', options: { bold: true, fill: { color: '111111' }, color: 'FFFFFF', align: 'center' } },
        { text: '紧急度', options: { bold: true, fill: { color: '111111' }, color: 'FFFFFF', align: 'right' } },
      ],
    ];
    topDeadlines.forEach((d, idx) => {
      const days = Number(d.days_left ?? 0);
      const urgencyText = days < 0 ? `已逾期 ${Math.abs(days)} 天` : `剩余 ${days} 天`;
      const urgencyColor = days < 0 ? 'B42318' : days <= 30 ? 'B54708' : '374151';
      const rowFill = idx % 2 === 1 ? { color: 'F9FAFB' } : { color: 'FFFFFF' };
      tableRows.push([
        { text: String(idx + 1), options: { fill: rowFill, color: '6E6E73', align: 'center' } },
        { text: String(d.asset_name || d.title || '未命名事项').slice(0, 34), options: { fill: rowFill, color: '111111', bold: true } },
        { text: String(deadlineKindLabel(d.kind)), options: { fill: rowFill, color: '4B5563' } },
        { text: formatDate(d.date || d.due_date), options: { fill: rowFill, color: '4B5563', align: 'center' } },
        { text: urgencyText, options: { fill: rowFill, color: urgencyColor, bold: days <= 30, align: 'right' } },
      ]);
    });

    s6.addTable(tableRows, {
      x: 0.65,
      y: 2.48,
      w: 12.03,
      colW: [0.7, 5.13, 2.3, 1.9, 2.0],
      rowH: 0.38,
      fontFace: FONT_CN,
      fontSize: 10.5,
      border: { type: 'solid', color: 'E5E7EB', pt: 0.5 },
      valign: 'middle',
      margin: [4, 8, 4, 8],
    });
  } else {
    s6.addShape(pptx.ShapeType.roundRect, {
      x: 0.65,
      y: 2.6,
      w: 12.03,
      h: 3.9,
      rectRadius: 0.14,
      fill: { color: 'F9FAFB' },
      line: { color: 'E5E7EB', width: 0.75 },
    });
    s6.addText('未来 180 天内暂无紧急官期预警事项', {
      x: 0.65,
      y: 4.25,
      w: 12.03,
      h: 0.5,
      align: 'center',
      fontFace: FONT_CN,
      fontSize: 15,
      color: '6E6E73',
    });
  }

  const fileName = `知识产权数据分析报告_${stamp.ymd}.pptx`;
  await pptx.writeFile({ fileName });
  return fileName;
}
