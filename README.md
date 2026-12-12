# Fx_II | USDJPY AI-assisted MT4 demo forward test

**Status: prototype for forward testing only. Live orders are forbidden in both Python and MQL4.** This software is not a claim of profitable or dependable autonomous investing. Test extensively and compare each operation with the MT4 terminal.

## Quick start (Windows 11)

Prerequisites: Windows 11, Python 3.12 (with `py` launcher), Rakuten Securities MT4 desktop terminal installed, **RakutenSecurities-Demo** account logged in, USDJPY data available, OpenAI API key created with billing enabled. **Do not put the API key into repository files.**

Open PowerShell in your existing local repository, e.g.:

```powershell
Set-Location 'C:\Users\Suzuki\Documents\ChatGPT\Fx_II'
git pull origin main
[Environment]::SetEnvironmentVariable('OPENAI_API_KEY', 'YOUR_API_KEY', 'User')
# Close and reopen PowerShell so the new user environment variable is visible.
.\scripts\setup.ps1
.\scripts\start.ps1
```

If you have already set `OPENAI_API_KEY` as a Windows user environment variable, **skip** the SetEnvironmentVariable line. The API key must never be pasted into chat, committed, or entered into the local UI. `setup.ps1` installs a virtual environment and copies the `.mq4` EA source to detected MT4 terminals.

**One-time MT4 action (cannot be performed from GitHub/cloud):** MT4 → File → Open Data Folder → `MQL4\Experts` → open `Fx_II_Bridge.mq4` in MetaEditor → **F7 Compile** → restart Navigator → drag `Fx_II_Bridge` onto **one USDJPY chart** while logged in to **demo**. In the EA Common tab, allow algorithmic trading, and enable AutoTrading in MT4 (green). Check Experts and Journal tabs for diagnostics. Under Options → Charts, ensure sufficient chart bars and let H1/H4/D1 histories load. The EA will refuse a real account, another symbol, or missing local bridge token.

Once Python, MT4 and EA are running, open **http://127.0.0.1:8765/** in a browser on the same PC. The status should read `楽天MT4 DEMO 接続中`. Running Python without MT4 allows the UI to display, but **no orders or AI decisions** will run until the market data and accounts are validated. During weekends, public holidays, or when MT4 is closed, automatic entries do not run.

Optional login startup: `.\scripts\register-startup.ps1` (remove with `unregister-startup.ps1`). Windows must be awake and logged in, MT4 must remain running, and the user environment variable must be accessible. The scheduled task starts the Python service, **not MT4**; configure MT4 startup separately if required.

## Architecture

```text
Fed / BoJ / Google News RSS  ----> Python news ingestion ---┐
                                                               ├> OpenAI Responses API (JSON schema)
Rakuten MT4 demo <-> Fx_II_Bridge.mq4 <-> FILE_COMMON CSV <-> Python indicator engine
                  ^                                        |   risk checks + SQLite budget
                  |                                        v
          OrderSend/OrderClose <---- idempotent signed command queue
                                                               ^
                                       127.0.0.1:8765 dashboard
```

The MQL4 EA exports only **closed** H1/H4/D1 bars, quotes, open orders and recent closed trade history. Python persists closed trade performance (realized profit, swap, commission, and win rate) in SQLite; the EA can only read trade history visible in the MT4 Account History tab, so select **All History** to import older trades. Python calculates EMA20, EMA50, RSI14, ATR14. Four technical analyses run at **01:10, 07:10, 13:10, 19:10 JST**. A news analysis runs **once per JST business day after 08:30** while the system is online. If the PC is off, missed technical slots are skipped, not replayed. At launch after 08:30, an outstanding daily fundamental check is performed on the first scheduler cycle. News includes timely headlines from approved official and aggregation RSS feeds; failing feeds or fewer than two fresh items prevents fundamental updates. Any feed or API failure blocks entries, not auto-fills guesses.

All model responses must adhere to a strict schema. Model confidence must exceed the default 0.72 threshold; H1 and H4 trends must confirm the model signal; the most recent fundamental opinion (under 30h) must not contradict it. **Only deterministic code calculates risk, lot size, stop-loss and take-profit.** Initial stop = max(1.8 × H1 ATR, broker stop level + spread buffer); take profit = max(2.7 × ATR, 1.3 times stop distance). Swap long/short information is shown separately, including swap type; **positive carry is not assumed**, and broker swap can change at any time. Trades can remain open across days unless stop, profit target or manual close acts. This project does not yet implement a dedicated portfolio-level carry optimizer, news release blackout calendar, trailing stop, or auto-reversal of open trades.

## Risk controls and assumptions

| Control | Default | Enforcement |
| --- | ---: | --- |
| Account type | Demo only | Python + EA |
| Pair | USDJPY | Python + EA |
| Max planned loss per trade | 1% equity | Python sizing; EA hard cap 5% |
| User-configurable single trade cap | 5% equity maximum | Python validation; EA never above 5% |
| Daily equity loss for new entries | 3% | Python |
| Drawdown for new entries | 8% from recorded high | Python |
| Max spread | 2.5 pips | Python; EA hard cap 3.0 pips |
| Open Fx_II positions | 1 | Python + EA |
| Available margin after entry | At least 50% of equity | EA |
| Cooldown after filled entry | 180 minutes | Python |
| Stop-loss / take-profit | Both required | Python + EA |
| New-order kill switch | Dashboard auto-trade OFF | Python |

**Important**: Stop orders and a 5% risk calculation do **not** mathematically cap realized losses. FX gaps, execution price slippage, platform disconnection, stop-level changes, swaps, commissions, currency conversion, and broker-side failures can exceed planned loss. The drawdown and daily limits block new entries but do not liquidate existing positions. For a demo, this is acceptable for observation; it is not production-grade risk protection.

