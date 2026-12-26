#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
python=/opt/homebrew/bin/python3
"$python" -B - <<'PY'
import os,plistlib,subprocess,pathlib
root=pathlib.Path.cwd()
label='uk.sclero37.daily'
domain='gui/'+str(os.getuid())
target=pathlib.Path.home()/'Library/LaunchAgents'/(label+'.plist')
disk=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',str(root.parent)]))
if not disk['MountPoint']==str(root.parent) or disk['VolumeUUID']!='BB7496BE-55C0-3071-B1C3-78852F93DE83': raise SystemExit('Wrong volume')
guard="""
import os,sys,subprocess,plistlib
volume='/Volumes/G-DRIVE SSD'
def stop(message,code):
    subprocess.run(['/usr/bin/logger','-t','sclero37',message])
    sys.exit(code)
try:
    disk=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',volume]))
    if disk.get('MountPoint')!=volume or disk.get('VolumeUUID')!='BB7496BE-55C0-3071-B1C3-78852F93DE83':
        stop('SCLERO37 skipped, wrong volume',75)
except Exception:
    stop('SCLERO37 skipped, SSD unavailable',75)
try:
    os.chdir(volume+'/SCLERO37-rebuild')
    os.umask(0o077)
    with open('logs/daily.log','a') as log:
        os.dup2(log.fileno(),1)
        os.dup2(log.fileno(),2)
    os.execv(sys.executable,[sys.executable,'-Bu','engine.py','daily','sclero'])
except PermissionError:
    stop('SCLERO37 needs removable volume permission',77)
except OSError:
    stop('SCLERO37 project unavailable',72)
"""
data=plistlib.dumps(dict(Label=label,ProgramArguments=['/opt/homebrew/bin/python3','-B','-c',guard],StartCalendarInterval=dict(Hour=9,Minute=15),ProcessType='Background'))
target.parent.mkdir(exist_ok=True)
if target.exists():
    if target.read_bytes()!=data: raise SystemExit('Different LaunchAgent exists')
else:
    with target.open('xb') as f: f.write(data)
subprocess.run(['plutil','-lint',target],check=True)
if subprocess.run(['launchctl','print',domain+'/'+label],capture_output=True).returncode:
    subprocess.run(['launchctl','bootstrap',domain,target],check=True)
PY
