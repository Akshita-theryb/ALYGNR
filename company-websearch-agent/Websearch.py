"""
Websearch.py — Serper.dev Search API Agent for Company Website & Social URL Extraction.

Workflow:
  Manual Form (company_name + city)
    -> Query Builder
    -> Serper Search API (https://google.serper.dev/search)
    -> Top Results & URL Extraction (Website, Instagram, Facebook, X, LinkedIn)
    -> Structured Display Result
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

SERPER_ENDPOINT = "https://google.serper.dev/search"
MIN_VERIFICATION_SCORE = 50.0

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_LOG_FILE = BASE_DIR / "logs" / "websearch.log"


def configure_logging() -> None:
    # Joining with an absolute path yields that path, so only relative paths land in BASE_DIR
    log_path = BASE_DIR / (os.getenv("WEBSEARCH_LOG_FILE") or DEFAULT_LOG_FILE)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("company_websearch")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(console_handler)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(file_handler)


configure_logging()


def log_message(message: str) -> None:
    logging.getLogger("company_websearch").info(message)


SOCIAL_DOMAINS = {
    "instagram.com",
    "facebook.com",
    "fb.com",
    "x.com",
    "twitter.com",
    "linkedin.com",
}

AGGREGATOR_DOMAINS = {
    "yelp.com",
    "yellowpages.com",
    "justdial.com",
    "indiamart.com",
    "crunchbase.com",
    "bloomberg.com",
    "glassdoor.com",
    "glassdoor.co.in",
    "indeed.com",
    "wikipedia.org",
    "mapquest.com",
    "tripadvisor.com",
    "tripadvisor.in",
    "foursquare.com",
    "bbb.org",
    "dnb.com",
    "zoominfo.com",
    "pitchbook.com",
    "tracxn.com",
    "zaubacorp.com",
    "tofler.in",
    "ambitionbox.com",
    "reddit.com",
    "youtube.com",
    "youtu.be",
    "tiktok.com",
    "pinterest.com",
    "trustpilot.com",
    "g2.com",
    "capterra.com",
    "clutch.co",
    "goodfirms.co",
    "google.com",
    "apple.com",
    "bing.com",
    "duckduckgo.com",
    "medium.com",
    "substack.com",
    "github.com",
    "linktr.ee",
    "forbes.com",
    "techcrunch.com",
    "businessinsider.com",
    "reuters.com",
    "nytimes.com",
    "prnewswire.com",
    "businesswire.com",
    "globenewswire.com",
    "cnbc.com",
    "bbc.com",
    "yahoo.com",
    "msn.com",
    "owler.com",
    "apollo.io",
    "rocketreach.co",
    "signalhire.com",
    "amazon.com",
    "wellfound.com",
    "angel.co",
    "ycombinator.com",
    "producthunt.com",
    "designrush.com",
    "sortlist.com",
    "sulekha.com",
    "tradeindia.com",
    "exportersindia.com",
    "indiafilings.com",
    "vakilsearch.com",
    "cleartax.in",
    "lusha.com",
    "hunter.io",
    "builtwith.com",
    "similarweb.com",
    "comparably.com",
    "levels.fyi",
    "teamblind.com",
    "naukri.com",
    "foundit.in",
    "shine.com",
    "dribbble.com",
    "behance.net",
    "cbinsights.com",
    "craft.co",
    "growjo.com",
    "leadiq.com",
    "adapt.io",
    "thecompanycheck.com",
    "easyleadz.com",
    "allindiafacts.com",
    "corporatedir.com",
    "quickcompany.in",
    "mca.gov.in",
    "knowyourgst.com",
    "mastersindia.co",
    "clear.in",
    "magicpin.in",
    "zomato.com",
    "swiggy.com",
    "practo.com",
    "shiksha.com",
    "collegedunia.com",
    "opencorporates.com",
    "dealroom.co",
    "f6s.com",
    "gust.com",
    "topdevelopers.co",
    "appfutura.com",
    "alternativeto.net",
    "quora.com",
    "slideshare.net",
    "scribd.com",
    "issuu.com",
    "vimeo.com",
    "spotify.com",
    "yourstory.com",
    "inc42.com",
    "entrackr.com",
    "vccircle.com",
    "moneycontrol.com",
    "indiatimes.com",
    "livemint.com",
    "business-standard.com",
    "hindustantimes.com",
    "ndtv.com",
    "financialexpress.com",
    "startupindia.gov.in",
}

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.in",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "msn.com",
    "icloud.com",
    "me.com",
    "proton.me",
    "protonmail.com",
    "aol.com",
    "zoho.com",
    "yandex.com",
    "gmx.com",
    "rediffmail.com",
}

NOISE_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "domain.com",
    "email.com",
    "sentry.io",
    "wixpress.com",
    "w3.org",
    "schema.org",
}

NOISE_EMAIL_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "mailer-daemon@")
ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".woff2", ".ttf", ".pdf")

DIRECTORY_PATH_SEGMENTS = {
    "biz",
    "company",
    "companies",
    "profile",
    "profiles",
    "reviews",
    "review",
    "alternatives",
    "directory",
    "listing",
    "listings",
    "wiki",
}

PLATFORM_NOISE_HANDLES = {
    "wix",
    "shopify",
    "squarespace",
    "webflow",
    "wordpress",
    "wordpressdotcom",
    "godaddy",
    "elementor",
    "themeisle",
    "instagram",
    "facebook",
    "twitter",
    "x",
    "linkedin",
}

INSTAGRAM_BLOCKED_PATHS = {
    "p",
    "reel",
    "reels",
    "stories",
    "explore",
    "accounts",
    "tv",
    "direct",
    "about",
    "developer",
    "legal",
    "directory",
    "tags",
    "locations",
}

FACEBOOK_BLOCKED_PATHS = {
    "sharer",
    "sharer.php",
    "share",
    "login",
    "help",
    "policies",
    "privacy",
    "watch",
    "marketplace",
    "events",
    "hashtag",
    "groups",
    "reel",
    "reels",
    "stories",
    "people",
    "public",
    "photo",
    "photo.php",
    "video",
    "videos",
    "posts",
    "story.php",
    "permalink.php",
    "notes",
    "directory",
}

X_BLOCKED_PATHS = {
    "intent",
    "search",
    "hashtag",
    "i",
    "home",
    "login",
    "explore",
    "share",
    "compose",
    "settings",
    "tos",
    "privacy",
}

INSTAGRAM_URL_RE = re.compile(
    r"https?://(?:www\.|m\.)?instagram\.com/[A-Za-z0-9._/?=&%-]+",
    re.IGNORECASE,
)
FACEBOOK_URL_RE = re.compile(
    r"https?://(?:www\.|m\.|web\.)?(?:facebook|fb)\.com/[A-Za-z0-9._/?=&%-]+",
    re.IGNORECASE,
)
X_URL_RE = re.compile(
    r"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/[A-Za-z0-9._/?=&%-]+",
    re.IGNORECASE,
)
LINKEDIN_URL_RE = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?(?:www\.)?linkedin\.com/(?:company|school|showcase)/[A-Za-z0-9._/?=&%-]+",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,12}\b"
)

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "igshid",
    "ref",
    "ref_src",
    "s",
    "t",
    "trk",
    "originalSubdomain",
}


class SerperAPIError(Exception):
    """Raised when the Serper Search API returns an error or invalid response."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SearchQuerySpec(BaseModel):
    category: Literal["single", "website", "instagram", "facebook", "x", "linkedin", "general"]
    query: str


