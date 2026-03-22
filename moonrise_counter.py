"""
🌙 Moonrise Counter — Fae-Themed Counting Bot

Members count together in a designated channel.
The bot reacts to every message with emoji feedback and
assigns a shame role to whoever breaks the streak.

Commands (require Manage Channels):
  !count setup              - Make this channel the counting channel
  !count shame <role name>  - Set the shame role for ruiners
  !count milestones         - List all milestone numbers
  !count leaderboard        - Top counters & worst ruiners
  !count status             - Show current count & streak info
  !count reset              - Manually reset the count (admin)
"""

import discord
from discord.ext import commands
from collections import defaultdict
import os

# ── Bot setup ──────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ── State ──────────────────────────────────────────────────────────────────────
# {guild_id: {
#   "channel_id": int,
#   "count": int,
#   "last_user_id": int | None,
#   "high_score": int,
#   "shame_role": str | None,   # role name
# }}
guild_state: dict[int, dict] = {}

# Leaderboard
# {guild_id: {user_id: {"counts": int, "ruins": int}}}
leaderboard: dict[int, dict[int, dict]] = defaultdict(lambda: defaultdict(lambda: {"counts": 0, "ruins": 0}))

MILESTONES = {10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000}

FAE_MILESTONE_MSGS = {
    10:    "🌿 *The grove stirs… ten moonrises have passed!*",
    25:    "✨ *The sprites are dancing — twenty-five moonrises!*",
    50:    "🍄 *The mushroom rings glow brighter… fifty moonrises!*",
    100:   "🌙 *The Fairy Court cheers! One hundred moonrises!*",
    250:   "🌸 *The moonflowers bloom — two hundred and fifty!*",
    500:   "👑 *Five hundred moonrises! The elder fae bow in respect.*",
    1000:  "🌟 **ONE THOUSAND MOONRISES! The Fae Realm trembles with joy!**",
    2500:  "🔮 **Two thousand five hundred… mortals, you are legendary.**",
    5000:  "🧚 **FIVE THOUSAND. The Fairy Court has never seen such devotion.**",
    10000: "✨🌙✨ **TEN THOUSAND MOONRISES. You have transcended mortality.** ✨🌙✨",
}

# Reactions
REACT_CORRECT   = "✅"
REACT_WRONG     = "❌"
REACT_MILESTONE = "🎉"
REACT_STREAK    = "🔥"  # used at every 10th count on the way to a milestone
REACT_DOUBLE    = "⚠️"  # same person counted twice in a row


def get_state(guild_id: int) -> dict | None:
    return guild_state.get(guild_id)


def init_state(guild_id: int, channel_id: int) -> dict:
    guild_state[guild_id] = {
        "channel_id": channel_id,
        "count": 0,
        "last_user_id": None,
        "high_score": 0,
        "shame_role": None,
    }
    return guild_state[guild_id]


# ── Events ─────────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"🌙 Moonrise Counter online as {bot.user}")
    await bot.change_presence(activity=discord.Game("counting moonrises • !count setup"))


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        await bot.process_commands(message)
        return

    state = get_state(message.guild.id) if message.guild else None

    # Only act in the counting channel
    if not state or message.channel.id != state["channel_id"]:
        await bot.process_commands(message)
        return

    # Commands still work in the counting channel
    if message.content.startswith("!"):
        await bot.process_commands(message)
        return

    content = message.content.strip()

    # Must be a plain integer
    if not content.isdigit():
        await message.add_reaction(REACT_WRONG)
        await _ruin(message, state, reason="non-number")
        return

    number = int(content)
    expected = state["count"] + 1

    # Wrong number
    if number != expected:
        await message.add_reaction(REACT_WRONG)
        await _ruin(message, state, reason="wrong-number")
        return

    # Same person counted twice in a row
    if message.author.id == state["last_user_id"]:
        await message.add_reaction(REACT_DOUBLE)
        await _ruin(message, state, reason="double-count")
        return

    # ✅ Valid count
    state["count"] += 1
    state["last_user_id"] = message.author.id
    leaderboard[message.guild.id][message.author.id]["counts"] += 1

    count = state["count"]

    # Update high score
    if count > state["high_score"]:
        state["high_score"] = count

    # Milestone?
    if count in MILESTONES:
        await message.add_reaction(REACT_MILESTONE)
        await message.channel.send(FAE_MILESTONE_MSGS[count])
    elif count % 10 == 0:
        await message.add_reaction(REACT_STREAK)
    else:
        await message.add_reaction(REACT_CORRECT)


