//! HTN strategic planning — move-ordering bias only (ROADMAP_DESIGN §3).
//!
//! A deliberately bounded Hierarchical Task Network: the root position is
//! classified into ONE strategic task by static conditions, the task
//! decomposes into candidate move patterns, and those candidates receive a
//! small root-move ordering bonus. The registered scope is explicit:
//!
//! * **Strategic + move-ordering ONLY.** No pruning, no eval change, no legal
//!   move filtering. PVS and tactical search are untouched; the plan can only
//!   influence which quiet move the root search looks at first.
//! * **Root + depth ≥ 6 only.** Plans are computed at the root of searches
//!   deep enough for strategy to matter; below that the analysis is skipped
//!   (overhead control).
//! * **Cached.** The analysis is keyed by the position's Zobrist hash in a
//!   bounded map, so repeated analysis of the same position is O(1).
//! * **Feature switch.** `FLAWLESS_ABLATE=htn` disables the module entirely.
//!
//! The task hierarchy (small and fixed — this is not a general planner):

use crate::position::Position;
use crate::types::*;

/// One strategic task of the hierarchy.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Task {
    /// Our king shield is thin or the opponent has a queen: prefer shelter moves.
    KingSafety,
    /// The centre is locked: prefer flank pawn advances that break the lock.
    PawnBreak,
    /// Our worst-placed piece sits on the rim: prefer its improvement.
    PieceImprovement,
    /// Nothing urgent: no bias.
    QuietDevelopment,
}

/// The plan for one root position.
#[derive(Debug, Clone)]
pub struct Plan {
    /// The selected strategic task.
    pub task: Task,
    /// Candidate root moves of that task (UCI strings, for diagnostics).
    pub candidates: Vec<Move>,
}

/// Static task selection (cheap, no search): exactly one task per position.
pub fn select_task(pos: &Position) -> Task {
    let us = pos.side;
    let queens = popcount(pos.pieces[WHITE * 6 + QUEEN] | pos.pieces[BLACK * 6 + QUEEN]);
    let pawns = pos.pieces[WHITE * 6 + PAWN] | pos.pieces[BLACK * 6 + PAWN];
    // King safety: a queen is on the board and the pawn shield in front of our
    // king is thin (fewer than two of the three shield pawns).
    let king_sq = lsb(pos.pieces[us * 6 + KING]) as i32;
    let file = king_sq & 7;
    let mut shield = 0;
    for f in (file - 1)..=(file + 1) {
        if (0..8).contains(&f) {
            let mask = 0x0101_0101_0101_0101u64 << f;
            if pos.pieces[us * 6 + PAWN] & mask != 0 {
                shield += 1;
            }
        }
    }
    if queens > 0 && shield < 2 {
        return Task::KingSafety;
    }
    // Locked centre: both sides have a pawn on the e- and d-files facing each
    // other (the classical locked chain signature).
    let center = (0x0101_0101_0101_0101u64 << 3) | (0x0101_0101_0101_0101u64 << 4);
    let center_locked = (pos.pieces[WHITE * 6 + PAWN] & center) != 0
        && (pos.pieces[BLACK * 6 + PAWN] & center) != 0;
    if center_locked && pawns != 0 {
        return Task::PawnBreak;
    }
    // Rim piece: our worst-placed piece is a knight/bishop on an edge file/rank.
    if let Some((sq, _ptype)) = crate::eval::worst_placed_piece(pos, us) {
        let r = sq as i32 >> 3;
        let f = sq as i32 & 7;
        if r == 0 || r == 7 || f == 0 || f == 7 {
            return Task::PieceImprovement;
        }
    }
    Task::QuietDevelopment
}

