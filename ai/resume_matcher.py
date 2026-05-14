import os
import concurrent.futures
import numpy as np
from dateutil import parser
from datetime import datetime
from ai.llm_scorer import llm_combined_score
from ai.preprocess import upsert_resume, embed
from ai.get_resume_text import get_all_texts
from ai.parser import ResumeManager
from ai.db import get_parsed_resume


def flatten_skills(skills_field):
    flat = []

    if not skills_field:
        return flat

    if isinstance(skills_field, str):
        flat.extend([s.strip() for s in skills_field.split(",") if s.strip()])

    elif isinstance(skills_field, list):
        for item in skills_field:
            if isinstance(item, str):
                flat.append(item.strip())
            elif isinstance(item, dict):
                name = item.get("name") or item.get("skill") or item.get("title") or ""
                if name and isinstance(name, str):
                    flat.append(name.strip())

    elif isinstance(skills_field, dict):
        for v in skills_field.values():
            flat.extend(flatten_skills(v))

    return list({s for s in flat if s})


def calculate_experience(work_output):
    total = 0
    current_year = datetime.now().year
    for job in work_output:
        start, end = job.get("start_date"), job.get("end_date")
        if not start:
            continue
        try:
            start_year = parser.parse(start).year
        except:
            continue
        if end in (None, "", "current", "present"):
            end_year = current_year
        else:
            try:
                end_year = parser.parse(end).year
            except:
                end_year = current_year
        total += max(0, end_year - start_year)
    return total


def parse_resume_file(resume_file):
    rm = ResumeManager(resume_file, model_name="gpt-5-nano")
    rm.process_file()
    return rm.output


def cosine_similarity(vec_a: list, vec_b: list) -> float:
    # Compute exact cosine similarity between two embedding vectors.
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _build_jd_embed_text(
    jd_description: str,
    required_skills: list,
    required_exp_years: int,
    required_keywords: list,
    required_education: list,
) -> str:
    return (
        f"Job Description: {jd_description}\n"
        f"Required Skills: {', '.join(required_skills)}\n"
        f"Required Experience: {required_exp_years} years\n"
        f"Required Keywords: {', '.join(required_keywords)}\n"
        f"Required Education: {', '.join(required_education)}"
    )


# Resume Processing and scoring
def process_job_resumes(
    jd_description: str,
    required_skills: list,
    required_exp_years: int,
    required_keywords: list,
    required_education: list,
    candidate_files: list,   
    resume_dir: str,          
    company_id: int
):
    candidate_map = {f[0]: {"name": f[1], "email": f[2]} for f in candidate_files}
    resume_files_to_process = [f[0] for f in candidate_files]

    #Extract text from all resume files
    allTexts, allDocNames = get_all_texts(resume_dir, [], [], file_names=resume_files_to_process)

    #Embed the full JD once and then reuses for every resume comparison
    jd_vector = embed(_build_jd_embed_text(
        jd_description, required_skills,
        required_exp_years, required_keywords, required_education
    ))

    #Parse each resume,compute semantic score
    all_resumes_metadata = {}
    for i, resume_text in enumerate(allTexts):
        resume_file_name = allDocNames[i]
        resume_full_path = os.path.join(resume_dir, resume_file_name)

        parsed    = get_parsed_resume(resume_file_name, lambda rid: parse_resume_file(resume_full_path))
        skills    = flatten_skills(parsed.get("skills"))
        exp_years = calculate_experience(parsed.get("work_output", []))
        edu_list  = [
            f"{edu.get('degree', '')} {edu.get('institution', '')}".strip()
            for edu in parsed.get("education", [])
        ]

        resume_vector  = embed(resume_text)
        semantic_score = cosine_similarity(jd_vector, resume_vector) * 100

        metadata = {
            "skills":           skills,
            "experience_years": exp_years,
            "raw_text":         resume_text,
            "education":        edu_list,
            "resume_name":      parsed.get("candidate_name"),
            "resume_email":     candidate_map[resume_file_name]["email"],
        }

        upsert_resume(
            resume_id=resume_file_name,
            resume_text=resume_text,
            metadata=metadata,
            company_id=company_id,
        )

        contact = parsed.get("contact_info", {})
        all_resumes_metadata[resume_file_name] = {
            **metadata,
            "job_title":      parsed.get("job_title"),
            "location":       contact.get("location", ""),
            "phone_number":   contact.get("phone_number", ""),
            "urls_list":      ", ".join(contact.get("personal_urls", [])),
            "semantic_score": semantic_score,
        }

    def _score_one(resume_id):
        meta        = all_resumes_metadata[resume_id]
        resume_text = meta["raw_text"]
        semantic    = meta["semantic_score"]

        llm_scores = llm_combined_score(
            job_description=jd_description,
            required_skills=required_skills,
            required_exp_years=required_exp_years,
            required_keywords=required_keywords,
            required_education=required_education,
            resume_metadata=meta,
            resume_text=resume_text,
            semantic_similarity_score=semantic,
        )

        found_skills = [s for s in required_skills if s in set(meta["skills"])]
        cal_score = (
            (semantic                  / 100) * 40 +
            (llm_scores["skills"]      / 100) * 20 +
            (llm_scores["experience"]  / 100) * 15 +
            (llm_scores["keywords"]    / 100) * 15 +
            (llm_scores["education"]   / 100) * 10
        ) #weighted scoring

        return {
            "resume":           resume_id,
            "resume_url":       f"/resumes/{company_id}/{resume_id}",
            "name":             meta["resume_name"],
            "email":            meta["resume_email"],
            "location":         meta["location"],
            "phone_number":     meta["phone_number"],
            "urls_list":        meta["urls_list"],
            "job_title":        meta["job_title"],
            "experience_years": meta["experience_years"],
            "skills_found":     found_skills,
            "summary":          resume_text[:200] + "...",
            "semantic":         round(semantic, 2),
            "skills_score":     round(llm_scores["skills"],     2),
            "experience_score": round(llm_scores["experience"], 2),
            "keywords_score":   round(llm_scores["keywords"],   2),
            "education_score":  round(llm_scores["education"],  2),
            "final_score":      round(cal_score, 2),
        }

    ranked = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(_score_one, resume_id): resume_id
            for resume_id in all_resumes_metadata
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                ranked.append(future.result())
            except Exception as e:
                print(f"[Scoring] Failed for {futures[future]}: {type(e).__name__}: {e}")

    #Sort by final score descending
    ranked.sort(key=lambda x: x["final_score"], reverse=True)
    return ranked