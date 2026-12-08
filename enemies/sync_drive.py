#!/usr/bin/env python3
"""Sync enemy 3D model HTML files from Google Drive (STACHEL_enemies) to stachel-play/enemies/."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

FOLDER_ID = "1OFI2iG_uLS4bA3vJklrpnAacFK2IKjRj"
ENEMIES_DIR = Path(__file__).resolve().parent
REPO_DIR = ENEMIES_DIR.parent
MODELS_DIR = ENEMIES_DIR / "models"
MANIFEST_PATH = ENEMIES_DIR / "manifest.json"


def run(cmd, cwd=REPO_DIR, capture=True):
    res = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture)
    if res.returncode != 0:
        sys.stderr.write(f"Command failed ({res.returncode}): {' '.join(cmd)}\n")
        if res.stderr:
            sys.stderr.write(res.stderr + "\n")
        sys.exit(res.returncode)
    return res.stdout if capture else ""


def extract_meta(filename: str, html_path: Path):
    head = html_path.read_text(encoding="utf-8", errors="ignore")[:8192]
    m_title = re.search(r"<title>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
    title = re.sub(r"\s+", " ", m_title.group(1)).strip() if m_title else ""

    stem = Path(filename).stem
    m_id = re.search(r"\b([LMS])[-_ ]?(\d{2})\b", title, re.IGNORECASE) or re.search(
        r"([LMS])[-_ ]?(\d{2})", stem, re.IGNORECASE
    )
    if m_id:
        cat = m_id.group(1).upper()
        uid = f"{cat}-{m_id.group(2)}"
    else:
        cat = "OTHER"
        uid = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_").upper() or "UNIT"

    name = title
    if name:
        name = re.sub(r"\s*[—–\-|]\s*STACHEL.*$", "", name, flags=re.IGNORECASE).strip()
        name = re.sub(rf"^{re.escape(uid)}\s*", "", name, flags=re.IGNORECASE).strip()
        name = re.sub(r"^[LMS][-_ ]?\d{2}\s*", "", name, flags=re.IGNORECASE).strip()
    if not name:
        name = stem

    size_map = {"L": "15〜20m", "M": "約10m", "S": "約2m"}
    return uid, name, cat, size_map.get(cat, "")


def main():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    raw = run(["gdrive", "readonly", "ls", FOLDER_ID, "--json"])
    items = json.loads(raw) if raw.strip() else []
    html_items = [it for it in items if it.get("name", "").lower().endswith(".html")]

    if not html_items:
        print("STACHEL_enemies フォルダに .html ファイルはありませんでした。")
        return

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    units = manifest.get("units", [])
    by_id = {u["id"]: u for u in units}

    synced = []
    for it in sorted(html_items, key=lambda x: x["name"]):
        fid = it["id"]
        orig_name = it["name"]
        tmp_path = MODELS_DIR / f".tmp_{fid}.html"
        run(["gdrive", "readonly", "download", fid, "--out", str(tmp_path)])

        uid, name, cat, size = extract_meta(orig_name, tmp_path)
        safe_file = f"{uid}.html" if re.match(r"^[LMS]-\d{2}$", uid) else re.sub(r"[^A-Za-z0-9._-]+", "_", orig_name)
        dest_path = MODELS_DIR / safe_file
        tmp_path.replace(dest_path)
        rel_file = f"models/{safe_file}"

        if uid in by_id:
            u = by_id[uid]
            u["file"] = rel_file
            u["status"] = "done"
            u["statusLabel"] = "実装済"
            if not u.get("name"):
                u["name"] = name
            if u.get("note") in (None, "", "発注書あり。未制作。"):
                u["note"] = "Google Drive から同期。"
        else:
            entry = {
                "id": uid,
                "name": name,
                "category": cat,
                "size": size,
                "status": "done",
                "statusLabel": "実装済",
                "file": rel_file,
                "note": "Google Drive から同期。",
            }
            units.append(entry)
            by_id[uid] = entry

        synced.append(f"{uid} ({name}) -> {rel_file}")

    manifest["units"] = units
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    status = run(["git", "status", "--porcelain", "enemies/models", "enemies/manifest.json"]).strip()
    if not status:
        print("変更はありませんでした（最新状態です）。")
        return

    run(["git", "add", "enemies/models", "enemies/manifest.json"])
    run(["git", "commit", "-m", f"Sync {len(synced)} enemy model(s) from Google Drive"])
    run(["git", "push", "origin", "main"])
    print("同期・push 完了:")
    for s in synced:
        print(" -", s)
    print("公開URL: https://espresso00785-arch.github.io/stachel-play/enemies/")


if __name__ == "__main__":
    main()
