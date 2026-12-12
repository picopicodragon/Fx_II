# Fx_II 改修計画・要求台帳
更新: 2026-12-07 JST。状態: 予定/調査/実装済・検証待ち/検証済を区別。収益目標10,000%必達開発目標、100,000%上位（保証ではない）。
| ID | 優先度 | 状態 | 要求・受入条件 |
|---|---|---|---|
| UI-003 | 完了（凡例） | 配備・12/12凡例実描画確認 | 戦略名ロールオーバー説明。CI/Windows Node16/16成功。成績一覧・キーボード・タッチの実機操作は未報告。 |
| UI-002 | 完了 | 配備・6グラフ実描画確認 | 12戦略履歴推移、5期間API、既存履歴保持。ブラウザ全操作未確認。右端日時ラベル・整数目盛は次回改善候補。 |
| UI-001 | 次回改修 | 配備済・AUDUSD H1 SELL実描画PASS | 全4ペアローソク足のentry三角形BUY/SELLに明るいグレー細枠。#D1D5DB、1–1.2pxは提案値、既存色・サイズ・位置維持、exit等の非対象・売買ロジック不変。実描画とNode試験で確認。 |
| VAL-001 | 最優先 | 12-07評価完了・継続 | 12/7 09:00以降、旧/新AI・risk・exit cohort別、休場/計画停止別の総合評価。direction/損益/コスト/候補理由/データ鮮度/復旧/全AI更新を確認。 |
| VAL-002 | 高 | 予定 | 日次幾何収益、期待値、PF、DD、回復期間、取引コスト・破綻推計（十分な標本・仮定明示）、目標との乖離、容量・証拠金制約、見送りの反実仮想（未来情報禁止）。 |
| AI-001 | 高 | 全4更新確認・精度未証明 | Phase II全4ペアtech/fund更新、horizon品質、riskコード、paired/calibration、currency vote検証。精度改善を断定しない。 |
| AI-002 | 高 | 調査 | 短期horizon origin alignmentとfund cadence、report500/30日と校正標本制約。必要時に拡張設計、追加費用を検証。 |
| AI-003 | 高 | 予定 | 方向に加え変動幅・転換時期・分布・コスト控除後期待値の予測、相場局面/通貨相関、未使用データの比較。現行schemaには変動幅予測の保証なし。 |
| AI-004 | 高 | 配備済・初回評価正常・収益性検証中 | 方向乖離・時間軸差・情報伝播の検証。詳細 [ai-disagreement-research.md](ai-disagreement-research.md)。 |
| STR-004 | 高 | 配備済・初回評価正常・収益性検証中 | G〜L仮称の独立shadow、単独AI/時間軸/乖離/伝播/動的選択。既存6戦略と対照比較。 |
| VAL-004 | 高 | 配備済・初回評価正常・収益性検証中 | 取引機会と費用控除後期待値を同時評価。重複除去、全gate、時点整合、holdout、リスク不変。 |
| STR-001 | 高 | 実装済・検証待ち | 6book/11方式新cohort比較。旧6方式と分離、floor shortfall、gap、primary TR20の選定根拠。 |
| STR-002 | 高 | 予定 | 検証に基づく戦略追加/改善・F2確認/F3 scale-inの安全設計、戦略動的選択・複利管理。Phase II統合entryは別検証。 |
| SWAP-001 | 高 | 12-07復旧確認・恒久対策未実装 | 12/9 09:57:27 JST失効前更新、実付与・balance adjustment・day basis・換算照合。公式poll許可前OFF。 |
| EXT-001 | 中 | 調査 | 外部データ許諾、Twelve Data/ICSの真正性、時刻・費用。許可なき自動取得なし。 |
| EXEC-001 | 高 | 予定 | 疑似研究で選別後、楽天デモで実約定/slippage/carry/安全性を別途検証。明示承認と全安全gate、実口座は現状禁止。 |
| DOC-001 | 必須 | 継続適用 | 仕様変更ごとの関連文書同時更新。新チャット引継ぎ文を同じdocsに管理。 |
優先順位と実装順は評価結果に基づき決定する。現行テストは対照として維持。承認済み早期研究の安全配備は例外とし、停止時間と新cohortを記録。発注再開は禁止。項目を実装完了へ移す際はSHA、CI、Windows実測、残課題を記載。未達を理由にリスク上限緩和禁止。

## 12-07評価に基づく追加提案（未承認・未実装）
- AI-002: 68/68統合不可（origin56/鮮度12）。予測生成時刻と適用時点・有効期間を区別し、時点整合のshadow replay、短期fundの利用可能性を検証。安全gateを一律緩和しない。追加APIなしを優先、費用を別集計。
- STR-003: 目標到達前の建値/ATR/利益保持などを独立shadow決済方式で比較。A id8 peak+260→-348は仮説の根拠であり最適閾値の証明ではない。スプレッド・ギャップ・早期決済による機会損失も評価、既存11方式を維持。
- VAL-003: 候補見送り理由を全gate別に記録し、事前固定の反実仮想を未来情報なしで評価。12-07 swap40は再登録後0、F evidence8継続、context26/adverse8/AI-EMA6。各gateの実効性を調査。F closed-bar不足の原因を確認。研究口座の日次mark/実現損益/コスト/幾何成長を分離。標本不足で破綻確率を捏造しない。
- AI-003: 1–4h fundamentalの正のspread控除収益は再検証候補。通貨・局面・非重複標本・holdout別、方向/幅/コストの予測とベースライン比較。短期精度向上を断定しない。
- SWAP-001: 期限切れが全戦略の共通gateを止めることを現行コードで確認。公式値更新と期限通知、データの帰属・単位・日数の確認を優先。未検証値で代替しない。

