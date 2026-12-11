const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const elements=new Map();
function el(id){if(!elements.has(id))elements.set(id,{addEventListener(){},style:{},hidden:true,value:'',textContent:'',replaceChildren(){},children:[]});return elements.get(id)}
const sandbox=vm.createContext({el,console,Math,Date,Number,Set,JSON,Array,Infinity});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../fxii/static/research.js'),'utf8')+'\nthis.helpers={cursorAt,tooltipPosition,decisionWindow,decisionPoints,nearestDecision,pointerPoint,priceCursorText,seriesCursorAt,graphFormat,graphCursorText,decisionCursorAt,positionOverviewModel,candleDetailText,decisionCard,tradeBrokerTime,tradeDuration};',sandbox);
const h=sandbox.helpers;
test('cursor snaps to candle but interpolates price, rejects axes and missing bars',()=>{
 const g={bars:[{t:1},{t:2},{t:3}],n:3,w:1100,h:320,lo:.66,hi:.67};
 const p=h.cursorAt({x:592.5,y:162.5},g);
 assert.equal(p.i,1);assert.ok(Math.abs(p.price-.665)<1e-9);assert.equal(p.bar.t,2);
 assert.equal(h.cursorAt({x:50,y:100},g),null);assert.equal(h.cursorAt({x:500,y:10},g),null);
 assert.equal(h.cursorAt({x:500,y:100},{...g,bars:[]}),null);
});
test('cursor tooltip flips near right and bottom edges and clamps',()=>{
 const p=h.tooltipPosition(290,190,300,200,110,50);
 assert.ok(p.left>=4&&p.left+110<=296);assert.ok(p.top>=4&&p.top+50<=196);
 const q=h.tooltipPosition(1,1,300,200,110,50);assert.equal(q.left,13);assert.equal(q.top,13);
});
test('decision windows use real elapsed time and exclude future',()=>{
 const d={as_of:200000,rows:[{at:1},{at:150000},{at:200001}]};
 const w=h.decisionWindow(d,1);assert.equal(w.rows.length,1);assert.equal(w.rows[0].at,150000);
});
test('decision points share real time axis and keep independent lanes',()=>{
 const rows=[{kind:'technical',signal:'BUY',at:0},{kind:'fundamental',signal:'BUY',at:0},{kind:'technical',signal:'CLOSE',at:75}];
 const g=h.decisionPoints(rows,0,100,1100,330);
 assert.equal(g.points[0].x,g.points[1].x);assert.notEqual(g.points[0].y,g.points[1].y);
 assert.equal(g.points[2].x,g.left+.75*(g.right-g.left));
 assert.equal(h.nearestDecision(g.points[2],g.points,1,1).row.signal,'CLOSE');
 assert.equal(h.nearestDecision({x:-100,y:-100},g.points,1,1),null);
});

test('compact price cursor uses bright text, no panel, and pair precision',()=>{
 const t=Date.UTC(2026,11,2,3,0)/1000;
 vm.runInContext('researchData={clock_offset:0}',sandbox);
 assert.equal(h.priceCursorText(t,155.467,'USDJPY'),'2026/12/02 12:00\n155.467');
 assert.equal(h.priceCursorText(t,.66512,'AUDUSD'),'2026/12/02 12:00\n0.66512');
 vm.runInContext('researchData={}',sandbox);
 assert.equal(h.priceCursorText(t,155.467,'USDJPY'),'2026-12-02 03:00 srv\n155.467');
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 const css=fs.readFileSync(path.join(__dirname,'../fxii/static/style.css'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'../fxii/static/research.js'),'utf8');
 assert.ok(html.includes('id="priceCursorLabel"'));assert.ok(html.includes('id="decisionchart"'));
 assert.doesNotMatch(html,/id="chartDetail"/);assert.doesNotMatch(js,/chartDetail/);
 const rule=css.match(/#priceCursorLabel\{([^}]+)\}/)[1];
 for(const property of ['padding:0','border:0','background:transparent','box-shadow:none','color:#ffff80','font-weight:700','text-shadow:'])assert.ok(rule.includes(property));
});

test('all numeric graphs expose actual sampled values, correct units, and gaps',()=>{
 const g={times:[100,160,400],series:[{name:'合計',values:[12,null,-5]}],left:105,right:1080,top:30,bottom:195,elapsed:true,from:100,to:400,maxGap:120,x:i=>105+([100,160,400][i]-100)/300*975};
 assert.equal(h.seriesCursorAt({x:105,y:100},g).values[0].value,12);
 assert.equal(h.seriesCursorAt({x:300,y:100},g).values[0].value,null);
 assert.equal(h.seriesCursorAt({x:690,y:100},g),null);
 assert.equal(h.seriesCursorAt({x:20,y:100},g),null);
 assert.equal(h.graphFormat('totalpnlchart',-12,'USDJPY'),'-12.00円');
 assert.equal(h.graphFormat('resourceChart',43.22),'43.2%');
 assert.equal(h.graphFormat('lotchart',.02),'0.02 Lot');
 assert.equal(h.graphFormat('atrchart',.00123,'AUDUSD'),'0.00123');
 assert.equal(h.graphFormat('totalpnlchart',null),'未取得');
});
test('decision cursor reports time even between actual decision points',()=>{
 assert.equal(h.decisionCursorAt({x:150,y:90},{left:100,right:200,top:30,bottom:300,from:1000,to:2000}),1500);
 assert.equal(h.decisionCursorAt({x:50,y:90},{left:100,right:200,top:30,bottom:300,from:1000,to:2000}),null);
});
test('all canvases have cursor labels and total floating is separate',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 for(const id of ['macdchart','rsichart','atrchart','adxchart','equitychart','totalpnlchart','pnlchart','realizedchart','lotchart','budgetchart','resourceChart']){
  assert.ok(html.includes('id="'+id+'CursorLabel"'));assert.ok(html.includes('id="'+id+'Wrap"'));
 }
 assert.ok(html.includes('id="totalPnlStatus"'));
});

