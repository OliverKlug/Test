"""
Austria WC2026 — Opponent-Adjusted Poisson Betting Model
PhD-level Sports Data Science pipeline.
All analytical decisions are justified inline.
"""

import os
import warnings
import numpy as np
import pandas as pd
from scipy.stats import poisson

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*SettingWithCopyWarning.*")

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

DATA_DIR = "/home/ubuntu/.cursor/projects/workspace/uploads"
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# (filename, competition_label, weight)
DATA_FILES = [
    (
        "international-wc-qualification-europe-matches-2026-to-2026-stats_0953.csv",
        "WCQ_Europe",
        1.00,
    ),
    (
        "international-world-cup-matches-2026-to-2026-stats_f539.csv",
        "World_Cup_2026",
        1.00,
    ),
    (
        "international-international-friendlies-matches-2026-to-2026-stats_105c.csv",
        "Friendly_2026",
        0.65,
    ),
    (
        "international-international-friendlies-matches-2022-to-2022-stats_8edc.csv",
        "Friendly_2022",
        0.50,
    ),
    (
        "international-uefa-nations-league-matches-2026-to-2027-stats_47cd.csv",
        "NL_2026",
        0.90,
    ),
]

AUSTRIA = "Austria"
WC_OPPONENTS = ["Jordan", "Argentina", "Algeria"]
N_SIMULATIONS = 200_000
SHRINKAGE_K = 6          # Dixon-Coles shrinkage constant
SPLIT_SHRINKAGE_K = 4    # split-level shrinkage constant
N_ITERATIONS = 10        # rating iterations
SHARP_MARGIN = 0.045     # 4.5% sharp-book overround

# ---------------------------------------------------------------------------
# UTILITIES
# ---------------------------------------------------------------------------

def weighted_mean(values, weights):
    """Weighted mean, ignoring NaN rows."""
    mask = ~(np.isnan(values) | np.isnan(weights))
    if mask.sum() == 0:
        return np.nan
    v, w = np.array(values)[mask], np.array(weights)[mask]
    return np.dot(v, w) / w.sum()


def section(title):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


def subsection(title):
    print(f"\n--- {title} ---")


# ---------------------------------------------------------------------------
# STEP 1 — INGEST AND NORMALIZE
# ---------------------------------------------------------------------------

section("STEP 1: INGEST AND NORMALIZE")

raw_frames = []
load_audit = []

NUMERIC_COLS = [
    "home_team_goal_count", "away_team_goal_count", "total_goal_count",
    "total_goals_at_half_time", "home_team_goal_count_half_time",
    "away_team_goal_count_half_time", "home_team_corner_count",
    "away_team_corner_count", "home_team_yellow_cards", "home_team_red_cards",
    "away_team_yellow_cards", "away_team_red_cards", "home_team_first_half_cards",
    "home_team_second_half_cards", "away_team_first_half_cards",
    "away_team_second_half_cards", "home_team_shots", "away_team_shots",
    "home_team_shots_on_target", "away_team_shots_on_target",
    "home_team_shots_off_target", "away_team_shots_off_target",
    "home_team_fouls", "away_team_fouls", "home_team_possession",
    "away_team_possession", "Home Team Pre-Match xG", "Away Team Pre-Match xG",
    "team_a_xg", "team_b_xg",
    "average_goals_per_match_pre_match", "btts_percentage_pre_match",
    "over_15_percentage_pre_match", "over_25_percentage_pre_match",
    "over_35_percentage_pre_match", "over_45_percentage_pre_match",
    "odds_ft_home_team_win", "odds_ft_draw", "odds_ft_away_team_win",
    "odds_ft_over15", "odds_ft_over25", "odds_ft_over35", "odds_ft_over45",
    "odds_btts_yes", "odds_btts_no",
    "Pre-Match PPG (Home)", "Pre-Match PPG (Away)", "home_ppg", "away_ppg",
]

for fname, comp_label, weight in DATA_FILES:
    fpath = os.path.join(DATA_DIR, fname)
    df = pd.read_csv(fpath, low_memory=False)
    n_raw = len(df)

    # Coerce numeric columns; replace sentinel -1 with NaN
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            df.loc[df[col] == -1, col] = np.nan

    df["competition"] = comp_label
    df["comp_weight"] = weight
    load_audit.append({"file": fname[:55], "comp": comp_label, "weight": weight,
                       "rows_raw": n_raw})
    raw_frames.append(df)
    print(f"  Loaded {n_raw:4d} rows  [{comp_label}]  weight={weight}")

raw = pd.concat(raw_frames, ignore_index=True)
print(f"\n  Total raw rows: {len(raw)}")

# ---- status filter --------------------------------------------------------
n_before_filter = len(raw)
raw_complete = raw[raw["status"] == "complete"].copy()
n_excluded = n_before_filter - len(raw_complete)
print(f"  After status=='complete' filter: {len(raw_complete)} rows "
      f"({n_excluded} excluded)")

# Assert no WC future rows sneaked through
wc_complete = raw_complete[raw_complete["competition"] == "World_Cup_2026"]
assert len(wc_complete) == 0, "WC future rows present after status filter!"
print(f"  WC future rows in complete set: {len(wc_complete)} — ASSERTION PASSED")

# ---- Reshape to team-centric long format ---------------------------------
subsection("Reshaping to team-centric long format")

