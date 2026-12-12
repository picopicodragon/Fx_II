# Fx_II 仕様詳細
版: 1.5（出来高・建玉の仮想候補判定、Windows配備前） / 策定日: 2026-12-04 JST / 更新: 2026-12-07 JST / 配備前の運用版: 3eb41485755e07ac9727a0fd4e4289e1fa03be03
本書は恒久仕様と研究開発方針の原本。稼働状態は [CURRENT_STATUS.md](CURRENT_STATUS.md)、予定は [ROADMAP.md](ROADMAP.md)、評価は [VALIDATION_HISTORY.md](VALIDATION_HISTORY.md)、変更は [CHANGELOG.md](CHANGELOG.md)、引継ぎは [HANDOVER.md](HANDOVER.md) と [NEW_CHAT_HANDOVER.md](NEW_CHAT_HANDOVER.md)。過去の設計文書は履歴として残す。旧READMEの初期USDJPY専用・固定時刻等の説明を現行4通貨スケジューラにそのまま適用しない。

## 01 開発理念
人類の蓄積した金融工学、統計、情報理論、制御、複雑系、行動経済、機械学習等を横断し、既存手法を限界とせず独自仮説を構築・反証・再設計する。目標に妥協せず、検証に妥協せず、事実に誠実である。失敗や見送りも研究対象。2026-12-07承認: AI方向不一致を一律に危険とせず、時間軸差・相場転換・情報伝播として利用できるかを正式研究対象にする。安全制約下で取引機会の増加と費用控除後の収益性を同時に検証する。既存金融理論を限界とせず新仮説を試す。詳細 [ai-disagreement-research.md](ai-disagreement-research.md)（研究要求承認済み、早期実装・運用反映済み）。市場の予測可能性やAI能力を前提として保証しない。過剰レバレッジ、過学習、評価の選別で見かけの収益を作らない。
## 02 開発目標
必達開発目標: 年間複利収益率10,000%（資産101倍）。上位目標100,000%（1001倍）。元本150,000円の場合、それぞれ15,150,000円、150,150,000円。252取引日仮定の必要幾何平均日利は約1.85%、2.78%。利益再投資・税前の数学上の目標であり、現行実装の収益予測・保証ではない。未達時は仮説と実装を改善し、安全制約を緩める理由としない。短期年率換算のみで達成判定しない。資産保全を制約条件とする。将来実口座は別途検証・承認が必要で現状禁止。
## 03 構成
Windows 11 / Python / FastAPI / JavaScript / SQLite / 楽天MT4 DEMO / OpenAI API / GitHub private。MT4 FILE_COMMON CSV → bridge/portfolio → multi_engine → indicators, AI, research → store → localhost UI/SSE。注文経路は研究と分離した demo_auto/demo_transport/dispatch_envelope/Executor。通知は Gmail 主、LINE ポジション変化のみ。データ取得・分析・判断・発注を分離する。
## 04 環境と起動
リポジトリ picopicodragon/Fx_II、運用ブランチ develop/v0.4.0。Windowsローカル C:\Users\Suzuki\Documents\ChatGPT\Fx_II。venv .venv、setup.ps1 は初期セットアップ時のみ、通常は scripts/start.ps1（python -m fxii start）、停止 Ctrl+C。http://127.0.0.1:8765/。起動時 FXII_DEMO_EXECUTION=0 を維持。MT4は別プロセス、Windowsログオンとスリープ無効が必要。Python起動タスクはMT4を起動しない。config.home(): FXII_HOME または LOCALAPPDATA/Fx_II、config.shared(): FXII_BRIDGE_DIR または APPDATA/MetaQuotes/Terminal/Common/Files/Fx_II。秘密はWindows環境変数等の既存保管先のみ。APIキー、SMTP/LINE秘密、bridge token、口座・ticket生データを文書/ログ共有に含めない。
## 05 運用条件と設定
対象 USDJPY, MXNJPY, AUDJPY, AUDUSD。JPYデモ口座 RakutenSecurities-Demo。現在仮想元本150,000円/研究book、予算3,000円/月、追加精密AIレビューOFF、デモ発注OFF、研究ON。設定値とコード既定値を区別する。config.Settings既定: risk_per_trade_pct 1.0、max_risk 5.0、daily_loss_limit 3.0、max_drawdown 8.0、max_spread 2.5pip、min_confidence .72、SL ATR1.8、TP ATR2.7、min_RR1.3、max_open_positions1、cooldown180分（30–1440整数）、monitor5秒、AI cooldown15分、swing7日、portfolio leverage cap5。画面で確認された取引リスク1.51%は現行設定観測値であり全通貨・戦略の実効リスクを保証しない。各経路により厳しい上限がある。USDJPYのSettings.symbolは主口座設定であり4通貨観測を否定しない。
## 06 MT4連携
Bridge USDJPY、Observer MXNJPY/AUDJPY/AUDUSD、別USDJPYチャートに Fx_II_DemoExecutor 1.020（EnableDemoExecution=false, PollSeconds=2）。既存チャート上書き禁止。MT4プロファイル Fx_II_ForwardTest を保存し再起動時に全EAを確認。Executorのheartbeatは demo_v040/executor.csv。15秒以内のmtime/UTC時刻、8列、主口座ID/server/currency一致、主snapshot35秒以内等を検証。read_executor_heartbeatは共有違反のみ50/100/200/400ms再試行、書込/発注は再試行しない。enabled/trade_allowedがfalseでも接続可能。価格・ポジションは別証拠で確認。通常監視のquote120秒以内、主/observerの鮮度・ID・単位を確認。実際のポジションと仮想bookを混同しない。
## 07 テクニカル
必須5足 M5/M15/H1/H4/D1、Phase II追加 W1/MN1（任意追加、未取得でも必須5足のreadyを変更しない）。閉じた足のみ、150本まで、追加長期足は65以上連続・現行期間除外・broker clock/ID/freshness確認。EMA20/50, RSI, ATR, MACD, Bollinger, ADX等、Phase IIはEMA傾き/ATR、MACD histogram差/ATR、RSI差、band幅比、支持抵抗距離。未確定足・欠損値を捏造しない。実行時刻は multi_engine/next_policy/market の現行イベント・鮮度・cooldown制御に従い、旧固定スロット説明を採用しない。週末は予定された閉場ギャップのみ許容。
## 08 ファンダメンタル
公式RSS/承認済み集約RSS、通貨別関連性・鮮度・カバレッジ、経済カレンダー、許可済み構造化マクロ。4通貨共通batch、通常/重要イベントと予算・cooldown制御。休場はニュースpoll1800秒、テクニカル停止、ファンダメンタルは条件付き（休場中のAPIゼロを保証しない）。情報欠損はUNKNOWN、推測値の捏造禁止。BLS 403 は許可されたローカル公式ICSのみ代替可能、アクセス制限回避禁止。外部データ利用権・時刻・改訂・遅延の確認を要す。
## 09 AI分析
モデル gpt-4.1-mini、ローカル固定料金表入力0.40/出力1.60 USD/百万tokens、為替下限180円、安全係数1.5、予約15円/回、max_input_chars12500（設定既定、最新外部価格ではない）。予算配分 technical50%, fundamental25%, 戦略立案10%, 独立反証10%, 品質比較5%、総額・用途別上限超過不可。追加精密レビューは別枠検証で現在OFF。Phase II追加は既存リクエスト内、呼出頻度は増やさずtoken増はあり得る。既存action BUY/SELL/HOLD/KEEP/CLOSEと独立したmarket_direction/assessmentを区別。矛盾した既知enumはHOLD/UNKNOWN, confidence0等に安全側正規化。risk_codes_v2: Lv1明示記述観測、Lv2未解決/未知、Lv3重大。未知コードはOTHER_UNRESOLVED、勝手な部分一致禁止。5予測 horizon 15,60,240,1440,10080分、BUY/SELL/NEUTRAL/UNKNOWN と0–1 confidence、無効/欠損はUNKNOWN0。confidenceは未校正方向正解推定で勝率ではない。phase2 metadata ai_quality_phase2_v1、旧 quality_policy を互換維持。optional enrichは制限内で削減しcore JSONを切断しない。通貨biasは同一batchのペア方向からの派生投票で独立検証済み強弱指標ではない。
## 10 先行予測
H1時刻完全一致のlead/lag、1/4/24/168h、chronological split、重複ラベルpurge、holdout非重複、基準zero/学習meanへのMAE5%改善、方向55%以上等の実験ゲート。local_model_qualityはlogistic/boosted stumps/ensemble/cross-FXと固定momentum/reversion baseline比較、accuracy/Brierを満たさないモデルは利用不可。鮮度と利用可否を区別。外部H1観測は許可された正確なcloseと時刻のみ、遡及入力・補間禁止。Twelve Data collectorは任意・未稼働、権利/設定/単一scheduler必要。相関は因果証明ではない。
## 11 売買研究
strategy_research.py の6独立book、60秒研究周期、各book一建玉、4ペアBUY/SELL候補、既存bookと履歴を維持。全新規候補にfresh AI context、日次basis手入力swap、quote/identity/risk/spread/cooldown/損失上限等。価格損益ベースequityで sizing、正の仮想swapを資金に加えない。仮想margin 5% ask notional、broker確認済みではない。advisory2をpair/volatility/config上限で制限、MXNJPYは特に低い上限。独自scoreは比較可能な期待値ではない。
- A_TREND: H1/H4 EMA方向一致、両AI sufficient方向一致、confidence max(trial,settings)以上、未解決riskなし。通常SL/TP scenario。
- B_LEAD: 有効で鮮度内の1h予測方向・正のstress、期限1h、日次carry0扱いでも負carry予約。
- C_REVERSAL: H1 RSI<=35/ >=65かつband外、M15変化とMACD転換確認、中央bandへの半分（H1 ATR上限）、24h期限。
- D_CARRY: 静穏range（H1/H4 ADX<25、EMA差<=ATR）、正carry必要、0.25 H1 ATR逆行、正carry半減stress、設定swing期限。
- E_ROLLOVER: longのみ、火〜金JST、名目DST対応cutoff前90–30分。仮定1日credit、0.1ATR逆行/最低1pip往復/tick reserve、cutoff+30分spread<=1pipでexit、+90分fresh tradable quoteで期限。SL/TP優先、曖昧な決済に仮想creditなし。
- F_PULLBACK: D1/H4 EMA・傾き、H4 ADX>=20、H1押目/戻りRSIとband、M15 adverse histogram縮小。AI方向非反対・confidence床、quote移動<=0.35 H1 ATR、M15 signal bar dedup、24h。H1 middle band/1.5ATR上限、半move stress。F2/F3未実装。
B/C/D/E/Fは高volatility/strong adverse/未解決risk/opposing macro等の門番を維持。現行研究 entry policy independent_context_v2、F trend_pullback_early_v1、risk_codes_v2。Phase II horizon統合は診断のみで実際のentryに未採用。legacy paper/comparisonは独立経路。B〜Eは両AIの同方向自体を必須とせず、反対macro confidence>=.65等を拒否する。新研究 G〜L（単独AI・時間軸分離・乖離転換・情報伝播・動的選択）は既存6bookと分離して実装。運用反映済み。方向条件の検証と重大risk/資金/データ安全gateの維持を区別する。
## 12 決済
primary TR-20 (target_trailing_v1) を保持。新規cohortに TP-00, TR-10/20/30/40/ATR, TR-10F/20F/30F/40F/ATRF の11方式、6×11=66理論比較、独立66口座ではない。TP-00固定、TRは目標到達でarmしピーク利益距離から10/20/30/40%戻りまたはentry ATRでexit。F系 target_floor_trailing_v1 は保持距離 max(元TP距離, TR保持距離)、初回target到達は継続、次観測以降lineに達すればexit。BUY bid / SELL ask、SL優先、期限/E条件維持。観測quoteで決済しgap時にline価格を捏造しない。floor未達決済も記録。旧cohortに追加trialの遡及生成禁止。比較は同一entry/lot/SL/targetの完全cohortのみ。brokerのTPは別経路、F系未採用。
## 13 資金・リスク
決定論的コードがlot、pip/tick、quote-to-JPY、SL/TP、risk、証拠金、gross exposure等を計算。AIが直接注文量を決定しない。JPYペアとAUDUSDの換算を区別。各経路の実装上限・最小lot・lot grid・負swap予約を守る。positive carryで損失枠を増やさない。仮想損益は実約定・commission・gap/slippageを完全再現しない。複利成長と破綻リスクは今後の評価対象。実口座移行・リスク引上げ・自動昇格は別途承認。目標未達を理由に制約を解除しない。
## 14 スワップ
manual_swap.py、4通貨native quote currency/10,000units、BUY/SELL、JST日付、account/server結合、basis unknown/assume_daily/confirmed_daily。48h有効。unknownは日次推計不可、欠損はnullでzero扱いしない。日次basis切れで新規研究候補を止める（既存exit観測維持）。MT4 raw、公式表示、手入力仮定、実付与を別管理。公式自動収集は明示許可取得までOFF。丸め、実換算、曜日/休日/複数日、balance adjustmentを独立照合。未確認をverifiedにしない。仮想swapは実付与ではない。
## 15 UI
全ページ共通4通貨カード、合計損益/lotは全証拠一致時のみ、欠損ならnull。価格/スプレッド/AI confidence、ローソク足・指標・カーソル追従日時価格（明るい黄色、JST推定/srv fallback）、選択足OHLC/指標、実際の決定履歴timeline tech/fund別、24h/7d/30d/all・最大500/kind・打切明記。取引履歴ALL/4ペア100/page、実約定履歴・order journal別、終了理由は推定で断定しない。AI品質、仮想戦略、swap、resource、journal、通知設定画面。entry三角形BUY/SELLに明るい灰色細枠 #D1D5DB 1pxを実装・配備済み。AUDUSD H1 SELL実描画確認済み（BUY・他ペア個別未確認）。
## 16 通知
Gmail通常120分集約（空送信なし、最大10最新詳細+件数、発報日時JST）、重要news/異常/復旧/positionは即時経路、SMTP acceptance≠受信。Fx_II独自Gmail日月件数capなし、provider制約あり。LINEはbroker-owned positionの実変化のみ、初回baseline、P/L変動/拒否/unknownは対象外、manual test無効。Windows HKCU Environmentの既存9設定と明示確認済みLINE bot pinを使用、秘密復元/上書き禁止。重複抑制・backoff・不明送信自動再送禁止。詳細 notification-policy.md。
## 17 データ・API
SQLite fxii.sqlite3。store.py DDL/migrationが正確なschema原本。pair_samples, pair_trades, balance_adjustments, decisions, ledger, events, demo_transport, ai_quality_quotes, strategy_trades, strategy_exit_trials, strategy_evaluations, strategy_cycles 等。時刻epoch/JST表示を区別。DBの削除・履歴書換・リセット禁止。読み取り評価はread-only接続、共有時redact。localhost bootstrap token→X-FXII-Token、GET /api/status, /portfolio, /execution/demo, /execution/paper, /strategy-research, /ai-quality, /settlement-evidence, /swap-reference, /journal, /trade-history, /research, /resources（すべて/api配下）。POST設定/発注/停止/登録は明示目的・承認のみ。SSE/stream。実装のroute/payloadはwebapp.pyで都度確認する。API tokenは出力しない。
## 18 安全
実口座拒否。MT4デモ発注はprocess opt-in、EA input、MT4 trade_allowed、UI consent、fresh verified account/margin/carry/quote、lease、risk、flat/未解決注文なし等全条件。短期lease、重複排除、consume-before-send、ACK照合、unknown隔離、即時再送/自動rearm禁止。既存実注文のSL/TPを勝手に変更しない。未接続/異常時fail closed。発注停止でもExecutor heartbeatは動作。position-safe deploymentは事前証拠→graceful stop→DB backup/integrity→fast-forward→restart off→事後同ticketまたは照合済みclose確認。失敗時自動rollbackや強制注文なし。安全確認の手動操作は例外として必要。
## 19 評価
実測期間、停止、休場、active session、データ欠損と分母明示。旧/新AI phase/risk/exit/sizing cohort分離、同条件paired、遡及backfillなし。ai_quality_quotesは実観測1/min、始終点実quote・許容120秒、gap>180秒で経路指標除外。方向hit≠取引勝率、spread控除方向収益別。Phase II horizon別、same-request baselineとpaired方向比較、因果A/Bではない。confidence calibrationはchronological 70/30、bucket別最低30 train+30 holdoutかつ全体最低sample条件、非重複、holdout Brier改善確認、auto採用なし。strategy/horizon診断はfresh origin alignment、両AI sufficient/同方向/min confidence .65/risk<2、lead使用時も一致、entry未接続。評価API上限（最新500/30日等）によるサンプル制約確認。PF、期待値、最大DD、回復期間、日次幾何収益、risk調整後収益、破綻推計、コスト、容量制約を追加予定。小標本は評価不能を明記。
## 20 開発・文書管理規則（必須）
**仕様変更が発生した場合は都度仕様書を更新する。実装のみ変更して文書を旧状態に残すことは禁止。** 仕様・実装・運用・評価状態を区別し、承認された要求をROADMAP、恒久仕様を本書、検証結果をVALIDATION_HISTORY、稼働状態をCURRENT_STATUS、変更理由・対象commit・試験結果をCHANGELOG、最新引継ぎをHANDOVERへ反映する。関連する既存詳細文書も更新。仕様変更と実装を同一変更単位でレビューし、文書だけ先行する場合は「予定/未実装」と明記。時刻・branch・SHA・根拠・未解決を残す。全ての変更で文書影響有無を確認し、影響なしならその理由を記録。文書とコードが矛盾する場合は安全側の実装を維持して差異を明示し是正、目標を実装事実にすり替えない。
作業はGitHub private、現行HEAD確認→feature branch→実装/テスト/文書→CI→Windows隔離試験→position-safe deploy。既存CI Windows Python3.12、PowerShell parser、node --check、node --test、pytest。CI緑はWindows MT4実動作や収益性の証明ではない。Windows操作は原則一括PowerShell、手動修正不要、必要な安全承認・MT4操作のみ例外。着手した実装は中断せず可能な範囲で検証まで、Windows実行は操作者に委ねる。失敗を隠さず実行ログを確認。未追跡ファイルを勝手に削除/commitしない。動作中の評価期間は不要な再起動・改修を避ける。旧ブランチ前提のdeploy scriptを無条件再利用せずallowlist/HEAD/差分を確認。文書専用branchは実装deployを要求しない。
2026-12-07追加開発手順: 承認済み作業は調査・設計・実装・テスト・CI失敗の原因調査/修正/再検証・関連文書更新まで、実行可能な範囲を連続して進め、途中報告やCI待ちだけを理由に中断しない。操作者への作業依頼はWindows側で必要な実行・実機確認・安全承認・MT4操作を原則とし、PowerShellは事前条件確認、必要処理、事後検証、結果出力を可能な限り一括化する。権限不足・安全上の停止条件・外部依存等の真の阻害要因は明示し、無断で回避しない。仕様変更時は関連仕様・ソース・テスト・状態・計画・変更/検証履歴・引継ぎを同一変更単位で更新する。新規の未承認実装や運用変更を自動開始する指示ではない。
## 21 実装と検証状態
[CURRENT_STATUS.md](CURRENT_STATUS.md) 参照。Phase II実装済み、精度の向上は未証明。仮想研究とbroker実注文を区別。
## 22 改修予定
[ROADMAP.md](ROADMAP.md)。要求の消失防止。評価に基づく次期設計、未実装UI要求、swap・外部feed・モデル・複利評価。
## 23 履歴
[CHANGELOG.md](CHANGELOG.md) と既存v0.2.0/v0.3.0/v0.4.0等。旧記述は当時の仕様であり最新保証ではない。
## 24 引継ぎ
[NEW_CHAT_HANDOVER.md](NEW_CHAT_HANDOVER.md) の起動文を新チャットへ。最新実装SHAと稼働状態を確認してから作業。会話記憶を唯一の根拠としない。

