from fastmcp import FastMCP, Context
import twikit
import os
from pathlib import Path
import logging
from typing import Optional, List
import time
from datetime import datetime

# Create an MCP server
mcp = FastMCP("mcp-twikit")
logger = logging.getLogger(__name__)
httpx_logger = logging.getLogger("httpx")
httpx_logger.setLevel(logging.WARNING)

USERNAME = os.getenv('TWITTER_USERNAME')
EMAIL = os.getenv('TWITTER_EMAIL')
PASSWORD = os.getenv('TWITTER_PASSWORD')
USER_AGENT = os.getenv('USER_AGENT')
COOKIES_PATH = Path.home() / '.mcp-twikit' / 'cookies.json'

# Rate limit tracking
RATE_LIMITS = {}
RATE_LIMIT_WINDOW = 15 * 60  # 15 minutes in seconds

async def get_twitter_client() -> twikit.Client:
    """Initialize and return an authenticated Twitter client."""
    client = twikit.Client('en-US', user_agent=USER_AGENT)

    if COOKIES_PATH.exists():
        client.load_cookies(COOKIES_PATH)
    else:
        try:
            await client.login(
                auth_info_1=USERNAME,
                auth_info_2=EMAIL,
                password=PASSWORD
            )
        except Exception as e:
            logger.error(f"Failed to login: {e}")
            raise
        COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
        client.save_cookies(COOKIES_PATH)

    return client

def check_rate_limit(endpoint: str) -> bool:
    """Check if we're within rate limits for a given endpoint."""
    now = time.time()
    if endpoint not in RATE_LIMITS:
        RATE_LIMITS[endpoint] = []

    # Remove old timestamps
    RATE_LIMITS[endpoint] = [t for t in RATE_LIMITS[endpoint] if now - t < RATE_LIMIT_WINDOW]

    # Check limits based on endpoint
    if endpoint == 'tweet':
        return len(RATE_LIMITS[endpoint]) < 300  # 300 tweets per 15 minutes
    elif endpoint == 'dm':
        return len(RATE_LIMITS[endpoint]) < 1000  # 1000 DMs per 15 minutes
    return True

# Existing search and read tools
@mcp.tool()
async def search_twitter(query: str, sort_by: str = 'Top', count: int = 10, ctx: Context = None) -> str:
    """Search twitter with a query. Sort by 'Top' or 'Latest'"""
    try:
        client = await get_twitter_client()
        tweets = await client.search_tweet(query, product=sort_by, count=count)
        return convert_tweets_to_markdown(tweets)
    except Exception as e:
        logger.error(f"Failed to search tweets: {e}")
        return f"Failed to search tweets: {e}"

@mcp.tool()
async def get_user_tweets(username: str, tweet_type: str = 'Tweets', count: int = 10, ctx: Context = None) -> str:
    """Get tweets from a specific user's timeline."""
    try:
        client = await get_twitter_client()
        username = username.lstrip('@')
        user = await client.get_user_by_screen_name(username)
        if not user:
            return f"Could not find user {username}"

        tweets = await client.get_user_tweets(
            user_id=user.id,
            tweet_type=tweet_type,
            count=count
        )
        return convert_tweets_to_markdown(tweets)
    except Exception as e:
        logger.error(f"Failed to get user tweets: {e}")
        return f"Failed to get user tweets: {e}"

@mcp.tool()
async def get_timeline(count: int = 20) -> str:
    """Get tweets from your home timeline (For You)."""
    try:
        client = await get_twitter_client()
        tweets = await client.get_timeline(count=count)
        return convert_tweets_to_markdown(tweets)
    except Exception as e:
        logger.error(f"Failed to get timeline: {e}")
        return f"Failed to get timeline: {e}"

@mcp.tool()
async def get_latest_timeline(count: int = 20) -> str:
    """Get tweets from your home timeline (Following)."""
    try:
        client = await get_twitter_client()
        tweets = await client.get_latest_timeline(count=count)
        return convert_tweets_to_markdown(tweets)
    except Exception as e:
        logger.error(f"Failed to get latest timeline: {e}")
        return f"Failed to get latest timeline: {e}"

