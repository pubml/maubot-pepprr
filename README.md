# maubot-pepprr

A [maubot](https://github.com/maubot/maubot) plugin that posts a random meme from
[pepprr.fr](https://pepprr.fr). Works in both encrypted and unencrypted rooms.

## Usage

Send `!meme` in a room the bot has joined. Anyone in the room can use it.

## Installation

1. Build the plugin from this directory:

   ```
   mbc build
   ```

   This creates `fr.pepprr.meme-v1.0.0.mbp`.
2. Upload the `.mbp` file in the maubot admin panel, under **Plugins**.
3. Under **Instances**, create an instance with `fr.pepprr.meme` as the type and
   your bot's account as the primary user.
4. Invite the bot to a room and send `!meme`.

There is nothing to configure.

### Encrypted rooms

The maubot client must have encryption working: maubot installed with its
encryption dependencies (the official Docker image has them), and the client
logged in with its own device ID. See the
[maubot documentation](https://docs.mau.fi/maubot/usage/encryption.html).

If the bot answers in unencrypted rooms but ignores `!meme` in encrypted ones,
this setup is the first thing to check.

## Tests

```
pip install 'maubot[encryption]'
python -m unittest discover tests
```