def reshape_to_long(df):
    """
    For each match row produce TWO team-centric rows: one for home, one for away.
    All field assignments honour the venue so Austria is never incorrectly flagged
    as home when playing away.
    """
    home_rows = pd.DataFrame({
        "team":             df["home_team_name"].values,
        "opponent":         df["away_team_name"].values,
        "venue":            "home",
        "competition":      df["competition"].values,
        "comp_weight":      df["comp_weight"].values,
        "date_GMT":         df["date_GMT"].values,
        "goals_for":        df["home_team_goal_count"].values,
        "goals_against":    df["away_team_goal_count"].values,
        "xg_for":           df["team_a_xg"].values,          # home = team_a
        "xg_against":       df["team_b_xg"].values,
        "shots_for":        df["home_team_shots"].values,
        "shots_against":    df["away_team_shots"].values,
        "sot_for":          df["home_team_shots_on_target"].values,
        "sot_against":      df["away_team_shots_on_target"].values,
        "possession":       df["home_team_possession"].values,
        "odds_win":         df["odds_ft_home_team_win"].values,
        "odds_draw":        df["odds_ft_draw"].values,
        "odds_loss":        df["odds_ft_away_team_win"].values,
    })

    away_rows = pd.DataFrame({
        "team":             df["away_team_name"].values,
        "opponent":         df["home_team_name"].values,
        "venue":            "away",
        "competition":      df["competition"].values,
        "comp_weight":      df["comp_weight"].values,
        "date_GMT":         df["date_GMT"].values,
        "goals_for":        df["away_team_goal_count"].values,
        "goals_against":    df["home_team_goal_count"].values,
        "xg_for":           df["team_b_xg"].values,          # away = team_b
        "xg_against":       df["team_a_xg"].values,
        "shots_for":        df["away_team_shots"].values,
        "shots_against":    df["home_team_shots"].values,
        "sot_for":          df["away_team_shots_on_target"].values,
        "sot_against":      df["home_team_shots_on_target"].values,
        "possession":       df["away_team_possession"].values,
        "odds_win":         df["odds_ft_away_team_win"].values,   # reversed perspective
        "odds_draw":        df["odds_ft_draw"].values,
        "odds_loss":        df["odds_ft_home_team_win"].values,
    })

    return pd.concat([home_rows, away_rows], ignore_index=True)


long_df = reshape_to_long(raw_complete)
print(f"  Long format rows: {len(long_df)} (= {len(raw_complete)} matches × 2)")

# Derive result
long_df["result"] = np.where(
    long_df["goals_for"] > long_df["goals_against"], "W",
    np.where(long_df["goals_for"] < long_df["goals_against"], "L", "D")
)

# ---- Verify Austria string -----------------------------------------------
austria_teams = long_df[long_df["team"].str.contains("ustri", na=False)]["team"].unique()
print(f"\n  Austria string check → found: {list(austria_teams)}")
assert AUSTRIA in austria_teams, f"'{AUSTRIA}' not found! Check team name."

# ---- Austria slice -------------------------------------------------------
aut = long_df[long_df["team"] == AUSTRIA].copy()
print(f"\n  Austria rows: {len(aut)}")
print(f"\n  Null count summary for Austria slice:")
null_counts = aut[["goals_for","goals_against","xg_for","xg_against",
                    "shots_for","shots_against","sot_for","sot_against",
                    "possession","odds_win","odds_draw","odds_loss"]].isnull().sum()
print(null_counts.to_string())

# ---- Flag blowout matches ------------------------------------------------
blowouts = long_df[long_df["goals_for"] > 8]
if len(blowouts):
    print(f"\n  ⚠  BLOWOUT FLAG (goals_for > 8):")
    print(blowouts[["team","opponent","competition","goals_for","goals_against"]].to_string(index=False))

# ---------------------------------------------------------------------------
# STEP 2 — FEATURE ENGINEERING
# ---------------------------------------------------------------------------

section("STEP 2: FEATURE ENGINEERING (Austria Slice)")

# Detect zero-xG complete friendly rows (known data quality issue)
# Criterion: xg_for == 0.0 AND shots_for > 3 for a complete match
aut_xg_suspect = (aut["xg_for"] == 0.0) & (aut["shots_for"] > 3)
n_suspect = aut_xg_suspect.sum()
print(f"  Suspect zero-xG rows (xg==0 AND shots>3): {n_suspect}")
aut.loc[aut_xg_suspect, "xg_for"] = np.nan
aut.loc[aut_xg_suspect, "xg_against"] = np.nan

# Per-match features
aut["finishing_overperf"] = aut["goals_for"] - aut["xg_for"]
aut["defensive_overperf"] = aut["xg_against"] - aut["goals_against"]
aut["shot_accuracy"] = aut["sot_for"] / aut["shots_for"]
aut["conversion_rate"] = aut["goals_for"] / aut["shots_for"]
aut["xg_per_shot"] = aut["xg_for"] / aut["shots_for"]

# No-vig probabilities (Shin/inverse-odds normalisation)
def no_vig_probs(row):
    w, d, l = row["odds_win"], row["odds_draw"], row["odds_loss"]
    if pd.isna(w) or pd.isna(d) or pd.isna(l) or w <= 0 or d <= 0 or l <= 0:
        return pd.Series([np.nan, np.nan, np.nan],
                         index=["nv_win","nv_draw","nv_loss"])
    pw, pd_, pl = 1/w, 1/d, 1/l
    total = pw + pd_ + pl
    return pd.Series([pw/total, pd_/total, pl/total],
                     index=["nv_win","nv_draw","nv_loss"])

probs = aut.apply(no_vig_probs, axis=1)
aut = pd.concat([aut, probs], axis=1)

# Opponent implied strength = P(Austria loses) = opponent's implied win prob
aut["opponent_implied_strength"] = aut["nv_loss"]

# Opponent tier
def tier(p):
    if pd.isna(p):
        return np.nan
    if p < 0.20:
        return "weak"
    elif p <= 0.35:
        return "mid"
    else:
        return "strong"

aut["opponent_tier"] = aut["opponent_implied_strength"].apply(tier)

print("\n  Austria feature engineering complete.")
print(f"  Tier distribution:\n{aut['opponent_tier'].value_counts().to_string()}")

# Apply same xG quality flag to full long dataset for Dixon-Coles step
long_df_xg_suspect = (long_df["xg_for"] == 0.0) & (long_df["shots_for"] > 3)
n_global_suspect = long_df_xg_suspect.sum()
print(f"\n  Global suspect zero-xG rows flagged: {n_global_suspect}")
long_df.loc[long_df_xg_suspect, "xg_for"] = np.nan
long_df.loc[long_df_xg_suspect, "xg_against"] = np.nan

# ---------------------------------------------------------------------------
# STEP 3 — SUSTAINABILITY DIAGNOSTICS
# ---------------------------------------------------------------------------

section("STEP 3: SUSTAINABILITY DIAGNOSTICS")

# Valid xG rows: xg_for > 0 AND xg_against > 0
aut_xg_valid = aut[(aut["xg_for"].notna()) & (aut["xg_for"] > 0) &
                   (aut["xg_against"].notna()) & (aut["xg_against"] > 0)].copy()
print(f"  Austria matches with valid xG: {len(aut_xg_valid)} / {len(aut)}")

if len(aut_xg_valid) == 0:
    print("  ERROR: No valid xG rows for Austria — skipping diagnostics.")
