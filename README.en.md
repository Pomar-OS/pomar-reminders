[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Reminders

The macOS Reminders app: smart lists, dates typed in plain Portuguese and alerts with Done and Snooze.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Lembretes**).

![Reminders](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/lembretes.webp)

## What it does

- Today, Scheduled, All, Flagged and Completed with counts; My Lists with colour and icon
- Type "Dentista amanhã às 10h !!" and the date, time and priority are recognised
- Daily, weekdays, weekly, monthly, yearly or custom repeats, with early alerts
- Subtasks, tags (#home), flags, notes and URL
- On-time alerts with Done, Snooze 15 min, Snooze 1 hour and Tomorrow, kept in the Notification Centre
- The same reminders as the Notification Centre widget

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌘N | new reminder |
| ⇧⌘N | new list |
| ⌘I | show info |
| ⇧⌘C | mark as completed |
| ⇧⌘F | flag |
| ⌘] / ⌘[ | indent / outdent (subtask) |
| ⌘T / ⌥⌘T | due today / tomorrow |
| ⇧⌘H | show completed |
| ⌘1…⌘5 | smart lists |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

