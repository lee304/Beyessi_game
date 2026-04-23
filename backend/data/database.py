"""SQLite 数据库初始化与连接管理."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from pathlib import Path

_DB_DIR = Path(__file__).parent
_DB_PATH = _DB_DIR / "game_system.db"

_SCHEMA_SQL = """
-- 能力包
CREATE TABLE IF NOT EXISTS capability_packages (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    kill_chain JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 各环节共享蓝方战法配置（独立于能力包）
CREATE TABLE IF NOT EXISTS phase_blue_tactics (
    phase TEXT PRIMARY KEY,
    blue_tactics JSON NOT NULL DEFAULT '[]',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 战法库
CREATE TABLE IF NOT EXISTS tactics_libraries (
    id TEXT PRIMARY KEY,
    phase TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    red_tactics JSON NOT NULL,
    blue_tactics JSON NOT NULL,
    matrix JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 战法库版本备份
CREATE TABLE IF NOT EXISTS tactics_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    library_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    data JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- CPT表
CREATE TABLE IF NOT EXISTS cpt_tables (
    id TEXT PRIMARY KEY,
    from_phase TEXT NOT NULL,
    to_phase TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    associations JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- CPT版本备份
CREATE TABLE IF NOT EXISTS cpt_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cpt_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    data JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 博弈场景配置
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    game_type TEXT NOT NULL,
    phases_config JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 贝叶斯网络迭代记录
CREATE TABLE IF NOT EXISTS bayesian_iterations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    network_params JSON NOT NULL,
    kill_chains JSON NOT NULL,
    best_chain JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 贝叶斯学习迭代轮次记录
CREATE TABLE IF NOT EXISTS bayesian_learning_rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id TEXT NOT NULL,
    round_number INTEGER NOT NULL,
    data_source TEXT NOT NULL,
    data_file TEXT NOT NULL,
    learning_rate FLOAT NOT NULL,
    prior_network JSON NOT NULL,
    posterior_network JSON NOT NULL,
    inference_result JSON NOT NULL,
    prior_best_chain JSON,
    posterior_best_chain JSON,
    inferred_best_chain JSON,
    tactics_versions JSON,
    cpt_versions JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 强化学习训练会话
CREATE TABLE IF NOT EXISTS rl_training_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id TEXT NOT NULL,
    session_name TEXT DEFAULT '',
    algorithm TEXT NOT NULL DEFAULT 'q_learning',
    hyperparams JSON NOT NULL,
    q_table JSON NOT NULL,
    episode_rewards JSON NOT NULL,
    best_chain JSON,
    best_reward FLOAT DEFAULT 0.0,
    total_episodes INTEGER DEFAULT 0,
    status TEXT DEFAULT 'completed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 图片上传记录
CREATE TABLE IF NOT EXISTS upload_images (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    filename TEXT NOT NULL,
    original_name TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_upload_images_scenario_phase
    ON upload_images(scenario_id, phase);
"""


def get_connection() -> sqlite3.Connection:
    """获取数据库连接 (启用 row_factory 以便按列名访问)."""
    os.makedirs(_DB_DIR, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _migrate_rl_sessions(conn: sqlite3.Connection) -> None:
    """为 rl_training_sessions 表添加新列 (幂等)."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(rl_training_sessions)")}
    migrations = [
        ("description", "TEXT DEFAULT ''"),
        ("tags", "JSON DEFAULT '[]'"),
        ("data_source_info", "JSON DEFAULT '{}'"),
        ("is_bookmarked", "INTEGER DEFAULT 0"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing:
            conn.execute(
                f"ALTER TABLE rl_training_sessions ADD COLUMN {col_name} {col_def}"
            )


def init_db() -> None:
    """创建所有表 (幂等操作)."""
    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA_SQL)
        _migrate_rl_sessions(conn)
        conn.commit()
    finally:
        conn.close()


# ============================================================
# 通用工具函数
# ============================================================

def gen_id() -> str:
    """生成短 UUID (12 位十六进制, ~48 bit 熵)."""
    return uuid.uuid4().hex[:12]


def parse_json_field(d: dict, field: str) -> dict:
    """返回新 dict, 将指定 JSON 字符串字段解析为 Python 对象."""
    if field in d and isinstance(d[field], str):
        return {**d, field: json.loads(d[field])}
    return d
