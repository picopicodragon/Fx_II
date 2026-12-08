"""Console-free wrapper retaining bounded collector logs."""
import contextlib
from pathlib import Path
from .config import home
from .participation_collect import main
if __name__=='__main__':
    root=home();root.mkdir(parents=True,exist_ok=True)
    path=root/'participation.log'
    if path.exists() and path.stat().st_size>500000:
        path.replace(root/'participation.log.old')
    with path.open('a',encoding='utf-8') as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        raise SystemExit(main())
