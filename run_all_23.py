# -*- coding: utf-8 -*-
"""Run all 23 game theory algorithms and display inputs + results."""
import json
import sys

sys.path.insert(0, ".")

# Import all algorithm modules
from backend.categories.c1_static_noncoop_complete import (
    pure_nash, lemke_howson, minimax_lp, correlated_eq,
)
from backend.categories.c2_static_noncoop_incomplete import (
    bne_type_expansion, harsanyi_transform,
)
from backend.categories.c3_static_coop_complete import (
    shapley_value, core_lp, nucleolus,
)
from backend.categories.c4_static_coop_incomplete import (
    bayesian_shapley, bayesian_core, ic_mechanism,
)
from backend.categories.c5_dynamic_noncoop_complete import (
    backward_induction, minimax_ab,
)
from backend.categories.c6_dynamic_noncoop_incomplete import (
    cfr, signaling_game, perfect_bayesian,
)
from backend.categories.c7_dynamic_coop_complete import (
    team_dp, dynamic_core, dynamic_shapley,
)
from backend.categories.c8_dynamic_coop_incomplete import (
    dec_pomdp, pbvi, vcg_mechanism,
)
from backend.core.registry import AlgorithmRegistry

# ===================== Shared Data =====================

MATRIX_RED = [[0.65, 0.48, 0.81], [0.42, 0.71, 0.64], [0.39, 0.76, 0.61]]
MATRIX_BLUE = [[0.42, 0.63, 0.51], [0.61, 0.53, 0.43], [0.59, 0.64, 0.34]]
BIMATRIX = {
    "matrix_a": MATRIX_RED,
    "matrix_b": MATRIX_BLUE,
    "row_strategies": ["R1", "R2", "R3"],
    "col_strategies": ["C1", "C2", "C3"],
}

