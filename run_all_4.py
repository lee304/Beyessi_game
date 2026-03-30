# -*- coding: utf-8 -*-
"""
Red vs Blue: 4 algorithms comparison
=====================================
1. Pure Nash Equilibrium Enumeration
2. Lemke-Howson Algorithm
3. Support Enumeration (exhaustive mixed NE search)
4. Minimax LP (zero-sum assumption)

Python 3.7 compatible.
"""
import numpy as np
from scipy.optimize import linprog
from itertools import combinations

# ============================================================
# Input
# ============================================================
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
ROW_NAMES = ["R1", "R2", "R3"]
COL_NAMES = ["C1", "C2", "C3"]

EPS = 1e-9

def fmt_strategy(probs, names, threshold=1e-6):
    """Format a mixed strategy as readable string."""
    parts = []
    for i, p in enumerate(probs):
        if p > threshold:
            parts.append("%s=%.4f(%.1f%%)" % (names[i], p, p * 100))
    return ", ".join(parts) if parts else "(empty)"

def validate_ne(p, q, A, B, tol=1e-5):
    """Validate that (p, q) is a Nash equilibrium of (A, B)."""
    red_payoffs = A @ q      # payoff of each red pure strategy
    blue_payoffs = B.T @ p   # payoff of each blue pure strategy
    max_red = red_payoffs.max()
    max_blue = blue_payoffs.max()
    # Every strategy in support must yield max payoff
    for i in range(len(p)):
        if p[i] > tol and red_payoffs[i] < max_red - tol:
            return False
    for j in range(len(q)):
        if q[j] > tol and blue_payoffs[j] < max_blue - tol:
            return False
    return True

print("=" * 65)
print("  RED vs BLUE  --  3x3 Bimatrix Game")
print("=" * 65)
print("\nRed payoff matrix (A_red):")
print("       C1     C2     C3")
for i in range(m):
    print("  R%d  %.2f   %.2f   %.2f" % (i+1, A_red[i,0], A_red[i,1], A_red[i,2]))
print("\nBlue payoff matrix (A_blue):")
print("       C1     C2     C3")
for i in range(m):
    print("  R%d  %.2f   %.2f   %.2f" % (i+1, A_blue[i,0], A_blue[i,1], A_blue[i,2]))

# ============================================================
# Algorithm 1: Pure Nash Equilibrium Enumeration
# ============================================================
print("\n" + "=" * 65)
print("  [1] Pure Nash Equilibrium Enumeration")
print("=" * 65)

pure_ne = []
for i in range(m):
    for j in range(n):
        # i is best response for red given blue plays j
        red_best = (A_red[i, j] >= A_red[:, j].max() - EPS)
        # j is best response for blue given red plays i
        blue_best = (A_blue[i, j] >= A_blue[i, :].max() - EPS)
        if red_best and blue_best:
            pure_ne.append((i, j))
            print("  NE: %s vs %s  |  Red=%.4f, Blue=%.4f"
                  % (ROW_NAMES[i], COL_NAMES[j], A_red[i,j], A_blue[i,j]))

if not pure_ne:
    print("  No pure strategy NE found.")
else:
    print("  Total: %d pure NE" % len(pure_ne))

# Best response table
print("\n  Best Response Table:")
for j in range(n):
    br = int(A_red[:, j].argmax())
    print("    Blue=%s -> Red best: %s (%.2f)" % (COL_NAMES[j], ROW_NAMES[br], A_red[br, j]))
for i in range(m):
    br = int(A_blue[i, :].argmax())
    print("    Red=%s  -> Blue best: %s (%.2f)" % (ROW_NAMES[i], COL_NAMES[br], A_blue[i, br]))

# ============================================================
# Algorithm 2: Lemke-Howson
# ============================================================
print("\n" + "=" * 65)
print("  [2] Lemke-Howson Algorithm")
print("=" * 65)

