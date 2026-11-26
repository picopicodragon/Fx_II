'use strict';
let token='';let current=null;let editing=false;
const el=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[c]));
const num=(x,n=2)=>Number.isFinite(Number(x))?Number(x).toLocaleString('ja-JP',{maximumFractionDigits:n,minimumFractionDigits:n}):'--';
const stamp=s=>new Date(s*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
function notice(s){el('toast').textContent=s;el('toast').style.display='block';clearTimeout(notice.timeout);notice.timeout=setTimeout(()=>el('toast').style.display='none',6500)}
async function api(path,method='GET',body=null){let r=await fetch('/api/'+path,{method,headers:{'X-FXII-Token':token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined,cache:'no-store'});let j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));return j}
function signal(kind,id){let d=(current.recent_decisions||[]).find(x=>x.kind===kind);let node=el(id);node.className='signal';if(!d){node.textContent='未実施';el(id+'Reason').textContent='最新の判断はまだありません';return}node.classList.add(d.signal.toLowerCase());node.textContent=d.signal+' · '+Math.round(d.confidence*100)+'%';el(id+'Reason').textContent=d.explanation+' / '+stamp(d.at)}
function render(s){current=s;el('clock').textContent=new Date().toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'});let m=s.mt4;let ok=m&&m.age_seconds<=35&&m.quote_age_seconds<=120&&!s.bridge_error;
 el('connection').textContent=ok?'楽天MT4 DEMO 接続中':'MT4 未接続 / データ古い';el('connection').className='pill'+(ok?' connected':'');
 el('equity').textContent=m?num(m.equity)+' '+esc(m.currency):'--';el('balance').textContent=m?'残高 '+num(m.balance)+' / 余力 '+num(m.free_margin):s.bridge_error||'EAを起動してください';
 el('quote').textContent=m?num(m.bid,3)+' / '+num(m.ask,3):'--';el('spread').textContent=m?'Spread '+num(m.spread_pips,2)+' pips / 更新 '+Math.round(m.age_seconds)+'s':'--';
 el('spend').textContent='¥'+num(s.api_estimated_spend_jpy);el('budget').textContent='当アプリ推計値 / 上限 ¥'+num(s.api_budget_jpy,0);
 el('automode').textContent=s.settings.auto_trade?'自動注文 ON':'自動注文 停止';el('automode').style.color=s.settings.auto_trade?'#47d6b3':'#f9c876';
 el('swaps').textContent=m?'Swap 生値 L/S: '+num(m.swap_long)+' / '+num(m.swap_short)+' (type '+m.swap_type+')':'Demo only';
 el('toggleAuto').textContent='観測モード：注文不可';for(const id of ['toggleAuto','buyBtn','sellBtn','auto_manage_positions'])el(id).disabled=true;
 const selected=el('pairSelect').value;signal(selected==='USDJPY'?'technical':'technical:'+selected,'technical');signal(selected==='USDJPY'?'fundamental':'fundamental:'+selected,'fundamental');
 el('positions').innerHTML=(s.positions||[]).length?s.positions.map(p=>`<tr><td>${p.ticket}</td><td>${esc(p.side)}</td><td>${num(p.lots,2)}</td><td>${num(p.price,3)}</td><td>${num(p.sl,3)} / ${num(p.tp,3)}</td><td>${num(p.pnl+p.swap)}</td><td><button class="secondary close" data-ticket="${p.ticket}">決済</button></td></tr>`).join(''):'<tr><td colspan="7">Fx_II の保有ポジションはありません</td></tr>';
 const perf=s.performance||{};
 el('performance').textContent='決済 '+(perf.total||0)+'件 · 勝率 '+num(perf.win_rate_pct||0,1)+'% · 実現純損益 '+num(perf.net||0)+' · 累計Swap '+num(perf.swap||0);
 el('closedtrades').innerHTML=(s.closed_trades||[]).length?s.closed_trades.slice(0,20).map(t=>`<tr><td>${(typeof chartTime==='function'?chartTime(t.close_time,true):'サーバー時刻未変換')}</td><td>${t.ticket}</td><td>${esc(t.side)}</td><td>${num(t.lots,2)}</td><td>${num(t.pnl)}</td><td>${num(t.swap)}</td><td>${num(t.net)}</td></tr>`).join(''):'<tr><td colspan="7">決済履歴はまだありません</td></tr>';
 el('news').innerHTML=(s.news||[]).length?s.news.slice(0,9).map(n=>`<div class="newsitem"><a target="_blank" rel="noopener noreferrer" href="${esc(n.url)}">${esc(n.title)}</a><small>${esc(n.source)} · ${stamp(n.at)}</small></div>`).join(''):'<p class="muted">ニュースはまだ取得されていません</p>';
 el('events').innerHTML=(s.recent_events||[]).map(n=>`<div class="entry"><span>${stamp(n.at)}</span><b>${esc(n.level)} · ${esc(n.message)}</b></div>`).join('');
 el('pending').hidden=!s.pending;el('resolve').classList.toggle('hidden',!s.pending);
 if(s.pending)el('pending').textContent='未応答の注文 #'+s.pending.id+' ('+s.pending.kind+'). MT4の履歴を確認するまで、新規注文は停止します。';
 if(!editing){for(let id of ['monthly_api_budget_jpy','risk_per_trade_pct','max_spread_pips','min_confidence','daily_loss_limit_pct','max_drawdown_pct','monitor_seconds','ai_cooldown_minutes','swing_days'])el(id).value=s.settings[id];el('auto_manage_positions').checked=s.settings.auto_manage_positions}
}
async function refresh(){try{render(await api('status'))}catch(e){notice('状態取得エラー: '+e.message)}}
async function submit(path,body){try{let r=await api(path,'POST',body);notice('完了: '+JSON.stringify(r).slice(0,250));await refresh()}catch(e){notice('処理できませんでした: '+e.message)}}
async function initialize(){try{let r=await fetch('/api/bootstrap',{cache:'no-store'});token=(await r.json()).token;if(!token)throw Error('UI token unavailable');await refresh();setInterval(refresh,15000)}catch(e){notice('起動失敗: '+e.message)}}
el('toggleAuto').onclick=()=>{if(!current)return;let next=!current.settings.auto_trade;if(next&&!confirm('デモ口座での自動新規注文を再開しますか？'))return;submit('settings',{auto_trade:next})};
el('buyBtn').onclick=()=>{if(confirm('USDJPYを成行BUYで新規注文します。損切りとロットはシステムが計算します。続行しますか？'))submit('manual',{kind:'BUY',confirmation:'BUY'})};
el('sellBtn').onclick=()=>{if(confirm('USDJPYを成行SELLで新規注文します。損切りとロットはシステムが計算します。続行しますか？'))submit('manual',{kind:'SELL',confirmation:'SELL'})};
el('positions').addEventListener('click',e=>{if(!e.target.classList.contains('close'))return;const ticket=Number(e.target.dataset.ticket);if(confirm('Fx_II ticket '+ticket+' を成行決済しますか？'))submit('manual',{kind:'CLOSE',ticket,confirmation:'CLOSE '+ticket})});
el('techNow').onclick=()=>{if(confirm('OpenAI APIを使って追加のテクニカル判断を実施します。注文は出しません。'))submit('analyze',{kind:'technical',symbol:el('pairSelect').value})};
el('fundNow').onclick=()=>{if(confirm('ニュースを取得してOpenAI APIで追加の判断を行います。注文は出しません。'))submit('analyze',{kind:'fundamental'})};
el('settingsForm').addEventListener('focusin',()=>editing=true);
el('settingsForm').onsubmit=e=>{e.preventDefault();let patch={};for(let id of ['monthly_api_budget_jpy','risk_per_trade_pct','max_spread_pips','min_confidence','daily_loss_limit_pct','max_drawdown_pct','monitor_seconds','ai_cooldown_minutes','swing_days'])patch[id]=Number(el(id).value);patch.auto_manage_positions=el('auto_manage_positions').checked;editing=false;submit('settings',patch)};
el('resolve').onclick=()=>{if(confirm('MT4の「取引」と「口座履歴」で該当注文の約定有無を照合しましたか？')&&prompt('解除する場合 I VERIFIED MT4 HISTORY と入力してください')==='I VERIFIED MT4 HISTORY')submit('resolve',{confirmation:'I VERIFIED MT4 HISTORY'})};
initialize();

