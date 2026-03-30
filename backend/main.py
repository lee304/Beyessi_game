"""FastAPI 应用入口."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.router import api_router

# 导入所有分类模块以触发 @AlgorithmRegistry.register 装饰器
# C1: 静态+非合作+完全信息
from backend.categories.c1_static_noncoop_complete import (  # noqa: F401
    pure_nash, lemke_howson, minimax_lp, correlated_eq,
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/")
def root():
    return {"message": "智能博弈模型系统 API", "version": "0.1.0", "docs": "/docs"}
