#!/usr/bin/env python3
"""Static source/config inventory; never claims a device works."""
import pathlib
import re
import sys

SYMBOLS = (
    'ARM64', 'ARCH_QCOM', 'DRM', 'DRM_MSM', 'DRM_MSM_MDP5',
    'DRM_MSM_DSI', 'MEDIA_SUPPORT', 'MEDIA_PLATFORM_SUPPORT', 'VIDEO_DEV',
    'VIDEO_QCOM_VENUS', 'VIDEO_QCOM_IRIS', 'V4L2_MEM2MEM_DEV',
    'QCOM_SCM', 'QCOM_MDT_LOADER', 'QCOM_RPMCC', 'WCN36XX',
    'MMC', 'MMC_SDHCI_MSM', 'USB_DWC3', 'USB_CONFIGFS',
    'ANDROID_BINDER_IPC', 'ANDROID_BINDERFS', 'ZRAM', 'ZRAM_DEF_COMP_LZ4',
    'LRU_GEN', 'LRU_GEN_ENABLED', 'MODULES',
)

def main():
    root, config = map(pathlib.Path, sys.argv[1:])
    text = config.read_text()
    print('STATIC CONFIGURATION AUDIT ONLY - NO HARDWARE TESTS')
    for sym in SYMBOLS:
        name = f'CONFIG_{sym}'
        match = re.search(rf'^{name}=(.*)$', text, re.M)
        disabled = re.search(rf'^# {name} is not set$', text, re.M)
        print(f'{name}={match.group(1) if match else "n" if disabled else "not present"}')
    print('\nVideo driver directories:')
    for sub in ('venus', 'iris'):
        p = root / 'drivers/media/platform/qcom' / sub
        print(f'{p.relative_to(root)}: {"present" if p.is_dir() else "absent"}')
    dtsdir = root / 'arch/arm64/boot/dts/qcom'
    print('\nLenovo X505 filename matches (not proof of correct board):')
    hits = [p.name for p in dtsdir.glob('*.dts') if re.search(r'x505|lenovo.*m10', p.name, re.I)]
    print('\n'.join(sorted(hits)) if hits else '(none)')
    print('\nVideo-related source lines in SDM429/SDM439/MSM8937 DTS/DTSI:')
    rx = re.compile(r'venus|video-codec|vcodec|video-decoder|video-encoder|videocc|video_cc', re.I)
    for p in sorted(dtsdir.glob('*.dts*')):
        if p.name.startswith(('sdm429', 'sdm439', 'msm8937', 'msm8917', 'msm8940')):
            for i, line in enumerate(p.read_text(errors='replace').splitlines(), 1):
                if rx.search(line):
                    print(f'{p.name}:{i}: {line.strip()}')
    print('\nA symbol, source directory or DTS entry does not prove probe, firmware, codecs or V4L2 operation.')

if __name__ == '__main__':
    main()
