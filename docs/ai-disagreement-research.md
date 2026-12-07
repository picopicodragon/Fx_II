# AI方向乖離・取引機会拡大研究
要求ID AI-004 / STR-004 / VAL-004
策定 2026-12-07 JST。ユーザー承認: 方向不一致の時間軸差・転換兆候としての利用を正式研究対象に加える、取引機会を増やす、従来理論を限界とせず新仮説を試す。以下は初期設計提案の履歴。実装・配備の最新状態は末尾を優先。運用基準 46c408a20e6f2b88bd2f5fdfe718654f048c97ce。現行テストを対照として維持し、12-10評価を待たず独立shadowの早期実装を優先する。実装・配備・実発注の承認と混同しない。

## 根拠
12-07 09:25:47評価: 定期候補2160中成立2 (0.09259%)。独立した利益機会数ではない。swap復旧後48中成立0、first blocker context26/adverse8/F closed-bar8/AI-EMA6。context26は両AI方向不一致のみを意味しない。A累積6決済 -1085.9148円、D2決済+721円、標本不足。Phase II統合0/68（origin56/鮮度12）でentry未接続。方向一致が収益を改善することも、乖離が収益機会であることも未証明。
現行 strategy_research.py: ai_context 165–181、hypothesis 183–216、evaluate 218–273、tick 328以降。Aは両AI market_direction とH1/H4 EMA同方向・sufficient・confidence床。B〜EはAI同方向必須でないが両context sufficient/既知方向、非観測riskなし、強逆行・高volatility・反対macro confidence>=.65等を拒否。Fは両AIが候補方向または中立かつconfidence床。demo_auto.py 83–110 と paper_runtime.py 45–64 は signal 一致必須。quality_comparison.py 21–53 のhorizon一致は診断のみ。これら現行仕様を変更したという意味ではない。

## 研究仮説（仮称、独立shadow）
| ID | 仮説 | 対照・反証条件 |
|---|---|---|
| G | fundamental単独の方向/変化を用いる | 同一観測時点のH・A・見送りと比較、cost後優位が再現しなければ不採用 |
| H | technical単独の方向/変化を用いる | G・A・単純momentum/reversionと比較 |
| I | 異なるhorizonの方向差は必ずしも矛盾ではない。長期方向と短期逆行/回復を別仮説にする | 同一horizon不一致と区別。短期逆行追従、反転確認後の長期追従、待機を別比較。未来の転換点をentryに使わない |
| J | 同一horizonの乖離拡大・縮小・先行方向転換・持続時間に情報がある | 一致・不一致・中立・欠損を分け、乖離なし/単純momentum等と比較。乖離解消前の予測と解消後確認を別cohort |
| K | news/AI更新/通貨間価格反応の時差に予測可能な情報がある | 受信時刻・実利用可能時刻・価格観測時刻を記録。既に織込済み、同時反応、逆因果、共通因子、更新周期による見かけの先行を対照にする |
| L | 過去の検証成績と相場局面で仮説を動的選択できる | 固定戦略・均等選択・見送りと比較。選択規則をtrainで固定しholdoutで検証、未来成績による最良選択禁止 |

G/Hは他方の方向一致を要求しない研究。未使用側の情報不足を安全性確認済みとみなさない。共通の重大リスク・価格/口座/時刻/データ完全性・資金/損失上限は独立して確認。未知の重大リスクはfail closed。緩和対象は研究上の方向/戦略仮説のみ。独立仮想bookまたはshadow event ledgerで既存6book・11決済方式と混ぜない。実際の新規book数・exit方式組合せは実装設計で決める。既存履歴を遡及生成・上書きしない。

## 特徴量・独創的研究の方向
- 5 horizon 15/60/240/1440/10080分を区別。各AIの生成時刻、利用可能時刻、予測対象窓、残存有効期間、assessment、risk、confidence、モデル/phaseを保存。方向スコア例 BUY=+c、SELL=-c、NEUTRAL=0、UNKNOWN=null。cは未校正信頼度であり勝率・価格幅ではない。異なるhorizonや予測窓を同一予測と扱わない。
- 同一horizon・重なる対象窓での符号差/絶対差、変化量/速度、持続、どちらが先に変化したか、状態遷移。異なるhorizonは別特徴として扱う。非同期更新の見かけの乖離と実際の相場変化を区別し、時点整合・鮮度を維持。
- 信号処理・状態空間/変化点検出・情報理論（条件付き相互情報等）・通貨ネットワークのlead/lag・行動経済/情報伝播・制御理論を候補にする。既存理論の適用だけに限定せず、反証可能な新仮説を作る。独創性そのものを優位性の証明にしない。
- 方向だけでなく価格幅・時間・費用控除後損益分布、利益機会の持続、MAE/MFEを比較。単なる取引回数最大化ではなく、費用控除後の正の期待値と資産保全制約下の機会増加を目的にする。

