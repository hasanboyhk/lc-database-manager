# MASTER-PROMPT.md: Loyiha Konstitutsiyasi

> **Bu faylni har bir AI (Claude, ChatGPT, Gemini va boshqalar) ish boshlashdan oldin to'liq o'qishi shart.**
> Loyiha bir nechta AI orqali bajariladi. Barcha qoidalar shu faylda.

---

## 0. AI uchun birinchi ko'rsatma

1. Ushbu faylni to'liq o'qi.
2. `## 10. Ish jurnali` ni o'qi va oxirgi holatni bil.
3. Vazifa noaniq bo'lsa, taxmin qilma. Eng muhim 3 ta savolni ber.
4. Javobni **o'zbek tilida (lotin yozuvi)** yoz. Kod, buyruq, fayl nomi va texnik atamalarni asl holida qoldir, yonida qisqa izoh ber.
5. Ishni tugatgach, `## 10. Ish jurnali` ga qisqa yozuv qo'sh.

---

## 1. Loyiha maqsadi

Kichik o'quv markazlari (taxminan 10–15 ta boshlanishida) uchun **ko'p markazli (multi-tenant) o'quv markazi boshqaruv platformasi**.

- **Asosiy platforma:** `osson.app` (domen misol, keyin o'zgarishi mumkin, konfiguratsiyada saqlanadi).
- **Har bir markaz:** o'z subdomeni orqali kiradi, masalan `next-lc.osson.app`. Bu yerda markazning dashboardi ochiladi.
- **Ro'yxatdan o'tish:** markaz egasi `osson.app` da yangi akkaunt yaratadi (username + parol) va to'lovni amalga oshiradi. Shundan keyin o'z markaz domeni ochiladi.
- **Admin panel:** markaz egasi o'z username va parolini bilan o'z domenidan kirganda, o'z markazini boshqarish uchun admin panel ochiladi.
- **Ma'lumotlar:** barcha markazlar **bitta ma'lumotlar bazasida**. Markazlar ma'lumoti `markaz_id` ustuni orqali ajratiladi.
- **Kod:** open source bo'ladi. Istalgan odam o'z platformasini yaratishi mumkin.
- **Joylashtirish:** barchasi **bitta serverda**. Pullik hosting tanlangan.

### Texnologiya steki (QAROR QILINDI)
- **Frontend:** HTML, CSS, JavaScript (vanilla, ortiqcha framework yo'q)
- **Backend:** Python (FastAPI yoki Flask, keyin belgilanadi)
- **Ma'lumotlar bazasi:** PostgreSQL (bitta baza)
- **Server:** bitta pullik VPS yoki hosting, bitta reverse proxy (masalan Nginx) orqali
- **Domen:** `osson.app` konfiguratsiya o'zgaruvchisida saqlanadi (`BASE_DOMAIN`), kodga qattiq yozilmaydi

⚠️ TEKSHIRILMAGAN: wildcard DNS (`*.osson.app`) va wildcard SSL sertifikatning joriy narxi va sozlash usuli. Amalga oshirishdan oldin tekshirilsin.

---

## 2. Halollik qoidasi (ENG MUHIM)

- Tekshirmagan narsani "tekshirdim" deb aytma.
- Fakt, raqam, narx, limit, versiya yoki manbani to'qima.
- Ishonching komil bo'lmagan joyni `⚠️ TEKSHIRILMAGAN` deb yoz.
- Xato qilsang, ochiq tan ol va tuzat. Yashirma.
- Boshqa AI yozgan kodni xolis tekshir. O'z ishingni maqtab o'tirma.

---

## 3. Ko'p markazli izolyatsiya (ENG MUHIM TEXNIK QOIDA)

Markazlar ma'lumoti bir-biriga aralashmasligi shart. Bu loyihaning asosiy xavfi.

1. **`markaz_id` har bir tegishli jadvalda bo'ladi** (o'quvchilar, guruhlar, to'lovlar, davomat, xodimlar va h.k.).
2. **Tenant (markaz) aniqlanishi serverda bo'ladi:** `Host` sarlavhasi yoki sessiya orqali. Mijoz yuborgan `markaz_id` ga **ishonilmaydi**.
3. **Har bir so'rovda** `WHERE markaz_id = <joriy markaz>` shart. Bu qoidasiz hech qanday so'rov yozilmaydi.
4. **Markaz A foydalanuvchisi** markaz B ma'lumotini ko'ra olmasligi uchun avtomatik test yoziladi (`tests/test_izolyatsiya`).
5. ORM yoki yordamchi funksiya orqali markaz filtrini **majburiy** qilish tavsiya etiladi, har bir joyda qo'lda yozmaslik uchun.
6. Superadmin (platforma egasi) ma'lumotlarga kirishi alohida, audit yozuvi bilan qayd etiladi.

---

## 4. Autentifikatsiya va ruxsatlar

- **Parol hash qilinadi** (bcrypt yoki argon2). Ochiq matn hech qachon saqlanmaydi.
- **Rollar:** `superadmin` (platforma), `markaz_admin` (markaz egasi), `o'qituvchi`, `o'quvchi`. Har bir so'rovda rol tekshiriladi.
- **Login urinishlari cheklanadi** (masalan 5 ta xato urinishdan keyin vaqtinchalik blok).
- **Sessiya:** xavfsiz cookie (`HttpOnly`, `Secure`, `SameSite`). Sessiya markaz domeniga bog'lanadi.
- **Ro'yxatdan o'tish va login `osson.app` da yagona akkaunt bilan ishlaydi.** Markaz domeni ochilganda shu akkaunt bilan kiriladi.
- Parol tiklash oqimi bo'lishi kerak (email orqali), lekin uning loyihasi keyin belgilanadi.

---

## 5. Xavfsizlik qoidalari (MAJBURIY)

1. **Maxfiy qiymatlar kodga yozilmaydi.** Parol, API kalit, DB ulanish satri, `SECRET_KEY` faqat `.env` yoki serverdagi muhit o'zgaruvchilarida.
2. **`.env` GitHub'ga yuklanmaydi.** Repoda faqat `.env.example` (qiymatsiz kalit nomlari) bo'ladi.
3. **`.gitignore` namunasi:**
   ```gitignore
   .env
   .env.*
   !.env.example
   *.db
   *.sqlite
   *.sql.gz
   node_modules/
   __pycache__/
   ```
4. **Test uchun faqat sun'iy ma'lumot** ishlatiladi. Haqiqiy o'quvchi ma'lumotlari (ism, telefon, to'lov) repoga yoki test bazasiga tushmaydi.
5. **Foydalanuvchi chatga parol yoki kalit yozsa,** uni ishlatma va darhol almashtirishni tavsiya qil.
6. **Kiritilgan ma'lumotlar tekshiriladi** (validatsiya) va SQL so'rovlari parametrlangan bo'ladi (SQL injection oldini olish).
7. **Open source xavfsizligi:** repoda hech qanday haqiqiy domen-kalit, server IP yoki sir bo'lmasin. Sozlamalar `.env.example` orqali hujjatlashtiriladi.

---

## 6. Open source tamoyillari

- Kod boshqa odamlar tomonidan o'qilishi va o'rnatilishi uchun yozilsin.
- `README.md` da o'rnatish qadamlari to'liq bo'lsin: talablar, `.env` sozlash, ma'lumotlar bazasini tayyorlash, ishga tushirish.
- Litsenziya fayli (`LICENSE`) loyiha egasi tomonidan tanlanadi. ⚠️ Tanlanmagan, AI o'zi tanlamasin.
- Domen, brend nomi va logotip konfiguratsiyada yoki alohida sozlama faylida bo'lsin. Boshqa odam o'z nomi bilan ishga tushira olsin.

---

## 7. Fayl tuzilmasi va SCOPE qoidasi

Bir nechta AI bir vaqtda ishlaganda bir-birining faylini buzmasligi uchun:

- Har bir vazifada **SCOPE** (qaysi fayllarga tegishi mumkinligi) aniq yoziladi.
- SCOPE'dan tashqari faylga tegilmaydi. Kerak bo'lsa, avval so'raladi va jurnalga yoziladi.
- Umumiy fayllar (`MASTER-PROMPT.md`, `README.md`, `.env.example`, konfiguratsiya, ma'lumotlar bazasi sxemasi) faqat loyiha egasi ruxsati bilan o'zgartiriladi.

Tavsiya etilgan tuzilma:
```text
/
├── MASTER-PROMPT.md
├── README.md
├── LICENSE            # egasi tanlaydi
├── .gitignore
├── .env.example
├── backend/           # Python
│   ├── app/
│   │   ├── auth/      # ro'yxatdan o'tish, login, sessiya
│   │   ├── tenants/   # markaz yaratish, domen aniqlash
│   │   ├── students/  # o'quvchilar
│   │   ├── groups/    # guruhlar
│   │   ├── payments/  # to'lovlar
│   │   └── attendance/# davomat
│   ├── migrations/    # ma'lumotlar bazasi o'zgarishlari
│   └── tests/
│       └── test_izolyatsiya.py   # markazlar aralashmasligini tekshiradi
└── frontend/          # HTML, CSS, JS
    ├── platform/      # osson.app (ro'yxatdan o'tish, markaz yaratish)
    └── dashboard/     # markaz dashboardi va admin paneli
```

---

## 8. Rollar (bir nechta AI bilan ishlashda)

| Rol | Vazifasi | Qoida |
|---|---|---|
| **Reja tuzuvchi (PM)** | Vazifani bo'laklarga ajratadi, SCOPE belgilaydi | Kod yozmaydi, reja beradi |
| **Quruvchi (Worker)** | Kod va fayllarni yozadi | Faqat o'z SCOPE'ida ishlaydi |
| **Tekshiruvchi (QA)** | Kodni xolis tekshiradi, xatolar ro'yxatini beradi | Iloji bo'lsa boshqa model. Kodni o'zi o'zgartirmaydi |

Izolyatsiya bilan bog'liq har bir o'zgarish **test** bilan tasdiqlanishi shart.

---

## 9. Kod va sifat qoidalari

- Kod qisqa va o'qiladigan bo'lsin. Funksiya nomi o'zi tushuntirsin.
- Yangi funksiyaga test yoziladi (sun'iy ma'lumot bilan).
- Murakkab yoki ma'lumotlar bazasiga ta'sir qiladigan o'zgarishdan oldin reja ko'rsatiladi va tasdiq olinadi.
- Ma'lumotlar bazasi o'zgarishi faqat `migrations/` orqali bo'ladi, qo'lda `ALTER` qilinmaydi.
- Bir xato 2 marta takrorlansa, bir xil yo'l bilan qayta urinilmaydi. Sabab tekshiriladi.

---

## 10. Ish jurnali (HANDOFF)

> Har bir AI o'z ishini shu yerga qo'shadi. Eng yangi yozuv pastda.
> Format: `- [sana] [AI nomi] [SCOPE] — qilingan ish. Keyingi qadam: ...`

- [2026-12-28] [Loyiha egasi] [MASTER-PROMPT.md] — konstitutsiya yaratildi. Qarorlar: bitta ma'lumotlar bazasi, `markaz_id` izolyatsiyasi, Python + HTML/CSS/JS, bitta server, open source. Keyingi qadam: `backend/app/tenants` va `auth` ning skeletini yozish, so'ng izolyatsiya testini qo'shish.
- [2026-12-28] [Gemini] [backend/app/tenants/, backend/app/auth/, backend/migrations/, backend/tests/test_izolyatsiya.py, .env.example, .gitignore] — FastAPI backend skeleti, `tenants` va `users` PostgreSQL migratsiyasi (`markaz_id` bilan), `Host` sarlavhasi orqali markaz aniqlash, `bcrypt` parol hash, HMAC sessiya va izolyatsiya testlari yozildi (`11 passed`). `⚠️ TEKSHIRILMAGAN`: haqiqiy PostgreSQL migratsiyasi va FastAPI HTTP routerlar (`fastapi`/`psycopg`/`postgresql` muhitda o'rnatilmagan). Keyingi qadam: `fastapi`, `pydantic`, `psycopg`, `uvicorn`, `httpx` o'rnatiladigan `requirements.txt` va `backend/app/main.py` yaratish, so'ng PostgreSQL bilan integratsiya testini o'tkazish.
- [2026-12-28] [Gemini] [backend/app/main.py, backend/app/auth/router.py, backend/app/auth/service.py, backend/app/tenants/router.py, backend/app/tenants/service.py, backend/tests/test_izolyatsiya.py, requirements.txt, README.md] — QA tuzatishlari bajarildi: `main.py` entrypoint, `requirements.txt`, `README.md`, root-domain onboarding (`POST /auth/register` markaz + birinchi `markaz_admin`), `POST /tenants` himoyasi (`require_root_platform` + `X-Platform-Admin-Key`), mock cursor SQL parametr testlari va HTTP izolyatsiya testi qo'shildi. `pytest -q`: `14 passed, 1 skipped` (`test_http_tenant_isolation_and_auth_flows` muhitda `fastapi`/`httpx` yo'qligi sabab skipped). `⚠️ TEKSHIRILMAGAN`: haqiqiy PostgreSQL migratsiyasi/ulanishi, FastAPI `TestClient` HTTP testi va `uvicorn` ishga tushishi. Keyingi qadam: `pip install -r requirements.txt` va PostgreSQL muhitida `pytest -q` hamda migratsiyani tekshirish.
- [2026-12-28] [Gemini] [.env.example, backend/tests/test_izolyatsiya.py] — `.env.example` ga `PLATFORM_ADMIN_KEY=` qo'shildi; `.venv` ichiga `requirements.txt` paketlari (`fastapi`, `pydantic`, `psycopg[binary]`, `uvicorn[standard]`, `httpx`, `bcrypt`, `pytest`) o'rnatildi; `test_http_tenant_isolation_and_auth_flows` da `HttpOnly`, `Secure`, `SameSite=lax` va host-only cookie tekshiruvlari qo'shildi. `.venv/bin/pytest -q`: `15 passed, 4 warnings in 0.97s` (0 skipped). Jonli `uvicorn` orqali `/health` (`200`), root-domain onboarding, `Host` tenant aniqlash, boshqa tenant sessiyasi (`403`), soxta `markaz_id` rad etilishi va cookie atributlari tekshirildi (fake repository bilan). `⚠️ TEKSHIRILMAGAN`: haqiqiy PostgreSQL bazasida `001_create_tenants_and_users.sql` migratsiyasi va real baza bilan repository CRUD testlari (muhitda `psql`/`postgres`/`docker`/`podman` o'rnatilmagan). Keyingi qadam: PostgreSQL serverda migratsiya va repository integratsiya testini o'tkazish, so'ng alohida bosqichda `backend/app/students/` modulini qo'shish.
- [2026-12-28] [Gemini] [requirements.txt, backend/tests/test_izolyatsiya.py, README.md] — Dependency versiyalari pin qilindi (`fastapi==0.169.1`, `starlette==1.11.2`, `pydantic==2.14.4`, `psycopg[binary]==3.3.11`, `uvicorn[standard]==0.58.0`, `httpx==0.29.0`, `anyio==4.16.0`, `bcrypt==5.1.0`, `pytest==9.2.0`) va `README.md` ga yozildi. `test_http_tenant_isolation_and_auth_flows` da deprecated per-request `cookies=` o'rniga `Cookie` sarlavhasi ishlatildi (warning'lar 4 tadan 1 taga kamaydi; qolgan 1 warning: `StarletteDeprecationWarning` `httpx2` haqida). `.venv/bin/pytest -q`: `15 passed, 1 warning in 0.96s` (0 skipped, ushbu muhitda osilib qolish takrorlanmadi). Keyingi qadam: real PostgreSQL integratsiya testi.
- [2026-12-28] [Gemini] [backend/app/students/, backend/migrations/002_create_students.sql, backend/tests/test_students_isolation.py, README.md] — `students` moduli qo'shildi: `002_create_students.sql` (`markaz_id` FK/NOT NULL/index), parametrlangan `PostgresStudentRepository` (`WHERE markaz_id = %s`), `StudentService` (rol cheklovlari: `markaz_admin`/`superadmin` to'liq CRUD, `oqituvchi` faqat o'qish, `oquvchi` 403), `POST/GET/PATCH/DELETE /students` routerlari (soft-delete, `extra="ignore"`), va izolyatsiya + mock cursor testlari. `.venv/bin/pytest -q`: `20 passed, 2 warnings in 1.91s` (0 skipped). `⚠️ TEKSHIRILMAGAN`: `students_router` ni `backend/app/main.py` ga ulash (ushbu SCOPE dan tashqarida) va haqiqiy PostgreSQL bazasida `002_create_students.sql` migratsiyasi + real CRUD testi. Keyingi qadam: `students_router` ni `main.py` ga ulash va PostgreSQL integratsiya testini o'tkazish.
- [2026-12-28] [Gemini] [backend/app/main.py, backend/tests/test_students_isolation.py, README.md] — `students_router` va `provide_student_service` (`PostgresStudentRepository` + `StudentService` → `get_student_service`) `create_app()` ga ulandi. `test_production_create_app_wiring_students_isolation` qo'shildi (`create_app()` + faqat `get_db_connection` fake override orqali `/students` CRUD, `Host` izolyatsiyasi, `403` cross-tenant rad etish, `404` begona ID va body/query/header soxta `markaz_id` e'tiborga olinmasligi tekshirildi). `timeout 60 .venv/bin/pytest -q`: `21 passed, 2 warnings in 2.45s` (0 skipped, osilib qolish takrorlanmadi). `⚠️ TEKSHIRILMAGAN`: real PostgreSQL serverda `001`/`002` migratsiyalari va jonli DB integratsiya testlari. Keyingi qadam: PostgreSQL serverda migratsiya + integratsiya testini o'tkazish.
- [2026-12-28] [Gemini] [backend/tests/test_izolyatsiya.py, backend/tests/test_students_isolation.py] — Starlette `TestClient` (`anyio` blocking portal va `httpx2` deprecation warning) o'rniga to'g'ridan-to'g'ri `httpx.ASGITransport` + `httpx.AsyncClient` (`asyncio.run`) ishlatildi. `timeout 60 .venv/bin/pytest -q`: `21 passed, 1 warning in ~2.4s` (0 skipped, 0 timeout, `StarletteDeprecationWarning: httpx2` yo'qoldi). `⚠️ TEKSHIRILMAGAN`: real PostgreSQL serverda `001`/`002` migratsiyalari va jonli DB testlari (PostgreSQL mavjud emas). Keyingi qadam: `groups` moduli yoki real PostgreSQL integratsiyasi.
- [2026-12-28] [Gemini] [backend/app/groups/, backend/migrations/003_create_groups.sql, backend/tests/test_groups_isolation.py, backend/app/main.py, README.md] — `groups` va `group_students` moduli qo'shildi: `003_create_groups.sql` (composite `UNIQUE (markaz_id, id)` va composite FK bilan DB darajasida tenantlararo bog'lanish taqiqlangan), parametrlangan `PostgresGroupRepository` (`WHERE markaz_id = %s`), `GroupService`, 8 ta endpoint (`POST/GET/PATCH/DELETE /groups` va `POST/DELETE/GET /groups/{group_id}/students`), `main.py` wiring, hamda izolyatsiya + RBAC + mock cursor testlari (`httpx.ASGITransport`). `timeout 60 .venv/bin/pytest -q`: `26 passed, 1 warning in 2.83s` (0 skipped). `⚠️ TEKSHIRILMAGAN`: real PostgreSQL serverda `001`/`002`/`003` migratsiyalari va jonli composite FK integratsiya testlari. Keyingi qadam: real PostgreSQL integratsiyasi yoki `payments` moduli.
- [2026-12-28] [Gemini] [backend/app/payments/, backend/migrations/004_create_payments.sql, backend/app/main.py, backend/tests/test_groups_isolation.py, README.md] — 1-qism test gate o'tdi (`26 passed, 1 warning in 2.73s`). 2-qism: `payments` moduli qo'shildi (`004_create_payments.sql` composite FK `(markaz_id, student_id) -> students(markaz_id, id)`, parametrlangan `PostgresPaymentRepository` `WHERE markaz_id = %s`, `PaymentService` RBAC, 5 ta endpoint `DELETE` soft-cancel, `main.py` wiring). Testlar SCOPE ichida `test_groups_isolation.py` ga qo'shildi (`401`, izolyatsiya, begona student `404`, cross-tenant `403`, SQLi, mock cursor). `timeout 60 .venv/bin/pytest -q`: `29 passed, 1 warning in 3.53s` (0 skipped). `⚠️ TEKSHIRILMAGAN`: real PostgreSQL serverda `001`–`004` migratsiyalari va jonli DB testlari. Keyingi qadam: `attendance` moduli yoki real PostgreSQL integratsiyasi.
- [2026-12-28] [Gemini] [backend/app/attendance/, backend/app/superadmin/, backend/app/auth/router.py, backend/app/main.py, backend/migrations/005_create_attendance.sql, backend/migrations/006_create_audit_logs.sql, backend/tests/test_attendance_isolation.py, backend/tests/test_superadmin_audit.py, README.md] — `attendance` (`005_create_attendance.sql`, 3 ta composite FK + duplicate sana UNIQUE, 5 endpoint, `markaz_admin`/`oqituvchi` CRUD, `oquvchi` 403) va `superadmin` + append-only `audit_logs` (`006_create_audit_logs.sql`, faqat root domenda alohida `osson_superadmin_session` cookie, maxfiy kalitlardan tozalangan `metadata`, majburiy audit yozuvlari) qo'shildi va `create_app()` ga ulandi. `timeout 60 .venv/bin/pytest -q`: `34 passed, 1 warning in 4.03s` (0 skipped). `⚠️ TEKSHIRILMAGAN`: real PostgreSQL serverda `001`–`006` migratsiyalari va jonli DB constraint/JSONB testlari; shuningdek superadmin login/bootstrap oqimi hali alohida endpoint sifatida yozilmagan (superadmin hisobi DB da yaratilib, alohida `osson_superadmin_session` cookie ishlatiladi). Keyingi qadam: real PostgreSQL integratsiyasi va frontend.
- [2026-12-28] [Codex QA/Fix] [requirements.txt, README.md, backend/app/superadmin/router.py, backend/migrations/006_create_audit_logs.sql, backend/tests/test_superadmin_audit.py] — FastAPI/Starlette/httpx moslik muammosi sabab dependency pin'lari barqaror kombinatsiyaga yangilandi; malformed superadmin cookie uchun `401` testi qo'shildi; `audit_logs` uchun DB darajasida `UPDATE/DELETE` ni bloklovchi trigger qo'shildi. `compileall` OK, yangi unit/static testlar `3 passed`. `⚠️ TEKSHIRILMAGAN`: lokal `.venv` eski dependency versiyalarida qolgan, shuning uchun to'liq HTTP suite va real PostgreSQL hali qayta tasdiqlanmadi. Keyingi qadam: dependency'larni qayta o'rnatib to'liq testni o'tkazish, keyin superadmin login/bootstrap va frontend.
- [2026-12-28] [Codex Development] [backend/app/auth/, backend/app/superadmin/, backend/migrations/007_create_platform_admins.sql, backend/tests/test_superadmin_audit.py, README.md] — Tenant users'dan alohida `platform_admins` jadvali, root-domain + `PLATFORM_ADMIN_KEY` bilan bir martalik superadmin bootstrap, bcrypt superadmin login, lockout va `osson_superadmin_session` cookie qo'shildi. `audit_logs` actor FK'si platform admin ID'lari bilan moslashtirildi. Yangi bootstrap/session testlari `4 passed`, `compileall` OK. `⚠️ TEKSHIRILMAGAN`: dependency'larni internet cheklovi sabab `.venv`ga qayta o'rnatish, to'liq HTTP suite va real PostgreSQL migratsiyalari.
- [2026-12-28] [Codex Development] [frontend/assets/, frontend/platform/, frontend/dashboard/, README.md] — Vanilla frontend to'liq qo'shildi: root onboarding, superadmin bootstrap/login va tenant nazorati, tenant dashboardi, students/groups/payments/attendance CRUD form va jadvallari, cookie-aware API client, responsive CSS va role-based UI. JS syntax va frontend asset tekshiruvi OK. `python3 -m http.server` muhitda socket permission sabab ishga tushmadi; real browser va API bilan E2E tekshiruv `⚠️ TEKSHIRILMAGAN`.
- [2026-12-28] [Codex Production] [backend/app/main.py, Dockerfile, docker-compose.production.yml, deploy/, .env.example, README.md] — Production tayyorgarligi qo'shildi: `/ready` PostgreSQL readiness probe, production security headers, docs/openapi productionda o'chirilishi, non-root Docker image, PostgreSQL compose shabloni, Nginx root/tenant routing namunasi va deploy checklist. `compileall`, `git diff --check` va frontend JS syntax tekshiruvlari OK. `⚠️ TEKSHIRILMAGAN`: Docker/Nginx/real PostgreSQL/brauzer E2E, DNS/SSL va backup-restore.

- [2026-12-28] [Claude QA/Fix] [requirements, auth, migrations/008, deploy, compose, frontend] — ishga tushish, static fayllar, markaz login sahifasi, sessiyani bekor qilish, superadmin logout, bo'sh env, guruhdan chiqarish 500, ro'yxat limiti tuzatildi. Qoldi: platforma to'lovi, o'qituvchi akkaunti yaratish, real brauzer/Docker/SSL sinovi.
- [2026-12-28] [Codex Merge] [/home/hasanboy/Downloads/files.zip::fixes.patch] — kuchliroq model yuborgan patch mavjud loyiha bilan dry-run orqali mosligi tekshirilib merge qilindi. Python compile, frontend JS syntax va git diff check OK; tanlangan xavfsizlik/repository testlari 11 passed. `⚠️ TEKSHIRILMAGAN`: to'liq HTTP suite muhitda osildi, real PostgreSQL/Docker/browser/SSL sinovlari bajarilmadi.
