//! Songs with lyrics, stored as taggers store them: `USLT` in an MP3's ID3v2 tag, in each text encoding, with and
//! without unsynchronisation, and `©lyr` under `moov/udta/meta/ilst` in an AAC `.m4a`. 3.1.1 reads neither; the
//! Lyrics extension does.

use crate::cover;
use crate::mp3;
use crate::mp4::Book;

/// With `lyrics`: the album and artist of [`set`]'s songs.
pub const ALBUM: &str = "Lyrics";
pub const ARTIST: &str = "Rainbow Test Lyrics";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Encoding {
    Latin1,
    /// UTF-16 with a byte order mark, little-endian as Windows taggers write it.
    Utf16Bom,
    /// UTF-16BE without a mark, ID3v2.4 only.
    Utf16Be,
    /// UTF-8, ID3v2.4 only.
    Utf8,
}

impl Encoding {
    fn byte(self) -> u8 {
        match self {
            Encoding::Latin1 => 0,
            Encoding::Utf16Bom => 1,
            Encoding::Utf16Be => 2,
            Encoding::Utf8 => 3,
        }
    }

    /// `text` and its terminator.
    fn terminated(self, text: &str) -> Vec<u8> {
        let mut v = self.encode(text);
        v.extend_from_slice(if matches!(self, Encoding::Latin1 | Encoding::Utf8) { &[0][..] } else { &[0, 0][..] });
        v
    }

    fn encode(self, text: &str) -> Vec<u8> {
        match self {
            Encoding::Latin1 => text.chars().map(|c| if (c as u32) < 0x100 { c as u8 } else { b'?' }).collect(),
            Encoding::Utf16Bom => {
                let mut v = vec![0xff, 0xfe];
                text.encode_utf16().for_each(|u| v.extend_from_slice(&u.to_le_bytes()));
                v
            }
            Encoding::Utf16Be => text.encode_utf16().flat_map(|u| u.to_be_bytes()).collect(),
            Encoding::Utf8 => text.as_bytes().to_vec(),
        }
    }
}

/// A `USLT` frame's body: the encoding, the language, a descriptor and the lyrics.
pub fn uslt(encoding: Encoding, descriptor: &str, text: &str) -> Vec<u8> {
    let mut v = vec![encoding.byte()];
    v.extend_from_slice(b"eng");
    v.extend(encoding.terminated(descriptor));
    v.extend(encoding.encode(text));
    v
}

/// A `TIT2` frame's body, the title in Latin-1.
pub fn tit2(title: &str) -> Vec<u8> {
    let mut v = vec![0];
    v.extend(Encoding::Latin1.encode(title));
    v
}

/// ID3 unsynchronisation: a zero after every 0xff that a zero or a byte from 0xe0 follows, and after a final 0xff.
pub fn unsynchronise(data: &[u8]) -> Vec<u8> {
    let mut v = Vec::with_capacity(data.len() + data.len() / 64);
    for (i, &b) in data.iter().enumerate() {
        v.push(b);
        if b == 0xff && data.get(i + 1).is_none_or(|&n| n == 0 || n >= 0xe0) {
            v.push(0);
        }
    }
    v
}

fn syncsafe(n: usize) -> [u8; 4] {
    [(n >> 21) as u8 & 0x7f, (n >> 14) as u8 & 0x7f, (n >> 7) as u8 & 0x7f, n as u8 & 0x7f]
}

/// How a tag is written.
#[derive(Clone, Copy, Debug, Default)]
pub struct Tag {
    /// 3 or 4.
    pub version: u8,
    /// Unsynchronise the whole tag after its header (v2.3's way; the header flag says so).
    pub unsync: bool,
    /// An extended header, of v2.3's form, before the frames.
    pub extended: bool,
}

/// One frame: its ID and body, and for v2.4 whether the frame alone is unsynchronised, with a data length
/// indicator, as the frame's own flags say.
pub struct Frame {
    pub id: [u8; 4],
    pub body: Vec<u8>,
    pub unsync: bool,
}

impl Frame {
    pub fn new(id: &[u8; 4], body: Vec<u8>) -> Frame {
        Frame { id: *id, body, unsync: false }
    }
}

