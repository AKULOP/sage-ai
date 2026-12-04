import os
import hmac
import hashlib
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

# ---------- accounts ----------
def hash_pw(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 200_000
    ).hex()

def get_user(name):
    rows = sb.table("users").select("*").eq("username", name).execute().data
    return rows[0] if rows else None

def register(name, password):
    if get_user(name):
        return False, "That name is already taken."
    salt = os.urandom(16).hex()
    sb.table("users").insert(
        {"username": name, "salt": salt, "pw_hash": hash_pw(password, salt)}
    ).execute()
    return True, ""

def check_login(name, password):
    u = get_user(name)
    if not u:
        return False
    return hmac.compare_digest(u["pw_hash"], hash_pw(password, u["salt"]))

if "user" not in st.session_state:
    st.session_state.user = None

if not st.session_state.user:
    tab_in, tab_up = st.tabs(["Log in", "Sign up"])
    with tab_in:
        n = st.text_input("Name", key="in_name").strip().lower()
        p = st.text_input("Password", type="password", key="in_pw")
        if st.button("Log in"):
            try:
                if check_login(n, p):
                    st.session_state.user = n
                    st.rerun()
                else:
                    st.error("Wrong name or password.")
            except Exception as e:
                st.error(f"Error: {e}")
    with tab_up:
        n2 = st.text_input("Choose a name", key="up_name").strip().lower()
        p2 = st.text_input("Choose a password (6+ characters)", type="password", key="up_pw")
        if st.button("Create account"):
            if not n2 or len(p2) < 6:
                st.error("Enter a name and a password of at least 6 characters.")
            else:
                try:
                    ok, msg = register(n2, p2)
                    if ok:
                        st.session_state.user = n2
                        st.rerun()
                    else:
                        st.error(msg)
                except Exception as e:
                    st.error(f"Error: {e}")
    st.stop()

user = st.session_state.user

# ---------- chat memory ----------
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

if st.session_state.get("loaded_for") != user:
    st.session_state.messages = load_history(user)
    st.session_state.loaded_for = user

st.sidebar.write(f"Logged in as **{user}**")
if st.sidebar.button("Log out"):
    st.session_state.user = None
    st.session_state.messages = []
    st.session_state.loaded_for = None
    st.rerun()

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
