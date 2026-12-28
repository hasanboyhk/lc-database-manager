# Multi-Tenant Learning Center Platform (Backend)

Ko'p markazli (multi-tenant) o'quv markazlarini boshqarish platformasi. Barcha markazlar bitta PostgreSQL bazasida saqlanadi va `markaz_id` ustuni hamda HTTP `Host` sarlavhasi orqali ajratiladi.

## Talablar

- Python 3.11+ (sinov muhiti: Python 3.13)
- PostgreSQL

## 1. Virtual muhit va kutubxonalar

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Pin qilingan va tekshirilgan asosiy versiyalar (`requirements.txt`):
- `fastapi==0.115.6`
- `pydantic==2.10.4`
- `psycopg[binary]==3.3.11`
- `uvicorn[standard]==0.34.0`
- `httpx==0.28.1`
- `anyio==4.8.0`
- `bcrypt==5.1.0`
- `pytest==9.2.0`

## 2. Muhit o'zgaruvchilari (`.env`)

`.env.example` dan nusxa oling va qiymatlarni to'ldiring (`.env` fayli Git'ga yuklanmaydi):

```bash
cp .env.example .env
```

Majburiy o'zgaruvchilar:
- `BASE_DOMAIN` — asosiy platforma domeni (masalan `osson.app`, lokal testda `example.test`).
- `DATABASE_URL` — PostgreSQL ulanish satri (`postgresql://USER:PASSWORD@HOST:5432/DBNAME`).
- `SECRET_KEY` — sessiya tokenlarini imzolash uchun kamida 16 (tavsiya: 32+) belgili tasodifiy sir.
- `PLATFORM_ADMIN_KEY` — `POST /tenants` endpointini himoyalash uchun kamida 16 belgili tasodifiy sir (`X-Platform-Admin-Key` sarlavhasi orqali yuboriladi).

Qo'shimcha o'zgaruvchilar:
- `SESSION_COOKIE_NAME` — standart: `osson_session`.
- `SESSION_TTL_SECONDS` — standart: `43200` (12 soat).
- `SESSION_COOKIE_SECURE` — standart: `true` (faqat lokal HTTP testlarda `false`).
- `BCRYPT_ROUNDS` — standart: `12`.
- `MAX_LOGIN_ATTEMPTS` — standart: `5`.
- `LOGIN_LOCK_SECONDS` — standart: `900` (15 daqiqa).

## 3. PostgreSQL migratsiyasi

Ma'lumotlar bazasini tayyorlang va migratsiyalarni ketma-ket bajaring (`001`–`007`):

```bash
set -a && source .env && set +a
psql "$DATABASE_URL" -f backend/migrations/001_create_tenants_and_users.sql
psql "$DATABASE_URL" -f backend/migrations/002_create_students.sql
psql "$DATABASE_URL" -f backend/migrations/003_create_groups.sql
psql "$DATABASE_URL" -f backend/migrations/004_create_payments.sql
psql "$DATABASE_URL" -f backend/migrations/005_create_attendance.sql
psql "$DATABASE_URL" -f backend/migrations/006_create_audit_logs.sql
psql "$DATABASE_URL" -f backend/migrations/007_create_platform_admins.sql
```

## 4. Serverni ishga tushirish

```bash
set -a && source .env && set +a
uvicorn backend.app.main:app --reload
```

