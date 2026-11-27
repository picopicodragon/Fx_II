"""Conservative keyword relevance. Shared macro news is not exclusive."""
import re
def currencies(article):
    host=article.get('source','');title=article.get('title','')
    if host in ('www.boj.or.jp','www.federalreserve.gov','www.bls.gov'):return ['USD','JPY','MXN','AUD']
    if host in ('www.banxico.org.mx','www.inegi.org.mx','en.www.inegi.org.mx'):return ['MXN']
    if host in ('www.rba.gov.au','www.abs.gov.au'):return ['AUD']
    result=[]
    for cur,pattern in [('USD',r'\b(?:usd|fed|fomc|us dollar|u\.s\.|united states|payrolls)\b|米国|米ドル'),('JPY',r'\b(?:jpy|yen|boj|japan)\b|日銀|日本|円'),('MXN',r'\b(?:mxn|mexico|mexican|banxico|peso)\b|メキシコ|ペソ'),('AUD',r'\b(?:aud|australia|australian|rba|china|chinese)\b|豪州|豪ドル|中国')]:
        if re.search(pattern,title,re.I):result.append(cur)
    return result

def relevant(article,symbol):
    c=currencies(article)
    return bool(set(c)&{symbol[:3],symbol[3:]}) or 'USD' in c
