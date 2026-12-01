/* Generic, declarative UI renderer. It knows component kinds, never plugin IDs. */
(function () {
  const escape = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const validKey = value => typeof value === 'string' && /^[a-z][a-z0-9_]*$/.test(value);
  function validate(spec) {
    if (!spec || typeof spec.plugin_id !== 'string' || typeof spec.plugin_version !== 'string' || spec.api_version !== '2') throw Error('invalid plugin metadata');
    if (!spec.entry || !validKey(spec.entry.id) || typeof spec.entry.label !== 'string' || spec.entry.slot !== 'game.navigation') throw Error('invalid entry');
    const panel = spec.panel;
    if (!panel || panel.id !== spec.entry.id || panel.kind !== 'list_detail' || typeof panel.title !== 'string' || !validKey(panel.items_key) || !validKey(panel.primary_key) || !validKey(panel.secondary_key)) throw Error('invalid panel');
    if (!Array.isArray(panel.fields) || !Array.isArray(panel.actions) || panel.fields.length > 8 || panel.actions.length > 6) throw Error('invalid panel content');
    for (const field of panel.fields) if (!validKey(field.key) || typeof field.label !== 'string' || !['text','meter'].includes(field.kind) || (field.kind === 'meter' && (!Number.isInteger(field.max) || field.max < 1))) throw Error('invalid field');
    for (const action of panel.actions) if (!validKey(action.id) || typeof action.label !== 'string' || !['primary','secondary'].includes(action.style)) throw Error('invalid action');
    if (new Set(panel.actions.map(a => a.id)).size !== panel.actions.length) throw Error('duplicate action');
    return spec;
  }
  function matching(spec, savedPlugin) { return spec && savedPlugin && spec.plugin_id === savedPlugin.id && spec.plugin_version === savedPlugin.version && spec.api_version === savedPlugin.api_version; }
  function entries(specs, savedPlugins) {
    return specs.filter(spec => savedPlugins.some(plugin => matching(spec, plugin))).map(spec => `<button data-action="plugin-panel" data-plugin="${escape(spec.plugin_id)}">${escape(spec.entry.label)}</button>`).join('');
  }
  function panel(spec, view, itemId, notice) {
    const layout = spec.panel;
    const items = Array.isArray(view?.[layout.items_key]) ? view[layout.items_key] : [];
    const current = items.find(item => item.id === itemId) || items[0];
    const itemRows = items.map(item => `<button class="spi-item ${item.id === current?.id ? 'active' : ''}" data-action="plugin-select" data-id="${escape(item.id)}"><strong>${escape(item[layout.primary_key])}</strong><small>${escape(item[layout.secondary_key])}</small></button>`).join('');
    const fields = current ? layout.fields.map(field => {
      const value = current[field.key];
      if (field.kind === 'meter') return `<div class="spi-field"><span>${escape(field.label)}</span><strong>${escape(value)} / ${field.max}</strong><div class="bar"><span style="width:${Math.max(0,Math.min(100,Number(value)/field.max*100))}%"></span></div></div>`;
      return `<div class="spi-field"><span>${escape(field.label)}</span><strong>${escape(value)}</strong></div>`;
    }).join('') : '';
    const actions = current ? layout.actions.map(action => {
      const status = current.actions?.[action.id];
      const enabled = status?.enabled === true;
      return `<div class="spi-action"><button class="${action.style}" data-action="plugin-submit" data-plugin="${escape(spec.plugin_id)}" data-id="${escape(current.id)}" data-action-id="${escape(action.id)}" ${enabled ? '' : 'disabled'}>${escape(action.label)}</button>${!enabled && status?.reason ? `<small>${escape(status.reason)}</small>` : ''}</div>`;
    }).join('') : '';
    return `<div class="eyebrow">扩展人物面板 · ${escape(spec.plugin_id)}</div><h2 id="modal-title">${escape(layout.title)}</h2><p class="muted">此页由插件声明与当前状态生成，使用宿主统一样式。</p>${notice ? `<div class="spi-notice" role="status">${escape(notice)}</div>` : ''}<div class="spi-layout"><div class="spi-list">${itemRows || '<p class="muted">目前还没有遇到人物。</p>'}</div><div class="spi-detail">${current ? `<h3>${escape(current[layout.primary_key])}</h3><p class="muted">${escape(current[layout.secondary_key])}</p>${fields}<div class="spi-actions">${actions}</div>` : '<p class="muted">选择一位人物查看详情。</p>'}</div></div><p class="aside-note">人物与任务进度由演示宿主返回。按钮提交行动 ID，前端不直接修改好感。</p>`;
  }
  window.XianwenUI = { validate, matching, entries, panel };
})();
