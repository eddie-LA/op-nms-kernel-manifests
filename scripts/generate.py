#!/usr/bin/env python3
"""Build FKM / Kernel Flasher update manifests from the latest upstream releases.

Upstream only publishes SHA256, while the manifest format needs SHA1, so each new
kernel ZIP is streamed once: SHA256 is checked against upstream's list and SHA1 is
computed from the same bytes. ZIPs whose SHA256 is already in state.json are skipped.

A build missing from the newest release keeps its previous manifest, so a partial
upstream release never breaks a URL that is already added in an app.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

OWNER = "Bouteillepleine"
SELF = os.environ.get("GITHUB_REPOSITORY", "eddie-LA/op-nms-kernel-manifests")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "manifests"
CHANGELOGS = ROOT / "changelogs"
STATE = ROOT / "state.json"

# repo -> ZIP name pattern and the manifest name built from it. Manifest names must stay
# the same between releases, because they are the URLs people add in their apps.
SOURCES = {
    # One kernel per device and version, KernelSU Next only
    "OnePlus-KsuNext_NMS": (
        re.compile(
            r"^AK3_(?P<device>[A-Za-z0-9-]+)_(?P<android>android\d+)-(?P<kernel>\d+\.\d+\.\d+)"
            r"_(?P<root>[A-Za-z0-9]+)_(?P<rootver>[A-Za-z0-9.-]+)(?:_NMS_[\d.]+)?\.zip$"
        ),
        "{device}_{android}-{kernel}",
        "NMS {device} {kernel}",
    ),
    # One kernel per kernel family and root manager
    "OPlus-Kernels_SUSFS_NMS": (
        re.compile(
            r"^AK3_(?P<family>OPlus-[A-Za-z0-9.-]+)_(?P<root>[A-Za-z0-9]+)_(?P<rootver>[A-Za-z0-9.-]+)\.zip$"
        ),
        "{family}_{root}",
        "{family} {root}",
    ),
}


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


def latest_release(base, zip_re):
    """(tag, date, {zip name: sha256}). GitHub's 'latest' excludes pre-releases and drafts."""
    keep = KeepTag()
    with urllib.request.build_opener(keep).open(
        f"{base}/latest/download/00_CHECKSUMS.txt", timeout=60
    ) as r:
        text = r.read().decode()
        date = parsedate_to_datetime(r.headers["Last-Modified"]).strftime("%Y-%m-%d")
    if not keep.tag:
        raise ValueError("Could not read the release tag from the redirect")
    sums = {}
    for line in text.splitlines():
        sha, _, name = line.partition("  ")
        if name.startswith("AK3_"):
            if not zip_re.match(name) or not re.fullmatch(r"[0-9a-f]{64}", sha):
                raise ValueError(f"Unexpected checksum line, upstream naming changed? {line!r}")
            sums[name] = sha
    if not sums:
        raise ValueError("No AK3_*.zip in 00_CHECKSUMS.txt")
    return keep.tag, date, sums


def hash_zip(url, want):
    def run():
        s1, s256 = hashlib.sha1(), hashlib.sha256()
        with open_url(url) as r:
            while chunk := r.read(1 << 20):
                s1.update(chunk)
                s256.update(chunk)
        if s256.hexdigest() != want:
            raise OSError(f"SHA256 mismatch for {url}")
        return s1.hexdigest()

    return retry(run)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def changelog_url(repo, tag):
    """Upstream's changelog file, or a copy of the release notes where that file is empty."""
    url = f"https://raw.githubusercontent.com/{OWNER}/{repo}/{tag}/.github/release-changelog.md"
    with open_url(url) as r:
        if r.read().strip():
            return url
    req = urllib.request.Request(
        f"https://api.github.com/repos/{OWNER}/{repo}/releases/tags/{tag}",
        headers={"User-Agent": "kernel-manifests", "Accept": "application/vnd.github+json"},
    )
    if token := os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as r:
        notes = (json.load(r)["body"] or "").replace("\r\n", "\n")
    m = re.search(r"^## [^\n]*What changed[^\n]*\n(.*?)(?=^## |\Z)", notes, re.M | re.S)
    text = (m.group(1) if m else notes).strip()
    if not text:
        raise ValueError(f"No release notes for {tag}")
    CHANGELOGS.mkdir(exist_ok=True)
    (CHANGELOGS / f"{repo}.md").write_text(f"{tag}\n\n{text}\n", encoding="utf-8")
    return f"https://raw.githubusercontent.com/{SELF}/main/changelogs/{repo}.md"


def update(repo, state):
    zip_re, key_fmt, name_fmt = SOURCES[repo]
    base = f"https://github.com/{OWNER}/{repo}/releases"
    tag, date, sums = retry(lambda: latest_release(base, zip_re))
    known = {v["sha256"]: v["sha1"] for v in state.values()}

    builds = {}
    for name in sums:
        key = key_fmt.format(**zip_re.match(name).groupdict())
        if key in builds or state.get(key, {}).get("repo", repo) != repo:
            raise ValueError(f"Two ZIPs map to {key}")
        builds[key] = name

    changelog = retry(lambda: changelog_url(repo, tag))

    todo = [n for n, sha in sums.items() if sha not in known]
    print(f"{repo} {tag}: {len(sums)} kernels, {len(todo)} to hash")
    with ThreadPoolExecutor(6) as pool:
        hashes = pool.map(lambda n: hash_zip(f"{base}/download/{tag}/{n}", sums[n]), todo)
        for name, sha1 in zip(todo, hashes):
            known[sums[name]] = sha1

    for key, name in builds.items():
        p = zip_re.match(name).groupdict()
        sha1 = known[sums[name]]
        dump(OUT / f"{key}.json", {
            "kernel": {
                "name": name_fmt.format(**p),
                "version": f"{tag} ({p['root']} {p['rootver']})",
                "link": f"{base}/download/{tag}/{name}",
                "changelog_url": changelog,
                "date": date,
                "sha1": sha1,
            },
            # Optional in FKM, but Kernel Flasher fails to parse a manifest without it.
            "support": {"link": f"https://github.com/{OWNER}/{repo}/issues"},
        })
        state[key] = {"repo": repo, "tag": tag, "sha256": sums[name], "sha1": sha1}
    for key in sorted(k for k, v in state.items() if v["repo"] == repo and k not in builds):
        print(f"kept from {state[key]['tag']}: {key}")


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    OUT.mkdir(exist_ok=True)
    failed = False
    for repo in SOURCES:
        try:
            update(repo, state)
        except (OSError, ValueError) as e:
            # One broken source must not hold back the other
            print(f"::error::{repo}: {e}")
            failed = True
    dump(STATE, dict(sorted(state.items())))
    sys.exit(failed)


if __name__ == "__main__":
    main()
