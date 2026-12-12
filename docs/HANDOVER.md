# Fx_II 最新引継ぎ
更新 2026-12-07 JST。新規チャット開始文: [NEW_CHAT_HANDOVER.md](NEW_CHAT_HANDOVER.md)。
## 必読順
SPECIFICATION → CURRENT_STATUS → ROADMAP → VALIDATION_HISTORY → CHANGELOG → 本書。詳細は既存 docs/ai-quality-phase2.md, strategy-research.md, chart-timeline.md, notification-policy.md, official-swap-audit.md, v0.4.0.md。最新版のコード/テストを照合する。新研究要求は [ai-disagreement-research.md](ai-disagreement-research.md) を必読。旧READMEの固定時刻等は歴史的記述。
## 運用版と現在地
最新: develop/v0.4.0 @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。12/07 12:52 JST報告で戦略名説明の配備・全12凡例の実描画確認済み。詳細は末尾。文書専用branchの正式統合は未実施。
旧Phase II基準の記録: 運用 branch develop/v0.4.0、基準 46c408a20e6f2b88bd2f5fdfe718654f048c97ce、文書 branch develop/v0.4.0-specification（初版は運用版に未merge）。Phase II実装、6戦略/11方式、研究ON、発注OFF、budget3000/premiumOFF、4通貨接続とExecutor1.020接続正常を復旧ログで確認。Windows Update後は追加コマンド不要。実口座禁止。12/07 09:25:47評価完了、元の12/03 11:30、Phase II12/04 11:30頃を維持。次回12/10 11:30基準。手入力swapは12/07再登録でready/eligible=true、assume_daily（1日分仮定）、期限12/09 09:57:27 JST。候補0/48、swap除外0、context26/adverse8/F evidence8/AI-EMA6。実付与未検証。統合0/68、A累積-1085.9148円、D+721円/open1。詳細CURRENT_STATUS/VALIDATION_HISTORY。
## 次の作業
1. 12/09 09:57:27 JSTの失効前にswap最新公式値・日数前提を確認更新し、Windowsの稼働HEAD・各GET API・時刻・DBを読み取り確認。次回も旧/新phaseを分けた期間評価を実行。正確なcutoff、active hours、欠損、標本数、費用、仮想/実取引を別表示。新AIの全更新/校正/統合eligibleの有無を確認。生ログ・秘密は共有しない。
2. 収益目標10,000%必達開発目標、100,000%上位に対する乖離と改善仮説。現段階で実現性未証明。新研究の改修判断は12-10評価を待たず進める。12/07承認済 AI-004/STR-004/VAL-004: 方向乖離・時間軸差・取引機会拡大・独創仮説。G〜LはWindows配備済み、収益性検証中。既存6bookを対照として保持し、方向条件の検証と安全gateを分離する。
3. UI-001は配備済み（AUDUSD H1 SELL実描画確認済み）。戦略履歴右端日時ラベル・整数目盛は別改善候補。新規実装は具体的な作業指示に従う。仕様の変更があれば関連文書を必ず同じ変更単位で更新。
4. 文書branchを次の実装feature branchへ安全に取り込む。稼働branchの差分を確認し、文書だけのために本番pull/restartしない。最新実装から作業すること。branch/commit/CI/ローカルの整合性を検証。
## 読み取り診断（Windows）
PowerShell起動中のサービスへ別windowから実行。設定変更なし。tokenは表示しない。
```powershell
& {
 $ErrorActionPreference='Stop'
 Set-Location 'C:\Users\Suzuki\Documents\ChatGPT\Fx_II'
 git status -sb
 git rev-parse HEAD
 $url='http://127.0.0.1:8765'
 $token=(Invoke-RestMethod "$url/api/bootstrap" -TimeoutSec 15).token
 $headers=@{'X-FXII-Token'=$token}
 $p=Invoke-RestMethod "$url/api/portfolio" -Headers $headers -TimeoutSec 30
 $p.pairs | Select-Object symbol,ready,bridge_age_seconds,quote_age_seconds,error | Format-Table -AutoSize
 $d=Invoke-RestMethod "$url/api/execution/demo" -Headers $headers -TimeoutSec 30
 $r=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
 [pscustomobject]@{
  ExecutorConnected=$d.executor.connected
  OpenOrders=$d.executor.orders
  DemoExecutionEnabled=$d.execution_enabled
  ProcessOptIn=$d.process_opt_in
  ResearchEnabled=$r.enabled
  Strategies=@($r.strategies).Count
  ExitVariants=@($r.exit_research.variants).Count
  ManualSwapReady=$d.manual_swap_ready
  ManualSwapExpiry=$d.manual_swap_expires_at_jst
 } | Format-List
}
```
期待: 4/4、true/0/false/false/true/6/11。swapは期限経過でfalseになり得る。APIエラーを正常とみなさない。MT4 EAが未割当なら別USDJPYへExecutor、EnableDemoExecution=false/PollSeconds2。既存Bridge上書き禁止。保存プロファイルを確認する。
## 改修時の手順
GitHubで対象ref確認、feature branchにコード・tests・docsを同一commit群で管理、CI成功まで検証。Windows作業は原則一括PowerShell、position-safe scriptの対象branch/allowlistを確認し事前read-only probe、未解決注文0、発注OFF、全quote ready、DB backup、正常終了、fast-forward、再起動、事後証拠、remote同期。安全承認操作以外は手作業を要求しない。ユーザーPCの操作実行はユーザーのみ。現行評価のためデータ削除/強制発注/無断設定変更禁止。次回評価のデータ収集では、既存DB read-only、未追跡ファイル保護、出力先を明示。新しいチャットで根拠なく「以前と同じ」と判断しない。

