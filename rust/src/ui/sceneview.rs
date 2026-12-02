//! Scene view (docs/features/lpc-ui.md §5): `m` swaps STORY for the place at 1x and every present character at
//! 1x (LPC, else the kit figure), acting out the scene. Twin of python/rpgtui/ui/sceneview.py: same pixels
//! (python/rpgtui/data/sceneview_vectors.json). compose() is pure; one px = one half-block.
use crate::art::pixel_scene::Px;
use std::sync::Arc;

pub type Rows = Vec<Vec<Px>>;
pub type Rgb = (u8, u8, u8);

pub const INK: Rgb = (11, 13, 28);
pub const ART: i64 = 4; // art px per band px of the 384x192 art (stage ART)
pub const PITCH: i64 = 40; // px between figure centres: an LPC body is ~32 px wide
pub const MARGIN: i64 = 3; // view rows below the feet
pub const STEP: i64 = 2; // ticks per action frame (12 fps -> 6 frames/s)
const BOB: (i64, i64, i64) = (48, 10, 13); // idle breathing, as on the band

/// A figure's poses: 2 = (stand, low) breathing; any other count = an action row's frames.
pub type Frames = Arc<Vec<Rows>>;

pub fn fits(vw: i64) -> usize { ((vw - PITCH).div_euclid(PITCH) + 1).max(1) as usize }

pub fn slots(n: usize, vw: i64) -> Vec<i64> {
    let x0 = vw / 2 - (n as i64 - 1) * PITCH / 2;
    (0..n as i64).map(|i| x0 + i * PITCH).collect()
}

pub fn feet(rows: &Rows) -> i64 { rows.iter().rposition(|r| r.iter().any(|p| p.is_some())).map_or(-1, |y| y as i64) }

pub fn pose(frames: &[Rows], i: usize, tick: i64) -> usize {
    if frames.len() == 2 {
        return ((tick + BOB.2 * i as i64).rem_euclid(BOB.0) < BOB.1) as usize;
    }
    (tick.div_euclid(STEP) + 3 * i as i64).rem_euclid(frames.len() as i64) as usize
}

/// An art px recolour: look(ax, ay, p) -> p (the band's time of day / night lights / storm flash).
pub type Look<'a> = &'a dyn Fn(usize, usize, Rgb) -> Rgb;

/// src = art rows; figs = per cast member (hero first) its frames. fy = the view row of the floor line and every
/// figure's feet (None = vh - MARGIN; the band puts it below its bottom edge so the 1x figures show head to waist,
/// lpc-everywhere.md). -> (vh x vw grid, figure x centres drawn).
pub fn compose(src: &[Vec<Rgb>], floor: i64, figs: &[Frames], vw: i64, vh: i64, tick: i64, fy: Option<i64>, look: Option<Look>) -> (Vec<Vec<Rgb>>, Vec<i64>) {
    let (ah, aw) = (src.len() as i64, src[0].len() as i64);
    let a = (aw / 96).max(1);
    let fy = fy.unwrap_or(vh - MARGIN);
    let mut grid: Vec<Vec<Rgb>> = (0..vh).map(|y| {
        let ay = (floor + ((y - fy) * a).div_euclid(ART)).clamp(0, ah - 1) as usize;
        (0..vw).map(|x| {
            let ax = aw / 2 + ((x - vw / 2) * a).div_euclid(ART);
            if !(0..aw).contains(&ax) { return INK; }
            let p = src[ay][ax as usize];
            look.map_or(p, |l| l(ax as usize, ay, p))
        }).collect()
    }).collect();
    let n = figs.len().min(fits(vw));
    let xs = slots(n, vw);
    for i in (1..n).chain((0..n).take(1)) { // NPCs, then the hero on top
        let px = &figs[i][pose(&figs[i], i, tick)];
        let (x0, y0) = (xs[i] - px.first().map_or(0, |r| r.len()) as i64 / 2, fy - feet(px));
        for (y, r) in px.iter().enumerate() {
            let gy = y0 + y as i64;
            if !(0..vh).contains(&gy) { continue; }
            for (x, p) in r.iter().enumerate() {
                let gx = x0 + x as i64;
                if let (Some(c), true) = (p, (0..vw).contains(&gx)) { grid[gy as usize][gx as usize] = *c; }
            }
        }
    }
    (grid, xs)
}

