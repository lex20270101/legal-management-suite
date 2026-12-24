// 8002 知识产权台账漏填与疑似填错核查 + 多行编号规范化

export function normalizeNumberedText(text) {
  if (text === null || text === undefined) return '';
  let out = String(text).replace(/[０-９]/g, (ch) => String.fromCharCode(ch.charCodeAt(0) - 0xfee0));
  out = out
    .replace(/(\d)[,，]\s+(?=\d)/g, '$1,')
    .replace(/(\d)\.\s+(?=\d)/g, '$1.');
  const lines = out.split(/\r?\n/).map((raw) => raw.replace(/\s+$/g, '').replace(/^\s*(\d+)\s*[\.．、\)\）]\s*/, '$1. '));
  return lines.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

export function auditAssetRecord(a = {}) {
  const missing = [];
  const anomalies = [];

  const type = String(a.type || 'trademark').trim();
  const status = String(a.status || '').trim();
  const regNo = String(a.reg_no || '').trim();
  const owner = String(a.owner || a.applicant || '').trim();
  const applyD = String(a.apply_date || '').slice(0, 10);
  const grantD = String(a.grant_date || a.reg_date || '').slice(0, 10);
  const expireD = String(a.expire_date || '').slice(0, 10);

  if (!regNo) missing.push('注册/申请号');
  if (!owner) missing.push('权利人');
  if (!applyD) missing.push('申请日期');

  if (type === 'trademark') {
    if (!a.tm_class) missing.push('国际分类');
    if (!String(a.goods || a.goods_services || '').trim()) missing.push('核准商品/服务');
  }

  const isGranted = /已注册|已授权|已登记|有效/.test(status);
  if (isGranted) {
    if (!grantD) missing.push('注册/授权日');
    if (type !== 'copyright' && type !== 'software' && !expireD) {
      missing.push('有效截止日');
    }
  }

  // 日期倒挂
  if (applyD && grantD && grantD < applyD) {
    anomalies.push({ msg: `日期疑似倒挂：注册/授权日（${grantD}）早于申请日（${applyD}）` });
  }
  if (grantD && expireD && expireD <= grantD) {
    anomalies.push({ msg: `日期疑似倒挂：有效截止日（${expireD}）早于或等于注册/授权日（${grantD}）` });
  } else if (applyD && expireD && expireD <= applyD) {
    anomalies.push({ msg: `日期疑似倒挂：有效截止日（${expireD}）早于或等于申请日（${applyD}）` });
  }

  // 过期超 180 天但状态仍标有效
  if (isGranted && expireD) {
    const expTime = new Date(expireD).getTime();
    if (!Number.isNaN(expTime)) {
      const daysSinceExpire = Math.floor((Date.now() - expTime) / 86400000);
      if (daysSinceExpire > 180) {
        anomalies.push({
          msg: `状态疑似未更新：有效截止日（${expireD}）已逾期 ${daysSinceExpire} 天（超宽展期），状态仍为“${status}”`,
        });
      }
    }
  }

  // 商标专用期跨度异常（标准为 10 年）
  if (type === 'trademark' && grantD && expireD && expireD > grantD) {
    const y1 = new Date(grantD).getTime();
    const y2 = new Date(expireD).getTime();
    if (!Number.isNaN(y1) && !Number.isNaN(y2)) {
      const years = (y2 - y1) / (365.25 * 86400000);
      if (years < 9 || years > 11) {
        anomalies.push({
          msg: `期限跨度异常：商标注册日（${grantD}）至到期日（${expireD}）约 ${years.toFixed(1)} 年（常规应为 10 年）`,
        });
      }
    }
  }

  return { missing, anomalies };
}

export function formatAssetAuditTooltip(audit) {
  if (!audit) return '';
  const parts = [];
  if (audit.anomalies?.length) {
    parts.push(`疑似填错：\n${audit.anomalies.map((x) => `· ${x.msg}`).join('\n')}`);
  }
  if (audit.missing?.length) {
    parts.push(`漏填字段：${audit.missing.join('、')}`);
  }
  return parts.join('\n\n');
}