## 12-07 早期並行研究方針
12-10評価を待たずG〜Kの独立shadowを段階的に実装・検証する方針。既存A〜F/11決済方式、DB、評価開始時刻、発注OFF、予算・安全上限を維持。新研究は独立開始時刻と共通期間対照を記録。Lは独立検証後。必要な安全配備停止は記録し、CI・Windows検証前に稼働済みとしない。現時点は文書方針のみ、コード未変更。

## 早期実装時点の記録（2026-12-07、配備前の履歴）
G_FUND 4h、H_TECH 1h、I_HORIZON 1h逆行/4h回復（15m回復確認）、J_DIVERGENCE 同一60m整合・乖離縮小0.2以上、K_PROPAGATION 先行モデルまたはfund更新代理（価格反応0.25ATR以内）、L_ADAPTIVE train30/holdout20の局面別選択（不足時待機）を独立仮想bookに追加。既存6book/48候補と新6book/48候補はAPIで分離（shadow_research）。新規全bookは同一既存TR20主方式・11比較、追加PRE-BE（0.5ATRで建値）/PRE-ATR（1ATRでpeak-ATR）/PRE-50（1ATRでpeak半分保持）は別tableで将来entryのみ比較、SL/TP優先・観測quote決済。gate診断は独立評価可能な条件とfirst reasonを記録、依存数値判定は未評価を明示。共通60分反実仮想はhour単位重複除去、実観測bid/ask・追加1pip stress、欠損はmissing、取引成績とは別。CTRL_AGREE_60は方向一致の診断対照で独立bookなし。新戦略は両contextの安全性・鮮度・重大risk、swap、損失/lot/cooldown上限を維持し、方向一致を戦略別に変更。H1 ATRの半分をstress幅仮説とし予測値とは区別、risk枠の20%を費用予約、負swap1日と追加1pipを合算確認、正swapを期待値に加えない。予測元時刻の期限で決済。Kはニュース配信時刻ではなくAI更新代理、因果未証明。Lは未成熟なら選択なし、固定最初30件と共通時刻cutoff後20件、固定TP試行のcost後Rを比較、train winnerをholdoutで反証しrunner-upへ後付け変更しない。API追加なし、MT4/発注経路変更なし。既存DB履歴は維持、追加tableのみ。UIに独立研究と薄灰entry枠。運用反映はCIとWindows安全配備後。閾値は固定探索仮説で収益性未証明。

早期配備: develop/v0.4.0-disagreement-research の最新CI成功SHAを確認し、同commitのdeploy-strategy-research.ps1を -PositionSafe で実行。旧6book/48候補、新6book/48候補、shadow errors 0、11既存＋3前利益保護、発注OFFを確認してから同期。Windows実測は未実施。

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

## 2026-12-07 開発作業手順の追加指示
承認済み作業は調査・設計・実装・テスト・CI失敗の原因調査/修正/再検証・関連文書更新まで、実行可能な範囲を連続して進め、途中報告やCI待ちだけを理由に中断しない。操作者への作業依頼はWindows側で必要な実行・実機確認・安全承認・MT4操作を原則とし、PowerShellは事前条件確認、必要処理、事後検証、結果出力を可能な限り一括化する。権限不足・安全上の停止条件・外部依存等の真の阻害要因は明示し、無断で回避しない。仕様変更時は関連仕様・ソース・テスト・状態・計画・変更/検証履歴・引継ぎを同一変更単位で更新する。新規の未承認実装や運用変更を自動開始する指示ではない。

## 2026-12-07 12:50–12:52 JST 戦略名ロールオーバー説明（Windows配備・凡例実描画確認済み）
上記配備前記録を更新する。運用 develop/v0.4.0 @ 3eb41485755e07ac9727a0fd4e4289e1fa03be03。ユーザー提示PowerShellログ STRATEGY HOVER HELP DEPLOYMENT PASS: dc6ba02からfast-forward、差分static3/tests2/docs8のみ、隔離worktreeでNode 16/16 pass、live UI verification成功、GitHub push成功。GitHub運用HEADを直接照合済み。CI run47738420781成功（Python454、JS16、PowerShell構文。別のpush run47745081750もcompleted/successを確認）。Windows側で今回のPython全体試験を再実行した証拠はない。再起動なし、研究継続、MT4発注無効は操作者ログによる。
ユーザー提示12枚のChrome実画面（取得時刻12:50–12:52 JST）で上部凡例A〜L全12名称の個別説明・色・共通注意・画面内表示を確認。4ペア価格更新、12/12戦略、7日グラフの表示を確認。戦略別成績一覧でのhover、Tab/Escape/タッチ、他の画面サイズ、全操作の実機検証は未報告（凡例・一覧の自動テストは成功）。右端日時ラベル欠けと整数目盛は既知の別改善候補。UIの確認は収益性の検証ではない。G〜Lは独立shadowで評価継続。既存の研究ON/デモ発注OFF/実口座禁止/予算3000円/追加精密レビューOFFを維持する方針に変更なし。今回の文書更新では運用コード、DB、設定、評価基準を変更しない。

## 2026-12-07　出来高と建玉による戦略判定

Windowsで実装ブランチのinstall-participation.ps1を実行。正常時の出力は PARTICIPATION API PASS: 96 CANDIDATES。初期の先物出来高比は20日分の比較履歴を要す。 [仕様詳細](SPECIFICATION.md)

## 2026-12-07　出来高のチャート表示

静的UIのみの配備。稼働中のFx_IIとMT4を維持し、更新後にブラウザーを再読み込みする。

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


### 2026-12-09 途中監査改修
詳細・制約・未確認事項は [interim-audit-20261209.md](interim-audit-20261209.md) を参照。既存発注制御は維持。Windows配置前に全回帰を実施。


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
