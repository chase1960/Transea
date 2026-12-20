import {icon,esc,prices,time,date,day,levelColor,pageUrl,btn,textBtn,linkTo,pill,block,sourceLink,
  empty,panel,heading,tile,download,marketName,pendingPlans,fieldNames,factInput,formFacts,projectFields} from './common.js';
import {flag} from '../pricing.js?v=1.1';
export function loadProject(ctx) {
  const {root,project,preview,base,request,actions,drawer,openDrawer,closeDrawer,save,toast,reloadBoard}=ctx;
  const main=root.getElementById('overview');
  const timeline=root.getElementById('roadmap');
  const { plan, product, classification, cards } = project;
  const questions = project.information?.questions ?? project.questions;
  const missing = questions.length > 0;
  const market = marketName(product.destination);
  const preparation = project.generation.mode === 'preparation';
  const legacyScope = project.generation.reason === '暂不支持该市场的官方原文核验';
  const reason =
    project.generation.reason === '本次未能从目标市场官网取得匹配的正文，请补充产品用途或稍后重试'
      ? '本次未取得与搜索结果匹配的官方正文，已跳过合规解读。可重新联网评估'
      : project.generation.reason;
  const { tasks } = plan;
  const supplemental =
    project.supplementary_checks?.items ??
    project.generation.additional_checks?.map((candidate) => ({ candidate, status: '待检索' })) ??
    [];
  const taskById = (id) => tasks.find((t) => t.id === id);
  const link = (source, label) => sourceLink(source?.official_url, label);
  const code = product.hs_code || classification.recommendation?.hs || '待确认';
  const confirmed = product.hs_confirmed && classification.hs_lookup?.status === 'found';
  const context = `<span class="context">${flag(product.destination)}${esc(market)}市场 <em></em> ${esc(product.product_name)}${product.project_name && product.project_name !== product.product_name ? ` <em></em> ${esc(product.project_name)}` : ''} <em></em> HS ${esc(code)}${code !== '待确认' && !confirmed ? '（待确认）' : ''}</span>`;
  const done = (t) => project.completed_tasks.includes(t.id);
  const cost = plan.cost.one_time?.map((v) => +(v / 10000).toFixed(4)).join('–');
  const unavailable = project.generation.mode === 'unavailable';
  const metrics = `<div class="figures"><div><span>${preparation ? '资料准备时间' : '预计工期'}</span><strong>${unavailable ? '待评估' : plan.duration_days + '<small> 天</small>'}</strong></div>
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
    ${tile(...(Object.hasOwn(taskIcon, t.id) ? taskIcon[t.id] : ['file']))}<div class="grow"><strong>${esc(t.title)}</strong><small>${esc(t.owner)} <em></em> ${day(t.suggested_finish)}前</small></div>
    ${priority(t)}${icon('chevron')}</button>`;
  const taskOrder = [...new Set([...plan.first_actions.map(taskById), ...tasks])].filter(Boolean);
  let checkFilter = '全部';
  function overview() {
    const list = taskOrder.filter((t) => !done(t)).slice(0, 3);
    const {reports}=ctx;
    const pending = reports?.report ? pendingPlans(reports) : null;
    const [title, note] = legacyScope ? ['待重新评估', '旧版记录'] : project.conclusion.split('，');
    const failed = cards.filter((c) => c.status === '已确认不符合').length;
    const text = preview ? '先核对产品规格、检测报告和目标市场要求。下方排期与费用为演示估算。' : legacyScope
      ? `旧版评估未检索${esc(market)}市场的官方资料。请重新联网评估，原记录将保留。`
      : preparation
        ? `${esc(reason)}。以下任务仅用于资料准备，尚未形成合规结论。`
        : unavailable
          ? esc(reason)
          : failed
            ? `有 ${failed} 项检查未通过，请先查看整改要求。`
            : questions.length
              ? `信息不全，还需补充 ${questions.length} 项产品资料，才能进一步确认合规要求。`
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
        `<span class="timestamp">${preview?'示例计划 · 未联网评估':icon('clock')+'评估于 '+time(project.created)}</span>`,
      ) +
      `<section class="hero">
        <div class="hero-body">${context}<div class="verdict"><h2>${esc(title)}</h2>${pill(esc(note || '待复核'), failed ? 'red' : 'amber')}</div>
        <p>${text}</p><div class="actions">${action}${textBtn('产品信息', 'facts')}${unavailable && missing ? textBtn('补充资料', 'answers') : ''}</div></div>
      </section>
      <div class="pair">
      ${panel('优先行动', list.map(summaryTask).join('') || empty(tasks.length ? '本版任务已全部完成' : '暂无任务'), linkTo('roadmap.html', '全部任务'), 'priorities')}
      ${panel(
        preparation ? '准备计划' : '方案概览',
        metrics +
          `<div class="insights">
        <a class="row" href="${pageUrl('roadmap.html')}">${icon('route')}<span class="grow">行动进度</span><span>${tasks.filter(done).length} / ${tasks.length} 项</span>${icon('chevron')}</a>
        <a class="row" href="${pageUrl('risks.html#updates')}">${icon('radar')}<span class="grow">风险监控</span><span class="${pending?.length ? 'orange' : ''}">${reports?.error ? '暂不可用' : reports?.stale ? '分析待更新' : pending ? (pending.length ? pending.length + ' 份方案待确认' : '暂无待确认方案') : '待分析'}</span>${icon('chevron')}</a>
        </div>`,
        unavailable
          ? ''
          : linkTo(
              'risks.html#updates',
              (preparation ? '准备中 v' : '执行中 v') + project.version,
              'version',
            ),
        'plan-overview',
      )}
      </div>
      ${panel('合规检查', searchSummary() + '<div id="cards"></div>', preview || unavailable ? '' : btn('重新联网评估', 'reassess', '', 'small', 'refresh'))}
      ${
        supplemental.length
          ? panel(
              '补充义务核查',
              `<p class="muted">已取得 ${supplemental.filter((x) => x.evidence).length} 项官方资料，适用条件和现行版本仍需确认。</p>` +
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
    if (preview) return '<p class="muted">“待复核”为当前产品资料预检，其余为演示检查项。点击可查看依据和下一步。</p>';
    if (legacyScope) return '<p class="muted">重新评估后可查看本次检索的来源与核查结果。</p>';
    const search = project.regulation_search;
    if (!search)
      return '<p class="notice">这是旧版评估，包含预设法规。重新联网评估可生成独立的新记录。</p>';
    const gaps = classification.regulatory_queries.filter((q) => !q.interpretation);
    const rows = gaps
      .map((q) =>
        block(esc(q.title), esc(q.retrieval.error || '已取回条文，解读待确认') + link(q.retrieval)),
      )
      .join('');
    const scope = search.excerpts ? ` · ${search.excerpts} 份官方网页节选` : '';
    const attempts = (search.attempts || [])
      .filter((a) => a.hits != null)
      .map(
        (a) =>
          `<p>${a.scope === 'eu' ? '欧盟补检' : '市场检索'} · 搜到 ${a.hits} 条结果，匹配 ${a.matched} 项候选，取得 ${a.retrieved} 份正文</p>`,
      )
      .join('');
    const note = [!cards.length && reason, search.coverage_note].filter(Boolean).join('。');
    return `<p class="muted">${esc(market)}市场 · 已核验条文 ${search.verified} 条${scope} · 已解读 ${cards.length} 项。${search.excerpts ? '网页节选仅供初筛，' : ''}版本及适用性需复核。</p>
      ${note ? '<p class="notice">' + esc(note) + '</p>' : ''}
      ${attempts ? '<details><summary>查看检索过程</summary>' + attempts + '</details>' : ''}
      ${rows ? '<details><summary>' + gaps.length + ' 项待核验或解读</summary>' + rows + '</details>' : ''}`;
  }
  // Check cards do not always have a priority. Follow the highest priority of their linked tasks.
  function checkTier(card) {
    const levels = { P0: 0, P1: 1, P2: 2, P3: 2, P4: 2, 高: 0, 中: 1, 低: 2 };
    if (Object.hasOwn(levels, card.priority)) return levels[card.priority];
    if (card.status === '已确认不符合') return 0;
    const linked = tasks
      .filter((t) => t.rule_ids?.includes(card.rule_id))
      .map((t) => levels[t.priority])
      .filter(Number.isInteger);
    if (linked.length) return Math.min(...linked);
    return ['初步满足', '当前不适用'].includes(card.status) ? 2 : 1;
  }
  function cardQueries(card) {
    return classification.regulatory_queries.filter(
      (q) => q.topic === card.rule_id || card.source_ids?.includes(q.retrieval?.source_id),
    );
  }
  function checkItem(i) {
    const card = cards[i];
    const sources = [card.evidence, ...cardQueries(card).map((q) => q.retrieval)];
    const links = new Map();
    for (const source of sources) {
      if (!source?.official_url || links.has(source.official_url)) continue;
      const label =
        source.article === '官方资料节选'
          ? '查看官方资料'
          : [source.regulation, source.article?.replace(/^Art\. (.+)$/, '第 $1 条')]
              .filter(Boolean)
              .join(' · ');
      const html = link(source, esc(label || '打开官方原文'));
      if (html) links.set(source.official_url, html);
    }
    return `<div class="check-item">
      <button class="check-title" data-action="project-card" data-id="${i}" aria-describedby="hint-${i}">${esc(card.title)}</button>
      <div class="check-hint">
        <div id="hint-${i}">${pill(esc(card.status), levelColor[card.status])}<span>${esc(card.next_step)}</span></div>
        ${links.size ? `<div class="check-sources"><span>文件来源</span>${[...links.values()].join('')}</div>` : ''}
      </div>
    </div>`;
  }
  function renderCards() {
    const area = main.querySelector('#cards');
    if (!cards.length) {
      area.innerHTML = empty('本次未生成检查项，不能据此判断产品合规。');
      return;
    }
    const groups = [[], [], []];
    cards.forEach((card, i) => {
      if (checkFilter === '全部' || card.status === checkFilter) groups[checkTier(card)].push(i);
    });
    const statuses = [...new Set(['全部', ...cards.map((c) => c.status)])];
    area.innerHTML = `<div class="tabs">${statuses.map((s) => btn(esc(s) + ' ' + cards.filter((c) => s === '全部' || c.status === s).length, 'filter', s, s === checkFilter ? 'selected' : '')).join('')}</div>
    <div class="check-board">${groups
      .map(
        (
          group,
          n,
        ) => `<section class="tier tier-${n}"><h3>${['高', '中', '低'][n]}优先级 <span>${group.length}</span></h3>
      ${group.map(checkItem).join('') || empty('暂无检查项')}
    </section>`,
      )
      .join('')}</div>`;
  }
  for (const type of ['pointerover', 'focusin']) {
    main.addEventListener(type, (e) => {
      const title = e.target.closest('.check-title');
      if (!title) return;
      const item = title.closest('.check-item');
      // Keep the panel open while tabbing from the title to its links.
      if (type === 'focusin') item.classList.toggle('keyboard-focus', title.matches(':focus-visible'));
      const hint = item.querySelector('.check-hint');
      const bounds = title.getBoundingClientRect();
      const below = innerHeight - bounds.bottom - 12;
      const above = bounds.top - 90;
      const flip = hint.scrollHeight > below && above > below;
      item.classList.toggle('above', flip);
      hint.style.maxHeight = Math.max(120, flip ? above : below) + 'px';
    });
  }
  function facts() {
    const p = product;
    const fields = [
      ['项目名称', p.project_name || p.product_name],
      ['产品类别', p.product_category || p.product_name],
      ['目标市场', market],
      ['HS 编码', code + (code !== '待确认' ? (confirmed ? '（已确认）' : '（候选）') : '')],
      ...Object.entries(fieldNames)
        .filter(
          ([key]) =>
            key !== 'hs_code' &&
            ((p[key] != null && p[key] !== '' && (!Array.isArray(p[key]) || p[key].length)) ||
              questions.some((q) => q.field === key)),
        )
        .map(([k, label]) => [
          label,
          Array.isArray(p[k])
            ? p[k].join('、')
            : typeof p[k] === 'boolean'
              ? p[k]
                ? '是'
                : '否'
              : p[k],
        ]),
      ['规划起点', p.planning_date],
      ['上市窗口', p.launch_period_days + ' 天'],
    ];
    openDrawer(
      '产品信息',
      (missing ? `<p class="notice">信息不全，还有 ${questions.length} 项资料待补充。</p>` : '') +
        fields
          .map(
            ([k, v]) =>
              `<div class="row"><span class="grow muted">${k}</span>${esc(v || '待补充')}</div>`,
          )
          .join('') +
        block(
          '归类依据',
          esc(
            classification.hs_lookup?.description ||
              classification.recommendation?.description ||
              '待核查',
          ) + (confirmed ? '' : ' · HS 编码需最终确认。'),
        ) +
        (project.parent_id ? linkTo('index.html', '上一份评估', 'text-btn', project.parent_id) : ''),
      (missing ? btn('补充资料', 'answers', '', 'primary') : '') +
        (preview ? btn('关闭', 'close') : btn('编辑产品信息', 'edit-product')),
    );
  }
  function editProduct() {
    const keys = Object.keys(fieldNames).filter(
      (key) =>
        [
          'origin',
          'sales_channel',
          'hs_code',
          'function',
          'structure',
          'materials',
          'material_composition',
        ].includes(key) ||
        product[key] != null ||
        questions.some((q) => q.field === key),
    );
    openDrawer(
      '编辑产品信息',
      `${missing ? `<p class="notice">信息不全，还有 ${questions.length} 项资料待补充。</p>` : ''}<p>修改后生成新的关联评估，保留原有记录。</p>
      <form class="form" id="edit-product">${projectFields(product)}
      ${keys.map((key) => `<label>${fieldNames[key]}${factInput(key, product[key])}</label>${key === 'hs_code' ? `<label class="hs-confirm"><input type="checkbox" name="hs_confirmed" ${product.hs_confirmed ? 'checked' : ''}>已核实该商品的 HS 编码</label>` : ''}`).join('')}</form>`,
      btn('取消', 'close') + btn('保存并重新评估', 'submit-answers', '', 'primary'),
    );
    const form = drawer.querySelector('form');
    form.oninput = (e) => {
      if (['hs_code', 'product_category'].includes(e.target.name))
        form.elements.hs_confirmed.checked = false;
    };
  }
  function answerForm() {
    function input(q) {
      const name = q.field;
      if (name === 'test_results')
        return [
          ...new Set((q.rule_ids ?? []).map((id) => cards.find((c) => c.rule_id === id)?.topic || id)),
        ]
          .filter((id) => /^[A-Za-z0-9_-]{1,40}$/.test(id))
          .map(
            (id) =>
              `<label>${id} <select name="test.${id}"><option value="">保持原记录</option><option value="passed">通过</option><option value="failed">未通过</option><option value="not_started">未启动</option></select></label>`,
          )
          .join('');
      return Object.hasOwn(fieldNames, name) ? factInput(name) : '';
    }
    openDrawer(
      '补充产品资料',
      `${missing ? pill('信息不全', 'amber') : ''}<p>只填写已确认的信息。${preview ? '演示模式下仅在本页预览。' : '提交后会重新调用模型，生成一份新评估，保留原有方案。'}</p>
    ${preview ? '' : `<details class="extract"><summary>从产品规格书提取信息</summary><textarea id="doc" rows="4" maxlength="20000" placeholder="粘贴产品规格书或 BOM 文本"></textarea>${btn('用 AI 提取并填入', 'extract', '', 'small')}<div id="quotes"></div></details>`}
    <form id="answers" class="form">${questions.map((q, i) => `<fieldset><legend>${i + 1}. ${esc(q.question)}</legend><small>${esc(q.why)}</small>${input(q)}</fieldset>`).join('')}</form>`,
      btn('取消', 'close') +
        btn(preview ? '预览补答' : '提交并重新评估', 'submit-answers', '', 'primary'),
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
    const answers = formFacts(form);
    if (form.id === 'edit-product') {
      answers.hs_confirmed = form.elements.hs_confirmed.checked;
      if (!answers.project_name || !answers.product_category) throw Error('请填写项目名称和产品类别');
      if (answers.hs_confirmed && !answers.hs_code) throw Error('请先输入已核实的六位 HS 编码');
      if (answers.product_category !== (product.product_category || product.product_name)) {
        answers.product_name = answers.product_category;
        if (answers.hs_code === product.hs_code && !answers.hs_confirmed) answers.hs_code = null;
      }
      for (const input of form.elements) {
        const k = input.name;
        if (!input.value.trim() && product[k] != null) answers[k] = k === 'materials' ? [] : null;
      }
      for (const k of Object.keys(answers)) {
        const old =
          k === 'project_name' || k === 'product_category'
            ? product[k] || product.product_name
            : product[k];
        if (
          JSON.stringify(answers[k]) === JSON.stringify(old) ||
          (k === 'hs_confirmed' && !answers[k] && !old)
        )
          delete answers[k];
      }
    } else {
      for (const input of form.elements) {
        if (input.dataset.source && input.dataset.extracted === input.value)
          (answers.provenance ??= {})[input.name] = JSON.parse(input.dataset.source);
      }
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
    const label = el.textContent;
    el.textContent = '正在重新评估…';
    try {
      const result = await request(base + '/answers', 'POST', answers);
      await reloadBoard(result.id);
    } finally {
      el.textContent = label;
    }
  }
  let sort = 'dependency',
    owner = '',
    filter = 'all',
    search = '';
  let chartObserver;
  function roadmap() {
    const main=timeline;
    chartObserver?.disconnect();
    const count = tasks.filter(done).length;
    const owners = [...new Set(tasks.map((t) => t.owner))];
    main.innerHTML =
      heading('行动路线图', btn('导出清单', 'export', '', 'small', 'download')) +
      (preparation
        ? '<p class="notice">以下仅为资料准备任务。取得官方依据后，请重新评估合规要求、费用与工期。</p>'
        : '') +
      `<section class="panel plan-head"><div><span class="muted">${preparation ? '资料准备' : '执行方案'} v${project.version}　·　${esc(product.product_name)}</span>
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
      <select id="live-sort" aria-label="排序"><option value="dependency">按任务依赖</option><option value="suggested_start">按启动日期</option><option value="priority">按优先级</option></select>
      <input type="search" id="search" aria-label="搜索任务" placeholder="搜索任务" value="${esc(search)}"></div>
      <div id="live-tasks"></div><small><span class="swipe-hint">横向滑动查看完整时间轴。</span>日期为建议排期，点击任务查看详情。</small>`,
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
    const main=timeline;
    const rows = tasks
      .filter(
        (t) =>
          (!owner || owner === t.owner) &&
          (filter === 'all' || (filter === 'open' ? !done(t) : plan.critical_path.includes(t.id))) &&
          t.title.toLowerCase().includes(search.trim().toLowerCase()),
      )
      .sort((a, b) => (sort === 'dependency' ? 0 : a[sort].localeCompare(b[sort])));
    const mount = main.querySelector('#live-tasks');
    chartObserver?.disconnect();
    if (!rows.length) {
      mount.innerHTML = empty(tasks.length ? '没有匹配的任务' : '当前评估还没有可执行的任务');
      return;
    }
    const first = Math.min(...tasks.map((t) => Date.parse(t.suggested_start)));
    const end = Math.max(...tasks.map((t) => Date.parse(t.suggested_finish)));
    const span = Math.max(1, (end - first) / 86400000);
    const step =
      [1, 2, 3, 5, 7, 14, 30, 60, 90, 180, 365].find((n) => span / n <= 10) || Math.ceil(span / 8);
    const pos = (iso) => (((Date.parse(iso) - first) / 86400000) * 100) / span;
    const ticks = [];
    for (let n = 0; n < span; n += step) {
      const stamp = new Date(first + n * 86400000);
      ticks.push(
        `<span style="left:${(n * 100) / span}%">${stamp.getUTCMonth() + 1}/${stamp.getUTCDate()}</span>`,
      );
    }
    const critical = (t) => plan.critical_path.includes(t.id);
    const state = (t) => (done(t) ? 'complete' : critical(t) ? 'key' : 'standard');
    const axis = `<div class="chart-axis">${ticks.join('')}</div>`;
    mount.innerHTML = `<div class="chart-key"><span>${esc(date(new Date(first).toISOString()))} — ${esc(date(new Date(end).toISOString()))}</span>
      <span class="key">关键路径</span><span class="standard">其他任务</span><span class="complete">已完成</span><span>${icon('arrow')} 前置依赖</span></div>
      <div class="chart-scroll" tabindex="0" role="region" aria-label="任务甘特图，时间轴可横向滚动">
      <div class="timeline" style="--grid-height:${rows.length * 49}px">
      <div class="timeline-head"><div class="chart-name">任务与负责人</div>${axis}</div>
      ${rows
        .map((t) => {
          const desc = `${t.title}，${t.owner}，${day(t.suggested_start)}至${day(t.suggested_finish)}，${t.days} 天`;
          return `<div class="timeline-row">
        <div class="chart-name"><button class="tick" aria-label="${esc(t.title)}完成状态" aria-pressed="${done(t)}" data-action="tick" data-id="${esc(t.id)}">${icon('check')}</button>
          <button class="grow" data-action="project-task" data-id="${esc(t.id)}" title="${esc(desc)}"><strong>${esc(t.title)}</strong><small>${esc(t.owner)}${t.risk_actions?.length ? ' · 已调整' : ''}</small></button>${priority(t)}</div>
        <div class="chart-track"><button class="bar-task ${state(t)}" data-action="project-task" data-id="${esc(t.id)}" title="${esc(desc)}" aria-label="${esc(desc)}" style="left:${pos(t.suggested_start)}%;width:${Math.max(0, pos(t.suggested_finish) - pos(t.suggested_start))}%"><span>${t.days}天</span></button></div></div>`;
        })
        .join('')}
      <svg class="arrows" aria-hidden="true"></svg></div></div>`;
    const chart = mount.querySelector('.timeline');
    const draw = () => {
      const bounds = chart.getBoundingClientRect();
      const rects = new Map(
        [...chart.querySelectorAll('.bar-task')].map((b) => [b.dataset.id, b.getBoundingClientRect()]),
      );
      const paths = [];
      rows.forEach((t) => {
        const target = rects.get(t.id);
        for (const id of t.depends_on) {
          const start = rects.get(id);
          if (!start) continue;
          const x = start.right - bounds.left,
            y = start.top + start.height / 2 - bounds.top;
          const a = target.left - bounds.left,
            b = target.top + target.height / 2 - bounds.top;
          const mid = b - Math.sign(b - y) * 23;
          // Use the gutter between rows when the finish and next start share a date.
          const path = a - x >= 25 ? `H${a - 13}V${b}` : `h8 V${mid} H${a - 13} V${b}`;
          paths.push(`<path d="M${x} ${y} ${path} H${a - 3}" marker-end="url(#dependency)" />`);
        }
      });
      chart.querySelector('.arrows').innerHTML =
        `<defs><marker id="dependency" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><polygon points="0,0 6,3 0,6" fill="#6c948a" stroke="none"/></marker></defs>${paths.join('')}`;
    };
    chartObserver = new ResizeObserver(draw);
    chartObserver.observe(chart);
    draw();
  }
  function inquiry() {
    const p = plan.paths[0];
    const lines = [
      product.product_name + ' · ' + market + '市场',
      p.quote_template,
      project.generation.recurring_cost_inquiry,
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
    const sources = cardQueries(card);
    openDrawer(
      '条款与依据',
      `<h2>${esc(card.title)}</h2>${pill(esc(card.status), levelColor[card.status])}${block('判断', esc(card.explanation || card.reason))}${block('下一步', esc(card.next_step))}
      ${
        sources
          .map((q) =>
            block(
              esc(
                q.retrieval?.kind === 'official_excerpt' ? q.title : q.retrieval?.regulation || q.topic,
              ) +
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
                (q.interpretation?.quote
                  ? '<details><summary>查看引用原文</summary><p>' +
                    esc(q.interpretation.quote) +
                    '</p></details>'
                  : '') +
                (q.retrieval?.text
                  ? '<details><summary>' +
                    (q.retrieval.kind === 'official_excerpt' ? '展开官方网页节选' : '展开条文全文') +
                    '</summary><p>' +
                    esc(q.retrieval.text) +
                    '</p></details>'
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
      ? `<details class="drawer-block"><summary>查看本次下载的官方资料（${evidence.blocks.length} 段）</summary>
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
        (x.quote
          ? '<details class="drawer-block"><summary>查看引用原文</summary><p>' +
            esc(x.quote) +
            '</p></details>'
          : '') +
        original,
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
        await reloadBoard(result.id);
      } finally {
        button.textContent = '开始联网评估';
      }
    },
    'project-task': (id) => taskDetails(taskById(id)),
    'project-card': (i) => cardDetails(cards[i]),
    'extra-detail': (i) => extraDetails(supplemental[i]),
    facts,
    refreshOverview: overview,
    'edit-product': editProduct,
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
        roadmap();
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
        save('tasks-'+project.id, project.completed_tasks);
      } else {
        const r = await request(base + '/tasks/' + encodeURIComponent(id), 'PUT', {
          expected_version: project.version,
          completed,
        });
        project.completed_tasks = r.completed_tasks;
      }
      closeDrawer();
      overview();
      const left = timeline.querySelector('.chart-scroll')?.scrollLeft || 0;
      roadmap();
      const chart = timeline.querySelector('.chart-scroll');
      if (chart) chart.scrollLeft = left;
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
  });
  overview();
  roadmap();
  ctx.signal.addEventListener('abort',()=>chartObserver?.disconnect(),{once:true});
}
