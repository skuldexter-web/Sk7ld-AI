# SKILL: Network Scanning & Enumeration

## Trigger
network scan, port scan, nmap, service enumeration, smb, netbios, snmp, ldap, rpc, network recon, open ports, service version, masscan, network pentest

## Summary
Scan and enumerate network services on authorised hosts to find footholds.

## Methodology
Discovery:
- Sweep for live hosts (nmap -sn, or arp-scan on the local segment).
- Fast port sweep with masscan for large ranges, then confirm with nmap.

Service scan:
- nmap -sV -sC -p- for full coverage; -T4 on healthy networks, slower if fragile.
- Note version strings; map each to known CVEs.

Per-service enumeration:
- SMB (139/445): enum4linux-ng, smbclient -L, smbmap; check null sessions and shares.
- NetBIOS (137): nbtscan for names.
- SNMP (161/udp): snmpwalk with common community strings (public/private).
- LDAP (389/636): ldapsearch for naming contexts, users, groups.
- RPC (111/135): rpcclient, rpcinfo.
- DNS (53): zone transfer attempt (dig AXFR), reverse lookups.
- FTP (21): anonymous login; SSH (22): banner, auth methods; SMTP (25): VRFY/EXPN.
- Databases (3306/5432/1433/27017): default creds, unauthenticated access.

Prioritise:
- Unauthenticated access, default/weak creds, outdated versions with public exploits, exposed management interfaces.

Discipline:
- Keep scans in scope and rate-limited. Record host/port/service/version/finding for the report.
