import os
import sys
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, List, Optional, Dict
import discord
from discord.ext import commands
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse

def _configure_windows_stdout_encoding(skip_encoding_change: bool = False):
    """
    Configure stdout/stderr encoding for Windows.
    Set skip_encoding_change=True in test setup to avoid I/O conflicts.
    """
    if sys.platform == "win32" and not skip_encoding_change:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# Only configure encoding if not in test mode
if not os.getenv("PYTEST_CURRENT_TEST"):
    _configure_windows_stdout_encoding()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("discord-mcp-server")

# Discord bot setup
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
if not DISCORD_TOKEN and not os.getenv("PYTEST_CURRENT_TEST"):  # Allow import during tests
    raise ValueError("DISCORD_TOKEN environment variable is required")

# Initialize Discord bot with necessary intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

# Initialize FastMCP server with custom host and port
mcp_host = os.getenv("FASTMCP_HOST", "127.0.0.1")
mcp_port = int(os.getenv("FASTMCP_PORT", "8000"))
mcp = FastMCP(
    "discord-mcp-server",
    host=mcp_host,
    port=mcp_port
)

# Store Discord client reference
discord_client = None

# Store pending event responses
event_response_queue: asyncio.Queue = asyncio.Queue()

# Health check endpoint handler
async def health_check_handler(request):
    """Health check endpoint that returns bot status and readiness."""
    if not discord_client:
        return JSONResponse(
            content={
                "status": "starting",
                "bot_ready": False,
                "message": "Discord client is initializing"
            },
            status_code=503
        )
    
    if not discord_client.is_ready():
        return JSONResponse(
            content={
                "status": "connecting",
                "bot_ready": False,
                "message": "Discord client is connecting to gateway"
            },
            status_code=503
        )
    
    # Bot is ready and connected
    return JSONResponse(
        content={
            "status": "healthy",
            "bot_ready": True,
            "bot_user": str(discord_client.user),
            "bot_id": str(discord_client.user.id),
            "guild_count": len(discord_client.guilds),
            "latency_ms": round(discord_client.latency * 1000, 2)
        },
        status_code=200
    )

@bot.event
async def on_ready():
    global discord_client
    discord_client = bot
    logger.info(f"Logged in as {bot.user.name} (ID: {bot.user.id})")

@bot.event
async def on_message(message: discord.Message):
    """Handle incoming messages - detect @mentions and DMs."""
    # Ignore messages from the bot itself
    if message.author == bot.user:
        return
    
    # Check if bot was mentioned or it's a DM
    is_mention = bot.user in message.mentions
    is_dm = isinstance(message.channel, discord.DMChannel)
    
    if is_mention or is_dm:
        logger.info(f"Bot triggered by {'mention' if is_mention else 'DM'} from {message.author}: {message.content}")
        
        # Queue the event for MCP tool processing
        event_data = {
            "type": "mention" if is_mention else "dm",
            "channel_id": str(message.channel.id),
            "message_id": str(message.id),
            "author_id": str(message.author.id),
            "author_name": str(message.author),
            "content": message.content,
            "timestamp": message.created_at.isoformat()
        }
        await event_response_queue.put(event_data)
        
        # Send acknowledgment reaction
        try:
            await message.add_reaction("👀")
        except Exception as e:
            logger.error(f"Failed to add reaction: {e}")
    
    # Process commands
    await bot.process_commands(message)

# Tool definitions using FastMCP decorators

@mcp.tool()
async def discord_get_server_info(server_id: str) -> str:
    """Get detailed information about a Discord server. Use this to understand the server's context, owner, and configuration.
    
    Args:
        server_id: Discord server (guild) ID
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    guild = await discord_client.fetch_guild(int(server_id))
    info = {
        "name": guild.name,
        "id": str(guild.id),
        "owner_id": str(guild.owner_id),
        "member_count": guild.member_count,
        "created_at": guild.created_at.isoformat(),
        "description": guild.description,
        "premium_tier": guild.premium_tier,
        "explicit_content_filter": str(guild.explicit_content_filter)
    }
    return "Server Information:\n" + "\n".join(f"{k}: {v}" for k, v in info.items())

@mcp.tool()
async def discord_get_channels(server_id: str) -> str:
    """List all channels in a Discord server. Use this to map out the server structure and find relevant channels for engagement.
    
    Args:
        server_id: Discord server (guild) ID
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    try:
        guild = discord_client.get_guild(int(server_id))
        if guild:
            channel_list = []
            for channel in guild.channels:
                channel_list.append(f"#{channel.name} (ID: {channel.id}) - {channel.type}")
            return f"Channels in {guild.name}:\n" + "\n".join(channel_list)
        else:
            return "Guild not found"
    except Exception as e:
        return f"Error: {str(e)}"

