# SKILL: Password Attacks & Cracking

## Trigger
password, passwords, hash, hashes, cracking, hashcat, john, wordlist, brute force, brute-force, credential, credentials, password spray, spraying, ntlm, kerberoast, rainbow table

## Summary
Recover and test credentials you are authorised to assess, online and offline.

## Methodology
Know the hash:
- Identify type first (hashid / hash-identifier / name-that-hash). Mode matters for hashcat.
- Common: NTLM (1000), NetNTLMv2 (5600), WPA (22000), bcrypt (3200), sha512crypt (1800), Kerberos TGS (13100).

Offline cracking (preferred - quiet, no lockouts):
- Wordlist first: hashcat -m <mode> hashes.txt rockyou.txt. Add rules (best64, OneRuleToRuleThemAll) for mutations.
- Then masks for structured guesses (?u?l?l?l?l?d?d?d?d). Mask/brute only when wordlists fail.
- john is a fine alternative, strong at odd formats.

Online testing (noisy - careful):
- Password spraying beats brute force: one or two likely passwords across many users to dodge lockout. Respect lockout thresholds and timing.
- Tools: hydra, medusa, crackmapexec/netexec for SMB/WinRM/MSSQL.
- Credential stuffing only with authorised, owned credentials.

AD-specific:
- Kerberoasting: request TGS for service accounts, crack offline (mode 13100).
- AS-REP roasting for accounts without pre-auth (mode 18200).

Good practice:
- Build target-specific wordlists (company name, seasons, years, local terms) with cewl/custom lists.
- Store cracked creds securely; include them (masked) in the report with a remediation: length, MFA, no reuse.

Rules:
- Online attacks can lock accounts - get authorisation and agree thresholds. Never reuse found creds outside scope.
