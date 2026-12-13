//! testlib: iPod 4G disk images with a synthetic music library of any size, for stock RetailOS 3.1.1 in the
//! emulator and on the player through a card reader. Everything is generated; no Apple bytes go in or come out.

pub mod aac;
pub mod cover;
pub mod disk;
pub mod fat32;
pub mod hfsplus;
pub mod itunesdb;
pub mod jpeg;
pub mod library;
pub mod lyrics;
pub mod mp3;
pub mod mp4;
pub mod png_cover;
pub mod rng;
pub mod wav;

pub use disk::DiskFormat;
use disk_core::filesystem::Filesystem;
use std::io;
use std::path::Path;

pub struct ImageOptions {
    pub library: library::Options,
    pub cluster_bytes: u32,
    /// Make the volume at least this many MiB; by default it is fitted to the content.
    pub volume_mib: u64,
    /// Extra files, each a volume path with `/` between folders and its content.
    pub files: Vec<(String, Vec<u8>)>,
    /// An iTunesDB to put on the volume in place of the generated one, such as a copy of a player's.
    pub database: Option<Vec<u8>>,
    /// MBR and FAT32, or an Apple partition map and HFS+.
    pub format: DiskFormat,
}

pub struct Built {
    pub library: library::Library,
    pub database: Vec<u8>,
    pub volume: Vec<u8>,
}

pub fn build(opts: &ImageOptions) -> Built {
    let library = library::build(&opts.library);
    let database = opts.database.clone().unwrap_or_else(|| itunesdb::build(&library));
    let volume =
        disk::build_volume_as(opts.format, &library, &database, &opts.files, opts.cluster_bytes, opts.volume_mib << 20);
    Built { library, database, volume }
}

pub fn write(opts: &ImageOptions, out: &Path) -> io::Result<Built> {
    let built = build(opts);
    disk::write_image_as(out, opts.format, &built.volume)?;
    Ok(built)
}

/// Reads a file out of a disk image's volume, MBR entry 1's FAT32 or the Apple map's HFS+, by its volume path.
/// Names match without regard to case, as on the player. The volume may be one the firmware has written to.
pub fn read_file(disk: &[u8], path: &str) -> Result<Vec<u8>, String> {
    match volume(disk)? {
        Volume::Fat(fs) => {
            use std::io::Read;
            let mut out = Vec::new();
            fs.root_dir()
                .open_file(path)
                .and_then(|mut f| f.read_to_end(&mut out))
                .map_err(|e| format!("{path}: {e}"))?;
            Ok(out)
        }
        Volume::Hfs(mut fs) => {
            let mut entry = fs.root().map_err(|e| e.to_string())?;
            for part in path.split('/').filter(|p| !p.is_empty()) {
                let found = fs.list_directory(&entry).ok().and_then(|kids| {
                    kids.into_iter().find(|k| k.name.eq_ignore_ascii_case(part))
                });
                entry = found.ok_or_else(|| format!("{path}: not found"))?;
            }
            if !entry.is_file() {
                return Err(format!("{path}: not a file"));
            }
            fs.read_file(&entry, usize::MAX).map_err(|e| format!("{path}: {e}"))
        }
    }
}

type HfsVolume = fs_mac::hfsplus::HfsPlusFilesystem<io::Cursor<Vec<u8>>>;

enum Volume {
    Fat(fatfs::FileSystem<io::Cursor<Vec<u8>>>),
    Hfs(HfsVolume),
}

/// The disk's music volume: the `Apple_HFS` partition when sector 0 starts an Apple partition map, else MBR
/// entry 1.
fn volume(disk: &[u8]) -> Result<Volume, String> {
    let part = disk[volume_range(disk)?].to_vec();
    if disk.starts_with(b"ER") {
        let size = part.len() as u64;
        return fs_mac::hfsplus::HfsPlusFilesystem::open_sized(io::Cursor::new(part), 0, Some(size))
            .map(Volume::Hfs)
            .map_err(|e| format!("Apple_HFS is not an HFS+ volume: {e}"));
    }
    fatfs::FileSystem::new(io::Cursor::new(part), fatfs::FsOptions::new())
        .map(Volume::Fat)
        .map_err(|e| format!("MBR entry 1 is not a FAT volume: {e}"))
}

