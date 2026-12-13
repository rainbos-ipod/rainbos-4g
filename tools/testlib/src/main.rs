use std::path::PathBuf;
use std::process::ExitCode;
use testlib::{library, mp4, DiskFormat, ImageOptions};

const USAGE: &str = "\
usage: testlib --tracks <n> --out <disk.img> [options]
       testlib m4b --hours <h> --rate <hz> --channels <1|2> [--mdhd-v1] --out <file.m4b>
       testlib cat <disk.img> <volume path>
       testlib export <disk.img> <folder>
       testlib rm <disk.img> <volume path>
       testlib jpeg --side <n> [--height <n>] [--sampling 420|444|grey] [--quality <q>] [--restart <n>]
                    [--noise <n>] [--progressive | --separate-scans] --out <file.jpg>
       testlib png --side <n> [--height <n>] [--colour grey|rgb|palette|grey-alpha|rgba] [--depth 8|16]
                   [--filter none|sub|up|average|paeth|cycle] [--deflate stored|fixed|dynamic] [--interlace]
                   [--noise <n>] --out <file.png>

Builds a raw iPod 4G disk image: MBR, an empty firmware partition, and a FAT32 volume with an iTunesDB of <n>
synthetic tracks, or with --format hfs an Apple partition map, an empty Apple_MDFW partition and an HFS+ volume.
Prints what the firmware should show. Output depends only on the options and RAINBOW_DISK_FORMAT.

  --tracks <n>          songs in the library
  --out <file>          where to write the image
  --seed <n>            names, lengths and ids come from this (default 1)
  --audio               give every song a 1-second silent MP3
  --tone <hz>           give every song a 1-second WAV sine of <hz> instead, 16-bit stereo 44.1 kHz at
                        half of full scale
  --left-only           with --tone, put the sine in the left channel only and leave the right silent
  --full-scale          with --tone, make the sine's peak full scale (0 dBFS) instead of half
  --volume <percent>    give every track a volume adjustment from -100 to 100, as iTunes' Volume slider in a
                        track's info sets it (default 0)
  --seconds <n>         make every song's audio <n> seconds long instead of 1
  --covers              with --audio, embed a generated front cover in the songs of every other album
  --late-album          add a 2-song album, Late Arrivals, after the others and at the end of Rainbow Test,
                        leaving the rest as without it: an album synced after a tool read the library
  --late-cover <file>   add a 2-song album, Late Cover <n>, after the others and at the start of Rainbow Test,
                        whose MP3s embed <file>, a JPEG or PNG, as the front cover; repeatable
  --late-cover-m4a <file>
                        the same with MP4 songs holding <file> in covr, which hold no audio and do not play
  --long-names          give the first artist, the first album and its first two songs names too wide for a
                        row, each starting with Aardvark so that it sorts first
  --podcasts            add two podcast shows of eight episodes after the other tracks, in a podcast section,
                        with descriptions: long HTML, short, none, and five long plain ones; the
                        long HTML one has four chapters
  --lyrics              add six songs, album Lyrics, after the others and first in Rainbow Test: five whose
                        files hold lyrics, USLT in ID3v2.3 and v2.4 MP3s in each text encoding with and
                        without unsynchronisation, and \u{a9}lyr in an AAC .m4a, and one MP3 with a tag and none
  --audiobooks          add the 21 long silent .m4b files (about 220 MB)
  --format fat32|hfs    MBR and FAT32 as a player Windows restored has, or an Apple partition map and HFS+ as one
                        a Mac restored has (default: RAINBOW_DISK_FORMAT, else fat32)
  --cluster-bytes <n>   FAT32 cluster size (default 4096; HFS+ always has 4096-byte blocks)
  --volume-mib <n>      make the volume at least <n> MiB (default: fitted to the content)
  --manifest <file>     also write the summary to <file>
  --db <file>           also write the iTunesDB on its own to <file>
  --add <path>=<file>   also put <file> on the volume at <path>, such as RainbOS/hello.txt
  --itunesdb <file>     put <file> on the volume as the iTunesDB in place of the generated one, such as a copy
                        of a player's; the manifest still describes the generated library

