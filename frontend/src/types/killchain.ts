export const KILL_CHAIN_PHASES = [
  { key: 'discover', label: '发现', color: '#40a9ff' },
  { key: 'locate', label: '定位', color: '#52e08a' },
  { key: 'track', label: '跟踪', color: '#ffc53d' },
  { key: 'aim', label: '瞄准', color: '#f759ab' },
  { key: 'engage_attack', label: '交战(攻)', color: '#ff4d4f' },
  { key: 'engage_defend', label: '交战(防)', color: '#ff7a45' },
  { key: 'assess', label: '评估', color: '#b37feb' },
] as const

export type KillChainPhase = typeof KILL_CHAIN_PHASES[number]['key']

/** Phases displayed in scenario config — single "engage" row with mode toggle */
export const SCENARIO_PHASES = [
  { key: 'discover', label: '发现', color: '#40a9ff' },
  { key: 'locate', label: '定位', color: '#52e08a' },
  { key: 'track', label: '跟踪', color: '#ffc53d' },
  { key: 'aim', label: '瞄准', color: '#f759ab' },
  { key: 'engage', label: '交战', color: '#ff4d4f' },
  { key: 'assess', label: '评估', color: '#b37feb' },
] as const

export type EngageMode = 'attack' | 'defend'

export interface PhaseTactics {
  readonly red_tactics: readonly string[]
  readonly blue_tactics: readonly string[]
}

export interface CapabilityPackage {
  readonly id: string
  readonly name: string
  readonly description: string
  readonly kill_chain: Readonly<Record<KillChainPhase, PhaseTactics>>
  readonly created_at: string
  readonly updated_at: string
}

export interface TacticsLibrary {
  readonly id: string
  readonly phase: KillChainPhase
  readonly name: string
  readonly version: number
  readonly red_tactics: readonly string[]
  readonly blue_tactics: readonly string[]
  readonly matrix: readonly number[][]
  readonly created_at: string
  readonly updated_at: string
}

export interface CptTable {
  readonly id: string
  readonly from_phase: KillChainPhase
  readonly to_phase: KillChainPhase
  readonly name: string
  readonly version: number
  readonly associations: Readonly<Record<string, number>>
  readonly created_at: string
  readonly updated_at: string
}

export interface Scenario {
  readonly id: string
  readonly name: string
  readonly description: string
  readonly game_type: 'zero_sum' | 'non_zero_sum'
  readonly phases_config: Readonly<Record<KillChainPhase, PhaseConfig>>
  readonly created_at: string
  readonly updated_at: string
}

export type GameMode = 'static' | 'dynamic'
export type CooperationType = 'cooperative' | 'non_cooperative'
export type UtilityType = 'zero_sum' | 'non_zero_sum'
export type InformationType = 'complete' | 'incomplete'

export interface PhaseConfig {
  readonly red_tactics: readonly string[]
  readonly blue_tactics: readonly string[]
  readonly algorithm_id: string
  readonly algorithm_params: Readonly<Record<string, unknown>>
  readonly tactics_library_id: string
  readonly game_mode: GameMode
  readonly cooperation_type: CooperationType
  readonly utility_type: UtilityType
  readonly information_type: InformationType
  readonly game_tree?: import('./core').GameTree | null
}