else:
    total_gf  = aut_xg_valid["goals_for"].sum()
    total_xgf = aut_xg_valid["xg_for"].sum()
    total_ga  = aut_xg_valid["goals_against"].sum()
    total_xga = aut_xg_valid["xg_against"].sum()

    # Finishing Z-score
    f_overperf = total_gf - total_xgf
    f_sigma    = np.sqrt(total_xgf)
    f_z        = f_overperf / f_sigma if f_sigma > 0 else np.nan

    # Defensive Z-score
    d_overperf = total_xga - total_ga
    d_sigma    = np.sqrt(total_xga)
    d_z        = d_overperf / d_sigma if d_sigma > 0 else np.nan

    def classify_z(z):
        if pd.isna(z):
            return "N/A"
        az = abs(z)
        if az < 1.0:
            return "Sustainable"
        elif az <= 2.0:
            return "Partially sustainable"
        else:
            return "Unsustainable"

    # Weak-opponent concentration
    weak_rows = aut_xg_valid[aut_xg_valid["opponent_tier"] == "weak"]
    weak_gf_share  = weak_rows["goals_for"].sum() / total_gf if total_gf > 0 else np.nan
    weak_xgf_share = weak_rows["xg_for"].sum() / total_xgf if total_xgf > 0 else np.nan

    diag_data = {
        "Metric": [
            "Total goals_for (valid xG matches)",
            "Total xg_for",
            "Total goals_against",
            "Total xg_against",
            "Finishing overperformance (G-xG)",
            "Finishing Z-score",
            "Finishing classification",
            "Defensive overperformance (xGA-GA)",
            "Defensive Z-score",
            "Defensive classification",
            "Weak-opp share of goals_for",
            "Weak-opp share of xg_for",
        ],
        "Value": [
            f"{total_gf:.1f}",
            f"{total_xgf:.2f}",
            f"{total_ga:.1f}",
            f"{total_xga:.2f}",
            f"{f_overperf:+.2f}",
            f"{f_z:+.3f}" if not pd.isna(f_z) else "N/A",
            classify_z(f_z),
            f"{d_overperf:+.2f}",
            f"{d_z:+.3f}" if not pd.isna(d_z) else "N/A",
            classify_z(d_z),
            f"{weak_gf_share:.1%}" if not pd.isna(weak_gf_share) else "N/A",
            f"{weak_xgf_share:.1%}" if not pd.isna(weak_xgf_share) else "N/A",
        ]
    }
    diag_df = pd.DataFrame(diag_data)
    print(diag_df.to_string(index=False))

# ---------------------------------------------------------------------------
# STEP 4 — OPPONENT-ADJUSTED TEAM RATINGS (DIXON-COLES STYLE)
# ---------------------------------------------------------------------------

section("STEP 4: OPPONENT-ADJUSTED TEAM RATINGS (Dixon-Coles iterative)")

subsection("Building blended scoring variable")

# Blended = 0.70 * xg_for + 0.30 * goals_for
# For rows where xg_for is NaN or 0.0 for completed matches → goals_for only (weight 1.0 rescaled)
long_df["xg_available"] = (long_df["xg_for"].notna()) & (long_df["xg_for"] > 0)
long_df["blended"] = np.where(
    long_df["xg_available"],
    0.70 * long_df["xg_for"] + 0.30 * long_df["goals_for"],
    long_df["goals_for"]           # goals-only blend for xG-missing rows
)

# Global weighted baseline
mu = weighted_mean(long_df["blended"].values, long_df["comp_weight"].values)
print(f"  Global weighted baseline mu = {mu:.4f}")

# Build index structures for fast iteration
teams = sorted(long_df["team"].unique())
team_idx = {t: i for i, t in enumerate(teams)}
n_teams = len(teams)

# Pre-index opponent lookup
long_df["team_idx"] = long_df["team"].map(team_idx)
long_df["opp_idx"] = long_df["opponent"].map(team_idx)

# Arrays for iteration
attack = np.ones(n_teams)
defence = np.ones(n_teams)

# For weighted iteration we need arrays
blended_arr = long_df["blended"].values
weight_arr  = long_df["comp_weight"].values
team_arr    = long_df["team_idx"].values
opp_arr     = long_df["opp_idx"].values
xg_avail    = long_df["xg_available"].values

# Weighted mean helper (array version)
def w_mean_array(values, weights):
    mask = ~np.isnan(values)
    if mask.sum() == 0:
        return 1.0   # no data → shrink to global mean
    return float(np.dot(values[mask], weights[mask]) / weights[mask].sum())


subsection(f"Running {N_ITERATIONS} iterations")

# Ratio clipping: prevents blowout matches (e.g., 10-0 vs San Marino) from
# creating unbounded ratios that cause the iterative algorithm to diverge.
# Clip at [0.05, 15] is a defensible range covering realistic team strength spreads.
RATIO_CLIP_LO, RATIO_CLIP_HI = 0.05, 15.0
# Dampening: blend 70% new estimate with 30% old to smooth oscillations.
DAMPING = 0.70

for iteration in range(N_ITERATIONS):
    new_attack  = attack.copy()
    new_defence = defence.copy()

    # Pre-compute team weight sums (needed for normalisation, constant across iterations)
    all_weights = np.array([weight_arr[team_arr == i].sum() for i in range(n_teams)])
    all_weights_safe = np.where(all_weights == 0, 1e-9, all_weights)

    # Attack update: for each team i, weighted mean of blended_for_i / (mu * defence_j)
    for i in range(n_teams):
        mask_i = team_arr == i
        if mask_i.sum() == 0:
            continue
        opp_def = defence[opp_arr[mask_i]]
        # Clip defence denominator away from zero before dividing
        opp_def_safe = np.where(opp_def > 0, opp_def, 1e-3)
        ratio = np.clip(blended_arr[mask_i] / (mu * opp_def_safe),
                        RATIO_CLIP_LO, RATIO_CLIP_HI)
        raw_est = w_mean_array(ratio, weight_arr[mask_i])
        new_attack[i] = DAMPING * raw_est + (1 - DAMPING) * attack[i]

    # Normalize attack to weighted mean = 1
    wa_mean = np.dot(new_attack, all_weights_safe) / all_weights_safe.sum()
    new_attack /= wa_mean

    # Defence update: for each team i, weighted mean of blended_against_i / (mu * attack_j)
    for i in range(n_teams):
        mask_opp = opp_arr == i
        if mask_opp.sum() == 0:
            continue
        atk_j = new_attack[team_arr[mask_opp]]
        atk_j_safe = np.where(atk_j > 0, atk_j, 1e-3)
        ratio = np.clip(blended_arr[mask_opp] / (mu * atk_j_safe),
                        RATIO_CLIP_LO, RATIO_CLIP_HI)
        raw_est = w_mean_array(ratio, weight_arr[mask_opp])
        new_defence[i] = DAMPING * raw_est + (1 - DAMPING) * defence[i]

    # Normalize defence
    wd_mean = np.dot(new_defence, all_weights_safe) / all_weights_safe.sum()
    new_defence /= wd_mean

    delta = np.max(np.abs(new_attack - attack)) + np.max(np.abs(new_defence - defence))
    attack  = new_attack
    defence = new_defence
    if iteration % 2 == 0:
        print(f"  Iteration {iteration+1:2d}: max delta = {delta:.6f}")

