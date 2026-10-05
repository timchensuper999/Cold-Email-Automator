import os
import openai
import instructor
from models import Contact, ContactList, EmailDraft

_client = None
_raw_client = None


def _get_client():
    global _client
    if not _client:
        _client = instructor.from_openai(
            openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"], max_retries=6)
        )
    return _client


def _get_raw_client():
    global _raw_client
    if not _raw_client:
        _raw_client = openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"], max_retries=6)
    return _raw_client


RESEARCH_SYSTEM = """You are a B2B sales researcher. Find real people matching a target profile,
discover their contact emails, and gather personalization hooks (recent news, product launches,
blog posts) that make cold emails feel relevant.

Search thoroughly. Only return an email address if either (a) you saw that exact address written on a
public page, or (b) you saw at least one real published address at the same domain that establishes the
naming pattern and the person's full name is confirmed. Never guess a pattern for a domain where you saw
no real address. Put the page where you saw the evidence in source_url.
If you cannot find an email with reasonable confidence, omit that contact."""

DRAFT_SYSTEM = """You are an expert cold email copywriter helping a candidate land jobs and internships.
You have access to their full experience inventory. Your job is to pick the 1-2 experiences or
skills that will resonate most with this specific recipient and their company — not everything, just
the most relevant angle. Rules:
- 3-5 sentences max in the body (not counting greeting/sign-off)
- Lead with something specific about the recipient or their company
- Connect ONE relevant part of the candidate's background to something they clearly need
- One clear, low-friction call to action (e.g. a quick call, not "please review my resume")
- No buzzwords, no fake urgency, no ALL CAPS
- Sound like a curious, capable person reaching out — not a cover letter
- Plain text only — this is sent as a plain-text email, not rendered markdown. Never use
  markdown link syntax like [text](url), bold/italic markers, or bullet characters. Write
  URLs and the signature exactly as given, verbatim, with no reformatting.
- Make exactly ONE ask. Never combine a call, an internship, and a referral in one email. If the goal lists
  several things, use only the first. Phrase it as a single concrete question the recipient could answer in
  two lines, tied to their actual work.
- Use ONLY facts stated in the CANDIDATE FULL PROFILE. Never add technologies, scale, results or methods that
  are not written there (no 'distributed processing', 'sandboxing', 'backend integration' unless the profile
  says so). If the recipient's field barely overlaps the profile, say less, not more.
- Banned phrases: 'synergies', 'explore how my background', 'would complement', 'innovative', 'passionate'.
- Do not pretend the recipient's stack or team does something you were not told; use only the hook given."""


def _load_profile() -> str:
    try:
        with open("profile.md", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""

_PROFILE = _load_profile()


def research(targeting: dict, count: int) -> list[Contact]:
    search_guidance = targeting.get("_search_guidance", "")
    prompt = f"""
Find {count} real contacts matching this profile:
- Description: {targeting['description']}
- Industries: {', '.join(targeting['industries'])}
- Target roles: {', '.join(targeting['roles'])}
- Keywords: {', '.join(targeting['keywords'])}
- Geography: {targeting['geography']}
- Exclude: {', '.join(targeting.get('exclude_keywords', []))}
{search_guidance}
For each contact: search for the company, find the right person, find their email,
find a recent personalization hook (last 3 months ideally).
"""
    # The Responses API's web_search tool doesn't produce structured output directly —
    # do the web search in plain text first, then extract structured contacts below.
    raw_client = _get_raw_client()
    search_result = raw_client.responses.create(
        model="gpt-5",
        tools=[{"type": "web_search"}],
        instructions=RESEARCH_SYSTEM,
        input=prompt,
    )
    findings = search_result.output_text

    client = _get_client()
    return client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Extract structured contact records from the research findings below."},
            {"role": "user", "content": findings},
        ],
        response_model=ContactList,
    ).contacts


def draft(contact: Contact, config: dict) -> EmailDraft:
    sender = config["sender"]
    email_cfg = config["email"]
    profile = _PROFILE
    prompt = f"""
Write a cold email from {sender['name']} to {contact.name} at {contact.company}.

CANDIDATE FULL PROFILE (pick the most relevant angle — do not dump everything):
{profile}

SENDER INFO:
- Name: {sender['name']}
- Goal: {email_cfg['goal']}
- Signature: {sender['signature']}

RECIPIENT:
- Name: {contact.name}, {contact.role} at {contact.company}
- Website: {contact.website}
- Personalization hook: {contact.notes}

Return subject, body (greeting through sign-off), and appeal_angle (which part of the profile you led with and why).
"""
    client = _get_client()
    return client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": DRAFT_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        response_model=EmailDraft,
    )
