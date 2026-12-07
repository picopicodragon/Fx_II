# Fx_II 変更履歴（引継ぎ用）
初版 2026-12-04。過去履歴はGitと既存docsを原本とし、ここでは主要変更を要約。短縮SHAは特定のための手掛かり、実作業時は完全SHAを取得する。
| JST | commit | 内容・検証 |
|---|---|---|
| 12-03 11:30 | a1c5ffc | 評価基準、F_PULLBACK追加で6戦略、旧6決済方式 |
| 12-03 | a726b656 | 資産/ペアグラフ、全4証拠の含み損益、実履歴とbalance adjustment分離 |
| 12-03 | a1e4b46 | 通知詳細 |
| 12-04 | d3b655d | dashboard details、カーソル日付価格/選択指標、共通4カード、取引履歴、Gmail発報日時。168 focused/406 full/14JS |
| 12-04 | b279c28 | fixed TP floor trailing追加、11 exit variants、primary TR20維持。旧cohort遡及なし |
| 12-04 | 063b75a85d793516a1137f23e165085020f86d75 | Phase II-A risk registry/5 horizon schema、CI47249070654 success |
| 12-04 | d5bb6bf69370e40a69e1adb7d7a85d7dc51770b1 | Phase II-B 7足/特徴/通貨evidence、CI47249264910 success |
| 12-04 | 8999dd4c0e0b0bd716f306ba70c6a48bc86a1695 | Phase II-C cohorts/calibration/integration診断、CI47249565072 success |
| 12-04 | 46c408a20e6f2b88bd2f5fdfe718654f048c97ce | Phase II hardening、CI47249856899 success、442Python/14JS、Windows実動確認、精度未証明 |
| 12-04 | 変更なし | Windows Update、MT4 EA復旧、発注停止維持 |
| 12-04 | 文書専用branch develop/v0.4.0-specification | 仕様詳細・状態・roadmap・評価履歴・変更履歴・引継ぎ・新チャット手順の初版、仕様変更時の文書更新義務。コード/DB/運用変更なし |
以後は仕様変更ごとに同時更新。日時、変更理由、要求ID、対象path、親/実装SHA、CI/Windows試験、実装/検証/未解決の区別、運用反映日、文書影響を記録する。初版文書自身のSHAはGitで確認（自己参照不可）。

## 2026-12-07
文書専用branchに93.93h経過評価、最新状態、次期研究提案、引継ぎを追記。運用コード・恒久仕様・DB・設定変更なし。仕様変更なしのためSPECIFICATION本文は維持。根拠はVALIDATION_HISTORY。文書CIは当該commitのActionsで確認。

### 2026-12-07 スワップ復旧追記
操作者報告の再診断を状態・評価履歴・引継ぎ・計画に反映。期限12-09 09:57:27 JST、assume_daily、ready/eligible true、swap除外0。仕様・運用コード・DB変更なし。通知/UI改善は提案のみ。

### 2026-12-07 AI方向乖離・取引機会拡大研究
ユーザー承認に基づきAI-004/STR-004/VAL-004を正式研究対象に追加。SPECIFICATION 1.1、ROADMAP、CURRENT_STATUS、HANDOVER、NEW_CHAT_HANDOVER、詳細 ai-disagreement-research.md を更新。G〜L・検証設計は提案、未実装。現行ソース46c408aの方向gateを照合。運用コード/設定/DB/実発注/現行評価期間は変更なし。文書CIは当該commitで確認。

## 12-07 早期並行研究方針
12-10評価を待たずG〜Kの独立shadowを段階的に実装・検証する方針。既存A〜F/11決済方式、DB、評価開始時刻、発注OFF、予算・安全上限を維持。新研究は独立開始時刻と共通期間対照を記録。Lは独立検証後。必要な安全配備停止は記録し、CI・Windows検証前に稼働済みとしない。現時点は文書方針のみ、コード未変更。
