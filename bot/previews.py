"""Мініатюри тільки для опублікованих фотографій власного каталогу."""
import asyncio
import hashlib
import io
from collections import OrderedDict
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web
from PIL import Image, ImageOps


def encode_preview(data):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > 16_000_000:
            raise ValueError("Image too large")
        image.thumbnail((480, 600))
        output = io.BytesIO()
        ImageOps.exif_transpose(image).save(output, format="WEBP", quality=79, method=2)
        return output.getvalue()


class CardPreviews:
    def __init__(self, supabase_url):
        self.origin = (supabase_url or "").rstrip("/")
        self.urls = {}
        self.cache = OrderedDict()
        self.slots = asyncio.Semaphore(3)
        self.locks = {}

    def register(self, products):
        urls = {}
        if not self.origin.startswith("https://"):
            return
        for product in products:
            if not product.get("images"):
                continue
            url = product["images"][0]
            if not url.startswith(self.origin + "/storage/v1/object/public/") or ".." in urlsplit(url).path:
                continue
            version = url + "|" + str(product.get("updated_at", ""))
            key = hashlib.sha256(version.encode()).hexdigest()[:24]
            urls[key] = url
            product["preview"] = f"/images/previews/{key}.webp"
        self.urls = urls

    async def fetch(self, url):
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.get(url, allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError("Image unavailable")
                data = bytearray()
                async for part in response.content.iter_chunked(65536):
                    data.extend(part)
                    if len(data) > 5_000_000:
                        raise ValueError("Image too large")
        return await asyncio.to_thread(encode_preview, data)

    async def serve(self, request):
        key = request.match_info["key"]
        url = self.urls.get(key)
        if not url:
            raise web.HTTPNotFound()
        lock = self.locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                if key not in self.cache:
                    async with self.slots:
                        data = await self.fetch(url)
                    self.cache[key] = data
                    while len(self.cache) > 256:
                        self.cache.popitem(last=False)
                self.cache.move_to_end(key)
                return web.Response(body=self.cache[key], content_type="image/webp",
                                    headers={"Cache-Control": "public, max-age=86400"})
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError, Image.DecompressionBombError):
            raise web.HTTPFound(location=url, headers={"Cache-Control": "no-store"})
        finally:
            if not lock.locked():
                self.locks.pop(key, None)
