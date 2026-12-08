# Fx_II 現行状態
更新: 2026-12-07 JST。仕様原本 [SPECIFICATION.md](SPECIFICATION.md)。以下は最終報告時点でありリアルタイム監視ではない。
## 最新実装基準（2026-12-07 12:52 JST報告）
運用 develop/v0.4.0 @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03（GitHub HEAD照合済み）。戦略名ロールオーバー説明のWindows配備・凡例A〜L実描画確認済み。詳細は末尾の最新検証記録を優先。文書専用branchは未統合、運用PCに文書のみのpullは不要。
## 実装基準
旧Phase II配備時の記録: 運用 branch develop/v0.4.0、旧SHA 46c408a20e6f2b88bd2f5fdfe718654f048c97ce、Phase II branch develop/v0.4.0-ai-quality-phase2。CI run 47249856899 success、Python 442 passed/1 StarletteDeprecationWarning、JS14 pass、Windows focused204/full442、ユーザー報告。文書専用branch develop/v0.4.0-specification はこの実装を親とする。運用PCのHEADを変更しない。GitHub private。
## 運用
- 全体評価開始 2026-12-03 11:30 JST、Phase II 12-04 11:30頃。12-07 09:25:47評価完了。次回12-10 11:30基準。評価基準リセット禁止。
- 4通貨 ready 4/4（再起動復旧時の画面）。研究ON、6books、11方式、66理論比較、primary TR20。デモ自動発注OFF、process opt-in false、追加精密レビューOFF、3,000円/月、仮想元本15万円。
- Windows Update 12-04午後、MT4未連携→価格4/4復旧→Executor用EA未割当を目視、別USDJPYへ再割当、最終診断 ExecutorConnected=true、orders0、enabled=false、trade_allowed=false、v1.020。3サンプルheartbeat経過1.36/0.37/1.37秒。最後の証拠はユーザー提示。長時間正常性未検証。MT4プロファイル保存を案内、保存完了の明示報告なし。
- 再起動後画面の使用額283.63円（予約込み得る、後続未確認）、メモリ41.6%（再起動前95.5%）。残高表示5,000,597円、最終注文数0。最新swap期限は画面報告12-06 11:47頃、API再確認必要。12-07評価時更新。期限切れは研究の新規候補を制限し得る。
## Phase II展開時点（再起動前）
全4×7足150本=4200、W1/MN1 confirmed_closed、quote age .91–.97秒。新phase technical USDJPY/AUDJPY 2件、旧161件、paired0、calibration0、integration34行（eligible数ではない）。他2technical/全fundamental新phase更新は当時未確認、後続評価で確認する。API252.5844円（残2747.4156）、premium false。新精度向上は未証明。
研究 A_TREND closed5/open1、累積価格実現損益-737.9148円、D_CARRY closed2/open0 +721円、他4取引なし（当時）。11方式新cohort実績は未成熟。実際の現時点の仮想open数は再取得する。
## 安全と未解決
実MT4 order送信なし、実口座禁止。公式swap自動取得未許可・実付与未確認。手入力swapは仮定。外部feed未稼働、BLS 403、model16 usable0（評価時点、永続判定ではない）。Phase II統合は診断のみ。短期統合鮮度の制約、500件/30日report制約の検証が必要。
Windows保護backup: LOCALAPPDATA/Fx_II/StrategyValidation/20261204_112925_6a0b1593/production_backup（報告）。同階層 position_before.json。未追跡 api_results_20261130_104229.txt と "bject -FilePath" は内容未確認、削除・commit禁止。原始ログはPC側、ここに秘密や生口座情報を保存しない。
## 12-07 09:25:47 最新実測（上記12-04記述に優先）
4/4 ready、Executor true/0/false/false、発注OFF、研究ON、premium OFF、budget361.72272/3000円、RAM50.7%。swap期限切れ（manual_swap_ready=false）、settlement4621、実付与未検証。全4同時2717/2735=99.34%、計画停止13分除外99.82%。ERROR0。新AI233/旧161、全4 tech/fund更新、W1/MN1確認済み。統合68中有効0（origin56/鮮度12）、校正0、lead16/local4 usable0。A6 closed -1085.9148円、D2 closed +721円/open1 MXNJPY .37、新11方式比較未完。実MT4 flat、残高5000597円、新規注文なし。現在候補0/48（swap40/F evidence8）。詳細VALIDATION_HISTORY。
## 12-07 スワップ更新後の追跡確認（09:57:27登録、操作者提示API結果）
初回更新は期限12-09 09:47:29にもかかわらずready=false。現行manual_swap.py/demo_transport.pyの条件を確認し、日数前提を再登録。最終manual_swap_ready=true、basis=assume_daily、date=2026-12-07、expiry=2026-12-09T09:57:27.293143+09:00、swap eligible=true。1日分仮定であり公式1日分確認・実付与検証ではない。研究ON、発注OFF、opt-in false。候補48/eligible0、context26/adverse8/F closed-bar8/AI-EMA6、swap除外0。候補の最初の除外理由であり全gate集計ではない。09:25評価値は履歴として維持。
## 12-07 新研究要求承認
AI方向不一致の時間軸差・転換兆候としての利用、取引機会拡大、独創的仮説を正式研究対象へ追加。G〜LはWindows配備済み、収益性検証中。既存6戦略/11方式・発注OFF・予算/リスク・DB維持。詳細 [ai-disagreement-research.md](ai-disagreement-research.md)。
## 次の行動
12-09 09:57:27 JSTの失効前に最新公式値と付与日数を確認し更新。日数不明なら無理に1日分としない。発注OFF、研究ON、DB/評価基準維持。承認済み新研究は12-07安全配備完了。その他不要な再起動を避ける。次期設計はROADMAP、未承認の提案は実装しない。[ROADMAP.md](ROADMAP.md) と [HANDOVER.md](HANDOVER.md) 参照。