test('cursor shows per-series values and preserves actual timestamp',()=>{
 const g={times:[100,160],series:[{name:'BUY Lot',values:[.02,.03]},{name:'SELL Lot',values:[0,.01]}],left:105,right:1080,top:30,bottom:135,elapsed:false,x:i=>105+975*i};
 const hit=h.seriesCursorAt({x:1080,y:60},g);
 assert.equal(hit.t,160);assert.equal(hit.values[0].value,.03);assert.equal(hit.values[1].value,.01);
 assert.match(h.graphCursorText('lotchart',hit,false,'USDJPY'),/BUY Lot 0\.03 Lot\nSELL Lot 0\.01 Lot/);
});

test('asset groups contain exactly five account and three pair charts, all with cursors',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 const account=html.split('id="accountAssetGroup"')[1].split('id="pairAssetGroup"')[0];
 const pair=html.split('id="pairAssetGroup"')[1].split('data-page="strategy-history"')[0];
 const ids=s=>[...s.matchAll(/<canvas id="([^"]+)"/g)].map(x=>x[1]);
 assert.deepEqual(ids(account),['equitychart','totalpnlchart','totalrealizedchart','totallotchart','budgetchart']);
 assert.deepEqual(ids(pair),['pnlchart','realizedchart','lotchart']);
 for(const id of [...ids(account),...ids(pair)])assert.ok(html.includes('id="'+id+'CursorLabel"'));
 assert.equal(h.graphFormat('totallotchart',.04),'0.04 Lot');
 assert.equal(h.graphFormat('totalrealizedchart',-57),' -57.00円'.trim());
});

test('persistent position overview is above tabs and distinguishes zero from missing and stale',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 assert.ok(html.indexOf('id="positionOverview"')>=0&&html.indexOf('id="positionOverview"')<html.indexOf('id="tabs"'));
 const block=html.split('id="positionOverview"')[1].split('id="tabs"')[0];
 assert.doesNotMatch(block,/data-page=/);
 const data={as_of:100,pairs:['USDJPY','MXNJPY','AUDJPY','AUDUSD'].map(symbol=>({symbol,status:'observed',buy:0,sell:0,floating:0}))};
 data.pairs[3].sell=.02;data.pairs[3].floating=-32;
 let m=h.positionOverviewModel(data,101);assert.equal(m.complete,4);assert.equal(m.total.floating,-32);assert.equal(m.total.sell,.02);
 data.pairs[1].status='unavailable';m=h.positionOverviewModel(data,101);assert.equal(m.complete,3);assert.equal(m.rows[1].floating,null);assert.equal(m.rows[0].floating,0);assert.equal(m.total.floating,null);
 m=h.positionOverviewModel(data,146);assert.equal(m.complete,0);assert.equal(m.asOf,null);
});

