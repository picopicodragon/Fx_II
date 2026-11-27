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
            req=urllib.request.Request(url,headers={'User-Agent':'Fx_II-Demo-Research/0.1 (+local application)','Accept':'application/rss+xml,application/atom+xml,application/xml'})
            with urllib.request.urlopen(req,timeout=8) as conn:
                if urlparse(conn.geturl()).hostname not in ('www.boj.or.jp','www.federalreserve.gov','news.google.com'):
                    raise ValueError('Redirected to unapproved host')
                raw=conn.read(500001)
            if len(raw)>500000:raise ValueError('Oversize feed')
            root=ET.fromstring(raw)
            namespace={'a':'http://www.w3.org/2005/Atom'}
            for item in list(root.findall('.//item')) + list(root.findall('.//a:entry',namespace)):
                title=_clean(item.findtext('title') or item.findtext('a:title',namespaces=namespace))
                summary=_clean(item.findtext('description') or item.findtext('a:summary',namespaces=namespace))
                link=item.findtext('link') or ''
                if not link:
                    atom_link=item.find('a:link',namespace)
                    if atom_link is not None: link=atom_link.attrib.get('href','')
                date=_date(item.findtext('pubDate') or item.findtext('a:updated',namespaces=namespace) or item.findtext('a:published',namespaces=namespace))
                if not title or date==0 or not (0<=time.time()-date<=72*3600) or not link.startswith('https://'):
                    continue
                # URL only shown to user; never fetched by Fx_II.
                entries.append(dict(source=urlparse(url).hostname,title=title,summary=summary[:180],url=link[:400],at=date))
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


def fetch_controlled(store,urls,now=None,fetcher=None):
    """Persist per-host backoff; no repeated Google requests after 429.
    Cached entries are not reported as fresh retrievals.
    """
    import json
    now=time.time() if now is None else now
    fetcher=fetcher or fetch
    state=json.loads(store.get('rss_backoff_v1','{}'))
    entries=[];errors=[]
    for url in urls:
        host=urlparse(url).hostname
        x=state.setdefault(host,{})
        if now<x.get('until',0):continue
        a,e=fetcher([url])
        entries.extend(a);errors.extend(e)
        if e:
            count=min(6,x.get('failures',0)+1)
            delay=min(21600,(900 if any('429' in v for v in e) else 300)*2**(count-1))
            retry=max([int(m.group(1)) for v in e for m in re.finditer(r'retry_after=(\d+)',v)] or [0])
            x.update(failures=count,until=now+max(delay,retry))
        else:x.update(failures=0,until=0)
        store.set('rss_backoff_v1',json.dumps(state))
    unique={}
    for a in sorted(entries,key=lambda x:x['at'],reverse=True):unique.setdefault(a['title'].casefold(),a)
    return list(unique.values())[:36],errors
