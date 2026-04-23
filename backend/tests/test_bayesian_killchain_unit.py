"""单元测试 — 基于贝叶斯强化学习的杀伤链构建核心算法.

覆盖:
  - _extract_tactic_weights (权重提取)
  - _normalize_cpt_associations (CPT归一化)
  - _build_bayesian_network (网络构建)
  - _compute_kill_chains (Viterbi DP)
  - _infer_single (贝叶斯推断)
  - _compute_likelihood_weights (高斯似然)
  - _simulate_posterior_weights (后验模拟)
  - _compute_best_chain_from_weights (推断后最优链)
"""

from __future__ import annotations

import math
import pytest


# ============================================================
# 1.1 权重提取 _extract_tactic_weights
# ============================================================

class TestExtractTacticWeights:
    """UT-ETW-001 ~ UT-ETW-006."""

    def _call(self, phase_result: dict) -> tuple[dict, str]:
        from backend.api.bayesian_net import _extract_tactic_weights
        return _extract_tactic_weights(phase_result)

    # UT-ETW-001: 从 col_strategy 提取均衡权重
    def test_col_strategy_equilibrium(self) -> None:
        phase_result = {
            "red_tactics": ["R1", "R2"],
            "blue_tactics": ["C1", "C2"],
            "red_matrix": [[0.8, 0.4], [0.6, 0.7]],
            "solve_result": {
                "success": True,
                "data": {"col_strategy": {"C1": 0.3, "C2": 0.7}},
            },
        }
        weights, method = self._call(phase_result)
        assert method == "equilibrium"
        assert abs(weights["R1"] - (0.8 * 0.3 + 0.4 * 0.7)) < 1e-6  # 0.52
        assert abs(weights["R2"] - (0.6 * 0.3 + 0.7 * 0.7)) < 1e-6  # 0.67
        for v in weights.values():
            assert 0.0 <= v <= 1.0

    # UT-ETW-002: 从 distribution 提取边际权重
    def test_distribution_marginal(self) -> None:
        phase_result = {
            "red_tactics": ["R1", "R2"],
            "blue_tactics": ["C1", "C2"],
            "red_matrix": [[0.9, 0.1], [0.3, 0.8]],
            "solve_result": {
                "success": True,
                "data": {
                    "distribution": [
                        {"row_action": "R1", "col_action": "C1", "probability": 0.4},
                        {"row_action": "R1", "col_action": "C2", "probability": 0.1},
                        {"row_action": "R2", "col_action": "C1", "probability": 0.2},
                        {"row_action": "R2", "col_action": "C2", "probability": 0.3},
                    ],
                },
            },
        }
        weights, method = self._call(phase_result)
        assert method == "distribution_marginal"
        # 蓝方边际: C1=0.6, C2=0.4 → 归一化后 C1=0.6, C2=0.4
        # R1 = 0.9*0.6 + 0.1*0.4 = 0.58
        # R2 = 0.3*0.6 + 0.8*0.4 = 0.50
        assert abs(weights["R1"] - 0.58) < 1e-6
        assert abs(weights["R2"] - 0.50) < 1e-6

    # UT-ETW-003: 从 game_value + row_strategy 提取
    def test_game_value_support(self) -> None:
        phase_result = {
            "red_tactics": ["R1", "R2", "R3"],
            "blue_tactics": ["C1", "C2"],
            "red_matrix": [[0.8, 0.5], [0.6, 0.7], [0.3, 0.4]],
            "solve_result": {
                "success": True,
                "data": {
                    "game_value": 0.65,
                    "row_strategy": {"R1": 0.4, "R2": 0.6, "R3": 0.0},
                },
            },
        }
        weights, method = self._call(phase_result)
        assert method == "game_value_support"
        # 支撑集内 R1, R2 权重 = game_value
        assert abs(weights["R1"] - 0.65) < 1e-6
        assert abs(weights["R2"] - 0.65) < 1e-6
        # 非支撑集 R3 权重 <= game_value
        assert weights["R3"] <= 0.65 + 1e-6

    # UT-ETW-004: 求解失败时兜底行均值
    def test_fallback_row_average(self) -> None:
        phase_result = {
            "red_tactics": ["R1", "R2"],
            "blue_tactics": ["C1", "C2"],
            "red_matrix": [[0.8, 0.4], [0.6, 0.2]],
            "solve_result": {"success": False, "data": None},
        }
        weights, method = self._call(phase_result)
        assert method == "row_average"
        assert abs(weights["R1"] - 0.6) < 1e-6  # (0.8+0.4)/2
        assert abs(weights["R2"] - 0.4) < 1e-6  # (0.6+0.2)/2

    # UT-ETW-005: 空红方战术列表
    def test_empty_red_tactics(self) -> None:
        phase_result = {
            "red_tactics": [],
            "blue_tactics": ["C1"],
            "red_matrix": [],
            "solve_result": {"success": False, "data": None},
        }
        weights, method = self._call(phase_result)
        assert weights == {}

    # UT-ETW-006: 权重 clamp 到 [0, 1]
    def test_weights_clamped(self) -> None:
        phase_result = {
            "red_tactics": ["R1"],
            "blue_tactics": ["C1"],
            "red_matrix": [[1.5]],  # 超范围
            "solve_result": {
                "success": True,
                "data": {"col_strategy": {"C1": 1.0}},
            },
        }
        weights, _ = self._call(phase_result)
        assert weights["R1"] <= 1.0

    # UT-ETW-007: 博弈树模式 - 逆向归纳
    def test_game_tree_backward_induction(self) -> None:
        phase_result = {
            "game_tree_mode": True,
            "game_tree_summary": {"players": ["红方", "蓝方"]},
            "solve_result": {
                "success": True,
                "data": {"equilibrium_payoffs": {"红方": 0.7, "蓝方": 0.3}},
            },
        }
        weights, method = self._call(phase_result)
        assert method == "game_tree_backward_induction"
        assert "博弈树均衡(红方)" in weights
        assert abs(weights["博弈树均衡(红方)"] - 0.7) < 1e-6