The m4b form writes one audiobook file on its own, for checking with a decoder. The cat form prints a file from
a disk image's volume, such as one the firmware wrote to in the emulator; names match without regard to case.
The export form copies every file on the volume into a folder, as a mounted player would show them.
The rm form deletes a file from a disk image's volume in place, as a host with the player mounted would.
cat, export and rm read either format, whatever RAINBOW_DISK_FORMAT says.
The jpeg form writes a generated picture as a JPEG: <side> wide and <height> high (default <side>), YCbCr at
4:2:0 by default, quality 80, baseline, with a restart marker every <n> MCUs if asked, and grain of up to <n>
levels either way in each pixel, which makes the file about as large as a photograph's.
The png form writes the same picture as a PNG: RGB at 8 bits by default, or grey, a 256-colour palette, grey with
alpha or RGBA, at 8 or 16 bits; each row with the five filters in turn unless one is named; dynamic-Huffman
deflate unless stored or fixed is named; Adam7-interlaced if asked.";

fn num(s: &str) -> Result<u64, String> {
    let r = match s.strip_prefix("0x") {
        Some(h) => u64::from_str_radix(h, 16),
        None => s.replace('_', "").parse(),
    };
    r.map_err(|_| format!("not a number: {s}"))
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("m4b") => return m4b(&args[1..]),
        Some("cat") => return cat(&args[1..]),
        Some("export") => return export(&args[1..]),
        Some("rm") => return rm(&args[1..]),
        Some("jpeg") => return jpeg(&args[1..]),
        Some("png") => return png(&args[1..]),
        _ => {}
    }
    let mut opts = ImageOptions {
        library: library::Options { tracks: 0, seed: 1, audio: false, audiobooks: false, tone_hz: None, tone_left_only: false, tone_full_scale: false, volume: 0, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false },
        cluster_bytes: 4096,
        volume_mib: 0,
        files: Vec::new(),
        database: None,
        format: DiskFormat::from_env()?,
    };
    let (mut out, mut manifest, mut db, mut tracks) = (None, None, None, None);
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().cloned().ok_or(format!("{a} needs a value"));
        match a.as_str() {
            "--tracks" => tracks = Some(num(&val()?)? as usize),
            "--out" => out = Some(PathBuf::from(val()?)),
            "--seed" => opts.library.seed = num(&val()?)?,
            "--audio" => opts.library.audio = true,
            "--tone" => {
                let hz = num(&val()?)? as u32;
                if !(1..22050).contains(&hz) {
                    return Err("--tone takes a frequency from 1 to 22049 Hz".into());
                }
                opts.library.tone_hz = Some(hz);
            }
            "--left-only" => opts.library.tone_left_only = true,
            "--full-scale" => opts.library.tone_full_scale = true,
            "--volume" => {
                let v = val()?;
                let percent: i32 = v.parse().map_err(|_| format!("--volume takes a percent, not {v}"))?;
                if !(-100..=100).contains(&percent) {
                    return Err("--volume takes a percent from -100 to 100".into());
                }
                opts.library.volume = percent;
            }
            "--seconds" => opts.library.seconds = num(&val()?)? as u32,
            "--covers" => opts.library.covers = true,
            "--late-album" => opts.library.late_album = true,
            "--long-names" => opts.library.long_names = true,
            "--podcasts" => opts.library.podcasts = true,
            "--lyrics" => opts.library.lyrics = true,
            "--late-cover" | "--late-cover-m4a" => {
                let file = val()?;
                let picture = std::fs::read(&file).map_err(|e| format!("{file}: {e}"))?;
                opts.library.late_covers.push(library::LateCover { picture, m4a: a == "--late-cover-m4a" });
            }
            "--audiobooks" => opts.library.audiobooks = true,
            "--format" => opts.format = DiskFormat::from_name(&val()?)?,
            "--cluster-bytes" => opts.cluster_bytes = num(&val()?)? as u32,
            "--volume-mib" => opts.volume_mib = num(&val()?)?,
            "--manifest" => manifest = Some(PathBuf::from(val()?)),
            "--db" => db = Some(PathBuf::from(val()?)),
            "--itunesdb" => {
                let file = val()?;
                opts.database = Some(std::fs::read(&file).map_err(|e| format!("{file}: {e}"))?);
            }
            "--add" => {
                let v = val()?;
                let (path, file) = v.split_once('=').ok_or(format!("--add takes <path>=<file>, not {v}"))?;
                let bytes = std::fs::read(file).map_err(|e| format!("{file}: {e}"))?;
                opts.files.push((path.to_string(), bytes));
            }
            "-h" | "--help" => return Err(String::new()),
            _ => return Err(format!("unknown option {a}")),
        }
    }
    opts.library.tracks = tracks.ok_or("--tracks is required")?;
    if opts.library.covers && (!opts.library.audio || opts.library.tone_hz.is_some()) {
        return Err("--covers needs --audio, and MP3s rather than --tone".into());
    }
    if opts.library.tone_left_only && opts.library.tone_hz.is_none() {
        return Err("--left-only needs --tone".into());
    }
    if opts.library.tone_full_scale && opts.library.tone_hz.is_none() {
        return Err("--full-scale needs --tone".into());
    }
    let out = out.ok_or("--out is required")?;
    if !opts.cluster_bytes.is_power_of_two() || !(512..=65536).contains(&opts.cluster_bytes) {
        return Err("--cluster-bytes must be a power of two from 512 to 65536".into());
    }
    let built = testlib::write(&opts, &out).map_err(|e| format!("{}: {e}", out.display()))?;
    let text = built.library.manifest();
    print!("{text}");
    let kind = match opts.format {
        DiskFormat::Fat32 => "FAT32",
        DiskFormat::Hfs => "HFS+",
    };
    println!("image: {} ({} MiB {kind} volume)", out.display(), built.volume.len() >> 20);
    if let Some(m) = manifest {
        std::fs::write(&m, &text).map_err(|e| format!("{}: {e}", m.display()))?;
    }
    if let Some(d) = db {
        std::fs::write(&d, &built.database).map_err(|e| format!("{}: {e}", d.display()))?;
    }
    Ok(())
}

