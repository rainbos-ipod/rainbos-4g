//! A write-once FAT32 formatter: lay out a whole directory tree in one pass, every file and directory contiguous.
//!
//! Written here rather than taken from a crate because the player's FAT driver is the reader that matters, so the
//! layout should be the plain one: `.` and `..` first in every directory, `..` pointing at cluster 0 under the
//! root, short names with long names only where a name needs one, and an FSInfo sector with the real free count.

use crate::mp4::Book;
use std::collections::BTreeSet;

const SECTOR: usize = 512;
const RESERVED: usize = 32;
const FATS: usize = 2;
const EOC: u32 = 0x0fff_ffff;
/// FAT32 needs at least 65,525 clusters. Stay clear of the boundary.
const MIN_CLUSTERS: u64 = 66_000;
/// 2026-01-01 00:00:00 in FAT's local date and time encoding.
const DATE: u16 = ((2026 - 1980) << 9) | (1 << 5) | 1;
const TIME: u16 = 0;

pub enum Content<'a> {
    Bytes(&'a [u8]),
    Book(Book),
}

impl Content<'_> {
    pub(crate) fn len(&self) -> u64 {
        match self {
            Content::Bytes(b) => b.len() as u64,
            Content::Book(b) => b.len(),
        }
    }

    pub(crate) fn write(&self, out: &mut [u8]) {
        match self {
            Content::Bytes(b) => out.copy_from_slice(b),
            Content::Book(b) => b.write_to(&mut &mut out[..]).expect("sized to fit"),
        }
    }
}

pub struct Dir<'a> {
    pub(crate) name: String,
    pub(crate) dirs: Vec<Dir<'a>>,
    pub(crate) files: Vec<(String, Content<'a>)>,
}

impl<'a> Dir<'a> {
    pub fn root() -> Dir<'a> {
        Dir { name: String::new(), dirs: Vec::new(), files: Vec::new() }
    }

    /// The subdirectory `name`, created if absent.
    pub fn dir(&mut self, name: &str) -> &mut Dir<'a> {
        let i = match self.dirs.iter().position(|d| d.name == name) {
            Some(i) => i,
            None => {
                self.dirs.push(Dir { name: name.to_string(), dirs: Vec::new(), files: Vec::new() });
                self.dirs.len() - 1
            }
        };
        &mut self.dirs[i]
    }

    pub fn file(&mut self, name: &str, content: Content<'a>) {
        self.files.push((name.to_string(), content));
    }
}

pub struct Format {
    pub cluster_bytes: u32,
    /// The partition's first sector, recorded in the boot sector.
    pub hidden_sectors: u32,
    pub volume_id: u32,
    pub label: [u8; 11],
    /// Make the volume at least this large.
    pub min_bytes: u64,
}

struct Name {
    short: [u8; 11],
    case: u8,
    long: Option<Vec<u16>>,
}

struct Node<'t, 'a> {
    parent: usize,
    name: Option<Name>,
    content: Option<&'t Content<'a>>,
    children: Vec<usize>,
    bytes: u64,
    first: u32,
    clusters: u32,
}

fn allowed(c: char) -> bool {
    c.is_ascii_alphanumeric() || "$%'-_@~`!(){}^#&".contains(c)
}

fn pad11(base: &str, ext: &str) -> [u8; 11] {
    let mut s = [b' '; 11];
    s[..base.len()].copy_from_slice(base.as_bytes());
    s[8..8 + ext.len()].copy_from_slice(ext.as_bytes());
    s
}

