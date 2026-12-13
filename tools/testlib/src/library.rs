//! A synthetic library: artists, albums, tracks and playlists, from a seed and a track count.
//!
//! Artist and album names are unique, so the counts the firmware should show follow from the data. Album artist
//! (kind 22) is present on two albums in three and absent on the rest, so Album Artists can test its fallback, and
//! every seventh album is a compilation under "Various Artists".

use crate::cover;
use crate::lyrics;
use crate::mp3;
use crate::mp4::{self, Book};
use crate::wav;
use crate::rng::Rng;
use std::collections::BTreeSet;

/// 2026-01-01 00:00:00 UTC in seconds since 1904, the iPod's epoch. Every timestamp in the database is this one.
pub const TIMESTAMP: u32 = 3_850_070_400;
/// Music folders `F00` to `F49`, as iTunes makes them.
pub const FOLDERS: usize = 50;
pub const BOOK_ARTIST: &str = "Rainbow Test Books";
pub const BOOK_ALBUM: &str = "Audiobook Tests";
pub const LATE_ARTIST: &str = "Rainbow Test Late";
pub const LATE_ALBUM: &str = "Late Arrivals";
/// The songs of the late album, and of each late album with a cover.
pub const LATE_SONGS: usize = 2;
/// Late albums with a cover are named this and their number, from 1.
pub const LATE_COVER_ALBUM: &str = "Late Cover";
/// With `podcasts`: the episodes' artist, and each show's name and episodes, a title and a description or none.
pub const PODCAST_ARTIST: &str = "Rainbow Test Podcasts";
pub const SHOW_DESCRIPTIONS: &str = "Rainbow Cast";
pub const SHOW_HEAP: &str = "Second Show";
/// The episodes of [`SHOW_HEAP`], each with a plain description of [`HEAP_DESCRIPTION_CHARS`] characters.
pub const HEAP_EPISODES: usize = 5;
pub const HEAP_DESCRIPTION_CHARS: usize = 4000;
/// The chapters of [`SHOW_DESCRIPTIONS`]' first episode, Long Description, which start at equal steps through it.
pub const PODCAST_CHAPTERS: [&str; 4] = ["Opening", "The Story", "Listener Mail", "Closing"];

/// An album synced after a tool read the library, whose songs carry a picture.
#[derive(Clone, Debug)]
pub struct LateCover {
    /// The picture file, JPEG or PNG, as embedded.
    pub picture: Vec<u8>,
    /// Songs as MP4 files with the picture in `covr` and no audio, rather than MP3s with it in `APIC`.
    pub m4a: bool,
}

const SYLLABLES: [&str; 36] = [
    "ka", "lo", "ren", "mi", "sa", "tor", "vel", "an", "bri", "dun", "el", "fa", "gor", "hal", "is", "jun", "kel",
    "lum", "mor", "nes", "or", "pa", "quin", "ros", "sel", "tam", "ul", "ven", "wyn", "xo", "yar", "zel", "lé",
    "mü", "ño", "ça",
];
/// With `long_names`: the first artist, the first album, and the first album's first two songs.
pub const LONG_NAMES: [&str; 4] = [
    "Aardvark and the Unreasonably Long Band Name",
    "Aardvark Anthology of Unreasonably Long Album Names",
    "Aardvark Overture in the Key of Several Long Winding Roads",
    "Aardvark Reprise Which Also Goes On Far Too Long to Fit",
];
const GENRES: [&str; 12] = [
    "Rock", "Jazz", "Classical", "Electronic", "Folk", "Hip Hop", "Soul", "Country", "Blues", "Ambient", "Pop",
    "Reggae",
];

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Media {
    Song,
    Book(Book),
    /// A song of `--lyrics`, whose own file is [`Library::lyric_files`] at this index: an MP3, or an AAC `.m4a`
    /// when `aac`.
    Lyrics { file: usize, aac: bool },
}

