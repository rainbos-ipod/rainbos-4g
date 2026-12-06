//! PNG covers for the player's Update Album Art: the picture jpeg.rs draws, in any of PNG's colour types at 8 or 16
//! bits, each row with a chosen filter or the five in turn, Adam7-interlaced if asked, and its image data in stored,
//! fixed-Huffman or dynamic-Huffman deflate blocks. Output depends only on the options.

use crate::cover::png_chunk;
use miniz_oxide::deflate::core::{compress, create_comp_flags_from_zip_params, CompressorOxide, TDEFLFlush, TDEFLStatus};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Colour {
    Grey,
    Rgb,
    Palette,
    GreyAlpha,
    Rgba,
}

impl Colour {
    fn code(self) -> u8 {
        match self {
            Colour::Grey => 0,
            Colour::Rgb => 2,
            Colour::Palette => 3,
            Colour::GreyAlpha => 4,
            Colour::Rgba => 6,
        }
    }

    fn channels(self) -> usize {
        match self {
            Colour::Grey | Colour::Palette => 1,
            Colour::GreyAlpha => 2,
            Colour::Rgb => 3,
            Colour::Rgba => 4,
        }
    }
}

/// A row's filter, or `Cycle` for none, sub, up, average and Paeth in turn from the first row.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Filter {
    None,
    Sub,
    Up,
    Average,
    Paeth,
    Cycle,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Deflate {
    Stored,
    Fixed,
    Dynamic,
}

#[derive(Clone, Copy, Debug)]
pub struct Options {
    pub width: usize,
    pub height: usize,
    pub colour: Colour,
    /// 8 or 16; a palette is 8.
    pub depth: u8,
    pub filter: Filter,
    pub deflate: Deflate,
    pub interlace: bool,
    /// Grain, as jpeg::picture takes it.
    pub noise: u32,
}

impl Default for Options {
    fn default() -> Options {
        Options {
            width: 300,
            height: 300,
            colour: Colour::Rgb,
            depth: 8,
            filter: Filter::Cycle,
            deflate: Deflate::Dynamic,
            interlace: false,
            noise: 0,
        }
    }
}

/// The palette: 3 bits of red, 3 of green and 2 of blue.
pub fn palette() -> Vec<[u8; 3]> {
    (0..256u32).map(|i| [((i >> 5) * 255 / 7) as u8, ((i >> 2 & 7) * 255 / 7) as u8, ((i & 3) * 85) as u8]).collect()
}

/// The pixel at x, y of an RGB picture as the samples of `colour`, each 0 to 65535 at 16 bits: the grey is
/// luminance, the palette index the nearest of palette(), the alpha a pattern.
fn samples(colour: Colour, depth: u8, rgb: &[u8], x: usize, y: usize) -> Vec<u16> {
    let (r, g, b) = (rgb[0] as u32, rgb[1] as u32, rgb[2] as u32);
    let grey = ((54 * r + 183 * g + 19 * b + 128) >> 8) as u16;
    let alpha = ((x * 5 + y * 3) & 0xff) as u16;
    let v: Vec<u16> = match colour {
        Colour::Grey => vec![grey],
        Colour::Rgb => vec![r as u16, g as u16, b as u16],
        Colour::Palette => return vec![((r * 7 + 127) / 255 << 5 | (g * 7 + 127) / 255 << 2 | (b + 42) / 85) as u16],
        Colour::GreyAlpha => vec![grey, alpha],
        Colour::Rgba => vec![r as u16, g as u16, b as u16, alpha],
    };
    if depth == 16 {
        let low = ((x * 37 + y * 11) & 0xff) as u16;
        v.into_iter().map(|s| s << 8 | low).collect()
    } else {
        v
    }
}

fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let p = a as i32 + b as i32 - c as i32;
    let (pa, pb, pc) = ((p - a as i32).abs(), (p - b as i32).abs(), (p - c as i32).abs());
    if pa <= pb && pa <= pc {
        a
    } else if pb <= pc {
        b
    } else {
        c
    }
}

/// One row, filtered against the row above it, `prev`, empty for the first row of a pass.
fn filter_row(out: &mut Vec<u8>, kind: u8, row: &[u8], prev: &[u8], bpp: usize) {
    out.push(kind);
    for i in 0..row.len() {
        let a = if i >= bpp { row[i - bpp] } else { 0 };
        let b = prev.get(i).copied().unwrap_or(0);
        let c = if i >= bpp { prev.get(i - bpp).copied().unwrap_or(0) } else { 0 };
        let predicted = match kind {
            0 => 0,
            1 => a,
            2 => b,
            3 => ((a as u32 + b as u32) / 2) as u8,
            _ => paeth(a, b, c),
        };
        out.push(row[i].wrapping_sub(predicted));
    }
}

/// Adam7: each pass's first column and row and its steps.
const PASSES: [(usize, usize, usize, usize); 7] =
    [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)];

