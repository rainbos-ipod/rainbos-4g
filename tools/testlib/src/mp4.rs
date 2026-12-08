//! Long `.m4b` audiobooks of silent AAC, for measuring how long a file 3.1.1 will play.
//!
//! What matters is the container's times. The media header uses the sample rate as its timescale, as iTunes does,
//! so its duration is the number of samples. A version 0 `mdhd` holds that in 32 bits; a file whose count does not
//! fit gets a version 1 header, as a correct writer would, and `mdhd_v1` forces version 1 on a file that would fit.

use crate::aac;
use std::io::{self, Write};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Book {
    pub hours: u32,
    /// Seconds more than `hours`, for a short file such as a song.
    pub seconds: u32,
    pub sample_rate: u32,
    pub channels: u16,
    /// Write a version 1 `mdhd` even when the duration fits version 0.
    pub mdhd_v1: bool,
}

/// The set ticket 0042 asks for: 4, 12, 14, 26 and 28 hours, at 44.1 and 22.05 kHz, mono and stereo, plus a
/// 4-hour stereo file with a version 1 `mdhd` that would otherwise fit version 0.
pub fn standard_set() -> Vec<Book> {
    let mut v = Vec::new();
    for hours in [4, 12, 14, 26, 28] {
        for sample_rate in [44100, 22050] {
            for channels in [1, 2] {
                v.push(Book { hours, seconds: 0, sample_rate, channels, mdhd_v1: false });
            }
        }
    }
    v.push(Book { hours: 4, seconds: 0, sample_rate: 44100, channels: 2, mdhd_v1: true });
    v
}

const MOVIE_TIMESCALE: u32 = 1000;
const MATRIX: [u32; 9] = [0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x4000_0000];

impl Book {
    pub fn frames(&self) -> u64 {
        let samples = (self.hours as u64 * 3600 + self.seconds as u64) * self.sample_rate as u64;
        samples.div_ceil(aac::SAMPLES_PER_FRAME)
    }

    /// The media duration in timescale units, which are samples.
    pub fn samples(&self) -> u64 {
        self.frames() * aac::SAMPLES_PER_FRAME
    }

    pub fn mdhd_version(&self) -> u8 {
        if self.mdhd_v1 || self.samples() > u32::MAX as u64 {
            1
        } else {
            0
        }
    }

    pub fn length_ms(&self) -> u64 {
        self.samples() * 1000 / self.sample_rate as u64
    }

    /// An 8.3 name: `B` hours `H` kHz, `M` or `S`, and `1` when version 1 is forced. `B28H44S.M4B`.
    pub fn file_name(&self) -> String {
        format!(
            "B{:02}H{:02}{}{}.m4b",
            self.hours,
            self.sample_rate / 1000,
            if self.channels == 1 { "M" } else { "S" },
            if self.mdhd_v1 { "1" } else { "" }
        )
    }

    pub fn title(&self) -> String {
        format!(
            "{} h {} kHz {}{}",
            self.hours,
            if self.sample_rate == 44100 { "44.1" } else { "22.05" },
            if self.channels == 1 { "mono" } else { "stereo" },
            if self.mdhd_v1 { " mdhd v1" } else { "" }
        )
    }

    fn frame(&self) -> Vec<u8> {
        aac::silent_frame(self.channels)
    }

    pub fn bitrate(&self) -> u32 {
        (self.frame().len() as u64 * 8 * self.sample_rate as u64 / aac::SAMPLES_PER_FRAME) as u32
    }

    fn frames_per_chunk(&self) -> u64 {
        self.sample_rate as u64 / aac::SAMPLES_PER_FRAME
    }

    /// `ftyp` and `moov`, with chunk offsets pointing into the `mdat` that follows them.
    fn head(&self) -> Vec<u8> {
        self.head_with_udta(&[])
    }

    /// The head with `udta`, a whole box, at the end of `moov`.
    fn head_with_udta(&self, udta: &[u8]) -> Vec<u8> {
        let probe = self.head_with_base(0, udta);
        self.head_with_base(probe.len() as u64 + 8, udta)
    }

    fn head_with_base(&self, data_start: u64, udta: &[u8]) -> Vec<u8> {
        let mut ftyp = Vec::new();
        ftyp.extend_from_slice(b"M4B ");
        ftyp.extend_from_slice(&0u32.to_be_bytes());
        for brand in [b"M4B ", b"M4A ", b"mp42", b"isom"] {
            ftyp.extend_from_slice(brand);
        }
        let mut out = boxed(b"ftyp", &ftyp);
        let mut moov = self.moov(data_start);
        moov.extend_from_slice(udta);
        out.extend(boxed(b"moov", &moov));
        out
    }

