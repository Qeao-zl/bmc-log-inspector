"""Build a portable Windows release with config, docs and runtime licenses."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import zipfile
import tempfile
import json
import os
import re


def main():
    root = Path(__file__).resolve().parent
    version = re.search(r"^VERSION = '([^']+)'", (root / 'core.py').read_text(encoding='utf8'), re.M)[1]
    sources = ('app.py', 'core.py', 'lcoc.py', 'hdm.py', 'view.py', 'inventory_view.py', 'smoke_ui.py', 'alarm_rules.json')
    hashes = lambda: {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in sources}
    before = hashes()
    with tempfile.TemporaryDirectory(prefix='inspector-build-') as work:
        # New analysis and Python bytecode directories on every build. Never share in-progress caches.
        env = {**os.environ, 'PYTHONPYCACHEPREFIX': str(Path(work) / 'pycache')}
        subprocess.run([sys.executable, '-m', 'unittest', '-v'], cwd=root, env=env, check=True)
        subprocess.run([sys.executable, 'smoke_ui.py'], cwd=root, env=env, check=True)
        from PyInstaller.utils.win32.versioninfo import VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
        numbers=tuple(int(n) for n in version.split('.'))+(0,)
        metadata=VSVersionInfo(ffi=FixedFileInfo(filevers=numbers,prodvers=numbers,OS=0x40004,fileType=1),kids=[
            StringFileInfo([StringTable('040904B0',[StringStruct(k,v) for k,v in {
                'ProductName':'bmc-log-inspector','FileDescription':'Server Log Inspector',
                'FileVersion':version,'ProductVersion':version,'OriginalFilename':'ServerLogInspector.exe'
            }.items()])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])
        version_file=Path(work)/'version.txt';version_file.write_text(str(metadata),encoding='utf8')
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
                        '--windowed', '--name', 'ServerLogInspector', '--workpath', str(Path(work) / 'analysis'),
                        '--specpath', work, '--version-file', str(version_file), str(root / 'app.py')], cwd=root, env=env, check=True)
    if hashes() != before:
        raise RuntimeError('Source changed during build; discard output and rebuild')
    package = root / 'dist' / 'ServerLogInspector'
    for name in ('alarm_rules.json', 'README.md', 'README.txt', 'LICENSE'):
        shutil.copyfile(root / name, package / name)
    licenses = package / 'licenses'
    licenses.mkdir(exist_ok=True)
    from importlib.metadata import distributions
    for dist in distributions():
        if dist.metadata.get('Name','').lower() not in {'py7zr','texttable','pycryptodomex','brotli','backports.zstd','pyppmd','pybcj','multivolumefile','inflate64','psutil'}:continue
        for entry in dist.files or []:
            if any(word in entry.name.lower() for word in ('license','copying','notice')) and '.dist-info' in str(entry):
                source=dist.locate_file(entry)
                if source.is_file():shutil.copyfile(source,licenses/(dist.metadata['Name']+'-'+entry.name))
    runtime = Path(sys.base_prefix)
    for source, name in [(runtime / 'LICENSE.txt', 'Python-LICENSE.txt'),
                         (runtime / 'tcl/tcl8.6/license.terms', 'Tcl-license.terms'),
                         (runtime / 'tcl/tk8.6/license.terms', 'Tk-license.terms')]:
        if source.exists():
            shutil.copyfile(source, licenses / name)
    (package / 'BUILD_INFO.json').write_text(json.dumps({'version': version, 'source_sha256': before}, indent=2), encoding='utf8')
    archive = root / 'dist' / f'ServerLogInspector_v{version}_portable.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(package.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(package.parent))
    # Verify the EXE from the final ZIP, not only the source UI or --scan code path.
    with tempfile.TemporaryDirectory(prefix='inspector-release-test-') as work:
        with zipfile.ZipFile(archive) as z:
            z.extractall(work)
        report = Path(work) / 'ui-result.json'
        executable = Path(work) / 'ServerLogInspector' / 'ServerLogInspector.exe'
        subprocess.run([str(executable), '--self-test-ui', str(report)], cwd=work, check=True, timeout=90)
        result = json.loads(report.read_text(encoding='utf8'))
        if result != {'version': version, 'gui': 'passed', 'selection': 'passed', 'layout': 'passed', 'alerts': 'passed'}:
            raise RuntimeError('Packaged UI validation failed: '+str(result))
        (root / 'dist' / f'ui-smoke-{version}.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (root / 'dist' / 'SHA256SUMS.txt').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    print(archive)


if __name__ == '__main__':
    main()

