import json
import time
from pathlib import Path
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import (
    Cores,
    TEMPO_DELETE_VIP,
    VIP_CARGOS,
    VIP_CATEGORIA_CALLS,
    VIP_CORES,
    VIP_LIMITES_AMIGOS,
)
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_DADOS_VIP = Path(__file__).resolve().parent.parent / "data" / "vips.json"


def carregar_dados_vips() -> dict:
    """Carrega os dados persistentes dos membros VIP do JSON."""
    if not ARQUIVO_DADOS_VIP.exists():
        return {}
    try:
        with open(ARQUIVO_DADOS_VIP, "r", encoding="utf-8") as f:
            dados = json.load(f)
            return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def salvar_dados_vips(dados: dict):
    """Salva os dados persistentes dos membros VIP no JSON."""
    ARQUIVO_DADOS_VIP.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_DADOS_VIP, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


# ========================================================
# MODAL: CONFIGURAR CARGO VIP PESSOAL (NOME E COR)
# ========================================================
class ModalConfigurarCargoVIP(discord.ui.Modal, title="🏷️ Configurar Meu Cargo VIP"):
    def __init__(self, cog: "VIP", nome_atual: str = "", cor_atual: str = ""):
        super().__init__()
        self.cog = cog

        self.nome_input = discord.ui.TextInput(
            label="Nome do Seu Cargo",
            placeholder="Ex: › Espectro Lunar",
            default=nome_atual[:64],
            required=True,
            max_length=64,
        )
        self.cor_input = discord.ui.TextInput(
            label="Cor do Cargo (Hexadecimal)",
            placeholder="Ex: #FF0055 ou #00C3FF",
            default=(cor_atual or "#FF0055")[:7],
            required=False,
            max_length=7,
        )
        self.add_item(self.nome_input)
        self.add_item(self.cor_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        membro = interaction.user
        if not guild or not isinstance(membro, discord.Member):
            return

        nivel = self.cog.obter_nivel_vip(membro)
        if not nivel:
            embed_erro = discord.Embed(
                title="❌ Recurso Exclusivo",
                description="Você precisa possuir um plano **VIP** ativo para personalizar seu cargo.",
                color=Cores.ERRO,
            )
            await interaction.followup.send(embed=embed_erro, ephemeral=True)
            return

        nome = self.nome_input.value.strip()
        cor_hex = (self.cor_input.value or "").strip()

        cor = VIP_CORES.get(nivel, discord.Color.default())
        if cor_hex:
            if not cor_hex.startswith("#"):
                cor_hex = f"#{cor_hex}"
            try:
                cor = discord.Color.from_str(cor_hex)
            except ValueError:
                pass

        guild_id_str = str(guild.id)
        user_id_str = str(membro.id)
        dados_guild = self.cog.dados_vips.setdefault(guild_id_str, {})
        dados_user = dados_guild.setdefault(user_id_str, {})

        cargo_id = dados_user.get("cargo_id")
        cargo_existente = guild.get_role(cargo_id) if cargo_id else None

        try:
            if cargo_existente:
                await cargo_existente.edit(
                    name=nome,
                    color=cor,
                    reason=f"Cargo VIP editado por {membro.name}",
                )
                if cargo_existente not in membro.roles:
                    await membro.add_roles(cargo_existente)
                cargo_final = cargo_existente
            else:
                novo_cargo = await guild.create_role(
                    name=nome,
                    color=cor,
                    reason=f"Cargo VIP criado por {membro.name}",
                )
                await membro.add_roles(novo_cargo)
                dados_user["cargo_id"] = novo_cargo.id
                dados_user.setdefault("amigos", [])
                salvar_dados_vips(self.cog.dados_vips)
                cargo_final = novo_cargo

            try:
                cargo_base = None
                cargo_plano_id = dados_user.get("cargo_plano_id")
                if cargo_plano_id:
                    cargo_base = guild.get_role(cargo_plano_id)
                if not cargo_base:
                    for nome_b in ("VIP Diamante", "VIP Gold", "VIP Prata"):
                        r_b = discord.utils.get(guild.roles, name=nome_b)
                        if r_b and r_b in membro.roles:
                            cargo_base = r_b
                            break

                pos_alvo = (
                    max(1, cargo_base.position - 1)
                    if cargo_base
                    else max(1, guild.me.top_role.position - 1)
                )
                await guild.edit_role_positions({cargo_final: pos_alvo})
            except Exception:
                pass

            embed_sucesso = discord.Embed(
                title="✨  CARGO VIP ATUALIZADO",
                description=(
                    f"Seu cargo pessoal {cargo_final.mention} foi salvo com sucesso!\n"
                    "──────────────────────────────────────────────"
                ),
                color=cor,
            )
            embed_sucesso.add_field(name="🏷️  Nome", value=f"`{cargo_final.name}`", inline=True)
            embed_sucesso.add_field(name="🎨  Cor Hex", value=f"`{str(cargo_final.color)}`", inline=True)
            embed_sucesso.add_field(
                name="💡  Dica Extra",
                value="Use o botão **'🎨 Ícone do Cargo'** para colocar qualquer emoji do servidor como badge!",
                inline=False,
            )
            await interaction.followup.send(embed=embed_sucesso, ephemeral=True)

        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente",
                    description="O bot não tem permissão de `Gerenciar Cargos` ou o cargo está acima do cargo do bot.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Erro ao Atualizar",
                    description=f"Não foi possível salvar seu cargo:\n`{e}`",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )


