# Austria National Team: Opponent-Adjusted Performance Model for WC2026

## 1. Data Interpretation Summary

### 1.1 Source files and usable observations

| Data file | Role in model | Completed matches in file | Austria rows | Austria rows used for performance |
|---|---:|---:|---:|---:|
| WC Qualification Europe 2026 | Competitive performance | 204 | 8 | 8 |
| FIFA World Cup 2026 | Future fixture/market context only | 0 | 3 | 0 |
| International Friendlies 2026 | Recent friendly performance | 258 | 4 | 3 |
| International Friendlies 2022 | Older friendly performance | 347 | 3 | 3 |
| UEFA Nations League 2026/27 | Future fixture context only | 0 | 6 | 0 |
| **Total** |  |  | **24 Austria rows** | **14 completed Austria matches** |

Rows were used only when `status = complete`, goals were valid, shots were not `-1`, and match xG was non-missing. Incomplete World Cup and Nations League rows contain `-1` event fields and `0.00` xG placeholders, so they are excluded from performance estimation and used only for fixture/odds context.

### 1.2 Missing-variable treatment

| Variable | Availability in Austria performance sample | Treatment |
|---|---:|---|
| goals_for / goals_against | 14 / 14 | Directly modelled |
| xG_for / xG_against | 14 / 14 | Directly modelled |
| shots_for / shots_against | 14 / 14 | Directly modelled for volume diagnostics |
| shots_on_target_for / against | 14 / 14 | Directly modelled for efficiency and defensive diagnostics |
| possession | 14 / 14 | Supporting structural diagnostic only |
| home / away | 14 / 14 | Directly modelled |
| opponent identity | 14 / 14 | Used for opponent adjustment |
| goalkeeper saves / post-shot xG | 0 / 14 | Latent; goalkeeper variance inferred only through `xGA - goals_against` and shots-on-target allowed |

### 1.3 Weighting and baseline construction

Competition weights were applied before estimating team strength:

| Match type | Weight |
|---|---:|
| WC Qualification Europe 2026 | 1.00 |
| World Cup / Nations League completed rows | 1.00, but no completed Austria rows exist |
| Friendlies 2026 | 0.65 |
| Friendlies 2022 | 0.50 |

The global opponent-adjustment pool contains **662 completed matches / 1,324 team-match rows** with usable event data. The Europe percentile benchmark contains **54 UEFA teams** identified from the WC Qualification Europe and Nations League files, with team ratings estimated from the same usable global match pool.

### 1.4 Raw Austria baseline metrics

Austria completed-match totals:

| Metric | Unweighted total | Per 90 |
|---|---:|---:|
| Goals for | 34 | 2.43 |
| xG for | 24.83 | 1.77 |
| Goals against | 7 | 0.50 |
| xG against | 13.22 | 0.94 |

Weighted baseline after competition weighting:

| Metric | Weighted per 90 | Interpretation |
|---|---:|---|
| Goals for | 2.54 | Strong raw scoring output |
| xG for | 1.74 | Good chance creation, below raw goals |
| Goals against | 0.49 | Excellent raw concession rate |
| xG against | 0.94 | Good defensive process, weaker than raw goals-against record |
| Shots for | 13.82 | 14.3% above Europe benchmark of 12.09 |
| Shots against | 9.48 | 21.6% below Europe benchmark of 12.09 |
| Shots on target for | 6.45 | High attacking shot quality / accuracy |
| Shots on target against | 2.03 | Strong suppression of high-probability defensive events |
| Possession | 62.7% | Territorial dominance in sample |

### 1.5 Immediate data-derived classification

Austria's raw results are materially better than its xG process:

| Deviation | Value | Variance-adjusted Z-score | Classification |
|---|---:|---:|---|
| Finishing overperformance: goals - xG | +9.17 | +1.84 | Partially sustainable / regression risk |
| Defensive overperformance: xGA - goals against | +6.22 | +1.71 | Partially sustainable / regression risk |

Threshold used: `|Z| < 1.00 = sustainable`, `1.00 <= |Z| < 2.00 = partially sustainable`, `|Z| >= 2.00 = unsustainable`.

