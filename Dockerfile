FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && install -d -o nobody -g nogroup -m 700 /data
COPY LICENSE NOTICE ./
COPY deltaboard deltaboard
ENV DELTABOARD_DATA=/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# The D-Bus service of the host rejects users it does not know, nobody (65534) exists everywhere
USER nobody
VOLUME /data
EXPOSE 8080
ENTRYPOINT ["python", "-m", "deltaboard"]
CMD ["run"]
