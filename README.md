# dashboard1

A minimal Flask web app scaffold.

The provider-neutral AI master prompt is in `prompts/master_prompt.txt`. It specifies
a JSON response contract for brainstorming and refining prompts. The scaffold does
not yet connect to an external database.
Original starter prompts for common writing, research, learning, marketing, and
productivity tasks are in `static/sample_prompts.json`.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Sign in to GitHub Copilot on the host using a supported Copilot CLI or GitHub CLI
authentication method, then start the app:

```bash
flask --app app run --debug
```

Open <http://127.0.0.1:5000/>.

The app sends prompt requests to the Copilot SDK using the host's signed-in account.
Copilot Free has limited usage; requests count against the account's plan allowance.
This scaffold uses one shared server-side account and has no user authentication or
rate limiting, so add those before exposing it publicly.
Runtime state is stored in `~/.cache/dashboard1/copilot`; set `COPILOT_RUNTIME_DIR`
to use a different local directory.

Saved prompts are stored locally in SQLite at `instance/prompts.sqlite3`. Set
`PROMPT_DB_PATH` to use a different file. The database is created on first use and
is ignored by Git.

## Run tests

```bash
python -m unittest discover -s tests
```

## C command-line client

The C client uses the Flask API for generation and saved-prompt management.
Build it with a C compiler plus libcurl and json-c development headers:

```bash
make -C c-client
```

Start the Flask app first, then use:

```bash
./c-client/prompt-cli generate "Brainstorm a prompt for a product update"
./c-client/prompt-cli list
./c-client/prompt-cli save
./c-client/prompt-cli copy 1
./c-client/prompt-cli delete 1
```

`save` asks for prompt fields and accepts multiline content terminated by a line
containing only `.`. `copy` uses a system clipboard utility (`wl-copy`, `xclip`,
`xsel`, or `pbcopy`); if none is available, it prints the prompt instead. Set
`PROMPT_API_URL` or pass `--url` to connect to a different Flask server.
