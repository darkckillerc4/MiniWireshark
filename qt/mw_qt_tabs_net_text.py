"""Plain-English words for Alerts and Health (helper of the Alerts, Health and Map views; registers nothing).

Every string is an English key: callers translate with T() at use. `MEANING[kind]` =
(what it means, [what to do, 1 to 3 steps], where the main action goes).
"""

import sys

MEANING = {
    "new_device": ("A device joined your network that this program had not seen before. Usually it is a phone, TV or guest you let in.",
                   ["Check the device name and maker below.", "If you know it, press Mark as seen.", "If you do not, change your Wi-Fi password."], "device"),
    "unknown_device": ("A device has been talking for a while but the program cannot tell what it is.",
                       ["Open the device and look at its maker and name.", "If it is yours, give it a name so it is easy to recognise."], "device"),
    "arp_spoof": ("Two different devices claimed the same address on your network within a minute. Someone may be pretending to be another device.",
                  ["Open the device and check it is one you know.", "Disconnect it if you do not recognise it.", "Change your Wi-Fi password if it keeps happening."], "device"),
    "gateway_change": ("Your router's hardware address changed while you were watching. Either the router restarted, or something is posing as it.",
                       ["Check whether your router was restarted.", "If it was not, disconnect unknown devices and change the Wi-Fi password."], "device"),
    "dhcp_anomaly": ("More than one device is handing out network addresses. Normally only your router does that.",
                     ["Look for a second router or extender you plugged in.", "Unplug it and see if the alert goes away."], "device"),
    "rogue_ra": ("A device other than your router announced itself as an IPv6 router. It could steer traffic through itself.",
                 ["Open the device and check it is one you know.", "Turn off IPv6 routing on it, or disconnect it."], "device"),
    "duplicate_ip": ("Two devices are using the same address, which makes both of them unreliable.",
                     ["Restart the device you added most recently.", "Set your router to give out addresses automatically."], "device"),
    "cleartext_login": ("A sign-in travelled across your Wi-Fi without encryption, so anyone on it could read the password.",
                        ["Stop using that app or website on this network.", "Change that password, then use the secure (https) version."], "device"),
    "cleartext": ("A device sent information without encryption. Anyone on your Wi-Fi could read it.",
                  ["Open the device to see which service it used.", "Switch it to a secure option if it has one, such as https or SFTP."], "device"),
    "night_upload": ("A device sent far more data than usual to the Internet at night.",
                     ["Check the device is doing something you expect, like a backup.", "If not, turn it off and look at the website it sent data to."], "device"),
    "beacon": ("A device keeps contacting the same server at even intervals. Some apps do this; so can malware.",
               ["Open the website it contacts and see if you know it.", "If it looks wrong, turn the device off and scan it."], "website"),
    "dns_tunnel": ("A device made many strange, long website lookups. This can be a way to hide data inside lookups.",
                   ["Open the device and check what it is.", "If you do not trust it, disconnect it."], "device"),
    "chatty_device": ("A device is sending far more than usual right now.",
                      ["Check for a download, update or video call.", "If nothing explains it, restart the device."], "device"),
    "reconnect_cycle": ("A device keeps dropping off and coming back. This is often weak Wi-Fi or a flaky cable.",
                        ["Move the device closer to the router.", "Restart the device and the router."], "device"),
    "scan_pattern": ("One device tried many doors on other devices in a short time. That is how a scanner works.",
                     ["Open the device and check it is one you know.", "If it is not, disconnect it."], "device"),
    "new_country": ("A device reached a server in a country it had not contacted before.",
                    ["Open the website to see who runs it.", "If you do not recognise it, press Mark as seen only after checking the device."], "website"),
    "reputation": ("A device contacted an address that appears on a public list of bad servers.",
                   ["Open the website for details.", "Turn the device off if you do not trust it, and scan it."], "website"),
    "dns_failures": ("Many website lookups are failing, so pages may load slowly or not at all.",
                     ["Restart your router.", "Try another DNS server in your router settings."], "none"),
    "dns_slow": ("Website lookups are slow, which makes everything feel slow.",
                 ["Restart your router.", "Try another DNS server in your router settings."], "none"),
    "tcp_resets": ("Many connections were cut off suddenly. This can mean a flaky network or a service refusing connections.",
                   ["Check whether the problem is one device or all of them.", "Restart the router if it affects everything."], "device"),
    "broadcast_storm": ("A flood of broadcast traffic is slowing your network down. A network loop is a common cause.",
                        ["Unplug extra network cables between switches.", "Restart the switch or router."], "device"),
}
GENERIC = ("Something looked different from this network's normal behaviour. That does not mean you have been hacked.",
           ["Check that you know this device and expected this.", "If you did, press Mark as seen. If not, disconnect the device."],
           "device")

# Remote access: what to do depends on where it is and which service. "What was seen" stands beside these steps.
TURN_OFF = {        # this computer, by service and system
    ("SSH", "win32"): "If not, turn it off: Windows Settings > System > Optional features > OpenSSH Server.",
    ("SSH", "darwin"): "If not, turn it off: System Settings > General > Sharing > Remote Login.",
    ("SSH", "linux"): "If not, turn it off: stop the SSH service on this computer.",
    ("RDP", "win32"): "If not, turn it off: Windows Settings > System > Remote Desktop.",
}


