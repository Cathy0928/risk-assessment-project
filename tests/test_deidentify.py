from riskGenie.services.deidentify import mask_text
from riskGenie.services.cia_rating_service import build_asset_context


def test_mask_identifiers():
    original = "10.1.2.3 2001:db8::1 user@example.com https://example.com/a intranet.local server-01 0912-345-678"
    assert mask_text(original) == "[IP] [IP] [EMAIL] [URL] [HOST] [HOST] [PHONE]"


def test_org_and_department_context():
    terms = {"北商大": "[ORG]", "資訊中心": "[DEPT]"}
    result = build_asset_context({"asset_name": "北商大資訊中心", "description": "10.0.0.1"}, terms)
    assert result["asset_name"] == "[ORG][DEPT]"
    assert result["description"] == "[IP]"


def test_preserve_cvss_and_cve():
    text = "CVSS 9.8 CVE-2026-12345 ISO 27002:2022"
    assert mask_text(text) == text


def test_rag_masks_query_and_generation_prompt(monkeypatch):
    from types import SimpleNamespace
    from riskGenie.services import rag_service

    sent = {}
    def search(query, **kwargs):
        sent["query"] = query
        return []
    def generate(**kwargs):
        sent["prompt"] = kwargs["contents"]
        return SimpleNamespace(text="建議")
    monkeypatch.setattr(rag_service, "search_cve", search)
    monkeypatch.setattr(rag_service, "company_terms", lambda company_id: {"北商大": "[ORG]", "資訊中心": "[DEPT]"})
    monkeypatch.setattr(rag_service, "_get_gemini_client", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    rag_service.generate_advice(
        "北商大資訊中心", description="admin@example.com 192.168.1.1",
        threat_description="https://intranet.local 0912-345-678", company_id=7,
    )
    for content in sent.values():
        for secret in ("北商大", "資訊中心", "admin@example.com", "192.168.1.1", "https://intranet.local", "0912-345-678"):
            assert secret not in content
        for label in ("[ORG]", "[DEPT]", "[EMAIL]", "[IP]", "[URL]", "[PHONE]"):
            assert label in content
    assert set(sent) == {"query", "prompt"}


def test_company_terms_scoped(monkeypatch):
    from types import SimpleNamespace
    from riskGenie.services import deidentify
    queries = []
    class Query:
        def __init__(self, table):
            self.table = table
        def select(self, column):
            self.column = column
            return self
        def eq(self, column, value):
            queries.append((self.table, column, value))
            return self
        def execute(self):
            return SimpleNamespace(data=[{self.column: "公司" if self.table == "companies" else "部門"}])
    monkeypatch.setattr(deidentify, "get_supabase_admin_client", lambda: SimpleNamespace(table=Query))
    assert deidentify.company_terms(7) == {"公司": "[ORG]", "部門": "[DEPT]"}
    assert queries == [("companies", "id", 7), ("departments", "company_id", 7)]


def test_international_phone_and_ipv6():
    assert mask_text("+1 415-555-2671 ::1 fe80::1234") == "[PHONE] [IP] [IP]"
