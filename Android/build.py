import argparse
from getpass import getpass
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

ROOT = Path(os.environ.get('PANDA_ANDROID_TOOLS', Path(__file__).resolve().parent / '.android-build'))
AAR = ROOT / 'arengine'


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def build(source, manifest, output):
    def linux(path):
        path = path.resolve()
        return '/mnt/' + path.drive[0].lower() + '/' + path.as_posix()[3:]

    def java(tool, *args):
        run('wsl.exe', '-d', 'Ubuntu', '--', tool,
            *(linux(arg) if isinstance(arg, Path) else arg for arg in args))

    platform = ROOT / 'android-34-ext12' / 'android.jar'
    tools = ROOT / 'android-14'
    keystore = output.with_suffix('.debug.jks')
    if not os.environ.get('PANDA_KEY_PASSWORD'):
        os.environ['PANDA_KEY_PASSWORD'] = getpass('Local debug keystore password (at least six characters): ')
    forwarded = os.environ.get('WSLENV', '').split(':')
    if 'PANDA_KEY_PASSWORD' not in forwarded:
        os.environ['WSLENV'] = ':'.join(filter(None, [*forwarded, 'PANDA_KEY_PASSWORD']))
    if not keystore.exists():
        java('keytool', '-genkeypair', '-keystore', keystore, '-storepass:env', 'PANDA_KEY_PASSWORD',
            '-keypass:env', 'PANDA_KEY_PASSWORD', '-alias', 'panda', '-dname', 'CN=Panda Teleop Local Debug',
            '-keyalg', 'RSA', '-keysize', '2048', '-validity', '3650')
    with tempfile.TemporaryDirectory(dir=output.resolve().parent) as scratch:
        work = Path(scratch)
        classes = work / 'classes'
        classes.mkdir()
        java('java', '-jar', ROOT / 'ecj.jar', '-encoding', 'UTF-8', '-8', '-proc:none',
             '-d', classes, '-bootclasspath', linux(platform) + ':' + linux(tools / 'core-lambda-stubs.jar'),
             '-classpath', AAR / 'classes.jar', source)
        java('java', '-cp', tools / 'lib' / 'd8.jar', 'com.android.tools.r8.D8', '--min-api', '29',
            '--lib', platform, '--output', work, AAR / 'classes.jar', *classes.rglob('*.class'))
        raw, aligned = work / 'unsigned.apk', work / 'aligned.apk'
        run(tools / 'aapt2.exe', 'link', '-I', platform, '--manifest', manifest, '-o', raw)
        with ZipFile(raw, 'a', ZIP_DEFLATED) as apk:
            for dex in work.glob('classes*.dex'):
                apk.write(dex, dex.name)
            for native in (AAR / 'jni' / 'arm64-v8a').glob('*.so'):
                apk.write(native, f'lib/arm64-v8a/{native.name}', compress_type=ZIP_STORED)
            for asset in (AAR / 'assets').glob('*'):
                apk.write(asset, f'assets/{asset.name}')
        run(tools / 'zipalign.exe', '-p', '-f', '4', raw, aligned)
        java('java', '-jar', tools / 'lib' / 'apksigner.jar', 'sign', '--ks', keystore,
            '--ks-key-alias', 'panda', '--ks-pass', 'env:PANDA_KEY_PASSWORD', '--key-pass', 'env:PANDA_KEY_PASSWORD',
            '--out', output, aligned)
        java('java', '-jar', tools / 'lib' / 'apksigner.jar', 'verify', '--verbose', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('source', 'manifest', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    build(args.source, args.manifest, args.output)

