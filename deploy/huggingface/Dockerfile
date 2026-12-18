# Hugging Face Spaces (Docker SDK, free CPU). The Space holds only this file and README.md; the build clones the
# public GitHub repository, so the data room's PDFs, spreadsheets and audio never have to go through Git LFS.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
# Changes whenever main gets a new commit, so a rebuild never reuses a stale clone from the layer cache.
ADD https://api.github.com/repos/Amankumar1456/fde-academy-hackathon-ragnarok/git/refs/heads/main /tmp/main.json
RUN git clone --depth 1 https://github.com/Amankumar1456/fde-academy-hackathon-ragnarok.git /srv \
 && pip install --no-cache-dir -r app/requirements.txt
# Keys come from the Space's Settings > Variables and secrets (GROQ_API_KEY, OPENROUTER_API_KEY), never from this file.
ENV PORT=7860 \
    LLM_CHAIN="https://api.groq.com/openai/v1|openai/gpt-oss-20b|GROQ_API_KEY,https://openrouter.ai/api/v1|google/gemma-4-31b-it:free|OPENROUTER_API_KEY"
EXPOSE 7860
CMD ["python", "app/app.py"]
