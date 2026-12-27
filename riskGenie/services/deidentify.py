"""Rule-based masking for text sent to external AI services."""
import ipaddress
import re

try:
    from .supabase_client import get_supabase_admin_client
except ImportError:
    from supabase_client import get_supabase_admin_client


_PATTERNS = (
    (re.compile(r"(?i)\b(?:https?://|ftp://|www\.)[^\s<>「」『』，。；、！）]+"), "[URL]"),
    (re.compile(r"(?i)[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}"), "[EMAIL]"),
    (re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"), "[IP]"),
    (re.compile(r"(?i)(?<![0-9a-f:])(?:[0-9a-f]{0,4}:){2,}[0-9a-f:.]*?(?:%[\w.-]+)?(?=$|[^0-9a-f:.])"), "[IP]"),
    (re.compile(r"(?i)(?<![a-z0-9_-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:[a-z]{2,63})(?![a-z0-9_-])"), "[HOST]"),
    (re.compile(r"(?i)(?<![\w-])(?:localhost|(?:host|server|srv|pc|ws|nas|db|web|win|sql|desktop|laptop)[-_][a-z0-9-]+)(?![\w-])"), "[HOST]"),
    (re.compile(r"(?<![\d-])(?:\+\d{1,3}[- .]?(?:\(\d{1,4}\)|\d{1,4})[- .]?\d{3,4}[- .]?\d{3,4}|(?:\(0?\d{1,3}\)[- .]?|0\d{1,3}[- .]?)\d{3,4}[- .]?\d{3,4})(?![\d-])"), "[PHONE]"),
)


def mask_text(text, extra_terms=None):
    """Mask common identifiers and an optional mapping of names to labels."""
    if not isinstance(text, str):
        return text
    terms = {term: label for term, label in (extra_terms or {}).items()
             if isinstance(term, str) and term.strip()}
    for pattern, label in _PATTERNS:
        if label == "[IP]":
            def replace_ip(match):
                try:
                    ipaddress.ip_address(match.group().split("%", 1)[0])
                except ValueError:
                    return match.group()
                return label
            text = pattern.sub(replace_ip, text)
        else:
            text = pattern.sub(label, text)
    if terms:
        alternatives = "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True))
        lookup = {term.casefold(): label for term, label in terms.items()}
        text = re.sub(alternatives, lambda match: lookup[match.group().casefold()], text, flags=re.IGNORECASE)
    return text


def company_terms(company_id):
    """Load organization and department names within the current company."""
    if company_id is None:
        return {}
    client = get_supabase_admin_client()
    companies = client.table("companies").select("company_name").eq("id", company_id).execute().data
    departments = client.table("departments").select("department_name").eq("company_id", company_id).execute().data
    if not companies or not companies[0].get("company_name"):
        raise RuntimeError("Unable to load company name for de-identification.")
    terms = {row["department_name"]: "[DEPT]" for row in departments or [] if row.get("department_name")}
    terms.update({row["company_name"]: "[ORG]" for row in companies or [] if row.get("company_name")})
    return terms
