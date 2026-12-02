import json
from pathlib import Path
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_J2C = Path(__file__).resolve().parent.parent / "data" / "j2c_config.json"


def carregar_j2c() -> dict:
    if not ARQUIVO_J2C.exists():
        return {}
    try:
        with open(ARQUIVO_J2C, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_j2c(dados: dict):
    ARQUIVO_J2C.parent.mkdir(parents=True, exist_ok=True)
    temp = ARQUIVO_J2C.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)
    temp.replace(ARQUIVO_J2C)


class ModalRenomearSala(discord.ui.Modal, title="✏️ Renomear Sala Temporária"):
    novo_nome = discord.ui.TextInput(
        label="Novo Nome da Sala",
        placeholder="Ex: 🎮 Duo Ranked",
        max_length=50,
        required=True,
    )

    def __init__(self, canal: discord.VoiceChannel):
        super().__init__()
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction):
        try:
            await self.canal.edit(name=self.novo_nome.value.strip(), reason=f"Renomeada por {interaction.user.name}")
            await interaction.response.send_message(
                f"✅ Sala renomeada para **{self.novo_nome.value.strip()}**!",
                ephemeral=True,
            )
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Erro ao renomear: `{e}`", ephemeral=True)


class ModalLimiteSala(discord.ui.Modal, title="👥 Limite de Pessoas na Sala"):
    limite = discord.ui.TextInput(
        label="Limite de Usuários (0 a 99, 0 = ilimitado)",
        placeholder="Ex: 5",
        max_length=2,
        required=True,
    )

    def __init__(self, canal: discord.VoiceChannel):
        super().__init__()
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction):
        try:
            valor = int(self.limite.value.strip())
            valor = max(0, min(99, valor))
        except ValueError:
            await interaction.response.send_message("❌ Digite um número inteiro válido entre 0 e 99.", ephemeral=True)
            return

        try:
            await self.canal.edit(user_limit=valor, reason=f"Limite alterado por {interaction.user.name}")
            txt = "Ilimitado" if valor == 0 else f"{valor} usuário(s)"
            await interaction.response.send_message(f"✅ Limite atualizado para **{txt}**!", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Erro ao atualizar limite: `{e}`", ephemeral=True)


class SelectExpulsarCall(discord.ui.UserSelect):
    def __init__(self, canal: discord.VoiceChannel):
        self.canal = canal
        super().__init__(
            placeholder="Selecione o membro para desconectar da sala...",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        alvo = self.values[0]
        if not isinstance(alvo, discord.Member):
            alvo = interaction.guild.get_member(alvo.id)

        if not alvo or not alvo.voice or alvo.voice.channel != self.canal:
            await interaction.response.send_message("⚠️ Este usuário não está conectado nesta sala.", ephemeral=True)
            return

        if alvo.id == interaction.user.id:
            await interaction.response.send_message("❌ Você não pode desconectar a si mesmo.", ephemeral=True)
            return

        try:
            await alvo.move_to(None, reason=f"Expulso da sala temporária por {interaction.user.name}")
            await interaction.response.send_message(f"🚫 {alvo.mention} foi desconectado da sala.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Sem permissão para desconectar este usuário.", ephemeral=True)


class ViewExpulsarCall(discord.ui.View):
    def __init__(self, canal: discord.VoiceChannel):
        super().__init__(timeout=60)
        self.add_item(SelectExpulsarCall(canal))


class ViewPainelJ2C(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    def _obter_sala_dono(self, interaction: discord.Interaction) -> tuple[discord.VoiceChannel | None, str | None]:
        """Valida se o usuário possui uma sala temporária ativa e a retorna."""
        voice = getattr(interaction.user, "voice", None)
        if not voice or not isinstance(voice.channel, discord.VoiceChannel):
            return None, "⚠️ Você precisa estar conectado na sua sala de voz temporária para usar os controles."

        canal = voice.channel
        dono_id = self.cog.obter_dono_sala(interaction.guild.id, canal.id)
        if dono_id is None:
            return None, "⚠️ Esta não é uma sala temporária gerenciada pelo sistema Join to Create."

        if dono_id != interaction.user.id and not interaction.user.guild_permissions.manage_channels:
            return None, "❌ Apenas o criador desta sala pode alterá-la."

        return canal, None

    @discord.ui.button(label="Trancar / Abrir", emoji="🔒", style=discord.ButtonStyle.secondary, custom_id="j2c_toggle_lock")
    async def btn_lock(self, interaction: discord.Interaction, button: discord.ui.Button):
        canal, erro = self._obter_sala_dono(interaction)
        if erro:
            await interaction.response.send_message(erro, ephemeral=True)
            return

        overwrites = canal.overwrites_for(interaction.guild.default_role)
        esta_trancada = overwrites.connect is False
        overwrites.connect = None if esta_trancada else False
        try:
            await canal.set_permissions(interaction.guild.default_role, overwrite=overwrites, reason=f"J2C por {interaction.user.name}")
            status = "🔓 Sala **aberta** para todos os membros!" if esta_trancada else "🔒 Sala **trancada**! Ninguém mais pode entrar."
            await interaction.response.send_message(status, ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Sem permissão para editar permissões desta sala.", ephemeral=True)

    @discord.ui.button(label="Renomear", emoji="✏️", style=discord.ButtonStyle.primary, custom_id="j2c_rename")
    async def btn_rename(self, interaction: discord.Interaction, button: discord.ui.Button):
        canal, erro = self._obter_sala_dono(interaction)
        if erro:
            await interaction.response.send_message(erro, ephemeral=True)
            return
        await interaction.response.send_modal(ModalRenomearSala(canal))

    @discord.ui.button(label="Limite", emoji="👥", style=discord.ButtonStyle.primary, custom_id="j2c_limit")
    async def btn_limit(self, interaction: discord.Interaction, button: discord.ui.Button):
        canal, erro = self._obter_sala_dono(interaction)
        if erro:
            await interaction.response.send_message(erro, ephemeral=True)
            return
        await interaction.response.send_modal(ModalLimiteSala(canal))

    @discord.ui.button(label="Expulsar", emoji="🚫", style=discord.ButtonStyle.danger, custom_id="j2c_kick")
    async def btn_kick(self, interaction: discord.Interaction, button: discord.ui.Button):
        canal, erro = self._obter_sala_dono(interaction)
        if erro:
            await interaction.response.send_message(erro, ephemeral=True)
            return
        await interaction.response.send_message(
            "Selecione abaixo quem deseja desconectar da sua sala:",
            view=ViewExpulsarCall(canal),
            ephemeral=True,
        )


class JoinToCreate(commands.Cog):
    """Sistema de Salas Temporárias Automáticas (Join to Create)."""

    def __init__(self, bot):
        self.bot = bot
        self.dados = carregar_j2c()

    async def cog_load(self):
        self.bot.add_view(ViewPainelJ2C(self))

    def _garantir_guild(self, guild_id: int) -> dict:
        gid = str(guild_id)
        if gid not in self.dados:
            self.dados[gid] = {"canal_criador_id": None, "salas_ativas": {}}
        if "salas_ativas" not in self.dados[gid]:
            self.dados[gid]["salas_ativas"] = {}
        return self.dados[gid]

    def obter_dono_sala(self, guild_id: int, channel_id: int) -> int | None:
        return self.dados.get(str(guild_id), {}).get("salas_ativas", {}).get(str(channel_id))

    def _criar_embed_painel(self, membro: discord.Member, canal: discord.VoiceChannel) -> discord.Embed:
        embed = discord.Embed(
            title="🎧  SALA TEMPORÁRIA CRIADA",
            description=(
                f"> Olá {membro.mention}, bem-vindo à sua sala exclusiva **{canal.name}**!\n"
                "> Use os botões abaixo para gerenciar sua call em tempo real.\n\n"
                "• 🔒 **Trancar / Abrir:** Impede ou libera a entrada de novos membros.\n"
                "• ✏️ **Renomear:** Altera o nome da sua sala.\n"
                "• 👥 **Limite:** Define quantas pessoas cabem na call.\n"
                "• 🚫 **Expulsar:** Desconecta algum usuário indesejado.\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text="A sala é removida automaticamente quando ficar vazia.")
        return embed

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return

        guild = member.guild
        gdata = self.dados.get(str(guild.id))
        if not gdata:
            return

        # 1. Verifica se saiu de uma sala temporária e ela ficou vazia
        if before.channel and str(before.channel.id) in gdata.get("salas_ativas", {}):
            if len(before.channel.members) == 0:
                gdata["salas_ativas"].pop(str(before.channel.id), None)
                salvar_j2c(self.dados)
                try:
                    nome_sala_antiga = before.channel.name
                    await before.channel.delete(reason="Sala temporária Join to Create vazia")
                    cog_logs = self.bot.get_cog("Logs")
                    if cog_logs and hasattr(cog_logs, "enviar_log"):
                        embed_j2c_del = discord.Embed(
                            title="🗑️ Call Temporária Encerrada (J2C)",
                            description=f"A sala `{nome_sala_antiga}` foi removida por ficar vazia.",
                            color=Cores.AVISO,
                        )
                        embed_j2c_del.timestamp = discord.utils.utcnow()
                        await cog_logs.enviar_log(guild, embed_j2c_del, categoria="call")
                except Exception:
                    pass

        # 2. Verifica se entrou no canal criador (Join to Create)
        criador_id = gdata.get("canal_criador_id")
        if after.channel and criador_id and after.channel.id == criador_id:
            categoria = after.channel.category
            overwrites = {
                member: discord.PermissionOverwrite(connect=True, speak=True, move_members=True),
                guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True, move_members=True),
            }
            try:
                nova_sala = await guild.create_voice_channel(
                    name=f"🎧・{member.display_name[:25]}",
                    category=categoria,
                    overwrites=overwrites,
                    reason=f"Join to Create aberto por {member.name}",
                )
                gdata.setdefault("salas_ativas", {})[str(nova_sala.id)] = member.id
                salvar_j2c(self.dados)

                await member.move_to(nova_sala, reason="Movido para sala temporária")
                cog_logs = self.bot.get_cog("Logs")
                if cog_logs and hasattr(cog_logs, "enviar_log"):
                    embed_j2c = discord.Embed(
                        title="🎧 Call Temporária Criada (J2C)",
                        description=f"{member.mention} criou e entrou na call {nova_sala.mention}.",
                        color=Cores.INFO,
                    )
                    embed_j2c.timestamp = discord.utils.utcnow()
                    await cog_logs.enviar_log(guild, embed_j2c, categoria="call")
                try:
                    await nova_sala.send(
                        content=member.mention,
                        embed=self._criar_embed_painel(member, nova_sala),
                        view=ViewPainelJ2C(self),
                    )
                except Exception:
                    pass
            except Exception as e:
                print(f"⚠️ Erro no Join to Create em {guild.name}: {e}")

    @app_commands.command(
        name="j2c_configurar",
        description="Configura o canal criador de salas temporárias automáticas (Join to Create)."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(
        canal_voz="Canal de voz existente que criará salas (vazio = cria automaticamente)",
        desativar="Defina True para desativar o Join to Create"
    )
    async def j2c_configurar(
        self,
        interaction: discord.Interaction,
        canal_voz: Optional[discord.VoiceChannel] = None,
        desativar: bool = False,
    ):
        if not interaction.user.guild_permissions.manage_channels and not tem_permissao_acao(interaction, "canais"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de `Gerenciar Canais` ou cargo autorizado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        gdata = self._garantir_guild(interaction.guild.id)

        if desativar:
            gdata["canal_criador_id"] = None
            salvar_j2c(self.dados)
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="🗑️ Join to Create Desativado", description="O sistema de salas temporárias foi desligado.", color=Cores.SUCESSO),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        if canal_voz is None:
            try:
                categoria = discord.utils.get(interaction.guild.categories, name="🔊・SALAS TEMPORÁRIAS")
                if not categoria:
                    categoria = await interaction.guild.create_category("🔊・SALAS TEMPORÁRIAS")
                canal_voz = await interaction.guild.create_voice_channel(
                    name="➕ Criar Sala",
                    category=categoria,
                    reason=f"Join to Create configurado por {interaction.user.name}",
                )
            except discord.Forbidden:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Sem Permissão", description="O bot precisa da permissão `Gerenciar Canais` para criar a categoria/canal.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        gdata["canal_criador_id"] = canal_voz.id
        salvar_j2c(self.dados)

        embed = discord.Embed(
            title="🎧  JOIN TO CREATE ATIVADO!",
            description=(
                f"O canal {canal_voz.mention} agora é o gerador automático de salas temporárias!\n\n"
                "• Qualquer membro que entrar nele receberá uma call privada instantânea.\n"
                "• Quando todos saírem, a call é apagada automaticamente."
            ),
            color=Cores.SUCESSO,
        )
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    @app_commands.command(
        name="call",
        description="Abre o painel de controle da sua sala de voz temporária atual."
    )
    @app_commands.guild_only()
    async def call(self, interaction: discord.Interaction):
        voice = getattr(interaction.user, "voice", None)
        if not voice or not isinstance(voice.channel, discord.VoiceChannel):
            await responder_interacao(interaction, "⚠️ Conecte-se à sua sala temporária primeiro!", ephemeral=True)
            return

        dono_id = self.obter_dono_sala(interaction.guild.id, voice.channel.id)
        if dono_id != interaction.user.id and not interaction.user.guild_permissions.manage_channels:
            await responder_interacao(interaction, "❌ Você não é o criador desta sala.", ephemeral=True)
            return

        await responder_interacao(
            interaction,
            embed=self._criar_embed_painel(interaction.user, voice.channel),
            view=ViewPainelJ2C(self),
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(JoinToCreate(bot))
