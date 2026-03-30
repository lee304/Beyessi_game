// 求解器接口类型 - 与 backend/core/solver.py 保持同步

import type { GameCategory, Complexity } from "./core";

// ============================================================
// 算法元数据 (用于前端动态渲染UI)
// ============================================================

export interface AlgorithmMeta {
  readonly id: string;
  readonly name: string;
  readonly name_en: string;
  readonly category: GameCategory;
  readonly description: string;
  readonly complexity: Complexity;
  readonly complexity_detail: string;
  readonly input_schema: Record<string, unknown>;
  readonly output_schema: Record<string, unknown>;
  readonly tags: readonly string[];
}

// ============================================================
// 求解结果
// ============================================================

export interface SolverResult<T = Record<string, unknown>> {
  readonly algorithm_id: string;
  readonly success: boolean;
  readonly data: T | null;
  readonly error: string | null;
  readonly computation_time_ms: number;
  readonly metadata: Record<string, unknown>;
}

// ============================================================
// API 请求/响应
// ============================================================

export interface SolveRequest {
  readonly algorithm_id: string;
  readonly input: Record<string, unknown>;
}

export type SolveResponse = SolverResult;

export type AlgorithmListResponse = readonly AlgorithmMeta[];

export interface CategorySummary {
  readonly id: GameCategory;
  readonly name: string;
  readonly name_en: string;
  readonly algorithm_count: number;
  readonly algorithm_ids: readonly string[];
}

export type CategoryListResponse = readonly CategorySummary[];

// ============================================================
// 各类别输出类型 (供前端组件使用)
// ============================================================

// C1: 静态+非合作+完全信息
export interface PureNashOutput {
  readonly equilibria: readonly { readonly actions: Record<string, string>; readonly payoffs: Record<string, number> }[];
  readonly total_checked: number;
}

export interface MinimaxLpOutput {
  readonly strategy_row: readonly number[];
  readonly strategy_col: readonly number[];
  readonly game_value: number;
}

export interface CorrelatedEqOutput {
  readonly distribution: Record<string, number>;
  readonly objective_value: number;
}

// C3: 静态+合作+完全信息
export interface ShapleyOutput {
  readonly shapley_values: Record<string, number>;
  readonly method_used: string;
  readonly efficiency_check: number;
}

export interface CoreLpOutput {
  readonly is_core_empty: boolean;
  readonly core_allocation: Record<string, number> | null;
}

export interface NucleolusOutput {
  readonly nucleolus: Record<string, number>;
  readonly is_in_core: boolean;
}

// C5: 动态+非合作+完全信息
export interface BackwardInductionOutput {
  readonly optimal_actions: Record<string, string>;
  readonly equilibrium_path: readonly string[];
  readonly equilibrium_payoffs: Record<string, number>;
}

export interface MinimaxAbOutput {
  readonly game_value: number;
  readonly optimal_action: string;
  readonly principal_variation: readonly string[];
  readonly nodes_evaluated: number;
  readonly nodes_pruned: number;
}

// C6: 动态+非合作+不完全信息
export interface CfrOutput {
  readonly average_strategy: Record<string, Record<string, number>>;
  readonly iterations_run: number;
}

export interface SignalingGameOutput {
  readonly separating_equilibria: readonly Record<string, unknown>[];
  readonly pooling_equilibria: readonly Record<string, unknown>[];
  readonly semi_separating_equilibria: readonly Record<string, unknown>[];
  readonly total_equilibria: number;
}

// C7: 动态+合作+完全信息
export interface TeamDpOutput {
  readonly value_function: Record<string, number>;
  readonly optimal_policy: Record<string, Record<string, string>>;
  readonly iterations: number;
}

// C8: 动态+合作+不完全信息
export interface VcgOutput {
  readonly efficient_allocation: string;
  readonly payments: Record<string, number>;
  readonly social_welfare: number;
  readonly agent_utilities: Record<string, number>;
}