class ScoreBreakdown(BaseModel):
    company_match: float = 0.0
    url_handle_match: float = 0.0
    city_match: float = 0.0
    rank_authority: float = 0.0
    url_quality: float = 0.0
    total_score: float = 0.0
    matched_all_chars: bool = False
    passed_threshold: bool = False
    disqualification_reason: str | None = None


class SearchResultItem(BaseModel):
    title: str
    link: str
    snippet: str = ""
    position: int | None = None
    category: str
    domain: str
    score: float = 0.0
    score_breakdown: ScoreBreakdown | None = None
    source_query: str = ""


class ExtractedURL(BaseModel):
    url: str | None = None
    confidence: float = 0.0
    score: float = 0.0
    score_breakdown: ScoreBreakdown | None = None
    source_title: str | None = None
    source_query: str | None = None
    reason: str | None = None


class CompanyLinksResult(BaseModel):
    company_name: str
    city: str
    input_email: str = ""
    website_url: str | None = None
    instagram_url: str | None = None
    facebook_url: str | None = None
    x_url: str | None = None
    linkedin_url: str | None = None
    email_address: str | None = None
    emails: list[str] = Field(default_factory=list)
    min_score_threshold: float = MIN_VERIFICATION_SCORE
    details: dict[str, ExtractedURL] = Field(default_factory=dict)
    queries_executed: list[SearchQuerySpec] = Field(default_factory=list)
    top_results: list[SearchResultItem] = Field(default_factory=list)
    demo_mode: bool = False
    credits_used: int = 0


def _tokenize(text: str) -> list[str]:
    """Extract all alphanumeric word tokens, preserving every inputted word."""
    return re.findall(r"[^\W_]+", text.lower(), re.UNICODE)


def _compact(text: str) -> str:
    """Concatenate all alphanumeric characters without spaces or punctuation."""
    return "".join(_tokenize(text))


def _root_domain(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]
    return host


def _domain_matches_set(domain: str, domain_set: set[str]) -> bool:
    """Return True if the domain or any of its parent domains is in domain_set."""
    labels = domain.split(".")
    return any(".".join(labels[i:]) in domain_set for i in range(len(labels)))


def _path_parts(url: str) -> list[str]:
    return [p for p in urlparse(url).path.split("/") if p]


def clean_url(raw_url: str) -> str:
    """Normalize a URL and remove noisy tracking query parameters."""
    url = raw_url.strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = f"https://{url}"

    parsed = urlparse(url)
    query_dict = parse_qs(parsed.query, keep_blank_values=False)
    filtered_query = {
        k: v for k, v in query_dict.items() if k not in TRACKING_QUERY_PARAMS
    }
    clean_query = urlencode(filtered_query, doseq=True)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            "",
            clean_query,
            "",
        )
    )


def extract_instagram_profile(raw_url: str) -> tuple[str | None, bool]:
    """Return (normalized_url, is_direct_profile) for Instagram URLs."""
    domain = _root_domain(raw_url)
    if domain != "instagram.com" and not domain.endswith(".instagram.com"):
        return None, False

    parts = _path_parts(clean_url(raw_url))
    if not parts:
        return None, False

    first = parts[0].lower()
    if first in INSTAGRAM_BLOCKED_PATHS:
        return None, False

    handle = parts[0]
    if handle.lower() in PLATFORM_NOISE_HANDLES:
        return None, False
    if not re.match(r"^[A-Za-z0-9._]{1,30}$", handle):
        return None, False

    is_direct = len(parts) == 1
    return f"https://www.instagram.com/{handle}/", is_direct


def extract_facebook_profile(raw_url: str) -> tuple[str | None, bool]:
    """Return (normalized_url, is_direct_profile) for Facebook URLs."""
    domain = _root_domain(raw_url)
    if domain not in {"facebook.com", "fb.com"} and not domain.endswith(".facebook.com"):
        return None, False

    cleaned = clean_url(raw_url)
    parts = _path_parts(cleaned)
    if not parts:
        return None, False

    first = parts[0].lower()
    if first in FACEBOOK_BLOCKED_PATHS:
        return None, False

    if first == "profile.php":
        qs = parse_qs(urlparse(cleaned).query)
        pid = qs.get("id", [None])[0]
        if pid:
            return f"https://www.facebook.com/profile.php?id={pid}", True
        return None, False

    if first == "pages" and len(parts) >= 3:
        return f"https://www.facebook.com/pages/{parts[1]}/{parts[2]}/", True

    if first == "p" and len(parts) >= 2:
        return f"https://www.facebook.com/p/{parts[1]}/", True

    page_slug = parts[0]
    if page_slug.lower() in PLATFORM_NOISE_HANDLES:
        return None, False
    is_direct = len(parts) == 1 or (len(parts) == 2 and parts[1].lower() in {"about", "reviews"})
    return f"https://www.facebook.com/{page_slug}/", is_direct