---

## 2. Adjusted Attack Model

### 2.1 Method choice

Method used: **iterative scaling approximation with regression shrinkage**.

The match production variable is a goals/xG blend:

```text
blended_for = 0.70 * xG_for + 0.30 * goals_for
blended_against = 0.70 * xG_against + 0.30 * goals_against
```

This gives xG the larger weight while still allowing realised goals to inform the scoring distribution.

Global blended scoring baseline:

```text
mu = 1.383 blended goals per team-match
```

Team attack and defensive concession factors were iterated as:

```text
Attack_i = weighted_mean(blended_for_i / (mu * Opponent_DefWeakness_j))
DefWeakness_i = weighted_mean(blended_against_i / (mu * Opponent_Attack_j))
```

The factors were normalized to a weighted mean of 1.00 after each iteration. Final factors were shrunk toward 1.00 using:

```text
z = weighted_matches / (weighted_matches + 6)
rating_shrunk = 1 + z * (rating_raw - 1)
```

Austria weighted sample size after match weighting:

```text
weighted n = 11.45 team-matches
shrinkage z = 11.45 / 17.45 = 0.656
```

### 2.2 Austria adjusted attack result

| Attack metric | Value |
|---|---:|
| Raw attack factor before shrinkage | 1.280 |
| Shrunk opponent-adjusted attack rating | **1.184** |
| Interpretation | **18.4% above dataset-average attack** |
| Europe attack rank | **16 / 54** |
| Europe attack percentile | **72.2nd percentile** |

Austria's raw weighted blended attack was 1.981 goals/xG-blended events per match. After opponent defensive adjustment it becomes:

```text
opponent-adjusted attacking lambda input = 1.887
```

The reduction from 1.981 to 1.887 means Austria's average opponent defence in the sample was approximately:

```text
1.981 / 1.887 = 1.050
```

So the attack sample was inflated by roughly **5.0%** due to opponent defensive weakness.

### 2.3 Attack drivers: volume, efficiency, opponent weakness, variance

| Driver | Austria | Benchmark | Austria edge | Model conclusion |
|---|---:|---:|---:|---|
| Shot volume | 13.82 shots/90 | Europe 12.09 | +14.3% | Positive structural driver |
| Shot accuracy | 43.9% shots on target / shot | Europe 36.2% | +7.7 pp | Positive structural driver |
| xG per shot | 0.135 weighted mean | Europe 0.122 | +10.5% | Positive shot-quality driver |
| Conversion | 16.5% weighted mean | Europe 12.8% | +3.7 pp | Positive but regression-exposed |
| Goals - xG | +9.17 total | 0 expectation | Z = +1.84 | Partially sustainable, not fully bankable |
| Opponent defensive inflation | +5.0% | Neutral = 0% | Mild inflation | Secondary driver, not sole explanation |

Computed answer to structural diagnostic #1:

```text
Austria's goal output is driven by a combination of:
1. volume: +14.3% shots vs Europe benchmark;
2. efficiency: +3.7 pp conversion vs Europe benchmark;
3. mild opponent weakness: +5.0% defensive-inflation effect;
4. variance: +9.17 goals above xG, Z = +1.84.
```

The model therefore does **not** classify the scoring level as fully elite. The sustainable component is closer to **1.87-1.89 xG/goals-blended expected goals versus an average opponent**, not the observed **2.43 raw goals/90**.

### 2.4 Attack stability by split

| Split | n | Weighted n | Goals/90 | xG/90 | Opp-adjusted blended attack |
|---|---:|---:|---:|---:|---:|
| All matches | 14 | 11.45 | 2.54 | 1.74 | 1.887 |
| Home | 9 | 6.95 | 2.96 | 1.78 | 2.089 |
| Away | 5 | 4.50 | 1.89 | 1.68 | 1.574 |
| Competitive | 8 | 8.00 | 2.75 | 1.76 | 1.848 |
| Friendlies | 6 | 3.45 | 2.04 | 1.70 | 1.976 |
| Strong opponents, overall rating >= 1.05 | 7 | 5.65 | 1.35 | 1.46 | 1.729 |
| Mid opponents, 0.90-1.05 | 4 | 3.30 | 2.09 | 1.46 | 1.748 |
| Weak opponents, < 0.90 | 3 | 2.50 | 5.80 | 2.76 | 2.426 |