## 根拠と限界
照合対象: README、docs/ai-quality-phase2.md, strategy-research.md, v0.4.0.md, chart-timeline.md, notification-policy.md, official-swap-audit.md、config/multi_engine/strategy_research/profit_trailing/quality_phase2/demo_transport/manual_swap/budget/webapp、Executor、CI/start script、2026-12-04までの運用報告。全ソース・全DB列・全試験の逐行監査ではない。詳細な数式、schema、例外条件の最終確認は対応モジュールとtestを参照。未確認事項は推定で確定しない。

## 早期実装時点の記録（2026-12-07、配備前の履歴）
G_FUND 4h、H_TECH 1h、I_HORIZON 1h逆行/4h回復（15m回復確認）、J_DIVERGENCE 同一60m整合・乖離縮小0.2以上、K_PROPAGATION 先行モデルまたはfund更新代理（価格反応0.25ATR以内）、L_ADAPTIVE train30/holdout20の局面別選択（不足時待機）を独立仮想bookに追加。既存6book/48候補と新6book/48候補はAPIで分離（shadow_research）。新規全bookは同一既存TR20主方式・11比較、追加PRE-BE（0.5ATRで建値）/PRE-ATR（1ATRでpeak-ATR）/PRE-50（1ATRでpeak半分保持）は別tableで将来entryのみ比較、SL/TP優先・観測quote決済。gate診断は独立評価可能な条件とfirst reasonを記録、依存数値判定は未評価を明示。共通60分反実仮想はhour単位重複除去、実観測bid/ask・追加1pip stress、欠損はmissing、取引成績とは別。CTRL_AGREE_60は方向一致の診断対照で独立bookなし。新戦略は両contextの安全性・鮮度・重大risk、swap、損失/lot/cooldown上限を維持し、方向一致を戦略別に変更。H1 ATRの半分をstress幅仮説とし予測値とは区別、risk枠の20%を費用予約、負swap1日と追加1pipを合算確認、正swapを期待値に加えない。予測元時刻の期限で決済。Kはニュース配信時刻ではなくAI更新代理、因果未証明。Lは未成熟なら選択なし、固定最初30件と共通時刻cutoff後20件、固定TP試行のcost後Rを比較、train winnerをholdoutで反証しrunner-upへ後付け変更しない。API追加なし、MT4/発注経路変更なし。既存DB履歴は維持、追加tableのみ。UIに独立研究と薄灰entry枠。運用反映はCIとWindows安全配備後。閾値は固定探索仮説で収益性未証明。

