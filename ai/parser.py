import argparse
import json
import logging
import os
import sys
import time
from copy import deepcopy
from pathlib import Path
import threading
import docx
from PyPDF2 import PdfReader
from dotenv import load_dotenv
import openai

from ai.pydantic_models_prompts import (
    Education, WorkExperience,
    basic_details_prompt, fallback_basic_info_prompt,
    skills_prompt, fallback_skills_prompt,
    fallback_education_prompt, companies_prompt, work_experience_prompt
)

from ai.utils import extract_emails, extract_github_and_linkedin_urls
from ai.utils import output_template

logger = logging.getLogger()
logger.setLevel(logging.INFO)
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setLevel(logging.INFO)
logger.addHandler(stream_handler)

load_dotenv()


openai.api_key = os.getenv("OPENAI_API_KEY")


class OpenAIModel:
    """ Wrapper for OpenAI GPT-5 Nano """

    def __init__(self, model_name="gpt-5-nano"):
        self.model_name = model_name

    def generate(self, prompt, json_mode=False, timeout=10):
        messages = [
            {"role": "system", "content": "You are an expert Resume Scorer."},
            {"role": "user", "content": prompt},
        ]
        try:
            response = openai.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=1,
            )
            text = response.choices[0].message.content.strip()
            return text
        except Exception as e:
            logger.error(f"OpenAI API Error: {e}")
            return "{}"


class ResumeManager:
    def __init__(self, resume_f, model_name, extension=None):
        self.output = deepcopy(output_template)
        self.resume = get_resume_content(resume_f, extension)
        self.model_name = model_name
        self.model = OpenAIModel(model_name)
        self.companies = []

    def process_file(self):
        threads = []
        for target in [
            self.extract_work_experience,
            self.extract_basic_info,
            self.extract_education,
            self.extract_skills
        ]:
            t = threading.Thread(target=target)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

    def query_model(self, query, json_mode=True):
        start = time.time()
        try:
            result = self.model.generate(query, json_mode=json_mode)
        except Exception as e:
            logger.error(f"Model Error: {e}")
            result = "{}"
        seconds = time.time() - start
        return result, seconds

    # ================= BASIC INFO =====================

    def extract_basic_info(self):
        query = basic_details_prompt.format(resume=self.resume)
        output, seconds = self.query_model(query)
        output = json.loads(output)
        logger.info(f"# Basic Info Extraction took {seconds} sec")

        try:
            self.output['candidate_name'] = output.get('name')
        except:
            q = fallback_basic_info_prompt.format(query='name', resume=self.resume)
            name, _ = self.query_model(q, json_mode=False)
            self.output['candidate_name'] = name

        try:
            self.output['job_title'] = output.get('job_title')
        except:
            q = fallback_basic_info_prompt.format(query='current or last job title', resume=self.resume)
            title, _ = self.query_model(q, json_mode=False)
            self.output['job_title'] = title

        self.output['bio'] = output.get('bio')
        self.output['contact_info']['location'] = output.get('location')
        self.output['contact_info']['phone_number'] = output.get('phone')
        self.output['contact_info']['email_address'] = extract_emails(self.resume)
        self.output['contact_info']['personal_urls'] = extract_github_and_linkedin_urls(self.resume)

    # ================= SKILLS =====================

    def extract_skills(self):
        try:
            query = skills_prompt.format(resume=self.resume)
            output, seconds = self.query_model(query)
            output = json.loads(output)
            logger.info(f"# Skills Extraction took {seconds} sec")
            self.output['skills'] = output.get('skills', [])
            self.output['professional_development'] = output.get('professional_development')
            self.output['other_info'] = output.get('other')

        except Exception:
            logger.warning("Skills extraction failed. Using fallback.")
            query = fallback_skills_prompt.format(self.resume)
            out, _ = self.query_model(query, json_mode=False)
            self.output['skills'] = out

    # ================= EDUCATION =====================

    def extract_education(self):
        try:
            query = (
                "Extract education in strict JSON. Fields: degree, institution, start_date, end_date.\n\n"
                f"RESUME:\n{self.resume}"
            )
            out, seconds = self.query_model(query, json_mode=True)
            logger.info(f"# Education extraction took {seconds} sec")

            parsed = json.loads(out)
            if isinstance(parsed, list):
                self.output['education'] = parsed
            else:
                self.output['education'] = [parsed]

        except Exception:
            logger.warning("Education extraction failed. Using fallback.")
            query = fallback_education_prompt.format(resume=self.resume)
            out, _ = self.query_model(query, json_mode=False)
            self.output['education'] = out

    # ================= WORK EXPERIENCE =====================

    def extract_work_experience(self):
        try:
            query = (
                "Extract work experience in strict JSON list. Fields: company, role, start_date, end_date, description.\n\n"
                f"RESUME:\n{self.resume}"
            )
            out, seconds = self.query_model(query, json_mode=True)
            logger.info(f"# Work Experience extraction took {seconds} sec")

            parsed = json.loads(out)
            if isinstance(parsed, list):
                self.output['work_output'] = parsed
            else:
                self.output['work_output'] = [parsed]

        except Exception:
            logger.warning("Work experience extraction failed. Using fallback.")
            self.fallback_extract_work_experience()

    def fallback_extract_work_experience(self):
        query = companies_prompt.format(resume=self.resume)
        output, _ = self.query_model(query, json_mode=False)
        threads = []

        for line in output.split('\n'):
            if "answer" in line.lower():
                continue
            parts = line.split(',')
            company = parts[0].strip()
            role = parts[1].strip() if len(parts) > 1 else ""

            if not company:
                continue

            t = threading.Thread(target=self.get_intermediary_work_experience,
                                 args=(company, role))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

    def get_intermediary_work_experience(self, company, role):
        query = work_experience_prompt.format(resume=self.resume, role=role, company=company)
        out, sec = self.query_model(query, json_mode=True)
        parsed = json.loads(out)
        self.output['work_output'].append(parsed)


def get_resume_content(file_path, extension=None):
    if not extension:
        extension = os.path.splitext(file_path)[1]

    if extension == '.pdf':
        pdf_reader = PdfReader(file_path)
        return "\n".join(page.extract_text() or "" for page in pdf_reader.pages)

    elif extension in ['.docx', '.doc']:
        doc = docx.Document(file_path)
        return "\n".join(p.text for p in doc.paragraphs)

    else:
        sys.exit(f"Unsupported file type: {extension}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parse Resume with OpenAI GPT-5 Nano")
    parser.add_argument("file_path", help="Path to resume (.pdf/.docx)")
    parser.add_argument("--model_name", default="gpt-5-nano")

    args = parser.parse_args()

    logging.info(f"Processing {args.file_path}")

    resume_manager = ResumeManager(args.file_path, args.model_name)

    start = time.time()
    resume_manager.process_file()
    end = time.time()

    resume_name = Path(args.file_path).stem
    out_path = f"parsed_outputs/{resume_name}_output.json"
    os.makedirs("parsed_outputs", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(resume_manager.output, f, indent=2)

    print(json.dumps(resume_manager.output, indent=2))
    total = end - start
    m, s = divmod(total, 60)
    logger.info(f"Total Time: {int(m)} minutes {int(s)} seconds")
