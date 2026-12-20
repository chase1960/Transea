import {icon,esc,prices,time,date,impactColor,load,btn,textBtn,linkTo,pill,block,sourceLink,empty,
  section,panel,heading,tile,marketName,pendingPlans} from './common.js';
export async function loadRiskCenter(ctx) {
  const {root,watch,preview,base,request,actions,drawer,openDrawer,closeDrawer,toast,save,reloadBoard,authorize}=ctx;
  const main=watch.getElementById('monitor');
  let {reports,project}=ctx;
  if (reports.error) {
    main.innerHTML = heading('风险监控中心') + empty(esc(reports.error));
    return;
  }
  const purpose = {
    product_profile: '产品分析与检索策略',
    customer_translation: '客户展示内容中文翻译',
    signal_verification: '舆情原文核验',
    assessment: '初评与方案生成',
    regulation_search: 'AI 联网发现法规',
    regulation_search_eu: '欧盟官方条文补检',
    regulation_monitor_eu: '定时欧盟条文补检',
    regulation_monitor: '定时联网检索法规',
    ppwr_search: '法规联网搜索',
    risk_center: '风险分析',
    extraction: '资料提取',
    obligation_search: '补充义务检索',
    obligation_review: '补充条款复核',
  };
  const status = { success: '通过校验', failed: '失败', skipped: '跳过', running: '请求中' };
  let state = reports,
    calls,
    schedule,
    versions = [],
    history = [],
    items,
    scope = 'active',
    origin = 'all',
    level = 'all',
    busy = false,
    message = '';
  const watching = new Set(load('risk-' + project.id, []));
  const watchKey = (i) => i.evidence.document_symbol || i.evidence.original_url || i.title;
  const sourceName = (i) => esc(i.evidence.source);
  const rank = { 重大: 0, 高: 1, 中: 2, 低: 3, 暂无直接影响: 4 };
  async function reload(initial = false) {
    if (!preview) {
      [state, calls, schedule, versions, history, project] = await Promise.all([
        initial ? reports : request('/monitoring'),
        request(base + '/model-calls'),
        request(base+'/schedule'),
        request(base + '/versions'),
        request(base + '/decisions'),
        initial ? project : request(base),
      ]);
      if (ctx.signal.aborted) return;
      if (project.version !== ctx.project.version) return reloadBoard(project.id);
      ctx.reports = reports = state;
      actions.refreshOverview();
    }
    if (preview) versions = [{ number: 1, created: project.created, reason: '初始方案' }];
    items = [...(state.report?.items || [])].sort(
      (a, b) =>
        rank[a.level] - rank[b.level] || b.evidence.published.localeCompare(a.evidence.published),
    );
    render();
  }
  function render() {
    const active = items.filter((i) => i.relevant);
    const pending = pendingPlans(state);
    const sources = [
      ...new Set([
        'WTO ePing',
        ...(state.selected_sources || []),
        ...Object.keys(state.coverage || {}),
        ...items.map((i) => i.evidence.source),
      ]),
    ];
    const profile = state.monitoring || {};
    const versionOpen = main.querySelector('#versions')?.open;
    const high = active.filter((i) => ['高', '重大'].includes(i.level));
    const options = [
      ['active', '相关风险', active.length],
      ['watch', '我的关注', active.filter((i) => watching.has(watchKey(i))).length],
      ['excluded', '已排除', items.length - active.length],
      ['timeline', '时间线', items.length],
    ];
    const alerts = [
      message,
      state.stale ? '方案或信源已变化，请分析已存资讯后再处理草案。' : '',
      state.source_error,
      schedule?.results?.projects?.[project.id]?.analysis?.error,
    ].filter(Boolean);
    main.innerHTML =
      heading(
        '风险监控中心',
        preview
          ? pill('演示信号 · 未联网', 'amber')
          : btn('调用记录', 'audit', '', 'small', 'history') +
              btn('分析已存资讯', 'analyze', '', 'small'),
      ) +
      `<section class="panel plan-head"><div>${pill(state.stale ? '待更新' : state.report ? '已分析' : '待分析', state.stale || !state.report ? 'amber' : 'green')}
    <h2>${active.length} 条相关风险，${pending.length} 份草案待处理</h2>
    <p>${high.length} 条高影响及以上　·　${state.report ? '报告生成于 ' + time(state.report.created) : '暂无报告'}</p></div>
    ${preview ? '' : btn(busy ? '处理中…' : '刷新并分析', 'refresh-risk', '', 'primary', 'refresh')}</section>
    ${alerts.length ? '<div class="notice" role="status">' + alerts.map(esc).join('<br>') + '</div>' : ''}
    ${updateModule(pending, versionOpen)}
    <section class="panel">${section('风险资讯')}<div class="filters">
    <div class="tabs">${options.map(([k, t, n]) => btn(t + ' ' + n, 'scope', k, k === scope ? 'selected' : '')).join('')}</div>
    <select id="live-source" aria-label="资讯来源"><option value="all">全部信源</option>${sources.map((s) => `<option>${esc(s)}</option>`).join('')}</select>
    <select id="live-impact" aria-label="影响程度"><option value="all">全部影响</option><option>重大</option><option>高</option><option>中</option><option>低</option><option>暂无直接影响</option></select>
    </div><div id="event-list"></div></section>
    ${
      preview
        ? ''
        : panel(
            '监控状态',
            `<p>${esc(project.product.product_name)} · ${esc(marketName(project.product.destination))}市场 · ${profile.enabled === false ? '已暂停自动监控' : schedule.enabled ? (schedule.running ? '正在采集与分析' : '每 24 小时采集，下次 ' + time(schedule.next_check)) : '手动采集'}</p>
            <p class="muted">${profile.status === 'ready' ? esc(profile.category || '已生成检索策略') + ' · ' + esc(profile.hs ? 'HS ' + profile.hs : profile.hs_status) : '首次刷新时将根据产品资料生成检索词。'} </p>
            ${profile.status === 'ready' && state.coverage_note ? `<p class="muted">${esc(state.coverage_note)}</p>` : ''}
            <details><summary>查看信源与检索条件</summary>
            ${profile.keywords?.length ? block('实际使用的外文检索词', esc([...new Set([...profile.keywords, ...(profile.local_terms || [])])].join('、'))) : ''}
            ${sources
              .map((name) => {
                const info = state.coverage?.[name];
                return `<div class="row">${tile(name === 'WTO ePing' ? 'globe' : 'radar')}<span class="grow">${esc(name)}
                <small>上次成功采集　${time(info?.last_success)}</small>
                <small>${esc([...(info?.terms || []), ...(info?.risk_terms || []), ...(info?.members || []), ...(info?.searches || []).flatMap((s) => Object.values(s))].join('、'))}</small>
                </span>${info?.error ? pill('采集失败', 'red') : info ? `命中 ${info.matched} 条` : '待采集'}</div>`;
              })
              .join('')}</details>`,
            btn(
              profile.enabled === false ? '启用自动监控' : '暂停自动监控',
              'toggle-monitor',
              '',
              'small',
            ),
          )
    }`;
    if (!sources.includes(origin)) origin = 'all';
    main.querySelector('#live-source').value = origin;
    main.querySelector('#live-impact').value = level;
    main
      .querySelectorAll('[data-action=analyze],[data-action=refresh-risk]')
      .forEach((el) => (el.disabled = busy));
    renderList();
  }
  function renderList() {
    const list = items.filter(
      (i) =>
        (scope === 'timeline' || (scope === 'excluded' ? !i.relevant : i.relevant)) &&
        (scope !== 'watch' || watching.has(watchKey(i))) &&
        (origin === 'all' || origin === i.evidence.source) &&
        (level === 'all' || level === i.level),
    );
    if (scope === 'timeline')
      list.sort((a, b) => b.evidence.published.localeCompare(a.evidence.published));
    main.querySelector('#event-list').innerHTML =
      list
        .map(
          (i) => `<article class="row event">
      <div class="grow"><div class="meta">${pill(i.relevant ? esc(i.level) + '影响' : '已排除', impactColor[i.level])} ${sourceName(i)} ${i.evidence.unverified ? pill('待核实舆情', 'amber') : ''} <em></em> ${esc(date(i.evidence.published))}</div>
      <h3>${esc(i.title)}</h3><p>${esc(i.relevant ? i.impact : i.reason)}</p></div>
      <div class="actions">${i.relevant ? btn(watching.has(watchKey(i)) ? '已关注' : '关注', 'follow-live', i.source_id, 'text-btn') : ''}
      ${btn({ adopt: '已采纳', reject: '已保留原方案', defer: '已暂缓' }[state.decisions[i.source_id]?.action] || (i.draft ? '查看草案' : '查看证据'), 'live-detail', i.source_id, 'small')}</div></article>`,
        )
        .join('') || empty(state.report ? '没有匹配的事件' : '刷新并分析后可查看项目相关风险');
  }
  actions.scope = (id) => {
    scope = id;
    render();
  };
  actions['toggle-monitor'] = async () => {
    if(!await authorize('切换自动监控', state.monitoring.enabled?'暂停此项目的自动采集':'允许此项目参与定时采集与分析')) return;
    await request(base + '/monitoring', 'PUT', { enabled: !state.monitoring.enabled });
    await reload();
  };
  actions.syncReport = async () => {
    if (!busy) await reload();
  };
  await reload(true);

  function updateModule(pending, open) {
    const labels = { adopt: '已切换', defer: '已暂缓', reject: '保留原方案', restore: '已恢复' };
    const rows = versions
      .map(
        (v, i) => `<div class="row">${tile(i ? 'history' : 'check', i ? 'blue' : 'green')}
        <div class="grow"><strong>v${v.number}　${esc(v.reason)}</strong><small>${time(v.created)}</small></div>
        ${i ? textBtn('对比与恢复', 'compare', v.number) : pill('执行中', 'green')}</div>`,
      )
      .join('');
    const choices = history
      .map(
        (h) =>
          `<div class="row">${pill(labels[h.action], 'blue')}<div class="grow"><strong>${esc(h.title)}</strong><p>${esc(h.reason)} ${sourceLink(h.url, '来源')}</p><small>${time(h.created)}</small></div>v${h.base_version}${h.result_version !== h.base_version ? ' → v' + h.result_version : ''}</div>`,
      )
      .join('');
    const paths = project.plan.paths
      .map(
        (p, i) =>
          `<button class="row" data-action="path" data-id="${i}">${tile('route')}<span class="grow"><strong>${esc(p.name)}</strong><small>${prices(p.one_time_cny)} · ${p.duration_days} 天</small></span>${icon('chevron')}</button>`,
      )
      .join('');
    return `<section class="panel" id="updates">${section('方案更新', linkTo('roadmap.html', '当前方案 v' + project.version, 'version'))}
      ${
        pending
          .map(
            (
              i,
            ) => `<button data-action="live-detail" data-id="${esc(i.source_id)}" class="row proposal">${tile('history', 'amber')}<span class="grow">
      <strong>${esc(i.title)}</strong><small>${esc(i.evidence.source)} · ${i.draft.original_days} → ${i.draft.proposed_days} 天 · ${prices(i.draft.original_cny)} → ${prices(i.draft.proposed_cny)}</small></span>${pill('待确认', 'amber')}${icon('chevron')}</button>`,
          )
          .join('') || `<p>${state.stale ? '报告待更新，请重新分析。' : '暂无待确认的新方案。'}</p>`
      }
      <details id="versions" ${open ? 'open' : ''}><summary>版本与处理记录</summary>${rows}${choices ? block('处理记录', choices) : ''}${paths ? block('方案路径', paths) : ''}</details></section>`;
  }
  async function compare(id) {
    const { plan } = project;
    const { tasks } = plan;
    const old = (await request(base + '/versions/' + id)).plan;
    const show = (t) =>
      t
        ? esc(t.owner + ' · ' + t.priority + ' · ' + t.days + ' 天 · ' + t.suggested_finish) +
          '<br>' +
          (t.risk_actions?.some((a) => !a.extra_cny) ? '待询价' : prices([t.min_cny, t.max_cny])) +
          (t.risk_actions || []).map((a) => '<br>' + esc(a.action)).join('')
        : '未安排';
    const changes = tasks
      .map((t) => {
        const prev = old.tasks.find((o) => o.id === t.id);
        return JSON.stringify(t) === JSON.stringify(prev)
          ? ''
          : block(
              esc(t.title),
              'v' + id + '　' + show(prev) + '<br>v' + project.version + '　' + show(t),
            );
      })
      .join('');
    openDrawer(
      '对比 v' + id + ' 和当前方案',
      block(
        '工期和费用',
        old.duration_days +
          ' → ' +
          plan.duration_days +
          ' 天<br>' +
          prices(old.cost.one_time) +
          ' → ' +
          prices(plan.cost.one_time),
      ) + (changes || empty('任务安排一致')),
      btn('取消', 'close') + btn('恢复此版本', 'restore-plan', id, 'primary'),
    );
  }
  Object.assign(actions, {
    path: (i) => {
      const p = project.plan.paths[i];
      openDrawer(
        p.name,
        block('预计费用与工期', prices(p.one_time_cny) + ' · ' + p.duration_days + ' 天') +
          block('取舍', esc(p.tradeoff)) +
          (p.remaining_risk ? block('剩余风险', esc(p.remaining_risk)) : ''),
      );
    },
    compare,
    'restore-plan': (id) =>
      openDrawer(
        '恢复 v' + id,
        `<p>将创建一个新的执行版本，保留当前方案及处理记录。任务进度需重新确认。</p><label>恢复理由<input id="restore-reason" required maxlength="500"></label>`,
        btn('取消', 'close') + btn('确认恢复', 'confirm-restore', id, 'primary'),
      ),
    'confirm-restore': async (id) => {
      const reason = drawer.querySelector('#restore-reason').value.trim();
      if (!reason) throw Error('请填写恢复理由');
      await request(base + '/versions/' + id + '/restore', 'POST', {
        expected_version: project.version,
        reason,
      });
      await reloadBoard(project.id);
    },
  });

  function draftDetails(draft) {
    if (!draft) return '';
    const cost = prices;
    const summary = (t) =>
      `${esc(t.owner)} · ${esc(t.priority)} · ${t.days} 天<br>${prices([t.min_cny, t.max_cny])}<br>${esc(t.suggested_start)} 至 ${esc(t.suggested_finish)}`;
    const diff = (draft.comparison || [])
      .map(({ before, after, action }) =>
        block(
          esc(before.title),
          `<div class="comparison"><div><small>原方案</small>${summary(before)}</div><div><small>新方案</small>${summary(after)}</div></div>${action ? esc(action) + '<br>' + esc(draft.changes.find((c) => c.task_id === before.id)?.basis) : ''}`,
        ),
      )
      .join('');
    const changes =
      diff ||
      draft.changes
        .map((change) =>
          block(
            esc(change.title),
            esc(
              `${change.owner} · ${change.original_priority} → ${change.priority} · 增加 ${change.extra_days} 天 · ${cost(change.extra_cny)}`,
            ) +
              '<br>' +
              esc(change.action) +
              '<br>' +
              esc(change.basis),
          ),
        )
        .join('');
    return (
      block(
        '方案调整草案',
        esc(
          `按方案 v${draft.base_version} 单独测算，工期 ${draft.original_days} → ${draft.proposed_days} 天，预计费用 ${cost(draft.original_cny)} → ${cost(draft.proposed_cny)}`,
        ),
      ) + changes
    );
  }

  function reviewControls(item) {
    if (!item.draft) return '';
    const previous = state.decisions[item.source_id];
    if (previous?.action === 'adopt')
      return block(
        '已采纳',
        linkTo('risks.html#updates', '查看 v' + previous.result_version + ' 的更新记录'),
      );
    if (previous?.action === 'reject') return block('已保留当前方案', esc(previous.reason));
    if (state.stale || !pendingPlans(state).some((p) => p.source_id === item.source_id))
      return block('草案已过期', '请关闭详情并点击“分析已存资讯”更新草案。');
    return `${previous ? block('已暂缓', esc(previous.reason)) : ''}
      <label class="field">处理理由<input id="decision-reason" required maxlength="500" placeholder="填写审批意见"></label>
      <div class="filters" style="margin-top:12px">
        ${btn('切换到新方案', 'switch-draft', item.source_id, 'primary')}
        ${btn('暂缓', 'defer-draft', item.source_id)}
        ${btn('保留当前方案', 'keep-draft', item.source_id)}
      </div>`;
  }

  async function decide(action, item) {
    const field = root.querySelector('#decision-reason');
    if (!field?.value.trim()) {
      field?.focus();
      toast('请填写处理理由');
      return;
    }
    const controls = root.querySelectorAll('[data-action$="-draft"]');
    controls.forEach((el) => (el.disabled = true));
    try {
      if(!await authorize({switch:'切换到新方案',keep:'保留当前方案',defer:'暂缓处理'}[action],item.title+'\n'+field.value.trim())) {
        controls.forEach(el=>el.disabled=false);
        return;
      }
      const result = await request('/remediation', 'POST', {
        report_id: state.report_id,
        source_id: item.source_id,
        expected_version: item.draft.base_version,
        action: {switch:'adopt',keep:'reject',defer:'defer'}[action],
        reason: field.value.trim(),
      });
      closeDrawer();
      await reload();
      message =
        action === 'switch'
          ? '已生成执行方案 v' + result.result_version + '，可在方案更新记录中查看。'
          : action === 'keep'
            ? '已保留当前方案 v' + result.result_version + '。'
            : '已暂缓，您可以稍后继续处理。';
      render();
    } catch (error) {
      toast(error.message);
      controls.forEach((el) => (el.disabled = false));
    }
  }

  function detail(item) {
    const e = item.evidence;
    const advice = (item.advice || '').replace(/[a-zA-Z_]+/g, (id) =>
      item.task_ids?.includes(id) ? state.report.task_titles[id] : id,
    );
    const evidence = e.details
      ? [e.details.products, e.details.description]
      : [...new Set(Object.values(e.evidence || {}))];
    const url = /^https:\/\//i.test(e.original_url)
      ? `<a href="${esc(e.original_url)}" target="_blank" rel="noopener noreferrer" class="text-btn">打开原文 ${icon('external')}</a>`
      : '';
    openDrawer(
      item.relevant ? '风险依据与建议' : '排除依据',
      `
      <h2>${esc(item.title)}</h2><p class="muted small">${sourceName(item)} · ${esc(date(e.published))} · ${esc(e.document_symbol || '行业观察')}</p>
      ${block('判断理由', esc(item.reason))}${block('商业影响', esc(item.impact))}
      ${block('建议行动', esc(advice))}${block('后续核查', esc(item.next_check))}
      ${url}
      <details class="drawer-block"><summary>查看信源原文</summary>
        ${block('原文标题', esc(e.title))}
        ${block('原文摘录', esc(evidence.filter(Boolean).join(' ') || e.excerpt || e.title))}
      </details>
      ${item.official_check ? block('舆情核验', esc(item.official_check.status) + item.official_check.sources.map((s) => '<details><summary>查看核验原文</summary><p>' + esc(s.excerpt) + '</p>' + sourceLink(s.url) + '</details>').join('')) : ''}
      ${draftDetails(item.draft)}
      ${reviewControls(item)}
      ${item.task_ids?.length ? block('关联任务', item.task_ids.map((id) => esc(state.report.task_titles[id] || id)).join('、')) : ''}
      `,
      (preview || !item.call_id ? '' : btn('查看模型调用', 'audit-detail', item.call_id)) +
        btn('关闭', 'close', '', 'primary'),
    );
  }

  function historyDrawer() {
    openDrawer(
      'DeepSeek 调用记录',
      `<p>已请求 ${calls.attempted} 次，成功 ${calls.succeeded} 次。跳过的步骤单独列出。</p>
      ${
        calls.items
          .map(
            (
              c,
            ) => `<section class="drawer-block"><h3>#${c.id} · ${esc(purpose[c.purpose])} · ${esc(status[c.status])}</h3>
        <p>${time(c.started)} · ${esc(c.model || '未调用')} ${c.usage?.total_tokens ? ' · ' + Number(c.usage.total_tokens) + ' tokens' : ''}</p>
        ${c.error ? `<p>${esc(c.error)}</p>` : ''}
        ${textBtn('输入来源与返回内容', 'audit-detail', c.id, 'arrow')}</section>`,
          )
          .join('') || '<p>暂无记录</p>'
      }`,
      btn('关闭', 'close'),
    );
  }

  async function auditDetail(id) {
    const c = await request(base + '/model-calls/' + id);
    const pretty = (value) => {
      if (typeof value === 'string') {
        try {
          value = JSON.parse(value);
        } catch {
          return esc(value);
        }
      }
      return esc(JSON.stringify(value, null, 2));
    };
    const pre = (value) =>
      `<pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px">${pretty(value)}</pre>`;
    const messages =
      c.request?.messages
        .map((m) => block(m.role === 'system' ? '系统提示词' : '实际输入', pre(m.content)))
        .join('') || '';
    openDrawer(
      '调用 #' + c.id + ' · ' + purpose[c.purpose],
      `
      ${block('请求状态', esc([status[c.status], c.model, c.http_status, c.error].filter(Boolean).join(' · ')))}
      ${block('开始 / 结束', time(c.started) + ' / ' + (c.finished ? time(c.finished) : '处理中'))}
      ${block('输入来源', Object.values(c.sources).map(esc).join('<br>'))}
      <details class="drawer-block"><summary>查看原始请求与响应</summary>${messages}${block('返回内容', pre(c.response || '无'))}</details>
      ${c.usage ? block('用量', pre(c.usage)) : ''}`,
      btn('所有调用', 'audit') + btn('关闭', 'close', '', 'primary'),
    );
  }

  async function analyze(refresh) {
    if (busy || !await authorize(refresh?'刷新并分析':'分析已存资讯',refresh?'将联网采集当前项目的信源并调用已配置的模型。' : '将调用已配置的模型分析当前项目已保存的资讯。')) return;
    busy = true;
    message = refresh ? '正在按项目采集信源并分析风险…' : '正在分析已保存的资讯…';
    render();
    const notes = [];
    try {
      if (refresh) {
        const result = await request('/monitoring', 'POST', {approved:true});
        if (result.error || result.analysis?.error) throw Error(result.error || result.analysis.error);
        notes.push(
          {
            empty: '本次未发现可分析的资讯。',
            generated: '风险报告已生成。',
            cached: '没有新变化，已复用上次报告。',
          }[result.analysis.status] || '采集完成。',
        );
      } else {
        const result = await request(base + '/risk-center', 'POST', {approved:true});
        notes.push(result.cached ? '输入相同，已复用保存的报告。' : '风险报告已生成。');
      }
    } catch (error) {
      notes.push(error.message);
    } finally {
      message = notes.join(' ');
      busy = false;
      try {
        await reload();
      } catch (error) {
        message += ' ' + error.message;
        render();
      }
    }
  }

  for(const area of [root,watch]) area.addEventListener('click', (event) => {
    const target = event.target.closest('[data-action]');
    if (!target) return;
    const { action, id } = target.dataset;
    const item = items.find((i) => i.source_id === id);
    if (item && action.endsWith('-draft')) decide(action.split('-')[0], item);
    if (action === 'live-detail' && item) detail(item);
    if (action === 'follow-live' && item) {
      const key = watchKey(item);
      if (watching.has(key)) watching.delete(key);
      else watching.add(key);
      save('risk-' + project.id, [...watching]);
      render();
    }
    if (action === 'audit') historyDrawer();
    if (action === 'audit-detail') auditDetail(id).catch((error) => toast(error.message));
    if (action === 'refresh-risk' || action === 'analyze') analyze(action === 'refresh-risk');
  });
  main.addEventListener('change', (event) => {
    const { id, value } = event.target;

    if (id === 'live-scope') scope = value;
    if (id === 'live-source') origin = value;
    if (id === 'live-impact') level = value;
    renderList();
  });
}
