# Paper 2: the margin Γ for estimated labelling probabilities

Step 1 of the Paper 2 design, approved by Ali Raza on 27 December 2026. Decision D35 is recorded before any run. Code: `nadmon.anytime_valid.increments(..., gamma=...)` and `threshold_with_margin`.

## Setting

These are the definitions of Paper 1's AV_ipw (D29). Take the miss stream (class c = 1); the false-positive stream is the same with c = 0. For record i:

- y_i is the true class.
- e_i = 1 if the record is misclassified.
- L_i = 1 if it is labelled, with true probability π_i.
- q_i is the monitor's estimate of π_i. It is fixed before L_i and y_i are revealed (predictable).

The null hypothesis says the detector is healthy: E[e_i | y_i = 1, past] ≤ θ for every attack record i.

Paper 1 uses the increment Y_i = (L_i / q_i) 1[y_i = 1] (e_i − θ), with q_i = π_i known.

## Margin condition

Γ ≥ 1 is a stated bound on the estimation error, for every record:

  π_i / Γ ≤ q_i ≤ Γ π_i,  that is,  1/Γ ≤ π_i / q_i ≤ Γ.

The odds form of the marginal sensitivity model is 1/Γ ≤ [π/(1−π)] / [q/(1−q)] ≤ Γ. It implies the ratio form, because the probability ratio always lies between 1 and the odds ratio.

## Increment with margin

  Y_i^Γ = (L_i / q_i) 1[y_i = 1] [ e_i (1 − θ) / Γ − (1 − e_i) Γ θ ].

**Lemma.** Under the margin condition and the null, E[Y_i^Γ | past] ≤ 0.

*Proof.* Assume labelling depends on the record and the past only through π_i, as condition (i) of Paper 1's Proposition 4 requires. Then E[L_i | record, past] = π_i, so

  E[Y_i^Γ | record, past] = (π_i / q_i) 1[y_i = 1] [ e_i (1 − θ) / Γ − (1 − e_i) Γ θ ].

Bound each case:

- If e_i = 1, the bracket is positive and π_i / q_i ≤ Γ, so the term is at most (1 − θ).
- If e_i = 0, the bracket is negative and π_i / q_i ≥ 1/Γ, so the term is at most −θ.

In both cases the term is at most 1[y_i = 1](e_i − θ). Taking expectations over e_i given y_i = 1 and the past gives at most E[e_i | y_i = 1, past] − θ ≤ 0. ∎

The rest of Paper 1's argument carries over unchanged.

- **Scaling.** Each increment is scaled by q_min / (Γθ), so the smallest value is −Γθ/q_min · q_min/(Γθ) = −1.
- **Wealth.** The wealth is the average over 12 bets of ∏(1 + λ Y_i). It is a non-negative supermartingale.
- **Detector.** The e-detector averages the wealth over start windows within the horizon. Ville's inequality bounds the chance of any false alarm by δ.

The scale q_min may change over time if it is fixed from the past only. With estimated probabilities, it is the floor of the model of each refit period (`nadmon.propensity_estimation.rolling_probabilities`).

With Γ = 1 the increment equals Paper 1's: e(1 − θ) − (1 − e)θ = e − θ. The code keeps Paper 1's formula exactly for Γ = 1.

## Cost of the margin

Write the miss rate as m. The expected increment, with π = q, is proportional to m(1 − θ)/Γ − (1 − m)Γθ. It becomes positive only when

  m > θ_Γ = Γ²θ / (1 − θ + Γ²θ).

So the monitor gains evidence only once the error rate passes θ_Γ.

| Γ | θ_Γ miss (θ = 12.88%) | θ_Γ false positive (θ = 3.32%) |
|---|---|---|
| 1 | 12.88% | 3.32% |
| 1.05 | 14.02% | 3.65% |
| 1.1 | 15.17% | 3.99% |
| 1.25 | 18.77% | 5.09% |
| 1.5 | 24.96% | 7.17% |
| 2 | 37.16% | 12.08% |

The method document's harmful change has a miss rate of 20.9% (recall 0.791). It is detectable for Γ ≤ 1.25 and not for Γ = 1.5.

## What the margin does not cover

- **Hidden factors.** If labelling depends on the true class beyond what q_i models (process L5), the margin condition is a statement about π_i given the record. The lemma still holds whenever the stated Γ is at least the true ratio. The paper therefore reports Q4 as a sensitivity analysis over stated Γ.
- **Unmeasurable Γ.** In that case the labelling data alone cannot reveal Γ. `gamma_hat` measures only the estimation error of the observable part.
