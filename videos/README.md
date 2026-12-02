# Making a video

Each video lives in `videos/<slug>/`:

| file | what it is |
|---|---|
| `script.md` | narration, one line per shot: `[shot_key] text`, chapters as `## Title` |
| `video.json` | title, ElevenLabs voice/model, render job file, music credits |
| `shots.json` | render jobs for the GPU farm (camera moves, world, lighting) |

Commands are commit-message tags on `main`:

| tag | does |
|---|---|
| `[audition:<slug>]` | first lines in 4 voices (~800 credits): pick one, put its id in video.json |
| `[narrate:<slug>]` | whole script, one ElevenLabs request per chapter; cached, so unchanged chapters cost 0 |
| `[retake:<slug> 012 027]` | regenerate only those line ids |
| `[gpu]` | render `gpu/run.json` jobs on Kaggle GPUs + Lightning + 16 GitHub machines |
| `[kaggle]` / `[ghcpu]` | one tier only; `[kcollect]` re-downloads finished Kaggle output |

Narration lands on branch `voice-<slug>`, renders on the branch named in `gpu/run.json`.
Secrets: `ELEVENLABS_API_KEY`, `KAGGLE_USERNAME` + `KAGGLE_KEY`/`KAGGLE_API_TOKEN`, optional `LIGHTNING_API_KEY`.
