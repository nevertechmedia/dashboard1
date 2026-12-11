# dashboard1

A minimal Flask web app scaffold.

The provider-neutral AI master prompt is in `prompts/master_prompt.txt`. It specifies
a JSON response contract for brainstorming and refining prompts. The scaffold does
not yet connect to an AI provider or database.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
flask --app app run --debug
```

Open <http://127.0.0.1:5000/>.

## Run tests

```bash
python -m unittest discover -s tests
```
