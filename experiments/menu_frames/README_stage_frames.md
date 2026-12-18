# Stage frames (added)
114 frames (19 testbed games x landing/start/3 play/end) captured with Playwright, named `<game>_<phase>.jpg`
(`01_landing`, `02_start`, `03_play_1..3`, `04_scoring` or `04_final_state`).
Their labels.json entries carry extra fields `game` and `phase`; `needs` comes from a one-input-vs-idle test (see sources.capture).
The original 68 entries/frames, `checked/` overlays and auto_label_report.md are unchanged (report counts cover the original 68 only).
`kaggle/menu_frames_dataset/` outside this folder is NOT updated.
