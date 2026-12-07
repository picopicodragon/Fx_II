# Fx_II 現行状態
更新: 2026-12-07 JST。仕様原本 [SPECIFICATION.md](SPECIFICATION.md)。以下は最終報告時点でありリアルタイム監視ではない。
## 実装基準
運用 branch develop/v0.4.0、稼働報告SHA 46c408a20e6f2b88bd2f5fdfe718654f048c97ce、Phase II branch develop/v0.4.0-ai-quality-phase2。CI run 47249856899 success、Python 442 passed/1 StarletteDeprecationWarning、JS14 pass、Windows focused204/full442、ユーザー報告。文書専用branch develop/v0.4.0-specification はこの実装を親とする。運用PCのHEADを変更しない。GitHub private。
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
AI方向不一致の時間軸差・転換兆候としての利用、取引機会拡大、独創的仮説を正式研究対象へ追加。G〜Lは仮称・設計案、未実装。既存6戦略/11方式・発注OFF・予算/リスク・DB維持。詳細 [ai-disagreement-research.md](ai-disagreement-research.md)。
## 次の行動
12-09 09:57:27 JSTの失効前に最新公式値と付与日数を確認し更新。日数不明なら無理に1日分としない。発注OFF、研究ON、DB/評価基準維持。12-10評価まで不要な改修/再起動を避ける。次期設計はROADMAP、未承認の提案は実装しない。[ROADMAP.md](ROADMAP.md) と [HANDOVER.md](HANDOVER.md) 参照。

## 12-07 早期並行研究方針
12-10評価を待たずG〜Kの独立shadowを段階的に実装・検証する方針。既存A〜F/11決済方式、DB、評価開始時刻、発注OFF、予算・安全上限を維持。新研究は独立開始時刻と共通期間対照を記録。Lは独立検証後。必要な安全配備停止は記録し、CI・Windows検証前に稼働済みとしない。現時点は文書方針のみ、コード未変更。
