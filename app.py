import os

import anthropic
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-opus-5-5"

st.set_page_config(page_title="Should we apply?")
st.title("Should we apply?")
st.caption("A pre-check for public funding calls. Work in progress.")

if st.button("Check the Claude connection"):
    # The SDK only fails on a missing key once a request is sent, with a generic TypeError.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        st.error("No API key found. Copy .env.example to .env and set ANTHROPIC_API_KEY.")
        st.stop()
    try:
        reply = anthropic.Anthropic().messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        )
    except anthropic.AuthenticationError:
        st.error("The API key in .env was rejected.")
    except anthropic.APIConnectionError:
        st.error("Cannot reach the Claude API. Check the network.")
    except anthropic.APIStatusError as e:
        st.error(f"Claude API error {e.status_code}: {e.message}")
    else:
        text = "".join(block.text for block in reply.content if block.type == "text")
        st.success(f"Connected to {reply.model}: {text}")
