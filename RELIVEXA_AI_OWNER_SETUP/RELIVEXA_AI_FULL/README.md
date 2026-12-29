# RELIVEXA AI — Full application package

A full-stack AI 3D creation workspace with:
- Email/password registration and login
- Signed session tokens
- User-specific project library
- Text-to-3D and image-to-3D API integration with Tripo v3
- Asynchronous generation status polling
- Three.js model preview
- Project delete and download/open links
- SQLite for local development and PostgreSQL support through `DATABASE_URL`
- Vercel-compatible FastAPI entrypoint at `app/main.py`

## Important reality check
Real AI generation requires a Tripo API key and provider credits. The application does not include free AI credits. Check Tripo's current pricing and account limits before using it. Tripo-generated assets are retained on the provider side for a limited period, so production deployments should copy outputs to durable object storage.

The app is a functional first full-stack release, not a claim of full parity with WeSculpt. Advanced sculpting, retopology UI, multi-view upload UI, teams, billing, moderation, and permanent object storage are future modules.

## Run locally on Windows
Use Python 3.12.

```powershell
cd RELIVEXA_AI_FULL
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and set a long random `SECRET_KEY`. Add your Tripo API key to `TRIPO_API_KEY`.
Then run:

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. API docs: `http://127.0.0.1:8000/docs`.

## Tripo API key
1. Create an account at https://developers.tripo3d.ai/en/keys
2. Create an API key in the provider console.
3. Put it in `.env` as `TRIPO_API_KEY=...`.
4. Never paste the key into frontend JavaScript or commit `.env` to GitHub.

The app uses Tripo API v3 endpoints:
- `POST /generation/text-to-model`
- `POST /files`
- `POST /generation/image-to-model`
- `GET /tasks/{task_id}`

Provider docs: https://developers.tripo3d.ai/en/docs/introduction

## Vercel deployment
1. Push this project to a GitHub repository.
2. In Vercel, import that repository.
3. Set the Root Directory to the folder containing `app/` and `requirements.txt`.
4. Vercel detects the FastAPI app at `app/main.py`. Do not add a second API wrapper.
5. Add Environment Variables:
   - `APP_NAME` = `RELIVEXA AI`
   - `SECRET_KEY` = a long random secret (generate a different one for production)
   - `TRIPO_API_KEY` = your provider key
   - `TRIPO_MODEL` = `v3.5-20261108`
   - `DATABASE_URL` = PostgreSQL connection string from your managed database
6. Deploy.

### Critical Vercel production requirements
Do not use SQLite or local files for persistent production data on Vercel. Serverless local storage is ephemeral. Create a managed PostgreSQL database (for example Neon or Supabase) and set `DATABASE_URL`. Configure SSL in the connection string if the provider requires it. For generated files, use durable object storage (Vercel Blob, Cloudflare R2, or S3) before launching publicly. Tripo output URLs have a retention period; back them up.

## Security and production checklist
- Set a unique long `SECRET_KEY`.
- Use managed PostgreSQL.
- Add durable object storage for generated models.
- Add rate limiting and email verification before public signup.
- Configure CORS only for your actual frontend origin if frontend/backend are separated.
- Add account deletion and privacy policy / terms before public launch.
- Keep API credentials server-side only.
- Monitor provider costs and add per-user quotas.


## Owner account configuration
Set `OWNER_EMAIL` to the owner's email and `OWNER_SETUP_KEY` to a long random secret in your deployment environment. When creating the owner account, enter that secret in the Owner setup key field. Keep it private and do not commit it to GitHub. The owner role is determined on the server from `OWNER_EMAIL`; public accounts cannot grant themselves owner status.

Note: this release adds secure owner identification only. Public payment checkout, subscription enforcement, and paid-generation credits still need to be implemented before charging customers.
