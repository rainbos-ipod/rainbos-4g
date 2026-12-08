//! testlib: iPod 4G disk images with a synthetic music library of any size, for stock RetailOS 3.1.1 in the
//! emulator and on the player through a card reader. Everything is generated; no Apple bytes go in or come out.

pub mod aac;
pub mod cover;
pub mod disk;
pub mod fat32;
pub mod itunesdb;
pub mod jpeg;
pub mod library;
pub mod lyrics;
pub mod mp3;
pub mod mp4;
pub mod png_cover;
pub mod rng;
pub mod wav;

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
}

pub struct Built {
    pub library: library::Library,
    pub database: Vec<u8>,
    pub volume: Vec<u8>,
}

pub fn build(opts: &ImageOptions) -> Built {
    let library = library::build(&opts.library);
    let database = opts.database.clone().unwrap_or_else(|| itunesdb::build(&library));
    let volume = disk::build_volume(&library, &database, &opts.files, opts.cluster_bytes, opts.volume_mib << 20);
    Built { library, database, volume }
}

pub fn write(opts: &ImageOptions, out: &Path) -> io::Result<Built> {
    let built = build(opts);
    disk::write_image(out, &built.volume)?;
    Ok(built)
}

/// Reads a file out of a disk image's FAT32 volume, MBR entry 1, by its volume path. Names match without regard
/// to case, as on the player. The volume may be one the firmware has written to.
pub fn read_file(disk: &[u8], path: &str) -> Result<Vec<u8>, String> {
    use std::io::Read;
    let fs = volume(disk)?;
    let mut out = Vec::new();
    fs.root_dir()
        .open_file(path)
        .and_then(|mut f| f.read_to_end(&mut out))
        .map_err(|e| format!("{path}: {e}"))?;
    Ok(out)
}

fn volume(disk: &[u8]) -> Result<fatfs::FileSystem<io::Cursor<Vec<u8>>>, String> {
    let entry = disk.get(0x1ce..0x1de).ok_or("the disk has no master boot record")?;
    let start = u32::from_le_bytes(entry[8..12].try_into().unwrap()) as usize * 512;
    let count = u32::from_le_bytes(entry[12..16].try_into().unwrap()) as usize * 512;
    let part = disk.get(start..start + count).ok_or("MBR entry 1 runs past the end of the disk")?;
    fatfs::FileSystem::new(io::Cursor::new(part.to_vec()), fatfs::FsOptions::new())
        .map_err(|e| format!("MBR entry 1 is not a FAT volume: {e}"))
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
    walk(&volume(disk)?.root_dir(), out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_options_build_the_same_volume() {
        let opts = ImageOptions {
            library: library::Options { tracks: 200, seed: 3, audio: true, audiobooks: false, tone_hz: None, tone_left_only: false, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
            database: None,
        };
        assert!(build(&opts).volume == build(&opts).volume);
    }

    #[test]
    fn an_added_file_reads_back_out_of_the_disk_by_its_volume_path() {
        let opts = ImageOptions {
            library: library::Options { tracks: 5, seed: 1, audio: false, audiobooks: false, tone_hz: None, tone_left_only: false, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: vec![("RainbOS/hello.txt".into(), b"hello, player\n".to_vec())],
            database: None,
        };
        let disk = disk::image(&build(&opts).volume);
        assert_eq!(read_file(&disk, "RainbOS/hello.txt").unwrap(), b"hello, player\n");
        assert_eq!(read_file(&disk, "rainbos/HELLO.TXT").unwrap(), b"hello, player\n");
        assert!(read_file(&disk, "RainbOS/heap.txt").unwrap_err().contains("RainbOS/heap.txt"));
    }

    #[test]
    fn export_copies_the_whole_volume_into_a_folder() {
        let opts = ImageOptions {
            library: library::Options { tracks: 5, seed: 1, audio: true, ..library::Options::default() },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: vec![("RainbOS/hello.txt".into(), b"hello\n".to_vec())],
            database: None,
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