def extract_x_profile(raw_url: str) -> tuple[str | None, bool]:
    """Return (normalized_url, is_direct_profile) for X / Twitter URLs."""
    domain = _root_domain(raw_url)
    if domain not in {"x.com", "twitter.com"} and not (
        domain.endswith(".x.com") or domain.endswith(".twitter.com")
    ):
        return None, False

    parts = _path_parts(clean_url(raw_url))
    if not parts:
        return None, False

    first = parts[0].lower()
    if first in X_BLOCKED_PATHS:
        return None, False

    handle = parts[0].lstrip("@")
    if handle.lower() in PLATFORM_NOISE_HANDLES:
        return None, False
    if not re.match(r"^[A-Za-z0-9_]{1,15}$", handle):
        return None, False

    is_direct = len(parts) == 1 or (
        len(parts) == 2 and parts[1].lower() in {"with_replies", "media", "likes"}
    )
    return f"https://x.com/{handle}", is_direct


def extract_linkedin_profile(raw_url: str) -> tuple[str | None, bool]:
    """Return (normalized_url, is_company_page) for LinkedIn URLs."""
    domain = _root_domain(raw_url)
    if domain != "linkedin.com" and not domain.endswith(".linkedin.com"):
        return None, False

    parts = _path_parts(clean_url(raw_url))
    if len(parts) < 2:
        return None, False

    kind = parts[0].lower()
    slug = parts[1]
    if slug.lower() in PLATFORM_NOISE_HANDLES:
        return None, False
    if kind in {"company", "school", "showcase"}:
        return f"https://www.linkedin.com/{kind}/{slug}/", True
    return None, False


def extract_email_domain(email: str) -> str | None:
    """Return lowercase corporate domain from email if valid and not a free webmail provider."""
    cleaned = email.strip().lower()
    if not cleaned or not EMAIL_RE.fullmatch(cleaned):
        return None
    domain = cleaned.split("@", 1)[1]
    if domain.startswith("www."):
        domain = domain[4:]
    if domain in FREE_EMAIL_DOMAINS or domain in NOISE_EMAIL_DOMAINS:
        return None
    return domain


def extract_emails_from_text(raw_text: str) -> list[str]:
    """Use regex to extract valid contact email addresses from text or HTML."""
    if not raw_text:
        return []
    unescaped = html.unescape(raw_text)
    found: list[str] = []
    seen: set[str] = set()
    for match in EMAIL_RE.findall(unescaped):
        addr = match.strip().lower()
        domain = addr.split("@", 1)[1]
        if (
            addr.endswith(ASSET_EXTENSIONS)
            or addr.startswith(NOISE_EMAIL_PREFIXES)
            or domain in NOISE_EMAIL_DOMAINS
        ):
            continue
        if addr not in seen:
            seen.add(addr)
            found.append(addr)
    return found


def extract_social_urls_from_text(raw_text: str) -> list[str]:
    """Use regular expressions to extract candidate social profile URLs from text or HTML."""
    if not raw_text:
        return []
    unescaped = html.unescape(raw_text).replace("\\/", "/")
    found: list[str] = []
    seen: set[str] = set()
    for pattern in (INSTAGRAM_URL_RE, FACEBOOK_URL_RE, X_URL_RE, LINKEDIN_URL_RE):
        for match in pattern.findall(unescaped):
            candidate = match.rstrip(".,;:!?)\"'>\\")
            if candidate not in seen:
                seen.add(candidate)
                found.append(candidate)
    return found


class QueryBuilder:
    """Builds targeted Google search queries from company name and city."""

    @staticmethod
    def build_queries(
        company_name: str,
        city: str,
        email: str = "",
        mode: Literal["single", "fast", "comprehensive"] = "single",
    ) -> list[SearchQuerySpec]:
        company = " ".join(company_name.split())
        loc = " ".join(city.split())
        email_clean = email.strip()
        email_domain = extract_email_domain(email_clean) if email_clean else None

        # Keep Google search unquoted in single mode so Serper returns the exact #1 website
        # a user gets when searching the company name (+ city / email) directly on Google.
        parts = [company]
        if loc:
            parts.append(loc)
        if email_domain:
            parts.append(email_domain)
        elif email_clean:
            parts.append(email_clean)
        unquoted_query = " ".join(parts).strip()
        quoted_query = f'"{company}" {loc}'.strip() if loc else f'"{company}"'

        if mode == "single":
            return [
                SearchQuerySpec(
                    category="single",
                    query=unquoted_query,
                )
            ]

        if mode == "fast":
            return [
                SearchQuerySpec(
                    category="website",
                    query=unquoted_query,
                ),
                SearchQuerySpec(
                    category="general",
                    query=(
                        f"{quoted_query} "
                        "(site:instagram.com OR site:facebook.com OR site:x.com "
                        "OR site:twitter.com OR site:linkedin.com)"
                    ).strip(),
                ),
            ]

        return [
            SearchQuerySpec(
                category="website",
                query=unquoted_query,
            ),
            SearchQuerySpec(
                category="instagram",
                query=f"{quoted_query} site:instagram.com".strip(),
            ),
            SearchQuerySpec(
                category="facebook",
                query=f"{quoted_query} site:facebook.com".strip(),
            ),
            SearchQuerySpec(
                category="x",
                query=f"{quoted_query} (site:x.com OR site:twitter.com)".strip(),
            ),
            SearchQuerySpec(
                category="linkedin",
                query=f"{quoted_query} site:linkedin.com/company".strip(),
            ),
        ]


