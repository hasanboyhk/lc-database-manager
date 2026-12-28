# Deploy

1. `.env` yarating (`.env.example` dan): `BASE_DOMAIN`, `SECRET_KEY`, `PLATFORM_ADMIN_KEY`, `POSTGRES_*`.
2. `docker compose --env-file .env -f docker-compose.production.yml up -d --build`
3. Migratsiyalar faqat **bo'sh** bazada avtomatik bajariladi. Mavjud bazaga yangisini qo'lda bering (avval backup):
   `docker compose --env-file .env -f docker-compose.production.yml exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backend/migrations/008_session_version_and_attendance_fk.sql`
4. DNS: `BASE_DOMAIN` va `*.BASE_DOMAIN` serverga yo'naltirilsin.
5. **HTTPS shart** (Certbot, Cloudflare va h.k.): compose faqat 80-portni ochadi, sessiya cookie esa `Secure`. HTTPS'siz login ishlamaydi.
6. Superadminni root domenida bootstrap qiling, so'ng `PLATFORM_ADMIN_KEY` ni almashtiring.
