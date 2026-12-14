# Wellows Site Audit Kit: start here

This kit audits one website at a time and builds a client-ready report on its
technical SEO, AI search visibility (AEO and GEO) and AI crawler access. Claude
does the work: it collects the evidence, judges every check, has two independent
reviewers check its verdicts, and builds two files for the client.

- **The report:** one HTML file, opened in any browser.
- **The deck:** a PowerPoint for the client meeting.

If you received the kit as a zip, `KIT-VERSION.txt` says which version it is.

## 1. Install it (once)

You need three programs.

1. **The Claude desktop app**, signed in with your Wellows account:
   https://claude.ai/download. The kit runs in its **Code** tab.
2. **Python 3.10 or newer:** https://www.python.org/downloads/
   - Windows: in the installer, tick **Add python.exe to PATH**, then click
     Install Now.
   - Mac: use the python.org installer, not Homebrew. Afterwards open
     Applications > Python 3.x and double-click **Install Certificates.command**.
3. **Git**, which downloads the kit and its updates.
   - Windows: https://git-scm.com/download/win. The default installer options
     are fine.
   - Mac: open Terminal and type `git --version`. If the Mac offers to install
     the command line developer tools, click Install.

Then download the kit:

4. Open PowerShell on Windows, or Terminal on a Mac, and type these two lines:
   ```
   cd ~
   git clone https://github.com/muhammadhassan-commits/Client-audit-report.git wellows-site-audit
   ```
   This makes the folder `wellows-site-audit` in your home folder. Leave it
   there. Avoid a OneDrive or iCloud folder: every audit saves many evidence
   files, and syncing them slows everything down.
5. Run the setup:
   - **Windows:** double-click `setup-windows.bat`.
   - **Mac:** double-click `setup-mac.command`. If the Mac refuses, right-click
     it and choose **Open**.

Setup installs the Python packages and a copy of the Chromium browser (a large
download), creates your settings file `.env`, and checks that this computer can
open HTTPS pages. It ends with a summary. Every line should say **ready**,
**works** or **set**. If one does not, see section 5.

### The PageSpeed key (recommended)

The speed checks use Google's PageSpeed Insights. Without a key, Google limits
how often the kit can ask, and those checks can end up Not tested. The key is
free:

1. Go to https://console.cloud.google.com and sign in with your Wellows Google
   account.
2. APIs & Services > Library > search **PageSpeed Insights API** > **Enable**.
3. APIs & Services > Credentials > **Create credentials** > **API key**. Copy it.
4. Setup asks for it. You can also paste it later into `.env`, after
   `PSI_API_KEY=`. Open `.env` with Notepad or TextEdit.

Keep `.env` private. Never email it or paste it into a chat.

## 2. Run an audit

1. Open the Claude desktop app and go to the **Code** tab.
2. Choose this kit folder as the folder to work in. Claude must start in this
   folder, because that is where it reads its instructions (`CLAUDE.md`).
3. Type the domain and the client's name:
   ```
   /audit example.com Example Ltd
   ```
4. Claude asks permission the first time it runs each kind of command. Allow
   them for this folder.

Claude then works on its own: it collects the evidence, writes a verdict for every
check, runs the two-reviewer quality check, and builds the report and the deck.
The review alone took 1 hour 40 minutes to 3 hours 40 minutes on recent audits.
Keep the laptop awake and online until Claude replies. For a quick draft without
the review, add "skip the judges" to your request.

**Audit only sites Wellows owns or is engaged to audit.**

### Where the results are

Everything for one audit is in `out/<domain>/`:

| File | What it is |
|---|---|
| `out/<domain>/report/<domain>-technical-audit.html` | The client report. Send this. |
| `out/<domain>/report/<domain>-technical-audit.pptx` | The client deck. |
| `out/<domain>/report/summary.md` | A short summary for you. |
| `out/<domain>/findings.json` | Every verdict, in the form the report is built from. |
| `out/<domain>/data/` | The raw evidence behind every verdict. |

`out/` holds client data. Do not share the folder itself.

### Asking for changes to a report