Strong/weak opponent dependency:

```text
Weak-opponent matches: 3 / 14 matches
Weak-opponent goals: 15 / 34 = 44.1%
Weak-opponent xG: 8.20 / 24.83 = 33.0%
```

This is a material concentration effect. The attack is still above average against strong opponents, but the headline scoring rate is inflated by weak-opponent blowouts, especially San Marino and Andorra.

---

## 3. Adjusted Defence Model

### 3.1 Austria adjusted defence result

The same iterative scaling model estimates defensive concession strength. Lower defensive weakness is better; the report also presents the inverse as a defence rating.

| Defence metric | Value |
|---|---:|
| Raw defensive concession factor before shrinkage | 0.583 |
| Shrunk defensive concession factor | **0.726** |
| Shrunk defence rating, inverse of concession factor | **1.377** |
| Interpretation | **37.7% better than average defence** |
| Europe defence rank | **9 / 54** |
| Europe defence percentile | **85.2nd percentile** |

Austria's weighted raw blended concession rate was 0.807. After opponent attacking adjustment:

```text
opponent-adjusted defensive lambda input = 0.827
```

Opponent attacking distortion was small:

```text
0.807 / 0.827 = 0.976
```

So Austria's opponents were approximately **2.4% below average attack quality** after weighting. The defensive rating is therefore not primarily an opponent-quality artefact.

### 3.2 Defensive structure versus variance

| Defensive diagnostic | Austria | Benchmark / expectation | Model conclusion |
|---|---:|---:|---|
| Goals conceded | 0.49 weighted per 90 | xGA says 0.94 | Raw GA likely too low |
| xGA | 0.94 weighted per 90 | Europe average materially higher | Strong process |
| Opp-adjusted blended concession | 0.827 | Average = 1.383 blended global baseline before strength scaling | Strong process |
| Shots against | 9.48 per 90 | Europe 12.09 | Structural suppression |
| Shots on target against | 2.03 per 90 | Austria attacking SOT benchmark 6.45; Europe SOT rate 36.2% | Strong chance suppression |
| xGA - goals conceded | +6.22 | 0 expectation | Positive variance / goalkeeping or opponent finishing component |
| Defensive overperformance Z | +1.71 | Partially sustainable band | Regression risk, but not a pure fluke |

Computed answer to structural diagnostic #2:

```text
Austria's defence is structurally strong because:
- shots against are 21.6% below the Europe benchmark;
- shots on target against are only 2.03 per 90;
- opponent-adjusted defence rating is 1.377, 85.2nd percentile in Europe.

However, the observed goals-against record is better than the xGA process:
- goals conceded = 7;
- xGA = 13.22;
- xGA - goals conceded = +6.22;
- Z = +1.71.
```

Therefore the correct classification is:

```text
Structural defence: strong.
Goalkeeper / finishing variance: positive and material.
Opponent-quality distortion: small, approximately -2.4% opponent attack quality.
```

### 3.3 Defence stability by split

| Split | n | Weighted n | Goals against/90 | xGA/90 | Opp-adjusted blended concession |
|---|---:|---:|---:|---:|---:|
| All matches | 14 | 11.45 | 0.49 | 0.94 | 0.827 |
| Home | 9 | 6.95 | 0.53 | 1.00 | 0.844 |
| Away | 5 | 4.50 | 0.44 | 0.85 | 0.800 |
| Competitive | 8 | 8.00 | 0.50 | 0.93 | 0.849 |
| Friendlies | 6 | 3.45 | 0.48 | 0.96 | 0.775 |
| Strong opponents, overall rating >= 1.05 | 7 | 5.65 | 0.88 | 1.09 | 0.931 |
| Mid opponents, 0.90-1.05 | 4 | 3.30 | 0.20 | 1.00 | 0.794 |
| Weak opponents, < 0.90 | 3 | 2.50 | 0.00 | 0.53 | 0.636 |

