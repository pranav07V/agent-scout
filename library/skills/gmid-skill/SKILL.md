---
name: gmid-design
description: gm/ID lookup tables and transistor sizing for the open-source PDKs IHP SG13G2 (sg13_lv/hv_nmos/pmos), SKY130A (nfet/pfet_01v8, lvt, hvt, g5v0d10v5) and GF180MCU-D (nfet/pfet_03v3, 05v0, 06v0, dss), from the gm/ID Explorer (nithinpuru.github.io/gmid). Use whenever sizing MOSFETs or doing transistor-level analog design in these PDKs - choosing W, L, bias current or gm/ID for an OTA, op-amp, LNA, comparator, current mirror, bias circuit, source follower, cascode or any gain stage; looking up ID/W, gm/gds (intrinsic gain), fT, Cgg/Cgd/Cgs, VGS, Vth, VDSsat, gmb/gm; checking a design over corners/supply/temperature; switch on-resistance, noise and mismatch of one device; or comparing devices and PDKs. Also for questions about the gm/ID method itself.
license: Apache-2.0
compatibility: Python 3.8+ with numpy. Optional for verification and for scripts/point.py - ngspice and the PDK model files (IHP SG13G2, SKY130A, GF180MCU-D). Network access only for scripts/update_data.py.
metadata:
  source: https://github.com/chennakeshavadasa/gmid-skill
  data: https://nithinpuru.github.io/gmid/data/
---

# gm/ID design with the open-PDK tables

Pre-simulated gm/ID tables for **21 devices** in three PDKs, each at **27 PVT conditions**, plus a
CLI/library (`scripts/gmid.py`) that interpolates them and sizes devices. The same data drives the
interactive site **https://nithinpuru.github.io/gmid/** (per PDK: `/gmid/ihp-sg13g2/`,
`/gmid/sky130a/`, `/gmid/gf180mcu-d/`); point the user there when they want to see curves.

All paths below are relative to this skill's folder (the one holding this file). Run the tool with
its full path, e.g. `python3 /path/to/gmid-design/scripts/gmid.py list`; it finds `data/` next to
itself (override with `GMID_DATA=/other/data`). Needs only python3 + numpy (`pip install numpy`).

```bash
G=<skill-dir>/scripts/gmid.py
python3 $G list                                       # devices, L grids, PVT grid, model versions
```

## What the tables are (state these conditions when quoting numbers)

| | |
|---|---|
| Test bench | one transistor, **W = 5 µm, nf = 1, V_SB = 0, \|V_DS\| = VDD/2**, \|V_GS\| swept 0 → VDD in VDD_nom/150 steps |
| PVT | corner **tt / ss / ff** × supply **0.9 / 1.0 / 1.1 × VDD_nom** (V_DS scales with it) × **−40 / 27 / 125 °C** |
| Per point | ID/W, gm/ID, gm/gds, Cgg/W, Cgd/Cgg, Cgs/Cgg (total terminal caps from AC solves, overlap included), VDSsat, gmb/gm; per L: Vth |
| PMOS | stored as magnitudes (\|V_GS\|, \|I_D\|, \|V_th\|) |
| Simulator / models | ngspice 42; IHP PSP 103.8 (OSDI), SKY130 BSIM4 **continuous** models, GF180 BSIM4 binned; commits in `list` |

Devices (VDD_nom, L_min): IHP `sg13_lv_nmos/pmos` (1.2 V, 0.13), `sg13_hv_nmos` (3.3 V, 0.45),
`sg13_hv_pmos` (3.3 V, 0.40) · SKY130 `nfet_01v8`, `nfet_01v8_lvt`, `pfet_01v8`, `pfet_01v8_hvt`
(1.8 V, 0.15), `pfet_01v8_lvt` (1.8 V, 0.35), `nfet/pfet_g5v0d10v5` (5 V, 0.5) · GF180 `nfet/pfet_03v3`
(+`_dss`) (3.3 V, 0.28), `nfet_05v0` (5 V, 0.6), `pfet_05v0` (5 V, 0.5), `nfet_06v0`(+`_dss`) (6 V, 0.7),
`pfet_06v0`(+`_dss`) (6 V, 0.55). L grid: L_min, then 0.18 0.25 0.35 0.5 0.7 1 1.5 2 3 4 5 µm (≥ 1.15 L_min).

## Commands

All take `--corner tt|ss|ff --supply lo|nom|hi --temp -40|27|125 --json`. PDK aliases: `ihp`,
`sky130`, `gf180`. Devices accept unique fragments (`lv_pmos`, `hv_nmos`, `nfet_03v3_dss`).
Sizing flags (pick one): `--id 20u`, `--gm 1m`, `--W 12` (µm). `--L` takes µm or `min`.

