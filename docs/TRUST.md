<p align="center"><a href="../README.md"><img src="assets/anim/page-header.svg" alt="MiniWireshark home" width="100%"></a></p>

<p align="center"><a href="../README.md">Home</a> · <a href="README.md">All docs</a> · <a href="INSTALL.md">Install</a> · <a href="USER-GUIDE.md">User guide</a> · <a href="TRUST.md">Trust</a> · <a href="FAQ.md">FAQ</a> · <a href="GLOSSARY.md">Glossary</a></p>

# Can I trust MiniWireshark? Check for yourself

A network monitor sees everything your computer sends, so you should be skeptical about it. This page doesn't ask you to take anything on faith. Each claim below comes with a way to check it yourself.

**On this page:** [In short](#in-short) · [1. Check the download](#1-check-the-download) · [2. Check what it sends](#2-check-what-it-sends) · [3. Check what it keeps](#3-check-what-it-keeps) · [4. Check the permissions it asks for](#4-check-the-permissions-it-asks-for) · [5. Check how it is tested](#5-check-how-it-is-tested) · [6. Honest limits](#6-honest-limits) · [7. Found a problem?](#7-found-a-problem)

## In short

| Claim | How to check it |
|---|---|
| It is one readable Python file, with no installer and no compiled code in the download (at run time it caches a compiled copy in its data folder). | Open `miniwireshark.py` in any text editor. Its docstring lists every region in order. |
| The file you downloaded is the published one. | Compare its SHA-256 with the `.sha256` file on the release and with the [version index](VERSIONS.md). |
| It has no telemetry. Everything it sends goes through one gate and is listed. | Open **Security → What MiniWireshark sent**. Turn on the **kill switch** and watch it block everything. |
| It never phones home for updates from anywhere but GitHub. | Read [SECURITY.md](../SECURITY.md#where-updates-come-from). Search the file for `OFFICIAL_UPDATE_REPO`. |
| Its claims are tested. | Run `python miniwireshark.py --self-test` on your own computer (5 to 10 minutes, no capture or admin rights needed). |
| It says what it can't see. | The vantage meter in the bottom-right corner, and **Help → What this computer can see**. |

## 1. Check the download

Download it only from the [official releases page](https://github.com/darkckillerc4/MiniWireshark/releases). Other sites may offer changed copies.

```bash
sha256sum miniwireshark-<version>.py          # Linux
shasum -a 256 miniwireshark-<version>.py      # macOS
```

```powershell
Get-FileHash -Algorithm SHA256 .\miniwireshark-<version>.py   # Windows
```

The value must match the `.sha256` file next to it on the release. Every release since 1.0 is listed with its checksum in [VERSIONS.md](VERSIONS.md). Each release is published by the public [release workflow](../.github/workflows/release.yml) from the commit it names. You can compare the file with `git show v<version>:miniwireshark.py`.

## 2. Check what it sends

MiniWireshark mostly *listens*. It sends something in the following cases, each through one function, `outbound()`, which records the send in a ledger:

| What | When | Where it goes |
|---|---|---|
| Update check | Once a day, unless you turn it off. The first check runs about 4 seconds after the main window first opens, before you have done anything. It is skipped in Safe Mode, in Demo Mode, while a capture file or saved session is open, and with the kill switch on. | `api.github.com`, for the latest release number only |
| Reference lists | Only when you ask: Get or Check now in the Components Center, Refresh now in Settings, or Updates set to *Weekly* (the default is *Manual*; with Weekly a missing list is fetched at start, and an old one again: the vendor and suffix lists after 30 days, IP-to-network and DNS-resolver lists after 14, tracker and threat lists after 7) | `wireshark.org` (vendor names), `publicsuffix.org`, and each optional list you turn on there (`iana.org`, `iptoasn.com`, `raw.githubusercontent.com`, `feodotracker.abuse.ch`, `spamhaus.org`). Plain file downloads. |
| Private Python and packages | Only when you approve the download list, and when you press the *Newer Python* check | `github.com` (a standalone Python build, pinned by SHA-256), `python.org` (the Windows fallback installer, checked for its signature) and the Python Package Index (`pypi.org`, `files.pythonhosted.org`) |
| Self-update | Only if you turn on *Offer to install updates*, and only for a signed release | `github.com` release files |
| Npcap (Windows) | Only when you choose to install it | `npcap.com` |
| Health checks | Every 30 seconds (the default) while watching live, but only on a network you marked as yours, with Active Scanning on (never in Quiet Mode). Turn them off in **Settings → Network Health**. | Your router, your DNS server, and one test address: `1.1.1.1` port 443 (Cloudflare) unless you change it there |
| Device discovery (Active Mode) | Only on your own subnet, and never on a network you haven't trusted | Devices on your local network |
| Country lookup | **Off** by default; only for addresses seen while watching live | An online lookup service over HTTPS (`ipwho.is`, `get.geojs.io` or `ipapi.co`), only if you turn it on |
| Pi-hole / AdGuard Home | Only if you add one | The helper you added, on your network |
| Router port-forwarding check | Only when you press the button | Your router |
| Open a local service | Only when you open one from Websites → Local services. When MiniWireshark runs as administrator with no user to open it as (a root login, or an elevated copy on Windows), it doesn't open the browser and shows the address to type instead. | Your browser, at `127.0.0.1` (this computer) |
| Local services web-page check | **Off** by default: nothing is sent to these services on its own. Only after you tick *Check which ones are web pages* in Websites → Local services (setting `local_services.probe`): when the list is read, and again on **Refresh**. Never in Demo Mode. | Only this computer: one `GET /` (plain HTTP, then HTTPS without checking the certificate if the answer looks like TLS; 1 second, at most 64 KB read, no redirect followed) to each port that may be a web page or that MiniWireshark knows nothing about, at `127.0.0.1` or this computer's own address. Never sent to the ports of databases, Redis, raw printing (9100 to 9109), file sharing (SMB/NetBIOS), mail, DNS, SSH, LDAP, mDNS or SSDP, nor to a program whose name says it is a database, Redis, printing, file sharing or SSH, wherever it listens. A program with no telling name on another port may still be asked. In the ledger, each scan is one line for the plain `GET /` tries, with the number of ports asked ("×3"); each port asked again over HTTPS has a line of its own. |

How to check:

- **Security → What MiniWireshark sent** lists every send, with its purpose and destination.
- The **kill switch** (Settings → Privacy & Lookups) blocks all of it. A blocked send is listed as blocked.
- **Safe Mode** (`--safe`) starts with no automatic capture, no history, no update checks and no automatic downloads (a reference-list refresh you ask for, or have set to Weekly, is the one exception we know of).
- Watch it from outside with your firewall, or with Wireshark itself. Filter on the computer's address while MiniWireshark runs in Demo Mode, which sends nothing with the default settings (if you set reference lists to refresh Weekly, that refresh can still run).
- In the code, a self-test (`outbound_bypasses`) parses the file and fails if any network call skips the gate. That includes `pip` and other programs it starts.

## 3. Check what it keeps

Everything it writes goes in one data folder (see [Installation](INSTALL.md#where-it-keeps-its-files)): logs, sessions, the optional history, and its private packages. History is **off** by default.

- With history off, no record of what you watched is kept after you close the window: no history and no saved session. While you watch, a crash-safe copy of the session is kept and is deleted when you close. Only after a crash does it stay, so the next start can offer it back.
- With history on, the last session is also saved when you close (**Open last autosave**), unless history is set to *Session only*.
- Your device names and notes, the networks you marked as yours and the list of programs on this computer that wait for connections are kept either way.
- **Clear history** in **Settings → History**, answered with *Yes* (delete ALL), deletes all of it: the history, saved packets, the autosave, crash copies, your device names and notes, the remembered networks, the list of programs that wait for connections, and the settings that name what was seen (recent filters, places on the Map, website categories you chose, alert rules for one device or address).
- Passwords, mail logins and message bodies are dropped inside the decoders. A canary self-test plants fake secrets and checks every report, session, CSV, log, history row and clipboard copy for them. The exception is the two raw-packet options (**Keep recent packets on disk** and **Also save raw packets when closing**, both off by default): they save packets unchanged, so those files can contain private information. **Clear history** removes them.
- On Linux and macOS the data folder is closed to other users.
- **Storage used…** in the command palette (`Ctrl+K`) shows what each part takes. Deleting the folder removes everything, except passwords for connected helpers that you saved in the system keychain on macOS or Linux (see [Uninstalling](INSTALL.md#uninstalling)).
- Shareable reports and the Network check-up can replace names and addresses with pseudonyms.

## 4. Check the permissions it asks for

- **Windows:** packet capture needs the [Npcap](https://npcap.com/) driver. With Npcap in its default mode, capture works without administrator rights. If Npcap was installed in its admin-only mode, MiniWireshark asks for administrator rights.
- **Linux and macOS:** capture needs root, `CAP_NET_RAW` or access to `/dev/bpf*`. From 5.3.4 MiniWireshark doesn't start as administrator. It asks for your password only when capture starts. Demo Mode, capture files and the help never ask.

You can always say no. It then opens in limited mode, where you can still use capture files, saved sessions and the demo.

## 5. Check how it is tested

- **Self-test:** 522 tests built into the file (`--self-test`). They cover the decoders, the alert rules, the privacy canary, the outbound gate, corrupt files and clock jumps. Without scapy and psutil, 40 of them are skipped; the [README](../README.md#testing) lists what each setup gives.
- **GUI test:** `--gui-test` drives the real window through every tab, in 128 steps. On Linux 127 pass and 1 is skipped (live capture, which runs only with `--live`); on Windows 125 pass and 3 are skipped (live capture, and two steps that need Linux: the 500-round soak reads /proc and the font check needs X11).
- **CI:** every pull request and every push to `main` runs the self-test on Python 3.8, 3.12 and 3.13, the GUI test on two Ubuntu versions, the self-test and GUI test on Windows, the self-test on macOS, and a [privacy check](../.github/scripts/privacy_check.py) that keeps captures, personal data and keys out of this public repository. Results are on the [Actions page](https://github.com/darkckillerc4/MiniWireshark/actions).
- **Long runs:** a fast replay test tracks memory, threads and Tk interpreters over many simulated hours. 5.3.4 was not re-run for 8 hours on a real PC; the [changelog](../CHANGELOG.md) lists that under Known limits.
- **Screenshots** in these docs are taken from Demo Mode: simulated data with reserved `example.com`, `.org` and `.net` names. Nothing in them is real traffic.

## 6. Honest limits

- **It can only see what reaches this computer.** On Wi-Fi and on most switches, that is mostly this computer's own traffic plus broadcasts. It says so and doesn't guess the rest. Seeing more needs a mirror port, a hub, or a DNS helper such as Pi-hole.
- **Device types are evidence-based guesses.** Every guess shows its confidence and the evidence for it. An IP address alone is never counted as a device.
- **Encrypted traffic stays encrypted.** It sees which site a connection goes to (from DNS and TLS names), not what was said.
- **It is not a replacement for Wireshark.** It covers the common protocols in depth, but Wireshark has thousands of dissectors.
- **It is pure Python.** That is fine for a home or small-office network. On very busy links it says when it falls behind and only counts packets until it catches up.
- **How it is made:** MiniWireshark is a one-person project. Most of the code is written with an AI coding assistant (Claude), then reviewed, tested and released by the maintainer. Each change comes with self-tests, and nothing ships without the maintainer's sign-off.

## 7. Found a problem?

Security issues: please use private reporting, as described in [SECURITY.md](../SECURITY.md). Anything else: [open an issue](https://github.com/darkckillerc4/MiniWireshark/issues/new/choose). If you checked one of the claims above and it didn't hold, that is exactly what we want to hear.

MiniWireshark is an independent project. It is not affiliated with or endorsed by the Wireshark Foundation or the Wireshark project.

<p align="center"><img src="assets/anim/divider-docs.svg" alt="" width="100%"></p>

<p align="center">← <a href="SCREENSHOTS.md">Screenshots</a> &nbsp;|&nbsp; <a href="README.md">All docs</a> &nbsp;|&nbsp; <a href="FAQ.md">FAQ</a> →</p>
