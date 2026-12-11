FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV SUMO_HOME=/usr/local/lib/python3.11/site-packages/sumo
COPY . .
CMD ["python", "-u", "main.py"]
