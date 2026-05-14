import os
import sqlite3
from typing import List, Literal, Optional

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_pinecone import PineconeVectorStore
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel
from typing_extensions import TypedDict

from src.helper import download_hugging_face_embeddings
from src.prompt import system_prompt_1, system_prompt_2
from datetime import date


load_dotenv()

llm = ChatGoogleGenerativeAI(
    model="gemini-2.5-flash",
    api_key=os.getenv("GOOGLE_API_KEY"),
)


_embeddings = download_hugging_face_embeddings()

_docsearch = PineconeVectorStore.from_existing_index(
    index_name="jd-templates",
    embedding=_embeddings,
)


def _build_retriever(company_id: int | None):
    """
    Retriever scoped to the company's Pinecone namespace.
    Searches only that company's posted JDs as enrichment context.
    Falls back to default namespace (seed data) if no company_id.
    """
    kwargs = {"k": 4}
    if company_id:
        kwargs["namespace"] = f"company_{company_id}"
    return _docsearch.as_retriever(
        search_type="similarity",
        search_kwargs=kwargs,
    )



json_schema = {
    "title": "JD_Info",
    "type": "object",
    "properties": {
        "role":             {"type": "string",  "description": "Job role title"},
        "experience":       {"type": "string",  "description": "Years of experience required"},
        "skills":           {"type": "array",   "items": {"type": "string"}, "description": "Required technical and soft skills"},
        "department":       {"type": "string",  "description": "Department this role belongs to"},
        "JobMode":          {"type": "string",  "enum": ["Hybrid", "On-site", "Remote"]},
        "JobType":          {"type": "string",  "enum": ["part-time", "full-time"]},
        "MinimumEducation": {"type": "string",  "description": "Minimum education required"},
        "Address":          {"type": "string",  "description": "Job location"},
        "Salary":           {"type": "string",  "description": "Salary range"},
        "LastDateToApply":  {"type": "string",  "format": "date"},
        "ResumeKeywords":   {"type": "array",   "items": {"type": "string"}},
        "BenefitsOffered":  {"type": "array",   "items": {"type": "string"}},
        "summary":          {"type": "string",  "description": "2-3 line professional summary"},
    },
    "required": ["role", "experience", "skills"],
}


class JD_Info(BaseModel):
    role:             str
    experience:       Optional[str]                               = None
    skills:           Optional[List[str]]                         = []
    department:       Optional[str]                               = None
    JobMode:          Optional[Literal["Hybrid", "On-site", "Remote"]] = None
    JobType:          Optional[Literal["part-time", "full-time"]]      = None
    MinimumEducation: Optional[str]                               = None
    Address:          Optional[str]                               = None
    Salary:           Optional[str]                               = None
    LastDateToApply:  Optional[str]                               = None
    ResumeKeywords:   Optional[List[str]]                         = []
    BenefitsOffered:  Optional[List[str]]                         = []
    summary:          Optional[str]                               = None


structured_llm = llm.with_structured_output(json_schema)


# ── Graph State ───────────────────────────────────────────────

class ChatState(TypedDict):
    user_prompt:         str
    company_id:          Optional[int]
    structured_response: Optional[JD_Info]
    retrieved_context:   Optional[str]
    final_jd:            Optional[JD_Info]


# ── Helpers ───────────────────────────────────────────────────

def _parse_llm_response(response) -> JD_Info:
    if isinstance(response, dict):
        data = response
    elif isinstance(response, list) and response:
        data = response[0].get("args", {})
    else:
        raise ValueError(f"Unexpected LLM response format: {type(response)!r}")
    cleaned = {k: (None if v == "" else v) for k, v in data.items()}
    return JD_Info(**cleaned)


def _build_retriever_query(jd: JD_Info) -> str:
    parts = []
    if jd.role:       parts.append(f"Role: {jd.role}")
    if jd.skills:     parts.append("Skills: " + ", ".join(jd.skills))
    if jd.experience: parts.append(f"Experience: {jd.experience}")
    if jd.department: parts.append(f"Department: {jd.department}")
    if jd.JobMode:    parts.append(f"Work Mode: {jd.JobMode}")
    if jd.JobType:    parts.append(f"Job Type: {jd.JobType}")
    return "\n".join(parts)


# ── Graph Nodes ───────────────────────────────────────────────

def extract_from_prompt(state: ChatState) -> dict:
    today = date.today().isoformat()
    prompt   = ChatPromptTemplate.from_messages([
        ("system", system_prompt_1),
        ("human",  "Today's date is {today}.\n\n{input}"),
    ])
    messages = prompt.format_messages(input=state["user_prompt"], today=today)
    response = structured_llm.invoke(messages)
    return {"structured_response": _parse_llm_response(response)}


def enrich_with_retriever(state: ChatState) -> dict:
    jd         = state["structured_response"]
    company_id = state.get("company_id")

    retriever    = _build_retriever(company_id)
    query        = _build_retriever_query(jd)
    docs         = retriever.invoke(query)
    context_text = "\n\n---\n\n".join(doc.page_content for doc in docs)
    today = date.today().isoformat()
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt_2),
        ("human",
         "User Input (locked — do not override non-null fields):\n"
         "```json\n{user_input}\n```\n\n"
         "Retrieved Context:\n{context}\n\n"
         "Today's date: {today}"
         "Return the enriched JD as structured JSON."),
    ])
    response = (prompt | structured_llm).invoke({
        "user_input": jd.model_dump_json(indent=2),
        "context":    context_text,
        "today": today,
    })
    return {
        "retrieved_context": context_text,
        "final_jd":          _parse_llm_response(response),
    }


# Graph Definition
_conn        = sqlite3.connect(database="chatbot.db", check_same_thread=False)
checkpointer = SqliteSaver(conn=_conn)

graph = StateGraph(ChatState)
graph.add_node("extractFromPrompt",   extract_from_prompt)
graph.add_node("enrichWithRetriever", enrich_with_retriever)
graph.add_edge(START,                 "extractFromPrompt")
graph.add_edge("extractFromPrompt",   "enrichWithRetriever")
graph.add_edge("enrichWithRetriever", END)

chatbot = graph.compile(checkpointer=checkpointer)



def retrieve_all_threads() -> list[str]:
    return list({
        cp.config["configurable"]["thread_id"]
        for cp in checkpointer.list(None)
    })


#debug
if __name__ == "__main__":
    response = chatbot.invoke(
        input={"user_prompt": "Python developer, 3 years, remote", "company_id": 1},
        config={"configurable": {"thread_id": "test_bge_en_1"}},
    )
    print(response["final_jd"].model_dump_json(indent=2))