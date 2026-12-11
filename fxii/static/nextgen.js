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
 if(el('ngV5Quality'))ngRows('ngV5Quality',(d.v5?.completion?.quality||[]).map(r=>[r.symbol,r.frame,r.status,ngFmt(r.age_seconds),ngFmt((d.v5?.bars||[]).find(b=>b.symbol===r.symbol&&b.frame===r.frame)?.n),(()=>{const v=(d.v5?.bars||[]).find(b=>b.symbol===r.symbol&&b.frame===r.frame)?.received;return v?new Date(v*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'}):'―'})()]));
 if(el('ngDay13'))el('ngDay13').textContent=JSON.stringify({trigger:d.proposal_trigger,evidence:d.proposal_evidence,ablation:d.v5?.completion?.ablation||[],model_gates:(d.models?.metrics||[]).map(r=>({symbol:r.symbol,model:r.model,gate:r.gate})),forecast_validation:d.models?.forecast_validation||[],risk_comparison:d.v5?.completion?.risk_comparison||[],weight_optimization:d.v5?.completion?.weight_optimization||[],portfolio_replay:d.v5?.portfolio_replay||[],early_reviews:d.early_reviews||[]},null,2);
 if(el('ngV5'))el('ngV5').textContent=JSON.stringify(d.v5||{},null,2);
 if(el('ngArchive'))el('ngArchive').textContent=JSON.stringify({accounts:d.account_archive||[],strategies:d.strategy_archive||[]},null,2);
 if(el('ngInterimAudit'))el('ngInterimAudit').textContent=JSON.stringify(d.interim_audit||{},null,2);
 el('ngStatus').textContent='状態：'+d.status+' ／ 観測 '+(d.samples||0)+' 件 ／ AI '+(d.ai_enabled?'ON':'OFF')+'（'+('立案 '+(d.proposal_status||'―')+' / 反証 '+(d.review_status||'―'))+'）';
 el('ngAI').disabled=d.status==='demo feed unavailable';el('ngAI').textContent=d.ai_enabled?'AI提案を停止':'AI提案を許可';
 ngRows('ngLegacy',(d.legacy||[]).map(r=>[r.strategy,r.n,ngFmt(r.pnl),r.winners]));
 const metric=g=>g.n+' / '+ngFmt(g.mean);
 ngRows('ngRules',(d.rules||[]).filter(r=>filter==='all'||r.status===filter).sort((a,b)=>(b.aggregate.stress??-Infinity)-(a.aggregate.stress??-Infinity)).map(r=>[
 r.strategy+' / '+r.feature+' '+r.op+' '+r.threshold,r.side+' / '+r.horizon+'h',r.source,metric(r.train),metric(r.holdout),metric(r.forward),ngFmt(r.aggregate.stress),ngFmt(r.aggregate.drawdown),ngFmt(r.sign_p_adjusted),r.missing+' / '+r.pending,ngStatusNames[r.status]||r.status]));
 ngRows('ngFactors',(d.factors||[]).map(r=>[r.symbol,r.feature,r.n,ngFmt(r.pearson)]));
 ngRows('ngForecast',(d.predictions||[]).map(r=>[r.symbol,r.model,r.n,ngFmt(r.mae),ngFmt(r.zero_mae),ngFmt(r.direction_hit*100)+'%']));
 const m=d.models||{},st=m.status||{};
 const jst=t=>typeof t==='number'?new Date(t*1000).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'}):'―';
 const pct=v=>typeof v==='number'?ngFmt(v*100)+'%':'―';
 const price=v=>typeof v==='number'?v.toLocaleString('ja-JP',{maximumFractionDigits:6}):'―';
 el('ngCloudBudget').textContent='Google Cloud 独立月間予算：'+ngFmt(m.cloud_budget_jpy)+' 円 / 運用予約 '+ngFmt(m.cloud_reserved_jpy)+' 円 / 残り '+ngFmt(m.cloud_remaining_jpy)+' 円（UTC月、実請求額は未取得。OpenAI予算とは別枠）';
 el('ngModelStatus').textContent='TA-Lib: '+(st.talib||'待機')+' / TimesFM: '+(m.enabled?'ON':'OFF')+' '+(m.model||'')+' / '+(m.config_status||'―')+' / '+(st.timesfm||'待機')+' / 更新 '+jst(st.at)+' / UTC 日次 '+(m.day_jobs??0)+'/'+(m.day_cap??24)+' / 月次 '+(m.month_jobs??0)+'/'+(m.month_cap??400)+'（課金上限額ではありません）';
 ngRows('ngTalib',Object.entries(st.latest_indicators||{}).map(([s,r])=>[s,jst(r.origin),...['talib_rsi','talib_adx','talib_macd_bp','talib_ema_gap_bp','talib_atr_bp','talib_bb_position','talib_stoch'].map(k=>ngFmt(r[k]))]));
 ngRows('ngTimesMetrics',(m.metrics||[]).map(r=>[r.symbol,r.model,r.n,r.missing+' / '+r.pending,ngFmt(r.mae),ngFmt(r.zero_mae),ngFmt(r.momentum_mae),pct(r.direction_hit),pct(r.coverage)]));
 ngRows('ngTimesRecent',(m.recent||[]).map(r=>[r.symbol,r.model,jst(r.origin),jst(r.target),price(r.base),price(r.predicted),price(r.lo),price(r.hi),price(r.actual),r.status]));
 const lab=d.lab||{},labels={collecting:'収集中',failed:'基準未達',qualified:'研究合格',pass:'合格',fail:'不合格',waiting:'待機',not_applicable:'対象外',retain:'検証継続',reject:'棄却',insufficient:'証拠不足'};
 const ruleText=id=>{const r=(d.rules||[]).find(x=>x.id===id);return r?id+' '+r.feature+' '+r.op+' '+r.threshold:id};
 el('ngLabStatus').textContent='最終日次評価 '+jst(lab.at)+' / 収集中 '+(lab.counts?.collecting??0)+' / 基準未達 '+(lab.counts?.failed??0)+' / 研究合格 '+(lab.counts?.qualified??0)+' / 退役 '+(lab.retired||[]).length+' / 発注不可';
 ngRows('ngLabRegistry',(lab.registry||[]).map(r=>[r.group_id,ruleText(r.champion)+((lab.diagnostics||[]).find(x=>x.id===r.champion)?.status==='qualified'?'（研究合格・発注不可）':'（初期比較基準・未合格）'),jst(r.at)]));
 ngRows('ngLabGates',(lab.diagnostics||[]).map(r=>[ruleText(r.id),r.strategy+' '+r.side+' '+r.horizon+'h',labels[r.status]||r.status,[r.train.n,r.holdout.n,r.forward.n].join(' / '),ngFmt(r.dsr),ngFmt(r.hac_t)+' / '+ngFmt(r.adjusted_p),r.bootstrap_ci?.map(ngFmt).join(' ～ ')||'―',r.windows.map(w=>ngFmt(w.mean)).join(' / '),pct(r.sizing.volatility),ngFmt(r.sizing.vol_scale),pct(r.sizing.quarter_kelly),Object.entries(r.gates).map(([k,v])=>k+':'+(labels[v]||v)).join(' / '),Object.entries(r.regimes).map(([k,v])=>k+':'+v.n+'件 '+ngFmt(v.mean)).join(' / ')]));
 ngRows('ngLabLegacy',(lab.legacy_backtest||[]).map(r=>[r.strategy,r.n,r.missing,ngFmt(r.mean),ngFmt(r.sharpe_annual_proxy)]));
 ngRows('ngLabReplay',(lab.replay||[]).map(r=>[ruleText(r.rule),r.n,r.missing,ngFmt(r.mean),r.swap_known,ngFmt(r.swap_stress_mean)]));
 ngRows('ngLabWalk',(lab.walk_forward||[]).map(r=>[r.group_id,r.completed+'/6',r.profitable+'/6',r.folds.map(f=>(f.rule||'―')+' / '+f.n+' / '+ngFmt(f.mean)).join(' | ')]));
 ngRows('ngLabReviews',([...(d.early_reviews||[]).map(r=>({...r,status:'早期論理検証 '+r.status})),...(lab.reviews||[])]).map(r=>[ruleText(r.rule),r.model,labels[r.status]||r.status,r.detail,jst(r.at)]));
 ngRows('ngLabQuality',Object.entries(lab.quality||{}).map(([k,v])=>[k,v.observed,v.valid,v.missing]));
 ngRows('ngLabAudit',[...(lab.events||[]).map(r=>[jst(r.at),'世代管理',r.rule,r.event,r.detail]),...(lab.attempts||[]).map(r=>[jst(r.at),r.source,r.rule,r.status,r.detail])]);
 const pm=d.polymarket||{};
 el('ngPMStatus').textContent='月額予算 0 円 / 使用額 0 円 / '+(pm.status||'待機')+' / 最終成功 '+jst(pm.last_success)+' / 外部AI '+(pm.external_ai_enabled?'ON':'OFF')+' / 発注不可';
 ngRows('ngPMMarkets',(pm.markets||[]).map(r=>[r.currency,r.question,r.category,ngFmt(r.prob*100),ngFmt(r.change_5m),ngFmt(r.change_1h),ngFmt(r.change_4h),ngFmt(r.change_24h),ngFmt(r.oi),jst(r.oi_at),ngFmt(r.spread*100),ngFmt(r.volume),jst(r.at)]));
 ngRows('ngPMPairs',Object.entries(pm.pairs||{}).map(([s,r])=>[s,ngFmt(r.score),ngFmt(r.risk),r.coverage]));
 ngRows('ngPMCompare',(pm.comparison||[]).map(r=>[r.strategy,r.symbol,r.n,r.selected,r.missing+' / '+r.pending,ngFmt(r.baseline_bp),ngFmt(r.filtered_bp),ngFmt(r.stress_delta_bp),ngFmt(r.baseline_metrics?.profit_factor)+" / "+ngFmt(r.filtered_metrics?.profit_factor),ngFmt(r.baseline_metrics?.drawdown)+" / "+ngFmt(r.filtered_metrics?.drawdown),ngFmt(r.holdout_baseline?.net)+" / "+ngFmt(r.holdout_filtered?.net),r.status]));
 el('ngPMHistory').textContent='履歴 '+(pm.history_points??0)+' 点 / '+(pm.backfilled_markets??0)+' 市場（取得時点を区別）';
 ngRows('ngPMRetro',(pm.retrospective||[]).map(r=>[r.strategy,r.symbol,r.baseline.n,r.filtered.n,ngFmt(r.baseline.net),ngFmt(r.filtered.net),ngFmt(r.stress_delta_bp)]));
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
 if(enable&&!window.confirm('AI戦略提案・独立反証を許可しますか？ API費用はOpenAI月額予算の共有枠内（Google Cloudとは別枠）（立案300円・反証300円）、日次上限は立案12回・反証10回です。発注機能はありません。'))return;
 el('ngAI').disabled=true;
 try{await api('nextgen-research/ai','POST',{enabled:enable,confirmation:'NEXTGEN RESEARCH ONLY'});await refreshNextgen()}catch(e){el('ngStatus').textContent='設定失敗: '+e.message;el('ngAI').disabled=false}
});
setInterval(()=>{const p=document.querySelector('[data-page="nextgen"]');if(p&&!p.hidden)void refreshNextgen()},60000);

