//! A raw disk image laid out like the development player's: the MBR, an empty firmware partition for the
//! installer's tooling to fill, and a FAT32 data volume holding the library. Or laid out like a player a Mac
//! restored: an Apple partition map, an empty `Apple_MDFW` firmware partition and an HFS+ volume.

use crate::fat32::{self, Content, Dir, Format};
use crate::hfsplus;
use crate::library::{Library, Media, FOLDERS};
use std::fs::File;
use std::io::{self, Seek, SeekFrom, Write};
use std::path::Path;

pub const SECTOR: u64 = 512;
/// MBR entry 0, type `0x00`, as on the player (docs/research/spike-4g-mono-device.md).
pub const FIRMWARE_START: u64 = 63;
pub const FIRMWARE_SECTORS: u64 = 80_262;
/// MBR entry 1, FAT32, directly after the firmware partition.
pub const VOLUME_START: u64 = FIRMWARE_START + FIRMWARE_SECTORS;

/// The Apple partition map: the driver descriptor map in sector 0, then one 512-byte entry a sector for the map,
/// the firmware and the volume, with room for 63, as a 4G mono's map has (docs/research/hfs-formatted-players.md).
pub const MAP_SECTORS: u64 = 63;
pub const APM_FIRMWARE_START: u64 = 1 + MAP_SECTORS;
pub const APM_VOLUME_START: u64 = APM_FIRMWARE_START + FIRMWARE_SECTORS;

/// The disk's partitioning and the volume's file system.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum DiskFormat {
    /// MBR and FAT32, as a player Windows restored has.
    #[default]
    Fat32,
    /// Apple partition map and HFS+, as a player a Mac restored has.
    Hfs,
}

/// The variable that picks the format when no `--format` is given, so a test suite runs on either unchanged.
pub const FORMAT_VARIABLE: &str = "RAINBOW_DISK_FORMAT";

impl DiskFormat {
    pub fn from_name(name: &str) -> Result<DiskFormat, String> {
        match name {
            "fat32" => Ok(DiskFormat::Fat32),
            "hfs" => Ok(DiskFormat::Hfs),
            _ => Err(format!("the disk format is fat32 or hfs, not {name}")),
        }
    }

    /// The format `RAINBOW_DISK_FORMAT` names, FAT32 when it is unset or empty.
    pub fn from_env() -> Result<DiskFormat, String> {
        match std::env::var(FORMAT_VARIABLE) {
            Ok(v) if !v.is_empty() => DiskFormat::from_name(&v).map_err(|e| format!("{FORMAT_VARIABLE}: {e}")),
            _ => Ok(DiskFormat::Fat32),
        }
    }

    pub fn volume_start(self) -> u64 {
        match self {
            DiskFormat::Fat32 => VOLUME_START,
            DiskFormat::Hfs => APM_VOLUME_START,
        }
    }
}

/// The volume's tree: `iPod_Control` with `Music/F00` to `F49`, `iTunes/iTunesDB` and an empty `Device`, plus
/// `extra` files, each a volume path with `/` between folders and its content.
fn tree<'a>(lib: &'a Library, db: &'a [u8], extra: &'a [(String, Vec<u8>)]) -> Dir<'a> {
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
    root
}

/// The FAT32 volume holding the tree.
pub fn build_volume(lib: &Library, db: &[u8], extra: &[(String, Vec<u8>)], cluster_bytes: u32, min_bytes: u64) -> Vec<u8> {
    let root = tree(lib, db, extra);
    let format = Format {
        cluster_bytes,
        hidden_sectors: VOLUME_START as u32,
        volume_id: 0x5241_4942,
        label: *b"RAINBOWTEST",
        min_bytes,
    };
    fat32::build(&root, &format)
}

/// The HFS+ volume holding the same tree, named as a restored player's is.
pub fn build_hfs_volume(lib: &Library, db: &[u8], extra: &[(String, Vec<u8>)], min_bytes: u64) -> Vec<u8> {
    hfsplus::build(&tree(lib, db, extra), &hfsplus::Format { label: "RAINBOWTEST".into(), min_bytes })
}