SOCIAL_EXTRACTORS = (
    ("instagram", extract_instagram_profile, "Direct profile", "Matched Instagram handle"),
    ("facebook", extract_facebook_profile, "Direct page", "Matched Facebook page"),
    ("x", extract_x_profile, "Direct X profile", "Profile extracted from status/post"),
    ("linkedin", extract_linkedin_profile, "Company page", "Organization LinkedIn page"),
)


class ScoringEngine:
    """
    Transparent 0-100 scoring method requiring full inputted company characters/words.

    Score weights:
      - Company / title match (0-40 pts, mandatory gate: all inputted characters/tokens present)
      - URL / domain / handle match (0-35 pts, TLD-agnostic: supports .ai, .io, .com, etc.)
      - Search rank / Knowledge Graph authority (0-18 pts, prioritizes Google's #1 official site)
      - URL quality / directness (0-7 pts)
    """

    @staticmethod
    def _contains_all_company_chars(company_name: str, target_text: str) -> tuple[bool, bool, bool]:
        """Return (matched_all, exact_phrase_match, exact_compact_match)."""
        raw_company = " ".join(company_name.lower().split())
        company_tokens = _tokenize(company_name)
        company_phrase = " ".join(company_tokens)
        company_compact = "".join(company_tokens)

        target_raw = " ".join(target_text.lower().split())
        target_tokens = _tokenize(target_text)
        target_token_set = set(target_tokens)
        target_phrase = " ".join(target_tokens)
        target_compact = "".join(target_tokens)

        has_exact_raw = bool(raw_company and raw_company in target_raw)
        has_exact_phrase = bool(company_phrase and company_phrase in target_phrase)
        has_exact_compact = bool(company_compact and company_compact in target_compact)
        has_all_tokens = bool(
            company_tokens and all(t in target_token_set for t in company_tokens)
        )
        matched_all = has_exact_raw or has_exact_phrase or has_exact_compact or has_all_tokens
        return matched_all, (has_exact_raw or has_exact_phrase), has_exact_compact

    @classmethod
    def score_candidate(
        cls,
        company_name: str,
        category: str,
        title: str,
        snippet: str,
        url: str,
        url_identity: str,
        position: int | None,
        is_direct: bool,
        kg_bonus: float = 0.0,
        homepage_verified: bool = False,
        email_domain_verified: bool = False,
    ) -> ScoreBreakdown:
        company_tokens = _tokenize(company_name)
        company_compact = "".join(company_tokens)

        trusted_source = (
            homepage_verified or email_domain_verified or (category == "website" and kg_bonus > 0)
        )
        if trusted_source:
            matched_all = True
            exact_phrase_gate = True
            exact_compact_gate = True
            website_partial_ratio = 1.0
        else:
            # Social profiles must match all company chars in title or profile handle/slug
            # so an unrelated post snippet mentioning the company does not pass as a fake profile.
            gate_text = (
                f"{title} {snippet} {url_identity}"
                if category == "website"
                else f"{title} {url_identity}"
            )
            matched_all, exact_phrase_gate, exact_compact_gate = cls._contains_all_company_chars(
                company_name, gate_text
            )
            website_partial_ratio = 1.0 if matched_all else 0.0

            # For Google's top organic website results (#1-#3), allow abbreviated brand sites
            # (e.g., searching "Acme Studio" when Google #1 is acme.ai titled "Acme") as long as
            # the leading brand word matches (not just the last generic word!).
            if (
                not matched_all
                and category == "website"
                and position is not None
                and position <= 3
                and company_tokens
            ):
                gate_token_set = set(_tokenize(gate_text))
                gate_compact = _compact(gate_text)
                first_tok = company_tokens[0]
                first_matched = first_tok in gate_token_set or (
                    len(first_tok) >= 3 and first_tok in gate_compact
                )
                matched_count = sum(
                    1
                    for t in company_tokens
                    if t in gate_token_set or (len(t) >= 3 and t in gate_compact)
                )
                if first_matched:
                    matched_all = True
                    website_partial_ratio = matched_count / len(company_tokens)

        if not matched_all:
            return ScoreBreakdown(
                matched_all_chars=False,
                passed_threshold=False,
                disqualification_reason=(
                    f"Missing inputted company characters/words for '{company_name}'"
                ),
            )

        # 1. Title match (0-40)
        id_compact = _compact(url_identity)
        if trusted_source:
            company_match = 40.0
        elif website_partial_ratio < 1.0:
            company_match = round(22.0 + 14.0 * website_partial_ratio, 2)
        else:
            title_matched, title_phrase, title_compact = cls._contains_all_company_chars(
                company_name, title
            )
            if title_phrase or title_compact:
                company_match = 40.0
            elif title_matched:
                company_match = 34.0
            elif exact_phrase_gate or exact_compact_gate:
                company_match = 28.0
            else:
                company_match = 22.0

        # 2. Link / domain / handle match (0-35), TLD-agnostic (.ai, .io, .com, .co, etc.)
        id_tokens = set(_tokenize(url_identity))
        primary_label = _compact(url_identity.split(".")[0]) if category == "website" else id_compact
        if company_compact and (company_compact == id_compact or company_compact == primary_label):
            url_handle_match = 35.0
        elif company_compact and company_compact in id_compact:
            url_handle_match = 28.0
        elif company_tokens and all(t in id_tokens for t in company_tokens):
            url_handle_match = 22.0
        elif company_tokens:
            overlap = sum(
                1
                for t in company_tokens
                if t in id_tokens or (len(t) >= 3 and t in id_compact)
            )
            url_handle_match = round((overlap / len(company_tokens)) * 16.0, 2)
        else:
            url_handle_match = 0.0

        # If extracted directly from the company's own official website or email domain, guarantee strong link confidence
        if (homepage_verified or email_domain_verified) and url_handle_match < 22.0:
            url_handle_match = 35.0 if email_domain_verified else 22.0

        # 3. Search rank / Knowledge Graph authority (0-18)
        if kg_bonus > 0 or email_domain_verified:
            rank_authority = 18.0
        elif homepage_verified:
            rank_authority = 17.0
        elif position is not None and position > 0:
            rank_map = {1: 17.0, 2: 13.0, 3: 10.0, 4: 8.0, 5: 6.0}
            rank_authority = rank_map.get(position, round(max(2.0, 10.0 - position), 2))
        else:
            rank_authority = 4.0

        # 4. URL quality / directness (0-7), penalizing directory/article subpaths on websites
        if category == "website":
            path_segments = [p.lower() for p in _path_parts(url)]
            path_depth = len(path_segments)
            if path_depth == 0:
                url_quality = 7.0
            elif any(seg in DIRECTORY_PATH_SEGMENTS for seg in path_segments):
                url_quality = 0.0
            elif path_depth == 1:
                url_quality = 4.0
            else:
                url_quality = 1.0
        else:
            url_quality = 7.0 if is_direct else 2.0

        total = round(
            min(
                100.0,
                company_match + url_handle_match + rank_authority + url_quality,
            ),
            2,
        )
        passed = total >= MIN_VERIFICATION_SCORE
        return ScoreBreakdown(
            company_match=company_match,
            url_handle_match=url_handle_match,
            rank_authority=rank_authority,
            url_quality=url_quality,
            total_score=total,
            matched_all_chars=True,
            passed_threshold=passed,
            disqualification_reason=(
                None
                if passed
                else f"Score {total}/100 below threshold {MIN_VERIFICATION_SCORE}"
            ),
        )


