# PrintHub — веб-платформа колективного 3D-друку

Кваліфікаційна робота магістра: «Створення веб-платформи для колективного 3D-друку з системою автоматизованого білінгу та нестингу замовлень».

## Структура
- `backend/core` — доменне ядро без залежності від Django: аналіз STL, білінг, нестинг (MaxRects), диспетчеризація (EFT), автомат станів
- `backend/apps` — Django-застосунки (моделі, сервіси, REST API), `backend/printhub` — налаштування, Celery
- `backend/tests` — модульні тести ядра (`python -m pytest -v tests`)
- `backend/experiments` — обчислювальні експерименти для розділу 3 (`python experiments/run_experiments.py`)
- `frontend` — React + TypeScript клієнт
- `docker-compose.yml` — розгортання (api, worker, beat, db, redis, web)

## Запуск (Windows, Docker Desktop)
1. Скопіюйте теку `printhub` у `C:\printhub` (без OneDrive і кирилиці в шляху).
2. Відкрийте PowerShell у `C:\printhub` і виконайте:
```
copy .env.example .env
docker compose up -d --build
docker compose exec api python manage.py createsuperuser
```
3. Адмінпанель: http://localhost/admin — додайте матеріали, користувача-виробника (role = maker) і принтер.
4. Сайт: http://localhost — увійдіть логіном і паролем.

Зупинити: `docker compose down`. Подивитися журнали: `docker compose logs -f api`.
