"""Tests for HTML table preservation and footnote chunking."""

from sec_extractor.parser import FilingParser


SAMPLE_HTML = """
<html><body>
<p>Debt footnote: The Company maintains a revolving credit facility of $1.2 billion.</p>
<table>
  <tr><th>Facility</th><th>Principal</th><th>Maturity</th></tr>
  <tr><td>Revolver</td><td>$1,200 million</td><td>2029</td></tr>
  <tr><td>Term Loan</td><td>$500 million</td><td>2027</td></tr>
</table>
<p>Customer concentration: One customer accounted for 15% of revenue.</p>
</body></html>
"""


def test_extract_debt_section() -> None:
    parser = FilingParser()
    section = parser.extract_debt_section(SAMPLE_HTML)
    assert "revolving credit facility" in section.lower()
    assert "Revolver" in section or "1,200" in section


def test_table_to_markdown() -> None:
    parser = FilingParser()
    soup = parser.parse_html(SAMPLE_HTML)
    table = soup.find("table")
    md = parser.html_table_to_markdown(table)
    assert "| Facility |" in md
    assert "Revolver" in md
    assert "---" in md


def test_customer_section() -> None:
    parser = FilingParser()
    section = parser.extract_customer_section(SAMPLE_HTML)
    assert "15%" in section or "customer" in section.lower()


def test_normalize() -> None:
    parser = FilingParser()
    raw = "  $1.2\u00a0billion  "
    normalized = parser.normalize_text(raw)
    assert "$" not in normalized or "1.2" in normalized
    assert "  " not in normalized
