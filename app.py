import os
import streamlit as st
from google import genai
from google.genai import types
from supabase import create_client

st.set_page_config(page_title="Sage", page_icon="🤖")
st.title("🤖 Sage")

try:
    api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    api_key = os.environ.get("GEMINI_API_KEY")

client = genai.Client(api_key=api_key)
sb = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
SYSTEM = (
    "You are Sage, a friendly and knowledgeable AI assistant. "
    "Explain things clearly and simply, use examples, and format answers "
    "with short paragraphs and bullet points when helpful. "
    "If you are unsure about something, say so honestly."
)

def load_history(user):
    try:
        rows = (sb.table("messages").select("role,text")
                .eq("username", user).order("id").execute().data)
        return [{"role": r["role"], "text": r["text"]} for r in rows]
    except Exception as e:
        st.sidebar.error(f"Could not load history: {e}")
        return []

def save_message(user, role, text):
    try:
        sb.table("messages").insert(
            {"username": user, "role": role, "text": text}).execute()
    except Exception as e:
        st.sidebar.error(f"Could not save: {e}")

user = st.sidebar.text_input("Your name (picks your chat history)").strip().lower()
if not user:
    st.info("Enter your name in the sidebar (top left arrow) to start.")
    st.stop()

if st.session_state.get("loaded_for") != user:
    st.session_state.messages = load_history(user)
    st.session_state.loaded_for = user

if st.sidebar.button("🗑️ Delete my chat history"):
    sb.table("messages").delete().eq("username", user).execute()
    st.session_state.messages = []
    st.rerun()

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["text"])

prompt = st.chat_input("Message Sage...")
if prompt:
    st.session_state.messages.append({"role": "user", "text": prompt})
    save_message(user, "user", prompt)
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
        if not reply:
            box.warning("All models are busy or the free limit is reached. Try again in a minute.")
        else:
            box.markdown(reply)
            st.session_state.messages.append({"role": "assistant", "text": reply})
            save_message(user, "model", reply)
