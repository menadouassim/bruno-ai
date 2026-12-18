# Backend only (api/, pipeline/, data/) -- the Next.js frontend (web/)
# deploys separately to Vercel, which builds it natively.
#
# python:3.11, not 3.10 (what this was developed against locally): the
# real requirements.txt pin of pdfplumber pulls in a Pillow version that
# only ships wheels for Python >=3.11 -- confirmed by actually running
# `pip install -r requirements.txt` in a fresh 3.10 environment and
# watching it fail, not assumed. 3.11 needs no other changes.
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api/ api/
COPY pipeline/ pipeline/
COPY data/raw/ data/raw/
COPY data/prepared/ data/prepared/

# data/mutable/ is deliberately NOT copied in -- it's genuine runtime state
# (leads, client acceptances, field-visit notes), not source data, and is
# mounted as a persistent volume instead (see fly.toml) so it survives
# redeploys and restarts instead of resetting to empty every time.

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
