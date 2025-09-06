import streamlit as st
import wikipedia
from serpapi import GoogleSearch
import speech_recognition as sr
from streamlit_webrtc import webrtc_streamer, WebRtcMode, ClientSettings
import av
import numpy as np
import tempfile
import os

# Replace with your actual SerpAPI key
SERPAPI_API_KEY = "a87170b45d4c5733c6d3f9b397eb63db36d9945b674b15d67a966eb3551858e9"

# Initialize Wikipedia language
if "lang" not in st.session_state:
    st.session_state.lang = "en"
wikipedia.set_lang(st.session_state.lang)

st.title("🧠 Enhanced Python Chatbot with Wikipedia & Google (using streamlit-webrtc)")

# Language selector
lang = st.selectbox("Select language", options=["en", "es", "fr", "de", "it", "ru", "zh", "ja"], index=0)
if lang != st.session_state.lang:
    st.session_state.lang = lang
    wikipedia.set_lang(lang)

# Initialize session state for messages and history
if "messages" not in st.session_state:
    st.session_state.messages = []
if "history" not in st.session_state:
    st.session_state.history = []

def get_wikipedia_images(query):
    try:
        page = wikipedia.page(query)
        images = page.images
        filtered = [img for img in images if img.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]
        return filtered[:3]
    except Exception:
        return []

def google_search(query, lang="en"):
    params = {
        "engine": "google",
        "q": query,
        "hl": lang,
        "gl": lang.upper(),
        "api_key": SERPAPI_API_KEY,
        "num": 3,
    }
    search = GoogleSearch(params)
    results = search.get_dict()
    snippets = []
    images = []
    if "organic_results" in results:
        for res in results["organic_results"][:3]:
            title = res.get("title", "")
            snippet = res.get("snippet", "")
            link = res.get("link", "")
            snippets.append(f"**{title}**\n{snippet}\n{link}")
    if "image_results" in results:
        for img in results["image_results"][:3]:
            images.append(img.get("original", ""))
    return snippets, images

def chatbot_response(user_input):
    user_input_lower = user_input.lower()
    if "hello" in user_input_lower or "hi" in user_input_lower:
        return "Hello! How can I help you today?", [], []
    elif "your name" in user_input_lower:
        return "I'm a Streamlit Chatbot created in Python!", [], []
    elif "bye" in user_input_lower:
        return "Goodbye! Have a great day.", [], []
    else:
        try:
            summary = wikipedia.summary(user_input, sentences=2)
            wiki_images = get_wikipedia_images(user_input)
        except wikipedia.exceptions.DisambiguationError as e:
            return f"⚠️ That query is too broad. Did you mean: {', '.join(e.options[:5])}?", [], []
        except wikipedia.exceptions.PageError:
            summary = None
            wiki_images = []
        except Exception as e:
            return f"⚠️ Wikipedia error: {e}", [], []

        google_snippets, google_images = google_search(user_input, lang=st.session_state.lang)

        response_text = ""
        if summary:
            response_text += f"📖 From Wikipedia:\n\n{summary}\n\n"
        if google_snippets:
            response_text += "🔎 From Google Search:\n\n" + "\n\n".join(google_snippets)
        if not summary and not google_snippets:
            response_text = "❌ Sorry, I couldn't find anything on Wikipedia or Google for that."

        images = wiki_images + google_images

        return response_text, images, []

def recognize_speech_from_frames(frames):
    recognizer = sr.Recognizer()
    # Save audio frames to a temporary WAV file
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_wav:
        # Concatenate all frames' audio data
        audio_data = b""
        for frame in frames:
            audio_data += frame.to_ndarray().tobytes()
        tmp_wav.write(audio_data)
        tmp_wav_path = tmp_wav.name

    try:
        with sr.AudioFile(tmp_wav_path) as source:
            audio = recognizer.record(source)
        text = recognizer.recognize_google(audio, language=st.session_state.lang)
    except Exception as e:
        text = f"⚠️ Could not recognize speech: {e}"
    finally:
        os.remove(tmp_wav_path)
    return text

class AudioProcessor:
    def __init__(self):
        self.frames = []

    def recv(self, frame):
        self.frames.append(frame)
        return frame

st.markdown("### 🎤 Record your question (click Start, then Stop when done)")

audio_processor = AudioProcessor()

webrtc_ctx = webrtc_streamer(
    key="speech-to-text",
    mode=WebRtcMode.SENDRECV,
    audio_receiver_size=256,
    media_stream_constraints={"audio": True, "video": False},
    audio_frame_callback=audio_processor.recv,
    client_settings=ClientSettings(
        rtc_configuration={"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]},
        media_stream_constraints={"audio": True, "video": False},
    ),
    async_processing=True,
)

if webrtc_ctx.state.playing:
    st.info("Recording... Click Stop when finished.")

if webrtc_ctx.state.playing is False and len(audio_processor.frames) > 0:
    st.info("Processing audio...")
    recognized_text = recognize_speech_from_frames(audio_processor.frames)
    if recognized_text and not recognized_text.startswith("⚠️"):
        st.success(f"Recognized: {recognized_text}")
        st.session_state.messages.append({"role": "user", "content": recognized_text})
        response, images, _ = chatbot_response(recognized_text)
        st.session_state.messages.append({"role": "bot", "content": response, "images": images})
        st.session_state.history.append(recognized_text)
    else:
        st.error(recognized_text)
    audio_processor.frames.clear()

col1, col2 = st.columns([4, 1])
with col1:
    user_input = st.chat_input("Type your message...", key="chat_input")
with col2:
    if st.session_state.history:
        selected = st.selectbox("History", options=[""] + st.session_state.history, key="history_select")
        if selected:
            st.session_state.messages.append({"role": "user", "content": selected})
            response, images, _ = chatbot_response(selected)
            st.session_state.messages.append({"role": "bot", "content": response, "images": images})

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    response, images, _ = chatbot_response(user_input)
    st.session_state.messages.append({"role": "bot", "content": response, "images": images})
    st.session_state.history.append(user_input)

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "images" in msg and msg["images"]:
            for img_url in msg["images"]:
                st.image(img_url, width=200)