    fn moov(&self, data_start: u64) -> Vec<u8> {
        let ms = self.length_ms() as u32;

        let mut mvhd = B::new();
        mvhd.u32(0).u32(0).u32(MOVIE_TIMESCALE).u32(ms).u32(0x10000).u16(0x100).zeros(10);
        MATRIX.iter().for_each(|m| {
            mvhd.u32(*m);
        });
        mvhd.zeros(24).u32(2);

        let mut tkhd = B::new();
        tkhd.u32(0).u32(0).u32(1).u32(0).u32(ms).zeros(8).u16(0).u16(0).u16(0x100).u16(0);
        MATRIX.iter().for_each(|m| {
            tkhd.u32(*m);
        });
        tkhd.u32(0).u32(0);

        let mut mdhd = B::new();
        if self.mdhd_version() == 1 {
            mdhd.u64(0).u64(0).u32(self.sample_rate).u64(self.samples());
        } else {
            mdhd.u32(0).u32(0).u32(self.sample_rate).u32(self.samples() as u32);
        }
        mdhd.u16(0x55c4).u16(0); // "und"

        let mut hdlr = B::new();
        hdlr.u32(0).bytes(b"soun").zeros(12).bytes(b"SoundHandler\0");

        let mut smhd = B::new();
        smhd.u16(0).u16(0);

        let mut dref = B::new();
        dref.u32(1).bytes(&full(b"url ", 0, 1, &[]));

        let stbl = [
            full(b"stsd", 0, 0, &self.stsd()),
            full(b"stts", 0, 0, &B::new().u32(1).u32(self.frames() as u32).u32(1024).0),
            full(b"stsc", 0, 0, &self.stsc()),
            full(b"stsz", 0, 0, &B::new().u32(self.frame().len() as u32).u32(self.frames() as u32).0),
            full(b"stco", 0, 0, &self.stco(data_start)),
        ]
        .concat();
        let minf = [
            full(b"smhd", 0, 0, &smhd.0),
            boxed(b"dinf", &full(b"dref", 0, 0, &dref.0)),
            boxed(b"stbl", &stbl),
        ]
        .concat();
        let mdia = [
            full(b"mdhd", self.mdhd_version(), 0, &mdhd.0),
            full(b"hdlr", 0, 0, &hdlr.0),
            boxed(b"minf", &minf),
        ]
        .concat();
        let trak = [full(b"tkhd", 0, 7, &tkhd.0), boxed(b"mdia", &mdia)].concat();
        [full(b"mvhd", 0, 0, &mvhd.0), boxed(b"trak", &trak)].concat()
    }

    fn stsd(&self) -> Vec<u8> {
        let frame = self.frame().len() as u32;
        let asc = aac::audio_specific_config(self.sample_rate, self.channels);
        let mut dsi = vec![0x05, asc.len() as u8];
        dsi.extend_from_slice(&asc);
        let mut dcd = B::new();
        dcd.u8(0x40).u8(0x15).u8(0).u16(frame as u16).u32(self.bitrate()).u32(self.bitrate()).bytes(&dsi);
        let mut es = B::new();
        es.u16(0).u8(0).u8(0x04).u8(dcd.0.len() as u8).bytes(&dcd.0).bytes(&[0x06, 0x01, 0x02]);
        let mut esds = vec![0x03, es.0.len() as u8];
        esds.extend_from_slice(&es.0);

        let mut mp4a = B::new();
        mp4a.zeros(6).u16(1).zeros(8).u16(self.channels).u16(16).u16(0).u16(0).u32(self.sample_rate << 16);
        mp4a.bytes(&full(b"esds", 0, 0, &esds));
        let mut stsd = B::new();
        stsd.u32(1).bytes(&boxed(b"mp4a", &mp4a.0));
        stsd.0
    }

    fn stsc(&self) -> Vec<u8> {
        let per = self.frames_per_chunk();
        let full_chunks = self.frames() / per;
        let rest = self.frames() % per;
        let mut b = B::new();
        b.u32(if rest > 0 { 2 } else { 1 });
        b.u32(1).u32(per as u32).u32(1);
        if rest > 0 {
            b.u32(full_chunks as u32 + 1).u32(rest as u32).u32(1);
        }
        b.0
    }

    fn stco(&self, data_start: u64) -> Vec<u8> {
        let per = self.frames_per_chunk();
        let chunks = self.frames().div_ceil(per);
        let step = per * self.frame().len() as u64;
        let mut b = B::new();
        b.u32(chunks as u32);
        for i in 0..chunks {
            b.u32((data_start + i * step) as u32);
        }
        b.0
    }

    pub fn len(&self) -> u64 {
        self.head().len() as u64 + 8 + self.frames() * self.frame().len() as u64
    }

