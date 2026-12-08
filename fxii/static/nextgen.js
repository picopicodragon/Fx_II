'use strict';
let ngData=null,ngLoading=false;
const ngFmt=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('ja-JP',{maximumFractionDigits:3}):'―';
const ngStatusNames={collecting:'収集中',research_candidate:'研究候補（発注不可）',failed:'基準未達'};
function ngRows(id,rows){
 const b=document.getElementById(id);b.replaceChildren();
 for(const row of rows){const tr=document.createElement('tr');for(const v of row){const td=document.createElement('td');td.textContent=String(v??'―');tr.append(td)}b.append(tr)}
}
function ngRender(){
 if(!ngData)return;
 const d=ngData, filter=el('ngFilter').value;
 el('ngStatus').textContent='状態：'+d.status+' ／ 観測 '+(d.samples||0)+' 件 ／ AI '+(d.ai_enabled?'ON':'OFF')+'（'+(d.ai_status||'―')+'）';
 el('ngAI').disabled=d.status==='demo feed unavailable';el('ngAI').textContent=d.ai_enabled?'AI提案を停止':'AI提案を許可';
 ngRows('ngLegacy',(d.legacy||[]).map(r=>[r.strategy,r.n,ngFmt(r.pnl),r.winners]));
 const metric=g=>g.n+' / '+ngFmt(g.mean);
 ngRows('ngRules',(d.rules||[]).filter(r=>filter==='all'||r.status===filter).sort((a,b)=>(b.aggregate.stress??-Infinity)-(a.aggregate.stress??-Infinity)).map(r=>[
 r.strategy+' / '+r.feature+' '+r.op+' '+r.threshold,r.side+' / '+r.horizon+'h',r.source,metric(r.train),metric(r.holdout),metric(r.forward),ngFmt(r.aggregate.stress),ngFmt(r.aggregate.drawdown),ngFmt(r.sign_p_adjusted),r.missing+' / '+r.pending,ngStatusNames[r.status]||r.status]));
 ngRows('ngFactors',(d.factors||[]).map(r=>[r.symbol,r.feature,r.n,ngFmt(r.pearson)]));
 ngRows('ngForecast',(d.predictions||[]).map(r=>[r.symbol,r.model,r.n,ngFmt(r.mae),ngFmt(r.zero_mae),ngFmt(r.direction_hit*100)+'%']));
 const box=el('ngProposals');box.replaceChildren();
 for(const p of d.proposals||[]){const pre=document.createElement('pre');let x;try{x=JSON.parse(p.detail)}catch{x={}}pre.textContent=new Date(p.at*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'})+' JST / '+p.status+' / '+(x.model||'')+'\n買い: '+(x.bull_case||'―')+'\n売り: '+(x.bear_case||'―')+'\nリスク: '+(x.risk_case||'―')+'\n採用仮説: '+(x.accepted??0)+' / 費用: '+ngFmt(x.cost_jpy)+' 円';box.append(pre)}
}
async function refreshNextgen(){
 if(ngLoading)return;ngLoading=true;
 try{ngData=await api('nextgen-research');ngRender()}catch(e){el('ngStatus').textContent='取得失敗: '+e.message;el('ngAI').disabled=true}finally{ngLoading=false}
}
el('ngRefresh').addEventListener('click',refreshNextgen);
el('ngFilter').addEventListener('change',ngRender);
el('ngAI').addEventListener('click',async()=>{
 if(!ngData)return;const enable=!ngData.ai_enabled;
 if(enable&&!window.confirm('AI戦略提案を許可しますか？ API費用は既存月額予算の共有枠内（最大300円）、1日最大1回です。発注機能はありません。'))return;
 el('ngAI').disabled=true;
 try{await api('nextgen-research/ai','POST',{enabled:enable,confirmation:'NEXTGEN RESEARCH ONLY'});await refreshNextgen()}catch(e){el('ngStatus').textContent='設定失敗: '+e.message;el('ngAI').disabled=false}
});
setInterval(()=>{const p=document.querySelector('[data-page="nextgen"]');if(p&&!p.hidden)void refreshNextgen()},60000);
