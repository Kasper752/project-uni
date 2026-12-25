# Как поставить ArgMap на сервер

Нужен сервер с Linux, Docker и Docker Compose, открытые порты 80 и 443. Если на них уже работает
другой веб-сервер, см. последний раздел.

## Запуск

```bash
unzip ArgMap_для_сервера_Гильванов_Сиразов_Адрианов.zip
cd ArgMap_для_сервера_Гильванов_Сиразов_Адрианов
cp .env.example .env
nano .env            # впишите SITE_ADDRESS
docker compose up -d --build
```

`SITE_ADDRESS`: домен (`argmap.example.ru`), если он уже указывает на сервер, или `http://IP-сервера`.
Проверка: откройте адрес, нажмите «Построить карту», должен появиться граф с оценкой 77.

## Режимы

- **Демо (по умолчанию).** Ключ не нужен, денег не тратит. Показывает готовый пример.
- **С Claude.** Впишите в `.env` `ANTHROPIC_API_KEY` и `ARGMAP_ACCESS_CODE` (от 12 символов), затем
  `docker compose up -d`. На сайте снимите галочку «Демо-режим» и введите код. Без кода платный режим
  не включится. Включайте его только на домене с HTTPS: по `http://` код передаётся открыто.

Поставьте лимит расходов и в Claude Console: лимиты ArgMap хранятся в памяти и сбрасываются при перезапуске.

## Обслуживание

```bash
docker compose ps                 # app должен быть healthy
docker compose logs --tail 50 app
docker compose up -d --build      # после обновления файлов
docker compose down               # остановить
```

- Пустая страница или «Invalid host header»: сайт открыт не по тому адресу, что в `SITE_ADDRESS`.
- Нет HTTPS: домен ещё не указывает на сервер или закрыт порт 80 либо 443.

## Если на сервере уже есть nginx

Уберите из `docker-compose.yml` сервис `caddy` и добавьте сервису `app` строку `ports: ["127.0.0.1:8000:8000"]`.
В nginx: `proxy_pass http://127.0.0.1:8000;`, `proxy_set_header Host $host;`, `proxy_read_timeout 300s;`,
`client_max_body_size 1m;`.
