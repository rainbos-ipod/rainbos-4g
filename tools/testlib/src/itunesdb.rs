//! The iTunesDB that RetailOS 3.1.1 reads, written from the layout its importer uses.
//!
//! What the importer checks, from the stock image (offsets are image offsets): `mhbd` total length equals the file
//! size and `+0x0c` is at most 1 (`0xb7284`-`0xb72c4`); `mhsd` reads `0x60` header bytes; `mhit` reads `0xf4` and
//! skips a track whose `+0x14` is not 1 (`0xb68c0`-`0xb692c`); a string `mhod` body starts with an encoding word,
//! 1 for UTF-16LE, then the length in bytes (`0xb8880`). Kinds above 17 are skipped whole, so album artist (22) and
//! the sort kinds (23, 29) ride along unread, as they do in the database on the development player.

use crate::library::{Library, Media, Playlist, Track, TIMESTAMP};

/// iTunes 4.9's version, whose `mhit` header is exactly the `0xf4` bytes the importer reads.
pub const VERSION: u32 = 0x0d;
const MHBD_LEN: usize = 0x68;
const MHSD_LEN: usize = 0x60;
const LIST_LEN: usize = 0x5c;
const MHIT_LEN: usize = 0xf4;
const MHYP_LEN: usize = 0x6c;
const MHIP_LEN: usize = 0x4c;

pub mod kind {
    pub const TITLE: u32 = 1;
    pub const PATH: u32 = 2;
    pub const ALBUM: u32 = 3;
    pub const ARTIST: u32 = 4;
    pub const GENRE: u32 = 5;
    pub const FILE_KIND: u32 = 6;
    pub const COMPOSER: u32 = 12;
    pub const DESCRIPTION: u32 = 14;
    pub const CHAPTERS: u32 = 17;
    pub const ALBUM_ARTIST: u32 = 22;
    pub const SORT_ARTIST: u32 = 23;
    pub const SORT_ALBUM_ARTIST: u32 = 29;
    pub const POSITION: u32 = 100;
}

struct W(Vec<u8>);

impl W {
    fn tag(&mut self, t: &[u8; 4]) {
        self.0.extend_from_slice(t);
    }
    fn u8(&mut self, v: u8) {
        self.0.push(v);
    }
    fn u16(&mut self, v: u16) {
        self.0.extend_from_slice(&v.to_le_bytes());
    }
    fn u32(&mut self, v: u32) {
        self.0.extend_from_slice(&v.to_le_bytes());
    }
    fn i32(&mut self, v: i32) {
        self.0.extend_from_slice(&v.to_le_bytes());
    }
    fn u64(&mut self, v: u64) {
        self.0.extend_from_slice(&v.to_le_bytes());
    }
    fn zeros(&mut self, n: usize) {
        self.0.resize(self.0.len() + n, 0);
    }
    /// Zero-fill up to `off` bytes past `start`.
    fn at(&mut self, start: usize, off: usize) {
        assert!(self.0.len() <= start + off, "field at {off:#x} already passed");
        self.0.resize(start + off, 0);
    }
    fn set32(&mut self, at: usize, v: u32) {
        self.0[at..at + 4].copy_from_slice(&v.to_le_bytes());
    }
    /// Store the total length, header and children, at `+8`.
    fn close(&mut self, start: usize) {
        let n = (self.0.len() - start) as u32;
        self.set32(start + 8, n);
    }
}

fn string_mhod(w: &mut W, kind: u32, text: &str) {
    let body: Vec<u8> = text.encode_utf16().flat_map(u16::to_le_bytes).collect();
    w.tag(b"mhod");
    w.u32(0x18);
    w.u32(0x28 + body.len() as u32);
    w.u32(kind);
    w.zeros(8);
    w.u32(1); // UTF-16LE
    w.u32(body.len() as u32);
    w.u32(1);
    w.u32(0);
    w.0.extend_from_slice(&body);
}

fn strings(t: &Track) -> Vec<(u32, String)> {
    let file_kind = match t.media {
        Media::Song if t.wav => "WAV audio file",
        Media::Song | Media::Lyrics { aac: false, .. } => "MPEG audio file",
        Media::Book(_) | Media::Lyrics { aac: true, .. } => "AAC audio file",
    };
    let mut v = vec![
        (kind::TITLE, t.title.clone()),
        (kind::PATH, t.ipod_path()),
        (kind::ALBUM, t.album.clone()),
        (kind::ARTIST, t.artist.clone()),
        (kind::GENRE, t.genre.clone()),
        (kind::FILE_KIND, file_kind.to_string()),
    ];
    let optional = [
        (kind::COMPOSER, &t.composer),
        (kind::ALBUM_ARTIST, &t.album_artist),
        (kind::SORT_ARTIST, &t.sort_artist),
        (kind::SORT_ALBUM_ARTIST, &t.sort_album_artist),
    ];
    v.extend(optional.into_iter().filter_map(|(k, s)| s.clone().map(|s| (k, s))));
    v
}

