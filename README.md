# Arvin Bansal | Executive Security & Technology Leadership

Static website published with GitHub Pages from the `main` branch.

## Executive jobs page

`executive-jobs.html` lists USA-based executive cybersecurity roles (CISO, CIO, CEO, and related security leadership). Visitors load `data/executive-jobs.json`, which is refreshed once a day. Direct employer boards are distinguished from discovery/aggregator sources; market groups are matched only when a ticker is explicitly mapped and the relevant index proxy or exchange source succeeds. [Coverage and limitations](docs/executive-jobs-coverage.md).

Refresh listings locally:

```bash
python3 scripts/fetch_executive_jobs.py
```

The GitHub Actions workflow `.github/workflows/refresh-executive-jobs.yml` runs daily at 11:17 UTC, whenever source logic changes on main, and can also be started manually with **workflow_dispatch**. It needs permission to commit the updated JSON file:

1. Open **Settings → Actions → General**.
2. Under **Workflow permissions**, choose **Read and write permissions**.
3. Save.

Optional repository secrets, none required for the default sources:

- `HIMALAYAS_API_KEY`
- `JOBICY_API_KEY`
- `USAJOBS_API_KEY` and `USAJOBS_EMAIL`
- `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`

If every source fails, the workflow keeps the last good JSON and records `lastChecked` separately from `lastUpdated`.
