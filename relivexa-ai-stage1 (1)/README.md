# RELIVEXA AI - stage 1

## Deploy on Vercel
1. Create a Neon PostgreSQL database and copy its connection string.
2. Push this folder to a private GitHub repository and import it in Vercel.
3. In Vercel environment variables, set the four names in .env.example. Use two different long random values for the secrets.
4. Deploy, open the site, enter the owner email, a new password and the bootstrap secret, then press "Set up owner".
5. Remove OWNER_BOOTSTRAP_SECRET and redeploy.

## Run and test locally
    pip install -r requirements.txt uvicorn pytest httpx
    pytest tests
    uvicorn index:app --app-dir api
The local command serves the API only (docs at /docs). Use `vercel dev` for the web page too.

## Status
Implemented: register, sign in, owner role, private projects, parametric panel door with 3D preview,
STL and DXF export, panel pocket G-code (GRBL, Mach3, LinuxCNC), owner counts API.

Remaining: AI text/image to 3D (needs a separate GPU worker), sculpting and mesh tools, furniture joinery and assembly views,
payments and credits, full admin dashboard, file storage, migrations, rate limiting, password reset, sharing,
revisions, GLB/glTF export, 3D stock simulation, Docker.

Limits: tables are created automatically; STL is made of touching boxes, not one watertight solid;
G-code cuts panel pockets only (no profile cut) and has not been run on a machine.
Add rate limiting before opening public sign-up.
Added: table and bookshelf designs, parts list CSV, owner user list.
Added: chair, bed, cabinet, OBJ/PLY/SVG export, 2D toolpath preview.
Added: image-to-3D (owner only) through gpu_worker/; see gpu_worker/SETUP.md. Not yet tested on a GPU.
Added: in-browser relief (Depth Anything V2 Small, Apache-2.0): depth map, STL, ball-nose G-code. Relief files are downloaded, not saved to the account.
