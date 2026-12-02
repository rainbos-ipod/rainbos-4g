//! Silent AAC-LC frames, written bit by bit from ISO/IEC 14496-3 rather than taken from an encoder.
//!
//! A frame whose channels all have `max_sfb = 0` carries no spectral data, so it decodes to silence. Every frame is
//! the same few bytes, which keeps a 28-hour file to tens of megabytes and its sample-size table to one value.

pub const SAMPLES_PER_FRAME: u64 = 1024;

struct Bits {
    out: Vec<u8>,
    acc: u32,
    n: u32,
}

impl Bits {
    fn new() -> Bits {
        Bits { out: Vec::new(), acc: 0, n: 0 }
    }

    fn put(&mut self, value: u32, width: u32) {
        for i in (0..width).rev() {
            self.acc = (self.acc << 1) | ((value >> i) & 1);
            self.n += 1;
            if self.n == 8 {
                self.out.push(self.acc as u8);
                self.acc = 0;
                self.n = 0;
            }
        }
    }

    fn finish(mut self) -> Vec<u8> {
        if self.n > 0 {
            self.out.push((self.acc << (8 - self.n)) as u8);
        }
        self.out
    }
}

const ID_SCE: u32 = 0;
const ID_CPE: u32 = 1;
const ID_END: u32 = 7;

/// `individual_channel_stream` with its own `ics_info`: a long window and no scale factor bands.
fn silent_ics(b: &mut Bits) {
    b.put(100, 8); // global_gain
    b.put(0, 1); // ics_reserved_bit
    b.put(0, 2); // window_sequence: ONLY_LONG_SEQUENCE
    b.put(0, 1); // window_shape
    b.put(0, 6); // max_sfb, so no section, scale factor or spectral data follows
    b.put(0, 1); // predictor_data_present
    b.put(0, 1); // pulse_data_present
    b.put(0, 1); // tns_data_present
    b.put(0, 1); // gain_control_data_present
}

/// One raw AAC-LC frame of silence for one or two channels.
pub fn silent_frame(channels: u16) -> Vec<u8> {
    let mut b = Bits::new();
    match channels {
        1 => {
            b.put(ID_SCE, 3);
            b.put(0, 4); // element_instance_tag
            silent_ics(&mut b);
        }
        2 => {
            b.put(ID_CPE, 3);
            b.put(0, 4);
            b.put(0, 1); // common_window
            silent_ics(&mut b);
            silent_ics(&mut b);
        }
        _ => panic!("only mono and stereo are supported"),
    }
    b.put(ID_END, 3);
    b.finish()
}

/// The two-byte `AudioSpecificConfig` for AAC-LC.
pub fn audio_specific_config(sample_rate: u32, channels: u16) -> [u8; 2] {
    let index = match sample_rate {
        48000 => 3,
        44100 => 4,
        32000 => 5,
        24000 => 6,
        22050 => 7,
        16000 => 8,
        _ => panic!("unsupported sample rate {sample_rate}"),
    };
    let mut b = Bits::new();
    b.put(2, 5); // audioObjectType: AAC LC
    b.put(index, 4);
    b.put(channels as u32, 4);
    b.put(0, 3); // GASpecificConfig: frameLengthFlag, dependsOnCoreCoder, extensionFlag
    let v = b.finish();
    [v[0], v[1]]
}
