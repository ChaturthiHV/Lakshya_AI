# Free-plan limits (checked list)

Record the exact limit, the page you read, and the date for each row. **Re-check before the final demo.** Plans change often.
The rows below were copied from the team plan (checked on 15 November 2026 by whoever wrote the plan); they are not re-verified here, so confirm each one and add the link.

| Service | Limit that matters to us | Source page | Date checked by you | Our response |
|---|---|---|---|---|
| Neon (database) | 100 projects, 10 branches each, 100 CU-hours per project per month, 1 GB storage per project; writes over the storage limit fail | | | One project is enough. Use the **pooled** URL for the app and the **direct** URL for Alembic. Prepared statements are off (`prepare_threshold=None`). |
| Render (backend) | Free web services sleep after 15 minutes without traffic and take about a minute to wake | | | `daily_job.yml` wakes `/health` with retries before calling `/jobs/daily`. Warm the server before demos. Do **not** use Render's free Postgres (it expires after 30 days). |
| Vercel Hobby (frontend) | Personal, non-commercial use only | | | Fine for a college project; not for a paid product later. |
| Gemini API free tier | Lower rate limits meant for testing; what is free differs by model; content on the free tier may be used to improve Google products | | | Pick a model that lists a free tier in AI Studio and put it in `GEMINI_MODEL`. The consent text says this plainly. The copilot has its own rate limit (20 messages per 10 minutes per student). Only pseudonymous data is sent. |
| GitHub | Standard runners free in public repos; private repos get a monthly quota; protected branches, required reviews and CODEOWNERS are paid features for private repos on the free plan | | | Use a public repo after checking no data file holds personal information. |
| ESCO, O*NET, roadmap.sh | Licences not checked | | | Check before copying any skill list from them. |

Things the backend does about limits:
- the rate limiter and the copilot limiter live in memory, so they reset when the free instance restarts;
- tokens last 8 hours; there is no refresh token or password reset yet;
- the daily job is idempotent (a student already processed today is skipped), so a retry after a timeout is safe.
