import os
import unittest
from unittest.mock import patch

from mcp_twikit import xquik


class FakeResponse:
    def __init__(self, payload, ok=True, status_code=200, text=""):
        self._payload = payload
        self.ok = ok
        self.status_code = status_code
        self.text = text

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class XquikSearchTests(unittest.TestCase):
    def test_search_tweets_maps_query_and_x_api_key_auth(self):
        session = FakeSession(
            FakeResponse(
                {
                    "tweets": [
                        {
                            "id": "123",
                            "text": "Xquik Agent launch examples",
                            "createdAt": "2026-05-24T12:00:00Z",
                            "author": {"username": "xquik"},
                            "likeCount": 9,
                            "retweetCount": 3,
                            "replyCount": 2,
                            "quoteCount": 1,
                        }
                    ]
                }
            )
        )

        with patch.dict(
            os.environ,
            {"XQUIK_API_KEY": " xq_test ", "XQUIK_BASE_URL": " https://xquik.test "},
            clear=True,
        ):
            markdown = xquik.search_tweets("Xquik Agent", "Latest", 5, session=session)

        self.assertEqual(
            session.calls[0][0], "https://xquik.test/api/v1/x/tweets/search"
        )
        self.assertEqual(
            session.calls[0][1]["params"],
            {"q": "Xquik Agent", "queryType": "Latest", "limit": 5},
        )
        self.assertEqual(
            session.calls[0][1]["headers"],
            {"x-api-key": "xq_test", "Accept": "application/json"},
        )
        self.assertIn("### @xquik", markdown)
        self.assertIn("Xquik Agent launch examples", markdown)
        self.assertIn("Likes: 9 | Retweets: 3 | Replies: 2 | Quotes: 1", markdown)

    def test_search_tweets_accepts_bearer_auth_and_nested_results(self):
        session = FakeSession(
            FakeResponse(
                {
                    "data": {
                        "results": [
                            {
                                "tweetId": "456",
                                "content": "Social listening workflow",
                                "authorUsername": "@builder",
                                "metrics": {"likes": 4, "retweets": 1},
                            }
                        ]
                    }
                }
            )
        )

        with patch.dict(
            os.environ,
            {
                "XQUIK_API_KEY": "bearer-token",
                "XQUIK_BASE_URL": "https://xquik.test/proxy",
            },
            clear=True,
        ):
            markdown = xquik.search_tweets(
                "social listening", "Top", 10, session=session
            )

        self.assertEqual(
            session.calls[0][0],
            "https://xquik.test/proxy/api/v1/x/tweets/search",
        )
        self.assertEqual(
            session.calls[0][1]["headers"],
            {"Authorization": "Bearer bearer-token", "Accept": "application/json"},
        )
        self.assertIn("### @builder", markdown)
        self.assertIn("https://x.com/builder/status/456", markdown)

    def test_search_tweets_clamps_count_to_api_bounds(self):
        session = FakeSession(FakeResponse({"tweets": []}))

        with patch.dict(os.environ, {"XQUIK_API_KEY": "xq_test"}, clear=True):
            xquik.search_tweets("minimum", "Latest", 0, session=session)
            xquik.search_tweets("maximum", "Latest", 500, session=session)

        self.assertEqual(
            [call[1]["params"]["limit"] for call in session.calls],
            [1, 200],
        )

    def test_missing_key_raises_clear_error(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(RuntimeError, "XQUIK_API_KEY"),
        ):
            xquik.search_tweets("Xquik Agent", "Top", 10, session=FakeSession(None))

    def test_whitespace_only_key_is_missing(self):
        with (
            patch.dict(os.environ, {"XQUIK_API_KEY": "   "}, clear=True),
            self.assertRaisesRegex(RuntimeError, "XQUIK_API_KEY"),
        ):
            xquik.search_tweets("Xquik Agent", "Top", 10, session=FakeSession(None))


if __name__ == "__main__":
    unittest.main()
