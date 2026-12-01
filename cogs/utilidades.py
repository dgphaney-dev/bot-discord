import json
from pathlib import Path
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

ARQUIVO_ENQUETES = Path(__file__).resolve().parent.parent / "data" / "enquetes.json"
ARQUIVO_LEMBRETES = Path(__file__).resolve().parent.parent / "data" / "lembretes.json"

EMOJIS_ENQUETE = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]


def _carregar_json(caminho: Path, padrao):
    if not caminho.exists():
        return padrao
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return padrao


def _salvar_json(caminho: Path, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temp = caminho.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)
    temp.replace(caminho)


def _gerar_barra(pct: float, tamanho: int = 10) -> str:
    cheios = int((max(0.0, min(100.0, pct)) / 100.0) * tamanho)
    return f"`[{'█' * cheios}{'░' * (tamanho - cheios)}]`"


def montar_embed_enquete(enquete: dict, guild: Optional[discord.Guild]) -> discord.Embed:
    opcoes = enquete["opcoes"]
    votos: dict[str, int] = enquete.get("votos", {})
    total_votos = len(votos)

    contagem = [0] * len(opcoes)
    for idx in votos.values():
        if 0 <= idx < len(opcoes):
            contagem[idx] += 1

    linhas = []
    for i, texto_op in enumerate(opcoes):
        qtd = contagem[i]
        pct = (qtd / total_votos * 100.0) if total_votos > 0 else 0.0
        barra = _gerar_barra(pct)
        linhas.append(f"{EMOJIS_ENQUETE[i]} **{texto_op}**\n{barra} **{pct:.1f}%** (`{qtd} voto(s)`)")

    embed = discord.Embed(
        title="📊  ENQUETE DA COMUNIDADE",
        description=(
            f"### {enquete['pergunta']}\n\n"
            + "\n\n".join(linhas)
            + "\n\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
        ),
        color=Cores.INFO,
    )
    if guild and guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"Total de votos: {total_votos} • Clique em um botão para votar ou trocar")
    embed.timestamp = discord.utils.utcnow()
    return embed


class ViewEnquete(discord.ui.View):
    def __init__(self, opcoes: list[str]):
        super().__init__(timeout=None)
        for i, op in enumerate(opcoes[:5]):
            label_curta = op[:45]
            self.add_item(
                discord.ui.Button(
                    label=label_curta,
                    emoji=EMOJIS_ENQUETE[i],
                    style=discord.ButtonStyle.secondary,
                    custom_id=f"enquete_opt_{i}",
                )
            )


