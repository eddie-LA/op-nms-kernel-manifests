#!/usr/bin/env python3
"""Copy manifests/ to a secret (unlisted) gist and write its URLs to URLS.md.

Needs GIST_TOKEN with gist access. The gist is created on the first run and its id is
kept in gist_id.txt, so the URLs never change afterwards.
"""
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID_FILE = ROOT / "gist_id.txt"


def api(method, path, body=None):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Authorization": f"Bearer {os.environ['GIST_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "kernel-manifests",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    paths = sorted((ROOT / "manifests").glob("*.json"))
    files = {p.name: {"content": p.read_text(encoding="utf-8")} for p in paths}
    body = {"description": "OnePlus NMS kernel update manifests", "files": files}
    if ID_FILE.exists():
        gist = api("PATCH", f"/gists/{ID_FILE.read_text().strip()}", body)
    else:
        gist = api("POST", "/gists", {**body, "public": False})
        ID_FILE.write_text(gist["id"] + "\n")
    base = f"https://gist.githubusercontent.com/{gist['owner']['login']}/{gist['id']}/raw"
    lines = ["# Manifest URLs", "", "Paste one into FKM or Kernel Flasher.", ""]
    lines += [f"- **{p.stem}**: `{base}/{p.name}`" for p in paths]
    (ROOT / "URLS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Published {len(files)} manifests")


if __name__ == "__main__":
    main()
