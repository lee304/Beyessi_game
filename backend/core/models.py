"""基础博弈模型定义 - 所有模型均为不可变(frozen)."""

from __future__ import annotations

from pydantic import BaseModel, field_validator

from backend.core.types import PlayerId, StrategyId, NodeId, TypeId


# ============================================================
# 通用基础模型
# ============================================================

class Player(BaseModel, frozen=True):
    """玩家."""
    id: PlayerId
    name: str


class MixedStrategy(BaseModel, frozen=True):
    """混合策略: 策略到概率的映射."""
    player_id: PlayerId
    probabilities: dict[StrategyId, float]

    @field_validator("probabilities")
    @classmethod
    def validate_probabilities(cls, v: dict[str, float]) -> dict[str, float]:
        if v and abs(sum(v.values()) - 1.0) > 1e-9:
            raise ValueError(f"概率之和必须为1, 当前为{sum(v.values())}")
        if any(p < -1e-9 for p in v.values()):
            raise ValueError("概率不能为负")
        return v


class PureStrategyProfile(BaseModel, frozen=True):
    """纯策略组合: 每个玩家选择一个策略."""
    actions: dict[PlayerId, StrategyId]


class MixedStrategyProfile(BaseModel, frozen=True):
    """混合策略组合."""
    strategies: dict[PlayerId, MixedStrategy]


# ============================================================
# 静态非合作博弈 (收益矩阵)
# ============================================================

class TwoPlayerPayoff(BaseModel, frozen=True):
    """双人收益矩阵 (最常用的输入格式)."""
    matrix_a: list[list[float]]  # 行玩家收益, shape: [m, n]
    matrix_b: list[list[float]]  # 列玩家收益, shape: [m, n]
    row_strategies: list[str]
    col_strategies: list[str]

    @field_validator("matrix_a", "matrix_b")
    @classmethod
    def validate_matrix(cls, v: list[list[float]]) -> list[list[float]]:
        if not v or not v[0]:
            raise ValueError("收益矩阵不能为空")
        n_cols = len(v[0])
        if any(len(row) != n_cols for row in v):
            raise ValueError("收益矩阵每行长度必须一致")
        return v


class NPlayerPayoff(BaseModel, frozen=True):
    """N人收益矩阵 (通用格式)."""
    players: list[PlayerId]
    strategies: dict[PlayerId, list[StrategyId]]
    # payoffs[action_profile_key][player_id] = float
    # action_profile_key = "s1,s2,...,sn"
    payoffs: dict[str, dict[PlayerId, float]]


# ============================================================
# 贝叶斯博弈 (不完全信息)
# ============================================================

class TypeSpace(BaseModel, frozen=True):
    """玩家的类型空间."""
    player_id: PlayerId
    types: list[TypeId]


class PriorDistribution(BaseModel, frozen=True):
    """类型组合上的联合先验分布."""
    # key = "t1,t2,...,tn", value = probability
    probabilities: dict[str, float]

    @field_validator("probabilities")
    @classmethod
    def validate_prior(cls, v: dict[str, float]) -> dict[str, float]:
        if v and abs(sum(v.values()) - 1.0) > 1e-9:
            raise ValueError(f"先验分布概率之和必须为1, 当前为{sum(v.values())}")
        return v


class BayesianGame(BaseModel, frozen=True):
    """贝叶斯博弈定义."""
    players: list[Player]
    type_spaces: list[TypeSpace]
    action_spaces: dict[PlayerId, list[StrategyId]]
    prior: PriorDistribution
    # utilities[player_id][type_profile_key][action_profile_key] = float
    utilities: dict[PlayerId, dict[str, dict[str, float]]]


# ============================================================
# 合作博弈 (联盟价值函数)
# ============================================================

class CoalitionValueFunction(BaseModel, frozen=True):
    """特征函数 v(S): 联盟到价值的映射."""
    # key = "p1,p2,..." (排序后的玩家id), value = 联盟价值
    values: dict[str, float]
    player_set: list[PlayerId]

    @field_validator("values")
    @classmethod
    def validate_empty_coalition(cls, v: dict[str, float]) -> dict[str, float]:
        if "" in v and v[""] != 0:
            raise ValueError("空联盟的价值必须为0")
        return v


class VotingGame(BaseModel, frozen=True):
    """加权投票博弈."""
    players: list[PlayerId]
    weights: dict[PlayerId, float]
    quota: float


# ============================================================
# 动态博弈 (博弈树)
# ============================================================

class GameTreeNode(BaseModel, frozen=True):
    """博弈树节点."""
    id: NodeId
    player: PlayerId | None = None  # None = 终端/机会节点
    is_terminal: bool = False
    is_chance: bool = False
    actions: list[str] = []
    children: dict[str, NodeId] = {}  # action -> child_node_id
    payoffs: dict[PlayerId, float] | None = None  # 仅终端节点
    chance_probs: dict[str, float] | None = None  # 仅机会节点
    information_set: str | None = None  # 不完美信息时的信息集


class GameTree(BaseModel, frozen=True):
    """博弈树."""
    root: NodeId
    nodes: dict[NodeId, GameTreeNode]
    players: list[PlayerId]


# ============================================================
# 随机/动态状态博弈
# ============================================================

class StochasticGameDef(BaseModel, frozen=True):
    """随机博弈定义."""
    states: list[str]
    players: list[PlayerId]
    action_spaces: dict[PlayerId, list[str]]
    # transition[state][joint_action_key] = {next_state: prob}
    transition: dict[str, dict[str, dict[str, float]]]
    # rewards[state][joint_action_key][player_id] = float
    rewards: dict[str, dict[str, dict[PlayerId, float]]]
    discount_factor: float = 0.9
    horizon: int | None = None  # None = 无限时域