/// The byte range of the disk's music volume: the `Apple_HFS` partition, or MBR entry 1.
fn volume_range(disk: &[u8]) -> Result<std::ops::Range<usize>, String> {
    let (start, count) = if disk.starts_with(b"ER") {
        let be32 = |b: &[u8], at: usize| u32::from_be_bytes(b[at..at + 4].try_into().unwrap()) as usize;
        let entries = disk.get(512..1024).filter(|e| e.starts_with(b"PM")).map(|e| be32(e, 4));
        let entries = entries.ok_or("an empty Apple partition map")?;
        let mut found = None;
        for i in 1..=entries {
            let e = disk.get(i * 512..(i + 1) * 512).filter(|e| e.starts_with(b"PM")).ok_or("a short Apple partition map")?;
            if e[48..].starts_with(b"Apple_HFS\0") {
                found = Some((be32(e, 8) * 512, be32(e, 12) * 512));
                break;
            }
        }
        found.ok_or("the Apple partition map has no Apple_HFS partition")?
    } else {
        let entry = disk.get(0x1ce..0x1de).ok_or("the disk has no master boot record")?;
        let start = u32::from_le_bytes(entry[8..12].try_into().unwrap()) as usize * 512;
        (start, u32::from_le_bytes(entry[12..16].try_into().unwrap()) as usize * 512)
    };
    if start + count > disk.len() {
        return Err("the volume runs past the end of the disk".into());
    }
    Ok(start..start + count)
}

/// Deletes a file from a disk image's volume by its volume path, as a host with the volume mounted would, freeing
/// its blocks. Names match without regard to case.
pub fn remove_file(disk: &mut [u8], path: &str) -> Result<(), String> {
    let range = volume_range(disk)?;
    let hfs = disk.starts_with(b"ER");
    let part = &mut disk[range];
    if !hfs {
        let fs = fatfs::FileSystem::new(io::Cursor::new(part), fatfs::FsOptions::new())
            .map_err(|e| format!("MBR entry 1 is not a FAT volume: {e}"))?;
        fs.root_dir().remove(path).map_err(|e| format!("{path}: {e}"))?;
        return fs.unmount().map_err(|e| e.to_string());
    }
    use disk_core::filesystem::EditableFilesystem;
    let size = part.len() as u64;
    let mut fs = fs_mac::hfsplus::HfsPlusFilesystem::open_sized(io::Cursor::new(part), 0, Some(size))
        .map_err(|e| format!("Apple_HFS is not an HFS+ volume: {e}"))?;
    fs.prepare_for_edit().map_err(|e| e.to_string())?;
    let mut parent = fs.root().map_err(|e| e.to_string())?;
    let parts: Vec<&str> = path.split('/').filter(|p| !p.is_empty()).collect();
    let mut entry = parent.clone();
    for (i, part) in parts.iter().enumerate() {
        let found = fs.list_directory(&entry).ok().and_then(|kids| kids.into_iter().find(|k| k.name.eq_ignore_ascii_case(part)));
        let found = found.ok_or_else(|| format!("{path}: not found"))?;
        if i + 1 < parts.len() {
            entry = found;
        } else {
            parent = entry.clone();
            entry = found;
        }
    }
    if !entry.is_file() {
        return Err(format!("{path}: not a file"));
    }
    fs.delete_entry(&parent, &entry).map_err(|e| format!("{path}: {e}"))?;
    fs.sync_metadata().map_err(|e| e.to_string())
}

