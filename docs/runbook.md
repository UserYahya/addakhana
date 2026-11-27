# Runbook: Addakhana on Toolforge

Commands assume the tool is called `addakhana`. Replace the name if yours differs.

## First-time setup

1. **Create the tool** at https://toolsadmin.wikimedia.org. Add 2–3 trusted WMBD maintainers, because maintainers can reach the data. Also create `addakhana-test` for staging.

2. **Push the code** to a public Git repository (Wikimedia GitLab or GitHub).

3. **Create the database** in ToolsDB. The name must **not** end in `_p`, because those databases are public.

   ```bash
   ssh login.toolforge.org
   become addakhana
   sql tools
   ```

   Then, inside the SQL shell:

   ```sql
   CREATE DATABASE `<TOOL_TOOLSDB_USER>__addakhana` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

   `<TOOL_TOOLSDB_USER>` is the `user` value in `~/replica.my.cnf`, for example `s12345`.

4. **Set the secrets** with `toolforge envvars create NAME VALUE`. Values are private, but variable names are visible.

   | Variable | Value |
   |---|---|
   | `DJANGO_SECRET_KEY` | A long random string |
   | `FIELD_ENCRYPTION_KEY` | A Fernet key. Keep a copy offline; without it, encrypted fields can't be read. |
   | `BACKUP_KEY` | A different Fernet key, also kept offline |
   | `DJANGO_ALLOWED_HOSTS` | `addakhana.toolforge.org` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://addakhana.toolforge.org` |
   | `TOOL_URL` | `https://addakhana.toolforge.org` |
   | `TOOL_CONTACT` | A contact page or address for the User-Agent |
   | `OAUTH_LOGIN_CLIENT_ID` / `OAUTH_LOGIN_CLIENT_SECRET` | From step 5 |
   | `OAUTH_PUBLISH_CLIENT_ID` / `OAUTH_PUBLISH_CLIENT_SECRET` | From step 5 |
   | `BREVO_WEBHOOK_TOKEN` | A random string, if Brevo is used |
   | `TOOL_TOOLSDB_USER` / `TOOL_TOOLSDB_PASSWORD` | Only if Toolforge does not already provide them; copy from `~/replica.my.cnf` |
   | `BACKUP_DIR` | Optional. Defaults to `$TOOL_DATA_DIR/backups` (the tool's home). |

5. **Register the two OAuth 2.0 consumers** at https://meta.wikimedia.org/wiki/Special:OAuthConsumerRegistration/propose/oauth2. Set "Applicable project" to `bdwikimedia` for both.

   | | Login consumer | Publishing consumer |
   |---|---|---|
   | Callback URL | `https://addakhana.toolforge.org/accounts/oauth/callback/` | `https://addakhana.toolforge.org/wiki/callback/` |
   | Grants | "User identity verification only, with access to real name and email address" | Basic rights + Edit existing pages + Create, edit, and move pages |
   | Review | Approved automatically | Reviewed by OAuth admins; register this one first |

   Staging needs its own pair on test.wikipedia.org. Also set `WIKI_BASE=https://test.wikipedia.org` for staging.

6. **Build and start.**

   ```bash
   toolforge build start https://<your-repo-url>
   toolforge jobs run migrate --command migrate --image tool-addakhana/tool-addakhana:latest --wait
   toolforge webservice buildservice start --mount=none
   toolforge jobs load jobs.yaml          # worker (continuous) + nightly backup
   ```

7. **First super admin.** Log in once through the web, then run:

   ```bash
   toolforge jobs run mkadmin --wait --image tool-addakhana/tool-addakhana:latest \
     --command "python manage.py shell -c \"from apps.accounts.models import User; u=User.objects.get(username='YourName'); u.is_superuser=u.is_staff=True; u.save()\""
   ```

   From then on, super admins can promote others under **ব্যবহারকারী**.

8. **Communities.** Run `python manage.py seed` as a one-off job to create the 12 WMBD communities. Then assign the chief coordinators under **সম্প্রদায় → … → সমন্বয়ক**.

9. **Providers.** Configure these under **সুপার অ্যাডমিন → সেটিংস**:
   - **Brevo:** API key and verified sender address. Authenticate WMBD's domain with SPF and DKIM. Set the webhook to `https://addakhana.toolforge.org/hooks/brevo/<BREVO_WEBHOOK_TOKEN>/`.
   - **MiM:** username, API key and sender ID. On the health page, use **বহির্গামী IP** to find Toolforge's outbound IP, have MiM whitelist it, and record it in Settings.
   - **Safety contact** email.

## Deploying a new version

```bash
toolforge build start https://<your-repo-url>
toolforge jobs run migrate --command migrate --image tool-addakhana/tool-addakhana:latest --wait
toolforge webservice buildservice restart
toolforge jobs restart worker
```

To roll back, build the previous git tag (`toolforge build start --ref <tag> <repo>`) and restart.

## Backups

- **Nightly job `backup`:** an encrypted file in `~/backups`, kept for 14 days. Check the last run on the health page ("backup").
- **Restore**, into an empty, migrated database:
  `python manage.py backup --restore ~/backups/<file>`
- **Test a restore every quarter** on `addakhana-test`.

## Keys

- **Rotating MiM or Brevo keys:** enter the new key in Settings. The old one is overwritten.
- **Rotating `FIELD_ENCRYPTION_KEY`:** not supported in place. It needs a re-encryption script. Keep the key safe instead.
- **OAuth secrets:** create new ones on Meta, update the envvars, restart the web service.

## If the MiM outbound IP changes

The health page shows a red "মেলেনি" next to **বহির্গামী IP**. Ask MiM to whitelist the new IP, then update **mim_whitelisted_ip** in Settings. Follow the cloud-announce mailing list for planned changes.

## Data breach

1. Rotate every key: Django secret key, OAuth secrets, MiM and Brevo keys.
2. Notify the Wikimedia Foundation immediately. This is required by the Cloud Services Terms of Use.
3. Notify Bangladesh's data protection authority if significant harm is likely (Personal Data Protection Act 2026, §20).
4. Tell the affected members.
5. Look in the audit log for `phone.reveal` and `registrations.export` around the time of the breach.

## Useful places

- **Logs:** the technical log viewer (সুপার অ্যাডমিন → কারিগরি লগ), plus `toolforge webservice logs` and `toolforge jobs logs worker`.
- **Failed messages:** সুপার অ্যাডমিন → বার্তা → "ব্যর্থগুলো আবার" (retry the failed ones).
- **Database admin (emergencies only):** `/django-admin/`, super admins only.
