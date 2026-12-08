# 次世代研究：TimesFM・TA-Lib 統合 (2026-12-08)

## 構成とデータ
- TimesFM は Google BigQuery の `AI.FORECAST` を使用。初期モデル TimesFM 2.5、選択可能モデル TimesFM 3.0（提供状況・リージョンに依存）。モデルのローカル配布やGPUは不要。Windowsには BigQuery Python クライアントのみを導入する。
- TA-Lib 0.6.8 / NumPy 2.x の Windows バイナリを使う。RSI14、ADX14、MACD(12,26,9)ヒストグラム、EMA20-50差、ATR14、BBANDS20(2σ)内の位置、Slow Stochastic K(14,3,3)。価格依存のMACD/EMA/ATRを終値基準のbpに正規化。従来の計算は維持する。
- USDJPY / MXNJPY / AUDJPY / AUDUSD の識別済みデモ口座・サーバー・新鮮な気配・ブローカー時刻を検証。確定H1末尾が5分以内のときのみ採取。TA-Libは60本以上、TimesFMは128本以上。無効・不足・未確定は欠損。週末等の欠けた取引時間を補間せず、TimesFMには等間隔の取引足番号を合成日時として送る。実日付・口座・資産・注文・APIキー・ニュースは送信しない。次の壁時計H1の実測を取れない場合は欠損。
- Google側では 128本×最大4通貨の終値と合成時刻・通貨識別子を配列パラメータ送信、1取引足予測、90%予測区間。モデル識別を厳格に分離（timesfm_bp / timesfm3_bp）。予測値・区間・時刻・重複を検証。予測の受領を起点5分以内に限定する。
- `nextgen-research.sqlite3` に model_cloud_jobs および model_forecasts を追加。既存データを削除・再計算しない。実測値は予測対象時刻から120秒以内に観測された最初のbid/ask仲値。同じ対象の横ばい、直近H1リターン継続とMAE(bp)、方向一致率、90%区間実測カバー率を比較。実測は終値ではなく仲値近似。区間・方向は確率保証ではない。
- 既存12戦略の eligible 判定後に追加条件を検証する独立研究ルール26件、独立指標ルール18件。A/L=ADX、B/H=MACD、C=RSI逆張り、D/E=ATR低下、F=BB押し戻し、G/K=EMA差、I=TimesFMモデル別、J=Stochastic逆張り。既存68件と合わせ新規DBは112件。既存DBが120件枠に近い場合は既存仮説を保持し、枠内だけ追加。既存戦略の実取引・決済・注文経路は変更しない。前向き検証の期間・コスト・補正はv1準拠。モデル精度は未確定、独立AI討論は保留。

## クラウド制御
- 初期OFF。課金有効Google Cloudプロジェクト、BigQuery API、実行権限、ADCが必要。ローカル設定ファイル `nextgen-models.json` にリージョン・モデル・有効フラグのみ保持し、プロジェクトIDはユーザー環境変数から取得。認証情報はADCに委ねる。
- 1 UTC時間に最大1ジョブ、UTC日24件 / UTC月400件、口座・プロジェクト変更をまたいで共有。ジョブ予約は送信前に永続化、失敗・未確定もカウント、自動再試行なし。最大スキャン64MiB/ジョブ、サーバー45秒目標、クライアントタイムアウト、可能な場合取消。金額のハード上限ではなく、BigQuery のモデル使用料等はOpenAI予算外で別途発生し得る。Google Cloud 側で予算・課金監視を設定する。
- クラウド障害・TA-Lib未導入は研究データ欠損として扱い、既存戦略は継続。ネットワーク呼び出しは独立研究スレッド、SQLite書込トランザクション外。
- UI「次世代研究」にTA-Lib最新値、TimesFM稼働・日月ジョブ数、予測比較、区間・実測・欠損を表示。ファクター比較にも指標を追加。無効状態は予測未取得と明示。
 
## 配備・運用
既存 Windows PowerShell の安全配備スクリプトを利用。対象ブランチ develop/v0.4.0-nextgen-project-env の固定SHAを検証して取得し、`scripts/deploy-nextgen.ps1 -Root <root> -Expected <SHA> -PositionSafe`。TA-Lib等の依存3種のバイナリをインストールし、隔離回帰試験を実施。MT4建玉保持を検証後、既存プロセス停止、DBバックアップ、fast-forward、起動、API・UI確認、GitHub同期。発注を自動再許可しない。
 
Google Cloud SDK を使う場合、課金有効プロジェクトの管理者が BigQuery API を有効にし、アカウントに BigQuery Job User / Service Usage Consumer 等の必要権限を設定する。Windowsで `gcloud auth application-default login` と `gcloud auth application-default set-quota-project $([Environment]::GetEnvironmentVariable('GOOGLE_CLOUD_PROJECT_ID','User'))` を実行。配備後 `.venv\Scripts\python.exe -m fxii.nextgen_models --location US --model "TimesFM 2.5" --enable`。停止は同コマンドから `--enable` を除外。設定は次回観測で反映。BigQuery本番接続は Windows 上の正規の認証で確認する（CIでは外部課金なし）。
 
参照: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast / https://cloud.google.com/bigquery/pricing / https://github.com/TA-Lib/ta-lib-python

## 2026-12-08 TimesFM プロジェクトID取得元の変更（次回Windows配備予定）
ユーザー環境変数 `GOOGLE_CLOUD_PROJECT_ID` を唯一のプロジェクトID取得元とする。Windowsは現在の実行ユーザーの永続環境変数（HKCU\\Environment）を読み取り、古いプロセス環境やシステム環境、旧JSONのproject値にはフォールバックしない。非Windowsは同名の環境変数を使用する。未設定・不正値の場合はクラウド予測を実効停止し、TA-Libと既存研究・データは維持。新規設定JSONはprojectを保持しない。既存JSONのmodel/location/enabledはそのまま互換読込する。認証・課金はADCの既存設定を維持し、プロジェクト変更時はADC quota projectも合わせること。CLIは `python -m fxii.nextgen_models --location US --model "TimesFM 2.5" --enable`（旧--projectは環境変数との一致確認のみ）。次回配備ブランチ `develop/v0.4.0-nextgen-project-env`。本変更のWindows反映は次回作業と同時に行い、現在稼働中の本番は変更しない。


## 2026-12-08 独立予算管理
OpenAI API月額3,000円（既存設定・研究共有枠最大300円）は維持。Google Cloud月額1,000円は別枠。UTC月の全クラウド試行（失敗含む）につき2.5円の運用予約を割り当て、残額不足時はTimesFMのみ停止。実請求額ではなく400件枠の予算配分であり、料金・為替・税・他サービスの実費を保証しない。実請求はGoogle Cloud Billingで確認し、予算通知を別設定する。TA-Lib・OpenAI・既存戦略の制御は変更しない。UIに独立予算・予約額・残額を表示。

## 2026-12-08 Polymarket 研究
[詳細仕様・運用条件](polymarket.md)。独立予算0円、ローカル加工、A–L比較、外部AI派生情報は別許可、発注不可。Windows配備・実データ検証待ち。
