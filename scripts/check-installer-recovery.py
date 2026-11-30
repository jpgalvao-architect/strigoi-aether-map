# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the production transaction helper with isolated Windows fault fixtures."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zipfile


DLL = '_internal/PySide6/Qt6OpenGL.dll'
EXE = 'StrigoiAetherMap.exe'


def fixture(root, name, contents):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    return path


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def bundle(path, entries, *, corrupt_last=False):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        manifest = ''
        for index, (name, data) in enumerate(entries.items()):
            manifest += f'{hashlib.sha256(data).hexdigest()}\t{name}\n'
            if corrupt_last and index == len(entries) - 1:
                data = b'unexpected-file-content'
            archive.writestr(name, data)
        archive.writestr('azphelumbra-payload.sha256', manifest)
    return path


def run_suite(helper, root):
    target = root / 'existing install'
    log = root / 'installer.log'
    uninstaller = fixture(root, 'uninstall-fixture.exe', b'test uninstaller')
    previous = {EXE: b'beta.19 launcher', DLL: b'beta.19 Qt OpenGL', 'README.md': b'beta.19 readme'}
    payload = {EXE: b'beta.20 launcher', 'README.md': b'beta.20 readme', DLL: b'beta.20 Qt OpenGL'}
    for path, data in previous.items():
        fixture(target, path, data)
    for path in ('preferences.json', 'installation.json', 'siege-command.json',
                 'live-sync-connection.json', '_internal/unknown.txt'):
        fixture(target, path, ('user-owned ' + path).encode())
    original = snapshot(target)
    good = bundle(root / 'valid.zip', payload)
    transaction = target.with_name(target.name + '.azphelumbra-update')

    def run(archive, expected, diagnostic, *, destination=target):
        log.write_text('', encoding='utf-8')
        result = subprocess.run(
            [str(helper), 'install', str(destination), str(archive), str(uninstaller), str(log)],
            capture_output=True, timeout=60,
        )
        detail = log.read_text(encoding='utf-8')
        assert result.returncode == expected and diagnostic in detail, (result, detail)
        print(detail, end='')

    compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    program = fixture(root, 'Running.cs', b'''
using System.IO;
using System.Threading;
class Running {
    static void Main(string[] args) {
        for (int i = 0; i < 600 && !File.Exists(args[0]); i++) Thread.Sleep(50);
    }
}
''')
    running_exe = root / EXE
    subprocess.run([str(compiler), '/nologo', '/platform:x64', f'/out:{running_exe}', str(program)], check=True)
    signal = root / 'close-fixture'
    process = subprocess.Popen([str(running_exe), str(signal)])
    try:
        run(good, 10, f'{EXE} (PID {process.pid})')
        assert snapshot(target) == original and not transaction.exists()
    finally:
        signal.touch()
        process.wait(timeout=35)

    corrupt = bundle(root / 'corrupt.zip', payload, corrupt_last=True)
    run(corrupt, 11, 'SHA-256 mismatch')
    assert DLL.replace('/', '\\') in log.read_text(encoding='utf-8')
    assert snapshot(target) == original and not transaction.exists()

    denied = target / DLL
    denied.chmod(0o444)
    try:
        run(good, 12, 'Win32=5')
    finally:
        denied.chmod(0o666)
    assert snapshot(target) == original and not transaction.exists()

    # FileShare.Read leaves the file readable for the comparison but denies write/delete.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.CreateFileW(str(denied), 0x80000000, 1, None, 3, 0x80, None)
    assert handle != ctypes.c_void_p(-1).value, ctypes.get_last_error()
    try:
        run(good, 12, 'Win32=32')
        assert not transaction.exists()
    finally:
        kernel.CloseHandle(handle)
    assert snapshot(target) == original

    # The destination conflicts only when promoting a new file, after moving the old launcher.
    fixture(target, 'zzz-conflict', b'user-owned file occupies the directory name')
    promotion_failure = bundle(root / 'promotion-failure.zip', {
        **payload, 'zz-new-file.dll': b'new', 'zzz-conflict/plugin.dll': b'dll',
    })
    before_rollback = snapshot(target)
    run(promotion_failure, 12, 'rollback complete')
    assert snapshot(target) == before_rollback and not transaction.exists()

    # A prior run was interrupted after backing up the launcher. Recovery precedes extraction.
    fixture(transaction, 'owner', b'Azphelumbra installer transaction 1')
    fixture(transaction, 'pending', b'1\tStrigoiAetherMap.exe\n')
    fixture(transaction, 'stage/' + EXE, payload[EXE])
    (transaction / 'backup').mkdir()
    (target / EXE).rename(transaction / 'backup' / EXE)
    run(corrupt, 11, 'rollback complete')
    assert snapshot(target) == before_rollback and not transaction.exists()

    # A managed installation can retry after all faults are gone.
    run(good, 0, 'committed: 5 verified files')
    for path in payload:
        assert (target / path).read_bytes() == payload[path]
    for path in before_rollback.keys() - payload.keys():
        assert snapshot(target)[path] == before_rollback[path]
    assert not transaction.exists()

    clean = root / ('custom path ' + 'x' * 60) / ('long folder ' + 'y' * 50) / 'clean install'
    extended = Path('\\\\?\\' + str(clean))
    try:
        run(good, 0, 'committed: 5 verified files', destination=clean)
        assert (extended / DLL).read_bytes() == payload[DLL]
    finally:
        if extended.parent.parent.exists():
            shutil.rmtree(extended.parent.parent)
    print('PASS: clean install, upgrade, running process, sharing violation, access denied, corrupt content, rollback and retry')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--helper', required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='azp-installer-') as temporary:
        run_suite(args.helper.resolve(), Path(temporary))