追加hardening: 新研究のserver provenanceを確認。新book・反実仮想の異常はsavepointで隔離し、既存A〜Fの評価を巻き戻さない。エラーはshadow_research.errorsに明示。独立gate診断をrollover/F setup/quote等へ拡張。依存gateは未到達をnullとし、全条件を通過したと偽らない。

配備前の実装候補記録（履歴）: develop/v0.4.0-disagreement-research @ 69dcf8ccc565c8565e48c94765752165a436d35b。CI run 47730106022 success（Python451 pass、JS14 pass、PowerShell parser成功、既知StarletteDeprecationWarning 1件）。運用版は46c408aのまま、Windows配備・実測確認待ち。文書branchはコードを変更しない。最新CIと運用SHAを実作業時に照合する。

## 2026-12-07 Windows安全配備完了（最新状態）
ユーザー提示のWindows実行ログ: ALL RESEARCH DEPLOYMENT PASS。運用 develop/v0.4.0 @ 69dcf8ccc565c8565e48c94765752165a436d35b、GitHub branch HEADも照合済み。旧46c408aからfast-forward。Windows重点213 pass (12.10s)、全451 pass (33.13s)、JS14 pass/0 fail、既知StarletteDeprecationWarning各1件。4/4 ready、Executor接続true、実注文0、demo execution/process opt-in/research execution=false、研究ON、A〜F 6book/48候補、G〜L 6book/48候補、11+3決済比較、shadow errors 0、AI policy ai_quality_phase2_v1。既存仮想保有1→1、実broker positions 4ペアFLAT（配備前）、position-safe PASS。DB backup: LOCALAPPDATA/Fx_II/StrategyValidation/20261207_105426_bf7b2830/production_backup、同階層position_before.json。10:54:26 JSTはbackup/validationディレクトリ識別時刻であり正確な新cohort開始・停止時間ではない。次回DBのbook.started、cycle/quote timestampで確定。未追跡2ファイルは維持。新book各150000円、決済/保有0。旧A6決済 -1085.9148円、D2決済 +721円/保有1（為替損益、費用込みとは別）。新48候補すべて除外: fundamental context10、technical context10、forecast direction/confidence9、adaptive8、cross-horizon4、combined risk2、server provenance2、origin alignment2、fund-first transition1。first reasonのみで全gate頻度ではない。Lのtrend/range_or_transition各G〜K標本0、選択なし。配備成功は研究収益性の証明ではない。server provenance欠損の原因、複合risk除外の詳細、反実仮想の成熟、UI実描画、実際の新規entry/exitは未確認。swap ready=true、失効12/09 09:57:27.293143 JST、公式最新値・日数前提を失効前に確認更新。12/03 11:30の全体基準と12/04 Phase II基準を維持、G〜Lは独立cohort、次回12/10 11:30 JST評価。発注OFF、研究ON、不要な再起動なし。次回評価で新table disagreement_events/disagreement_pre_exits とshadow_researchを含める。文書専用branchの更新にWindows再配備不要。

