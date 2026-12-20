# Public media on Cloudflare R2

Car type photos and CMS images go to a Cloudflare R2 bucket in production
(owner decision, 2026-12-20; see [decisions.md](decisions.md)). KYC documents
never go here: they stay in the private `kyc` storage.

## One-time set-up

1. In the Cloudflare dashboard open **R2 Object Storage** and create a bucket,
   for example `renten-media`. Location: Automatic.
2. Give the bucket a public address: bucket **Settings → Public access →
   Custom domains → Connect domain**, for example `photos.<your domain>`. The
   domain must be on Cloudflare. (The `r2.dev` address works for a quick
   test but is rate-limited; do not use it for the live site.)
3. Create an API token: **R2 → Manage API tokens → Create API token**,
   permission **Object Read & Write**, limited to this one bucket. Copy the
   Access Key ID and Secret Access Key (shown once) and the Account ID.
4. Set these on the server (never commit them):

   ```
   MEDIA_STORAGE=r2
   R2_ACCOUNT_ID=<account id>
   R2_BUCKET=renten-media
   R2_ACCESS_KEY_ID=<access key id>
   R2_SECRET_ACCESS_KEY=<secret access key>
   R2_PUBLIC_DOMAIN=photos.<your domain>
   ```

5. Restart the app, upload a photo on `/manage/cars/types/` and open the car
   page: the photo's address starts with `https://photos.<your domain>/`.

No CORS rule is needed: browsers upload to Renten, and Renten writes to R2.

## How it works

`renten.shared.storage.r2_storage()` builds the `default` storage for
django-storages' S3 backend against
`https://<account id>.r2.cloudflarestorage.com`. Public URLs are plain
(`querystring_auth` off) on `R2_PUBLIC_DOMAIN`. Every upload gets a new file
name, so files are sent with `Cache-Control: public, max-age=31536000,
immutable` and never overwritten. Development and tests do not use R2
(local disk and in-memory storage).

## Without R2

`MEDIA_STORAGE=disk` keeps media on the server at `MEDIA_ROOT`; the web
server (Caddy) must then serve that folder at `/media/` and it must be in
the backups.
