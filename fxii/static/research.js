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
function drawResearch(){if(!researchData)return;const d=researchData,b=d.charts[el('frame').value]?.bars||[],s=d.samples||[];
 plot('pricechart',[{name:'EMA20',color:'#f9c876',values:moving(b,20)},{name:'EMA50',color:'#68b4ff',values:moving(b,50)}],b);
 const keys=['ema20','ema50','rsi','macd','macd_signal','bb_upper','bb_lower','atr','adx','support','resistance','change_pct'];
 el('indicatorMap').innerHTML='<table><thead><tr><th>指標</th>'+Object.keys(d.charts).map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+keys.map(k=>'<tr><th>'+esc(k)+'</th>'+Object.values(d.charts).map(v=>'<td>'+(v.metrics?num(v.metrics[k],4):'--')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 function lines(id,keys,names){plot(id,keys.map((k,i)=>({name:names[i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:s.map(x=>x[k])})))}
 lines('equitychart',['equity','balance','free_margin'],['有効証拠金','残高','余力']);lines('pnlchart',['floating','swap'],['含み損益','注文Swap']);lines('lotchart',['buy','sell'],['BUY Lot','SELL Lot']);
 const q=el('decisionFilter').value.toLowerCase();el('decisionHistory').innerHTML=d.decisions.filter(x=>JSON.stringify(x).toLowerCase().includes(q)).map(x=>'<details><summary>'+esc(stamp(x.at)+' '+x.kind+' '+x.signal+' '+Math.round(x.confidence*100)+'%')+'</summary><p>'+esc(x.explanation)+'</p><pre>'+esc(x.metadata)+'</pre></details>').join('');
}
async function refreshResearch(){if(!token)return;try{researchData=await api('research');drawResearch()}catch(e){el('indicatorMap').textContent='データ取得エラー: '+e.message}}
el('frame').onchange=drawResearch;el('decisionFilter').oninput=drawResearch;setInterval(refreshResearch,15000);setTimeout(refreshResearch,1000);