### 2026-12-07 UI-001 実描画確認
ユーザー提示のWindowsブラウザ画面（AUDUSD、H1、表示100本）でSELLエントリー▼の明るい灰色枠を目視確認。運用SHA 69dcf8ccc565c8565e48c94765752165a436d35b の fxii/static/research.js はBUY/SELL共通のentry描画で strokeStyle='#D1D5DB'、lineWidth=1、strokeTextを使用し、close ×を対象外とする。AUDUSD H1 SELL実描画PASS。BUYおよび他3ペアの個別画面は未提示であり、全組合せの実描画確認とはしない。追加コード変更・Windows再配備不要。前回文書更新 b42c12975150d823e54146020381693393ab1175 のCI run47732505401 successを確認。

## 2026-12-07 戦略履歴推移 UI（実装候補・配備前）
資産・損益の直後に戦略履歴推移タブ。A〜Lの主仮想取引のみ、口座/server厳密分離、認証GET /api/strategy-history?days=1|7|30|90|0。既存strategy_books/trades/evaluationsをquery_onlyの一貫read transactionで集計し、DB schema/書込/売買条件/EA/API呼出予算は変更なし。累積為替損益・仮定Swap合計切替、元本比収益率、決済件数、為替勝率、確定損益DDを実時間階段線で表示。期間開始前の累積を維持し、book開始前は空白、決済0の勝率null。日別候補成立時間は保存済みhourの1件以上適合、観測時間と部分評価を別記、未観測日空白、JST。表示戦略選択、A〜F/G〜L、カーソル、全戦略一覧、最新100主取引（期間内建て/決済または保有中）を表示。比較決済試行・反実仮想・実MT4損益は除外。観測最大DDは既存book値、確定DDと区別。過去含み損益は保存されておらず復元しない。表示中のみ60秒更新。現行運用69dcf8cを維持し、CI成功後PositionSafe配備。既存研究開始日をリセットしない。

