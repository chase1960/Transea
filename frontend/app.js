const el = (id) => document.getElementById(id);
const view = el('view');
const state = { company: localStorage.getItem('company') || 'hearth', market: 'US', scene: 'solo', token: 0 };
const pages = {
  market: ['市场预演', '了解当地买家、评估组合价格和市场准入风险。'],
  action: ['行动方案', '按企业类型制定潜客触达或海外营销方案。'],
  crm: ['客户跟进', '将多轮对话整理成销售可复核的需求卡片。'],
  tracking: ['追踪执行效果', '查看责任人、流程卡点以及自动催办记录。'],
  company: ['企业信息', '选择企业与产品，所有业务模块沿用同一上下文。'],
};
const fieldLabels = {routine:'使用习惯', pain_points:'痛点', desired_features:'关注特征', objections:'反对理由',
  missing_information:'待补信息', consideration:'考虑倾向', quantity:'数量', budget:'预算', deadline:'交期', destination:'目的地'};
const esc = (input) => String(input ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const pill = (label, type='') => `<span class="pill ${esc(type)}">${esc(label)}</span>`;
const safeLink = (url) => {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' && ['www.linkedin.com','www.instagram.com','ig.me'].includes(u.hostname) ? esc(u.href) : '#';
  } catch { return '#'; }
};
const company = () => state.catalog.companies.find(c => c.id === state.company);
let noticeTimer;
let pollTimer;
let pageReads;
const pendingKeys = new Map();
const trackingUrl = (id) => id ? '#tracking?order='+encodeURIComponent(id) : '#tracking';
function notice(message) {
  const box = el('notification');
  box.textContent = message; box.hidden = false;
  clearTimeout(noticeTimer); noticeTimer = setTimeout(() => { box.hidden = true; }, 6000);
}
async function api(path, body, method = body === undefined ? 'GET' : 'POST', headers = {}) {
  let res;
  try {
    res=await fetch(path,{method,...(method==='GET' ? {signal:pageReads?.signal} : {}),
      headers:body===undefined ? headers : {'Content-Type':'application/json',...headers},
      ...(body===undefined ? {} : {body:JSON.stringify(body)}),
    });
  } catch(error) {
    if(error.name==='AbortError') throw error;
    throw new Error(method==='GET'?'网络连接中断，请重试。':'操作回执暂未收到，请核对状态后重试。');
  }
  const data = await res.json().catch(()=>null);
  if (!res.ok || data===null) {
    const msg = Array.isArray(data?.detail) ? data.detail.map(item => item.msg).join('、') : data?.detail;
    const error=new Error(msg || (res.ok?'服务返回了无法识别的内容':`请求失败（HTTP ${res.status}）`));
    error.status=res.status;
    throw error;
  }
  return data;
}
async function requestKey(endpoint, payload) {
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(payload)));
  const key='transea.pending:'+endpoint+':'+Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
  let id=pendingKeys.get(key);
  try {id=sessionStorage.getItem(key) || id;} catch {}
  if(!id){
    id=crypto.randomUUID();
    pendingKeys.set(key,id);
    try {sessionStorage.setItem(key,id);} catch {}
  }
  return {id, discard(){
    pendingKeys.delete(key);
    try {sessionStorage.removeItem(key);} catch {}
  }};
}
async function submitOnce(endpoint,payload){
  const key=await requestKey(endpoint,payload);
  const result=await api(endpoint,payload,'POST',{'Idempotency-Key':key.id});
  key.discard();
  return result;
}
const path = (suffix) => `/api/${state.company}/${suffix}`;
function issueKey(form, prefix) {
  form.dataset.eventId ||= prefix+'-'+crypto.randomUUID();
  return form.dataset.eventId;
}
function downloadMedia(root,result){
  const a=document.createElement('a');
  a.href=root+'/'+result.id+'/media';a.download=result.filename;a.click();
}
const approvalLabels={image:'宣传图',video:'短视频',greet:'潜客触达',followup:'客户跟进'};
const operationLabels={manual:'请在渠道会话中发送已确认话术',processing:'已提交，等待处理',
  needs_review:'渠道结果待核对',sent:'发送成功',failed:'执行失败',generated:'素材已生成'};
