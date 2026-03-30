# -*- coding: utf-8 -*-
"""Nash equilibrium solver for the red/blue game."""
import numpy as np
from itertools import combinations

A_red = np.array([
    [0.65, 0.48, 0.81],
    [0.42, 0.71, 0.64],
    [0.39, 0.76, 0.61],
])
A_blue = np.array([
    [0.42, 0.63, 0.51],
    [0.61, 0.53, 0.43],
    [0.59, 0.64, 0.34],
])
m, n = A_red.shape

# ============================================================
# 1. Pure Strategy Nash Equilibria
# ============================================================
print("=" * 60)
print("[1] Pure Strategy Nash Equilibria")
print("=" * 60)

pure_count = 0
for i in range(m):
    for j in range(n):
        red_br = (A_red[i, j] >= A_red[:, j].max() - 1e-9)
        blue_br = (A_blue[i, j] >= A_blue[i, :].max() - 1e-9)
        if red_br and blue_br:
            pure_count += 1
            print("  NE #%d: Red=R%d, Blue=C%d | Red=%.4f, Blue=%.4f"
                  % (pure_count, i+1, j+1, A_red[i,j], A_blue[i,j]))

if pure_count == 0:
    print("  No pure strategy NE found.")

# ============================================================
# 2. Support Enumeration (complete search)
# ============================================================
print("\n" + "=" * 60)
print("[2] Support Enumeration - All Nash Equilibria")
print("=" * 60)

all_ne = []

for sr_size in range(1, m + 1):
    for sc_size in range(1, n + 1):
        for sr in combinations(range(m), sr_size):
            for sc in combinations(range(n), sc_size):
                sr = list(sr)
                sc = list(sc)

                # Solve for q (blue mix on sc) making red indifferent on sr
                A_sub = A_red[np.ix_(sr, sc)]

                if sr_size == 1:
                    if sc_size == 1:
                        q_sc = np.array([1.0])
                    else:
                        q_sc = np.ones(sc_size) / sc_size
                elif sr_size <= sc_size:
                    # indifference eqs + sum = 1
                    num_eq = sr_size
                    M = np.zeros((num_eq, sc_size))
                    b_vec = np.zeros(num_eq)
                    for k in range(sr_size - 1):
                        M[k, :] = A_sub[0, :] - A_sub[k + 1, :]
                    M[sr_size - 1, :] = 1.0
                    b_vec[sr_size - 1] = 1.0
                    try:
                        q_sc = np.linalg.lstsq(M, b_vec, rcond=None)[0]
                    except np.linalg.LinAlgError:
                        continue
                else:
                    # overdetermined
                    num_eq = sr_size
                    M = np.zeros((num_eq, sc_size))
                    b_vec = np.zeros(num_eq)
                    for k in range(sr_size - 1):
                        M[k, :] = A_sub[0, :] - A_sub[k + 1, :]
                    M[sr_size - 1, :] = 1.0
                    b_vec[sr_size - 1] = 1.0
                    try:
                        q_sc, residuals, rank, sv = np.linalg.lstsq(M, b_vec, rcond=None)
                    except np.linalg.LinAlgError:
                        continue
                    # Check residual
                    if np.linalg.norm(M @ q_sc - b_vec) > 1e-6:
                        continue

                if np.any(q_sc < -1e-8) or abs(q_sc.sum() - 1.0) > 1e-6:
                    continue
                q_sc = np.maximum(q_sc, 0.0)
                q_sc /= q_sc.sum()

                # Solve for p (red mix on sr) making blue indifferent on sc
                B_sub = A_blue[np.ix_(sr, sc)]

                if sc_size == 1:
                    if sr_size == 1:
                        p_sr = np.array([1.0])
                    else:
                        p_sr = np.ones(sr_size) / sr_size
                elif sc_size <= sr_size:
                    num_eq2 = sc_size
                    M2 = np.zeros((num_eq2, sr_size))
                    b_vec2 = np.zeros(num_eq2)
                    for k in range(sc_size - 1):
                        M2[k, :] = B_sub[:, 0] - B_sub[:, k + 1]
                    M2[sc_size - 1, :] = 1.0
                    b_vec2[sc_size - 1] = 1.0
                    try:
                        p_sr = np.linalg.lstsq(M2, b_vec2, rcond=None)[0]
                    except np.linalg.LinAlgError:
                        continue
                else:
                    num_eq2 = sc_size
                    M2 = np.zeros((num_eq2, sr_size))
                    b_vec2 = np.zeros(num_eq2)
                    for k in range(sc_size - 1):
                        M2[k, :] = B_sub[:, 0] - B_sub[:, k + 1]
                    M2[sc_size - 1, :] = 1.0
                    b_vec2[sc_size - 1] = 1.0
                    try:
                        p_sr, residuals2, rank2, sv2 = np.linalg.lstsq(M2, b_vec2, rcond=None)
                    except np.linalg.LinAlgError:
                        continue
                    if np.linalg.norm(M2 @ p_sr - b_vec2) > 1e-6:
                        continue

                if np.any(p_sr < -1e-8) or abs(p_sr.sum() - 1.0) > 1e-6:
                    continue
                p_sr = np.maximum(p_sr, 0.0)
                p_sr /= p_sr.sum()

                # Build full strategies
                p_full = np.zeros(m)
                q_full = np.zeros(n)
                p_full[sr] = p_sr
                q_full[sc] = q_sc

                # Verify: best response conditions
                red_payoffs = A_red @ q_full
                blue_payoffs = A_blue.T @ p_full

                max_red_sr = max(red_payoffs[i] for i in sr)
                max_blue_sc = max(blue_payoffs[j] for j in sc)

                valid = True
                # Indifference within support
                for i in sr:
                    if abs(red_payoffs[i] - max_red_sr) > 1e-5:
                        valid = False
                        break
                if not valid:
                    continue
                for j in sc:
                    if abs(blue_payoffs[j] - max_blue_sc) > 1e-5:
                        valid = False
                        break
                if not valid:
                    continue

                # No outside strategy strictly better
                for i in range(m):
                    if i not in sr and red_payoffs[i] > max_red_sr + 1e-5:
                        valid = False
                        break
                if not valid:
                    continue
                for j in range(n):
                    if j not in sc and blue_payoffs[j] > max_blue_sc + 1e-5:
                        valid = False
                        break
                if not valid:
                    continue

                # Deduplicate
                is_dup = False
                for (ep, eq, _, _) in all_ne:
                    if np.allclose(p_full, ep, atol=1e-5) and np.allclose(q_full, eq, atol=1e-5):
                        is_dup = True
                        break
                if not is_dup:
                    rv = float(p_full @ A_red @ q_full)
                    bv = float(p_full @ A_blue @ q_full)
                    all_ne.append((p_full, q_full, rv, bv))