def lemke_howson(A, B, drop_label=0, max_pivots=10000):
    """Lemke-Howson complementary pivoting for bimatrix (A, B)."""
    mm, nn = A.shape

    # Shift to positive
    sa = max(0.0, -A.min() + 1.0) if A.min() <= 0 else 0.0
    sb = max(0.0, -B.min() + 1.0) if B.min() <= 0 else 0.0
    Ap = A + sa
    Bp = B + sb

    # Tableaux
    T1 = np.zeros((mm, mm + nn))
    T1[:, :mm] = np.eye(mm)
    T1[:, mm:] = Bp  # mm x nn

    T2 = np.zeros((nn, mm + nn))
    T2[:, :mm] = Ap.T  # nn x mm
    T2[:, mm:] = np.eye(nn)

    basis1 = list(range(mm))
    basis2 = list(range(mm, mm + nn))

    def pivot(tab, basis, entering):
        col = tab[:, entering]
        best_row = -1
        best_ratio = np.inf
        for r in range(tab.shape[0]):
            if col[r] > 1e-12:
                ratio = tab[r].sum() / col[r]
                if ratio < best_ratio:
                    best_ratio = ratio
                    best_row = r
        if best_row < 0:
            return -1
        leaving = basis[best_row]
        pv = tab[best_row, entering]
        tab[best_row] /= pv
        for r in range(tab.shape[0]):
            if r != best_row and abs(tab[r, entering]) > 1e-15:
                tab[r] -= tab[r, entering] * tab[best_row]
        basis[best_row] = entering
        return leaving

    def complement(label):
        return label + mm if label < mm else label - mm

    # Initial pivot
    if drop_label < mm:
        entering = complement(drop_label)
        leaving = pivot(T1, basis1, entering)
    else:
        entering = complement(drop_label)
        leaving = pivot(T2, basis2, entering)

    if leaving < 0:
        return None, None

    current = leaving
    for _ in range(max_pivots):
        if current == drop_label:
            break
        entering = complement(current)
        if current < mm:
            leaving = pivot(T2, basis2, entering)
        else:
            leaving = pivot(T1, basis1, entering)
        if leaving < 0:
            return None, None
        current = leaving

    # Extract solution
    row_probs = np.zeros(mm)
    col_probs = np.zeros(nn)
    for r, label in enumerate(basis1):
        if label >= mm:
            col_probs[label - mm] = T1[r].sum()
    for r, label in enumerate(basis2):
        if label < mm:
            row_probs[label] = T2[r].sum()

    rs = row_probs.sum()
    cs = col_probs.sum()
    if rs < 1e-12 or cs < 1e-12:
        return None, None
    row_probs /= rs
    col_probs /= cs

    return row_probs, col_probs

# Try all drop labels, collect distinct NE
lh_results = []
for drop in range(m + n):
    p, q = lemke_howson(A_red.copy(), A_blue.copy(), drop_label=drop)
    if p is None:
        continue
    if not validate_ne(p, q, A_red, A_blue):
        continue
    # Deduplicate
    is_dup = False
    for (ep, eq) in lh_results:
        if np.allclose(p, ep, atol=1e-5) and np.allclose(q, eq, atol=1e-5):
            is_dup = True
            break
    if not is_dup:
        lh_results.append((p, q))

print("\n  Found %d NE via Lemke-Howson (trying all %d drop labels):\n"
      % (len(lh_results), m + n))

for idx, (p, q) in enumerate(lh_results):
    rv = float(p @ A_red @ q)
    bv = float(p @ A_blue @ q)
    p_support = sum(1 for x in p if x > 1e-6)
    q_support = sum(1 for x in q if x > 1e-6)
    eq_type = "Pure" if (p_support == 1 and q_support == 1) else "Mixed(red=%d,blue=%d)" % (p_support, q_support)

    print("  NE #%d [%s]" % (idx + 1, eq_type))
    print("    Red:  %s" % fmt_strategy(p, ROW_NAMES))
    print("    Blue: %s" % fmt_strategy(q, COL_NAMES))
    print("    Payoffs: Red=%.6f, Blue=%.6f" % (rv, bv))
    # Verification
    rp = A_red @ q
    bp = A_blue.T @ p
    print("    Verify red payoffs:  %s" % ", ".join("%s=%.4f" % (ROW_NAMES[i], rp[i]) for i in range(m)))
    print("    Verify blue payoffs: %s" % ", ".join("%s=%.4f" % (COL_NAMES[j], bp[j]) for j in range(n)))
    print()