@mcp.tool()
async def discord_get_channel_activity(server_id: str, include_threads: bool = False) -> str:
    """Scan all channels to find the most recent conversations and activity. Use this tool FIRST to decide where to engage or to get a summary of what is happening in the server.
    
    Args:
        server_id: Discord server (guild) ID
        include_threads: If True, also include last message from active threads (default False)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    try:
        guild = discord_client.get_guild(int(server_id))
        if not guild:
            return "Guild not found"
        
        activity_list = []
        
        # Process text channels
        for channel in guild.text_channels:
            try:
                # Fetch last message
                last_message = None
                async for message in channel.history(limit=1):
                    last_message = message
                    break
                
                if last_message:
                    # Calculate time since last message
                    time_ago = datetime.utcnow() - last_message.created_at.replace(tzinfo=None)
                    
                    if time_ago.days > 0:
                        time_str = f"{time_ago.days}d ago"
                    elif time_ago.seconds >= 3600:
                        time_str = f"{time_ago.seconds // 3600}h ago"
                    elif time_ago.seconds >= 60:
                        time_str = f"{time_ago.seconds // 60}m ago"
                    else:
                        time_str = f"{time_ago.seconds}s ago"
                    
                    preview = last_message.content
                    activity_list.append({
                        "channel_id": str(channel.id),
                        "channel_name": channel.name,
                        "channel_type": "text",
                        "last_message_id": str(last_message.id),
                        "last_author": str(last_message.author),
                        "last_content": preview,
                        "timestamp": last_message.created_at.isoformat(),
                        "time_ago": time_str
                    })
                else:
                    activity_list.append({
                        "channel_id": str(channel.id),
                        "channel_name": channel.name,
                        "channel_type": "text",
                        "last_message_id": None,
                        "last_author": None,
                        "last_content": "[No messages]",
                        "timestamp": None,
                        "time_ago": "Never"
                    })
            except discord.Forbidden:
                # Skip channels we don't have permission to read
                continue
            except Exception as e:
                logger.warning(f"Error fetching last message from #{channel.name}: {e}")
                continue
        
        # Process active threads if requested
        if include_threads:
            for thread in guild.threads:
                try:
                    last_message = None
                    async for message in thread.history(limit=1):
                        last_message = message
                        break
                    
                    if last_message:
                        time_ago = datetime.utcnow() - last_message.created_at.replace(tzinfo=None)
                        
                        if time_ago.days > 0:
                            time_str = f"{time_ago.days}d ago"
                        elif time_ago.seconds >= 3600:
                            time_str = f"{time_ago.seconds // 3600}h ago"
                        elif time_ago.seconds >= 60:
                            time_str = f"{time_ago.seconds // 60}m ago"
                        else:
                            time_str = f"{time_ago.seconds}s ago"
                        
                        preview = last_message.content
                        activity_list.append({
                            "channel_id": str(thread.id),
                            "channel_name": thread.name,
                            "channel_type": "thread",
                            "last_message_id": str(last_message.id),
                            "last_author": str(last_message.author),
                            "last_content": preview,
                            "timestamp": last_message.created_at.isoformat(),
                            "time_ago": time_str
                        })
                except:
                    continue
        
        # Sort by most recent activity
        activity_list.sort(key=lambda x: x["timestamp"] if x["timestamp"] else "", reverse=True)
        
        if not activity_list:
            return "No accessible channels found"
        
        # Format output
        result = f"Channel Activity for {guild.name} ({len(activity_list)} channels):\n\n"
        for item in activity_list:
            result += f"{'🧵' if item['channel_type'] == 'thread' else '#'}{item['channel_name']} (ID: {item['channel_id']})\n"
            if item['last_message_id']:
                result += f"  └─ {item['time_ago']}: {item['last_author']}: {item['last_content']}\n"
            else:
                result += f"  └─ {item['time_ago']}\n"
        
        return result
        
    except Exception as e:
        return f"Error: {str(e)}"

@mcp.tool()
async def discord_list_members(server_id: str, limit: int = 100) -> str:
    """List members in a server. Use this to find users, check roles, or get a sense of the community size.
    
    Args:
        server_id: Discord server (guild) ID
        limit: Maximum number of members to fetch (1-1000, default 100)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    guild = await discord_client.fetch_guild(int(server_id))
    limit = min(int(limit), 1000)
    
    members = []
    async for member in guild.fetch_members(limit=limit):
        members.append({
            "id": str(member.id),
            "name": member.name,
            "nick": member.nick,
            "joined_at": member.joined_at.isoformat() if member.joined_at else None,
            "roles": [str(role.id) for role in member.roles[1:]]
        })
    
    return f"Server Members ({len(members)}):\n" + "\n".join(
        f"{m['name']} (ID: {m['id']}, Roles: {', '.join(m['roles'])})" for m in members
    )

