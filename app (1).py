import streamlit as st
import json
import re
import io
from groq import Groq
from PyPDF2 import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import inch

st.set_page_config(
    page_title="Notes to Quiz Generator",
    page_icon="📚",
    layout="centered"
)

# ---------- Groq client ----------
try:
    client = Groq(api_key=st.secrets["GROQ_API_KEY"])
except Exception:
    st.error(
        "⚠️ Groq API key not found. Add GROQ_API_KEY "
        "in your Streamlit Secrets."
    )
    st.stop()

QUIZ_MODEL = "openai/gpt-oss-120b"


# ---------- Helpers ----------
def extract_text_from_pdf(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    text = ""

    for page in reader.pages:
        text += (page.extract_text() or "") + "\n"

    return text


def build_prompt(notes, num_questions, difficulty):
    return f"""You are an expert teacher creating a quiz from study notes.

Read the NOTES below and generate exactly {num_questions} multiple-choice
questions at {difficulty} difficulty that test understanding of the key concepts.

Respond with ONLY valid JSON (no markdown fences, no commentary) in exactly
this schema:

{{
  "quiz_title": "string",
  "questions": [
    {{
      "question": "string",
      "options": {{
        "A": "string",
        "B": "string",
        "C": "string",
        "D": "string"
      }},
      "correct_option": "A",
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
            {
                "role": "system",
                "content": (
                    "You output only strict JSON. Never include markdown "
                    "code fences or extra text."
                )
            },
            {
                "role": "user",
                "content": prompt
            },
        ],
        temperature=0.4,
    )

    raw = response.choices[0].message.content.strip()

    raw = re.sub(
        r"^```(json)?|```$",
        "",
        raw.strip(),
        flags=re.MULTILINE
    ).strip()

    return json.loads(raw)


# ---------- PDF creation ----------
def create_quiz_pdf(quiz_data):
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()
    story = []

    title_style = ParagraphStyle(
        "QuizTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=20,
        spaceAfter=20
    )

    story.append(
        Paragraph(
            quiz_data.get("quiz_title", "Generated Quiz"),
            title_style
        )
    )

    story.append(Spacer(1, 10))

    for i, q in enumerate(quiz_data["questions"]):

        story.append(
            Paragraph(
                f"<b>Q{i + 1}. {q['question']}</b>",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 8))

        option_style = ParagraphStyle(
            "Options",
            parent=styles["Normal"],
            leftIndent=20,
            spaceAfter=5
        )

        for key, value in q["options"].items():
            story.append(
                Paragraph(
                    f"{key}) {value}",
                    option_style
                )
            )

        story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                f"<b>Correct Answer:</b> {q['correct_option']}",
                styles["Normal"]
            )
        )

        story.append(
            Paragraph(
                f"<b>Explanation:</b> {q['explanation']}",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 20))

        if (
            (i + 1) % 3 == 0
            and i != len(quiz_data["questions"]) - 1
        ):
            story.append(PageBreak())

    doc.build(story)
    buffer.seek(0)

    return buffer.getvalue()


# ---------- Session state ----------
if "quiz_data" not in st.session_state:
    st.session_state.quiz_data = None

if "submitted" not in st.session_state:
    st.session_state.submitted = False

if "answers" not in st.session_state:
    st.session_state.answers = {}


# ---------- UI ----------
st.title("📚 Notes → Quiz Generator")

st.caption(
    "Upload your study notes and generate an interactive AI quiz "
    "powered by Groq."
)


# ---------- Notes upload ----------
with st.expander("1️⃣ Provide your notes", expanded=True):

    notes_text = st.text_area(
        "Paste your notes here:",
        height=180,
        placeholder="Paste study notes here..."
    )

    uploaded_file = st.file_uploader(
        "...or upload a PDF / TXT file",
        type=["pdf", "txt"]
    )

    if uploaded_file is not None:

        file_bytes = uploaded_file.read()

        if uploaded_file.name.lower().endswith(".pdf"):
            notes_text = extract_text_from_pdf(file_bytes)
        else:
            notes_text = file_bytes.decode(
                "utf-8",
                errors="ignore"
            )

        st.success(
            f"✅ Loaded {len(notes_text)} characters "
            f"from {uploaded_file.name}"
        )

        st.text_area(
            "Preview of loaded notes:",
            value=notes_text,
            height=150,
            disabled=True
        )


# ---------- Quiz settings ----------
col1, col2 = st.columns(2)

with col1:
    num_questions = st.slider(
        "Number of questions",
        3,
        15,
        5
    )

with col2:
    difficulty = st.selectbox(
        "Difficulty",
        ["easy", "medium", "hard"],
        index=1
    )


# ---------- Generate quiz ----------
if st.button(
    "🚀 Generate Quiz",
    type="primary",
    use_container_width=True
):

    if not notes_text or not notes_text.strip():

        st.warning(
            "⚠️ Please paste notes or upload a file first."
        )

    else:

        with st.spinner(
            "🤖 Generating your quiz with Groq..."
        ):

            try:

                st.session_state.quiz_data = generate_quiz(
                    notes_text,
                    num_questions,
                    difficulty
                )

                st.session_state.submitted = False
                st.session_state.answers = {}

                st.success(
                    "🎉 Quiz generated successfully!"
                )

            except Exception as e:

                st.error(
                    f"Something went wrong generating the quiz: {e}"
                )


# ---------- Quiz display ----------
quiz = st.session_state.quiz_data

if quiz:

    st.divider()

    st.subheader(
        f"📝 {quiz.get('quiz_title', 'Quiz')}"
    )

    st.info(
        "Select one answer for each question, "
        "then click Submit Quiz."
    )

    for i, q in enumerate(quiz["questions"]):

        st.markdown(
            f"### Q{i + 1}. {q['question']}"
        )

        options = [
            f"{key}) {value}"
            for key, value in q["options"].items()
        ]

        choice = st.radio(
            "Choose your answer:",
            options,
            key=f"radio_{i}",
            index=None,
            label_visibility="collapsed"
        )

        if choice:
            st.session_state.answers[i] = (
                choice.split(")", 1)[0].strip()
            )

        st.markdown("---")


    # ---------- Submit quiz ----------
    if st.button(
        "✅ Submit Quiz",
        type="primary",
        use_container_width=True
    ):

        st.session_state.submitted = True


    # ---------- Results ----------
    if st.session_state.submitted:

        st.divider()

        st.subheader("📊 Quiz Results")

        score = 0

        for i, q in enumerate(quiz["questions"]):

            chosen = st.session_state.answers.get(i)
            correct = q["correct_option"]

            is_correct = chosen == correct

            if is_correct:
                score += 1

            if is_correct:
                st.success(
                    f"✅ Q{i + 1}: Correct!"
                )
            else:
                st.error(
                    f"❌ Q{i + 1}: "
                    f"Your answer: {chosen or 'Not answered'} "
                    f"| Correct answer: {correct}"
                )

            st.caption(
                f"💡 Explanation: {q['explanation']}"
            )

        total = len(quiz["questions"])

        percentage = (score / total) * 100

        st.success(
            f"🏆 Final Score: {score}/{total} "
            f"({percentage:.0f}%)"
        )


        # ---------- PDF download ----------
        pdf_data = create_quiz_pdf(quiz)

        st.download_button(
            "⬇️ Download Quiz as PDF",
            data=pdf_data,
            file_name="generated_quiz.pdf",
            mime="application/pdf",
            use_container_width=True
        )

        st.caption(
            "📄 Your quiz, correct answers, and explanations "
            "are saved in the PDF."
        )
