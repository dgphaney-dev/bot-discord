import json
from pathlib import Path
import random
import time
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands, tasks
from config import Cores
from utils.helpers import (
    converter_tempo,
    formatar_segundos,
    responder_interacao,
    tem_permissao_acao,
)

ARQUIVO_SORTEIOS = Path(__file__).resolve().parent.parent / "data" / "sorteios.json"


def carregar_sorteios() -> dict:
    if not ARQUIVO_SORTEIOS.exists():
        return {}
    try:
        with open(ARQUIVO_SORTEIOS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_sorteios(dados: dict):
    ARQUIVO_SORTEIOS.parent.mkdir(parents=True, exist_ok=True)
    temp = ARQUIVO_SORTEIOS.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)
    temp.replace(ARQUIVO_SORTEIOS)


class ViewSorteio(discord.ui.View):
    def __init__(self, cog, total_participantes: int = 0, encerrado: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        self.btn_participar.label = f"Participar ({total_participantes})"
        self.btn_participar.disabled = encerrado

    @discord.ui.button(
        label="Participar (0)",
        emoji="🎉",
        style=discord.ButtonStyle.primary,
        custom_id="btn_participar_sorteio_cypher",
    )
    async def btn_participar(self, interaction: discord.Interaction, button: discord.ui.Button):
        msg_id = str(interaction.message.id)
        sorteio = self.cog.sorteios.get(msg_id)

        if not sorteio:
            await interaction.response.send_message(
                "❌ Este sorteio não foi encontrado no registro.",
                ephemeral=True,
            )
            return

        if sorteio.get("encerrado"):
            await interaction.response.send_message(
                "⚠️ Este sorteio já foi encerrado!",
                ephemeral=True,
            )
            return

        cargo_req_id = sorteio.get("cargo_requisito_id")
        if cargo_req_id:
            if not any(r.id == cargo_req_id for r in interaction.user.roles):
                cargo_obj = interaction.guild.get_role(cargo_req_id) if interaction.guild else None
                nome_cargo = cargo_obj.mention if cargo_obj else f"<@&{cargo_req_id}>"
                await interaction.response.send_message(
                    f"❌ Você precisa possuir o cargo {nome_cargo} para participar deste sorteio!",
                    ephemeral=True,
                )
                return

        participantes: list[int] = sorteio.setdefault("participantes", [])
        uid = interaction.user.id

        if uid in participantes:
            participantes.remove(uid)
            status_msg = "🚪 Você saiu do sorteio."
        else:
            participantes.append(uid)
            status_msg = "🎉 Entrada confirmada! Boa sorte no sorteio!"

        salvar_sorteios(self.cog.sorteios)

        button.label = f"Participar ({len(participantes)})"
        try:
            await interaction.response.edit_message(view=self)
            await interaction.followup.send(status_msg, ephemeral=True)
        except discord.HTTPException:
            if not interaction.response.is_done():
                await interaction.response.send_message(status_msg, ephemeral=True)


class Sorteios(commands.Cog):
    """Sistema de sorteios interativos com persistência e sorteio automático."""

    def __init__(self, bot):
        self.bot = bot
        self.sorteios = carregar_sorteios()

    async def cog_load(self):
        self.bot.add_view(ViewSorteio(self))
        self.verificar_sorteios.start()

    async def cog_unload(self):
        self.verificar_sorteios.cancel()

    async def _finalizar_sorteio(self, msg_id: str, sorteio: dict):
        sorteio["encerrado"] = True
        salvar_sorteios(self.sorteios)

        guild = self.bot.get_guild(sorteio["guild_id"])
        if not guild:
            return
        canal = guild.get_channel(sorteio["canal_id"])
        if not canal:
            return

        participantes = list(set(sorteio.get("participantes", [])))
        qtd_vencedores = min(sorteio.get("vencedores", 1), len(participantes))

        if qtd_vencedores > 0:
            vencedores_ids = random.sample(participantes, qtd_vencedores)
            vencedores_mencoes = ", ".join(f"<@{uid}>" for uid in vencedores_ids)
            texto_vencedores = vencedores_mencoes
        else:
            vencedores_ids = []
            texto_vencedores = "*Nenhum participante válido*"

        try:
            msg = await canal.fetch_message(int(msg_id))
            embed_encerrado = discord.Embed(
                title="🎊  SORTEIO ENCERRADO",
                description=(
                    f"### 🎁 {sorteio['premio']}\n\n"
                    f"• 🏆 **Vencedor(es):** {texto_vencedores}\n"
                    f"• 👥 **Total de Participantes:** `{len(participantes)}`\n"
                    f"• 🛡️ **Organizado por:** <@{sorteio['organizador_id']}>\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO if vencedores_ids else Cores.AVISO,
            )
            embed_encerrado.set_footer(text=f"ID do Sorteio: {msg_id} • Finalizado")
            embed_encerrado.timestamp = discord.utils.utcnow()
            await msg.edit(
                embed=embed_encerrado,
                view=ViewSorteio(self, len(participantes), encerrado=True),
            )
        except Exception:
            pass

        if vencedores_ids:
            embed_win = discord.Embed(
                title="🎉  TEMOS UM(A) VENCEDOR(A)!",
                description=(
                    f"Parabéns {texto_vencedores}! Você(s) ganhou(aram) **{sorteio['premio']}**!\n"
                    f"Entre em contato com <@{sorteio['organizador_id']}> para resgatar o prêmio."
                ),
                color=Cores.SUCESSO,
            )
            await canal.send(content=texto_vencedores, embed=embed_win)
        else:
            await canal.send(
                embed=discord.Embed(
                    title="😢 Sorteio Cancelado",
                    description=f"Ninguém participou do sorteio de **{sorteio['premio']}**.",
                    color=Cores.AVISO,
                )
            )

    @tasks.loop(seconds=10)
    async def verificar_sorteios(self):
        agora = time.time()
        for msg_id, sorteio in list(self.sorteios.items()):
            if not sorteio.get("encerrado") and agora >= sorteio.get("termina_em", 0):
                await self._finalizar_sorteio(msg_id, sorteio)

    @verificar_sorteios.before_loop
    async def before_verificar_sorteios(self):
        await self.bot.wait_until_ready()

    @app_commands.command(
        name="sorteio",
        description="Cria um sorteio interativo com botão de participação e término automático."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        premio="O que será sorteado (ex: Nitro Mensal, VIP Gold)",
        duracao="Tempo de duração (ex: 30s, 15m, 2h, 3d)",
        vencedores="Quantidade de vencedores (1 a 20)",
        canal="Canal onde o sorteio será enviado (padrão: atual)",
        cargo_requisito="Cargo obrigatório para participar (opcional)"
    )
    async def sorteio(
        self,
        interaction: discord.Interaction,
        premio: str,
        duracao: str,
        vencedores: app_commands.Range[int, 1, 20] = 1,
        canal: Optional[discord.TextChannel] = None,
        cargo_requisito: Optional[discord.Role] = None,
    ):
        if not interaction.user.guild_permissions.manage_guild and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de `Gerenciar Servidor` ou cargo de Staff para criar sorteios.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        segundos = converter_tempo(duracao)
        if segundos is None or segundos < 10 or segundos > 30 * 86400:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Duração Inválida",
                    description="Use formatos válidos entre `10s` e `30d` (ex: `15m`, `2h`, `1d`).",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        termina_em = int(time.time() + segundos)
        req_txt = f"\n• 🏷️ **Requisito:** {cargo_requisito.mention}" if cargo_requisito else ""

        embed = discord.Embed(
            title="🎉  NOVO SORTEIO NO AR!",
            description=(
                f"### 🎁 {premio}\n\n"
                f"• ⏱️ **Encerra:** <t:{termina_em}:R> (<t:{termina_em}:f>)\n"
                f"• 🏆 **Vencedores:** `{vencedores}`\n"
                f"• 🛡️ **Organizador:** {interaction.user.mention}{req_txt}\n\n"
                "Clique no botão **🎉 Participar** abaixo para entrar!\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.VIP,
        )
        if interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        embed.set_footer(text=f"Duração: {formatar_segundos(segundos)} • Clique novamente para sair")
        embed.timestamp = discord.utils.utcnow()

        try:
            msg = await canal_alvo.send(embed=embed, view=ViewSorteio(self, 0, False))
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão no Canal",
                    description=f"Não consigo enviar mensagens no canal {canal_alvo.mention}.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        self.sorteios[str(msg.id)] = {
            "guild_id": interaction.guild.id,
            "canal_id": canal_alvo.id,
            "organizador_id": interaction.user.id,
            "premio": premio,
            "vencedores": vencedores,
            "termina_em": termina_em,
            "cargo_requisito_id": cargo_requisito.id if cargo_requisito else None,
            "participantes": [],
            "encerrado": False,
        }
        salvar_sorteios(self.sorteios)

        await responder_interacao(
            interaction,
            f"✅ Sorteio criado com sucesso em {canal_alvo.mention}! (ID: `{msg.id}`)",
            ephemeral=True,
        )

    @app_commands.command(
        name="sorteio_reroll",
        description="Sorteia um novo vencedor para um sorteio já encerrado."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(id_mensagem="ID da mensagem do sorteio")
    async def sorteio_reroll(self, interaction: discord.Interaction, id_mensagem: str):
        if not interaction.user.guild_permissions.manage_guild and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Sem permissão para refazer sorteio.", ephemeral=True)
            return

        sorteio = self.sorteios.get(id_mensagem.strip())
        if not sorteio or sorteio.get("guild_id") != interaction.guild.id:
            await responder_interacao(interaction, "❌ Sorteio não encontrado neste servidor.", ephemeral=True)
            return

        participantes = list(set(sorteio.get("participantes", [])))
        if not participantes:
            await responder_interacao(interaction, "⚠️ Não há participantes registrados neste sorteio.", ephemeral=True)
            return

        vencedor_id = random.choice(participantes)
        await responder_interacao(
            interaction,
            embed=discord.Embed(
                title="🔁  NOVO VENCEDOR SORTEADO!",
                description=f"O novo vencedor do prêmio **{sorteio['premio']}** é <@{vencedor_id}>! 🎉",
                color=Cores.SUCESSO,
            ),
        )

    @app_commands.command(
        name="sorteio_encerrar",
        description="Encerra imediatamente um sorteio ativo e revela os vencedores."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(id_mensagem="ID da mensagem do sorteio")
    async def sorteio_encerrar(self, interaction: discord.Interaction, id_mensagem: str):
        if not interaction.user.guild_permissions.manage_guild and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
            return

        msg_id = id_mensagem.strip()
        sorteio = self.sorteios.get(msg_id)
        if not sorteio or sorteio.get("guild_id") != interaction.guild.id:
            await responder_interacao(interaction, "❌ Sorteio não encontrado.", ephemeral=True)
            return

        if sorteio.get("encerrado"):
            await responder_interacao(interaction, "⚠️ Este sorteio já está encerrado.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        await self._finalizar_sorteio(msg_id, sorteio)
        await responder_interacao(interaction, "✅ Sorteio encerrado e vencedor(es) anunciado(s)!", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Sorteios(bot))