#[derive(Clone, Debug)]
pub struct Track {
    pub id: u32,
    pub dbid: u64,
    pub title: String,
    pub artist: String,
    pub album: String,
    pub album_artist: Option<String>,
    pub sort_artist: Option<String>,
    pub sort_album_artist: Option<String>,
    pub composer: Option<String>,
    pub genre: String,
    pub year: u32,
    pub track_number: u32,
    pub track_count: u32,
    pub compilation: bool,
    pub length_ms: u32,
    pub size: u32,
    pub bitrate_kbps: u32,
    pub sample_rate: u32,
    pub folder: usize,
    pub file_name: String,
    pub media: Media,
    /// A song whose file is a PCM WAV rather than an MP3.
    pub wav: bool,
    /// The index in [`Library::cover_files`] of the file the song gets instead of `song_audio`, when its album
    /// has a cover.
    pub cover: Option<usize>,
}

impl Track {
    /// The path as the database stores it.
    pub fn ipod_path(&self) -> String {
        format!(":iPod_Control:Music:F{:02}:{}", self.folder, self.file_name)
    }

    /// The path on the FAT volume.
    pub fn volume_path(&self) -> String {
        format!("iPod_Control/Music/F{:02}/{}", self.folder, self.file_name)
    }
}

#[derive(Clone, Debug)]
pub struct Playlist {
    pub name: String,
    pub dbid: u64,
    pub master: bool,
    pub track_ids: Vec<u32>,
}

#[derive(Default)]
pub struct Options {
    pub tracks: usize,
    pub seed: u64,
    /// Write a silent MP3 for every song. Without it the database points at files that do not exist.
    pub audio: bool,
    /// Add the audiobook set from [`mp4::standard_set`], with its files.
    pub audiobooks: bool,
    /// Give every song a 1-second WAV sine of this frequency instead of a silent MP3; implies `audio`.
    pub tone_hz: Option<u32>,
    /// With `tone_hz`, put the sine in the left channel only and leave the right silent.
    pub tone_left_only: bool,
    /// With `tone_hz`, make the sine's peak full scale (0 dBFS) instead of half.
    pub tone_full_scale: bool,
    /// Every track's volume adjustment, as iTunes' Volume slider in a track's info sets it: -100 to 100 percent.
    pub volume: i32,
    /// Give every other album's songs, the first, third and so on, an embedded front cover from
    /// [`cover::mp3`]; needs `audio` and no `tone_hz`.
    pub covers: bool,
    /// How long every song's audio is, in seconds; 0 means 1.
    pub seconds: u32,
    /// Add [`LATE_ALBUM`] by [`LATE_ARTIST`], [`LATE_SONGS`] songs with no cover, after the `tracks` songs and at
    /// the end of the Rainbow Test playlist, leaving every other track as it is without it: an album synced after a
    /// tool read the library.
    pub late_album: bool,
    /// Add an album of [`LATE_SONGS`] songs by [`LATE_ARTIST`] for each, named [`LATE_COVER_ALBUM`] and its
    /// number, after the others, each song embedding the picture. Their songs open the Rainbow Test playlist, in
    /// order, so a test reaches them first.
    pub late_covers: Vec<LateCover>,
    /// Give the first artist, the first album and its first two songs the long names in [`LONG_NAMES`], too wide
    /// for a row, leaving everything else as it is without it. Each starts with "Aardvark", so it sorts first.
    pub long_names: bool,
    /// Add [`podcast_set`]'s shows and episodes after every other track: a podcast section (`mhsd` type 3, as
    /// iTunes 4.9 writes it) grouping them by show, and each episode's description (kind 14). Every other track,
    /// name and file is as it is without it.
    pub podcasts: bool,
    /// Add [`lyrics::set`]'s songs, album [`lyrics::ALBUM`], after every other track and first in the Rainbow Test
    /// playlist, in their order, so a test reaches them first. Every other track, name and file is as it is
    /// without it.
    pub lyrics: bool,
}

/// A podcast show: its name and its episodes' track IDs, in order.
#[derive(Clone, Debug)]
pub struct Show {
    pub name: String,
    pub episodes: Vec<u32>,
}

/// One episode of [`podcast_set`]: its show, title and description.
pub struct Episode {
    pub show: &'static str,
    pub title: String,
    pub description: Option<String>,
    /// Chapter titles, each starting an equal part of the episode; empty for none.
    pub chapters: &'static [&'static str],
}