/// An ID3v2 tag of `frames` and 64 bytes of padding.
pub fn id3(tag: Tag, frames: &[Frame]) -> Vec<u8> {
    let mut body = Vec::new();
    if tag.extended {
        body.extend_from_slice(&6u32.to_be_bytes());
        body.extend_from_slice(&[0, 0]);
        body.extend_from_slice(&64u32.to_be_bytes());
    }
    for f in frames {
        let (data, flags) = if tag.version == 4 && f.unsync {
            let mut d = syncsafe(f.body.len()).to_vec();
            d.extend(unsynchronise(&f.body));
            (d, [0, 0x03])
        } else {
            (f.body.clone(), [0, 0])
        };
        body.extend_from_slice(&f.id);
        let size = if tag.version == 4 { syncsafe(data.len()) } else { (data.len() as u32).to_be_bytes() };
        body.extend_from_slice(&size);
        body.extend_from_slice(&flags);
        body.extend(data);
    }
    body.resize(body.len() + 64, 0);
    if tag.unsync {
        body = unsynchronise(&body);
    }
    let flags = (tag.unsync as u8) << 7 | (tag.extended as u8) << 6;
    let mut v = vec![b'I', b'D', b'3', tag.version, 0, flags];
    v.extend_from_slice(&syncsafe(body.len()));
    v.extend(body);
    v
}

fn atom(kind: &[u8; 4], body: &[u8]) -> Vec<u8> {
    let mut v = ((body.len() + 8) as u32).to_be_bytes().to_vec();
    v.extend_from_slice(kind);
    v.extend_from_slice(body);
    v
}

/// `udta/meta/ilst/©lyr/data` holding `text` as UTF-8, type 1, as iTunes writes it.
pub fn udta(text: &str) -> Vec<u8> {
    let mut data = 1u32.to_be_bytes().to_vec();
    data.extend_from_slice(&0u32.to_be_bytes());
    data.extend_from_slice(text.as_bytes());
    let mut hdlr = vec![0u8; 8];
    hdlr.extend_from_slice(b"mdirappl");
    hdlr.extend_from_slice(&[0u8; 9]);
    let mut meta = vec![0u8; 4];
    meta.extend(atom(b"hdlr", &hdlr));
    meta.extend(atom(b"ilst", &atom(b"\xa9lyr", &atom(b"data", &data))));
    atom(b"udta", &atom(b"meta", &meta))
}

/// One of [`set`]'s songs: its title, its file and whether that is AAC.
pub struct Song {
    pub title: &'static str,
    pub file: Vec<u8>,
    pub aac: bool,
    pub length_ms: u32,
}

/// The lines of the long song: `n` lines, each numbered, so a screen shows how far it has scrolled.
pub fn long_text(n: usize) -> String {
    (1..=n).map(|i| format!("Line {i:03} of the long song goes on\n")).collect()
}

/// Lines in the long song: about 11 KB, more than the Lyrics extension shows.
pub const LONG_LINES: usize = 300;

