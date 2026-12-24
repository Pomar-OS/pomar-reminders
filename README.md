🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Lembretes

O Lembretes do macOS: listas inteligentes, datas em português ao digitar e avisos com Concluído e Adiar.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Lembretes](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/lembretes.webp)

## O que faz

- Hoje, Agendados, Todos, Sinalizados e Concluídos com contagem; Minhas Listas com cor e ícone
- Digite "Dentista amanhã às 10h !!" e a data, a hora e a prioridade são reconhecidas
- Repetição diária, dias úteis, semanal, mensal, anual ou personalizada, com aviso antecipado
- Subtarefas, etiquetas (#casa), bandeira, notas e URL
- Avisos na hora certa com Concluído, Adiar 15 min, Adiar 1 hora e Amanhã, guardados na Central de Notificações
- Os mesmos lembretes do widget da Central de Notificações

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌘N | novo lembrete |
| ⇧⌘N | nova lista |
| ⌘I | mostrar informações |
| ⇧⌘C | marcar como concluído |
| ⇧⌘F | sinalizar |
| ⌘] / ⌘[ | recuar / desfazer recuo (subtarefa) |
| ⌘T / ⌥⌘T | para hoje / para amanhã |
| ⇧⌘H | mostrar concluídos |
| ⌘1…⌘5 | listas inteligentes |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

