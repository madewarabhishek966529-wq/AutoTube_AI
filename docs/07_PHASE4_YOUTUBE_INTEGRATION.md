# Phase 4 — YouTube Integration (Day 10–11)

**Goal:** upload a validated MP4 to your channel, store the video ID, verify status. Free; no billing on the Google Cloud project.

## 4.1 One-time Google Cloud setup (do on your laptop)
1. console.cloud.google.com → New project `autotube`.
2. APIs & Services → Library → enable **YouTube Data API v3**.
3. OAuth consent screen: User type **External**. Add yourself as a test user while setting up.
4. Scopes: `youtube.upload` and `youtube.readonly`.
5. Credentials → Create → **OAuth client ID** → *Desktop app* → download JSON → save as `data/client_secret.json` (gitignored).
6. **Important:** go back to the consent screen and set publishing status to **In production**. In *Testing* status, refresh tokens for External apps expire in about 7 days, which silently kills a daily job. You'll see an "unverified app" warning when you log in — that's expected for personal use (re-check Google's current wording in the console).
7. Make sure the channel you authorize is the one you want (pick the right brand account in the consent screen).

## 4.2 Auth command (`youtube/auth.py`)
```python
from google_auth_oauthlib.flow import InstalledAppFlow
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]
flow = InstalledAppFlow.from_client_secrets_file(CLIENT_FILE, SCOPES)
creds = flow.run_local_server(port=8080, access_type="offline", prompt="consent")
# encrypt creds.to_json() with Fernet(FERNET_KEY) → data/yt_token.enc
```
`python -m autotube auth` runs this on a machine with a browser; then copy `yt_token.enc` to the server. `load_creds()` decrypts, refreshes if expired, re-saves. On `invalid_grant` raise `AuthError` (→ `FAILED_AUTH`, no retry).

## 4.3 Upload (`youtube/upload.py`)
```python
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

def upload(creds, path, v, publish_at_utc=None, private=False):
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
      "snippet": {"title": v.title[:100], "description": v.description, "tags": v.tags,
                  "categoryId": CATEGORY, "defaultLanguage": LANG},
      "status": {"privacyStatus": "private" if (publish_at_utc or private) else "public",
                 "selfDeclaredMadeForKids": False,
                 "containsSyntheticMedia": CONTAINS_SYNTHETIC},
    }
    if publish_at_utc:                       # e.g. "2026-12-02T13:30:00Z"; needs privacyStatus=private
        body["status"]["publishAt"] = publish_at_utc
    media = MediaFileUpload(path, mimetype="video/mp4", chunksize=8*1024*1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()           # wrap in tenacity for 5xx/network
    return resp["id"]
```
- Add `#Shorts` to the description (harmless, helps clarity). Vertical ≤3 min is treated as a Short.
- `hasPaidProductPlacement`: since Nov 16, 2026 it no longer defaults to false; if the API accepts the `paidProductPlacementDetails` part for your insert, set it to `false` explicitly (test it).
- Optional: after processing finishes, `thumbnails.set` for Shorts (supported since Nov 3, 2026).
- Set `containsSyntheticMedia=true` when the video contains realistic altered/synthetic content as YouTube defines it. Stock footage + TTS narration usually isn't "realistic altered," but read YouTube's current disclosure rules and decide consciously.

## 4.4 Status check (`youtube/status.py`)
After upload: poll `videos.list(part="status,processingDetails", id=...)` every 30 s up to ~10 min. Record `uploadStatus`, `privacyStatus`, `rejectionReason`/`failureReason`. Mark `PUBLISHED` only when `uploadStatus=processed` and privacy matches intent (or `SCHEDULED` if `publishAt` set).

## 4.5 Error handling table
| API result | Class | Action |
|---|---|---|
| 5xx, network, `backendError` | retryable | backoff |
| `quotaExceeded` / `uploadLimitExceeded` | next-day | `RETRY_PENDING` tomorrow |
| `invalid_grant`, 401 | auth | `FAILED_AUTH`, alert, stop |
| 400 invalid metadata | content | log body, fix title/tags, one retry |
Before every upload: **if `youtube_video_id` already set → skip** (idempotency).

## 4.6 Test plan
1. First real test: upload a throwaway video as `private`. Confirm it appears in Studio.
2. Test `publishAt` ~15 min ahead; confirm it flips to public.
3. Check the resulting visibility yourself (don't assume — the quota/private rules have changed before).
4. Unit-test the retry classifier with fake `HttpError`s.

## Definition of done
Throwaway video uploaded, ID stored, status verified, token refresh works after deleting the access token from the file.

## Prompt to paste
> Implement Phase 4 from docs/07_PHASE4_YOUTUBE_INTEGRATION.md. Encrypt the token with Fernet. Add a `--dry-run` that skips upload. Never log credentials. Classify errors exactly as in the table.