/// The songs `--lyrics` adds, each `seconds` long, in this order:
///
/// - Short Lyrics: ID3v2.3, Latin-1 with accents, lines ending CR LF, after a `TIT2`;
/// - Long Lyrics: ID3v2.4, UTF-8, [`LONG_LINES`] numbered lines ending LF, after a cover in `APIC`;
/// - UTF-16 Lyrics: ID3v2.3, the whole tag unsynchronised and an extended header, UTF-16 with a byte order mark
///   and a descriptor, lines ending CR;
/// - UTF-16BE Lyrics: ID3v2.4, the frame alone unsynchronised with a data length indicator, UTF-16BE;
/// - AAC Lyrics: an AAC `.m4a`, `©lyr` in UTF-8, lines ending LF;
/// - No Lyrics: ID3v2.3 with a `TIT2` and a cover and no `USLT`.
pub fn set(seconds: u32) -> Vec<Song> {
    let silent = mp3::silent(seconds * 1000);
    let mp3 = |title, tag: Vec<u8>| {
        let mut file = tag;
        file.extend_from_slice(&silent.bytes);
        Song { title, file, aac: false, length_ms: silent.length_ms }
    };
    let v23 = Tag { version: 3, ..Tag::default() };
    let v24 = Tag { version: 4, ..Tag::default() };
    let picture = cover::png(cover::SIDE, &cover::pixels(0));
    let apic = || {
        let mut b = vec![0u8];
        b.extend_from_slice(b"image/png\0\x03\0");
        b.extend_from_slice(&picture);
        Frame::new(b"APIC", b)
    };
    let book = Book { hours: 0, seconds, sample_rate: 22050, channels: 1, mdhd_v1: false };
    vec![
        mp3(
            "Short Lyrics",
            id3(v23, &[
                Frame::new(b"TIT2", tit2("Short Lyrics")),
                Frame::new(
                    b"USLT",
                    uslt(Encoding::Latin1, "", "Caf\u{e9} au lait\r\nSe\u{f1}or \u{fc}ber alles\r\nThird line\r\n"),
                ),
            ]),
        ),
        mp3(
            "Long Lyrics",
            id3(v24, &[apic(), Frame::new(b"USLT", uslt(Encoding::Utf8, "", &long_text(LONG_LINES)))]),
        ),
        mp3(
            "UTF-16 Lyrics",
            id3(Tag { version: 3, unsync: true, extended: true }, &[Frame::new(
                b"USLT",
                uslt(Encoding::Utf16Bom, "Words", "Sixteen bits \u{ff}\u{e9}\rSecond \u{263a} line\r"),
            )]),
        ),
        mp3(
            "UTF-16BE Lyrics",
            id3(v24, &[Frame {
                id: *b"USLT",
                body: uslt(Encoding::Utf16Be, "", "Big end \u{ff}an\nNext line here\n"),
                unsync: true,
            }]),
        ),
        Song { title: "AAC Lyrics", file: book.bytes_with_udta(&udta("From the ilst\nSecond AAC line\n")), aac: true,
            length_ms: book.length_ms() as u32 },
        mp3("No Lyrics", id3(v23, &[Frame::new(b"TIT2", tit2("No Lyrics")), apic()])),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unsynchronisation_breaks_false_syncs_and_nothing_else() {
        assert_eq!(unsynchronise(&[0xff, 0xfe, 0x41, 0xff, 0x00, 0xff, 0x41, 0xff]),
            [0xff, 0x00, 0xfe, 0x41, 0xff, 0x00, 0x00, 0xff, 0x41, 0xff, 0x00]);
    }

    #[test]
    fn a_v2_3_unsynchronised_tag_has_no_false_sync_and_says_so() {
        let tag = id3(Tag { version: 3, unsync: true, extended: true },
            &[Frame::new(b"USLT", uslt(Encoding::Utf16Bom, "", "\u{ff}\u{e9}"))]);
        assert_eq!(&tag[..6], b"ID3\x03\x00\xc0");
        assert!(tag[10..].windows(2).all(|w| !(w[0] == 0xff && w[1] >= 0xe0)));
        // The byte order mark FF FE became FF 00 FE.
        assert!(tag.windows(3).any(|w| w == [0xff, 0x00, 0xfe]));
    }

    #[test]
    fn a_v2_4_frame_unsynchronised_alone_carries_its_flags_and_length() {
        let body = uslt(Encoding::Utf16Be, "", "\u{ff}a");
        let frame = Frame { id: *b"USLT", body: body.clone(), unsync: true };
        let tag = id3(Tag { version: 4, ..Tag::default() }, &[frame]);
        assert_eq!(tag[5], 0, "the tag itself is not unsynchronised");
        assert_eq!(&tag[10..14], b"USLT");
        assert_eq!(&tag[18..20], [0, 0x03]);
        assert_eq!(&tag[20..24], syncsafe(body.len()));
        let stored = unsynchronise(&body);
        assert_eq!(&tag[14..18], syncsafe(stored.len() + 4));
        assert_eq!(&tag[24..24 + stored.len()], &stored[..]);
    }

    #[test]
    fn the_aac_song_keeps_its_lyrics_in_the_ilst_and_its_chunks_where_they_point() {
        let song = set(2).into_iter().find(|s| s.aac).unwrap();
        let f = &song.file;
        let at = f.windows(4).position(|w| w == b"\xa9lyr").unwrap();
        assert_eq!(&f[at + 8..at + 12], b"data");
        assert_eq!(&f[at + 20..at + 33], b"From the ilst");
        let stco = f.windows(4).position(|w| w == b"stco").unwrap();
        let first = u32::from_be_bytes(f[stco + 12..stco + 16].try_into().unwrap()) as usize;
        assert_eq!(&f[first - 4..first], b"mdat");
    }
}
