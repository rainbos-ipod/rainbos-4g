//! A write-once HFS+ formatter: lay out a whole directory tree in one pass, every file contiguous, for the music
//! volume of a Mac-formatted player (docs/research/hfs-formatted-players.md).
//!
//! The layout follows what `hdiutil create -fs HFS+` makes, which 3.1.1 mounted in rainbow-emu: 4,096-byte
//! allocation blocks, a 4,096-byte-node catalog and extents overflow file, an empty attributes file with
//! 8,192-byte nodes, no journal, and the unmounted bit set. Names are case-insensitive, as on a restored player.
//! Dates are fixed, so the same tree always gives the same bytes.

use crate::fat32::{Content, Dir};

pub const BLOCK: u64 = 4096;
const NODE: usize = 4096;
const ATTR_NODE: usize = 8192;
const EXTENTS_NODES: u32 = 128;
const ATTR_NODES: u32 = 16;
/// The catalog keeps at least this many free nodes for the firmware's own files.
const SPARE_CATALOG_NODES: u32 = 1024;
/// 2026-01-01 00:00:00 in seconds since 1904-01-01, HFS+'s epoch.
const DATE: u32 = 3_850_070_400;
const ROOT_PARENT: u32 = 1;
const ROOT: u32 = 2;
const FIRST_CNID: u32 = 16;
/// No smaller than a FAT32 volume of 4 KiB clusters, so both formats leave the firmware about as much room.
const MIN_BYTES: u64 = 256 << 20;

pub struct Format {
    pub label: String,
    /// Make the volume at least this large.
    pub min_bytes: u64,
}

struct Item<'t, 'a> {
    cnid: u32,
    parent: u32,
    name: Vec<u16>,
    content: Option<&'t Content<'a>>,
    valence: u32,
    start: u32,
    blocks: u32,
}

fn utf16(name: &str) -> Vec<u16> {
    assert!(name.is_ascii() && !name.contains(':'), "HFS+ names here are ASCII without a colon: {name}");
    name.encode_utf16().collect()
}

/// The order of HFS+'s case-folding compare, which for ASCII folds A to Z onto a to z.
fn folded(name: &[u16]) -> Vec<u16> {
    name.iter().map(|&c| if (b'A' as u16..=b'Z' as u16).contains(&c) { c + 32 } else { c }).collect()
}

fn flatten<'t, 'a>(dir: &'t Dir<'a>, parent: u32, name: Vec<u16>, items: &mut Vec<Item<'t, 'a>>) {
    let me = items.len();
    let cnid = if parent == ROOT_PARENT { ROOT } else { FIRST_CNID + me as u32 - 1 };
    let valence = (dir.dirs.len() + dir.files.len()) as u32;
    items.push(Item { cnid, parent, name, content: None, valence, start: 0, blocks: 0 });
    for d in &dir.dirs {
        flatten(d, cnid, utf16(&d.name), items);
    }
    for (fname, content) in &dir.files {
        let file = FIRST_CNID + items.len() as u32 - 1;
        items.push(Item { cnid: file, parent: cnid, name: utf16(fname), content: Some(content), valence: 0, start: 0, blocks: 0 });
    }
}

/// Each item's record under its parent and name, and its thread record under its own ID, in catalog order.
fn catalog_records(items: &[Item]) -> Vec<(Vec<u8>, Vec<u8>)> {
    let mut records: Vec<(u32, Vec<u16>, Vec<u8>, Vec<u8>)> = Vec::new();
    for it in items {
        let data = if it.content.is_some() { file_record(it) } else { folder_record(it) };
        records.push((it.parent, folded(&it.name), key(it.parent, &it.name), data));
        records.push((it.cnid, Vec::new(), key(it.cnid, &[]), thread_record(it)));
    }
    records.sort_by(|a, b| (a.0, &a.1).cmp(&(b.0, &b.1)));
    for w in records.windows(2) {
        assert!((w[0].0, &w[0].1) != (w[1].0, &w[1].1), "two names differ only in case in one folder");
    }
    records.into_iter().map(|(_, _, k, d)| (k, d)).collect()
}