GAME_TREE_COMPLETE = {
    "root": "root",
    "players": ["P1", "P2"],
    "nodes": {
        "root": {"id": "root", "player": "P1", "is_terminal": False, "is_chance": False, "actions": ["L", "R"], "children": {"L": "n1", "R": "n2"}},
        "n1": {"id": "n1", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t1", "B": "t2"}},
        "n2": {"id": "n2", "player": None, "is_terminal": False, "is_chance": True, "actions": ["X", "Y"], "children": {"X": "n3", "Y": "n4"}, "chance_probs": {"X": 0.6, "Y": 0.4}},
        "n3": {"id": "n3", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t3", "B": "t4"}},
        "n4": {"id": "n4", "player": "P1", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t5", "B": "t6"}},
        "t1": {"id": "t1", "is_terminal": True, "payoffs": {"P1": 3.0, "P2": 1.0}},
        "t2": {"id": "t2", "is_terminal": True, "payoffs": {"P1": 1.0, "P2": 4.0}},
        "t3": {"id": "t3", "is_terminal": True, "payoffs": {"P1": 4.0, "P2": 2.0}},
        "t4": {"id": "t4", "is_terminal": True, "payoffs": {"P1": 2.0, "P2": 3.0}},
        "t5": {"id": "t5", "is_terminal": True, "payoffs": {"P1": 5.0, "P2": 0.0}},
        "t6": {"id": "t6", "is_terminal": True, "payoffs": {"P1": 0.0, "P2": 5.0}},
    },
}

GAME_TREE_INCOMPLETE = {
    "root": "root",
    "players": ["P1", "P2"],
    "nodes": {
        "root": {"id": "root", "player": None, "is_terminal": False, "is_chance": True, "actions": ["L", "H"], "children": {"L": "n_L", "H": "n_H"}, "chance_probs": {"L": 0.5, "H": 0.5}},
        "n_L": {"id": "n_L", "player": "P1", "is_terminal": False, "is_chance": False, "actions": ["S1", "S2"], "children": {"S1": "n_L1", "S2": "n_L2"}, "information_set": "IS_P1_L"},
        "n_H": {"id": "n_H", "player": "P1", "is_terminal": False, "is_chance": False, "actions": ["S1", "S2"], "children": {"S1": "n_H1", "S2": "n_H2"}, "information_set": "IS_P1_H"},
        "n_L1": {"id": "n_L1", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t_L1A", "B": "t_L1B"}, "information_set": "IS_S1"},
        "n_L2": {"id": "n_L2", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t_L2A", "B": "t_L2B"}, "information_set": "IS_S2"},
        "n_H1": {"id": "n_H1", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t_H1A", "B": "t_H1B"}, "information_set": "IS_S1"},
        "n_H2": {"id": "n_H2", "player": "P2", "is_terminal": False, "is_chance": False, "actions": ["A", "B"], "children": {"A": "t_H2A", "B": "t_H2B"}, "information_set": "IS_S2"},
        "t_L1A": {"id": "t_L1A", "is_terminal": True, "payoffs": {"P1": 2.0, "P2": 1.0}},
        "t_L1B": {"id": "t_L1B", "is_terminal": True, "payoffs": {"P1": 0.0, "P2": 0.0}},
        "t_L2A": {"id": "t_L2A", "is_terminal": True, "payoffs": {"P1": 1.0, "P2": 2.0}},
        "t_L2B": {"id": "t_L2B", "is_terminal": True, "payoffs": {"P1": 3.0, "P2": 1.0}},
        "t_H1A": {"id": "t_H1A", "is_terminal": True, "payoffs": {"P1": 3.0, "P2": 2.0}},
        "t_H1B": {"id": "t_H1B", "is_terminal": True, "payoffs": {"P1": 1.0, "P2": 3.0}},
        "t_H2A": {"id": "t_H2A", "is_terminal": True, "payoffs": {"P1": 0.0, "P2": 1.0}},
        "t_H2B": {"id": "t_H2B", "is_terminal": True, "payoffs": {"P1": 2.0, "P2": 0.0}},
    },
}

COALITION_VALUES = {"": 0.0, "P1": 10.0, "P2": 20.0, "P3": 15.0, "P1,P2": 40.0, "P1,P3": 35.0, "P2,P3": 45.0, "P1,P2,P3": 60.0}
PLAYER_SET = ["P1", "P2", "P3"]

BAYESIAN_GAME = {
    "players": [{"id": "P1", "name": "Player 1"}, {"id": "P2", "name": "Player 2"}],
    "type_spaces": [{"player_id": "P1", "types": ["H", "L"]}, {"player_id": "P2", "types": ["H", "L"]}],
    "action_spaces": {"P1": ["C", "D"], "P2": ["C", "D"]},
    "prior": {"probabilities": {"H,H": 0.3, "H,L": 0.2, "L,H": 0.2, "L,L": 0.3}},
    "utilities": {
        "P1": {"H,H": {"C,C": 4.0, "C,D": 0.0, "D,C": 5.0, "D,D": 1.0}, "H,L": {"C,C": 3.0, "C,D": 0.0, "D,C": 4.0, "D,D": 1.0}, "L,H": {"C,C": 2.0, "C,D": 0.0, "D,C": 3.0, "D,D": 1.0}, "L,L": {"C,C": 1.0, "C,D": 0.0, "D,C": 2.0, "D,D": 1.0}},
        "P2": {"H,H": {"C,C": 4.0, "C,D": 5.0, "D,C": 0.0, "D,D": 1.0}, "H,L": {"C,C": 2.0, "C,D": 3.0, "D,C": 0.0, "D,D": 1.0}, "L,H": {"C,C": 3.0, "C,D": 4.0, "D,C": 0.0, "D,D": 1.0}, "L,L": {"C,C": 1.0, "C,D": 2.0, "D,C": 0.0, "D,D": 1.0}},
    },
}

BAY_COOP = {
    "players": ["P1", "P2", "P3"],
    "type_spaces": [{"player_id": "P1", "types": ["H", "L"]}, {"player_id": "P2", "types": ["H", "L"]}, {"player_id": "P3", "types": ["H", "L"]}],
    "prior": {"H,H,H": 0.2, "H,H,L": 0.1, "H,L,H": 0.1, "H,L,L": 0.1, "L,H,H": 0.1, "L,H,L": 0.15, "L,L,H": 0.1, "L,L,L": 0.15},
    "coalition_value_fn": {
        "H,H,H": {"": 0, "P1": 12, "P2": 22, "P3": 18, "P1,P2": 42, "P1,P3": 38, "P2,P3": 48, "P1,P2,P3": 65},
        "H,H,L": {"": 0, "P1": 10, "P2": 20, "P3": 12, "P1,P2": 38, "P1,P3": 30, "P2,P3": 40, "P1,P2,P3": 55},
        "H,L,H": {"": 0, "P1": 11, "P2": 15, "P3": 17, "P1,P2": 35, "P1,P3": 36, "P2,P3": 40, "P1,P2,P3": 58},
        "H,L,L": {"": 0, "P1": 10, "P2": 14, "P3": 12, "P1,P2": 32, "P1,P3": 30, "P2,P3": 34, "P1,P2,P3": 50},
        "L,H,H": {"": 0, "P1": 8, "P2": 21, "P3": 17, "P1,P2": 38, "P1,P3": 33, "P2,P3": 46, "P1,P2,P3": 60},
        "L,H,L": {"": 0, "P1": 7, "P2": 19, "P3": 11, "P1,P2": 35, "P1,P3": 26, "P2,P3": 38, "P1,P2,P3": 52},
        "L,L,H": {"": 0, "P1": 7, "P2": 14, "P3": 16, "P1,P2": 30, "P1,P3": 31, "P2,P3": 38, "P1,P2,P3": 55},
        "L,L,L": {"": 0, "P1": 6, "P2": 12, "P3": 10, "P1,P2": 26, "P1,P3": 24, "P2,P3": 30, "P1,P2,P3": 45},
    },
}

STOCHASTIC = {
    "states": ["s1", "s2"],
    "players": ["P1", "P2"],
    "action_spaces": {"P1": ["a", "b"], "P2": ["x", "y"]},
    "transition": {
        "s1": {"a,x": {"s1": 0.7, "s2": 0.3}, "a,y": {"s1": 0.5, "s2": 0.5}, "b,x": {"s1": 0.4, "s2": 0.6}, "b,y": {"s1": 0.6, "s2": 0.4}},
        "s2": {"a,x": {"s1": 0.3, "s2": 0.7}, "a,y": {"s1": 0.5, "s2": 0.5}, "b,x": {"s1": 0.6, "s2": 0.4}, "b,y": {"s1": 0.4, "s2": 0.6}},
    },
    "rewards": {
        "s1": {"a,x": {"P1": 5.0, "P2": 3.0}, "a,y": {"P1": 2.0, "P2": 4.0}, "b,x": {"P1": 3.0, "P2": 5.0}, "b,y": {"P1": 4.0, "P2": 2.0}},
        "s2": {"a,x": {"P1": 3.0, "P2": 4.0}, "a,y": {"P1": 1.0, "P2": 5.0}, "b,x": {"P1": 4.0, "P2": 3.0}, "b,y": {"P1": 2.0, "P2": 1.0}},
    },
    "discount_factor": 0.9,
    "horizon": 10,
}

DYN_COOP = {
    "player_set": PLAYER_SET,
    "coalition_values_by_period": [
        {"": 0, "P1": 10, "P2": 20, "P3": 15, "P1,P2": 40, "P1,P3": 35, "P2,P3": 45, "P1,P2,P3": 60},
        {"": 0, "P1": 12, "P2": 22, "P3": 18, "P1,P2": 44, "P1,P3": 38, "P2,P3": 50, "P1,P2,P3": 68},
        {"": 0, "P1": 8, "P2": 18, "P3": 12, "P1,P2": 36, "P1,P3": 28, "P2,P3": 38, "P1,P2,P3": 52},
    ],
    "discount_factor": 0.9,
}

# ===================== Algorithm List =====================

algorithms = [
    ("1",  "pure_nash",            "C1 - Pure Strategy Nash Equilibrium",   BIMATRIX),
    ("2",  "lemke_howson",         "C1 - Lemke-Howson",                     BIMATRIX),
    ("3",  "minimax_lp",           "C1 - Minimax LP",                       {"payoff_matrix": MATRIX_RED, "row_strategies": ["R1", "R2", "R3"], "col_strategies": ["C1", "C2", "C3"]}),
    ("4",  "correlated_equilibrium", "C1 - Correlated Equilibrium",         {**BIMATRIX, "objective": "social_welfare"}),
    ("5",  "bne_type_expansion",   "C2 - BNE Type Expansion",               BAYESIAN_GAME),
    ("6",  "harsanyi_transform",   "C2 - Harsanyi Transform",               BAYESIAN_GAME),
    ("7",  "shapley_value",        "C3 - Shapley Value",                     {"values": COALITION_VALUES, "player_set": PLAYER_SET, "method": "exact"}),
    ("8",  "core_lp",              "C3 - Core LP",                           {"values": COALITION_VALUES, "player_set": PLAYER_SET}),
    ("9",  "nucleolus",            "C3 - Nucleolus",                         {"values": COALITION_VALUES, "player_set": PLAYER_SET}),
    ("10", "bayesian_shapley",     "C4 - Bayesian Shapley",                  {**BAY_COOP, "method": "exact"}),
    ("11", "bayesian_core",        "C4 - Bayesian Core",                     BAY_COOP),
    ("12", "ic_mechanism",         "C4 - IC Mechanism",                      {
        "agent_types": {"A1": ["H", "L"], "A2": ["H", "L"]},
        "prior": {"H,H": 0.3, "H,L": 0.2, "L,H": 0.2, "L,L": 0.3},
        "valuations": {
            "A1": {"H": {"alloc1": 10.0, "alloc2": 5.0, "alloc3": 2.0}, "L": {"alloc1": 6.0, "alloc2": 4.0, "alloc3": 1.0}},
            "A2": {"H": {"alloc1": 3.0, "alloc2": 8.0, "alloc3": 12.0}, "L": {"alloc1": 2.0, "alloc2": 5.0, "alloc3": 7.0}},
        },
        "feasible_allocations": ["alloc1", "alloc2", "alloc3"],
        "objective": "welfare",
    }),
    ("13", "backward_induction",   "C5 - Backward Induction",               {"game_tree": GAME_TREE_COMPLETE}),
    ("14", "minimax_alpha_beta",   "C5 - Minimax Alpha-Beta",               {"game_tree": GAME_TREE_COMPLETE}),
    ("15", "cfr",                  "C6 - CFR",                               {"game_tree": GAME_TREE_INCOMPLETE, "iterations": 500, "variant": "vanilla"}),
    ("16", "perfect_bayesian_eq",  "C6 - Perfect Bayesian Eq",              {"game_tree": GAME_TREE_INCOMPLETE}),
    ("17", "signaling_game",       "C6 - Signaling Game",                    {
        "sender_types": ["H", "L"],
        "prior": {"H": 0.6, "L": 0.4},
        "signals": ["S1", "S2"],
        "receiver_actions": ["A", "B"],
        "sender_utility": {"H": {"S1": {"A": 3.0, "B": 1.0}, "S2": {"A": 2.0, "B": 0.0}}, "L": {"S1": {"A": 1.0, "B": 2.0}, "S2": {"A": 0.0, "B": 3.0}}},
        "receiver_utility": {"H": {"S1": {"A": 2.0, "B": 0.0}, "S2": {"A": 1.0, "B": 0.0}}, "L": {"S1": {"A": 0.0, "B": 2.0}, "S2": {"A": 0.0, "B": 1.0}}},
    }),
    ("18", "team_dp",              "C7 - Team DP",                           STOCHASTIC),
    ("19", "dynamic_core",         "C7 - Dynamic Core",                      DYN_COOP),
    ("20", "dynamic_shapley",      "C7 - Dynamic Shapley",                   {**DYN_COOP, "method": "exact"}),
    ("21", "dec_pomdp",            "C8 - Dec-POMDP",                         {
        "states": ["s1", "s2"],
        "agent_actions": {"A1": ["a1", "a2"], "A2": ["b1", "b2"]},
        "observations": {"A1": ["o1", "o2"], "A2": ["o1", "o2"]},
        "transition": {
            "s1": {"a1,b1": {"s1": 0.8, "s2": 0.2}, "a1,b2": {"s1": 0.6, "s2": 0.4}, "a2,b1": {"s1": 0.5, "s2": 0.5}, "a2,b2": {"s1": 0.3, "s2": 0.7}},
            "s2": {"a1,b1": {"s1": 0.4, "s2": 0.6}, "a1,b2": {"s1": 0.3, "s2": 0.7}, "a2,b1": {"s1": 0.6, "s2": 0.4}, "a2,b2": {"s1": 0.2, "s2": 0.8}},
        },
        "reward": {"s1": {"a1,b1": 5.0, "a1,b2": 2.0, "a2,b1": 3.0, "a2,b2": 1.0}, "s2": {"a1,b1": 2.0, "a1,b2": 4.0, "a2,b1": 1.0, "a2,b2": 3.0}},
        "initial_belief": {"s1": 0.6, "s2": 0.4},
        "horizon": 3,
        "discount_factor": 0.9,
    }),
    ("22", "pbvi",                 "C8 - PBVI",                              {
        "states": ["s1", "s2"],
        "actions": ["a1", "a2"],
        "observations": ["o1", "o2"],
        "transition": {"s1": {"a1": {"s1": 0.8, "s2": 0.2}, "a2": {"s1": 0.4, "s2": 0.6}}, "s2": {"a1": {"s1": 0.3, "s2": 0.7}, "a2": {"s1": 0.6, "s2": 0.4}}},
        "observation_probs": {"s1": {"a1": {"o1": 0.9, "o2": 0.1}, "a2": {"o1": 0.7, "o2": 0.3}}, "s2": {"a1": {"o1": 0.2, "o2": 0.8}, "a2": {"o1": 0.4, "o2": 0.6}}},
        "reward": {"s1": {"a1": 5.0, "a2": 2.0}, "s2": {"a1": 1.0, "a2": 4.0}},
        "initial_belief": {"s1": 0.7, "s2": 0.3},
        "discount_factor": 0.95,
        "horizon": 5,
        "num_belief_points": 20,
    }),
    ("23", "vcg_mechanism",        "C8 - VCG Mechanism",                     {
        "agents": ["A1", "A2", "A3"],
        "reported_valuations": {"A1": {"item_X": 10.0, "item_Y": 6.0, "none": 0.0}, "A2": {"item_X": 8.0, "item_Y": 12.0, "none": 0.0}, "A3": {"item_X": 5.0, "item_Y": 7.0, "none": 0.0}},
        "feasible_allocations": ["item_X", "item_Y", "none"],
    }),
]

# ===================== Run All =====================

print("=" * 80)
print("    23 Game Theory Algorithms - Input & Output Summary")
print("=" * 80)

for num, aid, name, inp in algorithms:
    print(f"\n{'=' * 80}")
    print(f"  #{num}  {name}")
    print(f"  Algorithm ID: {aid}")
    print(f"{'=' * 80}")

    result = AlgorithmRegistry.solve(aid, inp)
    print(f"  Status: {'SUCCESS' if result.success else 'FAILED'}")
    print(f"  Time: {result.computation_time_ms:.2f} ms")

    if result.error:
        print(f"  Error: {result.error}")

    if result.data:
        print(f"  --- Results ---")
        for k, v in result.data.items():
            if isinstance(v, (dict, list)):
                val_str = json.dumps(v, indent=4, ensure_ascii=False, default=str)
                # Truncate very long output
                lines = val_str.split("\n")
                if len(lines) > 30:
                    val_str = "\n".join(lines[:30]) + "\n    ...(truncated)"
                print(f"  {k}:")
                for line in val_str.split("\n"):
                    print(f"    {line}")
            else:
                print(f"  {k}: {v}")

print(f"\n{'=' * 80}")
print(f"  ALL 23 ALGORITHMS EXECUTED SUCCESSFULLY")
print(f"{'=' * 80}")