/// The short name, its lower-case flags, and the long name when the short one cannot carry the name exactly.
fn name_for(name: &str, taken: &mut BTreeSet<[u8; 11]>) -> Name {
    let (base, ext) = match name.rsplit_once('.') {
        Some((b, e)) if !b.is_empty() => (b, e),
        _ => (name, ""),
    };
    let fits = (1..=8).contains(&base.len()) && ext.len() <= 3 && base.chars().chain(ext.chars()).all(allowed);
    let no_upper = |s: &str| !s.chars().any(|c| c.is_ascii_uppercase());
    let has_lower = |s: &str| s.chars().any(|c| c.is_ascii_lowercase());
    let mut short = None;
    let mut case = 0;
    let mut lossless = false;
    if fits {
        let candidate = pad11(&base.to_ascii_uppercase(), &ext.to_ascii_uppercase());
        if !taken.contains(&candidate) {
            short = Some(candidate);
            // The short name records a lower-case base or extension in flags, but not a mix within one.
            let one_case = |s: &str| no_upper(s) || !has_lower(s);
            if one_case(base) && one_case(ext) {
                case = (has_lower(base) as u8) << 3 | (has_lower(ext) as u8) << 4;
                lossless = true;
            }
        }
    }
    let short = short.unwrap_or_else(|| {
        let clean = |s: &str| -> String {
            s.chars().filter(|c| *c != ' ' && *c != '.').map(|c| if allowed(c) { c.to_ascii_uppercase() } else { '_' }).collect()
        };
        let (b, e) = (clean(base), clean(ext));
        let e = &e[..e.len().min(3)];
        (1..)
            .map(|n| {
                let tail = format!("~{n}");
                pad11(&format!("{}{tail}", &b[..b.len().min(8 - tail.len())]), e)
            })
            .find(|s| !taken.contains(s))
            .unwrap()
    });
    taken.insert(short);
    let long = (!lossless).then(|| name.encode_utf16().collect());
    Name { short, case, long }
}

fn checksum(short: &[u8; 11]) -> u8 {
    short.iter().fold(0u8, |sum, b| ((sum & 1) << 7).wrapping_add(sum >> 1).wrapping_add(*b))
}

fn short_entry(out: &mut [u8], short: &[u8; 11], attr: u8, case: u8, cluster: u32, size: u32) {
    out[..11].copy_from_slice(short);
    out[11] = attr;
    out[12] = case;
    out[14..16].copy_from_slice(&TIME.to_le_bytes());
    for at in [16, 18, 24] {
        out[at..at + 2].copy_from_slice(&DATE.to_le_bytes());
    }
    out[20..22].copy_from_slice(&((cluster >> 16) as u16).to_le_bytes());
    out[22..24].copy_from_slice(&TIME.to_le_bytes());
    out[26..28].copy_from_slice(&(cluster as u16).to_le_bytes());
    out[28..32].copy_from_slice(&size.to_le_bytes());
}

fn long_entries(long: &[u16], short: &[u8; 11]) -> Vec<[u8; 32]> {
    let n = long.len().div_ceil(13);
    let sum = checksum(short);
    (0..n)
        .rev()
        .map(|i| {
            let mut e = [0u8; 32];
            e[0] = (i + 1) as u8 | if i + 1 == n { 0x40 } else { 0 };
            e[11] = 0x0f;
            e[13] = sum;
            let slots = [1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30];
            for (k, at) in slots.iter().enumerate() {
                let j = i * 13 + k;
                let c = match j.cmp(&long.len()) {
                    std::cmp::Ordering::Less => long[j],
                    std::cmp::Ordering::Equal => 0,
                    std::cmp::Ordering::Greater => 0xffff,
                };
                e[*at..*at + 2].copy_from_slice(&c.to_le_bytes());
            }
            e
        })
        .collect()
}

