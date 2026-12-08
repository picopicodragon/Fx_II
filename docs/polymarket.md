# Polymarket 市場期待研究 v1 (2026-12-08 JST)

月額予算 0 円固定。国際版のみ、公式公開 API GET、認証・ウォレット・発注・有料契約なし。問い合わせなし。
公式研究ガイド https://institute.polymarket.com/data と規約 https://polymarket.com/tos を参照。
加工は許諾の代替ではない。初期状態は未確認でネットワーク停止。個人研究・無料取得・保存の適用条件確認後、FXII_HOME/Fx_II（通常 LOCALAPPDATA/Fx_II）の polymarket.json に local_research:true, free_api_scope_confirmed:true, budget_jpy:0 を設定し稼働。外部AIへの派生情報送信は derived_ai_scope_confirmed:true を別途設定した場合のみ既存の予算付き提案に付加。生データ送信なし。MT4発注反映なし。Polymarket注文機能なし。
5分毎の独立 Windows pythonw タスク。Gamma最大4ページ、明確な金融政策の二択質問を通貨別最大4件、CLOB板は時刻・気配・幅・流動性で検証。未取得・古い・不明は欠損。401/403/451は24時間停止、他エラー30分。個々の市場をローカルSQLiteに保存、1時間の確率差を方向付きで集計し両通貨の相対変化を得る。確率は真の確率ではない。イベントの意味・決済条件確認が必要。現時点の自動分類は明確な政策変更質問のみ。
次世代研究の観測時点で加工情報を保存、A–L全12戦略の既存 baseline trial と時刻・通貨を一致させ、追加条件採否を比較（未採用はゼロ、欠損は分離）。4/24h価格のみ・スワップ除外。30件以上でも記述統計であって優位性認定ではない。過去データの自動バックフィルは未実装。保存された時点以後の再集計可能。既存戦略、AI予算、Google Cloud予算、発注安全制御は不変。専用UIは次世代研究内。
Windows: deploy-nextgen.ps1 PositionSafe または UnattendedFlat。既存参加情報タスクを pythonw + 回転ログに変更。実機検証は未実施。

## v2 拡張（2026-12-08）
公開研究ガイドの範囲に限定する個人ローカル研究 opt-in: public_research_opt_in=true, local_research=true, budget_jpy=0。これは個別利用許諾確認ではない。組織・商用・再配布や外部AI、注文への許可とは別。従来の free_api_scope_confirmed は明示確認時のみ。
Data API /oi は condition ID 一致の非負値を時刻付き保存。単位はAPI値、過去のOIを推定しない。CLOB /prices-history は最大2市場/周期、1時間粒度・最大期間、取得時刻と価格時刻を区別。ライブの5分/1/4/24時間変動には保存済み板観測のみ使用。インフレ・雇用・地政学は方向を推定せずリスク補助のみ。欠損は欠損表示。
次世代の全12戦略×4通貨の基準候補と実際のFX決済価格を比較し、PF、勝率、累積bp、最大DD、後半30%とストレス差を計算。過去履歴の探索比較は別枠（現在発見した市場による選択バイアス、過去板/OIなし、4/24h候補が存在する範囲のみ）。過去の全戦略完全再現や統計的優位の立証ではない。発注反映なし。UIに取得時刻、履歴件数、過去比較を追加。
