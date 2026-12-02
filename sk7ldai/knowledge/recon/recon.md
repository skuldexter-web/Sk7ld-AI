# SKILL: Recon & Enumeration

## Trigger
recon, reconnaissance, enumeration, enumerate, osint, footprinting, subdomains, dns recon, information gathering, attack surface, asset discovery, whois, passive recon, active recon

## Summary
Methodology for mapping a target's attack surface before exploitation, on authorised engagements only.

## Methodology
Work from passive to active so you stay quiet early.

Passive (no packets to the target):
- Scope first. Confirm in-scope domains, IP ranges and rules of engagement in writing.
- OSINT: WHOIS, DNS history, certificate transparency (crt.sh), Shodan/Censys, Google dorks, GitHub leaks, employee/email enumeration.
- Build a target map: domains, subdomains, netblocks, tech stack, people.

Active (touching the target):
- Subdomain discovery: amass, subfinder, assetfinder; resolve with dnsx; brute with a wordlist.
- Host discovery: ping sweep / nmap -sn across in-scope ranges.
- Port + service scan: nmap -sV -sC on discovered hosts; note versions and banners.
- Web surface: httpx to probe live hosts; capture titles, tech (Wappalyzer), screenshots (gowitness/aquatone).
- Content discovery: gobuster/feroxbuster/ffuf for directories and files.

Output:
- A living inventory: host -> open ports -> services -> versions -> notes.
- Flag quick wins: default creds, exposed admin panels, outdated software with known CVEs, open directories.

Rules:
- Rate-limit noisy scans. Log everything with timestamps for the report. Never go out of scope.
