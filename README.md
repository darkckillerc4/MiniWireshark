<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner.svg">
    <img src="docs/assets/banner-light.svg" alt="MiniWireshark: your network, explained in plain English" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/darkckillerc4/MiniWireshark/releases/latest"><img alt="Latest release 5.3.4" src="https://img.shields.io/badge/release-5.3.4-4ea1ff"></a>
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white">
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-555">
  <img alt="Single file" src="https://img.shields.io/badge/distribution-one%20.py%20file-7fbaff">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

<p align="center">
  <a href="#download"><img alt="Download" src="https://img.shields.io/badge/%E2%AC%87-Download-1f6fd1?style=for-the-badge"></a>
  <a href="docs/TRUST.md"><img alt="Can I trust it?" src="https://img.shields.io/badge/%E2%9C%94-Can%20I%20trust%20it%3F-1c8a55?style=for-the-badge"></a>
  <a href="#how-the-engine-works"><img alt="How the engine works" src="https://img.shields.io/badge/%E2%9A%99-The%20engine-7445d6?style=for-the-badge"></a>
  <a href="docs/FAQ.md"><img alt="FAQ" src="https://img.shields.io/badge/%3F-FAQ-555555?style=for-the-badge"></a>
  <a href="docs/KEYBOARD.md"><img alt="Keyboard only" src="https://img.shields.io/badge/%E2%8C%A8-Keyboard-555555?style=for-the-badge"></a>
</p>

**MiniWireshark** is a network monitor for people who are not network engineers. It watches the traffic on your own computer and home or office network, then tells you in plain sentences what is connected, who is using the Internet, which websites are being reached, and whether anything looks wrong. It never presents a guess as a fact.

Under the beginner view is a real analysis workstation, with packet dissection, stream reassembly, expert findings, statistics and a filter language. All of it ships as **one Python file**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-dash.png">
    <img src="docs/assets/screens/light-dash.png" alt="MiniWireshark dashboard showing demo data" width="92%">
  </picture>
  <br><sub>The dashboard showing the built-in <b>demo data</b> (simulated, <code>example.com</code> names). Nothing is captured in Demo Mode.</sub>
</p>

### See it move

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/demo-dark.gif">
    <img src="docs/assets/anim/demo-light.gif" alt="Animation of the dashboard, devices, map and health views with demo data" width="92%">
  </picture>
</p>
<p align="center"><sub>Four views of 5.3.4 in Demo Mode: dashboard, devices, map and health. Simulated data, nothing captured.</sub></p>

### Three steps to your first answer

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/steps-dark.svg">
    <img src="docs/assets/anim/steps-light.svg" alt="Three steps: download one .py file, run python miniwireshark.py or add --demo to explore, then look at what is connected and whether anything looks wrong" width="100%">
  </picture>
</p>

<p align="center"><a href="https://github.com/darkckillerc4/MiniWireshark/releases/latest"><b>Get the latest release</b></a> · <a href="#quick-start">Quick start</a></p>

<sub>The first start on a new computer takes longer: it checks your setup and asks before installing anything.</sub>

---

## Contents

<p align="center">
  <a href="#highlights">Highlights</a> ·
  <a href="#how-the-engine-works">How the engine works</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#download">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#requirements">Requirements</a> ·
  <a href="#privacy-and-safety">Privacy and safety</a> ·
  <a href="#your-data-and-uninstalling">Your data and uninstalling</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#testing">Testing</a> ·
  <a href="#versions-and-downloads">Versions and downloads</a> ·
  <a href="#project-layout">Project layout</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#contributing">Contributing</a> ·
  <a href="#license">License</a>
</p>

<p align="center"><img src="docs/assets/anim/divider-highlights.svg" alt="" width="100%"></p>

## Highlights

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/highlights-dark.svg">
    <img src="docs/assets/anim/highlights-light.svg" alt="Nine highlights: plain-English answers, devices kept apart from websites and hosts, honest coverage, deep analysis, investigations, a security engine, history and reports, accessibility in three languages, and self-maintenance" width="100%">
  </picture>
</p>

<details>
<summary><b>Read more about each one</b></summary>
<br>

