'use strict';
let researchData=null;
function plot(id,series,bars=[]){
 const c=el(id),ctx=c.getContext('2d'),w=c.width,h=c.height;ctx.clearRect(0,0,w,h);
 const vals=series.flatMap(s=>s.values).concat(bars.flatMap(b=>[b.h,b.l])).filter(Number.isFinite);
 if(!vals.length){ctx.fillStyle='#8d9bb0';ctx.fillText('データ蓄積待ち',20,30);return}
 const lo=Math.min(...vals),hi=Math.max(...vals),range=hi-lo||1,n=Math.max(2,bars.length,...series.map(s=>s.values.length));
 const x=i=>60+i*(w-75)/(n-1),y=v=>h-25-(v-lo)/range*(h-55);
 ctx.font='12px sans-serif';ctx.fillStyle='#9babc0';
 for(let i=0;i<=4;i++){let v=lo+range*i/4;ctx.fillText(v.toFixed(2),3,y(v));ctx.strokeStyle='#35435b';ctx.beginPath();ctx.moveTo(60,y(v));ctx.lineTo(w,y(v));ctx.stroke()}
 bars.forEach((b,i)=>{ctx.strokeStyle=ctx.fillStyle=b.c>=b.o?'#47d6b3':'#ff838a';ctx.beginPath();ctx.moveTo(x(i),y(b.h));ctx.lineTo(x(i),y(b.l));ctx.stroke();ctx.fillRect(x(i)-2,Math.min(y(b.o),y(b.c)),4,Math.max(1,Math.abs(y(b.o)-y(b.c))))});
 series.forEach((s,j)=>{ctx.strokeStyle=ctx.fillStyle=s.color;ctx.fillText(s.name,65+j*160,15);ctx.beginPath();s.values.forEach((v,i)=>{if(i===0)ctx.moveTo(x(i),y(v));else ctx.lineTo(x(i),y(v))});ctx.stroke()});
}
function moving(b,n){let v=b[0]?.c||0;return b.map(x=>v+=(x.c-v)*2/(n+1))}
function drawResearch(){if(!researchData)return;const d=researchData,all=d.charts[el('frame').value]?.bars||[],count=Number(el('chartCount').value),b=all.slice(-count),s=d.samples||[];
 const series=[];const closes=all.map(x=>x.c);
 function rolling(n,fn){return closes.map((v,i)=>fn(closes.slice(Math.max(0,i-n+1),i+1))).slice(-count)}
 function mean(a){return a.reduce((x,y)=>x+y,0)/a.length}
 function std(a){const m=mean(a);return Math.sqrt(mean(a.map(x=>(x-m)**2)))}
 function add(name,color,values){series.push({name,color,values})}
 if(el('showEma').checked){add('EMA20','#f9c876',moving(all,20).slice(-count));add('EMA50','#68b4ff',moving(all,50).slice(-count))}
 if(el('showBB').checked){add('BB +2σ','#bd9af5',rolling(20,a=>mean(a)+2*std(a)));add('BB -2σ','#bd9af5',rolling(20,a=>mean(a)-2*std(a)));add('BB middle','#8d9bb0',rolling(20,mean))}
 if(el('showLevels').checked){add('Resistance','#ff838a',all.map((v,i)=>Math.max(...all.slice(Math.max(0,i-20),Math.max(1,i)).map(x=>x.h))).slice(-count));add('Support','#47d6b3',all.map((v,i)=>Math.min(...all.slice(Math.max(0,i-20),Math.max(1,i)).map(x=>x.l))).slice(-count))}
 plot('pricechart',series,b);
 const mac=moving(all,12).map((x,i)=>x-moving(all,26)[i]);const sig=moving(mac.map(c=>({c})),9);
 function sub(id,check,ss){el(id).hidden=!el(check).checked;if(el(check).checked)plot(id,ss)}
 sub('macdchart','showMACD',[{name:'MACD',color:'#68b4ff',values:mac.slice(-count)},{name:'Signal',color:'#f9c876',values:sig.slice(-count)}]);
 const rr=[];let g=0,l=0;for(let i=1;i<closes.length;i++){const delta=closes[i]-closes[i-1];g=(g*13+Math.max(delta,0))/14;l=(l*13+Math.max(-delta,0))/14;rr.push(l?100-100/(1+g/l):g?100:50)}
 sub('rsichart','showRSI',[{name:'RSI14',color:'#bd9af5',values:rr.slice(-count)},{name:'70',color:'#ff838a',values:b.map(()=>70)},{name:'30',color:'#47d6b3',values:b.map(()=>30)}]);
 const trs=all.map((v,i)=>Math.max(v.h-v.l,Math.abs(v.h-(all[i-1]?.c??v.c)),Math.abs(v.l-(all[i-1]?.c??v.c))));
 let av=trs[0]||0;const atrs=trs.map(v=>av=(av*13+v)/14);
 sub('atrchart','showATR',[{name:'ATR14',color:'#68b4ff',values:atrs.slice(-count)}]);
 let pu=0,pd=0,ax=0;const ad=all.map((v,i)=>{let u=v.h-(all[i-1]?.h??v.h),dn=(all[i-1]?.l??v.l)-v.l;pu=pu*13/14+(u>Math.max(0,dn)?u:0);pd=pd*13/14+(dn>Math.max(0,u)?dn:0);return ax=(ax*13+(pu+pd?100*Math.abs(pu-pd)/(pu+pd):0))/14});
 sub('adxchart','showADX',[{name:'ADX14',color:'#f9c876',values:ad.slice(-count)},{name:'25',color:'#8d9bb0',values:b.map(()=>25)}]);
 plot('realizedchart',['net','pnl','swap'].map((k,i)=>({name:['純損益','為替差損益','注文Swap'][i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:(d.realized||[]).map(r=>r[k])})));
 const keys=['ema20','ema50','rsi','macd','macd_signal','bb_upper','bb_lower','atr','adx','support','resistance','change_pct'];
 el('indicatorMap').innerHTML='<table><thead><tr><th>指標</th>'+Object.keys(d.charts).map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+keys.map(k=>'<tr><th>'+esc(k)+'</th>'+Object.values(d.charts).map(v=>'<td>'+(v.metrics?num(v.metrics[k],4):'--')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 function lines(id,keys,names){plot(id,keys.map((k,i)=>({name:names[i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:s.map(x=>x[k])})))}
 lines('equitychart',['equity','balance','free_margin'],['有効証拠金','残高','余力']);lines('pnlchart',['floating','swap'],['含み損益','注文Swap']);lines('lotchart',['buy','sell'],['BUY Lot','SELL Lot']);
 const q=el('decisionFilter').value.toLowerCase();el('decisionHistory').innerHTML=d.decisions.filter(x=>JSON.stringify(x).toLowerCase().includes(q)).map(x=>'<details><summary>'+esc(stamp(x.at)+' '+x.kind+' '+x.signal+' '+Math.round(x.confidence*100)+'%')+'</summary><p>'+esc(x.explanation)+'</p><pre>'+esc(x.metadata)+'</pre></details>').join('');
}
async function refreshResearch(){if(!token)return;try{researchData=await api('research');drawResearch()}catch(e){el('indicatorMap').textContent='データ取得エラー: '+e.message}}
el('frame').onchange=drawResearch;el('decisionFilter').oninput=drawResearch;setInterval(refreshResearch,15000);setTimeout(refreshResearch,1000);

for(const id of ['showEma','showBB','showLevels','showMACD','showRSI','showATR','showADX','chartCount'])el(id).onchange=drawResearch;
el('exportDecisions').onclick=()=>{if(!researchData)return;const q=v=>'"'+String(v??'').replace(/"/g,'""')+'"';const rows=[['at','kind','signal','confidence','explanation','metadata'],...researchData.decisions.map(x=>[stamp(x.at),x.kind,x.signal,x.confidence,x.explanation,x.metadata])];const blob=new Blob(['\ufeff'+rows.map(r=>r.map(v=>q(/^[=+@-]/.test(String(v))?"'"+v:v)).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='fxii-decisions.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
