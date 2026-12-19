import { spawn } from 'node:child_process';
import { writeFileSync } from 'node:fs';

const base=process.env.RESCUE_TEST_URL||'http://127.0.0.1:8766';
const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless','--disable-gpu','--no-first-run','--disable-extensions','--disable-background-networking','--no-proxy-server',`--user-data-dir=D:\\Codex工具\\temp\\rescue-vision-browser-check-${Date.now()}`,'--remote-debugging-port=9231','--window-size=1586,992',base],{windowsHide:true,stdio:'ignore'});
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let ws;
try {
  let pages=[];
  for(let i=0;i<60;i++){try{pages=await(await fetch('http://127.0.0.1:9231/json/list')).json();if(pages.some(p=>p.url.startsWith(base)))break;}catch{}await delay(250);}
  const page=pages.find(p=>p.url.startsWith(base));if(!page)throw Error('找不到工作台浏览器页面');
  ws=new WebSocket(page.webSocketDebuggerUrl);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
  let id=0;const pending=new Map();
  ws.onmessage=event=>{const result=JSON.parse(event.data);if(pending.has(result.id)){pending.get(result.id).resolve(result);pending.delete(result.id);}};
  function call(method,params={}){return new Promise((resolve,reject)=>{const key=++id;const timer=setTimeout(()=>{pending.delete(key);reject(Error('CDP 超时 '+method));},12000);pending.set(key,{resolve:r=>{clearTimeout(timer);r.error?reject(Error(r.error.message)):resolve(r)}});ws.send(JSON.stringify({id:key,method,params}));});}
  async function execute(expression){const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.result?.exceptionDetails)throw Error(r.result.exceptionDetails.text);return r.result.result.value;}
  async function wait(expression,timeout=20000){const deadline=Date.now()+timeout;while(Date.now()<deadline){if(await execute(expression))return;await delay(250);}throw Error('UI等待超时：'+expression+'；当前状态：'+await execute("document.querySelector('#visionStatus')?.innerText||document.querySelector('#toast')?.innerText"));}
  async function screenshot(filename){await call('Emulation.setDeviceMetricsOverride',{width:1586,height:992,deviceScaleFactor:1,mobile:false});await delay(300);const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});writeFileSync(`D:\\桌面文件\\黑客松文件\\${filename}`,Buffer.from(shot.result.data,'base64'));}
  await wait("document.querySelector('tr.selected')?.dataset.scenario === 'B'");
  await execute("document.querySelector('#upload').click()");
  await wait("document.querySelector('#image')!==null");
  const root=(await call('DOM.getDocument')).result.root.nodeId;
  const file=(await call('DOM.querySelector',{nodeId:root,selector:'#image'})).result.nodeId;
  await call('DOM.setFileInputFiles',{nodeId:file,files:['D:\\桌面文件\\黑客松文件\\供应商微信通知_AI联调样例.png']});
  await wait("document.querySelector('#visionStatus')?.innerText.includes('AI 识别完成') || document.querySelector('#visionStatus')?.dataset.state==='error'",190000);
  const fields=await execute("({po:document.querySelector('#editPo').value,qty:document.querySelector('#editQty').value,oldDate:document.querySelector('#editOld').value,newDate:document.querySelector('#editNew').value,material:document.querySelector('#editMaterial').value,status:document.querySelector('#visionStatus').innerText,match:document.querySelector('#matchStatus').innerText,evidence:document.querySelector('#message').value,warnings:document.querySelector('#extractionWarnings').innerText})");
  console.log('截图自动识别字段',JSON.stringify(fields));
  if(fields.po!=='PO-001'||fields.qty!=='90'||fields.oldDate!=='2026-12-19'||fields.newDate!=='2026-12-27'||!fields.match.includes('已匹配'))throw Error('识别字段与模拟截图不一致');
  await screenshot('AI识别_字段确认.png');
  await execute("document.querySelector('#dialogActions button:last-child').click()");
  await wait("!document.querySelector('#overlay').classList.contains('open') && document.querySelector('#alert').innerText.includes('延期8天')",45000);
  const result=await (await fetch(base+'/api/demo')).json();
  console.log('原生联调结果',JSON.stringify({engine:result.engine,source:result.dataSource,extraction:result.incident.extraction?.mode,model:result.incident.extraction?.model,newDate:result.incident.newDate,loss:result.metrics.loss,gap:result.metrics.gap,scenarios:result.scenarios.map(s=>({id:s.id,saved:s.saved,cost:s.cost,penalty:s.penalty,saving:s.saving})),orders:result.baseline.map(o=>({id:o.id,delivery:o.delivery,late:o.late}))}));
  if(result.engine!=='frepple-native-cpp'||result.dataSource!=='frepple-django-postgresql'||result.incident.extraction?.mode!=='vision'||result.metrics.loss!==6625||result.baseline.some(o=>o.delivery!=='2026-12-31')||result.recommended!=='B')throw Error('原生求解结果未符合样例');
  await execute("document.querySelector('#toast').classList.remove('show')");await screenshot('AI识别_原生救单结果.png');
  await execute("document.querySelector('#budget').value='1000';document.querySelector('#budget').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('tr.selected')?.dataset.scenario === 'A'",30000);
  await execute("document.querySelector('[data-mode=scenario]').click()");
  await wait("document.querySelector('#orderRows').innerText.includes('12/24')");
  console.log('浏览器全流程验证通过：自动识别截图、匹配、人工确认、原生重算、预算切换和方案日期。');
  await call('Browser.close').catch(()=>{});
}finally{ws?.close();chrome.kill();}