/// The episodes `--podcasts` adds. [`SHOW_DESCRIPTIONS`] has three: one with a long description in HTML, with
/// paragraphs, a line break, bold, a link, entities and an address too wide for a row; one with a short
/// description; and one with none. [`SHOW_HEAP`] has [`HEAP_EPISODES`], each with a long plain description, so
/// that what the descriptions take in the heap shows. Words come from their own generator, so the rest of the
/// library does not change.
pub fn podcast_set() -> Vec<Episode> {
    let mut rng = Rng::new(0x504f_4443);
    let mut sentence = |rng: &mut Rng| {
        let n = rng.range(6, 14) as usize;
        let words: Vec<String> = (0..n).map(|i| if i == 0 { word(rng) } else { word(rng).to_lowercase() }).collect();
        words.join(" ") + "."
    };
    let paragraph = |rng: &mut Rng, sentence: &mut dyn FnMut(&mut Rng) -> String, n: usize| {
        (0..n).map(|_| sentence(rng)).collect::<Vec<_>>().join(" ")
    };
    let long = format!(
        "<p>Welcome to <b>Rainbow Cast</b>, episode one: Tom &amp; Jerry &lt;live&gt;.</p><p>{}</p>\
         <p>{}<br/>{}</p><p>Links: <a href=\"https://example.com/\">https://example.com/an/address/far/too/wide/for/one/row</a> \
         and the end.</p>",
        paragraph(&mut rng, &mut sentence, 6),
        paragraph(&mut rng, &mut sentence, 4),
        paragraph(&mut rng, &mut sentence, 3),
    );
    let mut set = vec![
        Episode { show: SHOW_DESCRIPTIONS, title: "Long Description".into(), description: Some(long), chapters: &PODCAST_CHAPTERS },
        Episode {
            show: SHOW_DESCRIPTIONS,
            title: "Short Description".into(),
            description: Some("A short description.".into()),
            chapters: &[],
        },
        Episode { show: SHOW_DESCRIPTIONS, title: "No Description".into(), description: None, chapters: &[] },
    ];
    for i in 0..HEAP_EPISODES {
        let mut text = String::new();
        while text.len() < HEAP_DESCRIPTION_CHARS {
            text += &sentence(&mut rng);
            text.push(' ');
        }
        text.truncate(HEAP_DESCRIPTION_CHARS);
        set.push(Episode { show: SHOW_HEAP, title: format!("Episode {}", i + 1), description: Some(text), chapters: &[] });
    }
    set
}

pub struct Library {
    pub name: String,
    pub dbid: u64,
    pub tracks: Vec<Track>,
    pub playlists: Vec<Playlist>,
    /// The one file every song uses, when songs have audio: a silent MP3, or a WAV tone with `--tone`.
    pub song_audio: Option<Vec<u8>>,
    pub tone_hz: Option<u32>,
    pub tone_left_only: bool,
    pub tone_full_scale: bool,
    /// Every track's volume adjustment in percent, written to each `mhit`.
    pub volume: i32,
    /// With `covers`, one file per album with a cover: its tag, then `song_audio`.
    pub cover_files: Vec<Vec<u8>>,
    /// With `lyrics`, each lyrics song's file.
    pub lyric_files: Vec<Vec<u8>>,
    /// With `podcasts`, the shows in the podcast section, and each episode's description by track ID.
    pub shows: Vec<Show>,
    pub descriptions: Vec<(u32, String)>,
    /// With `podcasts`, each episode's chapters by track ID: (start in ms, title), the first at 0.
    pub chapters: Vec<(u32, Vec<(u32, String)>)>,
}

pub struct Counts {
    pub songs: usize,
    pub audiobooks: usize,
    pub artists: usize,
    pub albums: usize,
    pub genres: usize,
    pub composers: usize,
    pub with_album_artist: usize,
    pub compilations: usize,
    pub playlists: usize,
}

