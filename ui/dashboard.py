import sys
from pathlib import Path
from html import escape

ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path[:1]:
    sys.path.insert(0, ROOT)
from app.catalog import snapshot, listing_link
from app.current import daily
from app.boards import timestamp
from datetime import timedelta, timezone
import os  # ← CHANGE 1: Added for environment variable reading
import streamlit as st
import pandas as pd
import requests
from pypdf import PdfReader
from io import BytesIO
import base64


# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="Profiled - AI Career Architect",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)


# --- CUSTOM CSS (THEME: COSMIC INTELLIGENCE) ---
st.markdown("""
    <style>
        /* IMPORT FONTS */
        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=Inter:wght@300;400;600&display=swap');

        /* GLOBAL STYLES */
        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
            color: #E0E7FF; /* Light Indigo Text */
        }

        /* MAIN BACKGROUND (Deep Indigo to Violet) */
        .stApp {
            background: linear-gradient(135deg, #0F0C29 0%, #302B63 50%, #24243E 100%);
            background-attachment: fixed;
        }


        /* HEADERS (Font: Outfit) */
        h1, h2, h3, h4, h5 {
            font-family: 'Outfit', sans-serif !important;
            font-weight: 800 !important;
            letter-spacing: 0.5px;
            color: #FFFFFF !important;
        }

        /* SIDEBAR STYLING */
        section[data-testid="stSidebar"] {
            background-color: rgba(15, 12, 41, 0.95);
            border-right: 1px solid rgba(255, 255, 255, 0.1);
        }

        /* CARDS: STRUCTURED GLASSMORPHISM */
        .glass-card {
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
            transition: transform 0.2s ease, border-color 0.2s ease;
        }

        .glass-card:hover {
            transform: translateY(-2px);
            border-color: rgba(139, 92, 246, 0.5); /* Violet glow */
        }


        /* BUTTONS: VIBRANT & CLEAN */
        .stButton > button {
            background: linear-gradient(90deg, #8B5CF6 0%, #D946EF 100%); /* Violet to Pink */
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 10px;
            font-weight: 600;
            letter-spacing: 0.5px;
            width: 100%;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(217, 70, 239, 0.3);
        }

        .stButton > button:hover {
            background: linear-gradient(90deg, #7C3AED 0%, #C026D3 100%);
            box-shadow: 0 6px 20px rgba(217, 70, 239, 0.5);
            transform: scale(1.02);
        }


        /* PROGRESS BAR */
        .stProgress > div > div > div > div {
            background: linear-gradient(90deg, #3B82F6, #8B5CF6);
        }


        /* SKILL CHIPS */
        .skill-chip {
            display: inline-block;
            padding: 5px 12px;
            margin: 4px;
            background: rgba(139, 92, 246, 0.15);
            border: 1px solid rgba(139, 92, 246, 0.3);
            border-radius: 50px;
            color: #E0E7FF;
            font-size: 0.85rem;
            font-weight: 500;
        }

        /* FILE UPLOADER CLEANUP */
        [data-testid="stFileUploader"] {
            background: rgba(255, 255, 255, 0.03);
            padding: 15px;
            border-radius: 12px;
            border: 1px dashed rgba(255, 255, 255, 0.2);
        }

        /* Footer Styling */
        .footer {
            position: fixed;
            left: 0;
            bottom: 0;
            width: 100%;
            background-color: rgba(15, 23, 42, 0.9);
            color: #94A3B8;
            text-align: center;
            padding: 10px;
            font-size: 0.85rem;
            z-index: 100;
            border-top: 1px solid rgba(255, 255, 255, 0.1);
        }
        .footer a {
            color: #60A5FA;
            text-decoration: none;
            font-weight: 600;
        }
        .footer a:hover {
            text-decoration: underline;
        }
    </style>
""", unsafe_allow_html=True)


API_URL = os.environ.get("API_URL", "").strip()