/// A chapter list (kind 17) as iTunes writes it: after 12 zero bytes, a big-endian `sean` atom holding a `chap` atom
/// for each chapter, its start in ms and a `name` atom with the title in UTF-16BE, then a `hedr` whose last word, 1,
/// says the chapters have names. 3.1.1 parses it at `0xb6e54` into the object at track `+0xa8`.
fn chapters_mhod(w: &mut W, chapters: &[(u32, String)]) {
    let start = w.0.len();
    w.tag(b"mhod");
    w.u32(0x18);
    w.u32(0);
    w.u32(kind::CHAPTERS);
    w.zeros(8 + 12);
    let be = |w: &mut W, v: u32| w.0.extend_from_slice(&v.to_be_bytes());
    let sean = w.0.len();
    be(w, 0);
    w.tag(b"sean");
    for v in [1, chapters.len() as u32 + 1, 0] {
        be(w, v);
    }
    for (ms, title) in chapters {
        let name: Vec<u8> = title.encode_utf16().flat_map(u16::to_be_bytes).collect();
        be(w, 20 + 22 + name.len() as u32);
        w.tag(b"chap");
        for v in [*ms, 1, 0] {
            be(w, v);
        }
        be(w, 22 + name.len() as u32);
        w.tag(b"name");
        for v in [1, 0, 0] {
            be(w, v);
        }
        w.0.extend_from_slice(&(name.len() as u16 / 2).to_be_bytes());
        w.0.extend_from_slice(&name);
    }
    be(w, 28);
    w.tag(b"hedr");
    for v in [1, 0, 0, 0, 1] {
        be(w, v);
    }
    let n = (w.0.len() - sean) as u32;
    w.0[sean..sean + 4].copy_from_slice(&n.to_be_bytes());
    w.close(start);
}

/// A track, with its description and chapters if it has them: an episode, which iTunes marks as a podcast, to skip
/// when shuffling and to remember its position, with its release date and media type 4. `volume` is the track's
/// volume adjustment in percent.
fn mhit(w: &mut W, t: &Track, volume: i32, description: Option<&str>, chapters: Option<&[(u32, String)]>) {
    let mut s = strings(t);
    if let Some(d) = description {
        s.push((kind::DESCRIPTION, d.to_string()));
    }
    let podcast = description.is_some() || t.genre == "Podcast";
    let start = w.0.len();
    let (file_type, type2, book) = match t.media {
        Media::Song if t.wav => (u32::from_be_bytes(*b"WAV "), 0, false),
        Media::Song | Media::Lyrics { aac: false, .. } => (u32::from_be_bytes(*b"MP3 "), 1, false),
        Media::Lyrics { aac: true, .. } => (u32::from_be_bytes(*b"M4A "), 0, false),
        Media::Book(_) => (u32::from_be_bytes(*b"M4B "), 0, true),
    };
    w.tag(b"mhit");
    w.u32(MHIT_LEN as u32);
    w.u32(0);
    w.u32(s.len() as u32 + chapters.is_some() as u32);
    w.u32(t.id);
    w.u32(1); // visible: the importer skips anything else
    w.u32(file_type);
    w.u8(0); // constant bit rate
    w.u8(type2); // 1 for MP3, 0 for AAC
    w.u8(t.compilation as u8);
    w.u8(0); // rating
    w.u32(TIMESTAMP); // modified
    w.u32(t.size);
    w.u32(t.length_ms);
    w.u32(t.track_number);
    w.u32(t.track_count);
    w.u32(t.year);
    w.u32(t.bitrate_kbps);
    w.u32(t.sample_rate << 16);
    w.i32(volume_units(volume)); // + 0x40, which 3.1.1's importer copies to the record's + 0x7c (0xb69bc)
    w.at(start, 0x5c);
    w.u32(1); // disc
    w.u32(1); // discs
    w.at(start, 0x68);
    w.u32(TIMESTAMP); // added
    w.at(start, 0x70);
    w.u64(t.dbid);
    if podcast {
        w.at(start, 0x8c);
        w.u32(TIMESTAMP); // release date: the show notes' second line
    }
    w.at(start, 0xa5);
    w.u8((book || podcast) as u8); // skip when shuffling
    w.u8((book || podcast) as u8); // remember playback position
    w.u8(podcast as u8); // podcast: 3.1.1's podcast Now Playing, with chapter titles and show notes
    w.u64(t.dbid);
    w.at(start, 0xd0);
    w.u32(if book { 8 } else if podcast { 4 } else { 1 }); // media type, which 3.1.1 does not read
    w.at(start, MHIT_LEN);
    for (k, text) in &s {
        string_mhod(w, *k, text);
    }
    if let Some(c) = chapters {
        chapters_mhod(w, c);
    }
    w.close(start);
}

