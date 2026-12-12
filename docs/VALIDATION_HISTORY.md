# Fx_II 評価・検証履歴
初版 2026-12-04 JST。ユーザー報告・過去の評価集計を転記した要約。原始DB/ログをこの文書で再集計したものではない。次回は根拠の期間・分母・版・欠損・費用を明示。
## 2026-12-03 11:30開始 → 12-04 10:39 cutoff（23h09m、24h早期評価）
基準 b279c289c73a8313e5a3ac9c7960ce88d0924258、収集10:45。観測5500/5556=98.99%、全4同時1372/1389=98.78%、max gap14分。ERROR0、AI WARN14、news WARN9、quote WARN4/recovery4、stop6。07:13:06同時欠損、原因未確定。
API 114 calls/99完成、tech40.906404円+fund10.125648円=51.032052円、407115 input/16351 output tokens、30日推計1587円（過去72h推計2309円）。推計は稼働日/休場や予約額で変わる。
旧AI 159 decisions HOLD123 SELL23 KEEP10 BUY3。direction hit 15m20/38=52.63%、1h15/33=45.45%、4h10/28=35.71%、24h/7d評価不能。spread控除方向収益 -2.66/-3.02/-5.24bp。tech hit52/43.48/31.58%、fund53.85/50/44.44%。小標本、取引勝率とは別。モデル16 usable0（鮮度等）。予測累積4通貨pool 1h47.7%、4h49.6%、24h30%。
候補 hourly1104、context768、AI/EMA179、adverse130、other27。新規 A_TREND USDJPY BUY .01、entry160.905、SL160.575、TP161.400、12-04 08:38:08、10:45 bid161.004 +99円（仮想）。A累積closed5/open1、実現価格-737.9148円、D closed2 +721円、他4取引なし。旧cohortのみ、新11方式評価未成熟。
実デモ: USDJPY .01 net-213円（期間外）、AUDUSD .02 net+840円（12-03 21:13:36推定、swap0 commission0）、期間+840円、累積+627円、balance adjustment -30円（帰属未確認）、残高5,000,597円。期間equity+605円（開始含み235円）。約定原因は未証明。実新規注文なし。
settlement evidence4026、履歴連続、swap実付与未検証。Gmail通常11/重要22 accepted、LINE1 accepted、受信確認ではない。PCメモリ95.5%、SSD60℃、ストレージ41.52%（当時）。
## 2026-12-04 UI/決済/Phase II
d3b655d dashboard details、Windows168 focused/406 full/14JS。b279c28 11 exit variants、新cohortのみ。Phase II A 063b75a / B d5bb6bf / C 8999dd4 / hardening 46c408a。各CI success、最終 [CI](https://github.com/picopicodragon/Fx_II/actions/runs/47249856899) 442 passed/1 warning、14JS、Windows204 focused/442 full/14JS。
position-safe deployment前後4通貨flat、executor true、orders0、unresolved0、execution=false、processoptin=false。DB backup integrity確認済みとの報告。4×7足150本、W1/MN1 closed。phase2 new tech2 old161 paired0 calibration0 integration34行、収益精度改善未証明。詳細CURRENT_STATUS。新fundは当時未確認。初回postcheck AUDUSDObserverのpath引数不足、読み取り修正版で成功（製品障害ではない）。
## 2026-12-04 Windows Update復旧
計画停止。0/4 primary stale→4/4復旧、Executor未接続はEA未割当を目視、別USDJPYに設定後3/3接続成功、heartbeat1.36/.37/1.37秒、orders0、enabled=false、trade_allowed=false、v1.020。研究6/11、発注OFF。停止開始/復帰の正確な時刻は次回ログから確認。メモリ95.5→51.1→41.6%観測。テスト基準維持。
## 次回予定
12-07評価は下記に追記済み。週末休場と稼働時間を分離。12-10 11:30、12-17 11:30、2027-01-02 11:30はそれぞれ1週/2週/30日基準（実施時刻は操作者に合わせ記録）。12-06の72hは12-07評価に統合。新規評価は追記、旧結果の誤り訂正は理由を残す。

## 2026-12-07 09:25:47 JST 経過評価
根拠: 操作者提供 evaluation_20261207_092547.json (802094 bytes), API errors 0、運用HEAD 46c408a20e6f2b88bd2f5fdfe718654f048c97ce。全体93.9297h、Phase II約69.9297h。市場モデル上の完了分2735分/Phase II 1310分。全4同時2717/2735=99.34%、USDJPY/AUDJPY/AUDUSD各2721、MXNJPY2717。12-04 14:25–14:38計画停止相当13分を除く全4同時2717/(2735-13)=99.82%（観測分子は不変）。Phase II 1297/1310=99.01%、計画停止除外100%。ERROR0、WARN AI32/news20/feed11、recovery11。前回観測率は暦分母、今回は市場モデル分母で直接比較不可。
現在4/4 ready、executor true v1.020 enabled/trade_allowed false、orders0、未解決0、発注/opt-in false、研究ON、premium OFF。仮想150000円、risk1.51%、daily3%、DD8%、leverage cap5、confidence.65。swap manual ready false、期限切れ。settlement4621、履歴連続、実付与未検証、adjustment -30円帰属不明。PC CPU1.7%、RAM50.7%、SSD60℃ healthy。
新AI233（tech101/fund132）、旧161（tech101/fund60）。最新4×2 Phase II、4×7足、W1/MN1 confirmed_closed。方向的中率旧15m21/40=52.50%, 1h17/40=42.50%, 4h20/40=50%, 24h21/28=75%; 新15m59/121=48.76%, 1h51/112=45.54%, 4h52/93=55.91%, 24h/7d評価なし。新tech spread控除平均 -2.954/-3.500/-1.689bp、fund -1.782/+1.863/+4.441bp。旧新の時期・対象差あり。paired同一新requestの総合方向vs horizon: n111/102/82、旧型48.65/44.12/51.22%、新47.75/45.10/52.44%、全時間軸で両方平均net負。校正52区分、最大n12、合格0。新評価1165 horizon件中 observed499/missing338/pending328（休場を含む、原因別未集計）。統合68中有効0、origin不一致56、鮮度12。通貨bias20中有効0。MT4 lead16 usable0（origin>5分）、local4 usable0（aligned history不足）。累積lead 1h166/344=48.26%、4h160/332=48.19%、24h24/80=30%、7d0。
累積研究9件（8 closed/1 open）、A6 closed -1085.9148円(-.723943%)、勝率33.33%、PF.39836、平均-180.9858円、DD.9277%。D2 closed +721円(+.480667%)、平均360.5円、DD1.2191%、open1、PFは損失標本なしで未算定。他4は0。期間内決済はA1 -348円のみ、期間内新規A/D各1。A id8 12-04 08:38:08 BUY USDJPY .01 entry160.905 TP161.400 peak161.165(+260円)、22:30:06 SL160.557(-348円)。旧6決済全同一、未armed。D id9 12-04 14:58:15 MXNJPY BUY .37 entry8.118 SL8.086 TP8.166 peak8.146(+1036円)、新11全open/unarmed、現在評価損益未抽出。17 trialsは2cohort、独立取引ではない。混合policy、選定未成立。
全期間hourly候補2160、eligible2、除外2158: context1307、adverse335、AI/EMA313、swap70、その他133。Phase II近似1008中eligible2。現在48候補eligible0、swap40/F closed-bar8。swap gateは全戦略evaluateに存在、Fの先行gateで8件は別理由。実デモ新規発注0、AUDUSD決済+840円は期間全体内・Phase II前（raw timestamp境界bufferで重複表示されるため二重計上禁止）。残高/equity5000597、開始equity4999992から+605円、前回cutoff以降変化なし。
API期間250完成、tech202/116.202492円、fund48/46.30446円、合計162.506952円。Phase II近似134完成/110.64492円。月累積361.72272円、残2638.27728円、API72h暦線形推計1160.11円。市場稼働時間を22×24hに換算した参考値全期間1882円/Phase II2676円（休場中fund費用も含み過大推計の可能性、請求額でない）。週末込み推計だけで余裕判断しない。
開発目標101倍、252日仮定日利1.84827%、月利46.90169%。現行データで実現可能性未証明。Aの負期待値、候補頻度、統合時刻、目標前利益保護、swap gateが研究課題。日次幾何収益/回復/破綻推計は十分な連続評価損益・標本なし、算定しない。安全制約を変更しない。原始JSONはPC側に保管、文書のみ更新。次回12-10 11:30を基準、swap更新は先行。追加研究設計は提案、未承認・未実装。

### 12-07 スワップ復旧追跡
操作者提供の読み取りAPI結果。初回登録はexpiry=12-09 09:47:29 JST、ready=false。コード上、有効な登録と日数basisの適格性は別。再登録後 ready=true、basis=assume_daily、date=2026-12-07、expiry=2026-12-09T09:57:27.293143+09:00、eligible=true。研究ON、発注/opt-in false。候補48中成立0、context26/adverse8/F closed-bar8/AI-EMA6、swap理由0（先の40件から解消）。他gateの緩和なし。実付与・入力値の公式値との一致は独立確認していない。次回失効前更新、12-10評価継続。原始評価のcutoff/成績は変更しない。

## 早期実装時点の記録（2026-12-07、配備前の履歴）
G_FUND 4h、H_TECH 1h、I_HORIZON 1h逆行/4h回復（15m回復確認）、J_DIVERGENCE 同一60m整合・乖離縮小0.2以上、K_PROPAGATION 先行モデルまたはfund更新代理（価格反応0.25ATR以内）、L_ADAPTIVE train30/holdout20の局面別選択（不足時待機）を独立仮想bookに追加。既存6book/48候補と新6book/48候補はAPIで分離（shadow_research）。新規全bookは同一既存TR20主方式・11比較、追加PRE-BE（0.5ATRで建値）/PRE-ATR（1ATRでpeak-ATR）/PRE-50（1ATRでpeak半分保持）は別tableで将来entryのみ比較、SL/TP優先・観測quote決済。gate診断は独立評価可能な条件とfirst reasonを記録、依存数値判定は未評価を明示。共通60分反実仮想はhour単位重複除去、実観測bid/ask・追加1pip stress、欠損はmissing、取引成績とは別。CTRL_AGREE_60は方向一致の診断対照で独立bookなし。新戦略は両contextの安全性・鮮度・重大risk、swap、損失/lot/cooldown上限を維持し、方向一致を戦略別に変更。H1 ATRの半分をstress幅仮説とし予測値とは区別、risk枠の20%を費用予約、負swap1日と追加1pipを合算確認、正swapを期待値に加えない。予測元時刻の期限で決済。Kはニュース配信時刻ではなくAI更新代理、因果未証明。Lは未成熟なら選択なし、固定最初30件と共通時刻cutoff後20件、固定TP試行のcost後Rを比較、train winnerをholdoutで反証しrunner-upへ後付け変更しない。API追加なし、MT4/発注経路変更なし。既存DB履歴は維持、追加tableのみ。UIに独立研究と薄灰entry枠。運用反映はCIとWindows安全配備後。閾値は固定探索仮説で収益性未証明。

配備前の実装候補記録（履歴）: develop/v0.4.0-disagreement-research @ 69dcf8ccc565c8565e48c94765752165a436d35b。CI run 47730106022 success（Python451 pass、JS14 pass、PowerShell parser成功、既知StarletteDeprecationWarning 1件）。運用版は46c408aのまま、Windows配備・実測確認待ち。文書branchはコードを変更しない。最新CIと運用SHAを実作業時に照合する。

最終CI証拠: 69dcf8ccc565c8565e48c94765752165a436d35b / run47730106022 / job146337269092 success。Python451 passed, 1 warning in 85.25s、JS14 pass/0 fail、PowerShell parser成功。Windows MT4実データ・起動・新book・候補・描画・収益性は未確認。productionは46c408a。Windows一括安全配備が次工程。

## 2026-12-07 Windows安全配備完了（最新状態）
ユーザー提示のWindows実行ログ: ALL RESEARCH DEPLOYMENT PASS。運用 develop/v0.4.0 @ 69dcf8ccc565c8565e48c94765752165a436d35b、GitHub branch HEADも照合済み。旧46c408aからfast-forward。Windows重点213 pass (12.10s)、全451 pass (33.13s)、JS14 pass/0 fail、既知StarletteDeprecationWarning各1件。4/4 ready、Executor接続true、実注文0、demo execution/process opt-in/research execution=false、研究ON、A〜F 6book/48候補、G〜L 6book/48候補、11+3決済比較、shadow errors 0、AI policy ai_quality_phase2_v1。既存仮想保有1→1、実broker positions 4ペアFLAT（配備前）、position-safe PASS。DB backup: LOCALAPPDATA/Fx_II/StrategyValidation/20261207_105426_bf7b2830/production_backup、同階層position_before.json。10:54:26 JSTはbackup/validationディレクトリ識別時刻であり正確な新cohort開始・停止時間ではない。次回DBのbook.started、cycle/quote timestampで確定。未追跡2ファイルは維持。新book各150000円、決済/保有0。旧A6決済 -1085.9148円、D2決済 +721円/保有1（為替損益、費用込みとは別）。新48候補すべて除外: fundamental context10、technical context10、forecast direction/confidence9、adaptive8、cross-horizon4、combined risk2、server provenance2、origin alignment2、fund-first transition1。first reasonのみで全gate頻度ではない。Lのtrend/range_or_transition各G〜K標本0、選択なし。配備成功は研究収益性の証明ではない。server provenance欠損の原因、複合risk除外の詳細、反実仮想の成熟、UI実描画、実際の新規entry/exitは未確認。swap ready=true、失効12/09 09:57:27.293143 JST、公式最新値・日数前提を失効前に確認更新。12/03 11:30の全体基準と12/04 Phase II基準を維持、G〜Lは独立cohort、次回12/10 11:30 JST評価。発注OFF、研究ON、不要な再起動なし。次回評価で新table disagreement_events/disagreement_pre_exits とshadow_researchを含める。文書専用branchの更新にWindows再配備不要。

### 2026-12-07 UI-001 実描画確認
ユーザー提示のWindowsブラウザ画面（AUDUSD、H1、表示100本）でSELLエントリー▼の明るい灰色枠を目視確認。運用SHA 69dcf8ccc565c8565e48c94765752165a436d35b の fxii/static/research.js はBUY/SELL共通のentry描画で strokeStyle='#D1D5DB'、lineWidth=1、strokeTextを使用し、close ×を対象外とする。AUDUSD H1 SELL実描画PASS。BUYおよび他3ペアの個別画面は未提示であり、全組合せの実描画確認とはしない。追加コード変更・Windows再配備不要。前回文書更新 b42c12975150d823e54146020381693393ab1175 のCI run47732505401 successを確認。

## 2026-12-07 戦略履歴推移 UI（実装候補・配備前）
資産・損益の直後に戦略履歴推移タブ。A〜Lの主仮想取引のみ、口座/server厳密分離、認証GET /api/strategy-history?days=1|7|30|90|0。既存strategy_books/trades/evaluationsをquery_onlyの一貫read transactionで集計し、DB schema/書込/売買条件/EA/API呼出予算は変更なし。累積為替損益・仮定Swap合計切替、元本比収益率、決済件数、為替勝率、確定損益DDを実時間階段線で表示。期間開始前の累積を維持し、book開始前は空白、決済0の勝率null。日別候補成立時間は保存済みhourの1件以上適合、観測時間と部分評価を別記、未観測日空白、JST。表示戦略選択、A〜F/G〜L、カーソル、全戦略一覧、最新100主取引（期間内建て/決済または保有中）を表示。比較決済試行・反実仮想・実MT4損益は除外。観測最大DDは既存book値、確定DDと区別。過去含み損益は保存されておらず復元しない。表示中のみ60秒更新。現行運用69dcf8cを維持し、CI成功後PositionSafe配備。既存研究開始日をリセットしない。

履歴表示範囲は最古のbook開始以降に制限して不要な開始前空白を減らす。日別候補点はその日の最後の保存評価時刻、欠損日をまたいで接続しない。概要の戦略数表記も12に整合。

戦略履歴推移の配備候補: develop/v0.4.0-strategy-history @ dc6ba02b7b73daed8bf1165ab0e7b3648f87fcf1 / CI run47734192324 success（Python454 pass、JS15 pass、PowerShell parser成功、既知警告1件）。運用69dcf8cのまま。Windows安全配備・実データ描画未確認。文書専用branch変更は再起動不要。

最終CI: dc6ba02b7b73daed8bf1165ab0e7b3648f87fcf1 / run47734192324 / job146350280233 success。Python454 passed, 1 warning in 85.67s、JS15 pass/0 fail、PowerShell parser成功。既存戦略・発注・DB schemaに差分なし。Windows実機は未配備、実データとブラウザ描画の確認待ち。

## 2026-12-07 11:30頃 JST 戦略履歴推移・Windows配備確認（最新）
運用 develop/v0.4.0 @ dc6ba02b7b73daed8bf1165ab0e7b3648f87fcf1。GitHub運用refも同SHA確認。ユーザー提示ログ STRATEGY HISTORY DEPLOYMENT PASS。Windows focused216/full454 pass、JS15 pass、既知StarletteDeprecationWarning1件、5期間(1,7,30,90,0)認証GET全PASS、12/12 book status ok。MT4全4ペアflat（配備時）、Executor接続true/orders0、発注false/process_opt_in false、研究true、旧6+新6book、shadow errors0、manual swap ready true。旧研究open1→1保持。DB backup LOCALAPPDATA/Fx_II/StrategyValidation/20261207_112836_2fa1a979/production_backup、同階層position_before.json。停止/復帰の正確な時刻は次回DB/logから算出。未追跡2ファイル維持。
配備後の全期間API: 各元本150000円、A closed6/open0/為替損益-1085.91円/収益率-0.7239%/8点、D closed2/open1/+721円/+0.4807%/4点、G closed0/open1/0円/2点、その他9 book closed0/open0/0円/2点。計8決済/2保有（独立仮想bookであり実MT4ではない）。Gの初回仮想建玉は画面上AUDJPY SELL 0.02 Lot。新G〜Lの決済標本0、優位性未評価。候補成立時間は保存済み時間別評価であり全entryイベント数とは異なる。
ユーザー提示3画面で資産・損益直後のタブ、6グラフ、12戦略選択欄、戦略別一覧、取引一覧、カーソル位置詳細行、未開始期間空白と未決済勝率未評価を目視。期間切替のAPIは全5種確認、ブラウザで全5種切替/個別選択/60秒更新/カーソル近傍ラベルの実操作は未確認。画面右端日時ラベルが一部切れて見えるため次回UI改修候補（未実装）。件数/時間軸の小数目盛も整数化候補。重複ゼロ線は戦略選択で識別可能。含み損益の過去連続時系列は今回の対象外。
画面口座残高5000597円、含み0円、API使用額370.99円（表示値、予約等の内訳未確認）。12/03 11:30全体基準、12/04 Phase II基準、12/07 G〜L独立cohortを維持。12/09 09:57:27 JST swap期限前に更新、12/10 11:30次回評価。研究継続、実発注OFF、追加再起動不要。今回の追記は文書のみ。

## 2026-12-07 戦略名ロールオーバー説明（配備前）
戦略履歴推移の上部凡例と戦略別成績一覧のA～L名称に、非モーダルのツールチップを追加。マウスを重ねると名称・簡潔な研究仮説・共通注意を表示し、離れると閉じる。Tabフォーカス・Escape・タッチ時の名称タップにも対応。グラフ表示は独立したチェック欄で切替。説明は現行strategy_research/disagreement_research/rollover_strategy/pullback_strategyの実装に基づく。G/Hは方向一致不要でも両AI安全性を確認、LはG～Kの相場状態別学習30件・独立検証20件の条件を満たすまで待機。静的HTML/CSS/JSのみの機能差分、売買・DB・API・AI費用は変更なし。FastAPIのFileResponse/StaticFilesによる配信のため、CI確認後に静的ファイル差分のみfast-forwardしブラウザ強制再読込、Fx_II/MT4再起動不要。Windows実描画未確認。

CI run47737889946: Python454/454、JS16/16成功。run47737959921: JS16/16成功、既存test_local_macro_import_requires_permissionのみ失敗（453 pass）。ファイルmtimeと観測時計の境界依存が疑われるため、試験fixtureのみmtime/nowを明示し、未来/期限切れ拒否も追加確認。製品のmacro取込条件は変更なし。再CI待ち。

戦略名ロールオーバー説明 最終配備候補: develop/v0.4.0-strategy-help @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。CI run47738420781/job146363786733 success: Python454 pass、JS16 pass、PowerShell構文成功、既知警告1件。中間CIの既存macro時刻依存試験1件失敗をfixture時刻固定で解消（原因は時刻境界依存の疑い、製品コード変更なし）。運用dc6ba02維持、Windows静的ファイル反映・ブラウザ実描画待ち。変更対象はstatic3、tests2、docs8のみ。再起動不要。

## 2026-12-07 12:50–12:52 JST 戦略名ロールオーバー説明（Windows配備・凡例実描画確認済み）
上記配備前記録を更新する。運用 develop/v0.4.0 @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。ユーザー提示PowerShellログ STRATEGY HOVER HELP DEPLOYMENT PASS: dc6ba02からfast-forward、差分static3/tests2/docs8のみ、隔離worktreeでNode 16/16 pass、live UI verification成功、GitHub push成功。GitHub運用HEADを直接照合済み。CI run47738420781成功（Python454、JS16、PowerShell構文。別のpush run47745081750もcompleted/successを確認）。Windows側で今回のPython全体試験を再実行した証拠はない。再起動なし、研究継続、MT4発注無効は操作者ログによる。
ユーザー提示12枚のChrome実画面（取得時刻12:50–12:52 JST）で上部凡例A〜L全12名称の個別説明・色・共通注意・画面内表示を確認。4ペア価格更新、12/12戦略、7日グラフの表示を確認。戦略別成績一覧でのhover、Tab/Escape/タッチ、他の画面サイズ、全操作の実機検証は未報告（凡例・一覧の自動テストは成功）。右端日時ラベル欠けと整数目盛は既知の別改善候補。UIの確認は収益性の検証ではない。G〜Lは独立shadowで評価継続。既存の研究ON/デモ発注OFF/実口座禁止/予算3000円/追加精密レビューOFFを維持する方針に変更なし。今回の文書更新では運用コード、DB、設定、評価基準を変更しない。

## 2026-12-07　出来高と建玉による戦略判定

CFTC本番APIでJPY・AUD・MXN各6週を取得。CME公式PDFの自動取得は検証環境でHTTP 403。確報形式・ローカルCSV・基準時刻・欠測・方向反転を回帰試験。Windows実機は未検証。 [仕様詳細](SPECIFICATION.md)

実装 b6b638e28e94a1615beaa74908ba4450fe2a356e。ローカル全460件・JS16件成功。Chromiumで期限切れ、欠測、COTによる新規見送り表示を固定データで検証。Windows CI [run 47752594955](https://github.com/picopicodragon/Fx_II/actions/runs/47752594955) 成功。操作者Windowsでの配備・実口座接続下の表示確認は未実施。

## 2026-12-07　出来高のチャート表示

ティックの0回・欠測、通貨ペアの脚選択、COT負値、期限切れ、チャート順をJS回帰試験に追加。

## 2026-12-08 同一画面内グラフ縦カーソル連動

チャート・資産/損益・戦略履歴推移の縦点線を時刻基準で同期。操作元の横線・ツールチップは従来通り。範囲外・非表示・時差不明時の異なる時刻基準間は非描画。詳細は [仕様](SPECIFICATION.md)。静的JS/CSSのみの機能差分、売買・データ・設定の変更なし。Node UI試験20/20成功（既存18＋新規2）。Windows実表示とCIは未確認。静的ファイル更新とブラウザ強制再読込で反映、サービス・MT4再起動不要。


## 2026-12-08 次世代研究基盤 v1
現行12戦略・実行制御と独立する前向き研究、費用・要因・統計検証、AI提案（初期OFF）、学習区間のみの自動閾値探索を追加。配備・検証・制約・未導入機能は [次世代研究仕様](nextgen-research.md) を参照。実測成績とWindows配備は未確認。

## 2026-12-08 次世代研究モデル統合
TimesFM 2.5（BigQuery AI.FORECAST、3.0選択可）と TA-Lib 0.6.8 の実ライブラリ接続を実装。既存12戦略に研究専用の追加条件26件、独立指標18件、計112初期仮説。既存データ・発注経路は不変。クラウド初期OFF、ADC認証と課金有効プロジェクトが必要。1時間1ジョブ、日24/月400、64MiBスキャン制限、金額の上限ではない。予測精度・費用は実測蓄積後に評価。独立AI討論は保留。配備ブランチ develop/v0.4.0-nextgen-models、Windows隔離試験・MT4安全確認・本番接続は別途必要。詳細は [nextgen-models.md](nextgen-models.md)。旧記述の未導入・依存追加なしはこの統合版では更新された。

## 2026-12-08 TimesFM プロジェクトID取得元の変更（次回Windows配備予定）
ユーザー環境変数 `GOOGLE_CLOUD_PROJECT_ID` を唯一のプロジェクトID取得元とする。Windowsは現在の実行ユーザーの永続環境変数（HKCU\\Environment）を読み取り、古いプロセス環境やシステム環境、旧JSONのproject値にはフォールバックしない。非Windowsは同名の環境変数を使用する。未設定・不正値の場合はクラウド予測を実効停止し、TA-Libと既存研究・データは維持。新規設定JSONはprojectを保持しない。既存JSONのmodel/location/enabledはそのまま互換読込する。認証・課金はADCの既存設定を維持し、プロジェクト変更時はADC quota projectも合わせること。CLIは `python -m fxii.nextgen_models --location US --model "TimesFM 2.5" --enable`（旧--projectは環境変数との一致確認のみ）。次回配備ブランチ `develop/v0.4.0-nextgen-project-env`。本変更のWindows反映は次回作業と同時に行い、現在稼働中の本番は変更しない。

## 2026-12-08 Polymarket 研究
[詳細仕様・運用条件](polymarket.md)。独立予算0円、ローカル加工、A–L比較、外部AI派生情報は別許可、発注不可。Windows配備・実データ検証待ち。

### Polymarket研究拡張（2026-12-08）
建玉、履歴バックフィル、5m/1h/4h/24h変動、マクロ分類、全12戦略の候補比較と探索的過去検証、専用UIを追加。0円、外部AI・発注の許可は独立。詳細・限界・設定は docs/polymarket.md を参照。実データ・Windows検証は配置後。

### 自律戦略研究ラボ v1（2026-12-08）
DSR、固定6区間・学習限定walk-forward、別モデル反証、全試行記録、研究Champion/Challenger、保存時点の実Bid/Askによる再現、HAC・多重検定・ブロックbootstrap、相場環境別・名目Swap・品質評価、縮小volatility/Kelly研究、段階管理、日次API/UIを追加。既存12戦略・予算・発注制御を維持。制約、全16機能、検証基準、運用は docs/autonomous-research-lab.md 参照。統計的優位性・実決済・Windows配置は別途確認。

自律ラボ変更の開発環境検証：研究ラボ9件、既存次世代研究5件、Polymarket8件、モデル関連9件（TA-Lib実体試験を除外）、グラフUI20件の計51件が成功。TA-Lib実体確認は開発環境のライブラリ未導入のため未完。Windows配備時に依存導入・全pytest・UI回帰（Node利用可能時）・MT4読み取り検証を実行する。独立AIの試験はモックによる別モデル・別呼出し・将来データ非開示の確認であり、実APIの疎通または収益性を証明しない。


### 2026-12-09 途中監査改修
詳細・制約・未確認事項は [interim-audit-20261209.md](interim-audit-20261209.md) を参照。既存発注制御は維持。Windows配置前に全回帰を実施。

2026-12-09 Windows隔離回帰：重点217件成功、全492件中491件成功・1件失敗（4h追加4ルールに対する旧112件期待値）。116件および4ルールの内容を検証するテストへ修正し、該当テストの開発環境再実行成功。本番配置前にWindows全回帰を再実行する。


## 2026-12-10 第12日監査対応（研究専用）
- 口座別の証拠・損益・予測を混合せず、旧口座の研究集計と12戦略履歴を参照可能にする。AI仮説のみ新規時刻で継承し、結果・許可・Polymarket仮説は継承しない。旧口座の未確定予測は旧口座の観測でのみ評価する。
- 独立AIは立案直後の論理反証と訓練結果反証を別記録。既存の独立AI予算枠を共有し、統計的昇格条件を緩和しない。新口座のAI許可は明示操作が必要。
- ログオン時のMT4/Fx_II起動タスク、CSV読取の短時間再試行、口座変更のGmailイベント、観測間隔・決済期限超過の監査、BLS許諾済みローカルICSの更新を追加。観測間隔は休日を含み、ネットワーク障害の確定値ではない。
- MT4発注禁止、OpenAI月3000円、Google Cloud月1000円、Polymarket月0円の既存制約を維持。市場データ欠測を架空値で補完しない。CME等の取得許諾・供給、完全な口座非依存データ基盤、欠測期間のティック復元、Polymarket対象探索拡張、詳細レジーム分析は未完了。
- 開発環境では研究関連 unittest 14件とJavaScript構文確認を通過。Windows稼働検証・ログオン起動確認は配備時に実施する。実口座・実発注への移行は対象外。
- 配備は develop/v0.4.0-day12 の確定コミットを scripts/deploy-nextgen.ps1 -UnattendedFlat で使用し、MT4注文ゼロを確認する。既存のデータベースをバックアップし、同一口座の明示AI許可を維持する。scripts/register-recovery.ps1 -Terminal で既存MT4実行ファイルを指定する。


## 2026-12-10 v0.5.0 研究基盤拡張（非発注）
- market-research.sqlite3 に市場データ、観測特徴量、予測、仮説、観測Bid/Askを情報源・通貨単位で保存する。口座別の取引、実績、権限、既存統計ゲートは維持。過去足はMT4が既に出力するM5/M15/H1/H4/D1の直近最大150本、原本のブローカー時刻で保存し、DSTを推定しない。欠損ティックを作らない。既存履歴からの移行は重複排除・原本非破壊。
- BLSに加えBEA公式JSON (https://apps.bea.gov/API/signup/release_dates.json) を独立取得し、明示時刻のみ統合する。BLS欠損をBEAで解消したとは扱わない。Polymarketは公式Gammaタグ/イベントの探索を追加し局所研究・0円・利用許諾制限を維持する。
- 先物既存終値CSV/日次取得経路を維持し、5/20日出来高平均・建玉変化率を追加。レジーム別ベースライン評価、同一1h結果のAI判断不一致比較、固定1/2/4/8/12/24/48/72h決済比較とMFE/MAE、H1簡易過去検証を追加。探索的評価であり昇格・発注に使用しない。決済比較は期限別に標本が異なるため同等性を主張しない。
- 次世代研究画面のv0.5欄に品質・欠損間隔・比較結果を表示する。欠損数には市場閉場を含む。任意のDuckDB/Parquetエクスポートは別途依存ライブラリが必要で未実機検証。
- 未完了: MT4の150本超/M1自動取得、全カレンダー情報源、先物データ供給の確立、レジーム別DSR・動的モデル、信頼度加重比較、全決済方式の統合、完全な口座非依存研究運用、品質取得率・閉場分離・通知、追加分析ライブラリの統合。外部配信の成功や許諾を保証しない。
- ローカル検証: v5 4件・次世代5件・研究ラボ9件・Polymarket8件、Python/JS構文。pytest未導入のため全回帰はWindows配備で実施。v0.4.0基線5c5608b12f4f42070030d4120e017cc30f431fb9から develop/v0.5.0-research を -UnattendedFlat -StartPaper で配備、DBバックアップ、MT4発注禁止、既存予算維持。


## 2026-12-10 v0.5.0 研究拡張・残存対応第2版
- 市場アーカイブをAI分析時刻から分離し、約5分間隔を目標に収集・移行する。MT4 Bridge/Observerは既存150本チャートを維持し、M1/M5/M15/H1/H4/D1の確定足最大5000本を15分周期で別ファイルに出力。履歴供給とブローカー時刻は実機依存。EAはMetaEditorでコンパイルし原本バックアップ後配置する。Executorは変更しない。
- 共通市場DBだけで1時間後の観測Bid/Ask評価を行う独立分析を追加。AI不一致比較、過去の確定成績を用いる縮小推定の優先判定、レジーム別DSRと固定14観測日ブロックを研究専用で追加。既存昇格ゲート・口座別取引・AI権限は変更しない。全戦略エンジンの完全独立化・自動昇格連携は未完了。
- 観測の連続性が確認できる同一24時間パスに固定SL/TP、建値、トレーリング、SL幅0.75/1.25倍を追加。スワップ/AI反転/ATR動的決済などは未完了。品質鮮度表と既存Gmailイベント警告を追加。閉場識別・成功率は未完了。
- FRB/BOJ/STAT_JP/RBA/ABS/BANXICO/INEGIの許諾確認済みローカルCSVを取り込む。FXII_HOME/calendar/<source>.csv、列 at (ISO8601 offset必須),title,permission (confirmed)。自動ネット収集はBLS/BEAのみ。先物供給の確立は未完了。
- requirements-research.txt と fxii.research_toolchain を追加。DuckDB/Parquet/Polars/scikit-learn/ruptures/hmmlearn/Optuna/Backtesting.py/Alphalens/QuantStatsを呼ぶ独立の探索CLI。依存を別venvへ導入し、python -m fxii.research_toolchain <新規出力ディレクトリ> で実行。モデル・探索は訓練区間のみ、成績は別区間、共通時点3資産以上のIC。ライブラリ実行・Windows互換性は未検証。実時間エンジンへの統合や昇格には使用しない。
- 関連 unittest 29件（新規3、v5 4、次世代5、研究ラボ9、Polymarket8）およびPython/JS構文確認。pytest・追加依存不足により全回帰と追加ツール実行はWindowsへ。MT4発注禁止・既存予算・既存証跡を維持。全項目完成ではない。


### 2026-12-10 v0.5.0 deployment regression correction
Windows candidate 4eebea1b: targeted 217 passed; full regression 498 passed / 1 failed (`test_month_not_minute`). Deployment stopped before production merge. Preserve public chart frame contract: `M1` rejected, `MN1` monthly unchanged; only `research_M1` accepted for minute research. Missing research M1 is empty, never substituted by another frame. New regression covers rejection, monthly separation, missing and received research feed. Local focused unittest 8/8 passed; full Windows regression and EA installation remain required. No order permission changes.


### 2026-12-11: v0.5.1 feed resilience and network observation
Research EA exports one due frame per minute, retries unavailable history after 120 seconds, stages complete closed-bar CSV and replaces only on successful FileMove. Normal chart exports unchanged. Research feed status transitions retained for 30 days and exposed in research report; counts and last ingest displayed. Host aggregate RX/TX rates from OS counter deltas (not process attribution); reset or missing intervals shown unknown. Polymarket slow request (>=3s) defers backfill, extends next cycle to 900s; normal 300s, at most two backfills per cycle, no new requests. No change to order permissions. Windows compile, reload and full regression required.


### 2026-12-11 v0.5.1 chart correction
Windows deployment 0602ca0: 501 Python tests passed, UI tests passed, EA compile and placement passed. Network counters returned valid rates; missing networkChartCursorLabel caused plot to throw and clear existing resource chart. Add matched wrapper/tooltip, linked cursor, kbps units, separate network draw failure handling, and markup regression. Research API initially unavailable after MT4 restart; later screenshots show four fresh pairs, archive status requires recheck. No EA or order changes in chart hotfix.

## 2026-12-11 第13日監査対応
研究専用の回数制限・呼出制御・技術比較・監視の仕様と未完了の範囲は [第13日監査改修](day13-research-upgrade.md) を参照。発注許可は変更しない。


## 2026-12-11 第13日追加改修
詳細と制約は [day13-extension.md](day13-extension.md) を参照。研究専用・発注不可。全履歴再現・外部データ供給・実機ETWは未証明。


## 2026-12-11 第13日残存研究改修
詳細は [day13-completion.md](day13-completion.md)。H4変化率、重み探索、保存計画再評価。研究専用、実データ供給・ETW集計確認未完。

## 2026-12-12 Free AI research candidate
See [free AI research specification](free-ai-research.md). Optional research-only adapters, default OFF; no paid budget or execution changes. Live verification pending.