def extract_pdf(file):
    if file.getbuffer().nbytes > 4 * 1024 * 1024:
        raise ValueError("size")
    reader = PdfReader(file)
    if reader.is_encrypted or len(reader.pages) > 12:
        raise ValueError("pages")
    text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if not text or len(text) > 100000:
        raise ValueError("text")
    return text


def build_strengths_weaknesses(data):
    checks = data["checks"]
    return ([c["label"] for c in checks if c["detected"]],
            ["Check " + c["label"].lower() for c in checks if not c["detected"]])


# --- SIDEBAR CONFIGURATION (Structured & Clean) ---
with st.sidebar:
    st.caption("ATS readiness checks your extracted text. It does not predict an employer score.")
    st.markdown("""
        <h2 style='text-align: left; margin-top: -10px; background: -webkit-linear-gradient(0deg, #c084fc, #6366f1); -webkit-background-clip: text; -webkit-text-fill-color: transparent;'>
            Profiled - AI Career Architect
        </h2>
        <p style='font-size: 0.8rem; color: #94A3B8; margin-top: -15px;'>AI Career Architect v2.0</p>
    """, unsafe_allow_html=True)

    st.markdown("---")

    st.markdown("### 1️⃣ Upload Resume")
    use_api = False
    if API_URL:
        use_api = st.checkbox("Send CV text and optional job description to the matching service")
    if not use_api:
        st.caption("Your PDF is matched on this server. India listings are refreshed daily from employer job boards.")
    st.caption("Use a redacted, text-based PDF up to 4 MB and 12 pages.")
    uploaded = st.file_uploader("Upload PDF", type=["pdf"], label_visibility="collapsed")

    st.markdown("### 2️⃣ Select Your Field")
    # --- NEW DOMAIN DROPDOWN ---
    domain_options = [
        "General (Auto-Detect)",
        "Software & IT",
        "Data Science & AI",
        "Core Engineering (Electrical/Mech/Civil)",
        "Business & Management",
        "Finance & Commerce",
        "Creative & Design",
        "Science & Healthcare (Food/Bio)"
    ]
    selected_domain = st.selectbox("Target Industry", domain_options)
    level = st.selectbox("Career level", ["auto", "early", "all"],
                         format_func=lambda v: {"auto": "Detect student or fresher wording", "early": "Early career", "all": "All levels"}[v])
    jd = st.text_area("Compare a specific job description (optional)", max_chars=20000,
                      help="Compare the skills in your CV with text you paste here. Remove personal details first.")

    st.markdown("### ⚙️ Preferences")
    top_k = st.slider("Number of Job Recommendations", 1, 10, 5)

    st.markdown("---")
    analyze_btn = st.button("🚀 Run Analysis")

    st.markdown("<br>", unsafe_allow_html=True)
    st.caption("Skill overlap is a guide, not a hiring prediction.")