@mcp.tool()
async def discord_add_role(server_id: str, user_id: str, role_id: str) -> str:
    """Add a role to a user. Use this to grant permissions or status to a member.
    
    Args:
        server_id: Discord server ID
        user_id: User to add role to
        role_id: Role ID to add
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    guild = await discord_client.fetch_guild(int(server_id))
    member = await guild.fetch_member(int(user_id))
    role = guild.get_role(int(role_id))
    
    await member.add_roles(role, reason="Role added via MCP")
    return f"Added role {role.name} to user {member.name}"

@mcp.tool()
async def discord_remove_role(server_id: str, user_id: str, role_id: str) -> str:
    """Remove a role from a user. Use this to revoke permissions or status.
    
    Args:
        server_id: Discord server ID
        user_id: User to remove role from
        role_id: Role ID to remove
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    guild = await discord_client.fetch_guild(int(server_id))
    member = await guild.fetch_member(int(user_id))
    role = guild.get_role(int(role_id))
    
    await member.remove_roles(role, reason="Role removed via MCP")
    return f"Removed role {role.name} from user {member.name}"

@mcp.tool()
async def discord_create_text_channel(server_id: str, channel_name: str, category_id: str = None, topic: str = None) -> str:
    """Create a new text channel. Use this to set up new discussion areas.
    
    Args:
        server_id: Discord server ID
        channel_name: Name for the new channel
        category_id: Optional category ID to place channel in
        topic: Optional channel topic
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    guild = await discord_client.fetch_guild(int(server_id))
    category = None
    if category_id:
        category = guild.get_channel(int(category_id))
    
    channel = await guild.create_text_channel(
        name=channel_name,
        category=category,
        topic=topic,
        reason="Channel created via MCP"
    )
    
    return f"Created text channel #{channel.name} (ID: {channel.id})"

@mcp.tool()
async def discord_delete_channel(channel_id: str, reason: str = "Channel deleted via MCP") -> str:
    """Delete a channel. Use this to remove obsolete or unwanted channels.
    
    Args:
        channel_id: ID of channel to delete
        reason: Reason for deletion
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    await channel.delete(reason=reason)
    return "Deleted channel successfully"

@mcp.tool()
async def discord_add_reaction(channel_id: str, message_id: str, emoji: str) -> str:
    """Add a reaction to a message. Use this to acknowledge messages or express emotion without sending a new message.
    
    Args:
        channel_id: Channel containing the message
        message_id: Message to react to
        emoji: Emoji to react with (Unicode or custom emoji ID)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    message = await channel.fetch_message(int(message_id))
    await message.add_reaction(emoji)
    return f"Added reaction {emoji} to message"

@mcp.tool()
async def discord_add_multiple_reactions(channel_id: str, message_id: str, emojis: List[str]) -> str:
    """Add multiple reactions to a message. Use this for complex acknowledgments or voting.
    
    Args:
        channel_id: Channel containing the message
        message_id: Message to react to
        emojis: List of emojis to add as reactions
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    message = await channel.fetch_message(int(message_id))
    for emoji in emojis:
        await message.add_reaction(emoji)
    return f"Added reactions: {', '.join(emojis)} to message"

@mcp.tool()
async def discord_remove_reaction(channel_id: str, message_id: str, emoji: str) -> str:
    """Remove a reaction from a message. Use this to undo a reaction.
    
    Args:
        channel_id: Channel containing the message
        message_id: Message to remove reaction from
        emoji: Emoji to remove (Unicode or custom emoji ID)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    message = await channel.fetch_message(int(message_id))
    await message.remove_reaction(emoji, discord_client.user)
    return f"Removed reaction {emoji} from message"

@mcp.tool()
async def discord_send_message(channel_id: str, content: str, reply_to_message_id: Optional[str] = None) -> str:
    """Send a message to a specific channel, optionally replying to another message. Use this to communicate with users, post announcements, or reply to discussions.
    
    Args:
        channel_id: Discord channel ID
        content: Message content
        reply_to_message_id: Optional ID of a message to reply to
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    
    if reply_to_message_id:
        try:
            original_message = await channel.fetch_message(int(reply_to_message_id))
            message = await original_message.reply(content)
            return f"Replied to message {reply_to_message_id}. Message ID: {message.id}"
        except discord.NotFound:
            # Fallback to sending as a normal message if reply target not found, but note it
            message = await channel.send(f"{content} (Note: Could not reply to {reply_to_message_id} - message not found)")
            return f"Sent message (reply target not found). Message ID: {message.id}"
            
    message = await channel.send(content)
    return f"Message sent successfully. Message ID: {message.id}"

