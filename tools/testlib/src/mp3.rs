//! A short silent MP3, built frame by frame: a header, all-zero side information and no main data.
//!
//! MPEG-1 Layer III, 128 kbit/s, 44.1 kHz, mono, constant bit rate. Zero side information means every granule has
//! `part2_3_length = 0`, so a decoder reads no Huffman data and outputs silence.

pub const SAMPLE_RATE: u32 = 44100;
pub const BITRATE_KBPS: u32 = 128;
const SAMPLES_PER_FRAME: u64 = 1152;
const SIDE_INFO_MONO: usize = 17;

pub struct SilentMp3 {
    pub bytes: Vec<u8>,
    pub length_ms: u32,
}

/// At least `ms` milliseconds of silence, in whole frames.
pub fn silent(ms: u32) -> SilentMp3 {
    let frames = (ms as u64 * SAMPLE_RATE as u64).div_ceil(1000 * SAMPLES_PER_FRAME);
    let mut bytes = Vec::new();
    // A 44.1 kHz frame is 417.96 bytes long on average; the padding bit adds the 418th byte when the running
    // remainder calls for it, as an encoder does.
    let per_frame_num = 144 * BITRATE_KBPS as u64 * 1000;
    let mut rem = 0u64;
    for _ in 0..frames {
        rem += per_frame_num % SAMPLE_RATE as u64;
        let pad = rem >= SAMPLE_RATE as u64;
        if pad {
            rem -= SAMPLE_RATE as u64;
        }
        let len = (per_frame_num / SAMPLE_RATE as u64) as usize + pad as usize;
        let start = bytes.len();
        // sync, MPEG-1, Layer III, no CRC | 128 kbit/s, 44.1 kHz, padding | mono
        bytes.extend_from_slice(&[0xff, 0xfb, 0x90 | (pad as u8) << 1, 0xc0]);
        bytes.resize(start + 4 + SIDE_INFO_MONO, 0);
        bytes.resize(start + len, 0);
    }
    let length_ms = (frames * SAMPLES_PER_FRAME * 1000 / SAMPLE_RATE as u64) as u32;
    SilentMp3 { bytes, length_ms }
}