    /// The whole file in memory with `udta`, a whole box such as [`crate::lyrics::udta`] makes, at the end of
    /// `moov`, as iTunes keeps its tags. For short files: a song, not a book.
    pub fn bytes_with_udta(&self, udta: &[u8]) -> Vec<u8> {
        let frame = self.frame();
        let mut out = self.head_with_udta(udta);
        out.extend_from_slice(&((self.frames() * frame.len() as u64 + 8) as u32).to_be_bytes());
        out.extend_from_slice(b"mdat");
        for _ in 0..self.frames() {
            out.extend_from_slice(&frame);
        }
        out
    }

    pub fn write_to<W: Write>(&self, w: &mut W) -> io::Result<()> {
        let frame = self.frame();
        let data = self.frames() * frame.len() as u64;
        w.write_all(&self.head())?;
        w.write_all(&((data + 8) as u32).to_be_bytes())?;
        w.write_all(b"mdat")?;
        let block: Vec<u8> = frame.iter().copied().cycle().take(frame.len() * 8192).collect();
        let mut left = data;
        while left > 0 {
            let n = left.min(block.len() as u64) as usize;
            w.write_all(&block[..n])?;
            left -= n as u64;
        }
        Ok(())
    }
}

struct B(Vec<u8>);

impl B {
    fn new() -> B {
        B(Vec::new())
    }
    fn u8(&mut self, v: u8) -> &mut B {
        self.0.push(v);
        self
    }
    fn u16(&mut self, v: u16) -> &mut B {
        self.0.extend_from_slice(&v.to_be_bytes());
        self
    }
    fn u32(&mut self, v: u32) -> &mut B {
        self.0.extend_from_slice(&v.to_be_bytes());
        self
    }
    fn u64(&mut self, v: u64) -> &mut B {
        self.0.extend_from_slice(&v.to_be_bytes());
        self
    }
    fn zeros(&mut self, n: usize) -> &mut B {
        self.0.resize(self.0.len() + n, 0);
        self
    }
    fn bytes(&mut self, v: &[u8]) -> &mut B {
        self.0.extend_from_slice(v);
        self
    }
}

fn boxed(kind: &[u8; 4], body: &[u8]) -> Vec<u8> {
    let mut v = Vec::with_capacity(body.len() + 8);
    v.extend_from_slice(&(body.len() as u32 + 8).to_be_bytes());
    v.extend_from_slice(kind);
    v.extend_from_slice(body);
    v
}

fn full(kind: &[u8; 4], version: u8, flags: u32, body: &[u8]) -> Vec<u8> {
    let mut v = Vec::with_capacity(body.len() + 4);
    v.extend_from_slice(&((version as u32) << 24 | flags).to_be_bytes());
    v.extend_from_slice(body);
    boxed(kind, &v)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn find(hay: &[u8], kind: &[u8; 4]) -> usize {
        hay.windows(4).position(|w| w == kind).expect("box present") - 4
    }

    #[test]
    fn mdhd_version_follows_whether_the_sample_count_fits_32_bits() {
        let set = standard_set();
        let v1: Vec<_> = set.iter().filter(|b| b.mdhd_version() == 1).map(|b| b.file_name()).collect();
        // 28 h at 44.1 kHz is 4.45e9 samples; 26 h is 4.13e9 and still fits.
        assert_eq!(v1, ["B28H44M.m4b", "B28H44S.m4b", "B04H44S1.m4b"]);

        let book = Book { hours: 28, seconds: 0, sample_rate: 44100, channels: 2, mdhd_v1: false };
        let head = book.head();
        let at = find(&head, b"mdhd");
        assert_eq!(head[at + 8], 1);
        let duration = u64::from_be_bytes(head[at + 32..at + 40].try_into().unwrap());
        assert_eq!(duration, book.samples());
    }

    #[test]
    fn chunk_offsets_point_at_frames_in_the_written_file() {
        let book = Book { hours: 4, seconds: 0, sample_rate: 22050, channels: 1, mdhd_v1: false };
        let mut file = Vec::new();
        book.write_to(&mut file).unwrap();
        assert_eq!(file.len() as u64, book.len());

        let at = find(&file, b"stco");
        let count = u32::from_be_bytes(file[at + 12..at + 16].try_into().unwrap()) as usize;
        let last = u32::from_be_bytes(file[at + 12 + 4 * count..at + 16 + 4 * count].try_into().unwrap()) as usize;
        let first = u32::from_be_bytes(file[at + 16..at + 20].try_into().unwrap()) as usize;
        assert_eq!(&file[first - 4..first], b"mdat");
        let frame = aac::silent_frame(1);
        let rest = (book.frames() % book.frames_per_chunk()) as usize;
        assert_eq!(file.len() - last, rest * frame.len());
    }
}
