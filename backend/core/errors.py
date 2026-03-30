"""领域异常定义."""


class GameTheoryError(Exception):
    """博弈论求解基础异常."""


class ValidationError(GameTheoryError):
    """输入验证错误."""


class SolverError(GameTheoryError):
    """求解过程错误."""


class ConvergenceError(SolverError):
    """算法未收敛."""


class InfeasibleError(SolverError):
    """问题不可行 (如核为空)."""
