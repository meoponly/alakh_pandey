FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg curl unzip ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install N_m3u8DL-RE (Linux x64)
RUN curl -sL "https://api.github.com/repos/nilaoda/N_m3u8DL-RE/releases/latest" \
    | grep -o 'https://[^"]*linux-x64[^"]*\.tar\.gz' | head -n 1 \
    | xargs -r curl -sL -o /tmp/nm3u8.tar.gz \
    && mkdir -p /tmp/nm3u8 \
    && tar -xzf /tmp/nm3u8.tar.gz -C /tmp/nm3u8 \
    && find /tmp/nm3u8 -type f -name "N_m3u8DL-RE" -exec mv {} /usr/local/bin/N_m3u8DL-RE \; \
    && chmod +x /usr/local/bin/N_m3u8DL-RE \
    && rm -rf /tmp/nm3u8 /tmp/nm3u8.tar.gz

# Install Bento4 (mp4decrypt)
RUN curl -sL -o /tmp/bento4.zip \
    "https://www.bok.net/Bento4/binaries/Bento4-SDK-1-6-0-641.x86_64-unknown-linux.zip" \
    && unzip -j /tmp/bento4.zip "*/bin/mp4decrypt" -d /usr/local/bin \
    && rm /tmp/bento4.zip \
    && chmod +x /usr/local/bin/mp4decrypt

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

ENV PORT=5000
EXPOSE 5000
CMD ["sh", "-c", "gunicorn -w 1 --threads 4 --timeout 600 -b 0.0.0.0:${PORT} app:app"]
