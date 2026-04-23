"""FastAPI 应用入口."""

import json
import logging
import os
import random
import uuid
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.router import api_router
from backend.data.database import init_db, get_connection

logger = logging.getLogger(__name__)

# 导入所有分类模块以触发 @AlgorithmRegistry.register 装饰器
# C1: 静态+非合作+完全信息
from backend.categories.c1_static_noncoop_complete import (  # noqa: F401
    pure_nash, lemke_howson, minimax_lp, correlated_eq, support_enum,
)
# C2: 静态+非合作+不完全信息
from backend.categories.c2_static_noncoop_incomplete import (  # noqa: F401
    bne_type_expansion, harsanyi_transform,
)
# C3: 静态+合作+完全信息
from backend.categories.c3_static_coop_complete import (  # noqa: F401
    shapley_value, core_lp, nucleolus,
)
# C4: 静态+合作+不完全信息
from backend.categories.c4_static_coop_incomplete import (  # noqa: F401
    bayesian_shapley, bayesian_core, ic_mechanism,
)
# C5: 动态+非合作+完全信息
from backend.categories.c5_dynamic_noncoop_complete import (  # noqa: F401
    backward_induction, minimax_ab,
)
# C6: 动态+非合作+不完全信息
from backend.categories.c6_dynamic_noncoop_incomplete import (  # noqa: F401
    cfr, signaling_game, perfect_bayesian,
)
# C7: 动态+合作+完全信息
from backend.categories.c7_dynamic_coop_complete import (  # noqa: F401
    team_dp, dynamic_core, dynamic_shapley,
)
# C8: 动态+合作+不完全信息
from backend.categories.c8_dynamic_coop_incomplete import (  # noqa: F401
    dec_pomdp, pbvi, vcg_mechanism,
)

app = FastAPI(
    title="智能博弈模型系统",
    description="通用博弈论算法求解平台 - 8类博弈 × 56个经典算法",
    version="0.1.0",
)

_ALLOWED_ORIGINS = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:3001,http://localhost:3004,http://localhost:5173",
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

# 静态文件: 上传的图片
_UPLOADS_DIR = Path(__file__).parent / "data" / "uploads"
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(_UPLOADS_DIR)), name="uploads")

# 应用启动时初始化数据库
init_db()


# ============================================================
# 外部数据源目录 (Beyes_game_v2)
# ============================================================
_EXTERNAL_DATA_ROOT = Path(
    os.getenv("EXTERNAL_DATA_ROOT", str(Path(__file__).resolve().parent.parent / "Beyes_game_v2"))
)


# ============================================================
# 自动加载: 能力包 (JSON)
# ============================================================

def _sample_blue_tactics_from_db(conn, count: int = 8) -> dict[str, list[str]]:
    """从战法库中为每个环节随机抽取蓝方战法. 返回 {phase: [tactic, ...]}."""

    phases = ["discover", "locate", "track", "aim", "engage_attack", "engage_defend", "assess"]
    result: dict[str, list[str]] = {}

    for phase in phases:
        rows = conn.execute(
            "SELECT blue_tactics FROM tactics_libraries WHERE phase = ?", (phase,),
        ).fetchall()
        pool: set[str] = set()
        for row in rows:
            tactics = row["blue_tactics"]
            if isinstance(tactics, str):
                tactics = json.loads(tactics)
            pool.update(tactics)
        pool_list = list(pool)
        result[phase] = random.sample(pool_list, min(count, len(pool_list))) if pool_list else []

    return result


def _auto_populate_phase_blue_tactics() -> None:
    """确保 phase_blue_tactics 表中每个环节都有蓝方战法.

    对于尚无配置的环节, 从战法库中随机抽取 8 个蓝方战法并写入.
    已有配置的环节不做修改.
    """

    phases = ["discover", "locate", "track", "aim", "engage_attack", "engage_defend", "assess"]
    conn = get_connection()
    try:
        existing = {
            row["phase"]
            for row in conn.execute("SELECT phase FROM phase_blue_tactics").fetchall()
        }
        missing = [p for p in phases if p not in existing]
        if not missing:
            return

        sampled = _sample_blue_tactics_from_db(conn, count=8)
        for phase in missing:
            conn.execute(
                """INSERT INTO phase_blue_tactics (phase, blue_tactics, updated_at)
                   VALUES (?, ?, CURRENT_TIMESTAMP)""",
                (phase, json.dumps(sampled.get(phase, []), ensure_ascii=False)),
            )
        conn.commit()
        logger.info("已为 %d 个环节自动配置共享蓝方战法 (各 8 个)", len(missing))
    finally:
        conn.close()