async def _ruin(message: discord.Message, state: dict, reason: str):
    """Handle a ruined count."""
    old_count = state["count"]
    state["count"] = 0
    state["last_user_id"] = None
    leaderboard[message.guild.id][message.author.id]["ruins"] += 1

    # Assign shame role
    shame_role_name = state.get("shame_role")
    shame_role = None
    if shame_role_name and message.guild:
        shame_role = discord.utils.get(message.guild.roles, name=shame_role_name)
        if shame_role:
            try:
                # Remove from everyone else first
                for member in message.guild.members:
                    if shame_role in member.roles and member.id != message.author.id:
                        await member.remove_roles(shame_role)
                await message.author.add_roles(shame_role)
            except discord.Forbidden:
                pass

    reason_text = {
        "non-number":   "dared to speak non-numbers in the sacred grove",
        "wrong-number": "miscounted the moonrises",
        "double-count": "tried to count twice — greedy mortal",
    }.get(reason, "disrupted the count")

    role_mention = shame_role.mention if shame_role else "**Ruiner of the Court**"

    msg = (
        f"💀 {message.author.mention} {reason_text}!\n"
        f"*The count resets from **{old_count}** back to zero.*\n"
        f"{role_mention} has been bestowed upon this mortal. 🧚"
    )
    await message.channel.send(msg)


# ── Commands ───────────────────────────────────────────────────────────────────
@bot.group(name="count", invoke_without_command=True)
@commands.has_permissions(manage_channels=True)
async def count(ctx):
    embed = discord.Embed(
        title="🌙 Realm Counter",
        description="A fae-blessed counting channel. Count together. Don't mess up niggas.",
        color=0x9B59B6,
    )
    cmds = [
        ("`!count setup`",             "Make this channel the counting channel"),
        ("`!count shame <role name>`",  "Set the shame role for ruiners"),
        ("`!count leaderboard`",        "Top counters & worst ruiners"),
        ("`!count milestones`",         "List all milestone numbers"),
        ("`!count status`",             "Show current count & high score"),
        ("`!count reset`",              "Manually reset the count"),
    ]
    for name, val in cmds:
        embed.add_field(name=name, value=val, inline=False)
    await ctx.send(embed=embed)


@count.command(name="setup")
@commands.has_permissions(manage_channels=True)
async def count_setup(ctx):
    init_state(ctx.guild.id, ctx.channel.id)
    embed = discord.Embed(
        title="🌙 Counting Channel Set",
        description=(
            f"**#{ctx.channel.name}** is now the sacred counting grove.\n\n"
            f"Members count up from **1** — one number per message.\n"
            f"The same person cannot count twice in a row.\n"
            f"Wrong number or non-number resets the count to **0**."
        ),
        color=0x9B59B6,
    )
    embed.add_field(
        name="Next step",
        value="Set a shame role with `!count shame Ruiner of the Court`",
        inline=False,
    )
    embed.set_footer(text="Start counting with 1!")
    await ctx.send(embed=embed)


