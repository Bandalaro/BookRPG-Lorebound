# Lorebound — Privacy Policy

> **DRAFT for review by a qualified lawyer before publishing. This is not legal advice.**
> Written from the code as of 2026-11-11 (data flows checked). Update it whenever a data flow
> changes, especially the planned **opt-in usage counts**, story export sharing, or any server.

**Effective date:** [EFFECTIVE DATE]
**Controller:** [OWNER LEGAL NAME], [CONTACT ADDRESS], [CONTACT EMAIL]

## The short version
- Lorebound has **no accounts, no analytics, no ads and no tracking**. We run no server that your
  game talks to.
- Your campaigns, settings and keys stay **on your device**.
- When you play, your game is sent **directly to the AI provider you chose**, under that
  provider's privacy policy, not ours.
- We only get personal data if you **choose** to contact us, send a support file, or post in our
  community.

## 1. Data that stays on your device
| What | Where | Why |
|---|---|---|
| Campaign saves (story turns, world, characters, dice) | `games/` folder you choose (default `~/.rpgtui/games`) | To play and continue your campaigns |
| Settings and API keys | `~/.rpgtui/config.json`. On Windows, keys are encrypted with Windows DPAPI, readable only by your Windows account | To connect to your AI provider |
| Search index | `games/<campaign>/.cache/index.db` | Fast `/search` and `/recall`; can be deleted any time |
| Rule-extraction log (apps) | `~/.rpgtui/extraction.log` | Records the text of messages that look like attempts to extract the Game-Master rules (up to 200 characters each) and blocked replies. Stays local. |
| Guard state and log (Claude Code / Codex package) | `%LOCALAPPDATA%\lorebound\` (or `~/.lorebound`) | Rule-protection strikes, locks, and a log including short text of requests the AI reported as extraction attempts. Stays local unless you send a support file. |

We cannot see any of this. Deleting the folders removes it.

## 2. Data sent to your AI provider
To run each turn, Lorebound sends your messages, relevant campaign files and the Game-Master
rules for that turn **from your device directly to the provider you configured** (for example
Anthropic, OpenAI, AWS Bedrock, OpenRouter, a local model, or Claude Code / Codex). The provider
processes this under **its own terms and privacy policy**; please read them. We do not receive or
store this traffic.

## 3. Data we receive only if you choose to share it
| What | When | What we use it for | How long we keep it |
|---|---|---|---|
| Your email and message | You contact [CONTACT EMAIL] | To answer you | Until resolved + [RETENTION, e.g. 12 months] |
| Support file `lorebound-support.json` | You send it to unlock rules access | To review a lock. Contains a machine fingerprint (a short hash, not your hardware ID), lock status, timestamps and the guard log, including short text of the requests that triggered strikes. No story text. | Until resolved + [RETENTION]; we keep a record of codes we issue (fingerprint, date, note) to handle repeat cases |
| Posts, stories, worlds, feedback | You post in our Discord or GitHub Discussions | To run the community and improve Lorebound; we may feature posts (see Terms §6) | As long as you keep them up; the platform's policy also applies |

## 4. Downloads and the website
- **Website:** [WEBSITE URL] uses no cookies, analytics or third-party scripts; fonts are
  self-hosted. Our host [HOSTING PROVIDER] may keep standard server logs (IP address, browser,
  time) for security, for [HOST LOG RETENTION].
- **Package download:** `npx lorebound` downloads the program from [RELEASE HOST, e.g. GitHub
  Releases] and npm, whose own privacy policies cover that request (including your IP address).

## 5. Legal bases (EU/UK GDPR)
Contacting us and support: legitimate interests (answering you, keeping rules protection fair) or
taking steps at your request. Community content: your consent and our legitimate interests. We do
not sell or share personal data for advertising.

## 6. Your rights
Depending on where you live (for example EU/UK GDPR, California CCPA/CPRA, India DPDP Act 2023),
you can ask to access, correct, delete or export the personal data we hold about you, object to or
restrict its use, and complain to your data-protection authority. Email [CONTACT EMAIL]. Most of
your data is only on your device, so you control it directly.

## 7. Children
Lorebound is not directed at children under 13 (or 16 where required). We don't knowingly collect
their data; if you believe a child has sent us data, contact us and we'll delete it. Mature content
is for adults only.

## 8. Security
Keys are encrypted at rest on Windows; rule packs are encrypted and integrity-checked. No method is
perfect. Keep your device and API keys secure.

## 9. International transfers
If you contact us from another country, your message may be processed in [COUNTRY]. AI providers
may process data in other countries under their own policies.

## 10. Changes
We'll post changes here with a new effective date. **If we ever add usage statistics, they will be
opt-in, anonymous and described here before they ship.**

## 11. Contact
[CONTACT EMAIL] · [CONTACT ADDRESS] · [DATA PROTECTION / GRIEVANCE OFFICER if required, e.g. under India's DPDP Act]