fn cat(args: &[String]) -> Result<(), String> {
    use std::io::Write;
    let [img, path] = args else { return Err("cat takes a disk image and a volume path".into()) };
    let disk = std::fs::read(img).map_err(|e| format!("{img}: {e}"))?;
    let bytes = testlib::read_file(&disk, path)?;
    std::io::stdout().write_all(&bytes).map_err(|e| e.to_string())
}

fn jpeg(args: &[String]) -> Result<(), String> {
    use testlib::jpeg::{encode, picture, Options, Sampling};
    let mut o = Options::default();
    let (mut side, mut height, mut out, mut noise) = (None, None, None, 0);
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().cloned().ok_or(format!("{a} needs a value"));
        match a.as_str() {
            "--side" => side = Some(num(&val()?)? as usize),
            "--height" => height = Some(num(&val()?)? as usize),
            "--sampling" => {
                o.sampling = match val()?.as_str() {
                    "420" => Sampling::S420,
                    "444" => Sampling::S444,
                    "grey" => Sampling::Grey,
                    v => return Err(format!("--sampling takes 420, 444 or grey, not {v}")),
                }
            }
            "--quality" => o.quality = num(&val()?)? as u32,
            "--restart" => o.restart = num(&val()?)? as u16,
            "--noise" => noise = num(&val()?)? as u32,
            "--progressive" => o.progressive = true,
            "--separate-scans" => o.separate_scans = true,
            "--out" => out = Some(PathBuf::from(val()?)),
            _ => return Err(format!("unknown option {a}")),
        }
    }
    o.width = side.ok_or("--side is required")?;
    o.height = height.unwrap_or(o.width);
    if o.width == 0 || o.height == 0 || o.width > 65535 || o.height > 65535 {
        return Err("sides run from 1 to 65535".into());
    }
    let out = out.ok_or("--out is required")?;
    let bytes = encode(&picture(o.width, o.height, noise), &o);
    std::fs::write(&out, &bytes).map_err(|e| format!("{}: {e}", out.display()))?;
    println!("{} x {} JPEG, {} bytes: {}", o.width, o.height, bytes.len(), out.display());
    Ok(())
}