## API budget (default ¥3,000 / JST calendar month)

`gpt-4.1-mini` (approved rates: input **$0.40** / 1M tokens, output **$1.60** / 1M tokens). The Python app reserves **¥15 for each request before sending**, debits at least that reserve even if a request fails, uses a conservative USD/JPY conversion floor **180** and an additional **1.5×** cost factor. It refuses API calls once its own ledger would cross the configured monthly cap. The local account-specific ledger is at `%LOCALAPPDATA%\Fx_II\fxii.sqlite3`; the application never calls OpenAI search tools. Manual analysis uses the same budget.

This is a **local-estimate and local-request ceiling, not an enforceable OpenAI billing ceiling**: costs from other applications sharing `OPENAI_API_KEY`, changes in OpenAI pricing, taxes, exchange rate, uncaptured billable activity and account-wide charges cannot be observed. For a true account-level cap, configure billing/alerts or project limits in the OpenAI Platform independently and reconcile invoices. Prices and exchange margins must be reviewed if the model/pricing changes.

## Configuration and data

- `%LOCALAPPDATA%\Fx_II\config.json` settings (strict validated schema)
- `%LOCALAPPDATA%\Fx_II\fxii.sqlite3` events, decisions, usage reservations, commands
- `%LOCALAPPDATA%\Fx_II\ui_token.txt` local UI token
- `%APPDATA%\MetaQuotes\Terminal\Common\Files\Fx_II\` bridge token, snapshots and command/ack CSV
- API key is **read only** from the Windows user environment variable `OPENAI_API_KEY`, never from the UI/config or git

No bridge secret, token or trade execution data is included in Git. The dashboard listens only on 127.0.0.1:8765, rejects foreign Host/Origin and requires a local token on API calls; no inbound internet port or firewall rule is required. If you access the desktop remotely, use an authenticated Windows remote desktop session, not router port forwarding.

**Manual operations:** BUY and SELL require explicit browser confirmation and pass the same risk checks. CLOSE requires the existing Fx_II ticket and confirmation; it cannot close somebody else's EA trades. An unacknowledged command blocks further orders until MT4 terminal orders/history are verified and the operator explicitly clears the pending command in the UI. The EA **consumes command IDs before OrderSend** to prevent accidental duplicates on a crash; that may intentionally leave a valid order unexecuted instead of executing it twice. The application does not auto-resubmit uncertain orders. Do not attach the EA twice or run multiple independent Fx_II instances against the same bridge folder.

## Testing & forward-test acceptance

Run unit tests using `python -m pytest -q` after `pip install -r requirements-dev.txt`. GitHub CI runs offline tests on Windows. Trading cannot be fully verified in CI because Rakuten MT4 and the demo credentials are not provided.

Before enabling automatic orders, check these **on the target Windows machine**: (1) EA compiles without error, (2) both account and symbol show Demo/USDJPY, (3) state and closed candles update during market hours, (4) no orders occur with AutoTrading off or stale quotes, (5) manual BUY creates no more than one position with broker-side SL+TP, (6) manual CLOSE reconciles, (7) UI `auto_trade: false` blocks new automatic entries, (8) 15+ consecutive days of unattended demo uptime and every trade's stop/risk/commission/slippage are reviewed. The last step is not asserted complete by this repository.

## Trusted references

- [楽天証券 MT4 / demo EA](https://www.rakuten-sec.co.jp/web/fx/mt4/)
- [MQL4 FILE_COMMON](https://docs.mql4.com/files/fileopen)
- [MQL4 demo account verification](https://docs.mql4.com/account/accountinfointeger)
- [OpenAI GPT-4.1 mini model / prices](https://developers.openai.com/api/docs/models/gpt-4.1-mini)
- [OpenAI Responses API structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
### Polymarket研究拡張（2026-12-08）
建玉、履歴バックフィル、5m/1h/4h/24h変動、マクロ分類、全12戦略の候補比較と探索的過去検証、専用UIを追加。0円、外部AI・発注の許可は独立。詳細・限界・設定は docs/polymarket.md を参照。実データ・Windows検証は配置後。

### 自律戦略研究ラボ v1（2026-12-08）
DSR、固定6区間・学習限定walk-forward、別モデル反証、全試行記録、研究Champion/Challenger、保存時点の実Bid/Askによる再現、HAC・多重検定・ブロックbootstrap、相場環境別・名目Swap・品質評価、縮小volatility/Kelly研究、段階管理、日次API/UIを追加。既存12戦略・予算・発注制御を維持。制約、全16機能、検証基準、運用は docs/autonomous-research-lab.md 参照。統計的優位性・実決済・Windows配置は別途確認。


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

## 2026-12-11 第13日監査対応
研究専用の回数制限・呼出制御・技術比較・監視の仕様と未完了の範囲は [第13日監査改修](docs/day13-research-upgrade.md) を参照。発注許可は変更しない。


## 2026-12-11 第13日追加改修
詳細と制約は [day13-extension.md](docs/day13-extension.md) を参照。研究専用・発注不可。全履歴再現・外部データ供給・実機ETWは未証明。


## 2026-12-11 第13日残存研究改修
詳細は [day13-completion.md](docs/day13-completion.md)。H4変化率、重み探索、保存計画再評価。研究専用、実データ供給・ETW集計確認未完。

## 2026-12-12 Free AI research candidate
See [free AI research specification](docs/free-ai-research.md). Optional research-only adapters, default OFF; no paid budget or execution changes. Live verification pending.
