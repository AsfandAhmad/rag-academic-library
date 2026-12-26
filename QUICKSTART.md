# Quick start

See **Run it** in [README.md](README.md). If something goes wrong:

| Problem | Fix |
|---|---|
| Server stops with "JWT_SECRET_KEY is missing or is a published example value" | Add `APP_ENV=development` to `Backend/.env`, or set a real key |
| "Port already in use" | Find the program with `lsof -i :8000` (or `:3000`) and close it |
| The website cannot reach the server | Check that http://localhost:8000/health shows `ok`. Open the site on port 3000 or 3001, or add its address to `CORS_ORIGINS` |
| First upload or question is slow | The search models are being downloaded or loaded |
| "I could not find this in your library" for something that is there | Use words closer to the book's, or set strictness to Relaxed in Settings |
