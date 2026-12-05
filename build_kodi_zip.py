#!/usr/bin/env python3
"""Package service.firetv.input into an installable Kodi addon ZIP."""

import os
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDON_DIR = os.path.join(ROOT, "service.firetv.input")
DIST_DIR = os.path.join(ROOT, "dist")


def get_addon_meta():
    tree = ET.parse(os.path.join(ADDON_DIR, "addon.xml"))
    root = tree.getroot()
    return root.attrib["id"], root.attrib["version"]


def build_zip():
    addon_id, version = get_addon_meta()
    os.makedirs(DIST_DIR, exist_ok=True)
    out_zip = os.path.join(DIST_DIR, f"{addon_id}-{version}.zip")

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(ADDON_DIR):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in sorted(filenames):
                if fn.endswith((".pyc", ".pyo", ".DS_Store")):
                    continue
                full = os.path.join(dirpath, fn)
                arcname = os.path.relpath(full, ROOT)
                zf.write(full, arcname)

    print(f"Built {out_zip} ({os.path.getsize(out_zip)} bytes)")
    return out_zip


if __name__ == "__main__":
    build_zip()