| Command | Answers |
|---|---|
| `op PDK DEV --L 0.5 --gmid 15 [--id 20u]` | full operating point at a gm/ID (and W, gm, ro, caps when sized) |
| `sweep PDK DEV --gmid 12 [--id 50u]` | every grid L at one gm/ID: the gain–fT–area trade in one table |
| `gmid PDK DEV --L 1 --from 4 --to 26 --step 2` | one L over gm/ID: pick the inversion level |
| `choose PDK DEV --gmid 15 --min-gain 50 --min-ft 1G` | which grid L meet intrinsic gain and fT together |
| `pvt PDK DEV --L 1 --gmid 14 --id 10u` | the same device (W fixed) over all 27 conditions at **constant ID/W** (current-biased); `--vgs` holds V_GS instead; filter with `--corners tt,ss --supplies nom --temps=-40,125` |
| `vgs` / `idw PDK DEV --L 0.5 --vgs 0.7` / `--idw 3` | operating point at a bias voltage / current density |
| `compare PDK --gmid 15 [--L 0.5]` | all devices of a PDK side by side |
| `curve PDK DEV --L 0.5 [--csv]` | the whole V_GS sweep at one grid L (for plots or own fits) |
| `sheet PDK [DEV]` | datasheet: Vth, Ioff/Ion per µm, peak gm/ID, peak fT, gain/fT/VGS at gm/ID = 10 |

From Python: `sys.path.insert(0, scripts_dir); import gmid as G; t = G.load("ihp","lv_nmos","tt","nom",27);
o = G.size(G.at_gmid(t, 0.5, 15), ID=20e-6); o.as_dict()`. Also `G.sweep_L`, `G.choose_L`, `G.pvt`, `G.at_vgs`, `G.at_idw`.

Off-grid L is interpolated in log(L) and flagged `L*` / `L_interpolated`; prefer grid lengths for
final sizes or confirm in simulation. gm/ID above the curve's peak (weak-inversion limit) is an error.

## Beyond the tables: one real bias point (`scripts/point.py`)

The tables end at V_DS = VDD/2, V_SB = 0, W = 5 µm and tt/ss/ff. Where the circuit uses a device elsewhere, simulate
that one device instead of guessing (IHP SG13G2 so far, LV and HV; needs ngspice with OSDI and `PDK_ROOT` = the folder
that holds `ihp-sg13g2/`; about 1 s per point):

| Command | Answers |
|---|---|
| `point.py op lv_nmos --W 5 --L 0.5 --id 10u --vds 0.2 --vsb 0.3 --corner sf --temp -40` | V_GS, V_th, VDSsat, gm, gds, gmb, Cgg, Cgd, **Cdb**, fT and **noise** (1 kHz, 1 MHz) at any V_DS, V_SB, W, L, `--nf`, all five corners, any temperature; `--vgs` instead of `--id`; warns when the device is not saturated |
| `point.py ron --n 2/0.13 --p 4/0.13 --vdd 1.08 --corner ss --temp -40` | resistance of a **switch** over the signal level (NMOS, PMOS or both), its highest value and where, leakage when off |
| `point.py mm lv_pmos --W 8 --L 1 --id 5u --n 300` | **mismatch** from random devices: sigma of I_D (mirror) and of V_GS (input pair), one device and a pair |
| `point.py check` | this script against the tables (12 points, all within 0.2 %) |

Use it after step 4 for every device whose V_DS or V_SB is far from the tables' (mirror outputs, cascodes, followers,
tails), for every switch, and for the pair and the mirror that set offset. From Python: `import point as P; P.op("lv_nmos", 5, 0.5, id=10e-6, vds=0.2)`.

## Design procedure

1. **Specs → gm and currents.** Turn GBW, noise, settling, slew, power into gm per device and branch
   currents (formulas in `references/methodology.md`: 5T OTA, Miller two-stage, folded cascode,
   mirrors, followers, noise, mismatch). Size against the load capacitance first; add device caps on
   the next pass.
2. **gm/ID per device by role** (start values; refine with the tables):

   | Role | gm/ID (1/V) | Why |
   |---|---|---|
   | Input pair, low noise / low power, LNA core at low f | 15–22 | most gm per µA, lowest noise per µA, lowest offset from Vth mismatch |
   | General gain device, OTA second stage | 10–15 | moderate inversion: best gm·fT/ID |
   | High speed (fT, settling, wide-band) | 6–10 | higher fT per Cgg |
   | Current-mirror / tail / load sources | 5–10 | less current mismatch, higher VDSsat but better ro and matching per area |
   | Switches | n/a | size by Ron: `point.py ron` (triode is not in the tables); see "Switches" in `references/methodology.md` |

   Weak inversion ends near gm/ID ≈ 0.8× the peak (peak ≈ 1/(n·U_T) ≈ 25–31 at 27 °C); above that,
   ID/W changes exponentially and W gets huge for little gain in gm.