fn word(rng: &mut Rng) -> String {
    let n = rng.range(2, 3);
    let mut s = String::new();
    for _ in 0..n {
        s.push_str(SYLLABLES[rng.below(SYLLABLES.len() as u64) as usize]);
    }
    let mut c = s.chars();
    let first = c.next().unwrap();
    first.to_uppercase().chain(c).collect()
}

fn unique(rng: &mut Rng, seen: &mut BTreeSet<String>, make: impl Fn(&mut Rng) -> String) -> String {
    loop {
        let s = make(rng);
        if seen.insert(s.clone()) {
            return s;
        }
    }
}

fn without_the(name: &str) -> Option<String> {
    name.strip_prefix("The ").map(str::to_string)
}

pub fn build(opts: &Options) -> Library {
    let mut rng = Rng::new(opts.seed);
    let n = opts.tracks;
    let albums_estimate = n.div_ceil(11).max(1);
    let n_artists = albums_estimate.div_ceil(3);

    let mut names = BTreeSet::new();
    names.insert("Various Artists".to_string());
    names.insert(BOOK_ARTIST.to_string());
    let artists: Vec<String> = (0..n_artists)
        .map(|i| {
            unique(&mut rng, &mut names, |r| {
                let base = if r.below(2) == 0 { word(r) } else { format!("{} {}", word(r), word(r)) };
                if i % 8 == 3 {
                    format!("The {base}")
                } else {
                    base
                }
            })
        })
        .collect();
    let mut artists = artists;
    if opts.long_names {
        artists[0] = LONG_NAMES[0].to_string();
    }

    let song_ms = opts.seconds.max(1) * 1000;
    let song_audio = match opts.tone_hz {
        Some(hz) => {
            let peak = if opts.tone_full_scale { wav::FULL_SCALE } else { wav::AMPLITUDE };
            let t = wav::tone(hz, song_ms, opts.tone_left_only, peak);
            Some((t.bytes, t.length_ms))
        }
        None => opts.audio.then(|| mp3::silent(song_ms)).map(|a| (a.bytes, a.length_ms)),
    };
    let wav = opts.tone_hz.is_some();
    let (bitrate_kbps, sample_rate, ext) =
        if wav { (wav::BITRATE_KBPS, wav::SAMPLE_RATE, "wav") } else { (mp3::BITRATE_KBPS, mp3::SAMPLE_RATE, "mp3") };
    let mut album_names = BTreeSet::new();
    album_names.insert(BOOK_ALBUM.to_string());
    let mut tracks = Vec::with_capacity(n);
    let mut album_index = 0usize;
    let mut cover_files = Vec::new();
    while tracks.len() < n {
        let size = (rng.range(8, 14) as usize).min(n - tracks.len());
        let compilation = album_index % 7 == 6;
        let artist = &artists[album_index % n_artists];
        let mut album = unique(&mut rng, &mut album_names, |r| format!("{} {}", word(r), word(r)));
        if opts.long_names && album_index == 0 {
            album = LONG_NAMES[1].to_string();
        }
        let genre = GENRES[rng.below(GENRES.len() as u64) as usize];
        let year = 1960 + rng.below(66) as u32;
        let composer = (album_index % 2 == 0).then(|| format!("{} {}", word(&mut rng), word(&mut rng)));
        let album_artist = if compilation {
            Some("Various Artists".to_string())
        } else if album_index % 3 == 1 {
            None
        } else {
            Some(artist.clone())
        };
        let cover = match &song_audio {
            Some((bytes, _)) if opts.covers && !wav && album_index % 2 == 0 => {
                cover_files.push(cover::mp3(album_index, bytes));
                Some(cover_files.len() - 1)
            }
            _ => None,
        };
        for t in 0..size {
            let index = tracks.len();
            let track_artist = if compilation {
                artists[rng.below(n_artists as u64) as usize].clone()
            } else if album_index % 3 == 2 && t + 1 == size && n_artists > 1 {
                let guest = &artists[(album_index + 1) % n_artists];
                format!("{artist} feat. {guest}")
            } else {
                artist.clone()
            };
            let (length_ms, size_bytes) = match &song_audio {
                Some((_, ms)) if cover.is_some() => (*ms, cover_files[cover.unwrap()].len() as u32),
                Some((bytes, ms)) => (*ms, bytes.len() as u32),
                None => {
                    let ms = rng.range(120_000, 420_000) as u32;
                    (ms, ms * (mp3::BITRATE_KBPS / 8))
                }
            };
            tracks.push(Track {
                id: 100 + index as u32,
                dbid: rng.next(),
                title: {
                    let title =
                        if rng.below(2) == 0 { word(&mut rng) } else { format!("{} {}", word(&mut rng), word(&mut rng)) };
                    if opts.long_names && album_index == 0 && t < 2 { LONG_NAMES[2 + t].to_string() } else { title }
                },
                sort_artist: without_the(&track_artist),
                artist: track_artist,
                album: album.clone(),
                sort_album_artist: album_artist.as_deref().and_then(without_the),
                album_artist: album_artist.clone(),
                composer: composer.clone(),
                genre: genre.to_string(),
                year,
                track_number: t as u32 + 1,
                track_count: size as u32,
                compilation,
                length_ms,
                size: size_bytes,
                bitrate_kbps,
                sample_rate,
                folder: index % FOLDERS,
                file_name: format!("T{index:06}.{ext}"),
                media: Media::Song,
                wav,
                cover,
            });
        }
        album_index += 1;
    }

    let mut late = Vec::new();
    let mut late_first = Vec::new();
    if opts.late_album {
        for t in 0..LATE_SONGS {
            let index = tracks.len();
            let (length_ms, size) = match &song_audio {
                Some((bytes, ms)) => (*ms, bytes.len() as u32),
                None => (song_ms, song_ms * (mp3::BITRATE_KBPS / 8)),
            };
            late.push(100 + index as u32);
            tracks.push(Track {
                id: 100 + index as u32,
                dbid: rng.next(),
                title: format!("Late Song {}", t + 1),
                artist: LATE_ARTIST.to_string(),
                album: LATE_ALBUM.to_string(),
                album_artist: Some(LATE_ARTIST.to_string()),
                sort_artist: None,
                sort_album_artist: None,
                composer: None,
                genre: GENRES[0].to_string(),
                year: 2026,
                track_number: t as u32 + 1,
                track_count: LATE_SONGS as u32,
                compilation: false,
                length_ms,
                size,
                bitrate_kbps,
                sample_rate,
                folder: index % FOLDERS,
                file_name: format!("T{index:06}.{ext}"),
                media: Media::Song,
                wav,
                cover: None,
            });
        }
    }

    for (n, lc) in opts.late_covers.iter().enumerate() {
        let audio = song_audio.as_ref().map(|(bytes, _)| bytes.as_slice()).unwrap_or(&[]);
        cover_files.push(if lc.m4a { cover::m4a(&lc.picture) } else { cover::mp3_with(&lc.picture, audio) });
        let file = cover_files.len() - 1;
        for t in 0..LATE_SONGS {
            let index = tracks.len();
            late_first.push(100 + index as u32);
            tracks.push(Track {
                id: 100 + index as u32,
                dbid: rng.next(),
                title: format!("Late Song {}", t + 1),
                artist: LATE_ARTIST.to_string(),
                album: format!("{LATE_COVER_ALBUM} {}", n + 1),
                album_artist: Some(LATE_ARTIST.to_string()),
                sort_artist: None,
                sort_album_artist: None,
                composer: None,
                genre: GENRES[0].to_string(),
                year: 2026,
                track_number: t as u32 + 1,
                track_count: LATE_SONGS as u32,
                compilation: false,
                length_ms: song_ms,
                size: cover_files[file].len() as u32,
                bitrate_kbps,
                sample_rate,
                folder: index % FOLDERS,
                file_name: format!("T{index:06}.{}", if lc.m4a { "m4a" } else { ext }),
                media: Media::Song,
                wav,
                cover: Some(file),
            });
        }
    }

    let mut shows: Vec<Show> = Vec::new();
    let mut descriptions = Vec::new();
    let mut chapters = Vec::new();
    if opts.podcasts {
        for (n, ep) in podcast_set().into_iter().enumerate() {
            let index = tracks.len();
            let (length_ms, size) = match &song_audio {
                Some((bytes, ms)) => (*ms, bytes.len() as u32),
                None => (song_ms, song_ms * (mp3::BITRATE_KBPS / 8)),
            };
            let id = 100 + index as u32;
            match shows.iter_mut().find(|s| s.name == ep.show) {
                Some(s) => s.episodes.push(id),
                None => shows.push(Show { name: ep.show.to_string(), episodes: vec![id] }),
            }
            if let Some(d) = ep.description {
                descriptions.push((id, d));
            }
            if !ep.chapters.is_empty() {
                let n = ep.chapters.len() as u32;
                let list = ep.chapters.iter().enumerate().map(|(i, t)| (length_ms * i as u32 / n, t.to_string()));
                chapters.push((id, list.collect()));
            }
            tracks.push(Track {
                id,
                dbid: rng.next(),
                title: ep.title,
                artist: PODCAST_ARTIST.to_string(),
                album: ep.show.to_string(),
                album_artist: None,
                sort_artist: None,
                sort_album_artist: None,
                composer: None,
                genre: "Podcast".to_string(),
                year: 2026,
                track_number: n as u32 + 1,
                track_count: 0,
                compilation: false,
                length_ms,
                size,
                bitrate_kbps,
                sample_rate,
                folder: index % FOLDERS,
                file_name: format!("T{index:06}.{ext}"),
                media: Media::Song,
                wav,
                cover: None,
            });
        }
    }

    let mut lyric_files = Vec::new();
    let mut lyric_first = Vec::new();
    if opts.lyrics {
        let set = lyrics::set(opts.seconds.max(1));
        let count = set.len() as u32;
        for (i, song) in set.into_iter().enumerate() {
            let index = tracks.len();
            lyric_first.push(100 + index as u32);
            let size = song.file.len() as u32;
            lyric_files.push(song.file);
            tracks.push(Track {
                id: 100 + index as u32,
                dbid: rng.next(),
                title: song.title.to_string(),
                artist: lyrics::ARTIST.to_string(),
                album: lyrics::ALBUM.to_string(),
                album_artist: None,
                sort_artist: None,
                sort_album_artist: None,
                composer: None,
                genre: GENRES[0].to_string(),
                year: 2026,
                track_number: i as u32 + 1,
                track_count: count,
                compilation: false,
                length_ms: song.length_ms,
                size,
                bitrate_kbps: if song.aac { 8 } else { mp3::BITRATE_KBPS },
                sample_rate: if song.aac { 22050 } else { mp3::SAMPLE_RATE },
                folder: index % FOLDERS,
                file_name: format!("T{index:06}.{}", if song.aac { "m4a" } else { "mp3" }),
                media: Media::Lyrics { file: lyric_files.len() - 1, aac: song.aac },
                wav: false,
                cover: None,
            });
        }
    }

    if opts.audiobooks {
        let set = mp4::standard_set();
        for (i, book) in set.iter().enumerate() {
            let index = tracks.len();
            tracks.push(Track {
                id: 100 + index as u32,
                dbid: rng.next(),
                title: book.title(),
                artist: BOOK_ARTIST.to_string(),
                album: BOOK_ALBUM.to_string(),
                album_artist: None,
                sort_artist: None,
                sort_album_artist: None,
                composer: None,
                genre: "Audiobook".to_string(),
                year: 2026,
                track_number: i as u32 + 1,
                track_count: set.len() as u32,
                compilation: false,
                length_ms: book.length_ms() as u32,
                size: book.len() as u32,
                bitrate_kbps: book.bitrate().div_ceil(1000),
                sample_rate: book.sample_rate,
                folder: index % FOLDERS,
                file_name: book.file_name(),
                media: Media::Book(*book),
                wav: false,
                cover: None,
            });
        }
    }

    let mut playlists = vec![Playlist {
        name: "iPod".to_string(),
        dbid: rng.next(),
        master: true,
        track_ids: tracks.iter().map(|t| t.id).collect(),
    }];
    let songs: Vec<u32> = tracks
        .iter()
        .filter(|t| t.media == Media::Song && !late.contains(&t.id) && !late_first.contains(&t.id))
        .filter(|t| !shows.iter().any(|s| s.episodes.contains(&t.id)))
        .map(|t| t.id)
        .collect();
    if !songs.is_empty() {
        playlists.push(Playlist {
            name: "Rainbow Test".to_string(),
            dbid: rng.next(),
            master: false,
            track_ids: lyric_first
                .iter()
                .chain(&late_first)
                .chain(songs.iter().take(25).rev())
                .chain(&late)
                .copied()
                .collect(),
        });
    }

    Library { name: "iPod".to_string(), dbid: rng.next(), tracks,
        playlists,
        song_audio: song_audio.map(|(bytes, _)| bytes),
        tone_hz: opts.tone_hz,
        tone_left_only: opts.tone_left_only,
        tone_full_scale: opts.tone_full_scale,
        volume: opts.volume,
        cover_files,
        lyric_files,
        shows,
        descriptions,
        chapters,
    }
}

