---

## ☁️ Run inside GitHub (no install on your PC)

You can run the bot on GitHub's servers using **GitHub Actions** (automated) or **GitHub Codespaces** (interactive).

### Option A — GitHub Actions (automatic, recommended)

1. Go to the repo → **Actions** tab → **Obby Bot** → **Run workflow**.
2. The workflow is already configured in `.github/workflows/obby-bot.yml`.
3. To change **how many runs** and **how long each run plays**, edit the top of that file:

```yaml
env:
  TOTAL_RUNS: "3"       # <-- how many runs
  PLAY_SECONDS: "60"    # <-- seconds per run
  PARALLEL: "1"         # <-- parallel browsers (keep 1)
