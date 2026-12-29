# Image-to-3D worker setup
Needs an NVIDIA GPU (6 GB+ VRAM for shape generation), 16 GB RAM, Python, Git and CUDA PyTorch.
Licence: Tencent Hunyuan 3D 2.0 Community License. Read it; it excludes the EU, UK and South Korea and limits very large services.

    git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2
    cd Hunyuan3D-2
    pip install -r requirements.txt && pip install -e .
    pip install fastapi uvicorn python-multipart
    # copy worker.py here, then set environment variables (Linux syntax):
    export WORKER_SECRET=<long random string>
    export APP_ORIGIN=https://relivexa-ai-five.vercel.app
    uvicorn worker:app --host 0.0.0.0 --port 8000

The site is HTTPS, so the worker needs an HTTPS address (rented GPU proxy URL or a tunnel).
In Vercel set WORKER_URL (that address, no trailing slash) and the same WORKER_SECRET, then redeploy.
Results are kept in memory only: download the STL before restarting the worker.
