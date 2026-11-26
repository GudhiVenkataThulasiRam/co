# G.V.Chowdary Constructions — Two-Sided Website

A two-sided construction website with a **Customer Portal (`/`)** and an **Owner Portal (`/owner`)**.

## Get a Public Website Link (`https://...`) Instead of Localhost

### Option 1: Instant Public Link via VS Code (30 seconds)
1. Open `C:\Users\thula\Desktop\co` in VS Code and run `python app.py`.
2. Open the **Ports** tab in VS Code's bottom panel (or press `Ctrl+Shift+P` -> **Forward a Port** -> `5050`).
3. Right-click port `5050` -> **Port Visibility** -> **Public**.
4. Copy the generated `https://...devtunnels.ms` URL and open `/` (Customer Side) or `/owner` (Owner Side) from any device.

### Option 2: Permanent Public Website Link on Render (Free)
1. Push this `co` folder to a GitHub repository (`.env` and `construction.db` are ignored automatically via `.gitignore`).
2. On [render.com](https://render.com), click **New -> Blueprint** (or **Web Service**) and select your repository.
3. Add your Gmail App Password in Render's `SMTP_PASSWORD` environment variable.
4. Render deploys using `Procfile` / `render.yaml` and gives you a permanent `https://...onrender.com` link.

## Owner Login & Password Recovery
- Initial Username: `gvchowdary`
- Initial Password: `GVBuild@2026`
- **Forgot Password** sends a reset link exclusively to `thulasigv14@gmail.com` when `SMTP_PASSWORD` in `.env` (or hosting env vars) is set to a 16-character Gmail App Password.
