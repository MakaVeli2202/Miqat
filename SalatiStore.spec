# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('Miqat-mark.png', '.'), ('Miqat-brand-mark.png', '.'), ('Miqat-sidebar-bg.png', '.'), ('Miqat-notification-bg.png', '.'), ('Miqat-preferences-bg.png', '.'), ('Miqat-preferences-bg-v2.png', '.'), ('Miqat-ui-icons.png', '.'), ('Salati.ico','.'),('Salati.png','.'),('places.zip', '.'),  ('prayer_background.png', '.'), ('prayer_day.png', '.'), ('prayer_hero.png', '.'), ('hero_fajr.png', '.'), ('hero_dhuhr.png', '.'), ('hero_asr.png', '.'), ('hero_maghrib.png', '.'), ('hero_isha.png', '.'), ('settings_background.png', '.'), ('Tajawal-Bold.ttf', '.'), ('OFL.txt', '.')],
    hiddenimports=['pystray._win32'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name='Miqat', icon='Salati.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)


coll = COLLECT(exe,a.binaries,a.datas,name='SalatiStore')
