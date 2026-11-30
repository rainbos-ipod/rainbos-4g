# RainbOS 4G

Patched-stock firmware for the iPod 4th-generation mono, the first RainbOS. Work happens here, decisions about
what it should be happen in the installer repository until someone rules on them.

**Status: no direction yet.** What this effort is for, what its first deliverable is, and what counts as success
are all unsettled, and that is the ticket to work rather than any code in this repository:
[Direction for the iPod 4G firmware effort](../rainbow-ipod-installer/issues/0029-direction-for-the-ipod-4g-firmware-effort.md).

## What lives where

- This repository: firmware build work for the 4G mono, tooling, analysis scripts, and eventually patch
  descriptors and any in-image payload.
- [rainbow-ipod-installer](../rainbow-ipod-installer): the installer application, the decision map and tickets,
  the glossary, the installer architecture, and the measurements taken from the device.
- `~/ipod-research/4g-mono/`: dumps of the attached player and stock Apple images downloaded for comparison.
  Outside both repositories, deliberately.

## The one rule that matters

**No Apple firmware, ever, in this repository.** Not a stock image, not a dump of a player, not a patched image
built from one. They are Apple's copyrighted work and the dump also contains one person's device data. The
`.gitignore` here blocks the obvious patterns and it is a net, not a judgement: read what you are about to commit.

## Measurements to read before planning anything

All read-only, on the attached player and the byte-matched stock image, and true whatever this effort becomes.

| What | Where |
|---|---|
| Build identity, stock image provenance, coordinate conventions | [retailos-build-identity.md](../rainbow-ipod-installer/docs/research/retailos-build-identity.md) |
| How far a rewritten image may grow, and why the limit is a memory layout | [osos-size-ceiling.md](../rainbow-ipod-installer/docs/research/osos-size-ceiling.md) |
| How firmware gets written and recovered | [write-and-recovery-path.md](../rainbow-ipod-installer/docs/research/write-and-recovery-path.md) |
| That the player's database already carries album artist and the firmware discards it | [album-artists-2004-database.md](../rainbow-ipod-installer/docs/research/album-artists-2004-database.md) |
| Sixteen byte-verified hook sites for one album-artist implementation | [album-artists-hook-sites.md](../rainbow-ipod-installer/docs/research/album-artists-hook-sites.md) |
| What the installed Rockbox loader owns | [rockbox-coexistence.md](../rainbow-ipod-installer/docs/research/rockbox-coexistence.md) |
| Device facts, coordinates, and the read-only probe | [spike-4g-mono-device.md](../rainbow-ipod-installer/docs/spike-4g-mono-device.md) |

Established gaps, all of them in the way of planning: the menus, settings and strings mechanism on this
generation is unestablished, free run-time memory is unmeasured, and no modified image has ever been booted on
this hardware.

## Contents today

- [`tools/armv4t-spike/`](tools/armv4t-spike/) — an unproven ARMv4T compile-and-link spike. Read its README
  before trusting it. It shows how to assemble and link at an absolute address; it does not show code that runs.