3. **L from gain, speed, matching and noise.** `choose` / `sweep`: gm/gds rises with L, fT falls ~1/L².
   Take the shortest L that meets the stage gain with margin; longer L for mirrors (ro, matching,
   1/f noise). If no L meets both gain and fT, change topology (cascode, gain boosting, more stages).
4. **W = ID / (ID/W).** `op ... --id` / `--gm`. Read V_GS, VDSsat → check headroom of every branch
   (stack of VDSsat + margin ≈ 50–100 mV each ≤ VDD). For large W choose nf so finger width stays
   ~1–10 µm (and even nf for symmetric layout); total W is what the tables scale.
5. **Parasitics → poles.** Cgg, Cgs, Cgd from the sized point: mirror pole ≈ gm/(2π·ΣCgg),
   Miller cap from Cgd·(1+|Av|). Drain junction caps (Cdb) are **not** tabulated: take them from
   `point.py op`. Re-size and iterate 1–2 times.
6. **PVT.** `pvt` with the final W shows gm, gm/ID, gain, fT, V_GS spread at constant current
   (worst V_GS for headroom is usually ss/lo/−40 °C; worst gm/ID/gain usually hot).
7. **Netlist and simulate.** Use the instance syntax in `references/pdks.md`. Run `.op` (compare
   gm, gds, V_GS, VDSsat, ID against the table predictions), then AC/noise/transient and corners with
   the PDK model files. The tables are a starting point, never the verified result.

## Limits of the data (say so when they matter)

- **One V_DS (VDD/2) and V_SB = 0.** gm/gds and gds at other V_DS differ (often a lot at short L);
  devices with source above bulk (cascodes, stacked, source followers, PMOS in separate n-well tied
  elsewhere) see body effect: Vth rises and ID/W at a given V_GS falls. gmb/gm is at V_SB = 0.
- **W = 5 µm, nf = 1, no layout effects.** Narrow-width (< ~1 µm), multi-finger, LOD/WPE and
  junction effects are not in the tables; DSS devices include their SAB series resistors.
- **SKY130 tables use SkyWater's continuous models**, the library xschem uses by default
  (`$PDK_ROOT/sky130A/libs.tech/combined/sky130.lib.spice`): tables match it within 0.1 mV in tt, ss
  and ff (checked 2026-12-20). The older binned library in `libs.tech/ngspice/sky130.lib.spice` differs:
  tt within ~1 % (up to 2.5 % ID/W at V_GS = VDD), and its ss/ff spread is wider (V_GS at 1 µA/µm,
  L = 1 µm: nfet_01v8 46 vs 34 mV, pfet_01v8 76 vs 28 mV). Ask which library a design uses; with the
  binned one, treat SKY130 `pvt` spreads as optimistic. IHP and GF180 tables match their PDK
  libraries within ~1 mV / 0.1 % in all three corners.
- Temperature only at −40/27/125 °C (no interpolation); corners only tt/ss/ff (no sf/fs, no mismatch). `point.py` takes
  any temperature and all five corners: check sf and fs wherever an NMOS works against a PMOS (inverters, switches, level shifts).
- **Vth is the model's reported value at the bias**; for short, hot or fast PMOS it can be odd
  (e.g. SKY130 `pfet_01v8_lvt` L_min ff/125 °C: 0.03 V). Design with V_GS and VDSsat, use V_ov as a guide.
- No noise or mismatch in the tables: `point.py op` and `point.py mm` (IHP), else thermal noise from gm with γ, flicker
  and Pelgrom from the PDK/simulation (see `references/methodology.md`).

## How to report results

- Name PDK, device, corner/supply/temperature, L (grid or interpolated), gm/ID, and the table
  numbers used (ID/W, gm/gds, fT, caps), and show the arithmetic from spec to W.
- Label numbers as **table prediction** until a simulation confirms them; list what still needs
  simulation (corners in the real libraries, layout parasitics, Cdb, noise, mismatch).
- Round W/L to the PDK grid (5 nm for these PDKs) and respect L_min.

## Other files

- `references/methodology.md`: gm/ID relations, block-level sizing recipes, noise, mismatch, worked example.
- `references/pdks.md`: per-PDK netlist syntax (ngspice/xschem), corner names, op-point vector names,
  model paths, and what is wrong with the older gm/ID data repositories (do not use them).
- `scripts/point.py`: one device or switch at any bias, corner and temperature, with noise and mismatch (ngspice).
- `scripts/update_data.py`: refresh `data/` from the live site (`--check` compares versions).
- `scripts/selftest.py`: recomputes the 1260 datasheet figures from the tables (run after an update
  or if numbers look wrong; exits non-zero on a mismatch).
- `data/`: manifest.json, `<pdk>/sheet.json`, `<pdk>/<device>/<corner>-<supply>-<temp>.bin`
  (format in the `gmid.py` docstring and `manifest.json`).
