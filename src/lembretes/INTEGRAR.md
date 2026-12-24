# Integrar: Lembretes (app, serviço de avisos e o widget da Central)

Tudo do app está em `scripts/remote/arquivos/lembretes/`. Fora desta pasta mudei só
`notificacoes/notificacoes.py` e `notificacoes/teste_notificacoes.py` (seção 2). "Lembretes" é o nome do próprio
macOS em português: vale para as duas marcas (pomar e apple), sem chave nos pacotes de marca (seção 7).

## 1. Instalação (75-macos.sh)

Depois de instalar os apps do macOS (antes do bloco "7) Aplica agora na sessão aberta"):

```bash
# Lembretes (estilo macOS), o serviço de avisos (systemd --user, ligado com --global) e os dados compartilhados
# com o widget Lembretes da Central (/usr/local/share/pomar/lembretes/lembretes_dados.py)
bash "$ARQ/lembretes/instalar.sh" "$DESKTOP_USER" || aviso "Lembretes não instalado"
```

No bloco "7) Aplica agora na sessão aberta", depois de `sess systemctl --user daemon-reload || true`:

```bash
  sess systemctl --user restart macbook-lembretes-avisos.service || aviso "Lembretes: serviço de avisos não iniciou"
```

No bloco `--remover`:

```bash
  bash "$ARQ/lembretes/instalar.sh" --remover || true
```

Sem pacote novo (`python3-pyqt5`, com QtDBus, já está). O `instalar.sh` roda o `py_compile` e o
`systemctl --global enable`.

## 2. Mudança fora da pasta: notificacoes/ (mínima, testada)

`notificacoes/notificacoes.py`: nova função `loja_lembretes()` e a classe `Lembretes` (o widget) passa a usar a
mesma loja do app quando `/usr/local/share/pomar/lembretes/lembretes_dados.py` existe (ou `POMAR_LEMBRETES_LIB`;
vazia desliga). Sem o app, continua exatamente como antes (lista de textos no config.json). Com o app:
- na primeira vez, os textos antigos de `config.json` → `lembretes` vão para a loja e a chave fica `[]`;
- mostra os 8 pendentes (com data primeiro), Enter cria (entende "amanhã às 10h"), o círculo conclui e clicar no
  texto abre `macbook-lembretes --mostrar <id>`.

`notificacoes/teste_notificacoes.py`: uma linha, `os.environ['POMAR_LEMBRETES_LIB'] = ''` (o teste antigo continua
testando o modo sem app, mesmo numa máquina com o Lembretes instalado). A integração widget ↔ app é testada em
`lembretes/teste_lembretes.py` (caso "widget da central usa a mesma loja").

Resultados: servidor 19/20 (a falha "monitor ve notify num barramento particular" já existia: falta
`dbus.mainloop.pyqt5` no servidor); VM 20/20.

**Atenção, widgets-mesa (outro agente)**: `widgets-mesa/widgets_mesa.py` lê `notif['lembretes']` direto do
config.json da Central (linhas ~569, 749, 1237, 1246). Depois da migração essa lista fica vazia. Para a Mesa
mostrar os mesmos lembretes, trocar por algo como:

```python
LOJA = N.loja_lembretes()          # None sem o app Lembretes: segue com notif['lembretes']

def textos_lembretes(notif):
    if LOJA is not None:
        LOJA.recarregar_se_mudou()
        return [l['titulo'] for l in LOJA.pendentes()]
    return [t for t in notif['lembretes'] if isinstance(t, str)]
# concluir o i-ésimo: LOJA.concluir(LOJA.pendentes()[i]['id']);  novo: LOJA.adicionar(texto)
```

## 3. Dock e Colheita (não editei)

Proposta de posição na Dock, como no macOS (Calendário, Contatos, **Lembretes, Notas**, depois Música): em
`70-usuario.sh`, na linha `for a in arquivos macbook-launchpad ...`, logo depois de `macbook-fotos`:

```
... macbook-previa macbook-fotos macbook-lembretes macbook-notas org.kde.okular ...
```

`macos/launchpad.py`, lista `PRIMEIRA`: acrescentar `'macbook-lembretes.desktop'` e `'macbook-notas.desktop'`
perto de Fotos. (Os .desktop já aparecem na Colheita sozinhos; testado na VM.)

## 4. Testes (85-testes.sh)

```bash
teste_app "Lembretes"            lembretes/teste_lembretes.py /usr/local/bin/macbook-lembretes
chk "Lembretes: serviço de avisos ativo" "sess systemctl --user is-active macbook-lembretes-avisos.service"
chk "Lembretes: widget da Central usa a loja" "[ -f /usr/local/share/pomar/lembretes/lembretes_dados.py ] && grep -q 'def loja_lembretes' /usr/local/bin/macbook-notificacoes"
```

Capturas (na lista `app NN-...`):

```bash
  app 47b-lembretes              macbook-lembretes
```

