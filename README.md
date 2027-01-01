# NMS kernel update manifests

Unofficial: not made or endorsed by the kernel's developer.

JSON update manifests for Bouteillepleine's kernels for OnePlus, OPPO and Realme phones. They use the FKM format, which [Kernel Flasher](https://github.com/fatalcoder524/KernelFlasher) also reads.

| Source | Manifests |
|---|---|
| [OPlus-Kernels_SUSFS_NMS](https://github.com/Bouteillepleine/OPlus-Kernels_SUSFS_NMS/releases) | `OPlus-<kernel>_<root manager>`: one per kernel family and root manager |
| [OnePlus-KsuNext_NMS](https://github.com/Bouteillepleine/OnePlus-KsuNext_NMS/releases) | `<device>_<android>-<kernel>`: one per device and kernel version, KernelSU Next only |

## Setup

Paste the manifest's raw URL into FKM or Kernel Flasher (Updates → Add):

```
https://raw.githubusercontent.com/eddie-LA/op-nms-kernel-manifests/main/manifests/<name>.json
```

All names are in [`manifests/`](manifests). The URLs stay the same across releases.

## Which file

### OPlus-Kernels_SUSFS_NMS

Pick the kernel family for your phone from the [upstream table](https://github.com/Bouteillepleine/OPlus-Kernels_SUSFS_NMS#readme), then your root manager: `KSUN` (KernelSU Next), `KSU` (KernelSU), `SUKISU`, `BAKASU` or `FINASU`. OnePlus 15:

| `uname -r` on stock | Manifest for KernelSU Next |
|---|---|
| `6.12.*-android16-5-*` | `OPlus-6.12-GEN5_KSUN` |
| `6.12.*-android16-6-*` | `OPlus-6.12-GEN6_KSUN` |

The `OPlus-6.18` kernels are for the OnePlus 16 (PYB110) and upstream has not confirmed that they boot.

### OnePlus-KsuNext_NMS

Match the device and the kernel version of your firmware (`uname -r` on stock). OnePlus 15:

| Firmware kernel | Manifest |
|---|---|
| 6.12.23 | `OP15_android16-6.12.23` |
| 6.12.58 | `OP15_android16-6.12.58` |
| 6.12.69 | `OP-SNAPDRAGON_android16-6.12.69`, or `6.12.81` / `6.12.92` |

The `6.12.81` and `6.12.92` kernels also report 6.12.69 in `uname -r`. After an OTA that changes the kernel version, switch to the matching manifest.

## How it updates

`update.yml` checks both repos for a new release every 6 hours. `scripts/generate.py` downloads only new ZIPs, checks them against upstream's SHA256 list and computes the SHA1 the format needs. Pre-releases are ignored. A build missing from the newest release keeps its previous manifest.

The manifest covers the kernel ZIP only. Each release also has the matching root manager APKs, and NoMount Suite if you use it.