fn zlib(raw: &[u8], deflate: Deflate) -> Vec<u8> {
    let (level, strategy) = match deflate {
        Deflate::Stored => (0, 0),
        Deflate::Fixed => (6, 4),
        Deflate::Dynamic => (6, 0),
    };
    let mut c = CompressorOxide::new(create_comp_flags_from_zip_params(level, 1, strategy));
    let mut out = vec![0u8; raw.len() + raw.len() / 8 + 64];
    let (status, _, n) = compress(&mut c, raw, &mut out, TDEFLFlush::Finish);
    assert_eq!(status, TDEFLStatus::Done, "the output buffer holds the whole stream");
    out.truncate(n);
    out
}

/// A PNG of the picture jpeg::picture draws at the options' size.
pub fn encode(o: &Options) -> Vec<u8> {
    assert!(o.depth == 8 || (o.depth == 16 && o.colour != Colour::Palette));
    let rgb = crate::jpeg::picture(o.width, o.height, o.noise);
    let bytes = o.depth as usize / 8;
    let bpp = o.colour.channels() * bytes;
    let passes: &[(usize, usize, usize, usize)] = if o.interlace { &PASSES } else { &[(0, 0, 1, 1)] };
    let mut raw = Vec::new();
    let mut n = 0;
    for &(x0, y0, dx, dy) in passes {
        if x0 >= o.width || y0 >= o.height {
            continue;
        }
        let mut prev = Vec::new();
        for y in (y0..o.height).step_by(dy) {
            let mut row = Vec::new();
            for x in (x0..o.width).step_by(dx) {
                let at = (y * o.width + x) * 3;
                for s in samples(o.colour, o.depth, &rgb[at..at + 3], x, y) {
                    if bytes == 2 {
                        row.extend_from_slice(&s.to_be_bytes());
                    } else {
                        row.push(s as u8);
                    }
                }
            }
            let kind = match o.filter {
                Filter::None => 0,
                Filter::Sub => 1,
                Filter::Up => 2,
                Filter::Average => 3,
                Filter::Paeth => 4,
                Filter::Cycle => (n % 5) as u8,
            };
            filter_row(&mut raw, kind, &row, &prev, bpp);
            prev = row;
            n += 1;
        }
    }

    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    let mut ihdr = Vec::new();
    ihdr.extend_from_slice(&(o.width as u32).to_be_bytes());
    ihdr.extend_from_slice(&(o.height as u32).to_be_bytes());
    ihdr.extend_from_slice(&[o.depth, o.colour.code(), 0, 0, o.interlace as u8]);
    png_chunk(&mut out, b"IHDR", &ihdr);
    if o.colour == Colour::Palette {
        png_chunk(&mut out, b"PLTE", &palette().concat());
    }
    // A chunk the reader steps over, and the image data split across two IDAT chunks.
    png_chunk(&mut out, b"tEXt", b"Software\0testlib");
    let z = zlib(&raw, o.deflate);
    let half = z.len() / 2;
    png_chunk(&mut out, b"IDAT", &z[..half]);
    png_chunk(&mut out, b"IDAT", &z[half..]);
    png_chunk(&mut out, b"IEND", &[]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The deflate block types in a zlib stream's first block header.
    fn first_block_type(png: &[u8]) -> u8 {
        let at = png.windows(4).position(|w| w == b"IDAT").unwrap() + 4;
        (png[at + 2] >> 1) & 3
    }

    #[test]
    fn every_kind_of_file_decodes_with_another_decoder_to_the_samples_it_was_made_from() {
        let colours = [Colour::Grey, Colour::Rgb, Colour::Palette, Colour::GreyAlpha, Colour::Rgba];
        for colour in colours {
            for depth in [8u8, 16] {
                if colour == Colour::Palette && depth == 16 {
                    continue;
                }
                // Without grain, so the fixed codes beat stored blocks, which the encoder would take instead.
                for (interlace, deflate, noise) in
                    [(false, Deflate::Dynamic, 8), (true, Deflate::Fixed, 0), (false, Deflate::Stored, 8)]
                {
                    let o = Options { width: 37, height: 21, colour, depth, interlace, deflate, noise, ..Options::default() };
                    let f = encode(&o);
                    let mut d = ::png::Decoder::new(&f[..]);
                    d.set_transformations(::png::Transformations::IDENTITY);
                    let mut r = d.read_info().expect("a PNG");
                    let mut buf = vec![0; r.output_buffer_size()];
                    let info = r.next_frame(&mut buf).expect("decodes");
                    assert_eq!((info.width, info.height), (37, 21));
                    assert_eq!(r.info().interlaced, interlace);
                    let rgb = crate::jpeg::picture(37, 21, noise);
                    let mut want = Vec::new();
                    for y in 0..21 {
                        for x in 0..37 {
                            for s in samples(colour, depth, &rgb[(y * 37 + x) * 3..][..3], x, y) {
                                if depth == 16 {
                                    want.extend_from_slice(&s.to_be_bytes());
                                } else {
                                    want.push(s as u8);
                                }
                            }
                        }
                    }
                    assert_eq!(&buf[..info.buffer_size()], &want[..], "{o:?}");
                    let block = first_block_type(&f);
                    assert_eq!(block, match deflate { Deflate::Stored => 0, Deflate::Fixed => 1, Deflate::Dynamic => 2 }, "{o:?}");
                }
            }
        }
    }
}
