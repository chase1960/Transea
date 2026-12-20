import {esc,el,icon,pill,card,jump} from '../ui.js';
import {flag} from '../pricing.js?v=1.1';
import {controls,load,time} from './common.js';
import {previewProject,previewRisk} from './preview.js';
import {loadProject} from './project.js';
import {loadRiskCenter} from './risk-center.js';

let sheet;
async function styles() {
  if(!sheet) {
    const response=await fetch(new URL('./style.css',import.meta.url));
    if(!response.ok) throw Error('暂时无法加载合规面板样式');
    const css=new CSSStyleSheet();
    await css.replace(await response.text());
    sheet=css;
  }
  return sheet;
}
function reviewSections(company,market) {
  const scope=`<span class="review-scope">${flag(market.code)}${esc(market.name)} · ${esc(company.product)}</span>`;
  return card('政策合规风险检测',`<div id="project-board" class="board-host" role="region" aria-label="合规总览及行动路线图"></div>`,
    'full review-card','compliance','bot',`<div class="row">${scope}<span id="records-control"></span>
      <button id="check-risk" type="button">${icon('shield')}发起合规评估</button></div>`)+
    card('市场情绪监控',`<div id="sentiment"></div><div id="risk-board" class="board-host" role="region" aria-label="风险监控中心"></div>`,
      'full review-card','signals','bot',scope);
}
function mountReview({company,market,api,notice,confirmation,table,signal}) {
  const basePath='/api/'+company.id;
  const marketCode=market.code;
  const riskPath=basePath+'/compliance';
  const signalPath=basePath+'/signals';
  const projectHost=el('project-board'), riskHost=el('risk-board'), sentiment=el('sentiment');
  const picker=el('records-control');
  const assess=el('check-risk');
  const active=()=>!signal.aborted && projectHost.isConnected;
  const authorize=async(title,description)=>active() && (await confirmation({
    title,description,detail:`${company.product} · ${market.name} · ${company.sku}`
  }))==='approve' && active();

  async function renderSentiment() {
    const data=await api(signalPath+'?market='+marketCode);
    if(!active()) return;
    const tones={positive:'正向',neutral:'中性',negative:'负向'};
    const metrics=Object.entries(tones).map(([k,label])=>
      `<div class="${k}"><i></i>${label}<strong>${data.counts[k]}</strong></div>`).join('');
    sentiment.innerHTML=`<div class="row between"><h3>${icon('pulse')} 已登记市场信号</h3><small>${data.items.length} 条记录</small></div>
      <div class="metrics">${metrics}</div>
      <form id="signal" class="form"><div class="row">
        <label>信号摘要<input name="headline" maxlength="150" required placeholder="记录客户或渠道反馈"></label>
        <label>来源<input name="source" maxlength="150" required placeholder="平台或渠道"></label>
        <label>情绪<select name="tone">${Object.entries(tones).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></label>
        <button type="submit" class="secondary">${icon('plus')}登记信号</button></div></form>
      ${data.items.length?table(['信号','来源','情绪'],data.items.map(item=>`<tr><td>${esc(item.headline)}</td><td>${esc(item.source)}</td><td>${pill(tones[item.tone],item.tone)}</td></tr>`)):''}
      ${data.policy_replay.length?`<details><summary>合规模拟信号 · ${data.policy_replay.length}</summary>${data.policy_replay.map(r=>`<p>${esc(r.title)} · ${esc(r.source)}</p>`).join('')}</details>`:''}`;
    const form=sentiment.querySelector('form');
    form.onsubmit=async event=>{
      event.preventDefault();
      const button=form.querySelector('button');
      button.disabled=true;
      try {
        await api(signalPath,{...Object.fromEntries(new FormData(form)),market:marketCode});
        if(!active()) return;
        form.reset();
        notice('已登记市场信号');
        await renderSentiment();
      } catch(error){notice(error.message);}
      finally{button.disabled=false;}
    };
  }

  let current;
  signal.addEventListener('abort',()=>current?.abort(),{once:true});
  async function reloadBoard(id) {
    if(!active()) return;
    current?.abort();
    const run=new AbortController();
    current=run;
    const valid=()=>active()&&!run.signal.aborted;
    try {
      const [css,precheck,history]=await Promise.all([
        styles(),api(riskPath+'?market='+marketCode),api(riskPath+'/history')
      ]);
      if(!valid()) return;
      const records=history.filter(row=>row.market===marketCode);
      const saved=id?records.find(row=>row.report.id===id):records[0];
      if(id && !saved) throw Error('该市场近期记录中未找到这次评估。');
      const preview=!saved;
      const endpoint=saved && riskPath+'/'+saved.id;
      const base='/review';
      async function request(path,method='GET',body) {
        if(preview) throw Error('请先发起合规评估');
        if(path===base+'/extract'||path===base+'/answers'||path===base+'/verify-checks') {
          const explanation=path.endsWith('/extract')?'将提交粘贴的产品资料供已配置的模型提取。':'将调用已配置的模型，核验和更新评估。';
          if(!await authorize('确认联网处理',explanation)) throw new DOMException('已取消','AbortError');
          body={approved:true,...(path.endsWith('/answers')?{answers:body}:path.endsWith('/extract')?{documents:body}:{})};
        }
        if(path===base+'/reassess') body={approved:true};
        if(!valid()) throw new DOMException('页面已切换','AbortError');
        return api(endpoint+path,body,method);
      }
      let project,reports;
      if(preview) {
        project=previewProject(company,marketCode,precheck.risks);
        project.completed_tasks=load('tasks-'+project.id,[]);
        reports=previewRisk(project,market.name);
      } else {
        [project,reports]=await Promise.all([request(base),request('/monitoring').catch(error=>({error:error.message}))]);
      }
      if(!valid()) return;
      picker.innerHTML=records.length?`<select aria-label="切换合规评估">${records.map(r=>
        `<option value="${esc(r.report.id)}" ${r.id===saved.id?'selected':''}>${esc(time(r.report.created))} · ${esc(r.report.product.project_name||r.report.product.product_name)}</option>`).join('')}</select>`:'';
      if(picker.firstChild) picker.firstChild.onchange=e=>reloadBoard(e.target.value);
      assess.textContent=preview?'发起合规评估':'新建评估';
      assess.insertAdjacentHTML('afterbegin',icon('shield'));
      function board(host,html) {
        const container=document.createElement('div');
        const area=container.attachShadow({mode:'open'});
        area.adoptedStyleSheets=[css];
        area.innerHTML=html;
        host.replaceChildren(container);
        return area;
      }
      const root=board(projectHost,'<div id="overview"></div><div id="roadmap"></div>');
      const watch=board(riskHost,'<div id="monitor"></div>');
      const ctx={root,watch,project,reports,preview,base,request,signal:run.signal,authorize,reloadBoard,...controls(root,watch,notice)};
      ctx.actions['open-record']=async id=>{ctx.closeDrawer();await reloadBoard(id);jump('compliance');};
      run.signal.addEventListener('abort',ctx.closeDrawer,{once:true});
      loadProject(ctx);
      try {await loadRiskCenter(ctx);}
      catch(error){watch.getElementById('monitor').textContent='监控数据暂不可用 · '+error.message;}
      if(!preview && valid()) {
        const signature=s=>JSON.stringify([s.current_version,s.report_id,s.stale,s.decisions,s.error]);
        let checking=false;
        const timer=setInterval(async()=>{
          if(checking || !valid() || document.hidden || ctx.dialog.open || !ctx.actions.syncReport) return;
          checking=true;
          try {
            const next=await request('/monitoring');
            if(valid()&&!ctx.dialog.open&&signature(next)!==signature(ctx.reports)) await ctx.actions.syncReport();
          } catch { /* Preserve the last complete report on transient errors. */ }
          finally {checking=false;}
        },60000);
        run.signal.addEventListener('abort',()=>clearInterval(timer),{once:true});
      }
    } catch(error) {
      if(!valid()) return;
      projectHost.innerHTML=`<div class="row"><p class="muted">${esc(error.message)}</p><button class="secondary">重新加载</button></div>`;
      riskHost.replaceChildren();
      projectHost.querySelector('button').onclick=()=>reloadBoard();
    }
  }
  assess.onclick=async()=>{
    if(!await authorize('发起合规评估','使用当前产品资料生成新评估。配置联网模型后，会调用模型核验相关资料。')) return;
    assess.disabled=true;
    try {
      const result=await api(riskPath,{market:marketCode,approved:true});
      if(active()){notice('已保存合规评估');await reloadBoard(result.id);}
    } catch(error) {notice(error.message);}
    finally {assess.disabled=false;}
  };
  return Promise.all([reloadBoard(),renderSentiment().catch(err=>{sentiment.textContent=err.message;})]);
}
export {reviewSections,mountReview};
