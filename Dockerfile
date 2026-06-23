# SmartSense — Dockerfile for Hugging Face Spaces
#
# HF Spaces runs on port 7860 by default.
# Free tier: 2 vCPU, 16GB RAM — enough for BERT + VoiceStressCNN.
#
# Build context is the smartsense/ project root.
# Push the entire smartsense/ folder to a HF Space repo.

FROM python:3.11-slim

# System deps needed by librosa (soundfile) and torch
RUN apt-get update && apt-get install -y --no-install-recommends \
    libsndfile1 \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements first for Docker layer caching
COPY requirements.txt .

# Install Python deps
# torch CPU-only build — HF free tier has no GPU, saves ~2GB image size
RUN pip install --no-cache-dir \
    torch==2.2.2+cpu \
    torchaudio==2.2.2+cpu \
    --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir -r requirements.txt

# Copy all project files
COPY . .

# HF Spaces serves on port 7860
EXPOSE 7860

# Single worker — BERT is loaded once into memory.
# Multiple workers would each load their own copy and exhaust RAM.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