impl Library {
    pub fn counts(&self) -> Counts {
        let distinct = |f: &dyn Fn(&Track) -> Option<&str>| {
            self.tracks.iter().filter_map(f).collect::<BTreeSet<_>>().len()
        };
        Counts {
            songs: self.tracks.iter().filter(|t| !matches!(t.media, Media::Book(_))).count(),
            audiobooks: self.tracks.iter().filter(|t| matches!(t.media, Media::Book(_))).count(),
            artists: distinct(&|t| Some(&t.artist)),
            albums: distinct(&|t| Some(&t.album)),
            genres: distinct(&|t| Some(&t.genre)),
            composers: distinct(&|t| t.composer.as_deref()),
            with_album_artist: self.tracks.iter().filter(|t| t.album_artist.is_some()).count(),
            compilations: self.tracks.iter().filter(|t| t.compilation).count(),
            playlists: self.playlists.iter().filter(|p| !p.master).count(),
        }
    }

    /// What the generated image should show, as plain `key: value` lines.
    pub fn manifest(&self) -> String {
        let c = self.counts();
        let mut s = format!(
            "tracks: {}\nsongs: {}\naudiobooks: {}\nartists: {}\nalbums: {}\ngenres: {}\ncomposers: {}\n\
             tracks with album artist: {}\ncompilation tracks: {}\nplaylists: {}\nsong audio: {}\n",
            self.tracks.len(),
            c.songs,
            c.audiobooks,
            c.artists,
            c.albums,
            c.genres,
            c.composers,
            c.with_album_artist,
            c.compilations,
            c.playlists,
            match (self.tone_hz, &self.song_audio) {
                (Some(hz), _) => format!(
                    "{hz} Hz WAV tone{}{}",
                    if self.tone_full_scale { " at full scale" } else { "" },
                    if self.tone_left_only { ", left channel only" } else { "" }
                ),
                (None, Some(_)) => "silent MP3".to_string(),
                (None, None) => "none".to_string(),
            },
        );
        if self.volume != 0 {
            s += &format!("volume adjustment: {:+}%\n", self.volume);
        }
        for show in &self.shows {
            s += &format!("podcast: {} episodes={}\n", show.name, show.episodes.len());
        }
        if !self.descriptions.is_empty() {
            let units: usize = self.descriptions.iter().map(|(_, d)| d.encode_utf16().count()).sum();
            s += &format!("podcast descriptions: {} units={}\n", self.descriptions.len(), units);
        }
        if !self.cover_files.is_empty() {
            s += &format!("albums with covers: {}\n", self.cover_files.len());
        }
        if !self.lyric_files.is_empty() {
            s += &format!("songs with lyrics files: {}\n", self.lyric_files.len());
        }
        for t in &self.tracks {
            if let Media::Book(b) = &t.media {
                s += &format!(
                    "audiobook: {} hours={} rate={} channels={} mdhd=v{} samples={} length_ms={} bytes={}\n",
                    t.ipod_path(),
                    b.hours,
                    b.sample_rate,
                    b.channels,
                    b.mdhd_version(),
                    b.samples(),
                    b.length_ms(),
                    b.len()
                );
            }
        }
        s
    }
}
