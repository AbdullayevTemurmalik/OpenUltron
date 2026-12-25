# Security policy

Ultron can hear you, see your screen and act on your PC and phone, so security reports are very welcome.

## Reporting a vulnerability

**Please do not open a public issue, pull request or discussion for a security problem.**

Report it privately: go to the [Security tab](https://github.com/codeWithNitish01/OpenUltron/security) and choose **Report a vulnerability**. Only the maintainers can see the report.

Please include:

- what an attacker can do, and what they need first (on the same machine, on the same network, a web page you visit, text Ultron reads);
- the steps to reproduce it, or a small proof of concept;
- the version or commit, your operating system, and whether it is the PC or the Android app;
- a suggested fix, if you have one.

Remove API keys, tokens and personal data from logs and screenshots before you attach them.

## What happens next

This is a community project, so there is no guaranteed response time. A maintainer will confirm the report, work on a fix in private where possible, and publish an advisory once users can update. Please keep the details private until then. You will be credited unless you ask not to be.

## Supported versions

Fixes go into `main` and the next release. Older releases and test builds are not patched separately: please update.

## In scope

- The local server and the HUD, including anything a web page or another device can reach.
- The link between the phone and the PC.
- Actions taken without the confirmation they should ask for, including through text that Ultron reads (prompt injection).
- API keys, voice data, screen or camera images and memory leaving the device, or being readable by someone who should not.
- The installers, the Android app and the published release files.

## Out of scope

- Attacks that need an attacker who already controls your user account or your unlocked device.
- Problems in a third-party AI provider or service itself.
- Scanner output with no working way to exploit it.

## Testing safely

Test only on your own devices, accounts and keys.

For what data leaves your machine, see [Privacy](README.md#privacy) and the [security assessment](SECURITY-ASSESSMENT.md).