Defensive stability answer:

```text
Home vs away: stable.
Home concession lambda input = 0.844; away = 0.800; gap = 0.044.

Competitive vs friendly: stable directionally.
Competitive = 0.849; friendlies = 0.775, with friendlies lower-weighted.

Strong vs weak opponents: not fully stable.
Strong-opponent concession = 0.931 versus all-match 0.827.
Austria remains above average defensively, but clean-sheet-level dominance is opponent-sensitive.
```

---

## 4. Poisson Parameters

### 4.1 Lambda estimation method

Poisson inputs use the opponent-adjusted goals/xG blend:

```text
lambda_for_raw_split = weighted_mean((0.70 * xG_for + 0.30 * goals_for) / opponent_defensive_weakness)
lambda_against_raw_split = weighted_mean((0.70 * xGA + 0.30 * goals_against) / opponent_attack_rating)
```

Home and away lambdas are then shrunk toward Austria's all-match adjusted lambda using:

```text
lambda_split = z * lambda_split_raw + (1 - z) * lambda_all
z = weighted_split_n / (weighted_split_n + 4)
```

This prevents the away sample of five matches from being overfit.

### 4.2 Austria Poisson lambdas versus an average opponent

| Venue state | lambda_attack | lambda_defence / conceded | Total goals lambda |
|---|---:|---:|---:|
| Home | **2.015** | **0.838** | 2.853 |
| Away | **1.721** | **0.813** | 2.534 |
| Neutral / generic | **1.868** | **0.825** | 2.693 |

These are predictive lambdas derived from both xG and goals, not goals alone.

### 4.3 Generic opponent fair probabilities

| Venue state | Austria win | Draw | Austria loss | Over 2.5 | Under 2.5 | Clean sheet | BTTS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Home | 64.8% | 20.5% | 14.7% | 54.3% | 45.7% | 43.3% | 49.2% |
| Away | 59.0% | 23.6% | 17.4% | 46.5% | 53.5% | 44.4% | 45.7% |
| Neutral / generic | **62.0%** | **22.0%** | **16.0%** | **50.5%** | **49.5%** | **43.8%** | **47.5%** |

### 4.4 Generic opponent fair odds, no bookmaker margin

| Market | Probability | Fair odds |
|---|---:|---:|
| Austria win, neutral generic opponent | 62.0% | 1.61 |
| Draw | 22.0% | 4.55 |
| Austria loss | 16.0% | 6.24 |
| Over 2.5 | 50.5% | 1.98 |
| Under 2.5 | 49.5% | 2.02 |
| Austria clean sheet | 43.8% | 2.28 |
| BTTS yes | 47.5% | 2.10 |

### 4.5 WC2026 fixture simulations from available dataset ratings

These are model-only prices. Confidence is lower for non-European opponents because the uploaded dataset gives uneven opponent samples and does not include a complete current world Elo table.

| Fixture | Opponent weighted n | Austria lambda | Opponent lambda | Austria win | Draw | Austria loss | Fair Austria odds | Confidence |
|---|---:|---:|---:|---:|---:|---:|---:|
| Austria vs Jordan | 4.45 | 1.764 | 0.883 | 58.2% | 23.2% | 18.6% | 1.72 | Medium-low |
| Austria vs Argentina | 3.95 | 1.367 | 1.015 | 44.9% | 27.2% | 27.8% | 2.23 | Low |
| Austria vs Algeria | 4.95 | 1.485 | 0.926 | 50.2% | 26.3% | 23.5% | 1.99 | Medium-low |

The Argentina line should be treated as especially uncertain because the model is restricted to uploaded match-level data and does not import external world-strength priors.

---

## 5. Sustainability Diagnostics

### 5.1 Finishing sustainability

| Metric | Value |
|---|---:|
| Goals for | 34 |
| xG for | 24.83 |
| Finishing overperformance | +9.17 |
| Poisson/xG standard deviation proxy | sqrt(24.83) = 4.98 |
| Variance-adjusted score | +1.84 |
| Classification | **Partially sustainable / regression expected** |

Model conclusion:

