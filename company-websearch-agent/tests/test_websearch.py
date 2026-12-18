"""Unit and API tests for Websearch.py and app.py."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from Websearch import (
    QueryBuilder,
    SerperAPIError,
    SerperSearchClient,
    URLExtractor,
    extract_facebook_profile,
    extract_instagram_profile,
    extract_linkedin_profile,
    extract_x_profile,
)
from app import app


def test_query_builder_comprehensive_and_fast():
    comp = QueryBuilder.build_queries("Acme Corp", "Austin", mode="comprehensive")
    assert len(comp) == 5
    categories = [q.category for q in comp]
    assert categories == ["website", "instagram", "facebook", "x", "linkedin"]
    assert comp[0].query == "Acme Corp Austin"
    assert '"Acme Corp"' in comp[1].query
    assert "site:instagram.com" in comp[1].query

    fast = QueryBuilder.build_queries("Acme Corp", "Austin", mode="fast")
    assert len(fast) == 2
    assert fast[0].category == "website"
    assert fast[1].category == "general"

    single = QueryBuilder.build_queries("Acme Corp", "Austin")
    assert len(single) == 1
    assert single[0].category == "single"
    assert single[0].query == "Acme Corp Austin"


def test_social_url_normalizers_and_filters():
    assert extract_instagram_profile("https://instagram.com/acme_co/?igsh=123") == (
        "https://www.instagram.com/acme_co/",
        True,
    )
    assert extract_instagram_profile("https://www.instagram.com/p/Cx12345/") == (
        None,
        False,
    )

    assert extract_facebook_profile("https://fb.com/AcmeOfficial/about") == (
        "https://www.facebook.com/AcmeOfficial/",
        True,
    )
    assert extract_facebook_profile("https://www.facebook.com/sharer/sharer.php?u=x") == (
        None,
        False,
    )

    assert extract_x_profile("https://twitter.com/acmecorp/status/123456") == (
        "https://x.com/acmecorp",
        False,
    )
    assert extract_x_profile("https://x.com/acmecorp") == (
        "https://x.com/acmecorp",
        True,
    )
    assert extract_x_profile("https://x.com/intent/tweet?text=hi") == (None, False)

    assert extract_linkedin_profile("https://www.linkedin.com/company/acme-corp/about/") == (
        "https://www.linkedin.com/company/acme-corp/",
        True,
    )
    # Personal /in/ profiles are rejected so random people aren't treated as company pages
    assert extract_linkedin_profile("https://www.linkedin.com/in/john-doe/") == (
        None,
        False,
    )


def test_url_extractor_filters_aggregators_and_picks_official_links():
    queries = QueryBuilder.build_queries("Blue Bottle Coffee", "Oakland", mode="comprehensive")
    raw_responses = [
        (
            queries[0],
            {
                "organic": [
                    {
                        "title": "Blue Bottle Coffee - Yelp Oakland",
                        "link": "https://www.yelp.com/biz/blue-bottle-coffee-oakland",
                        "snippet": "Yelp reviews in Oakland",
                        "position": 1,
                    },
                    {
                        "title": "Blue Bottle Coffee | Specialty Coffee Roasters",
                        "link": "https://bluebottlecoffee.com/?utm_source=google",
                        "snippet": "Founded in Oakland, California. Shop coffee online.",
                        "position": 2,
                    },
                ]
            },
        ),
        (
            queries[1],
            {
                "organic": [
                    {
                        "title": "Blue Bottle Coffee (@bluebottle) • Instagram",
                        "link": "https://www.instagram.com/bluebottle/",
                        "snippet": "Oakland roasters",
                        "position": 1,
                    }
                ]
            },
        ),
        (
            queries[2],
            {
                "organic": [
                    {
                        "title": "Blue Bottle Coffee - Oakland | Facebook",
                        "link": "https://www.facebook.com/bluebottlecoffee/",
                        "snippet": "Oakland coffee",
                        "position": 1,
                    }
                ]
            },
        ),
        (
            queries[3],
            {
                "organic": [
                    {
                        "title": "Blue Bottle Coffee (@bluebottle) / X",
                        "link": "https://twitter.com/bluebottle",
                        "snippet": "Coffee in Oakland",
                        "position": 1,
                    }
                ]
            },
        ),
        (
            queries[4],
            {
                "organic": [
                    {
                        "title": "Blue Bottle Coffee | LinkedIn",
                        "link": "https://www.linkedin.com/company/blue-bottle-coffee/",
                        "snippet": "Headquarters Oakland CA",
                        "position": 1,
                    }
                ]
            },
        ),
    ]

    result = URLExtractor.extract("Blue Bottle Coffee", "Oakland", queries, raw_responses)
    assert result.website_url == "https://bluebottlecoffee.com/"
    assert result.instagram_url == "https://www.instagram.com/bluebottle/"
    assert result.facebook_url == "https://www.facebook.com/bluebottlecoffee/"
    assert result.x_url == "https://x.com/bluebottle"
    assert result.linkedin_url == "https://www.linkedin.com/company/blue-bottle-coffee/"
    assert result.credits_used == 5
    assert len(result.top_results) == 5
    assert result.details["website"].score >= 50.0
    assert result.details["website"].score_breakdown is not None
    assert result.details["website"].score_breakdown.matched_all_chars is True


def test_multiword_company_rejects_last_word_only_and_missing_social_links():
    queries = QueryBuilder.build_queries("Blue Star Tech", "Austin", mode="comprehensive")
    raw_responses = [
        (
            queries[0],
            {
                "organic": [
                    {
                        "title": "Blue Star Tech — Austin IT Services",
                        "link": "https://bluestartech.com/",
                        "snippet": "Blue Star Tech in Austin, TX.",
                        "position": 1,
                    },
                    {
                        "title": "Tech World Austin",
                        "link": "https://techworld.com/",
                        "snippet": "Tech consulting in Austin.",
                        "position": 2,
                    },
                ]
            },
        ),
        (
            queries[1],
            {
                # Only matches the last word "Tech", missing "Blue" and "Star"
                "organic": [
                    {
                        "title": "Tech (@tech_austin) • Instagram",
                        "link": "https://www.instagram.com/tech_austin/",
                        "snippet": "Tech community in Austin.",
                        "position": 1,
                    }
                ]
            },
        ),
        (
            queries[2],
            {"organic": []},
        ),
        (
            queries[3],
            {"organic": []},
        ),
        (
            queries[4],
            {
                # Partial match missing "Blue" + personal profile should both be rejected
                "organic": [
                    {
                        "title": "Star Tech | LinkedIn",
                        "link": "https://www.linkedin.com/company/star-tech/",
                        "snippet": "Star Tech in Austin",
                        "position": 1,
                    },
                    {
                        "title": "Blue Star Tech Founder | LinkedIn",
                        "link": "https://www.linkedin.com/in/john-bluestartech/",
                        "snippet": "Blue Star Tech",
                        "position": 2,
                    },
                ]
            },
        ),
    ]

    result = URLExtractor.extract("Blue Star Tech", "Austin", queries, raw_responses)
    assert result.website_url == "https://bluestartech.com/"
    assert result.details["website"].score >= 90.0
    assert result.details["website"].score_breakdown is not None
    assert result.details["website"].score_breakdown.matched_all_chars is True

    # Instagram & LinkedIn were not genuinely present -> must return None (no fake links!)
    assert result.instagram_url is None
    assert result.facebook_url is None
    assert result.x_url is None
    assert result.linkedin_url is None
    assert result.details["instagram"].score == 0.0
    assert result.details["linkedin"].score == 0.0


def test_single_api_call_ai_domain_and_homepage_regex_extraction():
    queries = QueryBuilder.build_queries("Scale AI", "San Francisco", mode="single")
    assert len(queries) == 1
    raw_responses = [
        (
            queries[0],
            {
                "organic": [
                    {
                        "title": "Scale AI: Accelerate AI Development",
                        "link": "https://scale.ai/",
                        "snippet": "Headquartered in San Francisco. Follow https://x.com/scale_ai",
                        "position": 1,
                    },
                    {
                        "title": "Scale AI Reviews - Fake Directory",
                        "link": "https://scaleai.com/",
                        "snippet": "Scale AI directory listing in San Francisco.",
                        "position": 5,
                    },
                ]
            },
        )
    ]

    homepage_html = """
    <html>
      <body>
        <footer>
          <a href="https://www.instagram.com/wix/">Built with Wix</a>
          <a href="https://www.instagram.com/scale_ai/">Instagram</a>
          <a href="https://www.linkedin.com/company/scaleai/">LinkedIn</a>
          <a href="https://www.facebook.com/sharer/sharer.php?u=https://scale.ai">Share</a>
        </footer>
      </body>
    </html>
    """

    result = URLExtractor.extract(
        "Scale AI",
        "San Francisco",
        queries,
        raw_responses,
        homepage_html=homepage_html,
        homepage_url="https://scale.ai/",
    )
    assert result.credits_used == 1
    # First Google website (.ai) must beat lower-ranked .com
    assert result.website_url == "https://scale.ai/"
    assert result.x_url == "https://x.com/scale_ai"
    # Noise / sharer links skipped; authentic links on official homepage extracted via regex
    assert result.instagram_url == "https://www.instagram.com/scale_ai/"
    assert result.linkedin_url == "https://www.linkedin.com/company/scaleai/"
    # Facebook page was not present -> remains None
    assert result.facebook_url is None


def test_google_first_ai_website_beats_directory_and_abbreviated_brand():
    queries = QueryBuilder.build_queries("Acme Studio", "Austin", mode="single")
    raw_responses = [
        (
            queries[0],
            {
                "organic": [
                    {
                        "title": "Acme — Design & AI Platform",
                        "link": "https://acme.ai/",
                        "snippet": "Creative platform in Austin.",
                        "position": 1,
                    },
                    {
                        "title": "Acme Studio Company Profile",
                        "link": "https://some-directory.com/company/acme-studio",
                        "snippet": "Acme Studio in Austin, TX.",
                        "position": 4,
                    },
                ]
            },
        )
    ]

    result = URLExtractor.extract("Acme Studio", "Austin", queries, raw_responses)
    assert result.website_url == "https://acme.ai/"


def test_email_option_pinpoints_exact_website_and_extracts_contact_email():
    queries = QueryBuilder.build_queries(
        "Acme Studio", "Austin", email="hello@acme.ai", mode="single"
    )
    assert len(queries) == 1
    assert "acme.ai" in queries[0].query

    raw_responses = [
        (
            queries[0],
            {
                "organic": [
                    {
                        "title": "Acme Studio",
                        "link": "https://acmestudio.com/",
                        "snippet": "Unrelated .com site",
                        "position": 1,
                    },
                    {
                        "title": "Acme — Official AI Studio",
                        "link": "https://acme.ai/",
                        "snippet": "Reach us at hello@acme.ai in Austin.",
                        "position": 3,
                    },
                ]
            },
        )
    ]

    result = URLExtractor.extract(
        "Acme Studio", "Austin", queries, raw_responses, email="hello@acme.ai"
    )
    assert result.website_url == "https://acme.ai/"
    assert result.email_address == "hello@acme.ai"
    assert "hello@acme.ai" in result.emails


def test_demo_mode_search_and_missing_key_error(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    client = SerperSearchClient(api_key=None)

    with pytest.raises(SerperAPIError):
        client.search_company_sync("Stripe", "San Francisco", demo_mode=False)

    demo_res = client.search_company_sync("Stripe", "San Francisco", demo_mode=True)
    assert demo_res.demo_mode is True
    assert demo_res.website_url == "https://www.stripe.com/"
    assert demo_res.instagram_url == "https://www.instagram.com/stripe/"
    assert demo_res.facebook_url == "https://www.facebook.com/stripe/"
    assert demo_res.x_url == "https://x.com/stripe"
    assert demo_res.linkedin_url == "https://www.linkedin.com/company/stripe/"


def test_fastapi_endpoints(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    api = TestClient(app)

    home = api.get("/")
    assert home.status_code == 200
    assert "Manual Form" in home.text

    health = api.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "has_env_api_key": False}

    # Missing API key without demo_mode returns 502 (or 401/400) with clear message
    missing_key_resp = api.post(
        "/api/search",
        json={"company_name": "Stripe", "city": "San Francisco", "demo_mode": False},
    )
    assert missing_key_resp.status_code == 502
    assert "SERPER_API_KEY" in missing_key_resp.json()["detail"]

    # Demo mode succeeds
    demo_resp = api.post(
        "/api/search",
        json={
            "company_name": "Northstar Bakery",
            "city": "Seattle",
            "mode": "fast",
            "demo_mode": True,
        },
    )
    assert demo_resp.status_code == 200
    payload = demo_resp.json()
    assert payload["website_url"] == "https://www.northstarbakery.com/"
    assert payload["instagram_url"] == "https://www.instagram.com/northstarbakery/"
    assert payload["facebook_url"] == "https://www.facebook.com/northstarbakery/"
    assert payload["x_url"] == "https://x.com/northstarbakery"
    assert payload["linkedin_url"] == "https://www.linkedin.com/company/northstarbakery/"
    assert len(payload["queries_executed"]) == 2
