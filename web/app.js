const $ = s => document.querySelector(s);
const esc = value => String(value ?? '未明确回答').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let workspace, canvas, currentConcept = null, editorStates = {}, conceptSwitch = Promise.resolve(), evaluateSequence = 0, currentEvaluation;
function toast(message) { $('#toast').textContent = message; $('#toast').classList.add('show'); setTimeout(() => $('#toast').classList.remove('show'), 4500); }
async function api(url, options = {}) { const r = await fetch(url, options); if (!r.ok) { const data = await r.json().catch(() => ({})); throw Error(typeof data.detail === 'string' ? data.detail : `请求失败 (${r.status})`); } return r.json(); }
function download(content, name, type='application/json') { const url=URL.createObjectURL(new Blob([content],{type})); const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000); }
function scenario() { const form = new FormData($('#scenarioForm')); return Object.fromEntries([...form].map(([k,v])=>[k,['market','plug'].includes(k)?v:Number(v)])); }
function renderMarkets() {
  $('#marketCards').innerHTML=workspace.fixture.markets.map(m=>{
    const rows=workspace.trade.records.filter(r=>r.market===m.id), prev=rows.find(r=>r.year===2023), last=rows.find(r=>r.year===2024);
    const valid=last?.status==='observed'; const growth=valid&&prev?.status==='observed'&&prev.import_usd>0?(last.import_usd/prev.import_usd-1)*100:null;
    return `<article class="market-card ${m.id===scenario().market?'active':''}" data-market="${esc(m.id)}"><div class="panel-heading"><h3>${esc(m.name)}</h3><span class="pill">候选市场</span></div><small>2024 · HS 851660 进口额 / USD</small><div class="amount">${valid?`$${(last.import_usd/1e9).toFixed(2)}B`:'数据缺失'}</div><small>${growth===null?'2023–2024 增长暂不可算':`同比 ${growth>=0?'+':''}${growth.toFixed(1)}%`}</small><div class="market-meta"><span>${m.voltage} V / ${m.frequency_hz} Hz · ${esc(m.currency)}</span>${last?`<a href="${esc(last.source_url)}" target="_blank" rel="noreferrer">来源与查询 ↗</a>`:'<span>尚未抓取</span>'}</div></article>`;
  }).join('');
  $('#tradeNote').textContent=`${workspace.trade.scope_warning} 统计口径：年度、进口、伙伴国世界、总运输方式与海关程序；保留 2023/2024 年作口径演示，不代表最新年份。`;
}
function renderSimulation() {
 const sim=workspace.simulation, meta=sim.metadata, completed=meta.status==='complete', n=sim.interview.length+sim.concept_test.length;
 $('#simMetric').textContent=completed?`${n} 份`:'未完成'; $('#simSub').textContent=completed?`${meta.model} · 美国演示画像`:'接口尚未完成真实模拟';
 const failure=sim.errors?.map(e=>e.error).join('；')||workspace.model_diagnostic?.message||'尚无完整运行记录。';
 $('#simStatus').textContent=completed?`已完成 · ${meta.model} · TinyTroupe ${meta.tinytroupe_commit.slice(0,8)} · 原始输入：美国、5 L、USD 69.99。主观偏好与购买意愿分别记录；三个人物不能代表市场比例。`:`真实模拟未完成。${failure} ${workspace.model_diagnostic?.message||''} 配置可用接口后可重跑，详情见任务日志。`;
 function rows(list, concept) { if(!list.length)return '<div class="empty"><strong>等待真实模型运行</strong><span>运行后显示英文原话与中文结构化提取。<br>不会用写死的投票或回答代替模拟结果。</span></div>'; return list.map(r=>`<div class="response"><div class="response-name"><b>${esc(r.name)}</b><span>${esc(r.segment)}</span></div>${concept?`<p>文案选择：<b>${esc(r.extracted.choice)}</b> · 购买意愿：${esc(r.extracted.purchase_intent)}</p>`:''}${Object.entries(r.extracted).filter(([k])=>!['choice','purchase_intent'].includes(k)).map(([k,v])=>`<p><b>${esc(({routine:'当前习惯',pain_points:'困扰',objections:'反对理由',missing_information:'待补信息',consideration:'考虑条件',justification:'选择理由'})[k]||k)}</b> · ${esc(typeof v==='object'&&v!==null?JSON.stringify(v):v)}</p>`).join('')}<details><summary>查看原始公开发言</summary><pre>${esc(r.public_speech.join('\n\n'))}</pre></details></div>`).join(''); }
 $('#interviews').innerHTML=rows(sim.interview,false); $('#conceptResponses').innerHTML=rows(sim.concept_test,true);
}
function renderDocument() { const doc=workspace.document; $('#documentStatus').textContent=doc?`Docling · ${doc.status} · ${doc.source_file} · SHA256 ${doc.sha256.slice(0,16)}… · 识别内容仍为资料声明，须人工确认。`:'尚未解析产品资料。仅支持 2 MB 以内 UTF-8 Markdown。'; $('#fieldList').innerHTML=doc?.proposed_fields?.length?doc.proposed_fields.map(f=>`<div class="change-row"><span>${esc(f.field)}</span><p>${esc(f.value)} <small class="muted">· ${esc(f.status)} / 解析稿第 ${f.normalized_markdown_line} 行</small></p></div>`).join(''):'<p class="muted">没有匹配模板的字段。当前只识别产品档案模板的表格行，未执行任意语义抽取。</p>'; }
async function evaluate() {
 if(!$('#scenarioForm').checkValidity())return;
 const seq=++evaluateSequence;
 try { const v=await api('/api/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(scenario())});if(seq!==evaluateSequence)return; currentEvaluation=v;
 const e=v.economics;$('#margin').textContent=`$${e.contribution_usd.toFixed(2)}`;$('#breakEven').textContent=e.break_even_units===null?'毛利非正':`${e.break_even_units} 台`;$('#lead').textContent=`${e.lead_days} 天`;$('#profit').textContent=e.batch_profit_usd.toLocaleString();$('#cash').textContent=e.upfront_cash_usd.toLocaleString();$('#currencyTag').textContent=`${v.market.currency} → USD`;
 const costFields={factory_usd:'产品',packaging_usd:'包装',freight_usd:'物流',channel_usd:'渠道费用',returns_usd:'退货预留',tax_reserve_usd:'税费预留'};
 $('#costs').innerHTML=Object.entries(costFields).map(([key,label])=>`<div class="cost-row"><span>${label}</span><div class="cost-track"><div class="cost-fill" style="width:${Math.min(100,e[key]/Math.max(e.gross_revenue_usd,1)*100)}%"></div></div><b>$${e[key].toFixed(2)}</b></div>`).join('');
 $('#sensitivity').innerHTML=v.sensitivity.map(s=>`<div>${esc(s.label)}情景<b>$${s.contribution_usd.toFixed(2)}</b><small>售价 ×${s.price_factor} / 物流 ×${s.freight_factor}</small></div>`).join('');
 $('#changes').innerHTML=v.changes.length?v.changes.map(c=>`<div class="change-item"><b>${esc(c.item)}</b> · 假设增加 ${c.days} 天<p>${esc(c.action)}</p></div>`).join(''):'<p class="muted">当前与演示基准相同。供应商、报价和文件仍待确认。</p>';
 const labels={blocked:'阻塞',missing:'缺少证据',review:'待复核'};
 $('#risks').innerHTML=v.risks.map(r=>`<article class="risk"><div class="panel-heading"><h3>${esc(r.title)}</h3><span class="pill amber">${esc(labels[r.status])}</span></div><p>${esc(r.evidence)}</p><details><summary>查看来源与整改动作 · ${esc(r.owner)}</summary><div>${esc(r.action)}<br>依据：${r.url?`<a href="${esc(r.url)}" target="_blank" rel="noreferrer">${esc(r.source)} ↗</a>`:esc(r.source)}</div></details></article>`).join('');
 $('#decisionText').textContent=v.readiness;renderMarkets();
 } catch(e){toast(e.message);}
}
function saveEditor() {
 if (currentConcept !== null && canvas?.getObjects().length) {
   editorStates[currentConcept] = canvas.toJSON();
 }
}
function drawConcept(id) {
 const pending = conceptSwitch.then(() => loadConcept(id));
 conceptSwitch = pending.catch(error => toast(`包装加载失败：${error.message}`));
 return pending;
}
async function loadConcept(id) {
 if(!canvas)return; saveEditor();currentConcept=id;
 document.querySelectorAll('[data-concept]').forEach(b=>b.classList.toggle('active',b.dataset.concept===id));
 const c=workspace.fixture.concepts.find(c=>c.id===id);$('#hypothesis').textContent=c.hypothesis;
 if (editorStates[id]?.objects.length) {
   await canvas.loadFromJSON(editorStates[id]);
   canvas.renderAll();
   return;
 }
 canvas.clear();
 const f=fabric, add=o=>{o.set({originX:'left',originY:'top'});canvas.add(o);};
 add(new f.Rect({left:52,top:20,width:416,height:338,fill:id==='A'?'#dce5cf':'#e0e5df',rx:3,ry:3,selectable:false}));
 add(new f.Textbox('HEARTH',{left:76,top:42,width:200,fontSize:20,fontFamily:'Arial',fontWeight:'bold',charSpacing:160,fill:'#294635'}));
 add(new f.Textbox('AIR FRYER / 5 L',{left:77,top:77,width:250,fontSize:9,fontFamily:'Arial',charSpacing:140,fill:'#688065'}));
 add(new f.Textbox(c.headline,{left:76,top:108,width:242,fontSize:29,lineHeight:1.05,fontFamily:'Georgia',fill:'#294635'}));
 add(new f.Textbox(c.body,{left:76,top:207,width:205,fontSize:12,lineHeight:1.4,fontFamily:'Arial',fill:'#63715a'}));
 add(new f.Rect({left:330,top:146,width:105,height:138,rx:28,ry:28,fill:'#3e4d42'}));
 add(new f.Rect({left:342,top:161,width:80,height:35,rx:12,ry:12,fill:'#1e2a22'}));
 add(new f.Text('1500 W',{left:356,top:171,fontSize:10,fontFamily:'Arial',fill:'#c5dab7'}));
 add(new f.Rect({left:342,top:211,width:80,height:52,rx:10,ry:10,fill:'#53644f'}));
 add(new f.Rect({left:369,top:226,width:25,height:48,rx:6,ry:6,fill:'#252f27'}));
 add(new f.Textbox('CONCEPT ONLY · PRODUCT DETAILS UNVERIFIED',{left:76,top:323,width:370,fontSize:7,fontFamily:'Arial',charSpacing:80,fill:'#7c8c72'}));
 canvas.renderAll();
}
function resizeCanvas() {if(!canvas)return;const width=Math.min(520,$('.canvas-wrap').clientWidth);canvas.setDimensions({width:`${width}px`,height:`${width*380/520}px`},{cssOnly:true});canvas.requestRenderAll();}
async function startJob(kind) {
 try {await api(`/api/jobs/${kind}`,{method:'POST'});toast(kind==='simulate'?'已启动两个原始 5 L 美国示例，使用当前本机 API 配置。':'开始刷新官方贸易数据。');await pollJob();}catch(e){toast(e.message);}
}
async function pollJob() {
 try {const j=await api('/api/job');$('#jobLog').textContent=j.log||'暂无运行中的任务。';const busy=j.status==='running';$('#runSim').disabled=busy;$('#refreshTrade').disabled=busy;if(busy){setTimeout(pollJob,2500);}else if(j.status!=='idle'){workspace=await api('/api/workspace');renderSimulation();renderMarkets();toast(j.status==='failed'?'任务失败，请查看日志。':'任务完成。');}}catch(e){toast(e.message);}
}
async function exportReport() {try {const response=await fetch('/api/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(scenario())});if(!response.ok)throw Error('请先检查情景参数');download(await response.text(),'air-fryer-export-decision.md','text/markdown');}catch(e){toast(e.message);}}
async function init() {
 try {workspace=await api('/api/workspace');renderMarkets();renderSimulation();renderDocument();await evaluate();
 if(window.fabric){canvas=new fabric.Canvas('packaging',{preserveObjectStacking:true,backgroundColor:'#eceee8'});await drawConcept('A');resizeCanvas();window.addEventListener('resize',resizeCanvas);}else toast('Fabric.js 未加载，请执行仓库准备脚本。');
 document.querySelectorAll('[data-concept]').forEach(b=>b.addEventListener('click',()=>drawConcept(b.dataset.concept)));
 $('#scenarioForm').addEventListener('input',evaluate);$('#scenarioForm').addEventListener('change',event=>{if(event.target.name==='market'){const m=workspace.fixture.markets.find(m=>m.id===event.target.value);$('#scenarioForm').elements.price.value=m.price;$('#scenarioForm').elements.freight_usd.value=m.base_freight_usd;evaluate();}});$('#scenarioForm').addEventListener('submit',e=>e.preventDefault());
 $('#downloadSvg').onclick=()=>canvas&&download(canvas.toSVG(),'air-fryer-concept-'+currentConcept+'.svg','image/svg+xml');
 $('#downloadCanvas').onclick=()=>{saveEditor();download(JSON.stringify({concept:currentConcept,canvas:editorStates[currentConcept],provenance:'Editable concept only; not validated product artwork or a new simulation input'},null,2),'packaging-concept-'+currentConcept+'.json');};
 $('#runSim').onclick=()=>startJob('simulate');$('#refreshTrade').onclick=()=>startJob('trade');$('#export').onclick=exportReport;$('#exportBottom').onclick=exportReport;
 $('#documentInput').onchange=async e=>{const file=e.target.files[0];if(!file)return;if(file.size>2000000||!file.name.toLowerCase().endsWith('.md'))return toast('请选择 2 MB 以内 Markdown 文件');try{toast('Docling 正在解析资料…');workspace.document=await api('/api/documents',{method:'POST',headers:{'Content-Type':'text/markdown; charset=utf-8'},body:await file.arrayBuffer()});renderDocument();toast('资料已解析归档，产品字段仍需人工确认。');}catch(err){toast(err.message);}};
 await pollJob();
 }catch(e){toast(e.message);}
}
init();