function operationResult(root,result,autoDownload=false,remaining=20){
  const host=el('operation-result');
  if(!host) return;
  host.hidden=false;
  host.dataset.action=result.id;
  if(result.status==='generated' && autoDownload) downloadMedia(root,result);
  host.innerHTML=card(approvalLabels[result.kind] || '操作状态', `<p>${esc(operationLabels[result.status] || result.status)}</p>
    ${result.detail? `<p class="muted">${esc(result.detail)}</p>` : ''}
    ${result.status==='manual'? `<pre>${esc(result.text)}</pre><a class="button" href="${safeLink(result.recipient)}" target="_blank" rel="noopener noreferrer">打开渠道会话 ↗</a>` : ''}
    ${result.status==='generated'? `<a class="button" href="${root}/${encodeURIComponent(result.id)}/media" download>下载素材</a>` : ''}
    ${result.status==='processing'? '<button type="button" id="refresh-operation" class="secondary">刷新处理状态</button>' : ''}`);
  if(result.status!=='processing') return;
  const statusButton=el('refresh-operation');
  const current=()=>host.isConnected && statusButton.isConnected && host.dataset.action===result.id;
  let timer;
  async function check(){
    clearTimeout(timer);
    if(!current() || statusButton.disabled) return;
    try {
      statusButton.disabled=true;
      const latest=await api(root+'/'+result.id);
      if(current()) operationResult(root,latest,autoDownload,remaining-1);
    } catch(error){
      if(current()) notice(error.message);
    } finally {statusButton.disabled=false;}
  }
  statusButton.onclick=check;
  if(remaining>0) timer=setTimeout(check,remaining>=16?650:2500);
}
function recentOperations(){
  view.insertAdjacentHTML('beforeend',`<details id="recent-operations" class="card operation-result">
    <summary>最近操作</summary><div id="recent-operations-list"></div></details>
    <div id="operation-result" class="operation-result" hidden></div>`);
  const holder=el('recent-operations-list');
  const root=path('approvals');
  bind('#recent-operations','toggle',async details=>{
    if(!details.open) return;
    const items=await api(root);
    if(!holder.isConnected) return;
    holder.innerHTML=items.length?items.map(item=>`<div class="sub row"><strong>${esc(approvalLabels[item.kind])}</strong>
      ${pill(operationLabels[item.status] || item.status)}<button type="button" class="quiet" data-recent="${esc(item.id)}">查看状态</button></div>`).join(''):
      empty('暂无已确认的素材或触达操作。');
    bind('[data-recent]','click',async node=>{const result=await api(root+'/'+node.dataset.recent);
      if(node.isConnected) operationResult(root,result);});
  });
}
const card = (title, content, extra='') => `<section class="card ${extra}"><h2>${esc(title)}</h2>${content}</section>`;
const empty = (text) => `<p class="muted">${esc(text)}</p>`;
function table(headers, body, absent) {
  return body.length ? `<div class="table"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr>
  </thead><tbody>${body.join('')}</tbody></table></div>` : empty(absent);
}
const values = (form) => Object.fromEntries(new FormData(form));
const button = (id, caption, style='secondary') => `<button type="button" id="${id}" class="${style}">${caption}</button>`;
function bind(selector, type, fn) {
  view.querySelectorAll(selector).forEach(node => node.addEventListener(type, async event => {
    if (event.type === 'submit') event.preventDefault();
    const actor = node.tagName === 'FORM' ? node.querySelector('button[type=submit]') : node;
    if (actor instanceof HTMLButtonElement) actor.disabled = true;
    try { await fn(node, event); } catch (error) { if(error.name!=='AbortError' && node.isConnected) notice(error.message); }
    finally { if (actor instanceof HTMLButtonElement) actor.disabled = false; }
  }));
}
function confirmation({ title, description, detail, approve='确认执行', decline='不了' }) {
  const dialog = el('approval');
  if(dialog.open) throw new Error('请先处理当前确认框');
  el('approval-title').textContent = title;
  el('approval-copy').textContent = description;
  el('approval-detail').textContent = detail;
  el('approve').textContent = approve;
  el('decline').textContent = decline;
  return new Promise(resolve => {
    el('approve').onclick = () => dialog.close('approve');
    el('decline').onclick = () => dialog.close('decline');
    dialog.returnValue = 'decline';
    dialog.addEventListener('close', () => resolve(dialog.returnValue), {once:true});
    dialog.showModal();
  });
}
function marketControls() {
  return `<div class="toolbar"><div class="row">${pill(company().type+' 端企业')}${pill(company().sku)}</div>
    <label>目标市场<select id="market-select">${company().markets.map(key=>`<option value="${key}" ${state.market===key?'selected':''}>${esc(state.catalog.markets[key].name)}</option>`).join('')}</select></label></div>`;
}
function shell(page, body) {
  view.innerHTML = `<section class="hero"><span class="context">${esc(company().name)} / ${esc(company().product)}</span>
    <h1>${pages[page][0]}</h1><p>${pages[page][1]}</p></section>${marketControls()}${body}`;
  bind('#market-select','change',node=>{state.market=node.value; return render();});
}
async function approved(spec) {
  const targetCompany = state.company;
  const pageToken = state.token;
  const root = `/api/${targetCompany}/approvals`;
  const key=await requestKey(root,spec);
  const pending=await api(root,spec,'POST',{'Idempotency-Key':key.id});
  if(pageToken!==state.token) return pending;
  const text = pending.campaign ? pending.campaign.headline + '\n' + pending.campaign.body :
    pending.order ? [
      `${state.catalog.markets[pending.order.market].name} / ${pending.order.sku} / ${pending.order.quantity} 件`,
      pending.order.customer ? `客户 ${pending.order.customer.name} / 销售 ${pending.order.customer.sales_owner}` : '',
      pending.order.experiment ? `报价组合 ${pending.order.experiment.price} ${pending.order.experiment.currency}` : '',
    ].filter(Boolean).join('\n') :
    `${pending.recipient}\n\n${pending.text}`;
  let result=pending;
  if(pending.status==='pending'){
    if(Date.now()/1000-pending.created>1800){
      key.discard();
      throw new Error('授权预览已过期，请再次预览');
    }
    const decision = await confirmation({ title:'确认执行', description:'核对目标和内容后继续。', detail:text,
      approve:{image:'好的，请帮我生成图片',video:'好的，请帮我生成短视频',greet:'好的，请帮我发送',
        followup:'确认发送',order:'确认创建出海单'}[spec.kind] });
    if(pageToken!==state.token) return pending;
    try {
      result=await api(root+'/'+pending.id,{decision},'POST',{'Prefer':'respond-async'});
    } catch(error){
      // A definite rejection requires a fresh snapshot. An unknown result must reuse the current key.
      if([400,404,409,422].includes(error.status)) key.discard();
      throw error;
    }
  }
  key.discard();
  if(pageToken===state.token && spec.kind!=='order' && result.status!=='declined'){
    operationResult(root,result,spec.kind==='image' || spec.kind==='video');
  } else if(result.status==='failed'){
    throw new Error(result.detail || '执行失败');
  }
  notice(({declined:'已取消', generated:'素材已生成', created:'出海单已创建', sent:'发送成功',
    manual:'请点击打开渠道会话', processing:'已提交，等待渠道回执', needs_review:'渠道结果待核对', failed:'发送失败'})[result.status] || '已记录授权');
  return result;
}
async function info(token) {
  let availability;
  try {availability=await api(path('readiness'));}
  catch(error) {if(error.name==='AbortError') return;}
  if(token!==state.token) return;
  const labels={simulation:'TinyTroupe 模拟',crm_model:'AI 需求复核',compliance_model:'联网合规',
    lead_search:'潜客在线检索',message_gateway:'直发网关',message_lookup:'回执查询',
    real_supply:'实际排程',image:'宣传图',video:'短视频'};
  shell('company', `<div class="grid">${state.catalog.companies.map(item=>card(item.name,
    `<p>${pill(item.type+' 端')}${pill(item.sku)}</p><h3>${esc(item.product)}</h3>
    <p class="muted">${esc(item.description)}</p><ul>${item.facts.map(fact=>`<li>${esc(fact)}</li>`).join('')}</ul>
    <button data-company="${item.id}" class="${state.company===item.id?'secondary':''}">${state.company===item.id?'当前企业':'切换到此企业'}</button>`)).join('')}
    ${card('交付就绪检查',availability?`<p class="muted">配置检查 · 服务能否连通以实际执行结果为准。</p>
      <dl>${Object.entries(labels).map(([key,label])=>`<dt>${label}</dt><dd>${pill(availability.services[key]?'已配置':'待配置',availability.services[key]?'done':'')}</dd>`).join('')}</dl>
      ${Object.values(availability.queue).some(job=>job.queued || job.working)?
        `<p class="muted">${Object.values(availability.queue).reduce((total,job)=>total+job.queued,0)} 个排队 ·
          ${Object.values(availability.queue).reduce((total,job)=>total+job.working,0)} 个处理中</p>`:''}
      <p class="muted">无直发网关时可进入渠道会话。无实际排程服务时可登记排程凭证。</p>`:
      empty('暂时无法读取配置检查。'),'full')}</div>`);
  bind('[data-company]','click',node=>{
    state.company=node.dataset.company;
    state.editContact=null;
    state.orderContact=null;
    localStorage.setItem('company', state.company);
    return render();
  });
}
function facts(values) {
  return `<dl>${Object.entries(values || {}).filter(([,v])=>v).map(([key,v])=>
    `<dt>${esc(fieldLabels[key] || key)}</dt><dd>${esc(typeof v==='object'? v.value : v)}${v?.quote?` <small>「${esc(v.quote)}」</small>`:''}</dd>`).join('')}</dl>`;
}
async function market(token) {
  const m = state.market;
  const [archived, jobs, risk, signals, assessments] = await Promise.all([
    api(path('research/archive')), api(path('research/jobs?market='+m+'&compact=true')), api(path('compliance?market='+m)),
    api(path('signals?market='+m)), api(path('compliance/history')),
  ]);
  if (token !== state.token) return;
  const latest = jobs.find(j=>j.result?.market===m && (j.result.profiles?.length || j.result.offers?.length))?.result;
  const sample = latest?.profiles?.length ? latest : (archived.metadata?.market===m ? archived : null);
  const profiles = sample?.profiles || [];
  const offers = latest?.offers || [];
  const status = jobs[0]?.status;
  const recommendation=latest?.price_recommendation;
  const recommendationNotes={incomplete_evidence:'报价回答有缺失，请补齐预演后再比较。',
    no_positive_purchase_candidate:'当前样本未出现明确的候选报价。',tied_evidence:'最高报价组合的反馈持平，需用真人报价继续验证。'};
  const recommendationText=recommendation?.status==='candidate'?
    '真人验证候选 '+recommendation.price+' '+recommendation.currency:
    recommendationNotes[recommendation?.reason];
  const statuses={running:'模拟运行中',complete:'模拟已完成',partial_failure:'模拟有部分结果',failed:'模拟失败，请检查本地日志',interrupted:'模拟中断'};
  const simulated = profiles.length ? profiles.map(person=>`<article class="sub"><h3>${esc(person.name)} <small>${esc(person.segment)}</small></h3>
    ${person.features.map(feature=>pill(feature.feature)).join(' ')}<details><summary>查看对话提取的特征</summary>${facts(person.facts)}</details></article>`).join('') :
    empty('当前企业与目标市场尚无消费者预演。');
  const profileCard = card('当地消费者画像', `<p class="muted">TinyTroupe 合成样本 · 真人反馈 0${sample?.source==='archive'?' · 已存档访谈':''}</p>${simulated}`);
  const pricing = card('价格组合方案', `<form class="form" id="simulation"><div class="row">
    <label>价格一<input name="first" type="number" min=".01" step=".01" required placeholder="49.99"></label>
    <label>价格二<input name="second" type="number" min=".01" step=".01" required placeholder="69.99"></label>
    <label>价格三（可选）<input name="third" type="number" min=".01" step=".01" placeholder="89.99"></label>
    <button type="submit">运行预演</button></div></form>
    <p id="research-status" class="muted">${esc(statuses[status] || '比较同一 SKU 的购买与询价反应。')}</p>
    <div><button type="button" id="show-research-results" class="secondary" hidden>查看最新预演结果</button></div>
    ${recommendationText?`<p class="muted">${esc(recommendationText)}</p>`:''}
    ${table(['市场、SKU、币种','价格','购买','询价','拒绝','未知','有效样本'], offers.map(o=>
      `<tr><td>${o.tags.map(t=>pill(t)).join('')}</td><td>${o.price}</td><td>${o.buy}</td><td>${o.inquire}</td><td>${o.pass}</td><td>${o.unknown}</td>
          <td>${o.expected===undefined?'—':esc(o.answered+' / '+o.expected)}</td></tr>`),
    '完成价格实验后显示方案。')}`);
  const assessment = assessments.find(item=>item.market===m);
  const policy = assessment?.report;
  const risks = card('政策合规风险检测', `<p class="muted">产品资料预检 · ${esc(risk.sku)}</p>
    ${risk.risks.map(r=>`<article class="sub"><h3>${pill({high:'高',medium:'中',low:'低'}[r.level],r.level)} ${esc(r.title)}</h3><p>${esc(r.correction)}</p></article>`).join('')}
    ${button('check-risk','发起合规评估')}
    ${policy ? `<details><summary>查看已保存合规评估</summary>
      <p>${esc(policy.conclusion)}</p>${policy.cards.map(c=>`<p class="sub">${esc(c.title || c.rule_id)} · ${esc(c.status)}</p>`).join('')}
      <details><summary>评估明细</summary><pre>${esc(JSON.stringify(policy,null,2))}</pre></details></details>
      <div class="row">${button('read-risk','查看监控和整改草案')}${button('refresh-risk','刷新合规信源')}</div>
      <div id="risk-monitor"></div>`:''}`);
  const mood = card('市场情绪监控', `<div class="metrics">${Object.entries({positive:'正向', neutral:'中性', negative:'负向'}).map(([k,v])=>
      `<div><strong>${signals.counts[k]}</strong>${v}</div>`).join('')}</div>
      <form id="signal" class="form"><div class="row"><label>信号摘要<input name="headline" maxlength="150" required></label>
      <label>来源<input name="source" maxlength="150" required></label><label>情绪<select name="tone"><option value="positive">正向</option><option value="neutral">中性</option><option value="negative">负向</option></select></label>
      <button type="submit" class="secondary">登记信号</button></div></form>
      ${table(['信号','来源'], signals.items.map(r=>`<tr><td>${esc(r.headline)}</td><td>${esc(r.source)}</td></tr>`),'此市场尚未登记信号。')}
      ${signals.policy_replay.length?`<details><summary>合规模拟信号</summary>${signals.policy_replay.map(r=>`<p>${esc(r.title)} · ${esc(r.source)}</p>`).join('')}</details>`:''}`);
  shell('market',`<div class="grid">${profileCard}${pricing}${risks}${mood}</div>`);
  bind('#show-research-results','click',render);
  const running=jobs.find(job=>job.status==='running');
  if(running){
    const jobPath=path('research/jobs/'+encodeURIComponent(running.id)+'/status');
    const poll=async()=>{
      try {
        const current=await api(jobPath);
        if(token!==state.token) return;
        if(current && current.status!=='running'){
          el('research-status').textContent=statuses[current.status] || '预演状态已更新';
          el('show-research-results').hidden=false;
          return;
        }
      } catch(error) {
        if(token!==state.token) return;
        el('research-status').textContent='暂时无法读取模拟状态，将自动重试';
      }
      if(token===state.token) pollTimer=setTimeout(poll,4500);
    };
    pollTimer=setTimeout(poll,4500);
  }
  bind('#signal','submit',async form=>{await api(path('signals'),{...values(form),market:m});notice('已登记市场信号');await render();});
  bind('#simulation','submit',async form=>{
    const prices=Object.values(values(form)).filter(Boolean).map(Number);
    const answer=await confirmation({title:'运行 TinyTroupe',description:'模拟会调用已配置的模型。',detail:prices.join(' / ')+' '+state.catalog.markets[m].currency});
    if(answer==='approve'){await submitOnce(path('research/jobs'),{market:m, prices, approved:true});notice('已提交模拟任务');await render();}
  });
  async function showRisk(){
    const resource=path('compliance/'+assessment.id+'/monitoring');
    const report=await api(resource);
    const target=el('risk-monitor');
    target.innerHTML = `<p class="sub">方案版本 ${report.current_version} · 候选信号 ${report.candidates}</p>
      <p class="muted">${esc(report.source_error || report.coverage_note || '')}</p>
      ${report.pending.length ? report.pending.map((item,i)=> `<article class="sub"><h3>${esc(item.title)}</h3><p>${esc(item.reason)}</p>
      <details><summary>查看调整草案</summary><pre>${esc(JSON.stringify(item.draft,null,2))}</pre></details>
      <button type="button" class="secondary" data-remedy="${i}" data-decision="adopt">采纳</button>
      <button type="button" class="quiet" data-remedy="${i}" data-decision="defer">暂缓</button>
      <button type="button" class="quiet" data-remedy="${i}" data-decision="reject">拒绝</button></article>`).join(''):
      empty('当前暂无待处理整改草案。')}`;
    bind('[data-remedy]','click',async node=>{
      const item=report.pending[Number(node.dataset.remedy)];
      const action=node.dataset.decision;
      const label={adopt:'采纳',defer:'暂缓',reject:'拒绝'}[action];
      const answer=await confirmation({title:label+'整改草案',description:'按当前评估版本记录处理决定。',detail:item.title+'\n'+item.reason});
      if(answer==='approve'){
        await api(path('compliance/'+assessment.id+'/remediation'),{report_id:item.report_id,source_id:item.source_id,
          expected_version:report.current_version,action,reason:'在工作台确认'+label});
        await showRisk();
      }
    });
  }
  bind('#read-risk','click',showRisk);
  bind('#refresh-risk','click',async()=>{
    const answer=await confirmation({title:'刷新合规信源',description:'从 hegui 配置的来源采集并分析。',detail:policy.conclusion});
    if(answer==='approve'){await api(path('compliance/'+assessment.id+'/monitoring'),{approved:true});await showRisk();}
  });
  bind('#check-risk','click',async ()=>{
    const answer=await confirmation({title:'发起合规评估',description:'配置联网模型后，此操作可能产生模型调用。',detail:state.catalog.markets[m].name+' / '+company().sku});
    if(answer==='approve'){await api(path('compliance'),{market:m,approved:true});notice('已保存合规评估');await render();}
  });
}
async function action(token) {
  const [data, contacts, simulations]=await Promise.all([
    api(path('actions?market='+state.market)),api(path('contacts')),api(path('research/jobs?market='+state.market+'&compact=true')),
  ]);
  if(token!==state.token) return;
  const chosen=contacts.find(c=>c.id===state.orderContact);
  const offers=simulations.filter(job=>['complete','partial_failure'].includes(job.status) && job.result?.market===state.market)
    .flatMap(job=>(job.result.offers || []).map(offer=>({job:job.id,...offer})));
  const order=card('一句话下单',`<form id="order" class="form">
    <label>出海需求<input name="sentence" required placeholder="例如 向美国出货 500 台"></label>
    <label>关联客户<select name="contact_id"><option value="">暂不关联</option>${contacts.map(c=>
      `<option value="${esc(c.id)}" ${c.id===chosen?.id?'selected':''}>${esc(c.name)} · ${esc(c.sales_owner)}</option>`).join('')}</select></label>
    ${offers.length?`<label>报价组合（可选）<select name="offer"><option value="">暂不关联</option>${offers.map((offer,i)=>
      `<option value="${i}">${esc(offer.price)} ${esc(offer.currency)} · ${esc(offer.id)} · ${esc(offer.job.slice(0,8))}</option>`).join('')}</select></label>`:''}
    <div><button type="submit">预览出海单</button></div></form>`);
  if(company().type==='B'){
    shell('action',`<div class="grid">${card('潜在顾客',`<p>${esc(data.greeting)}</p><p class="muted">是否帮你直接发送到对话框？</p>
      ${button('lead-search','在线检索前 5 位潜客')}
      ${table(['顾客','来源平台','顾客概况','链接'],data.leads.map(l=>`<tr><td>${esc(l.name)}</td><td>${esc(l.platform)}</td>
      <td>${esc(l.summary)}<br><small>${esc(l.intent)}</small></td><td><a href="${safeLink(l.chat)}" target="_blank" rel="noopener noreferrer">打开聊天 ↗</a>
      <button type="button" data-greet="${esc(l.id)}" class="quiet">预览发送</button></td></tr>`),'请先检索潜客。')}`,'full')}${order}</div>`);
    bind('#lead-search','click',async()=>{
      const ok=await confirmation({title:'检索潜在顾客',description:'检索公开资料并按匹配度排序。',detail:company().product+' / '+state.catalog.markets[state.market].name});
      if(ok==='approve'){await api(path('actions/search'),{market:state.market,approved:true});await render();}
    });
    bind('[data-greet]','click',node=>approved({kind:'greet',target:node.dataset.greet}));
  }else{
    const plan=data.campaigns[state.scene];
    shell('action',`<div class="grid">${card('海外营销方案',`<p>是否帮你直接做成宣传图或短视频？</p>
      <div class="row">${button('make-image','生成宣传图')}${button('make-video','生成短视频')}${button('skip-media','不了','quiet')}</div>
      <div class="sub row">${Object.entries(data.campaigns).map(([key,s])=>`<button class="secondary scene" type="button" data-scene="${key}" aria-pressed="${key===state.scene}">${esc(s.name)}</button>`).join('')}</div>
      <div class="campaign"><h3>${esc(plan.headline)}</h3><p>${esc(plan.body)}</p><small>${esc(plan.angle)}</small></div>
      <ol>${plan.shots.map(s=>`<li>${esc(s)}</li>`).join('')}</ol>`)}${order}</div>`);
    bind('[data-scene]','click',node=>{state.scene=node.dataset.scene;return render();});
    bind('#make-image','click',()=>approved({kind:'image',scene:state.scene}));
    bind('#make-video','click',()=>approved({kind:'video',scene:state.scene}));
    bind('#skip-media','click',()=>notice('保留当前营销方案'));
  }
  recentOperations();
  bind('#order','submit',async form=>{
    const {sentence,contact_id,offer}=values(form);
    const selection=offer ? offers[Number(offer)] : null;
    const result=await approved({kind:'order',sentence,contact_id:contact_id || null,
      ...(selection ? {experiment_id:selection.job,offer_id:selection.id} : {})});
    if(result.status==='created'){
      state.orderContact=null;
      location.hash=trackingUrl(result.order_id).slice(1);
    }
  });
}
async function crm(token) {
  const [contacts, plan]=await Promise.all([api(path('contacts')),api(path('actions?market='+state.market))]);
  if(token!==state.token) return;
  const selected=contacts.find(c=>c.id===state.editContact);
  const high=contacts.filter(c=>c.segment==='high');
  const other=contacts.filter(c=>c.segment!=='high');
  const label={recent:'近期已联系',light:'轻度流失',heavy:'重度流失'};
  const textLine = (turn) => (turn.role==='sales'?'销售：':'客户：')+turn.text.replaceAll('\n',' ');
  shell('crm',`<div class="grid">${card('高意向客户',high.length? high.map(c=>`<article class="sub"><h3>${esc(c.name)}</h3>
      <p>${pill('销售接手','high')} ${esc(c.handoff)}</p>${facts(c.requirements.fields)}
      <p class="muted">${esc(c.requirements.evidence)}</p><button class="quiet" data-edit="${c.id}">更新对话</button><button class="quiet" data-extract="${c.id}">AI 复核需求</button>
      <button class="secondary" data-order-contact="${esc(c.id)}">创建关联出海单</button></article>`).join(''):empty('暂无明确表达购买意愿的客户。'))}
    ${card('兴趣人群运营',`<p class="muted">轻度流失 7 天 · 重度流失 30 天</p>
    ${table(['联系人','阶段','操作'],other.map(c=>`<tr><td>${esc(c.name)}</td><td>${pill(label[c.segment],c.segment)}</td>
      <td><button class="quiet" data-edit="${c.id}">更新对话</button>
      ${c.segment!=='recent'? `<button class="quiet" data-follow="${c.id}">AI 帮你一键运维</button>`:''}</td></tr>`),'暂无待运营联系人。')}`)}
    ${card(selected?'更新客户沟通':'录入客户沟通',`<form id="contact" class="form" data-id="${esc(selected?.id||'')}"><div class="row">
    <label>客户<input name="name" required value="${esc(selected?.name)}"></label>
    <label>销售负责人<input name="sales_owner" required value="${esc(selected?.sales_owner)}"></label>
    <label>最近联系日<input type="date" name="last_contact" required value="${esc(selected?.last_contact?.slice(0,10)||new Date().toISOString().slice(0,10))}"></label>
    <label>关联现有潜客<select name="lead_id"><option value="">未关联</option>${selected?.lead_id && !plan.leads.some(l=>l.id===selected.lead_id) ?
        `<option value="${esc(selected.lead_id)}" selected>保留原有潜客关联</option>` : ''}${plan.leads.map(l=>`<option value="${esc(l.id)}" ${l.id===selected?.lead_id?'selected':''}>${esc(l.name)}</option>`).join('')}</select></label>
    <label>公开渠道资料链接<input type="url" name="profile_url" value="${esc(selected?.profile_url)}" placeholder="Instagram 或 LinkedIn"></label></div>
    <label>对话记录<textarea name="messages" required placeholder="每行一轮，例如 客户：我要购买 300 台，交期 2027-03-01">${esc(selected?.messages.map(textLine).join('\n'))}</textarea></label>
    <div><button type="submit">保存并提取需求</button>${selected?button('new-contact','新联系人','quiet'):''}</div></form>`,'full')}</div>`);
  recentOperations();
  bind('[data-order-contact]','click',node=>{
    state.orderContact=node.dataset.orderContact;
    location.hash='action';
  });
  bind('[data-edit]','click',node=>{state.editContact=node.dataset.edit; return render();});
  bind('#new-contact','click',()=>{state.editContact=null; return render();});
  bind('[data-follow]','click',async node=>{const result=await approved({kind:'followup',target:node.dataset.follow});
    if(result.status==='sent') await render();});
  bind('[data-extract]','click',async node=>{
    const contact=high.find(c=>c.id===node.dataset.extract);
    const answer=await confirmation({title:'AI 复核需求',description:'将客户发言提交给已配置的模型。',detail:contact.name});
    if(answer==='approve'){await api(path('contacts/'+contact.id+'/extract'),{approved:true});await render();}
  });
  bind('#contact','submit',async form=>{
    const data=values(form);
    const messages=data.messages.split(/\r?\n/).filter(line=>line.trim()).map(line=>({
      role:/^\s*销售[:：]/.test(line)?'sales':'customer',text:line.replace(/^\s*(客户|销售)[:：]\s*/,''),
    }));
    const payload={...data,messages,lead_id:data.lead_id||null,profile_url:data.profile_url||null,
      last_contact:data.last_contact+'T00:00:00Z'};
    if(form.dataset.id) await api(path('contacts/'+form.dataset.id),payload,'PUT');
    else await submitOnce(path('contacts'),payload);
    state.editContact=null;notice('已保存需求卡片');await render();
  });
}
const evidenceSteps={compliance:'compliance',sales:'sales',purchase:'supply',delivery:'delivery'};
const evidenceLabels={compliance:'合规放行',sales:'销售确认',supply:'采购排程',delivery:'交付签收'};
function orderEvidence(order, assessments){
  const active=order.nodes.find(n=>['active','blocked','waiting'].includes(n.state));
  const kind=evidenceSteps[active?.stage];
  const fields={
    sales:`<label>销售确认编号<input name="confirmation_ref" required maxlength="150"></label>
      <label>确认说明<textarea name="notes" required maxlength="4000"></textarea></label>`,
    compliance:`<label>放行凭证编号<input name="clearance_ref" required maxlength="150"></label>
      <label>关联 hegui 评估（可选）<select name="assessment_id"><option value="">已人工复核</option>
        ${assessments.filter(item=>item.market===order.market && item.report.cards?.length).map(item=>
          `<option value="${esc(item.id)}" data-version="${esc(item.report.version)}">${esc(item.report.product?.product_name || item.id)} · 版本 ${esc(item.report.version)}</option>`).join('')}
      </select></label><p id="review-version" class="muted" hidden></p>
      <label>复核说明<textarea name="notes" required maxlength="4000"></textarea></label>`,
    supply:`<label>排程凭证编号<input name="plan_ref" required maxlength="150"></label>
      <label>排程来源系统<input name="source_system" required maxlength="150"></label>
      <label>计划发货日<input type="date" name="expected_ship_on" required></label>`,
    delivery:`<label>签收凭证编号<input name="delivery_ref" required maxlength="150"></label>
      <label>签收时间<input type="datetime-local" name="delivered_at" required></label>
      <label>签收说明<textarea name="notes" required maxlength="4000"></textarea></label>`,
  };
  const current=order.evidence[kind];
  const form=order.mode==='tracked' && kind && active.state!=='waiting' ?
    `<details ${current?'':'open'} class="sub"><summary>${current?'更新':'归档'}${evidenceLabels[kind]}凭证</summary>
      <form id="order-evidence" class="form" data-kind="${kind}">
        <label>经办人<input name="actor" required maxlength="150" value="${esc(active.owner)}"></label>
        ${fields[kind]}
        <div class="row"><button type="submit">保存${evidenceLabels[kind]}凭证</button>
        ${kind==='supply'?button('sync-order-supply','从排程服务读取凭证'):''}</div>
      </form>
      ${kind==='supply'?'<p class="muted">若未配置排程服务，可按实际排程单登记凭证。</p>':''}
    </details>` : '';
  return `<p><strong>${esc(order.number)}</strong> ${pill(order.status==='delivered'?'已交付':'执行中',order.status==='delivered'?'done':'')}</p>
    <p class="muted">${esc(state.catalog.markets[order.market]?.name || order.market)} · ${esc(order.sku)} · ${esc(order.quantity)} 件</p>
    ${order.customer?`<details><summary>查看客户需求快照 · ${esc(order.customer.name)}</summary>
      <p class="muted">销售负责人 ${esc(order.customer.sales_owner)}</p>${facts(order.customer.requirements.fields)}
      ${order.customer.messages.map(turn=>`<p>${esc(turn.text)}</p>`).join('')}</details>` : '<p class="muted">这张单未关联客户，按普通流程推进。</p>'}
    ${order.milestones.length? `<details ${order.status==='delivered'?'open':''}><summary>执行凭证（${order.milestones.length}）</summary>
      ${order.milestones.map(item=>`<p class="sub"><strong>${esc(evidenceLabels[item.kind])}</strong>
        ${esc(item.fields.clearance_ref || item.fields.confirmation_ref || item.fields.plan_ref || item.fields.delivery_ref)}
        <small>版本 ${esc(item.revision)} · ${esc(item.fields.actor)}</small></p>`).join('')}</details>`:''}
    ${form}
    ${order.customer ? `<details class="sub"><summary>记录业务反馈</summary>
      <form id="order-feedback" class="form"><div class="row">
      <label>反馈类型<select name="kind"><option value="outreach">已触达</option>
        ${order.experiment?'<option value="price_presented">已实际报价</option>':''}
        <option value="reply">客户回复</option><option value="qualified_inquiry">有效询价</option>
        <option value="quote_accepted">接受报价</option>
        ${order.evidence.sales?'<option value="converted">成交</option>':''}</select></label>
      <label>经办人<input name="actor" required maxlength="150" value="${esc(order.customer.sales_owner)}"></label></div>
      <label>业务凭证或客户原话<textarea name="evidence" required maxlength="4000"></textarea></label>
      <div><button type="submit">保存业务反馈</button></div></form></details>` : ''}`;
}
function bindOrderEvidence(order){
  const resource=path('orders/'+order.id);
  const evidence=el('order-evidence');
  const feedbackPath=path('feedback');
  let assessmentCheck=0;
  bind('#order-evidence [name=assessment_id]','change',async select=>{
    const check=++assessmentCheck;
    const hint=el('review-version');
    const option=select.selectedOptions[0];
    hint.hidden=!option.value;
    if(!option.value) return;
    hint.textContent='正在读取合规版本…';
    try {
      const report=await api(path('compliance/'+encodeURIComponent(option.value)+'/monitoring'));
      if(check===assessmentCheck && hint.isConnected){
        option.dataset.version=report.current_version;
        hint.textContent='当前方案版本 '+report.current_version+'。请核对后归档放行凭证。';
      }
    } catch(error) {
      if(check===assessmentCheck && hint.isConnected) hint.textContent=error.message;
    }
  });
  bind('#order-evidence','submit',async form=>{
    const kind=form.dataset.kind;
    const body={...values(form),kind,expected_revision:order.revision,event_id:issueKey(form,'evidence')};
    if(kind==='compliance'){
      const selected=form.elements.assessment_id.selectedOptions[0];
      body.assessment_id=selected.value || null;
      body.assessment_version=selected.value ? Number(selected.dataset.version) : null;
    }
    if(kind==='supply') body.simulated=false;
    if(kind==='delivery') body.delivered_at=new Date(body.delivered_at).toISOString();
    try {
      await api(resource+'/evidence',body);
    } catch(error) {
      if(error.status===409) notice(error.message+'。请刷新订单后核对凭证。');
      else throw error;
      return;
    }
    notice('凭证已归档，可以完成当前节点');
    await render();
  });
  bind('#sync-order-supply','click',async()=>{
    const actor=evidence.elements.actor;
    if(!actor.reportValidity()) return;
    const access=await confirmation({title:'读取排程凭证',description:'从已配置的排程服务读取同一订单的实际排程。',detail:order.number});
    if(access!=='approve') return;
    await api(resource+'/supply-sync',{event_id:issueKey(evidence,'supply'),expected_revision:order.revision,
      actor:actor.value,approved:true});
    notice('排程凭证已归档');await render();
  });
  bind('#order-feedback','submit',async form=>{
    form.dataset.eventTime ||= new Date().toISOString();
    await api(feedbackPath,{...values(form),event_id:issueKey(form,'feedback'),
      market:order.market,order_id:order.id,occurred_at:form.dataset.eventTime});
    form.reset();delete form.dataset.eventId;delete form.dataset.eventTime;
    notice('业务反馈已保存');
  });
}

