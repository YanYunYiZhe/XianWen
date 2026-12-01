import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const root = dirname(fileURLToPath(import.meta.url));
const read = name => readFileSync(join(root, name), 'utf8');
const spec = JSON.parse(read('plugin-ui.example.json'));
const elements = Object.fromEntries(
  ['#app', '#topnav', '#modal', '#modal-body', '#brand', '#close-modal'].map(id => [id, {
    innerHTML: '', open: false,
    classList: { add() {}, remove() {} },
    showModal() { this.open = true; },
    close() { this.open = false; },
    addEventListener() {}
  }])
);
const storage = new Map();
const sandbox = {
  document: { querySelector: id => elements[id], addEventListener() {} },
  scrollTo() {}, confirm: () => true,
  localStorage: {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value)
  },
  fetch: async () => ({ ok: true, json: async () => spec }),
  console
};
sandbox.window = sandbox;
const context = vm.createContext(sandbox);
for (const file of ['ui-spi.js', 'mock-plugin-host.js', 'app.js']) {
  vm.runInContext(read(file), context, { filename: file });
}
const run = source => vm.runInContext(source, context);
const save = () => JSON.parse([...storage.values()][0]);
await new Promise(resolve => setImmediate(resolve));

assert.equal(run('uiSpecs.length'), 1);
const ui = sandbox.XianwenUI;
const renamed = { ...spec, plugin_id: 'another-story', entry: { ...spec.entry, label: '江湖来客' } };
assert.match(ui.entries([ui.validate(renamed)], [{ id: 'another-story', version: '0.1.0', api_version: '2' }]), /江湖来客/);
assert.equal(ui.entries([spec], [{ id: spec.plugin_id, version: '9.0', api_version: '2' }]), '');

run("handleAction('new',{})");
run("handleAction('toggle',{dataset:{id:'official-example'}})");
run("handleAction('begin',{})");
assert.match(elements['#topnav'].innerHTML, /山中故人/);
run("handleAction('plugin-panel',{dataset:{plugin:'official-example'}})");
assert.match(elements['#modal-body'].innerHTML, /阿岚/);

const submit = actionId => run(`handleAction('plugin-submit',{dataset:{plugin:'official-example',id:'official-example.alan',actionId:'${actionId}'}})`);
submit('talk');
assert.equal(save().enabled_plugins[0].progress.affinity, 3);
submit('talk');
assert.equal(save().enabled_plugins[0].progress.affinity, 3);
submit('accept_quest');
assert.equal(save().enabled_plugins[0].progress.quest_status, '已接受');
run("handleAction('choice',{dataset:{index:'0'}})");
run("handleAction('next',{})");
submit('complete_quest');
const afterReward = save();
assert.equal(afterReward.enabled_plugins[0].progress.quest_status, '已完成');
submit('complete_quest');
assert.equal(save().cultivation, afterReward.cultivation);

run("run=null;handleAction('home',{});handleAction('resume',{})");
assert.match(elements['#topnav'].innerHTML, /山中故人/);
run("handleAction('plugin-panel',{dataset:{plugin:'official-example'}})");
assert.match(elements['#modal-body'].innerHTML, /已完成/);
run("handleAction('new',{});handleAction('begin',{})");
assert.doesNotMatch(elements['#topnav'].innerHTML, /山中故人/);

console.log('Frontend SPI demo checks passed.');
