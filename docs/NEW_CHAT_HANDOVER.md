# 新しいチャットへの引継ぎ方法
更新 2026-12-07 JST。GitHub privateリポジトリ picopicodragon/Fx_II の docs と同じディレクトリに置く。初版は develop/v0.4.0-specification、運用 branch develop/v0.4.0。新チャットでGitHub接続が必要な場合は操作者が許可する。文書専用branchを本番PCにpullする必要はない。
## 手順
1. 新しいFx_IIプロジェクトのチャットを開く。
2. 下の「コピー用指示文」を全文貼り付ける。
3. AIが文書の読み込み、最新の運用branchと文書branchの比較、未解決事項・次作業を整理する。実行済みと未検証を区別させる。
4. 新チャット開始時に運用状態を変更しない。必要ならHANDOVERのread-only診断を実行し結果を共有する。秘密は貼らない。
5. 仕様が変更されたら、その都度関連仕様書を更新し、実装と同じ変更単位で記録する。チャット終了/移行時にはCURRENT_STATUS/HANDOVERを最新にする。文書の所在が変わったら本書も更新する。
## コピー用指示文
```text
Fx_IIの開発を引き継げ。
GitHub privateリポジトリ picopicodragon/Fx_II を接続し、まず develop/v0.4.0-specification の docs にある以下の文書を全文読め。
- SPECIFICATION.md
- CURRENT_STATUS.md
- ROADMAP.md
- VALIDATION_HISTORY.md
- CHANGELOG.md
- HANDOVER.md
- NEW_CHAT_HANDOVER.md
- ai-disagreement-research.md
運用branch develop/v0.4.0 の最新HEAD・ソース・テスト・既存詳細docsも確認し、運用版と文書版の差異、実装済み/検証済み/未検証、未解決事項、次回作業を整理せよ。将来、文書が運用branchへ正式統合されていれば、より新しい整合済み文書を採用し根拠のSHAを示せ。古いチャット記憶だけで判断しない。
開発上の必達目標は年間複利10,000%、上位100,000%。資産保全を制約とし、既存知識を限界とせず新仮説を実証・反証・改善する。目標は保証ではなく、証拠に反する収益主張・リスク緩和は禁止。
仕様の変更が発生した場合は都度、関連仕様書・変更履歴・状態・計画・評価履歴・引継ぎを必要に応じて同一変更単位で更新せよ。実装のみ変更して文書を放置することを禁止する。予定と実装事実を区別し、根拠・SHA・CI・Windows検証・残課題を記載せよ。
12/07承認済の方向乖離・時間軸差・取引機会拡大研究（AI-004/STR-004/VAL-004）を引き継げ。G〜LはWindows配備済み、収益性検証中。既存戦略と独立shadowで比較し、費用控除後期待値・取引頻度・安全性を同時検証する。方向条件の検証を安全gateの一律緩和と混同しない。
実口座発注禁止。現行研究ON/デモ発注OFF/予算3000円/追加精密レビューOFFを勝手に変えない。DB・評価履歴をリセットしない。Windows実行は原則一括PowerShellで提示、安全承認・MT4操作以外の手作業を最小化せよ。ソース、テスト、仕様を整合させ、CIとWindows実測を区別し、未完を完了と報告しない。
承認済み作業は調査・設計・実装・テスト・CI失敗の原因調査/修正/再検証・関連文書更新まで、実行可能な範囲を連続して進め、途中報告やCI待ちだけを理由に中断しない。操作者への作業依頼はWindows側で必要な実行・実機確認・安全承認・MT4操作を原則とし、PowerShellは事前条件確認、必要処理、事後検証、結果出力を可能な限り一括化する。権限不足・安全上の停止条件・外部依存等の真の阻害要因は明示し、無断で回避しない。仕様変更時は関連仕様・ソース・テスト・状態・計画・変更/検証履歴・引継ぎを同一変更単位で更新する。新規の未承認実装や運用変更を自動開始する指示ではない。
読み込み完了後に最新の現状と次回作業を簡潔に示せ。実装/運用変更は具体的な作業指示に従い、読み込みのみでは実行しない。
```
## 現時点の注記
2026-12-07 09:25:47評価完了。次回評価は12-10 11:30基準。swapは12-07再登録でready/eligible=true、assume_daily、期限12-09 09:57:27 JST。失効前に最新公式値と日数前提を確認更新。entry三角形のグレー枠は配備済み、実描画未確認。初版は全ソース逐行監査ではなく、現行コードの主要モジュール・既存docs・運用報告を統合したもの。GitHubアクセス不可なら文書をユーザーに添付してもらい、不明点を明記する。機密情報を要求しない。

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

新規候補はparticipation_v1を保存。判断時点で取得済みの4指標を使用。Windows配備結果とCMEの取得成否を次回確認。 [仕様詳細](SPECIFICATION.md)

## 2026-12-07　出来高のチャート表示

ティック棒は価格足・表示本数と連動。日次・週次はチャート内の専用表に通貨別表示。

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
