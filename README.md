# NMS kernel update manifests

JSON update manifests for the [Bouteillepleine OnePlus kernels](https://github.com/Bouteillepleine/OnePlus-KsuNext_NMS/releases), one per device and kernel version. They use the FKM format, which [Kernel Flasher](https://github.com/fatalcoder524/KernelFlasher) also reads.

## Setup

The apps can't log in to GitHub, so they can't read files in this private repo. The workflow copies the manifests to a secret gist: unlisted, but readable by anyone who has the link.

1. Create a [classic token](https://github.com/settings/tokens/new?scopes=gist&description=kernel-manifests) with only the `gist` scope.
2. Add it here under Settings → Secrets and variables → Actions as `GIST_TOKEN`.
3. Run **Actions → Update manifests → Run workflow**.
4. Open `URLS.md`, which that run creates, and paste your URL into the app.

The URLs stay the same across releases.

## Which file

Match the device and the kernel version of your firmware (`uname -r` on stock). OnePlus 15:

| Firmware kernel | Manifest |
|---|---|
| 6.12.23 | `OP15_android16-6.12.23` |
| 6.12.58 | `OP15_android16-6.12.58` |
| 6.12.69 | `OP-SNAPDRAGON_android16-6.12.69`, or `6.12.81` / `6.12.92` |

The `6.12.81` and `6.12.92` kernels also report 6.12.69 in `uname -r`. After an OTA that changes the kernel version, switch to the matching manifest.

## How it updates

`update.yml` checks for a new release every 6 hours. `scripts/generate.py` downloads only new ZIPs, checks them against upstream's SHA256 list and computes the SHA1 the format needs. Pre-releases are ignored. A build missing from the newest release keeps its previous manifest.

The manifest covers the kernel ZIP only. Each release also has a matching KernelSU Next manager APK, and NoMount Suite if you use it.
