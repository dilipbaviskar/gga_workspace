# Automatic menu-frame labeling report

Local heuristics only; no VLM or GPU used.

## Counts

| Confidence | Frames |
|---|---:|
| high | 20 |
| medium | 47 |
| review | 115 |

| Needs | Frames |
|---|---:|
| click | 72 |
| click_anywhere | 0 |
| key | 31 |
| none | 0 |
| unknown | 79 |

Review images rendered: 115 (`checked/`, with contact sheets).

## Source agreement matrix

Entries count a compatible pair on frames where both sources reported a usable signal.

| Pair | Agree | Compared |
|---|---:|---:|
| brief / dom | 13 | 20 |
| brief / ocr | 0 | 0 |
| brief / oracle | 7 | 20 |
| dom / ocr | 0 | 0 |
| dom / oracle | 13 | 27 |
| ocr / oracle | 0 | 0 |

## Per-game timing and oracle findings

| Game | Seconds | Oracle | DOM candidates |
|---|---:|---|---:|
| asteroid_capitalist | 82.00 | unknown (no transition) | 0 |
| blarglike | 231.07 | unknown (no transition) | 0 |
| cavebots | 87.47 | unknown (no transition) | 0 |
| off_line | 12.50 | key | 0 |
| tb_2048 | 72.41 | unknown (no transition) | 2 |
| tb_arena | 137.50 | click | 1 |
| tb_asteroids | 90.69 | unknown (no transition) | 0 |
| tb_boulderdash | 68.86 | unknown (no transition) | 3 |
| tb_breakout | 93.29 | unknown (no transition) | 1 |
| tb_chess | 72.28 | unknown (no transition) | 22 |
| tb_delta | 12.70 | key | 16 |
| tb_gauntlet | 88.68 | unknown (no transition) | 9 |
| tb_hextris | 51.53 | key | 14 |
| tb_lanedef | 127.32 | click | 2 |
| tb_outrun | 180.64 | click | 83 |
| tb_pacman | 123.59 | unknown (no transition) | 2 |
| tb_pong | 108.48 | click | 11 |
| tb_roguelike | 10.83 | key | 0 |
| tb_roulette | 65.85 | unknown (no transition) | 79 |
| tb_snake | 12.53 | key | 11 |
| tb_tetris | 71.62 | unknown (no transition) | 6 |
| tb_tiny_platformer | 70.98 | unknown (no transition) | 4 |
| tb_tower_platformer | 66.92 | unknown (no transition) | 0 |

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
- `tb_arena_04_scoring.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_asteroids_01_landing.jpg` (kind: menu): no usable evidence
- `tb_asteroids_02_start.jpg` (kind: unknown): no usable evidence
- `tb_asteroids_03_play_1.jpg` (kind: play): no usable evidence
- `tb_asteroids_03_play_2.jpg` (kind: play): no usable evidence
- `tb_asteroids_03_play_3.jpg` (kind: play): no usable evidence
- `tb_asteroids_04_scoring.jpg` (kind: play): no usable evidence
- `tb_boulderdash_01_landing.jpg` (kind: unknown): no usable evidence
- `tb_boulderdash_02_start.jpg` (kind: unknown): no usable evidence
- `tb_boulderdash_03_play_1.jpg` (kind: play): no usable evidence
- `tb_boulderdash_03_play_2.jpg` (kind: play): no usable evidence
- `tb_boulderdash_03_play_3.jpg` (kind: play): no usable evidence
- `tb_boulderdash_04_scoring.jpg` (kind: play): no usable evidence
- `tb_breakout_01_landing.jpg` (kind: menu): no usable evidence
- `tb_breakout_02_start.jpg` (kind: unknown): no usable evidence
- `tb_breakout_03_play_1.jpg` (kind: play): no usable evidence
- `tb_breakout_03_play_2.jpg` (kind: play): no usable evidence
- `tb_breakout_03_play_3.jpg` (kind: play): no usable evidence
- `tb_breakout_04_scoring.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_delta_04_final_state.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_gauntlet_01_landing.jpg` (kind: menu): no usable evidence
- `tb_gauntlet_02_start.jpg` (kind: unknown): no usable evidence
- `tb_gauntlet_03_play_1.jpg` (kind: play): no usable evidence
- `tb_gauntlet_03_play_2.jpg` (kind: play): no usable evidence
- `tb_gauntlet_03_play_3.jpg` (kind: play): no usable evidence
- `tb_gauntlet_04_scoring.jpg` (kind: play): no usable evidence
- `tb_hextris_01_landing.jpg` (kind: menu): click conflicts with key
- `tb_hextris_02_start.jpg` (kind: unknown): click conflicts with key
- `tb_hextris_03_play_1.jpg` (kind: play): click conflicts with key
- `tb_hextris_03_play_2.jpg` (kind: play): click conflicts with key
- `tb_hextris_03_play_3.jpg` (kind: play): click conflicts with key
- `tb_hextris_04_final_state.jpg` (kind: play): click conflicts with key
- `tb_pacman_01_landing.jpg` (kind: menu): no usable evidence
- `tb_pacman_02_start.jpg` (kind: unknown): no usable evidence
- `tb_pacman_03_play_1.jpg` (kind: play): no usable evidence
- `tb_pacman_03_play_2.jpg` (kind: play): no usable evidence
- `tb_pacman_03_play_3.jpg` (kind: play): no usable evidence
- `tb_pacman_04_scoring.jpg` (kind: play): no usable evidence
- `tb_roguelike_04_scoring.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_roulette_01_landing.jpg` (kind: unknown): click target has no visual or effective box
- `tb_roulette_02_start.jpg` (kind: unknown): click target has no visual or effective box
- `tb_roulette_03_play_1.jpg` (kind: play): click target has no visual or effective box
- `tb_roulette_03_play_2.jpg` (kind: play): click target has no visual or effective box
- `tb_roulette_03_play_3.jpg` (kind: play): click target has no visual or effective box
- `tb_roulette_04_final_state.jpg` (kind: play): click target has no visual or effective box
- `tb_snake_01_landing.jpg` (kind: menu): click conflicts with key
- `tb_snake_02_start.jpg` (kind: unknown): click conflicts with key
- `tb_snake_03_play_1.jpg` (kind: play): click conflicts with key
- `tb_snake_03_play_2.jpg` (kind: play): click conflicts with key
- `tb_snake_03_play_3.jpg` (kind: play): click conflicts with key
- `tb_snake_04_scoring.jpg` (kind: defeat): rollout/defeat frame: only brief and OCR evidence allowed
- `tb_tiny_platformer_01_landing.jpg` (kind: unknown): no usable evidence
- `tb_tiny_platformer_02_start.jpg` (kind: unknown): no usable evidence
- `tb_tiny_platformer_03_play_1.jpg` (kind: play): no usable evidence
- `tb_tiny_platformer_03_play_2.jpg` (kind: play): no usable evidence
- `tb_tiny_platformer_03_play_3.jpg` (kind: play): no usable evidence
- `tb_tiny_platformer_04_scoring.jpg` (kind: play): no usable evidence
- `tb_tower_platformer_01_landing.jpg` (kind: unknown): no usable evidence
- `tb_tower_platformer_02_start.jpg` (kind: unknown): no usable evidence
- `tb_tower_platformer_03_play_1.jpg` (kind: play): no usable evidence
- `tb_tower_platformer_03_play_2.jpg` (kind: play): no usable evidence
- `tb_tower_platformer_03_play_3.jpg` (kind: play): no usable evidence
- `tb_tower_platformer_04_final_state.jpg` (kind: play): no usable evidence

OCR skipped: Tesseract executable is not installed.

Games with no DOM candidates: tb_asteroids, tb_roguelike, tb_tower_platformer.

## Source-rectangle accuracy checks

| Game | Oracle contains true centre | IoU | Result |
|---|---|---:|---|
| tb_arena | True | 0.803 | PASS |
| tb_lanedef | True | 0.632 | PASS |

Cavebots effective box contains (0.50, 0.42): False.

Public-game oracle results (reported, not asserted): asteroid_capitalist=unknown, blarglike=unknown, off_line=key.