fn key(parent: u32, name: &[u16]) -> Vec<u8> {
    let mut k = Vec::with_capacity(8 + 2 * name.len());
    k.extend_from_slice(&(6 + 2 * name.len() as u16).to_be_bytes());
    k.extend_from_slice(&parent.to_be_bytes());
    k.extend_from_slice(&(name.len() as u16).to_be_bytes());
    for c in name {
        k.extend_from_slice(&c.to_be_bytes());
    }
    k
}

fn put32(b: &mut [u8], at: usize, v: u32) {
    b[at..at + 4].copy_from_slice(&v.to_be_bytes());
}

fn put16(b: &mut [u8], at: usize, v: u16) {
    b[at..at + 2].copy_from_slice(&v.to_be_bytes());
}

fn fork(b: &mut [u8], bytes: u64, clump: u32, start: u32, blocks: u32) {
    b[..8].copy_from_slice(&bytes.to_be_bytes());
    put32(b, 8, clump);
    put32(b, 12, blocks);
    if blocks > 0 {
        put32(b, 16, start);
        put32(b, 20, blocks);
    }
}

/// The dates, then BSD owner, group and mode, shared by folder and file records from byte 12.
fn dates_and_mode(r: &mut [u8], mode: u16) {
    for i in 0..5 {
        put32(r, 12 + 4 * i, DATE);
    }
    put32(r, 32, 99);
    put32(r, 36, 99);
    put16(r, 42, mode);
}

fn folder_record(item: &Item) -> Vec<u8> {
    let mut r = vec![0u8; 88];
    put16(&mut r, 0, 1);
    put32(&mut r, 4, item.valence);
    put32(&mut r, 8, item.cnid);
    dates_and_mode(&mut r, 0o040755);
    r
}

fn file_record(item: &Item) -> Vec<u8> {
    let mut r = vec![0u8; 248];
    put16(&mut r, 0, 2);
    put16(&mut r, 2, 0x0002); // kHFSThreadExistsMask
    put32(&mut r, 8, item.cnid);
    dates_and_mode(&mut r, 0o100644);
    let bytes = item.content.map_or(0, |c| c.len());
    fork(&mut r[88..168], bytes, 0, item.start, item.blocks);
    r
}

fn thread_record(item: &Item) -> Vec<u8> {
    let mut r = vec![0u8; 8];
    put16(&mut r, 0, if item.content.is_some() { 4 } else { 3 });
    put32(&mut r, 4, item.parent);
    r.extend_from_slice(&key(0, &item.name)[6..]);
    r
}

fn descriptor(node: &mut [u8], flink: u32, kind: i8, height: u8, records: u16) {
    put32(node, 0, flink);
    node[8] = kind as u8;
    node[9] = height;
    put16(node, 10, records);
}

/// Fills a node with records from byte 14 and the offsets table at its end; None if they don't fit.
fn pack(records: &[&[u8]], size: usize) -> Option<Vec<u8>> {
    let body: usize = records.iter().map(|r| r.len()).sum();
    if 14 + body + 2 * (records.len() + 1) > size {
        return None;
    }
    let mut node = vec![0u8; size];
    let mut at = 14;
    for (i, r) in records.iter().enumerate() {
        put16(&mut node, size - 2 * (i + 1), at as u16);
        node[at..at + r.len()].copy_from_slice(r);
        at += r.len();
    }
    put16(&mut node, size - 2 * (records.len() + 1), at as u16);
    Some(node)
}

/// Groups records into as few nodes as hold them, in order.
fn fill(records: &[Vec<u8>], size: usize) -> Vec<Vec<usize>> {
    let mut groups: Vec<Vec<usize>> = vec![Vec::new()];
    for i in 0..records.len() {
        let g = groups.last_mut().unwrap();
        g.push(i);
        let refs: Vec<&[u8]> = g.iter().map(|&k| records[k].as_slice()).collect();
        if pack(&refs, size).is_none() {
            g.pop();
            assert!(!g.is_empty(), "a record larger than a node");
            groups.push(vec![i]);
        }
    }
    groups
}

struct Header {
    depth: u16,
    root: u32,
    leaf_records: u32,
    first_leaf: u32,
    last_leaf: u32,
    node_size: usize,
    max_key: u16,
    total: u32,
    used: u32,
    compare: u8,
    attributes: u32,
}