@count.command(name="shame")
@commands.has_permissions(manage_channels=True)
async def count_shame(ctx, *, role_name: str):
    state = get_state(ctx.guild.id)
    if not state:
        await ctx.send("❌ Set up a counting channel first with `!count setup`.")
        return
    # Verify role exists
    role = discord.utils.get(ctx.guild.roles, name=role_name)
    if not role:
        await ctx.send(
            f"❌ No role named **{role_name}** found. Create it in Server Settings → Roles first, then run this command again."
        )
        return
    state["shame_role"] = role_name
    await ctx.send(f"🎭 Shame role set to **{role.mention}**. Ruiners beware.")


@count.command(name="status")
async def count_status(ctx):
    state = get_state(ctx.guild.id)
    if not state:
        await ctx.send("❌ No counting channel set up. Use `!count setup`.")
        return
    channel = ctx.guild.get_channel(state["channel_id"])
    embed = discord.Embed(title="🌙 Moonrise Status", color=0x9B59B6)
    embed.add_field(name="Current count",  value=f"🌙 **{state['count']}**",       inline=True)
    embed.add_field(name="High score",     value=f"🏆 **{state['high_score']}**",  inline=True)
    embed.add_field(name="Channel",        value=channel.mention if channel else "unknown", inline=True)
    embed.add_field(name="Shame role",     value=state.get("shame_role") or "not set", inline=True)
    next_milestone = next((m for m in sorted(MILESTONES) if m > state["count"]), None)
    if next_milestone:
        embed.add_field(name="Next milestone", value=f"✨ {next_milestone} ({next_milestone - state['count']} to go)", inline=True)
    await ctx.send(embed=embed)


@count.command(name="leaderboard")
async def count_leaderboard(ctx):
    data = leaderboard.get(ctx.guild.id, {})
    if not data:
        await ctx.send("📭 No counting data yet — start counting!")
        return

    sorted_counts = sorted(data.items(), key=lambda x: x[1]["counts"], reverse=True)
    sorted_ruins  = sorted(data.items(), key=lambda x: x[1]["ruins"],  reverse=True)

    medals = ["🥇", "🥈", "🥉"]

    def fmt(items, key):
        lines = []
        for i, (uid, d) in enumerate(items[:5]):
            if d[key] == 0:
                continue
            member = ctx.guild.get_member(uid)
            name = member.display_name if member else "Unknown"
            medal = medals[i] if i < 3 else f"#{i+1}"
            lines.append(f"{medal} {name} — **{d[key]}**")
        return "\n".join(lines) or "None yet"

    embed = discord.Embed(title="🌙 Moonrise Leaderboard", color=0x9B59B6)
    embed.add_field(name="🏆 Top Counters",      value=fmt(sorted_counts, "counts"), inline=False)
    embed.add_field(name="💀 Worst Ruiners",     value=fmt(sorted_ruins,  "ruins"),  inline=False)
    embed.set_footer(text=f"High score: {get_state(ctx.guild.id)['high_score'] if get_state(ctx.guild.id) else 0}")
    await ctx.send(embed=embed)


@count.command(name="milestones")
async def count_milestones(ctx):
    state = get_state(ctx.guild.id)
    current = state["count"] if state else 0
    lines = []
    for m in sorted(MILESTONES):
        reached = current >= m
        lines.append(f"{'✅' if reached else '⬜'} **{m}** — {FAE_MILESTONE_MSGS[m][:50]}…")
    embed = discord.Embed(
        title="🌙 Moonrise Milestones",
        description="\n".join(lines),
        color=0x9B59B6,
    )
    await ctx.send(embed=embed)


@count.command(name="reset")
@commands.has_permissions(manage_channels=True)
async def count_reset(ctx):
    state = get_state(ctx.guild.id)
    if not state:
        await ctx.send("❌ No counting channel set up.")
        return
    old = state["count"]
    state["count"] = 0
    state["last_user_id"] = None
    await ctx.send(f"🔄 *The Fairy Court has reset the count from **{old}** to zero. Start again from **1**.*")


@count.error
async def count_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You need **Manage Channels** permission to configure the counter.")


# ── Run ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise ValueError("Set the DISCORD_TOKEN environment variable.")
    bot.run(token)