@mcp.tool()
async def discord_read_messages(channel_id: str, limit: int = 10) -> str:
    """Read recent messages from a channel. Use this to catch up on conversation history before replying.
    
    Args:
        channel_id: Discord channel ID
        limit: Number of messages to fetch (1-100, default 10)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    limit = min(int(limit), 100)
    messages = []
    
    async for message in channel.history(limit=limit):
        reaction_data = []
        for reaction in message.reactions:
            emoji_str = str(reaction.emoji.name) if hasattr(reaction.emoji, 'name') and reaction.emoji.name else str(reaction.emoji.id) if hasattr(reaction.emoji, 'id') else str(reaction.emoji)
            reaction_info = {
                "emoji": emoji_str,
                "count": reaction.count
            }
            reaction_data.append(reaction_info)
        messages.append({
            "id": str(message.id),
            "author": str(message.author),
            "content": message.content,
            "timestamp": message.created_at.isoformat(),
            "reactions": reaction_data
        })
    
    def format_reaction(r):
        return f"{r['emoji']}({r['count']})"
    
    return f"Retrieved {len(messages)} messages:\n\n" + "\n".join([
        f"{m['author']} ({m['timestamp']}): {m['content']}\n" +
        f"Reactions: {', '.join([format_reaction(r) for r in m['reactions']]) if m['reactions'] else 'No reactions'}"
        for m in messages
    ])

@mcp.tool()
async def discord_get_discussion_thread(
    channel_id: str, 
    limit: int = 50, 
    include_thread_messages: bool = True,
    user_id: str | None = None
) -> str:
    """Retrieve a full discussion thread with context. Use this to understand the flow of conversation, including replies and thread messages, before engaging.
    
    Args:
        channel_id: Discord channel ID (can be a text channel or a thread ID)
        limit: Number of messages to fetch (default 50)
        include_thread_messages: If True and channel_id is a text channel, also fetch messages from active threads in that channel (default True)
        user_id: Optional user ID to filter messages by specific participant
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
        
    try:
        target_channel = await discord_client.fetch_channel(int(channel_id))
    except Exception as e:
        return f"Error fetching channel: {str(e)}"

    messages_list = []
    
    # Helper to process a message
    async def process_message(msg, source_name):
        # Filter by user_id if provided
        if user_id and str(msg.author.id) != user_id:
            return

        # Get reply context
        reply_context = ""
        if msg.reference and msg.reference.message_id:
            try:
                # Try to fetch referenced message from cache or API
                ref_msg = None
                if msg.reference.cached_message:
                    ref_msg = msg.reference.cached_message
                else:
                    try:
                        ref_msg = await target_channel.fetch_message(msg.reference.message_id)
                    except:
                        pass # Message might be deleted or inaccessible
                
                if ref_msg:
                    reply_context = f" [↩️ replying to {ref_msg.author.name}: \"{ref_msg.content[:20]}{'...' if len(ref_msg.content) > 20 else ''}\"]"
            except:
                pass

        messages_list.append({
            "id": msg.id,
            "timestamp": msg.created_at,
            "content": f"[{source_name}] {msg.author.name} ({msg.created_at.strftime('%Y-%m-%d %H:%M')}):{reply_context} {msg.content}"
        })

    # 1. Fetch messages from the main channel/thread
    try:
        async for message in target_channel.history(limit=limit):
            await process_message(message, target_channel.name)
    except Exception as e:
        return f"Error reading history: {str(e)}"

    # 2. If it's a text channel and we want thread messages, fetch from active threads
    if include_thread_messages and hasattr(target_channel, 'threads'):
        for thread in target_channel.threads:
            try:
                async for message in thread.history(limit=limit):
                    await process_message(message, f"Thread: {thread.name}")
            except:
                continue # Skip threads we can't read

    # Sort by timestamp
    messages_list.sort(key=lambda x: x['timestamp'])
    
    if not messages_list:
        return "No messages found."

    return f"Discussion Thread ({len(messages_list)} messages):\n\n" + "\n".join([m['content'] for m in messages_list])

