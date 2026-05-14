import json
from typing import List, Dict, Any
import openai

#LLM Scoring Function
def llm_combined_score(
    job_description: str,
    required_skills: List[str],
    required_exp_years: int,
    required_keywords: List[str],
    required_education: List[str],
    resume_metadata: Dict[str, Any],
    resume_text: str,
    semantic_similarity_score: float,
    model_name: str = "gpt-5-nano"
) -> Dict[str, float]:
    """
    Uses an OpenAI GPT model to score a resume against job requirements.

    Args:
        job_description: The text of the job description.
        required_skills: List of required skills.
        required_exp_years: Required years of experience.
        required_keywords: List of required job-related keywords.
        required_education: List of required education qualifications.
        resume_metadata: Parsed resume data (skills, experience_years, education).
        resume_text: The full raw text of the resume.
        semantic_similarity_score: The initial vector search similarity score (0-100).
        model_name: The OpenAI model to use (default gpt-5-nano).

    Returns:
        A dictionary with the final score and component scores (0-100).
    """

    # --- 1. Construct the Prompt ---
    prompt = f"""
Score this resume against the job using semantic matching. 
Give HIGH credit for skills, keywords, and education that are equivalent or closely related — 
do NOT be strict about exact wording.

**JOB DESCRIPTION:**
{job_description}

**REQUIREMENTS:**
- Skills: {', '.join(required_skills)}
- Min Experience: {required_exp_years} years
- Keywords: {', '.join(required_keywords)}
- Education: {', '.join(required_education)}

**RESUME METADATA:**
- Skills: {resume_metadata.get("skills", [])}
- Experience Years: {resume_metadata.get("experience_years", 0)}
- Education: {resume_metadata.get("education", [])}

RESUME TEXT (first 2000 chars):
{resume_text[:2000]}

**SCORING RULES (0–100):**
- Skills: reward semantic similarity, related skills, and relevant technologies.
- Experience: 100 if meeting/exceeding requirement; otherwise scale proportionally.
- Keywords: reward presence of semantic variations (e.g., “UI design” ≈ “user interface”).
- Education: reward relevant or closely related fields, even if not exact match.
- Be lenient and avoid harsh penalties.

**OUTPUT FORMAT (JSON ONLY, no explanation):**
{{
  "skills": float,
  "experience": float,
  "keywords": float,
  "education": float
}}
"""

    try:
        response = openai.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are an expert Resume Scorer."},
                {"role": "user", "content": prompt},
            ],
            temperature=1
        )

        #text from the model response
        model_output = response.choices[0].message.content.strip()

        # Parse JSON output
        score_data = json.loads(model_output)

        #semantic score
        score_data["semantic"] = semantic_similarity_score

        return score_data

    except Exception as e:
        print(f"Error during LLM scoring for resume: {e}")
        #In case api doesnot score
        return {
            "final_score": 0.0,
            "skills": 0.0,
            "experience": 0.0,
            "keywords": 0.0,
            "education": 0.0,
            "semantic": semantic_similarity_score,
        }