pub const FIG_H: i64 = 55; // view px a whole figure needs above its margin: 1 headroom + the tallest LPC body (54, wuxia topknot; owner OK 2026-12-01)
pub const TALL: i64 = FIG_H - 1; // the tallest body drawn 1:1; taller (npckit / imported art) is picked down

/// A figure taller than TALL px (npckit fallback / imported art) at the standard figure height: every k-th px (k whole,
/// the feet row kept; picked, never averaged). Others pass through. Twin of python sceneview.fit_fig.
pub fn fit_fig(rows: &Rows) -> Rows {
    let ys: Vec<i64> = rows.iter().enumerate().filter(|(_, r)| r.iter().any(|p| p.is_some())).map(|(y, _)| y as i64).collect();
    let (Some(&t), Some(&b)) = (ys.first(), ys.last()) else { return rows.clone() };
    if b - t < TALL { return rows.clone(); }
    let k = ((b - t + 1 + TALL - 1) / TALL) as usize;
    rows.iter().skip(b as usize % k).step_by(k).map(|r| r.iter().step_by(k).copied().collect()).collect()
}

/// Art px per view px so a whole figure (head to feet) fits a view vh px high (python sceneview.zoom).
pub fn zoom(vh: i64, margin: i64) -> i64 { ((FIG_H + margin + vh.max(1) - 1) / vh.max(1)).max(1) }

/// compose() framed so every figure shows head to feet: a vw*z x vh*z view, then every z-th px (top-left of
/// each block, never averaged). -> (grid, view-x centres, z). Twin of python sceneview.compose_fit.
pub fn compose_fit(src: &[Vec<Rgb>], floor: i64, figs: &[Frames], vw: i64, vh: i64, tick: i64, margin: i64, look: Option<Look>) -> (Vec<Vec<Rgb>>, Vec<i64>, i64) {
    let z = zoom(vh, margin);
    let (g, xs) = compose(src, floor, figs, vw * z, vh * z, tick, Some(vh * z - margin), look);
    let g = if z > 1 {
        g.iter().step_by(z as usize).take(vh as usize).map(|r| r.iter().step_by(z as usize).take(vw as usize).copied().collect()).collect()
    } else { g };
    (g, xs.into_iter().map(|x| x.div_euclid(z)).collect(), z)
}

/// A cast figure's frames: an LPC figure acts its scene row out (walk / idle = breathing); a kit / imported figure
/// breathes on its own rows (no low pose: the same frame twice), picked to the standard height (fit_fig).
pub fn frames_of(fig: &crate::ui::stage::Fig) -> Frames {
    match &fig.lpc {
        Some(l) if l.row != "walk" && l.row != "idle" => {
            let acts = crate::art::lpc_words::action(l);
            if acts.len() > 2 { acts } else { Arc::new(vec![l.stand.clone(), l.down.clone()]) }
        }
        Some(l) => Arc::new(vec![l.stand.clone(), l.down.clone()]),
        None => { let px = fit_fig(&fig.px); Arc::new(vec![px.clone(), px]) }
    }
}


/// lpc-look.md: the framed painting's rails, outer to inner (px), and the wall around it.
pub const FRAME: [Rgb; 5] = [(70, 48, 20), (201, 162, 39), (240, 206, 96), (201, 162, 39), (70, 48, 20)];
pub const WALL: Rgb = (24, 20, 34);

