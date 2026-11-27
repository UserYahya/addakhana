# আড্ডাখানা (Addakhana): invite-only events for WMBD regional communities

**Project plan, v0.2 (draft for review)** · 27 November 2026
v0.2: hosting on Toolforge; Brevo as an email option; no bot (every wiki edit is made from the person's own account after review); members can propose events for coordinator approval.
Working name: *আড্ডাখানা / Addakhana* ("the place where adda happens"). See [Open questions](#20-open-questions-for-you) for other name options.

---

## Contents

1. [Summary](#1-summary)
2. [Research findings](#2-research-findings)
3. [Goals and non-goals](#3-goals-and-non-goals)
4. [Roles and permissions](#4-roles-and-permissions)
5. [Requirements traceability](#5-requirements-traceability)
6. [Key user flows](#6-key-user-flows)
7. [Event lifecycle](#7-event-lifecycle)
8. [On-wiki page integration](#8-on-wiki-page-integration)
9. [Notifications: email and SMS](#9-notifications-email-and-sms)
10. [Safety and privacy design](#10-safety-and-privacy-design)
11. [Architecture and tech stack](#11-architecture-and-tech-stack)
12. [Data model](#12-data-model)
13. [Super admin: technical logs and health](#13-super-admin-technical-logs-and-health)
14. [UI and visual design direction](#14-ui-and-visual-design-direction)
15. [Security](#15-security)
16. [Testing strategy](#16-testing-strategy)
17. [Hosting and operations](#17-hosting-and-operations)
18. [Delivery phases](#18-delivery-phases)
19. [Risks and mitigations](#19-risks-and-mitigations)
20. [Open questions for you](#20-open-questions-for-you)
21. [Before we write code: setup checklist](#21-before-we-write-code-setup-checklist)
- [Appendix A: wikitext the tool will write](#appendix-a-wikitext-the-tool-will-write)
- [Appendix B: sample notification texts](#appendix-b-sample-notification-texts)
- [Appendix C: glossary](#appendix-c-glossary)

---

## 1. Summary

Wikimedia Bangladesh (WMBD) regional communities announce offline meetups on bd.wikimedia.org, for example [কার্যক্রম:ঢাকা উইকিমিডিয়া মিটআপ, নভেম্বর ২০২৬](https://w.wiki/39mDb). Anyone on the internet can read the page, see the venue and time, and add their own name to the participant list. For safety, communities want these events to become **invite-only**:

- Only people a coordinator has added to a community can see that community's events.
- Venue and exact time are shared only with members, never on the public wiki page before the event.
- The public wiki page still exists (it is the community's record and reporting tool), but before the event it shows only safe information. After the event the tool prepares the date, venue, participants and meeting notes, and a coordinator publishes them after review.

Addakhana is a web app where members log in with their Wikimedia account, keep a small profile (phone, email, photo consent), and register for upcoming events with one click. Members can also propose events for coordinators to approve. Coordinators create and approve events, manage members, ask registration questions and send email (via Brevo or Toolforge's mail relay) or SMS (via MiM SMS). Wiki edits are made from each person's own account after they review them. Super admins run communities, providers and logs. The tool runs on Toolforge.

---

## 2. Research findings

### 2.1 Regional communities of WMBD

Source: [আঞ্চলিক সম্প্রদায়সমূহ/নির্দেশিকা](https://bd.wikimedia.org/wiki/আঞ্চলিক_সম্প্রদায়সমূহ/নির্দেশিকা), [Meta: Wikimedia Bangladesh](https://meta.wikimedia.org/wiki/Wikimedia_Bangladesh), category pages on bd.wikimedia.org.

| Facts that shape the design | Design consequence |
|---|---|
| Each community has **1 chief coordinator (প্রধান সমন্বয়ক)** and **up to 4 deputy coordinators (সহ-সমন্বয়ক)**. Member count is unlimited. | Two coordinator roles. The system enforces "1 chief, at most 4 deputies" (configurable by super admin). |
| Approved (`বিষয়শ্রেণী:অনুমোদিত আঞ্চলিক সম্প্রদায়`): **Dhaka, Chattogram, Cumilla, Chandpur, Mymensingh, Rajshahi**. | Seed data for launch. |
| Proposed (`বিষয়শ্রেণী:প্রস্তাবিত উইকিমিডিয়া সম্প্রদায়`): **Khulna, Gazipur, Netrokona, Barishal, Sylhet, Santali**. | A community has a status: approved / proposed / inactive. |
| The **Santali community is language-based**, not geographic. | A community has a *kind* (regional / language / thematic); district and division are optional. |
| Each community has its own page and sub-pages on bd.wikimedia.org (`/দায়িত্ব` for roles, `/চিত্রশালা` gallery, `/কার্যক্রম` activities) and a Commons category. | Store `wiki_page` and `commons_category` per community; use Commons photos for headers. |
| Communities must follow the Friendly Space Policy, the regional community code of conduct and the Wikimedia trademark and visual identity guidelines, and report activities on-wiki. | Code-of-conduct acceptance before first registration; on-wiki reporting stays (Section 8). |
| Some events are joint (e.g. `ঢাকা উইকিমিডিয়া সম্প্রদায়ের যৌথ কার্যক্রম`), and the infobox has `আয়োজক ১/২/৩`. | An event has one owner community and up to two co-organiser communities, whose members can also see it. |

### 2.2 How events work on-wiki today

Source: the example page's wikitext and its templates (saved in [`research/`](research/)).

- **Namespace:** `কার্যক্রম:` (ns 106). Older events used `আড্ডা:` (102), `কর্মশালা:` (100) and `ফটোওয়াক:` (104). New pages should use `কার্যক্রম:`.
- **Title convention:** `কার্যক্রম:<community> উইকিমিডিয়া মিটআপ, <Bangla month> <Bangla year>`, e.g. `…মিটআপ, নভেম্বর ২০২৬`.
- **Infobox:** `{{তথ্যছক কার্যক্রম}}`. Parameters actually used by the template code: `ধরন` (মিটআপ/আড্ডা/সমাবেশ/ফটোওয়াক/কর্মশালা/প্রতিযোগিতা/অন্যান্য), `কার্যক্রমের স্থান` (অফলাইন/অনলাইন/অনলাইন ও অফলাইন), `শিরোনাম`, `উপশিরোনাম`, `আয়োজক ১–৩`, `সহযোগী`, `দিন`, `মাস`, `বছর`, `শুরুর/সমাপ্তির ঘণ্টা/মিনিট`, `জোনস্ট্যাম্প`, `ভেন্যু`/`স্থান`, `অবস্থান`/`ঠিকানা`, `জেলা`, `বিভাগ`, `গুগল মানচিত্র …`, `যোগাযোগের ব্যক্তি ১–৩` (+ `মোবাইল`), `ব্যবহারকারী নাম ১–৩`, `ইমেইল ১–৩`, online fields (`প্লাটফর্ম`, `জুম …`, `গুগল মিট মিটিং-কোড`, `আইআরসি চ্যানেল`, `যোগদানের তথ্য`), `ফেসবুক ইভেন্ট পাতার আইডি`, `টুইটার হ্যাশট্যাগ`/`হ্যাশট্যাগ`, `পূর্ববর্তী মিটআপ`, `পরবর্তী মিটআপ`. (`ভেন্যু কোড` appears on pages but the template ignores it.)
- **Participants:** a numbered list of `{{অংশগ্রহণকারী|নাম=…|ব্যবহারকারী=…}}` that people add themselves. The template links to the user page on Meta.
- **Sections:** `কার্যবিবরণী` (agenda), `অংশগ্রহণকারী`, and in the skeleton also `চিত্রশালা` (with `{{কমন্স বিষয়শ্রেণী}}`) and `সংবাদ ও ব্লগ`.
- **Upcoming marker:** `[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]`.

**Template behaviour that matters for hiding information** (from the template source):

| Field | What the template does | What the tool must do before the event |
|---|---|---|
| `দিন` | Renders `{{{দিন\|1}}}`. **If the parameter is missing it shows "১"**, which is a wrong, misleading date. | Always write `দিন =` (present but empty). |
| `মাস`, `বছর` | Used in the date line **and in category names**. | Write real month and year (the page title already shows them). Writing "জানানো হবে" here creates junk categories such as `জানানো হবে সালে অনুষ্ঠিত আড্ডা`, which the example page has. |
| `শুরুর ঘণ্টা` | The time line is shown only if this is set. | Leave empty. |
| `ভেন্যু` / `স্থান` | Always rendered as "স্থান: …, <জেলা>". | Write a placeholder: `নিবন্ধিত সদস্যদের জানানো হবে`. |
| `অবস্থান` / `ঠিকানা`, map fields | Shown only if set. | Leave empty. |
| `… মোবাইল` | Shown only if set. | Never write phone numbers to the wiki. |

**Problems with the current workflow, which the tool solves:**
1. Anyone can see the venue and time and add themselves, so there is no vetting.
2. Page history is permanent. A venue typed into the page once stays visible in history even if it is removed later.
3. Placeholder dates create broken categories (see above).
4. There is no record of who actually attended versus who signed up, no reminders, and no way to reach participants when the time changes.

### 2.3 Existing tool: CampaignEvents (Event registration)

The WMF's [CampaignEvents](https://www.mediawiki.org/wiki/Extension:CampaignEvents) extension is **already enabled on bd.wikimedia.org**: the `ইভেন্ট:` namespace (1728), and [বিশেষ:AllEvents](https://bd.wikimedia.org/wiki/Special:AllEvents). One event uses it so far ("উইকিমিডিয়া কমন্স কর্মশালা, সেপ্টেম্বর ২০২৬", 28 participants). So we checked whether it could do the job before building anything.

| Need | CampaignEvents today | Gap |
|---|---|---|
| Only community members can see an event | Event pages are public wiki pages and listed globally on Special:AllEvents. The only way off the list is marking it a "test event". | **Missing.** This is the core requirement. |
| Venue and time hidden from the public | Date, time and location are public. Only the meeting URL and chat link are limited to registrants. | **Missing** |
| Private participant list | Yes: a "private registration" option, visible to organisers and sysops. | Partial; we also want it hidden until the event ends, then published. |
| Custom questions (diet etc.) | No. Five fixed questions only (gender, age, profession, confidence, affiliation), hard-coded in the source. | **Missing** |
| Phone numbers and SMS | No | **Missing** |
| Notify date or time changes | Organisers can send plain-text wiki email to participants (only those with email enabled; the organiser's address is revealed). | Partial |
| Capacity, waitlist, approval | No; only an open/closed switch | **Missing** |
| Check-in and attendance | No | **Missing** |
| Roles (chief/deputy, per community) | A flat organiser list; on bd.wikimedia.org any autoconfirmed user can organise. | **Missing** |
| Photo consent | No | **Missing** |
| Contribution stats, P&E Dashboard link | Yes | Not needed for meetups. |

**Conclusion:** CampaignEvents is built for open, public, mostly online campaigns. It cannot express "invite-only with a hidden venue", so a separate tool is justified. We keep compatibility in mind: if CampaignEvents later gains private events, events from our tool could be mirrored there.

### 2.4 Wikimedia login (OAuth 2.0) and APIs

Sources: [Extension:OAuth](https://www.mediawiki.org/wiki/Extension:OAuth), [OAuth/For Developers](https://www.mediawiki.org/wiki/OAuth/For_Developers), [OAuth app guidelines](https://meta.wikimedia.org/wiki/OAuth_app_guidelines), the OAuth extension source code and Wikimedia production config.

**Endpoints:** `https://<wiki>/w/rest.php/oauth2/authorize`, `/oauth2/access_token` and `/oauth2/resource/profile`. They work on meta.wikimedia.org and on bd.wikimedia.org. The token goes in an `Authorization: Bearer` header. PKCE is required for public clients; we use it anyway.

**Profile response:** `sub` (the **central user ID**, stable across renames), `username`, `editcount`, `confirmed_email`, `blocked`, `registered`, `groups`, `rights`, `grants`. `email` is included **only** if the consumer has the "identity + private info" grant or a grant containing `viewmyprivateinfo`. It is an empty string if the user hasn't confirmed their email. Real names are hidden on Wikimedia wikis, so `realname` is always empty, which is why we ask for a display name ourselves.

**Email plus edit rights:** the registration form offers three exclusive types: identity only, identity + email ("authonlyprivate"), or specific grants. A single "specific grants" consumer *can* get both the email (via the "Access private information" grant) and edit grants, but the review differs:

| Consumer type | Review | Fits |
|---|---|---|
| Identity + email only | **Approved automatically** | Login for everyone |
| Grants for editing | **Manual review by OAuth admins.** Our measurement of Meta's log (Aug–Nov 2026): median about 3 days, middle half 9.5 hours to 9 days, slowest 37 days | Coordinators, hosts and participants who publish to the wiki |

**Decision: two consumers, both limited to bd.wikimedia.org** ("Applicable project" = `bdwikimedia`):
1. **`Addakhana login`**: identity + email. Every member uses this. It has no edit rights, so ordinary members never give the tool power over their wiki account. It is approved automatically, so work can start immediately.
2. **`Addakhana wiki publishing`**: basic + edit existing pages + create pages. Requested only when someone first clicks "publish to wiki". Edits are made **from that person's own account** and tagged automatically with the consumer ID. Needs review, so it is registered on day 1.

**No bot account.** Every wiki edit is made from the account of the person who clicked Publish, after they have seen exactly what will change (§8.2). Nothing is written to the wiki in the background.

**Tokens:** on Wikimedia, access tokens last 4 hours and refresh tokens 365 days. The tool keeps the publishing access token **only in the person's server-side session** and does **not** store refresh tokens. If the token has expired, clicking Publish sends the person through a quick re-authorisation. Fewer stored credentials also fits Toolforge's data rules (§17).

**Account checks** (vetting, §10.2): `meta.wikimedia.org/w/api.php?action=query&meta=globaluserinfo&guiid=<sub>&guiprop=editcount|groups` returns the home wiki, global registration date, edit count, and `locked: true` if locked (`missing: true` if hidden or nonexistent). `list=users&usprop=blockinfo|editcount|registration|groups` on bd.wikimedia.org gives local details. The profile's `blocked` flag is local to the wiki the token is for. These reads need no login.

**Editing etiquette:** `action=edit` with `baserevid` and `basetimestamp` detects edit conflicts (error `editconflict`). Use `nocreate`/`createonly` and `assert=user` with `assertuser=<the person>`. Use `maxlag=5` for background reads, honouring `Retry-After`. Make requests one at a time. Send a descriptive [User-Agent](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) such as `Addakhana/1.0 (https://<tool>.toolforge.org/about; <contact>) httpx/0.x`; generic agents can be refused with HTTP 403.

### 2.5 MiM SMS

Sources: [MiMSMS API v2.1 docs](https://apidoc.mimsms.com) (Postman, published June 2026) and the official [mimsms/mimsms-api-docs](https://github.com/mimsms/mimsms-api-docs) repository (v1). The marketing site blocks automated readers, so items marked *(site)* came from search extracts and must be confirmed with MiM before launch.

| Topic | Finding | Design consequence |
|---|---|---|
| Base URL and endpoints | `https://api.mimsms.com`. v2: `POST /api/V2/SMS` (single), `POST /api/V2/OneToMany` (same text, many numbers), `POST /api/V2/DSMS` (different text per number), `POST /api/V2/Schedule`, `POST /api/V2/DlrApi` (delivery report), `POST /api/V2/BalanceCheck`, `GET /api/IncomingApi/PullSMS`. v1 (`/api/SmsSending/...`) is legacy. | Build the adapter on **v2 only**. |
| Auth | `apiKey` + `userName` (the panel login email) in the JSON body. The key must be activated in the panel (Utility → Developer). | Both stored encrypted in Site Settings. |
| **IP whitelisting** | **Required.** "MiMSMS API requires you to whitelist your server's IP address and domain name." Dynamic IPs "will not work reliably". OTP traffic needs a static public IP *(site)*. | Toolforge has one shared, static outbound IP. We whitelist it and rely on keeping the API key secret (§17.1). |
| Send request | JSON: `senderName`, `transactionType` (`"T"` transactional, `"P"` promotional), `mobileNumber`, `message`, optional `campaignName`. | Transactional for OTP, confirmations, change notices and reminders. Promotional for new-event announcements and nudges. |
| Limits | Transactional `/V2/SMS`: **1 number per call**. Promotional, OneToMany, DSMS: **up to 1,000 numbers per call**. Requests per second: not documented. | Batch in chunks of 1,000. Throttle conservatively (e.g. 5 requests per second). |
| Phone format | All examples use `8801XXXXXXXXX`. | Store and send in that format. |
| Unicode | No flag. Send UTF-8; the response reports `lang_Type` (`Unicode`/`Text`) and `sms_Count` per number. 70 Unicode or 160 GSM characters per SMS, 67 or 153 per part when split *(site)*. | Live segment counter in the UI. Record `sms_Count` for quota and cost. |
| Responses | **HTTP 200 even on errors.** Success is `statusCode: "200"` in the body. Errors such as `"401"` "Invalid UserName & Password" **echo the API key back**. The field shapes vary between endpoints. No error code table. | Check `statusCode`, not HTTP status. **Redact the API key from every logged response.** Parse defensively. |
| Delivery reports | Poll `DlrApi` with the `trackingId` from the send response. Ready about 5 minutes after sending. Statuses: Delivered, Absent subscriber, Undelivered, Busy, Barred, Failed, System failure, Timeout. **No webhooks.** | A worker job polls delivery reports for 24 hours after a send. |
| Sender ID | Masking (brand name, one-time registration fee, about BDT 499 *(site)*) or non-masking (a number). `senderName` must exactly match a registered ID. No API to list IDs. | Start non-masking; apply for a masking ID such as "WikimediaBD" early. |
| Content rules | Transactional is delivered regardless of DND (do-not-disturb); promotional is subject to DND and needs regulator approval. The terms say **A2P SMS must be in Bangla**, and English OTP wording needs BTRC permission *(site)*. Robi blocks promotional SMS 20:00–09:00 *(site)*. | Bangla-only SMS templates. Quiet hours 21:00–09:00 cover the Robi window. |
| Pricing | About BDT 0.25–0.34 non-masking and 0.48–0.60 masking per SMS *(site, conflicting)*. | Show cost estimates from a super-admin-set rate per segment. |
| Libraries | No official Python SDK. Third-party `django-mimsms` uses v1. | Write our own small v2 client (about 150 lines) with full tests. |

### 2.6 Wikimedia Codex design system

Source: [doc.wikimedia.org/codex](https://doc.wikimedia.org/codex/latest/), npm registry.

- **Version 2.8.0** (13 November 2026) of `@wikimedia/codex`, `@wikimedia/codex-design-tokens` and `@wikimedia/codex-icons`.
- **Usable without Vue:** load `codex.style.css` (or per-component files from `dist/modules/`) and write plain HTML with `cdx-*` classes. **CSS-only versions exist** for Accordion, Button, Card, Checkbox, Field, Icon, InfoChip, Label, Message, ProgressBar, ProgressIndicator, Radio, SearchInput, Select, Table, Tabs, TextArea, TextInput, Thumbnail and ToggleSwitch. These cover nearly every screen in this tool.
- **Vue-only components:** Dialog, Menu, Combobox, ChipInput, Popover, Toast and similar. We will use the Vue versions only where truly needed (question builder, confirm dialogs), or native `<dialog>` styled with tokens.
- **Design tokens** come as CSS custom properties (`theme-wikimedia-ui.css`), Less, SCSS, JSON and JS, with **dark-mode** files (`…-mode-dark.css`, since Codex 1.5).
- **Icons:** 293 icons. Raw SVG files are in `dist/images/`, and a JSON export exists for non-JS use. Ship only the icons we use, not the whole set.
- **Licences:** Codex and its tokens are **GPL-2.0-or-later**; icons are MIT. Our app's licence must be compatible, so we choose **GPL-3.0-or-later**.

### 2.7 Legal and policy context

Not legal advice. WMBD should confirm the points below with its own counsel.

- **Bangladesh:** the **Personal Data Protection Act 2026** (ব্যক্তিগত উপাত্ত সুরক্ষা আইন, ২০২৬; Act 63 of 2026, replacing the 2025 Ordinance) [is in force from 6 November 2025](https://bdlaws.minlaw.gov.bd/act-print-1692.html), except the sections on complaints and fines, which start later. It applies to WMBD storing members' phone numbers and emails:
  - **Consent** must be voluntary, specific, clear and withdrawable, with the purpose, retention period and how to withdraw stated (§5(2)). **WMBD must be able to prove consent** (§5(4)). We therefore store a versioned consent record per user.
  - **Purpose limitation** (§6): use contact details only for community events. No other mailing lists without fresh consent.
  - **Retention** no longer than needed (§18); breach notification to the authority when significant harm is likely (§20). Our retention jobs and audit log support both.
  - **No blanket data localisation** (§29) for phone numbers and emails. Transfer abroad is allowed with consent, so the consent text says the tool runs on Toolforge in the US (§17.1).
- **SMS rules:** transactional SMS (OTPs, confirmations, changes) is delivered regardless of the do-not-disturb list. Promotional SMS is filtered by DND and reportedly limited to daytime (09:00–21:00) and a few messages per day per person. *Not confirmed from a BTRC primary source*, so confirm with MiM. Announcements are therefore promotional and sent in daytime only.
- **Wikimedia trademark policy:** WMBD uses the Wikimedia marks under its chapter agreement. [§5.1](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_Trademark_Policy) says not to build sites that **mimic the look and feel of a Wikimedia project site**. Using Codex is fine and common for tools, but the tool must have **its own identity, not a Vector/Wikipedia clone**, and must not suggest it is run by the Wikimedia Foundation. §14 follows this.
- **Movement policies:** the Universal Code of Conduct, the Friendly Space Policy and the regional community code of conduct apply to all events. Registration links to them and requires accepting them once.

---

## 3. Goals and non-goals

**Goals**
- G1. Make offline events invite-only: only community members see events, and venue and time are never public before the event.
- G2. Keep the on-wiki event page as the public record, and make completing it after the event a single reviewed click.
- G3. Make registering effortless for members: one click, on a phone, in Bangla.
- G4. Give coordinators one place to create events, ask questions, message people and take attendance.
- G5. Give super admins control of providers (SMTP, SMS), communities and full technical logs.
- G6. Look and feel like part of the Wikimedia world, built with Codex, Bangla-first, and not like a generic template.

**Non-goals (for v1)**
- Online-only event tooling (Zoom management, etc.). Online links are supported as private fields, nothing more.
- Contribution tracking such as edit counts during edit-a-thons. Link to the Programs & Events Dashboard instead.
- Payments, ticket sales, travel reimbursement.
- Replacing the community pages on bd.wikimedia.org.
- A native mobile app. A fast mobile web app is enough.

---

## 4. Roles and permissions

| Role | Who | How assigned |
|---|---|---|
| **Super admin** | WMBD staff or board-appointed tech admins (2–3 people) | Bootstrap via a server command; afterwards by another super admin. |
| **Chief coordinator** (প্রধান সমন্বয়ক) | One per community | Super admin. |
| **Deputy coordinator** (সহ-সমন্বয়ক) | Up to 4 per community | Super admin or the community's chief coordinator. |
| **Member** | Added by a coordinator | Coordinator adds a username. |
| **Visitor** | Logged in, not a member of any community | Automatic. Can only manage their profile and request to join. |
| **Event host** | A member whose event proposal was approved | Automatic, for that event only (§6.9) |

A person can hold different roles in different communities (e.g. member of Dhaka, deputy of Gazipur).

**Permission matrix** (✔ = yes, own = only their own communities or registrations)

| Action | Super admin | Chief coord. | Deputy coord. | Member | Visitor |
|---|:-:|:-:|:-:|:-:|:-:|
| Create, edit or close communities | ✔ | | | | |
| Assign or remove chief coordinator | ✔ | | | | |
| Assign or remove deputy coordinators | ✔ | own | | | |
| Add or remove members | ✔ | own | own | | |
| Approve join requests | ✔ | own | own | | |
| Create, edit or publish events; draft saving | ✔ | own | own | | |
| Propose an event (needs approval, §6.9) | | | | own communities | |
| Approve, return or reject proposals and host change requests | ✔ | own | own | | |
| Cancel an event | ✔ | own | own | | |
| Send email or SMS for an event | ✔ | own (within SMS quota) | own (within SMS quota) | | |
| See registrations, answers and phone numbers | ✔ (audited) | own events (audited) | own events (audited) | | |
| Check people in at the venue | ✔ | own | own | | |
| See upcoming, ongoing and past events | ✔ all | own | own | own communities | |
| Register or cancel registration | | ✔ | ✔ | ✔ | |
| Add meeting notes after the event | ✔ | own | own | if attended | |
| Publish to the on-wiki page (from own account, after review) | ✔ | own | own | notes and own name if attended; page creation and notes if host | |
| Edit own profile (phone, email, consent) | ✔ | ✔ | ✔ | ✔ | ✔ |
| Configure SMTP and SMS, quotas, templates | ✔ | | | | |
| View technical logs and audit log | ✔ | own community's activity log | own community's activity log | | |
| Ban a user (global) | ✔ | | | | |
| Remove a user from own community | ✔ | ✔ | ✔ | | |

Default for coordinators: chief and deputy coordinators have the same event powers. Only the chief can manage deputies. This is a question for you in Section 20. Event hosts get extra rights on their own event only (§6.9).

---

## 5. Requirements traceability

Each of your numbered requirements and where the plan covers it:

| # | Your requirement | Covered by |
|---|---|---|
| 0 | Super admin creates communities; Wikimedia login | §4, §6.1, §2.4 |
| 1 | Coordinators see options to create events and meetups | §6.4 |
| 2 | Coordinators add or remove usernames; only members see the community's ongoing and past events | §6.3, §10.1 |
| 3 | Members log in with Wikimedia, add phone, change email (default from wiki account), set photo consent, see future events and are pushed to register with a one-click button | §6.2, §6.5, §9 |
| 4 | Coordinators can ask additional questions (diet etc.), shown during registration | §6.4 (step 4), §12 `EventQuestion` |
| 5 | Choose email and/or SMS when creating events; providers configured by super admin only (email: Brevo or the Toolforge relay); notify date and time changes | §9, §6.6 |
| 6 | Option to save the event on-wiki without time and location; location, usernames and meeting notes saved later from the tool by coordinators or participants, from their own account after reviewing the change (no bot); usernames hidden until the event concludes; event form covers every template field; draft and go live later | §8, §6.4, §7 |
| 7 | Members see their past attended events | §6.7, §6.8 |
| 8 | Super admin sees all technical logs | §13 |
| 9 | MiM SMS for SMS | §2.5, §9.3 |
| 10 | Wikimedia-friendly UI that doesn't look AI-generated | §14 |
| 11 | Members can create events; the chief coordinator or coordinators approve | §6.9, §7, §4 |
| 12 | Host on Toolforge; Brevo as an email option; no bot | §17, §9.2, §8.2 |

---

## 6. Key user flows

### 6.1 Login

1. "উইকিমিডিয়া অ্যাকাউন্ট দিয়ে প্রবেশ করুন" → Wikimedia OAuth 2.0 (the "Addakhana login" consumer, §2.4). This works with any Wikimedia (SUL) account.
2. The tool reads the profile: central user ID, username, confirmed email, blocked status.
3. Checks: **globally locked** or **banned in the tool** → refused, with a neutral message. The user is matched by **central user ID**, not username, so global renames don't break membership.
4. First login → onboarding (6.2). Otherwise → dashboard.
5. Not a member anywhere → a "visitor" page: list of communities with a **"যুক্ত হওয়ার অনুরোধ"** (request to join) button, plus contact pointers from each community's `/দায়িত্ব` page.

### 6.2 Member onboarding and profile

One short screen, not a long form:
- **Email:** pre-filled from the Wikimedia account. "Use a different email" sends a verification link to the new address, and the new address is used only after it is confirmed.
- **Phone:** Bangladeshi mobile (`01XXXXXXXXX`), normalised to `8801XXXXXXXXX`. Optional OTP verification by SMS (super admin setting). Whether phone is required is a question for you.
- **Photo consent:** an explicit choice with no default: "ছবি তোলা যাবে" / "আমার ছবি তোলা যাবে না" / "জিজ্ঞেস করে নিন". Changeable at any time. It is snapshotted per registration so the check-in list shows what applied on the day.
- **Notification preferences:** email on/off, SMS on/off, separately for "new events" and "updates to events I registered for".
- **Agreements:** Friendly Space Policy and the community code of conduct, plus the privacy notice. Accepted once and versioned, so a change asks again.
- Profile page also has: **Download my data** and **Delete my account**.
- Phone number, alternative email, display name and photo consent depend on the Toolforge personal-data exception (§17.2). They stay switched off on production until it is approved.

### 6.3 Coordinators manage members

- **Add:** paste usernames, one per line. For each, the tool checks the wiki API: does the account exist, is it locked, global edit count, registration date. It shows a review table with flags (e.g. "account 3 days old", "0 edits") before anything is added.
- **Bootstrap from history:** "Import from a past event page". Paste a page title like `কার্যক্রম:ঢাকা উইকিমিডিয়া মিটআপ, অক্টোবর ২০২৬`, and the tool parses every `{{অংশগ্রহণকারী|ব্যবহারকারী=…}}` and offers those usernames as a pre-ticked list. This makes migration from the old workflow quick.
- Users who were added but haven't logged in yet appear as "pending first login". They get access automatically when they first log in.
- **Remove:** requires confirmation. Access ends immediately. Future registrations are cancelled, with an option to notify the person or not. History is kept for attendance records.
- **Join requests:** visitors can ask to join. Coordinators see the request with the account checks and approve or decline.
- Every add or remove is written to the audit log.

### 6.4 Coordinators create an event

A step form whose fields mirror the infobox, with **Save draft** available on every step:

1. **Basics:** type (`ধরন`), mode (অফলাইন/অনলাইন/উভয়), title (auto-suggested: "<community> উইকিমিডিয়া মিটআপ, <month> <year>" in Bangla numerals), subtitle, co-organising communities (`আয়োজক ২/৩`), partner (`সহযোগী`), intro paragraph, agenda items (`কার্যবিবরণী`).
2. **When and where:** date, start and end time (Asia/Dhaka); venue picked from the community's saved venues or entered new (venue name, area/`অবস্থান`, address, district, division, map pin); online link, ID and passcode for online or hybrid events. Each field shows a lock icon with "শুধু নিবন্ধিত সদস্যরা দেখবেন" (only registered members will see this) where applicable.
3. **Contacts:** up to 3 contact persons, chosen from the community's coordinators and members, with email. Phone numbers are shown to members in the tool only, never on the wiki.
4. **Registration:** capacity, waitlist on/off, registration open and close times, auto-confirm vs. coordinator approval, extra invitees (individual usernames from outside the community), whether other registered participants can see who else is coming, and **questions** (see below).
5. **Notify:** email and/or SMS to all members of the community (and co-organisers). Shows recipient counts, SMS segments and cost estimate, and the community's remaining SMS quota.
6. **Wiki page:** title (existence checked live), **real preview rendered by the wiki's own parser** (`action=parse`), and a list of what will and won't be public. Options: "এখনই উইকিতে পাতা তৈরি করুন" (create now, from your own account after reviewing the diff) or later.
7. **Publish** (or keep as draft).

**Registration questions:** types are short text, paragraph, single choice, multiple choice, dropdown, yes/no, number. Each can be required or optional, with Bangla (and optional English) labels. There is a reusable **question library** with presets: খাদ্যাভ্যাস (diet), টি-শার্টের মাপ (T-shirt size), যাতায়াত সহায়তা (travel support), প্রবেশগম্যতা বিষয়ক প্রয়োজন (accessibility needs). Questions can be marked **sensitive**, because diet can reveal religion or health. Sensitive answers have stricter access and are purged earlier (§10).

### 6.5 Members register ("pushed" to register)

- **Dashboard first:** every upcoming event the member hasn't answered is pinned at the top as an invitation card with two buttons: **"আসছি"** (I'm coming, one click) and **"এবার পারছি না"** (can't make it this time, which stops reminders).
- If the event has questions, "আসছি" opens a short bottom sheet with only those questions; otherwise registration completes immediately.
- **From email or SMS:** a signed, expiring link (`/i/<token>`) bound to that member and event. Opening it registers the member (or opens the question sheet) and shows a confirmation without venue details. Venue and time appear after login. A forwarded link therefore never reveals the venue to the person it was forwarded to.
- **Nudge:** one reminder "আসছেন তো?" N days before (default 3) to members who haven't answered. At most one nudge per event, and it respects preferences.
- After registering: an **invitation card** (নিমন্ত্রণপত্র) with QR code for check-in, venue, time, contacts, an **Add to calendar** `.ics` download and a "cancel my registration" link.
- Capacity full → waitlist. If someone cancels, the next person is promoted automatically and notified.

### 6.6 Coordinators change date, time or venue

- When a published event is saved, the tool compares the old and new date, time and venue.
- If any of them changed, a dialog opens: "**N জন নিবন্ধিত অংশগ্রহণকারীকে জানাবেন?**" (notify N registered participants?) with email and SMS checkboxes and a pre-written message showing old → new, e.g. "সময় পরিবর্তন: ১৩ ডিসেম্বর বিকাল ৩টা → ১৪ ডিসেম্বর বিকাল ৪টা". The message is editable.
- Option: **"Ask people to re-confirm"**. Registrants get "এখনও আসছেন?" with one-tap yes or no, which frees seats.
- **Cancelling** an event follows the same flow, with a cancellation message.
- Every change is stored as an event revision, which coordinators can see.

### 6.7 On the day: check-in

- A mobile check-in screen for coordinators: search by name or username, **scan the QR code** on the invitation card with the phone camera, or tap to mark attended.
- Each row shows the **photo-consent badge** (e.g. a camera-off icon). A one-tap export gives the photographer a "do not photograph" list. Suggestion: use red lanyards or stickers for "no photo", as Wikimania does.
- **Walk-ins:** community members who didn't register can be checked in directly. Non-members can't. That is the point of the system. A coordinator can, however, add someone as a member on the spot.
- Attendance is what feeds "past attended events" and the on-wiki participant list. Registration alone doesn't.

### 6.8 After the event

- The event becomes **concluded** automatically at its end time, or when a coordinator closes it.
- Any **attended** participant and any coordinator can:
  - write or edit **meeting notes** (collaborative, with revision history);
  - mark "**আমি উপস্থিত ছিলাম**" (I attended) if they weren't checked in, for a coordinator to confirm;
  - add the **Commons category** for photos and links to news or blogs.
- The tool then **prepares the wiki update** (§8.2): the date, time and venue, the participant list (attended and consenting people only), the notes, and removal of the "upcoming" category. A coordinator reviews the diff and publishes it from their own account. Participants can publish their notes the same way.
- Members see the event under **"আমার অংশগ্রহণ"** (my past attended events) with a link to the wiki page and photos.

### 6.9 Members propose an event

- Proposals can be switched on or off per community (default: on).
- Any member can click **"আয়োজনের প্রস্তাব দিন"** (propose an event). They get the same event form as coordinators (§6.4), with every template field. Two parts are left out: notification choices and SMS, which coordinators decide. Members can save drafts.
- **Submit:** the event becomes *Proposed* (§7). All coordinators of the community are notified (in the tool and by email). The proposal is visible only to the proposer and the coordinators.
- **Review screen for coordinators:** full details, the proposer's account information (§10.2), earlier proposals by the same person, and a comment box. The actions are:
  - **Approve and publish:** the coordinator chooses email/SMS notifications and whether to create the wiki page now (§6.4, steps 5–6).
  - **Request changes:** the proposal goes back to the proposer as a draft, with the comment.
  - **Reject:** the reason is sent to the proposer.

  A coordinator can also edit the proposal before approving it. Any coordinator (chief or deputy) can decide. No one approves their own proposal; coordinators simply publish.
- **After approval the proposer becomes the event's host,** and is a contact person by default. A host can:
  - edit the intro, agenda and notes;
  - see registrants' names and answers, but not phone numbers, and answers to sensitive questions only as totals (e.g. "নিরামিষ: ৪");
  - check people in;
  - email registrants;
  - create the wiki page from their own account after review (§8.2).
- **Host changes that need a coordinator:** date, time, venue, capacity, cancelling and any SMS are sent to coordinators as **change requests**. They apply only once approved, and then the normal change-notification flow runs (§6.6).
- Every proposal, decision and change request is recorded in the audit log and the event's history.

---

## 7. Event lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft: coordinator or member starts
    Draft --> Published: coordinator publishes
    Draft --> Proposed: member submits for approval
    Proposed --> Draft: coordinator requests changes
    Proposed --> Rejected: coordinator rejects
    Proposed --> Published: coordinator approves
    Published --> Draft: unpublish (only if no registrations)
    Published --> Ongoing: start time reached
    Published --> Cancelled: cancel (notify registrants)
    Ongoing --> Concluded: end time reached / coordinator closes
    Concluded --> Finalised: wiki page completed, data purge timer starts
    Rejected --> [*]
    Cancelled --> [*]
    Finalised --> [*]
```

Registration states: `confirmed` · `waitlisted` · `pending_approval` · `declined_by_member` ("can't make it") · `cancelled_by_member` · `rejected` · `removed`.
Attendance (after the event): `attended` · `no_show` · `claimed` (member said "I attended", awaiting confirmation).
Host change requests (§6.9): `pending` · `approved` (applied, then the change-notification flow in §6.6) · `declined`.

**Visibility rule:** a published event is visible only to members of its owner and co-organiser communities, extra invitees, and super admins. A draft or proposal is visible only to its author and the community's coordinators. Everyone else gets **404, not 403**, so the existence of an event isn't revealed. Event URLs use random slugs, not sequential IDs.

---

## 8. On-wiki page integration

### 8.1 What's public when

| Field (template parameter) | Before the event | After it concludes |
|---|---|---|
| Type, mode, title, subtitle, organisers, partner | ✔ public | ✔ |
| Month and year (`মাস`, `বছর`) | ✔ public (already in the page title; needed for categories) | ✔ |
| Day (`দিন`) | written empty | ✔ |
| Start and end time | omitted | ✔ |
| Venue (`ভেন্যু`) | placeholder "নিবন্ধিত সদস্যদের জানানো হবে" | ✔ venue name |
| Area (`অবস্থান`), district, division | district and division public; area omitted | ✔ area (full street address stays private unless the coordinator opts in) |
| Map coordinates | never | never by default (opt-in) |
| Contact persons (username link) and email | ✔ public, as today | ✔ |
| Contact phone numbers | never | never |
| Agenda (`কার্যবিবরণী`) | ✔ public | ✔ |
| Participants | invite-only notice instead of the list | ✔ attended and consenting participants as `{{অংশগ্রহণকারী}}` |
| Meeting notes | not written | ✔ new section (heading configurable, default `== সভার নোট ==`) |
| Gallery (`{{কমন্স বিষয়শ্রেণী}}`), news and blogs | if provided | ✔ |
| `[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]` | ✔ added | removed |

Per-participant opt-out: the registration form includes "আয়োজন শেষে উইকি পাতায় আমার ব্যবহারকারী নাম প্রকাশ করা যাবে" (my username may be published on the wiki page after the event), on by default. Whether it should be on by default is a question for you.

The tool's form also warns coordinators: *"উইকিতে সরাসরি লেখা সবকিছু পাতার ইতিহাসে স্থায়ীভাবে থেকে যায়।"* (anything typed directly on the wiki stays in the page history permanently.) Never type the venue on-wiki before the event.

### 8.2 How publishing to the wiki works

**Nothing is written to the wiki automatically.** There is no bot. Every edit is made **from the account of the person who clicks Publish**, after they have reviewed it.

- **Prepared edits:** whenever there is something to put on the wiki, the tool prepares the change and shows a **"উইকি হালনাগাদ প্রস্তুত"** (wiki update ready) panel. Examples: creating the page when an event is published, completing it after the event, or new meeting notes. The panel shows:
  - the page **rendered by the wiki's own parser** (`action=parse`);
  - a **diff** against the current page;
  - the edit summary, e.g. `আড্ডাখানা থেকে: আয়োজন-পরবর্তী তথ্য ও অংশগ্রহণকারী তালিকা হালনাগাদ`;
  - a list of anything that becomes public with this edit.

  The person checks it and clicks **"উইকিতে প্রকাশ করুন"** (publish to wiki). The edit is made through the publishing consumer (§2.4) as that person. Several pending changes are combined into one edit.
- **Who may publish what:**

  | Person | Can publish |
  |---|---|
  | Coordinators | Everything: page creation, completion after the event (date, venue, participant list), notes, gallery |
  | Event host (approved member proposer, §6.9) | Page creation for their event; notes |
  | Attended participants | Meeting notes, and adding their own name after the event concludes |

  **Only coordinators publish the full participant list.**
- **Reminders instead of a bot:** when an event concludes, its coordinators get a reminder in the tool and by email ("ঢাকা মিটআপের উইকি পাতা সম্পূর্ণ করুন", complete the Dhaka meetup's wiki page). Reminders repeat until the page is completed, and dashboards show a "wiki pending" badge.
- **Parse, don't regenerate.** The tool uses [mwparserfromhell](https://github.com/earwig/mwparserfromhell) to change **only the infobox parameters it owns**. Anything humans add elsewhere on the page is kept.
- **Managed regions** for list sections, marked with HTML comments: `<!-- আড্ডাখানা:অংশগ্রহণকারী:শুরু (টুল থেকে হালনাগাদ হয়) -->` … `<!-- আড্ডাখানা:অংশগ্রহণকারী:শেষ -->`. Notes use the same pattern.
- **Conflict-safe edits:** the tool reads the latest revision when the panel opens, and edits with `baserevid`/`basetimestamp`, `assert=user`, `assertuser` and `nocreate` or `createonly` as appropriate. If the page changed in the meantime, the panel shows the new diff and asks the person to review again. Nothing is retried silently.
- **Template mapping is configuration, not code.** Parameter names live in a super-admin-editable mapping (JSON), so if the community renames a template parameter, nobody has to redeploy.
- **Linking an existing page:** if the title already exists (created by hand), a coordinator can "take over" the page. The first reviewed edit inserts the managed regions.
- **Read-only checks:** before the event, the tool periodically reads the public page (no login needed) and alerts:
  - **coordinators**, if someone added their name directly on the wiki, so they can invite or ignore that person;
  - **super admins**, if venue text appears on the page before the event.
- **Every published edit is logged** with diff, revision ID, the person and the result (§13).

### 8.3 Suggested template improvement (optional, on-wiki)

The tool works with the template as it is today. Two small changes to `টেমপ্লেট:তথ্যছক কার্যক্রম` would make pages cleaner, and should be proposed to the community, not done unilaterally:

1. Change `{{{দিন|1}}}` to `{{{দিন|}}}` so a missing day never renders as "১".
2. Add `| নিবন্ধন = আমন্ত্রণভিত্তিক` (invite-only) and `| নিবন্ধন লিংক = …`. When set, the infobox shows a small note "আমন্ত্রণভিত্তিক আয়োজন · নিবন্ধন: আড্ডাখানা" instead of empty date and venue rows, and suppresses date categories if month and year are not given.

---

## 9. Notifications: email and SMS

### 9.1 Triggers

| Trigger | Default recipients | Channels (coordinator chooses per event) |
|---|---|---|
| Event published | All members of the organising communities who opted in to "new events" | email ☐ SMS ☐ |
| Nudge to unanswered members (N days before) | Members who haven't answered | email ☐ SMS ☐ (off by default) |
| Registration confirmed / waitlisted / promoted / approved / rejected | That member | email (always), SMS optional |
| Date, time or venue changed | Registered and waitlisted members | email ☐ SMS ☐ (§6.6) |
| Event cancelled | Registered and waitlisted members | email ☐ SMS ☐ |
| Reminder (default 24 h and 3 h before) | Registered members | email ☐ SMS ☐ |
| Custom message from coordinators | Registered, or all members | email ☐ SMS ☐ |
| Join request decided, member added | That user | email |
| Event proposal submitted | Coordinators of the community | in-tool + email |
| Proposal approved, returned for changes or rejected | The proposer | in-tool + email |
| Host change request (date, time, venue, capacity, cancel, SMS) | Coordinators of the community | in-tool + email |
| Event concluded: wiki update ready for review | Coordinators (and the host) | in-tool + email, repeated until published |
| OTP for phone verification | That user | SMS |

- **Providers are configured by super admins only** (§13): the email provider (Brevo or the Toolforge relay, §9.2), MiM credentials and sender ID, and an on/off switch per channel.
- **SMS quota** per community per month, set by the super admin. Coordinators see "এই মাসে বাকি: 340 SMS" before sending. Sends that would exceed the quota are blocked, with a request button to the super admin.
- **Quiet hours** for SMS (default 21:00–09:00 Dhaka time, matching the reported daytime window for promotional SMS). Announcements and nudges are queued until morning; transactional messages (changes, cancellations and reminders within 24 hours of the event) go out immediately.
- **Message templates** in Bangla (with optional English) are editable by super admins and have placeholders (`{event_title}`, `{date_bn}`, `{time_bn}`, `{link}`). Coordinators can edit the text per send.
- **Delivery records:** every message to every person is stored with channel, status, provider message ID, segments, cost and error. Coordinators see "142 sent · 3 failed · retry".
- **Idempotency:** each (notification, member, channel) pair is sent at most once, even if a worker crashes and retries.

### 9.2 Email

Super admins choose the email provider in Settings. The code sends through one `EmailProvider` interface, so switching providers is a setting, not a redeploy.

| | **Brevo** (default for announcements and reminders) | **Toolforge mail relay** |
|---|---|---|
| How | Brevo transactional email HTTP API: `POST https://api.brevo.com/v3/smtp/email` with an `api-key` header, over HTTPS, which Toolforge allows. Brevo's SMTP relay (`smtp-relay.brevo.com:587`) is a fallback, if outbound SMTP from Toolforge proves to work. | SMTP to `mail.tools.wmcloud.org` ([Help:Toolforge/Email](https://wikitech.wikimedia.org/wiki/Help:Toolforge/Email)) |
| From address | WMBD's own address (e.g. `events@<wmbd-domain>`), after authenticating WMBD's domain in Brevo (SPF + DKIM) | The tool's address (`tools.<toolname>@toolforge.org`) |
| Volume | Free plan about 300 emails/day; paid plans for more. Check the current limits when signing up. | Rate-limited per sender address (about 100/hour by default). Bulk mail needs Toolforge admin approval. |
| Delivery status | Webhooks (delivered, bounced, spam complaint) to our endpoint. Bounced addresses get flagged on the member's profile. | None |
| Personal data | Email addresses and message content go to Brevo. This must be covered by the Cloud Services exception request and the privacy notice (§17.2). | Stays in Wikimedia infrastructure |

- **Fallback:** if Brevo fails or its daily quota is used up, transactional mail (confirmations, change notices) automatically falls back to the Toolforge relay. Announcements wait for Brevo.
- **The health page** shows the Brevo quota used today and the relay status.
- Each message has HTML and plain text versions with Bangla-safe fonts. Confirmation emails attach an `.ics` calendar file.
- A `List-Unsubscribe` header on announcement emails (not on confirmations).
- Credentials are entered by super admins in Settings and stored encrypted. A "send test email" button sits next to them.

### 9.3 SMS via MiM SMS

- **Provider interface:** `SmsProvider.send(batch) → results`, `balance()`, `delivery_status(tracking_id)`. `MimSmsProvider` implements it. A `ConsoleSmsProvider` (prints to the log) is used in development and tests, so no real SMS is sent by accident.
- **Routing:**
  - OTP, confirmations, change and cancel notices, reminders: `POST /api/V2/SMS`, `transactionType: "T"`, one call per number.
  - Announcements and nudges: `POST /api/V2/OneToMany`, `transactionType: "P"`, batches of ≤ 1,000. Use `DSMS` only when the text differs per person (e.g. personal one-click links).
- **Personal links make each SMS different.** One-click links are per member, so announcements with a personal link go through DSMS (≤ 1,000 per call). An announcement with a generic link can use OneToMany. The default is the personal link, because it is the "one click" experience.
- **Success check:** `statusCode == "200"` in the body, then record each number's `trackingId`, `sms_Count` and `lang_Type`.
- **Delivery reports:** a scheduled job polls `DlrApi` from 5 minutes to 24 hours after sending, then marks each delivery `delivered`, `failed (reason)` or `unknown`.
- **Balance:** checked hourly and shown on the health page. A low-balance alert goes to super admins by email.
- **Safety in logs:** responses are stored with the API key removed and phone numbers masked.
- **Phone normalisation:** accept `01XXXXXXXXX`, `+8801…` or `8801…`; store `8801XXXXXXXXX`; validate the operator prefix (013–019).
- **Segment counter:** the compose box shows characters, segments (`Unicode: 70/67`, `GSM: 160/153`) and the estimated cost for the selected audience.

---

## 10. Safety and privacy design

Safety is the reason this project exists, so it's designed in rather than added later.

### 10.1 Access control
- Event visibility is limited by membership (§7). All queries go through one permission layer, which is tested exhaustively (§16).
- Venue, exact time and online links are shown only to members, and optionally **only to registered participants** (per-event setting "venue visible after registration only").
- Whether registrants can see who else is coming is a per-event setting. The default is that registered participants see usernames and other members see only the count.

### 10.2 Vetting signals
- When adding members, registering, or reviewing join requests, coordinators see the account's age, global edit count, home wiki, and whether it is locked.
- Locked accounts can't log in. A tool-level **ban list** (global by super admin, per community by coordinators) records a private reason.

### 10.3 Reporting a concern
- Every event page has a **"উদ্বেগ জানান"** (report a concern) link. Reports go privately to super admins or a designated WMBD safety contact, never only to the event's coordinators, in case a coordinator is the subject. Reports are logged and not visible to the reported person.

### 10.4 Data minimisation and retention
- Collected: wiki username, central ID, email, phone, photo consent, notification preferences, answers to event questions, attendance. Nothing else.
- **Field-level encryption** for phone numbers, the email override, and answers to sensitive questions.
- **Phone numbers are not shown in bulk.** Coordinators see a masked number (`01XXX-XXX789`) on the registrant list and click "show". Each reveal is audit-logged. SMS is sent by the system, so coordinators don't need to export numbers.
- **Retention:** answers to sensitive questions are deleted N days after the event (default 30). Other answers are deleted after 180 days. Attendance is kept, since it is the member's history. Delivery logs keep a masked recipient only, for 90 days.
- Self-service **data export** and **account deletion**. Deletion removes contact data and anonymises registrations. Usernames already published on wiki pages stay, because wiki history can't be changed by the tool; the privacy notice says so.
- A clear **privacy notice** in Bangla and English, linked from the login page and footer. It says the tool runs on Wikimedia Cloud Services (Toolforge) in the US, that tool maintainers and Cloud administrators can technically access the data, and what is sent to MiM (phone numbers, SMS text) and Brevo (email addresses, email text).

### 10.5 Photo consent
- Captured in the profile and snapshotted per event. Shown on check-in lists and in the photographer export.
- Also respected on-wiki: people who said "no photos" aren't automatically excluded from the participant list (that's a separate opt-out), but the photographer list makes sure they aren't uploaded to Commons.

---

## 11. Architecture and tech stack

Everything runs on **Toolforge** (§17).

```mermaid
flowchart LR
    U[Member / Coordinator<br>phone or laptop] -->|HTTPS| RP[Toolforge front proxy<br>hides visitor IPs]
    RP --> APP[web: Django + Gunicorn<br>build service image]
    APP --> DB[(ToolsDB<br>MariaDB)]
    W[worker: Toolforge continuous job<br>django-q2 tasks + schedules] --> DB
    APP -->|OAuth 2.0 login| OA[bd.wikimedia.org<br>rest.php/oauth2]
    APP -->|edit as the person, on click| BDW[bd.wikimedia.org API]
    W -->|read-only checks| BDW
    W -->|send SMS, balance, delivery reports| MIM[MiM SMS API]
    W -->|email| MAIL[Brevo API / Toolforge mail relay]
```

| Layer | Choice | Why |
|---|---|---|
| Language and framework | **Python 3.12+, Django 5.2 LTS** | Mature security defaults, admin, migrations, forms, solid i18n for Bangla. Strong Wikimedia tooling in Python (mwparserfromhell, mwoauth). Toolforge's Python buildpack supports it directly. |
| Wikimedia login | A small built-in OAuth 2.0 client (httpx, PKCE) for both consumers (§2.4) | Fewer dependencies; full control over central-ID matching, lock checks and session-only publishing tokens. |
| Database | **ToolsDB (MariaDB)**, through the Django ORM | Available to every tool without a request. Trove (managed PostgreSQL) can be requested later if needed; the ORM makes a switch straightforward. |
| Background jobs | **django-q2** with the Django ORM as its queue, running as a Toolforge continuous job. Its scheduler handles reminders, auto-conclude, delivery-report polling, retention purges and backups. | No Redis needed. Toolforge's shared Redis has no access control, so we avoid it. |
| Frontend | **Django templates + HTMX**, **Codex CSS components and design tokens**, **Codex icons**. Small Vue 3 + Codex "islands" only for the question builder and the QR scanner. **All assets self-hosted.** | Fast on cheap Android phones and slow networks. Toolforge doesn't allow loading third-party resources in the browser. |
| Wikitext | **mwparserfromhell** | Safe, surgical template edits. |
| HTTP clients | **httpx** with timeouts, retries and a proper User-Agent | Wikimedia API etiquette. |
| QR and calendar | `segno` (QR), `icalendar` (.ics) | Small, pure Python. |
| Encryption | `cryptography` (Fernet) for field encryption and stored provider credentials; the key comes from `toolforge envvars` | |
| Logging | `structlog` JSON logs into a database table (for the super admin viewer, §13) and stdout (`toolforge webservice logs` / `toolforge jobs logs`). No hosted error tracker, since that would send data to a third party. | |
| Tests | pytest-django, factory_boy, respx (HTTP mocking), Playwright for end-to-end tests | §16 |
| Code hosting | Public repository (Wikimedia GitLab or GitHub), **GPL-3.0-or-later** | Toolforge requires open source and a public repository for the build service; compatible with Codex's GPL-2.0-or-later. |

**Project layout (planned)**

```
wmbd-community-events/
├── PLAN.md                 ← this file
├── research/               ← source wikitext and notes gathered while planning
├── Procfile                ← web: gunicorn …  /  worker: python manage.py qcluster
├── jobs.yaml               ← Toolforge job definitions (worker, nightly backup)
├── addakhana/              ← Django project (settings, urls, task schedules)
├── apps/
│   ├── accounts/           ← users, OAuth, profile, consent, OTP
│   ├── communities/        ← communities, roles, memberships, join requests, bans
│   ├── events/             ← events, proposals, venues, questions, registrations, check-in, notes
│   ├── notify/             ← email (Brevo, Toolforge relay) + SMS (MiM) providers, templates, deliveries, quotas
│   ├── wikisync/           ← wikitext builder, prepared edits, diff preview, template mapping
│   ├── audit/              ← audit log + technical log viewer
│   └── ui/                 ← base templates, Codex integration, Bangla formatting helpers
├── static/                 ← Codex CSS/tokens/icons (vendored), fonts (self-hosted), app CSS
├── templates/
├── tests/
└── docs/                   ← runbook, privacy statement, exception request text
```

---

## 12. Data model

```mermaid
erDiagram
    User ||--o{ Membership : has
    Community ||--o{ Membership : has
    User ||--o{ CommunityRole : holds
    Community ||--o{ CommunityRole : has
    Community ||--o{ Venue : saves
    Community ||--o{ Event : owns
    Event }o--o{ Community : "co-organised by"
    Event ||--o{ EventQuestion : asks
    Event ||--o{ Registration : receives
    User ||--o{ Registration : makes
    Registration ||--o{ Answer : contains
    Event ||--o{ EventRevision : "changes logged"
    Event ||--o{ Notification : sends
    Notification ||--o{ Delivery : "per person/channel"
    Event ||--o{ NoteRevision : "meeting notes"
    Event ||--o{ WikiEdit : "published by people"
    Event ||--o{ EventReview : "proposal reviews"
    Event ||--o{ ChangeRequest : "host requests"
```

| Entity | Key fields |
|---|---|
| **User** | `central_id` (unique; from OAuth `sub`), `username` (updated on login), `display_name`, `wiki_email`, `email_override` (enc) + `email_verified_at`, `phone` (enc) + `phone_verified_at`, `photo_consent` (yes/no/ask), notification preferences, `language` (bn/en), `is_superadmin`, `agreements_accepted` (version + time), cached `global_editcount`, `registration_date`, `locked`, `last_login` |
| **Community** | `name_bn`, `name_en`, `slug`, `kind` (regional/language/thematic), `status` (approved/proposed/inactive), `division`, `district`, `wiki_page`, `commons_category`, `organiser_label` (text written into `আয়োজক ১`), header photo (Commons file + attribution), accent colour, `sms_monthly_quota`, `proposals_enabled` |
| **CommunityRole** | user, community, `role` (chief/deputy), assigned_by, from/to dates. Constraint: 1 chief, ≤ 4 deputies (configurable) |
| **Membership** | user, community, `status` (active/removed), added_by, added_at, removed_by, removed_at, private note |
| **JoinRequest** | user, community, message, status, decided_by, decided_at |
| **Ban** | user, scope (global or a community), reason (private), by, until |
| **Venue** | community, name, area, address, district, division, lat/lng (optional), notes |
| **Event** | `slug` (random), owner community, `proposed_by`, `host` (after approval), co-organisers, `type`, `mode`, titles, intro, agenda (list), `start_at`, `end_at` (timezone-aware, Asia/Dhaka), venue (or ad-hoc fields), online details (enc), capacity, waitlist, registration open/close, approval mode, extra invitees, attendee-list visibility, venue-after-registration-only, contacts (≤3), Facebook event ID, hashtag, previous/next event, Commons category, `status`, wiki page title, `wiki_last_revid`, wiki disclosure overrides, created_by |
| **EventQuestion** | event, order, type, label_bn/en, help text, options, required, sensitive |
| **QuestionTemplate** | community (or global), same fields; reusable library |
| **Registration** | event, user, `status`, `ticket_code` (random, for QR), photo-consent snapshot, `publish_name_on_wiki`, source (dashboard/email/SMS link), attended / checked_in_at / checked_in_by, `claimed_attendance`, timestamps |
| **Answer** | registration, question, value (JSON, enc if sensitive) |
| **EventRevision** | event, changed_by, field diffs (date/time/venue/etc.), timestamp, `notified` flag |
| **NoteRevision** | event, author, body (wikitext-safe Markdown subset), timestamp |
| **Notification** | event (nullable), kind, channels, audience rule, message per channel, created_by, scheduled_at, status |
| **Delivery** | notification, user, channel, masked recipient, provider message ID, segments, cost, status, error, attempts, idempotency key |
| **SmsUsage** | community, month, segments used |
| **WikiEdit** | event, kind (create/complete/notes/own name), prepared wikitext, diff shown, published_by (the person), base revid, new revid, status, error |
| **EventReview** | event, reviewer, decision (approve/request changes/reject), comment, timestamp |
| **ChangeRequest** | event, requested_by (host), proposed field changes, status, decided_by, decided_at |
| **MessageTemplate** | key, channel, language, subject, body |
| **SiteSettings** | email provider (Brevo or Toolforge relay) and Brevo API key (enc), MiM credentials (enc), sender ID, channel switches, quiet hours, retention days, wiki API URL, default namespace, template parameter mapping (JSON), edit summary templates, phone-required flag, OTP flag |
| **AuditLog** | actor, action, target type and ID, community, metadata JSON, timestamp. Append-only. No IP addresses: Toolforge's proxy hides them |
| **TechLog** | level, logger, message, request ID, user ID, path, exception, context JSON, timestamp |

---

## 13. Super admin: technical logs and health

**Log viewer** (`/admin/logs`):
- Filters: level, time range, module (`auth`, `wikisync`, `sms`, `email`, `jobs`, `http`), user, event, request ID. Full-text search.
- **Exceptions** with stack trace, request context and the logged-in user (with PII masked).
- **External calls:** every call to the MediaWiki API, MiM and SMTP, with endpoint, status, latency and retry count. Response bodies are stored redacted (phone numbers masked, tokens removed).
- **Background jobs:** queue depth, running, failed, retry buttons.
- **Wiki edits:** every published edit with the person, diff, revision link and result; prepared edits still waiting for review.
- **Notification deliveries:** per message, per channel; failed ones are retryable.
- **Audit log:** who did what (member added, phone revealed, event changed, SMS sent, settings changed). Append-only, exportable.
- Retention: technical logs 90 days, audit log 2 years (configurable). JSON export.

**Health page** (`/admin/health`):
- Database and worker heartbeat; last run of each scheduled task (reminders, delivery reports, purges, backups) and the last backup's size.
- **MiM SMS balance** (live) with a low-balance warning threshold.
- "Send test SMS" and "Send test email" buttons.
- OAuth configuration check and wiki API reachability check.
- The tool's current outbound IP compared with the IP whitelisted at MiM.
- Brevo quota used today and Toolforge relay status.
- Versions: app commit, migrations state.

**Settings** (super admin only): email provider (Brevo or Toolforge relay) and its credentials, MiM credentials and sender ID, quotas, quiet hours, message templates, template parameter mapping, retention, maintenance banner.

---

## 14. UI and visual design direction

The aim is a tool that feels like it grew out of the Wikimedia world and out of Bangladesh. That means no gradient blobs, no glassmorphism, no emoji headings, and no stock "Welcome to the future of events" hero. Concretely:

### 14.1 Foundations
- **Codex design tokens** for spacing, type scale, borders, focus rings and colours, and **Codex CSS-only components** for buttons, inputs, checkboxes, radios, selects, messages, cards, tabs and tables. Controls behave the way Wikimedians expect, because they are the same building blocks used across Wikimedia tools.
- **Codex icons** (the same icons as Wikipedia's interface), not a generic icon set.
- **Corner radius 2px**, as in Codex. Hairline borders (`#a2a9b1`-family) rather than drop shadows.

### 14.2 Identity layer: Wikimedia × Bangladesh
- **Colour:** Codex neutrals for surfaces, plus the **Wikimedia logo trio** used sparingly as accents: red `#990000`, green `#339966`, blue `#006699`. Progressive actions use Codex blue (`#36c`), so buttons behave like Wikipedia buttons. Each community gets one muted accent for its chip and header rule.
- **Type (updated 27 Nov 2026):** **Kalpurush** (কালপুরুষ, SIL OFL; by Tanbin Islam Siyam, Avro Font Development Project) for all Bangla text, self-hosted and unmodified. It applies to Bangla characters only, so Latin text uses the system font. Headings use size rather than bold, because Kalpurush has a single weight. Bangla numerals throughout, with the Bengali calendar date (e.g. ২৭ অগ্রহায়ণ ১৪৩৩) under each event date.
- **The event page borrows the wiki's information structure, not its skin:** an **infobox-style fact panel** (on the right; on mobile, at the top) with date, venue and contacts, then sections for agenda, participants and notes. This mirrors the on-wiki event page, so Wikimedians know where to look. It keeps the tool's own header, colours and typography, so it is **not a Vector/Wikipedia look-alike** (trademark policy §5.1, see §2.7).
- **The invitation card (নিমন্ত্রণপত্র):** after registering, members get a card that looks like a printed invitation: off-white paper tone, serif title, a **nakshi kantha running-stitch border** (a dashed-stitch SVG pattern) as the one decorative motif, a perforated stub with the QR code and the ticket number. It is shareable as an image without venue details, or downloadable with venue details for the member themselves.
- **Real photos, not illustrations:** each community's header uses a photo from its own Commons category (e.g. a past Chattogram adda), with the Commons-style credit line ("ছবি: <author>, CC BY-SA 4.0"). Empty states use a small line drawing of a cha cup and the copy "এখনও কোনো আড্ডা নেই" (no adda yet).
- **Landing page:** a map of Bangladesh (SVG from Commons) with the communities marked, and one sentence about why events are invite-only.
- **Dates as calendar tabs:** event cards carry a left-side date tab (big serif "১৩", small "ডিসে") rather than icons.

### 14.3 Voice and copy
- Bangla first, in plain, warm language, the way a senior Wikipedian would invite you to an adda: "আসছেন তো?", "এবার পারছি না", "আপনার জন্য একটা আসন রাখা আছে" (a seat is saved for you).
- Wikimedia vocabulary where people know it: ব্যবহারকারী নাম, অবদান, আলাপ পাতা.
- English UI available via a language switch.

### 14.4 Practical
- Mobile-first. Most members will open links from SMS on Android phones. Target under 100 KB of JavaScript on member pages, and usable on slow 3G.
- **Accessibility:** WCAG 2.2 AA, full keyboard support, Codex focus states, proper Bangla `lang` attributes.
- **Light/dark switch** (sun/moon Codex icons) in the header and on the login page. It follows the system setting until someone chooses; the choice is remembered on that device. Dark colours come from Codex's dark tokens.
- Footer: "উইকিমিডিয়া বাংলাদেশ পরিচালিত · গোপনীয়তা নীতি · আচরণবিধি · উৎস কোড". Use the WMBD logo per its usage guide, and never imply this is a Wikimedia Foundation service.

**Mockups v1** (27 Nov 2026): [design canvas](https://claude.ai/artifact/3sgJkY7AM1gHBcBuh3iskT) (private to the owner), with source files in [`design/mockups/`](design/mockups/). Nine screens:
- **Member, phone:** login, dashboard, event page, one-click registration, invitation card, check-in.
- **Coordinator, desktop:** event form (time and place), member proposal review, wiki update review.

Sample names in the mockups are fictional.

---

## 15. Security

- **OAuth:** state and PKCE checks. The publishing token is requested only when a person first publishes, kept only in their server-side session, and used only for edits they confirm. No refresh tokens are stored.
- **Sessions:** secure, HttpOnly, SameSite=Lax cookies; 14-day session; super admin actions need a login within the last 60 minutes.
- **Django defaults:** CSRF, ORM-only queries, autoescaped templates. A strict **Content-Security-Policy** with no third-party origins. HSTS.
- **Rate limits** per account or session (Toolforge's proxy hides IPs): login, OTP (3 per hour per number), join requests, registration links, "report a concern".
- **Signed links:** registration and verification links are HMAC-signed, single-purpose and expiring (7 days; 15 minutes for OTP).
- **Secrets:** in `toolforge envvars` or encrypted in the database. Never in the repository, which is public. Keys can be rotated.
- **Backups:** nightly encrypted dumps in the tool's home directory (ToolsDB has no offline backups), 14-day retention, restore tested quarterly (§17.3).
- **Dependency hygiene:** pinned requirements, Dependabot or Renovate, `pip-audit` in CI.
- **Privacy in logs:** a redaction filter masks phone numbers, emails and tokens before anything is written.

---

## 16. Testing strategy

| Layer | What | How |
|---|---|---|
| Permissions | Every view × every role × own vs. other community. **A member of Dhaka must never see a Chattogram event**, including via direct URL, search, `.ics` or signed links. Drafts and proposals are visible only to their author and the coordinators | Parametrised pytest matrix; a test fails if a new view has no permission test |
| Wikitext builder | Pre-event and post-event output for real examples; managed-region replacement; human edits outside regions survive | Golden-file tests using the saved example page in `research/` |
| Wiki publishing | The saved edit is exactly the diff that was shown; page changed since preview → review again; page missing or existing; only allowed people can publish each kind of change | respx-mocked MediaWiki API; then real edits on **test.wikipedia.org** from the test tool before bd.wikimedia.org |
| SMS | Request building, Bangla Unicode, segment counting, error codes, quota enforcement, quiet hours, idempotency | Mocked MiM API; one live send to a staff number during setup |
| Email | Templates render in both languages; `.ics` validity | Django mail outbox; `icalendar` parse |
| Flows | Login → onboarding → register → change notice → check-in → conclude → wiki | Playwright end-to-end on a phone-sized viewport |
| Accessibility | Automated checks on key pages | axe-core in Playwright |
| Load (light) | 2,000 members, 500 registrants, bulk send of 2,000 SMS | Locust, once before launch |

---

## 17. Hosting and operations

**Decision: Toolforge.** Toolforge's rules shape several parts of this plan. The biggest is personal data.

### 17.1 Toolforge rules and what we do about them

Source: [Cloud Services Terms of Use](https://wikitech.wikimedia.org/wiki/Wikitech:Cloud_Services_Terms_of_use) (ToU) and Toolforge help pages.

| Rule | What it means for us | What we do |
|---|---|---|
| **Personal data** (ToU §4.2, §7.2): a Toolforge tool must "not collect any other Personal Information … other than … OAuth provided usernames and email addresses". The ToU's definition of Personal Information explicitly includes phone numbers and email addresses, and covers anything that "relates to an identifiable individual". | Phone numbers, an email address other than the wiki one, display names, registration answers (e.g. diet) and photo consent all count. **They are not allowed without an exception.** | **Request an exception from the Cloud Services administrators** (ToU §4.9, "You can request exceptions to a Prohibited Use in limited circumstances"). See §17.2. This must be approved **before real members' data goes into the tool**. |
| **Third-party services** (ToU §5): sending personal data to outside services is allowed "in limited circumstances only". | Phone numbers go to MiM; email addresses go to Brevo. | Include both in the same exception request, naming exactly what is sent. |
| **Anonymising proxy** (§7.2) | The tool never sees visitors' IP addresses. | Rate limits are per account or session, not per IP. No IPs in the audit log. |
| **No third-party resources in the browser** (Cross Site Policy) | No CDN fonts, scripts or analytics. | Codex, fonts and scripts are all self-hosted. |
| **Open source** (Toolforge rules, ToU §6) | The code must be public under an OSI licence. | Public repository, GPL-3.0-or-later. Secrets never go in the repository. |
| **Shared outbound IP**: all tools leave through one NAT address (`185.15.56.1` at the time of research; check from inside the tool). | MiM requires IP whitelisting (§2.5). Whitelisting a shared IP means the whitelist is no real barrier, so security rests on the API key. | Whitelist the Toolforge IP at MiM. Keep the API key encrypted and rotate it if in doubt. Keep a modest prepaid balance with low-balance alerts. The health page compares the current outbound IP with the whitelisted one. Follow the cloud-announce list for IP changes (e.g. the IPv6 migration). |
| **Mail relay limits** (about 100/hour per sender, bulk needs approval) | Too low for announcements to large communities. | Brevo as the main provider, with the relay as fallback (§9.2). |
| **Front-proxy limit**: 100 requests per minute per visitor IP | Many people on one venue Wi-Fi share an IP. | Light pages, no polling. The check-in screen needs few requests. |
| **ToolsDB**: shared MariaDB, **no offline backups**; databases ending in `_p` are public; table names and sizes are visible to everyone. | We must back up ourselves and avoid revealing names. | Database name without `_p`. Field-level encryption for phone numbers, answers and credentials. Nightly encrypted dumps (§17.3). |
| **Access**: tool maintainers and Toolforge administrators can technically reach the tool's data. | This must be disclosed. | Only 2–3 trusted WMBD people as maintainers. The privacy statement says this plainly. |
| **US hosting** (Wikimedia's Ashburn data centre) | Data is stored outside Bangladesh. | Bangladesh's 2026 Act allows this with consent (§2.7), so the consent text says so. |

### 17.2 The exception request (phase 0, a blocker for launch)

A Phabricator task for the Cloud Services (WMCS) administrators, written in English, containing:
- **What the tool does and why:** invite-only offline meetups for WMBD regional communities, for participants' safety.
- **Each data item, why it's needed and how long it's kept:**
  - phone number (SMS reminders and changes);
  - alternative email;
  - display name;
  - registration answers, with sensitive ones (diet) purged 30 days after the event;
  - photo consent;
  - attendance.
- **Third parties:** MiM SMS (Bangladesh) receives phone numbers and message text. Brevo (EU) receives email addresses and message content.
- **Safeguards:** field encryption, per-community access control, audited reveals of phone numbers, retention purges, no IP logging, encrypted backups, trusted maintainers only.
- The draft **privacy statement** (Bangla and English).
- Contacts: the tool maintainers and WMBD.

**If the request is refused or only partly approved,** each feature that depends on it sits behind a switch: `PHONE_AND_SMS`, `EMAIL_OVERRIDE`, `BREVO`, `REGISTRATION_QUESTIONS`, `PHOTO_CONSENT`, `DISPLAY_NAME`. The tool still works with only OAuth usernames and emails, the Toolforge mail relay and no SMS. You would then decide how to continue.

### 17.3 Setup on Toolforge

- **Tools:** `addakhana` for production and `addakhana-test` for staging (names to decide, Q1 in §20). The address becomes `https://<tool>.toolforge.org`; Toolforge does not support custom domains. WMBD's site and the on-wiki pages link to it.
- **Build:** the Toolforge build service (Cloud Native Buildpacks) builds from the public git repository using the `Procfile`:
  ```
  toolforge build start <repo-url>
  toolforge webservice buildservice start
  ```
- **Worker:** a continuous job running `qcluster`, defined in `jobs.yaml` (`toolforge jobs load jobs.yaml`), using the tool's own build image.
- **Migrations:** a one-off job after each build, before the web service and worker restart.
- **Secrets:** `toolforge envvars` holds the Django secret key, the field-encryption key and the OAuth client secrets. Provider credentials (MiM, Brevo) are entered by super admins in Settings and stored encrypted.
- **Database:** ToolsDB, with credentials provided by Toolforge.
- **Backups:** a scheduled job runs a nightly `mysqldump`, encrypts it with `age`, and keeps it in the tool's home directory (permissions 600) for 14 days. ToolsDB has no offline backups of its own. A restore is tested every quarter on the test tool.
- **Logs:** application logs go to the database for the super admin viewer (§13) and to stdout.
- **Monitoring:** the health page (§13), an external uptime check of a page with no personal data, and email alerts to super admins on errors, low SMS balance, a changed outbound IP or failed backups.
- **Staging:** the test tool uses test.wikipedia.org with its own OAuth consumers, and the console SMS provider, so no real SMS is sent.
- **Deploying:** build, then migrate, then restart web and worker. Rollback means rebuilding the previous git tag. Steps are written in `docs/runbook.md`.
- **Quotas:** Toolforge's defaults should be enough. More can be requested on Phabricator.
- **Runbook** (`docs/runbook.md`) covers rotating keys, restoring a backup, adding a super admin or maintainer, handling a data breach, updating the MiM whitelist after an IP change, and switching email providers. A data breach must be reported to WMF immediately and, under the 2026 Act, to the data protection authority (§2.7).

---

## 18. Delivery phases

Each phase ends with something you can try.

| Phase | Scope | Done when |
|---|---|---|
| **0. Setup** | Production and test Toolforge tools, public repository, CI. Register the two OAuth consumers (login is automatic; publishing needs review). **File the Cloud Services personal-data exception request.** Brevo account with domain authentication. MiM account, sender ID, whitelist the Toolforge outbound IP. Privacy statement. Agree the template mapping with the community. | Login works on the test tool |
| **1. Core** | Accounts and onboarding; communities and roles; members (add, import from a past page, remove, join requests); events (draft, publish, edit, cancel); venues; questions; registration (one-click, waitlist, approval); member dashboard; email via Brevo or the Toolforge relay; `.ics`; Bangla UI. Features needing the exception stay switched off on production until it is approved. | A Dhaka coordinator can run a real event end-to-end with email only |
| **2. SMS, notifications and member proposals** | MiM adapter, OTP, quotas, quiet hours, change detection with notifications, reminders, nudges, delivery records and retries, Brevo webhooks. **Member event proposals with coordinator approval, and host change requests** (§6.9). | Date-change SMS reaches registrants in Bangla; a member's proposal is approved and published |
| **3. Wiki and the day itself** | Wiki page creation with preview; **user-supervised publishing** (diff review, edit from the person's own account); completing the page after the event; notes; participant list; wiki-pending reminders; check-in with QR; attendance claims; past-attended history | After a pilot event, a coordinator completes the wiki page in one reviewed edit |
| **4. Admin, hardening, launch** | Log viewer, health page, audit export, retention jobs, backups and a restore test, data export and deletion, accessibility pass, Bangla copy review, load test, security review | **Pilot** with the Dhaka community for one monthly meetup, then rollout to the other approved communities |

SMS (phase 2) and the other exception-dependent features go live on production only after the Cloud Services administrators approve (§17.2).

---

## 19. Risks and mitigations

| Risk | Mitigation |
|---|---|
| **Cloud Services administrators refuse or limit the personal-data exception** (phone numbers, alternative email, answers, sending data to MiM and Brevo) | File it in phase 0 with a concrete privacy statement and safeguards. Each dependent feature has a switch, so the tool still runs with OAuth usernames and emails (§17.2). |
| Shared Toolforge outbound IP: the MiM whitelist protects little, and the IP can change | API key kept encrypted and rotatable, modest prepaid balance, daily balance check and alert, the health page compares current and whitelisted IP, follow cloud-announce. |
| ToolsDB has no offline backups | Our own nightly encrypted dumps, plus a quarterly restore test. |
| OAuth review of the publishing consumer takes time (median about 3 days, sometimes weeks) | Register it on day 1. Phases 1–2 don't need it. |
| Without a bot, wiki pages stay incomplete if nobody clicks Publish | After an event concludes, coordinators get in-tool and email reminders until the page is completed, and dashboards show a "wiki pending" badge. Any coordinator can do it, not only the creator. |
| Brevo's free plan (about 300 emails/day) is too small for a big announcement | Paid plan, or announcements spread over two days. Transactional mail falls back to the Toolforge relay. The health page shows the quota. |
| Someone edits the template or page structure on-wiki and breaks the generated wikitext | Parameter mapping is configuration. Managed regions. The diff preview shows problems before anyone publishes, and the page is never overwritten wholesale. |
| SMS costs grow | Per-community quotas, segment and cost estimate shown before sending, SMS off by default for announcements, short Bangla templates. |
| Personal data leak | Minimal data, field encryption, masked phones with audited reveals, retention purges, no third-party scripts, encrypted backups, few and trusted maintainers. |
| Members don't adopt it ("too many steps") | One-click registration, import of past participants, signed links from SMS and email, and wiki pages that look the same as before. |
| Too many approvals slow things down (member proposals, host change requests) | Any coordinator can approve. Proposals show a pending count on coordinators' dashboards. Hosts can still edit text, agenda and notes freely. |
| Bus factor (one maintainer) | Conventional stack, this plan plus a README and runbook, public repository, 2–3 maintainers on the Toolforge tool. |
| Coordinators type the venue on-wiki anyway | Warnings in the tool. A read-only check of the public page before the event flags venue text and alerts super admins, who can ask wiki admins for revision deletion. |

---

## 20. Open questions for you

Settled (27 Nov 2026): **Toolforge** for hosting; **Brevo** available as an email provider; **no bot**, so wiki edits come from each person's own account after they review them; **members can propose events**, which coordinators approve.

1. **Name:** the Toolforge tool name becomes the address (e.g. `addakhana.toolforge.org`). আড্ডাখানা (Addakhana), নিমন্ত্রণ (Nimontron), মিলনমেলা (Milonmela), or something else?
2. **Phone number:** required for all members, or optional? Verify it with an SMS code (about 1 SMS per member)? This depends on the Toolforge exception.
3. **Pre-event wiki disclosure:** is showing **month and year** before the event acceptable? It is already in the page title and avoids broken categories. And the **district**?
4. **Chief vs. deputy coordinators:** same event powers, with only the chief managing deputies? Or should deputies need the chief's approval to publish or send SMS?
5. **Usernames on the wiki after the event:** publish attended participants by default with a per-person opt-out (current plan), or opt-in?
6. **Cross-community attendance:** can coordinators invite individual users from other communities to an event (current plan: yes, as extra invitees)? Should members see other communities' events at all? (Current plan: no.)
7. **Join requests:** should visitors be able to request to join a community, or should only coordinators add people?
8. **Member proposals:** after approval, what can the proposer (host) do? Current plan (§6.9): edit text and agenda, see registrants' names and answers but not phone numbers, check people in and email registrants. Date, time, venue, capacity, cancelling and SMS need a coordinator's approval. Should proposals be on for every community by default?
9. **Language:** Bangla-only UI, or Bangla plus English?
10. **Who are the first super admins and Toolforge maintainers,** and who is the safety contact for "report a concern"?
11. **Brevo:** which WMBD address and domain should emails come from? Free plan to start, or paid?
12. **Facebook event IDs and hashtags:** keep supporting them? They are in the template, so the plan keeps them.

---

## 21. Before we write code: setup checklist

- [ ] Decide the open questions above, especially 1, 2, 3 and 8.
- [ ] Create the Toolforge tools (production and test) and add 2–3 trusted WMBD maintainers.
- [ ] Write and file the **Cloud Services personal-data exception request** (§17.2).
- [ ] Register the two OAuth consumers on Meta-Wiki, limited to bd.wikimedia.org (§2.4). Register the publishing consumer first, because it needs review. Register separate consumers on test.wikipedia.org for staging.
- [ ] MiM: account, API key, sender ID application. Check the tool's outbound IP from inside Toolforge, then have MiM whitelist it.
- [ ] Brevo: account, authenticate WMBD's sending domain (SPF and DKIM), API key, delivery webhook.
- [ ] Draft the privacy statement and consent text in Bangla and English. It must mention Toolforge and US hosting, that maintainers and Cloud administrators can access the data, and what goes to MiM and Brevo.
- [ ] Tell the community about the plan (e.g. on the Dhaka community talk page) and propose the optional template change (§8.3).
- [ ] Choose 2–3 pilot coordinators (Dhaka).

---

## Appendix A: wikitext the tool will write

**Before the event** (for a meetup on 13 December 2026, 15:00–18:00, at a private venue):

```wikitext
{{তথ্যছক কার্যক্রম
| ধরন              = মিটআপ
| কার্যক্রমের স্থান  = অফলাইন
| শিরোনাম           = ঢাকা উইকিমিডিয়া মিটআপ, ডিসেম্বর ২০২৬
| আয়োজক ১          = ঢাকা উইকিমিডিয়া সম্প্রদায়
| ভেন্যু             = নিবন্ধিত সদস্যদের জানানো হবে
| জেলা              = ঢাকা
| বিভাগ             = ঢাকা
| দিন               =
| মাস               = 12
| বছর               = 2026
| যোগাযোগের ব্যক্তি ১ = [[User:Example|উদাহরণ ব্যবহারকারী]]
| ইমেইল ১           = example@example.org
| টুইটার হ্যাশট্যাগ   = #WikimediaBD
}}
'''[[ঢাকা উইকিমিডিয়া সম্প্রদায়]]''' আয়োজিত উইকিমিডিয়ানদের মাসিক সভা। এটি একটি আমন্ত্রণভিত্তিক আয়োজন; সম্প্রদায়ের সদস্যরা [https://<tool-url>/e/k7q2 আড্ডাখানায়] লগইন করে নিবন্ধন করতে পারবেন।

== কার্যবিবরণী ==
# উইকিপিডিয়ানদের মধ্যে কুশলাদি বিনিময়।
# সম্প্রদায়ের চলমান কার্যক্রম নিয়ে আলোচনা।

== অংশগ্রহণকারী ==
<!-- আড্ডাখানা:অংশগ্রহণকারী:শুরু (এই অংশটি টুল থেকে স্বয়ংক্রিয়ভাবে হালনাগাদ হয়) -->
নিরাপত্তার কারণে অংশগ্রহণকারীদের তালিকা আয়োজন শেষ হওয়ার পর প্রকাশ করা হবে।
<!-- আড্ডাখানা:অংশগ্রহণকারী:শেষ -->

[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]
```

**After the event** (only the changed parts are shown):

```wikitext
| ভেন্যু             = উইকিমিডিয়া বাংলাদেশ কার্যালয়
| অবস্থান            = মিরপুর-১
| দিন               = 13
| শুরুর ঘণ্টা         = 15
| শুরুর মিনিট        = 00
| সমাপ্তির ঘণ্টা       = 18
| সমাপ্তির মিনিট      = 00
...
== অংশগ্রহণকারী ==
<!-- আড্ডাখানা:অংশগ্রহণকারী:শুরু (এই অংশটি টুল থেকে স্বয়ংক্রিয়ভাবে হালনাগাদ হয়) -->
# {{অংশগ্রহণকারী|নাম=উদাহরণ ব্যবহারকারী|ব্যবহারকারী=Example}}
# {{অংশগ্রহণকারী|নাম=দ্বিতীয় ব্যবহারকারী|ব্যবহারকারী=Example2}}
<!-- আড্ডাখানা:অংশগ্রহণকারী:শেষ -->

== সভার নোট ==
<!-- আড্ডাখানা:নোট:শুরু -->
* পরবর্তী মিটআপ জানুয়ারির দ্বিতীয় সপ্তাহে।
<!-- আড্ডাখানা:নোট:শেষ -->

== চিত্রশালা ==
{{কমন্স বিষয়শ্রেণী|Dhaka Wikimedia Meetup, December 2026}}
```
(`[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]` is removed.)

---

## Appendix B: sample notification texts

Bangla SMS uses Unicode, so keep each message within 2 segments. Links point to the tool and require login before venue details are shown.

| Purpose | SMS (Bangla) |
|---|---|
| New event | `ঢাকা উইকিমিডিয়া মিটআপ, ১৩ ডিসেম্বর বিকাল ৩টা। আসছেন? নিবন্ধন: <link>` |
| Registration confirmed | `নিবন্ধন সম্পন্ন: ঢাকা মিটআপ, ১৩ ডিসেম্বর বিকাল ৩টা। বিস্তারিত: <link>` |
| Time changed | `সময় পরিবর্তন: ঢাকা মিটআপ এখন ১৪ ডিসেম্বর বিকাল ৪টায়। বিস্তারিত: <link>` |
| Venue changed | `ভেন্যু পরিবর্তন হয়েছে: ঢাকা মিটআপ, ১৩ ডিসেম্বর। নতুন ঠিকানা দেখুন: <link>` |
| Reminder | `আগামীকাল বিকাল ৩টায় ঢাকা মিটআপ। ভেন্যু ও বিস্তারিত: <link>` |
| Cancelled | `দুঃখিত, ১৩ ডিসেম্বরের ঢাকা মিটআপ বাতিল করা হয়েছে। বিস্তারিত: <link>` |
| OTP | `আড্ডাখানা যাচাই কোড: 482915 (১০ মিনিট বৈধ)` (OTP digits are ASCII so phones can auto-fill them) |

The venue is never put in SMS. If a message is forwarded, the venue doesn't travel with it.

---

## Appendix C: glossary

| Term | Meaning |
|---|---|
| প্রধান সমন্বয়ক | Chief coordinator of a regional community |
| সহ-সমন্বয়ক | Deputy coordinator (up to 4 per community) |
| আড্ডা / মিটআপ | Informal community meetup |
| তথ্যছক কার্যক্রম | The event infobox template on bd.wikimedia.org |
| অংশগ্রহণকারী | The participant line template |
| কার্যবিবরণী | Agenda / proceedings section on event pages |
| SUL / central ID | Wikimedia's single global account and its numeric ID |
| Managed region | Part of a wiki page the tool maintains, marked with HTML comments |
| Segment | One SMS unit: 160 GSM-7 characters or 70 Unicode (Bangla) characters; longer messages are split |