async function tracking(token) {
  const params=new URLSearchParams(location.hash.split('?')[1]);
  const id=params.get('order');
  const scope=id ? api(path('orders/'+encodeURIComponent(id))).then(order=>({order}))
    .catch(async error=>{
      if(error.name==='AbortError') throw error;
      return {flow:await api(path('workflow')),orderError:error.message};
    }) : api(path('workflow')).then(flow=>({flow}));
  const [{flow,order,orderError},inbox,orders]=await Promise.all([
    scope,api(path('notifications')),api(path('orders')),
  ]);
  if(token!==state.token) return;
  const needsCompliance=order?.nodes.some(node=>node.stage==='compliance' && ['active','blocked'].includes(node.state));
  const assessments=needsCompliance ? await api(path('compliance/history')).catch(error=>{
    if(error.name==='AbortError') throw error;
    return [];
  }) : [];
  if(token!==state.token) return;
  const nodes=order?order.nodes:flow.nodes;
  const labels={pending:'未开始',active:'进行中',done:'已完成',blocked:'卡点',waiting:'外部等待'};
  shell('tracking',`<div class="grid">
    ${card('出海单',`<div class="row"><label>选择出海单<select id="open-order">
        <option value="">全部流程</option>${orders.map(item=>`<option value="${esc(item.id)}" ${item.id===id?'selected':''}>
          ${esc(state.catalog.markets[item.market]?.name || item.market)} · ${esc(item.sku)} × ${esc(item.quantity)} · ${esc(item.number.slice(-8))}
        </option>`).join('')}</select></label>${id?button('refresh-order','刷新订单'):''}</div>
      ${order?orderEvidence(order,assessments):empty(orderError || (orders.length?'选择出海单后查看客户快照和执行凭证。':'尚未创建出海单。'))}`,
      'full')}
    ${card('流程节点', `<form id="project" class="form"><div class="row">
      <label>项目名称<input name="title" required></label>
      <label>卡点倍率<input name="factor" type="number" min="1.1" step=".1" max="10" value="1.5" required></label>
      <label>催办间隔（小时）<input name="cooldown_hours" type="number" min="1" max="720" value="24" required></label>
      <label>计时方式<select name="clock"><option value="elapsed">自然小时</option><option value="business">工作小时</option></select></label>
      <label id="workflow-zone" hidden>工作时区<input name="timezone" value="${esc(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')}"></label>
      <button type="submit">创建流程</button></div>
      <details><summary>配置节点负责人</summary><div class="row">${Object.entries({discovery:'市场调研',compliance:'合规复核',sales:'需求确认',purchase:'采购与排产',delivery:'交付确认'})
        .map(([k,v])=>`<label>${v}<input name="${k}" placeholder="使用默认负责人"></label>`).join('')}</div></details></form>
      <form id="node-wait" class="form sub" hidden><label>外部等待原因<input name="reason" maxlength="150" required></label>
        <div><button type="submit">确认暂停计时</button> ${button('cancel-wait','取消','quiet')}</div></form>
      ${table(['项目','动作节点','负责人','基准小时','已耗时','状态'],nodes.map(n=>`<tr><td>${esc(n.title)}</td>
      <td>${esc(n.label)}</td><td>${esc(n.owner)}</td><td>${n.expected_hours}<br><small>${n.baseline_source==='history'?'历史均值':'预设'} · ${n.samples} 样本</small></td>
      <td>${n.elapsed_hours} 小时${n.excluded_wait_hours?`<br><small>扣除等待 ${esc(n.excluded_wait_hours)} 小时</small>`:''}</td>
      <td>${pill(labels[n.state],n.state)}
      ${n.state==='waiting'?`<p class="muted">${esc(n.wait_reason)}</p><button data-resume="${n.id}" class="quiet">恢复计时</button>`:''}
      ${['active','blocked'].includes(n.state)?
        `<button data-wait="${n.id}" class="quiet">暂停计时</button>
        ${order?.mode==='tracked' && evidenceSteps[n.stage] && !order.evidence[evidenceSteps[n.stage]] ?
          `<a href="#order-evidence" data-jump-evidence>先归档凭证</a>` :
          `<button data-complete="${n.id}" class="quiet">完成节点</button>`}`:''}</td></tr>`),'创建项目后开始记录节点时长。')}`,'full')}
    ${card('催办通知',`<label>按负责人筛选<input id="owner-filter" placeholder="输入负责人"></label><div id="inbox-items">
      ${inbox.length?inbox.map(n=>`<article class="sub" data-owner="${esc(n.owner)}"><h3>${esc(n.owner)}</h3><p>${esc(n.message)}</p>
      <small>${new Date(n.created*1000).toLocaleString()}</small>${n.read_at?' · 已读':`<button class="quiet" data-read="${n.id}">标记已读</button>`}</article>`).join(''):empty('当前没有催办通知。')}</div>`)}
    ${card('供应链协同',`<p class="muted">读取 gongyinglian 现有排程与救单计算。</p>${button('supply','查看排程')}
<div id="supply-result"></div>`)}
  </div>`);
  bind('#open-order','change',node=>{location.hash=trackingUrl(node.value).slice(1);});
  bind('#refresh-order','click',render);
  if(order) bindOrderEvidence(order);
  bind('[data-jump-evidence]','click',(_node,event)=>{
    event.preventDefault();
    const evidence=el('order-evidence');
    evidence?.closest('details')?.setAttribute('open','');
    evidence?.querySelector('input')?.focus();
  });
  bind('#project [name=clock]','change',node=>{el('workflow-zone').hidden=node.value!=='business';});
  bind('#project','submit',async form=>{
    const {title,factor,cooldown_hours,clock,timezone,...owners}=values(form);
    await api(path('workflow'),{title,factor:Number(factor),cooldown_hours:Number(cooldown_hours),clock,timezone,
      owners:Object.fromEntries(Object.entries(owners).filter(([,v])=>v.trim()))});
    if(order) location.hash='tracking'; else await render();
  });
  bind('[data-wait]','click',node=>{
    const form=el('node-wait');
    form.dataset.node=node.dataset.wait;
    form.hidden=false;
    form.elements.reason.focus();
  });
  bind('#cancel-wait','click',()=>{el('node-wait').hidden=true;el('node-wait').reset();});
  bind('#node-wait','submit',async form=>{
    await api(path('workflow/nodes/'+form.dataset.node+'/wait'),{waiting:true,reason:values(form).reason},'PUT');
    notice('已暂停节点计时');await render();
  });
  bind('[data-resume]','click',async node=>{
    await api(path('workflow/nodes/'+node.dataset.resume+'/wait'),{waiting:false},'PUT');
    notice('已恢复节点计时');await render();
  });
  bind('[data-complete]','click',async node=>{
    await api(path('workflow/nodes/'+node.dataset.complete+'/complete'),{});
    notice('节点已完成');await render();
  });
  bind('[data-read]','click',async node=>{await api(path('notifications/'+node.dataset.read+'/read'),{},'PUT');await render();});
  bind('#owner-filter','input',node=>view.querySelectorAll('[data-owner]').forEach(card=>{card.hidden=!card.dataset.owner.includes(node.value.trim());}));
  bind('#supply','click',async()=>{const result=await api('/api/supply/plan');const out=el('supply-result');
    out.innerHTML = `<p class="sub muted">${esc(result.engine)} · ${esc(result.dataSource)} · 缺口 ${esc(result.metrics.gap)}</p>
      ${table(['备选方案','受影响量','额外成本','结果'],result.scenarios.map(s=>`<tr><td>${esc(s.name)}</td>
        <td>${esc(s.qty)}</td><td>${esc(s.cost)}</td><td>${esc(s.status)} ${s.status==='可行'?
          `<button data-supply-decision="${esc(s.id)}" class="quiet">确认方案</button>`:''}</td></tr>`),'暂无方案')}`;
    bind('[data-supply-decision]','click',async node=>{
      const s=result.scenarios.find(s=>s.id===node.dataset.supplyDecision);
      const answer=await confirmation({title:'确认救单方案',description:'创建供应链行动单。',detail:s.name+' / '+s.qty+' / 额外成本 '+s.cost});
      if(answer==='approve'){
        const decision=await api('/api/supply/decisions',{snapshotId:result.snapshotId,scenarioId:s.id,approved:true});
        notice('已生成供应链行动单 '+decision.id);
      }
    });
  });
}
async function render() {
  clearTimeout(pollTimer);
  const token=++state.token;
  pageReads?.abort();
  pageReads=new AbortController();
  if(el('approval').open) el('approval').close('decline');
  view.inert=true;
  view.setAttribute('aria-busy','true');
  const route=location.hash.slice(1).split('?')[0];
  const page=Object.hasOwn(pages,route)?route:'market';
  document.querySelectorAll('nav a,.company-link').forEach(a=>a.hash==='#'+page?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
  try {
    state.catalog ||= await api('/api/companies');
    if (!company()) state.company=state.catalog.companies[0].id;
    await {market,action,crm,tracking,company:info}[page](token);
  } catch(error) {
    if(token===state.token && error.name!=='AbortError'){
      const failure=card('页面暂时无法加载',empty(error.message)+button('retry','重试'));
      if(state.catalog) shell(page,failure); else view.innerHTML=failure;
      bind('#retry','click',render);
    }
  } finally {
    if(token===state.token){view.inert=false;view.removeAttribute('aria-busy');}
  }
}
window.addEventListener('hashchange',render);
render();
