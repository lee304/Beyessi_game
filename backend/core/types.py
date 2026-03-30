"""核心类型别名与枚举定义."""

from enum import Enum

# 基础类型别名
PlayerId = str
StrategyId = str
NodeId = str
TypeId = str


class GameCategory(str, Enum):
    """8类博弈分类."""

    C1_STATIC_NONCOOP_COMPLETE = "c1_static_noncoop_complete"
    C2_STATIC_NONCOOP_INCOMPLETE = "c2_static_noncoop_incomplete"
    C3_STATIC_COOP_COMPLETE = "c3_static_coop_complete"
    C4_STATIC_COOP_INCOMPLETE = "c4_static_coop_incomplete"
    C5_DYNAMIC_NONCOOP_COMPLETE = "c5_dynamic_noncoop_complete"
    C6_DYNAMIC_NONCOOP_INCOMPLETE = "c6_dynamic_noncoop_incomplete"
    C7_DYNAMIC_COOP_COMPLETE = "c7_dynamic_coop_complete"
    C8_DYNAMIC_COOP_INCOMPLETE = "c8_dynamic_coop_incomplete"


class Complexity(str, Enum):
    """算法复杂度分类."""

    POLYNOMIAL = "polynomial"
    EXPONENTIAL = "exponential"
    PSEUDO_POLY = "pseudo_polynomial"
    PROBLEM_DEP = "problem_dependent"
