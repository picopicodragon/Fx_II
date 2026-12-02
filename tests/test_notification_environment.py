from fxii.notification_environment import KEYS,GMAIL_KEYS,LINE_KEYS,PIN,load_user_notification_environment
import pytest

def values():
    return {k:'user-'+k for k in GMAIL_KEYS+LINE_KEYS} | {PIN:'U'+'a'*32}

def test_user_values_override_stale_process_and_no_mutation():
    user=values();old=user.copy()
    env={k:'stale' for k in KEYS}|{'OPENAI_API_KEY':'untouched'}
    out=load_user_notification_environment(user.get,env)
    assert out==dict(missing=[],pin_configured=True,pin_invalid=False)
    assert all(env[k]==user[k] for k in KEYS)
    assert user==old and env['OPENAI_API_KEY']=='untouched'

@pytest.mark.parametrize('key',GMAIL_KEYS+LINE_KEYS)
def test_missing_user_setting_never_uses_inherited(key):
    user=values();del user[key]
    env={k:'stale' for k in KEYS}
    out=load_user_notification_environment(user.get,env)
    assert out['missing']==[key] and key not in env
    assert ('GMAIL_ENABLED' if key in GMAIL_KEYS else 'LINE_ACCESS_TOKEN') not in env
    assert ('LINE_ACCESS_TOKEN' if key in GMAIL_KEYS else 'GMAIL_ENABLED') in env

def test_pin_missing_preflight_vs_runtime_and_bad_pin():
    user=values();del user[PIN];env={PIN:'U'+'b'*32}
    out=load_user_notification_environment(user.get,env,require_pin=False)
    assert not out['pin_configured'] and PIN not in env and 'LINE_ACCESS_TOKEN' in env
    load_user_notification_environment(user.get,env)
    assert 'LINE_ACCESS_TOKEN' not in env
    user[PIN]='invalid'
    out=load_user_notification_environment(user.get,env,require_pin=False)
    assert out['pin_invalid'] and 'LINE_ACCESS_TOKEN' not in env

def test_registry_access_error_disables_channels():
    def denied(key):raise PermissionError('secret must not leak')
    env={k:'stale' for k in KEYS}
    out=load_user_notification_environment(denied,env)
    assert out['missing']==list(GMAIL_KEYS+LINE_KEYS) and not env
