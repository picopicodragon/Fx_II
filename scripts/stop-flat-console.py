"""Request the existing Fx_II console's normal Ctrl+C shutdown after flat preflight."""
import ctypes
import os
import sys
from pathlib import Path
import psutil

root = Path(sys.argv[2]).resolve()
target = psutil.Process(int(sys.argv[1]))
args = target.cmdline()[1:]
if args not in (['-m','fxii','start'], ['-m','fxii']) or Path(target.cwd()).resolve() != root:
    sys.exit('Listener is not the expected Fx_II process')
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
members = (ctypes.c_ulong * 64)()
if target.pid in members[:kernel.GetConsoleProcessList(members, len(members))]:
    sys.exit('Run deployment in a separate PowerShell window')
parents = {p.pid for p in target.parents()}
kernel.FreeConsole()
if not kernel.AttachConsole(target.pid):
    sys.exit('Cannot attach to the verified Fx_II console')
try:
    count = kernel.GetConsoleProcessList(members, len(members))
    if not 0 < count <= len(members) or set(members[:count]) - parents - {target.pid, os.getpid()}:
        sys.exit('Other processes share the Fx_II console')
    if not kernel.SetConsoleCtrlHandler(None, True) or not kernel.GenerateConsoleCtrlEvent(0, 0):
        sys.exit('Graceful console shutdown request failed')
finally:
    kernel.FreeConsole()
