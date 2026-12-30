#!/usr/bin/env python3
"""Build FKM / Kernel Flasher update manifests from the latest upstream release.

Upstream only publishes SHA256, while the manifest format needs SHA1, so each new
kernel ZIP is streamed once: SHA256 is checked against upstream's list and SHA1 is
computed from the same bytes. ZIPs whose SHA256 is already in state.json are skipped.

A build missing from the newest release keeps its previous manifest, so a partial
upstream release never breaks a URL that is already added in an app.
"""
import hashlib
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

UPSTREAM = "Bouteillepleine/OnePlus-KsuNext_NMS"
BASE = f"https://github.com/{UPSTREAM}/releases"
SUPPORT = f"https://github.com/{UPSTREAM}/issues"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "manifests"
STATE = ROOT / "state.json"
ZIP_RE = re.compile(
    r"^AK3_(?P<device>[A-Za-z0-9-]+)_(?P<android>android\d+)-(?P<kernel>\d+\.\d+\.\d+)"
    r"_(?P<root>[A-Za-z0-9]+)_(?P<rootver>[A-Za-z0-9.-]+)(?:_NMS_(?P<nms>[\d.]+))?\.zip$"
)


def retry(fn, tries=4):
    for i in range(tries):
        try:
            return fn()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def open_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kernel-manifests"})
    return urllib.request.urlopen(req, timeout=120)


class KeepTag(urllib.request.HTTPRedirectHandler):
    """Remember the tag from the /latest/download/ -> /download/<tag>/ redirect."""

    tag = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        m = re.search(r"/releases/download/([^/]+)/", newurl)
        if m:
            self.tag = m.group(1)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def latest_release():
    """(tag, date, {zip name: sha256}). GitHub's 'latest' excludes pre-releases and drafts."""
    keep = KeepTag()
    with urllib.request.build_opener(keep).open(
        f"{BASE}/latest/download/00_CHECKSUMS.txt", timeout=60
    ) as r:
        text = r.read().decode()
        date = parsedate_to_datetime(r.headers["Last-Modified"]).strftime("%Y-%m-%d")
    if not keep.tag:
        sys.exit("Could not read the release tag from the redirect")
    sums = {}
    for line in text.splitlines():
        sha, _, name = line.partition("  ")
        if name.startswith("AK3_"):
            if not ZIP_RE.match(name) or not re.fullmatch(r"[0-9a-f]{64}", sha):
                sys.exit(f"Unexpected checksum line, upstream naming changed? {line!r}")
            sums[name] = sha
    if not sums:
        sys.exit("No AK3_*.zip in 00_CHECKSUMS.txt")
    return keep.tag, date, sums


def hash_zip(tag, name, want):
    def run():
        s1, s256 = hashlib.sha1(), hashlib.sha256()
        with open_url(f"{BASE}/download/{tag}/{name}") as r:
            while chunk := r.read(1 << 20):
                s1.update(chunk)
                s256.update(chunk)
        if s256.hexdigest() != want:
            raise OSError(f"SHA256 mismatch for {name}")
        return s1.hexdigest()

    return retry(run)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    tag, date, sums = retry(latest_release)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    known = {v["sha256"]: v["sha1"] for v in state.values()}

    changelog = f"https://raw.githubusercontent.com/{UPSTREAM}/{tag}/.github/release-changelog.md"
    retry(lambda: open_url(changelog).close())  # a dead changelog link should fail the run

    todo = [n for n, sha in sums.items() if sha not in known]
    print(f"{tag}: {len(sums)} kernels, {len(todo)} to hash")
    with ThreadPoolExecutor(6) as pool:
        for name, sha1 in zip(todo, pool.map(lambda n: hash_zip(tag, n, sums[n]), todo)):
            known[sums[name]] = sha1

    OUT.mkdir(exist_ok=True)
    seen = set()
    for name, sha256 in sums.items():
        p = ZIP_RE.match(name).groupdict()
        key = f"{p['device']}_{p['android']}-{p['kernel']}"
        if key in seen:
            sys.exit(f"Two ZIPs map to {key}; add the root type to the file name")
        seen.add(key)
        version = f"{tag} ({p['root']} {p['rootver']})"
        dump(OUT / f"{key}.json", {
            "kernel": {
                "name": f"NMS {p['device']} {p['kernel']}",
                "version": version,
                "link": f"{BASE}/download/{tag}/{name}",
                "changelog_url": changelog,
                "date": date,
                "sha1": known[sha256],
            },
            # Optional in FKM, but Kernel Flasher fails to parse a manifest without it.
            "support": {"link": SUPPORT},
        })
        state[key] = {"tag": tag, "sha256": sha256, "sha1": known[sha256]}
    dump(STATE, dict(sorted(state.items())))
    for key in sorted(set(state) - seen):
        print(f"kept from {state[key]['tag']}: {key}")


if __name__ == "__main__":
    main()