print(f"  Iteration {N_ITERATIONS:2d}: max delta = {delta:.6f}")

# ---- Shrinkage -----------------------------------------------------------
subsection("Applying shrinkage toward 1.00")

weighted_n = np.array([weight_arr[team_arr == i].sum() for i in range(n_teams)])
z_shrink = weighted_n / (weighted_n + SHRINKAGE_K)

attack_shrunk  = 1 + z_shrink * (attack  - 1)
defence_shrunk = 1 + z_shrink * (defence - 1)

# Overall rating: geometric mean of attack/defence ratio
# Higher attack and lower defence (lower concession factor) → higher overall
overall = np.sqrt(attack_shrunk / defence_shrunk)

# Build ratings DataFrame
ratings_df = pd.DataFrame({
    "team":           teams,
    "attack_raw":     attack,
    "defence_raw":    defence,
    "weighted_n":     weighted_n,
    "z_shrink":       z_shrink,
    "attack":         attack_shrunk,
    "defence":        defence_shrunk,
    "overall":        overall,
})

# ---- Identify European + WC teams for ranking ----------------------------
wc_teams = set(raw[raw["competition"] == "World_Cup_2026"]["home_team_name"].tolist() +
               raw[raw["competition"] == "World_Cup_2026"]["away_team_name"].tolist())
wcq_teams = set(raw[raw["competition"] == "WCQ_Europe"]["home_team_name"].tolist() +
                raw[raw["competition"] == "WCQ_Europe"]["away_team_name"].tolist())
ranking_pool = wcq_teams | wc_teams

ratings_ranked = ratings_df[ratings_df["team"].isin(ranking_pool)].copy()
ratings_ranked = ratings_ranked.sort_values("overall", ascending=False).reset_index(drop=True)
ratings_ranked["rank"] = ratings_ranked.index + 1
ratings_ranked["percentile"] = (1 - ratings_ranked["rank"] / len(ratings_ranked)) * 100

# Austria stats
aut_row = ratings_df[ratings_df["team"] == AUSTRIA].iloc[0]
aut_ranked = ratings_ranked[ratings_ranked["team"] == AUSTRIA]
if len(aut_ranked) > 0:
    aut_rank_row = aut_ranked.iloc[0]
    print(f"\n  Austria attack (shrunk) : {aut_row['attack']:.4f}")
    print(f"  Austria defence (shrunk): {aut_row['defence']:.4f}")
    print(f"  Austria overall rating  : {aut_row['overall']:.4f}")
    print(f"  Austria rank            : {aut_rank_row['rank']} / {len(ratings_ranked)}")
    print(f"  Austria percentile      : {aut_rank_row['percentile']:.1f}th")
else:
    print(f"\n  Austria not in WCQ/WC pool (using global ratings)")
    print(f"  Austria attack (shrunk) : {aut_row['attack']:.4f}")
    print(f"  Austria defence (shrunk): {aut_row['defence']:.4f}")
    print(f"  Austria overall rating  : {aut_row['overall']:.4f}")

print("\n  Top 15 teams by overall rating (WCQ/WC pool):")
top15_cols = ["rank","team","attack","defence","overall","weighted_n"]
print(ratings_ranked.head(15)[top15_cols].to_string(index=False, float_format="%.4f"))

# ---------------------------------------------------------------------------
# STEP 5 — POISSON LAMBDA ESTIMATION
# ---------------------------------------------------------------------------

section("STEP 5: POISSON LAMBDA ESTIMATION")

# Extract Austria shrunk ratings
aut_atk = float(ratings_df.loc[ratings_df["team"] == AUSTRIA, "attack"].values[0])
aut_def = float(ratings_df.loc[ratings_df["team"] == AUSTRIA, "defence"].values[0])

# Neutral lambdas for Austria vs average opponent (defence/attack both = 1.0)
lambda_for_neutral     = aut_atk * mu           # Austria scoring vs avg opponent
lambda_against_neutral = aut_def * mu           # Austria conceding vs avg opponent

print(f"\n  mu (global baseline)        = {mu:.4f}")
print(f"  Austria attack (shrunk)     = {aut_atk:.4f}")
print(f"  Austria defence (shrunk)    = {aut_def:.4f}")
print(f"  lambda_for  (neutral)       = {lambda_for_neutral:.4f}")
print(f"  lambda_against (neutral)    = {lambda_against_neutral:.4f}")

# Home / Away split
aut_home = aut[aut["venue"] == "home"]
aut_away = aut[aut["venue"] == "away"]

def split_lambda(subset, col, neutral):
    """Compute raw blended split lambda then shrink toward neutral."""
    xg_ok = subset["xg_available"] if "xg_available" in subset.columns else (
        subset["xg_for"].notna() & (subset["xg_for"] > 0))
    blended_vals = np.where(
        xg_ok,
        0.70 * subset["xg_for"].values + 0.30 * subset["goals_for"].values,
        subset["goals_for"].values
    ) if col == "for" else np.where(
        xg_ok,
        0.70 * subset["xg_against"].values + 0.30 * subset["goals_against"].values,
        subset["goals_against"].values
    )
    wt = subset["comp_weight"].values
    mask = ~np.isnan(blended_vals)
    if mask.sum() == 0:
        return neutral, 0.0
    wn = wt[mask].sum()
    raw = float(np.dot(blended_vals[mask], wt[mask]) / wn)
    z = wn / (wn + SPLIT_SHRINKAGE_K)
    shrunk = z * raw + (1 - z) * neutral
    return shrunk, wn

