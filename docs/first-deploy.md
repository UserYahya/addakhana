# First deploy of Addakhana to Toolforge: copy-paste guide

Tool name: **addakhana**. Address: **https://addakhana.toolforge.org**

Do the steps in order. Anything in `<angle brackets>` is yours to fill in.

---

## 1. Create the tool

1. Go to https://toolsadmin.wikimedia.org → **Create new tool**.
2. Fill in:
   - **Name:** `addakhana`
   - **Title:** `Addakhana (আড্ডাখানা)`
   - **Description:** `Invite-only event registration for Wikimedia Bangladesh regional communities.`
   - **License:** GPL-3.0-or-later
3. Optionally add 1–2 trusted WMBD people as maintainers. Maintainers can read the tool's data.
4. Log out of Toolsadmin and back in, so your shell can `become addakhana`.

## 2. Register the two OAuth 2.0 consumers on Meta-Wiki

Form: https://meta.wikimedia.org/wiki/Special:OAuthConsumerRegistration/propose/oauth2

Register **B first**, because it is reviewed by people (usually a few days). A is approved automatically.

### A. Login consumer

| Field | Value |
|---|---|
| Application name | `Addakhana login` |
| Consumer version | `1.0` |
| Application description | `Login for Addakhana (https://addakhana.toolforge.org), an invite-only event registration tool for Wikimedia Bangladesh regional communities. Used only to identify members and read their confirmed email address so the tool can send event invitations and updates. It makes no edits. Privacy policy: https://addakhana.toolforge.org/privacy/` |
| This consumer is for use only by … | **unchecked** |
| OAuth "callback" URL | `https://addakhana.toolforge.org/accounts/oauth/callback/` |
| Allow consumer to specify a callback … as a prefix | **unchecked** |
| Contact email address | your Wikimedia account email |
| Applicable project | `bdwikimedia` |
| Client is confidential | **checked** |
| Allowed OAuth2 grant types | **Authorization code** only |
| Types of grants being requested | **User identity verification only, with access to real name and email address, no ability to read pages or act on a user's behalf** |
| Allowed IP ranges | leave the defaults |

> **Check the grant type twice.** The form also offers "User identity verification only, no ability to read pages…" without the words "real name and email address". If you pick that one, login works but members' email addresses are never sent to the tool, and the health page shows a red **লগইনে উইকি ইমেইল পড়া**. Grants can't be changed after approval: propose a new consumer (same name, version `1.1`) with the right grant, then replace `OAUTH_LOGIN_CLIENT_ID` / `OAUTH_LOGIN_CLIENT_SECRET` and restart.
>
> Wikimedia sends a member's email only if it is **confirmed** in their Special:Preferences.

### B. Publishing consumer

| Field | Value |
|---|---|
| Application name | `Addakhana wiki publishing` |
| Consumer version | `1.0` |
| Application description | `Lets coordinators and participants of Addakhana (https://addakhana.toolforge.org) publish event pages on bd.wikimedia.org (namespace কার্যক্রম) from their own accounts. Every edit is shown to the user as a diff and is saved only when they click "Publish"; nothing is edited in the background, and refresh tokens are not stored (the access token lives only in the user's session). Privacy policy: https://addakhana.toolforge.org/privacy/` |
| This consumer is for use only by … | **unchecked** |
| OAuth "callback" URL | `https://addakhana.toolforge.org/wiki/callback/` |
| Allow consumer to specify a callback … as a prefix | **unchecked** |
| Contact email address | your Wikimedia account email |
| Applicable project | `bdwikimedia` |
| Client is confidential | **checked** |
| Allowed OAuth2 grant types | **Authorization code** only |
| Types of grants being requested | **Request authorization for specific permissions** |
| Applicable grants | **Basic rights**, **Edit existing pages**, **Create, edit, and move pages** (nothing else) |
| Allowed IP ranges | leave the defaults |

After each submission, Meta shows the **client application key** (client ID) and **client application secret** **once**. Save all four values in your password manager straight away.

## 3. Push the code to a public repository

The build service builds from a public git repository: Wikimedia GitLab (preferred) or GitHub. Claude makes the commit and push once you say where.

## 4. Set up on Toolforge

```bash
ssh <your-shell-username>@login.toolforge.org
become addakhana
```

### 4a. Database (ToolsDB)

```bash
grep user ~/replica.my.cnf          # shows your tool's database user, e.g. s12345
sql tools
```

