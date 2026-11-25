from fastapi.testclient import TestClient


def test_local_dashboard_guard_and_settings(system):
    from fxii import webapp
    webapp.engine.store=system[0]
    webapp.engine.bridge=system[1]
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    with client:
        page=client.get('/')
        assert page.status_code==200 and 'Fx_II' in page.text
        assert client.get('/api/status').status_code==401
        token=client.get('/api/bootstrap').json()['token']
        headers={'X-FXII-Token':token}
        j=client.get('/api/status',headers=headers).json()
        assert j['mt4']['demo']==1 and j['settings']['symbol']=='USDJPY'
        assert client.post('/api/settings',headers=headers,json={'demo_only':False}).status_code==422
        assert client.post('/api/settings',headers=headers,json={'auto_trade':False}).status_code==200
        assert client.post('/api/manual',headers=headers,json={'kind':'BUY','confirmation':'BUY'}).status_code==200
        assert client.post('/api/manual',headers=headers,json={'kind':'SELL','confirmation':'SELL'}).status_code==409
        assert client.get('/api/bootstrap',headers={'Origin':'https://attacker.com'}).status_code==403
        assert client.get('/api/bootstrap',headers={'Host':'evil.com'}).status_code==403