```text
Austria should not be projected at 2.43 goals/90.
The opponent-adjusted goals/xG-blended neutral projection is 1.87 goals.
Observed finishing adds upside evidence but is too far above xG to treat as fully persistent.
```

### 5.2 Defensive sustainability

| Metric | Value |
|---|---:|
| Goals against | 7 |
| xGA | 13.22 |
| Defensive overperformance: xGA - GA | +6.22 |
| Poisson/xG standard deviation proxy | sqrt(13.22) = 3.64 |
| Variance-adjusted score | +1.71 |
| Classification | **Partially sustainable / regression expected** |

Model conclusion:

```text
Austria should not be projected at 0.50 goals conceded/90.
The opponent-adjusted neutral concession projection is 0.825 goals.
That still represents strong defensive quality, but not the raw clean-sheet-level dominance.
```

### 5.3 Results stability

| Stability test | Computed result | Classification |
|---|---:|---|
| Home attack lambda vs away attack lambda | 2.015 vs 1.721 | Home attack stronger; moderate venue split |
| Home defence lambda vs away defence lambda | 0.838 vs 0.813 | Stable |
| Competitive adjusted attack vs friendlies | 1.848 vs 1.976 | Stable directionally; friendlies not worse |
| Competitive adjusted concession vs friendlies | 0.849 vs 0.775 | Stable directionally; lower confidence friendly edge |
| Strong-opponent attack vs all attack | 1.729 vs 1.887 | Attack regresses versus stronger teams |
| Strong-opponent concession vs all concession | 0.931 vs 0.827 | Defence remains strong but less dominant |

### 5.4 Model-implied versus observed results

Austria's actual match outcomes:

```text
Wins = 11 / 14 = 78.6%
Draws = 2 / 14 = 14.3%
Losses = 1 / 14 = 7.1%
```

Average model-implied probabilities across Austria's completed matches:

```text
Win = 61.7%
Draw = 21.7%
Loss = 16.7%
```

Average available market-implied no-vig probabilities across 13 Austria matches with complete 1X2 odds:

```text
Win = 64.8%
Draw = 19.8%
Loss = 15.4%
Average listed-market overround = 7.4%
```

Interpretation:

```text
Observed win rate exceeds the model average by 16.9 percentage points.
Observed win rate exceeds the no-vig market average by 13.8 percentage points.
This is consistent with positive performance variance and/or tactical finishing/goalkeeping skill, but the xG deviations do not support projecting the full observed win rate forward.
```

---

## 6. Market Pricing Implications

### 6.1 Baseline market prices from the model

Neutral generic opponent, no margin:

| Market | Model probability | No-margin fair odds |
|---|---:|---:|
| Austria win | 62.0% | 1.61 |
| Draw | 22.0% | 4.55 |
| Opponent win | 16.0% | 6.24 |
| Over 2.5 | 50.5% | 1.98 |
| Under 2.5 | 49.5% | 2.02 |
| Austria clean sheet | 43.8% | 2.28 |
| BTTS yes | 47.5% | 2.10 |
| BTTS no | 52.5% | 1.90 |

With a sharp-book margin of 4.5% applied proportionally:

| Market | Margin-loaded sharp price |
|---|---:|
| Austria win vs generic opponent | 1.54 |
| Draw vs generic opponent | 4.35 |
| Opponent win vs generic opponent | 5.98 |
| Over 2.5 | 1.89 |
| Under 2.5 | 1.93 |
| Austria clean sheet | 2.19 |
| BTTS yes | 2.01 |

### 6.2 Available future market comparison: Austria vs Jordan

The World Cup file lists:

```text
Austria vs Jordan:
home win odds = 1.30
draw odds = 5.50
away win odds = 9.00
listed overround = 6.2%
no-vig market probabilities = 72.4% / 17.1% / 10.5%
```

Model line:

| Outcome | Model probability | No-margin fair odds | 4.5% sharp-margin price |
|---|---:|---:|---:|
| Austria win | 58.2% | 1.72 | 1.64 |
| Draw | 23.2% | 4.30 | 4.12 |
| Jordan win | 18.6% | 5.39 | 5.16 |