# Add xg_available flag to aut if missing
if "xg_available" not in aut.columns:
    aut["xg_available"] = (aut["xg_for"].notna()) & (aut["xg_for"] > 0)

aut_home = aut[aut["venue"] == "home"].copy()
aut_away = aut[aut["venue"] == "away"].copy()

lambda_for_home,  wn_home      = split_lambda(aut_home, "for",  lambda_for_neutral)
lambda_for_away,  wn_away      = split_lambda(aut_away, "for",  lambda_for_neutral)
lambda_ag_home,   _            = split_lambda(aut_home, "ag",   lambda_against_neutral)
lambda_ag_away,   _            = split_lambda(aut_away, "ag",   lambda_against_neutral)

print(f"\n  Home split: lambda_for={lambda_for_home:.4f}, "
      f"lambda_against={lambda_ag_home:.4f}  (wn={wn_home:.1f})")
print(f"  Away split: lambda_for={lambda_for_away:.4f}, "
      f"lambda_against={lambda_ag_away:.4f}  (wn={wn_away:.1f})")

# ---- Fixture-specific lambdas -------------------------------------------
subsection("Fixture-specific lambdas for WC2026 Group J")

fixture_lambdas = {}
LOW_CONFIDENCE_THRESHOLD = 3.0

for opp in WC_OPPONENTS:
    opp_rows = ratings_df[ratings_df["team"] == opp]
    if len(opp_rows) == 0:
        print(f"  WARNING: {opp} NOT FOUND in ratings dataset. Cannot compute lambda.")
        fixture_lambdas[opp] = {"lambda_austria": np.nan, "lambda_opponent": np.nan,
                                 "low_confidence": True, "reason": "not_in_dataset"}
        continue

    opp_atk = float(opp_rows["attack"].values[0])
    opp_def = float(opp_rows["defence"].values[0])
    opp_wn  = float(opp_rows["weighted_n"].values[0])
    low_conf = opp_wn < LOW_CONFIDENCE_THRESHOLD

    # Neutral venue: no home advantage
    lam_aut  = aut_atk * opp_def * mu
    lam_opp  = opp_atk * aut_def * mu

    fixture_lambdas[opp] = {
        "lambda_austria": lam_aut,
        "lambda_opponent": lam_opp,
        "opp_attack": opp_atk,
        "opp_defence": opp_def,
        "opp_weighted_n": opp_wn,
        "low_confidence": low_conf,
    }

    conf_flag = "⚠ LOW CONFIDENCE" if low_conf else "OK"
    print(f"  {opp:12s}: λ_austria={lam_aut:.4f}, λ_opponent={lam_opp:.4f} "
          f"[wn={opp_wn:.1f}] {conf_flag}")

# ---------------------------------------------------------------------------
# STEP 6 — POISSON MATCH SIMULATIONS
# ---------------------------------------------------------------------------

section("STEP 6: POISSON MATCH SIMULATIONS (200,000 runs each)")

np.random.seed(42)

def simulate_match(lam_a, lam_b, n=N_SIMULATIONS):
    """Monte Carlo Poisson simulation of a single fixture."""
    g_a = np.random.poisson(lam_a, n)
    g_b = np.random.poisson(lam_b, n)
    win  = (g_a > g_b).mean()
    draw = (g_a == g_b).mean()
    loss = (g_a < g_b).mean()
    over15 = ((g_a + g_b) > 1.5).mean()
    over25 = ((g_a + g_b) > 2.5).mean()
    over35 = ((g_a + g_b) > 3.5).mean()
    cs     = (g_b == 0).mean()
    btts   = ((g_a > 0) & (g_b > 0)).mean()
    # Mode scoreline
    scorelines = pd.Series(list(zip(g_a, g_b))).value_counts()
    mode_score = scorelines.index[0]
    # Top 15 scorelines
    top15 = scorelines.head(15)
    return {
        "win": win, "draw": draw, "loss": loss,
        "over15": over15, "over25": over25, "over35": over35,
        "clean_sheet": cs, "btts": btts,
        "mode_score": mode_score,
        "scoreline_dist": top15,
        "n_sim": n,
    }


def fair_odds(p):
    return 1 / p if p > 0 else np.inf


def sharp_odds(p, margin=SHARP_MARGIN):
    """Apply proportional margin: sharp_prob = (1 + margin) * p, then inverse."""
    sharp_p = p * (1 + margin)
    return 1 / sharp_p if sharp_p > 0 else np.inf


# Run for each fixture + generic average opponent
fixtures = [(opp, fixture_lambdas[opp]) for opp in WC_OPPONENTS if not fixture_lambdas[opp]["low_confidence"] or True]
# Also add generic average opponent
avg_fixture = {
    "lambda_austria": lambda_for_neutral,
    "lambda_opponent": lambda_against_neutral,
    "low_confidence": False,
}
fixtures_all = [(opp, fixture_lambdas[opp]) for opp in WC_OPPONENTS] + [("Average Opponent", avg_fixture)]

sim_results = {}
for opp, fdata in fixtures_all:
    lam_a = fdata["lambda_austria"]
    lam_b = fdata["lambda_opponent"]
    if np.isnan(lam_a) or np.isnan(lam_b):
        print(f"  Skipping {opp}: NaN lambdas")
        sim_results[opp] = None
        continue
    res = simulate_match(lam_a, lam_b)
    sim_results[opp] = res
    conf = "⚠ LOW CONF" if fdata.get("low_confidence") else ""
    print(f"\n  [{opp}] {conf}")
    print(f"    λ_austria={lam_a:.4f}  λ_opponent={lam_b:.4f}")
    print(f"    P(W)={res['win']:.3f}  P(D)={res['draw']:.3f}  P(L)={res['loss']:.3f}")
    print(f"    Fair odds: W={fair_odds(res['win']):.2f}  D={fair_odds(res['draw']):.2f}  L={fair_odds(res['loss']):.2f}")
    print(f"    Sharp odds: W={sharp_odds(res['win']):.2f}  D={sharp_odds(res['draw']):.2f}  L={sharp_odds(res['loss']):.2f}")
    print(f"    O1.5={res['over15']:.3f}  O2.5={res['over25']:.3f}  O3.5={res['over35']:.3f}")
    print(f"    CS={res['clean_sheet']:.3f}  BTTS={res['btts']:.3f}")
    print(f"    Mode scoreline: {res['mode_score'][0]}-{res['mode_score'][1]}")

