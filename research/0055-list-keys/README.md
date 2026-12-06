# 0055 list keys

The research extension behind
[the list key-code findings](../../../rainbow-ipod-installer/docs/research/list-key-codes.md), ticket 0055. It logs
which handler Apple's screen controller runs for each key on an extension list and on Apple's own screens. It is not
part of the core and not a shipped extension.

| File | What it is |
|---|---|
| `keys.c` | the extension: Keys, the last Music item, opens a four-row list through the core, binds a logger to every phase of the five button codes except Select's and Menu's release, sets a logger as the list's `0x7a` handler, and hooks three research sites |
| `extension.json` | its manifest, naming the sites `k_seen`, `k_action` and `k_push` |
| `run.py` | builds the core as committed, the extension with the three sites added for this build only, and the disk; runs the scripts and prints a summary |

The sites are not in `sdk/apple.ld`, which is for hooks extensions ship with: `run.py` adds them to
`core/build_ext.py`'s table for its own build. The hooks write to a mailbox of six words in fast RAM at
`0x40000588`, which the core's fast EQ leaves unused, and the scripts' probes read it where Apple's dispatcher and push
go on after each hook.

Nothing built is committed: `run.py` writes under `build/research-0055`, which git ignores. Nothing in this folder
holds Apple's bytes.

## Run

Needs what `core/test_e2e.py` needs, found the same way by `core/paths.py`. Use a fixed emulator binary:

```sh
RAINBOW_EMU=~/ipod-research/bin/rainbow-emu-f1 python3 research/0055-list-keys/run.py [run ...]
```

With no arguments it boots all seven runs at once, about 20 s, on one 20-song disk of 30 s silent MP3s (about
10 MB). Each run's summary lists, under each step's label, one line per key event, with its phase, code and type,
the handler bound to it, and which logger ran, and one line per push with the handler it ran from the screen
below. From `leave`:

```text
== Music: hold play
  (0, 0x10) kDwn -> handler 0x4002 (function 0x1000) ran logger 0
  (2, 0x10) kHld -> handler 0x400a (function 0x1002) ran logger 2
  (3, 0x10) kUp  -> handler 0x1e72 (function 0x79c)
  push: runs the top node's +0x14 = 0x1e7a (function 0x79e)
```

The extension's functions are `0x1000` to `0x1003`, the loggers for phases 0 to 3, `0x1004`, its `0x7a` logger, and
`0x1005`, Keys' action. The core's list functions are `0x1040` on.