API asosiy oqimlari:
- `GET /health` — server holati.
- `POST /auth/register` — faqat `BASE_DOMAIN` (root domen) da yangi markaz va birinchi `markaz_admin` foydalanuvchisini yaratadi. Mijoz yuborgan `markaz_id` e'tiborga olinmaydi.
- `POST /tenants` — faqat `BASE_DOMAIN` da va to'g'ri `X-Platform-Admin-Key` sarlavhasi bilan markaz yaratish.
- `GET /tenants/current` — `Host` sarlavhasi bo'yicha joriy markazni qaytaradi.
- `POST /auth/login` — `Host` sarlavhasidagi markaz bo'yicha login va `HttpOnly` host-only cookie o'rnatish.
- `POST /auth/logout` — sessiya cookie'sini o'chirish.
- `GET /auth/me` — joriy foydalanuvchi (sessiya boshqa markazga tegishli bo'lsa `403`).
- `GET /auth/users` — faqat joriy markaz foydalanuvchilari (`markaz_admin` yoki `superadmin`).

O'quvchilar (`students`) endpointlari (migratsiya: `backend/migrations/002_create_students.sql`, `main.py` ga ulangan):
- `POST /students` — yangi o'quvchi yaratish (`markaz_admin`/`superadmin`, `markaz_id` faqat `Host`/sessiyadan olinadi).
- `GET /students` — joriy markaz o'quvchilari ro'yxati (`markaz_admin`/`superadmin`/`oqituvchi`).
- `GET /students/{student_id}` — joriy markaz o'quvchisini ID bo'yicha olish (`markaz_admin`/`superadmin`/`oqituvchi`).
- `PATCH /students/{student_id}` — o'quvchi ma'lumotini yangilash (`markaz_admin`/`superadmin`).
- `DELETE /students/{student_id}` — soft-delete (`is_active = FALSE`, `markaz_admin`/`superadmin`).

Guruhlar (`groups`) endpointlari (migratsiya: `backend/migrations/003_create_groups.sql`, `main.py` ga ulangan):
- `POST /groups` — yangi guruh yaratish (`markaz_admin`/`superadmin`, `markaz_id` faqat `Host`/sessiyadan olinadi).
- `GET /groups` — joriy markaz guruhlari ro'yxati (`markaz_admin`/`superadmin`/`oqituvchi`).
- `GET /groups/{group_id}` — joriy markaz guruhini ID bo'yicha olish.
- `PATCH /groups/{group_id}` — guruhni yangilash (`markaz_admin`/`superadmin`).
- `DELETE /groups/{group_id}` — soft-delete (`is_active = FALSE`, `markaz_admin`/`superadmin`).
- `POST /groups/{group_id}/students/{student_id}` — o'quvchini guruhga qo'shish (DB composite FK bilan tenantlararo qo'shish taqiqlangan).
- `DELETE /groups/{group_id}/students/{student_id}` — o'quvchini guruhdan chiqarish (`markaz_admin`/`superadmin`).
- `GET /groups/{group_id}/students` — guruh o'quvchilari ro'yxati (`markaz_admin`/`superadmin`/`oqituvchi`).

To'lovlar (`payments`) endpointlari (migratsiya: `backend/migrations/004_create_payments.sql`, `main.py` ga ulangan):
- `POST /payments` — yangi to'lov yozish (`markaz_admin`/`superadmin`, DB composite FK bilan tenantlararo yozish taqiqlangan).
- `GET /payments` — joriy markaz to'lovlari ro'yxati (`markaz_admin`/`superadmin`/`oqituvchi`).
- `GET /payments/{payment_id}` — joriy markaz to'lovini ID bo'yicha olish.
- `PATCH /payments/{payment_id}` — to'lovni yangilash (`markaz_admin`/`superadmin`).
- `DELETE /payments/{payment_id}` — soft-cancel (`status = 'cancelled'`, `markaz_admin`/`superadmin`).

Davomat (`attendance`) endpointlari (migratsiya: `backend/migrations/005_create_attendance.sql`, `main.py` ga ulangan):
- `POST /attendance` — davomat yozish (`markaz_admin`/`oqituvchi`/`superadmin`, DB composite FK: o'quvchi guruhga tegishli bo'lishi shart, takroriy sana rad etiladi).
- `GET /attendance` — joriy markaz davomati ro'yxati (`markaz_admin`/`oqituvchi`/`superadmin`).
- `GET /attendance/{attendance_id}` — davomat yozuvini ID bo'yicha olish.
- `PATCH /attendance/{attendance_id}` — davomatni yangilash (`markaz_admin`/`oqituvchi`/`superadmin`).
- `DELETE /attendance/{attendance_id}` — davomat yozuvini o'chirish (`markaz_admin`/`oqituvchi`/`superadmin`).

Superadmin va audit (`superadmin`, `audit_logs`) endpointlari (migratsiya: `backend/migrations/006_create_audit_logs.sql`, faqat `BASE_DOMAIN` root domenda va alohida `osson_superadmin_session` cookie bilan):
- `POST /auth/superadmin/bootstrap` — birinchi superadminni bir marta yaratish (`PLATFORM_ADMIN_KEY` talab qilinadi).
- `POST /auth/superadmin/login` — alohida platforma admini login'i (root domenida).
- `GET /superadmin/tenants` — barcha markazlar ro'yxati (audit yoziladi).
- `GET /superadmin/tenants/{markaz_id}/students` — markaz o'quvchilari (audit yoziladi).
- `GET /superadmin/tenants/{markaz_id}/groups` — markaz guruhlari (audit yoziladi).
- `GET /superadmin/tenants/{markaz_id}/payments` — markaz to'lovlari (audit yoziladi).
- `GET /superadmin/tenants/{markaz_id}/attendance` — markaz davomati (audit yoziladi).
- `GET /superadmin/audit-logs` — read-only audit jurnali (o'zgartirish/o'chirish endpointlari yo'q).

## 5. Testlarni ishga tushirish

```bash
pytest -q
```

## 6. Frontendni ishga tushirish

Frontend vanilla HTML/CSS/JavaScript ko'rinishida `frontend/` ichida joylashgan:

- `frontend/platform/` — root domen onboarding va superadmin kirishi;
- `frontend/dashboard/` — tenant dashboardi: o'quvchilar, guruhlar, to'lovlar va davomat;
- `frontend/assets/` — umumiy API client, UI yordamchilari va responsive CSS.

Backend ishlayotgan paytda frontendni oddiy statik server orqali oching:

```bash
python3 -m http.server 8080 --directory frontend
```

Lokal `python3 -m http.server` faqat statik preview uchun; API ishlashi uchun frontend va backend bir xil origin ostida reverse proxy orqali berilishi yoki `window.APP_CONFIG.apiBase` hamda CORS alohida sozlanishi kerak. Haqiqiy deployda `platform/` root domen, `dashboard/` esa tenant subdomeni bilan reverse proxy orqali berilishi lozim. API chaqiruvlari joriy origin'ga nisbiy yuboriladi va autentifikatsiya cookie'lari `credentials: include` orqali ishlatiladi.

## Litsenziya

⚠️ Litsenziya (`LICENSE`) loyiha egasi tomonidan hali tanlanmagan.

## Production deploy

Production uchun `Dockerfile`, `docker-compose.production.yml` va Nginx namunasi `deploy/` ichida bor. To‘liq ketma-ketlikni [deploy/README.md](deploy/README.md) dan ko‘ring. `.env` dagi maxfiy qiymatlar repoga qo‘shilmasin.
