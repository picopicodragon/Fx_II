'use strict';
let token='';let current=null;let editing=false;
const el=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[c]));
const num=(x,n=2)=>x!==null&&x!==undefined&&Number.isFinite(Number(x))?Number(x).toLocaleString('ja-JP',{maximumFractionDigits:n,minimumFractionDigits:n}):'--';
const stamp=s=>new Date(s*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
function notice(s){el('toast').textContent=s;el('toast').style.display='block';clearTimeout(notice.timeout);notice.timeout=setTimeout(()=>el('toast').style.display='none',6500)}
async function api(path,method='GET',body=null){let r=await fetch('/api/'+path,{method,signal:AbortSignal.timeout(method==='GET'?20000:90000),headers:{'X-FXII-Token':token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined,cache:'no-store'});let j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));return j}
function signal(kind,id){let d=(current.recent_decisions||[]).find(x=>x.kind===kind);let node=el(id);node.className='signal';if(!d){node.textContent='未実施';el(id+'Reason').textContent='最新の判断はまだありません';return}node.classList.add(d.signal.toLowerCase());node.textContent=d.signal+' · '+Math.round(d.confidence*100)+'%';el(id+'Reason').textContent=d.explanation+' / '+stamp(d.at)}
function render(s){current=s;if(el('deploymentRevision'))el('deploymentRevision').textContent='配置コミット: '+(s.deployment_revision||'未取得');el('clock').textContent=new Date().toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'});let m=s.mt4;let ok=m&&m.age_seconds<=35&&m.quote_age_seconds<=120&&!s.bridge_error;
 // Portfolio renderer owns the three-pair connection badge.
 el('equity').textContent=m?num(m.equity)+' '+esc(m.currency):'--';el('balance').textContent=m?'残高 '+num(m.balance)+' / 余力 '+num(m.free_margin):s.bridge_error||'EAを起動してください';
 // Selected quote is rendered only from the matching pair response.
 el('spend').textContent='¥'+num(s.api_estimated_spend_jpy);el('budget').textContent='当アプリ推計値 / 上限 ¥'+num(s.api_budget_jpy,0);
 // Dedicated demo mode is rendered from the portfolio endpoint, not legacy auto_trade.
 // Selected swap is rendered from the pair response.
 el('toggleAuto').textContent='観測モード：注文不可';for(const id of ['toggleAuto','buyBtn','sellBtn','auto_manage_positions'])el(id).disabled=true;
 const selected=el('pairSelect').value;signal(selected==='USDJPY'?'technical':'technical:'+selected,'technical');signal(selected==='USDJPY'?'fundamental':'fundamental:'+selected,'fundamental');
 el('news').innerHTML=(s.news||[]).length?s.news.slice(0,9).map(n=>`<div class="newsitem"><a target="_blank" rel="noopener noreferrer" href="${esc(n.url)}">${esc(n.title)}</a><small>${esc(n.source)} · ${stamp(n.at)}</small></div>`).join(''):'<p class="muted">ニュースはまだ取得されていません</p>';
 el('events').innerHTML=(s.recent_events||[]).map(n=>`<div class="entry"><span>${stamp(n.at)}</span><b>${esc(n.level)} · ${esc(n.message)}</b></div>`).join('');
 el('pending').hidden=!s.pending;el('resolve').classList.toggle('hidden',!s.pending);
 if(s.pending)el('pending').textContent='未応答の注文 #'+s.pending.id+' ('+s.pending.kind+'). MT4の履歴を確認するまで、新規注文は停止します。';
 if(!editing){for(let id of ['monthly_api_budget_jpy','risk_per_trade_pct','max_spread_pips','min_confidence','daily_loss_limit_pct','max_drawdown_pct','monitor_seconds','min_minutes_between_trades','ai_cooldown_minutes','swing_days'])el(id).value=s.settings[id];el('auto_manage_positions').checked=s.settings.auto_manage_positions}
}
async function refresh(){try{render(await api('status'))}catch(e){notice('状態取得エラー: '+e.message)}}
async function submit(path,body){try{let r=await api(path,'POST',body);notice('完了: '+JSON.stringify(r).slice(0,250));await refresh()}catch(e){notice('処理できませんでした: '+e.message)}}
async function initialize(){try{let r=await fetch('/api/bootstrap',{cache:'no-store'});token=(await r.json()).token;if(!token)throw Error('UI token unavailable');void refreshAll();void refreshStrategies();void streamLoop();setInterval(()=>{if(!streamHealthy)void refreshAll()},15000)}catch(e){notice('起動失敗: '+e.message)}}
el('toggleAuto').onclick=()=>{if(!current)return;let next=!current.settings.auto_trade;if(next&&!confirm('デモ口座での自動新規注文を再開しますか？'))return;submit('settings',{auto_trade:next})};
el('buyBtn').onclick=()=>{if(confirm('USDJPYを成行BUYで新規注文します。損切りとロットはシステムが計算します。続行しますか？'))submit('manual',{kind:'BUY',confirmation:'BUY'})};
el('sellBtn').onclick=()=>{if(confirm('USDJPYを成行SELLで新規注文します。損切りとロットはシステムが計算します。続行しますか？'))submit('manual',{kind:'SELL',confirmation:'SELL'})};
el('positions').addEventListener('click',e=>{if(!e.target.classList.contains('close'))return;const ticket=Number(e.target.dataset.ticket);if(confirm('Fx_II ticket '+ticket+' を成行決済しますか？'))submit('manual',{kind:'CLOSE',ticket,confirmation:'CLOSE '+ticket})});
el('techNow').onclick=()=>{if(confirm('OpenAI APIを使って追加のテクニカル判断を実施します。注文は出しません。'))submit('analyze',{kind:'technical',symbol:el('pairSelect').value})};
el('fundNow').onclick=()=>{if(confirm('ニュースを取得してOpenAI APIで追加の判断を行います。注文は出しません。'))submit('analyze',{kind:'fundamental'})};
el('settingsForm').addEventListener('focusin',()=>editing=true);
el('settingsForm').onsubmit=e=>{e.preventDefault();let patch={};for(let id of ['monthly_api_budget_jpy','risk_per_trade_pct','max_spread_pips','min_confidence','daily_loss_limit_pct','max_drawdown_pct','monitor_seconds','min_minutes_between_trades','ai_cooldown_minutes','swing_days'])patch[id]=Number(el(id).value);patch.auto_manage_positions=el('auto_manage_positions').checked;editing=false;submit('settings',patch)};
el('resolve').onclick=()=>{if(confirm('MT4の「取引」と「口座履歴」で該当注文の約定有無を照合しましたか？')&&prompt('解除する場合 I VERIFIED MT4 HISTORY と入力してください')==='I VERIFIED MT4 HISTORY')submit('resolve',{confirmation:'I VERIFIED MT4 HISTORY'})};
window.addEventListener('load',initialize,{once:true});
window.addEventListener('load',()=>setInterval(checkPositionOverviewAge,5000),{once:true});

