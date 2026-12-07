/* Browser-only stand-in for B/A's future action routing and core settlement. */
(function () {
  function initialProgress() { return { turns_observed: 0, affinity: 2, talked_year: null, quest_status: '未接取', reward_claimed: false }; }
  function progress(plugin) { return { ...initialProgress(), ...plugin.progress }; }
  function view(run, plugin) {
    const state = progress(plugin);
    const canTalk = state.talked_year !== run.year;
    const canAccept = state.affinity >= 3 && state.quest_status === '未接取';
    const canComplete = run.year >= 4 && state.quest_status === '已接受' && !state.reward_claimed;
    return { state_version: run.state_version, characters: [{
      id: 'official-example.alan', name: '阿岚', subtitle: '落霞古涧 · 采药人', affinity: state.affinity,
      quest_status: state.quest_status,
      actions: {
        talk: { enabled: canTalk, reason: '本年已交谈，请来年再访' },
        accept_quest: { enabled: canAccept, reason: state.affinity < 3 ? '好感达到 3 后开放' : '委托已接受' },
        complete_quest: { enabled: canComplete, reason: run.year < 4 ? '第四年才可交还' : '请先接受委托' }
      }
    }] };
  }
  function submit(run, request) {
    const plugin = run.enabled_plugins.find(p => p.id === request.plugin_id);
    if (!plugin || request.plugin_id !== 'official-example' || request.target_id !== 'official-example.alan') return { ok:false, message:'本局没有这个人物行动。' };
    if (request.expected_version !== run.state_version) return { ok:false, message:'状态已更新，请刷新人物面板后重试。' };
    const state = progress(plugin);
    const available = view(run, plugin).characters[0].actions[request.action_id]?.enabled;
    if (!available) return { ok:false, message:'当前条件不满足，行动没有提交。' };
    let message = '';
    if (request.action_id === 'talk') { state.affinity += 1; state.talked_year = run.year; message = '你与阿岚谈起山中的药草。她对你多了几分信任，好感 +1。'; }
    else if (request.action_id === 'accept_quest') { state.quest_status = '已接受'; message = '阿岚请你帮忙找回遗失的药篓。你接下了这份委托。'; }
    else if (request.action_id === 'complete_quest') { state.quest_status = '已完成'; state.reward_claimed = true; run.cultivation += 3; message = '你将药篓交还阿岚。她分你一株灵草，修为 +3，并与你约好日后再见。'; }
    else return { ok:false, message:'未知行动。' };
    plugin.progress = state;
    run.state_version += 1;
    return { ok:true, message, state_version:run.state_version, view:view(run,plugin) };
  }
  window.MockPluginHost = { initialProgress, view, submit };
})();
