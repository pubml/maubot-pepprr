from __future__ import annotations

from asyncio import TimeoutError as AsyncTimeoutError
from urllib.parse import urljoin, urlsplit

from aiohttp import ClientError, ClientTimeout
from maubot import MessageEvent, Plugin
from maubot.handlers import command
from mautrix.errors import MNotFound
from mautrix.types import (
    EventType,
    ImageInfo,
    MediaMessageEventContent,
    MessageType,
    RoomID,
)

RANDOM_URL = "https://pepprr.fr/api/random"
TIMEOUT = ClientTimeout(total=30)


def largest_image(srcset: str) -> tuple[str, int]:
    """Return the (path, width) of the widest image in a srcset string."""
    candidates = []
    for entry in srcset.split(","):
        path, width = entry.split()
        candidates.append((path, int(width.removesuffix("w"))))
    return max(candidates, key=lambda candidate: candidate[1])


class PepprrBot(Plugin):
    @command.new("meme", help="Post a random meme from pepprr.fr")
    async def meme(self, evt: MessageEvent) -> None:
        try:
            data, filename, info = await self.fetch_meme()
        except (ClientError, AsyncTimeoutError, KeyError, ValueError):
            self.log.exception("Failed to fetch a meme")
            await evt.reply("Couldn't fetch a meme, please try again later.")
            return

        try:
            content = await self.upload(evt.room_id, data, filename, info)
            await evt.respond(content)
        except Exception:
            self.log.exception("Failed to post a meme")
            await evt.reply("Couldn't post the meme, please try again later.")

    async def fetch_meme(self) -> tuple[bytes, str, ImageInfo]:
        async with self.http.get(RANDOM_URL, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            meme = await resp.json()

        path, width = largest_image(meme["srcset"])
        # The API gives the dimensions of the default size, so scale the height.
        height = round(meme["height"] * width / meme["width"])

        image_url = urljoin(RANDOM_URL, path)
        async with self.http.get(image_url, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            if not resp.content_type.startswith("image/"):
                raise ValueError(f"Expected an image, got {resp.content_type}")
            mimetype = resp.content_type
            data = await resp.read()

        filename = urlsplit(image_url).path.rsplit("/", 1)[-1]
        info = ImageInfo(mimetype=mimetype, size=len(data), width=width, height=height)
        return data, filename, info

    async def upload(
        self, room_id: RoomID, data: bytes, filename: str, info: ImageInfo
    ) -> MediaMessageEventContent:
        content = MediaMessageEventContent(
            msgtype=MessageType.IMAGE, body=filename, info=info
        )
        # maubot encrypts the event by itself, but not the uploaded file.
        if await self.is_encrypted(room_id):
            # Imported here as it needs maubot's optional encryption dependencies.
            from mautrix.crypto.attachments import encrypt_attachment

            data, content.file = encrypt_attachment(data)
            content.file.url = await self.client.upload_media(
                data, mime_type="application/octet-stream"
            )
        else:
            content.url = await self.client.upload_media(
                data, mime_type=info.mimetype, filename=filename
            )
        return content

    async def is_encrypted(self, room_id: RoomID) -> bool:
        encrypted = await self.client.state_store.is_encrypted(room_id)
        if encrypted is None:
            # Not cached yet: ask the homeserver. Any error other than "not found"
            # propagates, so a file is never uploaded unencrypted by mistake.
            try:
                await self.client.get_state_event(room_id, EventType.ROOM_ENCRYPTION)
                encrypted = True
            except MNotFound:
                encrypted = False
        return encrypted