fn flatten<'t, 'a>(dir: &'t Dir<'a>, parent: usize, nodes: &mut Vec<Node<'t, 'a>>) -> usize {
    let me = nodes.len();
    nodes.push(Node { parent, name: None, content: None, children: Vec::new(), bytes: 0, first: 0, clusters: 0 });
    let mut taken = BTreeSet::new();
    let mut kids = Vec::new();
    for d in &dir.dirs {
        let name = name_for(&d.name, &mut taken);
        let k = flatten(d, me, nodes);
        nodes[k].name = Some(name);
        kids.push(k);
    }
    for (fname, content) in &dir.files {
        let k = nodes.len();
        nodes.push(Node {
            parent: me,
            name: Some(name_for(fname, &mut taken)),
            content: Some(content),
            children: Vec::new(),
            bytes: content.len(),
            first: 0,
            clusters: 0,
        });
        kids.push(k);
    }
    nodes[me].children = kids;
    me
}

pub fn build(root: &Dir, f: &Format) -> Vec<u8> {
    let c = f.cluster_bytes as u64;
    let mut nodes = Vec::new();
    flatten(root, 0, &mut nodes);

    // Directory sizes: `.` and `..` (or the label, in the root), then each child's long and short entries.
    for i in 0..nodes.len() {
        if nodes[i].content.is_none() {
            let mut entries = if i == 0 { 1 } else { 2 };
            for &k in &nodes[i].children {
                let long = nodes[k].name.as_ref().unwrap().long.as_ref().map_or(0, |l| l.len().div_ceil(13));
                entries += 1 + long;
            }
            nodes[i].bytes = entries as u64 * 32;
        }
    }
    let mut next = 2u32;
    for n in nodes.iter_mut() {
        n.clusters = n.bytes.div_ceil(c) as u32;
        if n.content.is_none() {
            n.clusters = n.clusters.max(1);
        }
        if n.clusters > 0 {
            n.first = next;
            next += n.clusters;
        }
    }
    let used = (next - 2) as u64;

    // Room to spare, at least the FAT32 minimum, at least what was asked for; then whole MiB.
    let spc = c / SECTOR as u64;
    let mut clusters = (used + used / 8 + (8 << 20) / c).max(MIN_CLUSTERS);
    let fat_sectors = |cl: u64| ((cl + 2) * 4).div_ceil(SECTOR as u64);
    let total_for = |cl: u64| RESERVED as u64 + FATS as u64 * fat_sectors(cl) + cl * spc;
    let want = (total_for(clusters) * SECTOR as u64).max(f.min_bytes).div_ceil(1 << 20) * (1 << 20);
    let total_sectors = want / SECTOR as u64;
    while total_for(clusters + 1) <= total_sectors {
        clusters += 1;
    }
    while total_for(clusters) > total_sectors {
        clusters -= 1;
    }
    let fat_len = fat_sectors(clusters) as usize;
    let data_start = (RESERVED + FATS * fat_len) * SECTOR;
    let mut vol = vec![0u8; total_sectors as usize * SECTOR];

    // Boot sector, FSInfo, and their backups at sectors 6 and 7.
    let free = clusters - used;
    let mut boot = [0u8; SECTOR];
    boot[..3].copy_from_slice(&[0xeb, 0x58, 0x90]);
    boot[3..11].copy_from_slice(b"RAINBOW ");
    boot[11..13].copy_from_slice(&(SECTOR as u16).to_le_bytes());
    boot[13] = spc as u8;
    boot[14..16].copy_from_slice(&(RESERVED as u16).to_le_bytes());
    boot[16] = FATS as u8;
    boot[21] = 0xf8;
    boot[24..26].copy_from_slice(&63u16.to_le_bytes());
    boot[26..28].copy_from_slice(&255u16.to_le_bytes());
    boot[28..32].copy_from_slice(&f.hidden_sectors.to_le_bytes());
    boot[32..36].copy_from_slice(&(total_sectors as u32).to_le_bytes());
    boot[36..40].copy_from_slice(&(fat_len as u32).to_le_bytes());
    boot[44..48].copy_from_slice(&2u32.to_le_bytes());
    boot[48..50].copy_from_slice(&1u16.to_le_bytes());
    boot[50..52].copy_from_slice(&6u16.to_le_bytes());
    boot[64] = 0x80;
    boot[66] = 0x29;
    boot[67..71].copy_from_slice(&f.volume_id.to_le_bytes());
    boot[71..82].copy_from_slice(&f.label);
    boot[82..90].copy_from_slice(b"FAT32   ");
    boot[510..].copy_from_slice(&[0x55, 0xaa]);
    let mut info = [0u8; SECTOR];
    info[..4].copy_from_slice(&0x4161_5252u32.to_le_bytes());
    info[484..488].copy_from_slice(&0x6141_7272u32.to_le_bytes());
    info[488..492].copy_from_slice(&(free as u32).to_le_bytes());
    info[492..496].copy_from_slice(&next.to_le_bytes());
    info[508..].copy_from_slice(&0xaa55_0000u32.to_le_bytes());
    for base in [0, 6] {
        vol[base * SECTOR..(base + 1) * SECTOR].copy_from_slice(&boot);
        vol[(base + 1) * SECTOR..(base + 2) * SECTOR].copy_from_slice(&info);
    }

    // The FAT: two reserved entries, then one contiguous chain per node.
    let mut fat = vec![0u8; fat_len * SECTOR];
    let mut set = |cl: u32, v: u32| fat[cl as usize * 4..cl as usize * 4 + 4].copy_from_slice(&v.to_le_bytes());
    set(0, 0x0fff_fff8);
    set(1, EOC);
    for n in &nodes {
        for k in 0..n.clusters {
            let cl = n.first + k;
            set(cl, if k + 1 == n.clusters { EOC } else { cl + 1 });
        }
    }
    for i in 0..FATS {
        let at = (RESERVED + i * fat_len) * SECTOR;
        vol[at..at + fat.len()].copy_from_slice(&fat);
    }

    let offset = |cl: u32| data_start + (cl as u64 - 2) as usize * c as usize;
    for (i, n) in nodes.iter().enumerate() {
        let at = offset(n.first);
        if let Some(content) = n.content {
            if n.bytes > 0 {
                content.write(&mut vol[at..at + n.bytes as usize]);
            }
            continue;
        }
        let mut entries: Vec<[u8; 32]> = Vec::new();
        let mut e = [0u8; 32];
        if i == 0 {
            short_entry(&mut e, &f.label, 0x08, 0, 0, 0);
            entries.push(e);
        } else {
            let parent = if n.parent == 0 { 0 } else { nodes[n.parent].first };
            short_entry(&mut e, b".          ", 0x10, 0, n.first, 0);
            entries.push(e);
            short_entry(&mut e, b"..         ", 0x10, 0, parent, 0);
            entries.push(e);
        }
        for &k in &n.children {
            let child = &nodes[k];
            let name = child.name.as_ref().unwrap();
            if let Some(long) = &name.long {
                entries.extend(long_entries(long, &name.short));
            }
            let (attr, size) = if child.content.is_some() { (0x20, child.bytes as u32) } else { (0x10, 0) };
            short_entry(&mut e, &name.short, attr, name.case, child.first, size);
            entries.push(e);
        }
        for (j, e) in entries.iter().enumerate() {
            vol[at + j * 32..at + j * 32 + 32].copy_from_slice(e);
        }
    }
    vol
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_names_keep_8_3_names_and_add_long_names_only_when_needed() {
        let mut taken = BTreeSet::new();
        let n = name_for("T000001.mp3", &mut taken);
        assert_eq!((&n.short, n.case, n.long.is_none()), (b"T000001 MP3", 0x10, true));
        let n = name_for("F07", &mut taken);
        assert_eq!((&n.short, n.case, n.long.is_none()), (b"F07        ", 0, true));
        let n = name_for("iPod_Control", &mut taken);
        assert_eq!((&n.short, n.long.is_some()), (b"IPOD_C~1   ", true));
        let n = name_for("iTunesDB", &mut taken);
        assert_eq!((&n.short, n.long.is_some()), (b"ITUNESDB   ", true));
    }
}
