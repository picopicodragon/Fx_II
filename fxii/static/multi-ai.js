'use strict';
async function refreshMultiAI(){
 try{
  const d=await api('ai-multiprovider');
  ngRows('multiAIRows',d.providers.map(p=>[p.provider,p.model,p.enabled?'許可済':'停止・要設定',p.calls+'/'+p.day_calls,p.reserved_units+'/'+(p.day_units||'―'),p.health?.reason||'―']));
  el('multiAIMetrics').textContent=JSON.stringify({metrics:d.metrics,paired:d.paired,ensemble:d.ensemble},null,2);
  el('multiAIHistory').textContent=JSON.stringify(d.recent,null,2);
 }catch(e){el('multiAIHistory').textContent='取得失敗: '+e.message}
}
el('multiAIRefresh').addEventListener('click',refreshMultiAI);
setInterval(()=>{const p=document.querySelector('[data-page="multi-ai"]');if(p&&!p.hidden)void refreshMultiAI()},30000);