## 12-07 早期並行研究方針
12-10評価を待たずG〜Kの独立shadowを段階的に実装・検証する方針。既存A〜F/11決済方式、DB、評価開始時刻、発注OFF、予算・安全上限を維持。新研究は独立開始時刻と共通期間対照を記録。Lは独立検証後。必要な安全配備停止は記録し、CI・Windows検証前に稼働済みとしない。現時点は文書方針のみ、コード未変更。

## 早期実装時点の記録（2026-12-07、配備前の履歴）
G_FUND 4h、H_TECH 1h、I_HORIZON 1h逆行/4h回復（15m回復確認）、J_DIVERGENCE 同一60m整合・乖離縮小0.2以上、K_PROPAGATION 先行モデルまたはfund更新代理（価格反応0.25ATR以内）、L_ADAPTIVE train30/holdout20の局面別選択（不足時待機）を独立仮想bookに追加。既存6book/48候補と新6book/48候補はAPIで分離（shadow_research）。新規全bookは同一既存TR20主方式・11比較、追加PRE-BE（0.5ATRで建値）/PRE-ATR（1ATRでpeak-ATR）/PRE-50（1ATRでpeak半分保持）は別tableで将来entryのみ比較、SL/TP優先・観測quote決済。gate診断は独立評価可能な条件とfirst reasonを記録、依存数値判定は未評価を明示。共通60分反実仮想はhour単位重複除去、実観測bid/ask・追加1pip stress、欠損はmissing、取引成績とは別。CTRL_AGREE_60は方向一致の診断対照で独立bookなし。新戦略は両contextの安全性・鮮度・重大risk、swap、損失/lot/cooldown上限を維持し、方向一致を戦略別に変更。H1 ATRの半分をstress幅仮説とし予測値とは区別、risk枠の20%を費用予約、負swap1日と追加1pipを合算確認、正swapを期待値に加えない。予測元時刻の期限で決済。Kはニュース配信時刻ではなくAI更新代理、因果未証明。Lは未成熟なら選択なし、固定最初30件と共通時刻cutoff後20件、固定TP試行のcost後Rを比較、train winnerをholdoutで反証しrunner-upへ後付け変更しない。API追加なし、MT4/発注経路変更なし。既存DB履歴は維持、追加tableのみ。UIに独立研究と薄灰entry枠。運用反映はCIとWindows安全配備後。閾値は固定探索仮説で収益性未証明。