# ============================================================
# 1.2 CPT 归一化 _normalize_cpt_associations
# ============================================================

class TestNormalizeCptAssociations:
    """UT-NCA-001 ~ UT-NCA-005."""

    def _call(self, associations: dict) -> dict:
        from backend.api.bayesian_net import _normalize_cpt_associations
        return _normalize_cpt_associations(associations)

    # UT-NCA-001: 标准归一化
    def test_standard_normalization(self) -> None:
        result = self._call({"A→X": 0.8, "A→Y": 0.2, "B→X": 0.6, "B→Y": 0.9})
        # A 组: 0.8/(0.8+0.2)=0.8, 0.2/(0.8+0.2)=0.2
        assert abs(result["A→X"] - 0.8) < 1e-6
        assert abs(result["A→Y"] - 0.2) < 1e-6
        # B 组: 0.6/(0.6+0.9)=0.4, 0.9/(0.6+0.9)=0.6
        assert abs(result["B→X"] - 0.4) < 1e-6
        assert abs(result["B→Y"] - 0.6) < 1e-6

    # UT-NCA-002: 全零值均匀分布
    def test_all_zero_uniform(self) -> None:
        result = self._call({"A→X": 0.0, "A→Y": 0.0})
        assert abs(result["A→X"] - 0.5) < 1e-6
        assert abs(result["A→Y"] - 0.5) < 1e-6

    # UT-NCA-003: 单目标归一化为 1
    def test_single_target(self) -> None:
        result = self._call({"A→X": 0.7})
        assert abs(result["A→X"] - 1.0) < 1e-6

    # UT-NCA-004: 无 "→" 分隔符的 key 被忽略
    def test_invalid_key_ignored(self) -> None:
        result = self._call({"A-X": 0.5, "A→Y": 0.8})
        assert "A-X" not in result
        assert "A→Y" in result
        assert abs(result["A→Y"] - 1.0) < 1e-6

    # UT-NCA-005: 大规模 CPT 条件概率公理
    def test_large_scale_probability_axiom(self) -> None:
        associations = {}
        for src_i in range(10):
            for tgt_j in range(5):
                associations[f"S{src_i}→T{tgt_j}"] = (src_i + 1) * (tgt_j + 1) * 0.01
        result = self._call(associations)
        # 每个源的目标权重和 = 1.0
        for src_i in range(10):
            total = sum(result[f"S{src_i}→T{tgt_j}"] for tgt_j in range(5))
            assert abs(total - 1.0) < 1e-10, f"S{src_i} 的目标权重和 = {total}"


# ============================================================
# 1.3 贝叶斯网络构建 _build_bayesian_network
# ============================================================

