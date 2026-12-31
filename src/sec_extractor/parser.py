"""Section/footnote isolator and HTML-table-to-Markdown cleaner."""

import re
from typing import Any

from bs4 import BeautifulSoup
from loguru import logger


class FilingParser:
    """Isolate target sections and convert tables to aligned Markdown."""

    DEBT_KEYWORDS = [
        "debt", "notes payable", "credit facility", "revolving", "term loan",
        "senior notes", "convertible", "maturity", "covenant",
    ]
    CUSTOMER_KEYWORDS = [
        "customer concentration", "major customer", "significant customer",
        "revenue from", "percent of revenue", "10%", "15%",
    ]

    def parse_html(self, html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "lxml")

    def extract_section(self, soup: BeautifulSoup, keywords: list[str]) -> str:
        """Find the most relevant section containing target keywords."""
        text_blocks = []
        for tag in soup.find_all(["p", "div", "table", "td", "li"]):
            text = tag.get_text(separator=" ", strip=True)
            if any(kw.lower() in text.lower() for kw in keywords) and len(text) > 50:
                text_blocks.append(text)
        if not text_blocks:
            logger.warning("No matching section found for keywords")
            return ""
        # Return concatenated relevant blocks (limit length for LLM context)
        combined = "\n\n".join(text_blocks[:20])
        return combined[:15000]  # Context window safety

    def html_table_to_markdown(self, table_tag: Any) -> str:
        """Convert HTML table to clean Markdown preserving alignment."""
        rows = []
        for tr in table_tag.find_all("tr"):
            cells = [td.get_text(separator=" ", strip=True) for td in tr.find_all(["td", "th"])]
            if cells:
                rows.append("| " + " | ".join(cells) + " |")
        if not rows:
            return ""
        # Add separator after header
        if len(rows) > 1:
            sep = "| " + " | ".join(["---"] * len(rows[0].split("|")[1:-1])) + " |"
            rows.insert(1, sep)
        return "\n".join(rows)

    def extract_debt_section(self, html: str) -> str:
        soup = self.parse_html(html)
        section = self.extract_section(soup, self.DEBT_KEYWORDS)
        # Also extract and convert any tables in debt-related areas
        tables_md = []
        for table in soup.find_all("table"):
            table_text = table.get_text().lower()
            if any(kw in table_text for kw in ["debt", "maturity", "principal", "facility"]):
                tables_md.append(self.html_table_to_markdown(table))
        if tables_md:
            section += "\n\n### Extracted Tables\n" + "\n\n".join(tables_md)
        return section

    def extract_customer_section(self, html: str) -> str:
        soup = self.parse_html(html)
        return self.extract_section(soup, self.CUSTOMER_KEYWORDS)

    def normalize_text(self, text: str) -> str:
        """Normalize whitespace and special characters for matching."""
        text = re.sub(r"\s+", " ", text)
        text = text.replace("\u00a0", " ").replace("\u2013", "-").replace("\u2014", "-")
        return text.strip()
