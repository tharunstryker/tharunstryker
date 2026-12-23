<p align="center">
  <img src="https://github.com/tharunstryker/tharunstryker/blob/assets/header.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="tharunstryker. I build drift detectors for machine learning. This page runs one on me. Duffy, animated, reacts to the current status." width="100%">
</p>

<p align="center">
  <a href="https://pypi.org/project/psiwatch">psiwatch on PyPI</a>
  &nbsp;·&nbsp;
  <a href="https://github.com/tharunstryker/psiwatch">source</a>
  &nbsp;·&nbsp;
  <a href="https://github.com/tharunstryker/lora-img2img-kit">lora-img2img-kit</a>
</p>

- **What I do:** I maintain [psiwatch](https://github.com/tharunstryker/psiwatch), a drift detector for machine learning, and build open-source AI tools like [lora-img2img-kit](https://github.com/tharunstryker/lora-img2img-kit).
- **What I use:** Python, JavaScript, TypeScript, Bash · Supabase, PostgreSQL, Vercel, GitHub Actions · LLM APIs, embeddings. Built partly on a phone, in Termux.
- **Say hi:** questions or ideas? [Open an issue on psiwatch](https://github.com/tharunstryker/psiwatch/issues). <!-- Add your email or LinkedIn here, for example: [Email](mailto:you@example.com) · [LinkedIn](https://www.linkedin.com/in/you) -->

> **New here?** Twice a day a GitHub Action points a drift detector, the kind psiwatch is, at my own commit history and redraws the panels below. Nothing here is typed in by hand. The colour is a mood ring for my coding habits: **red just means my habits shifted lately, not that anything is broken.**

The girl is **Duffy**, and she reads the result. Green means nothing moved and she's relaxed. Yellow means something is drifting and she's pointing at the screen. Red means a regime change and she's panicking. Each colour has two reactions, and they swap every day. The little dancers on the panels rotate daily too.

<p align="center">
  <img src="https://github.com/tharunstryker/tharunstryker/blob/assets/drift-clock.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="Radial chart of the hours I commit, before versus the last 90 days, with the PSI score." width="100%">
</p>

<p align="center">
  <img src="https://github.com/tharunstryker/tharunstryker/blob/assets/language-chart.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="Languages in all my repos versus the languages of my last 90 days of commits, with a PSI score." width="100%">
</p>

<details>
<summary><b>Tap to open: daily activity (control chart)</b></summary>

<br>

<p align="center">
  <img src="https://github.com/tharunstryker/tharunstryker/blob/assets/control-chart.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="Control chart of daily contributions with the mean and an upper limit." width="100%">
</p>

</details>

<details>
<summary><b>Tap to open: when my commits moved (heatmap)</b></summary>

<br>

<p align="center">
  <img src="https://github.com/tharunstryker/tharunstryker/blob/assets/heatmap.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="Heatmap of weekday against hour showing where my recent commits grew or shrank compared with before." width="100%">
</p>
</details>

<details>
<summary><b>How to read these</b></summary>

<br>

**Drift clock.** Each spoke is one hour of the day (IST, midnight at the top). The blue outline is where my commits landed over the 275 days before the recent window. The green fill is the last 90 days. If the fill sticks out where the outline doesn't, my habits moved.

**PSI** (Population Stability Index) compares two shares: `sum((recent - baseline) * ln(recent / baseline))` over bins. On the clock the bins are 3-hour blocks, on the language chart they are languages. Under 0.10 is stable (green), 0.10 to 0.25 is drifting (yellow), above 0.25 is a regime change (red). *Top driver* is the block that added most to the score. The header shows this same number.

**Control chart.** Daily contributions with their mean and an upper limit at mean + 3 sigma, the way a factory tracks a process. A day above the limit is flagged in amber. A shaded band is a gap of seven or more days with nothing.

**Language drift.** Each row is a language. The green bar is its share of my last 90 days of commits, the black tick is where it stood over the 275 days before, and the blue outline is its share of all the code in my repos, with the size beside it. Each commit is split across the languages of the repo it landed in. The PSI compares the tick with the bar, before against now, like the clock does, so a bar far to the right of its tick means I'm writing more of that language than I used to. The outline is for reference: it shows what I've already built. HTML, CSS and notebooks are left out because they're often generated, and small languages are grouped as "Other".

**Heatmap.** Each cell is a weekday and a 3-hour block (IST). Green means a bigger share of my last 90 days of commits landed in that slot than in the 275 days before, blue means a smaller share, and the cells with the biggest changes show the change in percentage points. The big number is how much of my activity moved to a different slot.

**Honest limits.** The clock counts the commits GitHub's search returns for my account, so private repos only count if my token can read them. A few hundred commits is a small sample, so treat every PSI here as a toy with real maths, not a verdict. A day counts at most 4 commits, so one huge upload can't turn the page red, and every commit the scan has seen is remembered for a year, so a bad API day can't rewrite my baseline. The language chart skips forks, uses GitHub's byte counts (other generated files can still look big), and only matches commits to repos whose languages it could read. The code is in [`scripts/build_profile.py`](./scripts/build_profile.py). If GitHub's API fails, the panels keep the last good scan and say "stale" instead of making numbers up.

**Where the images live.** The Action publishes generated images to a throwaway `assets` branch and refreshes these image URLs on each scan to bypass GitHub's image cache.

</details>

<br>

<a href="https://github.com/tharunstryker/psiwatch"><img src="https://github.com/tharunstryker/tharunstryker/blob/assets/card-psiwatch.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="psiwatch: zero-dependency drift detection for ML. pip install psiwatch." width="100%"></a>

<a href="https://github.com/tharunstryker/lora-img2img-kit"><img src="https://github.com/tharunstryker/tharunstryker/blob/assets/card-naeris.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="lora-img2img-kit: open-source repo." width="100%"></a>

<img src="https://github.com/tharunstryker/tharunstryker/blob/assets/card-lab.svg?raw=true&v=4d7d1fc128a7c4404f2317723eb63dbedcce1cc7" alt="In the lab: my other public repos." width="100%">
