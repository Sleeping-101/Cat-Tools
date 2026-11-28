# -*- coding: utf-8 -*-
"""Download unlock-music (kbtxwer mirror) sources + golden test vectors."""
import os
import sys
import urllib.request

BASE = "https://raw.githubusercontent.com/kbtxwer/unlock-music-web/master/"
REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference")
TD = os.path.join(REF, "um_testdata")
os.makedirs(TD, exist_ok=True)

FILES = [
    "src/decrypt/index.ts",
    "src/decrypt/utils.ts",
    "src/decrypt/tm.ts",
    "src/decrypt/xm.ts",
    "src/decrypt/qmc.ts",
    "src/decrypt/qmc_cipher.ts",
    "src/decrypt/qmc_key.ts",
    "src/decrypt/ncmcache.ts",
    "src/decrypt/qmccache.ts",
    "src/decrypt/mg3d.ts",
    "src/utils/tea.ts",
]
TESTDATA = [
    "mflac_rc4_key.bin", "mflac_rc4_key_raw.bin", "mflac_rc4_raw.bin",
    "mflac_rc4_suffix.bin", "mflac_rc4_target.bin",
    "mflac0_rc4_key.bin", "mflac0_rc4_key_raw.bin", "mflac0_rc4_raw.bin",
    "mflac0_rc4_suffix.bin", "mflac0_rc4_target.bin",
    "mflac_map_key.bin", "mflac_map_key_raw.bin", "mflac_map_raw.bin",
    "mflac_map_suffix.bin", "mflac_map_target.bin",
    "mgg_map_key.bin", "mgg_map_key_raw.bin", "mgg_map_raw.bin",
    "mgg_map_suffix.bin", "mgg_map_target.bin",
    "qmc0_static_raw.bin", "qmc0_static_target.bin",
]

def fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    with open(dest, "wb") as f:
        f.write(data)
    return len(data)

ok = fail = 0
for p in FILES:
    dest = os.path.join(REF, "um__" + p.replace("/", "__"))
    try:
        n = fetch(BASE + p, dest)
        print(f"OK  {p} -> {os.path.basename(dest)} ({n}B)")
        ok += 1
    except Exception as e:
        print(f"FAIL {p}: {e}")
        fail += 1
for p in TESTDATA:
    dest = os.path.join(TD, p)
    try:
        n = fetch(BASE + "testdata/" + p, dest)
        print(f"OK  testdata/{p} ({n}B)")
        ok += 1
    except Exception as e:
        print(f"FAIL testdata/{p}: {e}")
        fail += 1
print(f"DONE ok={ok} fail={fail}")
sys.exit(0 if fail == 0 else 1)