fn header_node(h: &Header) -> Vec<u8> {
    let size = h.node_size;
    let map_bytes = size - 256;
    assert!(h.total as usize <= map_bytes * 8, "a B-tree too large for its header node's map");
    let mut rec = vec![0u8; 106];
    put16(&mut rec, 0, h.depth);
    put32(&mut rec, 2, h.root);
    put32(&mut rec, 6, h.leaf_records);
    put32(&mut rec, 10, h.first_leaf);
    put32(&mut rec, 14, h.last_leaf);
    put16(&mut rec, 18, size as u16);
    put16(&mut rec, 20, h.max_key);
    put32(&mut rec, 22, h.total);
    put32(&mut rec, 26, h.total - h.used);
    put32(&mut rec, 32, h.total * size as u32);
    rec[37] = h.compare;
    put32(&mut rec, 38, h.attributes);
    let user = vec![0u8; 128];
    let mut map = vec![0u8; map_bytes];
    for n in 0..h.used as usize {
        map[n / 8] |= 0x80 >> (n % 8);
    }
    let mut node = pack(&[&rec, &user, &map], size).expect("the header node's three records fit");
    descriptor(&mut node, 0, 1, 0, 3);
    node
}

/// A B-tree holding `records`, each a key and its data, sorted: the header node, the leaves, then each index
/// level up to the root. Returns the nodes, `total` of them, the unused ones zero.
fn btree(records: &[(Vec<u8>, Vec<u8>)], node_size: usize, total: u32, max_key: u16, compare: u8, attributes: u32) -> (Vec<u8>, u32) {
    let leaf_recs: Vec<Vec<u8>> = records.iter().map(|(k, d)| [k.as_slice(), d.as_slice()].concat()).collect();
    let mut nodes: Vec<Vec<u8>> = Vec::new();
    let mut level: Vec<(Vec<u8>, u32)> = Vec::new();
    let groups = fill(&leaf_recs, node_size);
    let first = 1u32;
    for (i, g) in groups.iter().enumerate() {
        let refs: Vec<&[u8]> = g.iter().map(|&k| leaf_recs[k].as_slice()).collect();
        let mut node = pack(&refs, node_size).unwrap();
        let n = first + i as u32;
        let flink = if i + 1 < groups.len() { n + 1 } else { 0 };
        descriptor(&mut node, flink, -1, 1, g.len() as u16);
        put32(&mut node, 4, if i > 0 { n - 1 } else { 0 });
        nodes.push(node);
        level.push((records[g[0]].0.clone(), n));
    }
    let last = first + groups.len() as u32 - 1;
    let mut height = 1u8;
    while level.len() > 1 {
        height += 1;
        let recs: Vec<Vec<u8>> = level.iter().map(|(k, n)| [k.as_slice(), &n.to_be_bytes()].concat()).collect();
        let groups = fill(&recs, node_size);
        let base = 1 + nodes.len() as u32;
        let mut up = Vec::new();
        for (i, g) in groups.iter().enumerate() {
            let refs: Vec<&[u8]> = g.iter().map(|&k| recs[k].as_slice()).collect();
            let mut node = pack(&refs, node_size).unwrap();
            let n = base + i as u32;
            descriptor(&mut node, if i + 1 < groups.len() { n + 1 } else { 0 }, 0, height, g.len() as u16);
            put32(&mut node, 4, if i > 0 { n - 1 } else { 0 });
            nodes.push(node);
            up.push((level[g[0]].0.clone(), n));
        }
        level = up;
    }
    let used = 1 + nodes.len() as u32;
    let total = total.max(used + SPARE_CATALOG_NODES);
    let h = Header {
        depth: height as u16,
        root: level[0].1,
        leaf_records: records.len() as u32,
        first_leaf: first,
        last_leaf: last,
        node_size,
        max_key,
        total,
        used,
        compare,
        attributes,
    };
    let mut out = header_node(&h);
    for n in nodes {
        out.extend_from_slice(&n);
    }
    out.resize(total as usize * node_size, 0);
    (out, total)
}

/// An empty B-tree: a header node and `total - 1` free nodes.
fn empty_btree(node_size: usize, total: u32, max_key: u16, attributes: u32) -> Vec<u8> {
    let h = Header {
        depth: 0,
        root: 0,
        leaf_records: 0,
        first_leaf: 0,
        last_leaf: 0,
        node_size,
        max_key,
        total,
        used: 1,
        compare: 0,
        attributes,
    };
    let mut out = header_node(&h);
    out.resize(total as usize * node_size, 0);
    out
}

