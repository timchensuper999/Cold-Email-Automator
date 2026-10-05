"""
One-off audit: show what is actually inside every thread the DB flagged as replied/bounced,
and what the new classifier thinks of it.

    python audit_replies.py            # read-only report
    python audit_replies.py --apply    # also fix DB rows (auto-replies -> not replied, bounce notices -> bounced)

Uses your existing token.json (gmail.readonly). Nothing is sent.
"""
import sqlite3
import sys

import gmail_sender
from bounce_reply import classify_message

APPLY = "--apply" in sys.argv


def main():
    service = gmail_sender.get_service()
    my_email = service.users().getProfile(userId="me").execute()["emailAddress"].lower()
    conn = sqlite3.connect("cold_email.db")
    rows = conn.execute("""
        SELECT e.id, c.company, c.email, e.thread_id, e.replied, e.bounced
        FROM emails e JOIN contacts c ON c.id = e.contact_id
        WHERE (e.replied = 1 OR e.bounced = 1) AND e.thread_id != ''
        ORDER BY e.sent_at
    """).fetchall()

    for email_id, company, to, thread_id, replied, bounced in rows:
        thread = service.users().threads().get(
            userId="me", id=thread_id, format="metadata",
            metadataHeaders=["From", "Subject", "Auto-Submitted", "X-Failed-Recipients"],
        ).execute()
        kinds = []
        print("=" * 72)
        print(f"{company} <{to}>   db: replied={replied} bounced={bounced}")
        for msg in thread.get("messages", [])[1:]:
            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            kind = classify_message(headers, my_email)
            kinds.append(kind)
            print(f"  [{kind:6}] From: {headers.get('From', '')[:60]} | {headers.get('Subject', '')[:60]}")
            print(f"           {msg.get('snippet', '')[:160]}")
        if not kinds:
            print("  (no messages besides ours)")

        if APPLY:
            if "human" in kinds:
                new_replied, new_bounced = 1, bounced
            elif "bounce" in kinds:
                new_replied, new_bounced = 0, 1
            else:
                new_replied, new_bounced = 0, bounced
            if (new_replied, new_bounced) != (replied, bounced):
                conn.execute("UPDATE emails SET replied=?, bounced=? WHERE id=?", (new_replied, new_bounced, email_id))
                status = "replied" if new_replied else ("bounced" if new_bounced else "sent")
                conn.execute("UPDATE contacts SET status=? WHERE email=?", (status, to))
                print(f"  -> DB updated: replied={new_replied} bounced={new_bounced}")
    conn.commit()


if __name__ == "__main__":
    main()
