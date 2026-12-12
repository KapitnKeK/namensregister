# Security policy

This tool can change DNS records, proxy hosts and certificates. Please treat security reports seriously.

**Report vulnerabilities privately** with GitHub's *Security advisories* ("Report a vulnerability" in the repository's *Security* tab). Please do not open a public issue for a vulnerability.

Helpful in a report: version, how you run it, what an attacker needs (network position, account), and a minimal way to reproduce.

Scope examples: authentication or CSRF bypass, writing while the app is in read-only mode, secrets in API answers/logs/protocol, injection into upstream API calls, path traversal in the static file server.

Out of scope: running the app openly on the internet without authentication in front of it (it is meant for the internal network), vulnerabilities in the systems it talks to (Cloudflare, Technitium, NPMplus, your identity provider).

We aim to answer within 7 days. There is no bug bounty.

---

# Sicherheitsrichtlinie

Schwachstellen bitte **vertraulich** über die GitHub-„Security advisories“ melden (Reiter *Security* → „Report a vulnerability“), nicht als öffentliches Issue. Hilfreich: Version, Betriebsart, was ein Angreifer braucht und ein kurzer Weg zum Nachstellen.
