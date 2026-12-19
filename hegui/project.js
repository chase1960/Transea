async function loadProject() {
  const { plan, product, classification, questions, cards } = project;
  const { tasks } = plan;
  const supplemental =
    project.supplementary_checks?.items ??
    project.generation.additional_checks?.map((candidate) => ({ candidate, status: '待检索' })) ??
    [];
  const taskById = (id) => tasks.find((t) => t.id === id);
  const link = (source, label) => sourceLink(source?.official_url, label);
  const code = classification.recommendation?.hs || product.hs_code || '待确认';
  const context = `<span class="context"><span class="flag"></span>德国市场 <em></em> ${esc(product.product_name)} <em></em> HS ${esc(code)}</span>`;
  const done = (t) => project.completed_tasks.includes(t.id);
  const cost = plan.cost.one_time?.map((v) => +(v / 10000).toFixed(4)).join('–');
  const unavailable = project.generation.mode === 'unavailable';
  const metrics = `<div class="figures"><div><span>预计工期</span><strong>${unavailable ? '待评估' : plan.duration_days + '<small> 天</small>'}</strong></div>
    <div><span>一次性费用估算</span><strong>${cost ? cost + '<small> 万元</small>' : '待询价'}</strong></div></div>`;
  const taskIcon = {
    material: ['layers', 'teal'],
    test: ['test', 'blue'],
    operator: ['building', 'purple'],
    design: ['edit', 'blue'],
    file: ['file', 'blue'],
    pack: ['box', 'teal'],
    register: ['list', 'purple'],
    translate: ['globe', 'teal'],
    classify: ['globe', 'purple'],
  };
  const priority = (t) =>
    done(t)
      ? pill('已完成', 'green')
      : pill(t.priority, t.priority === 'P0' ? 'red' : t.priority === 'P1' ? 'amber' : 'blue');
  const summaryTask = (t) => `<button class="row" data-action="project-task" data-id="${esc(t.id)}">
    ${tile(...(taskIcon[t.id] || ['file']))}<div class="grow"><strong>${esc(t.title)}</strong><small>${esc(t.owner)} <em></em> ${day(t.suggested_finish)}前</small></div>
    ${priority(t)}${icon('chevron')}</button>`;
  const taskOrder = [...new Set([...plan.first_actions.map(taskById), ...tasks])].filter(Boolean);
  let checkFilter = '全部';
  function overview() {
    const list = taskOrder.filter((t) => !done(t)).slice(0, 3);
    const pending = reports?.report?.items.filter(
      (i) => i.relevant && !['adopt', 'reject'].includes(reports.decisions[i.source_id]?.action),
    );
    const [title, note] = project.conclusion.split('，');
    const failed = cards.filter((c) => c.status === '已确认不符合').length;
    const text = unavailable
      ? esc(project.generation.reason)
      : failed
        ? `有 ${failed} 项检查未通过，请先查看整改要求。`
        : questions.length
          ? `还需补充 ${questions.length} 项产品资料，才能进一步确认合规要求。`
          : cards.length
            ? '请核对下方检查结果和适用条件，再安排上市。'
            : '请联系专业机构确认目标市场的适用要求。';
    const action = unavailable
      ? btn('重新联网评估', 'reassess', '', 'primary', 'refresh')
      : questions.length
        ? btn('补充资料' + icon('arrow'), 'answers', '', 'primary')
        : linkTo('roadmap.html', '查看行动路线图', 'primary');
    main.innerHTML =
      heading(
        '合规总览',
        `<span class="timestamp">${icon('clock')}评估于 ${time(project.created)}</span>`,
      ) +
      `<section class="hero">${/水壶/.test(product.product_name) ? '<img src="kettle.png" alt="电热水壶示意图">' : ''}
        <div class="hero-body">${context}<div class="verdict"><h2>${esc(title)}</h2>${pill(esc(note || '待复核'), failed ? 'red' : 'amber')}</div>
        <p>${text}</p><div class="actions">${action}${textBtn('产品信息', 'facts')}</div></div>
      </section>
      <div class="pair">
      ${panel('优先行动', list.map(summaryTask).join('') || empty(tasks.length ? '本版任务已全部完成' : '暂无任务'), linkTo('roadmap.html', '全部任务'), 'priorities')}
      ${panel(
        '方案概览',
        metrics +
          `<div class="insights">
        <a class="row" href="${pageUrl('roadmap.html')}">${icon('route')}<span class="grow">行动进度</span><span>${tasks.filter(done).length} / ${tasks.length} 项</span>${icon('chevron')}</a>
        <a class="row" href="${pageUrl('risks.html')}">${icon('radar')}<span class="grow">风险监控</span><span class="${pending?.length ? 'orange' : ''}">${reports?.error ? '暂不可用' : reports?.stale ? '分析待更新' : pending ? (pending.length ? pending.length + ' 条待处理' : '暂无待处理风险') : '待分析'}</span>${icon('chevron')}</a>
        </div>`,
        linkTo('updates.html', '执行中 v' + project.version, 'version'),
        'plan-overview',
      )}
      </div>
      ${panel('合规检查', searchSummary() + '<div id="cards"></div>', preview || unavailable ? '' : btn('重新联网评估', 'reassess', '', 'small', 'refresh'))}
      ${
        supplemental.length
          ? panel(
              '补充义务核查',
              `<p class="muted">已取得 ${supplemental.filter((x) => x.evidence).length} 项条文，适用条件和现行版本仍需确认。</p>` +
                supplemental
                  .map(
                    (x, i) =>
                      `<button class="row" data-action="extra-detail" data-id="${i}"><span class="grow">${esc(x.title || x.candidate)}<small>${esc(x.action || x.reason)}</small></span>${pill(x.action ? '适用性待复核' : '待人工核查', x.action ? 'blue' : 'amber')}${icon('chevron')}</button>`,
                  )
                  .join(''),
              preview ? '' : btn('重新检索', 'verify-candidates', '', 'small', 'refresh'),
            )
          : ''
      }`;
    renderCards();
  }
  function searchSummary() {
    if (preview) return '<p class="muted">离线演示不提供法规判断。请连接后端进行联网评估。</p>';
    const search = project.regulation_search;
    if (!search)
      return '<p class="notice">这是旧版评估，包含预设法规。重新联网评估可生成独立的新记录。</p>';
    const gaps = classification.regulatory_queries.filter((q) => !q.interpretation);
    const rows = gaps
      .map((q) =>
        block(esc(q.title), esc(q.retrieval.error || '已取回条文，解读待确认') + link(q.retrieval)),
      )
      .join('');
    return `<p class="muted">AI 联网搜索 · 已核验 ${search.verified} 条原文 · 已解读 ${cards.length} 条。检索覆盖范围与版本适用性需复核。</p>
      ${rows ? '<details><summary>' + gaps.length + ' 项待核验或解读</summary>' + rows + '</details>' : ''}`;
  }
  function renderCards() {
    const set = [...new Set(['全部', ...cards.map((c) => c.status)])];
    main.querySelector('#cards').innerHTML =
      `<div class="tabs">${set.map((s) => btn(esc(s) + ' ' + cards.filter((c) => s === '全部' || s === c.status).length, 'filter', s, s === checkFilter ? 'selected' : '')).join('')}</div>` +
      (cards
        .map((c, i) =>
          checkFilter === '全部' || c.status === checkFilter
            ? `<button class="row" data-action="project-card" data-id="${i}">
      <span class="grow"><strong>${esc(c.title)}</strong><small>${esc(c.next_step)}</small></span>${pill(esc(c.status), levelColor[c.status])}${icon('chevron')}</button>`
            : '',
        )
        .join('') || empty('暂无检查'));
  }
  function facts() {
    const p = product;
    const fields = [
      ['产品名称', p.product_name],
      ['原产地 / 目标市场', p.origin + ' → ' + p.destination],
      ['HS 候选编码', code],
      ['销售渠道', p.sales_channel],
      ['额定电压', p.voltage && p.voltage + ' V'],
      ['功率', p.power && p.power + ' W'],
      ['容量', p.capacity_l && p.capacity_l + ' L'],
      ['材料', p.materials.join('、')],
      ['接触材料', p.contact_material],
      ['材料成分', p.material_composition],
      ['无线功能', p.wireless == null ? '待确认' : p.wireless ? '有' : '无'],
      ['欧盟经营主体', p.eu_operator],
      ['规划起点', p.planning_date],
      ['上市窗口', p.launch_period_days + ' 天'],
    ];
    openDrawer(
      '产品信息',
      fields
        .map(([k, v]) => `<div class="row"><span class="grow muted">${k}</span>${esc(v || '待补充')}</div>`)
        .join('') +
        block(
          '归类依据',
          esc(
            classification.hs_lookup?.description || classification.recommendation?.description || '待核查',
          ) + ' · HS 编码需最终确认。',
        ) +
        (project.parent_id ? linkTo('index.html', '上一份评估', 'text-btn', project.parent_id) : ''),
      questions.length ? btn('补充资料', 'answers', '', 'primary') : btn('关闭', 'close'),
    );
  }
  function answerForm() {
    const binary = [
      'wireless',
      'electric',
      'packaged',
      'food_contact',
      'weee_registered',
      'packaging_registered',
    ];
    function input(q) {
      const name = esc(q.field);
      if (name === 'test_results')
        return [...new Set(q.rule_ids.map((id) => cards.find((c) => c.rule_id === id)?.topic || id))]
          .filter((id) => /^[A-Za-z0-9_-]{1,40}$/.test(id))
          .map(
            (id) =>
              `<label>${id} <select name="test.${id}"><option value="">保持原记录</option><option value="passed">通过</option><option value="failed">未通过</option><option value="not_started">未启动</option></select></label>`,
          )
          .join('');
      if (binary.includes(name) || name === 'supply')
        return `<select name="${name}"><option value="">待确认</option>${name === 'supply' ? '<option>AC</option><option>DC</option>' : '<option value="true">是</option><option value="false">否</option>'}</select>`;
      return `<input name="${name}" maxlength="500" placeholder="填写已确认的信息" ${['voltage', 'power', 'capacity_l'].includes(name) ? 'type="number" min="0.01" step="any"' : ''}>`;
    }
    openDrawer(
      '补充产品资料',
      `<p>只填写已确认的信息。${preview ? '演示模式下仅在本页预览。' : '提交后会重新调用模型，生成一份新评估，保留原有方案。'}</p>
    ${preview ? '' : `<details class="extract"><summary>从产品规格书提取信息</summary><textarea id="doc" rows="4" maxlength="20000" placeholder="粘贴产品规格书或 BOM 文本"></textarea>${btn('用 AI 提取并填入', 'extract', '', 'small')}<div id="quotes"></div></details>`}
    <form id="answers" class="form">${questions.map((q, i) => `<fieldset><legend>${i + 1}. ${esc(q.question)}</legend><small>${esc(q.why)}</small>${input(q)}</fieldset>`).join('')}</form>`,
      btn('取消', 'close') + btn(preview ? '预览补答' : '提交并重新评估', 'submit-answers', '', 'primary'),
    );
  }
  async function extract() {
    const text = drawer.querySelector('#doc').value.trim();
    if (!text) throw Error('请先粘贴产品资料');
    const form = drawer.querySelector('form');
    const result = await request(base + '/extract', 'POST', {
      documents: [{ name: '用户提供的产品资料', text }],
    });
    if (!form.isConnected) return;
    const quotes = [];
    for (const fact of result.evidence) {
      const field = form.elements.namedItem(fact.field);
      if (field && !field.value) {
        field.value = String(result.answers[fact.field]);
        field.dataset.extracted = field.value;
        field.dataset.source = JSON.stringify(result.answers.provenance[fact.field]);
        quotes.push(esc(fact.quote));
      }
    }
    drawer.querySelector('#quotes').innerHTML = quotes.length
      ? block('请对照原文复核', quotes.join('<br>'))
      : empty('未找到可填入的资料');
  }
  async function submitAnswers(id, el) {
    const form = drawer.querySelector('form');
    if (!form.reportValidity()) return;
    const answers = {};
    for (const [field, raw] of new FormData(form)) {
      if (!raw.trim()) continue;
      const input = form.elements.namedItem(field);
      if (input.dataset.source && input.dataset.extracted === raw)
        (answers.provenance ??= {})[field] = JSON.parse(input.dataset.source);
      if (field.startsWith('test.')) (answers.test_results ??= {})[field.slice(5)] = raw;
      else if (field === 'materials')
        answers[field] = raw
          .split(/[,，、]/)
          .map((v) => v.trim())
          .filter(Boolean);
      else
        answers[field] =
          input.tagName === 'SELECT' && ['true', 'false'].includes(raw) ? raw === 'true' : raw.trim();
    }
    if (!Object.keys(answers).length) throw Error('请至少填写一项资料');
    if (preview) {
      openDrawer(
        '补答预览',
        block(
          '本次填写',
          questions
            .filter((q) => q.field in answers)
            .map((q) => esc(q.question) + '<br>' + esc(JSON.stringify(answers[q.field])))
            .join('<br>'),
        ),
      );
      return;
    }
    el.textContent = '正在重新评估…';
    try {
      const result = await request(base + '/answers', 'POST', answers);
      location.href = pageUrl('index.html', result.id);
    } finally {
      el.textContent = '提交并重新评估';
    }
  }
  let sort = 'suggested_start',
    owner = '',
    filter = 'all',
    search = '';
  function roadmap() {
    const count = tasks.filter(done).length;
    const owners = [...new Set(tasks.map((t) => t.owner))];
    main.innerHTML =
      heading('行动路线图', btn('导出清单', 'export', '', 'small', 'download')) +
      `<section class="panel plan-head"><div><span class="muted">执行方案 v${project.version}　·　${esc(product.product_name)}</span>
      <h2>已完成 ${count} / ${tasks.length} 项任务</h2><progress max="${tasks.length || 1}" value="${count}"></progress></div>${metrics}</section>
      ${plan.launch_shortfall_days ? '<p class="notice">按当前排期预计超出上市窗口 ' + plan.launch_shortfall_days + ' 天</p>' : ''}
      ${panel(
        '执行清单',
        `<div class="filters"><div class="tabs">${[
          ['all', '全部'],
          ['critical', '关键路径'],
          ['open', '待完成'],
        ]
          .map(([k, s]) => btn(s, 'road-filter', k, filter === k ? 'selected' : ''))
          .join('')}</div>
      <select id="live-owner" aria-label="负责人"><option value="">全部负责人</option>${owners.map((o) => '<option>' + esc(o) + '</option>').join('')}</select>
      <select id="live-sort" aria-label="排序"><option value="suggested_start">按启动日期</option><option value="priority">按优先级</option></select>
      <input type="search" id="search" aria-label="搜索任务" placeholder="搜索任务" value="${esc(search)}"></div>
      <div id="live-tasks"></div><small>日期为建议排期。完成标记只用于跟踪当前版本的进度。</small>`,
        plan.paths.length ? textBtn('生成询价单', 'inquiry') : '',
      )}
      ${supplemental.some((x) => x.action) ? panel('补充核查行动', supplemental.map((x, i) => (x.action ? `<button class="row" data-action="extra-detail" data-id="${i}"><div class="grow"><strong>${esc(x.title)} · ${esc(x.owner)}</strong><small>${esc(x.action)}</small></div>${icon('chevron')}</button>` : '')).join('')) : ''}`;
    const byOwner = main.querySelector('#live-owner'),
      bySort = main.querySelector('#live-sort');
    byOwner.value = owner;
    bySort.value = sort;
    byOwner.onchange = () => {
      owner = byOwner.value;
      renderTasks();
    };
    bySort.onchange = () => {
      sort = bySort.value;
      renderTasks();
    };
    main.querySelector('#search').oninput = (e) => {
      search = e.target.value;
      renderTasks();
    };
    renderTasks();
  }
  function renderTasks() {
    const rows = tasks
      .filter(
        (t) =>
          (!owner || owner === t.owner) &&
          (filter === 'all' || (filter === 'open' ? !done(t) : plan.critical_path.includes(t.id))) &&
          t.title.toLowerCase().includes(search.trim().toLowerCase()),
      )
      .sort((a, b) => a[sort].localeCompare(b[sort]));
    const first = Math.min(...tasks.map((t) => Date.parse(t.suggested_start)));
    const span = Math.max(...tasks.map((t) => Date.parse(t.suggested_finish))) - first || 1;
    main.querySelector('#live-tasks').innerHTML =
      rows
        .map(
          (t) => `<div class="row task">
      <button class="tick" aria-label="${esc(t.title)}完成状态" aria-pressed="${done(t)}" data-action="tick" data-id="${esc(t.id)}">${icon('check')}</button>
      <button data-action="project-task" data-id="${esc(t.id)}" class="task-line grow"><span><strong>${esc(t.title)}${t.risk_actions?.length ? ' · 已调整' : ''}</strong><small>${esc(t.owner)} · ${t.days} 天</small></span>
      ${priority(t)}<span class="gantt"><i style="left:${((Date.parse(t.suggested_start) - first) / span) * 100}%;width:${((t.days * 86400000) / span) * 100}%" class="${done(t) ? 'done' : plan.critical_path.includes(t.id) ? 'critical' : ''}"></i></span>
      <span class="range">${day(t.suggested_start)} – ${day(t.suggested_finish)}</span>${icon('chevron')}</button>
      </div>`,
        )
        .join('') || empty('没有匹配的任务');
  }
  function inquiry() {
    const p = plan.paths[0];
    const lines = [
      product.product_name + ' · 德国市场',
      p.quote_template,
      project.generation.recurring_cost_inquiry,
      p.inquiry_en,
      p.inquiry_de,
    ]
      .filter(Boolean)
      .join('\n\n');
    openDrawer(
      '询价单',
      `<textarea rows="14" id="quote">${esc(lines)}</textarea>`,
      btn('下载询价单', 'download-inquiry', '', 'primary', 'download'),
    );
  }

  function taskDetails(task) {
    const updates = (task.risk_actions || [])
      .map((a) =>
        block(
          'v' + a.version + ' · ' + esc(a.title),
          esc(a.action) + '<br>' + esc(a.basis) + '<br>' + link({ official_url: a.url }, '查看消息来源'),
        ),
      )
      .join('');
    const names = task.depends_on.map((id) => plan.tasks.find((t) => t.id === id)?.title || id);
    openDrawer(
      '任务详情',
      `<h2>${esc(task.title)}</h2>
      ${block('安排', esc(task.owner) + ' · ' + esc(task.priority) + ' · ' + esc(task.suggested_start) + ' 至 ' + esc(task.suggested_finish))}
      ${block('费用估算', task.risk_actions?.some((a) => !a.extra_cny) ? '待询价' : prices([task.min_cny, task.max_cny]))}
      ${block('前置任务', esc(names.join('、') || '可直接启动'))}
      ${updates}
      ${block('初评排序依据', esc(task.priority_reason || '按依赖关系排期'))}
      ${block('延误影响', esc(task.delay_impact || '待核实'))}
      ${supplemental
        .filter((x) => x.task_id === task.id)
        .map((x) => block('补充核查', esc(x.action)))
        .join('')}`,
      btn(done(task) ? '恢复为待完成' : '标记完成', 'tick', task.id, 'primary', 'check'),
    );
  }

  function cardDetails(card) {
    const sources = project.classification.regulatory_queries.filter(
      (q) => q.topic === card.rule_id || card.source_ids?.includes(q.retrieval?.source_id),
    );
    openDrawer(
      '条款与依据',
      `<h2>${esc(card.title)}</h2>${block('判断', esc(card.explanation || card.reason))}${block('下一步', esc(card.next_step))}
      ${
        sources
          .map((q) =>
            block(
              esc(q.retrieval?.regulation || q.topic) +
                ' · ' +
                esc(q.retrieval?.article || '') +
                ' · ' +
                esc(q.status),
              esc(q.interpretation?.explanation || q.retrieval?.error || '待人工核验') +
                '<br>' +
                esc(q.retrieval?.version || '') +
                ' ' +
                esc(q.retrieval?.checked_at || '') +
                '<br>' +
                link(q.retrieval) +
                '<p>' +
                esc(q.interpretation?.quote || '') +
                '</p>' +
                (q.retrieval?.text
                  ? '<details><summary>展开条文全文</summary><p>' + esc(q.retrieval.text) + '</p></details>'
                  : ''),
            ),
          )
          .join('') || link(card.evidence)
      }`,
    );
  }

  function extraDetails(x) {
    const prior = x.previous_evidence;
    const evidence = x.evidence;
    const original = evidence
      ? `<details class="drawer-block"><summary>查看本次下载的条文（${evidence.blocks.length} 段）</summary>
      ${evidence.blocks.map((p, i) => `<p>${i + 1 === x.segment ? '<strong>引用段落</strong> · ' : ''}${esc(p)}</p>`).join('')}</details>`
      : '';
    openDrawer(
      '补充义务核查',
      block('待核查事项', esc(x.candidate)) +
        block(esc(x.status), esc(x.reason || '等待检索')) +
        (prior
          ? block(
              '历史依据 · 本次未验证',
              esc(prior.regulation + ' · ' + prior.article + ' · ' + date(prior.checked_at)) +
                '<br>' +
                link(prior),
            )
          : '') +
        (x.action ? block(esc(x.owner) + ' · 建议行动', esc(x.action)) : '') +
        (evidence
          ? block(
              '官方依据',
              esc(evidence.regulation + ' · ' + evidence.article + ' · ' + evidence.version) +
                '<br>' +
                esc(date(evidence.checked_at)) +
                (x.rechecked_previous ? ' · 已重新下载历史条款' : '') +
                '<br>' +
                link(evidence),
            )
          : '') +
        (x.quote ? block('模型引用的原文段落', esc(x.quote)) : '') +
        original,
    );
  }

  async function updates() {
    const [versions, history] = preview
      ? [[{ number: 1, created: project.created, reason: '产品事实初评' }], []]
      : await Promise.all([request(base + '/versions'), request(base + '/decisions')]);
    const labels = { adopt: '采纳', defer: '暂缓', reject: '拒绝', restore: '恢复' };
    const pending = reports?.report?.items.filter(
      (i) => i.draft && !['adopt', 'reject'].includes(reports.decisions[i.source_id]?.action),
    ).length;
    const rows = versions
      .map(
        (v, i) => `<div class="row">${tile(i ? 'history' : 'check', i ? 'blue' : 'green')}
      <div class="grow"><strong>v${v.number}　${esc(v.reason)}</strong><small>${time(v.created)}</small></div>
      ${i ? textBtn('对比与恢复', 'compare', v.number) : pill('执行中', 'green')}</div>`,
      )
      .join('');
    main.innerHTML =
      heading('方案更新', context) +
      `<section class="panel plan-head"><div>${pill('执行中', 'green')}<h2>当前方案 v${project.version}</h2><p>${esc(versions[0].reason)}</p></div>${metrics}</section>
      ${panel('版本记录', rows, linkTo('risks.html', pending && !reports.stale ? '查看 ' + pending + ' 份草案' : '查看风险监控'))}
      ${panel('处理记录', history.map((r) => `<div class="row">${pill(labels[r.action], 'blue')}<div class="grow"><strong>${esc(r.title)}</strong><p>${esc(r.reason)} ${sourceLink(r.url, '来源')}</p><small>${time(r.created)}</small></div>v${r.base_version}${r.result_version === r.base_version ? '' : ' → v' + r.result_version}</div>`).join('') || empty('暂未处理风险草案，采纳、暂缓、拒绝和恢复记录会保存在这里。'))}
      ${plan.paths.length ? panel('方案路径', plan.paths.map((p, i) => `<button class="row" data-action="path" data-id="${i}">${tile('route')}<span class="grow"><strong>${esc(p.name)}</strong><small>${prices(p.one_time_cny)} · ${p.duration_days} 天</small></span>${icon('chevron')}</button>`).join('')) : ''}`;
  }
  async function compare(id) {
    const old = (await request(base + '/versions/' + id)).plan;
    const show = (t) =>
      t
        ? esc(t.priority + ' · ' + t.days + ' 天 · ' + t.suggested_finish) +
          '<br>' +
          (t.risk_actions?.some((a) => !a.extra_cny) ? '待询价' : prices([t.min_cny, t.max_cny])) +
          (t.risk_actions || []).map((a) => '<br>' + esc(a.action)).join('')
        : '未安排';
    const changes = tasks
      .map((t) => {
        const prev = old.tasks.find((o) => o.id === t.id);
        return JSON.stringify(t) === JSON.stringify(prev)
          ? ''
          : block(esc(t.title), 'v' + id + '　' + show(prev) + '<br>v' + project.version + '　' + show(t));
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
    reassess: () =>
      openDrawer(
        '重新联网评估',
        '<p>使用当前产品资料重新搜索并核验官方条文，再生成新评估。原项目和历史方案会保留。本次操作会调用 DeepSeek。</p>',
        btn('取消', 'close') + btn('开始联网评估', 'run-reassessment', '', 'primary'),
      ),
    'run-reassessment': async (id, button) => {
      button.textContent = '正在联网评估…';
      try {
        const result = await request(base + '/reassess', 'POST');
        location.href = pageUrl('index.html', result.id);
      } finally {
        button.textContent = '开始联网评估';
      }
    },
    'project-task': (id) => taskDetails(taskById(id)),
    'project-card': (i) => cardDetails(cards[i]),
    'extra-detail': (i) => extraDetails(supplemental[i]),
    facts,
    answers: answerForm,
    extract,
    'submit-answers': submitAnswers,
    filter: (id) => {
      checkFilter = id;
      renderCards();
    },
    'road-filter': (id) => {
      filter = id;
      roadmap();
    },
    'verify-candidates': async (id, el) => {
      el.textContent = '正在核查…';
      try {
        const result = await request(base + '/verify-checks', 'POST');
        if (result.error) throw Error(result.error);
        supplemental.splice(0, supplemental.length, ...result.items);
        overview();
        toast('检索完成，已更新核查结果');
      } finally {
        el.textContent = '重新检索';
      }
    },
    tick: async (id) => {
      const completed = !project.completed_tasks.includes(id);
      if (preview) {
        project.completed_tasks = completed
          ? [...project.completed_tasks, id]
          : project.completed_tasks.filter((x) => x !== id);
        save('demo-tasks', project.completed_tasks);
      } else {
        const r = await request(base + '/tasks/' + encodeURIComponent(id), 'PUT', {
          expected_version: project.version,
          completed,
        });
        project.completed_tasks = r.completed_tasks;
      }
      closeDrawer();
      if (page === 'overview') overview();
      else roadmap();
      toast(completed ? '任务已完成' : '已恢复为待完成');
    },
    export: () =>
      download(
        '行动清单-v' + project.version + '.txt',
        tasks
          .map((t) =>
            [
              done(t) ? '已完成' : '待完成',
              t.title,
              t.priority,
              t.owner,
              t.suggested_start,
              t.suggested_finish,
              t.days + ' 天',
              t.risk_actions?.some((a) => !a.extra_cny) ? '待询价' : prices([t.min_cny, t.max_cny]),
            ].join('　'),
          )
          .join('\n'),
      ),
    inquiry,
    'download-inquiry': () => download('询价单.txt', drawer.querySelector('#quote').value),
    path: (i) => {
      const p = plan.paths[i];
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
      location.reload();
    },
  });
  if (page === 'overview') overview();
  else if (page === 'roadmap') roadmap();
  else await updates();
}
