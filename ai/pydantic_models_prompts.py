from typing import List, Optional
from pydantic import BaseModel, Field


# Basic Info Model
class BasicInfo(BaseModel):
    name: str
    bio: str
    job_title: str
    location: Optional[str]
    phone: Optional[str]


# Gemini prompt (simple string)
basic_details_prompt = """
Extract the following details in JSON:
- name  
- bio  
- job_title  
- location  
- phone  

Resume:
{resume}

Return ONLY valid JSON.
"""

fallback_basic_info_prompt = """
What is the {query}?

Resume:
{resume}

Answer briefly.
"""


# Work Experience Models
class WorkExperience(BaseModel):
    company_name: str
    job_title: str
    start_date: str
    end_date: str
    description: Optional[str]


class SingleWorkExperience(BaseModel):
    company_name: str
    job_title: str
    start_date: str
    end_date: str
    description: Optional[str]


work_experience_prompt = """
Extract work experience for this job:

Company: {company}
Role: {role}

Resume:
{resume}

Return ONLY JSON with:
company_name, job_title, start_date, end_date, description
"""


companies_prompt = """
List all companies this candidate worked at and their job titles.

Format:
company, job title

Resume:
{resume}

Answer:
"""


# Skills Model
class Skills(BaseModel):
    skills: List[str]
    professional_development: Optional[List[str]]
    other: Optional[List[str]]


skills_prompt = """
Extract these sections as JSON:
- skills
- professional_development
- other

Resume:
{resume}

Return ONLY valid JSON.
"""


fallback_skills_prompt = """
What are the skills in this resume?

Resume:
{resume}

Return as comma-separated list.
"""


# Education Model
class Education(BaseModel):
    qualification: str
    establishment: Optional[str]
    country: Optional[str]
    year: Optional[str]


fallback_education_prompt = """
Extract all university degrees from this resume.

Format:
Qualification, Establishment, Country, Year

Resume:
{resume}

Answer:
"""