# New write tools
@mcp.tool()
async def post_tweet(
    text: str,
    media_paths: Optional[List[str]] = None,
    reply_to: Optional[str] = None,
    tags: Optional[List[str]] = None
) -> str:
    """Post a tweet with optional media, reply, and tags."""
    try:
        if not check_rate_limit('tweet'):
            return "Rate limit exceeded for tweets. Please wait before posting again."

        client = await get_twitter_client()

        # Handle tags by converting to mentions
        if tags:
            mentions = ' '.join(f"@{tag.lstrip('@')}" for tag in tags)
            text = f"""{text}
{mentions}"""

        # Upload media if provided
        media_ids = []
        if media_paths:
            for path in media_paths:
                media_id = await client.upload_media(path, wait_for_completion=True)
                media_ids.append(media_id)

        # Create the tweet
        tweet = await client.create_tweet(
            text=text,
            media_ids=media_ids if media_ids else None,
            reply_to=reply_to
        )
        RATE_LIMITS.setdefault('tweet', []).append(time.time())
        return f"Successfully posted tweet: {tweet.id}"
    except Exception as e:
        logger.error(f"Failed to post tweet: {e}")
        return f"Failed to post tweet: {e}"

@mcp.tool()
async def delete_tweet(tweet_id: str) -> str:
    """Delete a tweet by its ID."""
    try:
        client = await get_twitter_client()
        await client.delete_tweet(tweet_id)
        return f"Successfully deleted tweet {tweet_id}"
    except Exception as e:
        logger.error(f"Failed to delete tweet: {e}")
        return f"Failed to delete tweet: {e}"

@mcp.tool()
async def send_dm(user_id: str, message: str, media_path: Optional[str] = None) -> str:
    """Send a direct message to a user."""
    try:
        if not check_rate_limit('dm'):
            return "Rate limit exceeded for DMs. Please wait before sending again."

        client = await get_twitter_client()

        media_id = None
        if media_path:
            media_id = await client.upload_media(media_path, wait_for_completion=True)

        await client.send_dm(
            user_id=user_id,
            text=message,
            media_id=media_id
        )
        RATE_LIMITS.setdefault('dm', []).append(time.time())
        return f"Successfully sent DM to user {user_id}"
    except Exception as e:
        logger.error(f"Failed to send DM: {e}")
        return f"Failed to send DM: {e}"

@mcp.tool()
async def delete_dm(message_id: str) -> str:
    """Delete a direct message by its ID."""
    try:
        client = await get_twitter_client()
        await client.delete_dm(message_id)
        return f"Successfully deleted DM {message_id}"
    except Exception as e:
        logger.error(f"Failed to delete DM: {e}")
        return f"Failed to delete DM: {e}"

def _build_inbox_params(cursor: Optional[str] = None, filter: Optional[str] = None) -> dict:
    """Build params for the DM inbox endpoint."""
    params = {
        'include_profile_interstitial_type': '1',
        'include_blocking': '1',
        'include_blocked_by': '1',
        'include_followed_by': '1',
        'include_want_retweets': '1',
        'include_mute_edge': '1',
        'include_can_dm': '1',
        'include_can_media_tag': '1',
        'include_ext_is_blue_verified': '1',
        'include_ext_verified_type': '1',
        'include_ext_profile_image_shape': '1',
        'skip_status': '1',
        'dm_secret_conversations_enabled': 'false',
        'krs_registration_enabled': 'true',
        'cards_platform': 'Web-12',
        'include_cards': '1',
        'include_ext_alt_text': 'true',
        'include_ext_limited_action_results': 'true',
        'include_quote_count': 'true',
        'include_reply_count': '1',
        'tweet_mode': 'extended',
        'include_ext_views': 'true',
        'dm_users': 'false',
        'include_groups': 'true',
        'include_inbox_timelines': 'true',
        'include_ext_media_color': 'true',
        'supports_reactions': 'true',
        'include_ext_edit_control': 'true',
        'include_ext_business_affiliations_label': 'true',
        'ext': 'mediaColor,altText,mediaStats,highlightedLabel,voiceInfo,birdwatchPivot,superFollowMetadata,unmentionInfo,editControl',
        'include_conversation_info': 'true',
    }
    if cursor:
        params['cursor'] = cursor
    if filter:
        params['filter'] = filter
    return params


