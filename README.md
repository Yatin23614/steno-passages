# Steno passages

**Looking for the app?** [Download Steno Dictation for Android](https://github.com/Yatin23614/steno-passages/releases/latest)

Dictation practice passages in English and Hindi, for a shorthand practice app. New ones are added every week.

**Source: Press Information Bureau, Government of India** (https://www.pib.gov.in). Each passage is an unbroken extract from a
press release. `id` is the release number; the original is at `https://www.pib.gov.in/PressReleasePage.aspx?PRID=<id>`.
PIB allows free reproduction if the text is accurate, not misleading, and the source is acknowledged. This is not an official PIB project.

- `passages/en.json`, `passages/hi.json`: the passages (`t` title, `d` date, `k` topic, `n` words, `p` text)
- `passages/version.json`: changes whenever passages are added
- `tools/collect.py`: collects and filters releases
- `.github/workflows/update.yml`: the weekly job. To run it now: Actions, Add new passages, Run workflow.
- `docs/`: the app's download page