test('candle details match selected bar and enabled indicators only',()=>{
 vm.runInContext('researchData={clock_offset:0}',sandbox);
 const t=Date.UTC(2026,11,3,3)/1000,bar={t,o:.6634,c:.6625,h:.664,l:.661};
 const v={ema20:.66321,ema50:.66411,bb_upper:.665,bb_middle:.663,bb_lower:.661,macd:.001,macd_signal:.0005,rsi:48,atr:.002,adx:22};
 const txt=h.candleDetailText(bar,.6622,'AUDUSD',v,{ema:true,macd:true,rsi:true});
 for(const s of ['0.66220','始値 0.66340','終値 0.66250','高値 0.66400','安値 0.66100','EMA20 0.66321','Hist 0.00050','RSI 48.00'])assert.ok(txt.includes(s));
 assert.doesNotMatch(txt,/BB上|ATR |ADX /);
 assert.match(h.candleDetailText(bar,.6622,'AUDUSD',null,{macd:true}),/Hist --/);
});
test('pair cards validate spread quote age and distinguish old AI confidence',()=>{
 const p={as_of:100,pairs:[{symbol:'AUDUSD',status:'observed',buy:0,sell:.02,floating:444,quote:{bid:.662,ask:.6621,spread_pips:1,age_seconds:119},technical:{signal:'HOLD',confidence:.7,at:99}}]};
 assert.equal(h.positionOverviewModel(p,101).rows[3].quote.bid,.662);
 assert.equal(h.positionOverviewModel(p,102).rows[3].quote,null);
 assert.equal(h.positionOverviewModel(p,101).rows[3].technical.confidence,.7);
 assert.equal(h.decisionCard({signal:'BUY',confidence:.65,at:1},7202).stale,true);
 assert.equal(h.decisionCard({signal:'BUY',confidence:2,at:1},2),null);
});
test('trade history tab and two independent tables, pair cards persist',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 for(const s of ['data-tab="trades"','data-page="trades"','id="tradeClosedRows"','id="tradeOrderRows"','id="positionOverviewTotal"','id="tradeSymbol"'])assert.ok(html.includes(s));
 assert.equal(h.tradeDuration(0,90061),'1日 1時間 1分');
 assert.match(h.tradeBrokerTime(100,null),/srv$/);
 assert.match(h.tradeBrokerTime(100,0),/JST推定$/);
});

test('strategy history tab follows assets and charts use actual step values',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 assert.match(html,/data-tab="assets"[^>]*>資産・損益<\/button><button data-tab="strategy-history"/);
 for(const id of ['pnl','return','count','win','dd','activity'])assert.ok(html.includes('id="sh-'+id+'"')&&html.includes('id="sh-'+id+'CursorLabel"'));
 sandbox.window={addEventListener(){}};
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../fxii/static/strategy-history.js'),'utf8')+'\nthis.sh={shAt,shSeries,shDay,SH_IDS,SH_HELP,SH_NAMES,shHelpName,shHelpEvent,shHideHelp};',sandbox);
 const sh=sandbox.sh;
 assert.equal(sh.SH_IDS.length,12);
 const p=[{at:10,value:0},{at:20,value:5},{at:20,value:6},{at:30,value:6}];
 assert.equal(sh.shAt(p,9),null);assert.equal(sh.shAt(p,20).value,6);assert.equal(sh.shAt(p,29).value,6);
 const d={from:0,books:[{strategy:'G_FUND',status:'ok',points:[{at:10,price_pnl:5,hypothetical_net:7}],activity:[]},{strategy:'H_TECH',status:'not_started',points:[]}]};
 assert.equal(sh.shSeries(d,['G_FUND','H_TECH'],'pnl','hypothetical_net')[0].points[0].value,7);
 assert.equal(sh.shSeries(d,['H_TECH'],'pnl','price_pnl').length,0);
 assert.equal(sh.shSeries(d,['G_FUND'],'activity','price_pnl')[0].points.length,0);
 d.books[0].activity=[{date:'2026-12-07',last_at:12345,eligible_hours:0,observed_hours:1,partial_hours:0}];
 assert.equal(sh.shSeries(d,['G_FUND'],'activity','price_pnl')[0].points[0].at,12345);
 assert.equal(sh.shDay('2026-12-07'),Date.UTC(2026,11,6,15)/1000);
});

