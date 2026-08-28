import streamlit as st
import json
import re
import io
from groq import Groq
from PyPDF2 import PdfReader

st.set_page_config(page_title="Notes to Quiz Generator", page_icon="📚", layout="centered")

# ---------- Groq client ----------
# API key is read from Streamlit "Secrets" (set this up in Streamlit Cloud, step-by-step below)
try:
    client = Groq(api_key=st.secrets["GROQ_API_KEY"])
except Exception:
    st.error("⚠️ Groq API key not found. Add GROQ_API_KEY in your app's Secrets (see deployment steps).")
    st.stop()

QUIZ_MODEL = "openai/gpt-oss-120b"  # check console.groq.com for the latest available model names

# ---------- Helpers ----------
def extract_text_from_pdf(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    text = ""
    for page in reader.pages:
        text += (page.extract_text() or "") + "\n"
    return text

def build_prompt(notes, num_questions, difficulty):
    return f"""You are an expert teacher creating a quiz from study notes.

Read the NOTES below and generate exactly {num_questions} multiple-choice questions
at {difficulty} difficulty that test understanding of the key concepts.

Respond with ONLY valid JSON (no markdown fences, no commentary) in exactly this schema:
{{
  "quiz_title": "string",
  "questions": [
    {{
      "question": "string",
      "options": {{"A": "string", "B": "string", "C": "string", "D": "string"}},
      "correct_option": "A" | "B" | "C" | "D",
      "explanation": "string, 1-2 sentences on why the answer is correct"
    }}
  ]
}}

NOTES:
\"\"\"
{notes}
\"\"\"
"""

def generate_quiz(notes, num_questions=5, difficulty="medium"):
    prompt = build_prompt(notes, num_questions, difficulty)
    response = client.chat.completions.create(
        model=QUIZ_MODEL,
        messages=[
            {"role": "system", "content": "You output only strict JSON. Never include markdown code fences or extra text."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
    )
    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```(json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    return json.loads(raw)

# ---------- Session state ----------
if "quiz_data" not in st.session_state:
    st.session_state.quiz_data = None
if "submitted" not in st.session_state:
    st.session_state.submitted = False
if "answers" not in st.session_state:
    st.session_state.answers = {}

# ---------- UI ----------
st.title("📚 Notes → Quiz Generator")
st.caption("Paste your notes or upload a file, and get an instant AI-generated quiz — powered by Groq.")

with st.expander("1️⃣ Provide your notes", expanded=True):
    notes_text = st.text_area("Paste your notes here:", height=180, placeholder="Paste study notes here...")
    uploaded_file = st.file_uploader("...or upload a PDF / TXT file", type=["pdf", "txt"])
    if uploaded_file is not None:
        file_bytes = uploaded_file.read()
        if uploaded_file.name.lower().endswith(".pdf"):
            notes_text = extract_text_from_pdf(file_bytes)
        else:
            notes_text = file_bytes.decode("utf-8", errors="ignore")
        st.success(f"✅ Loaded {len(notes_text)} characters from {uploaded_file.name}")
        st.text_area("Preview of loaded notes:", value=notes_text, height=150, disabled=True)

col1, col2 = st.columns(2)
with col1:
    num_questions = st.slider("Number of questions", 3, 15, 5)
with col2:
    difficulty = st.selectbox("Difficulty", ["easy", "medium", "hard"], index=1)

if st.button("🚀 Generate Quiz", type="primary", use_container_width=True):
    if not notes_text or not notes_text.strip():
        st.warning("⚠️ Please paste notes or upload a file first.")
    else:
        with st.spinner("Generating quiz with Groq..."):
            try:
                st.session_state.quiz_data = generate_quiz(notes_text, num_questions, difficulty)
                st.session_state.submitted = False
                st.session_state.answers = {}
            except Exception as e:
                st.error(f"Something went wrong generating the quiz: {e}")

# ---------- Quiz display ----------
quiz = st.session_state.quiz_data
if quiz:
    st.divider()
    st.subheader(f"📝 {quiz.get('quiz_title', 'Quiz')}")

    for i, q in enumerate(quiz["questions"]):
        st.markdown(f"**Q{i+1}. {q['question']}**")
        options = [f"{k}) {v}" for k, v in q["options"].items()]
        choice = st.radio(
            f"q_{i}", options, key=f"radio_{i}", label_visibility="collapsed",
            index=None if not st.session_state.submitted else None
        )
        if choice:
            st.session_state.answers[i] = choice.split(")")[0].strip()
        st.markdown("")

    if st.button("✅ Submit Quiz", use_container_width=True):
        st.session_state.submitted = True

    if st.session_state.submitted:
        st.divider()
        score = 0
        for i, q in enumerate(quiz["questions"]):
            chosen = st.session_state.answers.get(i)
            correct = q["correct_option"]
            is_correct = chosen == correct
            score += int(is_correct)
            mark = "✅" if is_correct else "❌"
            st.markdown(f"{mark} **Q{i+1}:** your answer: {chosen or 'not answered'} | correct: {correct}")
            st.caption(q["explanation"])

        st.success(f"🏆 Final Score: {score}/{len(quiz['questions'])}")

        st.download_button(
            "⬇️ Download quiz as JSON",
            data=json.dumps(quiz, indent=2),
            file_name="generated_quiz.json",
            mime="application/json",
            use_container_width=True,
        )