配備前の実装候補記録（履歴）: develop/v0.4.0-disagreement-research @ 69dcf8ccc565c8565e48c94765752165a436d35b。CI run 47730106022 success（Python451 pass、JS14 pass、PowerShell parser成功、既知StarletteDeprecationWarning 1件）。運用版は46c408aのまま、Windows配備・実測確認待ち。文書branchはコードを変更しない。最新CIと運用SHAを実作業時に照合する。

## 2026-12-07 Windows安全配備完了（最新状態）
ユーザー提示のWindows実行ログ: ALL RESEARCH DEPLOYMENT PASS。運用 develop/v0.4.0 @ 69dcf8ccc565c8565e48c94765752165a436d35b、GitHub branch HEADも照合済み。旧46c408aからfast-forward。Windows重点213 pass (12.10s)、全451 pass (33.13s)、JS14 pass/0 fail、既知StarletteDeprecationWarning各1件。4/4 ready、Executor接続true、実注文0、demo execution/process opt-in/research execution=false、研究ON、A〜F 6book/48候補、G〜L 6book/48候補、11+3決済比較、shadow errors 0、AI policy ai_quality_phase2_v1。既存仮想保有1→1、実broker positions 4ペアFLAT（配備前）、position-safe PASS。DB backup: LOCALAPPDATA/Fx_II/StrategyValidation/20261207_105426_bf7b2830/production_backup、同階層position_before.json。10:54:26 JSTはbackup/validationディレクトリ識別時刻であり正確な新cohort開始・停止時間ではない。次回DBのbook.started、cycle/quote timestampで確定。未追跡2ファイルは維持。新book各150000円、決済/保有0。旧A6決済 -1085.9148円、D2決済 +721円/保有1（為替損益、費用込みとは別）。新48候補すべて除外: fundamental context10、technical context10、forecast direction/confidence9、adaptive8、cross-horizon4、combined risk2、server provenance2、origin alignment2、fund-first transition1。first reasonのみで全gate頻度ではない。Lのtrend/range_or_transition各G〜K標本0、選択なし。配備成功は研究収益性の証明ではない。server provenance欠損の原因、複合risk除外の詳細、反実仮想の成熟、UI実描画、実際の新規entry/exitは未確認。swap ready=true、失効12/09 09:57:27.293143 JST、公式最新値・日数前提を失効前に確認更新。12/03 11:30の全体基準と12/04 Phase II基準を維持、G〜Lは独立cohort、次回12/10 11:30 JST評価。発注OFF、研究ON、不要な再起動なし。次回評価で新table disagreement_events/disagreement_pre_exits とshadow_researchを含める。文書専用branchの更新にWindows再配備不要。

### 2026-12-07 UI-001 実描画確認
ユーザー提示のWindowsブラウザ画面（AUDUSD、H1、表示100本）でSELLエントリー▼の明るい灰色枠を目視確認。運用SHA 69dcf8ccc565c8565e48c94765752165a436d35b の fxii/static/research.js はBUY/SELL共通のentry描画で strokeStyle='#D1D5DB'、lineWidth=1、strokeTextを使用し、close ×を対象外とする。AUDUSD H1 SELL実描画PASS。BUYおよび他3ペアの個別画面は未提示であり、全組合せの実描画確認とはしない。追加コード変更・Windows再配備不要。前回文書更新 b42c12975150d823e54146020381693393ab1175 のCI run47732505401 successを確認。

## 2026-12-07 戦略履歴推移 UI（実装候補・配備前）
資産・損益の直後に戦略履歴推移タブ。A〜Lの主仮想取引のみ、口座/server厳密分離、認証GET /api/strategy-history?days=1|7|30|90|0。既存strategy_books/trades/evaluationsをquery_onlyの一貫read transactionで集計し、DB schema/書込/売買条件/EA/API呼出予算は変更なし。累積為替損益・仮定Swap合計切替、元本比収益率、決済件数、為替勝率、確定損益DDを実時間階段線で表示。期間開始前の累積を維持し、book開始前は空白、決済0の勝率null。日別候補成立時間は保存済みhourの1件以上適合、観測時間と部分評価を別記、未観測日空白、JST。表示戦略選択、A〜F/G〜L、カーソル、全戦略一覧、最新100主取引（期間内建て/決済または保有中）を表示。比較決済試行・反実仮想・実MT4損益は除外。観測最大DDは既存book値、確定DDと区別。過去含み損益は保存されておらず復元しない。表示中のみ60秒更新。現行運用69dcf8cを維持し、CI成功後PositionSafe配備。既存研究開始日をリセットしない。