test('all twelve strategy names have independent hover help in legend and summary',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 const css=fs.readFileSync(path.join(__dirname,'../fxii/static/style.css'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'../fxii/static/strategy-history.js'),'utf8');
 const sh=sandbox.sh;
 assert.equal(Object.keys(sh.SH_HELP).length,12);
 for(let i=0;i<12;i++){
  assert.ok(sh.SH_HELP[sh.SH_IDS[i]].length>20);
  assert.ok(html.includes('id="shSelect'+i+'" aria-label="'));
  assert.ok(html.includes(sh.shHelpName(i)));
 }
 assert.match(js,/shHelpName\(i\)\+'<\/th>/);
 assert.match(html,/id="shHelpTooltip"[^>]*role="tooltip" hidden/);
 assert.match(css,/\.sh-help-tooltip\[hidden\]\{display:none\}/);
 sandbox.window.innerWidth=800;sandbox.window.innerHeight=600;
 const tip=el('shHelpTooltip');tip.offsetWidth=360;tip.offsetHeight=160;
 const attrs={};const target={dataset:{shHelp:'6'},closest(){return this},contains(v){return v===this},setAttribute(k,v){attrs[k]=v},removeAttribute(k){delete attrs[k]},getBoundingClientRect(){return {right:790,top:580}}};
 el('shSelect6').checked=true;
 sh.shHelpEvent({type:'pointerover',target});
 assert.equal(tip.hidden,false);assert.equal(el('shHelpTitle').textContent,'G ファンダメンタル');assert.match(el('shHelpBody').textContent,/4時間先/);
 assert.equal(attrs['aria-describedby'],'shHelpTooltip');assert.ok(parseInt(tip.style.left)+360<=800);assert.ok(parseInt(tip.style.top)+160<=600);
 assert.equal(el('shSelect6').checked,true);
 sh.shHelpEvent({type:'pointerout',target,relatedTarget:null});assert.equal(tip.hidden,true);assert.equal(attrs['aria-describedby'],undefined);
 sh.shHelpEvent({type:'focusin',target});assert.equal(tip.hidden,false);
 sh.shHelpEvent({type:'keydown',key:'Escape',target,preventDefault(){}});assert.equal(tip.hidden,true);
 sh.shHelpEvent({type:'pointerover',pointerType:'touch',target});assert.equal(tip.hidden,true);
 sh.shHelpEvent({type:'click',target});assert.equal(tip.hidden,false);
 sh.shHelpEvent({type:'pointerout',pointerType:'touch',target,relatedTarget:null});assert.equal(tip.hidden,false);sh.shHideHelp();
});

test('tick histogram keeps each candle slot and uses integer counts',()=>{
 const counts=vm.runInContext('[{v:0},{},{v:27},{v:-2},{v:2.5}].map(tickCount)',sandbox);
 assert.deepEqual([...counts],[0,null,27,null,null]);
 assert.equal(h.graphFormat('tickchart',1234),'1,234回');
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 assert.ok(html.indexOf('id="pricechart"')<html.indexOf('id="tickchart"'));
 assert.ok(html.indexOf('id="tickchart"')<html.indexOf('id="macdchart"'));
 assert.ok(html.includes('id="futuresRows"'));
});

test('external panel selects legs and distinguishes absent, stale and zero',()=>{
 const app=fs.readFileSync(path.join(__dirname,'../fxii/static/app.js'),'utf8');
 const rows=vm.runInNewContext(app.slice(app.indexOf('function futuresDataRows'),app.indexOf('function renderFutures'))+';futuresDataRows');
 const sources={JPY:{CME:{day:'2026-12-01',fresh:false,volume:0,oi:100,oi_change:-3}},AUD:{COT:{day:'2026-12-01',fresh:true,net_share:-.12}}};
 const result=rows('AUDJPY',sources);
 assert.equal(result[0][0],'AUD');assert.equal(result[0][2],'未取得');assert.equal(result[0][6],'-12%');
 assert.equal(result[1][1],'2026-12-01（期限切れ）');assert.equal(result[1][2],'0');
 assert.deepEqual(Array.from(rows('USDJPY',sources),r=>r[0]),['JPY']);
 assert.deepEqual(Array.from(rows('AUDUSD',sources),r=>r[0]),['AUD']);
});

test('linked cursor maps real time, server time, candle intervals and missing periods',()=>{
 const x=(g,t,broker=false,offset=0)=>sandbox.linkedX(g,{t,broker},offset);
 const elapsed={elapsed:true,from:100,to:500,left:100,right:900,broker:false};
 assert.equal(x(elapsed,300),500);
 assert.equal(x(elapsed,3900,true,3600),500);
 assert.equal(x(elapsed,3900,true,null),null);
 assert.equal(x(elapsed,99),null);assert.equal(x(elapsed,501),null);
 const candles={times:[3600,7200,18000],x:i=>100+i*400,frame:'H1',broker:true};
 assert.equal(x(candles,3700,false,3600),500);
 assert.equal(x(candles,9000,true,null),500);
 assert.equal(x(candles,10800,true),null);
 assert.equal(x(candles,17999,true),null);
 assert.equal(x(candles,21599,true),900);
 assert.equal(x(candles,21600,true),null);
 assert.equal(x({times:[100],x:()=>100},100),100);
 assert.equal(x({times:[100],x:()=>100},101),null);
});

