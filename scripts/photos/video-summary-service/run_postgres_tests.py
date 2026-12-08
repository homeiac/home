#!/usr/bin/env python3
"""Run service regressions with an isolated PostgreSQL fixture, then remove it."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main() -> None:
    binary=Path(os.environ['POSTGRES_BIN']) if os.environ.get('POSTGRES_BIN') else Path(
        subprocess.check_output(['pg_config','--bindir'],text=True).strip())
    with tempfile.TemporaryDirectory(prefix='photo-query-pg-',dir='/private/tmp' if sys.platform=='darwin' else '/tmp') as directory:
        root=Path(directory)
        subprocess.run([str(binary/'initdb'),'-D',str(root/'data'),'-A','trust','--no-locale'],check=True,stdout=subprocess.DEVNULL)
        control=[str(binary/'pg_ctl'),'-D',str(root/'data')]
        subprocess.run(control+['-l',str(root/'log'),'-o',f"-k {root} -c listen_addresses=''",'-w','start'],check=True,stdout=subprocess.DEVNULL)
        try:
            env={**os.environ,'PHOTO_ACTION_TEST_DSN':f'host={root} dbname=postgres'}
            result=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v',*sys.argv[1:]],env=env)
        finally:
            subprocess.run(control+['-m','fast','-w','stop'],check=True,stdout=subprocess.DEVNULL)
        raise SystemExit(result.returncode)


if __name__=='__main__':
    main()