| | | |
|---|---|---|
| <img src="docs/assets/icons/investigate.svg" width="36" alt=""> | **Plain-English answers** | The dashboard answers three questions: "Is anything wrong?", "Who is using the Internet?" and "What is new?" Every card opens the evidence behind it. A **Ready?** list at start says what works and how to fix what doesn't, and **Story mode** tells what changed, day by day. |
| <img src="docs/assets/icons/devices.svg" width="36" alt=""> | **Devices, websites and remote hosts kept apart** | A website is a name and never a device. A public address is a remote host and never a device. Each device carries confidence levels and the evidence for them. |
| <img src="docs/assets/icons/map.svg" width="36" alt=""> | **Honest coverage** | A vantage meter, blind spots and a coverage report say what MiniWireshark *can't* see from where it sits. |
| <img src="docs/assets/icons/packets.svg" width="36" alt=""> | **Deep analysis when you want it** | Full Power mode runs every dissector in worker processes (or a thread, where that is faster) and adds TCP reassembly, expert findings, protocol exchanges (DNS, DHCP, TLS, HTTP, SMB, SSH, MQTT, SIP and more), Follow stream, I/O graphs, conversations and a filter language. |
| <img src="docs/assets/icons/health.svg" width="36" alt=""> | **Investigations** | Seven guided questions, from "Why is my Internet slow?" to "Is it my Wi-Fi or the Internet?" and "Why does my call stutter?". Each weighs the evidence for and against, and says when it can't tell from here. Call quality (loss and jitter) is read from packet headers only. |
| <img src="docs/assets/icons/alerts.svg" width="36" alt=""> | **Security engine** | Alerts for a fake router, rogue IPv6 router adverts, logins sent without encryption, new services, port scans and unusual traffic. **Unusual activity** shows the worrying and the innocent reading side by side. A day-and-night baseline per device, alert snooze, your own blocklist, and opt-in notifications while minimised. |
| <img src="docs/assets/icons/history.svg" width="36" alt=""> | **History and reports** | An optional SQLite history (WAL, migrations with backups), saved sessions, a crash-safe journal and a flight recorder. A one-page **Network check-up** a beginner can print or send, with names and addresses hidden by default. |
| <img src="docs/assets/icons/accessibility.svg" width="36" alt=""> | **Accessible and multilingual** | English, French and Spanish. Light and dark themes, colour-blind palettes, adjustable text size, full keyboard control and a command palette (`Ctrl+K`). |
| <img src="docs/assets/icons/self-maintaining.svg" width="36" alt=""> | **Self-maintaining** | Installs its own dependencies into a private folder and never into your system Python. Offers to install Npcap on Windows, picks the best network card, heals a capture that dies, and checks Ed25519-signed updates. |

</details>

<p align="center">
  <a href="docs/TRUST.md#6-honest-limits"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/limits-dark.svg">
    <img src="docs/assets/anim/limits-light.svg" alt="What MiniWireshark can't do: it sees only what reaches this computer, it can't read encrypted traffic, device types are guesses shown with their confidence, and it is not a replacement for Wireshark" width="100%">
  </picture></a>
</p>

The engineering underneath (a self-installing private Python runtime, its own fast packet decoder, pure-Python AES and Ed25519 fallbacks, 522 self-tests) is described in [Under the hood](docs/UNDER-THE-HOOD.md).

<p align="center"><img src="docs/assets/anim/divider-engine.svg" alt="" width="100%"></p>

## How the engine works

MiniWireshark does not wait for a packet library to build an object for every packet. It has **its own wire decoder**, written in plain Python, that reads the bytes directly.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/engine-dark.svg">
    <img src="docs/assets/anim/engine-light.svg" alt="Network card to capture thread to ring buffer to fast decoder, with scapy only for frames it declines, then the model and plain English" width="100%">
  </picture>
</p>

