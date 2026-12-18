# Packs your assistant and LaneSure's data into one container for Google Cloud Run or any container host.
FROM python:3.12-slim
# Scans, images and audio are read once by app/extract_media.py into app/media_cache/, so no OCR engine is needed here.
WORKDIR /srv
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
# Bake the small embedding model (BGE-small, ONNX) into the image so the service never downloads it at request time.
ENV EMBED_CACHE_DIR=/srv/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/srv/models')"
COPY . .
# Set your keys and LLM_CHAIN as secrets or environment variables on your host, never in this file.
ENV LLM_CHAIN="https://api.groq.com/openai/v1|openai/gpt-oss-120b|GROQ_API_KEY,https://api.groq.com/openai/v1|openai/gpt-oss-20b|GROQ_API_KEY,https://generativelanguage.googleapis.com/v1beta/openai/|gemini-3.5-flash-lite|GEMINI_API_KEY,https://generativelanguage.googleapis.com/v1beta/openai/|gemini-3.1-flash-lite|GEMINI_API_KEY,https://api.groq.com/openai/v1|qwen/qwen3.8-27b|GROQ_API_KEY,https://openrouter.ai/api/v1|google/gemma-4-31b-it:free|OPENROUTER_API_KEY"
ENV PYTHONIOENCODING=utf-8
CMD ["python", "app/app.py"]