Then, inside the SQL shell, using that user name:

```sql
CREATE DATABASE `s12345__addakhana` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
exit
```

The name must **not** end in `_p`, because those databases are public. Toolforge passes the database user and password to the app automatically (`TOOL_TOOLSDB_USER` / `TOOL_TOOLSDB_PASSWORD`).

### 4b. Settings that aren't secret

```bash
toolforge envvars create DJANGO_ALLOWED_HOSTS "addakhana.toolforge.org"
toolforge envvars create DJANGO_CSRF_TRUSTED_ORIGINS "https://addakhana.toolforge.org"
toolforge envvars create TOOL_URL "https://addakhana.toolforge.org"
toolforge envvars create TOOL_CONTACT "https://addakhana.toolforge.org/privacy/"
toolforge envvars create SOURCE_URL "<public repository URL>"
```

### 4c. Secrets: always at the hidden prompt, never on the command line

Never put secrets on the command line: other users of the login server could see them, and they'd be saved in your shell history.

First generate three keys. This prints them once on your screen; copy each into your password manager:

```bash
python3 -c "import secrets,base64,os; print('DJANGO_SECRET_KEY    ', secrets.token_urlsafe(50)); print('FIELD_ENCRYPTION_KEY ', base64.urlsafe_b64encode(os.urandom(32)).decode()); print('BACKUP_KEY           ', base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Then create each envvar and paste its value at the hidden prompt:

```bash
toolforge envvars create DJANGO_SECRET_KEY
toolforge envvars create FIELD_ENCRYPTION_KEY
toolforge envvars create BACKUP_KEY
toolforge envvars create OAUTH_LOGIN_CLIENT_ID
toolforge envvars create OAUTH_LOGIN_CLIENT_SECRET
toolforge envvars create OAUTH_PUBLISH_CLIENT_ID
toolforge envvars create OAUTH_PUBLISH_CLIENT_SECRET
clear
```

> **Keep `FIELD_ENCRYPTION_KEY` and `BACKUP_KEY` safe offline.** Without them, encrypted data and backups can't be read. Losing them is not fixable.

The publishing consumer may still be in review at this point. In that case, create its two envvars later and restart. Login works without them.

### 4d. Build, migrate, start

```bash
toolforge build start <public repository URL>
toolforge build show                      # wait for: ok (Succeeded)
toolforge jobs run --image tool-addakhana/tool-addakhana:latest --command "migrate" --no-filelog --wait migrate
toolforge webservice buildservice start
toolforge jobs load jobs.yaml             # run from a clone of the repo, or copy jobs.yaml to the tool's home
toolforge webservice logs -f              # Ctrl+C when it looks healthy
```

`jobs.yaml` starts the background worker (emails, reminders) and the nightly encrypted backup.

### 4e. First super admin and the communities

1. Open https://addakhana.toolforge.org and log in once with your Wikimedia account.
2. Then run:

```bash
toolforge jobs run --image tool-addakhana/tool-addakhana:latest --no-filelog --wait seed --command "python manage.py seed"
toolforge jobs run --image tool-addakhana/tool-addakhana:latest --no-filelog --wait mkadmin \
  --command "python manage.py shell -c \"from apps.accounts.models import User; u=User.objects.get(username='<Your wiki username>'); u.is_superuser=u.is_staff=True; u.save()\""
```

3. In the app, go to **সুপার অ্যাডমিন → সেটিংস** and set:
   - **Email:** keep "কনসোল" until Brevo is ready, or choose "টুলফোর্জ মেইল রিলে" with `tools.addakhana@toolforge.org` as the sender.
   - **Safety contact email.**
   - **Leave all personal-data switches off** until the Cloud Services exception is approved.
4. Assign each community's chief coordinator under **সম্প্রদায় → … → সমন্বয়ক**.

## 5. Later (not needed for the first deploy)

- **Brevo:** account, verified sender on WMBD's domain (SPF/DKIM DNS records), API key in Settings, delivery webhook `https://addakhana.toolforge.org/hooks/brevo/<BREVO_WEBHOOK_TOKEN>/` (create that envvar first).
- **Cloud Services personal-data exception**, then MiM SMS (whitelist the IP shown on the health page).
- **Staging:** a second tool `addakhana-test` with its own consumers on test.wikipedia.org and `WIKI_BASE=https://test.wikipedia.org`.