/// Copies every file and folder on a disk image's volume into `out`, creating it, as a mounted player would show
/// them. Returns the number of files.
pub fn export(disk: &[u8], out: &Path) -> Result<usize, String> {
    fn walk(dir: &fatfs::Dir<'_, io::Cursor<Vec<u8>>>, out: &Path) -> Result<usize, String> {
        use std::io::Read;
        std::fs::create_dir_all(out).map_err(|e| format!("{}: {e}", out.display()))?;
        let mut n = 0;
        for e in dir.iter() {
            let e = e.map_err(|e| e.to_string())?;
            let name = e.file_name();
            if name == "." || name == ".." {
                continue;
            }
            let path = out.join(&name);
            if e.is_dir() {
                n += walk(&e.to_dir(), &path)?;
            } else {
                let mut bytes = Vec::new();
                e.to_file().read_to_end(&mut bytes).map_err(|e| format!("{name}: {e}"))?;
                std::fs::write(&path, bytes).map_err(|e| format!("{}: {e}", path.display()))?;
                n += 1;
            }
        }
        Ok(n)
    }
    fn walk_hfs(fs: &mut HfsVolume, dir: &disk_core::entry::FileEntry, out: &Path) -> Result<usize, String> {
        std::fs::create_dir_all(out).map_err(|e| format!("{}: {e}", out.display()))?;
        let mut n = 0;
        for e in fs.list_directory(dir).map_err(|e| e.to_string())? {
            let path = out.join(&e.name);
            if e.is_directory() {
                n += walk_hfs(fs, &e, &path)?;
            } else if e.is_file() {
                let bytes = fs.read_file(&e, usize::MAX).map_err(|err| format!("{}: {err}", e.name))?;
                std::fs::write(&path, bytes).map_err(|e| format!("{}: {e}", path.display()))?;
                n += 1;
            }
        }
        Ok(n)
    }
    match volume(disk)? {
        Volume::Fat(fs) => walk(&fs.root_dir(), out),
        Volume::Hfs(mut fs) => {
            let root = fs.root().map_err(|e| e.to_string())?;
            walk_hfs(&mut fs, &root, out)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_options_build_the_same_volume() {
        let opts = ImageOptions {
            library: library::Options { tracks: 200, seed: 3, audio: true, audiobooks: false, tone_hz: None, tone_left_only: false, tone_full_scale: false, volume: 0, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
            database: None,
            format: DiskFormat::Fat32,
        };
        assert!(build(&opts).volume == build(&opts).volume);
    }

    #[test]
    fn an_added_file_reads_back_out_of_the_disk_by_its_volume_path() {
        let opts = ImageOptions {
            library: library::Options { tracks: 5, seed: 1, audio: false, audiobooks: false, tone_hz: None, tone_left_only: false, tone_full_scale: false, volume: 0, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: vec![("RainbOS/hello.txt".into(), b"hello, player\n".to_vec())],
            database: None,
            format: DiskFormat::Fat32,
        };
        let disk = disk::image(&build(&opts).volume);
        assert_eq!(read_file(&disk, "RainbOS/hello.txt").unwrap(), b"hello, player\n");
        assert_eq!(read_file(&disk, "rainbos/HELLO.TXT").unwrap(), b"hello, player\n");
        assert!(read_file(&disk, "RainbOS/heap.txt").unwrap_err().contains("RainbOS/heap.txt"));
    }

    #[test]
    fn rm_deletes_a_file_from_either_format_and_leaves_the_rest() {
        for format in [DiskFormat::Fat32, DiskFormat::Hfs] {
            let opts = ImageOptions {
                library: library::Options { tracks: 5, seed: 1, ..library::Options::default() },
                cluster_bytes: 4096,
                volume_mib: 0,
                files: vec![("RainbOS/ext/custom-eq.rbx".into(), b"rbx".to_vec()), ("RainbOS/ext/hold-menu.rbx".into(), b"hm".to_vec())],
                database: None,
                format,
            };
            let mut disk = disk::image_as(format, &build(&opts).volume);
            remove_file(&mut disk, "rainbos/ext/CUSTOM-EQ.RBX").unwrap();
            assert!(read_file(&disk, "RainbOS/ext/custom-eq.rbx").is_err(), "{format:?}");
            assert_eq!(read_file(&disk, "RainbOS/ext/hold-menu.rbx").unwrap(), b"hm", "{format:?}");
            assert!(remove_file(&mut disk, "RainbOS/ext/custom-eq.rbx").is_err(), "{format:?}");
        }
    }

    #[test]
    fn export_copies_the_whole_volume_into_a_folder() {
        let opts = ImageOptions {
            library: library::Options { tracks: 5, seed: 1, audio: true, ..library::Options::default() },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: vec![("RainbOS/hello.txt".into(), b"hello\n".to_vec())],
            database: None,
            format: DiskFormat::Fat32,
        };
        let built = build(&opts);
        let dir = std::env::temp_dir().join(format!("testlib-export-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let files = export(&disk::image(&built.volume), &dir).unwrap();
        assert_eq!(files, 5 + 2);
        assert_eq!(std::fs::read(dir.join("iPod_Control/iTunes/iTunesDB")).unwrap(), built.database);
        assert_eq!(std::fs::read(dir.join(built.library.tracks[4].volume_path())).unwrap(), built.library.song_audio.unwrap());
        assert_eq!(std::fs::read(dir.join("RainbOS/hello.txt")).unwrap(), b"hello\n");
        assert!(dir.join("iPod_Control/Device").is_dir());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    /// The picture in an MP3's ID3v2.3 APIC frame, decoded, as (width, height, grey pixels).
    fn front_cover(mp3: &[u8]) -> Option<(u32, u32, Vec<u8>)> {
        if &mp3[..3] != b"ID3" {
            return None;
        }
        let size = mp3[6..10].iter().fold(0usize, |n, &b| n << 7 | b as usize);
        let frame = &mp3[10..10 + size];
        assert_eq!(&frame[..4], b"APIC");
        let len = u32::from_be_bytes(frame[4..8].try_into().unwrap()) as usize;
        let body = &frame[10..10 + len];
        let mime_end = 1 + body[1..].iter().position(|&b| b == 0).unwrap();
        assert_eq!(&body[1..mime_end], b"image/png");
        assert_eq!(body[mime_end + 1], 3, "a front cover");
        let desc_end = mime_end + 2 + body[mime_end + 2..].iter().position(|&b| b == 0).unwrap();
        let mut reader = png::Decoder::new(io::Cursor::new(&body[desc_end + 1..])).read_info().unwrap();
        let mut px = vec![0; reader.output_buffer_size()];
        let info = reader.next_frame(&mut px).unwrap();
        assert_eq!(info.color_type, png::ColorType::Grayscale);
        Some((info.width, info.height, px))
    }

    #[test]
    fn with_covers_every_other_album_carries_its_own_front_cover_and_the_rest_none() {
        let opts = ImageOptions {
            library: library::Options { tracks: 60, seed: 1, audio: true, covers: true, ..library::Options::default() },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
            database: None,
            format: DiskFormat::Fat32,
        };
        let built = build(&opts);
        let disk = disk::image(&built.volume);
        let mut albums: Vec<(String, Vec<u8>)> = Vec::new();
        for t in &built.library.tracks {
            let file = read_file(&disk, &t.volume_path()).unwrap();
            assert_eq!(file.len(), t.size as usize, "the database's size for {}", t.volume_path());
            assert!(file.ends_with(built.library.song_audio.as_ref().unwrap()), "the audio follows the tag");
            match albums.iter().find(|(a, _)| *a == t.album) {
                Some((_, first)) => assert_eq!(&file, first, "every song of {} carries the same file", t.album),
                None => albums.push((t.album.clone(), file)),
            }
        }
        assert!(albums.len() >= 4);
        let mut pictures = Vec::new();
        for (i, (album, file)) in albums.iter().enumerate() {
            match front_cover(file) {
                Some((w, h, px)) => {
                    assert_eq!(i % 2, 0, "{album} has a cover");
                    assert_eq!((w, h), (64, 64));
                    assert!(px.iter().any(|&p| p < 64) && px.iter().any(|&p| p > 192), "{album}'s cover has black and white");
                    assert!(!pictures.contains(&px), "{album}'s cover is its own");
                    pictures.push(px);
                }
                None => assert_eq!(i % 2, 1, "{album} has no cover"),
            }
        }
        assert_eq!(build(&opts).volume, built.volume);
    }

    #[test]
    fn lyrics_songs_open_rainbow_test_and_carry_uslt_or_lyr_in_their_own_files() {
        let opts = ImageOptions {
            library: library::Options { tracks: 30, seed: 1, audio: true, seconds: 2, lyrics: true, ..Default::default() },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
            database: None,
            format: DiskFormat::Fat32,
        };
        let built = build(&opts);
        let disk = disk::image(&built.volume);
        let lib = &built.library;
        let rainbow = lib.playlists.iter().find(|p| p.name == "Rainbow Test").unwrap();
        let first: Vec<&library::Track> =
            rainbow.track_ids[..6].iter().map(|id| lib.tracks.iter().find(|t| t.id == *id).unwrap()).collect();
        let titles: Vec<&str> = first.iter().map(|t| t.title.as_str()).collect();
        assert_eq!(titles, ["Short Lyrics", "Long Lyrics", "UTF-16 Lyrics", "UTF-16BE Lyrics", "AAC Lyrics", "No Lyrics"]);
        for t in &first {
            let file = read_file(&disk, &t.volume_path()).unwrap();
            assert_eq!(file.len(), t.size as usize);
            let has = |k: &[u8]| file.windows(k.len()).any(|w| w == k);
            match t.title.as_str() {
                "AAC Lyrics" => assert!(t.file_name.ends_with(".m4a") && has(b"\xa9lyr")),
                "No Lyrics" => assert!(&file[..3] == b"ID3" && !has(b"USLT")),
                _ => assert!(t.file_name.ends_with(".mp3") && &file[..3] == b"ID3" && has(b"USLT")),
            }
        }
        // Without lyrics every other track is as it was.
        let library = library::Options { tracks: 30, seed: 1, audio: true, seconds: 2, ..Default::default() };
        let plain = build(&ImageOptions { library, ..opts });
        assert_eq!(&plain.library.tracks.iter().map(|t| &t.title).collect::<Vec<_>>()[..],
            &lib.tracks[..plain.library.tracks.len()].iter().map(|t| &t.title).collect::<Vec<_>>()[..]);
    }

    #[test]
    fn late_covers_open_rainbow_test_and_embed_their_pictures_in_apic_or_covr() {
        let jpeg = jpeg::encode(&jpeg::picture(20, 20, 0), &jpeg::Options { width: 20, height: 20, ..Default::default() });
        let late_covers = vec![
            library::LateCover { picture: jpeg.clone(), m4a: false },
            library::LateCover { picture: jpeg.clone(), m4a: true },
        ];
        let opts = ImageOptions {
            library: library::Options { tracks: 30, seed: 1, audio: true, late_covers, ..library::Options::default() },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
            database: None,
            format: DiskFormat::Fat32,
        };
        let built = build(&opts);
        let disk = disk::image(&built.volume);
        let lib = &built.library;
        let rainbow = lib.playlists.iter().find(|p| p.name == "Rainbow Test").unwrap();
        let first: Vec<&library::Track> =
            rainbow.track_ids[..4].iter().map(|id| lib.tracks.iter().find(|t| t.id == *id).unwrap()).collect();
        let albums: Vec<&str> = first.iter().map(|t| t.album.as_str()).collect();
        assert_eq!(albums, ["Late Cover 1", "Late Cover 1", "Late Cover 2", "Late Cover 2"]);
        assert_eq!(rainbow.track_ids.len(), 29);
        for t in &first {
            let file = read_file(&disk, &t.volume_path()).unwrap();
            assert_eq!(file.len(), t.size as usize);
            let at = file.windows(jpeg.len()).position(|w| w == jpeg).expect("the picture is in the file");
            if t.album == "Late Cover 1" {
                assert!(t.file_name.ends_with(".mp3"));
                assert_eq!(&file[..3], b"ID3");
                let mime = b"image/jpeg\0\x03\0";
                assert_eq!(&file[at - mime.len()..at], mime, "a front cover, typed as a JPEG");
            } else {
                assert!(t.file_name.ends_with(".m4a"));
                assert_eq!(&file[4..8], b"ftyp");
                assert_eq!(&file[at - 8..at], b"\0\0\0\x0d\0\0\0\0", "a data atom typed as a JPEG");
                assert_eq!(&file[at - 12..at - 8], b"data");
                assert_eq!(&file[at - 20..at - 16], b"covr");
            }
        }
    }
}
