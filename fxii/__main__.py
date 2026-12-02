from __future__ import annotations
import os
import sys
import webbrowser
from .config import bootstrap, home


def main():
    command=sys.argv[1] if len(sys.argv)>1 else 'start'
    if command not in ('start','bootstrap'):
        print('Usage: python -m fxii [bootstrap|start]');sys.exit(2)
    if os.name!='nt' and os.environ.get('FXII_ALLOW_NONWINDOWS_TEST')!='1':
        print('Fx_II runtime is Windows 11 only. Tests can run on other OS.');sys.exit(2)
    if os.name=='nt' and sys.getwindowsversion().build < 22000:
        print('Fx_II requires Windows 11 (build 22000 or newer).');sys.exit(2)
    bootstrap()
    if command=='bootstrap':
        print('Configuration, runtime directory and local bridge token created.');return
    # Enforce single-instance service to prevent duplicate schedulers/order writers.
    if os.name=='nt':
        import msvcrt
        lock_file=(home()/'process.lock').open('a+b')
        lock_file.seek(0)
        if lock_file.tell()==0 and lock_file.read(1)==b'':
            lock_file.write(b'X');lock_file.flush()
        lock_file.seek(0)
        try:msvcrt.locking(lock_file.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            print('Fx_II is already running. Only one instance is allowed.');sys.exit(3)
    if os.name=='nt':
        from .notification_environment import load_user_notification_environment
        notice=load_user_notification_environment()
        if notice['missing']:print('Notification user settings missing: '+', '.join(notice['missing']))
        if not notice['pin_configured']:print('LINE sender not pinned; LINE sends disabled until verified locally.')
    import uvicorn
    print('Fx_II: open http://127.0.0.1:8765/  (demo accounts only)')
    from .webapp import app
    class LocalServer(uvicorn.Server):
        def handle_exit(self,sig,frame):
            app.state.stopping=True
            super().handle_exit(sig,frame)
    server=LocalServer(uvicorn.Config(app,host='127.0.0.1',port=8765,workers=1,reload=False,access_log=False,timeout_graceful_shutdown=45))
    try:server.run()
    except KeyboardInterrupt:pass

if __name__=='__main__':main()