print("\n  Found %d Nash Equilibri%s:\n" % (len(all_ne), "um" if len(all_ne) == 1 else "a"))
for idx, (p, q, rv, bv) in enumerate(all_ne):
    print("  --- NE #%d ---" % (idx + 1))

    p_support = sum(1 for x in p if x > 1e-6)
    q_support = sum(1 for x in q if x > 1e-6)
    if p_support == 1 and q_support == 1:
        eq_type = "Pure Strategy"
    else:
        eq_type = "Mixed Strategy (support: red=%d, blue=%d)" % (p_support, q_support)
    print("  Type: %s" % eq_type)

    print("  Red strategy:")
    for i in range(m):
        if p[i] > 1e-6:
            print("    R%d: %.6f (%.2f%%)" % (i+1, p[i], p[i]*100))
    print("  Blue strategy:")
    for j in range(n):
        if q[j] > 1e-6:
            print("    C%d: %.6f (%.2f%%)" % (j+1, q[j], q[j]*100))
    print("  Expected payoffs: Red=%.6f, Blue=%.6f" % (rv, bv))

    # Verification details
    red_payoffs = A_red @ q
    blue_payoffs = A_blue.T @ p
    print("  Verification:")
    print("    Red payoff per strategy:  R1=%.4f R2=%.4f R3=%.4f" % tuple(red_payoffs))
    print("    Blue payoff per strategy: C1=%.4f C2=%.4f C3=%.4f" % tuple(blue_payoffs))
    print()

# ============================================================
# 3. Best Response Analysis
# ============================================================
print("=" * 60)
print("[3] Best Response Analysis (full matrix)")
print("=" * 60)
print("\nRed payoff matrix:")
print("        C1     C2     C3")
for i in range(m):
    print("  R%d  %.2f   %.2f   %.2f" % (i+1, A_red[i,0], A_red[i,1], A_red[i,2]))

print("\nBlue payoff matrix:")
print("        C1     C2     C3")
for i in range(m):
    print("  R%d  %.2f   %.2f   %.2f" % (i+1, A_blue[i,0], A_blue[i,1], A_blue[i,2]))

print("\nBest responses:")
print("  Blue plays C1 -> Red best: R%d (%.2f)" % (A_red[:,0].argmax()+1, A_red[:,0].max()))
print("  Blue plays C2 -> Red best: R%d (%.2f)" % (A_red[:,1].argmax()+1, A_red[:,1].max()))
print("  Blue plays C3 -> Red best: R%d (%.2f)" % (A_red[:,2].argmax()+1, A_red[:,2].max()))
print("  Red plays R1 -> Blue best: C%d (%.2f)" % (A_blue[0,:].argmax()+1, A_blue[0,:].max()))
print("  Red plays R2 -> Blue best: C%d (%.2f)" % (A_blue[1,:].argmax()+1, A_blue[1,:].max()))
print("  Red plays R3 -> Blue best: C%d (%.2f)" % (A_blue[2,:].argmax()+1, A_blue[2,:].max()))
