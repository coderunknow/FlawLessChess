//! Win/draw/loss display model for the UCI `UCI_ShowWDL` option.
//!
//! The model is a **display heuristic**, not a calibrated rating predictor: it maps a
//! centipawn score to per-mille `(win, draw, loss)` probabilities so GUIs can show a
//! WDL bar. It is deterministic, pure, and symmetric under `score -> -score`
//! (with `win`/`loss` swapped), which the unit tests pin across the whole range.
//!
//! Model (fixed, move-count independent):
//!   * `x = score_cp / 100` (pawn units);
//!   * draw share `d(x) = 0.52 * exp(-0.73 * x^2)` — maximal at equality, vanishing
//!     as the position becomes decided (a fixed 52% amplitude models the empirical draw
//!     rate of balanced middlegames);
//!   * the decisive share `1 - d(x)` is split by the logistic `L(x) = 1 / (1 + exp(-1.65 * x))`:
//!     `win = (1 - d) * L`, `loss = (1 - d) * (1 - L)`. The steepness is chosen so that
//!     +100 cp reads ≈ (629, 250, 121) per mille;
//!   * forced mates (`|score| >= MATE_BOUND`) are fully decided: (1000, 0, 0) or (0, 0, 1000).
//!
//! Rounding: `win` and `loss` are the analytic values rounded to per mille. Both are
//! monotone in the score and `round` is monotone, so the per-mille `win` never decreases
//! (and `loss` never increases) with the score — no rounding wobble. `draw` absorbs the
//! rounding residual (`draw = 1000 - win - loss`), clamped at 0 with a one-per-mille
//! correction on `loss` in the residual edge case (`win + loss = 1001`, only reachable
//! where `loss >= 1`), so the triple always sums to exactly 1000.

use crate::eval::MATE_BOUND;

/// Logistic steepness (per pawn unit) for the decisive-share split.
const LOGISTIC_K: f64 = 1.65;
/// Draw-share amplitude at equality.
const DRAW_AMPLITUDE: f64 = 0.52;
/// Draw-share decay per squared pawn unit.
const DRAW_DECAY: f64 = 0.73;

/// `(win, draw, loss)` per mille for a search score from the point of view of the
/// side that would receive the score. Sums to exactly 1000.
pub fn wdl_per_mille(score_cp: i32) -> (u32, u32, u32) {
    if score_cp >= MATE_BOUND {
        return (1000, 0, 0);
    }
    if score_cp <= -MATE_BOUND {
        return (0, 0, 1000);
    }
    let x = f64::from(score_cp) / 100.0;
    let draw = DRAW_AMPLITUDE * (-DRAW_DECAY * x * x).exp();
    let win_decisive = 1.0 / (1.0 + (-LOGISTIC_K * x).exp());
    let win = (1.0 - draw) * win_decisive;
    let loss = (1.0 - draw) * (1.0 - win_decisive);
    let mut w = (win * 1000.0).round() as i64;
    let mut l = (loss * 1000.0).round() as i64;
    let mut d = 1000 - w - l;
    if d < 0 {
        // win + loss = 1001: only possible where loss >= 1 (win <= 1000), so the
        // correction lands on `loss` and cannot push it below zero.
        l -= 1;
        d = 0;
    }
    // Defensive clamps (unreachable with this model; keep the contract total-safe).
    w = w.clamp(0, 1000);
    l = l.clamp(0, 1000);
    d = d.clamp(0, 1000);
    (w as u32, d as u32, l as u32)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::eval::MATE_SCORE;

    #[test]
    fn triple_always_sums_to_1000_and_stays_non_negative() {
        for cp in (-MATE_BOUND + 1..MATE_BOUND).step_by(37) {
            let (w, d, l) = wdl_per_mille(cp);
            assert_eq!(w + d + l, 1000, "cp {cp}");
            assert!(w <= 1000 && d <= 1000 && l <= 1000);
        }
    }

    #[test]
    fn mate_scores_are_fully_decided() {
        assert_eq!(wdl_per_mille(MATE_SCORE), (1000, 0, 0));
        assert_eq!(wdl_per_mille(MATE_BOUND), (1000, 0, 0));
        assert_eq!(wdl_per_mille(-MATE_SCORE), (0, 0, 1000));
        assert_eq!(wdl_per_mille(-MATE_BOUND), (0, 0, 1000));
    }

    #[test]
    fn symmetry_under_sign_flip() {
        for cp in (-MATE_BOUND + 1..MATE_BOUND).step_by(37) {
            let (w, d, l) = wdl_per_mille(cp);
            let (w2, d2, l2) = wdl_per_mille(-cp);
            assert_eq!((w, d, l), (l2, d2, w2), "cp {cp}");
        }
    }

    #[test]
    fn win_and_loss_are_monotone_in_score_without_rounding_wobble() {
        let mut prev_w = 0u32;
        let mut prev_l = 1000u32;
        for cp in -MATE_BOUND + 1..MATE_BOUND {
            let (w, _d, l) = wdl_per_mille(cp);
            assert!(w >= prev_w, "win not monotone at cp {cp}: {w} < {prev_w}");
            assert!(l <= prev_l, "loss not monotone at cp {cp}: {l} > {prev_l}");
            prev_w = w;
            prev_l = l;
        }
    }

    #[test]
    fn equality_splits_the_decisive_share_evenly() {
        let (w, d, l) = wdl_per_mille(0);
        assert_eq!(w, l);
        // 0.52 amplitude at x = 0: draw rounds to 520 per mille, decisive share 480.
        assert_eq!((w, d, l), (240, 520, 240));
    }

    #[test]
    fn anchor_scores_match_the_documented_model() {
        // Calibration anchors from the module header.
        assert_eq!(wdl_per_mille(100), (629, 250, 121));
        assert_eq!(wdl_per_mille(-100), (121, 250, 629));
        assert_eq!(wdl_per_mille(200), (937, 28, 35));
    }
}
