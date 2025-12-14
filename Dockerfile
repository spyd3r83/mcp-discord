# Use Python slim image
FROM python:3.12-slim-bookworm

WORKDIR /app

# Install curl for healthchecks
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY . /app

# Install dependencies from requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Install the project
RUN pip install --no-cache-dir -e .

# Set the environment variable for the Discord bot token
ENV DISCORD_TOKEN=your_bot_token

# Set FastMCP host and port for HTTP mode
ENV FASTMCP_HOST=0.0.0.0
ENV FASTMCP_PORT=8080

# Expose HTTP port
EXPOSE 8080

# when running the container, set PORT env var for HTTP mode, or omit for stdio mode
ENTRYPOINT ["mcp-discord"]
