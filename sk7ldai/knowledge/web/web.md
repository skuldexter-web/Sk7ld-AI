# SKILL: Web Application Testing

## Trigger
web app, web application, webapp, owasp, sqli, sql injection, xss, cross-site scripting, csrf, ssrf, idor, lfi, rfi, xxe, auth bypass, burp, web pentest, api testing, injection, broken access control

## Summary
Methodology for assessing a web application you are authorised to test, roughly following OWASP.

## Methodology
Map the app:
- Proxy traffic through Burp/ZAP. Spider and manually walk every feature while logged in and out.
- Catalogue inputs: URL params, forms, headers, cookies, JSON bodies, file uploads.
- Fingerprint stack, framework, server, and client-side JS routes/endpoints.

Test by class (OWASP Top 10):
- Access control (IDOR / broken access): change IDs, force-browse, swap between user roles, test vertical/horizontal privilege.
- Injection: SQLi (error/boolean/time-based; sqlmap to confirm), command injection, NoSQL, template (SSTI).
- XSS: reflected/stored/DOM; test every output context; check CSP.
- SSRF: any URL fetcher; try internal addresses and cloud metadata (169.254.169.254) where authorised.
- Auth + session: password policy, lockout, MFA, session fixation, JWT flaws (alg none, weak secret), reset flows.
- CSRF: state-changing requests without anti-CSRF tokens.
- File upload: type/extension bypass, path traversal, content-type tricks.
- XXE: XML parsers; deserialization: unsafe object input.
- Business logic: race conditions, price/qty tampering, workflow skips.

Confirm + report:
- Prove impact safely (read a benign file, not mass exfiltration). Capture request/response evidence.
- Rate findings by impact + likelihood; give a clear remediation per issue.

Rules:
- Stay in scope. Avoid destructive payloads on production. No real-user data exfiltration.
