import random
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao


# ========================================================
# JOGO DA VELHA (TIC-TAC-TOE) 3x3 COM BOTÕES
# ========================================================
class BotaoVelha(discord.ui.Button):
    def __init__(self, x: int, y: int):
        super().__init__(style=discord.ButtonStyle.secondary, label="\u200b", row=y)
        self.x = x
        self.y = y

    async def callback(self, interaction: discord.Interaction):
        view: ViewJogoVelha = self.view
        if view.encerrado:
            return

        if interaction.user.id != view.jogador_atual.id:
            await interaction.response.send_message(
                f"⏳ Aguarde a vez de {view.jogador_atual.mention}!",
                ephemeral=True,
            )
            return

        if view.tabuleiro[self.y][self.x] != 0:
            await interaction.response.send_message("⚠️ Essa casa já está ocupada!", ephemeral=True)
            return

        simbolo = 1 if view.jogador_atual.id == view.jogador_x.id else 2
        view.aplicar_jogada(self.x, self.y, simbolo)

        vencedor = view.verificar_vencedor()
        if vencedor is not None:
            view.encerrar(vencedor)
            await interaction.response.edit_message(embed=view.gerar_embed(vencedor), view=view)
            return

        if view.contra_bot:
            # Turno do Bot (CPU)
            view.jogada_cpu()
            vencedor = view.verificar_vencedor()
            if vencedor is not None:
                view.encerrar(vencedor)
            await interaction.response.edit_message(embed=view.gerar_embed(vencedor), view=view)
        else:
            view.jogador_atual = view.jogador_o if view.jogador_atual.id == view.jogador_x.id else view.jogador_x
            await interaction.response.edit_message(embed=view.gerar_embed(None), view=view)


class ViewJogoVelha(discord.ui.View):
    def __init__(self, jogador_x: discord.Member, jogador_o: Optional[discord.Member], bot_user: discord.ClientUser):
        super().__init__(timeout=180)
        self.jogador_x = jogador_x
        self.contra_bot = jogador_o is None or jogador_o.id == bot_user.id
        self.jogador_o = bot_user if self.contra_bot else jogador_o
        self.jogador_atual = jogador_x
        self.encerrado = False
        self.tabuleiro = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]

        for y in range(3):
            for x in range(3):
                self.add_item(BotaoVelha(x, y))

    def aplicar_jogada(self, x: int, y: int, simbolo: int):
        self.tabuleiro[y][x] = simbolo
        for item in self.children:
            if isinstance(item, BotaoVelha) and item.x == x and item.y == y:
                if simbolo == 1:
                    item.label = "X"
                    item.style = discord.ButtonStyle.danger
                else:
                    item.label = "O"
                    item.style = discord.ButtonStyle.success
                item.disabled = True
                break

    def jogada_cpu(self):
        vazias = [(x, y) for y in range(3) for x in range(3) if self.tabuleiro[y][x] == 0]
        if not vazias:
            return
        # Tenta ganhar ou bloquear jogador X
        for alvo in (2, 1):
            for x, y in vazias:
                self.tabuleiro[y][x] = alvo
                if self.verificar_vencedor() == alvo:
                    self.tabuleiro[y][x] = 0
                    self.aplicar_jogada(x, y, 2)
                    return
                self.tabuleiro[y][x] = 0
        if (1, 1) in vazias:
            self.aplicar_jogada(1, 1, 2)
            return
        x, y = random.choice(vazias)
        self.aplicar_jogada(x, y, 2)

    def verificar_vencedor(self) -> Optional[int]:
        t = self.tabuleiro
        for i in range(3):
            if t[i][0] == t[i][1] == t[i][2] != 0:
                return t[i][0]
            if t[0][i] == t[1][i] == t[2][i] != 0:
                return t[0][i]
        if t[0][0] == t[1][1] == t[2][2] != 0:
            return t[0][0]
        if t[0][2] == t[1][1] == t[2][0] != 0:
            return t[0][2]
        if all(t[y][x] != 0 for y in range(3) for x in range(3)):
            return 0  # Empate
        return None

    def encerrar(self, vencedor: int):
        self.encerrado = True
        for item in self.children:
            item.disabled = True

    def gerar_embed(self, vencedor: Optional[int]) -> discord.Embed:
        if vencedor == 1:
            desc = f"🏆 **Vitória de {self.jogador_x.mention} (`X`)!**"
            cor = Cores.SUCESSO
        elif vencedor == 2:
            desc = f"🏆 **Vitória de {self.jogador_o.mention} (`O`)!**"
            cor = Cores.ERRO if self.contra_bot else Cores.SUCESSO
        elif vencedor == 0:
            desc = "🤝 **Empate! Deu velha!**"
            cor = Cores.AVISO
        else:
            simb = "`X`" if self.jogador_atual.id == self.jogador_x.id else "`O`"
            desc = (
                f"❌ {self.jogador_x.mention} **vs** ⭕ {self.jogador_o.mention}\n\n"
                f"👉 **Vez de:** {self.jogador_atual.mention} ({simb})"
            )
            cor = Cores.INFO

        embed = discord.Embed(title="🎮  JOGO DA VELHA", description=desc, color=cor)
        return embed