戦略履歴推移の配備候補: develop/v0.4.0-strategy-history @ dc6ba02b7b73daed8bf1165ab0e7b3648f87fcf1 / CI run47734192324 success（Python454 pass、JS15 pass、PowerShell parser成功、既知警告1件）。運用69dcf8cのまま。Windows安全配備・実データ描画未確認。文書専用branch変更は再起動不要。

## 2026-12-07 11:30頃 JST 戦略履歴推移・Windows配備確認（最新）
運用 develop/v0.4.0 @ dc6ba02b7b73daed8bf1165ab0e7b3648f87fcf1。GitHub運用refも同SHA確認。ユーザー提示ログ STRATEGY HISTORY DEPLOYMENT PASS。Windows focused216/full454 pass、JS15 pass、既知StarletteDeprecationWarning1件、5期間(1,7,30,90,0)認証GET全PASS、12/12 book status ok。MT4全4ペアflat（配備時）、Executor接続true/orders0、発注false/process_opt_in false、研究true、旧6+新6book、shadow errors0、manual swap ready true。旧研究open1→1保持。DB backup LOCALAPPDATA/Fx_II/StrategyValidation/20261207_112836_2fa1a979/production_backup、同階層position_before.json。停止/復帰の正確な時刻は次回DB/logから算出。未追跡2ファイル維持。
配備後の全期間API: 各元本150000円、A closed6/open0/為替損益-1085.91円/収益率-0.7239%/8点、D closed2/open1/+721円/+0.4807%/4点、G closed0/open1/0円/2点、その他9 book closed0/open0/0円/2点。計8決済/2保有（独立仮想bookであり実MT4ではない）。Gの初回仮想建玉は画面上AUDJPY SELL 0.02 Lot。新G〜Lの決済標本0、優位性未評価。候補成立時間は保存済み時間別評価であり全entryイベント数とは異なる。
ユーザー提示3画面で資産・損益直後のタブ、6グラフ、12戦略選択欄、戦略別一覧、取引一覧、カーソル位置詳細行、未開始期間空白と未決済勝率未評価を目視。期間切替のAPIは全5種確認、ブラウザで全5種切替/個別選択/60秒更新/カーソル近傍ラベルの実操作は未確認。画面右端日時ラベルが一部切れて見えるため次回UI改修候補（未実装）。件数/時間軸の小数目盛も整数化候補。重複ゼロ線は戦略選択で識別可能。含み損益の過去連続時系列は今回の対象外。
画面口座残高5000597円、含み0円、API使用額370.99円（表示値、予約等の内訳未確認）。12/03 11:30全体基準、12/04 Phase II基準、12/07 G〜L独立cohortを維持。12/09 09:57:27 JST swap期限前に更新、12/10 11:30次回評価。研究継続、実発注OFF、追加再起動不要。今回の追記は文書のみ。

## 2026-12-07 戦略名ロールオーバー説明（配備前）
戦略履歴推移の上部凡例と戦略別成績一覧のA～L名称に、非モーダルのツールチップを追加。マウスを重ねると名称・簡潔な研究仮説・共通注意を表示し、離れると閉じる。Tabフォーカス・Escape・タッチ時の名称タップにも対応。グラフ表示は独立したチェック欄で切替。説明は現行strategy_research/disagreement_research/rollover_strategy/pullback_strategyの実装に基づく。G/Hは方向一致不要でも両AI安全性を確認、LはG～Kの相場状態別学習30件・独立検証20件の条件を満たすまで待機。静的HTML/CSS/JSのみの機能差分、売買・DB・API・AI費用は変更なし。FastAPIのFileResponse/StaticFilesによる配信のため、CI確認後に静的ファイル差分のみfast-forwardしブラウザ強制再読込、Fx_II/MT4再起動不要。Windows実描画未確認。