## 検証・受入条件（実装前に具体閾値を固定）
1. 現行候補の全gate・first blocker・方向/時間軸/鮮度/riskを記録。候補数、重複除去済みsignal event数、成立数、実際の仮想決済数を区別。F確定足不足を別調査。既存AI/価格/ニュースの利用可能な履歴と欠損を確認。保存されていない受信時刻・tick・将来情報を捏造しない。
2. 現行6戦略・一致必須対照を固定し、G〜Kの方向仮説を独立shadowで比較。全候補を事前規則で評価し、見送り後の結果も観測可能な範囲で別記録。取引回数を増やすためのconfidence一律引下げ、cooldown/lot/損失上限の無断変更禁止。現行risk1.51%設定と通貨別実効上限、daily3%、DD8%、leverage cap5等のより厳しい既存制約を維持。shadowの同時建玉・相関・総リスクを集計し、独立仮想口座の利益を実口座に合算しない。
3. 時系列train/validation/最終holdout、purge/非重複、walk-forward、通貨/局面別。閾値/選択ルールはholdoutを見る前に固定、探索試行数と失敗も記録、多重比較/過学習を評価。十分な独立標本を事前設計し、不足は未判定。既存minute quoteは分未満の約定/ニュース遅延検証に不十分。欠損/休場/gapを明示。
4. 同一時点/価格/資金・リスク/exit条件でpaired比較。まず固定exitでentry効果を分離、後にexit比較。spread実観測、slippage/commission/負carry/不確実な正carryの保守的シナリオ、証拠金・容量を評価。取引頻度（市場稼働日/時間当たり）、純損益/取引、PF、幾何成長、DD/回復、tail loss、費用・リスク当たり収益、信頼区間を記録。見送りより優位であるか、対照より改善するかを検証。回数だけ増え損失が増す仮説は不採用。数値目標/標本数は現時点で未決定、実装前に固定。
5. Lの動的選択はG〜K等の独立検証後。合格しない仮説は記録して反証・改良または棄却。自動昇格なし。API追加なしを初期優先、予算3000円/月・premium OFF維持。追加API/外部feedは費用・権利・承認を別確認。
6. 実装時に単体/統合/未来情報混入防止/欠損/逆方向/重大risk/既存回帰/発注隔離を試験し、仕様とdocsを同時更新。GitHub CI、Windows隔離試験、position-safe配備、前後cohort分離。12-10評価を待たず、独立shadowの実装・CI・安全配備を優先する。既存評価基準を維持。実発注OFF、実口座禁止、DBリセットなし。将来デモ実約定は別承認。

## 状態
正式研究要求登録済み。下記早期実装をfeature branchで実施。運用、設定、既存DB、実測取引回数・予測精度は未変更。年利10,000%必達開発目標/100,000%上位は維持するが、収益性・達成可能性は未証明。

## 12-07 早期並行研究方針
12-10評価を待たずG〜Kの独立shadowを段階的に実装・検証する方針。既存A〜F/11決済方式、DB、評価開始時刻、発注OFF、予算・安全上限を維持。新研究は独立開始時刻と共通期間対照を記録。Lは独立検証後。必要な安全配備停止は記録し、CI・Windows検証前に稼働済みとしない。現時点は文書方針のみ、コード未変更。

