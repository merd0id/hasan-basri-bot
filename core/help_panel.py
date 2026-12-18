import discord

from core.help_content import GUIDE, TOPICS
from core.permissions import access
from core.presentation import CATEGORY, GROUPS, ICONS
from database.store import Denied
from services.registration import staff_access


def visible_topics(i):
    store, gid, user = i.client.store, i.guild_id, i.user
    groups = {"community", "rank", "info"}
    if user.id == i.guild.owner_id:
        groups.add("owner")
    try:
        access(i)
        groups.add("mod")
    except Denied:
        pass
    try:
        staff_access(i.client, i.guild, user)
        groups.add("registration")
    except Denied:
        pass
    names = {name for name, group in CATEGORY.items() if group in groups}
    roles = store.roles(gid)
    if not roles or not user.get_role(roles[1]):
        names.discard("rol")
    room = getattr(getattr(user, "voice", None), "channel", None)
    if not room or store.get(gid, f"room:{room.id}") != str(user.id):
        names.difference_update({"oda", "odadavet", "odapaneli"})
    if "mod" not in groups:
        ticket = store.db.execute(
            "SELECT user FROM tickets WHERE guild=? AND channel=?", (gid, i.channel_id)
        ).fetchone()
        if ticket:
            if ticket[0] == user.id:
                names.add("talep")
            else:
                from cogs.events import ticket_access

                try:
                    ticket_access(i)
                    names.add("talep")
                except Denied:
                    pass
    return {
        topic: [n for n in entries if n in names]
        for topic, entries in TOPICS.items()
        if names.intersection(entries)
    }


def summary(command):
    return command.description.removeprefix(ICONS[command.name]).strip()


def parameter_text(option):
    choices = option.get("choices")
    if choices:
        return ", ".join(str(c["name"]) for c in choices)
    label = {
        3: "Metin",
        4: "Tam sayı",
        5: "True açar, False kapatır",
        6: "Üye",
        7: "Kanal",
        8: "Rol",
    }.get(option["type"], "Değer")
    for unit in ("value", "length"):
        if "min_" + unit in option:
            lo = option["min_" + unit]
            hi = option.get("max_" + unit)
            label += f" • {lo}–{hi}" if hi is not None else f" • en az {lo}"
            if unit == "length":
                label += " karakter"
    return label


class HelpView(discord.ui.View):
    def __init__(self, i):
        super().__init__(timeout=300)
        self.actor = i.user.id
        self.topics = visible_topics(i)
        self.topic = next(iter(self.topics))
        self.menu = discord.ui.Select(placeholder="1 • Konu seç", row=0)
        self.commands = discord.ui.Select(placeholder="2 • Komut seç", row=1)
        self.menu.callback = self.select_group
        self.commands.callback = self.select_command
        self.add_item(self.menu)
        self.add_item(self.commands)

    def card(self, i, name=None):
        entries = self.topics[self.topic]
        tree = i.client.tree
        self.menu.options = [
            discord.SelectOption(
                label=t, description=f"{len(ns)} komut", emoji=ICONS[ns[0]], default=t == self.topic
            )
            for t, ns in self.topics.items()
        ]
        self.commands.options = [
            discord.SelectOption(
                label="/" + n,
                value=n,
                emoji=ICONS[n],
                description=summary(tree.get_command(n))[:100],
                default=n == name,
            )
            for n in entries
        ]
        color = GROUPS[CATEGORY[name or entries[0]]][2]
        if not name:
            lines = [f"{ICONS[n]} **/{n}**\n{summary(tree.get_command(n))}" for n in entries]
            embed = discord.Embed(
                title=self.topic,
                description="Örnek görmek için ikinci menüden komut seç.\n\n" + "\n\n".join(lines),
                color=color,
            )
        else:
            cmd = tree.get_command(name)
            embed = discord.Embed(
                title=f"{ICONS[name]}  /{name}", description=summary(cmd), color=color
            )
            args, tip = GUIDE[name]
            embed.add_field(
                name="Örnek kullanım", value=f"`/{name} {args}`".replace(" `", "`"), inline=False
            )
            options = cmd.to_dict(tree).get("options", [])
            for opt in options:
                kind = "Zorunlu" if opt.get("required") else "İsteğe bağlı"
                hint = opt.get("description", "")
                detail = parameter_text(opt)
                if hint and hint != "…":
                    detail += "\n" + hint
                embed.add_field(name=f"{opt['name']} • {kind}", value=detail, inline=False)
            embed.add_field(name="İpucu", value=tip, inline=False)
        return embed.set_footer(
            text="Sadece sana görünür • 5 dakika işlem yapmazsan /yardım ile yeniden aç"
        )

    async def select_group(self, i):
        await self.show(i, self.menu.values[0])

    async def select_command(self, i):
        await self.show(i, self.topic, self.commands.values[0])

    async def show(self, i, topic, name=None):
        if i.user.id != self.actor or i.guild_id not in i.client.allowed:
            return await i.response.send_message("Kendi panelini /yardım ile aç.", ephemeral=True)
        self.topics = visible_topics(i)
        if topic not in self.topics or (name and name not in self.topics[topic]):
            self.topic = next(iter(self.topics))
            embed = self.card(i)
            embed.title = "Erişim değişti • " + self.topic
        else:
            self.topic = topic
            embed = self.card(i, name)
        await i.response.edit_message(embed=embed, view=self)
