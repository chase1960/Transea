async function loadRiskCenter() {
  if (reports.error) {
    main.innerHTML = heading('风险监控中心') + empty(esc(reports.error));
    return;
  }
  const purpose = {
    assessment: '初评与方案生成',
    regulation_search: 'AI 联网发现法规',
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
      [state, calls, schedule] = await Promise.all([
        initial ? reports : request(base + '/risk-center'),
        request(base + '/model-calls'),
        request('/monitor/schedule'),
      ]);
      reports = state;
      shell();
    }
    items = [...(state.report?.items || [])].sort(
      (a, b) => rank[a.level] - rank[b.level] || b.evidence.published.localeCompare(a.evidence.published),
    );
    render();
  }
  function render() {
    const active = items.filter((i) => i.relevant);
    const pending = active.filter(
      (i) => i.draft && !['adopt', 'reject'].includes(state.decisions[i.source_id]?.action),
    );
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
      schedule?.results['WTO ePing']?.error,
    ].filter(Boolean);
    main.innerHTML =
      heading(
        '风险监控中心',
        preview
          ? ''
          : btn('调用记录', 'audit', '', 'small', 'history') + btn('分析已存资讯', 'analyze', '', 'small'),
      ) +
      `<section class="panel plan-head"><div>${pill(state.stale ? '待更新' : state.report ? '已分析' : '待分析', state.stale || !state.report ? 'amber' : 'green')}
    <h2>${active.length} 条相关风险，${pending.length} 份草案待处理</h2>
    <p>${high.length} 条高影响及以上　·　${state.report ? '报告生成于 ' + time(state.report.created) : '暂无报告'}</p></div>
    ${preview ? '' : btn(busy ? '处理中…' : '刷新并分析', 'refresh-risk', '', 'primary', 'refresh')}</section>
    ${alerts.length ? '<div class="notice" role="status">' + alerts.map(esc).join('<br>') + '</div>' : ''}
    <section class="panel"><div class="filters">
    <div class="tabs">${options.map(([k, t, n]) => btn(t + ' ' + n, 'scope', k, k === scope ? 'selected' : '')).join('')}</div>
    <select id="live-source" aria-label="资讯来源"><option value="all">全部信源</option><option>WTO ePing</option><option>APPLiA</option></select>
    <select id="live-impact" aria-label="影响程度"><option value="all">全部影响</option><option>重大</option><option>高</option><option>中</option><option>低</option><option>暂无直接影响</option></select>
    </div><div id="event-list"></div></section>
    ${
      preview
        ? ''
        : panel(
            '监控状态',
            `<p class="muted">${schedule.enabled ? (schedule.running ? '正在采集与分析' : '每 24 小时采集 · 下次 ' + time(schedule.next_check)) : '手动采集'}</p>` +
              ['WTO ePing', 'APPLiA']
                .map(
                  (name) =>
                    `<div class="row">${tile(name === 'APPLiA' ? 'radar' : 'globe')}<span class="grow">${name} · ${name === 'APPLiA' ? '行业观察' : '官方通报'}<small>上次成功采集　${time(state.sources[name])}</small></span>收录 ${items.filter((i) => i.evidence.source === name).length} 条</div>`,
                )
                .join(''),
            textBtn('查看 ' + calls.attempted + ' 次调用', 'audit'),
          )
    }`;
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
    if (scope === 'timeline') list.sort((a, b) => b.evidence.published.localeCompare(a.evidence.published));
    main.querySelector('#event-list').innerHTML =
      list
        .map(
          (i) => `<article class="row event">
      <div class="grow"><div class="meta">${pill(i.relevant ? esc(i.level) + '影响' : '已排除', impactColor[i.level])} ${sourceName(i)} <em></em> ${esc(date(i.evidence.published))}</div>
      <h3>${esc(i.title)}</h3><p>${esc(i.relevant ? i.impact : i.reason)}</p></div>
      <div class="actions">${i.relevant ? btn(watching.has(watchKey(i)) ? '已关注' : '关注', 'follow-live', i.source_id, 'text-btn') : ''}
      ${btn({ adopt: '已采纳', reject: '已拒绝', defer: '已暂缓' }[state.decisions[i.source_id]?.action] || (i.draft ? '查看草案' : '查看证据'), 'live-detail', i.source_id, 'small')}</div></article>`,
        )
        .join('') || empty(state.report ? '没有匹配的事件' : '刷新并分析后可查看项目相关风险');
  }
  actions.scope = (id) => {
    scope = id;
    render();
  };
  await reload(true);
  function draftDetails(draft) {
    if (!draft) return '';
    const cost = (interval) => (interval ? interval.map(money).join(' – ') : '待询价');
    const changes = draft.changes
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
      return block('已采纳', linkTo('updates.html', '查看 v' + previous.result_version + ' 的更新记录'));
    if (previous?.action === 'reject') return block('已拒绝', esc(previous.reason));
    if (state.stale) return block('草案已过期', '请关闭详情并点击“分析已存资讯”更新草案。');
    return `${previous ? block('已暂缓', esc(previous.reason)) : ''}
      <label class="field">处理理由<input id="decision-reason" required maxlength="500" placeholder="填写审批意见"></label>
      <div class="filters" style="margin-top:12px">
        ${btn('采纳并生成新版本', 'adopt-draft', item.source_id, 'primary')}
        ${btn('暂缓', 'defer-draft', item.source_id)}
        ${btn('拒绝', 'reject-draft', item.source_id)}
      </div>`;
  }

  async function decide(action, item) {
    const field = document.querySelector('#decision-reason');
    if (!field?.value.trim()) {
      field?.focus();
      toast('请填写处理理由');
      return;
    }
    const controls = document.querySelectorAll('[data-action$="-draft"]');
    controls.forEach((el) => (el.disabled = true));
    try {
      const result = await request(base + '/risk-center/decisions', 'POST', {
        report_id: state.report_id,
        source_id: item.source_id,
        expected_version: item.draft.base_version,
        action,
        reason: field.value.trim(),
      });
      closeDrawer();
      await reload();
      message =
        action === 'adopt'
          ? '已生成执行方案 v' + result.result_version + '，可在方案更新记录中查看。'
          : '处理意见已保存。';
      render();
    } catch (error) {
      toast(error.message);
      controls.forEach((el) => (el.disabled = false));
    }
  }

  function detail(item) {
    const e = item.evidence;
    const advice = item.advice.replace(/[a-zA-Z_]+/g, (id) =>
      item.task_ids.includes(id) ? state.report.task_titles[id] : id,
    );
    const evidence = e.details
      ? [e.details.products, e.details.description]
      : [...new Set(Object.values(e.evidence))];
    const url = /^https:\/\//i.test(e.original_url)
      ? `<a href="${esc(e.original_url)}" target="_blank" rel="noopener noreferrer" class="text-btn">打开原文 ${icon('external')}</a>`
      : '';
    openDrawer(
      item.relevant ? '风险依据与建议' : '排除依据',
      `
      <h2>${esc(item.title)}</h2><p class="muted small">${sourceName(item)} · ${esc(date(e.published))} · ${esc(e.document_symbol || '行业观察')}</p>
      ${block('判断理由', esc(item.reason))}${block('商业影响', esc(item.impact))}
      ${block('建议行动', esc(advice))}${block('后续核查', esc(item.next_check))}
      ${draftDetails(item.draft)}
      ${reviewControls(item)}
      ${item.task_ids.length ? block('关联任务', item.task_ids.map((id) => esc(state.report.task_titles[id] || id)).join('、')) : ''}
      ${block('原文标题', esc(e.title))}${url}
      ${block('原文摘录', esc(evidence.filter(Boolean).join(' ') || e.excerpt || e.title))}`,
      (preview ? '' : btn('查看模型调用', 'audit-detail', item.call_id)) +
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
      ${messages}${block('返回内容', pre(c.response || '无'))}
      ${c.usage ? block('用量', pre(c.usage)) : ''}`,
      btn('所有调用', 'audit') + btn('关闭', 'close', '', 'primary'),
    );
  }

  async function analyze(refresh) {
    if (busy) return;
    busy = true;
    message = refresh ? '正在刷新 WTO 和 APPLiA…' : '正在分析已保存的资讯…';
    render();
    const notes = [];
    try {
      if (refresh) {
        const results = await Promise.allSettled(
          ['/monitor/eping/refresh', '/monitor/watch/refresh'].map((path) => request(path, 'POST')),
        );
        results.forEach((r, i) => {
          if (r.status === 'rejected')
            notes.push((i ? 'APPLiA' : 'WTO') + ' 刷新失败，使用已有记录。' + r.reason.message);
        });
        message = '正在比对商品范围和项目任务…';
        render();
      }
      const result = await request(base + '/risk-center', 'POST');
      notes.push(result.cached ? '输入相同，已复用保存的报告。' : '风险报告已生成。');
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

  document.addEventListener('click', (event) => {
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