class TestBuildBayesianNetwork:
    """UT-BBN-001 ~ UT-BBN-004."""

    def _make_phase_results(self) -> dict:
        return {
            "discover": {
                "red_tactics": ["R1", "R2"],
                "blue_tactics": ["C1"],
                "red_matrix": [[0.8], [0.5]],
                "solve_result": {"success": False, "data": None},
            },
            "locate": {
                "red_tactics": ["L1", "L2"],
                "blue_tactics": ["C1"],
                "red_matrix": [[0.7], [0.3]],
                "solve_result": {"success": False, "data": None},
            },
            "track": {
                "red_tactics": ["T1"],
                "blue_tactics": ["C1"],
                "red_matrix": [[0.6]],
                "solve_result": {"success": False, "data": None},
            },
        }

    def _make_cpt_tables(self) -> list:
        return [
            {
                "id": "cpt1",
                "from_phase": "discover",
                "to_phase": "locate",
                "associations": {"R1→L1": 0.8, "R1→L2": 0.2, "R2→L1": 0.4, "R2→L2": 0.6},
            },
            {
                "id": "cpt2",
                "from_phase": "locate",
                "to_phase": "track",
                "associations": {"L1→T1": 0.9, "L2→T1": 0.7},
            },
        ]

    # UT-BBN-001: 标准网络构建
    def test_standard_network(self) -> None:
        from backend.api.bayesian_net import _build_bayesian_network
        network = _build_bayesian_network(self._make_phase_results(), self._make_cpt_tables())
        assert len(network["nodes"]) == 3
        assert len(network["edges"]) == 2
        assert "discover->locate" in network["cpt_lookup"]
        assert "locate->track" in network["cpt_lookup"]

    # UT-BBN-002: 无 CPT 表时无边
    def test_no_cpt_no_edges(self) -> None:
        from backend.api.bayesian_net import _build_bayesian_network
        network = _build_bayesian_network(self._make_phase_results(), [])
        assert len(network["nodes"]) == 3
        assert network["edges"] == []
        assert network["cpt_lookup"] == {}

    # UT-BBN-003: CPT 引用不存在阶段被过滤
    def test_cpt_nonexistent_phase_filtered(self) -> None:
        from backend.api.bayesian_net import _build_bayesian_network
        cpt = [{"id": "x", "from_phase": "nonexistent", "to_phase": "locate", "associations": {"A→B": 0.5}}]
        network = _build_bayesian_network(self._make_phase_results(), cpt)
        assert network["edges"] == []

    # UT-BBN-004: phase_score = max(tactic_weights)
    def test_phase_score_is_max(self) -> None:
        from backend.api.bayesian_net import _build_bayesian_network
        network = _build_bayesian_network(self._make_phase_results(), [])
        # discover: R1=0.8, R2=0.5 → max=0.8
        assert abs(network["nodes"]["discover"]["phase_score"] - 0.8) < 1e-6


# ============================================================
# 1.4 Viterbi DP 杀伤链 _compute_kill_chains
# ============================================================