test('linked vertical lines follow the active graph in the same page and clear together',()=>{
 const chart={hidden:false},assets={hidden:false},history={hidden:false};
 const bind=(id,page,width=1100,height=200)=>{
  const c=el(id);Object.assign(c,{hidden:false,width,height,closest:()=>page,parentElement:{hidden:false,children:[],append(v){this.children.push(v)}}});return c;
 };
 sandbox.document={createElement:()=>({style:{},setAttribute(){}})};
 vm.runInContext('researchData={clock_offset:3600};clearLinkedTime()',sandbox);
 const price=bind('pricechart',chart,1100,320),tick=bind('tickchart',chart),macd=bind('macdchart',chart),decision=bind('decisionchart',chart);
 const equity=bind('equitychart',assets),pnl=bind('pnlchart',assets);
 const sh1=bind('sh-pnl',history),sh2=bind('sh-count',history);
 const candles={times:[3600,7200,10800],x:i=>105+487.5*i,top:30,bottom:175,frame:'H1',broker:true};
 const time={elapsed:true,from:0,to:7200,left:100,right:900,top:20,bottom:175,broker:false};
 for(const id of ['pricechart','tickchart','macdchart'])sandbox.registerLinkedAxis(id,candles);
 for(const id of ['decisionchart','equitychart','pnlchart','sh-pnl','sh-count'])sandbox.registerLinkedAxis(id,time);
 const line=c=>c.parentElement.children[0];
 sandbox.setLinkedTime('pricechart',7200,true);
 assert.equal(line(price),undefined);assert.equal(line(tick).hidden,false);assert.equal(line(macd).hidden,false);
 assert.equal(parseFloat(line(tick).style.left),100*592.5/1100);
 assert.equal(parseFloat(line(decision).style.left),100*500/1100);
 assert.equal(line(equity),undefined);assert.equal(line(sh2),undefined);
 // Reverse direction, different timeline scale, candle containing the time.
 sandbox.setLinkedTime('decisionchart',3700,false);
 assert.equal(line(decision).hidden,true);assert.equal(line(price).hidden,false);
 assert.equal(line(tick).hidden,false);assert.equal(tick.parentElement.children.length,1);
 macd.hidden=true;sandbox.setLinkedTime('pricechart',7200,true);assert.equal(line(macd).hidden,true);
 sandbox.forgetLinkedAxis('tickchart');assert.equal(line(tick).hidden,true);
 sandbox.registerLinkedAxis('tickchart',candles);assert.equal(line(tick).hidden,false);
 sandbox.clearLinkedTime('decisionchart');assert.equal(line(tick).hidden,false);
 sandbox.clearLinkedTime('pricechart');assert.equal(line(tick).hidden,true);assert.equal(line(decision).hidden,true);
 sandbox.setLinkedTime('equitychart',3000,false);assert.equal(line(pnl).hidden,false);assert.equal(line(tick).hidden,true);
 sandbox.clearLinkedTime();assert.equal(line(pnl).hidden,true);
 sandbox.setLinkedTime('sh-pnl',3000,false);assert.equal(line(sh2).hidden,false);assert.equal(line(pnl).hidden,true);
 sandbox.setLinkedTime('sh-pnl',9000,false);assert.equal(line(sh2).hidden,true);
 sandbox.clearLinkedTime();
 const css=fs.readFileSync(path.join(__dirname,'../fxii/static/style.css'),'utf8');
 assert.match(css,/\.linked-chart-cursor\{[^}]*pointer-events:none[^}]*dashed/);
 assert.match(css,/\.linked-chart-cursor\[hidden\]\{display:none\}/);
});

test('resource and network chart cursor markup exists and network units are kbps',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../fxii/static/index.html'),'utf8');
 for(const id of ['resourceChart','networkChart']){assert.ok(html.includes('id="'+id+'CursorLabel"'));assert.ok(html.includes('id="'+id+'Wrap"'))}
 assert.equal(h.graphFormat('networkChart',12.34),'12.3 kbps');
});
