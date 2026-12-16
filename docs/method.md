# Method

This is what the tool computes, why, and how it was validated. Notation:
- b(t): control (table) acceleration (field data: r(t), the reference sensor, §6)
- xᵢ(t): response channel i
- dᵢ: sensor direction (unit vector)
- e: excitation axis
- ω = 2πf

References in brackets are listed in [references.md](references.md).

## ODS vs. modal analysis

An **operating deflection shape** is how the structure actually moved at one frequency in this test. It includes every mode that contributes there, any forced response, and fixture motion. A **mode shape** is a property of the structure alone, extracted by fitting [Richardson 1997]. This tool produces ODS. When a resonance is well separated, the ODS at its peak closely matches the mode shape (see [Validation](#validation)). When modes are close together, it shows their mix, and that is what the hardware actually did.

On a shaker the input is measured, so this tool uses **transmissibility** to the control accelerometer. That removes the shaped test profile from the shapes. Output-only OMA [Brincker & Ventura 2015] isn't needed. Field data has no measured input; there the shapes are referenced to one response sensor instead (§6).

## 1. Spectra and H1 transmissibility

Welch averaging [Welch 1967] uses a Hann window, 50 % overlap, and constant detrending per segment, with nfft = the smallest power of two giving Δf ≤ `--df`.

```
Tᵢ(f)  = g · G_bxᵢ(f) / G_bb(f)                 (H1 estimator; g = d_ctrl·e, see §2)
γ²ᵢ(f) = |G_bxᵢ|² / (G_bb · G_xᵢxᵢ)              (ordinary coherence)
```

H1 is unbiased by noise on the response channels and biased low by noise on the control channel [Bendat & Piersol 2010]. A clean control accelerometer makes that bias negligible. Coherence below 1 flags noise, nonlinearity (rattles, gaps), leakage at sharp peaks, or a second unmeasured input. T is dimensionless (g/g), and complex: it has magnitude and phase.

## 2. Three views of the motion

| View | Per channel | What it shows |
|---|---|---|
| Absolute | Tᵢ | Total measured motion, including the table |
| Relative to table | Tᵢ − dᵢ·e | Motion relative to the fixture |
| Elastic | R · (T − d·e) over the response channels | Deformation only: rigid-body motion removed |

**Relative.** The table moves rigidly at T = 1 along e. A sensor reads the table's contribution as dᵢ·e. So "T − 1" is correct only for sensors parallel to the excitation; cross-axis sensors subtract nothing, and skewed ones subtract their projection.

The control itself reads g = d_ctrl·e of the table acceleration (−1 if mounted upside down, 0.8 if tilted 37°). The raw H1 against it is therefore T_true/g, so the pipeline multiplies H1 by g to make every T per unit table acceleration. The control's own column then reads g, and its relative motion is 0. A control more than 60° off the excitation axis (|g| < 0.5) is rejected as a probable setup error. This assumes the table moves only along e: any cross-axis table motion leaks into a tilted control in proportion to the sine of the tilt angle. (A closed-loop controller that uses a tilted control also overdrives the table by 1/|g|.)

**Elastic.** A small rigid motion (translation t, rotation θ) is seen by a sensor at pᵢ (taken about the centroid) as

```
dᵢ·t + dᵢ·(θ × pᵢ) = dᵢ·t + θ·(pᵢ × dᵢ)
```

Stacking rows [dᵢ, pᵢ × dᵢ] gives A (k × 6). The projector R = I − A A⁺ removes the least-squares rigid-body part. It needs at least 6 channels, spread out so all six motions are observable. With fewer, the pseudo-inverse removes only what it can observe.

**Why not always use Relative?** On an isolated unit, above the isolation frequency the unit barely moves, so T ≈ 0 and T − 1 ≈ −1 on every Z sensor. What you then see is the table moving under a still unit. That flat "floor" hides elastic resonances. The Elastic view removes it, and peak picking uses Absolute T (§4).

## 3. Displacement

Converting in the frequency domain is exact for a steady-state harmonic, and avoids the drift you get from integrating in time:

```
u(f) = T_view(f) · g₀ / (−ω²)        [m per g]  → reported in mm per g of table input
```

(g₀ = 9.80665 m/s² when units are g, and 1 when units are m/s².) The DC bin is set to 0. Per node, k sensors give D u = s, solved as u = D⁺ s. That's least squares for ≥ 3 non-coplanar sensors; with fewer, unmeasured directions come out as zero. The animation draws Re{u · e^{jφ}} for φ going from 0 to 2π.

## 4. Peak picking

A peak indicator is formed as the channel norm of the absolute transmissibility, ‖T(f)‖ = √Σ|Tᵢ|². With a single reference this plays the role of a CMIF. Peaks are found with `scipy.signal.find_peaks` and must pass four gates:

- inside `[fmin, fmax]` (the search runs on the whole curve and out-of-band peaks are dropped afterwards, so a band edge on a slope is never reported as a peak);
- prominence ≥ `--prominence-db` dB;
- at least 3 Hz from any higher peak (within 3 Hz only the highest survives);
- |T|²-weighted coherence ≥ `--min-coh`.

The weighting asks whether the channels that carry the shape are trustworthy. An unweighted mean gets dragged down by quiet channels sitting at their noise floor.

## 5. MPC and MAC

**MPC** (modal phase collinearity) [Pappa et al. 1993] measures whether a complex shape vector is a standing wave. Points that all lie on one line through the origin of the complex plane give MPC = 1. It is computed from the eigenvalues λ₁ ≥ λ₂ of the 2×2 covariance of (Re, Im):

```
MPC = ((λ₁ − λ₂) / (λ₁ + λ₂))²
```

It's deliberately not mean-centred, because the line must pass through the origin. MPC = 1 is a standing wave; values near 0 look like a travelling wave, which points to closely spaced modes or non-proportional damping.

**MAC** (modal assurance criterion) [Allemang & Brown 1982] measures how alike two shapes are:

```
MAC(a, b) = |aᴴb|² / ((aᴴa)(bᴴb))
```

## 6. Field data: a reference channel instead of a control

ODS doesn't need a measured input, only a phase reference: one channel that every other channel is compared with [Richardson 1997]. On a shaker the control is that reference, and it is also the input, which is what makes the Relative and Elastic views possible. Field (operating) data has no table, so one sensor on the structure is marked `role=reference`, and everything is taken against it:

```
Tᵢ(f)  = G_rxᵢ(f) / G_rr(f)                    (H1 against the reference r; no gain g)
γ²ᵢ(f) = |G_rxᵢ|² / (G_rr · G_xᵢxᵢ)
uᵢ(f)  = Tᵢ(f) · g₀ / (−ω²)                    [m per g] → reported in mm per g at the reference
```

What changes compared with a shaker test:

| | Shaker test (`control`) | Field data (`reference`) |
|---|---|---|
| Reference | Table accelerometer, rescaled by g = d_ctrl·e | A response sensor, its own axis, no rescaling |
| Views | Absolute, Relative, Elastic | Absolute only: the table motion d·e and the rigid-body reference are unknown |
| Reference in the shape | No (it measures the table) | Yes: Tᵣ = 1, a real DOF of the structure |
| Peak indicator | ‖T‖, \|T\|²-weighted coherence | Σ Gₓₓ over the non-reference channels, Gₓₓ-weighted coherence |
| Scaling | per g of table input | per g at the reference sensor |
| `excitation_axis` | optional | not allowed (there is none) |

**Why peaks come from the ASDs.** With a measured input, T is the structure's transfer function and its peaks are resonances. With a response sensor as the reference, Tᵢ = Hᵢ/Hᵣ is a ratio of two responses. It peaks wherever the reference itself is quiet (a node line or an antiresonance of the reference sensor), not just at resonances. The sum of the response ASDs peaks where the structure responds strongly. That's the usual operating-ODS indicator, so the picker uses it, with the same prominence, spacing and band gates as §4. The reference is left out of the sum, the coherence weighting and the peak MPC, because its own coherence is 1 by definition.

**What the ASD indicator sees.** The ASD includes whatever spectrum drives the structure. A sloped or peaky excitation can shift an ASD peak by a few bins from the resonance, or add a peak at a forcing frequency (for example an engine order) that is not a resonance at all. Check suspicious peaks against coherence and MPC. In the box test driven by its shaped shaker profile (Δf = 1.25 Hz), ASD peaks were typically 1–5 bins (a few Hz) from fₙ, with the exact offsets depending on the record and seed. An ASD peak a few bins off the resonance can also have a low MPC (0.2 near the 223 Hz mode). The shapes agree with the shaker-test ODS to MAC > 0.995 at the well-separated modes (`python/tests/test_reference_role.py`).

**Choosing the reference.** Pick a sensor that moves in every mode you care about. If the reference sits near a node line of a mode, Gᵣᵣ is small there, coherence drops and the shape is noisy, even though the ASD peak is still found. If one sensor can't see all the modes, process the run with a second reference and compare. Multi-reference processing is not implemented.

## 7. Several control channels

Random-vibration controllers often control from several accelerometers. At each frequency line they combine the control ASDs into one control spectrum, by **average** or by **max** (extremal control), and drive the shaker so that this spectrum follows the profile [MIL-STD-810H]. Mark each of them `role=control` and set `control_scheme` in `test.json`.

H1 needs one physical signal for the phase, so one control, `control_reference` (default: the first), stays the H1 reference p, as in ODS and modal software. The magnitude is then rescaled per bin to the combined control level, the spectrum a controller typically reports its own (magnitude-only) transmissibility against:

```
T_p     = g_p · G_pxᵢ / G_pp                     H1 vs control p, per unit table accel (as for one control)
γ²ᵢ     = |G_pxᵢ|² / (G_pp · G_xᵢxᵢ)              coherence with control p
G_control = avg_j or max_j ( G_jj / g_j² )       combined control ASD, table units [units²/Hz]
s(f)    = √( (G_pp / g_p²) / G_control )         real, dimensionless; ≤ 1 for max; s = 1 for one control
Tᵢ      = s · T_pᵢ                                per unit of the controlled level
T_relᵢ  = Tᵢ − s · (dᵢ·e)                         the table moves s per unit of controlled level
T_elastic = R T_rel                              over the responses (every control is left out)
```

Because s is one real number per bin, it leaves the phase, the coherence, the MPC and the shapes (up to scale) unchanged. It only changes what "per g" means. With max control and a control sitting on a fixture resonance, s dips well below 1 near that resonance: the controller notched the drive there, so the unit saw less table motion per g of controlled level. The phase reference's own relative motion is 0 by definition. Every other control shows how far its location moved away from the phase reference, which is a direct view of fixture non-uniformity.

| | Controller "transmissibility" | ODS / modal software | This tool |
|---|---|---|---|
| Magnitude | √(Gₓₓ / G_control), no phase | H1 against one chosen channel | H1, scaled to G_control |
| Phase reference | none | one channel | control p |

**Peaks are picked from T_p** (per unit table motion, before scaling). s(f) follows the control spectra, not the unit. Under max control a fixture resonance pulls s down, which can flatten a real mode on its flank: in the parity fixture at Δf = 2 Hz the scaled T loses the 224 Hz mode, which T_p and the single-control run both find.

**Limits.** If the phase-reference control sits on a fixture resonance, that resonance is in T_p and in the coherence, so pick the stiffest control location for `control_reference`. `min` and weighted-average schemes are not implemented; nor are several shakers driven at once (MIMO), which needs multi-reference processing.

## 8. Time-domain ODS for transients (shock)

Everything above assumes stationary data: Welch averaging smears a single event, and coherence means nothing for one shock. For a shock or other transient, `ods transient` keeps the time histories instead and shows the deflection of every node at each instant, u(t), animated through the event. It reads the same test folder.

**Steps.** Steps 1 to 4 are the same for every channel, and all linear:

1. **Window** [`--start-s`, `--end-s`): it should hold the event with quiet time on both sides. Memory scales with the window.
2. **Baseline.** Subtract each channel's mean over the first `--baseline-s` seconds (default 5 % of the window). Otherwise an accelerometer offset integrates into a parabola.
3. **Taper and pad.** A raised-cosine taper over 2 % at each end, then zero padding to a power of two ≥ 2N. The circular FFT then neither steps at the ends nor wraps the response onto itself.
4. **Zero-phase filter and integration** on the FFT grid:

```
H(f) = 1/√(1 + (f_hp/f)^8) · 1/√(1 + (f/f_lp)^8)      (4th-order Butterworth magnitudes, H(0) = 0)
a_f(t) = IFFT{ H · A }                                 acceleration view, test units
x(t)   = IFFT{ H · A · g₀ / (−ω²) }                    displacement view, mm (as in §3)
```

f_hp and f_lp are the high-pass and low-pass corners, `--highpass-hz` and `--lowpass-hz`.

H is a real gain. No channel is delayed relative to another, which would skew the shape. It is defined directly on the FFT grid rather than designed as an IIR filter, so MATLAB and Octave reproduce it with `fft`/`ifft` alone.

5. **Noise removal (SVD)**, on by default; see below.

**Views.** Because steps 1 to 4 are linear and the same for every channel, they commute with the views of §2. The views are therefore applied sample by sample:

| View | Per channel and sample |
|---|---|
| Absolute | xᵢ(t) |
| Relative to table | xᵢ(t) − (dᵢ·e) x_table(t), with x_table = mean over the controls of x_c / g_c |
| Elastic | R · relative, over the response channels |

The table motion is each control divided by its gain g_c = d_c·e (§2), averaged. A controller's `max` scheme (§7) combines spectra and has no time-domain meaning, so the average is used under either scheme. For a rigid table, every control gives the same value. Field data (§6) has the Absolute view only.

**Noise removal (SVD).** Sensor noise is uncorrelated between channels, so it spreads evenly over every direction of the channel space. The structure's motion during an event occupies only a few directions (the modes that respond). A truncated SVD keeps those and removes the rest:

1. X is the event-view **acceleration** over the response channels (elastic with a control, absolute for field data), N samples × k channels. The right singular vectors V and singular values s come from the eigen-decomposition of the k × k Gram matrix XᵀX. This is faster than a full SVD and needs no N × k array. Directions with s ≤ 10⁻⁶ s₁ are null (rigid-body removal leaves k − 6).
2. **Rank.** The automatic rank keeps the sᵢ above ω(β)·median(s), with β = (non-null directions)/N and ω(β) = 0.56β³ − 0.95β² + 1.82β + 1.43. This is the optimal hard threshold of Gavish and Donoho (2014) for an unknown noise level: the noise sets the median, and the motion stands above it. `--svd-rank` overrides it.
3. P = V_r V_rᵀ, and the noise matrix is N = R − P (field data: I − P). Every view is cleaned the same way: view[:, resp] − view[:, resp] · N. Both R and P remove rigid-body motion, including the table's d·e translation, so the table and rigid motion are untouched and the absolute − relative difference is preserved. Only elastic noise is removed.

Acceleration sets the subspace, not displacement. Integration piles the sensor noise up at the lowest frequencies, where a short window holds few independent samples, and the noise then looks like structural motion in a few strong directions. On the box at hp = 2 Hz (worst of the five events), an SVD of the displacement lifted the MAC only from 0.68 to 0.69; the acceleration subspace lifted it to 0.997. The same spatial matrix is applied to the acceleration and to the displacement, so the two stay consistent.

![SVD noise removal on the synthetic box](images/transient-svd.svg)

| `--highpass-hz` (Hz) | Worst elastic MAC at the 3 largest events, without → with SVD | rms elastic error, without → with |
|---|---|---|
| 2 | 0.78 → 0.998 | 4.9 → 1.4 µm |
| 5 | 0.991 → 0.999 | 1.3 → 0.56 µm |
| 10 | 0.9991 → 0.9986 | 0.58 → 0.45 µm |

That is the same box and noise as the high-pass table below; the automatic rank kept 3 of 21 directions. At 10 Hz the high-pass has already removed most of the noise: the rms error still falls, but the worst MAC moves by −0.0005, which is within the scatter between events. Without noise, the automatic rank keeps 9 of 21, and the error against the truth is unchanged (0.14 % of peak). The SVD therefore lets a lower high-pass be used, which keeps more of the slow motion's amplitude. The figure, generated by `testdata/generate/make_doc_figures.py`, shows hp = 2 Hz.

Cost: the Gram product and the cleaning take about 15–20 % of the time of steps 3 and 4 (200 000 samples × 100 channels: 0.8 s against 5.5 s). Memory: two extra copies of the absolute arrays are kept for the viewer's switch.

Limits:

- A mode with much displacement but little acceleration (very low frequency) can fall below the threshold. Compare the SVD-off view, and raise `--svd-rank` if needed.
- With fewer than 10 non-null directions, the median does not reliably sit in the noise. `ods transient` warns, and `--svd-rank` should then be set by hand.
- When no direction clears the threshold (no event above the sensor noise in the window), a rank of 0 would remove all the elastic motion. `ods transient` warns instead and leaves the data unchanged.
- A low `--lowpass-hz` makes the noise band-limited in time, so it has fewer independent samples than N. The threshold is then a little low and keeps some noise (the safe side).
- The SVD removes noise that is incoherent between channels. Noise common to several channels (a ground loop, cable motion on a shared harness) looks like motion and is kept.

**Events** are the analogue of peaks. They are the `--n-events` largest local maxima of the channel norm ‖u(t)‖ over the response channels, at least `--min-spacing-s` apart. u is the elastic displacement, or the absolute displacement for field data, after the SVD when it is on. Both event sets are computed, so the viewer can switch.

**Choosing the high-pass.** Integration divides by ω², so anything at low frequency is amplified: sensor noise, offset drift, and the base displacement itself (a shock with a net velocity change has a displacement ramp). The high-pass trades amplitude against noise:

| `--highpass-hz` (Hz) | Relative-displacement error vs. truth (% of peak) | Elastic MAC at the 5 events |
|---|---|---|
| 2 | 1.7 | 0.68 to 0.92 (integrated noise dominates the small elastic part) |
| 5 (default) | 4.0 | 0.97 to 0.995 |
| 10 | 7.8 | ≥ 0.997 |
| 20 | 16 | ≥ 0.9996, but the largest event moves to another instant |

That is the synthetic box below under an 11 ms, 20 g half-sine, with 0.005 g rms sensor noise, without the SVD (`--no-svd`); with it, see the table above. Its lowest mode is 33 Hz.

The window should hold at least two periods of the high-pass (T ≥ 2/f_hp), with the response decayed by its end. With a shorter window the corner falls on the first FFT bins and acts as little more than mean removal, so the result depends on where the window ends. On the synthetic box, a 0.12 s window gave errors up to 3 × the peak. `ods transient` warns when T < 2/f_hp.

A rule of thumb is f_hp ≈ ¼ of the lowest mode of interest. Lower it for amplitudes of slow (isolator) motion when the data are clean; raise it for clean elastic shapes. The value used is printed and saved with the results.

**Validation** (`python/tests/test_transient.py`):

- **SDOF benchmark.** fₙ = 100 Hz, ζ = 0.05, under an 11 ms, 20 g half-sine base pulse. The reference is an ODE solve (`scipy.integrate.solve_ivp`, rtol 10⁻¹⁰) that shares no code with the FFT path. That solve was itself checked against the closed-form undamped in-pulse response to 10⁻⁷.
  - With f_hp = 0.1 Hz, the peak relative displacement (0.79 mm) is within 0.16 % and the whole history within 0.20 % of peak. On this 1 s record that corner is below the FFT bin spacing, so the case is effectively mean removal only. It checks the integration itself, on a response that has decayed inside the window.
  - At f_hp = 1 Hz the peak is 0.71 % low: the high-pass at work.
- **Synthetic box.** Without noise and with the same negligible high-pass (0.1 Hz on 1 s), the relative and elastic displacements match the modal truth within 0.24 % and 0.14 % of peak. With noise and f_hp = 10 Hz:
  - the elastic shapes at the three largest events match with MAC ≥ 0.999
  - the largest event falls on the true peak instant, within one sample.
- **Unit check.** 1 g at 50 Hz integrates to 99.36 µm, in antiphase with the acceleration.
- **SVD noise removal.** With noise and f_hp = 2 Hz, the elastic shapes at the three largest events match with MAC ≥ 0.99 (≈ 0.78 without), and the rms error over the window is at least halved. Without noise, the result is within 0.2 % of the unprocessed one. One noise matrix cleans the absolute, relative and elastic views alike, and leaves the control channels, the table motion and rigid motion untouched.

## Validation

### Analytical benchmark: base-driven cantilever

The first check is against a textbook problem with an exact answer. A uniform Euler–Bernoulli cantilever (aluminium strip, 200 × 25 × 3 mm, hysteretic loss factor η = 0.04) is clamped to the table and driven along Z. Its absolute transmissibility is exact in closed form, with λ = βL, β⁴ = ρAω² / (EI(1 + jη)) and ξ = x/L:

```
T(ξ) = ½(cosh λξ + cos λξ)
       + [sinh λ sin λ (cosh λξ − cos λξ) − (cosh λ sin λ + cos λ sinh λ)(sinh λξ − sin λξ)] / (2(1 + cos λ cosh λ))
```

The denominator vanishes on the cantilever frequency equation 1 + cos λ cosh λ = 0 (λₙ = 1.8751, 4.6941, 7.8548 [Blevins 1979]), giving 61.7, 386.6 and 1082.5 Hz in the 20–1500 Hz band. The test suite first verifies the formula itself: against Blevins' roots, a direct 4 × 4 boundary-value solve (to 1e-8) and a 64-mode modal sum (to 2e-5).

60 s of white base acceleration is passed through T exactly, 1e-3 g rms sensor noise is added to every channel, and the files go through the normal load → run → export path at Δf = 0.3125 Hz (36 averages). The normalised-error band follows from estimation theory; the other limits are empirical, set with margin over 82 independent seeds:

| Check | Limit | Worst of 82 seeds |
|---|---|---|
| \|T − T_exact\| / \|T_exact\| away from resonances (±3 half-power bandwidths): median / p99 / max | 0.1 % / 1.2 % / 8 % | 0.033 % / 0.66 % / 5.8 % |
| Phase error away from resonances | 4° | 2.6° |
| Error normalised by the theoretical random error [Bendat & Piersol 2010]: p95, p99 (Rayleigh: 1.73, 2.15) | 1.65–1.95, 2.05–2.50 | 1.77–1.83, 2.21–2.31 |
| Peaks found | exactly the 3 modes | always 3 |
| Peak frequency vs fₙ | max(1.5 Δf, 0.1 ηfₙ) | 0.19, 0.66, 1.57 Hz |
| 1 − MAC, measured vs exact ODS at each peak | 1e-5 | 2.2e-6 |
| Tip amplitude at each peak (also in `ods_peaks.csv`, mm/g) | 8 %, 1.5 %, 1.5 % | 5.3 %, 0.74 %, 0.39 % |

The normalised-error check is the strictest. Its centre sits a few % above the Rayleigh values because the random-error formula is a large-sample one and coherence estimated from 36 averages reads slightly high. It passes only if H1 is unbiased, so a wrong spectral convention or scaling shows up even where the absolute error looks small. The looser limit on the first peak is real estimator behaviour, not slack. That peak is only about 8 bins wide, so the Hann window smears it and the coherence dips there. The Hann window alone biases a peak low by about 7 % at 4 bins across its half-power bandwidth and about 2 % at 8 bins. Random error comes on top, which is why the first peak reads 0.2–5.3 % low here. So the [Resolution](#assumptions-and-limits) minimum of 3 bins is not enough for accurate amplitudes.

The test was also checked against planted bugs. It fails for a conjugated cross-spectrum, a mis-scaled H1, a half-bin frequency shift, a missing g → m/s² or 2π factor in the displacement, and a wrong table subtraction in the relative view. Picking peaks on relative T is invisible on a cantilever (the peaks coincide), but the box-model tests below catch it.

### Synthetic box on isolators

The synthetic model ([`python/src/ods/synth.py`](../python/src/ods/synth.py)) is a 9-node lumped-mass box on 4 isolators:

| Part | Values |
|---|---|
| Box | 0.30 × 0.20 × 0.15 m, 3.8 kg; 0.8 kg extra on one top corner (CG offset) |
| Isolators | k = 50/50/120 kN/m (x/y/z) per corner |
| Box structure | Bar springs (edges + face diagonals) |
| Top panel | Centre node on soft-Z bushings |
| Damping | Modal: 4 % below 200 Hz, 2 % above |

Its transmissibility is exact in closed form:

```
T(ω) = r + ω² Σₙ φₙ (φₙᵀ M r) / (ωₙ² − ω² + 2jζₙωₙω)
```

The base input is complex-Gaussian random with the NAVMAT P-9492 shape [NAVMAT 1979]: +3 dB/oct over 20–80 Hz, 0.04 g²/Hz over 80–350 Hz, −3 dB/oct over 350–2000 Hz, 6.06 grms. Each channel gets 1e-6 g²/Hz of white sensor noise. The run used 60 s at 5120 Hz, Δf = 0.625 Hz and 74 averages:

| ODS peak (Hz) | True fₙ (Hz) | MAC, Absolute | MAC, Relative | MAC, Elastic | MPC | γ² weighted |
|---:|---:|---:|---:|---:|---:|---:|
| 54.38 | 54.60 (bounce) | 0.998 | **0.999** | 1.000 | 0.992 | 0.978 |
| 77.50 | 77.70 (rock) | **0.928** | 0.774 | 0.791 | 0.740 | 0.990 |
| 222.50 | 222.75 | **0.681** | 0.016 | 0.467 | 0.158 | 0.994 |
| 282.50 | 283.34 (panel) | 0.982 | 0.155 | **0.999** | 0.933 | 0.995 |
| 348.12 | 348.69 | 0.932 | 0.033 | **0.960** | 0.766 | 0.994 |
| 531.25 | 531.79 | 0.909 | 0.004 | **0.963** | 0.740 | 0.969 |
| 631.25 | 633.38 | 0.675 | 0.002 | **0.831** | 0.226 | 0.856 |
| 733.12 | 734.78 | 0.873 | 0.002 | **0.942** | 0.653 | 0.875 |
| 985.00 | 983.31 | 0.889 | 0.032 | **0.898** | 0.734 | 0.952 |
| 1296.88 | 1300.95 | 0.977 | 0.002 | **0.985** | 0.932 | 0.935 |
| 1621.25 | 1621.87 | 0.618 | 0.000 | **0.698** | 0.218 | 0.506 |

(For the Elastic column, MAC is computed after removing rigid-body motion from the true mode too.) What the table shows:

- Every peak lands within 0.4 % of a true mode (up to about 6 bins at 1.3 kHz), offset partly by the bin spacing, the Hann window and neighbouring modes.
- Relative is the right view for the rigid-body bounce. Above isolation it collapses to the table floor (MAC ≈ 0), exactly as §2 predicts.
- Where modes are well separated, the Elastic view matches the true shape with MAC ≥ 0.94.
- Low MPC flags the peaks where nearby modes mix (77.5, 222.5, 631 Hz), and those also have lower MAC. That's the ODS honestly showing a mix, not an error.

The pytest suite ([`python/tests/test_ods.py`](../python/tests/test_ods.py)) checks all of this. It compares H1 against the analytic SDOF transmissibility and checks unit scaling (1 g at 10 Hz = 2.484 mm). It also checks rigid-body removal and the CSV/NPZ loaders, and runs end to end on a 20 s synthetic test with MAC thresholds.

## Assumptions and limits

- **Linear, stationary, steady-state response** for the spectral ODS (`ods run`). Rattles, gaps and amplitude-dependent isolators show up as low coherence. For a shock or other transient, use the time-domain ODS (§8). It makes no stationarity assumption, but its displacement depends on the high-pass corner, and it has no coherence to say how far to trust a channel.
- **Single input along one axis per run.** Shapes from separate runs can't be combined unless they share a common reference.
- **One phase reference.** One reference channel per run: the control, one named control among several (§7), or one field reference. Multi-reference processing (several independent inputs at once, e.g. MIMO shaker tests) is not supported.
- **ODS, not modes.** For modal parameters (fₙ, ζ, clean shapes for FE correlation), fit the transmissibilities with a modal-fit tool, e.g. MATLAB `modalfit` or a rational-fraction / pLSCF fit.
- **Resolution.** For a lightly damped peak the half-power bandwidth is 2ζfₙ. Use ≥ 3 bins across it, or the peak will be under-resolved and its amplitude biased low. The Hann window alone reads the peak about 7 % low at 4 bins and about 2 % low at 8 bins, before random error (see the cantilever benchmark).
- **Partly instrumented nodes** are drawn with zero motion in unmeasured directions. That's a display assumption, not a measurement.
