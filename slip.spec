# -*- mode: python ; coding: utf-8 -*-
# Builds SLIP for the platform it runs on (PyInstaller cannot cross-compile):
#   Windows: builds/slip.exe            Linux: builds/slip            macOS: builds/SLIP.app
# then the release archive builds/SLIP-<version>-<platform>.zip (.tar.gz on Linux).
# .github/workflows/release.yml runs this on all three.
import os
import shutil
import subprocess
import sys

from slip import __version__

IS_WINDOWS = sys.platform == 'win32'
IS_MAC = sys.platform == 'darwin'
PLATFORM_NAME = 'win64' if IS_WINDOWS else 'macos-arm64' if IS_MAC else 'linux64'

block_cipher = None

# Runtime data files: GPU shaders (read from slip/layers/shaders next to the
# modules), the custom layer templates (slip/templates) and the window icon
# (examples/icon/icon.ico, the icon example's export). The example projects
# themselves are copied beside the app below, not bundled into it.
added_files = [
    ('slip/layers/shaders', 'slip/layers/shaders'),
    ('slip/templates', 'slip/templates'),
    ('examples/icon/icon.ico', 'examples/icon'),
]

# Only what PyInstaller cannot find by following imports: moderngl loads its
# GL context backend by name, and keyring picks its OS backend at runtime.
# Everything under slip/ is imported from main.py and found automatically.
if IS_WINDOWS:
    hidden_imports = ['glcontext.wgl', 'keyring.backends.Windows']
elif IS_MAC:
    hidden_imports = ['glcontext.darwin', 'keyring.backends.macOS']
else:
    hidden_imports = ['glcontext.x11', 'glcontext.egl', 'keyring.backends.SecretService']

# Windows: PySide6's Mesa build, which SLIP loads as opengl32.dll on machines
# without hardware OpenGL 3.3 (slip/gl_backend.py). Named explicitly so a Qt
# hook change can never drop it. Linux already has Mesa as its OpenGL; macOS has
# Apple's.
binaries = []
if IS_WINDOWS:
    import PySide6
    binaries.append((os.path.join(os.path.dirname(PySide6.__file__), 'opengl32sw.dll'), 'PySide6'))

# google.genai imports IPython and PIL only when present (notebook display, image
# helpers); following them pulls in Jupyter, pandas, matplotlib and SciPy, which
# SLIP never uses. Python custom layers in the app cannot import these.
excludes = [
    'IPython', 'ipykernel', 'jupyter_client', 'jupyter_core', 'comm', 'traitlets',
    'pandas', 'matplotlib', 'scipy', 'PIL', 'tkinter', '_tkinter',
]

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=added_files,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

ICON = 'examples/icon/icon.ico'  # rerender: examples/icon/README.md; macOS converts it (needs Pillow at build time)

if IS_MAC:
    # A macOS app is a folder (SLIP.app), so it is built one-dir and bundled.
    exe = EXE(
        pyz, a.scripts, [],
        exclude_binaries=True,
        name='slip',
        debug=False,
        strip=False,
        upx=False,
        console=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    collected = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name='slip')
    app = BUNDLE(
        collected,
        name='SLIP.app',
        icon=ICON,
        version=__version__,
        info_plist={'NSHighResolutionCapable': True, 'CFBundleShortVersionString': __version__},
    )
    app_path = os.path.join(DISTPATH, 'SLIP.app')
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name='slip',
        icon=ICON if IS_WINDOWS else None,  # Linux executables carry no icon
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=IS_WINDOWS,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    app_path = os.path.join(DISTPATH, 'slip.exe' if IS_WINDOWS else 'slip')

# The example projects go beside the app (builds/examples/<name>), where the
# welcome screen finds them and saving them works. Left out: caches, the chat
# history, and outputs SLIP renders again on open (cliff.png is 12 MB; icon.png
# is an old export nothing uses).
example_skips = shutil.ignore_patterns('.cache', '__pycache__', 'chat_hist.yaml', '.gitignore', 'cliff.png', 'icon.png')
examples_root = os.path.join(DISTPATH, 'examples')
for example in ('cliff', 'icon'):
    example_target = os.path.join(examples_root, example)
    shutil.rmtree(example_target, ignore_errors=True)
    shutil.copytree(os.path.join('examples', example), example_target, ignore=example_skips)

# The GitHub release archive: one SLIP-<version>-<platform> folder holding the
# app, the examples and the docs. Linux uses .tar.gz and macOS `ditto`, which
# keep the executable bits (and the app bundle's symlinks) that zipfile drops.
release_name = f'SLIP-{__version__}-{PLATFORM_NAME}'
staging = os.path.join(DISTPATH, 'release', release_name)
shutil.rmtree(os.path.dirname(staging), ignore_errors=True)
os.makedirs(staging)
if IS_MAC:
    shutil.copytree(app_path, os.path.join(staging, 'SLIP.app'), symlinks=True)
else:
    shutil.copy2(app_path, staging)
shutil.copytree(examples_root, os.path.join(staging, 'examples'))
for document in ('README.md', 'credits.md', 'LICENSE'):
    shutil.copy2(document, staging)

release_base = os.path.join(DISTPATH, release_name)
if IS_MAC:
    release_archive = release_base + '.zip'
    if os.path.exists(release_archive):
        os.remove(release_archive)
    subprocess.run(['ditto', '-c', '-k', '--keepParent', staging, release_archive], check=True)
else:
    release_archive = shutil.make_archive(release_base, 'zip' if IS_WINDOWS else 'gztar',
                                          root_dir=os.path.dirname(staging), base_dir=release_name)
shutil.rmtree(os.path.dirname(staging))
print(f'Release archive: {release_archive}')