class URLExtractor:
    """Scores Serper results and extracts verified website + social URLs via regex."""

    @staticmethod
    def _social_identity(category: str, normalized_url: str) -> str:
        parts = _path_parts(normalized_url)
        if len(parts) >= 2 and (category == "linkedin" or parts[0].lower() in {"pages", "p"}):
            return parts[1]
        return parts[0] if parts else ""

    @classmethod
    def extract(
        cls,
        company_name: str,
        city: str,
        queries: list[SearchQuerySpec],
        raw_responses: list[tuple[SearchQuerySpec, dict[str, Any]]],
        email: str = "",
        demo_mode: bool = False,
        homepage_html: str | None = None,
        homepage_url: str | None = None,
        debug: bool = True,
    ) -> CompanyLinksResult:
        email_clean = email.strip()
        corporate_email_domain = extract_email_domain(email_clean) if email_clean else None
        all_candidates: list[SearchResultItem] = []
        discovered_emails: list[str] = []
        seen_emails: set[str] = set()
        candidates_by_cat: dict[str, list[tuple[ScoreBreakdown, str, str, str, str]]] = {
            "website": [],
            "instagram": [],
            "facebook": [],
            "x": [],
            "linkedin": [],
        }

        def add_emails(addrs: list[str]) -> None:
            for addr in addrs:
                if addr not in seen_emails:
                    seen_emails.add(addr)
                    discovered_emails.append(addr)

        def record_candidate(
            category: str,
            link: str,
            domain: str,
            url_identity: str,
            title: str,
            snippet: str,
            position: int | None,
            spec: SearchQuerySpec,
            is_direct: bool,
            reason: str,
            kg_bonus: float = 0.0,
            homepage_verified: bool = False,
            email_domain_verified: bool = False,
        ) -> None:
            breakdown = ScoringEngine.score_candidate(
                company_name=company_name,
                category=category,
                title=title,
                snippet=snippet,
                url=link,
                url_identity=url_identity,
                position=position,
                is_direct=is_direct,
                kg_bonus=kg_bonus,
                homepage_verified=homepage_verified,
                email_domain_verified=email_domain_verified,
            )
            if debug:
                log_message(
                    f"[SCORING] category={category} score={breakdown.total_score}/100 "
                    f"(title={breakdown.company_match}/40, link={breakdown.url_handle_match}/35, "
                    f"rank={breakdown.rank_authority}/18, quality={breakdown.url_quality}/7) "
                    f"passed={breakdown.passed_threshold} title={title!r} link={link!r}"
                )
            candidates_by_cat[category].append(
                (breakdown, link, title, spec.query, reason)
            )
            all_candidates.append(
                SearchResultItem(
                    title=title,
                    link=link,
                    snippet=snippet,
                    position=position,
                    category=category,
                    domain=domain,
                    score=breakdown.total_score,
                    score_breakdown=breakdown,
                    source_query=spec.query,
                )
            )

        def consider_url(
            raw_url: str,
            title: str,
            snippet: str,
            position: int | None,
            spec: SearchQuerySpec,
            kg_bonus: float = 0.0,
            homepage_verified: bool = False,
        ) -> None:
            if not raw_url:
                return
            normalized = clean_url(raw_url)
            domain = _root_domain(normalized)

            for cat, extractor_fn, direct_reason, fallback_reason in SOCIAL_EXTRACTORS:
                social_url, is_direct = extractor_fn(normalized)
                if social_url:
                    identity = cls._social_identity(cat, social_url)
                    reason = (
                        "Regex extracted from official website"
                        if homepage_verified
                        else (direct_reason if is_direct else fallback_reason)
                    )
                    record_candidate(
                        category=cat,
                        link=social_url,
                        domain=domain,
                        url_identity=identity,
                        title=title,
                        snippet=snippet,
                        position=position,
                        spec=spec,
                        is_direct=is_direct,
                        reason=reason,
                        kg_bonus=kg_bonus,
                        homepage_verified=homepage_verified,
                    )
                    return

            if homepage_verified:
                return

            is_social = _domain_matches_set(domain, SOCIAL_DOMAINS)
            is_aggregator = _domain_matches_set(domain, AGGREGATOR_DOMAINS)
            if not is_social and not is_aggregator:
                path_depth = len(_path_parts(normalized))
                email_matched = bool(
                    corporate_email_domain
                    and (
                        domain == corporate_email_domain
                        or domain.endswith(f".{corporate_email_domain}")
                    )
                )
                reason = (
                    "Matched corporate email domain"
                    if email_matched
                    else (
                        "Knowledge Graph website"
                        if kg_bonus > 0
                        else f"Google #{position or '?'} official website match"
                    )
                )
                record_candidate(
                    category="website",
                    link=normalized,
                    domain=domain,
                    url_identity=domain,
                    title=title,
                    snippet=snippet,
                    position=position,
                    spec=spec,
                    is_direct=(path_depth == 0),
                    reason=reason,
                    kg_bonus=kg_bonus,
                    email_domain_verified=email_matched,
                )

        for spec, payload in raw_responses:
            kg = payload.get("knowledgeGraph") or {}
            if isinstance(kg, dict):
                kg_title = str(kg.get("title") or company_name)
                kg_desc = str(kg.get("description") or "")
                add_emails(extract_emails_from_text(kg_desc))
                if kg.get("website"):
                    consider_url(
                        str(kg["website"]),
                        kg_title,
                        kg_desc,
                        1,
                        spec,
                        kg_bonus=5.0,
                    )
                for profile in kg.get("profiles") or []:
                    if isinstance(profile, dict) and profile.get("link"):
                        consider_url(
                            str(profile["link"]),
                            str(profile.get("name") or kg_title),
                            kg_desc,
                            1,
                            spec,
                            kg_bonus=4.0,
                        )
                for regex_url in extract_social_urls_from_text(kg_desc):
                    consider_url(regex_url, kg_title, kg_desc, 1, spec)

            for idx, item in enumerate(payload.get("organic") or [], start=1):
                if not isinstance(item, dict):
                    continue
                link = str(item.get("link") or "")
                title = str(item.get("title") or "")
                snippet = str(item.get("snippet") or "")
                position = item.get("position") or idx
                add_emails(extract_emails_from_text(f"{title} {snippet}"))
                consider_url(link, title, snippet, position, spec)

                # Extract any social URLs embedded inside search snippets via regex
                for regex_url in extract_social_urls_from_text(snippet):
                    consider_url(regex_url, title, snippet, position, spec)

                for sitelink in item.get("sitelinks") or []:
                    if isinstance(sitelink, dict) and sitelink.get("link"):
                        consider_url(
                            str(sitelink["link"]),
                            str(sitelink.get("title") or title),
                            snippet,
                            position,
                            spec,
                        )

        # If user supplied a corporate email (e.g. hello@acme.ai), ensure its root domain is considered
        if corporate_email_domain and queries:
            already_has_email_domain = any(
                _root_domain(c[1]) == corporate_email_domain
                for c in candidates_by_cat["website"]
            )
            if not already_has_email_domain:
                record_candidate(
                    category="website",
                    link=f"https://{corporate_email_domain}/",
                    domain=corporate_email_domain,
                    url_identity=corporate_email_domain,
                    title=company_name,
                    snippet=f"Corporate email domain {corporate_email_domain}",
                    position=1,
                    spec=queries[0],
                    is_direct=True,
                    reason="Matched corporate email domain",
                    email_domain_verified=True,
                )

        if homepage_html and queries:
            primary_spec = queries[0]
            add_emails(extract_emails_from_text(homepage_html))
            for regex_url in extract_social_urls_from_text(homepage_html):
                consider_url(
                    regex_url,
                    f"{company_name} (Official Website)",
                    f"Linked from {homepage_url or 'official website'}",
                    1,
                    primary_spec,
                    homepage_verified=True,
                )

        def pick_best(category: str) -> ExtractedURL:
            candidates = candidates_by_cat[category]
            verified = [c for c in candidates if c[0].passed_threshold]
            if not verified:
                if not candidates:
                    reason = "No matching result found"
                else:
                    best_rejected = max(candidates, key=lambda c: c[0].total_score)
                    reason = (
                        best_rejected[0].disqualification_reason
                        or "No verified match found"
                    )
                return ExtractedURL(
                    url=None,
                    confidence=0.0,
                    score=0.0,
                    reason=reason,
                )

            best = max(verified, key=lambda c: c[0].total_score)
            breakdown = best[0]
            return ExtractedURL(
                url=best[1],
                confidence=round(min(0.99, breakdown.total_score / 100.0), 2),
                score=breakdown.total_score,
                score_breakdown=breakdown,
                source_title=best[2],
                source_query=best[3],
                reason=best[4],
            )

        website_pick = pick_best("website")
        insta_pick = pick_best("instagram")
        fb_pick = pick_best("facebook")
        x_pick = pick_best("x")
        linkedin_pick = pick_best("linkedin")

        # Rank discovered contact emails, preferring emails matching the extracted website domain
        website_domain = _root_domain(website_pick.url) if website_pick.url else ""
        contact_prefixes = ("contact@", "hello@", "info@", "support@", "sales@", "team@")

        def email_sort_key(addr: str) -> tuple[int, int]:
            edom = addr.split("@", 1)[1]
            matches_site = 1 if (website_domain and (edom == website_domain or edom.endswith(f".{website_domain}"))) else 0
            is_contact = 1 if addr.startswith(contact_prefixes) else 0
            return (matches_site, is_contact)

        ranked_emails = sorted(discovered_emails, key=email_sort_key, reverse=True)
        best_email = ranked_emails[0] if ranked_emails else (email_clean.lower() if EMAIL_RE.fullmatch(email_clean) else None)
        if best_email and best_email not in ranked_emails:
            ranked_emails.insert(0, best_email)
        email_pick = (
            ExtractedURL(
                url=best_email,
                confidence=0.95 if (website_domain and best_email.endswith(f"@{website_domain}")) else 0.75,
                score=95.0 if (website_domain and best_email.endswith(f"@{website_domain}")) else 75.0,
                reason="Regex extracted contact email",
            )
            if best_email
            else ExtractedURL(url=None, confidence=0.0, score=0.0, reason="No contact email found")
        )

        # Deduplicate and sort Top Results (verified matches first, then rejected candidates)
        seen_links: set[str] = set()
        deduped_top: list[SearchResultItem] = []
        for item in sorted(all_candidates, key=lambda x: x.score, reverse=True):
            if item.link in seen_links:
                continue
            seen_links.add(item.link)
            deduped_top.append(item)
            if len(deduped_top) >= 20:
                break

        return CompanyLinksResult(
            company_name=" ".join(company_name.split()),
            city=" ".join(city.split()),
            input_email=email_clean,
            website_url=website_pick.url,
            instagram_url=insta_pick.url,
            facebook_url=fb_pick.url,
            x_url=x_pick.url,
            linkedin_url=linkedin_pick.url,
            email_address=best_email,
            emails=ranked_emails,
            min_score_threshold=MIN_VERIFICATION_SCORE,
            details={
                "website": website_pick,
                "instagram": insta_pick,
                "facebook": fb_pick,
                "x": x_pick,
                "linkedin": linkedin_pick,
                "email": email_pick,
            },
            queries_executed=queries,
            top_results=deduped_top,
            demo_mode=demo_mode,
            credits_used=0 if demo_mode else len(raw_responses),
        )


