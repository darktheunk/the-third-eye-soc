import os

import redis
from dotenv import load_dotenv

load_dotenv()


def get_redis_client():
    options = dict(decode_responses=True, socket_timeout=10, socket_connect_timeout=10,
                   socket_keepalive=True, protocol=2)
    url = os.getenv("REDIS_URL")
    if url:
        return redis.from_url(url, **options)
    return redis.Redis(host=os.getenv("REDIS_HOST", "localhost"),
                       port=int(os.getenv("REDIS_PORT", "6379")),
                       db=int(os.getenv("REDIS_DB", "0")),
                       password=os.getenv("REDIS_PASSWORD") or None, **options)