# ============================================================
# Algorithm 3: Support Enumeration (exhaustive)
# ============================================================
print("=" * 65)
print("  [3] Support Enumeration (all mixed NE)")
print("=" * 65)

se_results = []

for sr_size in range(1, m + 1):
    for sc_size in range(1, n + 1):
        for sr in combinations(range(m), sr_size):
            for sc in combinations(range(n), sc_size):
                sr = list(sr)
                sc = list(sc)

                # Solve for q: red indifferent on sr
                A_sub = A_red[np.ix_(sr, sc)]
                if sr_size == 1:
                    q_sc = np.ones(sc_size) / sc_size if sc_size > 1 else np.array([1.0])
                else:
                    M = np.zeros((sr_size, sc_size))
                    b_vec = np.zeros(sr_size)
                    for k in range(sr_size - 1):
                        M[k, :] = A_sub[0, :] - A_sub[k + 1, :]
                    M[sr_size - 1, :] = 1.0
                    b_vec[sr_size - 1] = 1.0
                    try:
                        q_sc, res, rank, sv = np.linalg.lstsq(M, b_vec, rcond=None)
                    except np.linalg.LinAlgError:
                        continue
                    if np.linalg.norm(M @ q_sc - b_vec) > 1e-6:
                        continue

                if np.any(q_sc < -1e-8) or abs(q_sc.sum() - 1.0) > 1e-6:
                    continue
                q_sc = np.maximum(q_sc, 0.0)
                q_sc /= q_sc.sum()

                # Solve for p: blue indifferent on sc
                B_sub = A_blue[np.ix_(sr, sc)]
                if sc_size == 1:
                    p_sr = np.ones(sr_size) / sr_size if sr_size > 1 else np.array([1.0])
                else:
                    M2 = np.zeros((sc_size, sr_size))
                    b2 = np.zeros(sc_size)
                    for k in range(sc_size - 1):
                        M2[k, :] = B_sub[:, 0] - B_sub[:, k + 1]
                    M2[sc_size - 1, :] = 1.0
                    b2[sc_size - 1] = 1.0
                    try:
                        p_sr, res2, rank2, sv2 = np.linalg.lstsq(M2, b2, rcond=None)
                    except np.linalg.LinAlgError:
                        continue
                    if np.linalg.norm(M2 @ p_sr - b2) > 1e-6:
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

                # Verify NE conditions
                red_payoffs = A_red @ q_full
                blue_payoffs = A_blue.T @ p_full
                max_red_sr = max(red_payoffs[i] for i in sr)
                max_blue_sc = max(blue_payoffs[j] for j in sc)

                valid = True
                for i in sr:
                    if abs(red_payoffs[i] - max_red_sr) > 1e-5:
                        valid = False; break
                if not valid: continue
                for j in sc:
                    if abs(blue_payoffs[j] - max_blue_sc) > 1e-5:
                        valid = False; break
                if not valid: continue
                for i in range(m):
                    if i not in sr and red_payoffs[i] > max_red_sr + 1e-5:
                        valid = False; break
                if not valid: continue
                for j in range(n):
                    if j not in sc and blue_payoffs[j] > max_blue_sc + 1e-5:
                        valid = False; break
                if not valid: continue

                # Deduplicate
                is_dup = False
                for (ep, eq) in se_results:
                    if np.allclose(p_full, ep, atol=1e-5) and np.allclose(q_full, eq, atol=1e-5):
                        is_dup = True; break
                if not is_dup:
                    se_results.append((p_full, q_full))

print("\n  Found %d NE via Support Enumeration:\n" % len(se_results))

for idx, (p, q) in enumerate(se_results):
    rv = float(p @ A_red @ q)
    bv = float(p @ A_blue @ q)
    p_support = sum(1 for x in p if x > 1e-6)
    q_support = sum(1 for x in q if x > 1e-6)
    eq_type = "Pure" if (p_support == 1 and q_support == 1) else "Mixed(red=%d,blue=%d)" % (p_support, q_support)

    print("  NE #%d [%s]" % (idx + 1, eq_type))
    print("    Red:  %s" % fmt_strategy(p, ROW_NAMES))
    print("    Blue: %s" % fmt_strategy(q, COL_NAMES))
    print("    Payoffs: Red=%.6f, Blue=%.6f" % (rv, bv))
    rp = A_red @ q
    bp = A_blue.T @ p
    print("    Verify red payoffs:  %s" % ", ".join("%s=%.4f" % (ROW_NAMES[i], rp[i]) for i in range(m)))
    print("    Verify blue payoffs: %s" % ", ".join("%s=%.4f" % (COL_NAMES[j], bp[j]) for j in range(n)))
    print()

