"""
hashtools.py - fast, local hash identification + encoding decode for SK7LD-AI.

Honest scope: cryptographic hashes are ONE-WAY. Nothing here (or any LLM)
"decodes" an MD5/SHA/NTLM/bcrypt - the only way back is cracking (hashcat/john),
which is GPU-bound. What this module does, instantly and offline, is the part
that actually wastes operators' time:

  * identify(s)   - what algorithm is this hash? -> hashcat -m mode + john format
  * decode(s)     - REVERSIBLE encodings (base64/32/hex/url/rot13/binary) decoded
                    right here (people constantly mistake these for hashes)
  * crack_command(s, wordlist) - the exact hashcat/john line to actually crack it

No third-party packages. Pure stdlib.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import re
import string
import urllib.parse
from dataclasses import dataclass
from typing import List, Optional

_PRINTABLE = set(string.printable)

HEX = re.compile(r"^[0-9a-fA-F]+$")


@dataclass
class HashGuess:
    name: str
    hashcat_mode: Optional[str]      # e.g. "0", "1000", "22000"
    john_format: str                 # e.g. "raw-md5", "nt"
    confidence: str                  # high | medium | low
    note: str = ""


# ── candidate extraction (pull the hash/encoded token out of a sentence) ─
def looks_like_target(tok: str) -> bool:
    tok = (tok or "").strip("\"'`,.;")
    if len(tok) < 8:
        return False
    if tok.startswith("$") or "::" in tok:
        return True
    return bool(re.fullmatch(r"[A-Za-z0-9+/=_$.:*%{}\\-]+", tok))


def extract_candidate(text: str) -> str:
    """Return the most hash/encoding-like token in a message (longest wins)."""
    toks = re.split(r"\s+", (text or "").strip())
    cands = [t.strip("\"'`,.;") for t in toks if looks_like_target(t)]
    # prefer hex/structured hash shapes, then longest
    cands.sort(key=lambda t: (t.startswith("$") or "::" in t or bool(HEX.match(t)),
                              len(t)), reverse=True)
    return cands[0] if cands else ""


def is_bare_target(text: str) -> bool:
    """True if the whole message is just one hash/encoded token."""
    t = (text or "").strip()
    return " " not in t and looks_like_target(t)


# ── identification ──────────────────────────────────────────────────────
def identify(s: str) -> List[HashGuess]:
    s = (s or "").strip()
    out: List[HashGuess] = []
    if not s:
        return out
    n = len(s)

    # prefixed / structured formats (high confidence)
    prefixes = [
        (r"^\$2[aby]\$\d\d\$.{53}$", HashGuess("bcrypt", "3200", "bcrypt", "high")),
        (r"^\$1\$", HashGuess("md5crypt (Unix)", "500", "md5crypt", "high")),
        (r"^\$5\$", HashGuess("sha256crypt (Unix)", "7400", "sha256crypt", "high")),
        (r"^\$6\$", HashGuess("sha512crypt (Unix)", "1800", "sha512crypt", "high")),
        (r"^\$y\$", HashGuess("yescrypt (Unix)", None, "yescrypt", "high",
                              "crack with john")),
        (r"^\$argon2(id|i|d)\$", HashGuess("argon2", None, "argon2", "high",
                                           "crack with john")),
        (r"^\$krb5tgs\$23\$", HashGuess("Kerberos 5 TGS-REP (RC4)", "13100",
                                        "krb5tgs", "high", "Kerberoasting")),
        (r"^\$krb5tgs\$18\$", HashGuess("Kerberos 5 TGS-REP (AES256)", "19700",
                                        "krb5tgs", "high")),
        (r"^\$krb5asrep\$23\$", HashGuess("Kerberos 5 AS-REP (RC4)", "18200",
                                          "krb5asrep", "high", "AS-REP roasting")),
        (r"^\$DCC2\$", HashGuess("Domain Cached Credentials 2 (mscash2)", "2100",
                                 "mscash2", "high")),
        (r"^\$P\$|^\$H\$", HashGuess("phpass (WordPress/phpBB)", "400", "phpass",
                                     "high")),
        (r"^\$pbkdf2-sha256\$|^pbkdf2_sha256\$", HashGuess(
            "Django PBKDF2-SHA256", "10000", "django", "high")),
        (r"^sha1\$", HashGuess("Django SHA-1", "124", "django", "high")),
        (r"^\{SSHA\}", HashGuess("LDAP SSHA (salted SHA-1)", "111", "ssha", "high")),
        (r"^0x0100", HashGuess("MSSQL (2005+)", "132", "mssql05", "high")),
        (r"^\*[0-9A-Fa-f]{40}$", HashGuess("MySQL 4.1+ (SHA-1 based)", "300",
                                           "mysql-sha1", "high")),
    ]
    for pat, guess in prefixes:
        if re.search(pat, s):
            out.append(guess)
    if out:
        return out

    # NetNTLMv2 / NetNTLMv1 (contain :: field structure)
    if s.count(":") >= 4 and "::" in s:
        parts = s.split(":")
        if len(parts) >= 5 and HEX.match(parts[-1] or "a") and len(parts[-1]) > 40:
            out.append(HashGuess("NetNTLMv2", "5600", "netntlmv2", "high",
                                 "relay or crack with hashcat"))
            return out
        out.append(HashGuess("NetNTLMv1", "5500", "netntlm", "medium"))
        return out

    # WPA 22000 (hashcat PMKID/EAPOL combined)
    if s.startswith(("WPA*", "wpa*")) or re.match(r"^[0-9a-f]{32}\*", s):
        out.append(HashGuess("WPA/WPA2 (PMKID/EAPOL)", "22000", "wpapsk", "high"))
        return out

    # pure-hex hashes keyed by length
    if HEX.match(s):
        by_len = {
            16: [HashGuess("CRC/short hash or half-LM", "0", "raw-md5", "low")],
            32: [
                HashGuess("MD5", "0", "raw-md5", "medium"),
                HashGuess("NTLM (Windows)", "1000", "nt", "medium",
                          "same length as MD5 - try both; from AD = NTLM"),
                HashGuess("LM", "3000", "lm", "low"),
                HashGuess("MD4", "900", "raw-md4", "low"),
            ],
            40: [HashGuess("SHA-1", "100", "raw-sha1", "medium"),
                 HashGuess("MySQL 4.1+ (no *)", "300", "mysql-sha1", "low")],
            56: [HashGuess("SHA-224", "1300", "raw-sha224", "medium")],
            64: [HashGuess("SHA-256", "1400", "raw-sha256", "medium"),
                 HashGuess("SHA3-256 / Keccak", "17400", "raw-keccak", "low")],
            96: [HashGuess("SHA-384", "10800", "raw-sha384", "medium")],
            128: [HashGuess("SHA-512", "1700", "raw-sha512", "medium"),
                  HashGuess("Whirlpool", "6100", "whirlpool", "low")],
        }
        if n in by_len:
            out.extend(by_len[n])
            return out
        out.append(HashGuess(f"Unknown hex ({n} chars / {n*4} bits)", None,
                             "?", "low", "length doesn't match a common hash"))
        return out

    # looks like base64? that's an ENCODING, not a hash
    if re.match(r"^[A-Za-z0-9+/=_-]+$", s) and (s.endswith("=") or n % 4 == 0):
        out.append(HashGuess("Possibly base64-ENCODED (reversible, not a hash)",
                             None, "-", "low", "try: decode it"))
    return out


# ── reversible encodings ────────────────────────────────────────────────
def _printable(b: bytes) -> Optional[str]:
    """Strict: real UTF-8 text only (rejects binary garbage from decoding a hash)."""
    try:
        t = b.decode("utf-8")
    except Exception:
        return None
    if len(t) < 2:
        return None
    if sum(c in _PRINTABLE for c in t) / len(t) < 0.95:
        return None
    if not re.search(r"[A-Za-z0-9]", t):
        return None
    return t


def decode(s: str) -> List[tuple]:
    """Try reversible decodings. Returns [(scheme, decoded_text)] for ones that
    yield genuine printable text (so a one-way hash yields nothing here)."""
    s = (s or "").strip()
    out = []
    if not s or " " in s and len(s.split()) > 40:
        return out

    looks_b64 = bool(re.fullmatch(r"[A-Za-z0-9+/=_-]+", s)) and len(s) >= 4

    # base64 (standard + urlsafe) - only on base64-shaped input
    if looks_b64:
        for name, fn in (("base64", base64.b64decode),
                         ("base64url", base64.urlsafe_b64decode)):
            try:
                txt = _printable(fn(s + "=" * (-len(s) % 4)))
                if txt and txt.strip() and txt != s:
                    out.append((name, txt))
                    break
            except Exception:
                pass
        # base32 (alphabet A-Z2-7 only - excludes hex hashes)
        if re.fullmatch(r"[A-Za-z2-7=]+", s):
            try:
                txt = _printable(base64.b32decode(s + "=" * (-len(s) % 8),
                                                  casefold=True))
                if txt and txt.strip():
                    out.append(("base32", txt))
            except Exception:
                pass

    # hex -> ascii (only if it decodes to real text, not binary)
    if HEX.match(s) and len(s) % 2 == 0:
        try:
            txt = _printable(binascii.unhexlify(s))
            if txt and txt.strip():
                out.append(("hex", txt))
        except Exception:
            pass

    # URL-encoding
    if "%" in s:
        try:
            txt = urllib.parse.unquote(s)
            if txt and txt != s and "%" not in txt[:0] + "":
                out.append(("url", txt))
        except Exception:
            pass

    # ROT13 - only for sentence-like input (never for hash-shaped tokens)
    if " " in s and re.search(r"[A-Za-z]", s):
        try:
            r = codecs.encode(s, "rot_13")
            if r != s:
                out.append(("rot13", r))
        except Exception:
            pass

    # binary (space/comma separated bytes of 0/1)
    bits = re.findall(r"[01]{8}", s)
    if bits and len("".join(bits)) == len(re.sub(r"[^01]", "", s)):
        try:
            txt = _printable(bytes(int(b, 2) for b in bits))
            if txt and txt.strip():
                out.append(("binary", txt))
        except Exception:
            pass

    # de-dup, keep order
    seen, uniq = set(), []
    for name, txt in out:
        if txt not in seen:
            seen.add(txt)
            uniq.append((name, txt))
    return uniq


# ── crack command builder ───────────────────────────────────────────────
DEFAULT_WORDLIST = "/usr/share/wordlists/rockyou.txt"


def crack_command(s: str, wordlist: str = DEFAULT_WORDLIST,
                  guess: Optional[HashGuess] = None) -> List[str]:
    """Return ready-to-run hashcat/john lines for the best-guess algorithm."""
    guesses = [guess] if guess else identify(s)
    lines = []
    if not guesses:
        return ["# Couldn't identify the hash - set the mode manually."]
    g = guesses[0]
    if g.hashcat_mode:
        lines.append(f"hashcat -m {g.hashcat_mode} -a 0 hash.txt {wordlist} "
                     f"-r /usr/share/hashcat/rules/best64.rule")
        lines.append(f"# then mask/brute if needed:  hashcat -m {g.hashcat_mode} "
                     f"-a 3 hash.txt '?a?a?a?a?a?a'")
    if g.john_format and g.john_format not in ("?", "-"):
        lines.append(f"john --format={g.john_format} --wordlist={wordlist} hash.txt")
    if len(guesses) > 1:
        alts = ", ".join(f"-m {x.hashcat_mode}" for x in guesses[1:] if x.hashcat_mode)
        if alts:
            lines.append(f"# ambiguous length - alternatives to try: {alts}")
    return lines


# ── one-shot report (for the chat) ──────────────────────────────────────
def report(s: str, wordlist: str = DEFAULT_WORDLIST) -> str:
    s = (s or "").strip()
    if not s:
        return "Give me a hash or encoded string."
    lines = []
    dec = decode(s)
    if dec:
        lines.append("This looks ENCODED (reversible) - decoded:")
        for name, txt in dec[:4]:
            shown = txt if len(txt) <= 200 else txt[:200] + "…"
            lines.append(f"  [{name}] {shown}")
        lines.append("")
    guesses = identify(s)
    if guesses:
        lines.append("Hash identification (one-way - must be cracked, not decoded):")
        for g in guesses[:5]:
            mode = f"hashcat -m {g.hashcat_mode}" if g.hashcat_mode else "no hashcat mode"
            jf = f" | john --format={g.john_format}" if g.john_format not in ("?", "-") else ""
            extra = f"  ({g.note})" if g.note else ""
            lines.append(f"  {g.name}  [{g.confidence}]  ->  {mode}{jf}{extra}")
        lines.append("")
        lines.append("Crack it (GPU-bound; the model can't speed this up):")
        for c in crack_command(s, wordlist, guesses[0]):
            lines.append("  " + c)
    elif not dec:
        lines.append("Not a recognised hash or encoding. If it's a cracked-password "
                     "candidate, paste the original hash instead.")
    return "\n".join(lines)