# ---------------------------------------------------------------------------
# STEP 7 — MARKET COMPARISON (Jordan fixture)
# ---------------------------------------------------------------------------

section("STEP 7: MARKET COMPARISON — Austria vs Jordan")

wc_raw = pd.read_csv(os.path.join(DATA_DIR, DATA_FILES[1][0]))
jordan_row = wc_raw[
    (wc_raw["home_team_name"] == AUSTRIA) & (wc_raw["away_team_name"] == "Jordan")
]

if len(jordan_row) == 0:
    print("  WARNING: Austria vs Jordan not found as home team. Checking away...")
    jordan_row = wc_raw[
        (wc_raw["away_team_name"] == AUSTRIA) & (wc_raw["home_team_name"] == "Jordan")
    ]

if len(jordan_row) == 0:
    print("  ERROR: Austria vs Jordan row not found in WC file.")
else:
    jr = jordan_row.iloc[0]
    print(f"  Match: {jr['home_team_name']} vs {jr['away_team_name']}  [{jr['date_GMT']}]")

    # Austria is home → market home=Austria
    if jr["home_team_name"] == AUSTRIA:
        mkt_w  = float(jr["odds_ft_home_team_win"]) if jr["odds_ft_home_team_win"] != -1 else np.nan
        mkt_d  = float(jr["odds_ft_draw"]) if jr["odds_ft_draw"] != -1 else np.nan
        mkt_l  = float(jr["odds_ft_away_team_win"]) if jr["odds_ft_away_team_win"] != -1 else np.nan
    else:
        mkt_w  = float(jr["odds_ft_away_team_win"]) if jr["odds_ft_away_team_win"] != -1 else np.nan
        mkt_d  = float(jr["odds_ft_draw"]) if jr["odds_ft_draw"] != -1 else np.nan
        mkt_l  = float(jr["odds_ft_home_team_win"]) if jr["odds_ft_home_team_win"] != -1 else np.nan

    print(f"  Raw market odds: W={mkt_w}  D={mkt_d}  L={mkt_l}")

    # No-vig market probs
    if not (pd.isna(mkt_w) or pd.isna(mkt_d) or pd.isna(mkt_l) or
            mkt_w <= 0 or mkt_d <= 0 or mkt_l <= 0):
        pw, pd_, pl = 1/mkt_w, 1/mkt_d, 1/mkt_l
        tot = pw + pd_ + pl
        mkt_nv_w = pw / tot
        mkt_nv_d = pd_ / tot
        mkt_nv_l = pl / tot
        overround = (tot - 1) * 100

        jres = sim_results.get("Jordan")
        if jres:
            outcomes = ["Win (Austria)", "Draw", "Loss (Austria)"]
            mkt_probs   = [mkt_nv_w, mkt_nv_d, mkt_nv_l]
            model_probs = [jres["win"], jres["draw"], jres["loss"]]
            mkt_odds    = [mkt_w, mkt_d, mkt_l]

            cmp_rows = []
            for out, mp, mdp, mo in zip(outcomes, mkt_probs, model_probs, mkt_odds):
                gap = mp - mdp
                sharp_p = sharp_odds(mdp)
                flag = "⚠ EDGE" if abs(gap) > 0.05 else ""
                cmp_rows.append({
                    "Outcome": out,
                    "Market_Prob": f"{mp:.3f}",
                    "Model_Prob":  f"{mdp:.3f}",
                    "Gap (Mkt-Mdl)": f"{gap:+.3f}",
                    "Sharp_Price": f"{sharp_p:.2f}",
                    "Mkt_Listed":  f"{mo:.2f}",
                    "Flag": flag
                })

            cmp_df = pd.DataFrame(cmp_rows)
            print(f"\n  Market overround: {overround:.2f}%")
            print(cmp_df.to_string(index=False))

        # Scoreline distribution for Jordan fixture
        subsection("Scoreline distribution: Austria vs Jordan (top 15)")
        if jres:
            sd = jres["scoreline_dist"].reset_index()
            sd.columns = ["Scoreline", "Count"]
            sd["Probability"] = sd["Count"] / N_SIMULATIONS
            sd["Scoreline_str"] = sd["Scoreline"].apply(lambda x: f"{x[0]}-{x[1]}")
            sd["Austria odds"] = sd["Probability"].apply(
                lambda p: f"{1/p:.2f}" if p > 0 else "∞")
            print(sd[["Scoreline_str","Probability","Austria odds"]].to_string(index=False))
    else:
        print("  Market odds not available or invalid for Austria vs Jordan")

# ---------------------------------------------------------------------------
# STEP 8 — STABILITY AND SPLIT ANALYSIS
# ---------------------------------------------------------------------------

section("STEP 8: STABILITY AND SPLIT ANALYSIS")

def split_stats(df_slice, label):
    """Compute lambda_for, lambda_against, win_pct for a slice."""
    n = len(df_slice)
    if n == 0:
        return {"split": label, "n": 0, "weighted_n": 0,
                "lambda_for": np.nan, "lambda_against": np.nan, "win_pct": np.nan}
    wt = df_slice["comp_weight"].values

    # Blended
    xg_ok = df_slice["xg_for"].notna() & (df_slice["xg_for"] > 0)
    xg_ok_arr = xg_ok.values if hasattr(xg_ok, 'values') else np.array(xg_ok)
    bl_for = np.where(xg_ok_arr,
                      0.70*df_slice["xg_for"].fillna(0).values + 0.30*df_slice["goals_for"].values,
                      df_slice["goals_for"].values)
    bl_ag  = np.where(xg_ok_arr,
                      0.70*df_slice["xg_against"].fillna(0).values + 0.30*df_slice["goals_against"].values,
                      df_slice["goals_against"].values)
    mask_f = ~np.isnan(bl_for)
    mask_a = ~np.isnan(bl_ag)
    lam_f = float(np.dot(bl_for[mask_f], wt[mask_f]) / wt[mask_f].sum()) if mask_f.sum() > 0 else np.nan
    lam_a = float(np.dot(bl_ag[mask_a],  wt[mask_a]) / wt[mask_a].sum()) if mask_a.sum() > 0 else np.nan

    win_pct = (df_slice["result"] == "W").sum() / n
    wn = float(wt.sum())
    return {"split": label, "n": n, "weighted_n": round(wn, 2),
            "lambda_for": round(lam_f, 4) if not np.isnan(lam_f) else np.nan,
            "lambda_against": round(lam_a, 4) if not np.isnan(lam_a) else np.nan,
            "win_pct": round(win_pct, 3)}

