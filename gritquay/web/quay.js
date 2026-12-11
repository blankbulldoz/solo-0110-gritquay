const element = id => document.getElementById(id);
const errors = {
  stale_route: '现场代次已变化，请刷新后再交接。', stale_pace: '设置已更新，请刷新后再保存。',
  too_much_debt: '积压超出交接窗口。请先等待镜写。', relay_paused: '有积压且派发已暂停。',
  candidate_behind: '候补站在窗口内没有追齐，读写站仍照常服务。',
  handover_in_progress: '已有交接正在进行。', writers_draining: '现有写入仍在处理，请稍后重试。',
  station_unavailable: '有站点暂时不可联接。', already_serving: '目标已是读写站。'
};
const state = {bay: null, labels: {}, sites: {}, board: null, pages: [0], page: 0, loading: false};
const root = () => `/quay/${state.bay}`;
const text = (id, value) => { element(id).textContent = value; };

async function api(path, data) {
  const options = data ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)} : {};
  const response = await fetch(path, options);
  const value = await response.json();
  if (!response.ok) throw new Error(errors[value.error] || '请求未完成，请检查输入和现场状态。');
  return value;
}

function table(target, headings, records) {
  const node = document.createElement('table');
  const heading = node.createTHead().insertRow();
  for (const label of headings) {
    const cell = document.createElement('th');
    cell.textContent = label;
    heading.append(cell);
  }
  const body = node.createTBody();
  for (const record of records) {
    const row = body.insertRow();
    for (const value of record) row.insertCell().textContent = value;
  }
  element(target).replaceChildren(node);
}

async function loadBoard(resetPace = false) {
  const bay = state.bay;
  const value = await api(`${root()}/board`);
  if (bay !== state.bay) return;
  state.board = value;
  text('connection', '入口在线');
  text('live-name', state.sites[value.route.site]);
  text('next-name', state.sites[value.target]);
  text('generation', value.route.generation);
  text('live-head', value.source.head);
  text('next-head', value.candidate.head);
  text('pending', value.source.pending);
  text('messages', value.messages.available ? value.messages.queued : '暂不可用');
  text('sync-state', value.caught_up ? '当前采样已对齐' : value.pace.paused ? '已停派' : '等待落地');
  if (resetPace || !element('pace').dataset.edited) {
    element('pace').dataset.edited = '';
    element('pace').dataset.revision = value.pace.revision;
    element('batch').value = value.pace.batch;
    element('period').value = value.pace.period_ms;
    element('pause').checked = value.pace.paused;
  }
  element('handover').disabled = state.loading || !value.within_window || Boolean(value.pace.paused && value.source.pending);
  element('save').disabled = state.loading;
}

async function loadTrail() {
  const bay = state.bay;
  const page = state.page;
  const items = await api(`${root()}/trail?after=${state.pages[page]}`);
  if (bay !== state.bay || page !== state.page) return;
  element('trail').replaceChildren(...items.map(item => {
    const entry = document.createElement('li');
    const local = new Date(Math.floor(item.at_ns / 1e6)).toLocaleTimeString('zh-CN');
    const d = item.detail;
    entry.textContent = item.kind === 'handover' ? `${local}　${state.sites[d.before.site]}交接给${state.sites[d.after.site]}，代次 ${d.after.generation}，已接收 ${d.head}` : `${local}　镜写设置 ${d.revision}，${d.paused ? '停派' : '接续派发'}，每轮 ${d.batch} 件`;
    return entry;
  }));
  if (items.length === 100) state.pages[page + 1] = items.at(-1).id;
  element('previous').disabled = page === 0;
  element('more').disabled = items.length < 100;
}

async function action(run) {
  if (state.loading) return;
  state.loading = true;
  element('handover').disabled = element('save').disabled = true;
  text('notice', '');
  try { await run(); }
  catch (error) { text('notice', error.message); }
  finally { state.loading = false; await loadBoard().catch(() => text('connection', '入口未响应')); }
}

