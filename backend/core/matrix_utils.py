"""矩阵与收益计算工具."""

from __future__ import annotations

import numpy as np
from itertools import product


def payoff_matrices_from_lists(
    matrix_a: list[list[float]], matrix_b: list[list[float]]
) -> tuple[np.ndarray, np.ndarray]:
    """将列表格式的收益矩阵转为numpy数组."""
    return np.array(matrix_a, dtype=float), np.array(matrix_b, dtype=float)


def enumerate_pure_profiles(strategies: dict[str, list[str]]) -> list[dict[str, str]]:
    """枚举所有纯策略组合.

    Args:
        strategies: {player_id: [strategy_ids]}

    Returns:
        所有纯策略组合的列表, 每个元素为 {player_id: strategy_id}
    """
    player_ids = list(strategies.keys())
    strategy_lists = [strategies[pid] for pid in player_ids]
    profiles = []
    for combo in product(*strategy_lists):
        profiles.append(dict(zip(player_ids, combo)))
    return profiles


def best_response_pure(
    payoff_matrix: np.ndarray, opponent_strategy_idx: int, is_row_player: bool
) -> list[int]:
    """计算纯策略最优响应.

    Args:
        payoff_matrix: 当前玩家的收益矩阵
        opponent_strategy_idx: 对手策略索引
        is_row_player: 是否为行玩家

    Returns:
        最优响应策略索引列表 (可能有多个)
    """
    if is_row_player:
        col = payoff_matrix[:, opponent_strategy_idx]
        max_val = np.max(col)
        return [int(i) for i in np.where(np.abs(col - max_val) < 1e-9)[0]]
    else:
        row = payoff_matrix[opponent_strategy_idx, :]
        max_val = np.max(row)
        return [int(i) for i in np.where(np.abs(row - max_val) < 1e-9)[0]]


def expected_payoff(
    payoff_matrix: np.ndarray,
    row_probs: np.ndarray,
    col_probs: np.ndarray,
) -> float:
    """计算混合策略下的期望收益."""
    return float(row_probs @ payoff_matrix @ col_probs)


def is_strictly_dominated(
    payoff_matrix: np.ndarray, player_strategy_idx: int, is_row_player: bool
) -> bool:
    """检查某策略是否被严格支配.

    检查是否存在另一个纯策略在所有对手策略下都严格优于该策略.
    """
    if is_row_player:
        target_row = payoff_matrix[player_strategy_idx, :]
        for i in range(payoff_matrix.shape[0]):
            if i == player_strategy_idx:
                continue
            if np.all(payoff_matrix[i, :] > target_row):
                return True
    else:
        target_col = payoff_matrix[:, player_strategy_idx]
        for j in range(payoff_matrix.shape[1]):
            if j == player_strategy_idx:
                continue
            if np.all(payoff_matrix[:, j] > target_col):
                return True
    return False