splits = []
splits.append(split_stats(aut, "All"))
splits.append(split_stats(aut[aut["venue"]=="home"], "Home"))
splits.append(split_stats(aut[aut["venue"]=="away"], "Away"))
splits.append(split_stats(
    aut[aut["competition"].isin(["WCQ_Europe","World_Cup_2026"])],
    "Competitive (WCQ+WC)"))
splits.append(split_stats(
    aut[aut["competition"].isin(["Friendly_2026","Friendly_2022"])],
    "Friendly"))
splits.append(split_stats(aut[aut["opponent_tier"]=="strong"], "vs Strong"))
splits.append(split_stats(aut[aut["opponent_tier"]=="mid"],    "vs Mid"))
splits.append(split_stats(aut[aut["opponent_tier"]=="weak"],   "vs Weak"))

splits_df = pd.DataFrame(splits)
print(splits_df.to_string(index=False))

# ---------------------------------------------------------------------------
# STEP 9 — COMPREHENSIVE OUTPUT
# ---------------------------------------------------------------------------

section("STEP 9: FULL OUTPUT SUMMARY")

# ---- 1. Data audit -------------------------------------------------------
subsection("1. DATA AUDIT SUMMARY")

audit_data = {
    "File": [d["file"] for d in load_audit],
    "Competition": [d["comp"] for d in load_audit],
    "Weight": [d["weight"] for d in load_audit],
    "Rows_Raw": [d["rows_raw"] for d in load_audit],
}
audit_df = pd.DataFrame(audit_data)
print(audit_df.to_string(index=False))

total_raw = sum(d["rows_raw"] for d in load_audit)
n_complete = len(raw_complete)
n_austria  = len(aut)
n_aut_xg   = len(aut_xg_valid)

print(f"\n  Total raw rows loaded    : {total_raw}")
print(f"  After status==complete   : {n_complete} ({n_complete/total_raw*100:.1f}%)")
print(f"  Austria rows (complete)  : {n_austria}")
print(f"  Austria valid xG rows    : {n_aut_xg}")
print(f"  Excluded (non-complete)  : {total_raw - n_complete}")
print(f"  WC rows (all incomplete) : {len(raw[raw['competition']=='World_Cup_2026'])}")
print(f"  NL rows (all incomplete) : {len(raw[raw['competition']=='NL_2026'])}")

# ---- 2. Austria raw per-90 stats (weighted) ------------------------------
subsection("2. AUSTRIA RAW WEIGHTED STATS")

stats_cols = ["goals_for","goals_against","xg_for","xg_against",
              "shots_for","shots_against","sot_for","conversion_rate",
              "shot_accuracy","xg_per_shot"]
wt = aut["comp_weight"].values
stat_rows = []
for col in stats_cols:
    vals = aut[col].values.astype(float)
    mask = ~np.isnan(vals)
    if mask.sum() == 0:
        stat_rows.append({"Stat": col, "Weighted_Mean": np.nan, "N_valid": 0})
        continue
    wm = float(np.dot(vals[mask], wt[mask]) / wt[mask].sum())
    stat_rows.append({"Stat": col, "Weighted_Mean": round(wm, 4), "N_valid": int(mask.sum())})

print(pd.DataFrame(stat_rows).to_string(index=False))

# ---- 3. Sustainability ---------------------------------------------------
subsection("3. SUSTAINABILITY DIAGNOSTICS (recap)")
if len(aut_xg_valid) > 0:
    print(diag_df.to_string(index=False))

# ---- 4. Team ratings (top 15 + Austria) ----------------------------------
subsection("4. TEAM RATINGS TABLE")
display_cols = ["rank","team","attack","defence","overall","weighted_n","z_shrink"]
print(ratings_ranked.head(15)[display_cols].to_string(index=False, float_format="%.4f"))
aut_in_rank = ratings_ranked[ratings_ranked["team"]==AUSTRIA]
if len(aut_in_rank) > 0:
    print(f"\n  Austria:")
    print(aut_in_rank[display_cols].to_string(index=False, float_format="%.4f"))
else:
    print(f"\n  Austria (global pool):")
    aut_global = ratings_df[ratings_df["team"]==AUSTRIA].copy()
    aut_global["rank"] = "N/A"
    aut_global["percentile"] = "N/A"
    print(aut_global[["team","attack","defence","overall","weighted_n","z_shrink"]].to_string(index=False, float_format="%.4f"))

# ---- 5. Poisson parameters -----------------------------------------------
subsection("5. AUSTRIA POISSON PARAMETERS")
print(f"  Neutral:  λ_for={lambda_for_neutral:.4f}  λ_against={lambda_against_neutral:.4f}")
print(f"  Home:     λ_for={lambda_for_home:.4f}   λ_against={lambda_ag_home:.4f}")
print(f"  Away:     λ_for={lambda_for_away:.4f}   λ_against={lambda_ag_away:.4f}")

# ---- 6. Per-fixture simulation results -----------------------------------
subsection("6. PER-FIXTURE SIMULATION RESULTS")

fix_rows = []
for opp in WC_OPPONENTS:
    fdata = fixture_lambdas.get(opp, {})
    res = sim_results.get(opp)
    if res is None:
        fix_rows.append({"Fixture": f"Austria vs {opp}", "λ_AUT": "N/A", "λ_OPP": "N/A",
                         "P(W)": "N/A", "P(D)": "N/A", "P(L)": "N/A",
                         "Fair W": "N/A", "Sharp W": "N/A", "O2.5": "N/A",
                         "CS": "N/A", "BTTS": "N/A"})
        continue
    fix_rows.append({
        "Fixture": f"Austria vs {opp}",
        "λ_AUT": f"{fdata['lambda_austria']:.3f}",
        "λ_OPP": f"{fdata['lambda_opponent']:.3f}",
        "P(W)": f"{res['win']:.3f}",
        "P(D)": f"{res['draw']:.3f}",
        "P(L)": f"{res['loss']:.3f}",
        "Fair W": f"{fair_odds(res['win']):.2f}",
        "Sharp W": f"{sharp_odds(res['win']):.2f}",
        "O2.5": f"{res['over25']:.3f}",
        "CS": f"{res['clean_sheet']:.3f}",
        "BTTS": f"{res['btts']:.3f}",
    })