# ========================================================
# MODAL: CONFIGURAR CALL VIP (NOME E LIMITE)
# ========================================================
class ModalConfigurarCallVIP(discord.ui.Modal, title="🔊 Configurar Minha Call VIP"):
    def __init__(self, cog: "VIP", nome_sugerido: str = "", limite_atual: int = 0):
        super().__init__()
        self.cog = cog

        self.nome_input = discord.ui.TextInput(
            label="Nome da Sala de Voz",
            placeholder="Ex: 🔊・Call VIP",
            default=nome_sugerido[:32],
            required=True,
            max_length=32,
        )
        self.limite_input = discord.ui.TextInput(
            label="Limite de Pessoas (0 = Ilimitado)",
            placeholder="Digite de 0 a 99",
            default=str(limite_atual),
            required=False,
            max_length=2,
        )
        self.add_item(self.nome_input)
        self.add_item(self.limite_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        membro = interaction.user
        if not guild or not isinstance(membro, discord.Member):
            return

        nivel = self.cog.obter_nivel_vip(membro)
        if not nivel:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Recurso Exclusivo",
                    description="Você precisa possuir um plano **VIP** ativo para criar calls privadas.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        guild_id_str = str(guild.id)
        user_id_str = str(membro.id)
        dados_guild = self.cog.dados_vips.setdefault(guild_id_str, {})
        dados_user = dados_guild.setdefault(user_id_str, {})

        cargo_id = dados_user.get("cargo_id")
        cargo_pessoal = guild.get_role(cargo_id) if cargo_id else None

        nome_call = self.nome_input.value.strip()[:32]
        limite_str = (self.limite_input.value or "0").strip()
        try:
            limite = max(0, min(99, int(limite_str)))
        except ValueError:
            limite = 0

        categoria = self.cog.obter_categoria_call_vip(guild, dados_user)
        if not categoria:
            try:
                categoria = await guild.create_category(name="👑・ÁREA VIP")
            except discord.Forbidden:
                await interaction.followup.send(
                    embed=discord.Embed(
                        title="❌ Permissão Insuficiente",
                        description="O bot não tem permissão para criar categorias de canais.",
                        color=Cores.ERRO,
                    ),
                    ephemeral=True,
                )
                return

        perm_mod = bool(dados_user.get("perm_call_mod", nivel in ("gold", "diamante")))
        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(connect=False, speak=False, view_channel=True),
            membro: discord.PermissionOverwrite(
                connect=True,
                speak=True,
                stream=True,
                mute_members=perm_mod,
                deafen_members=perm_mod,
                move_members=perm_mod,
                manage_channels=True,
                view_channel=True,
            ),
            guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True, move_members=True),
        }
        if cargo_pessoal:
            overwrites[cargo_pessoal] = discord.PermissionOverwrite(connect=True, speak=True, stream=True, view_channel=True)

        call_salva_id = dados_user.get("call_id") or dados_user.get("canal_voz_id")
        canal_existente = guild.get_channel(call_salva_id) if call_salva_id else None

        if isinstance(canal_existente, discord.VoiceChannel):
            try:
                # Preserva convidados individuais já adicionados antes
                for alvo, ow in canal_existente.overwrites.items():
                    if isinstance(alvo, discord.Member) and alvo.id != membro.id and ow.connect:
                        overwrites[alvo] = ow

                await canal_existente.edit(
                    name=nome_call,
                    user_limit=limite,
                    category=categoria,
                    overwrites=overwrites,
                )
                dados_user["call_id"] = canal_existente.id
                salvar_dados_vips(self.cog.dados_vips)

                embed_up = discord.Embed(
                    title="🔊  CALL VIP ATUALIZADA",
                    description=f"Sua call permanente {canal_existente.mention} foi atualizada!\n──────────────────────────────────────────────",
                    color=VIP_CORES.get(nivel, Cores.SUCESSO),
                )
                embed_up.add_field(name="🏷️  Nome", value=f"`{nome_call}`", inline=True)
                embed_up.add_field(name="📁  Categoria", value=f"`{categoria.name}`", inline=True)
                embed_up.add_field(name="👥  Limite", value=f"`{limite if limite > 0 else 'Ilimitado'}`", inline=True)
                await interaction.followup.send(embed=embed_up, ephemeral=True)
                return
            except Exception:
                pass

        try:
            canal_voz = await guild.create_voice_channel(
                name=nome_call,
                category=categoria,
                user_limit=limite,
                overwrites=overwrites,
                reason=f"Call VIP permanente criada por {membro.name}",
            )
            dados_user["call_id"] = canal_voz.id
            salvar_dados_vips(self.cog.dados_vips)

            limite_txt = f"{limite} pessoas" if limite > 0 else "Ilimitado"
            acesso_txt = (
                f"Você e quem tiver seu cargo {cargo_pessoal.mention} (ou convidados via **Gerenciar Minha Call**)."
                if cargo_pessoal
                else "Você e amigos convidados no botão **'🎛️ Gerenciar Minha Call'**!"
            )

            embed_sucesso = discord.Embed(
                title="🔊  CALL VIP PRIVADA CRIADA",
                description=f"Sua sala de voz permanente {canal_voz.mention} está ativa!\n──────────────────────────────────────────────",
                color=VIP_CORES.get(nivel, Cores.SUCESSO),
            )
            embed_sucesso.add_field(name="📁  Categoria", value=f"`{categoria.name}`", inline=True)
            embed_sucesso.add_field(name="👥  Limite", value=f"`{limite_txt}`", inline=True)
            embed_sucesso.add_field(name="🔒  Controle de Acesso", value=acesso_txt, inline=False)
            await interaction.followup.send(embed=embed_sucesso, ephemeral=True)

        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Permissão Negada",
                    description="O bot não possui permissão para criar canais de voz no servidor.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Erro ao Criar Call",
                    description=f"Ocorreu um erro:\n`{e}`",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )


