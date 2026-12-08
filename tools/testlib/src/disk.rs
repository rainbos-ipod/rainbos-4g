//! A raw disk image laid out like the development player's: the MBR, an empty firmware partition for the
//! installer's tooling to fill, and a FAT32 data volume holding the library.

use crate::fat32::{self, Content, Dir, Format};
use crate::library::{Library, Media, FOLDERS};
use std::fs::File;
use std::io::{self, Seek, SeekFrom, Write};
use std::path::Path;

pub const SECTOR: u64 = 512;
/// MBR entry 0, type `0x00`, as on the player (docs/spike-4g-mono-device.md in the installer repository).
pub const FIRMWARE_START: u64 = 63;
pub const FIRMWARE_SECTORS: u64 = 80_262;
/// MBR entry 1, FAT32, directly after the firmware partition.
pub const VOLUME_START: u64 = FIRMWARE_START + FIRMWARE_SECTORS;

/// The FAT32 volume: `iPod_Control` with `Music/F00` to `F49`, `iTunes/iTunesDB` and an empty `Device`, plus
/// `extra` files, each a volume path with `/` between folders and its content.
pub fn build_volume(lib: &Library, db: &[u8], extra: &[(String, Vec<u8>)], cluster_bytes: u32, min_bytes: u64) -> Vec<u8> {
    let mut root = Dir::root();
    let control = root.dir("iPod_Control");
    let music = control.dir("Music");
    for f in 0..FOLDERS {
        music.dir(&format!("F{f:02}"));
    }
    for t in &lib.tracks {
        let content = match (&t.media, &lib.song_audio) {
            (Media::Song, Some(_)) if t.cover.is_some() => Content::Bytes(&lib.cover_files[t.cover.unwrap()]),
            (Media::Song, Some(audio)) => Content::Bytes(audio),
            (Media::Song, None) => continue,
            (Media::Book(book), _) => Content::Book(*book),
            (Media::Lyrics { file, .. }, _) => Content::Bytes(&lib.lyric_files[*file]),
        };
        music.dir(&format!("F{:02}", t.folder)).file(&t.file_name, content);
    }
    control.dir("iTunes").file("iTunesDB", Content::Bytes(db));
    control.dir("Device");
    for (path, bytes) in extra {
        let mut parts: Vec<&str> = path.split('/').filter(|p| !p.is_empty()).collect();
        let name = parts.pop().expect("a file path names a file");
        let dir = parts.into_iter().fold(&mut root, |d, p| d.dir(p));
        dir.file(name, Content::Bytes(bytes));
    }
    let format = Format {
        cluster_bytes,
        hidden_sectors: VOLUME_START as u32,
        volume_id: 0x5241_4942,
        label: *b"RAINBOWTEST",
        min_bytes,
    };
    fat32::build(&root, &format)
}

fn mbr(volume_sectors: u64) -> [u8; 512] {
    let mut s = [0u8; 512];
    let mut entry = |at: usize, kind: u8, start: u64, count: u64| {
        let e = &mut s[at..at + 16];
        e[1..4].copy_from_slice(&[0xfe, 0xff, 0xff]); // CHS unused: addressed by LBA
        e[4] = kind;
        e[5..8].copy_from_slice(&[0xfe, 0xff, 0xff]);
        e[8..12].copy_from_slice(&(start as u32).to_le_bytes());
        e[12..16].copy_from_slice(&(count as u32).to_le_bytes());
    };
    entry(0x1be, 0x00, FIRMWARE_START, FIRMWARE_SECTORS);
    entry(0x1ce, 0x0b, VOLUME_START, volume_sectors);
    s[510] = 0x55;
    s[511] = 0xaa;
    s
}

/// The whole disk in memory: MBR, empty firmware partition, volume.
pub fn image(volume: &[u8]) -> Vec<u8> {
    let mut v = vec![0u8; (VOLUME_START * SECTOR) as usize];
    v[..512].copy_from_slice(&mbr(volume.len() as u64 / SECTOR));
    v.extend_from_slice(volume);
    v
}

/// Write the disk to `path`, leaving all-zero blocks as holes so a mostly empty image costs little space.
pub fn write_image(path: &Path, volume: &[u8]) -> io::Result<u64> {
    let total = VOLUME_START * SECTOR + volume.len() as u64;
    let mut f = File::create(path)?;
    f.set_len(total)?;
    f.write_all(&mbr(volume.len() as u64 / SECTOR))?;
    const BLOCK: usize = 64 * 1024;
    for (i, chunk) in volume.chunks(BLOCK).enumerate() {
        if chunk.iter().any(|&b| b != 0) {
            f.seek(SeekFrom::Start(VOLUME_START * SECTOR + (i * BLOCK) as u64))?;
            f.write_all(chunk)?;
        }
    }
    f.sync_all()?;
    Ok(total)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::library::{self, Options};
    use fatfs::{FatType, FileSystem, FsOptions};
    use std::io::{Cursor, Read};

    #[test]
    fn the_volume_reads_back_through_the_partition_table() {
        let lib = library::build(&Options { tracks: 30, seed: 7, audio: true, audiobooks: false, tone_hz: None, tone_left_only: false, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false });
        let db = crate::itunesdb::build(&lib);
        let vol = build_volume(&lib, &db, &[], 4096, 0);
        let disk = image(&vol);

        let entry = &disk[0x1ce..0x1de];
        assert_eq!(entry[4], 0x0b);
        let start = u32::from_le_bytes(entry[8..12].try_into().unwrap()) as usize * 512;
        let count = u32::from_le_bytes(entry[12..16].try_into().unwrap()) as usize * 512;
        let part = &disk[start..start + count];
        assert_eq!(u32::from_le_bytes(part[0x1c..0x20].try_into().unwrap()) as u64, VOLUME_START);

        let fs = FileSystem::new(Cursor::new(part.to_vec()), FsOptions::new()).unwrap();
        assert_eq!(fs.fat_type(), FatType::Fat32);
        let mut back = Vec::new();
        fs.root_dir().open_file("iPod_Control/iTunes/iTunesDB").unwrap().read_to_end(&mut back).unwrap();
        assert_eq!(back, db);
        let mut song = Vec::new();
        fs.root_dir().open_file(&lib.tracks[29].volume_path()).unwrap().read_to_end(&mut song).unwrap();
        assert_eq!(Some(song), lib.song_audio);
    }
}
