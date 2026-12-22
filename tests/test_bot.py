"""Run with: python -m unittest discover tests"""
import logging
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from mautrix.crypto.attachments import decrypt_attachment
from mautrix.errors import MForbidden, MNotFound
from mautrix.types import MessageType, TextMessageEventContent

sys.path.insert(0, str(Path(__file__).parent.parent))
from pepprr import PepprrBot, bot  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0 not really a jpeg \xff\xd9"
NAME = "_X0zL2Qnx_p4xF7tI-QPag.jpg"
SAMPLE = {
    "url": "https://pepprr.fr/t/_X0zL2Qnx_p4xF7tI-QPag",
    "src": f"/m/{NAME}?w=600",
    "srcset": ", ".join(f"/m/{NAME}?w={w} {w}w" for w in (480, 600, 660, 800)),
    "alt": "Quand t'entends du bruit chez toi alors que t'es tout seul",
    "width": 600,
    "height": 693,
}


class MemeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.api_status = 200
        self.image_type = "image/jpeg"

        async def random(request):
            self.requests.append(request.path_qs)
            return web.json_response(SAMPLE, status=self.api_status)

        async def image(request):
            self.requests.append(request.path_qs)
            return web.Response(body=JPEG, content_type=self.image_type)

        app = web.Application()
        app.router.add_get("/api/random", random)
        app.router.add_get("/m/{file}", image)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        original = bot.RANDOM_URL
        bot.RANDOM_URL = str(server.make_url("/api/random"))
        self.addCleanup(setattr, bot, "RANDOM_URL", original)

        http = ClientSession()
        self.addAsyncCleanup(http.close)
        self.client = SimpleNamespace(
            state_store=SimpleNamespace(is_encrypted=AsyncMock(return_value=False)),
            upload_media=AsyncMock(return_value="mxc://example.com/abc"),
            get_state_event=AsyncMock(),
            mxid="@bot:example.com",
        )
        log = logging.getLogger("test")
        log.disabled = True
        self.bot = PepprrBot(
            client=self.client,
            loop=Mock(),
            http=http,
            instance_id="test",
            log=log,
            config=None,
            database=None,
            webapp=None,
            webapp_url=None,
            loader=Mock(),
        )
        self.evt = SimpleNamespace(
            client=self.client,
            room_id="!room:example.com",
            sender="@user:example.com",
            content=TextMessageEventContent(msgtype=MessageType.TEXT, body="!meme"),
            respond=AsyncMock(),
            reply=AsyncMock(),
        )

    async def run_meme(self):
        await self.bot.meme(self.evt)

    def posted(self):
        self.evt.reply.assert_not_awaited()
        return self.evt.respond.await_args.args[0].serialize()

    def assert_encrypted(self):
        content = self.posted()
        uploaded = self.client.upload_media.await_args.args[0]
        self.assertNotIn("url", content)
        self.assertNotEqual(uploaded, JPEG)
        file = content["file"]
        self.assertEqual(file["url"], "mxc://example.com/abc")
        self.assertEqual(
            decrypt_attachment(uploaded, file["key"]["k"], file["hashes"]["sha256"], file["iv"]),
            JPEG,
        )

    async def test_unencrypted_room(self):
        await self.run_meme()
        content = self.posted()
        self.assertEqual(self.requests, ["/api/random", f"/m/{NAME}?w=800"])
        self.assertEqual(content["msgtype"], "m.image")
        self.assertEqual(content["body"], NAME)
        self.assertEqual(content["url"], "mxc://example.com/abc")
        self.assertNotIn("file", content)
        self.assertEqual(
            content["info"], {"mimetype": "image/jpeg", "size": len(JPEG), "w": 800, "h": 924}
        )
        self.assertEqual(self.client.upload_media.await_args.args[0], JPEG)

    async def test_other_messages_are_ignored(self):
        self.evt.content.body = "nice meme"
        await self.run_meme()
        self.assertEqual(self.requests, [])
        self.evt.respond.assert_not_awaited()

    async def test_encrypted_room(self):
        self.client.state_store.is_encrypted.return_value = True
        await self.run_meme()
        self.assert_encrypted()

    async def test_uncached_encrypted_room(self):
        self.client.state_store.is_encrypted.return_value = None
        await self.run_meme()
        self.assert_encrypted()

    async def test_uncached_unencrypted_room(self):
        self.client.state_store.is_encrypted.return_value = None
        self.client.get_state_event.side_effect = MNotFound(404, "")
        await self.run_meme()
        self.assertIn("url", self.posted())

    async def test_unknown_encryption_never_uploads(self):
        self.client.state_store.is_encrypted.return_value = None
        self.client.get_state_event.side_effect = MForbidden(403, "")
        await self.run_meme()
        self.client.upload_media.assert_not_awaited()
        self.evt.reply.assert_awaited_once()

    async def test_api_error(self):
        self.api_status = 500
        await self.run_meme()
        self.client.upload_media.assert_not_awaited()
        self.evt.reply.assert_awaited_once()

    async def test_not_an_image(self):
        self.image_type = "text/html"
        await self.run_meme()
        self.client.upload_media.assert_not_awaited()
        self.evt.reply.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
