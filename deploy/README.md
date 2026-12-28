# Production deployment checklist

1. `deploy/nginx.conf.example` nusxasida `osson.app` va `/srv/lc-database-manager` qiymatlarini haqiqiy qiymatlarga almashtiring.
2. `.env` yarating. `SECRET_KEY`, `PLATFORM_ADMIN_KEY` va PostgreSQL parolini tasodifiy, uzun qiymatlar bilan to‘ldiring. `.env` ni repoga qo‘shmang.
3. `docker compose --env-file .env -f docker-compose.production.yml up -d --build` bilan app va PostgreSQL’ni ishga tushiring.
4. Migratsiyalarni faqat ketma-ket bajaring: `001` dan `007` gacha. Production DB’da backup olmasdan migration ishlatmang.
5. `GET /health` container holatini, `GET /ready` esa PostgreSQL ulanishini tekshiradi.
6. Nginx’da HTTP → HTTPS redirect, wildcard DNS (`*.BASE_DOMAIN`) va wildcard yoki mos TLS sertifikatni sozlang.
7. Root domenida `/platform/`, tenant subdomenida `/dashboard/` ochilib, `/auth/*` va modul endpointlari backend’ga proxy qilinishini tekshiring.
8. Birinchi superadminni root domenida `PLATFORM_ADMIN_KEY` bilan bootstrap qiling va keyin platform key’ni almashtiring.
9. Loglarda parol, token, cookie yoki DB ulanish satri chiqmasligini tekshiring.
10. Deploydan keyin backup/restore sinovi va tenantlararo izolyatsiya smoke-testini bajaring.
