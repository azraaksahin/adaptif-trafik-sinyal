FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libgl1 libexpat1 libatomic1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV SUMO_HOME=/usr/local/lib/python3.11/site-packages/sumo
COPY . .
CMD ["python", "-u", "main.py"]
