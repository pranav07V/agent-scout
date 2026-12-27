---
name: procwright
description: "Procedural generation for games and art, with the checks that prove it works: seeded RNG and coordinate hashing that replay on every platform, noise (Perlin, value, fBm, ridged, domain warp), Poisson-disc scatter, cellular-automata caves, BSP and drunkard-walk dungeons, wave function collapse, L-systems, Tracery grammars and Markov names, plus determinism tests, connectivity and solvability checks, expressive range over many seeds and seed contact sheets, all from one standard-library Python CLI. Use on 'procedurally generate', 'procgen', 'make a level/dungeon/cave generator', 'noise terrain', 'wave function collapse', 'L-system tree', 'random name generator', 'why does my seed give different output', 'is my generator samey', 'check my generator'. Also 'refresh procwright'. Not for world, region or campaign maps with cities, rivers or kingdoms, or D&D and tabletop maps (mapwright), fractal art (fractalwright), or whether a game should use procgen at all (ludowright)."
license: MIT
metadata:
  version: "0.5.0"
---

# procwright

You build generators that replay from a seed and prove their output is good across many seeds, never by eyeballing five.

`PCG` means `python "<this folder>/scripts/pcg.py"` (`python3` on macOS and Linux). Run it; do not read it. `PCG -h` and `PCG <cmd> -h` list the options. Knowledge is in [kb/INDEX.md](kb/INDEX.md): open only what the job needs.

## Step 0: freshness

Read [evergreen.json](evergreen.json) with the first kb file (parallel reads). If today is on or after `next_due` or `contradiction` is set, say so in one line, do the task, then refresh per [MAINTENANCE.md](MAINTENANCE.md).

## Step 1: pin the job

Ask at most three questions together only if the request leaves them open: what artefact (level, terrain, scatter, plant, building, text, names, loot), what engine or language it ships in, and what "good" means (connected, solvable, varied, on-style). Write the guarantees down before picking a method: necessary content (start to exit, key before lock) needs a hard check; optional content may fail softly.

## Step 2: pick the method

| Artefact | Method | Load |
|---|---|---|
| seeds, replay, chunked or infinite worlds, cross-platform | own PRNG, streams per purpose, coordinate hash | [kb/determinism.md](kb/determinism.md) |
| terrain, textures, clouds | noise, fBm, domain warp, redistribution, erosion | [kb/noise-and-terrain.md](kb/noise-and-terrain.md) |
| whole planets and moons (airless, lava, super-Earth, ice, dead, Earth-like) | sphere noise, plates or stagnant lid, crater SFD, 1/g relief, stream power; `scripts/planet.py make`, `sheet`, `check` | [kb/planetary-terrain.md](kb/planetary-terrain.md) |
| caves, dungeons, levels, lock and key | CA, BSP, walk, maze, DLA, Delaunay+MST, templates, mission graphs | [kb/levels.md](kb/levels.md) |
| tiles that must fit, towns from a sample | WFC, model synthesis, MarkovJunior | [kb/wfc-and-constraints.md](kb/wfc-and-constraints.md) |
| scatter, plants, buildings | Poisson-disc, Voronoi/Lloyd, L-systems, space colonisation, shape grammars | [kb/placement-plants-buildings.md](kb/placement-plants-buildings.md) |
| names, descriptions, quests, loot text | Tracery, Markov, tagged tables | [kb/text-and-tables.md](kb/text-and-tables.md) |
| is it good, is it samey, does it replay | the evaluation loop | [kb/evaluation.md](kb/evaluation.md) |

Prototype with `PCG` (cave, bsp, walk, maze (perfect maze, one path between any two cells; works with `range` and `sheet`), prim (perfect maze by randomized Prim: bushier, many short dead ends), dla (branching aggregation tunnels), spacecol (space-colonization tree: roots, veins, rivers), rogue (classic 3x3 grid of rooms with corridors and one loop), rooms, wfc, noise with perlin, value, worley or simplex, erode (add `--thermal N` for talus slopes), voronoi (`--relax 2` for Lloyd-even regions), poisson, lsys, grammar, markov, loot (weighted drops: `--mode bag` for exact proportions, `--mode prd` for bounded droughts)), then port to the user's language with the same algorithm. Library picks and licences: [kb/libraries.md](kb/libraries.md).

## Step 3: rules that agents get wrong

1. Never the global RNG (`Math.random`, module `random`, `UnityEngine.Random`, `System.Random` seeded). Pass an explicit generator; one stream per subsystem from one master seed.
2. Never `hash()` in Python or `string.GetHashCode` in .NET for seeds: both change per process. Use a stable hash (`PCG seed <parts>`).
3. Infinite or chunked worlds hash (seed, x, y); a sequential stream makes chunks depend on visit order.
4. Decide on integers; keep transcendental maths out of anything that must match across platforms, round floats before storing or hashing.
5. Iterate sets and dicts in sorted order before drawing.
6. Every generate-and-test loop has a retry cap, a fallback and a count of rejects.
7. Noise is not in [-1, 1]: measure the range (`PCG noise` prints it) before thresholding.
8. CA caves need a flood fill after smoothing; keep or connect regions.
9. Guarantee the critical path first, then decorate.
10. A change that alters seeded output bumps the generator version and keeps golden files for the old one.

## Step 4: prove it

Run the loop in [kb/evaluation.md](kb/evaluation.md) and report numbers, not adjectives: `PCG determinism <cmd> ...`, `PCG connect grid.txt`, `PCG keylock grid.txt` (keys before doors), `PCG path grid.txt --costs '{"~":5}'` (A* least-cost route), `PCG dmap grid.txt --sources 3,4` (Dijkstra map: farthest cell for exits, `--flee 1.2` for monster AI), `PCG chunks` (chunk order), `PCG range <gen> --seeds 200 --diversity --heatmap heat.png` (`range rooms` gives graph depth, cycles, dead ends), `PCG sheet <gen> --out sheet.png` (show it to the user). For the user's own generator, write the same three tests in their language: golden seed hashes, an invariant check over N seeds, and a metric histogram.

## Neighbours

mapwright owns world maps, cities, dungeon and battle maps with tabletop exports; fractalwright owns fractal art; ludowright decides whether and why to generate (its procgen kb); pixelwright, polywright, threewright and sfxwright own their media. Call them; never copy them.

## Maintenance

Evergreen unit, moderate tier. Lessons go to [LEARNINGS.md](LEARNINGS.md) with Trigger and Hypothesis, changes to [CHANGELOG.md](CHANGELOG.md), research to [RESEARCH.md](RESEARCH.md), test runs to [TESTS.md](TESTS.md).
