from pathlib import Path
folder=Path(__file__).parent
files=Path('/tmp/files.nsh').read_text().splitlines()
(folder/'probe-list.nsh').write_text('\n'.join('!insertmacro Probe '+line[7:] for line in files if line.startswith('Delete '))+'\n')
