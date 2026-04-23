"""强化学习策略优化 — 基于综合集成研讨厅专家评分的 Q-learning.

MDP 建模:
  State:  (phase_index, previous_tactic)
  Action: 当前环节可选的红方战法
  Reward: 完整杀伤链完成后计算 (Monte Carlo)
         = base_chain_score × expert_tactic_bonus × expert_cpt_bonus
"""

from __future__ import annotations

import json
import math
import random
import re
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/rl", tags=["强化学习"])


# ============================================================
# Request 模型
# ============================================================

class RLTrainRequest(BaseModel):
    model_config = {"frozen": True}
    scenario_id: str
    source: str = "seminar"
    file_name: str | None = None
    num_episodes: int = 500
    learning_rate: float = 0.1
    discount_factor: float = 0.95
    epsilon_start: float = 1.0
    epsilon_end: float = 0.05
    epsilon_decay: float = 0.995


class RLContinueRequest(BaseModel):
    model_config = {"frozen": True}
    session_id: int
    additional_episodes: int = 200


class RLDataPreviewRequest(BaseModel):
    model_config = {"frozen": True}
    source: str
    file_name: str | None = None


class RLSessionMetaUpdate(BaseModel):
    model_config = {"frozen": True}
    session_name: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    is_bookmarked: bool | None = None


class RLImportRequest(BaseModel):
    model_config = {"frozen": True}
    export_version: str
    session: dict[str, Any]


class RLCompareSessionsRequest(BaseModel):
    model_config = {"frozen": True}
    session_ids: list[int]


class RLCodeWriteRequest(BaseModel):
    model_config = {"frozen": True}
    content: str


# ============================================================
# 工具函数
# ============================================================

def _make_state_key(phase_idx: int, prev_tactic: str) -> str:
    """构造 Q 表的 state key."""
    return f"{phase_idx}:{prev_tactic}"


def _compute_reward(
    chain_path: dict[str, str],
    expert_data: dict[str, Any],
    node_weights: dict[str, dict[str, float]],
    edge_weights: dict[str, dict[str, float]],
    phases: list[str],
) -> float:
    """计算一条完整杀伤链的奖励值.

    reward = base_chain_score × expert_tactic_bonus × expert_cpt_bonus
    然后做 log 归一化.
    """
    if not phases:
        return 0.0

    # 1) 基础链得分: Π(node_weight × edge_weight)
    base_score = 1.0
    prev_tactic: str | None = None
    prev_phase: str | None = None
    for phase in phases:
        tactic = chain_path.get(phase, "")
        nw = node_weights.get(phase, {}).get(tactic, 0.01)
        base_score *= nw
        if prev_tactic is not None and prev_phase is not None:
            edge_key = f"{prev_phase}->{phase}"
            assoc_key = f"{prev_tactic}→{tactic}"
            ew = edge_weights.get(edge_key, {}).get(assoc_key, 0.1)
            base_score *= ew
        prev_tactic = tactic
        prev_phase = phase

    # 2) 专家战法评分加成: Π(scale)
    tactics_updates = expert_data.get("tactics_updates", {})
    tactic_bonus = 1.0
    for phase in phases:
        tactic = chain_path.get(phase, "")
        phase_adj = tactics_updates.get(phase, {}).get("matrix_adjustments", {})
        scale = phase_adj.get(tactic, {}).get("scale", 1.0)
        tactic_bonus *= scale

    # 3) 专家 CPT 调整加成: Π(new_value / old_reference)
    cpt_updates = expert_data.get("cpt_updates", {})
    cpt_bonus = 1.0
    for i in range(1, len(phases)):
        prev_p = phases[i - 1]
        curr_p = phases[i]
        prev_t = chain_path.get(prev_p, "")
        curr_t = chain_path.get(curr_p, "")
        edge_key = f"{prev_p}->{curr_p}"
        assoc_key = f"{prev_t}→{curr_t}"
        adj = cpt_updates.get(edge_key, {}).get("adjustments", {}).get(assoc_key)
        if adj is not None:
            old_ref = adj.get("old_reference", 1.0)
            new_val = adj.get("new_value", old_ref)
            if old_ref > 0:
                cpt_bonus *= new_val / old_ref

    raw = base_score * tactic_bonus * cpt_bonus
    # log 归一化到合理范围
    return math.log(raw + 1e-15)


def _get_available_tactics(
    node_weights: dict[str, dict[str, float]],
    phase: str,
) -> list[str]:
    """获取某环节可用的战法列表."""
    return list(node_weights.get(phase, {}).keys())


