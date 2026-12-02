# SKILL: Wi-Fi Recon & War-Driving

## Trigger
wifi, wi-fi, wireless, war driving, wardriving, kismet, airodump, aircrack, monitor mode, access point, ssid, bssid, wpa, wpa2, wpa3, handshake, pmkid, deauth, evil twin, wigle, wlan

## Summary
Survey and assess Wi-Fi networks you are authorised to test, including war-driving site surveys.

## Methodology
Set up:
- Use an adapter that supports monitor mode + injection (Atheros/Ralink/MediaTek chipsets).
- Enable monitor mode: airmon-ng start wlan0 (kill interfering processes first).

Survey / war-driving:
- Passive discovery: airodump-ng or Kismet to log APs, channels, encryption, clients.
- Mobile mapping: Kismet + GPS (or SK7LD-AI's war-driving tools) to geolocate APs; export to WiGLE CSV.
- Record: SSID, BSSID, channel, encryption (OPEN/WEP/WPA2/WPA3), signal, clients.

Assess (authorised targets only):
- WPA2-PSK: capture the 4-way handshake (airodump-ng on the target channel) or a PMKID (hcxdumptool); crack offline with hashcat (mode 22000) against a wordlist.
- Deauth to speed handshake capture only against your own/authorised clients.
- WPS: check for enabled WPS; test with reaver/bully where in scope.
- Open networks / captive portals: test client isolation and segmentation.
- WPA3-SAE / WPA-Enterprise: note the stronger posture; Enterprise testing involves EAP and often a rogue-AP/evil-twin with explicit authorisation.

Report:
- Weak PSKs, WPS enabled, rogue APs, missing client isolation, legacy encryption.

Rules:
- Only touch networks and clients you own or are contracted to test. Deauth and evil-twin are disruptive - get written authorisation and a maintenance window.
