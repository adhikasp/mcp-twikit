import os
import unittest
from unittest.mock import patch

from mcp_twikit import getxapi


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


class GetxapiSearchTests(unittest.TestCase):
    def test_search_tweets_maps_query_and_bearer_auth(self):
        session = FakeSession(
            FakeResponse(
                {
                    "tweets": [
                        {
                            "id": "123",
                            "text": "GetXAPI launch examples",
                            "createdAt": "2026-05-24T12:00:00Z",
                            "author": {"username": "getxapi"},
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
            {"GETXAPI_API_KEY": " test-key ", "GETXAPI_BASE_URL": " https://example.test "},
            clear=True,
        ):
            markdown = getxapi.search_tweets("GetXAPI", "Latest", 5, session=session)

        self.assertEqual(session.calls[0][0], "https://example.test/twitter/tweet/advanced_search")
        self.assertEqual(
            session.calls[0][1]["params"],
            {"q": "GetXAPI", "queryType": "Latest", "limit": 5},
        )
        self.assertEqual(
            session.calls[0][1]["headers"],
            {"Authorization": "Bearer test-key", "Accept": "application/json"},
        )
        self.assertIn("### @getxapi", markdown)
        self.assertIn("GetXAPI launch examples", markdown)
        self.assertIn("Likes: 9 | Retweets: 3 | Replies: 2 | Quotes: 1", markdown)

    def test_search_tweets_accepts_nested_results(self):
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
                "GETXAPI_API_KEY": "bearer-token",
                "GETXAPI_BASE_URL": "https://example.test/proxy",
            },
            clear=True,
        ):
            markdown = getxapi.search_tweets("social listening", "Top", 10, session=session)

        self.assertEqual(
            session.calls[0][0],
            "https://example.test/proxy/twitter/tweet/advanced_search",
        )
        self.assertEqual(
            session.calls[0][1]["headers"],
            {"Authorization": "Bearer bearer-token", "Accept": "application/json"},
        )
        self.assertIn("### @builder", markdown)
        self.assertIn("https://x.com/builder/status/456", markdown)

    def test_missing_key_raises_clear_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "GETXAPI_API_KEY"):
                getxapi.search_tweets("GetXAPI", "Top", 10, session=FakeSession(None))

    def test_whitespace_only_key_is_missing(self):
        with patch.dict(os.environ, {"GETXAPI_API_KEY": "   "}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "GETXAPI_API_KEY"):
                getxapi.search_tweets("GetXAPI", "Top", 10, session=FakeSession(None))


if __name__ == "__main__":
    unittest.main()
