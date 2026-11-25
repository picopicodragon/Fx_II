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
            errors.append(f'{urlparse(url).hostname}: {type(exc).__name__}: {exc}')
    result={}
    for e in sorted(entries,key=lambda r:r['at'],reverse=True):result.setdefault(e['title'].casefold(),e)
    return list(result.values())[:20],errors
