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

use std::io;
use std::path::Path;

pub struct ImageOptions {
    pub library: library::Options,
    pub cluster_bytes: u32,
    /// Make the volume at least this many MiB; by default it is fitted to the content.
    pub volume_mib: u64,
}

pub struct Built {
    pub library: library::Library,
    pub database: Vec<u8>,
    pub volume: Vec<u8>,
}

pub fn build(opts: &ImageOptions) -> Built {
    let library = library::build(&opts.library);
    let database = itunesdb::build(&library);
    let volume = disk::build_volume(&library, &database, opts.cluster_bytes, opts.volume_mib << 20);
    Built { library, database, volume }
}

pub fn write(opts: &ImageOptions, out: &Path) -> io::Result<Built> {
    let built = build(opts);
    disk::write_image(out, &built.volume)?;
    Ok(built)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_options_build_the_same_volume() {
        let opts = ImageOptions {
            library: library::Options { tracks: 200, seed: 3, audio: true, audiobooks: false },
            cluster_bytes: 4096,
            volume_mib: 0,
        };
        assert!(build(&opts).volume == build(&opts).volume);
    }
}