# ========================================================
# SUB-VIEW: GERENCIAR CALL VIP PRIVADA
# ========================================================
class ViewGerenciarCallVIP(discord.ui.View):
    def __init__(self, cog: "VIP", canal: discord.VoiceChannel, autor_id: int):
        super().__init__(timeout=120)
        self.cog = cog
        self.canal = canal
        self.autor_id = autor_id

        sel_convidar = discord.ui.UserSelect(
            placeholder="✅ Permitir entrada de um amigo na call...",
            min_values=1,
            max_values=1,
            row=1,
        )
        sel_convidar.callback = self._convidar
        self.add_item(sel_convidar)

        sel_remover = discord.ui.UserSelect(
            placeholder="🚪 Remover/desconectar membro da call...",
            min_values=1,
            max_values=1,
            row=2,
        )
        sel_remover.callback = self._remover
        self.add_item(sel_remover)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message("❌ Apenas o dono da call pode controlá-la.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Trancar / Destrancar", emoji="🔒", style=discord.ButtonStyle.secondary, row=0)
    async def btn_lock(self, interaction: discord.Interaction, button: discord.ui.Button):
        ow_padrao = self.canal.overwrites_for(self.canal.guild.default_role)
        estava_fechada = ow_padrao.connect is False
        ow_padrao.connect = True if estava_fechada else False
        await self.canal.set_permissions(self.canal.guild.default_role, overwrite=ow_padrao)
        estado = "🔓 **aberta** para todos conectarem" if estava_fechada else "🔒 **trancada** apenas para VIP/convidados"
        await responder_interacao(interaction, f"Call {self.canal.mention} agora está {estado}.", ephemeral=True)

    @discord.ui.button(label="Ocultar / Mostrar", emoji="👁️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_hide(self, interaction: discord.Interaction, button: discord.ui.Button):
        ow_padrao = self.canal.overwrites_for(self.canal.guild.default_role)
        estava_oculta = ow_padrao.view_channel is False
        ow_padrao.view_channel = True if estava_oculta else False
        await self.canal.set_permissions(self.canal.guild.default_role, overwrite=ow_padrao)
        estado = "👁️ **visível** na lista de canais" if estava_oculta else "🙈 **oculta** para não convidados"
        await responder_interacao(interaction, f"Call {self.canal.mention} agora está {estado}.", ephemeral=True)

    @discord.ui.button(label="Editar Nome/Limite", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_editar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(
            ModalConfigurarCallVIP(self.cog, self.canal.name, self.canal.user_limit)
        )

    async def _convidar(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        if not vals or not interaction.guild:
            return
        membro = interaction.guild.get_member(int(vals[0]))
        if not membro:
            await responder_interacao(interaction, "❌ Membro não encontrado.", ephemeral=True)
            return
        await self.canal.set_permissions(
            membro,
            view_channel=True,
            connect=True,
            speak=True,
            stream=True,
        )
        await responder_interacao(interaction, f"✅ {membro.mention} recebeu permissão para entrar em {self.canal.mention}!", ephemeral=True)

    async def _remover(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        if not vals or not interaction.guild:
            return
        membro = interaction.guild.get_member(int(vals[0]))
        if not membro:
            await responder_interacao(interaction, "❌ Membro não encontrado.", ephemeral=True)
            return
        if membro.id == self.autor_id:
            await responder_interacao(interaction, "❌ Você não pode remover a si mesmo.", ephemeral=True)
            return
        await self.canal.set_permissions(membro, view_channel=False, connect=False)
        if membro.voice and membro.voice.channel and membro.voice.channel.id == self.canal.id:
            try:
                await membro.move_to(None, reason=f"Removido da call VIP por {interaction.user.name}")
            except discord.HTTPException:
                pass
        await responder_interacao(interaction, f"🚪 {membro.mention} foi removido da sua call {self.canal.mention}.", ephemeral=True)


# ========================================================
# SELECT / VIEW: ESCOLHER EMOJI DO SERVIDOR PARA O CARGO
# ========================================================
class SelectEmojiCargo(discord.ui.Select):
    def __init__(self, cog: "VIP", emojis_servidor: list[discord.Emoji]):
        self.cog = cog
        opcoes = [
            discord.SelectOption(
                label=em.name[:50],
                value=str(em.id),
                emoji=em,
                description="Emoji personalizado do servidor",
            )
            for em in emojis_servidor[:25]
        ]
        super().__init__(
            placeholder="Selecione um emoji do servidor para o seu cargo...",
            min_values=1,
            max_values=1,
            options=opcoes,
            custom_id="select_emoji_cargo_vip",
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        membro = interaction.user
        if not guild:
            return

        emoji_id = int(self.values[0])
        emoji_obj = discord.utils.get(guild.emojis, id=emoji_id)
        if not emoji_obj:
            await interaction.followup.send("❌ Emoji não encontrado.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(guild.id), {}).get(str(membro.id), {})
        cargo_id = dados_user.get("cargo_id")
        cargo = guild.get_role(cargo_id) if cargo_id else None

        if not cargo:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="⚠️ Cargo Não Encontrado",
                    description="Crie seu cargo primeiro no botão **'🏷️ Configurar Cargo'**!",
                    color=Cores.AVISO,
                ),
                ephemeral=True,
            )
            return

        try:
            img_bytes = await emoji_obj.read()
            await cargo.edit(display_icon=img_bytes, reason=f"Ícone VIP definido por {membro.name}")
            embed_sucesso = discord.Embed(
                title="🎨  ÍCONE DO CARGO APLICADO",
                description=(
                    f"O emoji {emoji_obj} foi definido como ícone do seu cargo {cargo.mention}!\n"
                    "──────────────────────────────────────────────"
                ),
                color=cargo.color if cargo.color.value != 0 else Cores.SUCESSO,
            )
            embed_sucesso.set_thumbnail(url=emoji_obj.url)
            await interaction.followup.send(embed=embed_sucesso, ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente ou Nível de Boost",
                    description="O servidor precisa ter **Boost Nível 2** para ícones em cargos e o bot deve estar acima do cargo.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Erro ao Aplicar Ícone",
                    description=f"Erro:\n`{e}`",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )


class ViewEscolherEmojiCargo(discord.ui.View):
    def __init__(self, cog: "VIP", emojis_servidor: list[discord.Emoji], autor_id: int):
        super().__init__(timeout=90)
        self.autor_id = autor_id
        self.add_item(SelectEmojiCargo(cog, emojis_servidor))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message("❌ Apenas você pode escolher o emoji.", ephemeral=True)
            return False
        return True


# ========================================================
# VIEWS: GERENCIAR AMIGOS (CARGO PESSOAL & CARGO ESPECIAL EX: @First Lady)
# ========================================================
class ViewAmigosVIP(discord.ui.View):
    def __init__(self, cog: "VIP", guild: discord.Guild, autor: discord.Member, modo_especial: bool = False):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild
        self.autor = autor
        self.modo_especial = modo_especial

        sel_add = discord.ui.UserSelect(
            placeholder=(
                "➕ Selecione um amigo para dar o cargo especial..."
                if modo_especial
                else "➕ Selecione um amigo para receber seu cargo pessoal..."
            ),
            min_values=1,
            max_values=1,
            row=0,
        )
        sel_add.callback = self._adicionar
        self.add_item(sel_add)

        dados_user = cog.dados_vips.get(str(guild.id), {}).get(str(autor.id), {})
        chave_lista = "amigos_cargo_especial" if modo_especial else "amigos"
        atuais = dados_user.get(chave_lista, [])

        if atuais:
            opcoes_rem = []
            for aid in atuais[:25]:
                m = guild.get_member(aid)
                nome = m.display_name if m else f"Usuário {aid}"
                opcoes_rem.append(
                    discord.SelectOption(
                        label=f"Remover {nome}"[:100],
                        value=str(aid),
                        emoji="❌",
                    )
                )
            sel_rem = discord.ui.Select(
                placeholder="❌ Escolha quem remover da vaga...",
                options=opcoes_rem,
                row=1,
            )
            sel_rem.callback = self._remover
            self.add_item(sel_rem)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor.id:
            await interaction.response.send_message("❌ Apenas você pode gerenciar seus amigos VIP.", ephemeral=True)
            return False
        return True

    def _obter_cargo_e_limite(self, dados_user: dict) -> tuple[Optional[discord.Role], int, str]:
        if self.modo_especial:
            cid = dados_user.get("cargo_amigo_id")
            lim = int(dados_user.get("limite_cargo_amigo", 1))
            return (self.guild.get_role(cid) if cid else None), lim, "amigos_cargo_especial"

        cid = dados_user.get("cargo_id")
        lim = self.cog.obter_limite_amigos(self.autor)
        return (self.guild.get_role(cid) if cid else None), lim, "amigos"

    async def _adicionar(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        vals = (interaction.data or {}).get("values", [])
        if not vals:
            return
        amigo = self.guild.get_member(int(vals[0]))
        if not amigo:
            await interaction.followup.send("❌ Membro não encontrado no servidor.", ephemeral=True)
            return
        if amigo.id == self.autor.id or amigo.bot:
            await interaction.followup.send("❌ Selecione outro membro humano do servidor.", ephemeral=True)
            return

        if not self.cog.obter_nivel_vip(self.autor):
            await interaction.followup.send("❌ Você não possui um VIP ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.setdefault(str(self.guild.id), {}).setdefault(str(self.autor.id), {})
        cargo, limite, chave_lista = self._obter_cargo_e_limite(dados_user)

        if not cargo:
            msg_erro = (
                "⚠️ Cargo especial de amigo não configurado neste plano."
                if self.modo_especial
                else "❌ Crie seu cargo pessoal primeiro no botão **'🏷️ Configurar Cargo'**!"
            )
            await interaction.followup.send(msg_erro, ephemeral=True)
            return

        atuais = dados_user.setdefault(chave_lista, [])
        if amigo.id in atuais:
            await interaction.followup.send(f"⚠️ {amigo.mention} já está na sua lista!", ephemeral=True)
            return
        if len(atuais) >= limite:
            await interaction.followup.send(
                f"⚠️ Limite atingido (`{len(atuais)}/{limite}`)! Remova alguém antes para liberar vaga.",
                ephemeral=True,
            )
            return

        try:
            await amigo.add_roles(cargo, reason=f"Cargo VIP compartilhado por {self.autor.name}")
            atuais.append(amigo.id)
            salvar_dados_vips(self.cog.dados_vips)
            await interaction.followup.send(
                f"✅ {cargo.mention} atribuído a {amigo.mention}! (`{len(atuais)}/{limite}` vagas usadas)",
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send("❌ Sem permissão para gerenciar este cargo.", ephemeral=True)

    async def _remover(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        vals = (interaction.data or {}).get("values", [])
        if not vals:
            return
        alvo_id = int(vals[0])
        dados_user = self.cog.dados_vips.setdefault(str(self.guild.id), {}).setdefault(str(self.autor.id), {})
        cargo, limite, chave_lista = self._obter_cargo_e_limite(dados_user)
        atuais = dados_user.setdefault(chave_lista, [])

        if alvo_id in atuais:
            atuais.remove(alvo_id)
            salvar_dados_vips(self.cog.dados_vips)

        alvo = self.guild.get_member(alvo_id)
        if alvo and cargo and cargo in alvo.roles:
            try:
                await alvo.remove_roles(cargo, reason=f"Vaga VIP removida por {self.autor.name}")
            except discord.HTTPException:
                pass

        await interaction.followup.send(
            f"✅ <@{alvo_id}> removido! (`{len(atuais)}/{limite}` vagas ocupadas)",
            ephemeral=True,
        )


# ========================================================
# VIEW PRINCIPAL DO USUÁRIO VIP (/vip)
# ========================================================
class ViewPainelUsuarioVIP(discord.ui.View):
    def __init__(self, cog: "VIP", membro: discord.Member):
        super().__init__(timeout=180)
        self.cog = cog
        self.membro = membro

        dados_user = cog.dados_vips.get(str(membro.guild.id), {}).get(str(membro.id), {})
        if not dados_user.get("cargo_amigo_id"):
            for item in list(self.children):
                if getattr(item, "custom_id", "") == "vip_btn_cargo_especial":
                    self.remove_item(item)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.membro.id:
            await interaction.response.send_message(
                "❌ Este painel de controle VIP pertence a outro membro.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Configurar Cargo", style=discord.ButtonStyle.primary, emoji="🏷️", row=0)
    async def botao_cargo(self, interaction: discord.Interaction, button: discord.ui.Button):
        nivel = self.cog.obter_nivel_vip(self.membro)
        if not nivel:
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(interaction.guild.id), {}).get(str(self.membro.id), {})
        cargo_id = dados_user.get("cargo_id")
        cargo = interaction.guild.get_role(cargo_id) if cargo_id else None
        nome_atual = cargo.name if cargo else f"VIP de {self.membro.display_name}"
        cor_atual = str(cargo.color) if cargo and cargo.color.value != 0 else ""

        await interaction.response.send_modal(ModalConfigurarCargoVIP(self.cog, nome_atual, cor_atual))

    @discord.ui.button(label="Ícone do Cargo", style=discord.ButtonStyle.secondary, emoji="🎨", row=0)
    async def botao_icone_cargo(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.cog.obter_nivel_vip(self.membro):
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        emojis_servidor = [e for e in interaction.guild.emojis if not e.animated] or list(interaction.guild.emojis)
        if not emojis_servidor:
            await interaction.response.send_message(
                "⚠️ Este servidor ainda não possui emojis personalizados.",
                ephemeral=True,
            )
            return

        embed_escolha = discord.Embed(
            title="🎨  ESCOLHA O ÍCONE DO SEU CARGO",
            description="Selecione abaixo qual emoji do servidor deseja colocar no seu cargo VIP:",
            color=Cores.INFO,
        )
        await interaction.response.send_message(
            embed=embed_escolha,
            view=ViewEscolherEmojiCargo(self.cog, emojis_servidor, self.membro.id),
            ephemeral=True,
        )

    @discord.ui.button(label="Criar / Editar Call", style=discord.ButtonStyle.success, emoji="🔊", row=0)
    async def botao_call(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.cog.obter_nivel_vip(self.membro):
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(interaction.guild.id), {}).get(str(self.membro.id), {})
        call_id = dados_user.get("call_id") or dados_user.get("canal_voz_id")
        canal_atual = interaction.guild.get_channel(call_id) if call_id else None
        nome_sugerido = canal_atual.name if isinstance(canal_atual, discord.VoiceChannel) else f"🔊・{self.membro.display_name}"
        lim_atual = canal_atual.user_limit if isinstance(canal_atual, discord.VoiceChannel) else 0
        await interaction.response.send_modal(ModalConfigurarCallVIP(self.cog, nome_sugerido, lim_atual))

    @discord.ui.button(label="Gerenciar Minha Call", style=discord.ButtonStyle.secondary, emoji="🎛️", row=1)
    async def botao_gerenciar_call(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.cog.obter_nivel_vip(self.membro):
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(interaction.guild.id), {}).get(str(self.membro.id), {})
        call_id = dados_user.get("call_id") or dados_user.get("canal_voz_id")
        canal_voz = interaction.guild.get_channel(call_id) if call_id else None
        if not isinstance(canal_voz, discord.VoiceChannel):
            await interaction.response.send_message(
                "⚠️ Você ainda não criou sua call! Clique primeiro em **'🔊 Criar / Editar Call'**.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"🎛️ Controles da sua sala privada {canal_voz.mention}:",
            view=ViewGerenciarCallVIP(self.cog, canal_voz, self.membro.id),
            ephemeral=True,
        )

    @discord.ui.button(label="Amigos do VIP", style=discord.ButtonStyle.secondary, emoji="👥", row=1)
    async def botao_amigos(self, interaction: discord.Interaction, button: discord.ui.Button):
        nivel = self.cog.obter_nivel_vip(self.membro)
        if not nivel:
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(interaction.guild.id), {}).get(str(self.membro.id), {})
        amigos_atuais = dados_user.get("amigos", [])
        limite = self.cog.obter_limite_amigos(self.membro)
        lista_txt = [f"<@{aid}>" for aid in amigos_atuais]
        amigos_desc = ", ".join(lista_txt) if lista_txt else "*Nenhum amigo adicionado ainda*"

        embed_amigos = discord.Embed(
            title="👥  AMIGOS DO SEU CARGO PESSOAL",
            description=(
                f"🔹 **Limite:** `{len(amigos_atuais)}/{limite}` amigo(s)\n"
                f"🔹 **Atuais:** {amigos_desc}\n\n"
                "Adicione ou remova amigos abaixo:"
            ),
            color=Cores.PADRAO,
        )
        await interaction.response.send_message(
            embed=embed_amigos,
            view=ViewAmigosVIP(self.cog, interaction.guild, self.membro, modo_especial=False),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Cargo Especial Amigos",
        style=discord.ButtonStyle.secondary,
        emoji="👑",
        row=1,
        custom_id="vip_btn_cargo_especial",
    )
    async def botao_cargo_especial(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.cog.obter_nivel_vip(self.membro):
            await interaction.response.send_message("❌ Você não possui um plano **VIP** ativo.", ephemeral=True)
            return

        dados_user = self.cog.dados_vips.get(str(interaction.guild.id), {}).get(str(self.membro.id), {})
        cargo_esp_id = dados_user.get("cargo_amigo_id")
        cargo_esp = interaction.guild.get_role(cargo_esp_id) if cargo_esp_id else None
        if not cargo_esp:
            await interaction.response.send_message("⚠️ Cargo especial não configurado.", ephemeral=True)
            return

        amigos_esp = dados_user.get("amigos_cargo_especial", [])
        limite = int(dados_user.get("limite_cargo_amigo", 1))
        desc_lista = ", ".join(f"<@{a}>" for a in amigos_esp) if amigos_esp else "*Ninguém ainda*"

        embed_esp = discord.Embed(
            title=f"👑  ENTREGAR {cargo_esp.name.upper()}",
            description=(
                f"Seu plano permite entregar {cargo_esp.mention} para até **{limite}** pessoa(s)!\n"
                f"🔹 **Vagas ocupadas:** `{len(amigos_esp)}/{limite}`\n"
                f"🔹 **Atuais:** {desc_lista}"
            ),
            color=cargo_esp.color if cargo_esp.color.value else Cores.VIP,
        )
        await interaction.response.send_message(
            embed=embed_esp,
            view=ViewAmigosVIP(self.cog, interaction.guild, self.membro, modo_especial=True),
            ephemeral=True,
        )


# ========================================================
# VIEW PAINEL DE CONTROLE DE VIPS (/painelvip - ADMIN / STAFF)
# ========================================================
class ViewPainelGestaoVIP(discord.ui.View):
    def __init__(self, cog: "VIP", autor: discord.Member):
        super().__init__(timeout=180)
        self.cog = cog
        self.autor = autor

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Apenas quem abriu o painel pode interagir.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Criar Categoria VIP", style=discord.ButtonStyle.primary, emoji="📁")
    async def botao_criar_categoria_vip(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        cargos_vips = [await self.cog.obter_ou_criar_cargo_vip(guild, n) for n in ("prata", "gold", "diamante")]

        overwrites_cat = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
            guild.me: discord.PermissionOverwrite(view_channel=True, manage_channels=True, manage_roles=True),
        }
        for c in cargos_vips:
            overwrites_cat[c] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                attach_files=True,
                embed_links=True,
                connect=True,
                speak=True,
            )

        nome_categoria = "👑・ÁREA VIP"
        if discord.utils.get(guild.categories, name=nome_categoria):
            await interaction.followup.send(
                embed=discord.Embed(
                    title="⚠️ Categoria VIP Já Existe",
                    description=f"A categoria **{nome_categoria}** já existe!",
                    color=Cores.AVISO,
                ),
                ephemeral=True,
            )
            return

        try:
            await guild.create_category(
                name=nome_categoria,
                overwrites=overwrites_cat,
                reason=f"Categoria VIP criada via /painelvip por {interaction.user.name}",
            )
            await interaction.followup.send(
                embed=discord.Embed(
                    title="✅  CATEGORIA VIP CRIADA",
                    description=f"A categoria privada **{nome_categoria}** foi criada com sucesso!",
                    color=Cores.SUCESSO,
                ),
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send("❌ Sem permissão para criar categorias.", ephemeral=True)

    @discord.ui.button(label="Membros com VIP", style=discord.ButtonStyle.secondary, emoji="👥")
    async def botao_membros_vip(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        vips_por_nivel: dict[str, list[str]] = {"diamante": [], "gold": [], "prata": []}

        for membro in guild.members:
            if membro.bot:
                continue
            nivel = self.cog.obter_nivel_vip(membro)
            if nivel:
                udata = self.cog.dados_vips.get(str(guild.id), {}).get(str(membro.id), {})
                plano = udata.get("plano_nome") or VIP_CARGOS[nivel]
                exp = udata.get("expira_em")
                exp_txt = f" — <t:{exp}:R>" if exp else ""
                vips_por_nivel[nivel].append(f"• {membro.mention} (`{plano}`){exp_txt}")

        total_vips = sum(len(l) for l in vips_por_nivel.values())
        embed_lista = discord.Embed(
            title="💎  MEMBROS VIP DO SERVIDOR",
            description=f"Atualmente há **{total_vips} membro(s)** com VIP ativo:\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        for n, lista in vips_por_nivel.items():
            emoji_plano = "💎" if n == "diamante" else ("🥇" if n == "gold" else "🥈")
            txt = "\n".join(lista[:15]) if lista else "*Nenhum membro*"
            if len(lista) > 15:
                txt += f"\n*...e mais {len(lista) - 15}*"
            embed_lista.add_field(name=f"{emoji_plano}  {VIP_CARGOS[n]} ({len(lista)})", value=txt[:1024], inline=False)

        await interaction.followup.send(embed=embed_lista, ephemeral=True)


# ========================================================
# MODAL / VIEW SET VIP (/setvip)
# ========================================================
class ModalAtribuirVIPDias(discord.ui.Modal):
    def __init__(self, view_pai: "ViewSetVIP", nivel: str):
        self.view_pai = view_pai
        self.nivel = nivel
        super().__init__(title=f"⏳ Duração — {VIP_CARGOS[nivel]}"[:45])

        self.dias_input = discord.ui.TextInput(
            label="Quantidade de Dias do VIP",
            placeholder="Ex: 30, 60, 365 ou 0 = Permanente",
            default="30",
            required=True,
            max_length=5,
        )
        self.add_item(self.dias_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            dias = max(0, int(self.dias_input.value.strip()))
        except ValueError:
            dias = 30
        await self.view_pai.aplicar_vip_com_dias(interaction, self.nivel, dias)


class ViewSetVIP(discord.ui.View):
    def __init__(self, cog: "VIP", membro: discord.Member, autor: discord.Member):
        super().__init__(timeout=60)
        self.cog = cog
        self.membro = membro
        self.autor = autor

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor.id:
            await interaction.response.send_message("❌ Apenas quem executou o comando pode selecionar.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="VIP Prata", style=discord.ButtonStyle.secondary, emoji="🥈")
    async def botao_prata(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ModalAtribuirVIPDias(self, "prata"))

    @discord.ui.button(label="VIP Gold", style=discord.ButtonStyle.success, emoji="🥇")
    async def botao_gold(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ModalAtribuirVIPDias(self, "gold"))

    @discord.ui.button(label="VIP Diamante", style=discord.ButtonStyle.primary, emoji="💎")
    async def botao_diamante(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ModalAtribuirVIPDias(self, "diamante"))

    @discord.ui.button(label="Remover VIP", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def botao_remover(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        removidos = await self.cog.revogar_todos_vips_membro(interaction.guild, self.membro, f"VIP removido por {interaction.user.name}")
        embed = discord.Embed(
            title="🗑️  VIP REMOVIDO",
            description=(
                f"Cargos removidos de {self.membro.mention}: {', '.join(removidos)}"
                if removidos
                else f"{self.membro.mention} não possuía cargos VIP ativos."
            ),
            color=Cores.AVISO,
        )
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(embed=embed, view=self)

    async def aplicar_vip_com_dias(self, interaction: discord.Interaction, nivel: str, dias: int):
        await interaction.response.defer()
        guild = interaction.guild

        for n in ("prata", "gold", "diamante"):
            cargo_antigo = discord.utils.get(guild.roles, name=VIP_CARGOS[n])
            if cargo_antigo and cargo_antigo in self.membro.roles:
                await self.membro.remove_roles(cargo_antigo, reason="Atualização de plano VIP")

        cargo_vip = await self.cog.obter_ou_criar_cargo_vip(guild, nivel)
        await self.membro.add_roles(cargo_vip, reason=f"VIP concedido por {interaction.user.name}")

        udata = self.cog.dados_vips.setdefault(str(guild.id), {}).setdefault(str(self.membro.id), {})
        udata["plano_nome"] = cargo_vip.name
        if dias > 0:
            expira_em = int(time.time()) + (dias * 86400)
            udata["expira_em"] = expira_em
            duracao_txt = f"{dias} dias (<t:{expira_em}:R>)"
        else:
            udata.pop("expira_em", None)
            duracao_txt = "Permanente"
        salvar_dados_vips(self.cog.dados_vips)

        embed_sucesso = discord.Embed(
            title="💎  VIP CONCEDIDO COM SUCESSO",
            description=f"{self.membro.mention} recebeu **{cargo_vip.name}**!\n──────────────────────────────────────────────",
            color=VIP_CORES.get(nivel, Cores.SUCESSO),
        )
        embed_sucesso.add_field(name="🏷️  Cargo", value=cargo_vip.mention, inline=True)
        embed_sucesso.add_field(name="⏳  Duração", value=duracao_txt, inline=True)
        embed_sucesso.add_field(name="🛡️  Moderador", value=interaction.user.mention, inline=True)
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(embed=embed_sucesso, view=self)


# ========================================================
# COG PRINCIPAL VIP
# ========================================================
class VIP(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.dados_vips = carregar_dados_vips()
        self._purge_cooldowns: dict[int, float] = {}
        self.verificar_expiracao_vips.start()

    def cog_unload(self):
        self.verificar_expiracao_vips.cancel()

    def obter_categoria_call_vip(
        self, guild: discord.Guild, dados_user: dict
    ) -> Optional[discord.CategoryChannel]:
        cat_id = dados_user.get("categoria_call_id")
        if cat_id:
            cat = guild.get_channel(cat_id)
            if isinstance(cat, discord.CategoryChannel):
                return cat
        return discord.utils.get(guild.categories, name="👑・ÁREA VIP") or discord.utils.get(
            guild.categories, name=VIP_CATEGORIA_CALLS
        )

    def obter_limite_amigos(self, membro: discord.Member) -> int:
        dados_user = self.dados_vips.get(str(membro.guild.id), {}).get(str(membro.id), {})
        if "limite_amigos" in dados_user and dados_user["limite_amigos"] is not None:
            return max(0, int(dados_user["limite_amigos"]))
        nivel = self.obter_nivel_vip(membro)
        return VIP_LIMITES_AMIGOS.get(nivel or "prata", 1)

    async def revogar_todos_vips_membro(
        self, guild: discord.Guild, membro: Optional[discord.Member], reason: str, user_id: Optional[int] = None
    ) -> list[str]:
        """Remove cargos VIP (fixos e da loja), cargo pessoal, call e cargos especiais dados a amigos."""
        removidos: list[str] = []
        uid = membro.id if membro else user_id
        if not uid:
            return removidos

        g_str = str(guild.id)
        u_str = str(uid)
        udata = self.dados_vips.get(g_str, {}).get(u_str, {})

        if membro:
            for nivel in ("prata", "gold", "diamante"):
                cargo_base = discord.utils.get(guild.roles, name=VIP_CARGOS[nivel])
                if cargo_base and cargo_base in membro.roles:
                    try:
                        await membro.remove_roles(cargo_base, reason=reason)
                        removidos.append(cargo_base.name)
                    except Exception:
                        pass

            cargos_loja = [udata.get("cargo_plano_id"), *(udata.get("cargos_extras_ids") or [])]
            for cid in cargos_loja:
                if not cid:
                    continue
                role = guild.get_role(cid)
                if role and role in membro.roles:
                    try:
                        await membro.remove_roles(role, reason=reason)
                        removidos.append(role.name)
                    except Exception:
                        pass

        # Deleta cargo personalizado
        cargo_id = udata.get("cargo_id")
        if cargo_id:
            cargo_custom = guild.get_role(cargo_id)
            if cargo_custom:
                try:
                    await cargo_custom.delete(reason=reason)
                except Exception:
                    pass

        # Remove cargo especial (ex: @First Lady) dado a amigos
        cargo_esp_id = udata.get("cargo_amigo_id")
        if cargo_esp_id:
            cargo_esp = guild.get_role(cargo_esp_id)
            if cargo_esp:
                for friend_id in udata.get("amigos_cargo_especial") or []:
                    friend = guild.get_member(friend_id)
                    if friend and cargo_esp in friend.roles:
                        try:
                            await friend.remove_roles(cargo_esp, reason=reason)
                        except Exception:
                            pass

        # Deleta call privada VIP
        for chave_call in ("call_id", "canal_voz_id"):
            call_id = udata.get(chave_call)
            if call_id:
                canal_voz = guild.get_channel(call_id)
                if canal_voz:
                    try:
                        await canal_voz.delete(reason=reason)
                    except Exception:
                        pass

        self.dados_vips.get(g_str, {}).pop(u_str, None)
        salvar_dados_vips(self.dados_vips)
        return removidos

    @tasks.loop(minutes=5)
    async def verificar_expiracao_vips(self):
        agora = int(time.time())
        for guild_id_str, users in list(self.dados_vips.items()):
            try:
                guild = self.bot.get_guild(int(guild_id_str))
            except Exception:
                continue
            if not guild:
                continue

            for user_id_str, udata in list(users.items()):
                expira_em = udata.get("expira_em")
                if not expira_em or agora < expira_em:
                    continue

                uid = int(user_id_str)
                membro = guild.get_member(uid)
                await self.revogar_todos_vips_membro(guild, membro, reason="VIP expirado", user_id=uid)

                if membro:
                    try:
                        emb = discord.Embed(
                            title="⌛ Seu Plano VIP Expirou",
                            description=(
                                f"Olá {membro.name}, seu plano VIP em **{guild.name}** chegou ao fim.\n"
                                "Seus privilégios, cargo personalizado e call privada foram removidos.\n"
                                "Renove pela loja VIP do servidor quando quiser!"
                            ),
                            color=Cores.AVISO,
                        )
                        await membro.send(embed=emb)
                    except Exception:
                        pass

                cog_logs = self.bot.get_cog("Logs")
                if cog_logs and hasattr(cog_logs, "enviar_log"):
                    emb_log = discord.Embed(
                        title="⌛ VIP Expirado",
                        description=f"O plano VIP de <@{user_id_str}> expirou e foi revogado.",
                        color=Cores.AVISO,
                    )
                    try:
                        await cog_logs.enviar_log(guild, emb_log, categoria="operacoes")
                    except Exception:
                        pass

    @verificar_expiracao_vips.before_loop
    async def before_verificar(self):
        await self.bot.wait_until_ready()

    def obter_nivel_vip(self, membro: discord.Member) -> str | None:
        """Retorna nível VIP ('diamante', 'gold', 'prata') para membros fixos ou planos da Loja."""
        nomes_cargos_membro = [c.name.lower() for c in membro.roles]
        for nivel in ("diamante", "gold", "prata"):
            if VIP_CARGOS[nivel].lower() in nomes_cargos_membro:
                return nivel

        dados_user = self.dados_vips.get(str(membro.guild.id), {}).get(str(membro.id), {})
        nivel_eq = (dados_user.get("nivel_equivalente") or "").lower()
        cargo_plano_id = dados_user.get("cargo_plano_id")
        if nivel_eq in VIP_CARGOS and cargo_plano_id:
            if any(r.id == cargo_plano_id for r in membro.roles):
                return nivel_eq
        return None

    async def obter_ou_criar_cargo_vip(self, guild: discord.Guild, nivel: str) -> discord.Role:
        nome_cargo = VIP_CARGOS[nivel]
        cargo = discord.utils.get(guild.roles, name=nome_cargo)
        if not cargo:
            cargo = await guild.create_role(
                name=nome_cargo,
                color=discord.Color.default(),
                hoist=True,
                mentionable=True,
                reason=f"Criação automática do cargo {nome_cargo}",
            )
        return cargo

    # ========================================================
    # /vip
    # ========================================================
    @app_commands.command(
        name="vip",
        description="Abre o painel interativo de vantagens e configuração VIP.",
    )
    @app_commands.guild_only()
    async def vip(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return

        nivel_atual = self.obter_nivel_vip(interaction.user)
        cor_embed = VIP_CORES.get(nivel_atual, Cores.PADRAO) if nivel_atual else Cores.PADRAO
        dados_user = self.dados_vips.get(str(interaction.guild.id), {}).get(str(interaction.user.id), {})

        embed = discord.Embed(
            title="👑  PAINEL DE CONTROLE VIP",
            description=(
                f"> Seja bem-vindo à sua central exclusiva, {interaction.user.mention}!\n"
                "> Personalize seu cargo, gerencie sua call privada e compartilhe vantagens.\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=cor_embed,
        )
        embed.set_author(
            name=f"Assinatura VIP • {interaction.user.display_name}",
            icon_url=interaction.user.display_avatar.url,
        )

        if nivel_atual:
            nome_vip = dados_user.get("plano_nome") or VIP_CARGOS[nivel_atual]
            cargo_pessoal = interaction.guild.get_role(dados_user["cargo_id"]) if dados_user.get("cargo_id") else None
            amigos_adicionados = dados_user.get("amigos", [])
            limite_amigos = self.obter_limite_amigos(interaction.user)

            embed.add_field(name="💎  Plano Ativo", value=f"```fix\n{nome_vip}\n```", inline=True)
            embed.add_field(
                name="🏷️  Cargo Pessoal",
                value=f"{cargo_pessoal.mention}\n`{cargo_pessoal.color}`" if cargo_pessoal else "*Ainda não criado*",
                inline=True,
            )
            embed.add_field(
                name="👥  Amigos (Cargo Pessoal)",
                value=f"**{len(amigos_adicionados)} / {limite_amigos}**",
                inline=True,
            )

            expira_em = dados_user.get("expira_em")
            embed.add_field(name="⏳  Validade", value=f"<t:{expira_em}:R>" if expira_em else "`Permanente`", inline=True)

            cat_call = self.obter_categoria_call_vip(interaction.guild, dados_user)
            embed.add_field(
                name="🔊  Categoria da Call",
                value=f"`{cat_call.name}`" if cat_call else "`Automática (ÁREA VIP)`",
                inline=True,
            )

            if dados_user.get("cargo_amigo_id"):
                r_esp = interaction.guild.get_role(dados_user["cargo_amigo_id"])
                qtd_esp = len(dados_user.get("amigos_cargo_especial", []))
                lim_esp = int(dados_user.get("limite_cargo_amigo", 1))
                embed.add_field(
                    name="👑  Cargo Especial Amigos",
                    value=f"{r_esp.mention if r_esp else '@Cargo'} (`{qtd_esp}/{lim_esp}`)",
                    inline=True,
                )

            extra_purge = "\n• 🧹 **`/vip_clear` liberado!** Limpe até 50 mensagens recentes." if dados_user.get("perm_purge") else ""
            embed.add_field(
                name="⚡  Recursos Disponíveis",
                value=(
                    "• 🏷️ **Configurar Cargo** & **🎨 Ícone do Cargo**\n"
                    "• 🔊 **Criar / Editar Call** & **🎛️ Gerenciar Minha Call** (trancar, ocultar, convidar, expulsar)\n"
                    "• 👥 **Amigos do VIP** *(e 👑 Cargo Especial se seu plano incluir)*"
                    + extra_purge
                ),
                inline=False,
            )
        else:
            embed.add_field(name="💎  Status", value="```yaml\nNenhum VIP Ativo\n```", inline=True)
            embed.add_field(
                name="🛒  Como Adquirir",
                value="Confira os planos disponíveis na Loja VIP do servidor ou procure a administração!",
                inline=True,
            )

        if interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        embed.set_footer(text=f"{interaction.guild.name} • Painel VIP", icon_url=interaction.user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()

        await responder_interacao(interaction, embed=embed, view=ViewPainelUsuarioVIP(self, interaction.user), ephemeral=True)

    # ========================================================
    # /vip_clear (PARA PLANOS VIP COM PERMISSÃO DE PURGE)
    # ========================================================
    @app_commands.command(
        name="vip_clear",
        description="Limpa mensagens recentes no canal atual (exclusivo VIP autorizado / Staff).",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        quantidade="Quantidade de mensagens a apagar (1 a 50)",
        membro="Filtrar apenas mensagens de um membro específico (opcional)",
    )
    async def vip_clear(
        self,
        interaction: discord.Interaction,
        quantidade: app_commands.Range[int, 1, 50] = 15,
        membro: Optional[discord.Member] = None,
    ):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        caller = interaction.user
        dados_user = self.dados_vips.get(str(interaction.guild.id), {}).get(str(caller.id), {})
        pode_purge = (
            (isinstance(caller, discord.Member) and caller.guild_permissions.manage_messages)
            or (isinstance(caller, discord.Member) and bool(self.obter_nivel_vip(caller)) and bool(dados_user.get("perm_purge")))
        )

        if not pode_purge:
            await responder_interacao(
                interaction,
                "❌ Seu plano VIP atual não inclui acesso ao `/vip_clear` (ou você não possui VIP ativo).",
                ephemeral=True,
            )
            return

        agora = time.time()
        restante = 30.0 - (agora - self._purge_cooldowns.get(caller.id, 0.0))
        if restante > 0 and not caller.guild_permissions.manage_messages:
            await responder_interacao(
                interaction,
                f"⏳ Aguarde **{restante:.0f}s** antes de usar `/vip_clear` novamente.",
                ephemeral=True,
            )
            return

        self._purge_cooldowns[caller.id] = agora
        await interaction.response.defer(ephemeral=True)

        def check_msg(msg: discord.Message) -> bool:
            if msg.pinned:
                return False
            if membro and msg.author.id != membro.id:
                return False
            return True

        try:
            apagadas = await interaction.channel.purge(limit=quantidade, check=check_msg)
        except discord.Forbidden:
            await interaction.followup.send("❌ Não tenho permissão para apagar mensagens neste canal.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.followup.send(f"❌ Erro ao apagar mensagens: `{e}`", ephemeral=True)
            return

        await interaction.followup.send(
            f"🧹 **{len(apagadas)}** mensagem(ns) removida(s) em {interaction.channel.mention}!",
            ephemeral=True,
        )

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs and hasattr(cog_logs, "enviar_log"):
            emb = discord.Embed(
                title="🧹 Limpeza via /vip_clear",
                description=f"{caller.mention} apagou **{len(apagadas)}** mensagem(ns) em {interaction.channel.mention}.",
                color=Cores.AVISO,
            )
            try:
                await cog_logs.enviar_log(interaction.guild, emb, categoria="operacoes")
            except Exception:
                pass

    # ========================================================
    # /painelvip, /setvip, /removervip
    # ========================================================
    @app_commands.command(
        name="painelvip",
        description="Abre o painel administrativo de gestão do sistema VIP.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_roles=True)
    async def painelvip(self, interaction: discord.Interaction):
        if not tem_permissao_acao(interaction, "vip"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir o cargo autorizado de gestão VIP.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="⚙️  PAINEL DE ADMINISTRAÇÃO VIP",
            description=(
                f"> Olá {interaction.user.mention}, utilize os controles abaixo para gerenciar os VIPs.\n\n"
                "• **📁 Criar Categoria VIP:** Cria a categoria privada `👑・ÁREA VIP`.\n"
                "• **👥 Membros com VIP:** Lista todos os membros VIP ativos e validades.\n"
                "• *Para configurar planos vendáveis da Loja VIP, use `/viploja_configurar`.*"
            ),
            color=Cores.PADRAO,
        )
        if interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        await responder_interacao(interaction, embed=embed, view=ViewPainelGestaoVIP(self, interaction.user), ephemeral=True)

    @app_commands.command(
        name="setvip",
        description="Atribui um plano VIP a um membro (por menu ou plano direto).",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.describe(
        membro="Membro que receberá o VIP",
        tipo="Plano VIP (deixe vazio para escolher nos botões)",
    )
    async def setvip(self, interaction: discord.Interaction, membro: discord.Member, tipo: Optional[Literal["prata", "gold", "diamante"]] = None):
        if not tem_permissao_acao(interaction, "vip"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de permissão para gerenciar VIPs.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        if not tipo:
            nivel_atual = self.obter_nivel_vip(membro)
            vip_texto = f"**{VIP_CARGOS[nivel_atual]}**" if nivel_atual else "*Nenhum VIP ativo*"
            embed = discord.Embed(
                title="💎  SELECIONE O VIP DO MEMBRO",
                description=f"Escolha o plano para {membro.mention}:\n**VIP Atual:** {vip_texto}",
                color=Cores.INFO,
            )
            embed.set_thumbnail(url=membro.display_avatar.url)
            await responder_interacao(interaction, embed=embed, view=ViewSetVIP(self, membro, interaction.user), ephemeral=True)
            return

        nivel_escolhido = tipo.strip().lower()
        await interaction.response.defer()
        try:
            for n in ("prata", "gold", "diamante"):
                c_ant = discord.utils.get(interaction.guild.roles, name=VIP_CARGOS[n])
                if c_ant and c_ant in membro.roles:
                    await membro.remove_roles(c_ant, reason="Atualização de plano VIP")

            cargo_vip = await self.obter_ou_criar_cargo_vip(interaction.guild, nivel_escolhido)
            await membro.add_roles(cargo_vip, reason=f"VIP concedido por {interaction.user.name}")

            udata = self.dados_vips.setdefault(str(interaction.guild.id), {}).setdefault(str(membro.id), {})
            udata["plano_nome"] = cargo_vip.name
            salvar_dados_vips(self.dados_vips)

            embed_sucesso = discord.Embed(
                title="💎  VIP CONCEDIDO COM SUCESSO",
                description=f"{membro.mention} recebeu **{cargo_vip.name}**!",
                color=VIP_CORES.get(nivel_escolhido, Cores.SUCESSO),
            )
            embed_sucesso.add_field(name="🏷️ Cargo", value=cargo_vip.mention, inline=True)
            embed_sucesso.add_field(name="🛡️ Moderador", value=interaction.user.mention, inline=True)
            await responder_interacao(interaction, embed=embed_sucesso, auto_delete=TEMPO_DELETE_VIP)
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Bot sem permissão de Gerenciar Cargos.", color=Cores.ERRO),
                ephemeral=True,
            )

    @app_commands.command(
        name="removervip",
        description="Remove todos os cargos de VIP e privilégios de um membro.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.describe(membro="Membro que terá o VIP removido")
    async def removervip(self, interaction: discord.Interaction, membro: discord.Member):
        if not tem_permissao_acao(interaction, "vip"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de permissão para remover VIPs.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        try:
            removidos = await self.revogar_todos_vips_membro(interaction.guild, membro, f"VIP revogado por {interaction.user.name}")
            if not removidos:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="⚠️ Nenhum VIP Encontrado", description=f"{membro.mention} não possuía cargos VIP ativos.", color=Cores.AVISO),
                    ephemeral=True,
                )
                return

            embed_sucesso = discord.Embed(
                title="🗑️  VIP REVOGADO COM SUCESSO",
                description=f"Cargos removidos de {membro.mention}: " + ", ".join(removidos),
                color=Cores.SUCESSO,
            )
            await responder_interacao(interaction, embed=embed_sucesso, auto_delete=TEMPO_DELETE_VIP)
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Não possuo permissão para remover cargos.", color=Cores.ERRO),
                ephemeral=True,
            )


async def setup(bot):
    await bot.add_cog(VIP(bot))
