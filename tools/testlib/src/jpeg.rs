//! JPEG covers written from ITU-T T.81 rather than taken from an encoder: a synthetic picture, baseline or
//! progressive, greyscale or YCbCr at 4:4:4 or 4:2:0, with or without restart markers. They are what the player's
//! Update Album Art decodes, so each choice it makes has a file that exercises it.
//!
//! The coding is plain: a floating-point DCT, the example quantisation tables of Annex K scaled by quality as
//! libjpeg scales them, and the example Huffman tables of Annex K.3. A progressive file is spectral selection only:
//! a first scan of every component's DC, then one scan of coefficients 1 to 63 for each component.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sampling {
    Grey,
    S444,
    S420,
}

#[derive(Clone, Copy, Debug)]
pub struct Options {
    pub width: usize,
    pub height: usize,
    pub sampling: Sampling,
    pub quality: u32,
    /// MCUs between restart markers, or 0 for none.
    pub restart: u16,
    pub progressive: bool,
    /// Baseline only: one scan per component instead of one interleaved scan.
    pub separate_scans: bool,
}

impl Default for Options {
    fn default() -> Options {
        Options { width: 300, height: 300, sampling: Sampling::S420, quality: 80, restart: 0, progressive: false, separate_scans: false }
    }
}

/// A picture with something in it at every scale: a diagonal gradient, a dark disc, a light square, a band of
/// colours and fine stripes, as RGB rows. `noise` adds grain up to that much either way to each pixel, from a fixed
/// seed, which makes the file about as large as a photograph's.
pub fn picture(width: usize, height: usize, noise: u32) -> Vec<u8> {
    let mut rng = crate::rng::Rng::new(0x9a1e);
    let mut px = Vec::with_capacity(width * height * 3);
    let (w, h) = (width as f64, height as f64);
    for y in 0..height {
        for x in 0..width {
            let (u, v) = (x as f64 / w, y as f64 / h);
            let g = 40.0 + 180.0 * (u + v) / 2.0;
            let mut rgb = [g, g * 0.9 + 10.0, g * 0.8 + 20.0];
            let (dx, dy) = (u - 0.35, v - 0.4);
            if dx * dx + dy * dy < 0.04 {
                rgb = [30.0, 40.0, 60.0];
            }
            if (0.55..0.85).contains(&u) && (0.15..0.45).contains(&v) {
                rgb = [235.0, 230.0, 210.0];
            }
            if (0.6..0.75).contains(&v) {
                rgb = match (u * 4.0) as usize {
                    0 => [200.0, 60.0, 60.0],
                    1 => [60.0, 160.0, 70.0],
                    2 => [70.0, 90.0, 190.0],
                    _ => [220.0, 200.0, 70.0],
                };
            }
            if v > 0.85 && (x * 8 / width.max(1)) % 2 == 0 {
                rgb = [20.0, 20.0, 20.0];
            }
            let grain = if noise > 0 { rng.below(2 * noise as u64 + 1) as f64 - noise as f64 } else { 0.0 };
            px.extend(rgb.iter().map(|c| (c + grain).round().clamp(0.0, 255.0) as u8));
        }
    }
    px
}

const ZIGZAG: [usize; 64] = [
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21,
    28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61,
    54, 47, 55, 62, 63,
];

const LUMA_Q: [u32; 64] = [
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29,
    51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121,
    120, 101, 72, 92, 95, 98, 112, 100, 103, 99,
];
const CHROMA_Q: [u32; 64] = [
    17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99, 47, 66, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
];