async def _fetch_fresh_messages(client, conv_id: str, users: dict) -> list:
    """Fetch fresh messages for a conversation via DM_CONVERSATION endpoint."""
    try:
        from twikit.client.v11 import Endpoint
        params = {
            'include_profile_interstitial_type': '1',
            'include_blocking': '1',
            'include_blocked_by': '1',
            'include_followed_by': '1',
            'include_want_retweets': '1',
            'include_mute_edge': '1',
            'include_can_dm': '1',
            'include_can_media_tag': '1',
            'include_ext_is_blue_verified': '1',
            'include_ext_verified_type': '1',
            'include_ext_profile_image_shape': '1',
            'skip_status': '1',
            'include_conversation_info': 'true',
            'include_cards': '1',
            'include_ext_alt_text': 'true',
            'tweet_mode': 'extended',
            'ext': 'mediaColor,altText,mediaStats,highlightedLabel,voiceInfo,birdwatchPivot,superFollowMetadata,unmentionInfo,editControl',
        }
        url = Endpoint.DM_CONVERSATION.format(conv_id)
        response, _ = await client.v11.base.get(
            url,
            params=params,
            headers=client.v11.base._base_headers
        )
        conv_state = response.get('conversation_timeline', {})
        entries = conv_state.get('entries', [])
        # Also merge any new user info
        new_users = conv_state.get('users', {})
        users.update(new_users)

        messages = []
        for entry in entries:
            msg_data = entry.get('message', {}).get('message_data', {})
            if msg_data:
                messages.append({
                    'id': entry['message'].get('id', ''),
                    'time': msg_data.get('time', ''),
                    'text': msg_data.get('text', ''),
                    'sender_id': msg_data.get('sender_id', ''),
                })
        return messages
    except Exception as e:
        logger.warning(f"Failed to fetch fresh messages for {conv_id}: {e}")
        return []


async def _parse_inbox_response(response: dict, my_user_id: str, title: str, client=None) -> str:
    """Parse a DM inbox response into readable markdown.

    If client is provided, fetches fresh messages for conversations where
    the inbox snapshot has stale/missing entries.
    """
    state = response.get('inbox_initial_state', response)
    conversations = state.get('conversations', {})
    users = state.get('users', {})
    entries = state.get('entries', [])
    next_cursor = state.get('cursor', None)

    # Build a map of conversation_id -> messages from inbox entries
    conv_messages: dict = {}
    for entry in entries:
        msg_data = entry.get('message', {}).get('message_data', {})
        conv_id = entry.get('message', {}).get('conversation_id', '')
        if msg_data and conv_id:
            conv_messages.setdefault(conv_id, []).append({
                'id': entry['message'].get('id', ''),
                'time': msg_data.get('time', ''),
                'text': msg_data.get('text', ''),
                'sender_id': msg_data.get('sender_id', ''),
            })

    # Detect stale conversations and fetch fresh messages
    if client:
        stale_conv_ids = []
        for conv_id, conv_data in conversations.items():
            sort_ts = conv_data.get('sort_timestamp')
            msgs = conv_messages.get(conv_id, [])
            if not msgs:
                # No entries at all for this conversation
                stale_conv_ids.append(conv_id)
            elif sort_ts:
                # Compare sort_timestamp with latest entry timestamp
                latest_entry_ts = max(m.get('time', '0') for m in msgs)
                try:
                    if int(sort_ts) > int(latest_entry_ts):
                        stale_conv_ids.append(conv_id)
                except (ValueError, TypeError):
                    pass

        # Fetch fresh messages for stale conversations (batch of 5 to avoid rate limits)
        import asyncio
        for i in range(0, len(stale_conv_ids), 5):
            batch = stale_conv_ids[i:i+5]
            tasks = [_fetch_fresh_messages(client, cid, users) for cid in batch]
            results = await asyncio.gather(*tasks)
            for cid, fresh_msgs in zip(batch, results):
                if fresh_msgs:
                    conv_messages[cid] = fresh_msgs

    result = [f"# {title} (Your user ID: {my_user_id})\n"]

    for conv_id, conv_data in conversations.items():
        participants = conv_data.get('participants', [])
        participant_names = []
        for p in participants:
            uid = p.get('user_id', '')
            if uid == my_user_id:
                continue
            user_info = users.get(uid, {})
            name = user_info.get('name', 'Unknown')
            screen_name = user_info.get('screen_name', uid)
            participant_names.append(f"@{screen_name} ({name})")

        status = conv_data.get('status', 'unknown')
        read_state = '🔴 UNREAD' if status == 'HAS_MORE' or conv_data.get('notifications_disabled') is False else '✅ Read'

        result.append(f"## {'  '.join(participant_names) or 'Unknown'}")
        result.append(f"**Conversation ID:** `{conv_id}`")
        result.append(f"**Status:** {read_state}")

        msgs = conv_messages.get(conv_id, [])
        msgs.sort(key=lambda m: m.get('time', ''), reverse=True)
        for msg in msgs[:3]:
            sender_info = users.get(msg['sender_id'], {})
            sender_name = sender_info.get('screen_name', msg['sender_id'])
            timestamp = msg.get('time', 'unknown')
            try:
                ts = datetime.fromtimestamp(int(timestamp) / 1000).strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError):
                ts = timestamp
            result.append(f"- **@{sender_name}** ({ts}): {msg['text']}")

        result.append("---")

    if next_cursor:
        result.append(f"\n**Next cursor:** `{next_cursor}` (pass for more)")

    return "\n".join(result) if result else "No conversations found."