class TestComputeKillChains:
    """UT-CKC-001 ~ UT-CKC-007."""

    def _build_network(self, node_weights, cpt_lookup):
        nodes = {}
        for phase, tw in node_weights.items():
            nodes[phase] = {
                "phase": phase,
                "tactic_weights": tw,
                "phase_score": max(tw.values()) if tw else 0.5,
            }
        return {"nodes": nodes, "edges": [], "cpt_lookup": cpt_lookup}

    # UT-CKC-001: 两阶段最优路径
    def test_two_phase_optimal(self) -> None:
        from backend.api.bayesian_net import _compute_kill_chains
        node_weights = {
            "P1": {"A": 0.8, "B": 0.3},
            "P2": {"X": 0.6, "Y": 0.9},
        }
        cpt_lookup = {
            "P1->P2": {"A→X": 0.7, "A→Y": 0.3, "B→X": 0.5, "B→Y": 0.5},
        }
        network = self._build_network(node_weights, cpt_lookup)
        phase_results = {"P1": {}, "P2": {}}
        chains, best = _compute_kill_chains(network, phase_results, ["P1", "P2"])
        assert best is not None
        # 手算: A→Y = 0.8 * 0.3 * 0.9 = 0.216
        #        A→X = 0.8 * 0.7 * 0.6 = 0.336
        #        B→Y = 0.3 * 0.5 * 0.9 = 0.135
        #        B→X = 0.3 * 0.5 * 0.6 = 0.090
        # 最优: A→X = 0.336
        assert best["path"]["P1"] == "A"
        assert best["path"]["P2"] == "X"
        assert abs(best["probability"] - 0.336) < 1e-6

    # UT-CKC-003: 无 CPT 时默认权重 0.1
    def test_no_cpt_default_weight(self) -> None:
        from backend.api.bayesian_net import _compute_kill_chains
        node_weights = {"P1": {"A": 0.8}, "P2": {"X": 0.6}}
        network = self._build_network(node_weights, {})
        chains, best = _compute_kill_chains(network, {"P1": {}, "P2": {}}, ["P1", "P2"])
        assert best is not None
        # A→X = 0.8 * 0.1 * 0.6 = 0.048
        assert abs(best["probability"] - 0.048) < 1e-6

    # UT-CKC-004: Top-K 降序排列
    def test_topk_sorted(self) -> None:
        from backend.api.bayesian_net import _compute_kill_chains
        node_weights = {"P1": {"A": 0.8, "B": 0.3}, "P2": {"X": 0.6, "Y": 0.9}}
        cpt_lookup = {"P1->P2": {"A→X": 0.7, "A→Y": 0.3, "B→X": 0.5, "B→Y": 0.5}}
        network = self._build_network(node_weights, cpt_lookup)
        chains, _ = _compute_kill_chains(network, {"P1": {}, "P2": {}}, ["P1", "P2"])
        for i in range(len(chains) - 1):
            assert chains[i]["probability"] >= chains[i + 1]["probability"]

    # UT-CKC-005: 空阶段列表
    def test_empty_phases(self) -> None:
        from backend.api.bayesian_net import _compute_kill_chains
        network = self._build_network({}, {})
        chains, best = _compute_kill_chains(network, {}, [])
        assert chains == []
        assert best is None

    # UT-CKC-006: 单阶段无边
    def test_single_phase(self) -> None:
        from backend.api.bayesian_net import _compute_kill_chains
        node_weights = {"P1": {"A": 0.8, "B": 0.3, "C": 0.5}}
        network = self._build_network(node_weights, {})
        chains, best = _compute_kill_chains(network, {"P1": {}}, ["P1"])
        assert best is not None
        assert best["path"]["P1"] == "A"
        assert abs(best["probability"] - 0.8) < 1e-6


# ============================================================
# 1.5 贝叶斯推断 _infer_single
# ============================================================

class TestInferSingle:
    """UT-IS-001 ~ UT-IS-006."""

    def _call(self, p_val, d_val, lr, mode):
        from backend.api.bayesian_learning import _infer_single
        return _infer_single(p_val, d_val, lr, mode)

    # UT-IS-001: 线性模式
    def test_linear_mode(self) -> None:
        val, formula = self._call(0.6, 0.8, 0.3, "linear")
        expected = 0.6 * 0.7 + 0.8 * 0.3  # 0.66
        assert abs(val - expected) < 1e-4
        assert "linear" not in formula or "P(θ|D)" in formula

    # UT-IS-002: 贝叶斯模式
    def test_bayesian_mode(self) -> None:
        val, formula = self._call(0.6, 0.7, 0.3, "bayesian")
        raw = 0.7 * 0.6  # 0.42
        z = raw + 0.3 * 0.4  # 0.42 + 0.12 = 0.54
        expected = raw / z  # ≈ 0.7778
        assert abs(val - expected) < 1e-3
        assert "P(θ|D)" in formula

    # UT-IS-003: 归一化器 Z → 0 安全
    def test_bayesian_z_near_zero(self) -> None:
        val, _ = self._call(0.0, 0.0, 0.3, "bayesian")
        # 不抛异常, 回退到 p_val
        assert 0.0 <= val <= 1.0

    # UT-IS-004: 结果 clamp 到 [0, 1]
    def test_result_clamped(self) -> None:
        val, _ = self._call(0.99, 0.99, 0.5, "linear")
        assert 0.0 <= val <= 1.0

    # UT-IS-005: lr=0 先验不变
    def test_lr_zero_preserves_prior(self) -> None:
        val, _ = self._call(0.6, 0.9, 0.0, "linear")
        assert abs(val - 0.6) < 1e-6

    # UT-IS-006: lr=1 完全采纳数据
    def test_lr_one_adopts_data(self) -> None:
        val, _ = self._call(0.6, 0.9, 1.0, "linear")
        assert abs(val - 0.9) < 1e-6


# ============================================================
# 1.6 高斯似然 _compute_likelihood_weights
# ============================================================