/// Annex K.3's tables: the count of codes of each length from 1 to 16, then the symbols.
const DC_LUMA: ([u8; 16], &[u8]) = ([0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0], &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
const DC_CHROMA: ([u8; 16], &[u8]) = ([0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0], &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
const AC_LUMA: ([u8; 16], &[u8]) = (
    [0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 0x7d],
    &[
        0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12, 0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07, 0x22, 0x71,
        0x14, 0x32, 0x81, 0x91, 0xa1, 0x08, 0x23, 0x42, 0xb1, 0xc1, 0x15, 0x52, 0xd1, 0xf0, 0x24, 0x33, 0x62, 0x72,
        0x82, 0x09, 0x0a, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x34, 0x35, 0x36, 0x37,
        0x38, 0x39, 0x3a, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
        0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6a, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x83,
        0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a, 0xa2, 0xa3,
        0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba, 0xc2, 0xc3,
        0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xda, 0xe1, 0xe2,
        0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf1, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0xfa,
    ],
);
const AC_CHROMA: ([u8; 16], &[u8]) = (
    [0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 0x77],
    &[
        0x00, 0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21, 0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71, 0x13, 0x22,
        0x32, 0x81, 0x08, 0x14, 0x42, 0x91, 0xa1, 0xb1, 0xc1, 0x09, 0x23, 0x33, 0x52, 0xf0, 0x15, 0x62, 0x72, 0xd1,
        0x0a, 0x16, 0x24, 0x34, 0xe1, 0x25, 0xf1, 0x17, 0x18, 0x19, 0x1a, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x35, 0x36,
        0x37, 0x38, 0x39, 0x3a, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58,
        0x59, 0x5a, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6a, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a,
        0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8a, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a,
        0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba,
        0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xda,
        0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0xfa,
    ],
);

/// Each symbol's code and length, from a table's counts and symbols (Annex C).
fn codes(table: &([u8; 16], &[u8])) -> [(u16, u8); 256] {
    let mut out = [(0u16, 0u8); 256];
    let (mut code, mut k) = (0u16, 0usize);
    for (i, &n) in table.0.iter().enumerate() {
        for _ in 0..n {
            out[table.1[k] as usize] = (code, i as u8 + 1);
            code += 1;
            k += 1;
        }
        code <<= 1;
    }
    out
}

struct Bits {
    out: Vec<u8>,
    acc: u32,
    n: u32,
}

impl Bits {
    fn put(&mut self, value: u32, width: u32) {
        for i in (0..width).rev() {
            self.acc = (self.acc << 1) | ((value >> i) & 1);
            self.n += 1;
            if self.n == 8 {
                self.byte(self.acc as u8);
                self.acc = 0;
                self.n = 0;
            }
        }
    }

    fn byte(&mut self, b: u8) {
        self.out.push(b);
        if b == 0xff {
            self.out.push(0);
        }
    }

    /// Pads the last byte with ones, as T.81 F.1.2.3 asks.
    fn flush(&mut self) {
        if self.n > 0 {
            let pad = 8 - self.n;
            self.put((1 << pad) - 1, pad);
        }
    }
}

fn magnitude(v: i32) -> (u32, u32) {
    let size = 32 - v.unsigned_abs().leading_zeros();
    let bits = if v < 0 { (v - 1) as u32 & ((1 << size) - 1) } else { v as u32 };
    (size, bits)
}

struct Component {
    id: u8,
    h: usize,
    v: usize,
    /// Quantised coefficients in zigzag order, block by block over the whole MCU grid.
    blocks: Vec<[i32; 64]>,
    blocks_wide: usize,
    /// The blocks a scan of this component alone covers: the component's own size, not the MCU grid's.
    own_wide: usize,
    own_high: usize,
    table: usize,
}

fn fdct(block: &[f64; 64]) -> [f64; 64] {
    let mut out = [0.0; 64];
    for v in 0..8 {
        for u in 0..8 {
            let mut s = 0.0;
            for y in 0..8 {
                for x in 0..8 {
                    s += block[y * 8 + x]
                        * (((2 * x + 1) as f64 * u as f64 * std::f64::consts::PI) / 16.0).cos()
                        * (((2 * y + 1) as f64 * v as f64 * std::f64::consts::PI) / 16.0).cos();
                }
            }
            let cu = if u == 0 { std::f64::consts::FRAC_1_SQRT_2 } else { 1.0 };
            let cv = if v == 0 { std::f64::consts::FRAC_1_SQRT_2 } else { 1.0 };
            out[v * 8 + u] = 0.25 * cu * cv * s;
        }
    }
    out
}

fn quant_table(base: &[u32; 64], quality: u32) -> [u32; 64] {
    let q = quality.clamp(1, 100);
    let scale = if q < 50 { 5000 / q } else { 200 - 2 * q };
    base.map(|v| ((v * scale + 50) / 100).clamp(1, 255))
}

/// Encodes RGB rows as a JPEG file.
pub fn encode(rgb: &[u8], o: &Options) -> Vec<u8> {
    let (w, h) = (o.width, o.height);
    assert!(w > 0 && h > 0 && rgb.len() == w * h * 3);
    let quant = [quant_table(&LUMA_Q, o.quality), quant_table(&CHROMA_Q, o.quality)];
    let planes: Vec<Vec<f64>> = {
        let px = |i: usize| (rgb[3 * i] as f64, rgb[3 * i + 1] as f64, rgb[3 * i + 2] as f64);
        let y: Vec<f64> = (0..w * h).map(|i| { let (r, g, b) = px(i); 0.299 * r + 0.587 * g + 0.114 * b }).collect();
        if o.sampling == Sampling::Grey {
            vec![y]
        } else {
            let cb = (0..w * h).map(|i| { let (r, g, b) = px(i); -0.168736 * r - 0.331264 * g + 0.5 * b + 128.0 }).collect();
            let cr = (0..w * h).map(|i| { let (r, g, b) = px(i); 0.5 * r - 0.418688 * g - 0.081312 * b + 128.0 }).collect();
            vec![y, cb, cr]
        }
    };
    let (hmax, vmax) = if o.sampling == Sampling::S420 { (2, 2) } else { (1, 1) };
    let (mcu_w, mcu_h) = (8 * hmax, 8 * vmax);
    let (mcus_x, mcus_y) = (w.div_ceil(mcu_w), h.div_ceil(mcu_h));

    let mut comps: Vec<Component> = planes
        .iter()
        .enumerate()
        .map(|(i, plane)| {
            let (ch, cv) = if i == 0 { (hmax, vmax) } else { (1, 1) };
            let (sx, sy) = (hmax / ch, vmax / cv);
            let (bw, bh) = (mcus_x * ch, mcus_y * cv);
            // Downsample by averaging, replicating the last row and column into the padding.
            let sample = |x: usize, y: usize| -> f64 {
                let mut s = 0.0;
                for dy in 0..sy {
                    for dx in 0..sx {
                        let (px, py) = ((x * sx + dx).min(w - 1), (y * sy + dy).min(h - 1));
                        s += plane[py * w + px];
                    }
                }
                s / (sx * sy) as f64
            };
            let q = &quant[(i > 0) as usize];
            let mut blocks = Vec::with_capacity(bw * bh);
            for by in 0..bh {
                for bx in 0..bw {
                    let mut b = [0.0; 64];
                    for y in 0..8 {
                        for x in 0..8 {
                            b[y * 8 + x] = sample(bx * 8 + x, by * 8 + y) - 128.0;
                        }
                    }
                    let f = fdct(&b);
                    let mut z = [0i32; 64];
                    for k in 0..64 {
                        z[k] = (f[ZIGZAG[k]] / q[ZIGZAG[k]] as f64).round() as i32;
                    }
                    blocks.push(z);
                }
            }
            let (cw, chh) = ((w * ch).div_ceil(hmax), (h * cv).div_ceil(vmax));
            Component { id: i as u8 + 1, h: ch, v: cv, blocks, blocks_wide: bw, own_wide: cw.div_ceil(8), own_high: chh.div_ceil(8), table: (i > 0) as usize }
        })
        .collect();

    let mut out = vec![0xff, 0xd8];
    let segment = |out: &mut Vec<u8>, marker: u8, body: &[u8]| {
        out.extend_from_slice(&[0xff, marker]);
        out.extend_from_slice(&((body.len() + 2) as u16).to_be_bytes());
        out.extend_from_slice(body);
    };
    segment(&mut out, 0xe0, b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0");
    for (t, q) in quant.iter().enumerate().take(if o.sampling == Sampling::Grey { 1 } else { 2 }) {
        let mut body = vec![t as u8];
        body.extend(ZIGZAG.iter().map(|&k| q[k] as u8));
        segment(&mut out, 0xdb, &body);
    }
    let mut sof = vec![8];
    sof.extend_from_slice(&(h as u16).to_be_bytes());
    sof.extend_from_slice(&(w as u16).to_be_bytes());
    sof.push(comps.len() as u8);
    for c in &comps {
        sof.extend_from_slice(&[c.id, (c.h << 4 | c.v) as u8, c.table as u8]);
    }
    segment(&mut out, if o.progressive { 0xc2 } else { 0xc0 }, &sof);
    let tables = [(0x00, &DC_LUMA), (0x10, &AC_LUMA), (0x01, &DC_CHROMA), (0x11, &AC_CHROMA)];
    for (class, t) in tables.iter().take(if o.sampling == Sampling::Grey { 2 } else { 4 }) {
        let mut body = vec![*class];
        body.extend_from_slice(&t.0);
        body.extend_from_slice(t.1);
        segment(&mut out, 0xc4, &body);
    }
    if o.restart > 0 {
        segment(&mut out, 0xdd, &o.restart.to_be_bytes());
    }

    let dc = [codes(&DC_LUMA), codes(&DC_CHROMA)];
    let ac = [codes(&AC_LUMA), codes(&AC_CHROMA)];
    let all: Vec<usize> = (0..comps.len()).collect();
    let scans: Vec<(Vec<usize>, usize, usize)> = if o.progressive {
        let mut s = vec![(all.clone(), 0, 0)];
        s.extend(all.iter().map(|&c| (vec![c], 1, 63)));
        s
    } else if o.separate_scans {
        all.iter().map(|&c| (vec![c], 0, 63)).collect()
    } else {
        vec![(all.clone(), 0, 63)]
    };
    for (members, ss, se) in scans {
        let mut sos = vec![members.len() as u8];
        for &c in &members {
            let t = comps[c].table as u8;
            sos.extend_from_slice(&[comps[c].id, t << 4 | t]);
        }
        sos.extend_from_slice(&[ss as u8, se as u8, 0]);
        segment(&mut out, 0xda, &sos);

        // The scan's units: an MCU of every member's blocks, or one block of a lone component in its own order.
        let units: Vec<Vec<(usize, usize)>> = if members.len() == 1 {
            let (ci, c) = (members[0], &comps[members[0]]);
            (0..c.own_high).flat_map(|y| (0..c.own_wide).map(move |x| vec![(ci, y * c.blocks_wide + x)])).collect()
        } else {
            let mut v = Vec::new();
            for my in 0..mcus_y {
                for mx in 0..mcus_x {
                    let mut unit = Vec::new();
                    for &ci in &members {
                        let c = &comps[ci];
                        for by in 0..c.v {
                            for bx in 0..c.h {
                                unit.push((ci, (my * c.v + by) * c.blocks_wide + mx * c.h + bx));
                            }
                        }
                    }
                    v.push(unit);
                }
            }
            v
        };
        let mut bits = Bits { out: Vec::new(), acc: 0, n: 0 };
        let mut pred = vec![0i32; comps.len()];
        for (i, unit) in units.iter().enumerate() {
            if o.restart > 0 && i > 0 && i % o.restart as usize == 0 {
                bits.flush();
                let rst = 0xd0 + ((i / o.restart as usize - 1) % 8) as u8;
                bits.out.extend_from_slice(&[0xff, rst]);
                pred.iter_mut().for_each(|p| *p = 0);
            }
            for &(ci, bi) in unit {
                let c = &mut comps[ci];
                let z = &c.blocks[bi];
                if ss == 0 {
                    let (size, v) = magnitude(z[0] - pred[ci]);
                    pred[ci] = z[0];
                    let (code, len) = dc[c.table][size as usize];
                    bits.put(code as u32, len as u32);
                    bits.put(v, size);
                }
                if se > 0 {
                    let mut run = 0;
                    let last = (ss.max(1)..=se).rev().find(|&k| z[k] != 0);
                    for k in ss.max(1)..=se {
                        if Some(k) > last {
                            break;
                        }
                        if z[k] == 0 {
                            run += 1;
                            continue;
                        }
                        while run > 15 {
                            let (code, len) = ac[c.table][0xf0];
                            bits.put(code as u32, len as u32);
                            run -= 16;
                        }
                        let (size, v) = magnitude(z[k]);
                        let (code, len) = ac[c.table][(run << 4 | size) as usize];
                        bits.put(code as u32, len as u32);
                        bits.put(v, size);
                        run = 0;
                    }
                    if last != Some(se) {
                        let (code, len) = ac[c.table][0];
                        bits.put(code as u32, len as u32);
                    }
                }
            }
        }
        bits.flush();
        out.extend_from_slice(&bits.out);
    }
    out.extend_from_slice(&[0xff, 0xd9]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn markers(f: &[u8]) -> Vec<u8> {
        let mut v = Vec::new();
        let mut at = 2;
        while at + 4 <= f.len() && f[at] == 0xff {
            let m = f[at + 1];
            v.push(m);
            if m == 0xda {
                break;
            }
            at += 2 + u16::from_be_bytes([f[at + 2], f[at + 3]]) as usize;
        }
        v
    }

    #[test]
    fn a_baseline_file_has_its_segments_in_order_and_ends_with_eoi() {
        let o = Options { width: 40, height: 24, restart: 2, ..Options::default() };
        let f = encode(&picture(40, 24, 0), &o);
        assert_eq!(&f[..2], &[0xff, 0xd8]);
        assert_eq!(&f[f.len() - 2..], &[0xff, 0xd9]);
        assert_eq!(markers(&f), [0xe0, 0xdb, 0xdb, 0xc0, 0xc4, 0xc4, 0xc4, 0xc4, 0xdd, 0xda]);
        // 3 x 2 MCUs with a restart every 2: two restart markers, RST0 and RST1.
        let rst: Vec<u8> = f.windows(2).filter(|w| w[0] == 0xff && (0xd0..=0xd7).contains(&w[1])).map(|w| w[1]).collect();
        assert_eq!(rst, [0xd0, 0xd1]);
    }

    #[test]
    fn a_progressive_file_has_a_dc_scan_and_one_ac_scan_a_component() {
        let o = Options { width: 33, height: 17, progressive: true, ..Options::default() };
        let f = encode(&picture(33, 17, 0), &o);
        assert!(markers(&f).contains(&0xc2));
        let scans = f.windows(2).filter(|w| w == &[0xff, 0xda]).count();
        assert_eq!(scans, 4);
    }

    /// Decodes with the image crate and compares with the picture, luminance pixel by pixel.
    fn decodes_close_to_the_picture(o: Options) {
        let rgb = picture(o.width, o.height, 0);
        let f = encode(&rgb, &o);
        let img = image::load_from_memory_with_format(&f, image::ImageFormat::Jpeg).expect("decodes").to_rgb8();
        assert_eq!((img.width() as usize, img.height() as usize), (o.width, o.height));
        let luma = |p: &[u8]| 0.299 * p[0] as f64 + 0.587 * p[1] as f64 + 0.114 * p[2] as f64;
        let diffs: Vec<f64> =
            rgb.chunks(3).zip(img.pixels()).map(|(a, b)| (luma(a) - luma(&b.0)).abs()).collect();
        let mean = diffs.iter().sum::<f64>() / diffs.len() as f64;
        assert!(mean < 4.0, "{o:?}: mean luminance error {mean}");
    }

    #[test]
    fn every_kind_of_file_decodes_to_the_picture_with_another_decoder() {
        for sampling in [Sampling::S420, Sampling::S444, Sampling::Grey] {
            for (w, h) in [(64, 64), (75, 50), (130, 97)] {
                let base = Options { width: w, height: h, sampling, ..Options::default() };
                decodes_close_to_the_picture(base);
                decodes_close_to_the_picture(Options { restart: 3, ..base });
                decodes_close_to_the_picture(Options { progressive: true, ..base });
                // Not separate_scans: the image crate's decoder, zune-jpeg 0.5, gets a baseline file with one scan
                // a component wrong, where macOS's decoder shows the same picture as the interleaved file.
            }
        }
    }
}
