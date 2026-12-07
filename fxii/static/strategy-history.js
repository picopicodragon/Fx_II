'use strict';
// No order controls or external requests. Historical values are read-only.
const SH_IDS=["A_TREND","B_LEAD","C_REVERSAL","D_CARRY","E_ROLLOVER","F_PULLBACK","G_FUND","H_TECH","I_HORIZON","J_DIVERGENCE","K_PROPAGATION","L_ADAPTIVE"],SH_NAMES=["A トレンド","B 先行予測","C 反転","D キャリー","E ロールオーバー","F 押し目・戻り","G ファンダメンタル","H テクニカル","I 時間軸差","J 判断乖離","K 情報伝播","L 動的選択"],SH_COLORS=["#68b4ff","#47d6b3","#f9c876","#ff838a","#bd9af5","#9ed26b","#40d9e7","#ffad68","#e58bc7","#a9b4c3","#e2e56b","#8295ff"];
const SH_METRICS={pnl:{key:'price_pnl',unit:'円'},return:{key:'return_pct',unit:'%'},count:{key:'closed',unit:'件'},win:{key:'win_rate',unit:'%'},dd:{key:'drawdown_pct',unit:'%'},activity:{key:'eligible_hours',unit:'時間'}};
let shData=null,shSeq=0,shBusy=false;
const shGeometry=new Map();
function shAt(points,t){
 let lo=0,hi=points.length;
 while(lo<hi){const m=(lo+hi)>>1;if(points[m].at<=t)lo=m+1;else hi=m}
 return lo?points[lo-1]:null;
}
function shDay(date){return Date.parse(date+'T00:00:00+09:00')/1000}
function shDate(t){return new Date(t*1000).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})}
function shValue(v,unit){return Number.isFinite(v)?num(v,unit==='件'||unit==='時間'?0:2)+unit:'未評価'}
function shSelected(){return SH_IDS.filter((s,i)=>el('shSelect'+i).checked)}
function shSeries(data,selected,metric,basis){
 const key=metric==='pnl'?basis:SH_METRICS[metric].key;
 return (data?.books||[]).filter(b=>selected.includes(b.strategy)&&b.status==='ok').map(b=>{
  const i=SH_IDS.indexOf(b.strategy);
  return {strategy:b.strategy,i,points:metric==='activity'?b.activity.map(d=>({at:d.last_at,value:d.eligible_hours,observed:d.observed_hours,partial:d.partial_hours,date:d.date})):b.points.map(p=>({at:p.at,value:p[key]}))};
 });
}
function shDraw(metric){
 const id='sh-'+metric,c=el(id),ctx=c.getContext('2d'),w=c.width,h=c.height,left=100,right=w-22,top=16,bottom=h-35;
 ctx.clearRect(0,0,w,h);ctx.textAlign='left';ctx.fillStyle='#10192a';ctx.fillRect(0,0,w,h);
 el(id+'CursorLabel').hidden=true;shGeometry.delete(metric);
 el(id+'-detail').textContent='カーソル位置の値を表示します。';
 const d=shData,series=shSeries(d,shSelected(),metric,el('shBasis').value),unit=SH_METRICS[metric].unit;
 if(!d?.account_ready||!series.length){ctx.fillStyle='#a9b4c3';ctx.font='14px sans-serif';ctx.fillText('表示対象の履歴なし',left,top+22);return}
 const from=d.from,to=Math.max(from+1,d.as_of),values=series.flatMap(s=>s.points.map(p=>p.value)).filter(Number.isFinite);
 if(!values.length){ctx.fillStyle='#a9b4c3';ctx.font='14px sans-serif';ctx.fillText('観測・決済データなし',left,top+22);return}
 let lo=0,hi=0;for(const v of values){lo=Math.min(lo,v);hi=Math.max(hi,v)}
 if(metric==='win')hi=100;
 if(hi===lo){hi=lo+1;if(metric==='pnl')lo=-1}
 const x=t=>left+(t-from)/(to-from)*(right-left),y=v=>bottom-(v-lo)/(hi-lo)*(bottom-top);
 ctx.font='12px sans-serif';ctx.textAlign='right';
 for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,py=y(v);ctx.strokeStyle='#344158';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(right,py);ctx.stroke();ctx.fillStyle='#b5c0d0';ctx.fillText(num(v,metric==='count'||metric==='activity'?1:2),left-8,py+4)}
 ctx.textAlign='center';for(let i=0;i<=4;i++){const t=from+(to-from)*i/4;ctx.fillText(fullJst(t).slice(5),x(t),h-12)}
 for(const s of series){
  ctx.strokeStyle=SH_COLORS[s.i];ctx.fillStyle=SH_COLORS[s.i];ctx.lineWidth=2;ctx.setLineDash(s.i>=6?[7,4]:[]);
  if(metric==='activity'){
   // Plot observed days only; no interpolation across missing days.
   let prev=null;for(const p of s.points){if(prev&&shDay(p.date)-shDay(prev.date)===86400){ctx.beginPath();ctx.moveTo(x(prev.at),y(prev.value));ctx.lineTo(x(p.at),y(p.value));ctx.stroke()}ctx.beginPath();ctx.arc(x(p.at),y(p.value),3,0,2*Math.PI);ctx.fill();prev=p}
  }else{
   let prev=null;ctx.beginPath();
   for(const p of s.points){if(!Number.isFinite(p.value)){prev=null;continue}if(prev){ctx.lineTo(x(p.at),y(prev.value));ctx.lineTo(x(p.at),y(p.value))}else ctx.moveTo(x(p.at),y(p.value));prev=p}
   ctx.stroke();
   const last=s.points[s.points.length-1];if(last&&Number.isFinite(last.value)){ctx.beginPath();ctx.arc(x(last.at),y(last.value),2.5,0,2*Math.PI);ctx.fill()}
  }
 }
 ctx.setLineDash([]);ctx.textAlign='left';
 shGeometry.set(metric,{from,to,left,right,top,bottom,series,x,y,unit,image:ctx.getImageData(0,0,w,h)});
}
function shHover(metric,event){
 const id='sh-'+metric,c=el(id),g=shGeometry.get(metric),p=pointerPoint(c,event);
 if(!g)return;
 const ctx=c.getContext('2d');ctx.putImageData(g.image,0,0);el(id+'CursorLabel').hidden=true;
 if(!p||p.x<g.left||p.x>g.right||p.y<g.top||p.y>g.bottom)return;
 const t=Math.min(shData.as_of,g.from+(p.x-g.left)/(g.right-g.left)*(g.to-g.from));
 const hits=g.series.map(s=>({s,v:metric==='activity'?s.points.find(v=>v.date===shDate(t)):shAt(s.points,t)}));
 const label=metric==='activity'?shDate(t)+' JST':fullJst(t)+' JST';
 const detail=hits.map(({s,v})=>SH_IDS[s.i][0]+' '+(metric==='activity'?(v?v.value+'/'+v.observed+'時間'+(v.partial?' (部分 '+v.partial+')':''):'未観測'):shValue(v?.value,g.unit)));
 el(id+'-detail').textContent=label+' ｜ '+detail.join(' / ');
 const valid=hits.filter(h=>Number.isFinite(h.v?.value)).sort((a,b)=>Math.abs(g.y(a.v.value)-p.y)-Math.abs(g.y(b.v.value)-p.y));
 crosshair(ctx,p.x,p.y,g.left,g.right,g.top,g.bottom);
 showChartTooltip(id+'CursorLabel',c,p,label+'\n'+(valid.length?SH_NAMES[valid[0].s.i]+' '+shValue(valid[0].v.value,g.unit):'データなし'));
}
function shRender(){
 const d=shData,selected=shSelected();
 for(const metric of Object.keys(SH_METRICS))shDraw(metric);
 el('shSummary').innerHTML=(d?.books||[]).map(b=>{
  const i=SH_IDS.indexOf(b.strategy),s=b.summary,a=b.activity||[],observed=a.reduce((n,r)=>n+r.observed_hours,0),eligible=a.reduce((n,r)=>n+r.eligible_hours,0);
  const head='<tr><th class="sh-color-'+i+'">'+esc(SH_NAMES[i])+'</th>';
  if(!s)return head+'<td colspan="12">'+(b.status==='invalid_history'?'履歴不整合':'未開始')+'</td></tr>';
  return head+'<td>'+fullJst(s.started)+'</td>'+[num(s.capital,0),num(s.price_pnl),num(s.hypothetical_swap),num(s.hypothetical_net),num(s.return_pct),s.closed,s.open,num(s.win_rate),num(s.realized_max_dd),num(s.observed_max_dd),observed?eligible+'/'+observed:'未観測'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 }).join('');
 const rows=(d?.recent_trades||[]).filter(r=>selected.includes(r.strategy));
 el('shTradeStatus').textContent=d?'対象 '+d.recent_trade_count+'件 / 最新100件から選択戦略 '+rows.length+'件（未決済を含む）':'取得待ち';
 el('shTrades').innerHTML=rows.map(r=>'<tr>'+[r.strategy,r.symbol,r.side,num(r.lots),fullJst(r.opened),r.closed===null?'保有中':fullJst(r.closed),num(r.pnl),num(r.hypothetical_swap),r.reason||'--',r.entry_policy+' / '+r.exit_policy].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')||'<tr><td colspan="10">該当履歴なし</td></tr>';
}
async function refreshStrategyHistory(){
 if(!token)return;
 const seq=++shSeq,days=el('shRange').value;shBusy=true;
 el('shStatus').textContent='取得中（前回表示は更新待ち）';
 try{
  const d=await api('strategy-history?days='+encodeURIComponent(days));
  if(seq!==shSeq)return;
  shData=d;shRender();
  el('shStatus').textContent=d.account_ready?'取得 '+fullJst(d.as_of)+' JST / '+d.books.filter(b=>b.status==='ok').length+'/12 戦略 / 仮想研究・発注不可':'口座情報未確認：履歴を表示しません';
 }catch(e){if(seq===shSeq){shData=null;shRender();el('shStatus').textContent='取得失敗: '+e.message}}
 finally{if(seq===shSeq)shBusy=false}
}
function shSet(which){SH_IDS.forEach((s,i)=>el('shSelect'+i).checked=which==='all'||(which==='legacy'&&i<6)||(which==='new'&&i>=6));shRender()}
el('shAll').onclick=()=>shSet('all');el('shLegacy').onclick=()=>shSet('legacy');el('shNew').onclick=()=>shSet('new');el('shNone').onclick=()=>shSet('none');
el('shRange').onchange=()=>{shData=null;shRender();void refreshStrategyHistory()};
el('shBasis').onchange=shRender;el('shRefresh').onclick=()=>void refreshStrategyHistory();
SH_IDS.forEach((s,i)=>el('shSelect'+i).onchange=shRender);
for(const metric of Object.keys(SH_METRICS)){
 const id='sh-'+metric;
 el(id).addEventListener('pointermove',e=>shHover(metric,e));
 for(const event of ['pointerleave','pointercancel'])el(id).addEventListener(event,()=>{const g=shGeometry.get(metric);if(g)el(id).getContext('2d').putImageData(g.image,0,0);el(id+'CursorLabel').hidden=true});
}
window.addEventListener('load',()=>setInterval(()=>{if(token&&!shBusy&&!document.querySelector('[data-page="strategy-history"]').hidden)void refreshStrategyHistory()},60000),{once:true});