function choose(bay) {
  state.bay = bay;
  state.board = null;
  state.pages = [0];
  state.page = 0;
  for (const button of element('bays').children) {
    if (button.dataset.bay === bay) button.setAttribute('aria-current', 'true');
    else button.removeAttribute('aria-current');
  }
  text('bay-title', state.labels[bay]);
  text('audit-result', '两站各自采样。写入停止且镜写追平后，可核签最终结果。');
  text('roll-state', '输入该舱卷号可查看已存分段和封卷状态。');
  for (const id of ['audit-table', 'roll-parts', 'trail']) element(id).replaceChildren();
  for (const id of ['handover', 'save', 'previous', 'more']) element(id).disabled = true;
  element('download').hidden = true;
  element('roll').value = '';
  element('pace').dataset.edited = '';
  action(() => Promise.all([loadBoard(true), loadTrail()]));
}

element('refresh').onclick = () => action(() => Promise.all([loadBoard(), loadTrail()]));
element('handover').onclick = () => action(async () => {
  const board = state.board;
  const result = await api(`${root()}/handover`, {generation: board.route.generation, target: board.target});
  text('notice', `已交给${state.sites[result.site]}，代次 ${result.generation}。`);
  await loadTrail();
});
element('pace').oninput = () => { element('pace').dataset.edited = '1'; };
element('pace').onsubmit = event => {
  event.preventDefault();
  action(async () => {
    const form = element('pace');
    const saved = await api(`${root()}/pace`, {revision: Number(form.dataset.revision), paused: element('pause').checked,
      batch: element('batch').valueAsNumber, period_ms: element('period').valueAsNumber});
    text('notice', `镜写设置 ${saved.revision} 已应用。`);
    await Promise.all([loadBoard(true), loadTrail()]);
  });
};
element('roll-form').onsubmit = event => {
  event.preventDefault();
  action(async () => {
    const bay = state.bay;
    const roll = element('roll').value;
    const value = await api(`${root()}/roll/${encodeURIComponent(roll)}`);
    if (bay !== state.bay) return;
    text('roll-state', value.sealed ? `已封卷，${value.sealed.bytes} 字节。` : value.parts.length ? '尚未封卷。' : '未收到此卷的分段。');
    table('roll-parts', ['段号', '字节', '摘要前缀'], value.parts.map(part => [part.slot, part.bytes, part.sha256.slice(0, 16)]));
    const download = element('download');
    download.hidden = !value.sealed;
    download.href = `${root()}/data/${encodeURIComponent(roll)}`;
    download.download = `${roll}.bin`;
  });
};
element('reconcile').onclick = () => action(async () => {
  const bay = state.bay;
  const value = await api(`${root()}/reconcile`);
  if (bay !== state.bay) return;
  text('audit-result', value.equal ? '两份采样一致。' : '两份采样有差异，请结合两站进度复核。');
  table('audit-table', ['站点', '接收位置', '回执', '分段', '封卷', '待落地'], Object.values(value.sites).map(site =>
    [state.sites[site.site], site.head, site.counts.receipts, site.counts.parts, site.counts.seals, site.pending]));
});
element('previous').onclick = () => action(() => { state.page--; return loadTrail(); });
element('more').onclick = () => action(() => { state.page++; return loadTrail(); });
api('/quay/bays').then(value => {
  Object.assign(state, {labels: value.bays, sites: value.sites});
  for (const [bay, label] of Object.entries(state.labels)) {
    const button = document.createElement('button');
    button.textContent = label;
    button.dataset.bay = bay;
    button.onclick = () => { if (!state.loading) choose(bay); };
    element('bays').append(button);
  }
  choose(Object.keys(state.labels)[0]);
  setInterval(() => { if (!state.loading) loadBoard().catch(() => text('connection', '入口未响应')); }, 2500);
}).catch(() => text('connection', '入口未响应'));