戦略名ロールオーバー説明 最終配備候補: develop/v0.4.0-strategy-help @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。CI run47738420781/job146363786733 success: Python454 pass、JS16 pass、PowerShell構文成功、既知警告1件。中間CIの既存macro時刻依存試験1件失敗をfixture時刻固定で解消（原因は時刻境界依存の疑い、製品コード変更なし）。運用dc6ba02維持、Windows静的ファイル反映・ブラウザ実描画待ち。変更対象はstatic3、tests2、docs8のみ。再起動不要。

## 2026-12-07 12:50–12:52 JST 戦略名ロールオーバー説明（Windows配備・凡例実描画確認済み）
上記配備前記録を更新する。運用 develop/v0.4.0 @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。ユーザー提示PowerShellログ STRATEGY HOVER HELP DEPLOYMENT PASS: dc6ba02からfast-forward、差分static3/tests2/docs8のみ、隔離worktreeでNode 16/16 pass、live UI verification成功、GitHub push成功。GitHub運用HEADを直接照合済み。CI run47738420781成功（Python454、JS16、PowerShell構文。別のpush run47745081750もcompleted/successを確認）。Windows側で今回のPython全体試験を再実行した証拠はない。再起動なし、研究継続、MT4発注無効は操作者ログによる。
ユーザー提示12枚のChrome実画面（取得時刻12:50–12:52 JST）で上部凡例A〜L全12名称の個別説明・色・共通注意・画面内表示を確認。4ペア価格更新、12/12戦略、7日グラフの表示を確認。戦略別成績一覧でのhover、Tab/Escape/タッチ、他の画面サイズ、全操作の実機検証は未報告（凡例・一覧の自動テストは成功）。右端日時ラベル欠けと整数目盛は既知の別改善候補。UIの確認は収益性の検証ではない。G〜Lは独立shadowで評価継続。既存の研究ON/デモ発注OFF/実口座禁止/予算3000円/追加精密レビューOFFを維持する方針に変更なし。今回の文書更新では運用コード、DB、設定、評価基準を変更しない。

## 2026-12-07　出来高と建玉による戦略判定

実装・オフライン試験済み。Windows配備、MT4実画面とCME確報の現地取得は未確認。 [仕様詳細](SPECIFICATION.md)

## 2026-12-07　出来高のチャート表示

チャート表示更新は配備候補。Windows画面の確認待ち。

## 2026-12-08 同一画面内グラフ縦カーソル連動

チャート・資産/損益・戦略履歴推移の縦点線を時刻基準で同期。操作元の横線・ツールチップは従来通り。範囲外・非表示・時差不明時の異なる時刻基準間は非描画。詳細は [仕様](SPECIFICATION.md)。静的JS/CSSのみの機能差分、売買・データ・設定の変更なし。Node UI試験20/20成功（既存18＋新規2）。Windows実表示とCIは未確認。静的ファイル更新とブラウザ強制再読込で反映、サービス・MT4再起動不要。

## 2026-12-08 縦カーソル連動 CI確認

