// 博弈论求解系统 - 核心类型定义
// 与 backend/core/types.py + models.py 保持同步

export type PlayerId = string;
export type StrategyId = string;
export type NodeId = string;
export type TypeId = string;

// ============================================================
// 8类博弈分类
// ============================================================

export type GameCategory =
  | "c1_static_noncoop_complete"
  | "c2_static_noncoop_incomplete"
  | "c3_static_coop_complete"
  | "c4_static_coop_incomplete"
  | "c5_dynamic_noncoop_complete"
  | "c6_dynamic_noncoop_incomplete"
  | "c7_dynamic_coop_complete"
  | "c8_dynamic_coop_incomplete";

export type Complexity =
  | "polynomial"
  | "exponential"
  | "pseudo_polynomial"
  | "problem_dependent";

export const CATEGORY_LABELS: Record<GameCategory, { zh: string; en: string }> = {
  c1_static_noncoop_complete: { zh: "静态+非合作+完全信息", en: "Static Non-cooperative Complete Info" },
  c2_static_noncoop_incomplete: { zh: "静态+非合作+不完全信息", en: "Static Non-cooperative Incomplete Info" },
  c3_static_coop_complete: { zh: "静态+合作+完全信息", en: "Static Cooperative Complete Info" },
  c4_static_coop_incomplete: { zh: "静态+合作+不完全信息", en: "Static Cooperative Incomplete Info" },
  c5_dynamic_noncoop_complete: { zh: "动态+非合作+完全信息", en: "Dynamic Non-cooperative Complete Info" },
  c6_dynamic_noncoop_incomplete: { zh: "动态+非合作+不完全信息", en: "Dynamic Non-cooperative Incomplete Info" },
  c7_dynamic_coop_complete: { zh: "动态+合作+完全信息", en: "Dynamic Cooperative Complete Info" },
  c8_dynamic_coop_incomplete: { zh: "动态+合作+不完全信息", en: "Dynamic Cooperative Incomplete Info" },
};

// ============================================================
// 通用基础模型
// ============================================================

export interface Player {
  readonly id: PlayerId;
  readonly name: string;
}

export interface MixedStrategy {
  readonly player_id: PlayerId;
  readonly probabilities: Readonly<Record<StrategyId, number>>;
}

export interface PureStrategyProfile {
  readonly actions: Readonly<Record<PlayerId, StrategyId>>;
}

export interface MixedStrategyProfile {
  readonly strategies: Readonly<Record<PlayerId, MixedStrategy>>;
}

// ============================================================
// 静态非合作博弈 (收益矩阵)
// ============================================================

export interface TwoPlayerPayoff {
  readonly matrix_a: readonly number[][];
  readonly matrix_b: readonly number[][];
  readonly row_strategies: readonly string[];
  readonly col_strategies: readonly string[];
}

// ============================================================
// 贝叶斯博弈 (不完全信息)
// ============================================================

export interface TypeSpace {
  readonly player_id: PlayerId;
  readonly types: readonly TypeId[];
}

export interface PriorDistribution {
  readonly probabilities: Readonly<Record<string, number>>;
}

export interface BayesianGame {
  readonly players: readonly Player[];
  readonly type_spaces: readonly TypeSpace[];
  readonly action_spaces: Readonly<Record<PlayerId, readonly StrategyId[]>>;
  readonly prior: PriorDistribution;
  readonly utilities: Readonly<Record<PlayerId, Record<string, Record<string, number>>>>;
}

// ============================================================
// 合作博弈 (联盟价值函数)
// ============================================================

export interface CoalitionValueFunction {
  readonly values: Readonly<Record<string, number>>;
  readonly player_set: readonly PlayerId[];
}

export interface VotingGame {
  readonly players: readonly PlayerId[];
  readonly weights: Readonly<Record<PlayerId, number>>;
  readonly quota: number;
}

// ============================================================
// 动态博弈 (博弈树)
// ============================================================

export interface GameTreeNode {
  readonly id: NodeId;
  readonly player: PlayerId | null;
  readonly is_terminal: boolean;
  readonly is_chance: boolean;
  readonly actions: readonly string[];
  readonly children: Readonly<Record<string, NodeId>>;
  readonly payoffs: Readonly<Record<PlayerId, number>> | null;
  readonly chance_probs: Readonly<Record<string, number>> | null;
  readonly information_set: string | null;
}

export interface GameTree {
  readonly root: NodeId;
  readonly nodes: Readonly<Record<NodeId, GameTreeNode>>;
  readonly players: readonly PlayerId[];
}

// ============================================================
// 随机/动态状态博弈
// ============================================================

export interface StochasticGameDef {
  readonly states: readonly string[];
  readonly players: readonly PlayerId[];
  readonly action_spaces: Readonly<Record<PlayerId, readonly string[]>>;
  readonly transition: Readonly<Record<string, Record<string, Record<string, number>>>>;
  readonly rewards: Readonly<Record<string, Record<string, Record<PlayerId, number>>>>;
  readonly discount_factor: number;
  readonly horizon: number | null;
}