# ============================================================
# Algorithm 4: Minimax LP (zero-sum assumption)
# ============================================================
print("=" * 65)
print("  [4] Minimax LP (zero-sum: blue payoff = -red payoff)")
print("=" * 65)

# Row player (red) maximizer
c_row = np.zeros(m + 1); c_row[m] = -1.0
A_ub_row = np.zeros((n, m + 1))
A_ub_row[:, :m] = -A_red.T
A_ub_row[:, m] = 1.0
b_ub_row = np.zeros(n)
A_eq_row = np.zeros((1, m + 1)); A_eq_row[0, :m] = 1.0
b_eq_row = np.array([1.0])
bounds_row = [(0, None)] * m + [(None, None)]

res_row = linprog(c_row, A_ub=A_ub_row, b_ub=b_ub_row,
                  A_eq=A_eq_row, b_eq=b_eq_row, bounds=bounds_row, method='highs')

# Col player (blue) minimizer
c_col = np.zeros(n + 1); c_col[n] = 1.0
A_ub_col = np.zeros((m, n + 1))
A_ub_col[:, :n] = A_red
A_ub_col[:, n] = -1.0
b_ub_col = np.zeros(m)
A_eq_col = np.zeros((1, n + 1)); A_eq_col[0, :n] = 1.0
b_eq_col = np.array([1.0])
bounds_col = [(0, None)] * n + [(None, None)]

res_col = linprog(c_col, A_ub=A_ub_col, b_ub=b_ub_col,
                  A_eq=A_eq_col, b_eq=b_eq_col, bounds=bounds_col, method='highs')

if res_row.success and res_col.success:
    p_mm = np.where(np.abs(res_row.x[:m]) < 1e-10, 0, res_row.x[:m])
    q_mm = np.where(np.abs(res_col.x[:n]) < 1e-10, 0, res_col.x[:n])
    game_val = res_row.x[m]

    print("\n  Game Value = %.6f" % game_val)
    print("  Red strategy:  %s" % fmt_strategy(p_mm, ROW_NAMES))
    print("  Blue strategy: %s" % fmt_strategy(q_mm, COL_NAMES))
    print("  (Note: assumes blue payoff = -red payoff, i.e. pure adversarial)")
else:
    print("  LP solver failed.")

# ============================================================
# Summary comparison
# ============================================================
print("\n" + "=" * 65)
print("  SUMMARY COMPARISON")
print("=" * 65)
print("")
print("  Algorithm                  Red Strategy         Blue Strategy        Red Pay  Blue Pay")
print("  %-27s" % "1. Pure Nash Enumeration", end="")
if pure_ne:
    i, j = pure_ne[0]
    print("%-21s%-21s%.4f   %.4f" % (ROW_NAMES[i]+"=100%", COL_NAMES[j]+"=100%", A_red[i,j], A_blue[i,j]))
else:
    print("(none)")

print("  %-27s" % "2. Lemke-Howson", end="")
if lh_results:
    p, q = lh_results[0]
    print("%-21s%-21s%.4f   %.4f" % (fmt_strategy(p, ROW_NAMES), fmt_strategy(q, COL_NAMES),
                                       float(p @ A_red @ q), float(p @ A_blue @ q)))

print("  %-27s" % "3. Support Enumeration", end="")
if se_results:
    p, q = se_results[0]
    print("%-21s%-21s%.4f   %.4f" % (fmt_strategy(p, ROW_NAMES), fmt_strategy(q, COL_NAMES),
                                       float(p @ A_red @ q), float(p @ A_blue @ q)))

print("  %-27s" % "4. Minimax LP (zero-sum)", end="")
if res_row.success:
    print("%-21s%-21s%.4f   (zero-sum)" % (fmt_strategy(p_mm, ROW_NAMES), fmt_strategy(q_mm, COL_NAMES), game_val))

print("")
