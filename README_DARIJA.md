# Maldino Tech — Pipeline Auto-Reels Instagram (100% Fabor)

Had l'projet kay-généri des vidéos motion graphics (`1080×1920`, `30fps`, musique **128 BPM** + **SFX**) w kay-postihom **automatiquement** f Instagram Reels via **GitHub Actions + Instagram Graph API** — **0 DH / mois**.

## Chno kayn f l'projet?
- `index.html` — vidéo **Système ABS** spéciale (intro disque frein + sparks + oscilloscope live)
- `template.html` — template réutilisable l'ga3 les vidéos l'okhrin (`turbo`, `esp`, `airbag`, `injecteurs`...)
- `topics.json` — liste d'sujets en Darija + captions + hashtags (koul nhar kay-akhod wa7ed `status: "ready"`)
- `generate_audio.py` — générateur musique tech 128 BPM + SFX (stdlib Python)
- `render.mjs` — rendu headless Chrome → MP4 (H.264 + AAC)
- `scripts/pick_next_topic.mjs` — kay-khtar sujet li jay
- `scripts/publish_instagram.mjs` — kay-posti l'Reel f Instagram Graph API
- `scripts/mark_posted.mjs` — kay-beddel `status` l `"posted"` bach ma y3awedch yposti nefs l'vidéo
- `.github/workflows/post_reel.yml` — scheduler quotidien (`18:30 UTC` = **19:30 / 20:30** waqt l'Maghrib)

---

## Étape 1 — Uploader l'projet l'GitHub (Fabor)
1. Sayeb repository jdid f GitHub (ex: `maldino-tech-reels`).
   > **Mouhim:** Khalli l'repo **Public** bach Instagram Graph API yqder y-telechargi l'MP4 men **GitHub Releases** bla authentification. (Ma t-7ett **ḥta secret** f l'code — les secrets kay-tdaro ghir f *GitHub Secrets*!)
2. Push had l'dossier kamel l'repo:
   ```bash
   git remote add origin https://github.com/<USERNAME>/maldino-tech-reels.git
   git branch -M main
   git push -u origin main
   ```

## Étape 2 — Njib `IG_USER_ID` w `IG_ACCESS_TOKEN` men Meta (Fabor)
1. Red l'compte Instagram dialek **Professionnel (Creator wla Business)** w rabto m3a **Page Facebook**.
2. Dkhol l [developers.facebook.com](https://developers.facebook.com) → **My Apps** → **Create App** → **Business**.
3. Zid produit **Instagram Graph API**.
4. F **Graph API Explorer** (wla **Business Settings → System Users** bach t-akhod token **permanent**):
   - Active had les permissions:
     - `instagram_basic`
     - `instagram_content_publish`
     - `pages_show_list`
     - `pages_read_engagement`
   - Jib **Access Token** (`IG_ACCESS_TOKEN`).
   - Jib **Instagram Business Account ID** (`IG_USER_ID`) b:
     `GET /me/accounts` → khod `page_id` → `GET /{page_id}?fields=instagram_business_account`

## Étape 3 — Zid les Secrets f GitHub
F repository dialek: **Settings → Secrets and variables → Actions → New repository secret**:
- `IG_USER_ID` = l'ID dial l'compte Instagram Business
- `IG_ACCESS_TOKEN` = l'token permanent men Meta

## Étape 4 — Test (Dry Run) w men ba3d Auto-Publish
1. Dkhol l'onglet **Actions → Auto-Post Maldino Tech Reel → Run workflow**.
2. Awel merra khalli `dry_run = true` bach t-chouf l'MP4 kay-trenda bla ma y-tposta (t-telechargih men **Artifacts**).
3. Mnin t-t2eked koulchi nadi, dir **Run workflow** b `dry_run = false` bach y-tposta awel Reel (`abs`).
4. Men ba3d, **koul nhar f 18:30 UTC**, GitHub Actions ghadi y-généri w y-posti l'Reel li jay men `topics.json` automatiquement!

## Kifach tzid sujets jdad?
Zid objet jdid f `topics.json` b `"status": "ready"` w `"template": "template.html"`, w dir `git push`.
