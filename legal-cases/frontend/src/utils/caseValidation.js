// 8001 诉讼案件编号规范化与台账漏填/填错智能核查

const OUR_ENTITY_RE = /示例主体|示例品牌|关联主体/;
const LABOR_KW_RE = /工资|经济补偿|竞业限制|产假|社保|劳动合同|加班费|年休假|违法解除|辞退|工伤|慧用工|劳动人事争议/;
const BIZ_CONTRACT_KW_RE = /货款|房租|租赁合同|买卖合同|物业费|加盟费|经销合同/;
const IP_TORT_KW_RE = /商标侵权|专利侵权|著作权|不正当竞争/;
const MONEY_IN_TEXT_RE = /\d[\d,\.]*\s*(万)?元/;

export function normalizeNumberedText(text) {
  if (text === null || text === undefined) return '';
  let out = String(text).replace(/[０-９]/g, (ch) => String.fromCharCode(ch.charCodeAt(0) - 0xfee0));
  // 清理千分位或小数点后的误插空格，如 "18, 626. 67" -> "18,626.67"、"7882. 13" -> "7882.13"
  out = out
    .replace(/(\d)[,，]\s+(?=\d)/g, '$1,')
    .replace(/(\d)\.\s+(?=\d)/g, '$1.');

  const lines = out.split(/\r?\n/);
  const normalized = lines.map((rawLine) => {
    const line = rawLine.replace(/\s+$/g, '');
    return line.replace(/^\s*(\d+)\s*[\.．、\)\）]\s*/, '$1. ');
  });

  // 合并连续空行
  return normalized.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

export function auditCaseRecord(c = {}) {
  const missing = [];
  const anomalies = [];

  const stage = String(c.stage || '').trim();
  const caseType = String(c.case_type || '').trim();
  const status = String(c.status || '').trim();
  const isPreLit = /诉前|调解/.test(stage) || /诉前/.test(caseType);

  if (!isPreLit && !String(c.case_no || '').trim()) missing.push('案号');
  if (!String(c.cause || '').trim()) missing.push('案由');
  if (!String(c.plaintiff || '').trim()) missing.push('原告/申请人');
  if (!String(c.defendant || '').trim()) missing.push('被告/被申请人');
  if (!String(c.authority || '').trim()) missing.push('审理机关');
  if (!String(c.owner || c.handler || '').trim()) missing.push('承办人');
  if (!String(c.role || '').trim()) missing.push('诉讼地位');
  if (!String(c.received_date || '').trim()) missing.push('收案日期');

  if (status === '已结案') {
    if (!String(c.closed_date || '').trim()) missing.push('结案日期');
    if (!String(c.result || '').trim()) missing.push('裁判结果');
  }

  const claimAmt = Number(c.claim_amount || 0);
  const awardAmt = Number(c.award_amount || 0);
  const claimText = String(c.claim || '');
  if ((!claimAmt || claimAmt <= 0) && MONEY_IN_TEXT_RE.test(claimText)) {
    missing.push('诉求标的额（诉请正文提及金额）');
  }

  // 1. 案件类型与案情关键词冲突
  const combinedText = [c.cause, c.claim, c.remark, c.plaintiff, c.defendant]
    .filter(Boolean)
    .join(' ');
  const laborMatch = combinedText.match(LABOR_KW_RE);
  if (caseType && caseType !== '劳动争议' && laborMatch) {
    anomalies.push({
      msg: `疑似案件类型填错：内容涉及劳动用工（如“${laborMatch[0]}”），当前类型为“${caseType}”，请核实是否为“劳动争议”`,
      fix: { field: 'case_type', value: '劳动争议', label: '改为劳动争议' },
    });
  } else if (caseType === '劳动争议' && !laborMatch) {
    const bizMatch = combinedText.match(BIZ_CONTRACT_KW_RE);
    if (bizMatch) {
      anomalies.push({
        msg: `疑似案件类型填错：当前为“劳动争议”，但内容涉及“${bizMatch[0]}”，请核实是否为“合同纠纷”或“民事诉讼”`,
        fix: { field: 'case_type', value: '合同纠纷', label: '改为合同纠纷' },
      });
    }
  }

  const ipMatch = combinedText.match(IP_TORT_KW_RE);
  if (caseType === '合同纠纷' && ipMatch) {
    anomalies.push({
      msg: `疑似案件类型填错：内容涉及“${ipMatch[0]}”，当前为“合同纠纷”，请核实是否为“知识产权”`,
      fix: { field: 'case_type', value: '知识产权', label: '改为知识产权' },
    });
  }

  // 2. 诉讼地位与原被告主体冲突
  const role = String(c.role || '').trim();
  const plaintiff = String(c.plaintiff || '');
  const defendant = String(c.defendant || '');
  const ourInPlaintiff = OUR_ENTITY_RE.test(plaintiff);
  const ourInDefendant = OUR_ENTITY_RE.test(defendant);

  if (role && ourInDefendant && !ourInPlaintiff && /^(原告|申请人)/.test(role)) {
    anomalies.push({
      msg: `疑似诉讼地位填错：我方主体出现在被告/被申请人栏，但诉讼地位填写为“${role}”`,
      fix: { field: 'role', value: role === '申请人' ? '被申请人' : '被告', label: `改为${role === '申请人' ? '被申请人' : '被告'}` },
    });
  } else if (role && ourInPlaintiff && !ourInDefendant && /^(被告|被申请人)/.test(role)) {
    anomalies.push({
      msg: `疑似诉讼地位填错：我方主体出现在原告/申请人栏，但诉讼地位填写为“${role}”`,
      fix: { field: 'role', value: role === '被申请人' ? '申请人' : '原告', label: `改为${role === '被申请人' ? '申请人' : '原告'}` },
    });
  }

  // 3. 日期倒挂
  const recvD = String(c.received_date || '').slice(0, 10);
  const hearD = String(c.hearing_date || '').slice(0, 10);
  const closeD = String(c.closed_date || '').slice(0, 10);
  if (recvD && hearD && hearD < recvD) {
    anomalies.push({ msg: `日期疑似倒挂：开庭日期（${hearD}）早于收案日期（${recvD}）` });
  }
  if (recvD && closeD && closeD < recvD) {
    anomalies.push({ msg: `日期疑似倒挂：结案日期（${closeD}）早于收案日期（${recvD}）` });
  }

  // 4. 判裁金额显著超出诉求标的
  if (claimAmt > 0 && awardAmt > claimAmt * 1.5) {
    anomalies.push({
      msg: `金额异常：判裁金额（${awardAmt}）超过诉求标的（${claimAmt}）的 1.5 倍，请核对单位或数值`,
    });
  }

  return { missing, anomalies };
}

export function formatCaseAuditTooltip(audit) {
  if (!audit) return '';
  const parts = [];
  if (audit.anomalies?.length) {
    parts.push(`疑似填错：\n${audit.anomalies.map((a) => `· ${a.msg}`).join('\n')}`);
  }
  if (audit.missing?.length) {
    parts.push(`漏填字段：${audit.missing.join('、')}`);
  }
  return parts.join('\n\n');
}