- SWAP-001追記: 期限と日数basisの適格性を別表示し、利用不可の具体的理由と全6戦略への影響を明示。24h/6h/失効時通知案（未承認・未実装）。日数不明を無条件にdailyへ変更しない。

## 12-07 承認された新研究要求
AI-004/STR-004/VAL-004: 方向不一致を時間軸差・転換・情報伝播として研究し、安全性を維持しつつ取引機会を増やす。独創的な反証可能仮説を試す。G〜Lの具体案・受入試験は [ai-disagreement-research.md](ai-disagreement-research.md)。設計詳細は提案、未実装。既存テスト継続。上記の他の未承認提案を一括承認とみなさない。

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

4指標の仮想候補への適用を実装。次回評価は導入前後、欠測・拒否の件数、費用控除後の成績を区別する。 [仕様詳細](SPECIFICATION.md)

## 2026-12-07　出来高のチャート表示

4指標の表示分離を実装。Windows配備後に実データで確認する。

## 2026-12-08 同一画面内グラフ縦カーソル連動

チャート・資産/損益・戦略履歴推移の縦点線を時刻基準で同期。操作元の横線・ツールチップは従来通り。範囲外・非表示・時差不明時の異なる時刻基準間は非描画。詳細は [仕様](SPECIFICATION.md)。静的JS/CSSのみの機能差分、売買・データ・設定の変更なし。Node UI試験20/20成功（既存18＋新規2）。Windows実表示とCIは未確認。静的ファイル更新とブラウザ強制再読込で反映、サービス・MT4再起動不要。


## 2026-12-08 次世代研究基盤 v1
現行12戦略・実行制御と独立する前向き研究、費用・要因・統計検証、AI提案（初期OFF）、学習区間のみの自動閾値探索を追加。配備・検証・制約・未導入機能は [次世代研究仕様](nextgen-research.md) を参照。実測成績とWindows配備は未確認。

## 2026-12-08 次世代研究モデル統合
TimesFM 2.5（BigQuery AI.FORECAST、3.0選択可）と TA-Lib 0.6.8 の実ライブラリ接続を実装。既存12戦略に研究専用の追加条件26件、独立指標18件、計112初期仮説。既存データ・発注経路は不変。クラウド初期OFF、ADC認証と課金有効プロジェクトが必要。1時間1ジョブ、日24/月400、64MiBスキャン制限、金額の上限ではない。予測精度・費用は実測蓄積後に評価。独立AI討論は保留。配備ブランチ develop/v0.4.0-nextgen-models、Windows隔離試験・MT4安全確認・本番接続は別途必要。詳細は [nextgen-models.md](nextgen-models.md)。旧記述の未導入・依存追加なしはこの統合版では更新された。

## 2026-12-08 Polymarket 研究
[詳細仕様・運用条件](polymarket.md)。独立予算0円、ローカル加工、A–L比較、外部AI派生情報は別許可、発注不可。Windows配備・実データ検証待ち。

### Polymarket研究拡張（2026-12-08）
建玉、履歴バックフィル、5m/1h/4h/24h変動、マクロ分類、全12戦略の候補比較と探索的過去検証、専用UIを追加。0円、外部AI・発注の許可は独立。詳細・限界・設定は docs/polymarket.md を参照。実データ・Windows検証は配置後。

### 自律戦略研究ラボ v1（2026-12-08）
DSR、固定6区間・学習限定walk-forward、別モデル反証、全試行記録、研究Champion/Challenger、保存時点の実Bid/Askによる再現、HAC・多重検定・ブロックbootstrap、相場環境別・名目Swap・品質評価、縮小volatility/Kelly研究、段階管理、日次API/UIを追加。既存12戦略・予算・発注制御を維持。制約、全16機能、検証基準、運用は docs/autonomous-research-lab.md 参照。統計的優位性・実決済・Windows配置は別途確認。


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

## 2026-12-11 第13日監査対応
研究専用の回数制限・呼出制御・技術比較・監視の仕様と未完了の範囲は [第13日監査改修](day13-research-upgrade.md) を参照。発注許可は変更しない。


## 2026-12-11 第13日追加改修
詳細と制約は [day13-extension.md](day13-extension.md) を参照。研究専用・発注不可。全履歴再現・外部データ供給・実機ETWは未証明。


## 2026-12-11 第13日残存研究改修
詳細は [day13-completion.md](day13-completion.md)。H4変化率、重み探索、保存計画再評価。研究専用、実データ供給・ETW集計確認未完。

## 2026-12-12 Free AI research candidate
See [free AI research specification](free-ai-research.md). Optional research-only adapters, default OFF; no paid budget or execution changes. Live verification pending.
