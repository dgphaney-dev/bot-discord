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
  - `/ban`, `/ban_id`, `/softban`, `/unban`, `/kick`, `/mute` (Timeout oficial do Discord), `/unmute`, `/setimg`, `/minhasimagens`.
  - Sistema de advertências (`/warn`, `/warns`, `/unwarn`, `/limpar_warns`).
  - Canal de registros e auditoria automática de eventos (`/setlogs`, `/logs_config`).
  - Limpeza em massa (`/clear`) e recriação de canal (`/nuke`).

- **Administração Avançada & Segurança:**
  - `/lockserver` e `/unlockserver` para lockdown de emergência em todos os canais.
  - `/cargo_todos` para adicionar ou remover cargo em massa (todos, humanos ou bots).
  - `/mover_call` e `/desconectar_call` para gestão de canais de voz em lote, além de `/say`.
  - `/antiraid` para proteção automática Anti-Bot, Anti-Nuke, Anti-Mass Join e idade mínima de conta.

- **Gestão de Canais & Suporte:**
  - `/lock` e `/unlock` para trancar/destrancar canais de texto.
  - `/slowmode` para controle de fluxo.
  - Central de suporte & tickets V2 configurável (`/suporte_configurar`, `/suporte_painel`, `/painelticket`) com formulário por categoria, transcript e sistema de feedback pós-encerramento.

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

- **Instagram do Servidor (`/insta`, `/insta_configurar`):**
  - Feed estilo Instagram com card magenta (Components V2), botões interativos de curtidas ao vivo, lista de curtidas, comentários via Modal e exclusão pelo autor ou moderação.

- **Verificação V2 (`/verificacao_configurar`, `/verificacao_painel`):**
  - Painel configurável (título, banner, cor, cargos e lista de verificadores) que abre canal privado exclusivo com aprovação automática de cargo e logs sem vazar provas.

- **Migração de Equipe V2 (`/migracao_configurar`, `/migracao_painel`):**
  - Painel configurável com botão `Abrir Ticket`, formulário Modal (servidor de origem, cargos, experiência e provas) e análise com aprovação/recusa e logs.

- **Seja Staff V2 (`/sejastaff_configurar`, `/sejastaff_painel`):**
  - Painel de recrutamento configurável com badges de áreas disponíveis, formulário Modal e canal privado de avaliação com aprovação automática de cargo e logs.

- **Cargo de Notificações V2 (`/notificacoes_configurar`, `/notificacoes_painel`):**
  - Painel visual personalizável com botão único (`Ativar notificações`) para pegar ou remover automaticamente o cargo de notificações do servidor.

- **Seja Influencer V2 (`/influencer_configurar`, `/influencer_painel`):**
  - Painel configurável de requisitos, benefícios, banner e contato responsável, com modo opcional de formulário/ticket de candidatura.

- **Seja Booster V2 (`/booster_configurar`, `/booster_painel`):**
  - Painel configurável de vantagens Booster com agradecimento automático de impulsos, entrega/remoção de cargo bônus e cargo personalizado opcional.

- **Loja VIP Configurável V2 (`/viploja_configurar`, `/viploja_painel`, `/viploja_banner`, `/vip_clear`):**
  - Vitrine multi-cards personalizável por servidor (cargo principal, cargos extras, cargo especial p/ amigos, categoria da call, `/vip_clear`, preço, duração, cor, vantagens e banner), aba de cupons de desconto (`%` ou `R$`) e checkout com PIX Copia e Cola EMV + QR Code automático.

---

## Estrutura do Projeto

```text
├── cogs/                  # Módulos independentes do bot
│   ├── admin.py           # Administração avançada (/nuke, /ban_id, /softban, /lockserver, /cargo_todos, /mover_call)
│   ├── antiraid.py        # Proteção Anti-Raid, Anti-Bot e Anti-Nuke (/antiraid)
│   ├── api_server.py      # API Web e WebSocket da Cypher X Dashboard
│   ├── automod.py         # Regras nativas do AutoMod do Discord
│   ├── booster.py         # Painel Seja Booster V2, avisos de impulso e cargo bônus (/booster_configurar)
│   ├── canais.py          # Controle de canais (/lock, /unlock, /slowmode)
│   ├── cargos.py          # Criação e gestão interativa de cargos (/cargos, /setcargo)
│   ├── chat_ia.py         # Conversação inteligente com Google Gemini (/ia, /personagem)
│   ├── custom_bot.py      # Customização de avatar, banner e nome do bot (Owners) + /bot_owner
│   ├── info.py            # Informações detalhadas de perfil, badges e servidor
│   ├── influencer.py      # Painel Seja Influencer V2 configurável (/influencer_configurar)
│   ├── insta.py           # Feed estilo Instagram com curtidas, comentários e remoção
│   ├── j2c.py             # Salas de voz temporárias Join to Create (/j2c_configurar, /call)
│   ├── logs.py            # Auditoria multi-canal, criação automática e plantão (/criar_logs, /setlogs, /logs_config, /plantao)
│   ├── migracao.py        # Sistema de migração de equipe V2 com formulário (/migracao_configurar)
│   ├── moderacao.py       # Punições (/ban, /kick, /mute via Timeout oficial)
│   ├── notificacoes.py    # Painel V2 com botão toggle de cargo de notificações (/notificacoes_configurar)
│   ├── painel.py          # Central interativa de ajuda (/ajuda, /cores)
│   ├── permissoes.py      # Painel de permissões por cargo (/staff)
│   ├── purge.py           # Limpeza em lote de mensagens (/clear)
│   ├── seja_staff.py      # Sistema Seja Staff V2 com áreas configuráveis (/sejastaff_configurar)
│   ├── slash_commands.py  # Comandos utilitários (/ping, /sync)
│   ├── sorteios.py        # Sistema de sorteios persistentes (/sorteio)
│   ├── tickets.py         # Central de suporte V2 configurável, tickets e feedback (/suporte_configurar)
│   ├── utilidades.py      # Enquetes ao vivo (/enquete), anúncios (/anuncio) e lembretes (/lembrete)
│   ├── verificacao.py     # Sistema de verificação V2 com escolha de verificador (/verificacao_configurar)
│   ├── vip.py             # Sistema VIP completo com cargo pessoal, call controlável, amigos e /vip_clear
│   ├── vip_loja.py        # Loja VIP V2 configurável, aba de cupons e PIX QR Code (/viploja_configurar)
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