fn png(args: &[String]) -> Result<(), String> {
    use testlib::png_cover::{encode, Colour, Deflate, Filter, Options};
    let mut o = Options::default();
    let (mut side, mut height, mut out) = (None, None, None);
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().cloned().ok_or(format!("{a} needs a value"));
        match a.as_str() {
            "--side" => side = Some(num(&val()?)? as usize),
            "--height" => height = Some(num(&val()?)? as usize),
            "--colour" => {
                o.colour = match val()?.as_str() {
                    "grey" => Colour::Grey,
                    "rgb" => Colour::Rgb,
                    "palette" => Colour::Palette,
                    "grey-alpha" => Colour::GreyAlpha,
                    "rgba" => Colour::Rgba,
                    v => return Err(format!("--colour takes grey, rgb, palette, grey-alpha or rgba, not {v}")),
                }
            }
            "--depth" => o.depth = num(&val()?)? as u8,
            "--filter" => {
                o.filter = match val()?.as_str() {
                    "none" => Filter::None,
                    "sub" => Filter::Sub,
                    "up" => Filter::Up,
                    "average" => Filter::Average,
                    "paeth" => Filter::Paeth,
                    "cycle" => Filter::Cycle,
                    v => return Err(format!("--filter takes none, sub, up, average, paeth or cycle, not {v}")),
                }
            }
            "--deflate" => {
                o.deflate = match val()?.as_str() {
                    "stored" => Deflate::Stored,
                    "fixed" => Deflate::Fixed,
                    "dynamic" => Deflate::Dynamic,
                    v => return Err(format!("--deflate takes stored, fixed or dynamic, not {v}")),
                }
            }
            "--interlace" => o.interlace = true,
            "--noise" => o.noise = num(&val()?)? as u32,
            "--out" => out = Some(PathBuf::from(val()?)),
            _ => return Err(format!("unknown option {a}")),
        }
    }
    o.width = side.ok_or("--side is required")?;
    o.height = height.unwrap_or(o.width);
    if o.width == 0 || o.height == 0 || o.width > 65535 || o.height > 65535 {
        return Err("sides run from 1 to 65535".into());
    }
    if !(o.depth == 8 || (o.depth == 16 && o.colour != Colour::Palette)) {
        return Err("--depth is 8, or 16 for a colour type other than palette".into());
    }
    let out = out.ok_or("--out is required")?;
    let bytes = encode(&o);
    std::fs::write(&out, &bytes).map_err(|e| format!("{}: {e}", out.display()))?;
    println!("{} x {} PNG, {} bytes: {}", o.width, o.height, bytes.len(), out.display());
    Ok(())
}

fn export(args: &[String]) -> Result<(), String> {
    let [img, out] = args else { return Err("export takes a disk image and a folder".into()) };
    let disk = std::fs::read(img).map_err(|e| format!("{img}: {e}"))?;
    let n = testlib::export(&disk, std::path::Path::new(out))?;
    println!("exported {n} files to {out}");
    Ok(())
}

fn rm(args: &[String]) -> Result<(), String> {
    use std::io::{Seek, SeekFrom, Write};
    let [img, path] = args else { return Err("rm takes a disk image and a volume path".into()) };
    let before = std::fs::read(img).map_err(|e| format!("{img}: {e}"))?;
    let mut disk = before.clone();
    testlib::remove_file(&mut disk, path)?;
    // Write back only what changed, so a sparse image stays sparse.
    let mut f = std::fs::OpenOptions::new().write(true).open(img).map_err(|e| format!("{img}: {e}"))?;
    const BLOCK: usize = 64 * 1024;
    for (i, (new, old)) in disk.chunks(BLOCK).zip(before.chunks(BLOCK)).enumerate() {
        if new != old {
            f.seek(SeekFrom::Start((i * BLOCK) as u64)).and_then(|_| f.write_all(new)).map_err(|e| format!("{img}: {e}"))?;
        }
    }
    Ok(())
}

fn m4b(args: &[String]) -> Result<(), String> {
    let mut book = mp4::Book { hours: 0, seconds: 0, sample_rate: 44100, channels: 2, mdhd_v1: false };
    let mut out = None;
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().cloned().ok_or(format!("{a} needs a value"));
        match a.as_str() {
            "--hours" => book.hours = num(&val()?)? as u32,
            "--rate" => book.sample_rate = num(&val()?)? as u32,
            "--channels" => book.channels = num(&val()?)? as u16,
            "--mdhd-v1" => book.mdhd_v1 = true,
            "--out" => out = Some(PathBuf::from(val()?)),
            _ => return Err(format!("unknown option {a}")),
        }
    }
    let out = out.ok_or("--out is required")?;
    if book.hours == 0 || ![44100, 22050].contains(&book.sample_rate) || !(1..=2).contains(&book.channels) {
        return Err("need --hours above 0, --rate 44100 or 22050, --channels 1 or 2".into());
    }
    let mut f = std::io::BufWriter::new(std::fs::File::create(&out).map_err(|e| e.to_string())?);
    book.write_to(&mut f).map_err(|e| e.to_string())?;
    println!("{}: mdhd v{}, {} samples, {} bytes", out.display(), book.mdhd_version(), book.samples(), book.len());
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) if e.is_empty() => {
            println!("{USAGE}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("testlib: {e}\n\n{USAGE}");
            ExitCode::FAILURE
        }
    }
}
