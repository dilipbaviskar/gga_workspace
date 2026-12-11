# Automatic menu-frame labeling report

Local heuristics only; no VLM or GPU used.

## Counts

| Confidence | Frames |
|---|---:|
| high | 4 |
| medium | 12 |
| review | 52 |

| Needs | Frames |
|---|---:|
| click | 24 |
| click_anywhere | 0 |
| key | 9 |
| none | 0 |
| unknown | 35 |

Review images rendered: 52 (`checked/`, with contact sheets).

## Source agreement matrix

Entries count a compatible pair on frames where both sources reported a usable signal.

| Pair | Agree | Compared |
|---|---:|---:|
| brief / dom | 2 | 3 |
| brief / ocr | 0 | 0 |
| brief / oracle | 2 | 4 |
| dom / ocr | 0 | 0 |
| dom / oracle | 2 | 5 |
| ocr / oracle | 0 | 0 |

## Per-game timing and oracle findings

| Game | Seconds | Oracle | DOM candidates |
|---|---:|---|---:|
| asteroid_capitalist | 82.81 | unknown (no transition) | 0 |
| blarglike | 66.54 | unknown (no transition) | 0 |
| cavebots | 87.87 | unknown (no transition) | 0 |
| off_line | 10.80 | key | 0 |
| tb_2048 | 69.25 | unknown (no transition) | 2 |
| tb_arena | 146.24 | click | 1 |
| tb_asteroids | 85.04 | unknown (no transition) | 0 |
| tb_boulderdash | 74.06 | unknown (no transition) | 3 |
| tb_breakout | 106.52 | unknown (no transition) | 1 |
| tb_chess | 79.40 | unknown (no transition) | 22 |
| tb_delta | 13.09 | key | 16 |
| tb_gauntlet | 89.76 | unknown (no transition) | 9 |
| tb_hextris | 52.35 | key | 14 |
| tb_lanedef | 131.53 | click | 2 |
| tb_outrun | 212.82 | click | 83 |
| tb_pacman | 149.19 | unknown (no transition) | 2 |
| tb_pong | 112.17 | click | 11 |
| tb_roguelike | 10.81 | key | 0 |
| tb_roulette | 68.67 | unknown (no transition) | 79 |
| tb_snake | 14.62 | key | 11 |
| tb_tetris | 72.24 | unknown (no transition) | 6 |
| tb_tiny_platformer | 71.61 | unknown (no transition) | 4 |
| tb_tower_platformer | 67.10 | unknown (no transition) | 0 |

## Frames requiring review

- `asteroid_capitalist_t0.jpg` (kind: menu): click target has no visual or effective box
- `asteroid_capitalist_t2.jpg` (kind: unknown): click target has no visual or effective box
- `tb_asteroids_t2.jpg` (kind: unknown): no usable evidence
- `cavebots_t0.jpg` (kind: menu): click target has no visual or effective box
- `tb_boulderdash_t0.jpg` (kind: menu): no usable evidence
- `tb_boulderdash_t2.jpg` (kind: unknown): no usable evidence
- `tb_breakout_t2.jpg` (kind: unknown): no usable evidence
- `tb_gauntlet_t2.jpg` (kind: unknown): no usable evidence
- `tb_hextris_t0.jpg` (kind: menu): click conflicts with key
- `tb_pacman_t0.jpg` (kind: menu): no usable evidence
- `tb_pacman_t2.jpg` (kind: unknown): no usable evidence
- `tb_roulette_t0.jpg` (kind: menu): click target has no visual or effective box
- `tb_snake_t2.jpg` (kind: unknown): click conflicts with key
- `tb_tiny_platformer_t0.jpg` (kind: menu): no usable evidence
- `tb_tiny_platformer_t2.jpg` (kind: unknown): no usable evidence
- `tb_tower_platformer_t0.jpg` (kind: menu): no usable evidence
- `tb_tower_platformer_t2.jpg` (kind: unknown): no usable evidence
- `cavebots_floor_off_f_0000.2.jpg` (kind: menu): click target has no visual or effective box
- `cavebots_floor_on_f_0000.2.jpg` (kind: menu): click target has no visual or effective box
- `cavebots_floor_on2_f_0000.2.jpg` (kind: menu): click target has no visual or effective box
- `cavebots_floor_on3_f_0000.2.jpg` (kind: menu): click target has no visual or effective box
- `tb_snake_t0.jpg` (kind: menu): click conflicts with key
- `tb_snake_r0020.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_snake_r0040.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_snake_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_snake_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_breakout_t0.jpg` (kind: menu): no usable evidence
- `tb_breakout_r0020.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_breakout_r0040.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_breakout_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_breakout_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_pong_r0020.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_pong_r0040.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_pong_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_pong_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_lanedef_r0020.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_lanedef_r0040.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_lanedef_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_lanedef_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_arena_r0030.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_arena_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_gauntlet_t0.jpg` (kind: menu): no usable evidence
- `tb_gauntlet_r0030.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_gauntlet_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_gauntlet_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_outrun_r0030.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_outrun_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_outrun_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_asteroids_t0.jpg` (kind: menu): no usable evidence
- `tb_asteroids_r0030.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_asteroids_r0060.jpg` (kind: unknown): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_asteroids_rlast.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed

OCR skipped: Tesseract executable is not installed.

Games with no DOM candidates: tb_asteroids, tb_roguelike, tb_tower_platformer.

## Source-rectangle accuracy checks

| Game | Oracle contains true centre | IoU | Result |
|---|---|---:|---|
| tb_arena | True | 0.803 | PASS |
| tb_lanedef | True | 0.632 | PASS |

Cavebots effective box contains (0.50, 0.42): False.

Public-game oracle results (reported, not asserted): asteroid_capitalist=unknown, blarglike=unknown, off_line=key.
