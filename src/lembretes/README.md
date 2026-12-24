# Lembretes

O app Lembretes do macOS, feito em PyQt5, com avisos na hora certa. Binários: `macbook-lembretes` (o app) e
`macbook-lembretes-avisos` (o serviço da sessão).

- **Barra lateral**: blocos Hoje (azul), Agendados (vermelho), Todos, Sinalizados (laranja) e Concluídos, com a
  contagem; Minhas Listas com cor e ícone (12 cores, 12 ícones desenhados; Mostrar Informações da Lista pelo
  botão direito ou clique duplo); Etiquetas (#casa). ⌘1…⌘5 trocam de lista inteligente.
- **Lista**: círculo para concluir (some depois de um instante; Visualizar ▸ Mostrar Concluídos ⇧⌘H), título e
  notas editáveis na própria linha, data/hora (vermelha se atrasada), repetição, etiquetas, prioridade (! !! !!!)
  e bandeira. Hoje agrupa em Atrasados / Manhã / Tarde / Noite; Agendados por dia; Todos por lista.
  ⓘ (ou ⌘I, clique duplo) abre os detalhes: notas, URL, data, hora, repetição (diária, dias úteis, semanal,
  quinzenal, mensal, trimestral, semestral, anual ou personalizada com dias da semana e data de fim), aviso
  antecipado, prioridade, bandeira e lista. Subtarefas: ⌘] e ⌘[. ⌘T para hoje, ⌥⌘T para amanhã.
- **Adicionar Lembrete** no fim da lista entende português enquanto se digita (a leitura aparece embaixo):
  "amanhã às 10h", "sexta", "dia 5", "5/1 às 9h30", "15 de janeiro às 3 da tarde", "hoje à noite",
  "daqui a 2 horas", "semana que vem", "toda segunda", "todo dia às 8h", "a cada 2 semanas", "!!", "#etiqueta".
- **Avisos**: `macbook-lembretes-avisos` (systemd --user) dorme até o próximo aviso (no máximo 60 s) e acorda
  quando o arquivo muda. Notifica pelo `org.freedesktop.Notifications` com Concluído, Adiar 15 min, Adiar 1 hora
  e Amanhã; clicar abre o app no lembrete. Lembrete só com data avisa às 9h; avisos perdidos até 12 h atrás ainda
  aparecem. Como é uma notificação comum, a Central de Notificações a guarda no histórico. ~28 MB, 0 % de CPU.
- **Mesmos dados do widget Lembretes da Central de Notificações**: o widget lê e grava pela mesma loja
  (`lembretes_dados.py`); a lista antiga do widget (textos em `~/.config/macbook-notificacoes/config.json`) é
  migrada uma vez.

Dados: `~/.local/share/pomar/lembretes/lembretes.json`, gravado com trava (`flock`), arquivo temporário, `fsync` e
troca atômica; a versão anterior fica em `lembretes.json.bak` e é lida se o principal estiver corrompido.

Instalar: `sudo bash instalar.sh` (remover: `--remover`). Testes:
`python3 teste_lembretes.py [/usr/local/bin/macbook-lembretes] [/usr/local/bin/macbook-notificacoes]`.