## 5. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Lembretes próprio (`macbook-lembretes`, PyQt5) com listas inteligentes, listas com cor/ícone, subtarefas, etiquetas, repetição e aviso antecipado | Não há app de tarefas leve no estilo do Mac; o widget da Central era só uma lista de textos |
| 2026-12-24 | Datas em português ao digitar por um analisador próprio (`lembretes_dados.interpretar`) | "amanhã às 10h", "sexta", "dia 5", "toda segunda", "!!", "#casa"; sem bibliotecas; 17+ casos testados |
| 2026-12-24 | Avisos por um serviço `systemd --user` residente (`macbook-lembretes-avisos`, QtCore+QtDBus) e não por timer | Os botões Concluído/Adiar exigem alguém ouvindo `ActionInvoked`; o serviço dorme até o próximo aviso (teto 60 s), ~28 MB, CPU idle |
| 2026-12-24 | Dados em JSON único com `flock` + temporário + `fsync` + troca atômica + `.bak` | Três escritores (app, serviço, widget da Central); poucos itens; legível e sem perder nada em queda |
| 2026-12-24 | O widget Lembretes da Central usa a mesma loja e migra a lista antiga uma vez | Um lembrete só, visto em todo lugar, como no Mac |

## 6. scripts/publicar/apps.py

```python
    dict(repo='pomar-reminders', nome='Lembretes', en='Reminders', pagina='lembretes',
         papel='Lembretes', papel_en='Reminders',
         fontes=['lembretes'], bin='macbook-lembretes',
         imagens=['lembretes', 'lembretes-escuro', 'lembretes-aviso'],
         resumo='O Lembretes do macOS: listas inteligentes, datas em português ao digitar e avisos com Concluído e Adiar.',
         resumo_en='The macOS Reminders app: smart lists, dates typed in plain Portuguese and alerts with Done and Snooze.',
         itens=['Hoje, Agendados, Todos, Sinalizados e Concluídos com contagem; Minhas Listas com cor e ícone',
                'Digite "Dentista amanhã às 10h !!" e a data, a hora e a prioridade são reconhecidas',
                'Repetição diária, dias úteis, semanal, mensal, anual ou personalizada, com aviso antecipado',
                'Subtarefas, etiquetas (#casa), bandeira, notas e URL',
                'Avisos na hora certa com Concluído, Adiar 15 min, Adiar 1 hora e Amanhã, guardados na Central de Notificações',
                'Os mesmos lembretes do widget da Central de Notificações'],
         itens_en=['Today, Scheduled, All, Flagged and Completed with counts; My Lists with colour and icon',
                   'Type "Dentista amanhã às 10h !!" and the date, time and priority are recognised',
                   'Daily, weekdays, weekly, monthly, yearly or custom repeats, with early alerts',
                   'Subtasks, tags (#home), flags, notes and URL',
                   'On-time alerts with Done, Snooze 15 min, Snooze 1 hour and Tomorrow, kept in the Notification Centre',
                   'The same reminders as the Notification Centre widget'],
         atalhos=[('⌘N', 'novo lembrete', 'new reminder'), ('⇧⌘N', 'nova lista', 'new list'),
                  ('⌘I', 'mostrar informações', 'show info'), ('⇧⌘C', 'marcar como concluído', 'mark as completed'),
                  ('⇧⌘F', 'sinalizar', 'flag'), ('⌘] / ⌘[', 'recuar / desfazer recuo (subtarefa)', 'indent / outdent (subtask)'),
                  ('⌘T / ⌥⌘T', 'para hoje / para amanhã', 'due today / tomorrow'),
                  ('⇧⌘H', 'mostrar concluídos', 'show completed'), ('⌘1…⌘5', 'listas inteligentes', 'smart lists')]),
```

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Lembretes → Lembretes (`macbook-lembretes`) | Reminders → Lembretes (`macbook-lembretes`) |
| Lembretes: listas inteligentes Hoje/Agendados/Todos/Sinalizados/Concluídos → as mesmas | Reminders smart lists Today/Scheduled/All/Flagged/Completed → the same |
| Linguagem natural ao digitar a data → "amanhã às 10h", "sexta", "dia 5", "toda segunda" | Natural-language dates → Portuguese phrases ("amanhã às 10h", "sexta", "dia 5") |
| Notificação de lembrete com Adiar → Concluído / Adiar 15 min / Adiar 1 hora / Amanhã | Reminder alert with Snooze → Done / Snooze 15 min / 1 hour / Tomorrow |
| Widget Lembretes da Central → o mesmo, com os dados do app | Reminders widget → the same, with the app's data |

## 7. Marca

`marca/apple/nomes` e `marca/pomar/nomes` não nomeiam estes apps, e "Lembretes" é o nome do macOS em português:
nenhuma chave nova é necessária. Se um dia a marca pomar quiser outro nome, a chave proposta é `lembretes=` (e
`palavras.lembretes=` para `X-Pomar-Keywords`), lida com `marca.nome('lembretes', 'Lembretes')`.

## 8. Limitações

- Sem sincronização (iCloud/CalDAV), sem lembretes por local, sem listas compartilhadas nem anexos de imagem.
- A Dock não foi alterada (seção 3).