class ModalCriarAnuncio(discord.ui.Modal, title="📢 Criar Anúncio Personalizado"):
    titulo = discord.ui.TextInput(
        label="Título do Anúncio",
        placeholder="Ex: 🔥 Grande Atualização no Servidor!",
        max_length=150,
        required=True,
    )
    descricao = discord.ui.TextInput(
        label="Mensagem / Conteúdo",
        placeholder="Escreva os detalhes do anúncio...",
        style=discord.TextStyle.paragraph,
        max_length=2000,
        required=True,
    )
    cor_hex = discord.ui.TextInput(
        label="Cor Lateral Hex (Opcional)",
        placeholder="Ex: #EF4444 ou #5865F2",
        max_length=7,
        required=False,
    )
    imagem_url = discord.ui.TextInput(
        label="URL de Imagem / Banner (Opcional)",
        placeholder="https://...",
        max_length=300,
        required=False,
    )
    rodape = discord.ui.TextInput(
        label="Rodapé (Opcional)",
        placeholder="Ex: Equipe de Administração",
        max_length=100,
        required=False,
    )

    def __init__(self, canal: discord.TextChannel):
        super().__init__()
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction):
        cor = Cores.PADRAO
        cor_val = self.cor_hex.value.strip() if self.cor_hex.value else ""
        if cor_val:
            if not cor_val.startswith("#"):
                cor_val = f"#{cor_val}"
            try:
                cor = discord.Color.from_str(cor_val)
            except ValueError:
                pass

        embed = discord.Embed(
            title=self.titulo.value.strip(),
            description=self.descricao.value.strip(),
            color=cor,
        )
        if interaction.guild and interaction.guild.icon:
            embed.set_author(name=interaction.guild.name, icon_url=interaction.guild.icon.url)

        img = self.imagem_url.value.strip() if self.imagem_url.value else ""
        if img.startswith("http://") or img.startswith("https://"):
            embed.set_image(url=img)

        footer_txt = self.rodape.value.strip() if self.rodape.value else f"Enviado por {interaction.user.display_name}"
        embed.set_footer(text=footer_txt, icon_url=interaction.user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()

        try:
            await self.canal.send(embed=embed)
            await interaction.response.send_message(
                f"✅ Anúncio publicado com sucesso em {self.canal.mention}!",
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                f"❌ Sem permissão para enviar mensagens em {self.canal.mention}.",
                ephemeral=True,
            )


class Utilidades(commands.Cog):
    """Enquetes em tempo real, criador de anúncios e lembretes pessoais."""

    def __init__(self, bot):
        self.bot = bot
        self.enquetes = _carregar_json(ARQUIVO_ENQUETES, {})
        self.lembretes = _carregar_json(ARQUIVO_LEMBRETES, [])

    async def cog_load(self):
        self.verificar_lembretes.start()

    async def cog_unload(self):
        self.verificar_lembretes.cancel()

    @tasks.loop(seconds=10)
    async def verificar_lembretes(self):
        agora = time.time()
        restantes = []
        alterou = False

        for item in self.lembretes:
            if agora >= item.get("disparar_em", 0):
                alterou = True
                user = self.bot.get_user(item["user_id"])
                if not user:
                    try:
                        user = await self.bot.fetch_user(item["user_id"])
                    except Exception:
                        user = None

                embed = discord.Embed(
                    title="⏰  LEMBRETE DISPARADO!",
                    description=f"> {item['mensagem']}\n\n📅 *Agendado <t:{item['criado_em']}:R>*",
                    color=Cores.INFO,
                )
                enviado_dm = False
                if user:
                    try:
                        await user.send(embed=embed)
                        enviado_dm = True
                    except Exception:
                        enviado_dm = False

                if not enviado_dm and item.get("canal_id"):
                    canal = self.bot.get_channel(item["canal_id"])
                    if canal:
                        try:
                            await canal.send(content=f"⏰ <@{item['user_id']}>", embed=embed)
                        except Exception:
                            pass
            else:
                restantes.append(item)

        if alterou:
            self.lembretes = restantes
            _salvar_json(ARQUIVO_LEMBRETES, self.lembretes)

    @verificar_lembretes.before_loop
    async def before_verificar_lembretes(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        """Processa votos de qualquer enquete persistente (suporta 2 a 5 opções)."""
        if interaction.type != discord.InteractionType.component:
            return
        data = interaction.data or {}
        cid = data.get("custom_id", "")
        if not cid.startswith("enquete_opt_"):
            return

        msg_id = str(interaction.message.id)
        enquete = self.enquetes.get(msg_id)
        if not enquete:
            await interaction.response.send_message("⚠️ Esta enquete não está mais ativa.", ephemeral=True)
            return

        try:
            idx = int(cid.replace("enquete_opt_", ""))
        except ValueError:
            return

        votos = enquete.setdefault("votos", {})
        uid_str = str(interaction.user.id)

        if votos.get(uid_str) == idx:
            votos.pop(uid_str, None)
            feedback = "🗑️ Seu voto foi removido."
        else:
            votos[uid_str] = idx
            feedback = f"✅ Voto registrado em **{enquete['opcoes'][idx]}**!"

        _salvar_json(ARQUIVO_ENQUETES, self.enquetes)
        embed_atualizado = montar_embed_enquete(enquete, interaction.guild)
        await interaction.response.edit_message(embed=embed_atualizado)
        await interaction.followup.send(feedback, ephemeral=True)

    @app_commands.command(
        name="enquete",
        description="Cria uma enquete interativa com botões de votação e barras em tempo real."
    )
    @app_commands.guild_only()
    @app_commands.describe(
        pergunta="Pergunta da enquete",
        opcoes="Opções separadas por | (ex: Sim | Não | Talvez). Padrão: Sim | Não"
    )
    async def enquete(self, interaction: discord.Interaction, pergunta: str, opcoes: Optional[str] = None):
        if opcoes:
            lista_opcoes = [o.strip() for o in opcoes.split("|") if o.strip()]
        else:
            lista_opcoes = ["Sim", "Não"]

        if len(lista_opcoes) < 2:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Poucas Opções",
                    description="Informe pelo menos **2 opções** separadas por `|` (ex: `Valorant | CS2 | LoL`).",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        if len(lista_opcoes) > 5:
            lista_opcoes = lista_opcoes[:5]

        enquete_data = {
            "pergunta": pergunta.strip(),
            "opcoes": lista_opcoes,
            "votos": {},
            "autor_id": interaction.user.id,
        }
        embed = montar_embed_enquete(enquete_data, interaction.guild)
        view = ViewEnquete(lista_opcoes)

        await interaction.response.send_message(embed=embed, view=view)
        msg = await interaction.original_response()
        self.enquetes[str(msg.id)] = enquete_data
        _salvar_json(ARQUIVO_ENQUETES, self.enquetes)

    @app_commands.command(
        name="anuncio",
        description="Abre um formulário para publicar um anúncio estilizado em um canal."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(canal="Canal onde o anúncio será enviado (padrão: atual)")
    async def anuncio(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        if not interaction.user.guild_permissions.manage_messages and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de `Gerenciar Mensagens` ou cargo de Staff para publicar anúncios.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        await interaction.response.send_modal(ModalCriarAnuncio(canal_alvo))

    @app_commands.command(
        name="lembrete",
        description="Agenda um lembrete pessoal para o bot te avisar após o tempo escolhido."
    )
    @app_commands.guild_only()
    @app_commands.describe(
        tempo="Quando lembrar (ex: 30s, 10m, 2h, 1d - máximo 7d)",
        mensagem="O que você deseja lembrar"
    )
    async def lembrete(self, interaction: discord.Interaction, tempo: str, mensagem: str):
        segundos = converter_tempo(tempo)
        if segundos is None or segundos < 5 or segundos > 7 * 86400:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Tempo Inválido",
                    description="Use um tempo entre `5s` e `7d` (ex: `15m`, `2h`, `1d`).",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        agora = int(time.time())
        disparar_em = agora + segundos
        self.lembretes.append({
            "user_id": interaction.user.id,
            "canal_id": interaction.channel.id,
            "mensagem": mensagem.strip(),
            "criado_em": agora,
            "disparar_em": disparar_em,
        })
        _salvar_json(ARQUIVO_LEMBRETES, self.lembretes)

        embed = discord.Embed(
            title="⏰  Lembrete Agendado!",
            description=(
                f"Vou te lembrar <t:{disparar_em}:R> ({formatar_segundos(segundos)}):\n"
                f"```fix\n{mensagem.strip()}\n```"
            ),
            color=Cores.SUCESSO,
        )
        embed.set_footer(text="Enviarei na sua DM (ou aqui no canal se sua DM estiver fechada).")
        await responder_interacao(interaction, embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Utilidades(bot))
