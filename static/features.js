import { XIAOMI_SECTIONS, featureCsv, featureDate, featureValue } from './featureView.mjs'

const panel = document.getElementById('featurePanel')
if (panel) {
  panel.innerHTML = `<h3>小米健康 · 功能中心</h3><div id="featureTabs" style="display:flex;gap:8px;flex-wrap:wrap"></div>
    <form id="featureForm" style="display:flex;gap:10px;flex-wrap:wrap;margin:16px 0">
    <select aria-label="查询时间范围" id="featureDays"><option value="7">近7天</option><option value="30">近30天</option><option value="90">近90天</option></select>
    <input id="featureWord" aria-label="食物名称" placeholder="请输入食物名称" maxlength="60" hidden>
    <button id="featureLocal" type="button">查看本地记录</button><button id="featureCloud" class="primary">查询云端</button>
    <button id="featureExport" type="button" hidden>导出 CSV</button><button id="featureBack" type="button" hidden>返回路线</button></form>
    <p id="featureError" role="alert" style="color:var(--warn)"></p><p id="featureSource" class="hint"></p><div id="featureRows"></div>`
  const $ = id => document.getElementById(id)
  let section = 'latest', current = null, controller = null, generation = 0
  const packs = {}
  const text = (tag, value) => { const element = document.createElement(tag); element.textContent = value; return element }
  function choose(key) {
    ++generation; controller?.abort(); section = key; current = packs[key] || null
    controls(key)
    $('featureError').textContent = ''; $('featureCloud').disabled = key === 'route_detail'
    render()
  }
  function controls(key) {
    $('featureDays').hidden = !['diet', 'medical', 'project'].includes(key)
    $('featureWord').hidden = key !== 'food'; $('featureBack').hidden = key !== 'route_detail'
    $('featureLocal').hidden = !['latest', 'diet', 'medical', 'project'].includes(key)
    for (const button of $('featureTabs').children) button.setAttribute('aria-pressed', String(button.dataset.key === key))
  }
  function render() {
    $('featureRows').replaceChildren(); $('featureExport').hidden = !current?.ok
    $('featureSource').textContent = current ? `${current.source === 'mirror' ? '本地已同步记录' : '云端查询'} · ${featureDate(current.fetchedAt)} ${current.rangeDays ? `· 实际范围近${current.rangeDays}天` : ''} · ${current.items.length} 条${current.hasMore ? '（部分记录）' : ''}` : '选择分类后查询；本地记录不代表云端最新状态。'
    if (!current) return
    if (current.note) $('featureRows').append(text('p', current.note))
    if (!current.items.length) { $('featureRows').append(text('p', current.emptyReason || '此范围暂无记录。可先在小米运动健康使用并同步，再查询云端。')); return }
    for (const row of current.items) {
      const article = document.createElement('article'); article.style.cssText = 'padding:12px 0;border-bottom:1px solid var(--bd);overflow-wrap:anywhere'
      article.append(text('h4', row.title))
      if (row.time) article.append(text('small', `记录时间：${featureDate(row.time)}`))
      for (const field of row.fields) article.append(text('div', `${field.label}：${featureValue(field.value)} ${field.unit || ''}`))
      if (section === 'routes') { const button = text('button', '查看详情'); button.onclick = () => query(true, 'route_detail', row.id); article.append(button) }
      $('featureRows').append(article)
    }
  }
  async function query(refresh, target = section, id = '') {
    if (target === 'food' && !$('featureWord').value.trim()) { $('featureError').textContent = '请输入食物名称'; return }
    controller?.abort(); controller = new AbortController(); const active = ++generation
    const timer = setTimeout(() => controller.abort(), 25000)
    $('featureCloud').disabled = true; $('featureError').textContent = ''
    try {
      const params = new URLSearchParams({ days: $('featureDays').value, q: $('featureWord').value.trim(), refresh: refresh ? '1' : '0', id })
      const response = await fetch(`/api/features/${target}?${params}`, { signal: controller.signal })
      const result = await response.json()
      if (!response.ok || !result.ok || !Array.isArray(result.items)) throw new Error(result.error || '查询失败')
      if (active !== generation) return
      packs[target] = result; section = target; current = result; controls(target); render()
    } catch (error) { if (active === generation) $('featureError').textContent = error.name === 'AbortError' ? '查询超时，请重试' : error.message }
    finally { clearTimeout(timer); if (active === generation) $('featureCloud').disabled = section === 'route_detail' }
  }
  for (const [key, title] of XIAOMI_SECTIONS) { const button = text('button', title); button.dataset.key = key; button.onclick = () => choose(key); $('featureTabs').append(button) }
  $('featureForm').onsubmit = event => { event.preventDefault(); query(true) }
  $('featureLocal').onclick = () => query(false)
  $('featureBack').onclick = () => choose('routes')
  $('featureExport').onclick = () => { if (!current) return; const url = URL.createObjectURL(new Blob([featureCsv(current)], { type: 'text/csv;charset=utf-8' })); const link = document.createElement('a'); link.href = url; link.download = `小米健康-${section}.csv`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
  choose('latest')
}
