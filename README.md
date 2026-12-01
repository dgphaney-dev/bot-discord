# Bot Discord Modular & Profissional (100% Slash Commands `/`)

Bot completo para Discord em Python, desenvolvido com arquitetura modular de **Cogs**, interface rica com **Slash Commands (`/`)**, **Discord UI (Modais, Seletores, Botões Interativos)**, integração com **Google Gemini AI**, badges oficiais e sistema de permissões estritas por cargo.

---

## Funcionalidades Principais

- **Gestão de Staff & Permissões Estritas (`/staff`, `/setperm`, `/remperm`):**
  - Painel interativo com 3 páginas para configurar cargos autorizados em cada módulo.
  - Botão de aplicação em lote (*Aplicar nesta Página*).
  - Modo estrito: somente quem possui os cargos cadastrados pode usar as ações do bot.

- **Sistema VIP Avançado (`/setvip`, `/removervip`, `/vip`, `/painelvip`):**
  - Atribuição com seleção de dias via Modal interativo (`30`, `60`, `365` ou `0` para permanente).
  - Verificação e expiração automática de VIPs em segundo plano (remove cargos, call privada e avisa na DM).
  - Cargos personalizados com nome, cor hex e ícone editáveis pelo próprio membro VIP.
  - Vagas de amigos configuráveis por plano.

- **Informações & Perfis (`/userinfo`, `/serverinfo`, `/avatar`, `/userbanner`):**
  - Busca de qualquer usuário no Discord por **ID direto** ou seleção de membro.
  - Exibição de **Badges Oficiais do Discord** lado a lado no perfil (*Server Booster, Nitro, Legacy Username, HypeSquad, Active Developer, etc.*).
  - Cálculo exato da evolução do Server Booster: distintivo atual, próximo nível, dias restantes e barra de progresso.

- **Moderação Completa & Auditoria:**
  - `/ban`, `/unban`, `/kick`, `/mute` (Timeout oficial do Discord), `/unmute`, `/setimg`, `/minhasimagens`.
  - Sistema de advertências (`/warn`, `/warns`, `/unwarn`).
  - Canal de registros e auditoria da Staff (`/setlogs`).
  - Limpeza em massa (`/clear`).

- **Gestão de Canais & Suporte:**
  - `/lock` e `/unlock` para trancar/destrancar canais de texto.
  - `/slowmode` para controle de fluxo.
  - Central de tickets privada persistente (`/painelticket`).

- **Boas-Vindas & Auto-Role:**
  - Mensagens de entrada customizadas (`/setwelcome`).
  - Entrega automática de cargo inicial para novos membros (`/setautorole`).

- **Inteligência Artificial (Google Gemini):**
  - Conversa direta via `/ia` (sem precisar de `Message Content Intent`) ou menção `@Bot`.
  - Gerenciamento de personagens e personalidades (`/personagem`, `/setcanalia`, `/limparconversa`).

- **AutoMod Nativo (`/automod`):**
  - Regras oficiais via Discord AutoMod API (anti-convites, anti-menções em massa e filtro de ofensas).

- **Sorteios Interativos (`/sorteio`, `/sorteio_reroll`, `/sorteio_encerrar`):**
  - Botão com contador ao vivo, requisito de cargo opcional e sorteio automático no término.

- **Salas Temporárias Automáticas — Join to Create (`/j2c_configurar`, `/call`):**
  - Cria calls de voz privadas automaticamente ao entrar no canal criador, com painel de controle (trancar, renomear, limite e expulsar) e limpeza automática ao esvaziar.

- **Utilidades & Engajamento (`/enquete`, `/anuncio`, `/lembrete`):**
  - Enquetes em tempo real com barras de porcentagem, criador de anúncios via Modal e lembretes agendados.

- **Diversão & Mini-Games (`/velha`, `/ppt`, `/ship`, `/8ball`, `/dado`, `/moeda`):**
  - Jogo da Velha 3x3 em botões, Pedra-Papel-Tesoura secreto, medidor de compatibilidade, Bola 8, dados RPG e Cara ou Coroa.

---

## Estrutura do Projeto

```text
├── cogs/                  # Módulos independentes do bot
│   ├── api_server.py      # API Web e WebSocket da Cypher X Dashboard
│   ├── automod.py         # Regras nativas do AutoMod do Discord
│   ├── canais.py          # Controle de canais (/lock, /unlock, /slowmode)
│   ├── cargos.py          # Criação e gestão interativa de cargos (/cargos, /setcargo)
│   ├── chat_ia.py         # Conversação inteligente com Google Gemini (/ia, /personagem)
│   ├── custom_bot.py      # Customização de avatar, banner e nome do bot
│   ├── diversao.py        # Mini-games (/velha, /ppt) e diversão (/ship, /8ball, /dado, /moeda)
│   ├── info.py            # Informações detalhadas de perfil, badges e servidor
│   ├── j2c.py             # Salas de voz temporárias Join to Create (/j2c_configurar, /call)
│   ├── logs.py            # Canal oficial de auditoria e registros da Staff
│   ├── moderacao.py       # Punições (/ban, /kick, /mute via Timeout oficial)
│   ├── painel.py          # Central interativa de ajuda (/ajuda, /cores)
│   ├── permissoes.py      # Painel de permissões por cargo (/staff)
│   ├── purge.py           # Limpeza em lote de mensagens (/clear)
│   ├── slash_commands.py  # Comandos utilitários (/ping, /sync)
│   ├── sorteios.py        # Sistema de sorteios persistentes (/sorteio)
│   ├── tickets.py         # Sistema de tickets persistente (/painelticket)
│   ├── utilidades.py      # Enquetes ao vivo (/enquete), anúncios (/anuncio) e lembretes (/lembrete)
│   ├── vip.py             # Sistema VIP completo com cargos, calls e validade
│   ├── warns.py           # Sistema de advertências e histórico
│   └── welcome.py         # Boas-vindas e auto-role
│
├── data/                  # Armazenamento de dados e configurações JSON
├── utils/                 # Funções utilitárias, streaming e permissões
├── config.py              # Centralização de configurações, intents e cores
├── main.py                # Ponto de entrada e inicialização 100% Slash
├── requirements.txt       # Dependências Python
├── .env.example           # Modelo de variáveis de ambiente
└── .gitignore             # Proteção de arquivos confidenciais
```

---

## Instalação e Execução

### 1. Clonar o repositório
```bash
git clone https://github.com/dgphaney-dev/bot-discord.git
cd bot-discord
```

### 2. Instalar as dependências
```bash
pip install -r requirements.txt
```

### 3. Configurar as variáveis de ambiente
Copie o arquivo `.env.example` para `.env`:
```bash
cp .env.example .env
```
Preencha o `.env` com suas credenciais:
- `DISCORD_TOKEN`: Token do seu bot no [Discord Developer Portal](https://discord.com/developers/applications).
- `GEMINI_API_KEY`: Chave gratuita de IA do [Google AI Studio](https://aistudio.google.com/) *(opcional)*.

### 4. Iniciar o Bot
```bash
python main.py
```

---

## Segurança & Privacidade
O arquivo `.env` está incluído no `.gitignore` e **nunca** deve ser versionado ou compartilhado publicamente para proteger suas credenciais e tokens.
