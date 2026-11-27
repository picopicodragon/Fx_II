from datetime import datetime
from zoneinfo import ZoneInfo
from fxii.market import session,reason
from fxii.news import approved
def t(s):return datetime.fromisoformat(s).replace(tzinfo=ZoneInfo('Asia/Tokyo')).timestamp()
def test_rakuten_session():
    assert session(t('2026-11-28T06:30'))=='closing'
    assert session(t('2026-11-28T06:55'))=='weekend'
    assert session(t('2026-11-30T06:45'))=='preopen'
    assert session(t('2026-11-30T07:00'))=='reopen'
    assert session(t('2026-11-27T07:00'))=='maintenance'
    assert session(t('2026-07-10T06:00'))=='maintenance'
def test_closed_news_plan():
    now=t('2026-11-29T12:00')
    assert reason({},now,'weekend')=='closed_periodic'
    assert reason({'last_attempt':now-1800},now,'weekend') is None
def test_source_allowlist():
    assert approved('https://www.rba.gov.au/rss/rss-cb-media-releases.xml')
    assert not approved('https://www.rba.gov.au.evil.example/rss')
    assert not approved('https://user@www.rba.gov.au/rss')
