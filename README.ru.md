# TinyASR для Home Assistant

[English](README.md) · **Русский**

Приложение Home Assistant (раньше «дополнение»): локальное распознавание речи для [Assist](https://www.home-assistant.io/voice_control/) на [TinyASR](https://github.com/dkaraush/tinyasr) по протоколу [Wyoming](https://github.com/OHF-Voice/wyoming). Маленькое и быстрое, понимает **русский, английский и украинский**.

> **Статус: экспериментальный.** Работает на Raspberry Pi 5, но в реальной работе проверено мало.

## Подойдёт ли вам

| | TinyASR (это приложение) | GigaAM в приложении Whisper |
|---|---|---|
| Память на Raspberry Pi 5 | около 85 МБ в покое | около 1,6 ГБ |
| Русские команды, близкий микрофон (доля ошибочных слов) | 6,9 % | 2,7 % |
| Русские команды, дальний микрофон (доля ошибочных слов) | 22,6 % | 9,5 % |

Берите, если память важнее последних процентов точности. Если сателлит слышит вас через всю комнату, а память есть, модель побольше справится лучше. Точность измерена на ПК и только для русского: метод и оговорки в [описании замера](docs/BENCHMARK.md).

## Установка

Нужен Home Assistant OS (или Supervised) на `aarch64` или `amd64`.

1. Добавьте репозиторий в магазин приложений:

   [![Добавить репозиторий в Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJoni-Lover%2Fwyoming-tinyasr)

   Или вручную: **Настройки → Приложения → Установить приложение**, меню **⋮** → **Репозитории**, адрес `https://github.com/Joni-Lover/wyoming-tinyasr`.
2. Установите **TinyASR** и запустите.
3. Примите обнаруженную интеграцию **Wyoming** в разделе **Настройки → Устройства и службы**.
4. В разделе **Настройки → Голосовые ассистенты** выберите TinyASR как распознавание речи.

Настройки и решение проблем: [документация приложения](tinyasr/DOCS.md) (на английском).

## Участие и лицензия

Сообщения об ошибках и pull request приветствуются: [CONTRIBUTING.md](CONTRIBUTING.md). О проблемах безопасности сообщайте [приватно](SECURITY.md). Лицензия кода репозитория: [GPL-3.0](LICENSE); лицензии компонентов перечислены в [README.md](README.md#license-and-credits).
