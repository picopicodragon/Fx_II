"""Windows-local settings. No account credentials or API keys are persisted here."""
from __future__ import annotations
import json
import os
import secrets
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, model_validator

REPO_NAME = "Fx_II"


def home() -> Path:
    return Path(os.environ.get("FXII_HOME") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / REPO_NAME)


def shared() -> Path:
    return Path(os.environ.get("FXII_BRIDGE_DIR") or Path(os.environ.get("APPDATA", Path.home())) / "MetaQuotes" / "Terminal" / "Common" / "Files" / REPO_NAME)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str = "USDJPY"
    demo_only: bool = True
    auto_trade: bool = True
    monthly_api_budget_jpy: int = Field(default=3000, ge=100, le=100000)
    ai_quality_review_enabled: bool = False
    ai_quality_review_model: str = 'gpt-5.4-mini'
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=5.0)
    max_risk_per_trade_pct: float = Field(default=5.0, gt=0, le=5.0)
    daily_loss_limit_pct: float = Field(default=3.0, gt=0, le=5.0)
    max_drawdown_pct: float = Field(default=8.0, gt=0, le=30.0)
    max_spread_pips: float = Field(default=2.5, gt=0, le=10)
    min_confidence: float = Field(default=0.72, ge=0.5, le=0.95)
    stop_atr_multiplier: float = Field(default=1.8, ge=1.0, le=5.0)
    take_atr_multiplier: float = Field(default=2.7, ge=1.0, le=8.0)
    min_reward_risk: float = Field(default=1.3, ge=1.0, le=4.0)
    max_open_positions: int = Field(default=1, ge=1, le=1)
    min_minutes_between_trades: int = Field(default=180, ge=30, le=1440)
    technical_times_jst: list[str] = Field(default_factory=lambda: ["01:10", "07:10", "13:10", "19:10"])
    fundamental_times_jst: list[str] = Field(default_factory=lambda: ["08:30"])
    monitor_seconds: int = Field(default=5, ge=5, le=300)
    ai_cooldown_minutes: int = Field(default=15, ge=5, le=1440)
    event_batch_seconds: int = Field(default=30, ge=5, le=300)
    auto_manage_positions: bool = False
    trailing_atr: float = Field(default=2.0, ge=1, le=5)
    rapid_move_pct: float = Field(default=0.15, gt=0, le=2)
    swing_days: int = Field(default=7, ge=1, le=30)
    virtual_capital_jpy: int = Field(default=150000,ge=10000,le=100000000)
    portfolio_leverage_cap: float = Field(default=5,gt=0,le=5)
    infrastructure_monthly_jpy: int = Field(default=0,ge=0,le=1000000)
    # Approved price list is deliberately fixed. Unrecognized model costs are prohibited.
    model: str = "gpt-4.1-mini"
    api_price_input_usd_per_m: float = 0.40
    api_price_output_usd_per_m: float = 1.60
    fx_conversion_floor_usd_jpy: float = Field(default=180.0, ge=100, le=500)
    api_cost_safety_factor: float = Field(default=1.5, ge=1.0, le=4.0)
    api_request_reservation_jpy: float = Field(default=15.0, ge=1, le=100)
    max_input_chars: int = Field(default=12500, ge=3000, le=20000)
    rss_urls: list[str] = Field(default_factory=lambda: [
        "https://www.federalreserve.gov/feeds/press_monetary.xml",
        "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "https://news.google.com/rss/search?q=USDJPY%20OR%20%22Japanese%20yen%22&hl=en-US&gl=US&ceid=US%3Aen",
    ])

    @model_validator(mode="after")
    def safe(self):
        if self.symbol != "USDJPY" or not self.demo_only or self.model != "gpt-4.1-mini":
            raise ValueError("This version is demo-only, USDJPY-only, gpt-4.1-mini-only")
        if (self.api_price_input_usd_per_m, self.api_price_output_usd_per_m) != (0.40, 1.60):
            raise ValueError("The approved model price must not be changed without a code review")
        if self.ai_quality_review_model not in ('gpt-5.4-mini','gpt-6-luna'):raise ValueError('Unapproved review model')
        if self.risk_per_trade_pct > self.max_risk_per_trade_pct:
            raise ValueError("risk exceeds the max risk cap")
        for seq, expected in ((self.technical_times_jst, 4), (self.fundamental_times_jst, 1)):
            if len(seq) != expected or len(set(seq)) != expected:
                raise ValueError("Expected four technical and one fundamental slots")
            for x in seq:
                if len(x) != 5 or x[2] != ':' or not x[:2].isdigit() or not x[3:].isdigit() or int(x[:2]) > 23 or int(x[3:]) > 59:
                    raise ValueError("Invalid HH:MM schedule")
        if not all(url.startswith('https://') and any(url.startswith(p) for p in (
            'https://www.federalreserve.gov/', 'https://www.boj.or.jp/', 'https://news.google.com/', 'https://www.rba.gov.au/', 'https://www.bls.gov/', 'https://www.banxico.org.mx/', 'https://www.abs.gov.au/', 'https://www.inegi.org.mx/', 'https://en.www.inegi.org.mx/')) for url in self.rss_urls):
            raise ValueError("RSS feeds must use the approved HTTPS hosts")
        return self


def load_settings() -> Settings:
    p = home() / "config.json"
    if not p.exists():
        return Settings()
    return Settings.model_validate(json.loads(p.read_text(encoding="utf-8")))


def save_settings(settings: Settings) -> None:
    d = home(); d.mkdir(parents=True, exist_ok=True)
    p = d / "config.json"; temp = p.with_suffix('.tmp')
    temp.write_text(settings.model_dump_json(indent=2), encoding='utf-8')
    temp.replace(p)


def bootstrap() -> None:
    d = home(); b = shared(); d.mkdir(parents=True, exist_ok=True); b.mkdir(parents=True, exist_ok=True)
    if not (d / 'config.json').exists():
        save_settings(Settings())
    for name, length, path in [('token.txt', 64, b), ('ui_token.txt', 64, d)]:
        p = path / name
        if not p.exists():
            with p.open('x', encoding='ascii') as f:
                f.write(secrets.token_hex(length // 2))
    # Token files live in the user's profile, not the repository.
