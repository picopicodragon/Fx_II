'use strict';
let researchData=null;
const POSITION_OVERVIEW_SYMBOLS=['USDJPY','MXNJPY','AUDJPY','AUDUSD'];
let positionOverviewAt=null,positionOverviewData=null;
function positionOverviewModel(data,now=Date.now()/1000){
 const timely=Number.isFinite(data?.as_of)&&data.as_of<=now+5&&now-data.as_of<=45;
 const rows=POSITION_OVERVIEW_SYMBOLS.map(symbol=>{
  const matches=timely&&Array.isArray(data.pairs)?data.pairs.filter(x=>x?.symbol===symbol):[];
  const r=matches.length===1?matches[0]:null;
  const ok=r?.status==='observed'&&['buy','sell','floating'].every(k=>Number.isFinite(r[k]))&&r.buy>=0&&r.sell>=0;
  const q=r?.quote;
  const quote=q&&[q.bid,q.ask,q.spread_pips,q.age_seconds].every(Number.isFinite)&&q.bid>0&&q.ask>q.bid&&q.spread_pips>=0&&q.age_seconds>=0&&q.age_seconds+Math.max(0,now-data.as_of)<=120?q:null;
  return {symbol,buy:ok?r.buy:null,sell:ok?r.sell:null,floating:ok?r.floating:null,observed:!!ok,quote,technical:decisionCard(r?.technical,now),fundamental:decisionCard(r?.fundamental,now)};
 });
 const complete=rows.filter(r=>r.observed).length;
 const total={symbol:'4通貨合計',observed:complete===4};
 for(const k of ['buy','sell','floating'])total[k]=complete===4?rows.reduce((v,r)=>v+r[k],0):null;
 return {rows,total,complete,asOf:timely?data.as_of:null};
}
function decisionCard(d,now){
 if(!d||!['BUY','SELL','HOLD','KEEP','CLOSE'].includes(d.signal)||!Number.isFinite(d.confidence)||d.confidence<0||d.confidence>1||!Number.isFinite(d.at)||d.at<=0||d.at>now+5)return null;
 return {signal:d.signal,confidence:d.confidence,at:d.at,stale:now-d.at>7200};
}
function renderPositionOverview(data,reason=''){
 const m=positionOverviewModel(data);
 positionOverviewData=data;positionOverviewAt=m.asOf;
 const amount=(v,d,signed=false)=>Number.isFinite(v)?(signed&&v>0?'+':'')+v.toLocaleString('ja-JP',{minimumFractionDigits:d,maximumFractionDigits:d}):'--';
 const pnlClass=v=>v>0?'overview-gain':v<0?'overview-loss':'';
 const names={BUY:'買い',SELL:'売り',HOLD:'見送り',KEEP:'保有継続',CLOSE:'決済'};
 function decision(label,d){
  return '<div class="pair-decision"><span>'+label+'</span>'+(d?'<b class="pair-signal '+(d.stale?'overview-unknown':d.signal==='BUY'?'overview-gain':d.signal==='SELL'?'overview-loss':'')+'">'+names[d.signal]+' '+Math.round(d.confidence*100)+'%'+(d.stale?'（古い）':'')+'</b><small>'+fullJst(d.at)+' JST</small>':'<b class="overview-unknown">未取得</b>')+'</div>';
 }
 el('positionOverviewRows').innerHTML=m.rows.map(r=>{
  const q=r.quote,d=r.symbol==='AUDUSD'?5:3;
  return '<article class="stat pair-card"><h3>'+r.symbol+'</h3><strong class="pair-price">'+amount(q?.bid,d)+' / '+amount(q?.ask,d)+'</strong><small>Spread: '+amount(q?.spread_pips,2)+' pips</small><div class="pair-position">BUY '+amount(r.buy,2)+' / SELL '+amount(r.sell,2)+' Lot</div><div class="pair-floating">含み損益 <b class="'+pnlClass(r.floating)+'">'+amount(r.floating,2,true)+' 円</b></div><small class="'+(r.observed?'overview-ok':'overview-unknown')+'">'+(r.observed?(r.buy+r.sell>0?'保有中':'保有なし'):'建玉未取得')+'</small>'+decision('テクニカル',r.technical)+decision('ファンダメンタル',r.fundamental)+'</article>';
 }).join('');
 el('positionOverviewTotal').textContent=amount(m.total.floating,2,true)+' 円';
 el('positionOverviewTotal').className=pnlClass(m.total.floating);
 el('positionOverviewLots').textContent='BUY '+amount(m.total.buy,2)+' / SELL '+amount(m.total.sell,2)+' Lot';
 el('positionOverviewStatus').textContent=reason||(m.asOf!==null?fullJst(m.asOf)+' JST / 建玉観測 '+m.complete+'/4':'観測データ待ち・古い');
}
function checkPositionOverviewAge(){
 if(positionOverviewAt!==null){
  if(Date.now()/1000-positionOverviewAt>45)renderPositionOverview(null,'観測更新なし・取得待ち');
  else renderPositionOverview(positionOverviewData);
 }
}


let hover=null,priceGeometry=null,pricePlotArgs=null,timelinePoints=[];
const GRAPH_IDS=['tickchart','macdchart','rsichart','atrchart','adxchart','equitychart','totalpnlchart','totalrealizedchart','totallotchart','budgetchart','pnlchart','realizedchart','lotchart','resourceChart','networkChart'];
const graphGeometry=new Map(),graphHover=new Map();
let timelineGeometry=null,timelineImage=null;
// A vertical cursor is shared by time, not by the canvas pixel coordinate.
const linkedAxes=new Map(),linkedLines=new Map();
let linkedCursor=null;
const linkedCandleIds=new Set(['pricechart','tickchart','macdchart','rsichart','atrchart','adxchart']);
function linkedX(g,cursor,offset){
 let t=cursor.t;
 if(!Number.isFinite(t))return null;
 if(!!g.broker!==!!cursor.broker){if(!Number.isFinite(offset))return null;t+=g.broker?offset:-offset}
 if(g.elapsed){
   if(t<g.from||t>g.to||!(g.to>g.from))return null;
   return g.left+(t-g.from)/(g.to-g.from)*(g.right-g.left);
 }
 const ts=g.times||[];
 for(let i=0;i<ts.length;i++){
   if(t===ts[i]||(g.frame&&ts[i]<=t&&t<Math.min(ts[i+1]??Infinity,candleEnd(ts[i],g.frame))))return g.x(i);
 }
 return null;
}
function hideLinkedAxis(id){const line=linkedLines.get(id);if(line)line.hidden=true}
function renderLinkedAxis(id){
 hideLinkedAxis(id);
 const g=linkedAxes.get(id),c=el(id),source=linkedCursor&&el(linkedCursor.id);
 if(!g||!source||id===linkedCursor.id||!c||c.hidden||c.parentElement?.hidden)return;
 const page=c.closest('[data-page]');if(!page||page.hidden||source.closest('[data-page]')!==page)return;
 const x=linkedX(g,linkedCursor,researchData?.clock_offset);
 if(!Number.isFinite(x))return;
 let line=linkedLines.get(id);
 if(!line){line=document.createElement('div');line.className='linked-chart-cursor';line.setAttribute('aria-hidden','true');c.parentElement.append(line);linkedLines.set(id,line)}
 line.style.left=(100*x/c.width)+'%';line.style.top=(100*g.top/c.height)+'%';line.style.height=(100*(g.bottom-g.top)/c.height)+'%';line.hidden=false;
}
function registerLinkedAxis(id,g){linkedAxes.set(id,g);renderLinkedAxis(id)}
function forgetLinkedAxis(id){linkedAxes.delete(id);hideLinkedAxis(id)}
function clearLinkedTime(id){if(id&&linkedCursor?.id!==id)return;linkedCursor=null;for(const key of linkedLines.keys())hideLinkedAxis(key)}
function setLinkedTime(id,t,broker){
 if(!Number.isFinite(t)){clearLinkedTime(id);return}
 linkedCursor={id,t,broker};for(const key of linkedAxes.keys())renderLinkedAxis(key);
}

