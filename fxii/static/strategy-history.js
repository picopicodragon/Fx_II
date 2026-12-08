'use strict';
// No order controls or external requests. Historical values are read-only.
const SH_IDS=["A_TREND","B_LEAD","C_REVERSAL","D_CARRY","E_ROLLOVER","F_PULLBACK","G_FUND","H_TECH","I_HORIZON","J_DIVERGENCE","K_PROPAGATION","L_ADAPTIVE"],SH_NAMES=["A トレンド","B 先行予測","C 反転","D キャリー","E ロールオーバー","F 押し目・戻り","G ファンダメンタル","H テクニカル","I 時間軸差","J 判断乖離","K 情報伝播","L 動的選択"],SH_COLORS=["#68b4ff","#47d6b3","#f9c876","#ff838a","#bd9af5","#9ed26b","#40d9e7","#ffad68","#e58bc7","#a9b4c3","#e2e56b","#8295ff"];
const SH_HELP=Object.freeze({"A_TREND":"ファンダメンタルとテクニカルの方向が一致し、1時間足・4時間足のEMAも同方向の場合に、トレンドの継続を狙う。","B_LEAD":"検証済みの先行予測モデルが示す1時間先の方向と変動幅を利用し、価格変動を先回りできるか研究する。","C_REVERSAL":"RSIとボリンジャーバンドで買われ過ぎ・売られ過ぎを検出し、15分足の反転確認後に平均方向への戻りを狙う（24時間想定）。","D_CARRY":"方向性の弱い相場でプラスのスワップを狙う。為替の逆行やスワップ半減を想定しても利益が残る候補に限定する。","E_ROLLOVER":"ロールオーバー前の短時間に買い、通過後に決済する仮説。プラススワップが想定スプレッド・逆行等の費用を上回る場合のみ研究する。","F_PULLBACK":"4時間足・日足のトレンドを確認し、押し目・戻り局面でRSI回復とMACDの逆行勢い減衰を検出。クロス前のトレンド再開を狙う（24時間想定）。","G_FUND":"ファンダメンタルAIの4時間先予測を主軸に売買方向を選ぶ。テクニカルとの方向一致は必須とせず、両方の情報の安全性は確認する。","H_TECH":"テクニカルAIの1時間先予測を主軸に売買方向を選ぶ。ファンダメンタルとの方向一致は必須とせず、両方の情報の安全性は確認する。","I_HORIZON":"ファンダメンタル4時間先とテクニカル1時間先の方向差を利用。短期方向への取引、または15分先予測が長期方向に戻った場合の回復取引を研究する。","J_DIVERGENCE":"同じ1時間先を予測する両AIの過去の方向不一致が、新しい判断で縮小し方向が明確になる局面を狙う。","K_PROPAGATION":"検証済みの通貨間先行予測、またはファンダメンタル判断が先に変化し、価格とテクニカルにまだ十分反映されていない局面を研究する（1時間想定）。","L_ADAPTIVE":"相場状態別にG～Kから戦略を選ぶ。各戦略の学習30件・独立検証20件以上と収益性条件を満たすまで待機する。"});
let shHelpTarget=null;
function shHelpName(i){return '<button type="button" class="sh-help-name" data-sh-help="'+i+'">'+SH_NAMES[i]+'</button>'}
function shHideHelp(){
 if(shHelpTarget)shHelpTarget.removeAttribute('aria-describedby');
 shHelpTarget=null;el('shHelpTooltip').hidden=true;
}
function shOpenHelp(target){
 const i=Number(target.dataset.shHelp),body=SH_HELP[SH_IDS[i]];
 if(!Number.isInteger(i)||!body)return;
 shHideHelp();shHelpTarget=target;
 el('shHelpTitle').textContent=SH_NAMES[i];el('shHelpTitle').style.color=SH_COLORS[i];el('shHelpBody').textContent=body;
 const tip=el('shHelpTooltip');tip.hidden=false;target.setAttribute('aria-describedby','shHelpTooltip');
 const r=target.getBoundingClientRect(),p=tooltipPosition(r.right,r.top,window.innerWidth,window.innerHeight,tip.offsetWidth,tip.offsetHeight);
 tip.style.left=p.left+'px';tip.style.top=p.top+'px';
}
function shHelpEvent(e){
 // Touch has no persistent hover; click/focus opens and an outside tap dismisses.
 if(e.pointerType==='touch'&&(e.type==='pointerover'||e.type==='pointerout'))return;
 const target=e.target.closest?.('[data-sh-help]');if(!target)return;
 if(e.type==='pointerout'||e.type==='focusout'){
  if(target===shHelpTarget&&!target.contains(e.relatedTarget))shHideHelp();
 }else if(e.type==='keydown'){
  if(e.key==='Escape'&&target===shHelpTarget){shHideHelp();e.preventDefault()}
 }else if(target!==shHelpTarget)shOpenHelp(target);
}
for(const id of ['shLegend','shSummary'])for(const event of ['pointerover','pointerout','focusin','focusout','click','keydown'])el(id).addEventListener(event,shHelpEvent);
window.addEventListener('resize',shHideHelp);window.addEventListener('scroll',shHideHelp,true);
window.addEventListener('pointerdown',e=>{if(shHelpTarget&&!shHelpTarget.contains(e.target))shHideHelp()});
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
 el(id+'CursorLabel').hidden=true;shGeometry.delete(metric);forgetLinkedAxis(id);
 el(id+'-detail').textContent='カーソル位置の値を表示します。';
 const d=shData,series=shSeries(d,shSelected(),metric,el('shBasis').value),unit=SH_METRICS[metric].unit;
 if(!d?.account_ready||!series.length){clearLinkedTime(id);ctx.fillStyle='#a9b4c3';ctx.font='14px sans-serif';ctx.fillText('表示対象の履歴なし',left,top+22);return}
 const from=d.from,to=Math.max(from+1,d.as_of),values=series.flatMap(s=>s.points.map(p=>p.value)).filter(Number.isFinite);
 if(!values.length){clearLinkedTime(id);ctx.fillStyle='#a9b4c3';ctx.font='14px sans-serif';ctx.fillText('観測・決済データなし',left,top+22);return}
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
 registerLinkedAxis(id,{from,to,left,right,top,bottom,elapsed:true,broker:false});
 if(shHoverPoints.has(metric))shDrawCursor(metric,shHoverPoints.get(metric));
}
const shHoverPoints=new Map();
function shHover(metric,event){const p=pointerPoint(el('sh-'+metric),event);shHoverPoints.set(metric,p);shDrawCursor(metric,p)}
function shDrawCursor(metric,p){
 const id='sh-'+metric,c=el(id),g=shGeometry.get(metric);
 if(!g){clearLinkedTime(id);return}
 const ctx=c.getContext('2d');ctx.putImageData(g.image,0,0);el(id+'CursorLabel').hidden=true;
 if(!p||p.x<g.left||p.x>g.right||p.y<g.top||p.y>g.bottom){clearLinkedTime(id);return;}
 const t=Math.min(shData.as_of,g.from+(p.x-g.left)/(g.right-g.left)*(g.to-g.from));
 const hits=g.series.map(s=>({s,v:metric==='activity'?s.points.find(v=>v.date===shDate(t)):shAt(s.points,t)}));
 const label=metric==='activity'?shDate(t)+' JST':fullJst(t)+' JST';
 const detail=hits.map(({s,v})=>SH_IDS[s.i][0]+' '+(metric==='activity'?(v?v.value+'/'+v.observed+'時間'+(v.partial?' (部分 '+v.partial+')':''):'未観測'):shValue(v?.value,g.unit)));
 el(id+'-detail').textContent=label+' ｜ '+detail.join(' / ');
 const valid=hits.filter(h=>Number.isFinite(h.v?.value)).sort((a,b)=>Math.abs(g.y(a.v.value)-p.y)-Math.abs(g.y(b.v.value)-p.y));
 setLinkedTime(id,t,false);crosshair(ctx,p.x,p.y,g.left,g.right,g.top,g.bottom);
 showChartTooltip(id+'CursorLabel',c,p,label+'\n'+(valid.length?SH_NAMES[valid[0].s.i]+' '+shValue(valid[0].v.value,g.unit):'データなし'));
}
function clearStrategyGraphHover(metric){
 for(const key of metric?[metric]:Object.keys(SH_METRICS)){
   const id='sh-'+key,g=shGeometry.get(key);shHoverPoints.delete(key);clearLinkedTime(id);
   if(g)el(id).getContext('2d').putImageData(g.image,0,0);el(id+'CursorLabel').hidden=true;
 }
}
function shRender(){
 const d=shData,selected=shSelected();
 for(const metric of Object.keys(SH_METRICS))shDraw(metric);
 if(shHelpTarget&&el('shSummary').contains(shHelpTarget))shHideHelp();
 el('shSummary').innerHTML=(d?.books||[]).map(b=>{
  const i=SH_IDS.indexOf(b.strategy),s=b.summary,a=b.activity||[],observed=a.reduce((n,r)=>n+r.observed_hours,0),eligible=a.reduce((n,r)=>n+r.eligible_hours,0);
  const head='<tr><th class="sh-color-'+i+'">'+shHelpName(i)+'</th>';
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
function shSet(which){clearStrategyGraphHover();SH_IDS.forEach((s,i)=>el('shSelect'+i).checked=which==='all'||(which==='legacy'&&i<6)||(which==='new'&&i>=6));shRender()}
el('shAll').onclick=()=>shSet('all');el('shLegacy').onclick=()=>shSet('legacy');el('shNew').onclick=()=>shSet('new');el('shNone').onclick=()=>shSet('none');
el('shRange').onchange=()=>{clearStrategyGraphHover();shData=null;shRender();void refreshStrategyHistory()};
el('shBasis').onchange=()=>{clearStrategyGraphHover();shRender()};el('shRefresh').onclick=()=>void refreshStrategyHistory();
SH_IDS.forEach((s,i)=>el('shSelect'+i).onchange=()=>{clearStrategyGraphHover();shRender()});
for(const metric of Object.keys(SH_METRICS)){
 const id='sh-'+metric;
 el(id).addEventListener('pointermove',e=>shHover(metric,e));
 for(const event of ['pointerleave','pointercancel'])el(id).addEventListener(event,()=>clearStrategyGraphHover(metric));
}
window.addEventListener('load',()=>setInterval(()=>{if(token&&!shBusy&&!document.querySelector('[data-page="strategy-history"]').hidden)void refreshStrategyHistory()},60000),{once:true});