/// A volume adjustment in percent as iTunes stores it, -255 to 255: the percent of 255, rounded half away from 0.
fn volume_units(percent: i32) -> i32 {
    let tenths = percent.clamp(-100, 100) * 2550 / 100;
    (tenths + 5 * tenths.signum()) / 10
}

fn position_mhod(w: &mut W, pos: u32) {
    w.tag(b"mhod");
    w.u32(0x18);
    w.u32(0x2c);
    w.u32(kind::POSITION);
    w.zeros(8);
    w.u32(pos);
    w.zeros(16);
}

/// A playlist item: `group` sets the show-header flag at `+0x11`, `id` is the item's group ID at `+0x14`, `track`
/// the track at `+0x18`, and `parent` the group of the show an episode belongs to at `+0x20`.
fn mhip(w: &mut W, group: bool, id: u32, track: u32, parent: u32, body: impl FnOnce(&mut W)) {
    let item = w.0.len();
    w.tag(b"mhip");
    w.u32(MHIP_LEN as u32);
    w.u32(0);
    w.u32(1);
    w.u16(if group { 0x100 } else { 0 });
    w.u16(0);
    w.u32(id);
    w.u32(track);
    w.u32(TIMESTAMP);
    w.u32(parent);
    w.at(item, MHIP_LEN);
    body(w);
    w.close(item);
}

/// The podcast playlist, as `0xb5f90` and `0xb62e0` on read it: the podcast flag at `mhyp +0x2a`, and for each
/// show a group item titled with the show's name, followed by its episodes.
fn podcast_mhyp(w: &mut W, lib: &Library) {
    let start = w.0.len();
    let items: usize = lib.shows.iter().map(|s| 1 + s.episodes.len()).sum();
    w.tag(b"mhyp");
    w.u32(MHYP_LEN as u32);
    w.u32(0);
    w.u32(1);
    w.u32(items as u32);
    w.u8(0);
    w.zeros(3);
    w.u32(TIMESTAMP);
    w.u64(lib.dbid ^ 0x504f_4443);
    w.u32(0);
    w.u16(1);
    w.u16(1); // podcast
    w.at(start, MHYP_LEN);
    string_mhod(w, kind::TITLE, "Podcasts");
    let (mut group, mut pos) = (1000, 0);
    for show in &lib.shows {
        group += 1;
        let header = group;
        mhip(w, true, header, 0, 0, |w| string_mhod(w, kind::TITLE, &show.name));
        for id in &show.episodes {
            group += 1;
            pos += 1;
            mhip(w, false, group, *id, header, |w| position_mhod(w, pos));
        }
    }
    w.close(start);
}

fn mhyp(w: &mut W, p: &Playlist) {
    let start = w.0.len();
    w.tag(b"mhyp");
    w.u32(MHYP_LEN as u32);
    w.u32(0);
    w.u32(1); // one string: the title
    w.u32(p.track_ids.len() as u32);
    w.u8(p.master as u8);
    w.zeros(3);
    w.u32(TIMESTAMP);
    w.u64(p.dbid);
    w.u32(0);
    w.u16(1);
    w.u16(0);
    w.at(start, MHYP_LEN);
    string_mhod(w, kind::TITLE, &p.name);
    for (pos, id) in p.track_ids.iter().enumerate() {
        mhip(w, false, 0, *id, 0, |w| position_mhod(w, pos as u32 + 1));
    }
    w.close(start);
}

fn section(w: &mut W, kind: u32, body: impl FnOnce(&mut W)) {
    let start = w.0.len();
    w.tag(b"mhsd");
    w.u32(MHSD_LEN as u32);
    w.u32(0);
    w.u32(kind);
    w.at(start, MHSD_LEN);
    body(w);
    w.close(start);
}