- **Capture never waits.** The capture thread only puts raw bytes in a ring buffer. If a burst is too big, the dropped packets are counted and shown, not hidden.
- **The fast decoder does the common work**: Ethernet and VLAN, ARP, IPv4 and IPv6, TCP, UDP, ICMP, DNS, DHCP, QUIC, TLS, HTTP and more.
- **Nothing is lost by being fast.** A frame it does not understand goes to scapy, and if a packet still cannot be read you get a row that says so.
- **It is checked against the slow way.** A self-test decodes the same test traffic with both decoders and fails on any difference, and requires the fast path to handle at least 98% of it. A fuzz test feeds it 4,000 damaged frames.
- **The details come later.** The full packet view is built only when you open a packet, and **Full Power** mode does deep analysis in separate processes.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/speed-dark.svg">
    <img src="docs/assets/anim/speed-light.svg" alt="Packets decoded per second in one benchmark run: the fast decoder about 267,000, the scapy reference about 5,600, about 47 times faster" width="100%">
  </picture>
</p>

These figures are from 30 December 2026. Measure it yourself with `python miniwireshark.py --bench` (look for `fast_decode_per_s` and `reference_decode_per_s`). The gap depends a lot on the traffic and the computer. The full story is in [Under the hood](docs/UNDER-THE-HOOD.md#a-packet-decoder-built-for-speed).

<p align="center"><img src="docs/assets/anim/divider-screenshots.svg" alt="" width="100%"></p>

## Screenshots

All taken with 5.3.4 in Demo Mode (simulated data, nothing captured), and they follow your GitHub theme. Every tab, in both themes, is in [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md).

<table>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-devices.png"><img src="docs/assets/screens/light-devices.png" alt="Devices tab"></picture><p align="center"><b>Devices</b>: type, maker, confidence and evidence</p></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-map.png"><img src="docs/assets/screens/light-map.png" alt="Map tab"></picture><p align="center"><b>Map</b>: your network as a picture</p></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-health.png"><img src="docs/assets/screens/light-health.png" alt="Health tab"></picture><p align="center"><b>Health</b>: Wi-Fi, router, DNS and Internet checks</p></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-packets.png"><img src="docs/assets/screens/light-packets.png" alt="Packets tab"></picture><p align="center"><b>Packets</b>: dissection, streams and filters</p></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-investigate.png"><img src="docs/assets/screens/light-investigate.png" alt="Why is my Internet slow? window"></picture><p align="center"><b>Guided questions</b>: evidence for and against, ranked (new in 5.3.4)</p></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screens/dark-story.png"><img src="docs/assets/screens/light-story.png" alt="Timeline in Story mode"></picture><p align="center"><b>Story mode</b>: what changed, in plain sentences (new in 5.3.4)</p></td>
</tr>
</table>

<p align="center"><img src="docs/assets/anim/divider-download.svg" alt="" width="100%"></p>

## Download

1. Open the [latest release](https://github.com/darkckillerc4/MiniWireshark/releases/latest) and download `miniwireshark-<version>.py` and its `.sha256` file.
2. Check that the two match: `sha256sum` (Linux), `shasum -a 256` (macOS) or `Get-FileHash -Algorithm SHA256` (Windows PowerShell). Every checksum is also in the [version index](docs/VERSIONS.md).
3. Run it with Python, as below. There is no installer.

Download MiniWireshark only from this GitHub page. Copies on other sites may be fake, and MiniWireshark's own update check only ever points here. Step-by-step instructions for each system are in [Installation](docs/INSTALL.md).

## Quick start

```bash
# 1. Download miniwireshark.py from the latest release (or clone this repo)
# 2. Run it
python miniwireshark.py            # Windows: py miniwireshark.py
```

The first start opens a loading screen that checks your setup. It installs what is missing into MiniWireshark's own folder and asks first. Then the Welcome Center lets you choose between watching your network and exploring the **demo**:

```bash
python miniwireshark.py --demo     # simulated data, nothing is captured or sent
```

Useful switches:

| Switch | What it does |
|---|---|
| `--demo` | Start in Demo Mode with simulated, clearly labelled data |
| `--safe` | Safe Mode: conservative settings, no auto-capture |
| `--no-elevate` | Never ask for administrator rights |
| `--boot-check` | Check this computer's setup (the same Ready? list) without opening the window |
| `--self-test [NAME]` | Run the built-in test suite, or only the named tests (no admin rights or capture needed) |
| `--gui-test` | Drive the real window through every tab (needs a display) |
| `--bench-gui S1 S2` | Window-performance benchmark against fixed budgets |
| `--release-gate` | Everything above plus pictures of every tab, in one folder |
| `-h`, `--help`, `-V`, `--version` | List every switch, or print the version |

The full list, including the developer switches, is in [Installation](docs/INSTALL.md#command-line-switches).

<p align="center"><img src="docs/assets/anim/divider-docs.svg" alt="" width="100%"></p>

## Documentation

### Which page do I read?

| If you want to... | Read |
|---|---|
| Install it | [Installation](docs/INSTALL.md) |
| Find your way around the window | [User guide](docs/USER-GUIDE.md) |
| Understand an alert | [Alerts reference](docs/ALERTS.md) |
| Look up a network word | [Glossary](docs/GLOSSARY.md) |
| Decide whether to trust it | [Can I trust it?](docs/TRUST.md) |
| Fix a problem | [FAQ](docs/FAQ.md) |

### Everything

| | |
|---|---|
| [Installation](docs/INSTALL.md) | Download, verify, start, update and uninstall, on every platform |
| [User guide](docs/USER-GUIDE.md) | The tabs, filters, command palette, shortcuts and settings |
| [Features](docs/FEATURES.md) | Everything MiniWireshark can do, including every alert it raises |
| [Architecture](docs/ARCHITECTURE.md) | How the single file is organised and how a packet becomes an answer |
| [Alerts reference](docs/ALERTS.md) | Every alert: why it fires, what it usually means, what to check |
| [Packet filter fields](docs/FIELDS.md) | Every protocol and field the field filter knows |
| [Keyboard only](docs/KEYBOARD.md) | Use everything without a mouse: Ctrl+K, F6, table keys, and what is tested |
| [Glossary](docs/GLOSSARY.md) | Network terms and MiniWireshark features in plain English |
| [FAQ and troubleshooting](docs/FAQ.md) | Capture problems, Safe Mode, privacy questions |
| [Can I trust it?](docs/TRUST.md) | Check what it sends, keeps and asks for, how it is tested, and its honest limits |
| [Screenshots](docs/SCREENSHOTS.md) | Every tab, in the light and the dark theme |
| [Under the hood](docs/UNDER-THE-HOOD.md) | The runtime manager, fast decoder, signed updates, self-tests and the rest of the engineering |
| [Logo and images](docs/BRANDING.md) | The logo, icons, Windows icon and social preview |
| [Version index](docs/VERSIONS.md) | Every release with its SHA-256 |

## Requirements

- **Python 3.8 or newer** with Tk (included with the python.org installers on Windows and macOS, and the Microsoft Store one on Windows; on Linux, `sudo apt install python3-tk`).
- **Packet capture:**
  - **Windows:** [Npcap](https://npcap.com/). MiniWireshark offers to install it. With Npcap in its default mode, capture works without administrator rights.
  - **Linux:** root or `CAP_NET_RAW`. MiniWireshark asks for the password only when capture starts, and not at all when the capability is set.
  - **macOS:** access to `/dev/bpf*`, or the administrator password when capture starts.
- **scapy** and optional extras (psutil, cryptography) are installed automatically into a private, per-Python folder.

Without a capture driver, MiniWireshark still opens in limited mode, so you can explore saved sessions, capture files and the demo.

<p align="center"><img src="docs/assets/anim/divider-privacy.svg" alt="" width="100%"></p>

## Privacy and safety

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/privacy-dark.svg">
    <img src="docs/assets/anim/privacy-light.svg" alt="Privacy at a glance: no telemetry, one outbound gate, a kill switch, reports and history leave out passwords, history off by default, Demo Mode captures nothing" width="100%">
  </picture>
</p>

MiniWireshark is a **defensive** tool for networks you own or are allowed to monitor.

- **No telemetry.** Everything MiniWireshark itself sends goes through one gate, `outbound()`, and is listed in a self-traffic ledger. A kill switch blocks all of it.
- **Updates only from the official GitHub page.** Once a day MiniWireshark makes one request to `api.github.com` for the latest release of [darkckillerc4/MiniWireshark](https://github.com/darkckillerc4/MiniWireshark/releases). Nothing about you is sent, and it only ever points you to that GitHub page: other download sites may be fake. Turn it off in **Settings → Updates & Dependencies**.
- **Secrets are dropped inside the parsers.** Mail logins, passwords and message bodies are kept out of reports, sessions, CSV files, logs, history and the clipboard, and a canary test checks that. The two raw-packet options (off unless you turn them on) save packets unchanged, so those files can contain secrets.
- **Your data folder is private.** It is closed to other users, and administrator rights are asked for only when capture starts (Linux and macOS).
- **Redaction.** Reports and exports can replace real names and addresses with documentation-range pseudonyms.
- **Active scanning stays on your own subnet,** and Quiet Mode turns it off on networks you haven't trusted.

Skeptical? Good. [Can I trust it?](docs/TRUST.md) shows how to check each of these claims yourself.

Found a security issue? See [SECURITY.md](SECURITY.md).

## Your data and uninstalling

Everything MiniWireshark creates goes into one data folder: `miniwireshark_data/` next to the script when that folder is writable, otherwise `%LOCALAPPDATA%\MiniWireshark` (Windows), `~/Library/Application Support/MiniWireshark` (macOS) or `~/.local/share/miniwireshark` (Linux). Settings are in `miniwireshark_config.json`: next to the script when that folder is yours and nobody else can write to it, otherwise in the data folder.

Those files describe your own network: device names, addresses and saved sessions. Don't attach them to a public issue. **Storage used…** in the command palette (`Ctrl+K`) shows what each part takes.

To uninstall, delete `miniwireshark.py`, the data folder and `miniwireshark_config.json` if it is next to the script. The few other places are listed in [Installation](docs/INSTALL.md#uninstalling).

## Troubleshooting

| What you see | What to try |
|---|---|
| No packets at all | On Windows, install [Npcap](https://npcap.com/) (MiniWireshark offers to). On Linux and macOS, accept the password prompt when capture starts. |
| Only this computer's own traffic | That is normal on Wi-Fi and on most switches. The vantage meter in the bottom-right corner says what can and can't be seen from here. |
| It opened in Safe Mode | Two failed starts in a row do that. Start it again normally, and use **Ready?** in the Welcome Center to see what failed. |
| The wrong network card | Pick the right one in **Network card** at the top of the window, then press **Start watching**. |
| It starts slowly the first time | The first start checks your setup and may install packages into its own folder. Later starts are faster. |

<details>
<summary><b>Quick questions</b> (click to open)</summary>

**Is it Wireshark?** No. It is an independent project, not affiliated with the Wireshark project. It borrows the idea of looking at packets and puts plain sentences on top.

**Can it see what everyone on my network does?** Usually not. On Wi-Fi and most switches a computer sees mainly its own traffic and broadcasts. The vantage meter says what can be seen from where you sit.

**Can it read my passwords or messages?** The decoders drop them, so they are not in reports, sessions or history. If you turn on one of the raw-packet options, the saved packets are unchanged and can contain them.

**Do I need to be an administrator?** Only for live capture on some systems. Files, saved sessions and the demo open without it.

</details>

More answers are in the [FAQ](docs/FAQ.md). To report a problem, open an [issue](https://github.com/darkckillerc4/MiniWireshark/issues/new/choose).

## Testing

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/tests-dark.svg">
    <img src="docs/assets/anim/tests-light.svg" alt="How 5.3.4 is tested: 522 self-tests inside the file, 128 window steps through every tab, 4,000 damaged frames thrown at the decoder. The self-tests run on Windows, Linux and macOS" width="100%">
  </picture>
</p>

```bash
python miniwireshark.py --self-test               # 522 tests, about 5 to 10 minutes
xvfb-run -a python miniwireshark.py --gui-test    # Linux without a display
python miniwireshark.py --bench-gui S1 S2         # performance budgets
```

What to expect from `--self-test` on 5.3.4, measured on Linux under `xvfb-run`. Python 3.12 is Ubuntu's 3.12.3; 3.8 is uv's 3.8.20. A skipped test prints "not available here" and is counted as skipped, not passed.

| Python | scapy and psutil | Passed / failed / skipped |
|---|---|---|
| 3.12 | installed | 520 / 0 / 2 |
| 3.12 | not installed (a fresh install, before the first start) | 480 / 0 / 42 |
| 3.8 | installed | 501 / 0 / 21 |
| 3.8 | not installed | 461 / 0 / 61 |

- The 2 skips in every row come from our test machine, not the program: one test is skipped when it runs as root, and one when the computer has neither `ip` nor `arp`. Run as a normal user on a computer with `ip`, both run too. Three more are skipped outside a git checkout (a downloaded copy): they check the repository's own files.
- Without scapy and psutil, 40 more tests are skipped: they decode packets with scapy or read programs with psutil.
- On 3.8, 19 more tests are skipped: they need a Tk that can draw, and the 3.8 build we test with can't.
- A few tests have tight time limits (see Known limits in the [changelog](CHANGELOG.md)). On a very busy machine one can fail; run it again alone with `--self-test NAME`. In some of our 3.8 runs, `call decoder fuzz` failed this way (one frame over its 50 ms limit) and then passed 3 times out of 3 alone.

Continuous integration runs a syntax check and the self-test on every pull request and every push to `main` (see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

## Versions and downloads

Every release is a single `.py` file attached to its [GitHub release](https://github.com/darkckillerc4/MiniWireshark/releases), with a `.sha256` file to check it. New versions are published automatically as soon as they land on `main`. The full list, with SHA-256 checksums, is in [docs/VERSIONS.md](docs/VERSIONS.md). The changes are in [CHANGELOG.md](CHANGELOG.md).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/anim/timeline-dark.svg">
    <img src="docs/assets/anim/timeline-light.svg" alt="MiniWireshark in 2026: 3.0 and 4.0 on 19 October, 5.0 on 20 October, 5.2.3 on 24 October, 5.3.4 on 27 November (latest), 6.0 next" width="100%">
  </picture>
</p>

| Version | Date | Highlights |
|---|---|---|
| **5.3.4** (latest) | 2026-11-27 | A medium release that makes MiniWireshark safer, easier to start and easier to understand |
| 5.2.3 | 2026-10-24 | A reliability release: capture starts without freezing, devices are identified correctly on PCs with VPN and virtual adapters, and copies of different versions can share a folder safely |
| 5.1.2 | 2026-10-24 | The window stays responsive under load, 150 MB less memory, warm start, release gate |
| 5.0.2 | 2026-10-21 | Layout and loading bug campaign across languages, themes and screen sizes |
| 5.0.1 | 2026-10-20 | Expert-list actions, go-to-packet, safer exports |
| 5.0.0 | 2026-10-20 | Packet workspace, Full Power, protocol exchanges, mail analysis, command palette |
| 4.0.0 | 2026-10-19 | Capture pipeline v2, evidence levels, history store, private Python runtime, signed updates |
| 3.0.0 | 2026-10-19 | "Your network, explained in plain English": the observability workstation |
| 2.0.0 / 1.x | earlier | The original "noob-friendly" single-file sniffer |

## Project layout

```
miniwireshark.py        the application: one file on purpose, about 115,000 lines in banner-marked regions
legacy/                 versions 1.x and 2.0.0 (written before this repository; imported later)
docs/                   installation, user guide, features, architecture, FAQ, version index
.github/                CI, issue and PR templates, release notes, archive-release workflow
```

The file's docstring lists every region in order (bootstrap, capture pipeline, protocol decoders, identity model, security engine, `NetworkModel`, persistence, GUI, self-tests). A self-test keeps that list in step with the code.

## Roadmap

**5.3.4** is the latest release (2026-11-27). It is a medium release: every finding of the 5.2.3 security audit fixed in the code (four of the fixes still need a check on real hardware), a Ready? list, Story mode, Unusual activity, seven guided questions, call quality, notifications and a one-page check-up. See the [changelog](CHANGELOG.md).

Work on **6.0** has started on the main branch (a new *UX: Old / Modern* setting); none of it is released yet.

Waiting for measurements on a real Windows PC: a lower Windows memory limit. The single `.py` file stays for the 5.x releases.

## Contributing

Stuck or curious? See [Getting help](SUPPORT.md). Issues and suggestions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). The house rules are short: one file, no new dependencies without a reason, every fix comes with a regression test, and privacy defaults never get weaker.

## License

[MIT](LICENSE) © 2026 darkckillerc4.

MiniWireshark is an independent project. It is not affiliated with or endorsed by the Wireshark Foundation or the Wireshark project.