function graphLabel(id){return id+'CursorLabel'}
function graphFormat(id,v,symbol){
 if(!Number.isFinite(v))return '未取得';
 if(id==='tickchart')return v.toLocaleString('ja-JP')+'回';
 if(id==='resourceChart')return v.toFixed(1)+'%';
 if(id==='networkChart')return v.toFixed(1)+' kbps';
 if(id==='lotchart'||id==='totallotchart')return v.toFixed(2)+' Lot';
 if(['equitychart','totalpnlchart','totalrealizedchart','pnlchart','realizedchart','budgetchart'].includes(id))return v.toLocaleString('ja-JP',{minimumFractionDigits:2,maximumFractionDigits:2})+'円';
 if(['macdchart','atrchart'].includes(id))return v.toFixed(symbol==='AUDUSD'?5:3);
 return v.toFixed(2);
}
function seriesCursorAt(point,g){
 if(!point||!g||!g.times.length||point.x<g.left||point.x>g.right||point.y<g.top||point.y>g.bottom)return null;
 let i=0,dist=Infinity;for(let j=0;j<g.times.length;j++){const d=Math.abs(g.x(j)-point.x);if(d<=dist){i=j;dist=d}}
 if(g.elapsed&&g.maxGap&&Math.abs(g.times[i]-(g.from+(point.x-g.left)/(g.right-g.left)*(g.to-g.from)))>g.maxGap/2)return null;
 return {i,t:g.times[i],values:g.series.map(s=>({name:s.name,value:s.values[i]})),x:g.x(i)};
}
function graphCursorText(id,hit,broker,symbol){return chartTime(hit.t,broker)+'\n'+hit.values.map(v=>(hit.values.length>1?v.name+' ':'')+graphFormat(id,v.value,symbol)).join('\n')}
function crosshair(ctx,x,y,left,right,top,bottom){ctx.save();ctx.strokeStyle='#aab8ca';ctx.lineWidth=1;ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,bottom);ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.restore()}
function clearGraphHover(id){clearLinkedTime(id);graphHover.delete(id);hideChartTooltip(graphLabel(id));const g=graphGeometry.get(id);if(g?.image)el(id).getContext('2d').putImageData(g.image,0,0)}
function drawGraphCursor(id,point){const g=graphGeometry.get(id),c=el(id);if(!g){clearLinkedTime(id);return}const ctx=c.getContext('2d');ctx.putImageData(g.image,0,0);hideChartTooltip(graphLabel(id));const hit=seriesCursorAt(point,g);if(!hit){const t=g.elapsed?decisionCursorAt(point,g):null;if(t===null){clearLinkedTime(id);return}setLinkedTime(id,t,g.broker);crosshair(ctx,point.x,point.y,g.left,g.right,g.top,g.bottom);showChartTooltip(graphLabel(id),c,point,chartTime(t,g.broker)+'\n観測なし');return}setLinkedTime(id,hit.t,g.broker);crosshair(ctx,hit.x,point.y,g.left,g.right,g.top,g.bottom);showChartTooltip(graphLabel(id),c,point,graphCursorText(id,hit,g.broker,g.symbol))}
function clearAllGraphHover(){clearLinkedTime();if(typeof clearStrategyGraphHover==='function')clearStrategyGraphHover();for(const id of GRAPH_IDS)clearGraphHover(id);clearPriceHover();redrawPrice();clearTimelineHover()}

