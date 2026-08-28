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

st.set_page_config(
    page_title="Notes to Quiz & Flashcards",
    page_icon="📚",
    layout="centered"
)

# ---------- Groq client ----------
try:
    client = Groq(api_key=st.secrets["GROQ_API_KEY"])
except Exception:
    st.error(
        "⚠️ Groq API key not found. "
        "Add GROQ_API_KEY in Streamlit Secrets."
    )
    st.stop()

QUIZ_MODEL = "openai/gpt-oss-120b"


# ---------- PDF text extraction ----------
def extract_text_from_pdf(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    text = ""

    for page in reader.pages:
        text += (page.extract_text() or "") + "\n"

    return text


# ---------- Quiz ----------
def build_quiz_prompt(notes, num_questions, difficulty):
    return f"""You are an expert teacher creating a quiz from study notes.

Read the NOTES below and generate exactly {num_questions} multiple-choice
questions at {difficulty} difficulty.

Respond with ONLY valid JSON in exactly this schema:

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
      "explanation": "string"
    }}
  ]
}}

NOTES:
\"\"\"
{notes}
\"\"\"
"""


def generate_quiz(notes, num_questions=5, difficulty="medium"):
    response = client.chat.completions.create(
        model=QUIZ_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You output only strict JSON. "
                    "Never include markdown code fences."
                )
            },
            {
                "role": "user",
                "content": build_quiz_prompt(
                    notes, num_questions, difficulty
                )
            }
        ],
        temperature=0.4
    )

    raw = response.choices[0].message.content.strip()

    raw = re.sub(
        r"^```(json)?|```$",
        "",
        raw,
        flags=re.MULTILINE
    ).strip()

    return json.loads(raw)


# ---------- Flashcards ----------
def build_flashcard_prompt(notes, num_cards):
    return f"""You are an expert teacher creating study flashcards from notes.

Read the NOTES below and create exactly {num_cards} useful flashcards
covering the most important concepts.

Respond with ONLY valid JSON in exactly this schema:

{{
  "flashcard_title": "string",
  "key_concepts": [
    {{
      "concept": "string",
      "explanation": "clear and concise explanation",
      "keywords": ["keyword1", "keyword2", "keyword3"]
    }}
  ]
}}

NOTES:
\"\"\"
{notes}
\"\"\"
"""


def generate_flashcards(notes, num_cards=5):

    prompt = f"""
You are an expert teacher creating study flashcards from the notes below.

Create exactly {num_cards} flashcards covering the most important concepts.

Return ONLY valid JSON in this exact format:

{{
  "flashcard_title": "Generated Flashcards",
  "key_concepts": [
    {{
      "concept": "string",
      "explanation": "clear explanation",
      "keywords": ["keyword1", "keyword2", "keyword3"]
    }}
  ]
}}

IMPORTANT:
- Return one JSON object.
- Do NOT return a list by itself.
- Do NOT use markdown.
- Do NOT add any text outside the JSON.
- Create exactly {num_cards} flashcards.

NOTES:
{notes}
"""

    response = client.chat.completions.create(
        model=QUIZ_MODEL,
        messages=[
            {
                "role": "system",
                "content": "Return only valid JSON. No markdown or extra text."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.4
    )

    raw = response.choices[0].message.content.strip()

    # Remove ```json ... ``` if Groq adds it
    raw = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        raw,
        flags=re.IGNORECASE
    ).strip()

    data = json.loads(raw)

    # If Groq returns a list, convert it to the required format
    if isinstance(data, list):
        data = {
            "flashcard_title": "Generated Flashcards",
            "key_concepts": data
        }

    return data


# ---------- Quiz PDF ----------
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

    for i, q in enumerate(quiz_data["questions"]):

        story.append(
            Paragraph(
                f"<b>Q{i + 1}. {q['question']}</b>",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 8))

        for key, value in q["options"].items():
            story.append(
                Paragraph(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;{key}) {value}",
                    styles["Normal"]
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


# ---------- Flashcard PDF ----------
def create_flashcard_pdf(flashcard_data):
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
        "FlashcardTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=20,
        spaceAfter=20
    )

    story.append(
        Paragraph(
            flashcard_data.get(
                "flashcard_title",
                "Generated Flashcards"
            ),
            title_style
        )
    )

    for i, card in enumerate(
        flashcard_data["key_concepts"]
    ):

        story.append(
            Paragraph(
                f"<b>Concept {i + 1}: "
                f"{card['concept']}</b>",
                styles["Heading2"]
            )
        )

        story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                f"<b>Explanation:</b> "
                f"{card['explanation']}",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                f"<b>Keywords:</b> "
                f"{', '.join(card['keywords'])}",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 20))

        if (
            (i + 1) % 4 == 0
            and i != len(flashcard_data["key_concepts"]) - 1
        ):
            story.append(PageBreak())

    doc.build(story)
    buffer.seek(0)

    return buffer.getvalue()


