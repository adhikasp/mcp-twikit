import asyncio
import os
import unittest
from threading import Event
from unittest.mock import patch

from mcp_twikit import twitter


class XquikRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_xquik_search_does_not_block_event_loop(self):
        event_loop_progressed = False
        search_started = Event()
        release_search = Event()

        def slow_search(_query, _sort_by, _count):
            search_started.set()
            release_search.wait(timeout=1)
            return "search complete"

        async def mark_event_loop_progress():
            nonlocal event_loop_progressed
            while not search_started.is_set():
                await asyncio.sleep(0)
            event_loop_progressed = True
            release_search.set()

        with (
            patch.dict(
                os.environ,
                {"TWITTER_SEARCH_BACKEND": "xquik"},
                clear=False,
            ),
            patch.object(twitter.xquik, "search_tweets", side_effect=slow_search),
        ):
            progress_task = asyncio.create_task(mark_event_loop_progress())
            result = await twitter.search_twitter("query", "Latest", 10)

        progressed_during_search = event_loop_progressed
        await progress_task
        self.assertTrue(progressed_during_search)
        self.assertEqual(result, "search complete")


if __name__ == "__main__":
    unittest.main()
