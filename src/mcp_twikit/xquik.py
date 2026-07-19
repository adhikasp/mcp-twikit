import os
from typing import Any, Dict, List, Optional

import requests

DEFAULT_BASE_URL = "https://xquik.com"
SEARCH_PATH = "/api/v1/x/tweets/search"
TIMEOUT_SECONDS = 30


def api_key() -> str:
    return os.getenv("XQUIK_API_KEY", "").strip()


def base_url() -> str:
    return (os.getenv("XQUIK_BASE_URL", "").strip() or DEFAULT_BASE_URL).rstrip("/")


def build_headers(key: str) -> Dict[str, str]:
    if key.startswith("xq_"):
        return {"x-api-key": key, "Accept": "application/json"}
    return {"Authorization": "Bearer {}".format(key), "Accept": "application/json"}


def normalize_sort(sort_by: str) -> str:
    return "Latest" if sort_by.lower() == "latest" else "Top"


def normalize_count(count: int) -> int:
    return max(1, min(count, 200))


def search_tweets(
    query: str,
    sort_by: str,
    count: int,
    session: Any = requests,
) -> str:
    key = api_key()
    if not key:
        raise RuntimeError("XQUIK_API_KEY is required for Xquik search.")

    response = session.get(
        "{}{}".format(base_url(), SEARCH_PATH),
        params={
            "q": query,
            "queryType": normalize_sort(sort_by),
            "limit": normalize_count(count),
        },
        headers=build_headers(key),
        timeout=TIMEOUT_SECONDS,
    )
    if not response.ok:
        raise RuntimeError(
            "Xquik search failed with status {}: {}".format(
                response.status_code,
                response.text[:240],
            )
        )

    return tweets_to_markdown(extract_tweets(response.json()))


def extract_tweets(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [tweet for tweet in payload if isinstance(tweet, dict)]
    if not isinstance(payload, dict):
        return []

    for key in ("tweets", "items", "results", "data"):
        value = payload.get(key)
        if isinstance(value, list):
            return [tweet for tweet in value if isinstance(tweet, dict)]
        nested = extract_tweets(value)
        if nested:
            return nested

    return []


def tweets_to_markdown(tweets: List[Dict[str, Any]]) -> str:
    if not tweets:
        return "No tweets found."

    result = []
    for tweet in tweets:
        username = clean_username(first_string(tweet, "username", "authorUsername"))
        author = first_dict(tweet, "author", "user")
        if username == "unknown" and author:
            username = clean_username(first_string(author, "username", "screen_name"))

        created_at = first_string(tweet, "createdAt", "created_at")
        text = first_string(tweet, "text", "full_text", "content")
        tweet_id = first_string(tweet, "id", "id_str", "tweetId", "tweet_id")

        result.append("### @{}".format(username))
        if created_at:
            result.append("**{}**".format(created_at))
        if text:
            result.append(text)
        result.append(
            "Likes: {} | Retweets: {} | Replies: {} | Quotes: {}".format(
                first_number(tweet, "likes", "like_count", "likeCount"),
                first_number(tweet, "retweets", "retweet_count", "retweetCount"),
                first_number(tweet, "replies", "reply_count", "replyCount"),
                first_number(tweet, "quotes", "quote_count", "quoteCount"),
            )
        )
        if tweet_id and username != "unknown":
            result.append("https://x.com/{}/status/{}".format(username, tweet_id))
        result.append("---")

    return "\n".join(result)


def first_dict(value: Dict[str, Any], *keys: str) -> Optional[Dict[str, Any]]:
    for key in keys:
        nested = value.get(key)
        if isinstance(nested, dict):
            return nested
    return None


def first_string(value: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        item = value.get(key)
        if isinstance(item, str):
            return item
        if isinstance(item, (int, float)):
            return str(item)
    return ""


def first_number(value: Dict[str, Any], *keys: str) -> int:
    metrics = first_dict(value, "public_metrics", "metrics") or {}
    for source in (value, metrics):
        for key in keys:
            item = source.get(key)
            if isinstance(item, (int, float)):
                return int(item)
    return 0


def clean_username(username: str) -> str:
    return username.lstrip("@") or "unknown"
