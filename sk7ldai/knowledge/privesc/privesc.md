# SKILL: Privilege Escalation

## Trigger
privesc, privilege escalation, escalate privileges, root, get root, root access, shell to root, suid, sudo, local privilege, linpeas, winpeas, gtfobins, lolbas, kernel exploit, misconfiguration, become root, become admin, system privileges

## Summary
Escalate from a foothold to higher privileges on a host you are authorised to test.

## Methodology
First: situational awareness.
- Who am I, what groups, what OS/kernel/patch level, what's installed, what's running as higher privilege.
- Run an enumeration script to triage fast: linpeas (Linux) / winPEAS (Windows). Review, don't blindly trust.

Linux vectors:
- sudo -l: misconfigured sudo rules -> GTFOBins for the binary.
- SUID/SGID binaries: find / -perm -4000 2>/dev/null; map to GTFOBins.
- Writable cron jobs / scripts / PATH hijacking.
- Writable service files, weak systemd units, NFS no_root_squash.
- Capabilities (getcap -r /), docker group, kernel exploits (last resort - can crash the box).
- Creds in configs, history, backups, env vars.

Windows vectors:
- Service misconfigs: unquoted service paths, weak service binary/registry perms (accesschk).
- Token privileges: SeImpersonate/SeAssign -> potato attacks; SeBackup/SeRestore.
- AlwaysInstallElevated, stored creds (cmdkey, SAM/LSASS where authorised), scheduled tasks.
- LOLBAS binaries for execution; unpatched kernel/local CVEs.

Discipline:
- Prefer misconfigurations over kernel exploits (safer, stealthier). Snapshot/note before risky steps.
- Record the exact path used and the fix (least privilege, patch, correct perms) for the report.

Rules:
- Only on authorised hosts. Avoid actions that risk stability on production without a window.