## 早期実装時点の記録（2026-12-07、配備前の履歴）
G_FUND 4h、H_TECH 1h、I_HORIZON 1h逆行/4h回復（15m回復確認）、J_DIVERGENCE 同一60m整合・乖離縮小0.2以上、K_PROPAGATION 先行モデルまたはfund更新代理（価格反応0.25ATR以内）、L_ADAPTIVE train30/holdout20の局面別選択（不足時待機）を独立仮想bookに追加。既存6book/48候補と新6book/48候補はAPIで分離（shadow_research）。新規全bookは同一既存TR20主方式・11比較、追加PRE-BE（0.5ATRで建値）/PRE-ATR（1ATRでpeak-ATR）/PRE-50（1ATRでpeak半分保持）は別tableで将来entryのみ比較、SL/TP優先・観測quote決済。gate診断は独立評価可能な条件とfirst reasonを記録、依存数値判定は未評価を明示。共通60分反実仮想はhour単位重複除去、実観測bid/ask・追加1pip stress、欠損はmissing、取引成績とは別。CTRL_AGREE_60は方向一致の診断対照で独立bookなし。新戦略は両contextの安全性・鮮度・重大risk、swap、損失/lot/cooldown上限を維持し、方向一致を戦略別に変更。H1 ATRの半分をstress幅仮説とし予測値とは区別、risk枠の20%を費用予約、負swap1日と追加1pipを合算確認、正swapを期待値に加えない。予測元時刻の期限で決済。Kはニュース配信時刻ではなくAI更新代理、因果未証明。Lは未成熟なら選択なし、固定最初30件と共通時刻cutoff後20件、固定TP試行のcost後Rを比較、train winnerをholdoutで反証しrunner-upへ後付け変更しない。API追加なし、MT4/発注経路変更なし。既存DB履歴は維持、追加tableのみ。UIに独立研究と薄灰entry枠。運用反映はCIとWindows安全配備後。閾値は固定探索仮説で収益性未証明。

追加hardening: 新研究のserver provenanceを確認。新book・反実仮想の異常はsavepointで隔離し、既存A〜Fの評価を巻き戻さない。エラーはshadow_research.errorsに明示。独立gate診断をrollover/F setup/quote等へ拡張。依存gateは未到達をnullとし、全条件を通過したと偽らない。

配備前の実装候補記録（履歴）: develop/v0.4.0-disagreement-research @ 69dcf8ccc565c8565e48c94765752165a436d35b。CI run 47730106022 success（Python451 pass、JS14 pass、PowerShell parser成功、既知StarletteDeprecationWarning 1件）。運用版は46c408aのまま、Windows配備・実測確認待ち。文書branchはコードを変更しない。最新CIと運用SHAを実作業時に照合する。

## 2026-12-07 Windows安全配備完了（最新状態）
ユーザー提示のWindows実行ログ: ALL RESEARCH DEPLOYMENT PASS。運用 develop/v0.4.0 @ 69dcf8ccc565c8565e48c94765752165a436d35b、GitHub branch HEADも照合済み。旧46c408aからfast-forward。Windows重点213 pass (12.10s)、全451 pass (33.13s)、JS14 pass/0 fail、既知StarletteDeprecationWarning各1件。4/4 ready、Executor接続true、実注文0、demo execution/process opt-in/research execution=false、研究ON、A〜F 6book/48候補、G〜L 6book/48候補、11+3決済比較、shadow errors 0、AI policy ai_quality_phase2_v1。既存仮想保有1→1、実broker positions 4ペアFLAT（配備前）、position-safe PASS。DB backup: LOCALAPPDATA/Fx_II/StrategyValidation/20261207_105426_bf7b2830/production_backup、同階層position_before.json。10:54:26 JSTはbackup/validationディレクトリ識別時刻であり正確な新cohort開始・停止時間ではない。次回DBのbook.started、cycle/quote timestampで確定。未追跡2ファイルは維持。新book各150000円、決済/保有0。旧A6決済 -1085.9148円、D2決済 +721円/保有1（為替損益、費用込みとは別）。新48候補すべて除外: fundamental context10、technical context10、forecast direction/confidence9、adaptive8、cross-horizon4、combined risk2、server provenance2、origin alignment2、fund-first transition1。first reasonのみで全gate頻度ではない。Lのtrend/range_or_transition各G〜K標本0、選択なし。配備成功は研究収益性の証明ではない。server provenance欠損の原因、複合risk除外の詳細、反実仮想の成熟、UI実描画、実際の新規entry/exitは未確認。swap ready=true、失効12/09 09:57:27.293143 JST、公式最新値・日数前提を失効前に確認更新。12/03 11:30の全体基準と12/04 Phase II基準を維持、G〜Lは独立cohort、次回12/10 11:30 JST評価。発注OFF、研究ON、不要な再起動なし。次回評価で新table disagreement_events/disagreement_pre_exits とshadow_researchを含める。文書専用branchの更新にWindows再配備不要。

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
