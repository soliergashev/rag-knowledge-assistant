# Running the app on your own server

Docker starts two containers: the website, and the backend behind it. Only the website
is reachable, at one address.

> **Status:** these Docker files are new. Not yet tested: a Linux server with an NVIDIA
> GPU, a self-hosted Supabase, and running without an internet connection.

## 1. Choose what may leave your server

| | Settings in `backend/.env` | What leaves |
|---|---|---|
| **Cloud** | none | Questions, passages and uploaded text go to OpenAI and OpenRouter |
| **Local search** | `LOCAL_SEARCH=true` | The question and the passages found, if a user picks a cloud model |
| **No cloud AI** | `LOCAL_ONLY=true` | Nothing goes to an AI service or LangSmith |

In all three, files, passages and chats are stored in Supabase. With a hosted Supabase
project they are on Supabase's servers. To keep everything in house, combine
`LOCAL_ONLY=true` with a [self-hosted Supabase](#5-self-hosted-supabase).

With the first two, also set `LANGSMITH_TRACING=false` unless you want traces of
questions and document text in LangSmith.

Local models are **experimental**: they answered 34 of 42 benchmark questions correctly,
against 40 for the default cloud model. See the [benchmark](../backend/benchmark).

## 2. Hardware

- **Cloud models:** any small server.
- **Local models:** measured on an Apple M5 Pro with 24 GB of memory, where a typical
  answer took 3 to 4 seconds for one user. Qwen used about 8 GB of memory, and the models
  take about 17 GB of disk. Several users at once share the same GPU and will wait
  longer; this has not been measured.

## 3. Prepare

1. Set up the database as described in the [README](../README.md#getting-started). For the
   email links, use the address where people will open the app, for example
   `https://assistant.example.com`.
2. Create the settings file, fill in your Supabase values, and add the settings from
   step 1. With `LOCAL_ONLY=true`, leave both AI keys empty.
   ```bash
   cp backend/.env.example backend/.env
   ```

The same file supplies the website's Supabase address and anon key, so `frontend/.env`
is not used.

## 4. Start

**Cloud models only, or a Mac.** Docker on a Mac cannot use the GPU, so run the
[Ollama app](https://ollama.com) normally and install the models as described in
[local models](../backend/local_models). Then, from the project folder:

```bash
docker compose --env-file backend/.env up --build -d
```

**A Linux server with an NVIDIA GPU.** Install the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
first. Ollama then runs in Docker too, and the first start downloads the models:

```bash
docker compose -f docker-compose.yml -f docker-compose.ollama.yml \
  --env-file backend/.env up --build -d
```

Use the same `-f` options with every later command.

Open http://localhost:8080, sign up, upload a document, and ask about it. To use another
port, set `APP_PORT` in `backend/.env`.

### Let other people connect

The app only accepts connections from the server itself. For other computers, put a proxy
with HTTPS in front of it. **Plain HTTP will not work:** browsers allow some features
this app needs only over HTTPS or on `localhost`. For example, with
[Caddy](https://caddyserver.com):

```
assistant.example.com {
    reverse_proxy localhost:8080
}
```

Supabase's built-in email service is meant for testing and sends only a few emails an
hour. For real use, set up your own SMTP server in the Supabase authentication settings.

Anyone who can open the page can sign up. To prevent that, turn off new sign-ups in the
Supabase authentication settings and invite users instead.

## 5. Self-hosted Supabase

Follow the [Supabase guide](https://supabase.com/docs/guides/self-hosting/docker), run
the same migrations, and then:

- Set `SUPABASE_URL` to an address that works **both** in the users' browsers and inside
  the containers: the server's host name, not `localhost`. It needs HTTPS as well.
- If your installation signs tokens with a shared secret, set `SUPABASE_JWT_SECRET`.

## 6. Check that no AI data leaves

1. `docker compose --env-file backend/.env logs backend` shows "LangSmith tracing disabled".
2. The model menu lists only local models.
3. The strongest check: disconnect the server from the internet and use the app. This
   needs a self-hosted Supabase and images and models that are already downloaded.

With `LOCAL_ONLY`, the app refuses to start if the model server has a public address or a
listed model runs in Ollama's cloud. If you run Ollama yourself, you can also start it with
`OLLAMA_NO_CLOUD=1`.

## 7. Update and back up

```bash
git pull
docker compose --env-file backend/.env up --build -d
```

Before starting the new version, run any new files in `backend/app/db/migrations/`.
Rebuild the same way after changing `SUPABASE_URL` or the anon key, because they are
built into the website.

Everything worth backing up is in Supabase, plus `backend/.env`. Back up both the
database **and** the stored files; a database backup does not contain the files. The
containers and downloaded models can be created again.

## Problems

| What you see | Likely cause |
|---|---|
| "Add --env-file backend/.env to the command" | That option is missing from the command |
| The backend keeps restarting | `docker compose --env-file backend/.env logs backend` shows which setting is wrong |
| Local models are greyed out in the menu | Ollama is not running, or the models are not installed yet |
| Documents show **Needs reprocessing** | The search model changed: use **Reprocess** in the library |
