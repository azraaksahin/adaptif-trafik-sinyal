FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libgl1 libexpat1 libatomic1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV SUMO_HOME=/usr/local/lib/python3.11/site-packages/sumo
RUN LIBDIR=/usr/local/lib/python3.11/site-packages/sumo_data/.libs && MISSING=$(ldd "$SUMO_HOME/bin/sumo" | grep "not found" | grep -o "libFOX[^ ]*" | head -n 1) && ACTUAL=$(find "$LIBDIR" -maxdepth 1 -name "libFOX-*.so*" | head -n 1) && if [ -n "$MISSING" ] && [ -n "$ACTUAL" ]; then ln -sf "$ACTUAL" "$LIBDIR/$MISSING"; fi && "$SUMO_HOME/bin/sumo" --version
COPY . .
CMD ["python", "-u", "main.py"]
