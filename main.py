import sys
import os
from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
import openai
import json
from dotenv import load_dotenv

load_dotenv(os.path.expanduser('~/.env'))

app = Flask(__name__)
CORS(app)

def get_db():
    return psycopg2.connect(
        host="aws-1-ap-southeast-1.pooler.supabase.com",
        port="5432",
        dbname="postgres",
        user="postgres.gfyabewgdjahxdqdhdnq",
        password="Maulana2601197"
    )

client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

EXTRACTION_PROMPT = """You are an AI assistant for a school teacher.
Analyze the note and extract VALID JSON.

RULES:
1. extracted_tags: 3-7 keywords
2. wellbeing_score: 0.0-10.0
3. academic_engagement: 0.0-10.0
4. social_engagement: 0.0-10.0
5. character_dimensions: scores 0-10 for (beriman_berakhlak_mulia, mandiri, bernalar_kritis, kreatif, gotong_royong, global_beragam)
6. key_milestones: array
7. concerns: array

NOTE: "{raw_content}"

Return ONLY valid JSON."""

@app.route("/")
def root():
    return jsonify({"message": "AI Student Tracker API running!"})

@app.route("/api/students/<teacher_id>")
def get_students(teacher_id):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, nisn, full_name, current_grade FROM students WHERE mentor_teacher_id = %s",
            (teacher_id,)
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify([
            {"id": r[0], "nisn": r[1], "full_name": r[2], "current_grade": r[3]}
            for r in rows
        ])
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/journals", methods=["POST"])
def submit_journal():
    data = request.json
    sid = data["student_id"]
    tid = data["teacher_id"]
    content = data["raw_content"]

    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO mentoring_logs (student_id, teacher_id, raw_content) VALUES (%s, %s, %s) RETURNING id",
            (sid, tid, content)
        )
        log_id = cur.fetchone()[0]

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "AI extractor for education data."},
                {"role": "user", "content": EXTRACTION_PROMPT.format(raw_content=content)}
            ],
            response_format={"type": "json_object"},
            temperature=0.3
        )
        ai_data = json.loads(response.choices[0].message.content)

        cur.execute("""
            INSERT INTO student_insights
            (log_id, student_id, extracted_tags, wellbeing_score, academic_engagement,
             social_engagement, character_dimensions, key_milestones, concerns)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            log_id, sid,
            ai_data.get("extracted_tags", []),
            float(ai_data.get("wellbeing_score", 5.0)),
            float(ai_data.get("academic_engagement", 5.0)),
            float(ai_data.get("social_engagement", 5.0)),
            json.dumps(ai_data.get("character_dimensions", {})),
            ai_data.get("key_milestones", []),
            ai_data.get("concerns", [])
        ))

        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"status": "success", "ai_insights": ai_data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500