# Fx_II 最新引継ぎ
更新 2026-12-07 JST。新規チャット開始文: [NEW_CHAT_HANDOVER.md](NEW_CHAT_HANDOVER.md)。
## 必読順
SPECIFICATION → CURRENT_STATUS → ROADMAP → VALIDATION_HISTORY → CHANGELOG → 本書。詳細は既存 docs/ai-quality-phase2.md, strategy-research.md, chart-timeline.md, notification-policy.md, official-swap-audit.md, v0.4.0.md。最新版のコード/テストを照合する。新研究要求は [ai-disagreement-research.md](ai-disagreement-research.md) を必読。旧READMEの固定時刻等は歴史的記述。
## 運用版と現在地
運用 branch develop/v0.4.0、基準 46c408a20e6f2b88bd2f5fdfe718654f048c97ce、文書 branch develop/v0.4.0-specification（初版は運用版に未merge）。Phase II実装、6戦略/11方式、研究ON、発注OFF、budget3000/premiumOFF、4通貨接続とExecutor1.020接続正常を復旧ログで確認。Windows Update後は追加コマンド不要。実口座禁止。12/07 09:25:47評価完了、元の12/03 11:30、Phase II12/04 11:30頃を維持。次回12/10 11:30基準。手入力swapは12/07再登録でready/eligible=true、assume_daily（1日分仮定）、期限12/09 09:57:27 JST。候補0/48、swap除外0、context26/adverse8/F evidence8/AI-EMA6。実付与未検証。統合0/68、A累積-1085.9148円、D+721円/open1。詳細CURRENT_STATUS/VALIDATION_HISTORY。
## 次の作業
1. 12/09 09:57:27 JSTの失効前にswap最新公式値・日数前提を確認更新し、Windowsの稼働HEAD・各GET API・時刻・DBを読み取り確認。次回も旧/新phaseを分けた期間評価を実行。正確なcutoff、active hours、欠損、標本数、費用、仮想/実取引を別表示。新AIの全更新/校正/統合eligibleの有無を確認。生ログ・秘密は共有しない。
2. 収益目標10,000%必達開発目標、100,000%上位に対する乖離と改善仮説。現段階で実現性未証明。新研究の改修判断は12-10評価を待たず進める。12/07承認済 AI-004/STR-004/VAL-004: 方向乖離・時間軸差・取引機会拡大・独創仮説。G〜Lは設計案、未実装。既存6bookを対照として保持し、方向条件の検証と安全gateを分離する。
3. UI-001 entry三角形の薄灰枠を次回改修で実施。仕様の変更があれば関連文書を必ず同じ変更単位で更新。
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
