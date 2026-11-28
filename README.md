# Achievement Tracker

## Установка

```bash
apt install python3.10-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
deactivate
```

## Конфигурация `.env`

```
cp .env.example .env
```

```bash
# SECRET_KEY
python3 -c "import secrets; print(secrets.token_hex(32))"

# PASSWORD_HASH
python3 -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('мой_пароль'))"
```

## Локальный запуск

```bash
flask --app wsgi create-index
python run.py
```

## Продакшен (systemd + nginx + gunicorn)

```bash
mkdir -p /var/log/achievement_tracker

ln -sf \
  /root/achievement_tracker/deploy/achievement_tracker.service \
  /etc/systemd/system/achievement_tracker.service
systemctl daemon-reload
systemctl enable --now achievement_tracker

ln -sf \
  /root/achievement_tracker/deploy/nginx.conf \
  /etc/nginx/sites-enabled/achievement_tracker
nginx -t && systemctl restart nginx

# logrotate
ln -sf /root/achievement_tracker/deploy/achievement_tracker.logrotate \
       /etc/logrotate.d/achievement_tracker
```

## Миграция старых данных

Новый формат дня: `hours: {"10:00": {category: personal|work, note}}` + `diary`.
Перенос из выгрузок старого time_tracker (`scripts/timetracker.json`)
и старых дней (`scripts/days.json`):

```bash
python scripts/migrate_to_diary.py           # предпросмотр -> scripts/diary.json
python scripts/migrate_to_diary.py --apply   # запись в MongoDB (upsert по date)
```

Записями считаются строки, начинающиеся с «-» (как в yaml-списке).
Активности time_tracker получают категорию (work — только «Работал»),
записи дней в рамках категории перемешиваются и случайно, но равномерно
раскладываются по часам категории (приклеиваясь к записям time_tracker,
часы «Спал» не используются; при нехватке часов записи склеиваются),
`diary` переносится в поле «О дне» целиком и не перемешивается.
Зерно случайности — дата, повторные запуски идентичны.

## Запуск тестов

```bash
pytest -q
```