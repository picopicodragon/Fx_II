from __future__ import annotations
import os
import sys
import webbrowser
from .config import bootstrap


def main():
    command=sys.argv[1] if len(sys.argv)>1 else 'start'
    if command not in ('start','bootstrap'):
        print('Usage: python -m fxii [bootstrap|start]');sys.exit(2)
    if os.name!='nt' and os.environ.get('FXII_ALLOW_NONWINDOWS_TEST')!='1':
        print('Fx_II runtime is Windows 11 only. Tests can run on other OS.');sys.exit(2)
    bootstrap()
    if command=='bootstrap':
        print('Configuration, runtime directory and local bridge token created.');return
    import uvicorn
    print('Fx_II: open http://127.0.0.1:8765/  (demo accounts only)')
    uvicorn.run('fxii.webapp:app',host='127.0.0.1',port=8765,workers=1,reload=False,access_log=False)

if __name__=='__main__':main()
