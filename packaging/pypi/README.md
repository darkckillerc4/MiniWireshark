# MiniWireshark

A network monitor that explains your network in plain English: what your computer is talking to, which devices are around, and what looks unusual.

```
pipx install miniwireshark
miniwireshark --demo
```

`--demo` shows sample traffic and captures nothing. Run `miniwireshark` to watch your own network; live packet capture needs administrator rights (and Npcap on Windows). On Linux, install Tk first (`sudo apt install python3-tk`).

Only monitor networks you own or have permission to monitor.

Full documentation, screenshots and the single-file download: https://github.com/darkckillerc4/MiniWireshark

This project is not affiliated with the Wireshark project.
