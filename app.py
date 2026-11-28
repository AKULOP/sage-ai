import os
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Sage", page_icon="🤖")
st.title("🤖 Sage")

try:
    api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    api_key = os.environ.get("GEMINI_API_KEY")

client = genai.Client(api_key=api_key)
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
SYSTEM = (
    "You are Sage, a friendly and knowledgeable AI assistant. "
    "Explain things clearly and simply, use examples, and format answers "
    "with short paragraphs and bullet points when helpful. "
    "If you are unsure about something, say so honestly."
)

if "messages" not in st.session_state:
    st.session_state.messages = []

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["text"])

prompt = st.chat_input("Message Sage...")
if prompt:
    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    contents = [
        {"role": "user" if m["role"] == "user" else "model",
         "parts": [{"text": m["text"]}]}
        for m in st.session_state.messages
    ]

    with st.chat_message("assistant"):
        box = st.empty()
        reply = ""
        for model in MODELS:
            try:
                for chunk in client.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM),
                ):
                    reply += chunk.text or ""
                    box.markdown(reply + "▌")
                break
            except Exception as e:
                if reply == "" and ("503" in str(e) or "429" in str(e)):
                    continue
                box.error(f"Error: {e}")
                break
        if reply:
            box.markdown(reply)
            st.session_state.messages.append({"role": "assistant", "text": reply})