配備候補 develop/v0.4.0-linked-crosshair @ 8258a826f5ede1fb0c7215153b9c005c79d0ea06。CI run [47950349121](https://github.com/picopicodragon/Fx_II/actions/runs/47950349121) / job 147086514257 completed/success。Python 460 pass（既知警告1件）、JS 20 pass / 0 fail、PowerShell構文成功。旧運用ref fafdc1004ad405e06891099389b10d1630cb773d との差分は静的JS/CSS3・UI試験1・文書8のみ。Windowsの静的ファイル反映と実ブラウザ描画確認待ち。再起動不要、売買・DB・設定は未変更。

## 2026-12-08 縦カーソル連動 Windows実画面確認

ユーザー提示のChrome/localhost:8765 画面3枚で反映を確認。チャート画面はUSDJPYのローソク足・ティックボリューム・MACD・RSIに同じ横位置の縦点線、独立7日時間軸のAI判断時系列にも対応位置の縦点線。資産・損益画面は口座証拠金等・含み損益/注文Swap・ポジション数量・通貨別含み損益に縦線（表示期間が異なる累積実現損益とAPI日別額は当該画面で縦線なし、厳密なカーソル時刻照合は未実施）。戦略履歴推移では累積損益・収益率・決済回数・勝率・DD・日別候補成立時間の6グラフに同じ横位置の縦線。各画像で操作元のみ横線と値表示が見える。非表示ATR/ADX、画面下端で切れたグラフ、全方向の操作、leave/cancel・再描画・タブ変更のWindows実機検証は画像のみでは未確認（自動UIテスト合格）。GitHub運用 develop/v0.4.0 @ 8258a826f5ede1fb0c7215153b9c005c79d0ea06 を直接照合、運用push CI [47951337054](https://github.com/picopicodragon/Fx_II/actions/runs/47951337054) completed/success。先行候補CI 47950349121 success（Python460、JS20）。Windows端末の配備コマンド出力、DB状態・発注設定は今回未提示のため再確認済みとはしない。UIの実表示確認は収益性の証明ではない。なお画面のCME先物出来高・建玉は未取得表示、COT基準日および比率の表示あり。これは縦線連動とは別の取得状況。今回の文書記録のみでサービス再配備・再起動不要。


## 2026-12-08 次世代研究基盤 v1
現行12戦略・実行制御と独立する前向き研究、費用・要因・統計検証、AI提案（初期OFF）、学習区間のみの自動閾値探索を追加。配備・検証・制約・未導入機能は [次世代研究仕様](nextgen-research.md) を参照。実測成績とWindows配備は未確認。

## 2026-12-08 次世代研究モデル統合
TimesFM 2.5（BigQuery AI.FORECAST、3.0選択可）と TA-Lib 0.6.8 の実ライブラリ接続を実装。既存12戦略に研究専用の追加条件26件、独立指標18件、計112初期仮説。既存データ・発注経路は不変。クラウド初期OFF、ADC認証と課金有効プロジェクトが必要。1時間1ジョブ、日24/月400、64MiBスキャン制限、金額の上限ではない。予測精度・費用は実測蓄積後に評価。独立AI討論は保留。配備ブランチ develop/v0.4.0-nextgen-models、Windows隔離試験・MT4安全確認・本番接続は別途必要。詳細は [nextgen-models.md](nextgen-models.md)。旧記述の未導入・依存追加なしはこの統合版では更新された。

## 2026-12-08 TimesFM プロジェクトID取得元の変更（次回Windows配備予定）
ユーザー環境変数 `GOOGLE_CLOUD_PROJECT_ID` を唯一のプロジェクトID取得元とする。Windowsは現在の実行ユーザーの永続環境変数（HKCU\\Environment）を読み取り、古いプロセス環境やシステム環境、旧JSONのproject値にはフォールバックしない。非Windowsは同名の環境変数を使用する。未設定・不正値の場合はクラウド予測を実効停止し、TA-Libと既存研究・データは維持。新規設定JSONはprojectを保持しない。既存JSONのmodel/location/enabledはそのまま互換読込する。認証・課金はADCの既存設定を維持し、プロジェクト変更時はADC quota projectも合わせること。CLIは `python -m fxii.nextgen_models --location US --model "TimesFM 2.5" --enable`（旧--projectは環境変数との一致確認のみ）。次回配備ブランチ `develop/v0.4.0-nextgen-project-env`。本変更のWindows反映は次回作業と同時に行い、現在稼働中の本番は変更しない。


## 2026-12-08 独立予算管理
OpenAI API月額3,000円（既存設定・研究共有枠最大300円）は維持。Google Cloud月額1,000円は別枠。UTC月の全クラウド試行（失敗含む）につき2.5円の運用予約を割り当て、残額不足時はTimesFMのみ停止。実請求額ではなく400件枠の予算配分であり、料金・為替・税・他サービスの実費を保証しない。実請求はGoogle Cloud Billingで確認し、予算通知を別設定する。TA-Lib・OpenAI・既存戦略の制御は変更しない。UIに独立予算・予約額・残額を表示。