履歴表示範囲は最古のbook開始以降に制限して不要な開始前空白を減らす。日別候補点はその日の最後の保存評価時刻、欠損日をまたいで接続しない。概要の戦略数表記も12に整合。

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

## 出来高・先物建玉・COTによる仮想新規判定（participation_v1）

対象はA〜L、4ペア、BUY/SELLの計96候補。市場が開いている間、既存の60秒研究周期で候補を評価する。H1のティック数はブリッジが返す直近確定足の値で、足の途中では更新しない。取引所データとCOTはWindowsの1時間ごとの独立収集で更新する。採用時刻は取得した時刻以降。過去の候補・建玉に遡って適用しない。

| 戦略 | 新規候補に適用する追加条件 |
|---|---|
| A トレンド | ティック活発、先物出来高、建玉増、COT逆風回避 |
| B 先行予測、F 押し目・戻り、H テクニカル、K 情報伝播 | ティック活発、先物出来高、建玉増 |
| C 反転 | ティック活発、反転方向と反対側へのCOT偏り |
| D キャリー | ティック平穏、COT逆風回避 |
| E ロールオーバー | ティック平穏 |
| G ファンダメンタル | COT逆風回避 |
| I 時間軸 | ティック活発、COT逆風回避 |
| J 乖離 | 反転方向と反対側へのCOT偏り |
| L 適応 | 当該候補で選択されたG〜Kの条件を継承 |

