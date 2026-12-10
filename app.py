import os

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import demo

load_dotenv()

MODEL = "claude-opus-5-5"

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(demo.router)
templates = Jinja2Templates(directory="templates")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


# A plain def runs in FastAPI's thread pool, so the blocking Claude call doesn't stall the server.
@app.post("/connection", response_class=HTMLResponse)
def check_connection(request: Request):
    # The SDK only fails on a missing key once a request is sent, with a generic TypeError.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return _status(request, False, "No API key found. Copy .env.example to .env and set it.")
    try:
        reply = anthropic.Anthropic().messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        )
    except anthropic.AuthenticationError:
        return _status(request, False, "The API key in .env was rejected.")
    except anthropic.APIConnectionError:
        return _status(request, False, "Cannot reach the Claude API. Check the network.")
    except anthropic.APIStatusError as e:
        return _status(request, False, f"Claude API error {e.status_code}: {e.message}")
    text = "".join(block.text for block in reply.content if block.type == "text")
    return _status(request, True, f"Connected to {reply.model}: {text}")


def _status(request: Request, ok: bool, message: str):
    return templates.TemplateResponse(request, "_connection.html", {"ok": ok, "message": message})
