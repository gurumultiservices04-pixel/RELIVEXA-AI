# RELIVEXA AI — Step-by-step setup

## Part A — Run on your Windows computer
1. Download and extract `RELIVEXA_AI_FULL.zip`.
2. Open the extracted `RELIVEXA_AI_FULL` folder in VS Code.
3. Open Terminal → New Terminal.
4. Run `py -3.12 --version`. If Python 3.12 is missing, install Python 3.12 from https://www.python.org/downloads/.
5. Run:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```
6. Open `.env`. Replace `SECRET_KEY` with a long random value. Add your provider key to `TRIPO_API_KEY`.
7. Start the app:
   ```powershell
   uvicorn app.main:app --reload
   ```
8. Open `http://127.0.0.1:8000`.
9. Create an account, sign in, then test Text to 3D or Image to 3D.

## Part B — Connect the 3D AI provider
1. Open https://developers.tripo3d.ai/en/keys.
2. Sign up and create an API key.
3. Review provider pricing/credits before generation.
4. Add the key to `.env` locally. On Vercel, add it as the `TRIPO_API_KEY` environment variable.
5. Never put the key in `app/static/app.js`, HTML, or GitHub.

## Part C — Upload to GitHub
1. Create a new private GitHub repository named `relivexa-ai`.
2. In VS Code terminal, from the project folder:
   ```powershell
   git init
   git add .
   git commit -m "Initial RELIVEXA AI full application"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/relivexa-ai.git
   git push -u origin main
   ```
3. Replace `YOUR_USERNAME` with your GitHub username.
4. Confirm `.env` is not in the repository.

## Part D — Deploy on Vercel
1. Open https://vercel.com/new.
2. Import the `relivexa-ai` GitHub repository.
3. Set Root Directory to the folder that contains `app` and `requirements.txt`.
4. Leave build and output settings at their defaults.
5. Add `APP_NAME`, `SECRET_KEY`, `TRIPO_API_KEY`, `TRIPO_MODEL`, and `DATABASE_URL`.
6. Deploy.
7. Test `/`, `/api/health`, and `/docs`.

## Part E — Before real public launch
- Connect PostgreSQL; do not rely on SQLite on Vercel.
- Connect permanent object storage for model files.
- Set per-user generation limits and rate limiting.
- Add email verification, password reset, privacy policy and terms.
- Test provider failures, insufficient credits, large uploads and concurrent users.
