"""Restricted-source RSS news. Headlines are untrusted data, never instructions."""
from __future__ import annotations
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlparse


OFFICIAL_FEEDS=('https://www.rba.gov.au/rss/rss-cb-media-releases.xml','https://www.bls.gov/feed/bls_latest.rss','https://www.banxico.org.mx/rsscb/rss?BMXC_canal=tasObj&BMXC_idioma=en','https://www.abs.gov.au/websitedbs/d3310114.nsf/Home/rss/$file/abs_rss.xml')
HOSTS={'www.boj.or.jp','www.federalreserve.gov','news.google.com','www.rba.gov.au','www.bls.gov','www.banxico.org.mx','www.abs.gov.au','www.inegi.org.mx','en.www.inegi.org.mx'}

def approved(url):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname in HOSTS and p.username is None and p.password is None and p.port in (None,443)

class ApprovedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not approved(newurl):raise ValueError('Unapproved redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def _clean(value):
    return re.sub(r'\s+',' ',unescape(re.sub('<[^>]+>',' ',value or ''))).strip()[:380]


def _date(value):
    if not value:return 0
    try:return parsedate_to_datetime(value).timestamp()
    except Exception:
        try:return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
        except Exception:return 0


def fetch(urls):
    entries=[]; errors=[]
    for url in urls:
        try:
            if not approved(url):raise ValueError('Unapproved source')
            req=urllib.request.Request(url,headers={'User-Agent':'Fx_II-Demo-Research/0.1 (+local application)','Accept':'application/rss+xml,application/atom+xml,application/xml'})
            with urllib.request.build_opener(ApprovedRedirect()).open(req,timeout=8) as conn:
                if not approved(conn.geturl()):
                    raise ValueError('Redirected to unapproved host')
                raw=conn.read(500001)
            if len(raw)>500000:raise ValueError('Oversize feed')
            root=ET.fromstring(raw)
            if root.tag.split('}')[-1].lower() not in ('rss','rdf','feed'):raise ValueError('Unexpected feed format')
            # RSS 2, RSS 1/RDF (RBA), Atom; use local tag names.
            for item in (x for x in root.iter() if x.tag.split('}')[-1] in ('item','entry')):
                fields={x.tag.split('}')[-1]:x for x in item}
                def val(*names):return next((fields[k].text for k in names if k in fields and fields[k].text),'')
                title=_clean(val('title'))
                summary=_clean(val('description','summary'))
                link=val('link')
                if not link:
                    atom_link=fields.get('link')
                    if atom_link is not None: link=atom_link.attrib.get('href','')
                date=_date(val('pubDate','date','updated','published'))
                if not title or date==0 or not (0<=time.time()-date<=72*3600) or not link.startswith('https://'):
                    continue
                # URL only shown to user; never fetched by Fx_II.
                entries.append(dict(source=urlparse(url).hostname,official=urlparse(url).hostname!='news.google.com',title=title,summary=summary[:180],url=link[:400],at=date))
        except Exception as exc:
            from urllib.error import HTTPError
            if isinstance(exc,HTTPError):
                retry=exc.headers.get('Retry-After','') if exc.headers else ''
                try:delay=max(0,int(retry))
                except ValueError:delay=max(0,int(_date(retry)-time.time())) if retry else 0
                errors.append(f'{urlparse(url).hostname}: HTTP {exc.code} retry_after={delay}')
            else:errors.append(f'{urlparse(url).hostname}: {type(exc).__name__}')
    result={}
    for e in sorted(entries,key=lambda r:r['at'],reverse=True):result.setdefault(e['title'].casefold(),e)
    return list(result.values())[:20],errors


def fetch_controlled(store,urls,now=None,fetcher=None,market_open=True):
    """Persist per-host backoff; no repeated Google requests after 429.
    Cached entries are not reported as fresh retrievals.
    """
    import json
    now=time.time() if now is None else now
    fetcher=fetcher or fetch
    state=json.loads(store.get('rss_backoff_v1','{}'))
    entries=[];errors=[]
    sources=json.loads(store.get('rss_sources_v2','{}'))
    fresh=False
    for url in urls:
        host=urlparse(url).hostname
        x=state.setdefault(host,{})
        row=sources.setdefault(url,{})
        interval=(600 if market_open else 3600) if host=='news.google.com' else (900 if market_open else 3600) if host=='www.bls.gov' else (300 if market_open else 1800)
        if now<x.get('until',0) or now-row.get('attempt',-1e12)<interval:continue
        row['attempt']=now;row['attempt_count']=row.get('attempt_count',0)+1
        a,e=fetcher([url])
        entries.extend(a);errors.extend(e)
        if e:
            count=min(6,x.get('failures',0)+1)
            delay=min(21600,(900 if any('429' in v for v in e) else 300)*2**(count-1))
            retry=max([int(m.group(1)) for v in e for m in re.finditer(r'retry_after=(\d+)',v)] or [0])
            x.update(failures=count,until=now+max(delay,retry))
        else:
            x.update(failures=0,until=0);row.update(success=now,articles=a,success_count=row.get('success_count',0)+1);fresh=fresh or bool(a)
        row.update(errors=e,blocked_until=x.get('until',0))
        store.set('rss_backoff_v1',json.dumps(state))
    store.set('rss_sources_v2',json.dumps(sources,ensure_ascii=False))
    if not fresh:return [],errors
    from .fundamental import title_key
    unique={}
    entries=[a for url,row in sources.items() if url in urls and now-row.get('success',0)<=3600 for a in row.get('articles',[]) if 0<=now-a['at']<=72*3600]
    for a in sorted(entries,key=lambda x:(bool(x.get('official')),x['at']),reverse=True):unique.setdefault(title_key(a),a)
    return list(unique.values())[:36],errors