/// art = rows of px (the picture at 1x: never scaled; cut to its centre when the view is smaller) -> a vh x vw grid:
/// a gold frame of FRAME.len() px rails around the picture, centred on a WALL background.
pub fn painting(art: &[Vec<Px>], vw: i64, vh: i64) -> Vec<Vec<Rgb>> {
    let f = FRAME.len() as i64;
    let (w, h) = (art.first().map_or(0, |r| r.len()) as i64, art.len() as i64);
    let (aw, ah) = (w.min((vw - 2 * f).max(0)), h.min((vh - 2 * f).max(0)));
    let (ax, ay) = ((w - aw) / 2, (h - ah) / 2);
    let (x0, y0) = ((vw - aw).div_euclid(2) - f, (vh - ah).div_euclid(2) - f);
    let mut grid = vec![vec![WALL; vw.max(0) as usize]; vh.max(0) as usize];
    for y in 0..ah + 2 * f {
        for x in 0..aw + 2 * f {
            let d = x.min(y).min(aw + 2 * f - 1 - x).min(ah + 2 * f - 1 - y); // rail index from the outside in
            let p = if d < f { FRAME[d as usize] } else { art[(ay + y - f) as usize][(ax + x - f) as usize].unwrap_or(WALL) };
            if (0..vw).contains(&(x0 + x)) && (0..vh).contains(&(y0 + y)) {
                grid[(y0 + y) as usize][(x0 + x) as usize] = p;
            }
        }
    }
    grid
}
pub fn digest(grid: &[Vec<Rgb>]) -> String {
    use sha2::{Digest, Sha256};
    let s = grid.iter().map(|r| r.iter().map(|p| format!("{:02x}{:02x}{:02x}", p.0, p.1, p.2)).collect::<Vec<_>>().join(",")).collect::<Vec<_>>().join("/");
    format!("{:x}", Sha256::digest(s.as_bytes()))[..16].to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn block(w: usize, h: usize, c: Rgb, shift: i64) -> Rows {
        (0..96).map(|y| (0..64i64).map(|x| {
            let x0 = 32 - w as i64 / 2 + shift;
            (x >= x0 && x < 32 + w as i64 / 2 + shift && y >= 95 - h).then_some(c)
        }).collect()).collect()
    }

    #[test]
    fn sceneview_matches_python() {
        let src: Vec<Vec<Rgb>> = (0..192).map(|y| (0..384).map(|x| (((x * 7) % 256) as u8, ((y * 5) % 256) as u8, ((x + y) % 256) as u8)).collect()).collect();
        let hero = Arc::new(vec![block(20, 40, (250, 10, 10), 0), block(20, 39, (250, 10, 10), 0)]);
        let npc = Arc::new(vec![block(28, 50, (10, 250, 10), 0), block(28, 49, (10, 250, 10), 0)]);
        let actor = Arc::new([-4, 0, 4].iter().map(|&s| block(16, 44, (10, 10, 250), s)).collect::<Vec<_>>());
        let figs = [hero, npc, actor];
        let want: serde_json::Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/sceneview_vectors.json")).unwrap();
        for c in want["cases"].as_array().unwrap() {
            let (vw, vh, t) = (c["vw"].as_i64().unwrap(), c["vh"].as_i64().unwrap(), c["tick"].as_i64().unwrap());
            // band cases: fy below the view + a look (every art px darkened by half)
            let half = |_: usize, _: usize, p: Rgb| (p.0 / 2, p.1 / 2, p.2 / 2);
            let fy = c["fy"].as_i64();
            let (g, xs) = compose(&src, 150, &figs, vw, vh, t, fy, fy.map(|_| &half as Look));
            assert_eq!(xs, c["xs"].as_array().unwrap().iter().map(|v| v.as_i64().unwrap()).collect::<Vec<_>>(), "{vw}x{vh}");
            assert_eq!(digest(&g), c["digest"].as_str().unwrap(), "{vw}x{vh} t{t}");
        }
        assert_eq!((fits(40), fits(80), fits(120), slots(3, 120)), (1, 2, 3, vec![20, 60, 100]));
        // lpc-look.md: the framed painting (1x art, cut to the centre when the view is smaller, never scaled)
        let art: Vec<Vec<Px>> = (0..48).map(|y| (0..96).map(|x| ((x + y) % 7 != 0).then_some((((x * 9) % 256) as u8, ((y * 11) % 256) as u8, 90))).collect()).collect();
        let pg: Vec<String> = [(120, 60), (100, 50), (60, 30)].iter().map(|&(w, h)| digest(&painting(&art, w, h))).collect();
        assert_eq!(serde_json::json!(pg), want["painting"]);
        let big = painting(&art, 120, 60);
        assert!(big[1][7] == FRAME[0] && Some(big[6][13]) == art[0][1] && big[0][0] == WALL && big[6][12] == WALL);
    }
}
