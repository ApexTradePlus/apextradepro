# Gujarati Trader • Telegram lead tracking

**Sirf landing page lagana hai?** index.html apni hosting par upload karo. PageView aur TelegramJoinClick browser events chalenge. Is mode mein Lead event band hai. Purane page ki jagah ye file lagao aur GTM/Meta Event Setup Tool mein button par laga koi extra Lead rule bhi hatao.

**Confirmed joins Meta ko bhejne hain?** Neeche ka Python backend isi page ko serve karega. Make sure your site's consent settings govern both the pixel and server-side matching before going live.

1. Telegram mein BotFather se dedicated bot banao. Channel mein admin banao aur invite link banane ki permission do. Channel ka numeric ID (usually -100 se shuru) chahiye. Dedicated bot use karo kyunki registration us bot ka current webhook replace karta hai.
2. Python 3 hosting lo jisme public HTTPS aur persistent disk ho. ZIP extract karo. Start command extracted files wale folder se run karo. Environment variables hosting ke private settings mein add karo:

| Variable | Value |
|---|---|
| BOT_TOKEN | BotFather token |
| CHANNEL_ID | Numeric Telegram channel ID |
| PUBLIC_URL | Public HTTPS origin, e.g. https://your-domain.example |
| WEBHOOK_SECRET | A unique secret. Generate with python -c "import secrets; print(secrets.token_urlsafe(32))" |
| MEMBER_HASH_KEY | Generate a second secret with the same command. Keep it stable for duplicate protection. |
| DATABASE_PATH | SQLite file on a writable persistent disk, e.g. /data/joins.sqlite |
| PIXEL_ID | 4622523921294492 from your existing page, or change both the page and this value |
| META_ACCESS_TOKEN | Conversions API token for that dataset |
| META_GRAPH_VERSION | A version supported by your Meta app, in vNN.N format |
| META_TEST_EVENT_CODE | Optional code from Meta Test Events. Remove after testing. |

3. Install with `pip install gunicorn`. On Linux hosting, start with `gunicorn --bind "0.0.0.0:${PORT:-8000}" app:application`. Use one host with persistent disk. Proxy HTTPS requests to the application. Apply your host’s rate limit to /join to protect the Telegram invite API quota.
4. Run `python app.py` once using the same environment after the public service is reachable. Expect “Webhook registered”. Point your campaign at the app’s / page and retain the ad's fbclid query parameter across redirects.
5. Test with an account outside the channel. Click and close Telegram without joining: only TelegramJoinClick should appear from the button. Click again and join using the generated link: look for one server Lead in Meta Test Events. Leaving and rejoining should not send a second Lead for that account. Remove the test code and restart before running ads.

## What gets counted
The server creates a one-member invite valid for an hour and associates the landing-page browser’s Meta identifiers with it when available. It records the first confirmed membership transition for each human account through a recognized invite. A join request, bot user, existing member, or unrelated invite does not qualify. If Telegram invite creation fails, the original invite still opens; joins through that fallback are untracked. Telegram retry deliveries use the same Meta event ID. Keep the SQLite file and hash key when redeploying.

Events Manager can receive an event that Ads Manager does not attribute to a campaign. Missing browser identifiers can reduce matching. A forwarded invite can associate the join with the original click. Channel net growth also includes departures.
