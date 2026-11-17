---
name: project-claude-hq
description: "Claude HQ web app at C:\\Users\\ADMIN\\claude-hq - how to run it, what exists, decisions made"
metadata:
  node_type: memory
  type: project
  originSessionId: bf8a43c9-dfa0-4256-ac4d-587cd0d11c4f
  modified: 2026-11-04T04:20:17.359Z
---

Claude HQ (C:\Users\ADMIN\claude-hq) visualizes Claude Code agents as Claude mascots in a futuristic isometric rooftop office. Stack: PixiJS + React + Vite (UI, 127.0.0.1:5173), Node bridge using the Claude Agent SDK (127.0.0.1:4317). Built in phases; phases 1-3 plus the Preview tab are done as of 2026-11-03. Still missing: agent detail panel, wardrobe/agent creator, timeline replay, stats board, responsive polish.

**Decisions by the user:** localhost only; every file write and shell command must be approved one by one; Preview tab inside the app; the Designer agent uses only the `ui-ux-pro-max` skill (installed globally, needs Python, installed 3.12 under %LOCALAPPDATA%\Programs\Python\Python312) plus `ecc:design-system` as the audit skill. Other ECC design skills were dropped on purpose.

**How to run:** `npm run server` (demo) or `npm run server:live` (real Claude Code, costs about $0.25-0.8 per run); `npx vite`; open http://127.0.0.1:5173/?token=<printed token>. Python must be on PATH when the bridge starts so skills can run it.

**Why:** records choices the code does not show. **How to apply:** do not re-add dropped design skills or loosen the approval flow without asking. Related: [[user-beginner-vietnamese]].

- 2026-11-03: UI redone as light Minimalism/Swiss theme (ui-ux-pro-max: primary #7C3AED, accent #EC4899, bg #FAF5FF, fonts Outfit + Work Sans). Replaced the earlier cyberpunk neon look at the user's request.

- 2026-11-04: Phase 3 done: click an agent (canvas or roster button) opens a right-side sheet with tabs Xem truoc / Thong ke / <agent>; pure helpers in src/ui/insights.ts (tests/insights.test.ts). Sky got birds, balloon, blimp, turbines, sun rays. Still to do: wardrobe/agent creator, timeline replay, day-night cycle, one-command start, mobile check.

- 2026-11-04: Rest of phase 3 done: timeline replay (store.setReplay, src/ui/Timeline.tsx, helpers in timelineMath.ts - NOT timeline.ts, Windows is case-insensitive), wardrobe tab (agent_registered event + role_changed, local to the screen), day/night/auto (Stage.setTimeMode, saved in localStorage), npm start / npm run start:live (scripts/start.mjs), mobile layout checked at 390px. Not verified: auto day-night over a full cycle, npm start end to end, live mode with these features.

- 2026-11-04 (later): User sent a reference image (top-down pixel-art office, cubicle rooms, café on the left, agent cards at the bottom) and asked to replace the whole look. Done: scene is now TOP-DOWN (not isometric): src/scene/layout.ts (map 44x24 tiles of 32px, rooms, desks, doors, café spots), Office.ts, props.ts, shapes.ts; Character.ts redrawn top-down (same Claude mascot + outfits, walks, sits back-to-viewer at desk); AgentLayer.ts: idle >5s -> walks to café, work -> back to desk (chair pulls out); agent names (store.nameOf/setName, saved in localStorage 'hq-names'); total tokens in the top bar; dark UI with agent cards at the bottom. Backup of the isometric version: C:\Users\ADMIN\claude-hq-backup. Old isometric files still in src (iso.ts, zones.ts, furniture.ts + tests iso/furniture) - deletion pending user's OK. Sky.ts was deleted with OK.

- 2026-11-05: User dropped the outside scenery: stage is now black and only the office interior is decorated (src/scene/Office.ts + furniture.ts; Sky.ts is no longer used, deletion pending user's OK). Day/night now means bright/dim office lights. Added A* walking around furniture (src/engine/path.ts, tests path/furniture), POST /mode + clickable DEMO/LIVE pill (confirm before LIVE), bottom sheet on phones, auto low-quality mode (FPS watch, or ?quality=low), npm start verified. Remaining gaps vs original plan: wardrobe outfit preview/layer picking, perf pooling, live mode with new features untested, ecc:design-system audit never run.