- 活発は当該H1ティック数÷先行20確定足の中央値が0.8以上、平穏は1.5以下。MT4配信元が観測した更新回数を使用する。
- CMEはJPY・AUD・MXNの標準対ドル先物について、全限月合計の当日出来高、建玉残高、前日差を取得する。出来高は先行20観測日の中央値比0.8以上、建玉増は前日差が正。クロスでは同じ取引日の両脚が個別に条件を満たす必要がある。最初の20観測日は出来高比を保留し、建玉増を独立評価する。
- CFTC TFF Futures OnlyのLeveraged Moneyについて、(long − short) ÷ 総建玉を通貨ごとに計算。USDを基準0とし、基準通貨 − 決済通貨でクロスを合成、SELLでは符号反転。逆風回避は方向調整値が−0.10以上、反転用の偏りは−0.10以下。同一報告日の両脚を要す。これらは事前に定めた研究閾値であり、期待リターンの推定値ではない。
- UTC取引日から5暦日を超えたCME、報告基準日から14暦日を超えたCOT、欠測・ゼロ分母は未取得扱い。取得済み条件の一つでも不成立なら新規研究候補を除外する。未取得だけでは除外せず、既存判定を継続。スプレッド・損失・予算など既存の新規制約を満たす必要がある。
- チャート画面ではローソク足の直下にMT4ティックボリュームを棒で表示する。通貨ペア・時間足・表示本数・横軸を価格と共有し、カーソルで確定足の日時と回数を確認できる。欠測は空欄とし、0回を区別する。専用欄「FX先物とCFTC建玉報告」には選択ペアの対ドル先物を通貨別に表示する。CME取引日・出来高・建玉残高・前日差、COT報告基準日・純建玉比率、未取得・期限切れを区別する。戦略研究欄にはH1基準の比率と各候補の判定理由を表示する。候補に元の適否と追加判定、新規仮想建玉に入力と出典の観測値を保存する。旧履歴、決済、デモ注文は従来の経路を使用する。オーダーブックは保留。
- 収集先はFXII_HOME配下のparticipation.sqlite3。同一日・通貨・出典では初回取得版を保存する。CMEの確報PDF取得が失敗した場合は同ディレクトリのcme-fx-final.pdfを読める。正規に取得した日次確報CSVはcme-fx-final.csv（UTF-8）で自動取込。ヘッダーは trade_date,product,volume,open_interest,oi_change,status。日付はYYYY-MM-DD、商品は6J/6A/6M、数量は整数枚、statusはfinal。各行は標準先物1商品の全限月合計。公開元の変更やアクセス拒否は取得エラーとして次回再試行する。
- 公開元 [CME Daily Bulletin・Section 01B](https://www.cmegroup.com/market-data/daily-bulletin.html)、[CFTC TFF Futures Only](https://publicreporting.cftc.gov/d/gpe5-46if)。

## グラフ間縦カーソル連動（2026-12-08）

- チャート画面の価格・ティックボリューム・MACD・RSI・ATR・ADX・AI判断時系列、資産・損益画面の口座全体5グラフと通貨別3グラフ、戦略履歴推移画面の6グラフで、同一画面内の任意のグラフから縦の点線を同期する。機器負荷履歴も共通処理対象（概要画面は当該1グラフのみ）。
- 横線および日時・値のツールチップは操作元のみ。同期先には時刻の縦線のみ描画し、各グラフの縦軸・系列・表示期間・データを変更しない。
- 同じ時刻を各グラフ固有の横軸に変換する。実時間軸はその経過時間で位置を算出、ローソク足と下段指標は対応する確定足に合わせる。MT4時刻とUTCの照合は既存のserver clock_offsetを用いる推定で、過去の夏時間は未補正。時差未取得時は異なる時刻基準間で同期しない。対象時刻が表示範囲外・確定足の欠落区間、データ無しで軸未描画、非表示のグラフには線を描かない。実時間軸の観測欠測区間は時刻のみ表示し値を補間しない。
- 描画は操作を遮らない縦線の重ね表示。カーソルが範囲外に出る、leave/cancel、タブ・通貨ペア・時間足・表示期間や指標の設定を変更する際は関連する縦線を消去。自動更新時には有効なカーソル位置を再計算する。静的UIのみ変更し、売買・戦略・DB・API・設定に変更なし。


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
