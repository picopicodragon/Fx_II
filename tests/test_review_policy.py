from fxii.fundamental import review_reasons,MAX_AGE
import pytest

NOW=100000
BASE=dict(signal='HOLD',confidence=.7,risk_flags=['Inflation'],at=NOW-100)
@pytest.mark.parametrize('patch,reason,pending,expected',[
 ({},'periodic',[],[]),
 ({'signal':'BUY'},'periodic',[],['DIRECTION']),
 ({'confidence':.8},'periodic',[],['CONFIDENCE']),
 ({'confidence':.79},'periodic',[],[]),
 ({'risk_flags':[' inflation ']},'periodic',[],[]),
 ({'risk_flags':['intervention']},'periodic',[],['RISK_FLAGS']),
 ({},'event',[],['IMPORTANT_NEWS']),
 ({},'periodic',[{}],['IMPORTANT_NEWS']),
])
def test_review_rules(patch,reason,pending,expected):
    assert review_reasons(BASE,dict(BASE,**patch),reason,pending,NOW)==expected

def test_first_and_stale():
    assert review_reasons(None,BASE,'periodic',[],NOW)==['FIRST_OR_STALE']
    assert review_reasons(dict(BASE,at=NOW-MAX_AGE-1),BASE,'periodic',[],NOW)==['FIRST_OR_STALE']
