# Fx_II 評価・検証履歴
初版 2026-12-04 JST。ユーザー報告・過去の評価集計を転記した要約。原始DB/ログをこの文書で再集計したものではない。次回は根拠の期間・分母・版・欠損・費用を明示。
## 2026-12-03 11:30開始 → 12-04 10:39 cutoff（23h09m、24h早期評価）
基準 b279c289c73a8313e5a3ac9c7960ce88d0924258、収集10:45。観測5500/5556=98.99%、全4同時1372/1389=98.78%、max gap14分。ERROR0、AI WARN14、news WARN9、quote WARN4/recovery4、stop6。07:13:06同時欠損、原因未確定。
API 114 calls/99完成、tech40.906404円+fund10.125648円=51.032052円、407115 input/16351 output tokens、30日推計1587円（過去72h推計2309円）。推計は稼働日/休場や予約額で変わる。
旧AI 159 decisions HOLD123 SELL23 KEEP10 BUY3。direction hit 15m20/38=52.63%、1h15/33=45.45%、4h10/28=35.71%、24h/7d評価不能。spread控除方向収益 -2.66/-3.02/-5.24bp。tech hit52/43.48/31.58%、fund53.85/50/44.44%。小標本、取引勝率とは別。モデル16 usable0（鮮度等）。予測累積4通貨pool 1h47.7%、4h49.6%、24h30%。
候補 hourly1104、context768、AI/EMA179、adverse130、other27。新規 A_TREND USDJPY BUY .01、entry160.905、SL160.575、TP161.400、12-04 08:38:08、10:45 bid161.004 +99円（仮想）。A累積closed5/open1、実現価格-737.9148円、D closed2 +721円、他4取引なし。旧cohortのみ、新11方式評価未成熟。
実デモ: USDJPY .01 net-213円（期間外）、AUDUSD .02 net+840円（12-03 21:13:36推定、swap0 commission0）、期間+840円、累積+627円、balance adjustment -30円（帰属未確認）、残高5,000,597円。期間equity+605円（開始含み235円）。約定原因は未証明。実新規注文なし。
settlement evidence4026、履歴連続、swap実付与未検証。Gmail通常11/重要22 accepted、LINE1 accepted、受信確認ではない。PCメモリ95.5%、SSD60℃、ストレージ41.52%（当時）。
## 2026-12-04 UI/決済/Phase II
d3b655d dashboard details、Windows168 focused/406 full/14JS。b279c28 11 exit variants、新cohortのみ。Phase II A 063b75a / B d5bb6bf / C 8999dd4 / hardening 46c408a。各CI success、最終 [CI](https://github.com/picopicodragon/Fx_II/actions/runs/47249856899) 442 passed/1 warning、14JS、Windows204 focused/442 full/14JS。
position-safe deployment前後4通貨flat、executor true、orders0、unresolved0、execution=false、processoptin=false。DB backup integrity確認済みとの報告。4×7足150本、W1/MN1 closed。phase2 new tech2 old161 paired0 calibration0 integration34行、収益精度改善未証明。詳細CURRENT_STATUS。新fundは当時未確認。初回postcheck AUDUSDObserverのpath引数不足、読み取り修正版で成功（製品障害ではない）。
## 2026-12-04 Windows Update復旧
計画停止。0/4 primary stale→4/4復旧、Executor未接続はEA未割当を目視、別USDJPYに設定後3/3接続成功、heartbeat1.36/.37/1.37秒、orders0、enabled=false、trade_allowed=false、v1.020。研究6/11、発注OFF。停止開始/復帰の正確な時刻は次回ログから確認。メモリ95.5→51.1→41.6%観測。テスト基準維持。
## 次回予定
12-07(月)09:00以降（全体93h30m、Phase II約69h30m、09:00なら）。週末休場と稼働時間を分離。12-10 11:30、12-17 11:30、2027-01-02 11:30はそれぞれ1週/2週/30日基準（実施時刻は操作者に合わせ記録）。12-06の72hは12-07評価に統合。新規評価は追記、旧結果の誤り訂正は理由を残す。