# --- MAIN CONTENT AREA ---
if not uploaded:
    # Hero Section for Empty State (Clean & Centered)
    st.markdown("""
    <div style="text-align: center; padding: 80px 0;">
        <h1 style="font-size: 3.8rem; margin-bottom: 15px; background: linear-gradient(90deg, #c084fc, #6366f1); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
            Which job requirements does your CV cover?
        </h1>
        <p style="font-size: 1.3rem; color: #CBD5E1; max-width: 700px; margin: 0 auto; line-height: 1.6;">
            Upload a text-based CV, choose a field and compare your experience with
            the skills listed for each role.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # Feature Cards Grid
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("""
        <div class="glass-card" style="text-align: center; height: 220px;">
            <div style="font-size: 2.5rem; margin-bottom: 15px;">📊</div>
            <h3 style="color: #E0E7FF;">CV structure</h3>
            <p style="color: #94A3B8; font-size: 0.9rem;">Review the sections and skills detected in your PDF.</p>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown("""
        <div class="glass-card" style="text-align: center; height: 220px;">
            <div style="font-size: 2.5rem; margin-bottom: 15px;">🧬</div>
            <h3 style="color: #E0E7FF;">Skills found</h3>
            <p style="color: #94A3B8; font-size: 0.9rem;">Extract and validate your hard skills against market demands.</p>
        </div>
        """, unsafe_allow_html=True)
    with c3:
        st.markdown("""
        <div class="glass-card" style="text-align: center; height: 220px;">
            <div style="font-size: 2.5rem; margin-bottom: 15px;">🎯</div>
            <h3 style="color: #E0E7FF;">Job comparison</h3>
            <p style="color: #94A3B8; font-size: 0.9rem;">Review the skills you share with each listing and see any gaps.</p>
        </div>
        """, unsafe_allow_html=True)


else:
    # --- ANALYSIS RESULT VIEW ---
    if analyze_btn:
        with st.spinner("⚡ Comparing listed skills..."):
            try:
                cv_text = extract_pdf(BytesIO(uploaded.read()))

                domain = [None, "software", "data", "core", "business", "finance", "design", "science"][domain_options.index(selected_domain)]
                if use_api:
                    res = requests.post(API_URL, json={
                        "cv_text": cv_text, "top_k": top_k, "domain": domain, "level": level, "job_description": jd
                    }, timeout=(5, 25), allow_redirects=False)
                    if res.status_code != 200:
                        raise requests.RequestException()
                    data = res.json()
                    if data.get("catalog_source") == "archive":
                        st.warning("Daily updates are unavailable. Job recommendations are paused until the catalogue returns.")
                else:
                    engine = daily.get()
                    if engine is None:
                        st.warning("Daily updates are unavailable. Job recommendations are paused until the catalogue returns.")
                        engine = snapshot()
                    data = engine.compute(cv_text, top_k=top_k, domain=domain, level=level, job_description=jd)
                    data["freshness"] = getattr(engine, "freshness", {})
                if data.get("catalog_source") == "database":
                    st.warning("Daily updates are unavailable. Older listings are hidden.")
                if not data.get("freshness"):
                    data["top_jobs"] = []
                fresh = data.get("freshness")
                if fresh:
                    checked = timestamp(fresh["updated"]).astimezone(timezone(timedelta(hours=5, minutes=30)))
                    st.caption(f"{fresh['count']} India listings | Last refresh {checked:%d %b %Y, %I:%M %p} IST | "
                               f"{fresh['checked']} of {fresh['total']} boards checked")
                    if fresh['delayed'] or fresh['checked'] < fresh['total']:
                        st.warning("Some updates are delayed. Check each listing on the employer's website.")
                for job in data["top_jobs"]:
                    job["url"] = escape(listing_link(job.get("url")))
                    for field in ("title", "company", "location"):
                        job[field] = escape(str(job.get(field) or "Unknown"))
                    for field in ("overlap_skills", "gap_skills"):
                        job[field] = list(map(escape, job[field]))
                data["candidate_skills"] = list(map(escape, data["candidate_skills"]))
                strengths, weaknesses = build_strengths_weaknesses(data)

                # HEADER
                st.markdown("## 🚀 Analysis Report")

                if data.get("early_career"):
                    st.caption("Early career filter on. Senior titles and detected experience requirements above two years are excluded. Check the employer page for other requirements.")
                if jd.strip():
                    comparison = data["job_comparison"]
                    st.subheader("Your job description")
                    if comparison["coverage"] is None:
                        st.info("No specific skills recognised in this description. No score assigned.")
                    else:
                        st.metric("Listed skill coverage", f"{comparison['coverage']:.0%}")
                        st.text("Found in your CV: " + (", ".join(comparison["matched"]) or "None"))
                        st.text("Not detected: " + (", ".join(comparison["missing"]) or "None"))
                with st.expander("How these scores work"):
                    st.write("ATS readiness checks the extracted text against nine rules. A missed item may be a PDF extraction issue. Skills are compared separately. Listing scores weight skill coverage by how uncommon a term is across the catalogue (80%) and the number of matching skills up to four (20%). Optional and required skills can both appear.")
                    for item in data["checks"]:
                        st.text(f"{item['points'] if item['detected'] else 0}/{item['points']}  {item['label']}")
                # METRICS ROW
                m1, m2, m3 = st.columns([1.2, 2, 1.2])

                with m1:
                    # ATS Gauge - Updated Colors (Vibrant)
                    ats_val = round(data['ats_score'] * 100)
                    bar_color = "#34d399" if ats_val > 70 else "#fbbf24" if ats_val > 50 else "#f472b6"

                    st.markdown(f"""
                    <div class="glass-card" style="text-align: center; padding: 30px; height: 100%;">
                        <h4 style="margin-bottom: 15px; color: #CBD5E1;">ATS readiness</h4>
                        <div style="
                            width: 130px; height: 130px; border-radius: 50%;
                            background: conic-gradient({bar_color} {ats_val * 3.6}deg, rgba(255,255,255,0.1) 0deg);
                            margin: 0 auto; display: flex; align-items: center; justify-content: center;
                            box-shadow: 0 0 25px {bar_color}40;">
                            <div style="
                                width: 105px; height: 105px; background: #18162C;
                                border-radius: 50%; display: flex; align-items: center; justify-content: center;">
                                <span style="font-size: 2.2rem; font-weight: 800; color: #FFFFFF;">{ats_val}</span>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)


                with m2:
                    # Insights Card (Clean Lists)
                    st.markdown('<div class="glass-card" style="height: 100%;">', unsafe_allow_html=True)
                    st.markdown("#### 💡 Career Insights")
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown(f"<span style='color: #34d399; font-weight: 600; font-size: 0.9rem;'>✅ STRENGTHS</span>", unsafe_allow_html=True)
                        if strengths:
                            for s in strengths: st.markdown(f"<div style='margin-bottom:6px; font-size:0.85rem; color: #E0E7FF;'>• {s}</div>", unsafe_allow_html=True)
                        else:
                            st.markdown("<div style='font-size:0.85rem; color: #94A3B8;'>No specific strengths detected.</div>", unsafe_allow_html=True)
                    with c2:
                        st.markdown(f"<span style='color: #f472b6; font-weight: 600; font-size: 0.9rem;'>⚠️ GROWTH AREAS</span>", unsafe_allow_html=True)
                        if weaknesses:
                            for w in weaknesses: st.markdown(f"<div style='margin-bottom:6px; font-size:0.85rem; color: #E0E7FF;'>• {w}</div>", unsafe_allow_html=True)
                        else:
                            st.markdown("<div style='font-size:0.85rem; color: #94A3B8;'>No major weaknesses detected.</div>", unsafe_allow_html=True)
                    st.markdown('</div>', unsafe_allow_html=True)


                with m3:
                    # Key Stats Card
                    st.markdown(f"""
                    <div class="glass-card" style="height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center;">
                        <div style="text-align: center; margin-bottom: 15px;">
                            <div style="font-size: 2.8rem; font-weight: 800; color: #A78BFA;">{len(data['candidate_skills'])}</div>
                            <div style="color: #94A3B8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 1px;">Skills Found</div>
                        </div>
                        <div style="width: 60%; height: 1px; background: rgba(255,255,255,0.1); margin: 10px 0;"></div>
                        <div style="text-align: center; margin-top: 10px;">
                            <div style="font-size: 2.8rem; font-weight: 800; color: #60A5FA;">{len(data['top_jobs'])}</div>
                            <div style="color: #94A3B8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 1px;">Matches</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)


                # VERIFIED SKILLS SECTION
                st.markdown("#### 🧬 Verified Skills Profile")
                skills_html = "".join([f'<span class="skill-chip">{s}</span>' for s in data["candidate_skills"]])
                st.markdown(f'<div class="glass-card">{skills_html}</div>', unsafe_allow_html=True)


                # JOB RECOMMENDATIONS SECTION
                st.markdown(f"#### 🎯 Top Matches: {selected_domain}")

                if not data["top_jobs"]:
                    st.info("No matches found with enough evidence. Check your filters and the extracted text.")

                for job in data["top_jobs"]:
                    score = int(job['fit_score'] * 100)
                    bar_color = "bg-green-500" if score > 70 else "bg-yellow-500"

                    # Generate chips for overlap skills
                    overlap_html = "".join([f'<span style="color:#10B981; background:rgba(16, 185, 129, 0.1); padding:2px 8px; border-radius:12px; font-size:0.75rem; margin-right:4px;">{s}</span>' for s in job['overlap_skills'][:5]])

                    # Generate chips for gap skills
                    gap_html = "".join([f'<span style="color:#EF4444; background:rgba(239, 68, 68, 0.1); padding:2px 8px; border-radius:12px; font-size:0.75rem; margin-right:4px;">{s}</span>' for s in job['gap_skills'][:5]])

                    # --- CHANGE 4: Added safety check for missing job URLs ---
                    seen = escape(str(job.get("last_seen") or "")[:10])
                    job_url = job.get('url', '#')  # ← Prevents error if URL is missing
                    if job_url == '#':
                        apply_link_html = '<span style="color: #64748B; font-size: 0.9rem;">URL not available</span>'
                    else:
                        apply_link_html = f'<a href="{job_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none; color: #3B82F6; font-size: 0.9rem;">View listing ↗</a>'

                    with st.container():
                        st.markdown(f"""
                        <div class="glass-card">
                            <div style="display: flex; justify-content: space-between; align-items: start;">
                                <div>
                                    <h3 style="margin: 0; color: #3B82F6;">{job['title']}</h3>
                                    <p style="margin: 4px 0; font-weight: 600; color: #E2E8F0;">{job['company']}</p>
                        <p>{len(job['overlap_skills'])} of {job['evidence']['listed']} specific skills detected{' | Experience mentioned: ' + str(int(job['experience'])) + '+ years' if job.get('experience') else ''}</p>
                                    <p style="margin: 0; font-size: 0.9rem; color: #94A3B8;">📍 {job['location']}{' | Last seen ' + seen if seen else ''}</p>
                                </div>
                                <div style="text-align: right;">
                                    <div style="font-size: 1.5rem; font-weight: 800; color: #10B981;">{score}% Match</div>
                                    {apply_link_html}
                                </div>
                            </div>
                            <hr style="border-color: rgba(255,255,255,0.1); margin: 15px 0;">
                            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px;">
                                <div>
                                    <p style="font-size: 0.85rem; color: #94A3B8; margin-bottom: 8px;">✅ YOUR MATCHING SKILLS</p>
                                    <div>{overlap_html if overlap_html else '<span style="color:#64748B; font-size:0.8rem;">None detected</span>'}</div>
                                </div>
                                <div>
                                    <p style="font-size: 0.85rem; color: #94A3B8; margin-bottom: 8px;">⚠️ MISSING SKILLS</p>
                                    <div>{gap_html if gap_html else '<span style="color:#64748B; font-size:0.8rem;">None missing</span>'}</div>
                                </div>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)


            except requests.RequestException:
                st.error("The matching service is unavailable. Clear the service checkbox to compare on this server.")
            except Exception:
                st.error("Unable to analyse this document. Try a smaller, unlocked PDF with selectable text.")



# --- FOOTER ---
st.markdown("""
    <div class="footer">
        Made with ❤️ by <a href="https://www.linkedin.com/in/shivashish-prusty/" target="_blank">Shivashish</a>
    </div>
""", unsafe_allow_html=True)
