//! "pxb/1" packed art (spec: assets/pixel/src/pack_art.py). An asset is `<name>.json` (image nodes carry
//! `"px": [offset, w, h]`) + `<name>.bin` (zlib of every image's bytes): pixel (x, y) = raw[offset + y*w + x].
//! Plain art: byte = palette index, 255 = transparent. Token atlas (npc kit): byte = index into "tokens".
use std::io::Read;

/// (json, bin) of one asset.
pub type Packed<'a> = (&'a str, &'a [u8]);

/// Embed `python/rpgtui/<path>.json` + `.bin` as a `Packed`.
macro_rules! art {
    ($p:literal) => {
        (include_str!(concat!("../../../python/rpgtui/", $p, ".json")), include_bytes!(concat!("../../../python/rpgtui/", $p, ".bin")) as &[u8])
    };
}
pub(crate) use art;

/// The image bytes of a .bin (empty in, empty out: a hex-only doc).
pub fn inflate(bin: &[u8]) -> std::io::Result<Vec<u8>> {
    let mut raw = Vec::new();
    if !bin.is_empty() {
        flate2::read::ZlibDecoder::new(bin).read_to_end(&mut raw)?;
    }
    Ok(raw)
}

/// One image node -> rows of bytes: packed `px` into `raw`, else the old hex `rows` (dev / authoring
/// copies; ".." = 255). Out-of-range refs give no pixels rather than a panic.
pub fn image(px: Option<[usize; 3]>, rows: &[String], raw: &[u8]) -> Vec<Vec<u8>> {
    match px {
        Some([o, w, h]) => raw.get(o..o + w * h).map_or(vec![], |b| b.chunks(w.max(1)).map(<[u8]>::to_vec).collect()),
        None => rows.iter().map(|r| r.as_bytes().chunks(2).map(|c| match c {
            b".." => 255,
            _ => std::str::from_utf8(c).ok().and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0),
        }).collect()).collect(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Packed art reads the same pixels the python reader does (HD art 2: values from python
    /// rpgtui.art.artbin.rows on backgrounds/horror and data/kits/npc/atlas, an independent decoder).
    #[test]
    fn packed_matches_old_hex() {
        let (json, bin) = art!("backgrounds/horror");
        let doc: serde_json::Value = serde_json::from_str(json).unwrap();
        let raw = inflate(bin).unwrap();
        let px = |v: &serde_json::Value| -> Option<[usize; 3]> { serde_json::from_value(v["px"].clone()).ok() };
        let f0 = image(px(&doc["frames"][0]), &[], &raw);
        assert_eq!((f0[0].len(), f0.len()), (384, 192));
        assert_eq!([f0[0][0], f0[0][383], f0[95][192], f0[191][0], f0[191][383]], HORROR_F0);
        let crack = image(px(&doc["crack_overlay"]), &[], &raw);
        assert_eq!([crack[0][0], crack[CRACK_AT.0][CRACK_AT.1]], [255, CRACK_AT.2]);
        assert_eq!(image(None, &["..0aff".into()], &[]), vec![vec![255, 10, 255]]);

        let (json, bin) = art!("data/kits/npc/atlas");
        let doc: serde_json::Value = serde_json::from_str(json).unwrap();
        let raw = inflate(bin).unwrap();
        let tok = |b: u8| doc["tokens"][b as usize].as_str().unwrap().to_string();
        let part = image(px(&doc["parts"][NPC_PART]["rows_m"]), &[], &raw);
        assert_eq!((part[0].len(), part.len()), (64, 96));
        let got: Vec<String> = NPC_AT.iter().map(|&(y, x, _)| tok(part[y][x])).collect();
        assert_eq!(got, NPC_AT.iter().map(|t| t.2.to_string()).collect::<Vec<_>>());
    }
    const HORROR_F0: [u8; 5] = [0xcd, 0xcd, 0xf9, 0xa5, 0xa5];
    const CRACK_AT: (usize, usize, u8) = (0, 5, 0x03);
    const NPC_PART: &str = "back/cloak_long";
    const NPC_AT: [(usize, usize, &str); 4] = [(0, 0, ".."), (35, 25, "k2"), (35, 40, "k4"), (42, 25, "k1")];
}
