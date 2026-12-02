"""Windows user-scope notification settings; no secret storage or logging.

Load only at actual CLI startup or explicitly requested local preflight.
Never read the registry on module import, in worker ticks or offline tests.
"""
import os
import re

GMAIL_KEYS=('GMAIL_APP_PASSWORD','GMAIL_ENABLED','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','GMAIL_TO','GMAIL_USER')
LINE_KEYS=('LINE_ACCESS_TOKEN','LINE_URL','LINE_USER_ID')
PIN='FXII_LINE_EXPECTED_BOT_ID'
KEYS=GMAIL_KEYS+LINE_KEYS+(PIN,)

def read_user_setting(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment',0,winreg.KEY_QUERY_VALUE) as key:
            value,kind=winreg.QueryValueEx(key,name)
        # Treat credentials as literal strings; never interpolate an inherited environment.
        return value if kind in (winreg.REG_SZ,winreg.REG_EXPAND_SZ) and isinstance(value,str) else None
    except FileNotFoundError:
        return None

def load_user_notification_environment(reader=None, environ=None, *, require_pin=True):
    """Replace inherited notification values with HKCU values only.

    Missing/invalid values clear inherited copies. A registry access failure
    disables the affected channel, without disclosing values or exceptions.
    """
    if reader is None:reader=read_user_setting
    if environ is None:environ=os.environ
    found={};missing=[]
    for name in KEYS:
        try:value=reader(name)
        except OSError:value=None
        if isinstance(value,str) and value.strip() and '\x00' not in value:
            found[name]=value
        elif name!=PIN:missing.append(name)
    for name in KEYS:
        if name in found:environ[name]=found[name]
        else:environ.pop(name,None)
    invalid_pin=PIN in found and not re.fullmatch(r'U[0-9a-fA-F]{32}',found[PIN].strip())
    if any(name in missing for name in GMAIL_KEYS):environ.pop('GMAIL_ENABLED',None)
    if any(name in missing for name in LINE_KEYS) or invalid_pin or (require_pin and PIN not in found):
        environ.pop('LINE_ACCESS_TOKEN',None)
    return dict(missing=missing,pin_configured=PIN in found and not invalid_pin,
                pin_invalid=invalid_pin)
