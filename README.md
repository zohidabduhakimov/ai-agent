# AI Agent (Web UI + CLI + Tool Calling + 24/7 Cloud/VPS)

Python kutubxonalarisiz (faqat Python 3.11+ standart kutubxonasi asosida) ishlaydigan, **kod bajarish (Python Sandbox)**, **xavfsiz matematik kalkulyator**, **SQLite doimiy suhbat xotirasi**, **login himoyasi** va **24/7 Cloud/VPS deploy** tayyorligiga ega AI Agent.

## Asosiy imkoniyatlar

- **Ko'p qadamli Tool Calling**: Agent murakkab savollarni bir necha bosqichda yechadi — Python kod yozadi, natijani tekshiradi, xato chiqsa tuzatib qayta ishga tushiradi.
- **Izolyatsiya qilingan Python Sandbox (`run_python`)**: AI yozgan Python kodlar `sandbox/` papkasi ichida alohida jarayon sifatida (15 soniya timeout bilan va API kalitlaridan tozalangan muhitda) bajariladi.
- **Xavfsiz Kalkulyator (`calculate`)**: AST asosidagi matematik parser (`sqrt`, `sin`, `cos`, `log`, `factorial`, `gcd`, `pi`, `e` va boshqalar).
- **SQLite Doimiy Xotira (`data/agent.db`)**: Suhbatlar va vosita natijalari SQLite bazasida saqlanadi — server qayta ishga tushganda ham o'chib ketmaydi.
- **Login Himoyasi**: Ommaviy serverda (`0.0.0.0`) ishlaganda `AUTH_PASSWORD` majburiy; `HttpOnly` HMAC-SHA256 cookie sessiyalari va brute-force rate limit himoyasi bor.
- **Real-time Web Chat UI & CLI**: Brauzerda SSE streaming orqali real vaqtda kuzatish (`run.py`) va terminal rejimi (`cli.py`).

## Lokal ishga tushirish

```bash
python run.py
```

Brauzeringizda `http://127.0.0.1:8000` ochiladi. (Terminal rejimi uchun: `python cli.py`.)

---

## 24/7 Server / Cloud Deploy Qo'llanmasi

> **Muhim xavfsizlik qoidasi:** Serverni internetga ochishda (`HOST=0.0.0.0`) albatta `AUTH_PASSWORD` va `AUTH_SECRET` ni kiriting. `AUTH_PASSWORD` bo'lmasa server ommaviy rejimda ishga tushmaydi.

### 1-usul: Linux VPS (`systemd` — doimiy disk bilan eng ishonchli)

1. Serverga loyihani yuklang (masalan, `/opt/ai-agent`) va `.env` yarating:
   ```bash
   cp .env.example .env
   nano .env
   ```
   `.env` ichida kamida quyidagilarni to'ldiring:
   ```env
   HOST=0.0.0.0
   PORT=8000
   GEMINI_API_KEY=AIza...
   AUTH_USERNAME=admin
   AUTH_PASSWORD=kuchli_parolingiz
   AUTH_SECRET=uzun_tasodifiy_satr
   ```
2. `deploy/ai-agent.service` faylini `/etc/systemd/system/ai-agent.service` ga ko'chirib yoqing:
   ```bash
   sudo cp deploy/ai-agent.service /etc/systemd/system/ai-agent.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now ai-agent
   sudo systemctl status ai-agent
   ```
3. HTTPS uchun oldiga **Caddy** yoki **Nginx** (Certbot) qo'ying (SSE streaming uchun Nginx da `proxy_buffering off;` qo'shing).

### 2-usul: Railway / Render / Fly.io

- **Render (`render.yaml`):** Repozitoriyni GitHub ga yuklab, Render da **New → Blueprint** orqali ulang. `GEMINI_API_KEY` va `AUTH_PASSWORD` ni kiriting.
  - *Eslatma:* Render Free tarifida disk vaqtinchalik (ephemeral) bo'lgani uchun qayta deploy da `data/agent.db` tozalanadi; doimiy xotira uchun Persistent Disk (`/app/data`) ulang.
- **Railway (`Dockerfile` / `Procfile`):** Repozitoriyni ulang, Variables bo'limida `GEMINI_API_KEY`, `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_SECRET` ni kiriting (va `/app/data` ga Volume ulang).
- **Fly.io (`fly.toml`):**
  ```bash
  fly launch --no-deploy
  fly volumes create agent_data --size 1
  fly secrets set GEMINI_API_KEY="AIza..." AUTH_PASSWORD="kuchli_parol" AUTH_SECRET="$(openssl rand -hex 32)"
  fly deploy
  ```

### Parol xeshini yaratish (ixtiyoriy)

`.env` faylida ochiq parol o'rniga `scrypt` xesh saqlamoqchi bo'lsangiz:
```bash
python -c "from app.auth import hash_password; print(hash_password('parolingiz'))"
```
Chiqgan `scrypt$...` qatorini `AUTH_PASSWORD=` ga yozing.

## Testlarni ishga tushirish

```bash
python -m unittest discover -s tests -v
```
