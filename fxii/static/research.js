'use strict';
let researchData=null;
function plot(id,series,bars=[],markers=[],times=[]){
 const c=el(id),ctx=c.getContext('2d'),w=c.width,h=c.height;ctx.clearRect(0,0,w,h);
 const vals=series.flatMap(s=>s.values).concat(bars.flatMap(b=>[b.h,b.l])).filter(Number.isFinite);
 if(!vals.length){ctx.fillStyle='#8d9bb0';ctx.fillText('データ蓄積待ち',20,30);return}
 const lo=Math.min(...vals),hi=Math.max(...vals),range=hi-lo||1,n=Math.max(2,bars.length,...series.map(s=>s.values.length));
 const x=i=>60+i*(w-75)/(n-1),y=v=>h-25-(v-lo)/range*(h-55);
 ctx.font='12px sans-serif';ctx.fillStyle='#9babc0';
 for(let i=0;i<=4;i++){let v=lo+range*i/4;ctx.fillText(v.toFixed(2),3,y(v));ctx.strokeStyle='#35435b';ctx.beginPath();ctx.moveTo(60,y(v));ctx.lineTo(w,y(v));ctx.stroke()}
 bars.forEach((b,i)=>{ctx.strokeStyle=ctx.fillStyle=b.c>=b.o?'#47d6b3':'#ff838a';ctx.beginPath();ctx.moveTo(x(i),y(b.h));ctx.lineTo(x(i),y(b.l));ctx.stroke();ctx.fillRect(x(i)-2,Math.min(y(b.o),y(b.c)),4,Math.max(1,Math.abs(y(b.o)-y(b.c))))});
 series.forEach((s,j)=>{ctx.strokeStyle=ctx.fillStyle=s.color;ctx.fillText(s.name,65+j*160,15);ctx.beginPath();let started=false;s.values.forEach((v,i)=>{if(!Number.isFinite(v)){started=false;return}if(!started){ctx.moveTo(x(i),y(v));started=true}else ctx.lineTo(x(i),y(v))});ctx.stroke()});
 for(const m of markers){
   const i=bars.findIndex((b,i)=>b.t<=m.t&&m.t<(bars[i+1]?.t??b.t+({M5:300,M15:900,H1:3600,H4:14400,D1:86400}[el('frame').value])));
   if(i<0||m.price<lo||m.price>hi)continue;
   ctx.fillStyle=m.kind==='close'?'#f9c876':m.side==='BUY'?'#47d6b3':'#ff838a';ctx.font='bold 16px sans-serif';ctx.fillText(m.kind==='close'?'×':m.side==='BUY'?'▲':'▼',x(i)-6,y(m.price));
 }
 const ts=bars.length?bars.map(b=>b.t):times;
 if(ts.length){ctx.font='11px sans-serif';ctx.fillStyle='#9babc0';for(const i of [...new Set([0,Math.floor((ts.length-1)/2),ts.length-1])]){ctx.textAlign=i===ts.length-1?'right':'left';ctx.fillText(new Date(ts[i]*1000).toISOString().slice(0,16).replace('T',' ')+(bars.length?' srv':' UTC'),x(i),h-5)}ctx.textAlign='left'}
}
function moving(b,n){let v=b[0]?.c||0;return b.map(x=>v+=(x.c-v)*2/(n+1))}
function drawResearch(){if(!researchData)return;const d=researchData,all=d.charts[el('frame').value]?.bars||[],count=Number(el('chartCount').value),b=all.slice(-count),s=d.samples||[];
 const series=[],values=(d.charts[el('frame').value]?.series||[]).slice(-count);
 const line=(key,name,color)=>({name,color,values:values.map(v=>v?.[key]??null)});
 if(el('showEma').checked)series.push(line('ema20','EMA20','#f9c876'),line('ema50','EMA50','#68b4ff'));
 if(el('showBB').checked)series.push(line('bb_upper','BB +2σ','#bd9af5'),line('bb_lower','BB -2σ','#bd9af5'),line('bb_middle','BB middle','#8d9bb0'));
 if(el('showLevels').checked)series.push(line('resistance','Resistance','#ff838a'),line('support','Support','#47d6b3'));
 const markers=(d.markers||[]).flatMap(m=>[{t:m.open_time,price:m.open_price,side:m.side,kind:'open'},{t:m.close_time,price:m.close_price,side:m.side,kind:'close'}]).concat((d.positions||[]).map(p=>({t:p.opened,price:p.price,side:p.side,kind:'open'})));
 plot('pricechart',series,b,markers);
 function sub(id,check,ss){el(id).hidden=!el(check).checked;if(el(check).checked)plot(id,ss,[],[],b.map(x=>x.t))}
 sub('macdchart','showMACD',[line('macd','MACD','#68b4ff'),line('macd_signal','Signal','#f9c876')]);
 sub('rsichart','showRSI',[line('rsi','RSI14','#bd9af5'),{name:'70',color:'#ff838a',values:b.map(()=>70)},{name:'30',color:'#47d6b3',values:b.map(()=>30)}]);
 sub('atrchart','showATR',[line('atr','ATR14','#68b4ff')]);
 sub('adxchart','showADX',[line('adx','ADX14','#f9c876'),{name:'25',color:'#8d9bb0',values:b.map(()=>25)}]);
 plot('realizedchart',['net','pnl','swap'].map((k,i)=>({name:['純損益','為替差損益','注文Swap'][i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:(d.realized||[]).map(r=>r[k])})));
 const keys=['ema20','ema50','rsi','macd','macd_signal','bb_upper','bb_lower','atr','adx','support','resistance','change_pct'];
 el('indicatorMap').innerHTML='<table><thead><tr><th>指標</th>'+Object.keys(d.charts).map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+keys.map(k=>'<tr><th>'+esc(k)+'</th>'+Object.values(d.charts).map(v=>'<td>'+(v.metrics?num(v.metrics[k],4):'--')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 function lines(id,keys,names){plot(id,keys.map((k,i)=>({name:names[i],color:['#68b4ff','#47d6b3','#f9c876'][i],values:s.map(x=>x[k])})),[],[],s.map(x=>x.at))}
 lines('equitychart',['equity','balance','free_margin'],['有効証拠金','残高','余力']);lines('pnlchart',['floating','swap'],['含み損益','注文Swap']);lines('lotchart',['buy','sell'],['BUY Lot','SELL Lot']);
 el('adjustments').innerHTML=(d.adjustments||[]).map(a=>'<div class="entry">'+esc(new Date(a.at*1000).toISOString().slice(0,16)+' srv '+num(a.amount)+' '+a.comment)+'</div>').join('')||'残高調整履歴なし・未取得';
 const q=el('decisionFilter').value.toLowerCase();el('decisionHistory').innerHTML=d.decisions.filter(x=>JSON.stringify(x).toLowerCase().includes(q)).map(x=>'<details><summary>'+esc(stamp(x.at)+' '+x.kind+' '+x.signal+' '+Math.round(x.confidence*100)+'%')+'</summary><p>'+esc(x.explanation)+'</p><pre>'+esc(x.metadata)+'</pre></details>').join('');
}
async function refreshResearch(){if(!token)return;try{researchData=await api('research?days='+encodeURIComponent(el('assetRange').value));drawResearch()}catch(e){el('indicatorMap').textContent='データ取得エラー: '+e.message}}
el('frame').onchange=drawResearch;el('decisionFilter').oninput=drawResearch;setInterval(refreshResearch,15000);setTimeout(refreshResearch,1000);

for(const id of ['showEma','showBB','showLevels','showMACD','showRSI','showATR','showADX','chartCount'])el(id).onchange=drawResearch;
el('exportDecisions').onclick=()=>{if(!researchData)return;const q=v=>'"'+String(v??'').replace(/"/g,'""')+'"';const rows=[['at','kind','signal','confidence','explanation','metadata'],...researchData.decisions.map(x=>[stamp(x.at),x.kind,x.signal,x.confidence,x.explanation,x.metadata])];const blob=new Blob(['\ufeff'+rows.map(r=>r.map(v=>q(/^[=+@-]/.test(String(v))?"'"+v:v)).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='fxii-decisions.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};

el('assetRange').onchange=refreshResearch;
el('tabs').addEventListener('click',e=>{const tab=e.target.dataset.tab;if(!tab)return;document.querySelectorAll('[data-page]').forEach(p=>p.hidden=p.dataset.page!==tab);document.querySelectorAll('[data-tab]').forEach(p=>p.setAttribute('aria-pressed',String(p.dataset.tab===tab)));drawResearch()});