/// The volume in the given format.
pub fn build_volume_as(
    format: DiskFormat,
    lib: &Library,
    db: &[u8],
    extra: &[(String, Vec<u8>)],
    cluster_bytes: u32,
    min_bytes: u64,
) -> Vec<u8> {
    match format {
        DiskFormat::Fat32 => build_volume(lib, db, extra, cluster_bytes, min_bytes),
        DiskFormat::Hfs => build_hfs_volume(lib, db, extra, min_bytes),
    }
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

/// The driver descriptor map and the partition map, in 512-byte blocks: `Apple_partition_map`, `Apple_MDFW`,
/// then `Apple_HFS`, with the status bits Apple's maps carry.
fn apm(volume_sectors: u64) -> Vec<u8> {
    let total = APM_VOLUME_START + volume_sectors;
    let mut head = vec![0u8; (APM_FIRMWARE_START * SECTOR) as usize];
    head[..2].copy_from_slice(b"ER");
    head[2..4].copy_from_slice(&(SECTOR as u16).to_be_bytes());
    head[4..8].copy_from_slice(&(total as u32).to_be_bytes());
    let parts: [(&[u8], &[u8], u64, u64, u32); 3] = [
        (b"Apple", b"Apple_partition_map", 1, MAP_SECTORS, 0x3),
        (b"firmware", b"Apple_MDFW", APM_FIRMWARE_START, FIRMWARE_SECTORS, 0x33),
        (b"disk", b"Apple_HFS", APM_VOLUME_START, volume_sectors, 0x4000_0033),
    ];
    for (i, (name, kind, start, count, status)) in parts.into_iter().enumerate() {
        let e = &mut head[(i + 1) * SECTOR as usize..(i + 2) * SECTOR as usize];
        e[..2].copy_from_slice(b"PM");
        e[4..8].copy_from_slice(&(parts.len() as u32).to_be_bytes());
        e[8..12].copy_from_slice(&(start as u32).to_be_bytes());
        e[12..16].copy_from_slice(&(count as u32).to_be_bytes());
        e[16..16 + name.len()].copy_from_slice(name);
        e[48..48 + kind.len()].copy_from_slice(kind);
        e[84..88].copy_from_slice(&(count as u32).to_be_bytes());
        e[88..92].copy_from_slice(&status.to_be_bytes());
    }
    head
}

/// Sector 0 and the map after it, for a volume of `volume_sectors`.
fn head(format: DiskFormat, volume_sectors: u64) -> Vec<u8> {
    match format {
        DiskFormat::Fat32 => mbr(volume_sectors).to_vec(),
        DiskFormat::Hfs => apm(volume_sectors),
    }
}

/// The whole disk in memory: MBR, empty firmware partition, volume.
pub fn image(volume: &[u8]) -> Vec<u8> {
    image_as(DiskFormat::Fat32, volume)
}

/// The whole disk in memory in the given format: partition table or map, empty firmware partition, volume.
pub fn image_as(format: DiskFormat, volume: &[u8]) -> Vec<u8> {
    let mut v = vec![0u8; (format.volume_start() * SECTOR) as usize];
    let h = head(format, volume.len() as u64 / SECTOR);
    v[..h.len()].copy_from_slice(&h);
    v.extend_from_slice(volume);
    v
}

/// Write the disk to `path`, leaving all-zero blocks as holes so a mostly empty image costs little space.
pub fn write_image(path: &Path, volume: &[u8]) -> io::Result<u64> {
    write_image_as(path, DiskFormat::Fat32, volume)
}

/// `write_image` in the given format.
pub fn write_image_as(path: &Path, format: DiskFormat, volume: &[u8]) -> io::Result<u64> {
    let start = format.volume_start() * SECTOR;
    let total = start + volume.len() as u64;
    let mut f = File::create(path)?;
    f.set_len(total)?;
    f.write_all(&head(format, volume.len() as u64 / SECTOR))?;
    const BLOCK: usize = 64 * 1024;
    for (i, chunk) in volume.chunks(BLOCK).enumerate() {
        if chunk.iter().any(|&b| b != 0) {
            f.seek(SeekFrom::Start(start + (i * BLOCK) as u64))?;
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
        let lib = library::build(&Options { tracks: 30, seed: 7, audio: true, audiobooks: false, tone_hz: None, tone_left_only: false, tone_full_scale: false, volume: 0, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false });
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

    #[test]
    fn the_hfs_volume_reads_back_through_the_apple_partition_map_and_checks_clean() {
        use disk_core::filesystem::Filesystem;
        let lib = library::build(&Options { tracks: 400, seed: 7, audio: true, ..Options::default() });
        let db = crate::itunesdb::build(&lib);
        let extra = vec![("RainbOS/ext/hello.rbx".to_string(), b"rbx".to_vec())];
        let vol = build_hfs_volume(&lib, &db, &extra, 0);
        assert_eq!(build_hfs_volume(&lib, &db, &extra, 0), vol, "the same tree gives the same bytes");
        let disk = image_as(DiskFormat::Hfs, &vol);

        let be32 = |at: usize| u32::from_be_bytes(disk[at..at + 4].try_into().unwrap()) as u64;
        assert_eq!((&disk[..2], u16::from_be_bytes([disk[2], disk[3]])), (&b"ER"[..], 512));
        assert_eq!(be32(4), disk.len() as u64 / SECTOR);
        let types: Vec<&[u8]> = (1..=3).map(|i| &disk[i * 512 + 48..i * 512 + 48 + 10]).collect();
        assert_eq!(types, [&b"Apple_part"[..], b"Apple_MDFW", b"Apple_HFS\0"]);
        assert_eq!((be32(2 * 512 + 8), be32(2 * 512 + 12)), (APM_FIRMWARE_START, FIRMWARE_SECTORS));
        let (start, count) = (be32(3 * 512 + 8) * SECTOR, be32(3 * 512 + 12) * SECTOR);
        assert_eq!((start, count), (APM_VOLUME_START * SECTOR, vol.len() as u64));
        assert_eq!(&disk[start as usize + 1024..start as usize + 1026], b"H+");

        let mut fs = fs_mac::hfsplus::HfsPlusFilesystem::open(std::io::Cursor::new(vol), 0).unwrap();
        let check = fs.fsck().unwrap().unwrap();
        assert!(check.is_clean(), "{:?}", check.errors.iter().map(|e| &e.message).collect::<Vec<_>>());
        assert_eq!(crate::read_file(&disk, "iPod_Control/iTunes/iTunesDB").unwrap(), db);
        assert_eq!(crate::read_file(&disk, "rainbos/EXT/Hello.rbx").unwrap(), b"rbx");
        let song = crate::read_file(&disk, &lib.tracks[399].volume_path()).unwrap();
        assert_eq!(Some(song), lib.song_audio);
    }
}