fix_df = pd.DataFrame(fix_rows)
print(fix_df.to_string(index=False))

# ---- 7. Scoreline distribution (Jordan) ----------------------------------
subsection("7. SCORELINE DISTRIBUTION — Austria vs Jordan")
jres = sim_results.get("Jordan")
if jres:
    sd = jres["scoreline_dist"].reset_index()
    sd.columns = ["Scoreline", "Count"]
    sd["Probability"] = (sd["Count"] / N_SIMULATIONS).round(4)
    sd["Scoreline_str"] = sd["Scoreline"].apply(lambda x: f"{x[0]}-{x[1]}")
    sd["Fair_Odds"] = sd["Probability"].apply(lambda p: f"{1/p:.2f}" if p > 0 else "∞")
    print(sd[["Scoreline_str","Probability","Fair_Odds"]].to_string(index=False))

# ---- 8. Market vs model (Jordan) -----------------------------------------
subsection("8. MARKET VS MODEL — Austria vs Jordan")
if len(jordan_row) > 0 and jres and 'cmp_df' in dir():
    print(cmp_df.to_string(index=False))
else:
    print("  (See Step 7 output above)")

# ---- 9. Stability splits -------------------------------------------------
subsection("9. STABILITY SPLITS TABLE")
print(splits_df.to_string(index=False))

# ---- 10. Betting verdict -------------------------------------------------
subsection("10. FINAL BETTING VERDICT")

print("""
  Model-derived betting verdict for Austria at WC2026 Group J:
  (All conclusions are model-derived. Verify with current market prices.)
""")

if sim_results.get("Jordan"):
    jr = sim_results["Jordan"]
    jf = fixture_lambdas["Jordan"]
    print(f"  • Austria vs Jordan: Model gives P(W)={jr['win']:.3f} (fair={fair_odds(jr['win']):.2f}).")
    print(f"    Market no-vig P(W) ≈ {mkt_nv_w:.3f} (listed={mkt_w:.2f}).")
    gap_win = mkt_nv_w - jr['win']
    if gap_win < -0.05:
        print(f"    → Model sees Austria as UNDERVALUED to win (model - market = {-gap_win:+.3f}).")
    elif gap_win > 0.05:
        print(f"    → Model sees Austria as OVERVALUED to win (market - model = {gap_win:+.3f}).")
    else:
        print(f"    → Win probability fairly priced (gap = {gap_win:+.3f}).")

if sim_results.get("Argentina"):
    ar = sim_results["Argentina"]
    print(f"\n  • Austria vs Argentina: P(W)={ar['win']:.3f}, P(Draw)={ar['draw']:.3f}.")
    print(f"    λ_austria={fixture_lambdas['Argentina']['lambda_austria']:.3f}, "
          f"λ_argentina={fixture_lambdas['Argentina']['lambda_opponent']:.3f}.")
    if ar['loss'] > 0.60:
        print(f"    → Argentina heavily favoured ({ar['loss']:.1%} loss prob). "
              f"Austria draw/CS markets may offer value.")

if sim_results.get("Algeria"):
    al = sim_results["Algeria"]
    print(f"\n  • Austria vs Algeria: P(W)={al['win']:.3f}, P(O2.5)={al['over25']:.3f}.")
    if al['win'] > 0.45:
        print(f"    → Austria favoured. Under 2.5 may be underpriced if λ_combined "
              f"= {fixture_lambdas['Algeria']['lambda_austria']+fixture_lambdas['Algeria']['lambda_opponent']:.3f}.")

# Finishing sustainability note
if len(aut_xg_valid) > 0:
    if abs(f_z) > 1.5:
        direction = "over" if f_z > 0 else "under"
        print(f"\n  • Finishing Z={f_z:+.2f}: Austria has {direction}performed xG significantly.")
        print(f"    Regression risk: {abs(f_z):.1f}σ suggests goal-scoring rate may not sustain.")
    if abs(d_z) > 1.5:
        direction = "over" if d_z > 0 else "under"
        print(f"\n  • Defensive Z={d_z:+.2f}: Austria's defensive record {direction}performed xGA.")
        if d_z > 1.0:
            print(f"    Clean sheet / BTTS markets should be approached cautiously.")

if not pd.isna(weak_gf_share) and weak_gf_share > 0.35:
    print(f"\n  • {weak_gf_share:.0%} of Austria's goals came vs weak opponents.")
    print(f"    Attack rating may be inflated; treat with caution vs WC-level sides.")

# ---------------------------------------------------------------------------
# SAVE OUTPUT CSV
# ---------------------------------------------------------------------------

section("SAVING OUTPUT CSV")

output_rows = []
for opp in WC_OPPONENTS:
    fdata = fixture_lambdas.get(opp, {})
    res = sim_results.get(opp)
    if res is None or np.isnan(fdata.get("lambda_austria", np.nan)):
        output_rows.append({
            "fixture": f"Austria vs {opp}",
            "lambda_austria": np.nan, "lambda_opponent": np.nan,
            "win_prob": np.nan, "draw_prob": np.nan, "loss_prob": np.nan,
            "fair_win_odds": np.nan, "sharp_win_odds": np.nan,
            "over25_prob": np.nan, "clean_sheet_prob": np.nan, "btts_prob": np.nan,
        })
    else:
        output_rows.append({
            "fixture": f"Austria vs {opp}",
            "lambda_austria": round(fdata["lambda_austria"], 4),
            "lambda_opponent": round(fdata["lambda_opponent"], 4),
            "win_prob": round(res["win"], 4),
            "draw_prob": round(res["draw"], 4),
            "loss_prob": round(res["loss"], 4),
            "fair_win_odds": round(fair_odds(res["win"]), 4),
            "sharp_win_odds": round(sharp_odds(res["win"]), 4),
            "over25_prob": round(res["over25"], 4),
            "clean_sheet_prob": round(res["clean_sheet"], 4),
            "btts_prob": round(res["btts"], 4),
        })

out_df = pd.DataFrame(output_rows)
csv_path = os.path.join(OUTPUT_DIR, "austria_wc2026_model_output.csv")
out_df.to_csv(csv_path, index=False)
print(f"  Saved: {csv_path}")
print(out_df.to_string(index=False))

section("PIPELINE COMPLETE")
print("  All steps executed successfully.")
