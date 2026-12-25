# Deployment

Checked on 25 December 2026. Recheck before relying on it.

## Choice
Only the finished website folder, `web/out/`, goes online. No repository, database, AI or API is needed.

| Service | Decision | Reason |
|---|---|---|
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | Use | Free, 100 GB and 1,000,000 requests a month. Over the limit the site is paused, not billed |
| [Render free](https://render.com/docs/free) | Leave out | Sleeps after 15 minutes, takes about a minute to wake, and its free database expires after 30 days |

## Vercel terms to know
From the [terms](https://vercel.com/legal/terms) of 19 October 2026:
- Hobby is only for "personal or non-commercial use". The terms do not define this or mention portfolios. Do not sell anything or run adverts on the site.
- Vercel may remove a Hobby project without notice, so keep a copy and screenshots.
- On Hobby, Vercel may use your content to train AI models unless you opt out in the team settings. Opt out before the first upload.

## Steps
1. The owner creates the account with an email address. No GitHub connection is needed.
2. The owner opts out of model training.
3. Build, scan for secrets, and list the exact files before uploading.
4. Upload `web/out/` only.
5. Test the public address on a phone and in a private window, then save screenshots.

## Take it offline
Delete the project in the Vercel dashboard.
