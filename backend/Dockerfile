FROM python:3.11-slim

WORKDIR /app

# WeasyPrint (Pango) and LibreOffice turn documents into PDF; Liberation / Carlito / Caladea match the Word fonts.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-liberation fonts-dejavu-core fonts-crosextra-carlito fonts-crosextra-caladea \
      libreoffice-writer-nogui \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