/// kBTBigKeysMask, and for the catalog and attributes files kBTVariableIndexKeysMask.
const BIG_KEYS: u32 = 2;
const VARIABLE_INDEX_KEYS: u32 = 4;

pub fn build(root: &Dir, f: &Format) -> Vec<u8> {
    let mut items = Vec::new();
    flatten(root, ROOT_PARENT, utf16(&f.label), &mut items);
    let next_cnid = FIRST_CNID + items.len() as u32 - 1;

    // The catalog's size doesn't depend on where the files go, so size it first and fill it in once they have
    // their blocks.
    let (catalog, catalog_nodes) = btree(&catalog_records(&items), NODE, 0, 516, 0xcf, BIG_KEYS | VARIABLE_INDEX_KEYS);
    let extents = empty_btree(NODE, EXTENTS_NODES, 10, BIG_KEYS);
    let attrs = empty_btree(ATTR_NODE, ATTR_NODES, 266, BIG_KEYS | VARIABLE_INDEX_KEYS);

    let blocks_of = |bytes: u64| bytes.div_ceil(BLOCK) as u32;
    let content_blocks: u64 = items.iter().filter_map(|i| i.content).map(|c| blocks_of(c.len()) as u64).sum();
    let meta = 1 + blocks_of(extents.len() as u64) + blocks_of(attrs.len() as u64) + blocks_of(catalog.len() as u64);
    // Room to spare, at least the minimum, at least what was asked for; then whole MiB.
    let used = (meta as u64 + content_blocks) * BLOCK;
    let want = (used + used / 8 + (8 << 20)).max(MIN_BYTES).max(f.min_bytes).div_ceil(1 << 20) * (1 << 20);
    let total_blocks = (want / BLOCK) as u32;
    let bitmap_blocks = blocks_of(total_blocks.div_ceil(8) as u64);

    let bitmap_start = 1;
    let extents_start = bitmap_start + bitmap_blocks;
    let attrs_start = extents_start + blocks_of(extents.len() as u64);
    let catalog_start = attrs_start + blocks_of(attrs.len() as u64);
    let mut next = catalog_start + blocks_of(catalog.len() as u64);
    for it in items.iter_mut() {
        if let Some(c) = it.content {
            it.blocks = blocks_of(c.len());
            if it.blocks > 0 {
                it.start = next;
                next += it.blocks;
            }
        }
    }
    let last = total_blocks - 1;
    assert!(next < last, "the volume is too small for its files");

    let (catalog, again) = btree(&catalog_records(&items), NODE, catalog_nodes, 516, 0xcf, BIG_KEYS | VARIABLE_INDEX_KEYS);
    assert_eq!(again, catalog_nodes);

    let mut vol = vec![0u8; want as usize];
    let at = |block: u32| block as usize * BLOCK as usize;
    let mut bitmap = vec![0u8; bitmap_blocks as usize * BLOCK as usize];
    for b in (0..next).chain([last]) {
        bitmap[b as usize / 8] |= 0x80 >> (b % 8);
    }
    vol[at(bitmap_start)..at(bitmap_start) + bitmap.len()].copy_from_slice(&bitmap);
    vol[at(extents_start)..at(extents_start) + extents.len()].copy_from_slice(&extents);
    vol[at(attrs_start)..at(attrs_start) + attrs.len()].copy_from_slice(&attrs);
    vol[at(catalog_start)..at(catalog_start) + catalog.len()].copy_from_slice(&catalog);
    for it in &items {
        if let (Some(c), true) = (it.content, it.blocks > 0) {
            c.write(&mut vol[at(it.start)..at(it.start) + c.len() as usize]);
        }
    }

    let files = items.iter().filter(|i| i.content.is_some()).count() as u32;
    let folders = items.len() as u32 - files - 1;
    let mut vh = [0u8; 512];
    vh[..2].copy_from_slice(b"H+");
    put16(&mut vh, 2, 4);
    put32(&mut vh, 4, 0x100); // kHFSVolumeUnmountedBit
    vh[8..12].copy_from_slice(b"10.0");
    for o in [16, 20, 28] {
        put32(&mut vh, o, DATE);
    }
    put32(&mut vh, 32, files);
    put32(&mut vh, 36, folders);
    put32(&mut vh, 40, BLOCK as u32);
    put32(&mut vh, 44, total_blocks);
    put32(&mut vh, 48, total_blocks - next - 1);
    put32(&mut vh, 52, next);
    put32(&mut vh, 56, 65536);
    put32(&mut vh, 60, 65536);
    put32(&mut vh, 64, next_cnid);
    put32(&mut vh, 68, 1);
    vh[72..80].copy_from_slice(&1u64.to_be_bytes()); // MacRoman
    let forks = [
        (bitmap.len() as u64, bitmap_start, bitmap_blocks),
        (extents.len() as u64, extents_start, blocks_of(extents.len() as u64)),
        (catalog.len() as u64, catalog_start, blocks_of(catalog.len() as u64)),
        (attrs.len() as u64, attrs_start, blocks_of(attrs.len() as u64)),
    ];
    for (i, (bytes, start, blocks)) in forks.into_iter().enumerate() {
        let clump = if i == 0 { BLOCK as u32 } else { bytes as u32 };
        fork(&mut vh[112 + 80 * i..192 + 80 * i], bytes, clump, start, blocks);
    }
    vol[1024..1536].copy_from_slice(&vh);
    let alt = want as usize - 1024;
    vol[alt..alt + 512].copy_from_slice(&vh);
    vol
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_catalog_sorts_by_parent_then_folded_name_with_each_thread_first() {
        let mut root = Dir::root();
        root.dir("b").file("Zed.txt", Content::Bytes(b"z"));
        root.dir("b").file("apple.txt", Content::Bytes(b"a"));
        root.dir("A");
        let mut items = Vec::new();
        flatten(&root, ROOT_PARENT, utf16("V"), &mut items);
        let names: Vec<(u32, u32, String)> =
            items.iter().map(|i| (i.cnid, i.parent, String::from_utf16(&i.name).unwrap())).collect();
        assert_eq!(names, [(2, 1, "V".into()), (16, 2, "b".into()), (17, 16, "Zed.txt".into()), (18, 16, "apple.txt".into()),
            (19, 2, "A".into())]);
        assert!(folded(&utf16("apple.txt")) < folded(&utf16("Zed.txt")));
        assert!(folded(&utf16("A")) < folded(&utf16("b")));
    }

    #[test]
    fn a_catalog_too_big_for_one_leaf_gets_an_index_whose_keys_are_each_leafs_first() {
        let records: Vec<(Vec<u8>, Vec<u8>)> =
            (0..400u32).map(|i| (key(2, &utf16(&format!("T{i:06}.mp3"))), vec![0u8; 248])).collect();
        let (tree, total) = btree(&records, NODE, 0, 516, 0xcf, 6);
        let node = |n: usize| &tree[n * NODE..(n + 1) * NODE];
        let be32 = |b: &[u8], at: usize| u32::from_be_bytes(b[at..at + 4].try_into().unwrap());
        let depth = u16::from_be_bytes(node(0)[14..16].try_into().unwrap());
        let root = be32(node(0), 16) as usize;
        assert_eq!((depth, node(root)[8], node(root)[9]), (2, 0, 2));
        let leaves = u16::from_be_bytes(node(root)[10..12].try_into().unwrap()) as usize;
        assert!(leaves > 1);
        assert_eq!(be32(node(0), 28), leaves as u32, "the last leaf");
        assert_eq!(total, 1 + leaves as u32 + 1 + SPARE_CATALOG_NODES);
        // The root's second record points at the second leaf, keyed by that leaf's first record's key.
        let off = |n: &[u8], i: usize| u16::from_be_bytes(n[NODE - 2 * (i + 1)..NODE - 2 * i].try_into().unwrap()) as usize;
        let r = &node(root)[off(node(root), 1)..];
        let klen = 2 + u16::from_be_bytes(r[..2].try_into().unwrap()) as usize;
        let child = be32(r, klen) as usize;
        assert_eq!(child, 2);
        assert_eq!(&node(child)[14..14 + klen], &r[..klen]);
        assert_eq!(node(child)[8], 0xff);
    }
}