async function refreshPortfolio(){
 try{
  const p=await api('portfolio');
  renderPositionOverview(p.position_overview);
  const modes={open:'通常取引予定',closing:'終了前',reopen:'再開直後',preopen:'再開準備',weekend:'週末休場予定',maintenance:'定期保守予定',special_closed:'特別休場',unknown:'不明'};el('marketStatus').textContent='市場: '+(modes[p.market_mode]||'不明');
  const selectedSymbol=el('pairSelect').value;const related=(p.classified_news||[]).filter(n=>n.currencies.some(c=>c==='USD'||c===selectedSymbol.slice(0,3)||c===selectedSymbol.slice(3)));el('news').innerHTML=related.length?related.slice(0,12).map(n=>'<div class="newsitem"><a target="_blank" rel="noopener noreferrer" href="'+esc(n.url)+'">'+esc(n.title)+'</a><small>'+esc(n.source)+' / '+stamp(n.at)+'</small></div>').join(''):'<p>関連ニュース未取得</p>';
  el('calendarStatus').textContent=(p.calendar?.stale?'カレンダー未取得・古い: ':'BLS発表予定: ')+(p.calendar?.events||[]).map(e=>stamp(e.at)+' '+e.title).join(' ｜ ')+(p.calendar?.source==='operator_supplied_BLS_ICS'?' / ローカル公式ICS（提供元・更新日時は手動確認）':'')+(p.calendar?.error?' / '+p.calendar.error+(p.calendar.http_status?' HTTP '+p.calendar.http_status:''):'');
  const sh=p.shadow||{};if(document.activeElement!==el('virtualCapital'))el('virtualCapital').value=sh.capital||150000;el('shadowStatus').textContent=(sh.blocked||'')+' '+(sh.comparison||[]).map(r=>'元本 '+num(r.capital,0)+'円 / 仮想資産 '+num(r.equity,0)+'円: '+Object.entries(r.pairs).map(([s,x])=>s+' '+(x.blocked?riskReason(x.blocked):num(x.lots,2)+' Lot / 損失予定 '+num(x.planned_loss_jpy,0)+'円')).join(' ｜ ')).join(' / ');
  el('paperStatus').textContent=(p.paper_enabled?'仮想新規売買 有効':'仮想新規売買 停止')+' / 決済済 '+(p.paper?.closed_count??0)+'件 / 為替損益 '+num(p.paper?.realized_price_pnl_jpy??0,0)+'円（スワップ・手数料未反映） / '+(p.paper_block||'')+' / 保有 '+(p.paper?.positions||[]).filter(x=>x.closed==null).map(x=>x.symbol+' '+x.side+' '+x.lots+' Lot').join('、');
  const de=p.demo_preflight||{};el('automode').textContent=de.execution_enabled?'デモ自動発注許可':'デモ自動発注停止';el('automode').style.color=de.execution_enabled?'#47d6b3':'#f9c876';el('demoPreflight').textContent=(de.executor?.connected?'Executor '+de.executor.version+' 接続正常':'Executor 未接続')+' / '+(de.execution_enabled?(de.ranking_policy==='price_only_trial'?'デモ為替試験許可（Swap不明）':de.ranking_policy==='manual_swap_trial'?'手入力Swap試験許可（実付与未検証）':'デモAI自動発注許可'):'MT4注文禁止');el('demoAutoOn').disabled=!(de.process_opt_in&&de.executor?.version===de.required_version&&de.executor?.enabled&&de.executor?.trade_allowed&&!de.execution_enabled);el('demoPriceOn').disabled=el('demoAutoOn').disabled;el('demoManualOn').disabled=el('demoAutoOn').disabled||!de.manual_swap_ready;el('swapRefExpiry').textContent=de.manual_swap_expires_at_jst?'有効期限（登録から48時間、この時刻から失効） '+de.manual_swap_expires_at_jst.replace('T',' ').replace('+09:00',' JST'):'有効な登録なし（登録から48時間）';el('swapRefWarning').textContent=de.manual_swap_ready?'手入力Swap有効（'+de.manual_swap_date+' / '+(de.manual_swap_basis==='confirmed_daily'?'1日分確認':'1日仮定')+'）':'手入力Swap未登録・期限切れ・日数不明：加重発注不可';el('demoAutoDetail').textContent=((de.blocked||'').replace('First execution acknowledged; review before further entries','初回約定済み：追加発注前の確認が必要').replace(/Order attempt cooldown; (\d+) min remaining/,'注文試行間隔制限：残り$1分').replace('Order attempt cooldown:','注文試行間隔制限：'))+' / '+(de.orders||[]).slice(0,3).map(x=>x.id+' '+x.symbol+' '+x.status).join(' ｜ ');const rank=de.ranking||{};el('demoRank').textContent=rank.at?('最終候補評価 '+new Date(rank.at*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'})+' JST\n'+(rank.candidates||[]).map((x,i)=>(i+1)+'. '+x.symbol+' '+x.side+' '+x.lots+'Lot / 推定損益 ¥'+(x.expected_jpy===null?'不明':num(x.expected_jpy))+' / '+x.days+'日Swap ¥'+(x.swap_jpy===null?'不明':num(x.swap_jpy))+' / '+(x.ranking_policy==='price_only_trial'?'為替スコア':x.ranking_policy==='manual_swap_trial'?'手入力Swap加重スコア':'加重スコア')+' ¥'+num(x.score_jpy)+(x.operator_reference?' / '+x.operator_reference.date+' '+(x.operator_reference.basis==='confirmed_daily'?'1日確認':'1日仮定')+' / 実付与未検証':'')).join('\n')+'\n'+(rank.excluded||[]).join('\n')):'候補評価待ち';
  el('comparisonStatus').textContent=(p.comparison_enabled?'比較運用 有効':'比較運用 停止')+' ｜ '+(p.comparison?.books||[]).map(b=>b.book+' / 資産 '+(b.equity_price_only==null?'未取得':num(b.equity_price_only,0)+'円')+' / 保有 '+b.positions.length+' / 決済 '+b.closed_count).join(' ｜ ');
  el('marginStatus').textContent=Object.entries(p.broker_evidence||{}).map(([s,x])=>s+' '+(x.ready?'証拠金 '+num(x.margin_per_lot_jpy,0)+'円/lot':x.reason)).join(' ｜ ');
  const res=p.resources||{};el('resourceStatus').textContent=res.at?'機器: CPU '+num(res.cpu_pct,1)+'% / RAM '+num(res.ram_pct,1)+'% / Disk '+num(res.disk_pct,1)+'% / CPU温度 '+(res.cpu_temp_c==null?'未取得':num(res.cpu_temp_c,1)+'℃')+' / SSD温度 '+(res.ssd_temp_c==null?'未取得':num(res.ssd_temp_c,1)+'℃')+' / Python '+num(res.process_ram_bytes/1048576,0)+'MB / MT4 '+(res.processes?.MT4==null?'未取得':num(res.processes.MT4/1048576,0)+'MB')+' / Browser '+(res.processes?.Browser==null?'未取得':num(res.processes.Browser/1048576,0)+'MB')+' / '+stamp(res.at):'機器監視: 取得待ち';
  el('sourceStatus').textContent=(p.news_sources||[]).map(x=>x.host+' '+(x.errors.length?'取得異常':x.success?'取得 '+stamp(x.success):'待機')+' '+x.count+'件').join(' ｜ ');
  el('connection').textContent=p.pairs.length+'通貨観測 '+p.pairs.filter(x=>x.ready).length+'/'+p.pairs.length;el('connection').className='pill'+(p.pairs.every(x=>x.ready)?' connected':'');
  el('portfolioView').innerHTML=p.pairs.map(x=>{
   const q=x.quote||{},c=x.official_swap||{},h=x.frames.H1||{};
   return '<div class="entry"><b>'+esc(x.symbol)+'</b> '+(x.ready?'観測正常':'確認待ち')+' ｜ Bid/Ask '+num(q.bid,3)+' / '+num(q.ask,3)+' ｜ Spread '+num(q.spread_pips)+' pips<br>契約 '+num(q.contract_size,0)+' ｜ Tick Value '+num(q.tick_value)+' ｜ 予定リスク '+num(x.risk_pct_plan,1)+'%（未適用）<br>公式Swap参考 1Lot BUY '+num(c.official_buy_jpy_per_lot)+' / SELL '+num(c.official_sell_jpy_per_lot)+' 円（付与未検証） '+esc(c.status||'UNAVAILABLE')+' ｜ H1 RSI '+num(h.rsi)+' ｜ 足 '+Object.keys(x.frames).length+'/5<br>Fund '+esc(x.fundamental?x.fundamental.signal+' '+Math.round(x.fundamental.confidence*100)+'%':'未分析')+' ｜ Tech '+esc(x.technical?x.technical.signal+' '+Math.round(x.technical.confidence*100)+'%':'未分析')+' ｜ 再評価 '+esc((x.review_reasons||[]).join(' / '))+' ｜ 待機 '+(x.pending_triggers||[]).length+'<br>保有 '+(Array.isArray(x.positions)?x.positions.length:'未取得')+'件 ｜ 実現純損益 '+num(x.performance?.net)+'円<br>'+esc(x.error||'')+(x.swap_diagnostic?.audit_blocked?' ｜ Swap監査中：新規評価制限':'')+' ｜ Tick経過 '+num(x.quote_age_seconds,0)+'秒</div>';
  }).join('');
 }catch(e){renderPositionOverview(null,'取得失敗');el('automode').textContent='デモ稼働状態不明';el('automode').style.color='#f9c876';el('connection').textContent='観測取得失敗';el('connection').className='pill';el('portfolioView').textContent='観測取得エラー: '+e.message}
}


function renderPairDetails(d){
 const symbol=el('pairSelect').value;if(d.symbol!==symbol)return;
 el('chartTitle').textContent=symbol+' チャート / 指標マップ';
 el('signalTitle').textContent=symbol+' 売買判断';el('monitorTitle').textContent=symbol+' 監視・スワップ見込み';
 el('positionTitle').textContent=symbol+' Fx_II ポジション';el('performanceTitle').textContent=symbol+' フォワードテスト実績';
 el('assetPairTitle').textContent=symbol+' 通貨別損益';
 const q=d.pair_quote||{};
 // Quote and spread are owned by the portfolio snapshot renderer.
 el('pairStatus').textContent=d.feed_ready?'選択通貨の相場取得中':'選択通貨のデータ未取得・古い';
 const cv=d.official_swap||{};el('swaps').textContent=cv.official_buy_jpy_per_lot!=null?'公式Swap参考 1Lot '+num(cv.official_buy_jpy_per_lot)+' / '+num(cv.official_sell_jpy_per_lot)+' 円（付与未検証）':'公式Swap 取得待ち・監査中';
 const ps=d.positions;
 el('positions').innerHTML=Array.isArray(ps)?(ps.length?ps.map(p=>'<tr><td>'+Number(p.ticket)+'</td><td>'+esc(p.side)+'</td><td>'+num(p.lots,2)+'</td><td>'+num(p.price,3)+'</td><td>'+num(p.sl,3)+' / '+num(p.tp,3)+'</td><td>'+num(p.pnl+p.swap)+'</td><td>観測のみ</td></tr>').join(''):'<tr><td colspan="7">保有なし</td></tr>'):'<tr><td colspan="7">ポジション情報未取得</td></tr>';
 const perf=d.pair_performance;
 const desc=perf?'取得済み決済 '+perf.total+'件 · 勝率 '+num(perf.win_rate_pct,1)+'% · 実現純損益 '+num(perf.net)+'円 · 注文Swap '+num(perf.swap)+'円':'決済履歴未取得';
 el('performance').textContent=desc;el('pairAssetSummary').textContent=desc;
 el('pairAssetStatus').textContent='通貨別観測開始以降。履歴取得範囲に依存。残高直接付与スワップは未照合。'+(d.history_at?' 履歴最終取得 '+stamp(d.history_at):' 履歴未取得');
 el('closedtrades').innerHTML=(d.pair_trades||[]).map(t=>'<tr><td>'+esc(chartTime(t.close_time,true))+'</td><td>'+Number(t.ticket)+'</td><td>'+esc(t.side)+'</td><td>'+num(t.lots,2)+'</td><td>'+num(t.pnl)+'</td><td>'+num(t.swap)+'</td><td>'+num(t.net)+'</td></tr>').join('')||'<tr><td colspan="7">'+(perf?'取得範囲内の決済なし':'決済履歴未取得')+'</td></tr>';
}

async function refreshLine(){
 if(!token)return;
 try{const s=await api('line');el('lineTest').disabled=true;
 el('lineStatus').textContent=(s.configured?'環境変数設定済み':'無効: '+s.error)+' ｜ 通常/警告 本日 '+s.daily_used+'/'+s.daily_limit+' ｜ テスト '+s.test_used+'/'+s.test_limit+' ｜ 今月 '+s.monthly_used+'/'+s.monthly_limit+' ｜ 待機 '+(s.counts.pending||0)+' ｜ Gmail代替 '+(s.counts.gmail_accepted||0)+' ｜ 結果不明 '+(s.counts.gmail_unknown||0)+' ｜ 受理 '+(s.counts.accepted||0)+' ｜ 失敗 '+(s.counts.failed||0)+' ｜ 期限切れ '+(s.counts.expired||0)+(s.last?' ｜ 最終 '+s.last.status+' '+s.last.detail:'');
 const p=s.provider||{};el('lineQuota').textContent='LINE側: '+(p.kind==='limited'?num(p.used,0)+' / '+num(p.limit,0)+'通、残り目安 '+num(p.remaining,0)+'通':p.kind==='none'?'上限目安なし（Fx_II上限適用）':'未取得')+' ｜ '+(p.at?'取得 '+stamp(p.at):'取得待ち')+' ｜ '+(p.blocked||'送信枠確認済み')+' ｜ 重要警告予約 '+s.warning_reserve+'通（総枠内）';
 }catch(e){el('lineStatus').textContent='通知状態取得エラー';}
}
let lineTesting=false;
el('lineTest').onclick=async()=>{if(lineTesting||!confirm('登録済みのLINEユーザーへテスト通知を送信しますか？'))return;lineTesting=true;el('lineTest').disabled=true;el('lineTestResult').textContent='LINE APIへ送信中...';try{const r=await api('line/test','POST',{});el('lineTestResult').textContent=r.status+' : '+r.detail;}catch(e){el('lineTestResult').textContent='テスト失敗: '+e.message;}finally{lineTesting=false;await refreshLine();}};
let refreshing=false,refreshAgain=false,streamHealthy=false;
async function refreshAll(){
 if(refreshing){refreshAgain=true;return;}refreshing=true;
 try{do{refreshAgain=false;await refresh();await refreshPortfolio();await refreshResearch();await refreshLine();await refreshGmail();if(!document.querySelector('[data-page="trades"]').hidden)void refreshTradeHistory(false);if(!document.querySelector('[data-page="journal"]').hidden&&!journalBefore)await refreshJournal();}while(refreshAgain);}
 finally{refreshing=false;}
}
let lastPush=0;
async function streamLoop(){
 while(true){
  const controller=new AbortController();
  let watchdog;
  try{
   const r=await fetch('/api/stream',{headers:{'X-FXII-Token':token},cache:'no-store',signal:controller.signal});
   if(!r.ok||!r.body)throw Error('SSE unavailable');
   const reader=r.body.getReader(),decoder=new TextDecoder();let buf='';
   lastPush=Date.now();watchdog=setInterval(()=>{if(Date.now()-lastPush>35000)controller.abort()},5000);
   while(true){
    const x=await reader.read();if(x.done)break;
    buf+=decoder.decode(x.value,{stream:true});
    let i;while((i=buf.indexOf('\n\n'))>=0){
     const event=buf.slice(0,i);buf=buf.slice(i+2);lastPush=Date.now();
     if(event.startsWith('event: refresh')){streamHealthy=true;el('pushStatus').textContent='SSE 接続中';void refreshAll();}
     else{streamHealthy=false;el('pushStatus').textContent='SSE データ取得異常 / 予備取得';void refreshAll();}
    }
   }
  }catch(e){}finally{clearInterval(watchdog);controller.abort();}
  streamHealthy=false;el('pushStatus').textContent='SSE 切断 / 予備取得・再接続中';void refreshAll();
  await new Promise(r=>setTimeout(r,3000));
 }
}
async function refreshGmail(){
 try{const g=await api('gmail');el('gmailTest').disabled=!g.configured;el('gmailStatus').textContent=(g.configured?'設定済み':'無効・未設定')+' ｜ 本日 '+g.daily+'通 ｜ 今月 '+g.monthly+'通（Fx_II通数上限なし） ｜ 通常 '+g.digest_minutes+'分集約 ｜ 待機 '+(g.queue?.pending||0)+' ｜ 失敗 '+(g.queue?.failed||0)+' ｜ 未設定による未送信 '+(g.queue?.unconfigured||0)+' ｜ 結果不明 '+(g.queue?.unknown||0)+' ｜ '+(g.backoff_seconds?'送信障害待機 '+Math.ceil(g.backoff_seconds/60)+'分 ｜ ':'')+(g.last_at?fullJst(g.last_at)+' ｜ ':'')+(g.last||'未送信');}
 catch(e){el('gmailStatus').textContent='Gmail 状態取得失敗';}
}
el('gmailTest').onclick=async()=>{if(!confirm('Gmailへテスト送信しますか？'))return;el('gmailTest').disabled=true;try{const g=await api('gmail/test','POST',{});el('gmailResult').textContent=g.status+' : '+g.detail;}catch(e){el('gmailResult').textContent=e.message;}finally{el('gmailTest').disabled=false;await refreshGmail();}};


el('saveCapital').onclick=()=>submit('settings',{virtual_capital_jpy:Number(el('virtualCapital').value)});
el('shadowBaseline').onclick=()=>{if(confirm('現在のデモ口座を仮想資金の初回基準に設定します。注文は発行しません。'))submit('shadow/baseline',{})};
async function resourceHistory(){try{const d=await api('resources');plot('resourceChart',[['cpu_pct','CPU','#47d6b3'],['ram_pct','RAM','#f9c876'],['disk_pct','Disk','#82aaff']].map(([key,name,color])=>({name,color,values:d.samples.map(r=>r[key])})),[],[],d.samples.map(r=>r.at),false,{elapsed:true,maxGap:180});const n=d.samples.at(-1)||{};if(el('networkDetail'))el('networkDetail').textContent='PC全体（Fx_II専用ではない）送信 '+(n.network_tx_bps==null?'未取得':num(n.network_tx_bps/1000,1)+' kbps')+' / 受信 '+(n.network_rx_bps==null?'未取得':num(n.network_rx_bps/1000,1)+' kbps');try{if(el('networkChart'))plot('networkChart',[['network_tx_bps','送信','#47d6b3'],['network_rx_bps','受信','#82aaff']].map(([key,name,color])=>({name,color,values:d.samples.map(r=>r[key]==null?null:r[key]/1000)})),[],[],d.samples.map(r=>r.at),false,{elapsed:true,maxGap:180})}catch(e){if(el('networkDetail'))el('networkDetail').textContent+=' / グラフ描画失敗: '+e.message}el('resourceDetail').textContent='CPU 緑 / RAM 黄 / Disk 青 ｜ '+d.samples.length+'件（1分間隔）';if(el('networkDetail')&&d.traffic)el('networkDetail').textContent+=' / PC全体の観測区間累積 '+Object.entries(d.traffic.periods).map(([k,v])=>k+' '+num((v.tx_bytes+v.rx_bytes)/1048576,1)+' MB ('+num(v.covered_seconds/3600,1)+'h)').join(' / ')+' / ETW: '+(d.etw?.status||'未計測')+(d.etw?.groups?.length?' / TCP計測 '+d.etw.groups.length+'組（PID・IP）':'')}catch(e){plot('resourceChart',[]);el('resourceDetail').textContent='履歴取得失敗'}}
window.addEventListener('load',()=>{setInterval(()=>{if(token)void resourceHistory()},60000)});

el('paperOn').onclick=()=>{if(confirm('仮想売買のみ開始します。MT4へ注文は発行しません。'))submit('execution/paper-mode',{enabled:true,confirmation:'PAPER ONLY'})};
el('paperOff').onclick=()=>submit('execution/paper-mode',{enabled:false,confirmation:'PAPER ONLY'});

function riskReason(s){return ({'Fresh aligned decisions required':'方向一致・信頼度・鮮度の条件未成立','HOLD: no entry':'見送り判断','Advisory leverage not yet available':'AI推奨倍率未取得','Below minimum lot; no rounding up':'最小ロット未満','No new position preview in current state':'新規売買不可の市場状態','Incomplete portfolio evidence':'全通貨データ未取得','Existing positions: preview only after flat baseline':'保有ポジションあり'}[s]||s)}

el('comparisonOn').onclick=()=>{if(confirm('独立仮想比較のみ開始します。MT4注文は発行しません。'))submit('execution/comparison-mode',{enabled:true,confirmation:'COMPARISON PAPER ONLY'})};
el('comparisonOff').onclick=()=>submit('execution/comparison-mode',{enabled:false,confirmation:'COMPARISON PAPER ONLY'});

el('stopAll').onclick=()=>{if(confirm('全仮想新規売買を停止します。既存の仮想ポジションのSL/TP監視は継続します。'))submit('execution/stop-all',{})};

el('demoAutoOn').onclick=()=>{if(confirm('楽天デモ口座限定。期待損益・スワップ加重で最大1ポジションを発注します。信頼度下限65%、予定損失上限1.5%（MXN1%）。設定値が厳しい場合はそちらを優先します。開始しますか？'))submit('execution/demo-auto',{enabled:true,confirmation:'RAKUTEN DEMO AUTO'})};el('demoAutoOff').onclick=()=>submit('execution/demo-auto',{enabled:false});

const swapRefSymbols=['USDJPY','MXNJPY','AUDJPY','AUDUSD'];
el('swapRefDate').value=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
for(const s of swapRefSymbols){
 const row=document.createElement('div');row.className='entry';
 row.append(document.createTextNode(s+'（'+(s==='AUDUSD'?'USD':'JPY')+'） '));
 for(const side of ['buy','sell']){
  const label=document.createElement('label');label.textContent=side==='buy'?'買い ':' 売り ';
  const input=document.createElement('input');input.id='swapRef_'+s+'_'+side;input.type='text';input.inputMode='decimal';input.maxLength=10;label.append(input);row.append(label);
 }
 el('swapRefInputs').append(row);
}
function showSwapRef(data){
 const ref=data.reference,draft=ref||data.draft;
 const basis=v=>v==='confirmed_daily'?'1日分確認':v==='assume_daily'?'1日仮定':'付与日数不明';
 el('swapRefStatus').textContent=ref?'登録済み '+ref.date+' JST / '+basis(ref.basis)+' / 実付与未検証':draft?'前回値 '+draft.date+' を下書きに読込（未登録・発注不可）':'有効な登録なし';
 el('swapRefDate').value=data.current_date||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 el('swapRefBasis').value=ref?.basis||'unknown';
 for(const s of swapRefSymbols)for(const side of ['buy','sell'])el('swapRef_'+s+'_'+side).value=draft?.pairs?.[s]?.[side]??'';
 const lines=['登録日数（直近30暦日） '+(data.history_days??0)];
 for(const n of ['7','30']){
  const a=data.averages?.[n];if(!a)continue;
  lines.push(n+'日平均（1日分確認済み '+a.count+'件のみ）');
  for(const s of swapRefSymbols)if(a.pairs[s])lines.push(s+' 買 '+num(a.pairs[s].buy)+' / 売 '+num(a.pairs[s].sell));
 }
 if(data.previous){lines.push('前回 '+data.previous.date+' との差（1日基準の登録のみ）');
  for(const s of swapRefSymbols){const x=data.changes?.[s];if(x)lines.push(s+' '+['buy','sell'].map(k=>num(x[k].delta)+(x[k].percent===null?'（率不明）':'（'+num(x[k].percent)+'%）')).join(' / ')+(x.buy.confirmed_basis?'':' 仮定含む'));}
 }
 el('swapRefHistory').textContent=lines.join('\n');
 el('swapRefResult').textContent='';
}
el('swapRefLoad').onclick=async()=>{try{showSwapRef(await api('swap-reference'))}catch(e){el('swapRefStatus').textContent=e.message}};
el('swapRefSave').onclick=async()=>{try{const pairs=Object.fromEntries(swapRefSymbols.map(s=>[s,Object.fromEntries(['buy','sell'].map(side=>[side,el('swapRef_'+s+'_'+side).value.trim()]))]));showSwapRef(await api('swap-reference','POST',{date:el('swapRefDate').value,basis:el('swapRefBasis').value,pairs}));await refreshPortfolio()}catch(e){el('swapRefStatus').textContent=e.message}};
el('swapRefClear').onclick=async()=>{try{showSwapRef(await api('swap-reference','POST',{clear:true}));await refreshPortfolio()}catch(e){el('swapRefStatus').textContent=e.message}};
el('swapRefPreview').onclick=async()=>{try{
 const x=await api('swap-reference/preview');
 el('swapRefResult').textContent=(x.ranking_basis==='daily_assumption'?'通常1日仮定・加重順位':'為替損益のみ・Swap不明')+' / 発注なし\n'+x.candidates.map((r,i)=>(i+1)+'. '+r.symbol+' '+r.side+' '+r.lots+'Lot / 為替 ¥'+num(r.fx_scenario_jpy)+' / 表示額1回仮定 ¥'+(r.single_rollover_scenario_jpy??'不明')+' / 期間Swap '+(r.swap_jpy===null?'不明':'¥'+num(r.swap_jpy))+' / スコア ¥'+num(r.score_jpy)).concat(x.excluded).join('\n');
 }catch(e){el('swapRefResult').textContent=e.message}};

el('demoPriceOn').onclick=()=>{if(confirm('楽天デモ口座限定・単一ポジションの為替損益検証です。Swapは不明のまま順位に含めません（費用が発生しない意味ではありません）。実付与の証拠を保存します。既存リスク上限と各約定後停止・決済確認を維持します。開始しますか？'))submit('execution/demo-auto',{enabled:true,confirmation:'RAKUTEN DEMO PRICE ONLY TRIAL'})};
el('demoReview').onclick=async()=>{try{const d=await api('execution/demo');const o=(d.orders||[]).find(x=>x.status==='acknowledged'&&x.action==='OPEN'&&!x.reviewed);if(!o)throw Error('対象注文なし');const body={order_id:o.id,ticket:o.ticket,confirmation:'PREVIEW CLOSED DEMO'};const x=await api('execution/demo-review','POST',body);if(confirm('決済履歴と残高照合成功。\n注文 '+x.order_id+' / ticket '+x.ticket+' / '+x.symbol+' / 損益 '+x.net_jpy+'円\n口座調整 '+x.adjustments_jpy+'円（帰属未確認）\nMT4履歴と照合し、次回のデモ開始を許可しますか？'))await submit('execution/demo-review',{...body,confirmation:'REVIEW CLOSED DEMO'});}catch(e){notice('決済確認不可: '+e.message)}};
el('settlementStatusLoad').onclick=async()=>{try{const x=await api('settlement-evidence');el('settlementStatus').textContent='保存 '+x.samples+'件 / '+(x.last_status||'未取得')+' / 残高調整増分 '+(x.new_adjustment_count??'不明')+'件 / 増分合計 '+(x.new_adjustment_total_jpy??'不明')+'円（口座全体・未帰属） / 実付与未検証'+(x.trial_scenario?' / 発注時 '+x.trial_scenario.symbol+' '+x.trial_scenario.days+'日想定Swap '+num(x.trial_scenario.swap_jpy)+'円（比較条件未確定）':'');}catch(e){el('settlementStatus').textContent=e.message}};

el('demoManualOn').onclick=()=>{if(confirm('楽天デモ限定：登録から48時間以内の手入力Swapを通常1日分とする推定で順位評価します。将来額・付与日数・実付与は未確認です。推定総損益と加重スコアが正の場合のみ、既存条件を満たした最大1ポジションを発注します。各約定後停止・決済確認を維持します。開始しますか？'))submit('execution/demo-auto',{enabled:true,confirmation:'RAKUTEN DEMO MANUAL SWAP TRIAL'})};

let futuresSources={}, futuresError=false;
function futuresDataRows(symbol,sources){
 const number=v=>Number.isFinite(v)?v.toLocaleString('ja-JP',{maximumFractionDigits:2}):'未取得';
 const date=r=>r?r.day+(r.fresh?'':'（期限切れ）'):'未取得';
 return [symbol.slice(0,3),symbol.slice(3)].filter(c=>c&&c!=='USD').map(currency=>{
  const {CME:f,COT:c}=sources[currency]||{};
  return [currency,date(f),number(f?.volume),number(f?.oi),number(f?.oi_change),date(c),
   Number.isFinite(c?.net_share)?number(c.net_share*100)+'%':'未取得'];
 });
}
function renderFutures(){
 const body=el('futuresRows');
 body.replaceChildren();
 if(futuresError){
  const cell=body.insertRow().insertCell();cell.colSpan=7;cell.textContent='先物・COTデータの取得に失敗しました';return;
 }
 for(const fields of futuresDataRows(el('pairSelect').value,futuresSources)){
  const row=body.insertRow();
  for(const value of fields)row.insertCell().textContent=value;
 }
}
async function refreshStrategies(){
 try{
  const x=await api('strategy-research');
  const lines=[(x.enabled?'仮想検証有効':'仮想新規停止')+' / 実注文なし / '+(x.latest?.at?new Date(x.latest.at*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'}):'評価待ち')];
  for(const b of x.books||[])lines.push(b.strategy+' 元本 '+num(b.capital)+'円 / 決済 '+b.closed+' / 保有 '+b.open+' / 為替実績 '+num(b.price_pnl)+'円 / 仮定Swap '+num(b.hypothetical_swap)+'円 / 仮定合計 '+num(b.hypothetical_net)+'円 / 観測時刻の見送り '+b.wait_hours_30d+'/'+b.observed_hours_30d+' / 勝率（為替） '+(b.win_rate===null?'不明':num(b.win_rate)+'%')+' / 最大DD（観測為替） '+num(b.max_dd)+'%');
  lines.push('戦略比較：'+(x.selection?.strategy||'選択なし')+' / '+(x.selection?.status||'データ不足')+' / 実発注不可');
  if((x.books||[]).some(b=>b.mixed_policy))lines.push('旧研究条件の取引を含むため自動比較選択は保留（履歴は保持）');
  for(const f of (x.forecasts||[]).filter(f=>f.count>0))lines.push(f.symbol+' '+f.horizon+'h '+f.family+' 予測検証 '+f.count+'件 / MAE '+(f.mae_bp===null?'不明':num(f.mae_bp)+'bp')+' / 方向一致 '+(f.hit_pct===null?'不明':num(f.hit_pct)+'%'));
  if(x.latest){
   if(x.latest.paper_margin_model)lines.push('研究専用証拠金：建玉金額の '+num(x.latest.paper_margin_model.rate*100)+'%（仮定） / MT4実口座余力と独立 / 実発注不可');
   lines.push('時刻別評価保存 '+(x.evaluation_hours??0)+'件 / 相場方向と売買操作を分離（旧HOLDは方向不明）');
   for(const [s,v] of Object.entries(x.latest.directions||{}))lines.push(s+' 相場判断 '+v.fundamental.direction+'('+v.fundamental.assessment+') / '+v.technical.direction+'('+v.technical.assessment+') / 旧操作 '+v.fundamental.signal+'・'+v.technical.signal+' / 実保有 '+(x.latest.positions?.[s]||'UNKNOWN'));
   const reasons={};for(const c of x.latest.candidates||[]){const k=c.eligible?'適合':c.reason;reasons[k]=(reasons[k]||0)+1;}
   lines.push('候補集計：'+Object.entries(reasons).map(([k,v])=>k+' '+v+'件').join(' / '));
   lines.push('候補（最大48件） / 待機理由');
   for(const c of x.latest.candidates||[])lines.push(c.strategy+' '+c.symbol+' '+c.side+' '+(c.eligible?'候補 '+num(c.net_jpy)+'円（仮定）':c.reason)+(c.context_blockers?.length?' / 未解決: '+c.context_blockers.join('、'):'')+(c.context_observations?.length?' / 観測: '+c.context_observations.join('、'):''));
   for(const p of x.latest.models||[])lines.push(p.symbol+' '+p.horizon+'h '+p.family+' '+(p.usable?'検証通過 '+p.predictor+' '+num(p.predicted_bp)+'bp':'保留 '+p.reason+(p.model_gate_reason?' / モデル: '+p.model_gate_reason:''))+(p.nonoverlap_count!==undefined?' / 独立区間 '+p.nonoverlap_count+'件':''));
  }
  lines.push('外部指数：許諾済み時刻付き観測のみ。登録数 '+(x.external?.samples??0)+' / FX整列数 '+(x.external?.aligned??0)+' / 検証済予測数 '+(x.external?.evaluated??0)+' / ローカル取込 '+(x.latest?.local_external_input?.status||'未確認'));
  const ex=x.exit_research;if(ex){
   lines.push('利益確定比較（同一建値・仮想のみ）：主方式 '+ex.primary+' / 従来6方式完了 '+ex.complete_cohorts+'/'+ex.cohort_count+'件');
   lines.push('固定TP下限付き5方式 / 新11方式完了 '+(ex.expanded_complete_cohorts??0)+'/'+(ex.expanded_cohort_count??0)+'件 / 旧比較のみ '+(ex.legacy_only_cohort_count??0)+'件（過去の追加試算なし）');
   for(const g of ex.groups||[]){
    lines.push(g.strategy+' '+g.variant+' / 登録 '+g.entries+'件 / 決済 '+g.closed+'件 / '+(g.matched_basis==='expanded_11'?'11方式':'6方式')+'比較 '+g.matched_closed+'件 / 為替 '+num(g.matched_price_pnl)+'円 / 仮定Swap '+num(g.matched_hypothetical_swap)+'円 / 最大利益保持率 '+(g.mean_peak_retention_pct===null?'未評価':num(g.mean_peak_retention_pct)+'%'));
    lines.push('  新11方式同一組 '+(g.expanded_matched_closed??0)+'件 / 為替 '+num(g.expanded_price_pnl)+'円 / 固定TP実測決済との差 '+(g.expanded_delta_vs_fixed==null?'未評価':num(g.expanded_delta_vs_fixed)+'円')+(g.floor_shortfall_count==null?'':' / 追跡開始後のTP下限割れ '+g.floor_shortfall_count+'/'+g.floor_armed_closed+'件'));
   }
   for(const t of (ex.active||[]).filter(t=>t.variant===ex.primary||(ex.floor_variants||[]).includes(t.variant)))lines.push(t.strategy+' '+t.symbol+' '+t.side+' '+t.variant+' 追跡目標 '+t.target+' / '+(t.armed?'追跡中 利確ライン '+num(t.trail_price,t.symbol==='AUDUSD'?5:3):'目標待ち'));
  }
  if((x.books||[]).some(b=>b.mixed_exit_policy))lines.push('固定TPと追従方式の混在履歴：自動比較選択は保留');
  for(const h of x.exit_policy_history||[])lines.push('方式別実績 '+h.strategy+' / '+h.exit_policy+' / '+h.entry_policy+' / 決済 '+h.closed+' / 為替 '+num(h.price_pnl)+'円');
  const pb=x.pullback_research;if(pb)lines.push('F_PULLBACK 建値比較（同通貨・方向、24h以内のA実際仮想建玉） '+pb.matched+'/'+pb.entries+'件 / 照合待ち '+pb.pending+' / 未成立 '+pb.unmatched_24h+' / 建値改善 '+(pb.mean_entry_improvement_pips===null?'未評価':num(pb.mean_entry_improvement_pips)+'pips')+' / 先行 '+(pb.mean_lead_minutes===null?'未評価':num(pb.mean_lead_minutes)+'分')+' / SL決済 '+pb.stop_exits+'/'+pb.closed+' / Aより前にF決済 '+pb.closed_before_a+'件');
  const sh=x.shadow_research;if(sh){if(sh.errors?.length)lines.push('新研究エラー（既存研究と分離） '+sh.errors.join(' / '));lines.push('--- G〜L 独立研究（発注不可） ---','候補 '+sh.eligible+'/'+sh.candidates.length+' / 既存gate詳細 '+JSON.stringify(sh.audit_failed));for(const b of sh.books)lines.push(b.strategy+' / 決済 '+b.closed+' / 保有 '+b.open+' / 為替 '+num(b.price_pnl)+'円 / stress純損益 '+num(b.stress_net_jpy)+'円 / DD '+num(b.max_dd)+'%');lines.push('動的選択 '+JSON.stringify(sh.selection),'60分反実仮想（売買ではない） '+JSON.stringify(sh.counterfactual),'目標前保護・同一建値比較 '+JSON.stringify(sh.pre_exits));const reasons={};for(const r of sh.candidates){if(r.eligible)lines.push(r.strategy+' '+r.symbol+' '+r.side+' / stress '+num(r.stress_jpy)+'円');else reasons[r.reason]=(reasons[r.reason]||0)+1}lines.push('新戦略除外 '+JSON.stringify(reasons));}
  lines.push('直近仮想取引');for(const t of (x.recent_trades||[]).slice(0,8))lines.push(t.strategy+' '+t.symbol+' '+t.side+' '+t.lots+' Lot / '+(t.closed?t.reason+' 為替 '+num(t.pnl)+'円 仮定Swap '+num(t.hypothetical_swap)+'円':'保有中 SL '+t.sl+(t.exit_policy==='target_trailing_v1'?' 追跡開始目標 ':' 固定TP ')+t.tp));
  const volumeLines=[];
  const fmt=v=>Number.isFinite(v)?v.toLocaleString('ja-JP',{maximumFractionDigits:2}):'未取得';
  const labels={active:'ティック活発',quiet:'ティック平穏',participation:'先物出来高',expanding:'先物建玉増',aligned:'COT逆風回避',crowded:'COT偏り'};
  futuresSources=x.latest?.participation_sources||{};
  futuresError=false;
  renderFutures();
  for(const [symbol,p] of Object.entries(x.latest?.participation_inputs||{})){
   volumeLines.push(symbol+' H1ティック '+fmt(p.tick?.count)+'回 / 過去20本比 '+fmt(p.tick?.ratio)+' / 先物出来高比 '+fmt(p.volume_ratio)+' / COT差 '+fmt(p.cot==null?null:p.cot*100)+'ポイント');
  }
  for(const r of [...(x.latest?.candidates||[]),...(x.latest?.shadow_candidates||[])]){
   const f=r.participation;if(!f)continue;
   volumeLines.push(r.strategy+' '+r.symbol+' '+r.side+' '+({pass:'通過',partial:'取得済み条件のみ適用',veto:'見送り'}[f.status])+' '+Object.entries(f.checks).map(([k,v])=>labels[k]+(v==null?' 未取得':v?' ○':' ×')).join(' / '));
  }
  el('participationPanel').textContent=volumeLines.join('\n')||'次回の戦略評価を待っています';
  el('strategyResearch').textContent=lines.join('\n');
 }catch(e){futuresError=true;futuresSources={};renderFutures();el('participationPanel').textContent='戦略データを取得できません';el('strategyResearch').textContent=e.message}
}
el('strategyStart').onclick=async()=>{if(confirm('既存6戦略と新規G〜Lの独立した仮想研究を開始します。MT4注文は発行しません。')){await submit('strategy-research/mode',{enabled:true,confirmation:'STRATEGY RESEARCH PAPER ONLY'});await refreshStrategies()}};
el('strategyStop').onclick=async()=>{await submit('strategy-research/mode',{enabled:false,confirmation:'STRATEGY RESEARCH PAPER ONLY'});await refreshStrategies()};
el('strategyRefresh').onclick=refreshStrategies;
window.addEventListener('load',()=>setInterval(()=>{if(token)void refreshStrategies()},60000));
async function refreshQuality(){try{const x=await api('ai-quality');el('qualityReviewEnabled').checked=!!x.quality_review_enabled;el('qualityReviewModel').value=x.review_model;const a=['研究専用 / '+x.status+' / '+x.scope,'候補 '+(x.eligible??0)+'/'+(x.candidate_count??0)+' / 除外 '+JSON.stringify(x.excluded_reasons||{}),'阻害詳細 '+JSON.stringify(x.candidate_blockers||{}),'API予算 '+num(x.budget?.used)+' / '+num(x.budget?.total)+'円','通常モデル '+x.baseline_model+' / 廃止情報 '+x.baseline_model_retirement_notice,'精密比較 '+x.review_model+' / '+(x.quality_review_enabled?'許可':'停止'),'観測価格件数 '+JSON.stringify(x.quote_counts||{})+' / 旧形式除外 '+(x.legacy_excluded??0)];for(const [s,ks] of Object.entries(x.contexts||{}))for(const [k,v] of Object.entries(ks))a.push(s+' '+k+' '+v.direction+' / '+v.assessment+' / リスクLv'+v.risk.level+' '+v.risk.items.map(t=>t.code).join('、'));a.push('情報源');for(const r of x.source_health||[])a.push(r.source+' / '+(r.stale?'鮮度不足':'取得済')+' / 成功 '+(r.successes??'未計測')+'/'+(r.attempts??'未計測')+' / '+(r.errors||[]).join('、'));a.push('経済指標ローカル取込 '+JSON.stringify(x.macro_local||{}),'実際の入力状態 '+JSON.stringify(x.decision_inputs||{}),'経済情報 '+JSON.stringify(x.market_inputs),'予算試算 '+JSON.stringify(x.budget_projection||{}),'API 72h '+JSON.stringify(x.api_72h),'警告 72h '+JSON.stringify(x.warnings_72h),'実測結果 '+JSON.stringify(x.evaluation?.status_counts||{}));for(const r of x.evaluation?.groups||[])a.push(r.symbol+' '+r.kind+' '+r.horizon_minutes+'分 / 方向 '+r.directional+'件 '+num(r.hit_pct)+'% / MFE '+num(r.mean_mfe_bp)+'bp / MAE '+num(r.mean_mae_bp)+'bp / 経路完全 '+r.complete_directional_paths+' / 経路欠損 '+r.gapped_paths+' / 目標先行 '+r.target_first+' / SL先行 '+r.sl_first+' / HOLD '+r.hold_count+'件');for(const r of x.evaluation?.calibration||[])a.push('信頼度 '+r.symbol+' '+r.kind+' '+r.horizon_minutes+'分 '+r.bucket+'%帯 / '+r.count+'件 / 自己 '+num(r.mean_confidence_pct)+'% / 実測 '+num(r.hit_pct)+'% / 補正候補 '+num(r.calibrated_confidence_pct));a.push('先行モデル '+JSON.stringify(x.lead_models||[]),'ローカルモデル '+JSON.stringify(x.models||[]),'精密比較 '+JSON.stringify(x.reviews||[]),'精密比較実測 '+JSON.stringify(x.review_comparison||{}));const p=x.phase2;if(p){a.push('--- Phase II（研究専用・発注不可） ---','旧判断 '+p.phase1_count+'件 / 新時間軸判断 '+p.phase2_count+'件','観測情報（除外ではない） '+JSON.stringify(x.candidate_observations||{}));for(const [s,ks] of Object.entries(p.latest||{}))for(const [k,v] of Object.entries(ks))a.push(s+' '+k+' '+Object.entries(v.horizon_forecasts||{}).map(([h,f])=>h+'分 '+f.direction+' '+num(f.confidence*100)+'%').join(' / '));for(const g of p.phase2?.groups||[])a.push('新 '+g.symbol+' '+g.kind+' '+g.horizon_minutes+'分 / '+g.directional+'件 / 的中 '+num(g.hit_pct)+'% / スプレッド後 '+num(g.mean_net_spread_bp)+'bp');for(const g of p.paired||[])a.push('同時比較 '+g.symbol+' '+g.kind+' '+g.horizon_minutes+'分 '+g.count+'件 / 旧形式 '+num(g.baseline_hit_pct)+'% / 新 '+num(g.phase2_hit_pct)+'% / bp '+num(g.baseline_net_bp)+' → '+num(g.phase2_net_bp));for(const g of p.calibration_holdout||[])a.push('独立補正 '+g.symbol+' '+g.kind+' '+g.horizon_minutes+'分 '+g.bucket+'%帯 / 学習 '+g.train_count+' 検証 '+g.test_count+' / '+(g.holdout_passed?'検証改善（採用なし）':'未採用'));for(const g of p.currency_bias||[])a.push('通貨相対方向（ペア推定） '+g.currency+' '+g.horizon_minutes+'分 / '+(g.score==null?'不明':num(g.score))+' / '+g.pair_count+'ペア');for(const g of p.integration||[])a.push('統合 '+g.strategy+' '+g.symbol+' '+g.horizon_minutes+'分 '+g.direction+' / '+g.reason);}el('qualityReport').textContent=a.join('\n')}catch(e){el('qualityReport').textContent=e.message}}
el('qualityRefresh').onclick=refreshQuality;
el('qualityReviewEnabled').onchange=async()=>{try{await api('settings','POST',{ai_quality_review_enabled:el('qualityReviewEnabled').checked});await refreshQuality()}catch(e){notice(e.message);await refreshQuality()}};
el('qualityReviewModel').onchange=async()=>{try{await api('settings','POST',{ai_quality_review_model:el('qualityReviewModel').value});await refreshQuality()}catch(e){notice(e.message);await refreshQuality()}};
el('qualityReview').onclick=async()=>{if(!confirm('選択通貨の最新テクニカル判断を有料APIで比較します。取引判断は変更しません。'))return;try{await api('ai-quality/review','POST',{symbol:el('pairSelect').value,confirmation:'AI QUALITY RESEARCH ONLY'});await refreshQuality()}catch(e){notice(e.message);await refreshQuality()}};
el('qualityMacroSave').onclick=async()=>{try{await api('ai-quality/macro','POST',JSON.parse(el('qualityMacro').value));await refreshQuality()}catch(e){notice(e.message)}};

el('strategyExternalSave').onclick=async()=>{try{await api('strategy-research/external','POST',{series:el('strategyExternalSeries').value,close_utc:el('strategyExternalAt').value,value:Number(el('strategyExternalValue').value),source:el('strategyExternalSource').value,permission_confirmed:el('strategyExternalPermission').checked});notice('外部指数登録完了（仮想研究のみ）');await refreshStrategies()}catch(e){notice(e.message)}};