Ask Claude in the same folder, in plain words. For example: "In the
example.com report, make the K5 fix shorter and rebuild the report and deck."
Claude edits `findings.json` and rebuilds. Edit `findings.json` by hand only if
you are comfortable with JSON, then rebuild with:

```
python scripts/build_report.py example.com
python scripts/07_build_deck.py example.com
```

On a Mac, type `python3` in place of `python`.

## 3. Change the kit

The kit is plain text files. Change them with any text editor, or ask Claude to
make the change, which is easier. For example: "Add a check to
framework/checks.md for missing cookie banners, with its standard in
framework/references.json."

| To change | Edit |
|---|---|
| How Claude runs an audit and writes the client copy | `CLAUDE.md` |
| Traps learned on past audits, and the quality review | `framework/audit-lessons.md` |
| The checks, their benchmarks and default severities | `framework/checks.md` |
| The standard printed under each check | `framework/references.json` |
| The AI and search crawlers tested | `framework/agents.json` |
| The look of the report | `templates/report.html` (follow the design rules in `CLAUDE.md`) |
| The deck | `scripts/07_build_deck.py` |
| What `/audit` asks Claude to do | `.claude/commands/audit.md` |

Two things to know:
- **Every check in `framework/checks.md` must appear in every findings file.**
  After you add a check, the report builder refuses to build an audit that has no
  verdict for it. Ask Claude to add the verdict, or rebuild an older audit to see
  the message.
- **Test a change on an existing audit.** Rebuild one you already have (the
  commands above) and open the report.

Before a big change, copy the whole kit folder as a backup.

## 4. Getting a newer version

In PowerShell or Terminal, type:

```
cd ~/wellows-site-audit
git pull
```

Then run the setup again. Your audits (`out/`) and your settings (`.env`) stay
as they are: Git never touches them.

If Git says your local changes would be overwritten, you changed kit files
yourself. Ask Claude in the kit folder: "Update the kit from GitHub and keep my
changes."

**The kit's GitHub repo is public.** Git leaves `out/` and `.env` out of every
upload, but anything written into the kit's own files is visible to anyone.
Never put client names, client data or keys in them.

To send your own changes back, ask to be added to the GitHub repo, then ask
Claude to commit and push them. Without access, build a package of your whole
kit and send the zip (it leaves out `.env` and `out/` for you):

```
python scripts/make_package.py
```

The zip lands in `dist/`.

### If you started from a zip

If your unzipped kit is already called `wellows-site-audit` in your home folder,
rename it first, for example to `wellows-site-audit-old`. Then download the kit
with `git clone` (section 1, step 4). Move your `out` folder and your `.env` file
from the old folder into the new one, and run the setup again. From then on,
`git pull` gets every update.

## 5. If something goes wrong

| What you see | What to do |
|---|---|
| "'git' is not recognized" | Install Git (section 1). Close PowerShell, open it again, and type the commands again. |
| "Python 3.10 or newer was not found" | Install Python (section 1). On Windows, tick Add python.exe to PATH. Close and reopen the setup. |
| "This Python refuses to install packages" (Mac) | Install Python from python.org rather than Homebrew, then run setup again. |
| Setup: HTTPS FAILED, "certificate" | Antivirus or a company proxy inspects HTTPS and setup could not read its certificate. Ask IT for the inspection root certificate as a .pem file, then add `REQUESTS_CA_BUNDLE=<path to the file>` to `.env`. |
| Setup: HTTPS FAILED, "network" | The laptop is offline or a firewall blocks Python. Try another network. |
| Every fetch fails after you moved the kit folder | Run setup again. It saves the certificate file's location in `.env`. |
| Rendering checks (Chromium) not installed | Run setup again. Without Chromium the M checks are reported as Not tested, and the deck has no screenshots. |
| PageSpeed key not set, or the K checks say "429" | Add your key to `.env` (section 1). |
| Python warning about which Python Claude Code will run | Run the command the summary prints. |
| Claude stops: the site is unreachable or shows a challenge page | The site or its host is blocking automated visits. Claude tells you what it saw. Try again later, or ask Claude to rerun with a slower request rate. |
| Claude uses `python` where the instructions say `python3` | Normal on Windows. |