pub fn build(lib: &Library) -> Vec<u8> {
    let mut w = W(Vec::new());
    w.tag(b"mhbd");
    w.u32(MHBD_LEN as u32);
    w.u32(0);
    w.u32(1);
    w.u32(VERSION);
    w.u32(if lib.shows.is_empty() { 2 } else { 3 }); // sections
    w.u64(lib.dbid);
    w.u16(2);
    w.at(0, MHBD_LEN);
    section(&mut w, 1, |w| {
        w.tag(b"mhlt");
        w.u32(LIST_LEN as u32);
        w.u32(lib.tracks.len() as u32);
        w.zeros(LIST_LEN - 12);
        for t in &lib.tracks {
            let description = lib.descriptions.iter().find(|(id, _)| *id == t.id).map(|(_, d)| d.as_str());
            let chapters = lib.chapters.iter().find(|(id, _)| *id == t.id).map(|(_, c)| c.as_slice());
            mhit(w, t, lib.volume, description, chapters);
        }
    });
    // iTunes 4.9 writes the podcast section, type 3, before the plain one, and 3.1.1 reads the first of the two.
    if !lib.shows.is_empty() {
        section(&mut w, 3, |w| {
            w.tag(b"mhlp");
            w.u32(LIST_LEN as u32);
            w.u32(lib.playlists.len() as u32 + 1);
            w.zeros(LIST_LEN - 12);
            lib.playlists.iter().for_each(|p| mhyp(w, p));
            podcast_mhyp(w, lib);
        });
    }
    section(&mut w, 2, |w| {
        w.tag(b"mhlp");
        w.u32(LIST_LEN as u32);
        w.u32(lib.playlists.len() as u32);
        w.zeros(LIST_LEN - 12);
        lib.playlists.iter().for_each(|p| mhyp(w, p));
    });
    w.close(0);
    w.0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::library::{self, Options};

    fn u32_at(b: &[u8], at: usize) -> u32 {
        u32::from_le_bytes(b[at..at + 4].try_into().unwrap())
    }

    /// Walk the database the way the importer does: by each element's own header and total lengths.
    #[test]
    fn every_element_length_adds_up_and_every_track_is_visible() {
        let lib = library::build(&Options { tracks: 100, seed: 1, audio: false, audiobooks: true, tone_hz: None, tone_left_only: false, tone_full_scale: false, volume: 0, covers: false, seconds: 0, late_album: false, late_covers: Vec::new(), long_names: false, podcasts: false, lyrics: false });
        let db = build(&lib);
        assert_eq!(u32_at(&db, 8) as usize, db.len());
        assert_eq!(u32_at(&db, 0x14), 2);

        let tracks = MHBD_LEN;
        assert_eq!(&db[tracks..tracks + 4], b"mhsd");
        let mut p = tracks + MHSD_LEN;
        assert_eq!(u32_at(&db, p + 8) as usize, lib.tracks.len());
        p += LIST_LEN;
        let mut album_artists = 0;
        for t in &lib.tracks {
            assert_eq!(&db[p..p + 4], b"mhit");
            assert_eq!(u32_at(&db, p + 0x10), t.id);
            assert_eq!(u32_at(&db, p + 0x14), 1);
            let end = p + u32_at(&db, p + 8) as usize;
            let mut q = p + MHIT_LEN;
            for _ in 0..u32_at(&db, p + 12) {
                assert_eq!(&db[q..q + 4], b"mhod");
                let len = u32_at(&db, q + 8) as usize;
                assert_eq!(len, 0x28 + u32_at(&db, q + 0x1c) as usize);
                album_artists += (u32_at(&db, q + 12) == kind::ALBUM_ARTIST) as usize;
                q += len;
            }
            assert_eq!(q, end);
            p = end;
        }
        assert_eq!(p, tracks + u32_at(&db, tracks + 8) as usize);
        assert_eq!(&db[p..p + 4], b"mhsd");
        assert_eq!(p + u32_at(&db, p + 8) as usize, db.len());
        assert_eq!(album_artists, lib.counts().with_album_artist);
        assert!(album_artists > 0 && album_artists < lib.counts().songs);
    }

    #[test]
    fn every_track_carries_the_volume_adjustment_at_0x40() {
        assert_eq!([volume_units(100), volume_units(-50), volume_units(0), volume_units(-100)], [255, -128, 0, -255]);
        for percent in [0, 100, -50] {
            let lib = library::build(&Options { tracks: 20, seed: 1, audio: true, volume: percent, ..Options::default() });
            let db = build(&lib);
            let mut p = MHBD_LEN + MHSD_LEN + LIST_LEN;
            for _ in &lib.tracks {
                assert_eq!(&db[p..p + 4], b"mhit");
                assert_eq!(u32_at(&db, p + 0x40) as i32, volume_units(percent));
                p += u32_at(&db, p + 8) as usize;
            }
        }
    }

    /// The podcast section comes before the plain one, holds the podcast playlist with its flag and each show's
    /// group, and every description is a kind 14 string on its episode.
    #[test]
    fn podcasts_write_a_podcast_section_and_descriptions() {
        let lib = library::build(&Options { tracks: 10, seed: 1, podcasts: true, ..Options::default() });
        let db = build(&lib);
        assert_eq!(u32_at(&db, 0x14), 3);
        let mut p = MHBD_LEN;
        let mut kinds = Vec::new();
        while p < db.len() {
            kinds.push(u32_at(&db, p + 12));
            p += u32_at(&db, p + 8) as usize;
        }
        assert_eq!(kinds, [1, 3, 2]);
        let text = |s: &str| s.encode_utf16().flat_map(u16::to_le_bytes).collect::<Vec<u8>>();
        for (_, d) in &lib.descriptions {
            let body = text(d);
            let at = db.windows(body.len()).position(|w| w == body).expect("the description is in the database");
            assert_eq!(u32_at(&db, at - 0x28 + 12), kind::DESCRIPTION);
        }
        assert_eq!(lib.descriptions.len(), 2 + library::HEAP_EPISODES);
        let show = text(library::SHOW_DESCRIPTIONS);
        // The show's name is also its episodes' album; the group item's title is the one after an mhip header.
        let item = (0..db.len() - show.len())
            .filter(|&at| db[at..].starts_with(&show) && at >= 0x28 + MHIP_LEN)
            .map(|at| at - 0x28 - MHIP_LEN)
            .find(|&item| &db[item..item + 4] == b"mhip")
            .expect("the show has a group item");
        assert_eq!(db[item + 0x11], 1, "a show is a group");
        let podcast = db[..item].windows(4).rposition(|w| w == b"mhyp").unwrap();
        assert_eq!(db[podcast + 0x2a], 1, "the playlist the shows are in is the podcast playlist");
    }

    /// Episodes carry what makes 3.1.1 play them on its podcast Now Playing, and Long Description its chapters.
    #[test]
    fn episodes_are_marked_as_podcasts_with_a_release_date_and_chapters() {
        let lib = library::build(&Options { tracks: 10, seed: 1, podcasts: true, ..Options::default() });
        let db = build(&lib);
        let mut p = MHBD_LEN + MHSD_LEN + LIST_LEN;
        let (mut episodes, mut lists) = (0, Vec::new());
        for t in &lib.tracks {
            let podcast = t.genre == "Podcast";
            assert_eq!(db[p + 0xa7], podcast as u8, "the podcast flag");
            assert_eq!(u32_at(&db, p + 0x8c), if podcast { TIMESTAMP } else { 0 }, "the release date");
            episodes += podcast as usize;
            let mut q = p + MHIT_LEN;
            for _ in 0..u32_at(&db, p + 12) {
                if u32_at(&db, q + 12) == kind::CHAPTERS {
                    lists.push((t.title.clone(), db[q + 0x24..q + u32_at(&db, q + 8) as usize].to_vec()));
                }
                q += u32_at(&db, q + 8) as usize;
            }
            assert_eq!(q, p + u32_at(&db, p + 8) as usize);
            p = q;
        }
        assert_eq!(episodes, 3 + library::HEAP_EPISODES);
        assert_eq!(lists.len(), 1);
        let (title, sean) = &lists[0];
        assert_eq!(title, "Long Description");
        let be = |at: usize| u32::from_be_bytes(sean[at..at + 4].try_into().unwrap());
        assert_eq!((be(0) as usize, &sean[4..8], be(12)), (sean.len(), &b"sean"[..], 5));
        let mut at = 20;
        for name in library::PODCAST_CHAPTERS {
            assert_eq!(&sean[at + 4..at + 8], b"chap");
            let units: Vec<u16> = name.encode_utf16().collect();
            assert_eq!(u16::from_be_bytes([sean[at + 40], sean[at + 41]]) as usize, units.len());
            at += be(at) as usize;
        }
        assert_eq!(&sean[at..], [&[0, 0, 0, 28][..], b"hedr", &[0, 0, 0, 1], &[0; 12], &[0, 0, 0, 1]].concat());
    }
}