# ---------- Session state ----------
if "quiz_data" not in st.session_state:
    st.session_state.quiz_data = None

if "flashcard_data" not in st.session_state:
    st.session_state.flashcard_data = None

if "submitted" not in st.session_state:
    st.session_state.submitted = False

if "answers" not in st.session_state:
    st.session_state.answers = {}


# ---------- UI ----------
st.title("📚 Notes → Quiz & Flashcards")

st.caption(
    "Upload your study notes and generate an interactive quiz "
    "and AI-powered flashcards using Groq."
)


# ---------- Notes ----------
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


# ---------- Settings ----------
col1, col2 = st.columns(2)

with col1:
    num_questions = st.slider(
        "Number of quiz questions",
        3,
        15,
        5
    )

with col2:
    difficulty = st.selectbox(
        "Quiz difficulty",
        ["easy", "medium", "hard"],
        index=1
    )

num_cards = st.slider(
    "Number of flashcards",
    3,
    15,
    5
)


# ---------- Generate ----------
if st.button(
    "🚀 Generate Quiz & Flashcards",
    type="primary",
    use_container_width=True
):

    if not notes_text or not notes_text.strip():

        st.warning(
            "⚠️ Please paste notes or upload a file first."
        )

    else:

        try:

            with st.spinner(
                "🤖 Generating quiz and flashcards with Groq..."
            ):

                st.session_state.quiz_data = generate_quiz(
                    notes_text,
                    num_questions,
                    difficulty
                )

                st.session_state.flashcard_data = generate_flashcards(
                    notes_text,
                    num_cards
                )

                st.session_state.submitted = False
                st.session_state.answers = {}

            st.success(
                "🎉 Quiz and flashcards generated successfully!"
            )

        except Exception as e:

            st.error(
                f"Something went wrong: {e}"
            )


# ==========================================================
# QUIZ SECTION
# ==========================================================

quiz = st.session_state.quiz_data

if quiz:

    st.divider()

    st.header("📝 Interactive Quiz")

    st.subheader(
        quiz.get("quiz_title", "Generated Quiz")
    )

    st.info(
        "Select one answer for every question, "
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


    if st.button(
        "✅ Submit Quiz",
        type="primary",
        use_container_width=True
    ):

        st.session_state.submitted = True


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

        pdf_data = create_quiz_pdf(quiz)

        st.download_button(
            "⬇️ Download Quiz as PDF",
            data=pdf_data,
            file_name="generated_quiz.pdf",
            mime="application/pdf",
            use_container_width=True
        )


# ==========================================================
# FLASHCARD SECTION
# ==========================================================

flashcards = st.session_state.flashcard_data

if flashcards:

    st.divider()

    st.header("🗂️ AI-Generated Flashcards")

    st.subheader(
        flashcards.get(
            "flashcard_title",
            "Generated Flashcards"
        )
    )

    st.info(
        "Use these flashcards to quickly revise the important "
        "concepts from your notes."
    )

    for i, card in enumerate(
        flashcards["key_concepts"]
    ):

        with st.expander(
            f"🃏 Card {i + 1}: {card['concept']}",
            expanded=False
        ):

            st.markdown(
                f"### 📌 {card['concept']}"
            )

            st.markdown(
                f"**Explanation:** {card['explanation']}"
            )

            st.markdown(
                "**Keywords:** "
                + ", ".join(card["keywords"])
            )

    flashcard_pdf = create_flashcard_pdf(flashcards)

    st.download_button(
        "⬇️ Download Flashcards as PDF",
        data=flashcard_pdf,
        file_name="generated_flashcards.pdf",
        mime="application/pdf",
        use_container_width=True
    )
