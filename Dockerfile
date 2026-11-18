FROM node:18-bullseye

# Update package lists with fix-missing and install required system dependencies safely
RUN apt-get update --fix-missing && apt-get install -y \
    ffmpeg \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy package files and install dependencies
COPY package*.json ./
RUN npm install

# Copy source code
COPY . .

# Render exposes port 10000 by default (or reads PORT environment variable)
EXPOSE 10000
ENV PORT=10000

CMD ["node", "server.js"]