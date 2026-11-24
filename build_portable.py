"""Build a portable Windows release with config, docs and runtime licenses."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import zipfile
from core import VERSION


def main():
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, '-m', 'unittest', '-v'], cwd=root, check=True)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
                    '--windowed', '--name', 'ServerLogInspector', 'app.py'], cwd=root, check=True)
    package = root / 'dist' / 'ServerLogInspector'
    for name in ('alarm_rules.json', 'README.md', 'LICENSE'):
        shutil.copyfile(root / name, package / name)
    licenses = package / 'licenses'
    licenses.mkdir(exist_ok=True)
    runtime = Path(sys.base_prefix)
    for source, name in [(runtime / 'LICENSE.txt', 'Python-LICENSE.txt'),
                         (runtime / 'tcl/tcl8.6/license.terms', 'Tcl-license.terms'),
                         (runtime / 'tcl/tk8.6/license.terms', 'Tk-license.terms')]:
        if source.exists():
            shutil.copyfile(source, licenses / name)
    archive = root / 'dist' / f'ServerLogInspector_v{VERSION}_portable.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(package.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(package.parent))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (root / 'dist' / 'SHA256SUMS.txt').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    print(archive)


if __name__ == '__main__':
    main()
