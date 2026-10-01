# 動画制作ワーカー兼アプリ（FFmpeg・日本語フォント入り）。Ollama/TTS/whisper.cppは別コンテナまたはホストから参照。
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
ENV NODE_ENV=production DATA_DIR=/data
VOLUME /data
EXPOSE 3000
CMD ["npm", "start"]