const fullJst=t=>new Date(t*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
function chartTime(t,broker){const o=researchData?.clock_offset;return broker?(Number.isFinite(o)?fullJst(t-o)+' JST推定':new Date(t*1000).toISOString().slice(0,16).replace('T',' ')+' srv'):fullJst(t)+' JST'}
function candleEnd(t,frame){
 if(frame==='MN1'){const d=new Date(t*1000);return Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,1)/1000}
 return t+({M5:300,M15:900,H1:3600,H4:14400,D1:86400,W1:604800}[frame]||0);
}
const DECISION_SIGNALS=['BUY','SELL','HOLD','KEEP','CLOSE'];
const DECISION_COLORS={BUY:'#47d6b3',SELL:'#ff838a',HOLD:'#f9c876',KEEP:'#68b4ff',CLOSE:'#bd9af5'};
function cursorAt(point,g){
 if(!point||!g||!g.bars.length||point.x<105||point.x>g.w-20||point.y<30||point.y>g.h-25)return null;
 const i=Math.max(0,Math.min(g.bars.length-1,Math.round((point.x-105)*(g.n-1)/(g.w-125))));
 return {i,price:g.lo+(g.h-25-point.y)/(g.h-55)*(g.hi-g.lo),bar:g.bars[i]};
}
function tooltipPosition(x,y,w,h,tw,th){
 const gap=12,margin=4;
 return {left:Math.max(margin,Math.min(w-tw-margin,x+gap+tw>w-margin?x-gap-tw:x+gap)),
 top:Math.max(margin,Math.min(h-th-margin,y+gap+th>h-margin?y-gap-th:y+gap))};
}
function hideChartTooltip(id){const tip=el(id);if(tip)tip.hidden=true}
function showChartTooltip(id,c,point,message){
 const tip=el(id),r=c.getBoundingClientRect(),p=c.parentElement.getBoundingClientRect();
 if(!r.width||!r.height){tip.hidden=true;return}
 tip.textContent=message;tip.hidden=false;
 const xy=tooltipPosition(r.left-p.left+point.x*r.width/c.width,r.top-p.top+point.y*r.height/c.height,p.width,p.height,tip.offsetWidth,tip.offsetHeight);
 tip.style.left=xy.left+'px';tip.style.top=xy.top+'px';
}
function pointerPoint(c,e){const r=c.getBoundingClientRect();return r.width&&r.height?{x:(e.clientX-r.left)*c.width/r.width,y:(e.clientY-r.top)*c.height/r.height}:null}
function priceCursorText(t,price,symbol){return chartTime(t,true).replace(/ JST推定$/,'')+'\n'+price.toFixed(symbol==='AUDUSD'?5:3)}
function candleDetailText(bar,price,symbol,values,visible){
 const d=symbol==='AUDUSD'?5:3;
 const f=(v,n=d)=>Number.isFinite(v)?v.toFixed(n):'--';
 const lines=[priceCursorText(bar.t,price,symbol),'始値 '+f(bar.o)+'  終値 '+f(bar.c),'高値 '+f(bar.h)+'  安値 '+f(bar.l)];
 lines.push('ティック '+graphFormat('tickchart',tickCount(bar)));
 const v=values||{};
 if(visible.ema)lines.push('EMA20 '+f(v.ema20)+'  EMA50 '+f(v.ema50));
 if(visible.bb)lines.push('BB上 '+f(v.bb_upper)+'  中 '+f(v.bb_middle)+'  下 '+f(v.bb_lower));
 if(visible.levels)lines.push('支持 '+f(v.support)+'  抵抗 '+f(v.resistance));
 if(visible.macd)lines.push('MACD '+f(v.macd)+'  Signal '+f(v.macd_signal)+'  Hist '+f(Number.isFinite(v.macd)&&Number.isFinite(v.macd_signal)?v.macd-v.macd_signal:null));
 const extra=[];
 if(visible.rsi)extra.push('RSI '+f(v.rsi,2));
 if(visible.atr)extra.push('ATR '+f(v.atr));
 if(visible.adx)extra.push('ADX '+f(v.adx,2));
 if(extra.length)lines.push(extra.join('  '));
 return lines.join('\n');
}
function clearPriceHover(){clearLinkedTime('pricechart');hover=null;hideChartTooltip('priceCursorLabel')}
function redrawPrice(){if(pricePlotArgs)plot(...pricePlotArgs)}
function plot(id,series,bars=[],markers=[],times=[],broker=false,options={}){
 const c=el(id),ctx=c.getContext('2d'),w=c.width,h=c.height;forgetLinkedAxis(id);ctx.clearRect(0,0,w,h);
 if(id==='pricechart'){priceGeometry=null;hideChartTooltip('priceCursorLabel')}else{graphGeometry.delete(id);hideChartTooltip(graphLabel(id))}
 const vals=series.flatMap(s=>s.values).concat(bars.flatMap(b=>[b.h,b.l])).filter(Number.isFinite);
 if(!vals.length&&!(id==='totalpnlchart'&&times.length)){clearLinkedTime(id);ctx.fillStyle='#8d9bb0';ctx.fillText(id==='tickchart'?'ティックボリューム未取得':'データ蓄積待ち',20,30);return}
 let lo=vals.length?vals.reduce((a,b)=>Math.min(a,b),Infinity):0,hi=vals.length?vals.reduce((a,b)=>Math.max(a,b),-Infinity):0;
 if(series.some(s=>s.hist)||id==='totalpnlchart'){lo=Math.min(lo,0);hi=Math.max(hi,0)}
 if(id==='resourceChart'){lo=0;hi=100}
 if(id==='tickchart'&&hi===0)hi=1;
 if(hi===lo){const pad=id==='equitychart'?Math.max(1000,Math.abs(lo)*.001):Math.max(.01,Math.abs(lo)*.01);lo-=pad;hi+=pad}
 const range=hi-lo,n=Math.max(2,bars.length,...series.map(s=>s.values.length));
 const ts=bars.length?bars.map(b=>b.t):times,left=105,right=w-20,top=30,bottom=h-25;
 const elapsed=!!options.elapsed&&ts.length>1&&ts.every(Number.isFinite)&&ts[ts.length-1]>ts[0];
 const from=ts[0],to=ts[ts.length-1],maxGap=options.maxGap||0;
 const x=i=>elapsed?left+(ts[i]-from)/(to-from)*(right-left):left+i*(right-left)/(n-1),y=v=>bottom-(v-lo)/range*(bottom-top);
 ctx.font='12px sans-serif';ctx.fillStyle='#9babc0';
 for(let i=0;i<=4;i++){let v=lo+range*i/4;ctx.fillText(v.toLocaleString('ja-JP',{maximumFractionDigits:id==='equitychart'?0:4}),3,y(v));ctx.strokeStyle='#35435b';ctx.beginPath();ctx.moveTo(105,y(v));ctx.lineTo(w,y(v));ctx.stroke()}
 bars.forEach((b,i)=>{ctx.strokeStyle=ctx.fillStyle=b.c>=b.o?'#47d6b3':'#ff838a';ctx.beginPath();ctx.moveTo(x(i),y(b.h));ctx.lineTo(x(i),y(b.l));ctx.stroke();ctx.fillRect(x(i)-2,Math.min(y(b.o),y(b.c)),4,Math.max(1,Math.abs(y(b.o)-y(b.c))))});
 series.forEach((s,j)=>{ctx.strokeStyle=ctx.fillStyle=s.color;ctx.fillText(s.name,105+j*150,15);if(s.hist){s.values.forEach((v,i)=>{if(!Number.isFinite(v))return;ctx.fillStyle=id==='tickchart'?s.color:v>=0?'#47d6b3':'#ff838a';ctx.fillRect(x(i)-2,Math.min(y(v),y(0)),4,Math.max(1,Math.abs(y(v)-y(0))))});return}ctx.beginPath();let started=false;s.values.forEach((v,i)=>{if(!Number.isFinite(v)){started=false;return}if(started&&maxGap&&i>0&&ts[i]-ts[i-1]>maxGap)started=false;if(!started){ctx.moveTo(x(i),y(v));started=true}else ctx.lineTo(x(i),y(v))});ctx.stroke();if(id!=='pricechart'){ctx.fillStyle=s.color;s.values.forEach((v,i)=>{if(!Number.isFinite(v))return;const prev=i>0&&Number.isFinite(s.values[i-1])&&(!maxGap||ts[i]-ts[i-1]<=maxGap),next=i+1<s.values.length&&Number.isFinite(s.values[i+1])&&(!maxGap||ts[i+1]-ts[i]<=maxGap);if(!prev&&!next){ctx.beginPath();ctx.arc(x(i),y(v),2.5,0,Math.PI*2);ctx.fill()}})}});
 for(const m of markers){
   const i=bars.findIndex((b,i)=>b.t<=m.t&&m.t<Math.min(bars[i+1]?.t??Infinity,candleEnd(b.t,el('frame').value)));
   if(i<0||m.price<lo||m.price>hi)continue;
   ctx.fillStyle=m.kind==='close'?'#f9c876':m.side==='BUY'?'#47d6b3':'#ff838a';ctx.font='bold 16px sans-serif';const glyph=m.kind==='close'?'×':m.side==='BUY'?'▲':'▼';ctx.fillText(glyph,x(i)-6,y(m.price));if(m.kind!=='close'){ctx.save();ctx.strokeStyle='#D1D5DB';ctx.lineWidth=1;ctx.strokeText(glyph,x(i)-6,y(m.price));ctx.restore()}
 }
 if(id==='totalpnlchart'){ctx.save();ctx.strokeStyle='#7586a0';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(left,y(0));ctx.lineTo(right,y(0));ctx.stroke();ctx.restore();if(!vals.length){ctx.fillStyle='#8d9bb0';ctx.fillText('4通貨がそろった観測なし',left+10,top+16)}}
 if(ts.length){ctx.font='11px sans-serif';ctx.fillStyle='#9babc0';for(const i of [...new Set([0,Math.floor((ts.length-1)/2),ts.length-1])]){ctx.textAlign=i===ts.length-1?'right':'left';ctx.fillText(chartTime(ts[i],bars.length>0||broker),x(i),h-5)}ctx.textAlign='left'}
 if(ts.length)registerLinkedAxis(id,{times:ts,x,left,right,top,bottom,elapsed,from,to,broker:id==='pricechart'||broker,frame:linkedCandleIds.has(id)?el('frame').value:null});
 else clearLinkedTime(id);
 if(id==='pricechart'){
   priceGeometry={x,y,n,w,h,lo,hi,bars};
   const hit=cursorAt(hover,priceGeometry);
   if(hit){
     const {i,bar:b,price}=hit,py=hover.y;setLinkedTime(id,b.t,true);
     ctx.strokeStyle='#aab8ca';ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(x(i),30);ctx.lineTo(x(i),h-25);ctx.moveTo(105,py);ctx.lineTo(w-20,py);ctx.stroke();ctx.setLineDash([]);
     showChartTooltip('priceCursorLabel',c,hover,candleDetailText(b,price,researchData?.symbol,options.cursorValues?.[i],options.visible||{}));
   }else clearLinkedTime(id);
 }else if(ts.length){
   const g={times:ts,series,x,left,right,top,bottom,elapsed,from,to,maxGap,broker,symbol:researchData?.symbol,image:ctx.getImageData(0,0,w,h)};
   graphGeometry.set(id,g);if(graphHover.has(id))drawGraphCursor(id,graphHover.get(id));
 }
}
function decisionName(kind){return kind==='technical'?'テクニカル':'ニュース分析'}
function decisionWindow(data,days){
 const end=data.as_of,all=data.rows||[],start=days?end-days*86400:Math.min(end,...all.map(r=>r.at));
 const from=Number.isFinite(start)&&start<end?start:end-3600;
 return {from,to:end,rows:all.filter(r=>r.at>=from&&r.at<=end)};
}
function decisionPoints(rows,from,to,w,h){
 const left=112,right=w-28,top=36,lane=(h-64)/2,span=Math.max(1,to-from);
 const y=(kind,signal)=>top+(kind==='technical'?0:lane)+DECISION_SIGNALS.indexOf(signal)*(lane-24)/4;
 return {left,right,top,lane,y,points:rows.filter(r=>DECISION_SIGNALS.includes(r.signal)&&['technical','fundamental'].includes(r.kind)).map(row=>({x:left+(row.at-from)/span*(right-left),y:y(row.kind,row.signal),row}))};
}
function nearestDecision(p,points,sx=1,sy=1){
 let best=null,dist=12;
 for(const v of points){const d=Math.hypot((p.x-v.x)*sx,(p.y-v.y)*sy);if(d<=dist){dist=d;best=v}}
 return best;
}
function clearDecisionTimeline(message){
 forgetLinkedAxis('decisionchart');timelinePoints=[];timelineGeometry=null;timelineImage=null;hideChartTooltip('decisionCursorLabel');
 const c=el('decisionchart');c.getContext('2d').clearRect(0,0,c.width,c.height);
 el('decisionTimelineStatus').textContent=message;
 el('decisionPointDetail').textContent='判断点にカーソルを置くと判断日時・信頼度・理由を表示します。';
 el('decisionTimelineRows').replaceChildren();
}
function drawDecisionTimeline(){
 const d=researchData,source=d?.decision_timeline;
 if(!d||d.symbol!==el('pairSelect').value||!source||!Number.isFinite(source.as_of)){clearTimelineHover();clearDecisionTimeline('判断履歴未取得');return}
 const win=decisionWindow(source,Number(el('decisionRange').value)),c=el('decisionchart'),ctx=c.getContext('2d'),w=c.width,h=c.height;
 clearDecisionTimeline('');
 const g=decisionPoints(win.rows,win.from,win.to,w,h);timelinePoints=g.points;
 ctx.font='13px sans-serif';ctx.fillStyle='#d4e2f1';
 for(const kind of ['technical','fundamental']){
   const start=g.y(kind,'BUY');
   ctx.fillStyle='#d4e2f1';ctx.fillText(decisionName(kind),8,start-16);
   for(const signal of DECISION_SIGNALS){
     const y=g.y(kind,signal);ctx.fillStyle=DECISION_COLORS[signal];ctx.fillText(signal,16,y+4);
     ctx.strokeStyle='#35435b';ctx.beginPath();ctx.moveTo(g.left,y);ctx.lineTo(g.right,y);ctx.stroke();
   }
 }
 ctx.fillStyle='#9babc0';ctx.font='12px sans-serif';
 for(const ratio of [0,.5,1]){
   const x=g.left+(g.right-g.left)*ratio;ctx.textAlign=ratio===1?'right':ratio===.5?'center':'left';
   ctx.fillText(fullJst(win.from+(win.to-win.from)*ratio),x,h-7);
 }
 ctx.textAlign='left';
 for(const v of timelinePoints){
   ctx.fillStyle=DECISION_COLORS[v.row.signal];ctx.beginPath();ctx.arc(v.x,v.y,4.5,0,Math.PI*2);ctx.fill();
   ctx.strokeStyle='#10192a';ctx.lineWidth=1;ctx.stroke();
 }
 const technical=win.rows.filter(r=>r.kind==='technical').length,news=win.rows.filter(r=>r.kind==='fundamental').length;
 el('decisionTimelineStatus').textContent=d.symbol+' ｜ JST ｜ テクニカル '+technical+'件 / ニュース '+news+'件'+(source.truncated?' ｜ 取得上限あり（各分析最新500件）':'')+(source.account_ready?'':' ｜ 口座未確認')+(win.rows.length?'':' ｜ 対象期間の記録なし');
 const body=el('decisionTimelineRows');
 for(const r of win.rows.slice().reverse().slice(0,50)){
   const row=document.createElement('tr');
   for(const val of [fullJst(r.at),decisionName(r.kind),r.signal,Math.round(r.confidence*100)+'%',r.explanation]){
     const cell=document.createElement('td');cell.textContent=val;row.append(cell);
   }
   row.children[2].style.color=DECISION_COLORS[r.signal];body.append(row);
 }
 if(!win.rows.length){const row=document.createElement('tr'),cell=document.createElement('td');cell.colSpan=5;cell.textContent='対象期間の判断記録なし';row.append(cell);body.append(row)}
 timelineGeometry={...g,from:win.from,to:win.to,bottom:h-25};timelineImage=ctx.getImageData(0,0,w,h);registerLinkedAxis('decisionchart',{...timelineGeometry,elapsed:true,broker:false});if(timelineHoverPoint)drawTimelineCursor(timelineHoverPoint);
}
let timelineHoverPoint=null;
function clearTimelineHover(){timelineHoverPoint=null;clearLinkedTime('decisionchart');hideChartTooltip('decisionCursorLabel');if(timelineImage)el('decisionchart').getContext('2d').putImageData(timelineImage,0,0)}
function decisionCursorAt(p,g){if(!p||!g||p.x<g.left||p.x>g.right||p.y<g.top||p.y>g.bottom)return null;return g.from+(p.x-g.left)/(g.right-g.left)*(g.to-g.from)}
function moving(b,n){let v=b[0]?.c||0;return b.map(x=>v+=(x.c-v)*2/(n+1))}
function tickCount(b){return Number.isSafeInteger(b.v)&&b.v>=0?b.v:null}
function drawResearch(){if(!researchData||researchData.symbol!==el('pairSelect').value)return;const d=researchData,all=d.charts[el('frame').value]?.bars||[],count=Number(el('chartCount').value),b=all.slice(-count),s=d.samples||[];
 el('chartCoverage').textContent=el('frame').value+' 確定足 '+all.length+'本 / 表示 '+b.length+'本'+(all.length===0?'（履歴未取得・EA更新/MT4履歴を確認）':all.length<65?'（指標計算には65本以上必要）':'');
 const series=[],values=(d.charts[el('frame').value]?.series||[]).slice(-count);
 const line=(key,name,color)=>({name,color,values:values.map(v=>v?.[key]??null)});
 if(el('showEma').checked)series.push(line('ema20','EMA20','#f9c876'),line('ema50','EMA50','#68b4ff'));
 if(el('showBB').checked)series.push(line('bb_upper','BB +2σ','#bd9af5'),line('bb_lower','BB -2σ','#bd9af5'),line('bb_middle','BB middle','#8d9bb0'));
 if(el('showLevels').checked)series.push(line('resistance','Resistance','#ff838a'),line('support','Support','#47d6b3'));
 const markers=(d.markers||[]).flatMap(m=>[{t:m.open_time,price:m.open_price,side:m.side,kind:'open'},{t:m.close_time,price:m.close_price,side:m.side,kind:'close'}]).concat((d.positions||[]).map(p=>({t:p.opened,price:p.price,side:p.side,kind:'open'})));
 const visible={ema:el('showEma').checked,bb:el('showBB').checked,levels:el('showLevels').checked,macd:el('showMACD').checked,rsi:el('showRSI').checked,atr:el('showATR').checked,adx:el('showADX').checked};
 pricePlotArgs=['pricechart',series,b,markers,[],false,{cursorValues:values,visible}];redrawPrice();
 plot('tickchart',[{name:'ティックボリューム（回）',color:'#68b4ff',hist:true,values:b.map(tickCount)}],[],[],b.map(bar=>bar.t),true);
 drawDecisionTimeline();
 function sub(id,check,ss){const visible=el(check).checked;el(id).hidden=!visible;el(id+'Wrap').hidden=!visible;if(visible)plot(id,ss,[],[],b.map(x=>x.t),true);else{clearGraphHover(id);forgetLinkedAxis(id)}}
 sub('macdchart','showMACD',[line('macd','MACD','#68b4ff'),line('macd_signal','Signal','#f9c876'),{name:'Histogram',color:'#47d6b3',hist:true,values:values.map(v=>Number.isFinite(v?.macd)&&Number.isFinite(v?.macd_signal)?v.macd-v.macd_signal:null)}]);
 sub('rsichart','showRSI',[line('rsi','RSI14','#bd9af5'),{name:'70',color:'#ff838a',values:b.map(()=>70)},{name:'30',color:'#47d6b3',values:b.map(()=>30)}]);
 sub('atrchart','showATR',[line('atr','ATR14','#68b4ff')]);
 sub('adxchart','showADX',[line('adx','ADX14','#f9c876'),{name:'25',color:'#8d9bb0',values:b.map(()=>25)}]);
 function realizedLines(id,rows){plot(id,['net','pnl','swap','commission'].map((k,i)=>({name:['純損益','為替差損益','注文Swap','手数料'][i],color:['#68b4ff','#47d6b3','#f9c876','#bd9af5'][i],values:rows.map(r=>r[k])})),[],[],rows.map(r=>r.at),true,{elapsed:true})}
 realizedLines('realizedchart',d.realized||[]);
 const real=d.portfolio_realized||{};realizedLines('totalrealizedchart',real.samples||[]);
 el('totalRealizedStatus').textContent=real.status==='invalid_history'?'決済履歴不整合・集計保留':real.status==='account_unavailable'?'口座未確認':'取得済み決済 '+(real.trade_count??0)+'件 / 履歴取得記録 '+Object.values(real.history_at||{}).filter(Number.isFinite).length+'/4通貨（全期間の取得保証なし）';
 const statesMap={UP:'上向き',DOWN:'下向き',HIGH:'高位',LOW:'低位',MID:'中立'};
 const stateRows=['ema','macd','rsi','bb','atr','adx','breakout'];
 const keys=['ema20','ema50','rsi','macd','macd_signal','bb_upper','bb_lower','atr','adx','support','resistance','change_pct'];
 el('indicatorMap').innerHTML='<table><thead><tr><th>指標</th>'+Object.keys(d.charts).map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+stateRows.map(k=>'<tr><th>'+esc(k.toUpperCase())+' 状態</th>'+Object.values(d.charts).map(v=>{const st=v.states?.[k];return '<td class="state-'+(st==='UP'?'up':st==='DOWN'?'down':st==='HIGH'||st==='LOW'?'alert':'neutral')+'">'+esc(statesMap[st]||'--')+'</td>'}).join('')+'</tr>').join('')+keys.map(k=>'<tr><th>'+esc(k)+'</th>'+Object.values(d.charts).map(v=>'<td>'+(v.metrics?num(v.metrics[k],4):'--')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 function lines(id,keys,names,rows=s){const width=({1:60,7:300,30:1800,90:3600,0:86400})[Number(el('assetRange').value)]||60;plot(id,keys.map((k,i)=>({name:names[i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:rows.map(x=>x[k])})),[],[],rows.map(x=>x.at),false,{elapsed:true,maxGap:width*2})}
 lines('equitychart',['equity','balance','free_margin'],['有効証拠金','残高','余力']);
 const total=d.portfolio_floating||{},tr=total.samples||[];lines('totalpnlchart',['floating','swap'],['含み損益','注文Swap'],tr);lines('totallotchart',['buy','sell'],['BUY Lot','SELL Lot'],tr);
 el('totalPnlStatus').textContent='4通貨同一記録分 / 完全 '+(total.complete_count??0)+'件 / 不足 '+(total.incomplete_count??0)+'件'+(tr.length&&Number.isFinite(tr[tr.length-1].floating)?' / 最終 '+num(tr[tr.length-1].floating)+'円':' / 最新完全値なし');lines('pnlchart',['floating','swap'],['含み損益','注文Swap'],d.pair_samples||[]);lines('lotchart',['buy','sell'],['BUY Lot','SELL Lot'],d.pair_samples||[]);renderPairDetails(d);
 el('adjustments').innerHTML=(d.adjustments||[]).map(a=>'<div class="entry">'+esc(chartTime(a.at,true)+' '+num(a.amount)+' '+a.comment)+'</div>').join('')||'残高調整履歴なし・未取得';
 const bv=d.budget_view||{},daily=bv.daily||[];
 el('budgetForecast').textContent='月末推定 ¥'+num(bv.month_end_estimate)+'（月初からの単純日割り、実請求額ではありません）';
 const bp=d.budget_breakdown||{},bs=bp.spent||{},bc=bp.caps||{};
 const budgetLabels={technical:'技術',fundamental:'基本',nextgen_proposal:'戦略立案',nextgen_review:'独立反証',quality_review:'品質検証'};
 el('budgetForecast').textContent+=' ｜ '+Object.entries(budgetLabels).map(([k,label])=>{const c=(bp.purpose_calls||{})[k]||{};return label+' ¥'+num(bs[k]||0)+' / '+num(bc[k]||0)+' 日 '+(c.day??0)+'/'+(c.day_cap??'―')+' 月 '+(c.month??0)+'/'+(c.month_cap??'―');}).join(' ｜ ');
 plot('budgetchart',[{name:'日別推定円',color:'#68b4ff',values:daily.map(r=>r.jpy)}],[],[],daily.map(r=>Date.parse(r.day+'T00:00:00+09:00')/1000),false,{elapsed:true,maxGap:172800});
 el('nextFund').textContent='次回定期ファンダメンタル枠：'+fullJst(d.next_fundamental)+' JST（2時間・平日・相場・予算条件付き）';
 const fm=d.fundamental_monitor||{},pnews=Object.values(fm.pending||{}),labelsF={periodic:'定期',event:'重要ニュース',manual:'手動'};
 el('fundMonitor').innerHTML='<p>RSS最終監視：'+esc(fm.last_poll?fullJst(fm.last_poll):'未実施')+' ／ 最終取得成功：'+esc(fm.last_feed_success?fullJst(fm.last_feed_success):'未取得')+' ／ 臨時分析 '+(fm.event_day===new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})?Number(fm.event_count||0):0)+'/8回</p><p>直近自動分析：'+esc(labelsF[fm.last_reason]||'未実施')+' '+esc(fm.last_success?fullJst(fm.last_success):'成功記録なし')+'</p><p>テクニカル再評価：'+esc(fm.last_review_reasons===undefined?'未評価':(fm.last_review_reasons.join(' / ')||'変化なし・省略'))+'</p><b>重要ニュース保留 '+pnews.length+'件</b>'+pnews.map(a=>'<div class="entry">'+esc(a.category+' '+a.title)+'</div>').join('')+'<b>直近処理ニュース</b>'+ (fm.last_events||[]).map(a=>'<div class="entry">'+esc(a.title)+'</div>').join('')+(fm.feed_errors||[]).map(e=>'<div class="entry">'+esc(e)+'</div>').join('');
 const cv=d.swap_view||{};el('carryView').textContent=cv.verified?'1Lot・通常1日 BUY '+num(cv.buy_per_lot_day)+' / SELL '+num(cv.sell_per_lot_day)+' '+cv.currency+'｜1万通貨・1日 BUY '+num(cv.buy_per_10000_day)+' / SELL '+num(cv.sell_per_10000_day)+' 円｜'+cv.days+'日単純試算 BUY '+num(cv.buy_period)+' / SELL '+num(cv.sell_period)+'（換算推定・実付与未照合・休日/倍率/変動未反映）':'換算不可：'+(cv.reason||'データなし');
 const labels={ema:'EMA',rsi:'RSI',macd:'MACD',bb:'ボリンジャーバンド',atr:'ATR',adx:'ADX',breakout:'価格帯突破',change:'変動率',rapid:'急変',buy_per_lot_day:'買いスワップ',sell_per_lot_day:'売りスワップ'};
 const events=xs=>xs.map(e=>'<div class="entry">'+esc(stamp(e.at)+' '+e.frame+' '+(labels[e.indicator]||e.indicator)+' '+e.before+' → '+e.after)+'</div>').join('')||'<p class="muted">なし</p>';
 el('triggerView').innerHTML='<b>集約待ち</b>'+events(d.pending_triggers||[])+'<b>直近AI要求のトリガー</b>'+events(d.last_triggers||[]);
 const q=el('decisionFilter').value.toLowerCase(),oldOpen=new Set([...el('decisionHistory').querySelectorAll('details[open]')].map(x=>x.dataset.id));
 const names={BUY:'買い',SELL:'売り',HOLD:'見送り',KEEP:'保有継続',CLOSE:'決済'};
 el('decisionHistory').innerHTML=d.decisions.filter(x=>JSON.stringify(x).toLowerCase().includes(q)).map(x=>{let m={};try{m=JSON.parse(x.metadata)}catch{}const u=m.usage||{};return '<details data-id="'+Number(x.id)+'" '+(oldOpen.has(String(x.id))?'open':'')+'><summary>'+esc(fullJst(x.at)+' '+(x.kind.startsWith('technical')?'テクニカル':'ファンダメンタル')+' '+esc(m.symbol||'USDJPY')+' '+(names[x.signal]||x.signal)+' ('+x.signal+') '+Math.round(x.confidence*100)+'%')+'</summary><h3>判断理由</h3><p>'+esc(x.explanation)+'</p><h3>判断のきっかけ</h3>'+events(m.evidence?.triggers||[])+'<p>API推定費用：'+esc(u.estimated_jpy==null?'記録なし':'¥'+num(u.estimated_jpy))+'</p><p>リスク要因：'+esc((m.risk_flags||[]).join(' / ')||'記録なし')+'</p><details><summary>元の分析データ</summary><pre>'+esc(JSON.stringify(m,null,2))+'</pre></details></details>'}).join('');
}
let researchRequest=0;
async function refreshResearch(){if(!token)return;const seq=++researchRequest;try{const d=await api('research?days='+encodeURIComponent(el('assetRange').value)+'&symbol='+encodeURIComponent(el('pairSelect').value));if(seq!==researchRequest||d.symbol!==el('pairSelect').value)return;researchData=d;drawResearch()}catch(e){if(seq===researchRequest){el('indicatorMap').textContent='データ取得エラー: '+e.message;clearDecisionTimeline('判断履歴取得失敗');clearAllGraphHover();pricePlotArgs=null;for(const id of ['pricechart',...GRAPH_IDS.filter(x=>!['resourceChart','networkChart'].includes(x))])plot(id,[]);el('totalPnlStatus').textContent='取得失敗';el('totalRealizedStatus').textContent='取得失敗'}}}
el('frame').onchange=()=>{clearAllGraphHover();drawResearch()};el('decisionFilter').oninput=drawResearch;

for(const id of ['showEma','showBB','showLevels','showMACD','showRSI','showATR','showADX','chartCount'])el(id).onchange=()=>{clearAllGraphHover();drawResearch()};
el('exportDecisions').onclick=()=>{if(!researchData)return;const q=v=>'"'+String(v??'').replace(/"/g,'""')+'"';const rows=[['at','kind','signal','confidence','explanation','metadata'],...researchData.decisions.map(x=>[stamp(x.at),x.kind,x.signal,x.confidence,x.explanation,x.metadata])];const blob=new Blob(['\ufeff'+rows.map(r=>r.map(v=>q(/^[=+@-]/.test(String(v))?"'"+v:v)).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='fxii-decisions.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};

el('assetRange').onchange=()=>{clearAllGraphHover();for(const id of ['equitychart','totalpnlchart','totallotchart','pnlchart','lotchart'])plot(id,[]);el('totalPnlStatus').textContent='取得中';void refreshResearch()};
el('tabs').addEventListener('click',e=>{const tab=e.target.dataset.tab;if(!tab)return;clearAllGraphHover();el('pairToolbar').hidden=tab==='history'||tab==='journal'||tab==='trades'||tab==='strategy-history'||tab==='nextgen'||tab==='multi-ai';document.querySelectorAll('[data-page]').forEach(p=>p.hidden=p.dataset.page!==tab);document.querySelectorAll('[data-tab]').forEach(p=>p.setAttribute('aria-pressed',String(p.dataset.tab===tab)));if(tab==='quality'){void refreshQuality()}else if(tab==='strategy-history'){void refreshStrategyHistory()}else if(tab==='nextgen'){void refreshNextgen()}else if(tab==='multi-ai'){void refreshMultiAI()}else if(tab==='trades'){void refreshTradeHistory(true)}else if(tab==='journal'){journalBefore=0;void refreshJournal()}else {clearPriceHover();hideChartTooltip('decisionCursorLabel');drawResearch()}});

el('pricechart').addEventListener('pointermove',e=>{hover=pointerPoint(el('pricechart'),e);redrawPrice()});
el('pricechart').addEventListener('pointerleave',()=>{clearPriceHover();redrawPrice()});
el('pricechart').addEventListener('pointercancel',()=>{clearPriceHover();redrawPrice()});
for(const id of GRAPH_IDS){el(id).addEventListener('pointermove',e=>{const p=pointerPoint(el(id),e);graphHover.set(id,p);drawGraphCursor(id,p)});for(const event of ['pointerleave','pointercancel'])el(id).addEventListener(event,()=>clearGraphHover(id))}
el('decisionRange').onchange=()=>{clearTimelineHover();drawDecisionTimeline()};
function drawTimelineCursor(p){
 const c=el('decisionchart'),rect=c.getBoundingClientRect(),hit=p?nearestDecision(p,timelinePoints,rect.width/c.width,rect.height/c.height):null;
 hideChartTooltip('decisionCursorLabel');if(timelineImage)c.getContext('2d').putImageData(timelineImage,0,0);const t=decisionCursorAt(p,timelineGeometry);if(t===null||!timelineImage){clearLinkedTime('decisionchart');return}setLinkedTime('decisionchart',hit?hit.row.at:t,false);
 const g=timelineGeometry;crosshair(c.getContext('2d'),hit?hit.x:p.x,p.y,g.left,g.right,g.top,g.bottom);
 if(!hit){showChartTooltip('decisionCursorLabel',c,p,fullJst(t)+' JST\n判断点なし');return}
 const d=hit.row;
 showChartTooltip('decisionCursorLabel',c,p,fullJst(d.at)+' JST\n'+decisionName(d.kind)+' '+d.signal+' '+Math.round(d.confidence*100)+'%');
 el('decisionPointDetail').textContent=fullJst(d.at)+' JST ｜ '+decisionName(d.kind)+' '+d.signal+' '+Math.round(d.confidence*100)+'% ｜ '+d.explanation;
}
el('decisionchart').addEventListener('pointermove',e=>{timelineHoverPoint=pointerPoint(el('decisionchart'),e);drawTimelineCursor(timelineHoverPoint)});
for(const event of ['pointerleave','pointercancel'])el('decisionchart').addEventListener(event,clearTimelineHover);

el('pairSelect').onchange=()=>{renderFutures();clearAllGraphHover();pricePlotArgs=null;clearDecisionTimeline('取得中');const symbol=el('pairSelect').value;el('swaps').textContent='Swap 取得中';el('chartTitle').textContent=symbol+' チャート / 指標マップ';el('assetPairTitle').textContent=symbol+' 通貨別損益';for(const id of ['pricechart','tickchart','macdchart','rsichart','atrchart','adxchart','pnlchart','realizedchart','lotchart'])plot(id,[]);for(const id of ['indicatorMap','carryView','triggerView','pairAssetSummary','pairAssetStatus','performance','technical','fundamental','technicalReason','fundamentalReason'])el(id).textContent='取得中';el('positions').innerHTML='<tr><td colspan="7">取得中</td></tr>';el('closedtrades').innerHTML='<tr><td colspan="7">取得中</td></tr>';void refreshAll();};

let journalBefore=0,journalNext=null,journalData=[],journalSeq=0;
const journalKinds={system:'起動',shutdown:'停止',demo_execution:'デモ発注',position_change:'建玉変化',observation_gap:'観測中断・復旧',feed_health:'観測異常',feed_recovered:'観測復旧',multi_fundamental:'ファンダメンタル分析',multi_technical:'テクニカル分析',ai_context:'AI出力補正',strategy_research:'仮想戦略研究'};
const journalLevels={INFO:'情報',WARN:'警告',ERROR:'エラー'};
function journalLabel(x){return (journalLevels[x.level]||x.level)+' ['+(journalKinds[x.kind]||x.kind)+']'}
function drawJournal(){
 const q=el('journalSearch').value.toLowerCase();const root=el('journalRows');root.replaceChildren();
 for(const x of journalData.filter(r=>(JSON.stringify(r)+' '+journalLabel(r)).toLowerCase().includes(q))){const row=document.createElement('div');row.className='entry';row.textContent=fullJst(x.at)+' '+journalLabel(x)+' '+x.message;row.title=x.level+' ['+x.kind+']';root.append(row)}
 if(!root.children.length)root.textContent='該当ログなし';
}
async function refreshJournal(){
 const seq=++journalSeq;
 try{const d=await api('journal?limit=500&level='+encodeURIComponent(el('journalLevel').value)+'&before='+journalBefore);if(seq!==journalSeq)return;journalData=d.events;journalNext=d.next_before;el('journalOlder').disabled=!journalNext;el('journalStatus').textContent=(journalBefore?'過去':'最新')+' '+journalData.length+'件 / JST';drawJournal()}
 catch(e){if(seq===journalSeq){el('journalStatus').textContent='取得失敗: '+e.message;el('journalRows').textContent='';el('journalOlder').disabled=true}}
}
el('journalReload').onclick=()=>{journalBefore=0;void refreshJournal()};
el('journalLevel').onchange=()=>{journalBefore=0;void refreshJournal()};
el('journalOlder').onclick=()=>{if(journalNext){journalBefore=journalNext;void refreshJournal()}};
el('journalSearch').oninput=drawJournal;

let tradeClosedOffset=0,tradeOrderOffset=0,tradeHistorySeq=0,tradeHistoryAt=0,tradeHistoryData=null;
const TRADE_LIMIT=100;
function tradeBrokerTime(t,offset){
 if(!Number.isFinite(t))return '--';
 return Number.isFinite(offset)?fullJst(t-offset)+' JST推定':new Date(t*1000).toISOString().slice(0,16).replace('T',' ')+' srv';
}
function tradeDuration(a,b){
 if(!Number.isFinite(a)||!Number.isFinite(b)||b<a)return '--';
 const m=Math.floor((b-a)/60);return Math.floor(m/1440)+'日 '+Math.floor(m%1440/60)+'時間 '+m%60+'分';
}
function renderTradeHistory(d){
 tradeHistoryData=d;
 const cell=x=>'<td>'+esc(x)+'</td>';
 const profit=v=>'<td class="'+(v>0?'overview-gain':v<0?'overview-loss':'')+'">'+esc(num(v))+'</td>';
 const digits=s=>s==='AUDUSD'?5:3;
 const side=s=>({BUY:'買い',SELL:'売り'}[s]||'--');
 const statuses={acknowledged:'約定応答あり',rejected:'拒否',unknown:'結果不明',reconciled:'照合済み',sent:'応答待ち',publishing:'送信処理中'};
 const offsets=d?.clock_offsets||{},closed=d?.closed||[],orders=d?.orders||[];
 el('tradeHistoryStatus').textContent=d?.account_ready?'決済 '+d.closed_count+'件 / 発注要求 '+d.order_count+'件 / 履歴取得記録 '+Object.values(d.history_at||{}).filter(Number.isFinite).length+'/'+(d.symbol==='ALL'?4:1)+'通貨 / '+fullJst(d.as_of)+' JST':'口座・履歴未確認';
 el('tradeClosedRows').innerHTML=closed.map(r=>'<tr>'+cell(r.symbol)+cell(r.ticket)+cell(side(r.side))+cell(num(r.lots))+cell(tradeBrokerTime(r.open_time,offsets[r.symbol]))+cell(num(r.open_price,digits(r.symbol)))+cell(tradeBrokerTime(r.close_time,offsets[r.symbol]))+cell(num(r.close_price,digits(r.symbol)))+cell(tradeDuration(r.open_time,r.close_time))+profit(r.pnl)+profit(r.swap)+profit(r.commission)+profit(r.net)+'</tr>').join('')||'<tr><td colspan="13">'+(d?.account_ready?'取得済み決済なし（このページ）':'取得待ち・未確認')+'</td></tr>';
 el('tradeOrderRows').innerHTML=orders.map(r=>{
  const decision=r.decision?('ID '+r.decision_id+' / '+r.decision.signal+' '+Math.round(r.decision.confidence*100)+'% / '+r.decision.reason):(r.decision_id?'ID '+r.decision_id+'（判断詳細未照合）':'--');
  return '<tr>'+cell(fullJst(r.created)+' JST')+cell(r.id)+cell(r.symbol)+cell(r.action==='OPEN'?'新規':r.action==='CLOSE'?'決済':r.action)+cell(side(r.side))+cell(num(r.lots))+cell(num(r.sl,digits(r.symbol)))+cell(num(r.tp,digits(r.symbol)))+cell(statuses[r.status]||r.status)+cell(r.ticket??'--')+cell([r.detail_ja,r.detail].filter(Boolean).join(' / ')||'未特定')+'<td class="trade-reason">'+esc(decision)+'</td></tr>';
 }).join('')||'<tr><td colspan="12">'+(d?.account_ready?'発注要求なし（このページ）':'取得待ち・未確認')+'</td></tr>';
 for(const [name,offset,total] of [['Closed',tradeClosedOffset,d?.closed_count||0],['Order',tradeOrderOffset,d?.order_count||0]]){
  el('trade'+name+'Page').textContent=total?Math.min(offset+1,total)+'–'+Math.min(offset+TRADE_LIMIT,total)+' / '+total:'0件';
  el('trade'+name+'Newer').disabled=offset===0;
  el('trade'+name+'Older').disabled=offset+TRADE_LIMIT>=total;
 }
}
async function refreshTradeHistory(force=true){
 if(!token||(!force&&Date.now()-tradeHistoryAt<15000))return;
 tradeHistoryAt=Date.now();const seq=++tradeHistorySeq;
 try{
  const d=await api('trade-history?symbol='+encodeURIComponent(el('tradeSymbol').value)+'&closed_offset='+tradeClosedOffset+'&order_offset='+tradeOrderOffset+'&limit='+TRADE_LIMIT);
  if(seq===tradeHistorySeq&&d.symbol===el('tradeSymbol').value)renderTradeHistory(d);
 }catch(e){if(seq===tradeHistorySeq){renderTradeHistory(null);el('tradeHistoryStatus').textContent='取引履歴取得失敗'}}
}
el('tradeSymbol').onchange=()=>{tradeClosedOffset=tradeOrderOffset=0;renderTradeHistory(null);void refreshTradeHistory(true)};
el('tradeHistoryReload').onclick=()=>void refreshTradeHistory(true);
el('tradeClosedNewer').onclick=()=>{tradeClosedOffset=Math.max(0,tradeClosedOffset-TRADE_LIMIT);void refreshTradeHistory(true)};
el('tradeClosedOlder').onclick=()=>{tradeClosedOffset+=TRADE_LIMIT;void refreshTradeHistory(true)};
el('tradeOrderNewer').onclick=()=>{tradeOrderOffset=Math.max(0,tradeOrderOffset-TRADE_LIMIT);void refreshTradeHistory(true)};
el('tradeOrderOlder').onclick=()=>{tradeOrderOffset+=TRADE_LIMIT;void refreshTradeHistory(true)};
