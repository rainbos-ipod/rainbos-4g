# testlib

Builds raw iPod 4G disk images that hold a synthetic music library of any size, for stock RetailOS 3.1.1 in
[rainbow-emu](https://github.com/rainbos-ipod/rainbow-emu) and on the player through a card reader.

Everything in an image is generated: the partition table, the FAT32 or HFS+ volume, the iTunesDB and the audio. No
Apple bytes go in or come out, and the same options always produce the same bytes.

## Use

```sh
cargo build --release
target/release/testlib --tracks 5000 --out lib5000.img
target/release/testlib --tracks 100 --audio --audiobooks --out books.img --manifest books.txt
target/release/testlib --tracks 100 --tone 441 --out tone441.img
target/release/testlib --tracks 100 --audio --covers --out covers.img
target/release/testlib --tracks 10 --tone 100 --left-only --out left100.img
target/release/testlib m4b --hours 28 --rate 44100 --channels 2 --out B28H44S.m4b
target/release/testlib --tracks 100 --add RainbOS/hello.txt=hello.txt --out core.img
target/release/testlib cat after.img RainbOS/heap.txt
target/release/testlib export covers.img volume/
target/release/testlib rm after.img RainbOS/ext/custom-eq.rbx
target/release/testlib jpeg --side 1400 --noise 16 --restart 8 --out c1400.jpg
target/release/testlib png --side 300 --colour rgba --depth 16 --deflate fixed --out c300.png
target/release/testlib --tracks 100 --audio --late-cover c1400.jpg --late-cover-m4a c1400.jpg --out late.img
target/release/testlib --tracks 100 --audio --format hfs --out mac.img
RAINBOW_DISK_FORMAT=hfs target/release/testlib --tracks 100 --audio --out mac.img
```

`--add` puts any file on the volume at a path, creating its folders. `cat` prints a file from a disk image's
volume, matching names without regard to case, such as a file the firmware wrote in the emulator; it reads a FAT32
volume with the `fatfs` crate and an HFS+ one with the `fs-mac` crate. The core's end-to-end test uses both. `export` copies the whole volume into a
folder, as a mounted player shows it, so tools that read a player's volume can read an image's.

It prints a manifest of what the firmware should show: songs, artists, albums, genres, composers, and each
audiobook's sample count and `mdhd` version. `--help` lists every option.

A 50,000-track image takes about 0.2 s to build. Images are written sparse, so a 300 MB image with no audio takes
a few megabytes on disk.

## Disk formats

`--format fat32` (the default) lays the disk out like a player Windows restored, `--format hfs` like one a Mac
restored. Without `--format`, the variable `RAINBOW_DISK_FORMAT` (`fat32` or `hfs`) picks it, so every test suite
that builds its disks with testlib runs on either format unchanged:

```sh
RAINBOW_DISK_FORMAT=hfs python3 tools/regress.py
```

`cat`, `export` and `rm` work on either format, whatever the variable says, by looking at sector 0. `rm` deletes a
file from an image's volume in place, as a host with the player mounted would, for tests that remove a file the
firmware has seen.

## What an image holds

With `--format fat32` the disk is laid out like the development player's
([device facts](../../docs/research/spike-4g-mono-device.md)):

| Sectors | What |
|---|---|
| 0 | MBR. Entry 0 is type `0x00` at LBA 63 for 80,262 sectors; entry 1 is FAT32 (`0x0b`) at LBA 80,325 |
| 63 to 80,324 | The firmware partition, all zeros, for the installer's tooling to fill |
| 80,325 on | The FAT32 volume, 4 KiB clusters, sized to the content with room to spare and at least the FAT32 minimum |

The volume holds `iPod_Control/Music/F00` to `F49`, `iPod_Control/iTunes/iTunesDB` and an empty
`iPod_Control/Device`. `src/fat32.rs` writes it in one pass with every file contiguous, `.` and `..` first in
every directory, and a correct FSInfo free count. macOS's `fsck_msdos` passes it, and so does a volume the
firmware has written to.

With `--format hfs` it is laid out as a 4G mono a Mac restored should be
([Mac-formatted players](../../docs/research/hfs-formatted-players.md)), the layout 3.1.1 mounted in rainbow-emu:

| Sectors | What |
|---|---|
| 0 | Driver descriptor map, `ER`, 512-byte blocks |
| 1 to 3 | Partition map entries, `PM`: `Apple_partition_map` at 1 for 63 sectors, `Apple_MDFW` at 64 for 80,262 sectors, `Apple_HFS` at 80,326 |
| 64 to 80,325 | The firmware partition, all zeros |
| 80,326 on | The HFS+ volume, `RAINBOWTEST`, sized as the FAT32 volume is |

`src/hfsplus.rs` writes the volume in one pass, laid out as `hdiutil create -fs HFS+` lays one out: 4 KiB
allocation blocks, 4 KiB catalog and extents overflow nodes, an empty attributes file, no journal, the unmounted
bit set, and every file in one extent. The catalog is case-insensitive, keeps 1,024 free nodes for the firmware's
own files, and gets index nodes when it needs more than one leaf. Names must be ASCII. Dates are 2026-01-01.
macOS's `fsck_hfs -n -f` passes a 5,000-track volume, and a unit test checks a 400-track one with `fs-mac`'s
checker.

The database follows the layout the 3.1.1 importer reads, decoded from the stock image and noted at the top of
`src/itunesdb.rs`: version `0x0d`, 0xF4-byte track headers, UTF-16 strings, a master playlist, and one small
playlist. Album artist (kind 22) is present on about two albums in three and absent on the rest, so Album Artists
can test its fallback. Every seventh album is a compilation under "Various Artists", and artists named "The ..."
carry sort names (kinds 23 and 29). Artist and album names are unique, so the counts in the manifest are the
counts the firmware should show.

## Audio

Songs have no audio unless you pass `--audio`. With it, every song is the same 1-second silent MP3: MPEG-1
Layer III frames with zero side information, built without an encoder.

`--tone <hz>` gives every song a 1-second 16-bit stereo PCM WAV at 44.1 kHz instead: a sine of `<hz>` starting at
phase 0, the same in both channels, with a peak of 16,384 (half of full scale, -6.02 dBFS). The database marks
the tracks `WAV ` with the kind "WAV audio file". The samples are rounded from `f64::sin`, so the same frequency
gives the same bytes. rainbow-emu's `--wav` recording checks what the firmware plays from it: stock 3.1.1 plays
the samples unchanged, but stops each track 1,152 frames short of its end and leaves silence between tracks.

`--left-only` with `--tone` puts the same sine in the left channel only and leaves the right silent, for checking
what moves sound between channels, such as crossfeed.

`--full-scale` with `--tone` makes the sine's peak 32,767, full scale (0 dBFS), instead of half, for measuring the
loudest output, such as under a volume limit.

`--volume <percent>` gives every track a volume adjustment from -100 to 100, as iTunes' Volume slider in a track's
info sets it: `mhit +0x40`, a signed word of -255 to 255, the percent of 255 rounded half away from 0 (+100% is 255,
-50% is -128). 3.1.1's importer copies it to the track record's `+0x7c` (`0xb69bc`), and the volume path multiplies
the level by `1 + adjustment / 255` (`0x43dd0`), so +100% doubles the level and -50% about halves it. The manifest
names it. The volume-limit extension's test uses +100% and -50%.

`--seconds <n>` makes every song's audio, silent MP3 or tone, `<n>` seconds long instead of 1, for tests that act
while a song plays. At 128 kb/s a silent MP3 is 16 KB a second, and rainbow-emu plays only what Apple's read-ahead
cache holds, about 24.9 MB from the playing song on; the up-next extension's test uses 20 songs of 70 s.

`--covers`, with `--audio`, embeds a generated front cover in the songs of every other album, the first, third
and so on, as iTunes embeds artwork: an ID3v2.3 tag in front of the MP3 holding one `APIC` frame, a 64 x 64
greyscale PNG (`src/cover.rs`). Each cover is a black border around a 4 x 4 grid of white, light grey, dark grey
and black cells picked from the album's number, so every album's cover is its own. The manifest counts the albums
with covers. The album-art extension's test uses it.

`--late-album` adds a two-song album, "Late Arrivals" by "Rainbow Test Late", with no cover, after the `--tracks`
songs and at the end of the Rainbow Test playlist. Every other track, name and file is as it is without the option,
so an image with it holds the same library plus one album synced since: what a tool that read the library before
the sync, such as the installer's album art converter, has not seen. The album-art extension's test uses it.

`--long-names` renames the first artist "Aardvark and the Unreasonably Long Band Name", the first album "Aardvark
Anthology of Unreasonably Long Album Names", and that album's first two songs "Aardvark Overture in the Key of
Several Long Winding Roads" and "Aardvark Reprise Which Also Goes On Far Too Long to Fit". Each is too wide for a
row and sorts first. Everything else is as it is without the option. The long-names extension's test uses it.

`--podcasts` adds two podcast shows after the other tracks, as iTunes 4.9 writes them: a podcast section (`mhsd` type
3) before the plain one, holding the playlists and a podcast playlist (`mhyp +0x2a` set) whose items group each
show's episodes under a show item, and each episode's description as a kind 14 string. "Rainbow Cast" has Long
Description, whose description is HTML with paragraphs, a line break, bold, a link, entities and an address too wide
for a row, Short Description, and No Description, with none; "Second Show" has five episodes with 4,000-character
plain descriptions, so that what descriptions take in the heap shows. Long Description also has a chapter list
(kind 17) as iTunes writes one, "Opening", "The Story", "Listener Mail" and "Closing", each a quarter of the episode.
Episodes are songs by "Rainbow Test Podcasts" with the genre Podcast and the song audio, marked as iTunes marks
episodes: the podcast flag at `mhit +0xa7`, skip when shuffling, remember the position, a release date of 1 January
2026 at `+0x8c` and media type 4; they are not in Rainbow Test. The podcast flag is what makes stock 3.1.1 play an
episode on its podcast Now Playing, which shows the chapter's title above the bar at the first Select and the show
notes (title, release date, length and description) at the second, as the player does with iTunes' episodes.
Everything else is as it is without the option. 3.1.1's reading of these is in
[podcasts on 3.1.1](../../docs/research/podcasts-on-3-1-1.md), and
`tools/test_testlib_podcasts.py` checks those screens on stock 3.1.1.

`--lyrics` adds six songs, album "Lyrics" by "Rainbow Test Lyrics", after every other track and first in Rainbow Test,
each with a file of its own holding lyrics as taggers write them: "Short Lyrics", ID3v2.3 `USLT` in Latin-1 with
accents and CR LF line ends; "Long Lyrics", ID3v2.4 `USLT` in UTF-8, 300 numbered lines (about 10 KB) after a cover in
`APIC`; "UTF-16 Lyrics", ID3v2.3 with the whole tag unsynchronised and an extended header, `USLT` in UTF-16 with a byte
order mark and a descriptor, CR line ends; "UTF-16BE Lyrics", ID3v2.4 with the `USLT` frame alone unsynchronised and
a data length indicator; "AAC Lyrics", a silent AAC `.m4a` with `©lyr` under `moov/udta/meta/ilst` in UTF-8, as iTunes
writes it; and "No Lyrics", an ID3v2.3 MP3 with a title and a cover and no `USLT`. Each is as long as `--seconds`
says. Everything else is as it is without the option. `src/lyrics.rs` builds them; the Lyrics extension's test uses
them.

`--itunesdb <file>` puts the file on the volume as `iPod_Control/iTunes/iTunesDB` in place of the generated one,
such as a copy of a player's database, kept outside the repository; the songs' files are still the generated ones.

`--late-cover <file>` adds another two-song album by "Rainbow Test Late" each time it is given, "Late Cover 1",
"Late Cover 2" and so on, whose MP3s embed the picture file, JPEG or PNG, as the front cover in an ID3v2.3 `APIC`
frame typed by its first bytes. `--late-cover-m4a <file>` does the same with MP4 songs that hold the picture in
`moov/udta/meta/ilst/covr/data` and nothing else: they have no track and no audio and do not play, and the database
still calls them MP3s. Their songs open the Rainbow Test playlist, in the order given, so a test reaches them
first; without them the playlist is as before. Update Album Art's test uses them.

`jpeg` writes a generated picture as a JPEG, written from ITU-T T.81 in `src/jpeg.rs`: a gradient, a dark disc, a
light square, a band of colours and stripes, `--side` wide and `--height` high. It is YCbCr at 4:2:0 by default,
`--sampling 444` or `grey` otherwise, quality 80 with the example tables of Annex K, baseline with one interleaved
scan, `--separate-scans` for one scan a component, or `--progressive` for spectral selection: a DC scan, then one
scan of the rest for each component. `--restart <n>` puts a restart marker every n MCUs, and `--noise <n>` adds grain
of up to n levels to each pixel from a fixed seed, which makes the file as large as a photograph's: a 300-pixel
cover with `--noise 48` is 40 KB and a 1,400-pixel one with `--noise 16` 453 KB, close to the 42 KB and
460 KB of real cover photographs of those sizes. The image crate's decoder reads every kind back to the picture, in the crate's tests, except one scan a
component, which it gets wrong and macOS's decoder reads.

`png` writes the same picture as a PNG, in `src/png_cover.rs`: RGB at 8 bits by default, or `--colour grey`,
`palette` (256 colours, 3 bits of red, 3 of green, 2 of blue), `grey-alpha` or `rgba`, at `--depth 8` or `16`. Alpha
is a pattern, and the low byte of a 16-bit sample another, so a reader that mixes them up shows it. Each row takes
the five filters in turn from none, or `--filter none|sub|up|average|paeth` for all of them. The image data is
dynamic-Huffman deflate by default, or `--deflate stored` or `fixed`, through `miniz_oxide` at level 6, whose
header declares a 32 KiB window as zlib's does (256 bytes for stored blocks, which need none), and is split across two IDAT chunks after a `tEXt` chunk. `--interlace` writes
Adam7. `--noise` is `jpeg`'s grain: a 300-pixel RGB cover with `--noise 48` is 194 KB. The `png` crate reads every
kind back to the samples it was made from, in the crate's tests.

`--audiobooks` adds 21 long `.m4b` files of silent AAC-LC, built bit by bit: 4, 12, 14, 26 and 28 hours, each at
44.1 and 22.05 kHz, mono and stereo, plus a 4-hour stereo file with a version 1 `mdhd`. The media timescale is the
sample rate, as iTunes writes it, so a 28-hour file at 44.1 kHz has more samples than 32 bits can count and
gets a version 1 header. Every frame is identical, so the sample-size table is one value and the set is about
220 MB. ffmpeg decodes all of it as silence at the stated length and seeks to hour 27 of the 28-hour file. These
files are for measuring the length limit in
[the audiobook findings](../../docs/research/mp4-audiobook-length.md).

The tracks carry iTunes' audiobook markings (type `M4B `, skip when shuffling, remember position), but 3.1.1 reads
only the last two. Whether its Audiobooks menu lists them is not yet checked.

## Checked against stock 3.1.1

In rainbow-emu, counting the importer's `mhit` read (`0xb68c0`) and track accept (`0xb6930`) with
`examples/pc_count.rs`: 3.1.1 opens the database once at boot and accepts every record of the 100-track,
5,000-track and 100-plus-21-audiobook images, skipping none. The import happens while the first-boot Language
menu waits for input. Import time per track grows with the library size.