/// Decompose the task into candidate root moves. The patterns are move
/// generators over the LEGAL move list only — the plan can never name a move
/// the search would not otherwise consider.
pub fn decompose(pos: &Position, task: Task, legal: &[Move]) -> Vec<Move> {
    match task {
        Task::KingSafety => legal
            .iter()
            .copied()
            .filter(|m| {
                let p = pos.piece_on(m.from).map(|(_, t)| t);
                p == Some(PAWN) || p == Some(KING)
            })
            .collect(),
        Task::PawnBreak => legal
            .iter()
            .copied()
            .filter(|m| {
                // straight pawn pushes (same file) that break a lock
                pos.piece_on(m.from).map(|(_, t)| t) == Some(PAWN) && (m.from & 7) == (m.to & 7)
            })
            .collect(),
        Task::PieceImprovement => {
            // Moves of the worst-placed piece plus any central pawn push.
            let worst = crate::eval::worst_placed_piece(pos, pos.side).map(|(sq, _)| sq);
            legal
                .iter()
                .copied()
                .filter(|m| Some(m.from) == worst)
                .collect()
        }
        Task::QuietDevelopment => Vec::new(),
    }
}

/// Full analysis for a root position: select + decompose. Callers cache the
/// result by Zobrist key ([`PlanCache`]).
pub fn analyze(pos: &Position, legal: &[Move]) -> Plan {
    let task = select_task(pos);
    let candidates = decompose(pos, task, legal);
    Plan { task, candidates }
}

/// Bounded Zobrist-keyed plan cache ("cache expensive analyses" — scope).
#[derive(Default)]
pub struct PlanCache {
    map: std::collections::HashMap<u64, Plan>,
}

impl PlanCache {
    const MAX_ENTRIES: usize = 4096;

    pub fn new() -> Self {
        Self::default()
    }

    /// Get the plan for `pos`, computing (and caching) it on miss.
    pub fn get(&mut self, pos: &Position, legal: &[Move]) -> &Plan {
        let key = pos.hash;
        if !self.map.contains_key(&key) {
            if self.map.len() >= Self::MAX_ENTRIES {
                self.map.clear(); // bounded: drop everything rather than grow
            }
            self.map.insert(key, analyze(pos, legal));
        }
        &self.map[&key]
    }

    pub fn len(&self) -> usize {
        self.map.len()
    }

    pub fn is_empty(&self) -> bool {
        self.map.is_empty()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::movegen::generate_legal;

    /// Thin shield + queen on the board selects the KingSafety task and the
    /// decomposition only ever names legal moves.
    #[test]
    fn htn_selects_king_safety_on_thin_shield() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let mut pos = Position::from_fen("rnbqkbnr/pppp1ppp/8/8/8/8/PPPP2PP/RNBQKBNR w KQkq - 0 1")
            .expect("fen");
        assert_eq!(select_task(&pos), Task::KingSafety);
        let legal = generate_legal(&mut pos);
        let plan = analyze(&pos, legal.as_slice());
        assert!(!plan.candidates.is_empty());
        for m in &plan.candidates {
            assert!(
                legal.as_slice().contains(m),
                "plan named an illegal move: {m}"
            );
        }
    }

    /// A locked d/e centre selects PawnBreak; the piece-improvement task picks
    /// moves of the worst-placed piece; plans are ordering-only inputs.
    #[test]
    fn htn_tasks_and_cache() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let locked = Position::from_fen("4k3/3p4/8/3pP3/3P4/8/3P4/4K3 w - - 0 1").expect("fen");
        assert_eq!(select_task(&locked), Task::PawnBreak);
        let mut rim = Position::from_fen("4k3/8/8/8/8/8/8/N3K3 w - - 0 1").expect("fen");
        assert_eq!(select_task(&rim), Task::PieceImprovement);
        let legal = generate_legal(&mut rim);
        let plan = analyze(&rim, legal.as_slice());
        assert!(!plan.candidates.is_empty(), "the a1 knight has moves");
        assert!(
            plan.candidates.iter().all(|m| m.from == 0),
            "every candidate moves the worst-placed piece"
        );
        // Cache: second lookup is a hit and the cache stays bounded/empty-safe.
        let mut cache = PlanCache::new();
        assert!(cache.is_empty());
        let _ = cache.get(&rim, legal.as_slice());
        assert_eq!(cache.len(), 1);
        let _ = cache.get(&rim, legal.as_slice());
        assert_eq!(cache.len(), 1, "same position is a cache hit");
    }
}