def _auto_load_capabilities() -> None:
    """启动时自动从 Beyes_game_v2/能力包 加载能力包 (仅当表为空时).

    能力包仅存储红方战法, 蓝方战法由 phase_blue_tactics 表独立管理.
    """
    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM capability_packages").fetchone()[0]
        if count > 0:
            return

        # 查找能力包子目录
        base_dir = _EXTERNAL_DATA_ROOT / "能力包"
        if not base_dir.exists():
            logger.warning("能力包目录不存在: %s", base_dir)
            return

        # 取最新子文件夹 (如 20260330-能力包)
        subdirs = sorted(
            [d for d in base_dir.iterdir() if d.is_dir() and not d.name.startswith(".")],
            key=lambda d: d.name,
            reverse=True,
        )
        target_dir = subdirs[0] if subdirs else base_dir

        json_files = sorted(target_dir.glob("*.json"))
        if not json_files:
            logger.warning("能力包目录中没有 JSON 文件: %s", target_dir)
            return

        imported = 0
        for fp in json_files:
            try:
                with open(fp, "r", encoding="utf-8") as fh:
                    data = json.load(fh)

                # 仅保留红方战法, 蓝方战法置空
                kill_chain = data["kill_chain"]
                for phase_key, phase_val in kill_chain.items():
                    if isinstance(phase_val, dict):
                        kill_chain[phase_key] = {
                            "red_tactics": phase_val.get("red_tactics", []),
                            "blue_tactics": [],
                        }
                    elif isinstance(phase_val, list):
                        kill_chain[phase_key] = {
                            "red_tactics": phase_val,
                            "blue_tactics": [],
                        }

                new_id = uuid.uuid4().hex[:8]
                conn.execute(
                    """INSERT INTO capability_packages (id, name, description, kill_chain)
                       VALUES (?, ?, ?, ?)""",
                    (
                        new_id,
                        data["name"],
                        data.get("description", ""),
                        json.dumps(kill_chain, ensure_ascii=False),
                    ),
                )
                imported += 1
            except Exception as exc:
                logger.warning("跳过能力包 %s: %s", fp.name, exc)
        conn.commit()
        if imported:
            logger.info("从 %s 自动加载 %d 个能力包 (蓝方战法独立管理)", target_dir, imported)
    except Exception as exc:
        logger.error("能力包批量提交失败, 已回滚: %s", exc, exc_info=True)
        conn.rollback()
    finally:
        conn.close()


# ============================================================
# 自动加载: 战法库 (Excel)
# ============================================================

def _auto_load_excel_tactics() -> None:
    """启动时自动从 Beyes_game_v2/战法库 加载战法库 (仅当表为空时)."""
    from backend.api.tactics import _parse_excel

    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM tactics_libraries").fetchone()[0]
        if count > 0:
            return

        base_dir = _EXTERNAL_DATA_ROOT / "战法库"
        if not base_dir.exists():
            logger.warning("战法库目录不存在: %s", base_dir)
            return

        # 取最新子文件夹
        subdirs = sorted(
            [d for d in base_dir.iterdir() if d.is_dir() and not d.name.startswith(".")],
            key=lambda d: d.name,
            reverse=True,
        )
        if not subdirs:
            return

        target_dir = subdirs[0]
        excel_files = sorted(target_dir.glob("*.xlsx"))
        if not excel_files:
            return

        imported = 0
        for fp in excel_files:
            try:
                result = _parse_excel(str(fp))
                if result is None:
                    continue
                new_id = uuid.uuid4().hex[:8]
                conn.execute(
                    """INSERT INTO tactics_libraries (id, phase, name, red_tactics, blue_tactics, matrix)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        new_id,
                        result["phase"],
                        result["name"],
                        json.dumps(result["red_tactics"], ensure_ascii=False),
                        json.dumps(result["blue_tactics"], ensure_ascii=False),
                        json.dumps(result["matrix"], ensure_ascii=False),
                    ),
                )
                imported += 1
            except Exception as exc:
                logger.warning("跳过战法库 %s: %s", fp.name, exc)
        conn.commit()
        if imported:
            logger.info("从 %s 自动加载 %d 个 Excel 战法库", target_dir, imported)
    except Exception as exc:
        logger.error("战法库批量提交失败, 已回滚: %s", exc, exc_info=True)
        conn.rollback()
    finally:
        conn.close()


# ============================================================
# 自动加载: 贝叶斯 CPT 表 (Excel)
# ============================================================

from backend.api.cpt import _parse_cpt_excel  # noqa: E402


def _auto_load_cpt_tables() -> None:
    """启动时自动从 Beyes_game_v2/贝叶斯CPT表 加载 CPT (仅当表为空时)."""
    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM cpt_tables").fetchone()[0]
        if count > 0:
            return

        cpt_dir = _EXTERNAL_DATA_ROOT / "贝叶斯CPT表"
        if not cpt_dir.exists():
            logger.warning("CPT表目录不存在: %s", cpt_dir)
            return

        excel_files = sorted(cpt_dir.glob("*.xlsx"))
        if not excel_files:
            return

        imported = 0
        for fp in excel_files:
            try:
                result = _parse_cpt_excel(str(fp))
                if result is None:
                    continue
                new_id = uuid.uuid4().hex[:8]
                conn.execute(
                    """INSERT INTO cpt_tables (id, from_phase, to_phase, name, associations)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        new_id,
                        result["from_phase"],
                        result["to_phase"],
                        result["name"],
                        json.dumps(result["associations"], ensure_ascii=False),
                    ),
                )
                imported += 1
            except Exception as exc:
                logger.warning("跳过 CPT %s: %s", fp.name, exc)
        conn.commit()
        if imported:
            logger.info("从 %s 自动加载 %d 个 CPT 表", cpt_dir, imported)
    except Exception as exc:
        logger.error("CPT表批量提交失败, 已回滚: %s", exc, exc_info=True)
        conn.rollback()
    finally:
        conn.close()


# ============================================================
# 执行自动加载 (仅当对应表为空时)
# ============================================================

_auto_load_excel_tactics()           # 1. 先加载战法库
_auto_populate_phase_blue_tactics()  # 2. 确保各环节共享蓝方战法已配置
_auto_load_capabilities()            # 3. 加载能力包 (仅红方战法)
_auto_load_cpt_tables()              # 4. 加载 CPT 表


@app.get("/")
def root():
    return {"message": "智能博弈模型系统 API", "version": "0.1.0", "docs": "/docs"}