# ========================================================
# PEDRA, PAPEL E TESOURA (PPT)
# ========================================================
OPCOES_PPT = {
    "pedra": ("🪨 Pedra", "tesoura"),
    "papel": ("📄 Papel", "pedra"),
    "tesoura": ("✂️ Tesoura", "papel"),
}


class ViewPPT(discord.ui.View):
    def __init__(self, desafiante: discord.Member, oponente: Optional[discord.Member], bot_user: discord.ClientUser):
        super().__init__(timeout=120)
        self.desafiante = desafiante
        self.contra_bot = oponente is None or oponente.id == bot_user.id
        self.oponente = bot_user if self.contra_bot else oponente
        self.escolhas: dict[int, str] = {}

    async def _registrar_jogada(self, interaction: discord.Interaction, escolha: str):
        uid = interaction.user.id
        permitidos = {self.desafiante.id} if self.contra_bot else {self.desafiante.id, self.oponente.id}
        if uid not in permitidos:
            await interaction.response.send_message("❌ Esta partida é entre outros jogadores!", ephemeral=True)
            return

        if uid in self.escolhas:
            await interaction.response.send_message("⚠️ Você já fez sua escolha!", ephemeral=True)
            return

        self.escolhas[uid] = escolha

        if self.contra_bot:
            escolha_bot = random.choice(list(OPCOES_PPT.keys()))
            self._finalizar_buttons()
            embed = self._resultado_embed(escolha, escolha_bot)
            await interaction.response.edit_message(embed=embed, view=self)
            return

        if len(self.escolhas) < 2:
            await interaction.response.send_message(
                f"✅ Você escolheu **{OPCOES_PPT[escolha][0]}**! Aguardando o oponente...",
                ephemeral=True,
            )
        else:
            self._finalizar_buttons()
            e1 = self.escolhas[self.desafiante.id]
            e2 = self.escolhas[self.oponente.id]
            embed = self._resultado_embed(e1, e2)
            await interaction.response.edit_message(embed=embed, view=self)

    def _finalizar_buttons(self):
        for child in self.children:
            child.disabled = True

    def _resultado_embed(self, e1: str, e2: str) -> discord.Embed:
        n1, ganha1 = OPCOES_PPT[e1]
        n2, _ = OPCOES_PPT[e2]

        if e1 == e2:
            res = "🤝 **Empate!** Ambos escolheram igual!"
            cor = Cores.AVISO
        elif ganha1 == e2:
            res = f"🏆 **{self.desafiante.mention} venceu!**"
            cor = Cores.SUCESSO
        else:
            res = f"🏆 **{self.oponente.mention} venceu!**"
            cor = Cores.ERRO if self.contra_bot else Cores.SUCESSO

        embed = discord.Embed(
            title="✊✋✌️  PEDRA, PAPEL E TESOURA",
            description=(
                f"• {self.desafiante.mention}: **{n1}**\n"
                f"• {self.oponente.mention}: **{n2}**\n\n"
                f"{res}"
            ),
            color=cor,
        )
        return embed

    @discord.ui.button(label="Pedra", emoji="🪨", style=discord.ButtonStyle.secondary)
    async def btn_pedra(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._registrar_jogada(interaction, "pedra")

    @discord.ui.button(label="Papel", emoji="📄", style=discord.ButtonStyle.primary)
    async def btn_papel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._registrar_jogada(interaction, "papel")

    @discord.ui.button(label="Tesoura", emoji="✂️", style=discord.ButtonStyle.danger)
    async def btn_tesoura(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._registrar_jogada(interaction, "tesoura")


class Diversao(commands.Cog):
    """Mini-games interativos e comandos de entretenimento."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="velha",
        description="Joga Jogo da Velha (3x3) contra um amigo ou contra o bot."
    )
    @app_commands.guild_only()
    @app_commands.describe(oponente="Membro para desafiar (deixe vazio para jogar contra o bot)")
    async def velha(self, interaction: discord.Interaction, oponente: Optional[discord.Member] = None):
        if oponente and oponente.id == interaction.user.id:
            await responder_interacao(interaction, "❌ Você não pode desafiar a si mesmo!", ephemeral=True)
            return
        if oponente and oponente.bot and oponente.id != self.bot.user.id:
            await responder_interacao(interaction, "❌ Você não pode desafiar outros bots!", ephemeral=True)
            return

        view = ViewJogoVelha(interaction.user, oponente, self.bot.user)
        await responder_interacao(interaction, embed=view.gerar_embed(None), view=view)

    @app_commands.command(
        name="ppt",
        description="Joga Pedra, Papel e Tesoura contra um amigo ou contra o bot."
    )
    @app_commands.guild_only()
    @app_commands.describe(oponente="Membro para desafiar (deixe vazio para jogar contra o bot)")
    async def ppt(self, interaction: discord.Interaction, oponente: Optional[discord.Member] = None):
        if oponente and oponente.id == interaction.user.id:
            await responder_interacao(interaction, "❌ Escolha outro membro ou jogue contra o bot!", ephemeral=True)
            return
        if oponente and oponente.bot and oponente.id != self.bot.user.id:
            await responder_interacao(interaction, "❌ Você não pode desafiar outros bots!", ephemeral=True)
            return

        view = ViewPPT(interaction.user, oponente, self.bot.user)
        embed = discord.Embed(
            title="✊✋✌️  PEDRA, PAPEL E TESOURA",
            description=(
                f"{interaction.user.mention} desafiou {view.oponente.mention}!\n\n"
                "Cliquem nos botões abaixo para fazer sua escolha secreta:"
            ),
            color=Cores.INFO,
        )
        await responder_interacao(interaction, embed=embed, view=view)

    @app_commands.command(
        name="ship",
        description="Calcula o nível de compatibilidade entre duas pessoas."
    )
    @app_commands.guild_only()
    @app_commands.describe(
        pessoa1="Primeira pessoa",
        pessoa2="Segunda pessoa (padrão: você)"
    )
    async def ship(self, interaction: discord.Interaction, pessoa1: discord.Member, pessoa2: Optional[discord.Member] = None):
        alvo2 = pessoa2 or interaction.user
        # Resultado determinístico baseado nos IDs para ser consistente
        semente = min(pessoa1.id, alvo2.id) + max(pessoa1.id, alvo2.id)
        rng = random.Random(semente)
        porcentagem = rng.randint(0, 100)

        cheios = int(porcentagem / 10)
        barra = f"`[{'❤️' * cheios}{'🖤' * (10 - cheios)}]` **{porcentagem}%**"

        if porcentagem >= 85:
            frase = "💍 Casamento marcado já! Almas gêmeas!"
            cor = Cores.VIP
        elif porcentagem >= 60:
            frase = "💘 Tem muita química aí, só falta assumir!"
            cor = Cores.SUCESSO
        elif porcentagem >= 35:
            frase = "👀 Dá pra tentar uma amizade colorida..."
            cor = Cores.AVISO
        else:
            frase = "🧊 Melhor continuarem só no 'bom dia' mesmo..."
            cor = Cores.ERRO

        nome_casal = pessoa1.display_name[:len(pessoa1.display_name) // 2 + 1] + alvo2.display_name[len(alvo2.display_name) // 2:]

        embed = discord.Embed(
            title="💘  MEDIDOR DE COMPATIBILIDADE",
            description=(
                f"{pessoa1.mention} 💕 {alvo2.mention}\n"
                f"🏷️ **Nome do Ship:** `{nome_casal}`\n\n"
                f"{barra}\n\n"
                f"> {frase}"
            ),
            color=cor,
        )
        await responder_interacao(interaction, embed=embed)

    @app_commands.command(
        name="8ball",
        description="Faz uma pergunta para a Bola 8 Mágica responder."
    )
    @app_commands.describe(pergunta="Sua pergunta de sim ou não")
    async def eight_ball(self, interaction: discord.Interaction, pergunta: str):
        respostas = [
            "🟢 Com certeza absoluta!",
            "🟢 Sem dúvida alguma, pode apostar!",
            "🟢 Tudo indica que sim.",
            "🟡 As chances são boas.",
            "🟡 Pergunte novamente mais tarde...",
            "🟡 Melhor não te dizer agora.",
            "🔴 Não conte com isso.",
            "🔴 Minhas fontes dizem que não.",
            "🔴 Definitivamente não!",
        ]
        embed = discord.Embed(
            title="🎱  BOLA 8 MÁGICA",
            description=(
                f"**❓ Pergunta:** {pergunta}\n"
                f"**🔮 Resposta:** {random.choice(respostas)}"
            ),
            color=Cores.MODERACAO,
        )
        embed.set_footer(text=f"Perguntado por {interaction.user.display_name}")
        await responder_interacao(interaction, embed=embed)

    @app_commands.command(
        name="dado",
        description="Rola um ou mais dados (ex: D6, D20, D100)."
    )
    @app_commands.describe(
        lados="Quantidade de lados do dado (2 a 1000)",
        quantidade="Quantos dados rolar (1 a 20)"
    )
    async def dado(
        self,
        interaction: discord.Interaction,
        lados: app_commands.Range[int, 2, 1000] = 6,
        quantidade: app_commands.Range[int, 1, 20] = 1,
    ):
        resultados = [random.randint(1, lados) for _ in range(quantidade)]
        soma = sum(resultados)
        lista_txt = ", ".join(f"`{r}`" for r in resultados)

        embed = discord.Embed(
            title=f"🎲  ROLAGEM DE DADOS ({quantidade}d{lados})",
            description=(
                f"• **Resultados:** {lista_txt}\n"
                f"• **Total Somado:** **{soma}**"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text=f"Rolado por {interaction.user.display_name}")
        await responder_interacao(interaction, embed=embed)

    @app_commands.command(
        name="moeda",
        description="Joga uma moeda para o alto (Cara ou Coroa)."
    )
    async def moeda(self, interaction: discord.Interaction):
        resultado = random.choice(["🪙 **CARA!**", "👑 **COROA!**"])
        embed = discord.Embed(
            title="🪙  CARA OU COROA",
            description=f"{interaction.user.mention} jogou a moeda e deu: {resultado}",
            color=Cores.AVISO,
        )
        await responder_interacao(interaction, embed=embed)


async def setup(bot):
    await bot.add_cog(Diversao(bot))
