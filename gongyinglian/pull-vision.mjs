const model='qwen3-vl:2b-instruct';
for(let attempt=1;attempt<=3;attempt++){
  try{
    const response=await fetch('http://127.0.0.1:11435/api/pull',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model,stream:true})});
    if(!response.ok)throw Error(`HTTP ${response.status}`);
    let buffered='',last=0,completed=false;
    for await(const chunk of response.body){
      buffered+=new TextDecoder().decode(chunk);
      for(let split=buffered.indexOf('\n');split>=0;split=buffered.indexOf('\n')){
        const line=buffered.slice(0,split);buffered=buffered.slice(split+1);if(!line.trim())continue;
        const event=JSON.parse(line);
        if(event.error)throw Error('模型下载网络连接中断');
        if(event.status==='success'){completed=true;console.log('模型下载完成');break;}
        if(Date.now()-last>15000){last=Date.now();console.log(event.total?`${event.status}: ${Math.round(100*(event.completed||0)/event.total)}%`:event.status);}
      }
    }
    if(completed)process.exit(0);
    throw Error('下载未完整结束');
  }catch(error){console.log(`第${attempt}次尝试：${error.message}`);if(attempt===3)process.exit(1);await new Promise(r=>setTimeout(r,3000));}
}
