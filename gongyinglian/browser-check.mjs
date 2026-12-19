import { spawn } from 'node:child_process';
import { writeFileSync } from 'node:fs';
const chrome = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless','--disable-gpu','--no-first-run','--disable-extensions','--disable-background-networking','--user-data-dir=D:\\Codex工具\\temp\\rescue-browser-check','--remote-debugging-port=9228','--window-size=1586,992','http://127.0.0.1:8765/'], {windowsHide:true,stdio:'ignore'});
const delay = ms=>new Promise(resolve=>setTimeout(resolve,ms));
let ws;
try {
  let pages;
  for(let i=0;i<40;i++){try{pages=await(await fetch('http://127.0.0.1:9228/json/list')).json();if(pages.some(p=>p.url.includes('8765')))break;}catch{}await delay(250)}
  const page=pages.find(p=>p.url.includes('8765'));
  ws=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject});
  let id=0;const pending=new Map();
  ws.onmessage=event=>{const result=JSON.parse(event.data);if(pending.has(result.id)){pending.get(result.id)(result);pending.delete(result.id)}};
  const call=(method,params={})=>new Promise(resolve=>{const key=++id;pending.set(key,resolve);ws.send(JSON.stringify({id:key,method,params}))});
  const exec=async expression=>(await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})).result.result.value;
  const wait=async expression=>{for(let i=0;i<120;i++){if(await exec(expression))return;await delay(150)}throw Error('UI等待超时：'+expression)};
  await wait("document.querySelector('tr.selected')?.dataset.scenario === 'B'");
  await wait("document.querySelector('.note').innerText.includes('frePPLe 原生 C++')");
  await exec("document.querySelector('#budget').value='1000';document.querySelector('#budget').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('tr.selected')?.dataset.scenario === 'A'");
  await exec("document.querySelector('[data-mode=scenario]').click()");
  await wait("document.querySelector('#orderRows').innerText.includes('12/24')");
  await exec("document.querySelector('#budget').value='2000';document.querySelector('#budget').dispatchEvent(new Event('change'));document.querySelector('[data-mode=baseline]').click()");
  await wait("document.querySelector('tr.selected')?.dataset.scenario === 'B'");
  await exec("document.querySelector('#upload').click()");
  await wait("document.querySelector('#overlay').classList.contains('open')");
  await exec("document.querySelector('#extract').click()");
  await wait("document.querySelector('#toast').innerText.includes('字段已提取')");
  await exec("document.querySelector('#dialogActions button').click();document.querySelector('#toast').classList.remove('show')");
  await call('Emulation.setDeviceMetricsOverride',{width:1586,height:992,deviceScaleFactor:1,mobile:false});
  await delay(300);
  const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
  writeFileSync('D:\\桌面文件\\黑客松文件\\救单工作台_原生运行截图.png',Buffer.from(shot.result.data,'base64'));
  console.log('浏览器交互检查通过：默认B、预算1000切A、方案模拟更新日期、恢复B、上传弹窗及文字提取。');
  await call('Browser.close').catch(()=>{});
} finally {ws?.close();chrome.kill();}