@mcp.tool()
async def get_dm_inbox(cursor: Optional[str] = None) -> str:
    """Get your DM inbox — lists all conversations with their latest messages.

    Returns conversations sorted by most recent activity, including:
    - Conversation ID and participant info
    - Latest message text and timestamp
    - Whether the conversation has unread messages

    Use the returned cursor for pagination to load older conversations.
    Note: This only shows the trusted inbox (people you follow/have interacted with).
    Use get_dm_message_requests() for DMs from new/unknown people.
    """
    try:
        client = await get_twitter_client()
        from twikit.client.v11 import Endpoint
        params = _build_inbox_params(cursor=cursor)
        response, _ = await client.v11.base.get(
            Endpoint.DM_INBOX,
            params=params,
            headers=client.v11.base._base_headers
        )
        my_user_id = await client.user_id()
        return await _parse_inbox_response(response, my_user_id, "DM Inbox", client=client)
    except Exception as e:
        logger.error(f"Failed to get DM inbox: {e}")
        return f"Failed to get DM inbox: {e}"


@mcp.tool()
async def get_dm_message_requests(cursor: Optional[str] = None) -> str:
    """Get DM message requests — DMs from people you don't follow (new/unknown senders).

    Twitter separates DMs into two inboxes:
    - Trusted inbox (get_dm_inbox): people you follow or have interacted with
    - Message requests (this tool): DMs from strangers / new contacts

    Use this to see new DMs that haven't appeared in your main inbox.
    """
    try:
        client = await get_twitter_client()
        from twikit.client.v11 import Endpoint
        params = _build_inbox_params(cursor=cursor, filter='low_quality')
        response, _ = await client.v11.base.get(
            Endpoint.DM_INBOX,
            params=params,
            headers=client.v11.base._base_headers
        )
        my_user_id = await client.user_id()
        return await _parse_inbox_response(response, my_user_id, "DM Message Requests", client=client)
    except Exception as e:
        logger.error(f"Failed to get DM message requests: {e}")
        return f"Failed to get DM message requests: {e}"

@mcp.tool()
async def get_dm_conversation(username: str, count: int = 20) -> str:
    """Get DM conversation history with a specific user.

    Parameters:
        username: Twitter username (with or without @)
        count: Maximum number of messages to retrieve (default 20)
    """
    try:
        client = await get_twitter_client()
        username = username.lstrip('@')
        user = await client.get_user_by_screen_name(username)
        if not user:
            return f"Could not find user @{username}"

        messages = await client.get_dm_history(user.id)

        result = []
        result.append(f"# DM Conversation with @{username} (ID: {user.id})\n")

        msg_count = 0
        for msg in messages:
            if msg_count >= count:
                break
            sender = 'You' if msg.sender_id == str(await client.user_id()) else f'@{username}'
            try:
                ts = datetime.fromtimestamp(int(msg.time) / 1000).strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError):
                ts = msg.time
            result.append(f"**{sender}** ({ts}): {msg.text}")
            if msg.attachment:
                result.append(f"  📎 Attachment: {msg.attachment}")
            msg_count += 1

        if not result[1:]:
            result.append("No messages found in this conversation.")

        return "\n".join(result)
    except Exception as e:
        logger.error(f"Failed to get DM conversation: {e}")
        return f"Failed to get DM conversation: {e}"

def convert_tweets_to_markdown(tweets) -> str:
    """Convert a list of tweets to markdown format."""
    result = []
    for tweet in tweets:
        result.append(f"### @{tweet.user.screen_name}")
        result.append(f"**{tweet.created_at}**")
        result.append(tweet.text)
        if tweet.media:
            for media in tweet.media:
                result.append(f"![media]({media.url})")
        result.append("---")
    return "\n".join(result)
