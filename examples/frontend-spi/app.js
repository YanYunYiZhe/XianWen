/* Standalone interface demo. All stories, plugins and save data here are examples. */
const SAVE_KEY = 'xianwen-interface-demo-v2';
const PLUGINS = [
  { id: 'official-example', name: '山间人情', version: '0.1.0', api_version: '2', description: '在青石村与山路之间加入人物来往和几段相遇的故事。', available: true },
  { id: 'old-tales', name: '云州旧闻', version: '0.4.2', api_version: '1', description: '一组旧版事件与传闻，仅用于展示不兼容状态。', available: false, reason: '此演示按新版回合展示；该扩展示例使用 api_version 1。' }
];
const CHAPTERS = {
  3: {
    eyebrow: '本年际遇 · 灵潮', title: '山雨未至，灵潮先来', place: '青石村口',
    paragraphs: [
      '傍晚，你行至青石村口。远山的轮廓隐在薄雾里，一缕青光却从北面的废矿升起，久久不散。',
      '卖茶的老者忽然收了摊，朝你摇摇头：“山里又醒了。这时候进去，求的未必是仙缘，也可能是麻烦。”'
    ], quote: '风从山口来，你袖中的旧竹简微微发热。',
    choices: [
      { label: '循着微光，前往北矿', hint: '深入异象，探寻其中机缘', result: '你沿着山径走入暮色，在塌落的矿口旁发现一块温热的青石。灵气顺着掌心缓缓流入经脉。归途中，你记下了山壁上那道古老的刻痕。', gain: 8 },
      { label: '向村中老者打听', hint: '先问来由，再定去留', result: '老者放下茶碗，提起早年进山的人。他借你一卷旧图，嘱咐你若听见山中钟声，切莫贸然追寻。', gain: 2 },
      { label: '暂避异象，留村修行', hint: '守住眼前，静观山中变化', result: '你关上柴门，静坐调息。夜半山中传来一声闷响，窗沿的灰尘簌簌落下。这一年，你的吐纳渐渐有了章法。', gain: 5 }
    ]
  },
  4: {
    eyebrow: '本年际遇 · 山行', title: '古涧深处，故人留痕', place: '落霞古涧',
    paragraphs: [
      '次年春日，你再度踏上山径。落霞古涧水声清亮，一位背着药篓的旅人正站在断桥边，望着对岸出神。',
      '他听见脚步，转身向你拱手：“道友也是为山中异象而来？这桥断了三年，今日水底却露出了石阶。”'
    ], quote: '旧路已断，新的路却在水下。',
    choices: [
      { label: '与旅人一同查看石阶', hint: '结伴探索，分担风险', result: '你与旅人沿石阶缓缓下行，在溪边寻得几株灵草。旅人分你一半，相约来年再见。', gain: 8 },
      { label: '询问旅人的来历', hint: '先认清来人，再定去向', result: '旅人自称采药客，告诉你古涧水势的变化。临别前，他为你指出了一条平安归村的小径。', gain: 2 },
      { label: '沿原路回村', hint: '记下地点，择日再来', result: '你记下断桥的位置，沿旧路回村。山里的事仍在继续，而你决定先做好准备。', gain: 5 }
    ]
  }
};
const app = document.querySelector('#app');
const nav = document.querySelector('#topnav');
const modal = document.querySelector('#modal');
let screen = 'home';
let selected = new Set();
let run = null;
let saveError = '';
let uiSpecs = [];
let activePluginId = null;
let activeItemId = null;
let actionNotice = '';

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function readSave() {
  try {
    const raw = localStorage.getItem(SAVE_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw);
    if (value.schema_version !== 1 || ![3, 4].includes(value.year) || !['choice','result','ending'].includes(value.stage) || !Number.isInteger(value.cultivation) || !Array.isArray(value.enabled_plugins) || !Array.isArray(value.history)) throw Error('invalid save');
    if (value.history.some(e => !e || ![3, 4].includes(e.year) || typeof e.label !== 'string' || typeof e.result !== 'string' || !Number.isInteger(e.gain))) throw Error('invalid history');
    if (value.stage === 'result' && value.history.length === 0) throw Error('missing result');
    if (value.enabled_plugins.some(p => !p || typeof p.id !== 'string' || typeof p.version !== 'string' || typeof p.api_version !== 'string' || typeof p.progress !== 'object' || !p.progress)) throw Error('invalid plugin record');
    if (!Number.isInteger(value.state_version)) value.state_version = 1; // older demo saves
    saveError = '';
    return value;
  } catch {
    saveError = '上次演示存档无法读取，请重新开始演示。';
    return null;
  }
}
function writeSave() { localStorage.setItem(SAVE_KEY, JSON.stringify(run)); }
function setScreen(next) { screen = next; render(); window.scrollTo(0, 0); }
function render() {
  nav.innerHTML = screen === 'game'
    ? `<button data-action="game">游历</button><button data-action="journal">事件簿</button>${XianwenUI.entries(uiSpecs, run?.enabled_plugins || [])}<button data-action="plugins">本局扩展</button><button data-action="settings">设置</button>`
    : '<button data-action="home">开始页</button><button data-action="about">界面说明</button>';
  if (screen === 'home') renderHome();
  if (screen === 'setup') renderSetup();
  if (screen === 'game') renderGame();
}
function renderHome() {
  const save = readSave();
  const summary = save ? `第 ${save.year} 年 · ${save.stage === 'result' ? '等待进入下一年' : save.stage === 'ending' ? '演示已结束' : '等待选择'} · 已启用 ${save.enabled_plugins.length} 个扩展` : '当前没有可继续的演示存档';
  app.innerHTML = `<main class="home"><section class="home-copy"><div class="eyebrow">云州散修录 · 界面演示</div><h1>凡尘有路，<br>仙途由心。</h1><p class="intro">从青石村口出发，走过十年风雨。你作出的选择，会在山河间留下自己的回响。</p><div class="home-actions"><button class="primary" data-action="new">开始新游戏</button><button class="secondary" data-action="resume" ${save ? '' : 'disabled'}>继续上次修行</button></div><p class="save-caption">${save ? '<strong>上次进度</strong>　' : ''}${escapeHtml(summary)}</p>${saveError ? `<div class="error-banner" role="alert">${escapeHtml(saveError)}</div>` : ''}<div class="home-intro-line">这版演示从第三年开始，展示开局、插件选择和两段年度剧情。</div></section><div class="home-art" aria-hidden="true"><svg viewBox="0 0 430 470" preserveAspectRatio="xMidYMid slice"><path fill="#d8dfd2" d="M0 325 61 165 107 218 181 45 263 217 331 121 430 295v175H0"/><path fill="#b6c4b5" d="M0 415 96 264 170 357 245 188 342 319 430 229v241H0"/><path fill="#8eaa98" opacity=".55" d="M0 440 115 361 196 405 293 306 430 402v68H0"/><path fill="#f5f2e9" opacity=".6" d="M0 395q135-80 270 0t160 0v75H0"/><circle cx="310" cy="120" r="30" fill="#eef0e7" opacity=".8"/></svg><span class="vertical">山长水远 · 静待有缘人</span><span class="red-mark">问道</span></div></main>`;
}
function renderSetup() {
  const save = readSave();
  app.innerHTML = `<main class="setup"><div class="step"><b>壹 · 开始修行</b><span>—</span><span>选择本局扩展</span><span>—</span><span>踏入云州</span></div><div class="setup-head"><div><div class="eyebrow">新的一局</div><h1>选择同行的故事</h1><p>扩展会为这一局加入新内容。选择在开局时确定，进入游戏后只可查看状态。下方扩展均为界面演示条目。</p></div><span class="tag">已选 ${selected.size} 个扩展</span></div><div class="section-label">可用扩展</div><div class="setup-list">${PLUGINS.map(p => `<article class="plugin-card ${p.available && selected.has(p.id) ? 'selected' : ''} ${p.available ? '' : 'blocked'}"><div><div class="eyebrow">${p.available ? '可在本局启用' : '暂不可启用'}</div><h3>${escapeHtml(p.name)}</h3><p>${escapeHtml(p.description)}</p><div class="plugin-meta"><span>ID ${escapeHtml(p.id)}</span><span>版本 ${escapeHtml(p.version)}</span><span>接口版本 ${escapeHtml(p.api_version)}</span></div>${p.reason ? `<p class="plugin-state error">${escapeHtml(p.reason)}</p>` : ''}</div><div><button class="toggle ${selected.has(p.id) && p.available ? 'on' : ''}" data-action="toggle" data-id="${p.id}" type="button" role="switch" aria-checked="${selected.has(p.id) && p.available}" aria-label="启用${escapeHtml(p.name)}" ${p.available ? '' : 'disabled'}></button><div class="plugin-state">${p.available ? selected.has(p.id) ? '已启用' : '未启用' : '不可启用'}</div></div></article>`).join('')}</div><p class="aside-note">本局启用名单在点击“踏入云州”时锁定。继续旧存档会读取旧存档中的名单，与此页当前勾选无关。</p><div class="setup-bottom"><span class="muted">${save ? '开始新局将覆盖上次演示存档。' : '没有扩展也可以开始修行。'}</span><div class="setup-actions"><button class="secondary" data-action="home">返回开始页</button><button class="primary" data-action="begin">踏入云州</button></div></div></main>`;
}
function renderGame() {
  if (!run) { setScreen('home'); return; }
  const chapter = CHAPTERS[run.year];
  const displayYear = run.year === 3 ? '第三年' : '第四年';
  const story = run.stage === 'ending' ? `<div class="cover"><div class="eyebrow">演示终章 · 非正式游戏结局</div><h1>山河留痕</h1><p>你走过两载风雨，留下两段因缘。修行的故事，仍在前方。</p><p>当前修为 · ${run.cultivation}</p><button class="primary" data-action="journal">回看此行</button></div>` : run.stage === 'result' ? renderResult() : renderChoices(chapter);
  app.innerHTML = `<div class="mast"><div><span class="year">${displayYear}</span><span class="muted"> / 十年修行 · 节选演示</span><div class="dots">${Array.from({length:10},(_,i)=>`<i class="${i<run.year?'on':''}"></i>`).join('')}</div></div><div class="muted">云州 · ${chapter.place}<br>${run.stage === 'result' ? '此行已结，来年再会' : '山雨欲来，灵潮将至'}</div></div><main class="game"><aside class="person"><div class="section-label">此间散修</div><div class="portrait">散</div><h2 style="margin:0">无名道友</h2><span class="muted">一介凡身，问道云州</span><div class="stats"><div class="row"><span>修为</span><span>${run.cultivation}</span></div><div class="bar"><span style="width:${Math.min(run.cultivation,100)}%"></span></div><div class="row"><span>所在</span><span>${chapter.place}</span></div><div class="row"><span>本局扩展</span><button class="text-link" data-action="plugins">${run.enabled_plugins.length} 个启用</button></div></div><div class="section-label">随身行囊</div><p><span class="tag">粗布道袍</span><span class="tag">旧竹简</span><span class="tag">干粮 × 2</span></p><div class="notice"><span class="muted">修行手记</span><p>大道不只在深山。<br>凡尘里的一次回头，<br>也许便是一场机缘。</p></div><button class="text-link" data-action="people">查看人物志</button></aside><article class="story">${story}</article><aside class="world"><div class="section-label">云州见闻</div><div class="notice"><span class="tag">时局 · 灵潮初起</span><h3>山中灵气渐盛</h3><p>北面的群山入夜后泛起微光。村人说，上一回见到这般景象，已是多年前。</p><time>第三年 · 新近听闻</time></div><div class="notice"><h3>北矿久无人顾</h3><p>矿口又塌了一截。进山的樵夫绕了远路，村里的铁器也悄悄涨了价。</p><time>青石村 · 街巷传闻</time></div><svg class="mountain" viewBox="0 0 250 145" aria-hidden="true"><path fill="#d8dfd2" d="M0 120 45 45 68 71 110 12 159 84 187 36 250 116V145H0"/><path fill="#b6c4b5" d="m0 140 54-54 32 28 45-60 56 65 28-30 35 40v16H0"/><path fill="#8eaa98" opacity=".5" d="m0 145 58-26 40 12 70-40 82 54"/></svg><p class="muted" style="text-align:center;font-family:SimSun">山河自有声，静待有缘人。</p></aside></main>`;
}
function renderChoices(chapter) {
  return `<div class="eyebrow">${chapter.eyebrow}</div><h1>${chapter.title}</h1><div class="scene">${chapter.paragraphs.map(x=>`<p>${x}</p>`).join('')}</div><div class="quote">${chapter.quote}</div><div class="section-label">此刻，你作何选择</div><div class="choices">${chapter.choices.map((x,i)=>`<button class="choice" data-action="choice" data-index="${i}"><b>${['壹','贰','叁'][i]}</b><span><strong>${x.label}</strong><small>${x.hint}</small></span></button>`).join('')}</div><div class="bottom"><span class="muted">一念既起，山河有应。</span><button data-action="journal">翻阅往事</button></div>`;
}
function renderResult() {
  const entry = run.history.at(-1);
  return `<div class="eyebrow">本年结算</div><h1>一念落定，余响未歇</h1><span class="tag">${escapeHtml(entry.label)}</span><p class="scene">${escapeHtml(entry.result)}</p><div class="result"><span class="muted">此行所得</span><br><strong>修为 +${entry.gain}</strong><p style="margin-bottom:0;font-size:.88rem">这段经历已收入事件簿，并保存到本机演示存档。</p></div><button class="primary" data-action="next">${run.year === 3 ? '进入第四年' : '查看演示尾页'}</button><div class="bottom"><span class="muted">来时一身风雨，归时半卷山河。</span><button data-action="journal">查看事件簿</button></div>`;
}
function getUiSpec(pluginId) {
  return uiSpecs.find(spec => XianwenUI.matching(spec, run?.enabled_plugins.find(p => p.id === pluginId)));
}
function openPluginPanel(pluginId, itemId = null, notice = '') {
  const spec = getUiSpec(pluginId);
  if (!spec) return;
  const plugin = run.enabled_plugins.find(p => p.id === pluginId);
  const view = MockPluginHost.view(run, plugin);
  activePluginId = pluginId;
  activeItemId = itemId || view.characters[0]?.id || null;
  actionNotice = notice;
  modal.classList.add('spi-dialog');
  document.querySelector('#modal-body').innerHTML = XianwenUI.panel(spec, view, activeItemId, actionNotice);
  if (!modal.open) modal.showModal();
}
function openModal(type) {
  modal.classList.remove('spi-dialog');
  let html = '';
  if (type === 'journal') html = `<h2 id="modal-title">修行事件簿</h2><p class="muted">所行皆有迹，所遇皆成章。</p><div class="entry"><span class="eyebrow">第一年</span><h3>初入青石村</h3><p>你在村外落脚，开始每日吐纳的生活。</p></div><div class="entry"><span class="eyebrow">第二年</span><h3>山风送旧闻</h3><p>你从茶摊听说了北矿的旧事，留下了一卷旧竹简。</p></div>${run.history.map(e=>`<div class="entry"><span class="eyebrow">第 ${e.year} 年</span><h3>${escapeHtml(e.label)}</h3><p>${escapeHtml(e.result)}</p></div>`).join('')}`;
  if (type === 'plugins') html = `<h2 id="modal-title">本局扩展</h2><p class="muted">本局启用名单已在开局时锁定。以下信息来自本局演示存档。</p>${run.enabled_plugins.length ? `<ul class="dialog-list">${run.enabled_plugins.map(p=>`<li><strong>${escapeHtml(p.name || p.id)}</strong><span class="tag">本局已启用</span><small>ID ${escapeHtml(p.id)}　/　版本 ${escapeHtml(p.version)}　/　接口版本 ${escapeHtml(p.api_version)}</small><small>演示进度：已经历 ${Number(p.progress?.turns_observed)||0} 个回合</small>${getUiSpec(p.id) ? `<button class="text-link" data-action="plugin-panel" data-plugin="${escapeHtml(p.id)}">打开${escapeHtml(getUiSpec(p.id).entry.label)}</button>` : '<small>当前没有可用的界面声明</small>'}</li>`).join('')}</ul>` : '<p class="aside-note">本局未启用扩展。</p>'}<p class="aside-note">想更换扩展，请从开始页新开一局。这里没有局内开关。</p>`;
  if (type === 'people') html = `<h2 id="modal-title">人物志</h2><div class="entry"><h3>茶摊老者 <span class="tag">相识</span></h3><p>常年在青石村口卖茶。话不多，对山里的往事却知道不少。</p><p class="muted">初识于第二年 · 青石村口</p></div><h3>已知地点</h3><p>青石村口 · 北矿 · 落霞古涧</p>`;
  if (type === 'settings') html = `<h2 id="modal-title">阅卷设置</h2><p class="muted">演示剧情与扩展均为本地示例。</p><p>当前进度：第 ${run.year} 年 · 已启用 ${run.enabled_plugins.length} 个扩展</p><button class="secondary" data-action="home">返回开始页</button>`;
  if (type === 'about') html = `<h2 id="modal-title">关于这版界面</h2><p>这是一版独立的视觉与交互参考稿：从开始页选择新游戏或继续存档，开局前选择扩展，进入游戏后名单锁定。</p><p>剧情、插件及存档均为演示数据。真实插件读取、版本校验、游戏状态和存档迁移由项目正式实现负责。</p>`;
  document.querySelector('#modal-body').innerHTML = html;
  if (!modal.open) modal.showModal();
}
function handleAction(action, target) {
  if (action === 'plugin-panel' && run) { openPluginPanel(target.dataset.plugin); return; }
  if (action === 'plugin-select' && activePluginId) { openPluginPanel(activePluginId, target.dataset.id); return; }
  if (action === 'plugin-submit' && run && activePluginId) {
    const spec = getUiSpec(target.dataset.plugin);
    if (!spec || spec.plugin_id !== activePluginId || !spec.panel.actions.some(item => item.id === target.dataset.actionId)) return;
    const result = MockPluginHost.submit(run, { plugin_id:activePluginId, action_id:target.dataset.actionId, target_id:target.dataset.id, expected_version:run.state_version });
    if (result.ok) { writeSave(); renderGame(); }
    openPluginPanel(activePluginId, target.dataset.id, result.message);
    return;
  }
  if (action === 'home') { modal.close(); setScreen('home'); return; }
  if (action === 'about') { openModal('about'); return; }
  if (action === 'new') { selected = new Set(); setScreen('setup'); return; }
  if (action === 'toggle' && screen === 'setup') { const id=target.dataset.id; if (!PLUGINS.some(p=>p.id===id&&p.available)) return; selected.has(id)?selected.delete(id):selected.add(id); renderSetup(); return; }
  if (action === 'begin' && screen === 'setup') {
    if (readSave() && !window.confirm('开始新游戏将覆盖上次演示存档，确定继续吗？')) return;
    run = { schema_version:1, state_version:1, year:3, stage:'choice', cultivation:38, history:[], enabled_plugins:PLUGINS.filter(p=>p.available&&selected.has(p.id)).map(p=>({id:p.id,name:p.name,version:p.version,api_version:p.api_version,progress:MockPluginHost.initialProgress()})) };
    writeSave(); setScreen('game'); return;
  }
  if (action === 'resume') { const save=readSave(); if (save) { run=save; setScreen('game'); } else renderHome(); return; }
  if (action === 'game') { setScreen('game'); return; }
  if (action === 'choice' && run?.stage === 'choice') {
    const index = Number(target.dataset.index), choice = CHAPTERS[run.year]?.choices[index]; if (!choice) return;
    run.cultivation += choice.gain;
    run.history.push({year:run.year,label:choice.label,result:choice.result,gain:choice.gain});
    run.enabled_plugins.forEach(p=>{p.progress.turns_observed=(Number(p.progress.turns_observed)||0)+1;});
    run.stage='result'; run.state_version += 1; writeSave(); renderGame(); window.scrollTo(0,0); return;
  }
  if (action === 'next' && run?.stage === 'result') { if (run.year===3) {run.year=4;run.stage='choice';} else run.stage='ending'; run.state_version += 1; writeSave(); renderGame(); window.scrollTo(0,0); return; }
  if (['journal','plugins','people','settings'].includes(action) && run) openModal(action);
}
document.addEventListener('click', event => {const target=event.target.closest('[data-action]');if(target)handleAction(target.dataset.action,target);});
document.querySelector('#brand').addEventListener('click',()=>setScreen('home'));
document.querySelector('#close-modal').addEventListener('click',()=>modal.close());
render();
fetch('./plugin-ui.example.json').then(response => {
  if (!response.ok) throw Error('UI manifest unavailable');
  return response.json();
}).then(raw => { uiSpecs = [XianwenUI.validate(raw)]; render(); }).catch(() => { uiSpecs = []; render(); });
