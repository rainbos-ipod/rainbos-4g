//! testlib: iPod 4G disk images with a synthetic music library of any size, for stock RetailOS 3.1.1 in the
//! emulator and on the player through a card reader. Everything is generated; no Apple bytes go in or come out.

pub mod aac;
pub mod disk;
pub mod fat32;
pub mod itunesdb;
pub mod library;
pub mod mp3;
pub mod mp4;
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
}

pub struct Built {
    pub library: library::Library,
    pub database: Vec<u8>,
    pub volume: Vec<u8>,
}

pub fn build(opts: &ImageOptions) -> Built {
    let library = library::build(&opts.library);
    let database = itunesdb::build(&library);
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
    let entry = disk.get(0x1ce..0x1de).ok_or("the disk has no master boot record")?;
    let start = u32::from_le_bytes(entry[8..12].try_into().unwrap()) as usize * 512;
    let count = u32::from_le_bytes(entry[12..16].try_into().unwrap()) as usize * 512;
    let part = disk.get(start..start + count).ok_or("MBR entry 1 runs past the end of the disk")?;
    let fs = fatfs::FileSystem::new(io::Cursor::new(part.to_vec()), fatfs::FsOptions::new())
        .map_err(|e| format!("MBR entry 1 is not a FAT volume: {e}"))?;
    let mut out = Vec::new();
    fs.root_dir()
        .open_file(path)
        .and_then(|mut f| f.read_to_end(&mut out))
        .map_err(|e| format!("{path}: {e}"))?;
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_options_build_the_same_volume() {
        let opts = ImageOptions {
            library: library::Options { tracks: 200, seed: 3, audio: true, audiobooks: false, tone_hz: None, tone_left_only: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: Vec::new(),
        };
        assert!(build(&opts).volume == build(&opts).volume);
    }

    #[test]
    fn an_added_file_reads_back_out_of_the_disk_by_its_volume_path() {
        let opts = ImageOptions {
            library: library::Options { tracks: 5, seed: 1, audio: false, audiobooks: false, tone_hz: None, tone_left_only: false },
            cluster_bytes: 4096,
            volume_mib: 0,
            files: vec![("RainbOS/hello.txt".into(), b"hello, player\n".to_vec())],
        };
        let disk = disk::image(&build(&opts).volume);
        assert_eq!(read_file(&disk, "RainbOS/hello.txt").unwrap(), b"hello, player\n");
        assert_eq!(read_file(&disk, "rainbos/HELLO.TXT").unwrap(), b"hello, player\n");
        assert!(read_file(&disk, "RainbOS/heap.txt").unwrap_err().contains("RainbOS/heap.txt"));
    }
}
