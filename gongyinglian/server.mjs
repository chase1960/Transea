import http from 'node:http';
import { readFileSync, writeFileSync, mkdirSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID, createHash } from 'node:crypto';
import { readNativeData, runNative } from './native.mjs';
import { extractImage, validDate, visionStatus } from './vision.mjs';

const root = fileURLToPath(new URL('.', import.meta.url));
const stateDir = process.env.RESCUE_STATE_DIR || join(root, 'data');
mkdirSync(stateDir, { recursive: true });
const statePath = join(stateDir, 'state.json');
const initial = { revision: 1, incident: { po: 'PO-001', qty: 90, stock: 30, oldDate: '2026-12-19', newDate: '2026-12-26', type: 'delay', evidence: 'PO-001 的90块桌面木板，原定12月19日到，预计12月26日才能到。' }, decisions: [] };
let state = initial;
try { state = JSON.parse(readFileSync(statePath, 'utf8')); } catch (error) { if (error.code !== 'ENOENT') throw error; }
const orders = [
  { id: 'O-001', qty: 40, due: '2026-12-27', value: 50000, priority: 3, rate: 1000 },
  { id: 'O-002', qty: 40, due: '2026-12-28', value: 50000, priority: 2, rate: 375 },
  { id: 'O-003', qty: 40, due: '2026-12-29', value: 50000, priority: 2, rate: 750 },
];
const operations = [
  { id: 'OP-02', name: '桌腿加工', duration: 2, deps: [] },
  { id: 'OP-01', name: '桌面加工', duration: 2, deps: [], material: true },
  { id: 'OP-03', name: '组装', duration: 1, deps: ['OP-01','OP-02'] },
  { id: 'OP-04', name: '包装交接', duration: 1, deps: ['OP-03'] },
];
const asOf = '2026-12-18';
const day = 86400000;
const add = (date, n) => new Date(Date.parse(date) + n * day).toISOString().slice(0,10);
const delta = (a,b) => Math.round((Date.parse(a)-Date.parse(b))/day);
const sum = (rows, key) => rows.reduce((n,r)=>n+(r[key] || 0),0);
const snapshots = new Map();
const nativeCache = new Map();
const extractions = new Map();
const engineMode = process.env.RESCUE_ENGINE === 'local' ? 'local' : 'native';
function save(next=state) { const temp=statePath+'.tmp';writeFileSync(temp, JSON.stringify(next,null,2));renameSync(temp,statePath); }
function schedule(ready) {
  const dates = {};
  for (const op of operations) {
    const prerequisites = [asOf, ...op.deps.map(id=>dates[id].finish), ...(op.material ? [ready] : [])];
    const start = prerequisites.some(d=>!d) ? null : prerequisites.sort().at(-1);
    dates[op.id] = { ...op, start, finish: start ? add(start,op.duration) : null };
  }
  return dates;
}
// Uses the upstream demand ordering, dated supply and material consumption model.
// The P0 policy explicitly demands full-batch readiness and fixed operation windows.
function plan(supplies, priorityPolicy) {
  const pool = supplies.map(s=>({...s, remaining:s.qty})).sort((a,b)=>a.date.localeCompare(b.date));
  const ranked = [...orders].sort((a,b)=>priorityPolicy==='priority' ? b.priority-a.priority || a.due.localeCompare(b.due) : a.due.localeCompare(b.due) || b.priority-a.priority);
  return ranked.map(order=>{
    let remaining=order.qty;
    const allocations=[];
    for (const supply of pool) {
      const qty=Math.min(remaining,supply.remaining);
      if (qty) allocations.push({id:supply.id,qty,date:supply.date});
      remaining-=qty; supply.remaining-=qty;
    }
    const ready=remaining ? null : allocations.map(a=>a.date).sort().at(-1);
    const dates=schedule(ready);
    const delivery=dates['OP-04'].finish;
    const late=delivery ? Math.max(0,delta(delivery,order.due)) : null;
    const stock=allocations.find(a=>a.id==='ST-001')?.qty || 0;
    return {...order,stock,gap:order.qty-stock,remaining,ready,delivery,late,penalty:late===null?null:Math.min(order.value,late*order.rate),allocations,operations:dates};
  });
}
function rankedOrders(priorityPolicy, orderRows=orders) {
  return [...orderRows].sort((a,b)=>priorityPolicy==='priority' ? b.priority-a.priority || a.due.localeCompare(b.due) : a.due.localeCompare(b.due) || b.priority-a.priority);
}
const signature=master=>createHash('sha256').update(JSON.stringify(master)).digest('hex');
async function nativeEvaluate(scenarios, priorityPolicy, orderRows, operationRows) {
  const payload={asOf,orders:rankedOrders(priorityPolicy,orderRows),operations:operationRows,scenarios};
  const key=JSON.stringify(payload);
  if(!nativeCache.has(key)) {
    const calculation=runNative(payload).catch(error=>{nativeCache.delete(key);throw error;});
    nativeCache.set(key,calculation);
    if(nativeCache.size>20) nativeCache.delete(nativeCache.keys().next().value);
  }
  return nativeCache.get(key);
}
function nativeOrders(supplies, priorityPolicy, nativeRows, orderRows, operationRows) {
  const pool=supplies.map(s=>({...s,remaining:s.qty})).sort((a,b)=>a.date.localeCompare(b.date));
  const byId=new Map(nativeRows.map(row=>[row.id,row]));
  // Reserve only material actually pegged by the C++ solver first.
  for(const row of nativeRows) {
    for(const allocation of row.allocations) {
      const source=pool.find(s=>s.id===allocation.id);
      if(!source||source.remaining+1e-6<allocation.qty)throw new Error('原生物料追踪数量超过确认供给');
      source.remaining-=allocation.qty;
    }
  }
  return rankedOrders(priorityPolicy,orderRows).map(order=>{
    const native=byId.get(order.id);
    if(!native)throw new Error(`原生求解结果缺少 ${order.id}`);
    const allocations=native.allocations.map(a=>({...a}));
    let remaining=order.qty-sum(allocations,'qty');
    if(native.delivered>=order.qty && Math.abs(remaining)>1e-6)throw new Error(`原生物料追踪与交付数量不一致 ${order.id}`);
    // For an unplanned whole batch, display available residual supply as a
    // prospective allocation. It does not create an operation or delivery.
    if(native.delivered<order.qty) {
      for(const source of pool) {
        const qty=Math.min(remaining,source.remaining);
        if(qty>0)allocations.push({id:source.id,qty,date:source.date,provisional:true});
        remaining-=qty;source.remaining-=qty;
      }
    }
    const ready=remaining>0?null:allocations.map(a=>a.date).sort().at(-1)||null;
    const dates=Object.fromEntries(operationRows.map(op=>[op.id,{...op,...native.operations[op.id]}]));
    const delivery=native.delivery;
    const late=delivery?Math.max(0,delta(delivery,order.due)):null;
    const stock=sum(allocations.filter(a=>a.id==='ST-001'),'qty');
    return {...order,stock,gap:order.qty-stock,remaining,ready,delivery,late,penalty:late===null||order.rate==null?null:Math.min(order.value,late*order.rate),allocations,operations:dates,nativeDelivered:native.delivered,nativeConstraints:native.constraints};
  });
}
async function evaluate(options={}, sourceState=state) {
  const budget=Number(options.budget ?? 2000);
  if (!Number.isFinite(budget)||budget<0) throw new Error('预算必须是非负数字');
  const objective=options.objective==='cost'?'cost':'delivery';
  const priorityPolicy=options.priorityPolicy==='priority'?'priority':'due';
  const event={...sourceState.incident};
  const revision=sourceState.revision;
  const master=engineMode==='native'?await readNativeData():null;
  const orderRows=master?master.orders.map(row=>{const contract=orders.find(o=>o.id===row.id);return {...row,value:contract?contract.value/contract.qty*row.qty:null,rate:contract?.rate??null};}):orders;
  const operationRows=master?master.operations.map(row=>({...row,name:operations.find(op=>op.id===row.id)?.name||row.id})):operations;
  const purchaseQty=master?.purchase.qty??90;
  const originalPrice=master?.quotes.S0.price??100;
  if(master&&revision===1){event.stock=master.stock;event.oldDate=master.purchase.date;event.qty=purchaseQty;}
  if(event.qty>purchaseQty)throw new Error('受影响数量超过 frePPLe 原采购单数量');
  const stock={id:'ST-001',qty:event.stock,date:asOf};
  const pending=event.type==='cancel'?0:event.qty;
  const unaffected=purchaseQty-event.qty;
  const oldSupply=[stock,{id:'PO-001',qty:unaffected,date:event.oldDate}];
  const baselineSupply=[...oldSupply,{id:'PO-001-delay',qty:pending,date:event.newDate}];
  const originalSupply=[stock,{id:'PO-001',qty:purchaseQty,date:event.oldDate}];
  const gap=Math.max(0,sum(orderRows,'qty')-event.stock);
  const specs=[{id:'B',name:'全量替代',cap:90,price:120,moq:10,freight:200,date:'2026-12-21',...master?.quotes.B},{id:'A',name:'部分补货',cap:50,price:115,moq:10,freight:100,date:'2026-12-20',...master?.quotes.A},{id:'WAIT',name:'等待原采购',cap:0,price:originalPrice,moq:0,freight:0,date:event.newDate}];
  const inputs=specs.map(spec=>{
    const qty=Math.min(gap,spec.cap,event.qty);
    return {...spec,qty,supplies:[...oldSupply,{id:'PO-001-delay',qty:Math.max(0,pending-qty),date:event.newDate},{id:`QUOTE-${spec.id}`,qty,date:spec.date}]};
  });
  const nativeResult=engineMode==='native'?await nativeEvaluate([{id:'ORIGINAL',supplies:originalSupply},...inputs.map(({id,supplies})=>({id,supplies}))],priorityPolicy,orderRows,operationRows):null;
  const calculate=(id,supplies)=>nativeResult?nativeOrders(supplies,priorityPolicy,nativeResult.plans[id],orderRows,operationRows):plan(supplies,priorityPolicy);
  const baseline=calculate('WAIT',baselineSupply);
  const original=calculate('ORIGINAL',originalSupply);
  const scenarios=inputs.map(({supplies,...spec})=>{
    const qty=spec.qty;
    const purchase=qty*spec.price, avoided=event.type==='cancel'?0:qty*originalPrice;
    const cost=purchase-avoided+(qty?spec.freight:0);
    const result=spec.id==='WAIT'?baseline:calculate(spec.id,supplies);
    const penalty=result.some(r=>r.penalty===null)?null:sum(result,'penalty');
    const saved=baseline.filter(b=>b.late>0 && result.find(r=>r.id===b.id)?.late===0).length;
    const quotePending=spec.id==='B' && options.quoteVerified===false;
    const checks=[{name:'原采购取消',status:qty&&event.type!=='cancel'?'模拟已核实':'无需变更'},{name:'其他订单库存',status:'无需调拨'},{name:'生产窗口',status:'模拟已核实'},{name:'替代供应规格',status:quotePending?'待核实':'模拟已核实'},{name:'预算约束',status:cost>budget?'超预算':'通过'}];
    const status=cost>budget || (qty>0&&qty<spec.moq)?'不可行':quotePending?'待核实':result.some(r=>!r.delivery||r.penalty===null)?'待核实':'可行';
    const latest=result.map(r=>r.delivery).filter(Boolean).sort().at(-1);
    const latestFinish=id=>result.map(r=>r.operations[id].finish).filter(Boolean).sort().at(-1)||null;
    const timeline=[{date:'2026-12-19',name:qty?'采购确认':'跟进原供应商'},{date:qty?spec.date:event.newDate,name:'到货'},{date:latestFinish('OP-01'),name:'加工'},{date:latestFinish('OP-03'),name:'组装'},{date:latest||null,name:'交接'}];
    return {...spec,qty,cost,penalty,total:penalty===null?null:cost+penalty,saved,status,orders:result,checks,timeline,breakdown:{purchase,avoided,freight:qty?spec.freight:0}};
  });
  const wait=scenarios.find(s=>s.id==='WAIT');
  for(const s of scenarios) s.saving=wait.total===null||s.total===null?null:wait.total-s.total;
  const feasible=scenarios.filter(s=>s.status==='可行');
  feasible.sort((a,b)=>objective==='cost' ? a.total-b.total||b.saved-a.saved : b.saved-a.saved||sum(a.orders,'late')-sum(b.orders,'late')||a.total-b.total);
  const result={snapshotId:randomUUID(),revision,incident:event,budget,objective,priorityPolicy,baseline,original,scenarios,recommended:feasible[0]?.id||null,metrics:{gap,risk:baseline.filter(r=>r.late>0).length,loss:wait.penalty,days:delta(event.newDate,event.oldDate),value:sum(baseline,'value')},simulated:true,engine:nativeResult?.engine||'local-p0',dataSource:master?.source||'local-fixture',nativeDataSignature:master?signature(master):null};
  snapshots.set(result.snapshotId,result);
  if (snapshots.size>200) snapshots.delete(snapshots.keys().next().value);
  return result;
}
async function purchaseRecord() {
  const native=engineMode==='native'?await readNativeData():null;
  return {id:native?.purchase.id||'PO-001',qty:native?.purchase.qty??90,date:native?.purchase.date||'2026-12-19',stock:native?.stock??30,material:'SKU-WOOD-01',unit:'块'};
}
async function validateIncident(input) {
  const record=await purchaseRecord();
  const event={po:typeof input.po==='string'?input.po.trim().toUpperCase():'',type:input.type,qty:input.qty,stock:input.stock,oldDate:input.oldDate,newDate:input.newDate,evidence:typeof input.evidence==='string'?input.evidence.slice(0,3000):'',material:record.material,unit:record.unit};
  if(event.po!==record.id) throw new Error(`采购单未匹配 frePPLe 台账，请核对 ${record.id}`);
  for(const k of ['qty','stock']) {if(event[k]===''||event[k]===null||event[k]===undefined)throw new Error('请补齐受影响数量和库存');event[k]=Number(event[k]);if(!Number.isInteger(event[k])||event[k]<0)throw new Error('数量必须为非负整数');}
  if(event.qty===0||event.qty>record.qty||event.stock>120)throw new Error('受影响数量或库存超过当前模拟台账范围');
  if(!['delay','cancel','partial'].includes(event.type))throw new Error('请选择异常类型');
  if(!validDate(event.oldDate))throw new Error('请核对原约定到货日期');
  if(event.oldDate!==record.date&&!input.confirmDateConflict)throw new Error('原约定日期与 frePPLe 台账不一致，请先核对并确认差异');
  if(event.type==='cancel'&&!event.newDate)event.newDate=event.oldDate;
  if(!validDate(event.newDate))throw new Error('请补齐新的预计到货日期');
  if(event.type!=='cancel'&&event.newDate<event.oldDate)throw new Error('延期日期不能早于原日期');
  const extraction=extractions.get(input.extractionId);
  if(extraction)event.extraction={id:input.extractionId,mode:extraction.mode,model:extraction.model,provider:extraction.provider,imageHash:extraction.imageHash,fields:extraction.fields};
  return event;
}
async function matchExtraction(fields,meta) {
  const record=await purchaseRecord();
  const matchedPurchase=fields.po===record.id?record:null;
  const conflicts=[];
  if(fields.po&&!matchedPurchase)conflicts.push(`采购单 ${fields.po} 未匹配 frePPLe 台账`);
  if(matchedPurchase&&fields.qty>record.qty)conflicts.push('识别数量超过采购单数量');
  if(matchedPurchase&&fields.oldDate&&fields.oldDate!==record.date)conflicts.push('消息原约定到货日期与台账不一致');
  const mentionedSku=fields.material?.match(/SKU\s*-\s*[A-Z0-9]+(?:\s*-\s*[A-Z0-9]+)*/i)?.[0]?.replace(/\s/g,'').toUpperCase();
  if(matchedPurchase&&mentionedSku&&mentionedSku!==record.material)conflicts.push(`截图物料 ${mentionedSku} 与采购台账 ${record.material} 不一致，请核实`);
  if(fields.unit&&fields.unit!==record.unit)conflicts.push(`识别单位为 ${fields.unit}，请核对台账单位 ${record.unit}`);
  const extractionId=randomUUID();
  extractions.set(extractionId,{...meta,fields});
  if(extractions.size>100)extractions.delete(extractions.keys().next().value);
  return {...fields,...meta,extractionId,matchedPurchase,conflicts,requiresConfirmation:true};
}
function extractText(input) {
  const text=String(input.text||'').trim();
  if(!text)throw new Error('请粘贴供应商消息或上传图片');
  const po=text.match(/PO-\d+/i)?.[0]?.toUpperCase()||null;
  const qtyMatch=text.match(/(\d+)\s*(块|件|片|套)/);
  const reference=validDate(input.messageDate);
  const dates=[...text.matchAll(/(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日/g)].map(match=>validDate(`${match[1]||reference?.slice(0,4)||''}-${match[2].padStart(2,'0')}-${match[3].padStart(2,'0')}`));
  const type=/取消供货|断供/.test(text)?'cancel':/部分|剩余/.test(text)?'partial':'delay';
  const fields={po,qty:qtyMatch?Number(qtyMatch[1]):null,unit:qtyMatch?.[2]||null,material:text.match(/SKU-[A-Z0-9-]+/i)?.[0]||null,oldDate:dates.length>1?dates.at(-2):null,newDate:dates.at(-1)||null,type,messageDate:reference,evidence:text.slice(0,3000),ambiguities:[]};
  fields.missingFields=['po','qty','newDate'].filter(k=>fields[k]===null&&!(k==='newDate'&&type==='cancel'));
  return fields;
}
const server=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://localhost');
  const send=(data,status=200)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify(data));};
  try {
    if(req.method==='GET'&&url.pathname==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(readFileSync(join(root,'index.html')));}
    if(req.method==='GET'&&url.pathname==='/api/demo')return send(await evaluate());
    if(req.method==='GET'&&url.pathname==='/api/health')return send({ok:true,engine:engineMode,vision:await visionStatus()});
    if(req.method==='GET'&&url.pathname.startsWith('/api/decisions/')){const decision=state.decisions.find(d=>d.id===url.pathname.split('/').at(-1));return send(decision||{error:'行动单不存在'},decision?200:404);}
    if(req.method!=='POST')return send({error:'接口不存在'},404);
    req.setEncoding('utf8');let raw='';for await(const chunk of req){raw+=chunk;if(raw.length>15e6)throw new Error('请求过大');}const input=JSON.parse(raw||'{}');
    if(url.pathname==='/api/incidents/extract'){
      if(input.image){
        const result=await extractImage(input.image,input.messageDate);
        return send(await matchExtraction(result.fields,{mode:'vision',model:result.model,provider:result.provider,imageHash:createHash('sha256').update(result.bytes).digest('hex')}));
      }
      return send(await matchExtraction(extractText(input),{mode:'text-rule',model:null,provider:null,imageHash:null}));
    }
    if(url.pathname==='/api/incidents/confirm'){
      const revision=state.revision;
      if(input.expectedRevision!=null&&Number(input.expectedRevision)!==revision)return send({error:'异常数据已变化，请重新打开录入窗口'},409);
      const incident=await validateIncident(input);
      const candidate={...state,incident,revision:revision+1};
      const result=await evaluate(input,candidate);
      if(state.revision!==revision)return send({error:'异常数据已变化，请重新评估'},409);
      candidate.decisions=state.decisions;
      save(candidate);state=candidate;
      return send(result);
    }
    if(url.pathname==='/api/evaluate')return send(await evaluate(input));
    if(url.pathname==='/api/decisions'){
      const existing = state.decisions.find(item => item.snapshotId === input.snapshotId && item.scenario?.id === input.scenarioId);
      if (existing) return send(existing);
      const snap=snapshots.get(input.snapshotId);if(!snap||snap.revision!==state.revision)return send({error:'数据已变化，请重新评估'},409);
      if(snap.nativeDataSignature&&signature(await readNativeData())!==snap.nativeDataSignature)return send({error:'frePPLe 台账已变化，请重新评估'},409);
      const scenario=snap.scenarios.find(s=>s.id===input.scenarioId);if(!scenario||scenario.status!=='可行')return send({error:'该方案尚不可确认'},422);
      const decision={id:randomUUID(),snapshotId:input.snapshotId,confirmedAt:new Date().toISOString(),revision:snap.revision,scenario,actions:[{role:'采购',action:scenario.qty?`采购${scenario.qty}块替代木板，核对原单调整及到货日期`:'跟进原采购到货'},{role:'生产',action:'确认加工、组装和包装资源窗口'},{role:'外贸',action:'核实交接日期后更新客户沟通计划'}]};
      const previous = state.decisions.find(item => item.snapshotId === input.snapshotId && item.scenario?.id === input.scenarioId);
      if (previous) return send(previous);
      if (state.revision !== snap.revision) return send({error:'数据已变化，请重新评估'},409);
      const next = {...state, decisions:[...state.decisions, decision]};
      save(next);
      state = next;
      return send(decision);
    }
    return send({error:'接口不存在'},404);
  }catch(error){send({error:error.message},error.status||422);}
});
server.listen(Number(process.env.PORT||8765),'127.0.0.1',()=>console.log(`救单工作台 http://127.0.0.1:${server.address().port}`));