def _run_q_learning(
    expert_data: dict[str, Any],
    node_weights: dict[str, dict[str, float]],
    edge_weights: dict[str, dict[str, float]],
    phases: list[str],
    num_episodes: int,
    learning_rate: float,
    discount_factor: float,
    epsilon_start: float,
    epsilon_end: float,
    epsilon_decay: float,
    q_table: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """执行 Q-learning 训练.

    返回: q_table, episode_rewards, best_chain, best_reward
    """
    if q_table is None:
        q_table = {}

    episode_rewards: list[float] = []
    best_chain: dict[str, str] | None = None
    best_reward = -float("inf")
    epsilon = epsilon_start

    # 预计算每个环节的可用战法
    phase_tactics: dict[str, list[str]] = {}
    for phase in phases:
        tactics = _get_available_tactics(node_weights, phase)
        if not tactics:
            return {
                "q_table": q_table,
                "episode_rewards": [],
                "best_chain": None,
                "best_reward": 0.0,
                "convergence_episode": 0,
            }
        phase_tactics[phase] = tactics

    for _ep in range(num_episodes):
        # 生成一条完整杀伤链 (ε-greedy)
        chain_path: dict[str, str] = {}
        state_action_pairs: list[tuple[str, str]] = []
        prev_tactic = "__START__"

        for idx, phase in enumerate(phases):
            state_key = _make_state_key(idx, prev_tactic)
            tactics = phase_tactics[phase]

            # 初始化 Q 值
            if state_key not in q_table:
                q_table[state_key] = {t: 0.0 for t in tactics}
            else:
                # 确保新战法也有 Q 值
                for t in tactics:
                    if t not in q_table[state_key]:
                        q_table[state_key][t] = 0.0

            # ε-greedy 选择
            if random.random() < epsilon:
                action = random.choice(tactics)
            else:
                action = max(tactics, key=lambda t: q_table[state_key].get(t, 0.0))

            chain_path[phase] = action
            state_action_pairs.append((state_key, action))
            prev_tactic = action

        # 计算奖励
        reward = _compute_reward(chain_path, expert_data, node_weights, edge_weights, phases)
        episode_rewards.append(reward)

        if reward > best_reward:
            best_reward = reward
            best_chain = dict(chain_path)

        # 反向 Q-update (Monte Carlo with discount)
        g = reward
        for i in range(len(state_action_pairs) - 1, -1, -1):
            state_key, action = state_action_pairs[i]
            old_q = q_table[state_key].get(action, 0.0)
            q_table[state_key][action] = old_q + learning_rate * (g - old_q)
            g *= discount_factor

        # ε 衰减
        epsilon = max(epsilon_end, epsilon * epsilon_decay)

    # 收敛 episode: 找到最优 reward 首次出现的位置
    convergence_episode = 0
    if episode_rewards:
        threshold = best_reward * 0.99
        for i, r in enumerate(episode_rewards):
            if r >= threshold:
                convergence_episode = i
                break

    return {
        "q_table": q_table,
        "episode_rewards": episode_rewards,
        "best_chain": best_chain,
        "best_reward": best_reward,
        "convergence_episode": convergence_episode,
    }


def _extract_greedy_chain(
    q_table: dict[str, dict[str, float]],
    phases: list[str],
    node_weights: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """从 Q 表提取贪心策略链."""
    chain_path: dict[str, str] = {}
    prev_tactic = "__START__"

    for idx, phase in enumerate(phases):
        state_key = _make_state_key(idx, prev_tactic)
        q_values = q_table.get(state_key, {})
        tactics = list(node_weights.get(phase, {}).keys())

        if q_values:
            # 只从可用战法中选
            valid = {t: q for t, q in q_values.items() if t in tactics}
            if valid:
                action = max(valid, key=lambda t: valid[t])
            elif tactics:
                action = tactics[0]
            else:
                break
        elif tactics:
            action = tactics[0]
        else:
            break

        chain_path[phase] = action
        prev_tactic = action

    return chain_path


# ============================================================
# 数据溯源
# ============================================================

def _build_provenance(
    source: str,
    file_name: str,
    expert_data: dict[str, Any],
    network_info: dict[str, Any],
    phases: list[str],
) -> dict[str, Any]:
    """构建数据溯源信息, 让用户清楚每个数据从哪来."""
    from backend.api.bayesian_learning import _DATA_SOURCES

    source_label, _source_dir = _DATA_SOURCES.get(source, ("未知", ""))

    # 统计专家评分覆盖情况
    tactics_updates = expert_data.get("tactics_updates", {})
    cpt_updates = expert_data.get("cpt_updates", {})
    tactic_count = sum(
        len(phase_data.get("matrix_adjustments", {}))
        for phase_data in tactics_updates.values()
    )
    cpt_count = sum(
        len(edge_data.get("adjustments", {}))
        for edge_data in cpt_updates.values()
    )

    # 每个环节的战法数量和算法
    phase_details: list[dict[str, Any]] = []
    for phase in phases:
        node_w = network_info["node_weights"].get(phase, {})
        phase_results = network_info.get("phase_results", {}).get(phase, {})
        algo_id = phase_results.get("algorithm_id", "未知")
        expert_adj_count = len(
            tactics_updates.get(phase, {}).get("matrix_adjustments", {})
        )
        phase_details.append({
            "phase": phase,
            "tactic_count": len(node_w),
            "algorithm_id": algo_id,
            "expert_adjustments": expert_adj_count,
        })

    # 边权重统计
    edge_count = len(network_info["edge_weights"])

    return {
        "reward_source": {
            "label": source_label,
            "file": file_name,
            "description": expert_data.get("description", ""),
            "round": expert_data.get("round", 0),
            "timestamp": expert_data.get("timestamp", ""),
        },
        "network_source": {
            "description": "实时博弈求解 — 调用场景配置的算法对每个环节独立求解",
            "phases": phase_details,
            "edge_count": edge_count,
        },
        "expert_coverage": {
            "tactic_adjustments": tactic_count,
            "cpt_adjustments": cpt_count,
            "phases_with_expert_data": [
                p for p in phases if p in tactics_updates
            ],
        },
    }


# ============================================================
# SSE 流式训练
# ============================================================

def _sse_train_generator(
    req: RLTrainRequest,
) -> Generator[str, None, None]:
    """逐 episode 推送训练进度的 SSE 生成器."""
    from backend.api.bayesian_learning import (
        _load_data_file,
        _solve_and_extract_network,
    )

    # 准备阶段
    yield f"data: {json.dumps({'type': 'status', 'message': '加载专家数据...'})}\n\n"
    file_name, expert_data = _load_data_file(req.source, req.file_name)

    yield f"data: {json.dumps({'type': 'status', 'message': '求解贝叶斯网络...'})}\n\n"
    network_info = _solve_and_extract_network(req.scenario_id)
    node_weights = network_info["node_weights"]
    edge_weights = network_info["edge_weights"]
    phases = network_info["phases_in_scenario"]

    if not phases:
        yield f"data: {json.dumps({'type': 'error', 'message': '场景无有效环节'})}\n\n"
        return

    # 构建溯源
    provenance = _build_provenance(req.source, file_name, expert_data, network_info, phases)
    yield f"data: {json.dumps({'type': 'provenance', 'data': provenance}, ensure_ascii=False)}\n\n"

    # 预计算可用战法
    phase_tactics: dict[str, list[str]] = {}
    for phase in phases:
        tactics = _get_available_tactics(node_weights, phase)
        if not tactics:
            yield f"data: {json.dumps({'type': 'error', 'message': f'{phase} 环节无可用战法'}, ensure_ascii=False)}\n\n"
            return
        phase_tactics[phase] = tactics

    yield f"data: {json.dumps({'type': 'status', 'message': f'开始训练 {req.num_episodes} episodes...'}, ensure_ascii=False)}\n\n"

    # Q-learning 主循环 (内联, 逐 episode 推送)
    q_table: dict[str, dict[str, float]] = {}
    best_chain: dict[str, str] | None = None
    best_reward = -float("inf")
    epsilon = req.epsilon_start
    all_rewards: list[float] = []

    # 推送间隔: 每 N 个 episode 推送一次, 避免过多 SSE 消息
    push_interval = max(1, req.num_episodes // 200)

    for ep in range(req.num_episodes):
        chain_path: dict[str, str] = {}
        state_action_pairs: list[tuple[str, str]] = []
        prev_tactic = "__START__"

        for idx, phase in enumerate(phases):
            state_key = _make_state_key(idx, prev_tactic)
            tactics = phase_tactics[phase]
            if state_key not in q_table:
                q_table[state_key] = {t: 0.0 for t in tactics}
            else:
                for t in tactics:
                    if t not in q_table[state_key]:
                        q_table[state_key][t] = 0.0

            if random.random() < epsilon:
                action = random.choice(tactics)
            else:
                action = max(tactics, key=lambda t: q_table[state_key].get(t, 0.0))

            chain_path[phase] = action
            state_action_pairs.append((state_key, action))
            prev_tactic = action

        reward = _compute_reward(chain_path, expert_data, node_weights, edge_weights, phases)
        all_rewards.append(reward)

        if reward > best_reward:
            best_reward = reward
            best_chain = dict(chain_path)

        g = reward
        for i in range(len(state_action_pairs) - 1, -1, -1):
            sk, act = state_action_pairs[i]
            old_q = q_table[sk].get(act, 0.0)
            q_table[sk][act] = old_q + req.learning_rate * (g - old_q)
            g *= req.discount_factor

        epsilon = max(req.epsilon_end, epsilon * req.epsilon_decay)

        # 推送进度
        if ep % push_interval == 0 or ep == req.num_episodes - 1:
            yield f"data: {json.dumps({'type': 'episode', 'episode': ep + 1, 'total': req.num_episodes, 'reward': round(reward, 6), 'best_reward': round(best_reward, 6), 'epsilon': round(epsilon, 4)})}\n\n"

    # 训练完成, 存入数据库
    hyperparams = {
        "num_episodes": req.num_episodes,
        "learning_rate": req.learning_rate,
        "discount_factor": req.discount_factor,
        "epsilon_start": req.epsilon_start,
        "epsilon_end": req.epsilon_end,
        "epsilon_decay": req.epsilon_decay,
        "source": req.source,
        "file_name": file_name,
    }

    data_source_info = {
        "source": req.source,
        "file_name": file_name,
        "label": provenance["reward_source"]["label"],
    }

    conn = get_connection()
    try:
        cur = conn.execute(
            """INSERT INTO rl_training_sessions
               (scenario_id, algorithm, hyperparams, q_table, episode_rewards,
                best_chain, best_reward, total_episodes, status, data_source_info)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                req.scenario_id,
                "q_learning",
                json.dumps(hyperparams, ensure_ascii=False),
                json.dumps(q_table, ensure_ascii=False),
                json.dumps(all_rewards),
                json.dumps(best_chain, ensure_ascii=False) if best_chain else None,
                best_reward,
                req.num_episodes,
                "completed",
                json.dumps(data_source_info, ensure_ascii=False),
            ),
        )
        conn.commit()
        session_id = cur.lastrowid
    finally:
        conn.close()

    # 最终结果
    yield f"data: {json.dumps({'type': 'complete', 'session_id': session_id, 'total_episodes': req.num_episodes, 'best_chain': best_chain, 'best_reward': round(best_reward, 6), 'q_table': q_table, 'provenance': provenance}, ensure_ascii=False)}\n\n"


# ============================================================
# 端点
# ============================================================

@router.post("/train-stream")
async def train_stream(req: RLTrainRequest) -> StreamingResponse:
    """SSE 流式训练 — 逐 episode 实时推送 reward."""
    return StreamingResponse(
        _sse_train_generator(req),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/train")
async def train(req: RLTrainRequest) -> dict[str, Any]:
    """启动新的 Q-learning 训练会话."""
    from backend.api.bayesian_learning import (
        _load_data_file,
        _solve_and_extract_network,
    )

    # 1. 加载专家数据
    file_name, expert_data = _load_data_file(req.source, req.file_name)

    # 2. 求解场景, 获取网络权重 (只调用一次)
    network_info = _solve_and_extract_network(req.scenario_id)
    node_weights = network_info["node_weights"]
    edge_weights = network_info["edge_weights"]
    phases = network_info["phases_in_scenario"]

    if not phases:
        raise HTTPException(status_code=400, detail="场景无有效环节")

    # 3. 执行 Q-learning
    result = _run_q_learning(
        expert_data=expert_data,
        node_weights=node_weights,
        edge_weights=edge_weights,
        phases=phases,
        num_episodes=req.num_episodes,
        learning_rate=req.learning_rate,
        discount_factor=req.discount_factor,
        epsilon_start=req.epsilon_start,
        epsilon_end=req.epsilon_end,
        epsilon_decay=req.epsilon_decay,
    )

    # 4. 构建数据溯源信息
    provenance = _build_provenance(
        req.source, file_name, expert_data, network_info, phases,
    )

    # 5. 存入数据库
    hyperparams = {
        "num_episodes": req.num_episodes,
        "learning_rate": req.learning_rate,
        "discount_factor": req.discount_factor,
        "epsilon_start": req.epsilon_start,
        "epsilon_end": req.epsilon_end,
        "epsilon_decay": req.epsilon_decay,
        "source": req.source,
        "file_name": file_name,
    }

    data_source_info = {
        "source": req.source,
        "file_name": file_name,
        "label": provenance["reward_source"]["label"],
    }

    conn = get_connection()
    try:
        cur = conn.execute(
            """INSERT INTO rl_training_sessions
               (scenario_id, algorithm, hyperparams, q_table, episode_rewards,
                best_chain, best_reward, total_episodes, status, data_source_info)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                req.scenario_id,
                "q_learning",
                json.dumps(hyperparams, ensure_ascii=False),
                json.dumps(result["q_table"], ensure_ascii=False),
                json.dumps(result["episode_rewards"]),
                json.dumps(result["best_chain"], ensure_ascii=False) if result["best_chain"] else None,
                result["best_reward"],
                req.num_episodes,
                "completed",
                json.dumps(data_source_info, ensure_ascii=False),
            ),
        )
        conn.commit()
        session_id = cur.lastrowid
    finally:
        conn.close()

    return {
        "session_id": session_id,
        "total_episodes": req.num_episodes,
        "best_chain": result["best_chain"],
        "best_reward": round(result["best_reward"], 6),
        "convergence_episode": result["convergence_episode"],
        "episode_rewards": result["episode_rewards"],
        "q_table": result["q_table"],
        "provenance": provenance,
    }


@router.post("/continue")
async def continue_train(req: RLContinueRequest) -> dict[str, Any]:
    """继续训练已有会话."""
    from backend.api.bayesian_learning import (
        _load_data_file,
        _solve_and_extract_network,
    )

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM rl_training_sessions WHERE id = ?", (req.session_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"训练会话不存在: {req.session_id}")

    session = dict(row)
    hyperparams = json.loads(session["hyperparams"])
    old_q_table = json.loads(session["q_table"])

    # 加载专家数据和网络权重
    file_name, expert_data = _load_data_file(
        hyperparams["source"], hyperparams.get("file_name")
    )
    network_info = _solve_and_extract_network(session["scenario_id"])

    result = _run_q_learning(
        expert_data=expert_data,
        node_weights=network_info["node_weights"],
        edge_weights=network_info["edge_weights"],
        phases=network_info["phases_in_scenario"],
        num_episodes=req.additional_episodes,
        learning_rate=hyperparams["learning_rate"],
        discount_factor=hyperparams["discount_factor"],
        epsilon_start=hyperparams.get("epsilon_end", 0.05),
        epsilon_end=hyperparams.get("epsilon_end", 0.05),
        epsilon_decay=hyperparams.get("epsilon_decay", 0.995),
        q_table=old_q_table,
    )

    new_total = session["total_episodes"] + req.additional_episodes
    old_rewards = json.loads(session["episode_rewards"])
    all_rewards = old_rewards + result["episode_rewards"]

    # 保留全局最优
    old_best_reward = session["best_reward"] or -float("inf")
    if result["best_reward"] > old_best_reward:
        final_best_chain = result["best_chain"]
        final_best_reward = result["best_reward"]
    else:
        final_best_chain = json.loads(session["best_chain"]) if session["best_chain"] else result["best_chain"]
        final_best_reward = old_best_reward

    conn = get_connection()
    try:
        conn.execute(
            """UPDATE rl_training_sessions
               SET q_table = ?, episode_rewards = ?, best_chain = ?,
                   best_reward = ?, total_episodes = ?,
                   updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (
                json.dumps(result["q_table"], ensure_ascii=False),
                json.dumps(all_rewards),
                json.dumps(final_best_chain, ensure_ascii=False) if final_best_chain else None,
                final_best_reward,
                new_total,
                req.session_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "session_id": req.session_id,
        "total_episodes": new_total,
        "additional_episodes": req.additional_episodes,
        "best_chain": final_best_chain,
        "best_reward": round(final_best_reward, 6),
        "convergence_episode": result["convergence_episode"],
        "episode_rewards": all_rewards,
        "q_table": result["q_table"],
    }


@router.get("/predict/{session_id}")
async def predict(session_id: int) -> dict[str, Any]:
    """从 Q 表提取贪心策略链."""
    from backend.api.bayesian_learning import _solve_and_extract_network

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM rl_training_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")

    session = dict(row)
    q_table = json.loads(session["q_table"])
    network_info = _solve_and_extract_network(session["scenario_id"])

    chain_path = _extract_greedy_chain(
        q_table, network_info["phases_in_scenario"], network_info["node_weights"]
    )

    # 计算链得分
    score = 1.0
    phases = network_info["phases_in_scenario"]
    prev_t: str | None = None
    prev_p: str | None = None
    for phase in phases:
        tactic = chain_path.get(phase, "")
        nw = network_info["node_weights"].get(phase, {}).get(tactic, 0.01)
        score *= nw
        if prev_t is not None and prev_p is not None:
            ek = f"{prev_p}->{phase}"
            ak = f"{prev_t}→{tactic}"
            ew = network_info["edge_weights"].get(ek, {}).get(ak, 0.1)
            score *= ew
        prev_t = tactic
        prev_p = phase

    return {
        "session_id": session_id,
        "chain": chain_path,
        "score": round(score, 10),
    }


@router.get("/sessions/{scenario_id}")
async def list_sessions(scenario_id: str) -> list[dict[str, Any]]:
    """列出场景的所有训练会话."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT id, scenario_id, session_name, algorithm, hyperparams,
                      best_reward, total_episodes, status,
                      description, tags, data_source_info, is_bookmarked,
                      created_at, updated_at
               FROM rl_training_sessions
               WHERE scenario_id = ?
               ORDER BY created_at DESC""",
            (scenario_id,),
        ).fetchall()
    finally:
        conn.close()

    result = []
    for r in rows:
        row_dict = dict(r)
        row_dict["hyperparams"] = json.loads(row_dict["hyperparams"])
        row_dict["tags"] = json.loads(row_dict.get("tags") or "[]")
        row_dict["data_source_info"] = json.loads(row_dict.get("data_source_info") or "{}")
        row_dict["is_bookmarked"] = bool(row_dict.get("is_bookmarked", 0))
        result.append(row_dict)
    return result


@router.get("/session/{session_id}")
async def get_session(session_id: int) -> dict[str, Any]:
    """获取训练会话详情."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM rl_training_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")

    session = dict(row)
    session["hyperparams"] = json.loads(session["hyperparams"])
    session["q_table"] = json.loads(session["q_table"])
    session["episode_rewards"] = json.loads(session["episode_rewards"])
    if session["best_chain"]:
        session["best_chain"] = json.loads(session["best_chain"])
    return session


@router.delete("/session/{session_id}")
async def delete_session(session_id: int) -> dict[str, str]:
    """删除训练会话."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "DELETE FROM rl_training_sessions WHERE id = ?", (session_id,)
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")
    finally:
        conn.close()

    return {"message": f"已删除训练会话 {session_id}"}


@router.get("/compare/{session_id}")
async def compare(session_id: int) -> dict[str, Any]:
    """三方对比: Viterbi DP vs RL 贪心 vs 贝叶斯推断."""
    from backend.api.bayesian_learning import _solve_and_extract_network

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM rl_training_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")

    session = dict(row)
    q_table = json.loads(session["q_table"])
    scenario_id = session["scenario_id"]

    # 1. Viterbi 最优链
    network_info = _solve_and_extract_network(scenario_id)
    viterbi_chain = network_info["best_chain"]

    # 2. RL 贪心链
    rl_path = _extract_greedy_chain(
        q_table, network_info["phases_in_scenario"], network_info["node_weights"]
    )
    # 计算 RL 链的 Viterbi 得分
    rl_score = 1.0
    phases = network_info["phases_in_scenario"]
    prev_t: str | None = None
    prev_p: str | None = None
    for phase in phases:
        tactic = rl_path.get(phase, "")
        nw = network_info["node_weights"].get(phase, {}).get(tactic, 0.01)
        rl_score *= nw
        if prev_t is not None and prev_p is not None:
            ek = f"{prev_p}->{phase}"
            ak = f"{prev_t}→{tactic}"
            ew = network_info["edge_weights"].get(ek, {}).get(ak, 0.1)
            rl_score *= ew
        prev_t = tactic
        prev_p = phase

    rl_chain = {"path": rl_path, "probability": round(rl_score, 10)}

    # 3. 贝叶斯推断最优链 (从最近一轮学习记录)
    bayesian_chain: dict[str, Any] | None = None
    conn = get_connection()
    try:
        bl_row = conn.execute(
            """SELECT inferred_best_chain FROM bayesian_learning_rounds
               WHERE scenario_id = ?
               ORDER BY round_number DESC LIMIT 1""",
            (scenario_id,),
        ).fetchone()
        if bl_row and bl_row["inferred_best_chain"]:
            bayesian_chain = json.loads(bl_row["inferred_best_chain"])
    finally:
        conn.close()

    # 4. 计算分歧环节
    divergences: list[str] = []
    for phase in phases:
        vt = viterbi_chain["path"].get(phase, "") if viterbi_chain else ""
        rt = rl_path.get(phase, "")
        bt = bayesian_chain["path"].get(phase, "") if bayesian_chain else ""
        if len({vt, rt, bt} - {""}) > 1:
            divergences.append(phase)

    return {
        "viterbi_chain": viterbi_chain,
        "rl_chain": rl_chain,
        "bayesian_chain": bayesian_chain,
        "divergences": divergences,
        "phases": phases,
    }


# ============================================================
# Feature A: 训练数据选择
# ============================================================

@router.get("/data-sources")
async def data_sources() -> dict[str, Any]:
    """列出所有可用训练数据源及其文件列表."""
    from backend.api.bayesian_learning import _DATA_SOURCES, _list_files

    sources = []
    for key, (label, _path) in _DATA_SOURCES.items():
        files = _list_files(key)
        sources.append({"key": key, "label": label, "files": files})
    return {"sources": sources}


@router.post("/data-preview")
async def data_preview(req: RLDataPreviewRequest) -> dict[str, Any]:
    """预览指定数据文件的专家评分摘要."""
    from backend.api.bayesian_learning import _load_data_file

    file_name, data = _load_data_file(req.source, req.file_name)

    tactics_updates = data.get("tactics_updates", {})
    cpt_updates = data.get("cpt_updates", {})

    tactic_count = sum(
        len(pd.get("matrix_adjustments", {}))
        for pd in tactics_updates.values()
    )
    cpt_count = sum(
        len(ed.get("adjustments", {}))
        for ed in cpt_updates.values()
    )

    phases_covered = list(tactics_updates.keys())

    sample: dict[str, Any] = {}
    for phase, phase_data in list(tactics_updates.items())[:3]:
        adjustments = phase_data.get("matrix_adjustments", {})
        sample[phase] = {
            k: {"scale": v.get("scale", 1.0)}
            for k, v in list(adjustments.items())[:5]
        }

    return {
        "file_name": file_name,
        "description": data.get("description", ""),
        "round": data.get("round", 0),
        "timestamp": data.get("timestamp", ""),
        "tactics_adjustment_count": tactic_count,
        "cpt_adjustment_count": cpt_count,
        "phases_covered": phases_covered,
        "sample_adjustments": sample,
    }


# ============================================================
# Feature B: 参数管理
# ============================================================

@router.patch("/session/{session_id}/meta")
async def update_session_meta(
    session_id: int,
    req: RLSessionMetaUpdate,
) -> dict[str, Any]:
    """更新训练会话的元数据 (名称、描述、标签、书签)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM rl_training_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")

        updates: list[str] = []
        params: list[Any] = []
        if req.session_name is not None:
            updates.append("session_name = ?")
            params.append(req.session_name)
        if req.description is not None:
            updates.append("description = ?")
            params.append(req.description)
        if req.tags is not None:
            updates.append("tags = ?")
            params.append(json.dumps(req.tags, ensure_ascii=False))
        if req.is_bookmarked is not None:
            updates.append("is_bookmarked = ?")
            params.append(1 if req.is_bookmarked else 0)

        if updates:
            updates.append("updated_at = CURRENT_TIMESTAMP")
            params.append(session_id)
            conn.execute(
                f"UPDATE rl_training_sessions SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            conn.commit()
    finally:
        conn.close()

    return {"message": "已更新", "session_id": session_id}


@router.get("/session/{session_id}/export")
async def export_session(session_id: int) -> dict[str, Any]:
    """导出训练会话为可下载的 JSON 结构."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM rl_training_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"训练会话不存在: {session_id}")

    session = dict(row)
    return {
        "export_version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "session": {
            "scenario_id": session["scenario_id"],
            "session_name": session.get("session_name", ""),
            "algorithm": session["algorithm"],
            "hyperparams": json.loads(session["hyperparams"]),
            "q_table": json.loads(session["q_table"]),
            "episode_rewards": json.loads(session["episode_rewards"]),
            "best_chain": json.loads(session["best_chain"]) if session["best_chain"] else None,
            "best_reward": session["best_reward"],
            "total_episodes": session["total_episodes"],
            "description": session.get("description", ""),
            "tags": json.loads(session.get("tags") or "[]"),
            "data_source_info": json.loads(session.get("data_source_info") or "{}"),
        },
    }


@router.post("/import")
async def import_session(req: RLImportRequest) -> dict[str, Any]:
    """从导出的 JSON 导入创建新训练会话."""
    if req.export_version != "1.0":
        raise HTTPException(
            status_code=400,
            detail=f"不支持的导出版本: {req.export_version}, 需要 1.0",
        )

    s = req.session
    required_keys = {"scenario_id", "algorithm", "hyperparams", "q_table"}
    missing = required_keys - set(s.keys())
    if missing:
        raise HTTPException(status_code=400, detail=f"缺少必要字段: {missing}")

    conn = get_connection()
    try:
        cur = conn.execute(
            """INSERT INTO rl_training_sessions
               (scenario_id, session_name, algorithm, hyperparams, q_table,
                episode_rewards, best_chain, best_reward, total_episodes,
                status, description, tags, data_source_info)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                s["scenario_id"],
                s.get("session_name", f"导入 {datetime.now().strftime('%m-%d %H:%M')}"),
                s["algorithm"],
                json.dumps(s["hyperparams"], ensure_ascii=False),
                json.dumps(s["q_table"], ensure_ascii=False),
                json.dumps(s.get("episode_rewards", [])),
                json.dumps(s["best_chain"], ensure_ascii=False) if s.get("best_chain") else None,
                s.get("best_reward", 0.0),
                s.get("total_episodes", 0),
                "imported",
                s.get("description", ""),
                json.dumps(s.get("tags", []), ensure_ascii=False),
                json.dumps(s.get("data_source_info", {}), ensure_ascii=False),
            ),
        )
        conn.commit()
        session_id = cur.lastrowid
    finally:
        conn.close()

    return {"message": "导入成功", "session_id": session_id}


@router.post("/compare-sessions")
async def compare_sessions(req: RLCompareSessionsRequest) -> dict[str, Any]:
    """多训练会话对比: 返回各会话的奖励曲线和最优链."""
    if not req.session_ids:
        raise HTTPException(status_code=400, detail="请提供至少一个会话 ID")
    if len(req.session_ids) > 10:
        raise HTTPException(status_code=400, detail="最多对比 10 个会话")

    placeholders = ",".join("?" for _ in req.session_ids)
    conn = get_connection()
    try:
        rows = conn.execute(
            f"""SELECT id, session_name, algorithm, hyperparams, episode_rewards,
                       best_chain, best_reward, total_episodes, data_source_info,
                       created_at
                FROM rl_training_sessions
                WHERE id IN ({placeholders})""",
            req.session_ids,
        ).fetchall()
    finally:
        conn.close()

    sessions = []
    for r in rows:
        rd = dict(r)
        sessions.append({
            "id": rd["id"],
            "session_name": rd.get("session_name", ""),
            "algorithm": rd["algorithm"],
            "hyperparams": json.loads(rd["hyperparams"]),
            "episode_rewards": json.loads(rd["episode_rewards"]),
            "best_chain": json.loads(rd["best_chain"]) if rd["best_chain"] else None,
            "best_reward": rd["best_reward"],
            "total_episodes": rd["total_episodes"],
            "data_source_info": json.loads(rd.get("data_source_info") or "{}"),
            "created_at": rd["created_at"],
        })

    return {"sessions": sessions}


# ============================================================
# Feature C: 算法代码显示与编辑
# ============================================================

_RL_MODULE_PATH = Path(__file__).resolve()


def _find_code_sections(content: str) -> list[dict[str, Any]]:
    """正则匹配 RL 模块中的关键函数/代码段位置."""
    sections: list[dict[str, Any]] = []
    lines = content.split("\n")

    section_markers = [
        ("_make_state_key", "MDP State Key 定义"),
        ("_compute_reward", "奖励函数 _compute_reward"),
        ("_run_q_learning", "Q-learning 核心 _run_q_learning"),
        ("_extract_greedy_chain", "贪心策略提取 _extract_greedy_chain"),
        ("_build_provenance", "数据溯源 _build_provenance"),
        ("_sse_train_generator", "SSE 流式训练生成器"),
    ]

    for func_name, label in section_markers:
        pattern = re.compile(rf"^def {re.escape(func_name)}\(")
        for i, line in enumerate(lines):
            if pattern.match(line):
                # Find the end: next def at same indent or EOF
                end_line = len(lines)
                for j in range(i + 1, len(lines)):
                    if lines[j].startswith("def ") or lines[j].startswith("class "):
                        end_line = j
                        break
                sections.append({
                    "name": label,
                    "func_name": func_name,
                    "start_line": i + 1,
                    "end_line": end_line,
                })
                break

    return sections


@router.get("/code")
async def read_code() -> dict[str, Any]:
    """读取 RL 模块源代码."""
    content = _RL_MODULE_PATH.read_text(encoding="utf-8")
    return {
        "path": str(_RL_MODULE_PATH.relative_to(_RL_MODULE_PATH.parent.parent.parent)),
        "content": content,
        "line_count": content.count("\n") + 1,
        "sections": _find_code_sections(content),
    }


@router.put("/code")
async def write_code(req: RLCodeWriteRequest) -> dict[str, Any]:
    """保存修改后的 RL 模块代码 (含语法检查)."""
    # 语法检查
    try:
        compile(req.content, "<rl_module>", "exec")
    except SyntaxError as e:
        return {
            "success": False,
            "error": str(e),
            "line": e.lineno,
        }

    _RL_MODULE_PATH.write_text(req.content, encoding="utf-8")
    return {
        "success": True,
        "line_count": req.content.count("\n") + 1,
    }
