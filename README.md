# Foot Insole Report Marker &middot; MY PAIN CLINIC GLOBAL

A modern, cloud-ready web application to brand lower limb force line & foot insole analysis test reports. It replaces broken export logos with the clinic's transparent letterhead banner, renders real-time side-by-side previews, and allows customized naming before download.

---

## 🚀 How to Deploy on Vercel

### Method 1: Quick One-Click Deploy (Using Vercel CLI)
1. Double-click **`Deploy_To_Vercel.bat`** (or open terminal in this folder and run `npx vercel`).
2. When prompted:
   - **Set up and deploy?** &rarr; Type `y` and press Enter.
   - **Which scope?** &rarr; Select your Vercel account.
   - **Link to existing project?** &rarr; Type `n` and press Enter.
   - **Project name?** &rarr; Press Enter (defaults to `foot-insole-report-marker`).
   - **Directory?** &rarr; Press Enter (`./`).
3. Vercel will upload and provide your live public URL (e.g. `https://foot-insole-report-marker.vercel.app`).
4. To deploy directly to production without a preview URL, run `npx vercel --prod`.

---

### Method 2: Deploy via GitHub (Recommended for Automatic Updates)
1. Push this folder to a GitHub repository:
   ```bash
   git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO_NAME>.git
   git branch -M main
   git push -u origin main
   ```
2. Go to **[vercel.com/new](https://vercel.com/new)**.
3. Select your GitHub repository and click **Import**.
4. Leave all build settings as default (Framework Preset: **Other**, Root Directory: `./`).
5. Click **Deploy**. Within 20 seconds, your site is live!

---

## ✨ Features
- **Client-Side Processing**: Fast PDF rendering and stamping directly in the browser via `pdf-lib` and `pdf.js`.
- **Privacy & Security**: Patient scan files never leave the browser.
- **Real-Time Preview**: Side-by-side comparison (Original vs Branded) and page-by-page inspection.
- **Custom Naming**: Customize the output PDF filename before saving.
- **Zero Maintenance**: Static serverless architecture with infinite free tier quota on Vercel.