class TestComputeLikelihoodWeights:
    """UT-CLW-001 ~ UT-CLW-004."""

    # UT-CLW-001: 高斯似然计算
    def test_gaussian_likelihood(self) -> None:
        from backend.api.bayesian_learning import _compute_likelihood_weights
        prior_nodes = {"discover": {"R1": 0.5}}
        prior_edges = {}
        data = {
            "tactics_updates": {
                "discover": {"matrix_adjustments": {"R1": {"scale": 1.2}}},
            },
            "cpt_updates": {},
        }
        ln, le = _compute_likelihood_weights(prior_nodes, prior_edges, data, 0.15)
        # 似然值在 [0.01, 0.99]
        assert 0.01 <= ln["discover"]["R1"] <= 0.99

    # UT-CLW-002: 无调整时似然 = 0.5
    def test_no_adjustment_neutral(self) -> None:
        from backend.api.bayesian_learning import _compute_likelihood_weights
        prior_nodes = {"discover": {"R1": 0.5}}
        prior_edges = {}
        data = {"tactics_updates": {}, "cpt_updates": {}}
        ln, _ = _compute_likelihood_weights(prior_nodes, prior_edges, data, 0.15)
        assert abs(ln["discover"]["R1"] - 0.5) < 1e-6


# ============================================================
# 1.7 后验模拟 _simulate_posterior_weights
# ============================================================

class TestSimulatePosteriorWeights:
    """UT-SPW-001 ~ UT-SPW-004."""

    def _call(self, prior_nodes, prior_edges, data):
        from backend.api.bayesian_learning import _simulate_posterior_weights
        return _simulate_posterior_weights(prior_nodes, prior_edges, data)

    # UT-SPW-001: 节点权重缩放
    def test_node_scaling(self) -> None:
        pn, pe = self._call(
            {"discover": {"R1": 0.6}},
            {},
            {"tactics_updates": {"discover": {"matrix_adjustments": {"R1": {"scale": 1.2}}}}, "cpt_updates": {}},
        )
        assert abs(pn["discover"]["R1"] - 0.72) < 1e-6

    # UT-SPW-002: 边权重替换
    def test_edge_replacement(self) -> None:
        pn, pe = self._call(
            {},
            {"discover->locate": {"R1→L1": 0.5}},
            {"tactics_updates": {}, "cpt_updates": {"discover->locate": {"adjustments": {"R1→L1": {"new_value": 0.8}}}}},
        )
        assert abs(pe["discover->locate"]["R1→L1"] - 0.8) < 1e-6

    # UT-SPW-003: 无调整保持原值
    def test_no_adjustment_unchanged(self) -> None:
        pn, pe = self._call(
            {"discover": {"R1": 0.6}},
            {"discover->locate": {"R1→L1": 0.5}},
            {"tactics_updates": {}, "cpt_updates": {}},
        )
        assert abs(pn["discover"]["R1"] - 0.6) < 1e-6
        assert abs(pe["discover->locate"]["R1→L1"] - 0.5) < 1e-6

    # UT-SPW-004: clamp 到 [0, 1]
    def test_clamp_upper_bound(self) -> None:
        pn, _ = self._call(
            {"discover": {"R1": 0.9}},
            {},
            {"tactics_updates": {"discover": {"matrix_adjustments": {"R1": {"scale": 1.5}}}}, "cpt_updates": {}},
        )
        assert pn["discover"]["R1"] == 1.0


# ============================================================
# 1.8 推断后最优链 _compute_best_chain_from_weights
# ============================================================

class TestComputeBestChainFromWeights:
    """UT-CBCW-001 ~ UT-CBCW-003."""

    def _call(self, node_weights, edge_weights, phases):
        from backend.api.bayesian_learning import _compute_best_chain_from_weights
        return _compute_best_chain_from_weights(node_weights, edge_weights, phases)

    # UT-CBCW-001: 推断权重链计算
    def test_basic_chain(self) -> None:
        nw = {"P1": {"A": 0.8, "B": 0.3}, "P2": {"X": 0.6, "Y": 0.9}}
        ew = {"P1->P2": {"A→X": 0.7, "A→Y": 0.3, "B→X": 0.5, "B→Y": 0.5}}
        result = self._call(nw, ew, ["P1", "P2"])
        assert result is not None
        # 最优: A→X = 0.8 * 0.7 * 0.6 = 0.336
        assert result["path"]["P1"] == "A"
        assert result["path"]["P2"] == "X"
        assert abs(result["probability"] - 0.336) < 1e-6

    # UT-CBCW-002: 空阶段返回 None
    def test_empty_phases(self) -> None:
        assert self._call({}, {}, []) is None

    # UT-CBCW-003: 空节点权重返回 None
    def test_empty_node_weights(self) -> None:
        assert self._call({"P1": {}}, {}, ["P1"]) is None