def steps_for(alert, mine, system=sys.platform):
    """The "What to do" steps of an alert, as English keys. `mine`: the alert is about this computer."""
    if alert.kind != "remote_access":
        return MEANING.get(alert.kind, GENERIC)[1]
    reason = alert.reason or ""
    svc = "SSH" if "SSH" in reason else "RDP" if "RDP" in reason else ""
    if not mine:
        return ["Did you set up remote access on that device? Then press Mark as seen.",
                "If not, turn it off in the device's settings, or disconnect it."]
    ask = {"SSH": "Do you use remote login (SSH) on this computer? Then press Mark as seen.",
           "RDP": "Do you use Remote Desktop on this computer? Then press Mark as seen."}.get(
               svc, "Do you use remote access on this computer? Then press Mark as seen.")
    off = TURN_OFF.get((svc, "linux" if system.startswith("linux") else system),
                       "If not, turn it off in this computer's settings.")
    return [ask, off]

DISCLAIMER = "An alert means something looked different. It does not mean you have been hacked."

# Health: one short verdict and what to do, per check, used when the core's own sentence is long.
HEALTH_DO = {
    "wifi": "Move closer to the router or remove walls in between.",
    "gateway": "Restart your router. Check the cable or Wi-Fi to it.",
    "internet": "Restart your router and modem, then call your provider if it stays down.",
    "dns": "Restart your router, or try another DNS server in its settings.",
    "loss": "Move closer to the router, or try a cable.",
    "latency": "Pause big downloads and video calls, then check again.",
    "resets": "Restart the device that has the most resets.",
    "retrans": "Check for weak Wi-Fi or a bad cable.",
    "dhcp": "Look for a second router handing out addresses and unplug it.",
    "dupip": "Restart the device you added last.",
    "reconnects": "Move the device closer to the router.",
    "link": "Check the cable or the Wi-Fi switch on this computer.",
    "switch": "Try another port or cable on the switch.",
    "driver": "Reinstall the capture driver from the Components Center.",
    "vpn": "Turn the VPN off and on, or check its app.",
}


# Health before Start: each check's name over what it looks at (uns-A-R5-06)
WATCHES = {
    "wifi": "How strong this computer's Wi-Fi signal is.",
    "gateway": "Whether your router answers.",
    "internet": "Whether the Internet can be reached.",
    "dns": "How fast website names are found.",
    "loss": "Whether data gets lost on the way.",
    "latency": "How long the Internet takes to answer.",
    "resets": "Connections that are cut off suddenly.",
    "retrans": "Data that has to be sent again.",
    "dhcp": "What hands out addresses on your network.",
    "dupip": "Two devices using the same address.",
    "reconnects": "Devices that keep dropping off.",
    "link": "This computer's own network connection.",
    "switch": "The port of a wired network switch.",
    "driver": "The tool that lets MiniWireshark watch.",
    "vpn": "Whether a VPN is in use and working.",
}


# Beginner Health: plain titles and one plain sentence per check (no figures, no protocol names).
BEG_TITLE = {
    "wifi": "Wi-Fi signal", "dns": "Finding websites", "loss": "Lost data", "latency": "Internet reply time",
    "resets": "Cut-off connections", "retrans": "Data sent twice", "dhcp": "Getting an address",
    "dupip": "Same address twice", "reconnects": "Devices dropping off", "link": "This computer's connection",
    "switch": "Cable port", "driver": "Watching tool",
}
BEG_OK = {
    "wifi": "Your Wi-Fi signal is strong enough.", "gateway": "Your router answers.",
    "internet": "The Internet can be reached.", "dns": "Websites are found quickly.",
    "loss": "No data is being lost on the way.", "latency": "The Internet answers quickly.",
    "resets": "Connections are staying open.", "retrans": "Data is arriving the first time.",
    "dhcp": "Your devices get their address from the router.", "dupip": "No two devices share an address.",
    "reconnects": "Devices are staying connected.", "link": "This computer's network connection works.",
    "switch": "The cable port works.", "driver": "The tool that watches your network is ready.",
    "vpn": "The VPN looks fine.",
}
BEG_BAD = {
    "wifi": "Your Wi-Fi signal is weak, so things may be slow.", "gateway": "Your router is not answering.",
    "internet": "The Internet cannot be reached.", "dns": "Websites are slow to be found, so pages may load slowly.",
    "loss": "Some data is getting lost on the way.", "latency": "The Internet is slow to answer.",
    "resets": "Connections are being cut off suddenly.", "retrans": "Some data has to be sent twice, which slows things down.",
    "dhcp": "Your devices may not be getting their addresses properly.", "dupip": "Two devices are using the same address.",
    "reconnects": "Some devices keep dropping off and coming back.", "link": "This computer's network connection has a problem.",
    "switch": "The cable port may have a problem.", "driver": "The tool that watches your network needs attention.",
    "vpn": "The VPN may not be working properly.",
}