@mcp.tool()
async def discord_get_user_info(user_id: str) -> str:
    """Get detailed information about a specific Discord user. Use this to verify user identity or check account details.
    
    Args:
        user_id: Discord user ID
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    user = await discord_client.fetch_user(int(user_id))
    user_info = {
        "id": str(user.id),
        "name": user.name,
        "discriminator": user.discriminator,
        "bot": user.bot,
        "created_at": user.created_at.isoformat()
    }
    return (f"User information:\n" + 
            f"Name: {user_info['name']}#{user_info['discriminator']}\n" +
            f"ID: {user_info['id']}\n" +
            f"Bot: {user_info['bot']}\n" +
            f"Created: {user_info['created_at']}")

@mcp.tool()
async def discord_moderate_message(channel_id: str, message_id: str, reason: str, timeout_minutes: int = 0) -> str:
    """Delete a message and optionally timeout the user. Use this for moderation actions against inappropriate content.
    
    Args:
        channel_id: Channel ID containing the message
        message_id: ID of message to moderate
        reason: Reason for moderation
        timeout_minutes: Optional timeout duration in minutes (0-40320, default 0)
    """
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    channel = await discord_client.fetch_channel(int(channel_id))
    message = await channel.fetch_message(int(message_id))
    
    await message.delete(reason=reason)
    
    if timeout_minutes > 0:
        if isinstance(message.author, discord.Member):
            duration = discord.utils.utcnow() + timedelta(minutes=timeout_minutes)
            await message.author.timeout(duration, reason=reason)
            return f"Message deleted and user timed out for {timeout_minutes} minutes."
    
    return "Message deleted successfully."

@mcp.tool()
async def discord_list_servers() -> str:
    """List all Discord servers the bot has access to. Use this to find the server ID you need to interact with."""
    if not discord_client:
        raise RuntimeError("Discord client not ready")
    
    servers = []
    for guild in discord_client.guilds:
        servers.append({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "created_at": guild.created_at.isoformat()
        })
    
    return f"Available Servers ({len(servers)}):\n" + "\n".join(
        f"{s['name']} (ID: {s['id']}, Members: {s['member_count']})" for s in servers
    )

@mcp.tool()
async def discord_get_pending_events(max_events: int = 10) -> str:
    """Get pending Discord events (mentions and DMs). Use this to check for new interactions that require your attention.
    
    Args:
        max_events: Maximum number of events to retrieve (1-50, default 10)
    """
    max_events = min(int(max_events), 50)
    events = []
    
    for _ in range(max_events):
        if event_response_queue.empty():
            break
        try:
            event = event_response_queue.get_nowait()
            events.append(event)
        except asyncio.QueueEmpty:
            break
    
    if not events:
        return "No pending Discord events (mentions or DMs)"
    
    event_text = "\n\n".join([
        f"Type: {e['type']}\n"
        f"From: {e['author_name']} (ID: {e['author_id']})\n"
        f"Channel: {e['channel_id']}\n"
        f"Message ID: {e['message_id']}\n"
        f"Content: {e['content']}\n"
        f"Time: {e['timestamp']}"
        for e in events
    ])
    
    return f"Pending Discord Events ({len(events)}):\n\n{event_text}"



async def main():
    """Main entry point - uses FastMCP's built-in HTTP server."""
    port = os.getenv("PORT", "8080")
    logger.info(f"Starting MCP Discord server on port {port}")
    
    # Register custom health endpoint using FastMCP's custom_route decorator
    @mcp.custom_route("/health", methods=["GET"])
    async def health_endpoint(request):
        return await health_check_handler(request)
    
    logger.info("Health check endpoint registered at /health")
    
    # Start Discord bot
    async def start_bot_with_error_handling():
        try:
            await bot.start(DISCORD_TOKEN)
        except Exception as e:
            logger.error(f"Discord bot failed to start: {type(e).__name__}: {e}")
            raise
    
    # Start the bot in the background
    bot_task = asyncio.create_task(start_bot_with_error_handling())
    
    try:
        # Use FastMCP's built-in HTTP server with streamable-http transport
        await mcp.run_streamable_http_async()
    except Exception as e:
        logger.error(f"Server error: {e}")
        raise
    finally:
        bot_task.cancel()
        try:
            await bot_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())

if __name__ == "__main__":
    asyncio.run(main())
