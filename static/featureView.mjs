export const XIAOMI_SECTIONS = [
  ['latest', '更多指标'], ['diet', '饮食记录'], ['food', '食物查询'],
  ['training', '训练计划'], ['routes', '运动路线'], ['weight_plan', '体重计划'],
  ['medical', '医疗记录'], ['project', '健康项目'],
]

export function featureValue(value) {
  if (value == null) return '—'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export function featureDate(value) {
  if (!value) return ''
  const n = Number(value)
  const date = new Date(Number.isFinite(n) ? (n < 1e12 ? n * 1000 : n) : value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('zh-CN', { hour12: false })
}

export function featureCsv(pack) {
  const quote = value => {
    let text = featureValue(value)
    if (/^[\s]*[=+@-]/.test(text) && typeof value !== 'number') text = "'" + text
    return '"' + text.replaceAll('"', '""') + '"'
  }
  return '\ufeff' + [['记录', '时间', '内容'], ...(pack?.items || []).map(row => [row.title, featureDate(row.time),
    (row.fields || []).map(field => `${field.label}：${featureValue(field.value)}${field.unit || ''}`).join('；')])]
    .map(row => row.map(quote).join(',')).join('\r\n')
}