async function refreshPortfolio(){
 try{
  const p=await api('portfolio');
  el('portfolioView').innerHTML=p.pairs.map(x=>{
   const q=x.quote||{},c=x.carry||{},h=x.frames.H1||{};
   return '<div class="entry"><b>'+esc(x.symbol)+'</b> '+(x.ready?'観測正常':'確認待ち')+' ｜ Bid/Ask '+num(q.bid,3)+' / '+num(q.ask,3)+' ｜ Spread '+num(q.spread_pips)+' pips<br>契約 '+num(q.contract_size,0)+' ｜ Tick Value '+num(q.tick_value)+' ｜ 予定リスク '+num(x.risk_pct_plan,1)+'%（未適用）<br>Swap 1Lot/日 BUY '+num(c.buy_per_lot_day)+' / SELL '+num(c.sell_per_lot_day)+' 円 ｜ H1 RSI '+num(h.rsi)+' ｜ 足 '+Object.keys(x.frames).length+'/5<br>Fund '+esc(x.fundamental?x.fundamental.signal+' '+Math.round(x.fundamental.confidence*100)+'%':'未分析')+' ｜ Tech '+esc(x.technical?x.technical.signal+' '+Math.round(x.technical.confidence*100)+'%':'未分析')+' ｜ 再評価 '+esc((x.review_reasons||[]).join(' / '))+' ｜ 待機 '+(x.pending_triggers||[]).length+'<br>'+esc(x.error||'')+'</div>';
  }).join('');
 }catch(e){el('portfolioView').textContent='観測取得エラー: '+e.message}
}
setInterval(()=>{if(token)refreshPortfolio()},15000);
