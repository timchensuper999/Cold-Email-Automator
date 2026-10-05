"""
Email verification, layered so it works with zero paid services.

  1. Syntax check                      (free, offline)
  2. MX lookup on the domain           (free; needs `pip install dnspython`, skipped if missing)
  3. Reoon API, if REOON_API_KEY set   (free plan: 20 credits/day + 100 on signup, no card)

Returns one of:
  'valid' | 'risky'   -> sendable (Reoon verdict)
  'mx_ok'             -> sendable; domain accepts mail but the mailbox was NOT checked (no Reoon key)
  'invalid'           -> bad syntax, dead domain, or Reoon says invalid/disposable/etc.
  'unknown'           -> Reoon quota exhausted or API error; skipped now, re-checked on a later run

Anything Reoon returns other than valid/risky (invalid, disposable, spamtrap, catch_all, ...) is treated
as not sendable; that is deliberately conservative because a bounce costs more than a skipped contact.
"""

import os
import re
import requests

try:
    import dns.resolver as _dns
except ImportError:  # dnspython not installed yet
    _dns = None

REOON_API_URL = "https://emailverifier.reoon.com/api/v1/verify"
ACCEPTED = {"valid", "risky", "mx_ok"}
_SYNTAX = re.compile(r"^[A-Za-z0-9._%+\-']+@([A-Za-z0-9\-]+\.)+[A-Za-z]{2,}$")
_mx_cache: dict[str, bool] = {}


def _has_mx(domain: str) -> bool:
    """True if the domain can receive mail. If we can't tell (no dnspython / DNS error), assume True."""
    if _dns is None:
        return True
    if domain in _mx_cache:
        return _mx_cache[domain]
    try:
        _dns.resolve(domain, "MX", lifetime=8)
        ok = True
    except (_dns.NXDOMAIN, _dns.NoAnswer):
        # No MX record: mail falls back to the A record per RFC 5321; check that before rejecting.
        try:
            _dns.resolve(domain, "A", lifetime=8)
            ok = True
        except Exception:
            ok = False
    except Exception:
        ok = True  # timeout / resolver trouble is not evidence the domain is dead
    _mx_cache[domain] = ok
    return ok


def verify_email(email: str) -> str:
    email = email.strip()
    if not _SYNTAX.match(email):
        print(f"[verify] {email} → invalid (syntax)")
        return "invalid"

    domain = email.rsplit("@", 1)[1].lower()
    if not _has_mx(domain):
        print(f"[verify] {email} → invalid (no MX/A record for {domain})")
        return "invalid"

    api_key = os.environ.get("REOON_API_KEY", "")
    if not api_key:
        print(f"[verify] {email} → mx_ok (no REOON_API_KEY, mailbox not checked)")
        return "mx_ok"

    try:
        resp = requests.get(
            REOON_API_URL,
            params={"email": email, "key": api_key, "mode": "quick"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        status = str(data.get("status", "unknown")).lower()
        print(f"[verify] {email} → {status}")
        if status == "error":  # e.g. out of credits; Reoon reports this in the body
            print(f"[verify] Reoon error for {email}: {data.get('reason') or data}")
            return "unknown"
        return status
    except Exception as e:
        print(f"[verify] Error verifying {email}: {e}")
        return "unknown"


def is_sendable(status: str) -> bool:
    return status in ACCEPTED
