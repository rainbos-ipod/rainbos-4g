//! Generated album covers, embedded in MP3s the way iTunes embeds them: an ID3v2.3 tag in front of the audio with
//! one `APIC` frame, a front cover, holding a PNG.
//!
//! Each cover is 64 x 64 8-bit greyscale: a black border four pixels wide around a 4 x 4 grid of cells in four
//! shades, white, light grey, dark grey and black, picked from the album's number, with the top left cell white. So
//! every album's cover is its own and each has black and white in it. The PNG is stored, not compressed, so it
//! needs no deflate encoder.

use crate::rng::Rng;

pub const SIDE: usize = 64;
const BORDER: usize = 4;
const SHADES: [u8; 4] = [255, 170, 85, 0];

/// The cover of album number `album`, as greyscale pixels, row by row.
pub fn pixels(album: usize) -> Vec<u8> {
    let mut bits = Rng::new(0xc0e5 ^ album as u64).next();
    let mut cells = [0u8; 16];
    for c in cells.iter_mut().skip(1) {
        *c = SHADES[(bits & 3) as usize];
        bits >>= 2;
    }
    cells[0] = 255;
    let cell = (SIDE - 2 * BORDER) / 4;
    let mut px = vec![0u8; SIDE * SIDE];
    for y in BORDER..SIDE - BORDER {
        for x in BORDER..SIDE - BORDER {
            px[y * SIDE + x] = cells[(y - BORDER) / cell * 4 + (x - BORDER) / cell];
        }
    }
    px
}

fn crc32(bytes: &[u8]) -> u32 {
    let mut c = !0u32;
    for &b in bytes {
        c ^= b as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { 0xedb8_8320 ^ (c >> 1) } else { c >> 1 };
        }
    }
    !c
}

pub(crate) fn png_chunk(out: &mut Vec<u8>, kind: &[u8; 4], data: &[u8]) {
    out.extend_from_slice(&(data.len() as u32).to_be_bytes());
    let start = out.len();
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let crc = crc32(&out[start..]);
    out.extend_from_slice(&crc.to_be_bytes());
}

/// A greyscale PNG of `side` x `side` pixels, its image data in stored deflate blocks.
pub fn png(side: usize, px: &[u8]) -> Vec<u8> {
    let mut raw = Vec::with_capacity(side * (side + 1));
    for row in px.chunks(side) {
        raw.push(0); // filter: none
        raw.extend_from_slice(row);
    }
    let mut z = vec![0x78, 0x01];
    let blocks: Vec<&[u8]> = raw.chunks(0xffff).collect();
    for (i, block) in blocks.iter().enumerate() {
        z.push((i + 1 == blocks.len()) as u8);
        z.extend_from_slice(&(block.len() as u16).to_le_bytes());
        z.extend_from_slice(&(!(block.len() as u16)).to_le_bytes());
        z.extend_from_slice(block);
    }
    let (mut a, mut b) = (1u32, 0u32);
    for &x in &raw {
        a = (a + x as u32) % 65521;
        b = (b + a) % 65521;
    }
    z.extend_from_slice(&(b << 16 | a).to_be_bytes());

    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    let mut ihdr = Vec::new();
    ihdr.extend_from_slice(&(side as u32).to_be_bytes());
    ihdr.extend_from_slice(&(side as u32).to_be_bytes());
    ihdr.extend_from_slice(&[8, 0, 0, 0, 0]); // 8 bits, greyscale, deflate, adaptive filters, no interlace
    png_chunk(&mut out, b"IHDR", &ihdr);
    png_chunk(&mut out, b"IDAT", &z);
    png_chunk(&mut out, b"IEND", &[]);
    out
}

/// The MIME type of a picture file, from its first bytes: JPEG, or else PNG.
fn mime(picture: &[u8]) -> &'static [u8] {
    if picture.starts_with(&[0xff, 0xd8]) {
        b"image/jpeg\0"
    } else {
        b"image/png\0"
    }
}

/// An ID3v2.3 tag holding `picture`, a PNG or a JPEG, as the front cover.
pub fn id3_tag(picture: &[u8]) -> Vec<u8> {
    let mut body = vec![0u8]; // Latin-1 text
    body.extend_from_slice(mime(picture));
    body.push(3); // front cover
    body.extend_from_slice(b"\0"); // no description
    body.extend_from_slice(picture);
    let mut frame = b"APIC".to_vec();
    frame.extend_from_slice(&(body.len() as u32).to_be_bytes());
    frame.extend_from_slice(&[0, 0]);
    frame.extend_from_slice(&body);
    let n = frame.len();
    let mut tag = b"ID3\x03\x00\x00".to_vec();
    tag.extend_from_slice(&[(n >> 21) as u8 & 0x7f, (n >> 14) as u8 & 0x7f, (n >> 7) as u8 & 0x7f, n as u8 & 0x7f]);
    tag.extend_from_slice(&frame);
    tag
}

/// The file every song of album number `album` gets: its cover's tag, then `audio`.
pub fn mp3(album: usize, audio: &[u8]) -> Vec<u8> {
    let mut f = id3_tag(&png(SIDE, &pixels(album)));
    f.extend_from_slice(audio);
    f
}

/// An MP3 of `audio` whose tag holds `picture`, a picture file of any kind, as the front cover.
pub fn mp3_with(picture: &[u8], audio: &[u8]) -> Vec<u8> {
    let mut f = id3_tag(picture);
    f.extend_from_slice(audio);
    f
}

fn atom(kind: &[u8; 4], body: &[u8]) -> Vec<u8> {
    let mut v = ((body.len() + 8) as u32).to_be_bytes().to_vec();
    v.extend_from_slice(kind);
    v.extend_from_slice(body);
    v
}

/// An MP4 file shaped as iTunes stores a cover in an AAC song: `ftyp`, then `moov/udta/meta/ilst/covr/data`
/// holding `picture`, typed 13 for JPEG or 14 for PNG. It has no track and no audio, so it does not play; it is
/// for readers of the cover.
pub fn m4a(picture: &[u8]) -> Vec<u8> {
    let kind: u32 = if picture.starts_with(&[0xff, 0xd8]) { 13 } else { 14 };
    let mut data = kind.to_be_bytes().to_vec();
    data.extend_from_slice(&0u32.to_be_bytes());
    data.extend_from_slice(picture);
    let ilst = atom(b"ilst", &atom(b"covr", &atom(b"data", &data)));
    let mut hdlr = vec![0u8; 8];
    hdlr.extend_from_slice(b"mdirappl");
    hdlr.extend_from_slice(&[0u8; 9]);
    let mut meta = vec![0u8; 4];
    meta.extend(atom(b"hdlr", &hdlr));
    meta.extend(ilst);
    let mut f = atom(b"ftyp", b"M4A \0\0\0\0M4A mp42isom");
    f.extend(atom(b"moov", &atom(b"udta", &atom(b"meta", &meta))));
    f.extend(atom(b"mdat", &[]));
    f
}