class SerperSearchClient:
    """Async/Sync client for Serper.dev Google Search API."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout_seconds: float = 15.0,
        endpoint: str = SERPER_ENDPOINT,
    ) -> None:
        self.api_key = (api_key or os.getenv("SERPER_API_KEY") or "").strip()
        self.timeout_seconds = timeout_seconds
        self.endpoint = endpoint

    @staticmethod
    def _parse_serper_response(
        spec: SearchQuerySpec,
        resp: httpx.Response,
    ) -> tuple[SearchQuerySpec, dict[str, Any]]:
        if resp.status_code in (401, 403):
            raise SerperAPIError(
                "Invalid or unauthorized Serper API key. Check SERPER_API_KEY.",
                status_code=resp.status_code,
            )
        if resp.status_code == 429:
            raise SerperAPIError(
                "Serper API rate limit or credit quota exceeded.",
                status_code=resp.status_code,
            )
        if resp.status_code >= 400:
            raise SerperAPIError(
                f"Serper API error ({resp.status_code}): {resp.text[:250]}",
                status_code=resp.status_code,
            )
        return spec, resp.json()

    async def _search_single(
        self,
        client: httpx.AsyncClient,
        spec: SearchQuerySpec,
        num_results: int = 10,
    ) -> tuple[SearchQuerySpec, dict[str, Any]]:
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {"q": spec.query, "num": num_results}
        resp = await client.post(self.endpoint, headers=headers, json=payload)
        return self._parse_serper_response(spec, resp)

    @staticmethod
    def _demo_domain(company_name: str, slug: str, email: str = "") -> str:
        email_dom = extract_email_domain(email) if email else None
        if email_dom:
            return email_dom
        raw = company_name.strip().lower()
        tld_match = re.search(r"\.(ai|io|co|org|net|in|dev|com)$", raw)
        if tld_match:
            base = re.sub(r"[^a-z0-9]", "", raw[: tld_match.start()]) or slug
            return f"{base}.{tld_match.group(1)}"
        return f"{slug}.com"

    @classmethod
    def _build_demo_payload(
        cls,
        company_name: str,
        city: str,
        spec: SearchQuerySpec,
        email: str = "",
    ) -> dict[str, Any]:
        slug = _compact(company_name) or "company"
        demo_domain = cls._demo_domain(company_name, slug, email=email)
        city_label = city.strip() or "Global"
        demo_email = email.strip().lower() if email.strip() else f"hello@{demo_domain}"

        if spec.category in {"single", "website"}:
            kg_desc = f"{company_name} official business headquarters in {city_label}."
            snippet = f"Welcome to {company_name} in {city_label}. "
            if spec.category == "single":
                kg_desc += f" Contact: {demo_email}"
                snippet += (
                    f"Email: {demo_email} "
                    f"Connect: https://www.instagram.com/{slug}/ "
                    f"https://www.facebook.com/{slug}/ "
                    f"https://x.com/{slug} "
                    f"https://www.linkedin.com/company/{slug}/"
                )
            else:
                snippet += "Products, services, and contact info."
            return {
                "knowledgeGraph": {
                    "title": company_name,
                    "description": kg_desc,
                    "website": f"https://www.{demo_domain}/",
                },
                "organic": [
                    {
                        "title": f"{company_name} — Official Website ({city_label})",
                        "link": f"https://www.{demo_domain}/",
                        "snippet": snippet,
                        "position": 1,
                    },
                    {
                        "title": f"{company_name} - Yelp ({city_label})",
                        "link": f"https://www.yelp.com/biz/{slug}-{_compact(city_label)}",
                        "snippet": f"Reviews and hours for {company_name} in {city_label}.",
                        "position": 2,
                    },
                ],
            }
        if spec.category == "instagram":
            return {
                "organic": [
                    {
                        "title": f"{company_name} (@{slug}) • Instagram photos and videos",
                        "link": f"https://www.instagram.com/{slug}/",
                        "snippet": f"Official Instagram account for {company_name} in {city_label}.",
                        "position": 1,
                    }
                ]
            }
        if spec.category == "facebook":
            return {
                "organic": [
                    {
                        "title": f"{company_name} | {city_label} | Facebook",
                        "link": f"https://www.facebook.com/{slug}/",
                        "snippet": f"{company_name}, {city_label}. Follow us on Facebook for updates.",
                        "position": 1,
                    }
                ]
            }
        if spec.category == "x":
            return {
                "organic": [
                    {
                        "title": f"{company_name} (@{slug}) / X",
                        "link": f"https://x.com/{slug}",
                        "snippet": f"Latest posts from {company_name} ({city_label}).",
                        "position": 1,
                    }
                ]
            }
        if spec.category == "linkedin":
            return {
                "organic": [
                    {
                        "title": f"{company_name} | LinkedIn",
                        "link": f"https://www.linkedin.com/company/{slug}/",
                        "snippet": f"{company_name} | {city_label}. Follow company updates and careers.",
                        "position": 1,
                    }
                ]
            }
        return {
            "organic": [
                {
                    "title": f"{company_name} (@{slug}) • Instagram",
                    "link": f"https://www.instagram.com/{slug}/",
                    "snippet": f"Official Instagram for {company_name} in {city_label}.",
                    "position": 1,
                },
                {
                    "title": f"{company_name} | Facebook",
                    "link": f"https://www.facebook.com/{slug}/",
                    "snippet": f"{company_name} Facebook page in {city_label}.",
                    "position": 2,
                },
                {
                    "title": f"{company_name} (@{slug}) / X",
                    "link": f"https://x.com/{slug}",
                    "snippet": f"Official X account for {company_name}.",
                    "position": 3,
                },
                {
                    "title": f"{company_name} | LinkedIn",
                    "link": f"https://www.linkedin.com/company/{slug}/",
                    "snippet": f"{company_name} LinkedIn company profile.",
                    "position": 4,
                },
            ]
        }

    @staticmethod
    def _needs_social_enrichment(result: CompanyLinksResult) -> bool:
        return bool(
            result.website_url
            and not all(
                [
                    result.instagram_url,
                    result.facebook_url,
                    result.x_url,
                    result.linkedin_url,
                    result.email_address,
                ]
            )
        )

    @staticmethod
    async def _fetch_homepage_html(
        client: httpx.AsyncClient,
        url: str,
    ) -> str | None:
        try:
            resp = await client.get(
                url,
                timeout=5.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; CompanyWebsearchBot/1.0)"},
            )
            if resp.status_code < 400 and "text/html" in resp.headers.get("content-type", ""):
                return resp.text[:400_000]
        except httpx.HTTPError:
            return None
        return None

    async def search_company(
        self,
        company_name: str,
        city: str = "",
        email: str = "",
        mode: Literal["single", "fast", "comprehensive"] = "single",
        num_results: int = 10,
        demo_mode: bool = False,
        fetch_website: bool = True,
        debug: bool = True,
    ) -> CompanyLinksResult:
        if not company_name or not company_name.strip():
            raise ValueError("company_name is required.")

        if debug:
            log_message(
                f"[INPUT] company_name={company_name!r}, city={city!r}, "
                f"email={email!r}, mode={mode!r}, demo_mode={demo_mode}"
            )

        queries = QueryBuilder.build_queries(company_name, city, email=email, mode=mode)
        if debug:
            for spec in queries:
                log_message(f"[QUERY] category={spec.category} query={spec.query!r}")

        if demo_mode:
            raw_responses = [
                (spec, self._build_demo_payload(company_name, city, spec, email=email))
                for spec in queries
            ]
            result = URLExtractor.extract(
                company_name, city, queries, raw_responses, email=email, demo_mode=True, debug=debug
            )
            if debug:
                log_message(
                    f"[RESULT] website={result.website_url} ig={result.instagram_url} "
                    f"fb={result.facebook_url} x={result.x_url} li={result.linkedin_url} "
                    f"email={result.email_address}"
                )
            return result

        if not self.api_key:
            raise SerperAPIError(
                "Missing SERPER_API_KEY. Set it in .env, pass it in the form, or enable Demo Mode."
            )

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            tasks = [
                self._search_single(client, spec, num_results=num_results)
                for spec in queries
            ]
            raw_responses = list(await asyncio.gather(*tasks))

            if debug:
                for spec, payload in raw_responses:
                    log_message(
                        f"[SERPER] query={spec.query!r} "
                        f"has_kg={bool(payload.get('knowledgeGraph'))} "
                        f"organic_count={len(payload.get('organic') or [])}"
                    )

            result = URLExtractor.extract(
                company_name, city, queries, raw_responses, email=email, demo_mode=False, debug=debug
            )
            if fetch_website and self._needs_social_enrichment(result):
                if debug:
                    log_message(f"[HOMEPAGE] fetching {result.website_url!r} for regex extraction")
                html_body = await self._fetch_homepage_html(client, result.website_url)
                if html_body:
                    result = URLExtractor.extract(
                        company_name,
                        city,
                        queries,
                        raw_responses,
                        email=email,
                        demo_mode=False,
                        homepage_html=html_body,
                        homepage_url=result.website_url,
                        debug=debug,
                    )
            if debug:
                log_message(
                    f"[RESULT] website={result.website_url} ig={result.instagram_url} "
                    f"fb={result.facebook_url} x={result.x_url} li={result.linkedin_url} "
                    f"email={result.email_address}"
                )
            return result

    def search_company_sync(self, *args: Any, **kwargs: Any) -> CompanyLinksResult:
        """Blocking wrapper around search_company; call it only outside a running event loop."""
        return asyncio.run(self.search_company(*args, **kwargs))


def _cli() -> None:
    parser = argparse.ArgumentParser(
        description="Search Serper API for a company's website and social URLs."
    )
    parser.add_argument("company_name", help="Target company name")
    parser.add_argument("city", nargs="?", default="", help="City / location")
    parser.add_argument(
        "--email",
        default="",
        help="Optional company contact email to pinpoint exact domain",
    )
    parser.add_argument(
        "--mode",
        choices=["single", "fast", "comprehensive"],
        default="single",
        help="single (1 API call + regex, default), fast (2 queries), or comprehensive (5 queries)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Optional Serper API key (overrides SERPER_API_KEY env var)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with simulated Serper results without calling the network",
    )
    parser.add_argument(
        "--no-debug",
        action="store_true",
        help="Disable [INPUT]/[QUERY]/[SCORING] debug print statements",
    )
    args = parser.parse_args()

    client = SerperSearchClient(api_key=args.api_key)
    result = client.search_company_sync(
        company_name=args.company_name,
        city=args.city,
        email=args.email,
        mode=args.mode,
        demo_mode=args.demo,
        debug=not args.no_debug,
    )
    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    _cli()
