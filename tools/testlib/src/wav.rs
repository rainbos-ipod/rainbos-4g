//! A sine tone as a 16-bit stereo PCM WAV at 44.1 kHz, the same in both channels or in the left only, at half of
//! full scale (-6.02 dBFS) or at full scale (0 dBFS). The samples are rounded from `f64::sin`, so the same frequency
//! gives the same bytes.

pub const SAMPLE_RATE: u32 = 44100;
const CHANNELS: u16 = 2;
const BITS: u16 = 16;
pub const BITRATE_KBPS: u32 = SAMPLE_RATE * CHANNELS as u32 * BITS as u32 / 1000;
/// Peak sample value: half of full scale.
pub const AMPLITUDE: f64 = 16384.0;
/// Peak sample value at full scale, the largest a 16-bit sample holds.
pub const FULL_SCALE: f64 = 32767.0;

pub struct Tone {
    pub bytes: Vec<u8>,
    pub length_ms: u32,
}

/// `ms` milliseconds of a `hz` sine peaking at `peak`, starting at phase 0, with the right channel silent if
/// `left_only`.
pub fn tone(hz: u32, ms: u32, left_only: bool, peak: f64) -> Tone {
    let frames = SAMPLE_RATE as u64 * ms as u64 / 1000;
    let data_len = frames as u32 * (CHANNELS * BITS / 8) as u32;
    let mut b = Vec::with_capacity(44 + data_len as usize);
    b.extend_from_slice(b"RIFF");
    b.extend_from_slice(&(36 + data_len).to_le_bytes());
    b.extend_from_slice(b"WAVEfmt ");
    b.extend_from_slice(&16u32.to_le_bytes());
    b.extend_from_slice(&1u16.to_le_bytes()); // PCM
    b.extend_from_slice(&CHANNELS.to_le_bytes());
    b.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    b.extend_from_slice(&(SAMPLE_RATE * (CHANNELS * BITS / 8) as u32).to_le_bytes());
    b.extend_from_slice(&(CHANNELS * BITS / 8).to_le_bytes());
    b.extend_from_slice(&BITS.to_le_bytes());
    b.extend_from_slice(b"data");
    b.extend_from_slice(&data_len.to_le_bytes());
    for n in 0..frames {
        // The phase is reduced to whole cycles first, so it stays exact over long tones.
        let cycle = (n * hz as u64 % SAMPLE_RATE as u64) as f64 / SAMPLE_RATE as f64;
        let s = (peak * (std::f64::consts::TAU * cycle).sin()).round() as i16;
        b.extend_from_slice(&s.to_le_bytes());
        b.extend_from_slice(&(if left_only { 0 } else { s }).to_le_bytes());
    }
    Tone { bytes: b, length_ms: ms }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_441_hz_tone_is_100_frames_per_cycle_at_half_scale() {
        let t = tone(441, 1000, false, AMPLITUDE);
        assert_eq!(&t.bytes[..4], b"RIFF");
        assert_eq!(t.bytes.len(), 44 + 44100 * 4);
        let left = |n: usize| i16::from_le_bytes([t.bytes[44 + n * 4], t.bytes[45 + n * 4]]);
        let right = |n: usize| i16::from_le_bytes([t.bytes[46 + n * 4], t.bytes[47 + n * 4]]);
        assert_eq!([left(0), left(25), left(50), left(75)], [0, 16384, 0, -16384]);
        assert_eq!(left(125), 16384);
        assert!((0..44100).all(|n| left(n) == right(n)));
    }

    #[test]
    fn a_left_only_tone_has_the_same_left_channel_and_a_silent_right() {
        let both = tone(441, 1000, false, AMPLITUDE);
        let left_only = tone(441, 1000, true, AMPLITUDE);
        assert_eq!(left_only.bytes.len(), both.bytes.len());
        for n in 0..44100 {
            let at = 44 + n * 4;
            assert_eq!(left_only.bytes[at..at + 2], both.bytes[at..at + 2]);
            assert_eq!(left_only.bytes[at + 2..at + 4], [0, 0]);
        }
    }

    #[test]
    fn a_full_scale_tone_peaks_at_the_largest_sample() {
        let t = tone(441, 1000, false, FULL_SCALE);
        let left = |n: usize| i16::from_le_bytes([t.bytes[44 + n * 4], t.bytes[45 + n * 4]]);
        assert_eq!([left(0), left(25), left(50), left(75)], [0, 32767, 0, -32767]);
    }
}
