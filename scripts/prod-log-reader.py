#!/usr/bin/python3 -I
"""Root-owned SSH forced command: bounded reads of Salesboost logs only."""
import os
import re
import shlex
import shutil
import subprocess
import sys

CONTAINERS={'pipecat':'salesboost-pipecat-1','app':'salesboost-app-1'}
UUID=re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
PATH='/usr/local/bin:/usr/bin:/bin'
READER=r'''
import gzip, os, re, stat, sys
from pathlib import Path
identifier=sys.argv[1]
if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',identifier):
    raise SystemExit(2)
root=Path(os.environ.get('PIPECAT_LOG_DIR','/data/logs'))
try:
    descriptor=os.open(root/(identifier+'.jsonl'),os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(descriptor,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>64*1024*1024:
            print('Log is not a regular file or exceeds 64 MiB',file=sys.stderr)
            raise SystemExit(2)
        data=stream.read(info.st_size)
except FileNotFoundError:
    print('No Pipecat log for this UUID',file=sys.stderr)
    raise SystemExit(4)
sys.stdout.buffer.write(gzip.compress(data,mtime=0))
'''


def command_args(original):
    parts=shlex.split(original)
    if len(parts)==2 and parts[0]=='pipecat-log' and UUID.fullmatch(parts[1]):
        return ['exec','-i',CONTAINERS['pipecat'],'python','-I','-c',READER,parts[1]]
    if len(parts)==1 and parts[0]=='health':
        return ['inspect','--format','{{.State.Status}}{{if .State.Health}} {{.State.Health.Status}}{{end}}',CONTAINERS['pipecat']]
    if (len(parts)==3 and parts[0]=='logs-tail' and parts[1] in CONTAINERS
            and re.fullmatch(r'[1-9][0-9]{0,2}',parts[2]) and int(parts[2])<=500):
        return ['logs','--tail',parts[2],CONTAINERS[parts[1]]]
    raise ValueError('Allowed: health | pipecat-log <UUID> | logs-tail <app|pipecat> <1..500>')


def main():
    try:
        args=command_args(os.environ.get('SSH_ORIGINAL_COMMAND',''))
    except ValueError as exc:
        print(str(exc),file=sys.stderr);return 2
    docker=shutil.which('docker',path=PATH)
    if not docker:
        print('Docker is unavailable',file=sys.stderr);return 1
    try:
        return subprocess.run([docker,'--host','unix:///var/run/docker.sock',*args],
            stdin=subprocess.DEVNULL,env={'PATH':PATH,'HOME':'/root'},timeout=30,check=False).returncode
    except subprocess.TimeoutExpired:
        print('Log read timed out',file=sys.stderr);return 124


if __name__=='__main__':raise SystemExit(main())
