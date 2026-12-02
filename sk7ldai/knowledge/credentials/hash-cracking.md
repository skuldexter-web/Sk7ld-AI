# SKILL: Hash Identification & Cracking

## Trigger
hash, hashes, hash id, identify hash, crack hash, hashcat, john, john the ripper, ntlm, netntlm, kerberoast, decode hash, what hash, hash type, potfile, mask attack, rule attack, wordlist crack

## Summary
Identify an unknown hash, pick the right hashcat/john mode, and crack it efficiently - plus spot reversible encodings that only look like hashes.

## Methodology
First: is it even a hash?
- Cryptographic hashes are ONE-WAY - they can't be decoded/reversed, only cracked by guessing.
- But base64/base32/hex/URL/ROT13 are ENCODINGS and ARE reversible instantly. Many "hashes" are actually encodings. SK7LD-AI's hash tool auto-decodes these - check first before wasting GPU time. (Paste the string; it tells you.)

Identify the algorithm:
- Go by structure, not guesswork. Prefix formats are unambiguous: $2b$ = bcrypt (-m 3200), $6$ = sha512crypt (-m 1800), $1$ = md5crypt (-m 500), $krb5tgs$23$ = Kerberoast (-m 13100), $krb5asrep$ = AS-REP (-m 18200).
- Bare hex, go by length: 32 = MD5 (-m 0) or NTLM (-m 1000) - from AD it's NTLM; 40 = SHA-1 (-m 100); 64 = SHA-256 (-m 1400); 128 = SHA-512 (-m 1700).
- NetNTLMv2 has the user::domain:...: structure (-m 5600) - often relayed instead of cracked.
- Tools: hashid / name-that-hash, or just ask SK7LD-AI.

Crack it (speed is GPU-bound - no LLM makes this faster):
- Wordlist first: hashcat -m <mode> -a 0 hash.txt rockyou.txt -r best64.rule. Rules multiply coverage cheaply.
- Then targeted masks: hashcat -m <mode> -a 3 hash.txt ?u?l?l?l?l?d?d?d?d for known patterns.
- john is the fallback for odd formats: john --format=<fmt> --wordlist=rockyou.txt hash.txt.
- Check progress/results in the potfile; hashcat --show re-prints cracked ones.

Work smarter:
- Build a target-specific wordlist (company name, seasons, years) with cewl - it beats brute force.
- Crack offline whenever possible: quiet, no account lockouts.
- GPU >> CPU. A weak laptop will be slow; use a rig or cloud GPU you're authorised to use.

Rules:
- Only crack hashes you're authorised to test. Store cracked creds (masked) in the report with a remediation: length, MFA, no reuse.