Market-vs-model gap:

```text
Market no-vig Austria win probability = 72.4%
Model Austria win probability = 58.2%
Gap = market +14.2 percentage points versus model
```

Dataset-only conclusion:

```text
At listed 1.30, Austria are overvalued versus Jordan by this model.
Confidence = 0.60, capped because Jordan's opponent rating has only 4.45 weighted matches and no external world-strength prior is used.
```

### 6.3 Totals and goal-market interpretation

Generic neutral total-goals lambda:

```text
lambda_total = 1.868 + 0.825 = 2.693
P(over 2.5) = 50.5%
P(under 2.5) = 49.5%
```

The baseline total is close to a coin flip. The reason is mechanical:

```text
Austria attack is strong: lambda_for = 1.868.
Austria defence suppresses opponent scoring: lambda_against = 0.825.
The high Austria scoring component and low opponent scoring component offset each other in the total-goals market.
```

Clean sheet and BTTS:

```text
P(clean sheet) = exp(-0.825) = 43.8%
P(BTTS yes) = 47.5%
```

So the model prefers Austria-control profiles over chaotic two-way games unless the opponent attack rating is materially above average.

---

## 7. Final Verdict: Over / Under / Fair Value

### 7.1 Strength tiering

| Dimension | Austria rating | Europe rank | Europe percentile | Tier call |
|---|---:|---:|---:|---|
| Attack | 1.184 | 16 / 54 | 72.2nd | Good, not elite |
| Defence | 1.377 | 9 / 54 | 85.2nd | Very strong |
| Overall geometric rating | 1.277 | 13 / 54 | 77.8th | Upper second tier |

Elite threshold used:

```text
Elite = top 10% Europe or top-six-level combined rating.
Austria overall percentile = 77.8th.
Austria rank = 13 / 54.
```

Therefore Austria are **not classified as genuinely elite** by this dataset-only model.

### 7.2 Classification against the objective

| Candidate status | Model answer | Statistical basis |
|---|---|---|
| Genuinely elite | **No** | Overall percentile 77.8, attack percentile 72.2, overall rank 13 / 54 |
| Mid-tier but overperforming | **No, too strong for mid-tier** | Defence percentile 85.2 and neutral win probability 62.0% vs average opponent |
| Structurally mispriced by markets | **Conditional yes** | If priced as elite or at 72%+ win probability versus Jordan, model says overvalued |

### 7.3 Betting verdict

Final model label:

```text
Austria = upper-second-tier European side with strong structural defence,
positive but regression-exposed finishing and defensive variance,
and market overvaluation risk when priced like a top-eight elite team.
```

Pricing stance:

| Market context | Verdict | Confidence |
|---|---|---:|
| Austria as a generic strong favourite versus an average opponent | Fair around 1.61 no-margin | 0.70 |
| Austria priced below 1.50 versus average-to-competent opposition | Overvalued | 0.68 |
| Austria vs Jordan at listed 1.30 | Overvalued versus dataset-only fair 1.72 | 0.60 |
| Austria season/team-strength narrative as "elite" | Overstated | 0.72 |
| Austria as top-12-to-15 Europe / strong defensive side | Fair | 0.75 |

### 7.4 Conservative predictive conclusion

The predictive model should project Austria closer to:

```text
Neutral lambda_for = 1.87
Neutral lambda_against = 0.83
Neutral win probability vs average opponent = 62.0%
Over 2.5 baseline = 50.5%
Clean sheet probability = 43.8%
BTTS probability = 47.5%
```

The model should **not** project Austria at:

```text
Raw goals_for = 2.43 per 90
Raw goals_against = 0.50 per 90
Observed win rate = 78.6%
```

Those observed numbers are inflated by:

```text
Finishing overperformance Z = +1.84
Defensive overperformance Z = +1.71
Weak-opponent goal concentration = 44.1% of goals in 21.4% of matches
```

Final verdict:

```text
Austria are structurally strong, defence-led, and above the European median by a wide margin.
They are not statistically elite.
They are fair value only when priced as an upper-second-tier European team.
They become overvalued when the market prices them as a dominant elite side.
```
